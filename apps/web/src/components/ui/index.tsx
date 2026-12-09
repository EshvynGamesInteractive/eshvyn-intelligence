import * as React from "react";
import * as TabsPrimitive from "@radix-ui/react-tabs";
import * as DialogPrimitive from "@radix-ui/react-dialog";
import * as TooltipPrimitive from "@radix-ui/react-tooltip";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { AlertTriangle, Database, Info, X } from "lucide-react";
import { cn } from "@/lib/utils";
import { helpFor } from "@/lib/help";
import type { Metric, Provenance } from "@/lib/api";

// ---------------------------------------------------------------- Button
const buttonVariants = cva(
  "inline-flex items-center justify-center gap-1.5 rounded-lg text-sm font-medium transition-colors disabled:opacity-50 disabled:pointer-events-none focus-visible:outline-2 focus-visible:outline-brand-500 cursor-pointer",
  {
    variants: {
      variant: {
        primary: "bg-brand-700 text-white hover:bg-brand-600",
        secondary: "bg-panel border border-app hover:bg-black/5 dark:hover:bg-white/5",
        ghost: "hover:bg-black/5 dark:hover:bg-white/5",
        danger: "bg-red-600 text-white hover:bg-red-500",
      },
      size: { sm: "h-8 px-2.5", md: "h-9 px-3.5", icon: "h-8 w-8" },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);
export interface ButtonProps extends React.ButtonHTMLAttributes<HTMLButtonElement>, VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}
export const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(({ className, variant, size, asChild, ...p }, ref) => {
  const C: any = asChild ? Slot : "button";
  return <C ref={ref} className={cn(buttonVariants({ variant, size }), className)} {...p} />;
});
Button.displayName = "Button";

// ---------------------------------------------------------------- Card
export function Card({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("panel", className)} {...p} />;
}
/** (i) button: hover, focus or tap to read what a heading means and where its numbers come from. */
export function InfoTip({ text, className }: { text?: React.ReactNode; className?: string }) {
  const [open, setOpen] = React.useState(false);
  if (!text) return null;
  return (
    <TooltipPrimitive.Provider delayDuration={150}>
      <TooltipPrimitive.Root open={open} onOpenChange={setOpen}>
        <TooltipPrimitive.Trigger asChild>
          <button type="button" aria-label="What is this?" onClick={(e) => { e.preventDefault(); e.stopPropagation(); setOpen((o) => !o); }}
            className={cn("inline-flex h-4 w-4 shrink-0 items-center justify-center rounded-full text-muted hover:text-brand-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-brand-600", className)}>
            <Info size={13} />
          </button>
        </TooltipPrimitive.Trigger>
        <TooltipPrimitive.Portal>
          <TooltipPrimitive.Content sideOffset={6} collisionPadding={8} className="z-50 max-w-xs rounded-md bg-gray-900 px-2.5 py-1.5 text-xs font-normal leading-relaxed text-white shadow-lg">
            {text}
            <TooltipPrimitive.Arrow className="fill-gray-900" />
          </TooltipPrimitive.Content>
        </TooltipPrimitive.Portal>
      </TooltipPrimitive.Root>
    </TooltipPrimitive.Provider>
  );
}

const asText = (v: React.ReactNode) => (typeof v === "string" ? v : undefined);

export function CardHeader({ title, subtitle, actions, info }: { title: React.ReactNode; subtitle?: React.ReactNode; actions?: React.ReactNode; info?: React.ReactNode }) {
  const help = info ?? helpFor(title) ?? asText(subtitle);
  return (
    <div className="flex items-start justify-between gap-3 border-b border-app px-4 py-3">
      <div>
        <h3 className="flex items-center gap-1.5 text-sm font-semibold">{title}<InfoTip text={help} /></h3>
        {subtitle && <p className="text-xs text-muted mt-0.5">{subtitle}</p>}
      </div>
      {actions && <div className="flex items-center gap-2">{actions}</div>}
    </div>
  );
}

// ---------------------------------------------------------------- Inputs
export const Input = React.forwardRef<HTMLInputElement, React.InputHTMLAttributes<HTMLInputElement>>(({ className, ...p }, ref) => (
  <input ref={ref} className={cn("h-9 w-full rounded-lg border border-app bg-panel px-3 text-sm outline-none focus:border-brand-500 focus:ring-2 focus:ring-brand-500/20", className)} {...p} />
));
Input.displayName = "Input";

export function Select({ className, children, ...p }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select className={cn("h-9 rounded-lg border border-app bg-panel px-2.5 text-sm outline-none focus:border-brand-500", className)} {...p}>
      {children}
    </select>
  );
}

export function Field({ label, children, className }: { label: string; children: React.ReactNode; className?: string }) {
  return (
    <label className={cn("flex flex-col gap-1 text-xs font-medium text-muted", className)}>
      {label}
      {children}
    </label>
  );
}

