/**
 * Live session WebSocket with validation and automatic reconnection.
 *
 * Messages are validated with Zod before reaching the UI. Unexpected drops
 * reconnect with exponential backoff; a policy close (session gone or not
 * allowed) is final and reported once.
 */
import { socketMessage, type SocketMessage } from "./schemas";

export type ConnectionState = "connecting" | "open" | "reconnecting" | "closed";

export interface SocketCallbacks {
  onMessage: (message: SocketMessage) => void;
  onStateChange: (state: ConnectionState) => void;
  /** Called once when the connection cannot be (re)established. */
  onGiveUp: (reason: "session_gone" | "unreachable") => void;
}

export interface SocketOptions {
  maxRetries?: number;
  baseDelayMs?: number;
  /** Do not send camera frames while more than this many bytes are queued. */
  maxBufferedBytes?: number;
  createSocket?: (url: string) => WebSocket;
}

const POLICY_VIOLATION = 1008;
const NORMAL_CLOSURE = 1000;

export class SessionSocket {
  private socket: WebSocket | null = null;
  private retries = 0;
  private stopped = false;
  private retryTimer: ReturnType<typeof setTimeout> | null = null;
  private readonly maxRetries: number;
  private readonly baseDelayMs: number;
  private readonly maxBufferedBytes: number;
  private readonly createSocket: (url: string) => WebSocket;

  constructor(
    private readonly url: string,
    private readonly callbacks: SocketCallbacks,
    options: SocketOptions = {},
  ) {
    this.maxRetries = options.maxRetries ?? 5;
    this.baseDelayMs = options.baseDelayMs ?? 500;
    this.maxBufferedBytes = options.maxBufferedBytes ?? 1_000_000;
    this.createSocket = options.createSocket ?? ((target) => new WebSocket(target));
  }

  connect(): void {
    this.stopped = false;
    this.open("connecting");
  }

  private open(state: ConnectionState): void {
    this.callbacks.onStateChange(state);
    const socket = this.createSocket(this.url);
    socket.binaryType = "arraybuffer";
    this.socket = socket;

    socket.onopen = () => {
      this.retries = 0;
      this.callbacks.onStateChange("open");
    };
    socket.onmessage = (event: MessageEvent) => {
      if (typeof event.data !== "string") return;
      let raw: unknown;
      try {
        raw = JSON.parse(event.data);
      } catch {
        return;
      }
      const parsed = socketMessage.safeParse(raw);
      if (parsed.success) this.callbacks.onMessage(parsed.data);
    };
    socket.onclose = (event: CloseEvent) => {
      this.socket = null;
      if (this.stopped) return;
      if (event.code === POLICY_VIOLATION) {
        this.finish("session_gone");
        return;
      }
      if (this.retries >= this.maxRetries) {
        this.finish("unreachable");
        return;
      }
      const delay = this.baseDelayMs * 2 ** this.retries;
      this.retries += 1;
      this.callbacks.onStateChange("reconnecting");
      this.retryTimer = setTimeout(() => {
        this.open("reconnecting");
      }, delay);
    };
  }

  private finish(reason: "session_gone" | "unreachable"): void {
    this.stopped = true;
    this.callbacks.onStateChange("closed");
    this.callbacks.onGiveUp(reason);
  }

  /** Send a binary camera frame; returns false (frame dropped) under backpressure. */
  sendFrame(frame: ArrayBuffer | Blob): boolean {
    const socket = this.socket;
    if (socket?.readyState !== WebSocket.OPEN) return false;
    if (socket.bufferedAmount > this.maxBufferedBytes) return false;
    socket.send(frame);
    return true;
  }

  close(): void {
    this.stopped = true;
    if (this.retryTimer !== null) clearTimeout(this.retryTimer);
    this.retryTimer = null;
    this.socket?.close(NORMAL_CLOSURE);
    this.socket = null;
    this.callbacks.onStateChange("closed");
  }
}
