"use client";

import { animate } from "animejs";
import { useEffect, useRef, useState } from "react";
import { argmax, type Model, type Prediction } from "@/lib/engine";
import { pct } from "@/lib/data";
import { PenaltyGlyph, fillFor } from "./PenaltyGlyph";

// The verdict bar: one horizontal bar split by penalty, in severity order, so where the mass sits reads at a glance.
const ORDER = ["nfa", "warning", "reprimand", "fine", "lap_deleted", "time_5s", "time_10s", "grid", "severe"];

export function Verdict({ model, pred, revealed }: { model: Model; pred: Prediction; revealed?: string | null }) {
  const top = argmax(pred.model);
  const cls = model.classes[top];
  const baseTop = argmax(pred.baseline);
  const numRef = useRef<HTMLSpanElement>(null);
  const p = pred.model[top];
  // segments start empty and fill in order, in step with the precedent slips landing (CSS transition; off for reduced motion)
  const [grown, setGrown] = useState(false);
  useEffect(() => {
    const id = requestAnimationFrame(() => setGrown(true));
    return () => cancelAnimationFrame(id);
  }, []);

  useEffect(() => {
    const el = numRef.current;
    if (!el) return;
    if (window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      el.textContent = pct(p);
      return;
    }
    const o = { v: 0 };
    const a = animate(o, { v: p * 100, duration: 700, ease: "outExpo", onUpdate: () => (el.textContent = `${Math.round(o.v)}%`) });
    return () => {
      a.pause();
    };
  }, [p]);

  const segs = ORDER.map((c) => ({ c, p: pred.model[model.classes.indexOf(c)] ?? 0 })).filter((s) => s.p >= 0.005);
  return (
    <section aria-label="Predicted penalty" className="rounded-[var(--radius-panel)] bg-paper p-4 sm:p-5">
      <div className="flex flex-wrap items-end gap-x-4 gap-y-1">
        <div className="min-w-0">
          <p className="text-sm text-muted">Most likely outcome</p>
          <p className="flex items-center gap-2 text-2xl font-bold leading-tight text-kerb sm:text-[28px]">
            <PenaltyGlyph cls={cls} />
            <span>{model.class_names[cls]}</span>
          </p>
        </div>
        <p className="ml-auto text-right">
          <span ref={numRef} className="block text-4xl font-medium leading-none text-asphalt sm:text-5xl">{pct(p)}</span>
          <span className="text-sm text-muted">model probability</span>
        </p>
      </div>

      <div className="mt-4 flex h-9 w-full overflow-hidden rounded-[4px] border border-asphalt" role="img"
        aria-label={segs.map((s) => `${model.class_names[s.c]} ${pct(s.p)}`).join(", ")}>
        {segs.map((s, i) => (
          <div key={s.c} className={`verdict-seg relative h-full ${fillFor(s.c).className} ${i ? "border-l border-l-paper" : ""}`}
            style={{ flexBasis: grown ? `${s.p * 100}%` : "0%", flexGrow: 0, flexShrink: 0,
              transition: "flex-basis 420ms var(--ease-out)", transitionDelay: `${120 + i * 70}ms` }}
            title={`${model.class_names[s.c]}: ${pct(s.p)}`}>
            {s.c === cls && <span className="absolute inset-0 outline-[3px] -outline-offset-[3px] outline-kerb outline" />}
          </div>
        ))}
      </div>
      <ul className="cond mt-2 flex flex-wrap gap-x-4 gap-y-1 text-[14px] text-muted">
        {segs.filter((s) => s.p >= 0.04).map((s) => (
          <li key={s.c} className="flex items-center gap-1.5">
            <PenaltyGlyph cls={s.c} />
            <span>{model.class_names[s.c]}</span>
            <span className="font-medium text-asphalt">{pct(s.p)}</span>
          </li>
        ))}
      </ul>

      <p className="mt-3 border-t border-line pt-3 text-[15px] text-muted">
        Baseline (the most common outcome for this offence):{" "}
        <span className="font-medium text-asphalt">{model.class_names[model.classes[baseTop]]}, {pct(pred.baseline[baseTop])}</span>
        {revealed && (
          <>
            <br />
            Actual decision:{" "}
            <span className={`font-medium ${revealed === cls ? "text-go" : "text-kerb"}`}>
              {model.class_names[revealed]} ({revealed === cls ? "the model had it" : `the model gave it ${pct(pred.model[model.classes.indexOf(revealed)])}`})
            </span>
          </>
        )}
      </p>
    </section>
  );
}
