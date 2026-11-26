import { useSearchParams } from "react-router-dom";
import { LiveSearch } from "@/components/LiveSearch";
import { PageHeader } from "@/components/ui";

export function Discovery() {
  const [sp] = useSearchParams();
  return <div className="space-y-4"><PageHeader title="Live App & Publisher Search" subtitle="Find your studio, your apps and competitors directly from the stores" />
    <LiveSearch initialQuery={sp.get("q") || ""} initialStore={sp.get("store") || "google_play"} initialKind={sp.get("kind") || "auto"} autoRun />
  </div>;
}
