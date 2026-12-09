import { render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { vi } from "vitest";
vi.mock("@eshvyn/charts", () => ({ EChart: () => <div data-testid="chart" />, barOption: () => ({}), rankOption: () => ({}), pieOption: () => ({}) }));
import { AuthProvider } from "@/lib/auth";
import { Watchlists, SavedSearches } from "@/pages/Workspace";
import { RevenueCell, periodDays } from "@/pages/RevenueModel";
import { Stars, ObservedInt } from "@/components/AppCells";
import { InstallWindows } from "@/components/InstallCells";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter><AuthProvider>{ui}</AuthProvider></MemoryRouter></QueryClientProvider>);
}
function mockFetch(routes: Record<string, any>) {
  vi.stubGlobal("fetch", vi.fn(async (url: string) => {
    const key = Object.keys(routes).sort((a, b) => b.length - a.length).find((k) => url.startsWith(k));
    return new Response(JSON.stringify(key ? routes[key] : { detail: "nf" }), { status: key ? 200 : 404, headers: { "content-type": "application/json" } });
  }));
}
const me = (role: string) => ({ id: 1, email: "u@x", name: "U", role, org_id: 1, org_name: "Org" });
const wl = { "/api/watchlists/5": { id: 5, name: "Rivals", apps: [{ id: 9, name: "Game", store: "google_play", rating: 4.1, rating_count: 120, primary_genre: "Puzzle" }] }, "/api/watchlists": [{ id: 5, name: "Rivals", count: 1 }] };

describe("WS-01 viewer controls", () => {
  it("viewer sees watchlists read-only", async () => {
    mockFetch({ "/api/auth/me": me("viewer"), ...wl });
    wrap(<Watchlists />);
    expect(await screen.findByText("Game")).toBeInTheDocument();
    expect(screen.getByTestId("read-only-note")).toBeInTheDocument();
    expect(screen.queryByLabelText("Create watchlist")).toBeNull();
    expect(screen.queryByText("Remove")).toBeNull();
    expect(screen.queryByText("Delete")).toBeNull();
  });
  it("member keeps watchlist controls", async () => {
    mockFetch({ "/api/auth/me": me("member"), ...wl });
    wrap(<Watchlists />);
    expect(await screen.findByText("Remove")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByLabelText("Create watchlist")).toBeInTheDocument());
  });
  it("viewer cannot delete saved searches", async () => {
    mockFetch({ "/api/auth/me": me("viewer"), "/api/saved-searches": [{ id: 1, name: "PK", route: "/apps", query: { is_game: "true" }, created_at: "2026-11-01T00:00:00Z" }] });
    wrap(<SavedSearches />);
    expect(await screen.findByText("PK")).toBeInTheDocument();
    await waitFor(() => expect(screen.getByTestId("read-only-note")).toBeInTheDocument());
    expect(screen.queryByText("Delete")).toBeNull();
  });
});

describe("WS-02 revenue period", () => {
  const ag = { available: true, period_label: "Oct 27 – Nov 26, 2026", revenue_display: "$15.3K – $73.3K" };
  it("reads provider periods", () => {
    expect(periodDays("Oct 27 – Nov 26, 2026")).toBe(30);
    expect(periodDays("Oct 1 – Oct 31, 2026")).toBe(30);
    expect(periodDays("")).toBeNull();
  });
  it("labels an AppGazers band with its own 30-day period, never 7d", () => {
    const { container } = render(<RevenueCell r={{ available: false, reason: "Import your revenue" }} ag={ag} />);
    expect(container.querySelector("[data-revenue-period]")!.getAttribute("data-revenue-period")).toBe("30d");
    expect(screen.getByText(/30d · AppGazers/)).toBeInTheDocument();
    expect(screen.queryByText(/^7d/)).toBeNull();
  });
  it("labels the calibrated model with the requested window", () => {
    const r = { available: true, rpi: 0.1, currency: "USD", basis: "b", confidence: 0.5, last_7d: { value: 1200, low: 900, high: 1500, installs: 12000, complete: false, days_covered: 3 } };
    render(<RevenueCell r={r} ag={ag} />);
    expect(screen.getByText(/7d \(3d so far\) · Eshvyn model/)).toBeInTheDocument();
  });
  it("shows an explicit unavailable reason instead of a number", () => {
    render(<RevenueCell r={{ available: true, last_7d: { value: null, reason: "Needs history" } }} />);
    expect(screen.getByText(/7d: needs history/)).toBeInTheDocument();
  });
});

describe("WS-03 provenance", () => {
  it("tags observed values and keeps unknowns unknown (never 0)", () => {
    const { container } = render(<div><Stars v={4.2} tag /><ObservedInt v={null} /><ObservedInt v={0} /><InstallWindows store="google_play" m={{ last_day: { value: null }, last_7d: { value: null }, last_30d: { value: null } }} /></div>);
    const tags = [...container.querySelectorAll("[data-provenance]")].map((e) => e.getAttribute("data-provenance"));
    expect(tags).toEqual(["observed", "unavailable", "observed", "unavailable"]);
    expect(container.textContent).toContain("— / — / —");
  });
});