// ---------------------------------------------------------------- Badge
const badgeTones: Record<string, string> = {
  gray: "bg-gray-100 text-gray-700 dark:bg-white/10 dark:text-gray-300",
  green: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300",
  amber: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300",
  red: "bg-red-100 text-red-700 dark:bg-red-500/15 dark:text-red-300",
  blue: "bg-sky-100 text-sky-800 dark:bg-sky-500/15 dark:text-sky-300",
  teal: "bg-brand-100 text-brand-900 dark:bg-brand-500/15 dark:text-brand-100",
  violet: "bg-violet-100 text-violet-800 dark:bg-violet-500/15 dark:text-violet-300",
};
export function Badge({ tone = "gray", className, ...p }: React.HTMLAttributes<HTMLSpanElement> & { tone?: keyof typeof badgeTones | string }) {
  return <span className={cn("inline-flex items-center gap-1 rounded-md px-1.5 py-0.5 text-[11px] font-medium", badgeTones[tone] ?? badgeTones.gray, className)} {...p} />;
}

const PROV: Record<Provenance, { label: string; tone: string }> = {
  observed: { label: "Observed", tone: "green" },
  estimated: { label: "Estimated", tone: "blue" },
  first_party: { label: "First-party", tone: "violet" },
  licensed: { label: "Licensed", tone: "teal" },
  synthetic_demo: { label: "Synthetic demo", tone: "amber" },
  unavailable: { label: "Unavailable", tone: "gray" },
};
export function ProvenanceBadge({ p }: { p: Provenance }) {
  const x = PROV[p] ?? PROV.unavailable;
  return <Badge tone={x.tone}>{x.label}</Badge>;
}

const TAG: Record<Provenance, { short: string; cls: string }> = {
  observed: { short: "OBS", cls: "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/15 dark:text-emerald-300" },
  estimated: { short: "EST", cls: "bg-sky-100 text-sky-800 dark:bg-sky-500/15 dark:text-sky-300" },
  first_party: { short: "1P", cls: "bg-violet-100 text-violet-800 dark:bg-violet-500/15 dark:text-violet-300" },
  licensed: { short: "LIC", cls: "bg-brand-100 text-brand-900 dark:bg-brand-500/15 dark:text-brand-100" },
  synthetic_demo: { short: "DEMO", cls: "bg-amber-100 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300" },
  unavailable: { short: "N/A", cls: "bg-gray-100 text-gray-700 dark:bg-white/10 dark:text-gray-300" },
};
/** Compact per-number source tag (OBS / EST / LIC / 1P / N/A) for dense tables. */
export function SourceTag({ p, className }: { p: Provenance; className?: string }) {
  const x = TAG[p] ?? TAG.unavailable;
  return <span data-provenance={p} title={PROV[p]?.label ?? "Unavailable"} aria-label={`Source: ${PROV[p]?.label ?? "Unavailable"}`}
    className={cn("ml-1 inline-block rounded px-1 align-middle text-[9px] font-semibold leading-[14px]", x.cls, className)}>{x.short}</span>;
}

export function MetricValue({ m, format = (v: any) => String(v) }: { m: Metric<any>; format?: (v: any) => string }) {
  if (m.value === null || m.value === undefined)
    return (
      <Tip content={m.reason ?? "Insufficient data"}>
        <span className="text-xs text-muted italic">Insufficient data</span>
      </Tip>
    );
  return <span>{format(m.value)}</span>;
}

export const STATUS_TONE: Record<string, string> = {
  Completed: "green", Testing: "blue", Implementing: "teal", Researching: "violet",
  "Awaiting Data Provider": "amber", "Not Started": "gray", Blocked: "red",
  succeeded: "green", running: "blue", queued: "gray", failed: "red", partial: "amber",
  active: "green", awaiting_provider: "amber", disabled: "gray", error: "red",
};
export function StatusBadge({ s }: { s: string }) {
  return <Badge tone={STATUS_TONE[s] ?? "gray"}>{s.replace(/_/g, " ")}</Badge>;
}

// ---------------------------------------------------------------- feedback states
export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("skeleton h-4", className)} />;
}
export function TableSkeleton({ rows = 8 }: { rows?: number }) {
  return (
    <div className="space-y-2 p-4">
      {Array.from({ length: rows }).map((_, i) => <Skeleton key={i} className="h-7" />)}
    </div>
  );
}
export function EmptyState({ title, children, icon }: { title: string; children?: React.ReactNode; icon?: React.ReactNode }) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-6 py-14 text-center">
      <div className="rounded-full bg-brand-50 p-3 text-brand-700 dark:bg-brand-500/10">{icon ?? <Database size={20} />}</div>
      <p className="text-sm font-semibold">{title}</p>
      {children && <div className="max-w-md text-sm text-muted">{children}</div>}
    </div>
  );
}
export function ErrorState({ error, onRetry }: { error: unknown; onRetry?: () => void }) {
  return (
    <div className="flex items-center gap-3 rounded-lg border border-red-300 bg-red-50 p-4 text-sm text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-300">
      <AlertTriangle size={18} />
      <span className="flex-1">{error instanceof Error ? error.message : "Something went wrong"}</span>
      {onRetry && <Button size="sm" onClick={onRetry}>Retry</Button>}
    </div>
  );
}
export function Notice({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex gap-2 rounded-lg border border-sky-200 bg-sky-50 px-3 py-2 text-xs text-sky-900 dark:border-sky-500/30 dark:bg-sky-500/10 dark:text-sky-200">
      <Info size={14} className="mt-0.5 shrink-0" />
      <div>{children}</div>
    </div>
  );
}

