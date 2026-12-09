import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { ControlsPanel } from "./ControlsPanel";

function setup(props: Partial<Parameters<typeof ControlsPanel>[0]> = {}) {
  const onStart = vi.fn();
  const onStop = vi.fn();
  render(<ControlsPanel isActive={false} canStart onStart={onStart} onStop={onStop} {...props} />);
  return { onStart, onStop, user: userEvent.setup() };
}

describe("ControlsPanel", () => {
  it("starts the sample video with the default settings", async () => {
    const { onStart, user } = setup();

    await user.click(screen.getByRole("button", { name: "Start counting" }));

    expect(onStart).toHaveBeenCalledWith({
      source: { kind: "demo" },
      classes: ["person", "car"],
      confidence: 0.35,
      tracker: "deepsort",
    });
  });

  it("asks for at least one object type", async () => {
    const { onStart, user } = setup();

    await user.click(screen.getByRole("checkbox", { name: "People" }));
    await user.click(screen.getByRole("checkbox", { name: "Cars" }));
    await user.click(screen.getByRole("button", { name: "Start counting" }));

    expect(onStart).not.toHaveBeenCalled();
    expect(screen.getByText("Pick at least one thing to count.")).toBeVisible();
  });

  it("validates the stream address before starting", async () => {
    const { onStart, user } = setup();

    await user.click(screen.getByRole("radio", { name: "Link" }));
    await user.type(screen.getByLabelText("Stream address"), "file:///etc/passwd");
    await user.click(screen.getByRole("button", { name: "Start counting" }));

    expect(onStart).not.toHaveBeenCalled();
    expect(screen.getByText(/starts with rtsp:\/\//)).toBeVisible();
    expect(screen.getByLabelText("Stream address")).toHaveAttribute("aria-invalid", "true");
  });

  it("sends a valid stream address", async () => {
    const { onStart, user } = setup();

    await user.click(screen.getByRole("radio", { name: "Link" }));
    await user.type(screen.getByLabelText("Stream address"), "rtsp://cam.example.com/live");
    await user.click(screen.getByRole("button", { name: "Start counting" }));

    expect(onStart).toHaveBeenCalledWith(
      expect.objectContaining({ source: { kind: "stream", url: "rtsp://cam.example.com/live" } }),
    );
  });

  it("requires a file for uploads and rejects other file types", async () => {
    const { onStart } = setup();
    // Bypass the picker's `accept` filter, as a drag-and-drop or old browser could.
    const user = userEvent.setup({ applyAccept: false });

    await user.click(screen.getByRole("radio", { name: "File" }));
    await user.click(screen.getByRole("button", { name: "Start counting" }));
    expect(screen.getByText("Choose a video to upload.")).toBeVisible();

    const input = document.querySelector<HTMLInputElement>('input[type="file"]')!;
    await user.upload(input, new File(["x"], "notes.txt", { type: "text/plain" }));
    await user.click(screen.getByRole("button", { name: "Start counting" }));

    expect(screen.getByText("Choose an MP4, MOV, WebM or AVI video.")).toBeVisible();
    expect(onStart).not.toHaveBeenCalled();
  });

  it("uploads a valid video", async () => {
    const { onStart, user } = setup();
    const video = new File(["data"], "street.mp4", { type: "video/mp4" });

    await user.click(screen.getByRole("radio", { name: "File" }));
    await user.upload(document.querySelector<HTMLInputElement>('input[type="file"]')!, video);
    await user.click(screen.getByRole("button", { name: "Start counting" }));

    expect(onStart).toHaveBeenCalledWith(
      expect.objectContaining({ source: { kind: "upload", file: video } }),
    );
  });

  it("shows Stop and locks the settings while running", async () => {
    const { onStop, user } = setup({ isActive: true });

    expect(screen.getByRole("radio", { name: "Sample" })).toBeDisabled();
    await user.click(screen.getByRole("button", { name: "Stop" }));

    expect(onStop).toHaveBeenCalledOnce();
  });

  it("sends the chosen tracking method and explains it", async () => {
    const { onStart, user } = setup();

    await user.selectOptions(screen.getByLabelText("Tracking method"), "ByteTrack");
    expect(screen.getByText(/Keeps IDs through short hiding/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Start counting" }));

    expect(onStart).toHaveBeenCalledWith(expect.objectContaining({ tracker: "bytetrack" }));
  });

  it("disables Start until the server is ready", () => {
    setup({ canStart: false });

    expect(screen.getByRole("button", { name: "Start counting" })).toBeDisabled();
  });
});
