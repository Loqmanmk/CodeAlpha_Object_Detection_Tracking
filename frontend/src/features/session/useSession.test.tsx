import { act, renderHook, waitFor } from "@testing-library/react";
import { StrictMode, type ReactNode } from "react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import type * as SessionsModule from "../../api/sessions";
import { sessionFixture } from "../../test/fixtures";
import { useSession } from "./useSession";

const api = vi.hoisted(() => ({
  createSession: vi.fn(),
  deleteSession: vi.fn(),
  downloadEventsCsv: vi.fn(),
  uploadVideo: vi.fn(),
}));
const socket = vi.hoisted(() => ({ connect: vi.fn(), close: vi.fn(), sendFrame: vi.fn() }));

vi.mock("../../api/sessions", async (importOriginal) => ({
  ...(await importOriginal<typeof SessionsModule>()),
  ...api,
}));
vi.mock("../../api/socket", () => ({
  SessionSocket: vi.fn(function SessionSocket() {
    return socket;
  }),
}));

const strict = ({ children }: { children: ReactNode }) => <StrictMode>{children}</StrictMode>;

beforeEach(() => {
  vi.clearAllMocks();
  api.createSession.mockResolvedValue(sessionFixture());
  api.deleteSession.mockResolvedValue(undefined);
  api.downloadEventsCsv.mockResolvedValue(new Blob(["timestamp,event"]));
});

async function startDemo() {
  const hook = renderHook(() => useSession(), { wrapper: strict });
  await act(() =>
    hook.result.current.start({
      source: { kind: "demo" },
      classes: ["car"],
      confidence: 0.4,
      tracker: "sort",
    }),
  );
  await waitFor(() => {
    expect(hook.result.current.state.session).not.toBeNull();
  });
  return hook;
}

describe("useSession", () => {
  it("creates a session and opens the live socket", async () => {
    const { result } = await startDemo();

    expect(api.createSession).toHaveBeenCalledWith({
      source: { kind: "demo" },
      classes: ["car"],
      confidence: 0.4,
      tracker: "sort",
    });
    expect(socket.connect).toHaveBeenCalledOnce();
    expect(result.current.state.phase).toBe("starting");
    expect(result.current.isActive).toBe(true);
  });

  it("does not end the session when React re-runs effects (Strict Mode, Fast Refresh)", async () => {
    const { unmount } = await startDemo();

    unmount(); // effect clean-up, which development tooling also triggers

    expect(api.deleteSession).not.toHaveBeenCalled();
  });

  it("releases everything when the user leaves the page", async () => {
    await startDemo();

    act(() => {
      window.dispatchEvent(new Event("pagehide"));
    });

    expect(socket.close).toHaveBeenCalled();
    expect(api.deleteSession).toHaveBeenCalledWith(sessionFixture().session_id, {
      keepalive: true,
    });
  });

  it("stops: keeps a copy of the CSV, then deletes the session", async () => {
    const { result } = await startDemo();

    act(() => {
      result.current.stop();
    });

    expect(socket.close).toHaveBeenCalled();
    expect(result.current.state.phase).toBe("stopped");
    await waitFor(() => {
      expect(api.deleteSession).toHaveBeenCalledWith(sessionFixture().session_id);
    });
    expect(api.downloadEventsCsv).toHaveBeenCalledWith(sessionFixture().links.events_csv);
    expect(result.current.state.savedCsvUrl).toBe("blob:local-copy");
  });

  it("still deletes the session if the CSV copy fails", async () => {
    api.downloadEventsCsv.mockRejectedValue(new Error("offline"));
    const { result } = await startDemo();

    act(() => {
      result.current.stop();
    });

    await waitFor(() => {
      expect(api.deleteSession).toHaveBeenCalledOnce();
    });
    expect(result.current.state.savedCsvUrl).toBeNull();
  });

  it("reports a refused start with the server's message", async () => {
    const { ApiError } = await import("../../api/client");
    api.createSession.mockRejectedValue(
      new ApiError("You already have the maximum number of live sessions.", 429, "too_many"),
    );
    const { result } = renderHook(() => useSession());

    await act(() =>
      result.current.start({
        source: { kind: "demo" },
        classes: ["car"],
        confidence: 0.4,
        tracker: "deepsort",
      }),
    );

    expect(result.current.state.phase).toBe("failed");
    expect(result.current.state.error).toMatch(/maximum number of live sessions/);
  });
});
