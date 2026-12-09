import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { statsFixture } from "../test/fixtures";
import { SessionSocket, type ConnectionState } from "./socket";

/** Minimal controllable stand-in for the browser WebSocket. */
class FakeSocket {
  static instances: FakeSocket[] = [];
  readyState: number = WebSocket.CONNECTING;
  bufferedAmount = 0;
  binaryType = "blob";
  sent: unknown[] = [];
  onopen: (() => void) | null = null;
  onmessage: ((event: MessageEvent) => void) | null = null;
  onclose: ((event: CloseEvent) => void) | null = null;

  constructor(readonly url: string) {
    FakeSocket.instances.push(this);
  }
  open() {
    this.readyState = WebSocket.OPEN;
    this.onopen?.();
  }
  receive(data: unknown) {
    this.onmessage?.(new MessageEvent("message", { data }));
  }
  drop(code = 1006) {
    this.readyState = WebSocket.CLOSED;
    this.onclose?.(new CloseEvent("close", { code }));
  }
  send(data: unknown) {
    this.sent.push(data);
  }
  close() {
    this.readyState = WebSocket.CLOSED;
  }
}

function setup(options: { maxRetries?: number } = {}) {
  const messages: unknown[] = [];
  const states: ConnectionState[] = [];
  const gaveUp: string[] = [];
  const socket = new SessionSocket(
    "ws://test/ws",
    {
      onMessage: (m) => messages.push(m),
      onStateChange: (s) => states.push(s),
      onGiveUp: (reason) => gaveUp.push(reason),
    },
    {
      baseDelayMs: 100,
      maxRetries: options.maxRetries ?? 2,
      maxBufferedBytes: 10,
      createSocket: (url) => new FakeSocket(url) as unknown as WebSocket,
    },
  );
  return { socket, messages, states, gaveUp };
}

beforeEach(() => {
  FakeSocket.instances = [];
  vi.useFakeTimers();
});
afterEach(() => {
  vi.useRealTimers();
});

describe("SessionSocket", () => {
  it("delivers only valid messages", () => {
    const { socket, messages } = setup();
    socket.connect();
    const fake = FakeSocket.instances[0]!;
    fake.open();

    fake.receive(JSON.stringify(statsFixture({ in: 2 })));
    fake.receive(JSON.stringify({ type: "stats", fps: "fast" }));
    fake.receive("not json");
    fake.receive(new ArrayBuffer(4));

    expect(messages).toHaveLength(1);
    expect(messages[0]).toMatchObject({ type: "stats", counts: { in_total: 2 } });
  });

  it("reconnects with backoff after an unexpected drop", () => {
    const { socket, states } = setup();
    socket.connect();
    FakeSocket.instances[0]!.open();

    FakeSocket.instances[0]!.drop();
    expect(states.at(-1)).toBe("reconnecting");
    vi.advanceTimersByTime(99);
    expect(FakeSocket.instances).toHaveLength(1);
    vi.advanceTimersByTime(1);
    expect(FakeSocket.instances).toHaveLength(2);

    FakeSocket.instances[1]!.open();
    expect(states.at(-1)).toBe("open");
  });

  it("gives up after the retry budget", () => {
    const { socket, gaveUp, states } = setup({ maxRetries: 1 });
    socket.connect();
    FakeSocket.instances[0]!.drop();
    vi.advanceTimersByTime(100);
    FakeSocket.instances[1]!.drop();

    expect(gaveUp).toEqual(["unreachable"]);
    expect(states.at(-1)).toBe("closed");
  });

  it("treats a policy close as final", () => {
    const { socket, gaveUp } = setup();
    socket.connect();
    FakeSocket.instances[0]!.drop(1008);
    vi.advanceTimersByTime(10_000);

    expect(gaveUp).toEqual(["session_gone"]);
    expect(FakeSocket.instances).toHaveLength(1);
  });

  it("drops camera frames under backpressure", () => {
    const { socket } = setup();
    socket.connect();
    const fake = FakeSocket.instances[0]!;

    expect(socket.sendFrame(new ArrayBuffer(4))).toBe(false); // not open yet
    fake.open();
    expect(socket.sendFrame(new ArrayBuffer(4))).toBe(true);
    fake.bufferedAmount = 11;
    expect(socket.sendFrame(new ArrayBuffer(4))).toBe(false);
    expect(fake.sent).toHaveLength(1);
  });

  it("does not reconnect after close()", () => {
    const { socket } = setup();
    socket.connect();
    socket.close();
    FakeSocket.instances[0]!.drop();
    vi.advanceTimersByTime(10_000);

    expect(FakeSocket.instances).toHaveLength(1);
  });
});
