import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { MemoryRouter } from "react-router-dom";
import { vi } from "vitest";
import { LiveSearch } from "@/components/LiveSearch";

vi.mock("@/lib/auth", () => ({ useAuth: () => ({ user: { role: "member" } }) }));
const result = {
  data: [{ id: 10, name: "Different Display Name", store: "google_play", external_id: "com.example.game", icon_url: "", publisher: { id: 2, name: "My Studio" }, rating: 4.2, rating_count: 10,
           play_installs: { value: 1000, display: "1,000+", provenance: "observed" } }],
  publishers: [{ id: 2, name: "My Studio" }],
  meta: { live: true, store: "google_play", country: "pk", fetched_at: "2026-11-26T10:00:00", warnings: [] },
};

function mount() {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } });
  return render(<QueryClientProvider client={qc}><MemoryRouter><LiveSearch /></MemoryRouter></QueryClientProvider>);
}

afterEach(() => vi.unstubAllGlobals());

it("keeps live results even when their name differs from the studio query and tracks the selected app", async () => {
  const fetch = vi.fn(async (url: string, opts?: RequestInit) => new Response(JSON.stringify(url === "/api/discover" ? result : { ok: true }), { status: 200, headers: { "Content-Type": "application/json" } }));
  vi.stubGlobal("fetch", fetch);
  mount();
  fireEvent.change(screen.getByRole("textbox", { name: "Live store search" }), { target: { value: "My Studio" } });
  fireEvent.click(screen.getByRole("button", { name: "Search live", exact: true }));
  expect(await screen.findByText("Different Display Name")).toBeInTheDocument();
  expect(screen.getByText("1,000+")).toBeInTheDocument();
  expect(JSON.parse(fetch.mock.calls[0][1]?.body as string)).toMatchObject({ query: "My Studio", kind: "auto", country: "pk" });
  fireEvent.click(screen.getByRole("button", { name: "My app", exact: true }));
  await waitFor(() => expect(screen.getByText("Added to My Applications")).toBeInTheDocument());
  expect(fetch.mock.calls.some(([url]) => url === "/api/my-apps/10")).toBe(true);
});

it("shows live request failures instead of a misleading empty result", async () => {
  vi.stubGlobal("fetch", vi.fn(async () => new Response(JSON.stringify({ detail: "Live store unavailable" }), { status: 502, headers: { "Content-Type": "application/json" } })));
  mount();
  fireEvent.change(screen.getByRole("textbox", { name: "Live store search" }), { target: { value: "My Studio" } });
  fireEvent.click(screen.getByRole("button", { name: "Search live", exact: true }));
  expect(await screen.findByText("Live store unavailable")).toBeInTheDocument();
  expect(screen.queryByText("No live results")).not.toBeInTheDocument();
});
