import { useEffect, useRef } from "react";
import * as echarts from "echarts/core";
import { BarChart, LineChart, PieChart, TreemapChart, ScatterChart, HeatmapChart } from "echarts/charts";
import {
  DataZoomComponent, GridComponent, LegendComponent, MarkLineComponent, TooltipComponent, VisualMapComponent, TitleComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";

echarts.use([BarChart, LineChart, PieChart, TreemapChart, ScatterChart, HeatmapChart, DataZoomComponent, GridComponent,
  LegendComponent, MarkLineComponent, TooltipComponent, VisualMapComponent, TitleComponent, CanvasRenderer]);

export const PALETTE = ["#0d9488", "#f59e0b", "#6366f1", "#ef4444", "#0ea5e9", "#84cc16", "#d946ef", "#64748b"];

/** Thin, theme-aware ECharts wrapper used by every Eshvyn chart. */
export function EChart({ option, height = 300, dark = false, className }: {
  option: echarts.EChartsCoreOption; height?: number; dark?: boolean; className?: string;
}) {
  const ref = useRef<HTMLDivElement>(null);
  const inst = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!ref.current) return;
    inst.current = echarts.init(ref.current, dark ? "dark" : undefined, { renderer: "canvas" });
    const ro = new ResizeObserver(() => inst.current?.resize());
    ro.observe(ref.current);
    return () => { ro.disconnect(); inst.current?.dispose(); inst.current = null; };
  }, [dark]);

  useEffect(() => {
    inst.current?.setOption({ color: PALETTE, backgroundColor: "transparent", textStyle: { fontFamily: "Inter, system-ui" }, ...option }, true);
  }, [option, dark]);

  return <div ref={ref} className={className} style={{ height, width: "100%" }} />;
}

/** Rank history: inverted y-axis (rank 1 at top). */
export function rankOption(series: { name: string; points: [string, number][] }[]): echarts.EChartsCoreOption {
  return {
    tooltip: { trigger: "axis" },
    legend: { bottom: 0, type: "scroll" },
    grid: { left: 40, right: 16, top: 16, bottom: series.length > 1 ? 56 : 36 },
    xAxis: { type: "time" },
    yAxis: { type: "value", inverse: true, min: 1, max: (v: { max: number }) => Math.min(100, Math.max(10, v.max + 2)), name: "Rank" },
    dataZoom: [{ type: "inside" }],
    series: series.map((s) => ({ name: s.name, type: "line", step: "end", showSymbol: s.points.length < 40, data: s.points })),
  };
}

export function barOption(labels: string[], values: number[], horizontal = false): echarts.EChartsCoreOption {
  const cat = { type: "category", data: labels, axisLabel: { width: 110, overflow: "truncate" } };
  const val = { type: "value", splitNumber: 3, minInterval: 1 };
  return {
    tooltip: { trigger: "axis" },
    grid: { left: horizontal ? 120 : 40, right: 16, top: 12, bottom: 28 },
    xAxis: horizontal ? val : cat,
    yAxis: horizontal ? { ...cat, inverse: true } : val,
    series: [{ type: "bar", data: values, barMaxWidth: 28, itemStyle: { borderRadius: 4 } }],
  };
}

export function pieOption(data: { name: string; value: number }[]): echarts.EChartsCoreOption {
  return {
    tooltip: { trigger: "item", formatter: "{b}: {c} ({d}%)" },
    legend: { type: "scroll", orient: "vertical", right: 0, top: "middle" },
    series: [{ type: "pie", radius: ["45%", "72%"], center: ["35%", "50%"], data, label: { show: false } }],
  };
}

export function treemapOption(data: { name: string; value: number }[]): echarts.EChartsCoreOption {
  return { tooltip: {}, series: [{ type: "treemap", roam: false, nodeClick: false, breadcrumb: { show: false }, data }] };
}
