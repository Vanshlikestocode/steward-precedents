"use client";

import { animate, stagger } from "animejs";
import { useRef } from "react";
import { useAnime } from "@/lib/anime";
import type { Circuit } from "@/lib/data";

export type TurnPins = Record<string, number>; // turn number -> incidents there

export function CircuitMap({ circuit, name, pins, selected, onSelect, highlight }: {
  circuit: Circuit; name: string; pins: TurnPins; selected: string | null; onSelect: (turn: string | null) => void;
  highlight?: string | null; // the turn the current query mentions
}) {
  const ref = useRef<SVGSVGElement>(null);
  const pad = 70;
  const max = Math.max(1, ...Object.values(pins));
  useAnime(ref, () => {
    animate(".pin", { scale: [0, 1], duration: 320, delay: stagger(25), ease: "outBack(1.4)" });
  }, [name]);

  return (
    <svg ref={ref} viewBox={`${-pad} ${-pad} ${circuit.w + pad * 2} ${circuit.h + pad * 2}`} className="h-full w-full"
      role="group" aria-label={`${name}: incidents by turn`}>
      <path d={circuit.path} fill="none" stroke="var(--color-line)" strokeWidth={30} strokeLinejoin="round" />
      <path d={circuit.path} fill="none" stroke="var(--color-asphalt)" strokeWidth={18} strokeLinejoin="round" />
      <path d={circuit.path} fill="none" stroke="var(--color-paper)" strokeWidth={1.5} strokeDasharray="10 14" opacity={0.5} />
      <rect x={circuit.start[0] - 4} y={circuit.start[1] - 16} width={8} height={32} fill="var(--color-paper)" stroke="var(--color-asphalt)" strokeWidth={2}>
        <title>Start line (approximate)</title>
      </rect>
      {Object.entries(circuit.turns).map(([t, [x, y]]) => {
        const n = pins[t] ?? 0;
        const on = selected === t;
        const hot = highlight === t;
        const r = n ? 17 + 15 * Math.sqrt(n / max) : 13;
        return (
          <g key={t} className="pin" style={{ transformOrigin: `${x}px ${y}px`, transformBox: "view-box" }}>
            <g role={n ? "button" : undefined} tabIndex={n ? 0 : undefined}
              aria-label={n ? `Turn ${t}: ${n} decision${n > 1 ? "s" : ""}` : undefined} aria-pressed={n ? on : undefined}
              onClick={n ? () => onSelect(on ? null : t) : undefined}
              onKeyDown={n ? (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), onSelect(on ? null : t)) : undefined}
              className={n ? "cursor-pointer outline-none [&:focus-visible>circle:first-child]:stroke-kerb" : undefined}>
              {(on || hot) && <circle cx={x} cy={y} r={r + 9} fill="none" stroke="var(--color-kerb)" strokeWidth={5} />}
              <circle cx={x} cy={y} r={r} fill={n ? (on ? "var(--color-kerb)" : "var(--color-asphalt)") : "var(--color-paper)"}
                stroke={n ? "var(--color-paper)" : "var(--color-muted)"} strokeWidth={n ? 3 : 2} />
              <text x={x} y={y + (n ? 7 : 6)} textAnchor="middle" fontSize={n ? 21 : 17} fontWeight={700}
                fill={n ? "var(--color-paper)" : "var(--color-muted)"} style={{ fontFamily: "var(--font-cond)" }}>
                {n ? n : t}
              </text>
              {n > 0 && (
                <text x={x + r + 6} y={y - r + 6} fontSize={20} fontWeight={600} fill="var(--color-asphalt)"
                  style={{ fontFamily: "var(--font-cond)", paintOrder: "stroke", stroke: "var(--color-concrete)", strokeWidth: 6 }}>
                  T{t}
                </text>
              )}
            </g>
          </g>
        );
      })}
    </svg>
  );
}
