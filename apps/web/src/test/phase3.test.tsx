import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { vi } from "vitest";
vi.mock("@eshvyn/charts", () => ({
  EChart: () => <div data-testid="chart" />, barOption: () => ({}), rankOption: () => ({}), pieOption: () => ({}),
}));
import { TrackButtons } from "@/components/TrackButtons";
import { HistoryTab } from "@/components/HistoryTab";
import { Dashboard } from "@/pages/Dashboard";

function wrap(ui: React.ReactNode) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter>{ui}</MemoryRouter></QueryClientProvider>);
}

function mockFetch(routes: Record<string, any>) {
  const calls: { url: string; init?: RequestInit }[] = [];
  vi.stubGlobal("fetch", vi.fn(async (url: string, init?: RequestInit) => {
    calls.push({ url, init });
    const key = Object.keys(routes).find((k) => url.startsWith(k));
    const body = key ? routes[key] : { detail: "not found" };
    return new Response(JSON.stringify(body), { status: key ? 200 : 404, headers: { "content-type": "application/json" } });
  }));
  return calls;
}

describe("TrackButtons", () => {
  it("posts the chosen kind for the app", async () => {
    const calls = mockFetch({ "/api/my-apps/7": { ok: true, kind: "competitor" } });
    wrap(<TrackButtons appId={7} kind={null} />);
    fireEvent.click(screen.getByText("Track competitor"));
    await waitFor(() => expect(calls.some((c) => c.url === "/api/my-apps/7" && c.init?.method === "POST")).toBe(true));
    expect(JSON.parse(String(calls.find((c) => c.init?.method === "POST")!.init!.body))).toEqual({ kind: "competitor" });
  });
  it("shows current state and untrack when tracked", () => {
    mockFetch({});
    wrap(<TrackButtons appId={7} kind="own" />);
    expect(screen.getByText("My app")).toBeInTheDocument();
    expect(screen.getByText("Untrack")).toBeInTheDocument();
  });
});

describe("HistoryTab", () => {
  it("explains growth needs more history instead of showing a number", async () => {
    mockFetch({ "/api/apps/5/history": { series: { pk: [{ date: "2026-11-26", rating_count: 10, min_installs: null }] }, changes: [],
      metrics: { pk: { latest: 10, as_of: "2026-11-26", days_of_history: 0, ratings_delta_7d: null, ratings_delta_30d: null } },
      meta: { note: "Daily snapshots", provenance: "observed" } } });
    wrap(<HistoryTab appId="5" />);
    expect(await screen.findByText("needs ≥4 days")).toBeInTheDocument();
    expect(screen.getByText(/No changes observed yet/)).toBeInTheDocument();
  });
});

describe("Dashboard", () => {
  it("shows the empty state with a link to live search", async () => {
    mockFetch({ "/api/dashboard": { apps: [], changes: [], summary: { own: 0, competitors: 0, charting: 0, unread_alerts: 0 }, meta: { note: "Observed only" } } });
    wrap(<Dashboard />);
    expect(await screen.findByText("Nothing tracked yet")).toBeInTheDocument();
    expect(screen.getByText("Live search").getAttribute("href")).toBe("/search");
  });
});
