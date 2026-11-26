import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { MetricValue, ProvenanceBadge, StatusBadge } from "@/components/ui";
import { RankDelta, PlayInstallsCell } from "@/components/AppCells";
import { qs } from "@/lib/api";
import { ALL_FEATURES, NAVIGATION } from "@eshvyn/shared";

describe("provenance & honesty", () => {
  it("renders 'Insufficient data' instead of a number when value is null", () => {
    render(<MetricValue m={{ value: null, provenance: "unavailable", reason: "Insufficient data" }} />);
    expect(screen.getByText("Insufficient data")).toBeInTheDocument();
  });
  it("labels provenance", () => {
    render(<ProvenanceBadge p="observed" />);
    expect(screen.getByText("Observed")).toBeInTheDocument();
  });
  it("shows status badges", () => {
    render(<StatusBadge s="Awaiting Data Provider" />);
    expect(screen.getByText("Awaiting Data Provider")).toBeInTheDocument();
  });
});

describe("rank delta", () => {
  it("shows gains, losses and new entries", () => {
    const { rerender } = render(<MemoryRouter><RankDelta change={5} /></MemoryRouter>);
    expect(screen.getByText("5")).toBeInTheDocument();
    rerender(<MemoryRouter><RankDelta isNew /></MemoryRouter>);
    expect(screen.getByText("New")).toBeInTheDocument();
  });
});

describe("api helpers & navigation", () => {
  it("serialises query params, skipping empties and repeating arrays", () => {
    expect(qs({ a: 1, b: "", c: ["x", "y"], d: undefined })).toBe("?a=1&c=x&c=y");
  });
  it("every implemented nav item has a route and every planned item a status page", () => {
    expect(NAVIGATION.length).toBeGreaterThan(15);
    for (const f of ALL_FEATURES) {
      expect(f.route).toBeTruthy();
      if (!f.implemented) expect(f.route.startsWith("/feature/")).toBe(true);
    }
  });
});


describe("Google Play install brackets", () => {
  it("shows the observed lower bound without an estimate badge", () => {
    const { rerender } = render(<PlayInstallsCell m={{ value: 100000, display: "100,000+", provenance: "observed" }} />);
    expect(screen.getByText("100,000+")).toBeInTheDocument();
    expect(screen.queryByText("EST")).not.toBeInTheDocument();
    rerender(<PlayInstallsCell m={{ value: null, provenance: "unavailable" }} />);
    expect(screen.getByText("Refresh details")).toBeInTheDocument();
  });
});