// ---------------------------------------------------------------- Tooltip
export function Tip({ content, children }: { content: React.ReactNode; children: React.ReactNode }) {
  return (
    <TooltipPrimitive.Provider delayDuration={200}>
      <TooltipPrimitive.Root>
        <TooltipPrimitive.Trigger asChild>{children}</TooltipPrimitive.Trigger>
        <TooltipPrimitive.Portal>
          <TooltipPrimitive.Content sideOffset={4} className="z-50 max-w-xs rounded-md bg-gray-900 px-2 py-1 text-xs text-white shadow">
            {content}
          </TooltipPrimitive.Content>
        </TooltipPrimitive.Portal>
      </TooltipPrimitive.Root>
    </TooltipPrimitive.Provider>
  );
}

// ---------------------------------------------------------------- Tabs
export const Tabs = TabsPrimitive.Root;
export function TabsList({ className, ...p }: React.ComponentProps<typeof TabsPrimitive.List>) {
  return <TabsPrimitive.List className={cn("flex gap-1 border-b border-app", className)} {...p} />;
}
export function TabsTrigger({ className, ...p }: React.ComponentProps<typeof TabsPrimitive.Trigger>) {
  return (
    <TabsPrimitive.Trigger
      className={cn("-mb-px border-b-2 border-transparent px-3 py-2 text-sm text-muted hover:text-current data-[state=active]:border-brand-600 data-[state=active]:font-medium data-[state=active]:text-current cursor-pointer", className)}
      {...p}
    />
  );
}
export const TabsContent = TabsPrimitive.Content;

// ---------------------------------------------------------------- Dialog
export function Dialog({ open, onOpenChange, title, children, className }: {
  open: boolean; onOpenChange: (o: boolean) => void; title: string; children: React.ReactNode; className?: string;
}) {
  return (
    <DialogPrimitive.Root open={open} onOpenChange={onOpenChange}>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/40" />
        <DialogPrimitive.Content className={cn("panel fixed left-1/2 top-[15%] z-50 w-[min(92vw,520px)] -translate-x-1/2 p-0 shadow-xl", className)}>
          <div className="flex items-center justify-between border-b border-app px-4 py-3">
            <DialogPrimitive.Title className="text-sm font-semibold">{title}</DialogPrimitive.Title>
            <DialogPrimitive.Close className="rounded p-1 hover:bg-black/5 dark:hover:bg-white/10" aria-label="Close"><X size={16} /></DialogPrimitive.Close>
          </div>
          <DialogPrimitive.Description className="sr-only">{title}</DialogPrimitive.Description>
          <div className="p-4">{children}</div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  );
}

// ---------------------------------------------------------------- KPI
export function Kpi({ label, value, hint, provenance, info }: { label: string; value: React.ReactNode; hint?: React.ReactNode; provenance?: Provenance; info?: React.ReactNode }) {
  const help = info ?? helpFor(label) ?? asText(hint);
  return (
    <Card className="p-4">
      <div className="flex items-center justify-between gap-2">
        <span className="flex items-center gap-1 text-xs font-medium text-muted">{label}<InfoTip text={help} /></span>
        {provenance && <ProvenanceBadge p={provenance} />}
      </div>
      <div className="mt-1.5 text-2xl font-semibold tracking-tight">{value}</div>
      {hint && <div className="mt-1 text-xs text-muted">{hint}</div>}
    </Card>
  );
}

export function PageHeader({ title, subtitle, actions, info }: { title: string; subtitle?: React.ReactNode; actions?: React.ReactNode; info?: React.ReactNode }) {
  const help = info ?? helpFor(title) ?? asText(subtitle);
  return (
    <div className="mb-4 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="flex items-center gap-2 text-xl font-semibold tracking-tight">{title}<InfoTip text={help} className="h-5 w-5" /></h1>
        {subtitle && <p className="mt-0.5 text-sm text-muted">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}

export function AppIcon({ src, name, size = 36 }: { src?: string; name: string; size?: number }) {
  return src ? (
    <img src={src} alt="" width={size} height={size} loading="lazy" className="shrink-0 rounded-[22%] border border-app bg-white object-cover" style={{ width: size, height: size }} />
  ) : (
    <div className="flex shrink-0 items-center justify-center rounded-[22%] bg-brand-100 text-xs font-bold text-brand-900" style={{ width: size, height: size }}>
      {name.slice(0, 2).toUpperCase()}
    </div>
  );
}
