import { Camera, Film, Link2, Play, Square, Upload, X } from "lucide-react";
import { useId, useRef, useState, type SubmitEvent } from "react";

import { ACCEPTED_VIDEO_TYPES, streamUrl, videoFile } from "../../api/schemas";
import { Button } from "../../components/ui/Button";
import { ChipGroup } from "../../components/ui/ChipGroup";
import { SegmentedControl, type SegmentOption } from "../../components/ui/SegmentedControl";
import { Slider } from "../../components/ui/Slider";
import type { TrackerName } from "../../api/sessions";
import { COUNTABLE_CLASSES, DEFAULT_CLASSES, DEFAULT_CONFIDENCE } from "../../lib/classes";
import { DEFAULT_TRACKER, TRACKERS } from "../../lib/trackers";
import { formatPercent } from "../../lib/format";
import type { StartOptions } from "../session/useSession";

type SourceChoice = "demo" | "upload" | "browser" | "stream";

const SOURCES: readonly SegmentOption<SourceChoice>[] = [
  { value: "demo", label: "Sample", icon: <Film aria-hidden size={16} /> },
  { value: "upload", label: "File", icon: <Upload aria-hidden size={16} /> },
  { value: "browser", label: "Camera", icon: <Camera aria-hidden size={16} /> },
  { value: "stream", label: "Link", icon: <Link2 aria-hidden size={16} /> },
];

const SOURCE_HINTS: Record<SourceChoice, string> = {
  demo: "A short street clip that ships with the server.",
  upload: "MP4, MOV, WebM or AVI, up to 200 MB. It's deleted when you stop.",
  browser: "Your browser will ask for permission. Frames go only to this server.",
  stream: "An rtsp://, http:// or https:// camera stream on a public address.",
};

interface ControlsPanelProps {
  isActive: boolean;
  canStart: boolean;
  onStart: (options: StartOptions) => void;
  onStop: () => void;
}

