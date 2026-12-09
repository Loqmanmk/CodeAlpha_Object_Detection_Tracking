/**
 * Thin HTTP client for the versioned API.
 *
 * Every failure becomes an `ApiError` carrying a message written for people
 * (from the server when it sent one, otherwise a sensible fallback), so UI
 * code never has to interpret status codes or raw exceptions.
 */
import type { z } from "zod";

import { apiErrorBody } from "./schemas";

export const API_BASE = "/api/v1";

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code: string,
    readonly requestId: string | null = null,
  ) {
    super(message);
    this.name = "ApiError";
  }

  /** The request never reached the server (offline, server down, CORS). */
  get isNetworkError(): boolean {
    return this.status === 0;
  }
}

const NETWORK_MESSAGE =
  "Can't reach the server. Check your connection and that the server is running.";

const FALLBACK_MESSAGES: Record<number, string> = {
  0: NETWORK_MESSAGE,
  404: "That session has ended.",
  413: "That file is too large.",
  415: "That file type isn't supported.",
  429: "Too many requests. Wait a moment and try again.",
  503: "The server is busy or still starting. Try again in a moment.",
};

/** Turn a non-OK response body into an `ApiError`, never throwing while doing so. */
export function errorFromResponse(status: number, body: unknown): ApiError {
  const parsed = apiErrorBody.safeParse(body);
  if (parsed.success) {
    const { code, message, request_id } = parsed.data.error;
    return new ApiError(message, status, code, request_id ?? null);
  }
  const message = FALLBACK_MESSAGES[status] ?? "Something went wrong. Please try again.";
  return new ApiError(message, status, "unexpected_response");
}

async function readJson(response: Response): Promise<unknown> {
  const text = await response.text();
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}

export interface RequestOptions {
  method?: "GET" | "POST" | "DELETE";
  body?: unknown;
  signal?: AbortSignal;
  /** Let the request outlive the page (used when the user leaves). */
  keepalive?: boolean;
}

/** Call the API and validate the JSON response with ``schema``. */
export async function request<T>(
  path: string,
  schema: z.ZodType<T>,
  options: RequestOptions = {},
): Promise<T> {
  const init: RequestInit = { method: options.method ?? "GET", headers: {} };
  if (options.body !== undefined) {
    init.body = JSON.stringify(options.body);
    init.headers = { "Content-Type": "application/json" };
  }
  if (options.signal) init.signal = options.signal;

  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new ApiError(NETWORK_MESSAGE, 0, "network_error");
  }
  const body = await readJson(response);
  if (!response.ok) throw errorFromResponse(response.status, body);

  const parsed = schema.safeParse(body);
  if (!parsed.success) {
    throw new ApiError(
      "The server sent an answer this page doesn't understand. Try reloading.",
      response.status,
      "invalid_response",
    );
  }
  return parsed.data;
}

/** Same as ``request`` for endpoints that answer with no body (204). */
export async function requestNoContent(path: string, options: RequestOptions = {}): Promise<void> {
  const init: RequestInit = { method: options.method ?? "DELETE" };
  if (options.signal) init.signal = options.signal;
  if (options.keepalive) init.keepalive = true;
  let response: Response;
  try {
    response = await fetch(`${API_BASE}${path}`, init);
  } catch {
    throw new ApiError(NETWORK_MESSAGE, 0, "network_error");
  }
  if (!response.ok) throw errorFromResponse(response.status, await readJson(response));
}
