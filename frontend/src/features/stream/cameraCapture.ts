/**
 * Captures the user's camera and hands out JPEG frames at a steady rate.
 *
 * Docker Desktop cannot reach the host camera, so the browser captures it and
 * the server processes the frames it receives over the WebSocket.
 */

export class CameraError extends Error {
  override name = "CameraError";
}

export interface CameraOptions {
  fps?: number;
  width?: number;
  quality?: number;
  mediaDevices?: Pick<MediaDevices, "getUserMedia"> | undefined;
}

/** A user-facing explanation for each way getUserMedia can fail. */
export function cameraErrorMessage(error: unknown): string {
  const name = error instanceof DOMException ? error.name : "";
  switch (name) {
    case "NotAllowedError":
    case "SecurityError":
      return "Camera access was blocked. Allow it in your browser's site settings, then try again.";
    case "NotFoundError":
    case "OverconstrainedError":
      return "No camera was found. Connect one, or pick another video source.";
    case "NotReadableError":
      return "The camera is being used by another app. Close it and try again.";
    default:
      return "The camera couldn't be started. Try again, or pick another video source.";
  }
}

export class CameraCapture {
  private stream: MediaStream | null = null;
  private video: HTMLVideoElement | null = null;
  private timer: ReturnType<typeof setInterval> | null = null;
  private busy = false;
  private readonly fps: number;
  private readonly width: number;
  private readonly quality: number;
  private readonly mediaDevices: Pick<MediaDevices, "getUserMedia"> | undefined;

  constructor(options: CameraOptions = {}) {
    this.fps = options.fps ?? 12;
    this.width = options.width ?? 640;
    this.quality = options.quality ?? 0.7;
    this.mediaDevices =
      "mediaDevices" in options
        ? options.mediaDevices
        : (globalThis.navigator as Navigator | undefined)?.mediaDevices;
  }

  /** Ask for the camera and start sending frames to ``send`` (which may drop them). */
  async start(send: (frame: Blob) => boolean): Promise<void> {
    if (!this.mediaDevices) {
      throw new CameraError(
        "This page can't use a camera. Open it over HTTPS (or localhost) in a recent browser.",
      );
    }
    try {
      this.stream = await this.mediaDevices.getUserMedia({
        video: { width: { ideal: this.width }, frameRate: { ideal: 15 } },
        audio: false,
      });
    } catch (error) {
      throw new CameraError(cameraErrorMessage(error));
    }
    const video = document.createElement("video");
    video.muted = true;
    video.playsInline = true;
    video.srcObject = this.stream;
    this.video = video;
    await video.play();

    const canvas = document.createElement("canvas");
    const context = canvas.getContext("2d");
    if (!context) throw new CameraError("This browser can't process camera frames.");

    this.timer = setInterval(() => {
      if (this.busy || video.videoWidth === 0) return;
      const scale = Math.min(1, this.width / video.videoWidth);
      canvas.width = Math.round(video.videoWidth * scale);
      canvas.height = Math.round(video.videoHeight * scale);
      context.drawImage(video, 0, 0, canvas.width, canvas.height);
      this.busy = true;
      canvas.toBlob(
        (blob) => {
          this.busy = false;
          if (blob) send(blob);
        },
        "image/jpeg",
        this.quality,
      );
    }, 1000 / this.fps);
  }

  /** Release the camera (the light turns off). Safe to call more than once. */
  stop(): void {
    if (this.timer !== null) clearInterval(this.timer);
    this.timer = null;
    for (const track of this.stream?.getTracks() ?? []) track.stop();
    this.stream = null;
    if (this.video) this.video.srcObject = null;
    this.video = null;
  }
}
