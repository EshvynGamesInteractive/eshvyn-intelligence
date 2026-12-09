import { create } from "zustand";
import { persist } from "zustand/middleware";

interface UiState {
  theme: "light" | "dark";
  sidebarCollapsed: boolean;
  openGroups: Record<string, boolean>;
  compare: number[];
  toggleTheme: () => void;
  toggleSidebar: () => void;
  toggleGroup: (id: string) => void;
  setCompare: (ids: number[]) => void;
}

export const useUi = create<UiState>()(
  persist(
    (set) => ({
      theme: "dark",
      sidebarCollapsed: false,
      openGroups: { workspace: true, "app-intelligence": true, "pakistan-games": true },
      compare: [],
      toggleTheme: () => set((s) => ({ theme: s.theme === "light" ? "dark" : "light" })),
      toggleSidebar: () => set((s) => ({ sidebarCollapsed: !s.sidebarCollapsed })),
      toggleGroup: (id) => set((s) => ({ openGroups: { ...s.openGroups, [id]: !s.openGroups[id] } })),
      setCompare: (ids) => set({ compare: ids.slice(0, 6) }),
    }),
    {
      name: "eshvyn-ui",
      // v1: dark became the default; switch everyone to dark once, later toggles are kept.
      version: 1,
      migrate: (state, version) => (version < 1 ? { ...(state as UiState), theme: "dark" } : state) as UiState,
    },
  ),
);
