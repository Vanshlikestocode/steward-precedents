"use client";

import ReactECharts from "echarts-for-react";

type Bin = { p: number; hit: number; n: number };

// Reliability diagram: if the engine says 60%, its top choice should be right about 60% of the time.
export function CalibrationChart({ model, baseline }: { model: Bin[]; baseline: Bin[] }) {
  const ink = "#1c1d1f", kerb = "#a8221b", muted = "#55585d", line = "#aba69c";
  // ECharts measures text itself and cannot resolve a CSS variable, so it gets the real family name (client-only component)
  const font = `${getComputedStyle(document.body).getPropertyValue("--font-barlow").trim() || "Barlow"}, sans-serif`;
  const pt = (b: Bin) => [Math.round(b.p * 100), Math.round(b.hit * 100), b.n];
  const option = {
    animationDuration: 600,
    grid: { left: 48, right: 16, top: 48, bottom: 44 },
    textStyle: { fontFamily: font, color: muted },
    tooltip: {
      trigger: "item",
      formatter: (p: { seriesName: string; value: number[] }) =>
        `${p.seriesName}<br/>said ${p.value[0]}%, right ${p.value[1]}% (${p.value[2]} cases)`,
    },
    legend: { top: 0, right: 0, textStyle: { color: ink, fontSize: 14 }, data: ["Precedent engine", "Baseline"] },
    xAxis: { type: "value", min: 0, max: 100, name: "Said (%)", nameLocation: "middle", nameGap: 26, axisLine: { lineStyle: { color: line } }, splitLine: { show: false } },
    yAxis: { type: "value", min: 0, max: 100, name: "Right (%)", axisLine: { lineStyle: { color: line } }, splitLine: { lineStyle: { color: "#cfcbc3" } } },
    series: [
      { name: "Perfect", type: "line", data: [[0, 0], [100, 100]], symbol: "none", lineStyle: { color: line, type: "dashed", width: 1 }, tooltip: { show: false }, silent: true },
      { name: "Precedent engine", type: "line", data: model.map(pt), symbolSize: (v: number[]) => 6 + Math.sqrt(v[2]), color: kerb, lineStyle: { width: 2 } },
      { name: "Baseline", type: "line", data: baseline.map(pt), symbolSize: (v: number[]) => 6 + Math.sqrt(v[2]), color: ink, lineStyle: { width: 1.5, type: "dotted" }, symbol: "rect" },
    ],
  };
  return (
    <figure>
      <ReactECharts option={option} style={{ height: 320, width: "100%" }} opts={{ renderer: "svg" }} />
      <figcaption className="text-[15px] text-muted">
        Each point is a group of on-track cases with similar confidence; its size is how many. Points on the dashed line are honest.
      </figcaption>
    </figure>
  );
}
