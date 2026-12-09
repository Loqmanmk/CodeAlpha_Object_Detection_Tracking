import { describe, expect, it } from "vitest";

import { CameraCapture, CameraError, cameraErrorMessage } from "./cameraCapture";

describe("cameraErrorMessage", () => {
  it.each([
    ["NotAllowedError", /blocked/],
    ["NotFoundError", /No camera was found/],
    ["NotReadableError", /another app/],
    ["SomethingElse", /couldn't be started/],
  ])("explains %s", (name, expected) => {
    expect(cameraErrorMessage(new DOMException("x", name))).toMatch(expected);
  });
});

describe("CameraCapture", () => {
  it("explains when the page cannot use a camera at all", async () => {
    const camera = new CameraCapture({ mediaDevices: undefined });

    await expect(camera.start(() => true)).rejects.toThrow(CameraError);
    await expect(camera.start(() => true)).rejects.toThrow(/HTTPS/);
  });

  it("turns a permission refusal into a friendly error", async () => {
    const camera = new CameraCapture({
      mediaDevices: {
        getUserMedia: () => Promise.reject(new DOMException("denied", "NotAllowedError")),
      },
    });

    await expect(camera.start(() => true)).rejects.toThrow(/Camera access was blocked/);
  });

  it("stop is safe before start", () => {
    expect(() => {
      new CameraCapture({ mediaDevices: undefined }).stop();
    }).not.toThrow();
  });
});
