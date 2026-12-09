/**
 * Runtime schemas for everything the API sends back.
 *
 * The server is trusted but not assumed: every response and WebSocket message
 * is validated here, so a version mismatch shows up as a clear error instead of
 * `undefined` somewhere deep in the UI.
 */
import { z } from "zod";

export const sessionStatus = z.enum(["starting", "running", "finished", "failed", "stopped"]);
export type SessionStatus = z.infer<typeof sessionStatus>;

export const sourceKind = z.enum(["demo", "upload", "stream", "browser"]);
export type SourceKind = z.infer<typeof sourceKind>;

export const sessionInfo = z.object({
  session_id: z.string().regex(/^[0-9a-f]{32}$/),
  status: sessionStatus,
  source_kind: sourceKind,
  created_at: z.string(),
  message: z.string().nullable(),
  links: z.object({
    stream: z.string().startsWith("/api/"),
    websocket: z.string().startsWith("/api/"),
    events_csv: z.string().startsWith("/api/"),
  }),
});
export type SessionInfo = z.infer<typeof sessionInfo>;

export const uploadInfo = z.object({
  upload_id: z.string().regex(/^[0-9a-f]{32}$/),
  size_bytes: z.number().int().nonnegative(),
  width: z.number().int().positive(),
  height: z.number().int().positive(),
  duration_seconds: z.number().nullable(),
  expires_in_seconds: z.number().int(),
});
export type UploadInfo = z.infer<typeof uploadInfo>;

export const healthInfo = z.object({
  status: z.literal("ok"),
  model_loaded: z.boolean(),
  device: z.string(),
  version: z.string(),
});
export type HealthInfo = z.infer<typeof healthInfo>;

export const apiErrorBody = z.object({
  error: z.object({
    code: z.string(),
    message: z.string(),
    request_id: z.string().nullable().optional(),
    details: z.array(z.object({ field: z.string(), message: z.string() })).optional(),
  }),
});

const counts = z.object({
  in_total: z.number().int(),
  out_total: z.number().int(),
  in_by_class: z.record(z.string(), z.number().int()),
  out_by_class: z.record(z.string(), z.number().int()),
});
export type Counts = z.infer<typeof counts>;

const zoneLive = z.object({
  zone_id: z.string(),
  inside: z.number().int(),
  visits: z.number().int(),
  avg_dwell_s: z.number(),
  max_dwell_s: z.number(),
});
export type ZoneLive = z.infer<typeof zoneLive>;

export const liveStats = z.object({
  type: z.literal("stats"),
  status: sessionStatus,
  message: z.string().nullable().optional(),
  fps: z.number(),
  frames: z.number().int(),
  active_tracks: z.number().int(),
  unique_tracks: z.number().int(),
  /** Video time for files, time since start for live sources. */
  position_s: z.number().nonnegative().default(0),
  counts,
  zones: z.array(zoneLive).default([]),
});
export type LiveStats = z.infer<typeof liveStats>;

export const liveEvent = z.object({
  type: z.literal("event"),
  event: z.enum(["line_crossed", "zone_entered", "zone_exited"]),
  track_id: z.number().int(),
  class_name: z.string(),
  timestamp: z.number(),
  direction: z.enum(["in", "out"]).optional(),
  line_id: z.string().optional(),
  zone_id: z.string().optional(),
  dwell_seconds: z.number().optional(),
});
export type LiveEvent = z.infer<typeof liveEvent>;

export const socketMessage = z.discriminatedUnion("type", [liveStats, liveEvent]);
export type SocketMessage = z.infer<typeof socketMessage>;

// ------------------------------------------------------------------- inputs

export const STREAM_SCHEMES = ["rtsp:", "http:", "https:"] as const;

export const streamUrl = z
  .string()
  .trim()
  .min(8, "Enter the stream address.")
  .max(2048, "That address is too long.")
  .refine((value) => {
    try {
      const url = new URL(value);
      return (STREAM_SCHEMES as readonly string[]).includes(url.protocol) && url.hostname !== "";
    } catch {
      return false;
    }
  }, "Use an address that starts with rtsp://, http:// or https://.");

export const ACCEPTED_VIDEO_TYPES = [
  "video/mp4",
  "video/quicktime",
  "video/webm",
  "video/x-msvideo",
] as const;
export const MAX_UPLOAD_BYTES = 200 * 1024 * 1024;

export const videoFile = z
  .instanceof(File)
  .refine(
    (file) => (ACCEPTED_VIDEO_TYPES as readonly string[]).includes(file.type),
    "Choose an MP4, MOV, WebM or AVI video.",
  )
  .refine((file) => file.size > 0, "That file is empty.")
  .refine((file) => file.size <= MAX_UPLOAD_BYTES, "That file is larger than 200 MB.");
