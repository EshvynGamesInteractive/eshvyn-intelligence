import nav from "./navigation.generated.json";

export type FeatureStatus =
  | "Not Started" | "Researching" | "Implementing" | "Awaiting Data Provider" | "Testing" | "Completed" | "Blocked";

export interface NavItem {
  id: string; group: string; name: string; route: string; implemented: boolean;
  status: FeatureStatus; data_provider: string; note: string;
}
export interface NavGroup { id: string; name: string; items: NavItem[] }

export const NAVIGATION = nav as NavGroup[];
export const ALL_FEATURES: NavItem[] = NAVIGATION.flatMap((g) => g.items);
export const findFeature = (id: string) => ALL_FEATURES.find((f) => f.id === id);
