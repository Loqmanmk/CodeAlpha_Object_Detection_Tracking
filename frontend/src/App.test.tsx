import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { App } from "./App";
import { ToastProvider } from "./components/ui/Toast";

function renderApp() {
  return render(
    <ToastProvider>
      <App />
    </ToastProvider>,
  );
}

function health(modelLoaded: boolean): Response {
  return new Response(
    JSON.stringify({ status: "ok", model_loaded: modelLoaded, device: "cpu", version: "0.1.0" }),
    { status: 200, headers: { "Content-Type": "application/json" } },
  );
}

describe("App", () => {
  it("is ready to start once the model is loaded", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(health(true));
    renderApp();

    expect(await screen.findByText("Ready")).toBeVisible();
    expect(screen.getByRole("button", { name: "Start counting" })).toBeEnabled();
    expect(screen.getByRole("heading", { level: 1, name: "Line counter" })).toBeVisible();
  });

  it("waits for the model before allowing a start", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(health(false));
    renderApp();

    expect(await screen.findByText("Loading model")).toBeVisible();
    expect(screen.getAllByText("Getting the detector ready").length).toBeGreaterThan(0);
    expect(screen.getByRole("button", { name: "Start counting" })).toBeDisabled();
  });

  it("explains when the server can't be reached and offers a retry", async () => {
    const fetchMock = vi
      .spyOn(globalThis, "fetch")
      .mockRejectedValueOnce(new TypeError("Failed to fetch"))
      .mockResolvedValue(health(true));
    const user = userEvent.setup();
    renderApp();

    expect(await screen.findByText("Can't reach the server")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Try again" }));

    expect(await screen.findByText("Ready")).toBeVisible();
    expect(fetchMock).toHaveBeenCalledTimes(2);
  });

  it("toggles and remembers the theme", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(health(true));
    const user = userEvent.setup();
    renderApp();

    await user.click(screen.getByRole("button", { name: "Use dark theme" }));

    expect(document.documentElement).toHaveClass("dark");
    expect(localStorage.getItem("theme")).toBe("dark");
    expect(screen.getByRole("button", { name: "Use light theme" })).toBeVisible();
  });
});
