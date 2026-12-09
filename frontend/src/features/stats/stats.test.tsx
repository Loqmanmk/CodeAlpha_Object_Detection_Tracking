import { act, render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import { eventFixture, statsFixture } from "../../test/fixtures";
import { CountsChart } from "./CountsChart";
import { CrossingAnnouncer, MIN_ANNOUNCE_INTERVAL_MS } from "./CrossingAnnouncer";
import { RecentCrossings } from "./RecentCrossings";
import { TallyReadout } from "./TallyReadout";
import { ZoneStats } from "./ZoneStats";

describe("TallyReadout", () => {
  it("shows in, out and live figures", () => {
    render(<TallyReadout stats={statsFixture({ in: 12, out: 3 })} loading={false} />);

    const readout = screen.getByRole("region", { name: "Counts" });
    expect(readout).toHaveTextContent("In12");
    expect(readout).toHaveTextContent("Out3");
    expect(readout).toHaveTextContent("In view2");
    expect(readout).toHaveTextContent("Frames per second7.5");
  });

  it("starts at zero with no session", () => {
    render(<TallyReadout stats={null} loading={false} />);

    expect(screen.getByRole("region", { name: "Counts" })).toHaveTextContent("In0");
  });
});

describe("CountsChart", () => {
  const history = [
    { t: 0, in: 0, out: 0 },
    { t: 1, in: 0, out: 0 },
    { t: 2, in: 1, out: 0 },
    { t: 3, in: 1, out: 2 },
  ];

  it("explains what will appear when there is no data", () => {
    render(<CountsChart history={[]} hasSession={false} />);

    expect(screen.getByText(/running totals will draw here/)).toBeVisible();
    expect(screen.getByRole("button", { name: "Show as table" })).toBeDisabled();
  });

  it("offers a table with the moments counts changed", async () => {
    const user = userEvent.setup();
    render(<CountsChart history={history} hasSession />);

    await user.click(screen.getByRole("button", { name: "Show as table" }));

    const rows = screen.getAllByRole("row").slice(1); // skip header
    expect(rows.map((row) => row.textContent)).toEqual(["0:0000", "0:0210", "0:0312"]);
    expect(screen.getByRole("button", { name: "Show as chart" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
  });

  it("has a legend naming both series", () => {
    render(<CountsChart history={history} hasSession />);

    const legend = screen.getByRole("list", { name: "Legend" });
    expect(legend).toHaveTextContent("In");
    expect(legend).toHaveTextContent("Out");
  });
});

describe("RecentCrossings", () => {
  it("invites action when empty and disables the download", () => {
    render(<RecentCrossings events={[]} csvUrl={null} />);

    expect(screen.getByText(/Each crossing shows up here/)).toBeVisible();
    expect(screen.queryByRole("link", { name: /Download CSV/ })).not.toBeInTheDocument();
  });

  it("lists crossings and links the CSV export", () => {
    render(
      <RecentCrossings
        events={[eventFixture({ track_id: 7, class_name: "person", direction: "in" })]}
        csvUrl="/api/v1/sessions/abc/events.csv"
      />,
    );

    expect(screen.getByRole("listitem")).toHaveTextContent("Person #7 went in0:42");
    expect(screen.getByRole("link", { name: /Download CSV/ })).toHaveAttribute(
      "href",
      "/api/v1/sessions/abc/events.csv",
    );
  });
});

describe("CrossingAnnouncer", () => {
  it("announces new crossings at most every two seconds", () => {
    vi.useFakeTimers();
    const stats = statsFixture({ out: 1 });
    const { rerender } = render(<CrossingAnnouncer latest={eventFixture()} stats={stats} />);
    act(() => {
      vi.advanceTimersByTime(0);
    });
    const live = document.querySelector('[aria-live="polite"]')!;
    expect(live).toHaveTextContent("Car went out. In 0, out 1.");

    rerender(
      <CrossingAnnouncer
        latest={eventFixture({ track_id: 13, direction: "in" })}
        stats={statsFixture({ in: 1, out: 1 })}
      />,
    );
    act(() => {
      vi.advanceTimersByTime(MIN_ANNOUNCE_INTERVAL_MS - 100);
    });
    expect(live).toHaveTextContent("Car went out.");
    act(() => {
      vi.advanceTimersByTime(100);
    });
    expect(live).toHaveTextContent("Car went in. In 1, out 1.");
    vi.useRealTimers();
  });
});

describe("ZoneStats", () => {
  it("is hidden when the server measures no zones", () => {
    const { container } = render(<ZoneStats zones={[]} />);

    expect(container).toBeEmptyDOMElement();
  });

  it("shows who is inside and how long visits last", () => {
    render(
      <ZoneStats
        zones={[
          {
            zone_id: "parking_lot",
            inside: 2,
            visits: 5,
            avg_dwell_s: 4.25,
            max_dwell_s: 12,
          },
        ]}
      />,
    );

    const zone = screen.getByRole("listitem");
    expect(screen.getByRole("heading", { name: "Time in zones" })).toBeVisible();
    expect(zone).toHaveTextContent("Parking lot");
    expect(zone).toHaveTextContent("Inside now2");
    expect(zone).toHaveTextContent("Visits5");
    expect(zone).toHaveTextContent("Average4.3 s");
    expect(zone).toHaveTextContent("Longest12.0 s");
  });
});