export function ControlsPanel({ isActive, canStart, onStart, onStop }: ControlsPanelProps) {
  const [source, setSource] = useState<SourceChoice>("demo");
  const [file, setFile] = useState<File | null>(null);
  const [url, setUrl] = useState("");
  const [classes, setClasses] = useState<string[]>([...DEFAULT_CLASSES]);
  const [confidence, setConfidence] = useState(DEFAULT_CONFIDENCE);
  const [tracker, setTracker] = useState<TrackerName>(DEFAULT_TRACKER);
  const trackerId = useId();
  const [errors, setErrors] = useState<{ source?: string; classes?: string }>({});
  const fileInput = useRef<HTMLInputElement>(null);
  const urlId = useId();
  const sourceErrorId = useId();

  const submit = (event: SubmitEvent<HTMLFormElement>) => {
    event.preventDefault();
    const next: { source?: string; classes?: string } = {};
    let start: StartOptions["source"] | null = null;

    if (source === "upload") {
      const parsed = videoFile.safeParse(file);
      if (parsed.success) start = { kind: "upload", file: parsed.data };
      else
        next.source = file
          ? (parsed.error.issues[0]?.message ?? "Choose another video.")
          : "Choose a video to upload.";
    } else if (source === "stream") {
      const parsed = streamUrl.safeParse(url);
      if (parsed.success) start = { kind: "stream", url: parsed.data };
      else next.source = parsed.error.issues[0]?.message ?? "Check the stream address.";
    } else {
      start = { kind: source };
    }
    if (classes.length === 0) next.classes = "Pick at least one thing to count.";

    setErrors(next);
    if (start && !next.classes) onStart({ source: start, classes, confidence, tracker });
  };

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-6">
      <div>
        <SegmentedControl
          legend="Video source"
          options={SOURCES}
          value={source}
          onChange={(value) => {
            setSource(value);
            setErrors({});
          }}
          disabled={isActive}
        />
        <p className="mt-2 text-xs text-ink-muted">{SOURCE_HINTS[source]}</p>

        {source === "upload" && (
          <div className="mt-3">
            <input
              ref={fileInput}
              type="file"
              accept={ACCEPTED_VIDEO_TYPES.join(",")}
              className="sr-only"
              id={`${urlId}-file`}
              disabled={isActive}
              aria-describedby={errors.source ? sourceErrorId : undefined}
              onChange={(event) => {
                setFile(event.target.files?.[0] ?? null);
                setErrors({});
              }}
            />
            {file ? (
              <div className="flex items-center gap-2 rounded-md border border-rule bg-surface px-3 py-2">
                <Film aria-hidden size={16} className="shrink-0 text-ink-muted" />
                <span className="min-w-0 flex-1 truncate text-sm">{file.name}</span>
                <button
                  type="button"
                  disabled={isActive}
                  onClick={() => {
                    setFile(null);
                    if (fileInput.current) fileInput.current.value = "";
                  }}
                  className="rounded-sm p-1 text-ink-muted hover:text-ink"
                  aria-label={`Remove ${file.name}`}
                >
                  <X aria-hidden size={16} />
                </button>
              </div>
            ) : (
              <label
                htmlFor={`${urlId}-file`}
                className="flex min-h-11 cursor-pointer items-center justify-center gap-2 rounded-md border border-dashed border-rule bg-surface px-3 text-sm font-semibold text-ink hover:bg-sunken"
              >
                <Upload aria-hidden size={16} />
                Choose a video
              </label>
            )}
          </div>
        )}

        {source === "stream" && (
          <div className="mt-3">
            <label htmlFor={urlId} className="sr-only">
              Stream address
            </label>
            <input
              id={urlId}
              type="url"
              inputMode="url"
              autoComplete="off"
              spellCheck={false}
              maxLength={2048}
              placeholder="rtsp://camera.example.com/live"
              value={url}
              disabled={isActive}
              aria-invalid={Boolean(errors.source)}
              aria-describedby={errors.source ? sourceErrorId : undefined}
              onChange={(event) => {
                setUrl(event.target.value);
              }}
              className="min-h-11 w-full rounded-md border border-rule bg-surface px-3 font-mono text-sm text-ink placeholder:text-ink-muted aria-invalid:border-danger"
            />
          </div>
        )}

        {errors.source && (
          <p id={sourceErrorId} className="mt-2 text-sm text-danger">
            {errors.source}
          </p>
        )}
      </div>

      <ChipGroup
        legend="What to count"
        options={COUNTABLE_CLASSES}
        selected={classes}
        onChange={(next) => {
          setClasses(next);
          if (next.length > 0) setErrors((prev) => (prev.source ? { source: prev.source } : {}));
        }}
        error={errors.classes ?? null}
        disabled={isActive}
      />

      <Slider
        label="Detection confidence"
        hint="Higher means fewer, surer detections. Applies when you start."
        value={confidence}
        min={0.1}
        max={0.9}
        step={0.05}
        format={formatPercent}
        onChange={setConfidence}
        disabled={isActive}
      />

      <div>
        <label htmlFor={trackerId} className="mb-2 block text-sm font-semibold text-ink">
          Tracking method
        </label>
        <select
          id={trackerId}
          value={tracker}
          disabled={isActive}
          aria-describedby={`${trackerId}-hint`}
          onChange={(event) => {
            setTracker(event.target.value as TrackerName);
          }}
          className="min-h-11 w-full cursor-pointer rounded-md border border-rule bg-surface px-3 text-sm text-ink disabled:cursor-not-allowed disabled:opacity-60"
        >
          {TRACKERS.map((option) => (
            <option key={option.id} value={option.id}>
              {option.label}
            </option>
          ))}
        </select>
        <p id={`${trackerId}-hint`} className="mt-2 text-xs text-ink-muted">
          {TRACKERS.find((option) => option.id === tracker)?.hint}
        </p>
      </div>

      {/*
        Distinct keys matter: without them React reuses one <button> and turns
        Stop into the submit button during the click, so the browser's default
        action then submits the form and Stop immediately restarts counting.
      */}
      {isActive ? (
        <Button
          key="stop"
          variant="danger"
          block
          onClick={onStop}
          icon={<Square aria-hidden size={16} fill="currentColor" />}
        >
          Stop
        </Button>
      ) : (
        <Button
          key="start"
          type="submit"
          variant="primary"
          block
          disabled={!canStart}
          icon={<Play aria-hidden size={16} fill="currentColor" />}
        >
          Start counting
        </Button>
      )}
    </form>
  );
}
