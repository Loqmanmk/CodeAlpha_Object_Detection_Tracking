/** Typed calls for each API endpoint. */
import { API_BASE, ApiError, errorFromResponse, request, requestNoContent } from "./client";
import {
  healthInfo,
  sessionInfo,
  uploadInfo,
  type HealthInfo,
  type SessionInfo,
  type SourceKind,
  type UploadInfo,
} from "./schemas";

export type SessionSource =
  | { kind: "demo" }
  | { kind: "upload"; upload_id: string }
  | { kind: "stream"; url: string }
  | { kind: "browser" };

export type TrackerName = "deepsort" | "sort" | "bytetrack";

export interface SessionRequest {
  source: SessionSource;
  classes: string[];
  confidence: number;
  tracker: TrackerName;
}

export function getHealth(signal?: AbortSignal): Promise<HealthInfo> {
  return request("/health", healthInfo, signal ? { signal } : {});
}

export function createSession(body: SessionRequest): Promise<SessionInfo> {
  return request("/sessions", sessionInfo, { method: "POST", body });
}

export function deleteSession(
  sessionId: string,
  options: { keepalive?: boolean } = {},
): Promise<void> {
  return requestNoContent(`/sessions/${sessionId}`, { method: "DELETE", ...options });
}

function parseJson(text: string): unknown {
  if (!text) return null;
  try {
    return JSON.parse(text) as unknown;
  } catch {
    return null;
  }
}

/** Fetch the session's full events CSV (to keep it after the session is deleted). */
export async function downloadEventsCsv(path: string): Promise<Blob> {
  let response: Response;
  try {
    response = await fetch(path);
  } catch {
    throw new ApiError("Couldn't save the crossings file.", 0, "network_error");
  }
  if (!response.ok) throw errorFromResponse(response.status, null);
  return response.blob();
}

export interface UploadHandle {
  promise: Promise<UploadInfo>;
  cancel: () => void;
}

/**
 * Upload a video as the raw request body, reporting progress (0-1).
 *
 * XMLHttpRequest instead of fetch: it is the only browser API that reports
 * upload progress, which matters for files up to 200 MB.
 */
export function uploadVideo(file: File, onProgress: (fraction: number) => void): UploadHandle {
  const xhr = new XMLHttpRequest();
  const promise = new Promise<UploadInfo>((resolve, reject) => {
    xhr.open("POST", `${API_BASE}/uploads`);
    xhr.setRequestHeader("Content-Type", file.type);
    xhr.responseType = "text";
    xhr.upload.onprogress = (event) => {
      if (event.lengthComputable) onProgress(event.loaded / event.total);
    };
    xhr.onerror = () => {
      reject(
        new ApiError("The upload was interrupted. Check your connection.", 0, "network_error"),
      );
    };
    xhr.onabort = () => {
      reject(new DOMException("Upload cancelled", "AbortError"));
    };
    xhr.onload = () => {
      const body = parseJson(xhr.responseText);
      if (xhr.status < 200 || xhr.status >= 300) {
        reject(errorFromResponse(xhr.status, body));
        return;
      }
      const parsed = uploadInfo.safeParse(body);
      if (parsed.success) resolve(parsed.data);
      else reject(new ApiError("The upload finished but the answer was unexpected.", 0, "invalid"));
    };
    xhr.send(file);
  });
  return {
    promise,
    cancel: () => {
      xhr.abort();
    },
  };
}

/** Absolute ws(s):// URL for a path returned by the API. */
export function websocketUrl(path: string, location: Location = window.location): string {
  const scheme = location.protocol === "https:" ? "wss:" : "ws:";
  return `${scheme}//${location.host}${path}`;
}

export const SOURCE_LABELS: Record<SourceKind, string> = {
  demo: "Sample video",
  upload: "Your video",
  browser: "Your camera",
  stream: "Network stream",
};
