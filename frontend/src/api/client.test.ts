import { describe, expect, it, vi } from "vitest";
import { z } from "zod";

import { ApiError, errorFromResponse, request, requestNoContent } from "./client";
import { streamUrl } from "./schemas";

function jsonResponse(status: number, body: unknown): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { "Content-Type": "application/json" },
  });
}

describe("errorFromResponse", () => {
  it("uses the server's message and code", () => {
    const error = errorFromResponse(429, {
      error: { code: "too_many_sessions", message: "Stop one first.", request_id: "abc" },
    });

    expect(error).toBeInstanceOf(ApiError);
    expect(error.message).toBe("Stop one first.");
    expect(error.code).toBe("too_many_sessions");
    expect(error.requestId).toBe("abc");
  });

  it("falls back to a friendly message for unknown bodies", () => {
    const error = errorFromResponse(503, "<html>Bad gateway</html>");

    expect(error.message).toMatch(/busy or still starting/);
    expect(error.message).not.toMatch(/html/i);
  });
});

describe("request", () => {
  it("validates the response with the schema", async () => {
    // A Response body can be read once: build a fresh one per call.
    vi.spyOn(globalThis, "fetch").mockImplementation(() =>
      Promise.resolve(jsonResponse(200, { ok: true })),
    );

    await expect(request("/x", z.object({ ok: z.boolean() }))).resolves.toEqual({ ok: true });
    await expect(request("/x", z.object({ missing: z.string() }))).rejects.toMatchObject({
      code: "invalid_response",
    });
  });

  it("sends JSON bodies to the versioned API", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse(201, {}));

    await request("/sessions", z.object({}), { method: "POST", body: { a: 1 } });

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/sessions",
      expect.objectContaining({
        method: "POST",
        body: '{"a":1}',
        headers: { "Content-Type": "application/json" },
      }),
    );
  });

  it("turns network failures into a readable error", async () => {
    vi.spyOn(globalThis, "fetch").mockRejectedValue(new TypeError("Failed to fetch"));

    const error = await request("/health", z.object({})).catch((e: unknown) => e);

    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).isNetworkError).toBe(true);
    expect((error as ApiError).message).toMatch(/Can't reach the server/);
  });

  it("raises API errors for non-2xx answers without a body", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(null, { status: 404 }));

    await expect(requestNoContent("/sessions/x")).rejects.toMatchObject({ status: 404 });
  });
});

describe("streamUrl", () => {
  it.each(["rtsp://cam.example.com/live", "https://cam.example.com:8443/video"])(
    "accepts %s",
    (url) => {
      expect(streamUrl.safeParse(url).success).toBe(true);
    },
  );

  it.each(["file:///etc/passwd", "javascript:alert(1)", "ftp://x.example/v", "not a url", ""])(
    "rejects %s",
    (url) => {
      expect(streamUrl.safeParse(url).success).toBe(false);
    },
  );
});
