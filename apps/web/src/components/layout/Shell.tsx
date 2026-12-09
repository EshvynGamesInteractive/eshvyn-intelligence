import { useEffect, useMemo, useState } from "react";
import { Link, NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { Command } from "cmdk";
import { useQuery } from "@tanstack/react-query";
import {
  Bell, ChevronDown, ChevronRight, LogOut, Moon, PanelLeftClose, PanelLeftOpen, Search, Settings, Sun,
} from "lucide-react";
import { NAVIGATION } from "@eshvyn/shared";
import { useUi } from "@/lib/store";
import { useAuth } from "@/lib/auth";
import { api, type AppRow, type Paged } from "@/lib/api";
import { cn } from "@/lib/utils";
import { AppIcon, StatusBadge } from "@/components/ui";
import { FetchDataButton } from "./FetchDataButton";

function Sidebar() {
  const { sidebarCollapsed, openGroups, toggleGroup } = useUi();
  const { isAdmin } = useAuth();
  const groups = NAVIGATION.filter((g) => isAdmin || g.id !== "administration");
  return (
    <aside className={cn("flex h-full shrink-0 flex-col border-r border-app bg-panel transition-[width] print:hidden", sidebarCollapsed ? "w-14" : "w-64")}>
      <Link to="/" className="flex h-14 items-center gap-2 border-b border-app px-3.5">
        <img src={`${import.meta.env.BASE_URL}favicon.svg`} alt="" className="h-7 w-7" />
        {!sidebarCollapsed && (
          <div className="leading-tight">
            <div className="text-sm font-semibold">Eshvyn</div>
            <div className="text-[10px] font-medium uppercase tracking-wider text-brand-700 dark:text-brand-500">Intelligence</div>
          </div>
        )}
      </Link>
      <nav className="flex-1 overflow-y-auto px-2 py-2 text-[13px]" aria-label="Main">
        {groups.map((g) => {
          const open = openGroups[g.id] ?? false;
          const live = g.items.filter((i) => i.implemented).length;
          if (sidebarCollapsed) return null;
          return (
            <div key={g.id} className="mb-0.5">
              <button onClick={() => toggleGroup(g.id)} className="flex w-full items-center gap-1 rounded-md px-2 py-1.5 text-left text-[11px] font-semibold uppercase tracking-wide text-muted hover:bg-black/5 dark:hover:bg-white/5 cursor-pointer" aria-expanded={open}>
                {open ? <ChevronDown size={12} /> : <ChevronRight size={12} />}
                <span className="flex-1">{g.name}</span>
                <span className="text-[10px] font-normal normal-case">{live}/{g.items.length}</span>
              </button>
              {open && (
                <ul className="mb-1 ml-2 border-l border-app pl-1.5">
                  {g.items.map((item) => (
                    <li key={item.id}>
                      {item.route.startsWith("http") ? (
                        <a href={item.route} target="_blank" rel="noreferrer" className="flex items-center gap-1.5 rounded-md px-2 py-1 hover:bg-black/5 dark:hover:bg-white/5">
                          <span className="h-1.5 w-1.5 rounded-full bg-emerald-500" />{item.name} ↗
                        </a>
                      ) : (
                        <NavLink to={item.route} end className={({ isActive }) => cn("flex items-center gap-1.5 rounded-md px-2 py-1 hover:bg-black/5 dark:hover:bg-white/5", isActive && item.implemented && "bg-brand-50 font-medium text-brand-900 dark:bg-brand-500/10 dark:text-brand-100", !item.implemented && "text-muted")}>
                          <span className={cn("h-1.5 w-1.5 shrink-0 rounded-full", item.implemented ? "bg-emerald-500" : item.status === "Blocked" ? "bg-red-400" : item.status === "Awaiting Data Provider" ? "bg-amber-400" : "bg-gray-300 dark:bg-gray-600")} />
                          <span className="truncate">{item.name}</span>
                        </NavLink>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </div>
          );
        })}
      </nav>
      {!sidebarCollapsed && (
        <div className="border-t border-app px-3 py-2 text-[10px] text-muted">
          <span className="mr-2"><span className="mr-1 inline-block h-1.5 w-1.5 rounded-full bg-emerald-500" />live</span>
          <span className="mr-2"><span className="mr-1 inline-block h-1.5 w-1.5 rounded-full bg-amber-400" />awaiting data</span>
          <span><span className="mr-1 inline-block h-1.5 w-1.5 rounded-full bg-gray-300" />planned</span>
        </div>
      )}
    </aside>
  );
}

// Path segments that aren't pages of their own, or need a proper label.
const CRUMB: Record<string, { label: string; to?: string }> = {
  "app-intel": { label: "App Intelligence", to: "/apps" },
  "publisher-intel": { label: "Publisher Intelligence", to: "/publishers" },
  aso: { label: "ASO" },
  "keyword-downloads": { label: "Keyword downloads" },
  "search-ads": { label: "Search ads" },
  "sdk-intelligence": { label: "SDK Intelligence" },
  "revenue-per-download": { label: "Revenue per download" },
};

function Breadcrumbs() {
  const loc = useLocation();
  const parts = loc.pathname.split("/").filter(Boolean);
  return (
    <div className="flex items-center gap-1 text-xs text-muted">
      <Link to="/" className="hover:underline">Home</Link>
      {parts.map((p, i) => (
        <span key={i} className="flex items-center gap-1">
          <ChevronRight size={12} />
          <Link to={CRUMB[p]?.to ?? "/" + parts.slice(0, i + 1).join("/")} className="capitalize hover:underline">{CRUMB[p]?.label ?? decodeURIComponent(p).replace(/[-.]/g, " ")}</Link>
        </span>
      ))}
    </div>
  );
}

function CommandPalette({ open, setOpen }: { open: boolean; setOpen: (o: boolean) => void }) {
  const [q, setQ] = useState("");
  const nav = useNavigate();
  const { data } = useQuery({
    queryKey: ["cmd-search", q],
    queryFn: () => api<Paged<AppRow>>("/apps", { params: { q, page_size: 8 } }),
    enabled: open && q.length >= 2,
  });
  const publishers = useQuery({ queryKey: ["cmd-publishers", q], queryFn: () => api("/publishers", { params: { q, page_size: 5 } }), enabled: open && q.length >= 2 });
  const features = useMemo(() => NAVIGATION.flatMap((g) => g.items).filter((i) => !i.route.startsWith("http")), []);
  const go = (path: string) => { setOpen(false); setQ(""); nav(path); };
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 bg-black/40" onClick={() => setOpen(false)}>
      <Command label="Global search" shouldFilter={false} className="panel mx-auto mt-[12vh] w-[min(92vw,620px)] overflow-hidden shadow-2xl" onClick={(e) => e.stopPropagation()}>
        <div className="flex items-center gap-2 border-b border-app px-3">
          <Search size={16} className="text-muted" />
          <Command.Input autoFocus value={q} onValueChange={setQ} placeholder="Search apps, publishers, or pages…" className="h-12 flex-1 bg-transparent text-sm outline-none" />
          <kbd className="rounded border border-app px-1.5 text-[10px] text-muted">ESC</kbd>
        </div>
        <Command.List className="max-h-[60vh] overflow-y-auto p-2 text-sm">
          {q.trim().length >= 2 && <Command.Group heading="Live store search">
            <Command.Item value="live-store-search" onSelect={() => go(`/search?q=${encodeURIComponent(q.trim())}`)} className="cursor-pointer rounded-md px-3 py-3 font-medium text-brand-700 aria-selected:bg-brand-50">Search “{q}” live on Google Play →</Command.Item>
            <Command.Item value="live-apple-search" onSelect={() => go(`/search?store=ios&q=${encodeURIComponent(q.trim())}`)} className="cursor-pointer rounded-md px-3 py-2 text-brand-700 aria-selected:bg-brand-50">Search Apple App Store →</Command.Item>
          </Command.Group>}
          {(publishers.data?.data ?? []).length > 0 && <Command.Group heading="Collected publishers">{publishers.data.data.map((p: any) => <Command.Item key={p.id} value={`publisher-${p.id}`} onSelect={() => go(`/publishers/${p.id}`)} className="cursor-pointer rounded-md px-3 py-2 aria-selected:bg-brand-50">{p.name}</Command.Item>)}</Command.Group>}
          <Command.Empty className="p-4 text-center text-muted">No results.</Command.Empty>
          {data && data.data.length > 0 && (
            <Command.Group heading="Collected apps" className="text-xs text-muted [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1">
              {data.data.map((a) => (
                <Command.Item key={a.id} value={`app-${a.id}`} onSelect={() => go(`/apps/${a.id}`)} className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-[13px] text-current aria-selected:bg-brand-50 dark:aria-selected:bg-brand-500/10">
                  <AppIcon src={a.icon_url} name={a.name} size={22} />
                  <span className="flex-1 truncate">{a.name}</span>
                  <span className="text-xs text-muted">{a.publisher?.name}</span>
                </Command.Item>
              ))}
            </Command.Group>
          )}
          <Command.Group heading="Pages" className="text-xs text-muted [&_[cmdk-group-heading]]:px-2 [&_[cmdk-group-heading]]:py-1">
            {features.filter((f) => !q || f.name.toLowerCase().includes(q.toLowerCase())).slice(0, 12).map((f) => (
              <Command.Item key={f.id} value={f.id} onSelect={() => go(f.route)} className="flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-[13px] text-current aria-selected:bg-brand-50 dark:aria-selected:bg-brand-500/10">
                <span className="flex-1">{f.name} <span className="text-xs text-muted">· {f.group}</span></span>
                <StatusBadge s={f.status} />
              </Command.Item>
            ))}
          </Command.Group>
        </Command.List>
      </Command>
    </div>
  );
}

function Notifications() {
  const [open, setOpen] = useState(false);
  const { data } = useQuery({ queryKey: ["notifications"], queryFn: () => api("/alerts/notifications"), refetchInterval: 60000 });
  const unread = data?.meta.unread ?? 0;
  return (
    <div className="relative">
      <button onClick={() => setOpen(!open)} className="relative rounded-lg p-2 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer" aria-label={`Notifications (${unread} unread)`}>
        <Bell size={16} />
        {unread > 0 && <span className="absolute -right-0.5 -top-0.5 min-w-4 rounded-full bg-red-600 px-1 text-[10px] font-semibold leading-4 text-white">{unread > 99 ? "99+" : unread}</span>}
      </button>
      {open && (
        <div className="panel absolute right-0 top-10 z-40 w-96 p-2 shadow-xl">
          <div className="px-2 py-1 text-xs font-semibold">Alerts</div>
          {(data?.data ?? []).slice(0, 8).map((n: any) => (
            <Link key={n.id} to={n.app_id ? `/apps/${n.app_id}` : "/alerts"} onClick={() => setOpen(false)} className={`block rounded px-2 py-1.5 text-xs hover:bg-black/5 dark:hover:bg-white/5 ${n.read ? "text-muted" : ""}`}>
              {!n.read && <span className="mr-1 inline-block h-1.5 w-1.5 rounded-full bg-brand-600" />}{n.title}
            </Link>
          ))}
          {data && !data.data.length && <div className="px-2 py-3 text-xs text-muted">No alerts yet. Create rules on the Alerts page.</div>}
          <Link to="/alerts" onClick={() => setOpen(false)} className="block px-2 pt-2 text-xs text-brand-700 hover:underline">All alerts & rules →</Link>
        </div>
      )}
    </div>
  );
}

export function Shell() {
  const { theme, toggleTheme, sidebarCollapsed, toggleSidebar } = useUi();
  const { user, logout } = useAuth();
  const [cmd, setCmd] = useState(false);
  const nav = useNavigate();

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
  }, [theme]);
  useEffect(() => {
    const h = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") { e.preventDefault(); setCmd((o) => !o); }
      if (e.key === "Escape") setCmd(false);
    };
    window.addEventListener("keydown", h);
    return () => window.removeEventListener("keydown", h);
  }, []);

  return (
    <div className="flex h-full print:block print:h-auto">
      <Sidebar />
      <div className="flex min-w-0 flex-1 flex-col print:block">
        <header className="flex h-14 shrink-0 items-center gap-3 border-b border-app bg-panel px-3 print:hidden">
          <button onClick={toggleSidebar} className="rounded-lg p-2 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer" aria-label="Toggle sidebar">
            {sidebarCollapsed ? <PanelLeftOpen size={16} /> : <PanelLeftClose size={16} />}
          </button>
          <Breadcrumbs />
          <div className="ml-auto" />
          <FetchDataButton />
          <button onClick={() => setCmd(true)} className="flex h-9 w-56 shrink-0 items-center gap-2 whitespace-nowrap rounded-lg border border-app bg-app px-3 text-sm text-muted hover:border-brand-500 cursor-pointer">
            <Search size={14} /> <span className="hidden flex-1 truncate text-left lg:inline">Search apps & studios</span><span className="flex-1 text-left lg:hidden">Search</span>
            <kbd className="rounded border border-app px-1 text-[10px]">⌘K</kbd>
          </button>
          <Notifications />
          <button onClick={toggleTheme} className="rounded-lg p-2 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer" aria-label="Toggle theme">
            {theme === "dark" ? <Sun size={16} /> : <Moon size={16} />}
          </button>
          <Link to="/settings" className="rounded-lg p-2 hover:bg-black/5 dark:hover:bg-white/10" aria-label="Settings"><Settings size={16} /></Link>
          <div className="hidden text-right text-xs leading-tight md:block">
            <div className="font-medium">{user?.name || user?.email}</div>
            <div className="text-muted">{user?.org_name} · {user?.role}</div>
          </div>
          <button onClick={async () => { await logout(); nav("/login"); }} className="rounded-lg p-2 hover:bg-black/5 dark:hover:bg-white/10 cursor-pointer" aria-label="Sign out"><LogOut size={16} /></button>
        </header>
        <main className="min-h-0 flex-1 overflow-y-auto p-5 print:overflow-visible print:p-0">
          <Outlet />
        </main>
        <footer className="border-t border-app bg-panel px-5 py-1.5 text-[11px] text-muted print:hidden">
          Eshvyn Intelligence · internal build for Eshvyn Games · every metric is labelled Observed, Estimated, First-party, Licensed, Synthetic demo or Unavailable
        </footer>
      </div>
      <CommandPalette open={cmd} setOpen={setCmd} />
    </div>
  );
}
