"use client";

import { stagger } from "animejs";
import { animate } from "animejs";
import { useRef, useState } from "react";
import { useAnime } from "@/lib/anime";
import type { Case, Model, Neighbour } from "@/lib/engine";
import { pct } from "@/lib/data";
import { PenaltyGlyph } from "./PenaltyGlyph";

const SESSION: Record<string, string> = {
  race: "Race", sprint: "Sprint", qualifying: "Qualifying", sprint_quali: "Sprint qualifying", practice: "Practice", other: "Pre-race",
};

export function CaseMeta({ c }: { c: Case }) {
  return (
    <span className="cond text-[14px] text-muted">
      {c.season} {c.event.replace(/ Grand Prix$/, "")}, {SESSION[c.sc] ?? c.session}
      {c.turn ? `, Turn ${c.turn}` : ""}
      {c.driver ? ` (${c.driver.replace(/\s+/g, " ")})` : ""}
    </span>
  );
}

export function Slip({ model, c, sim, share, highlight, onPin }: {
  model: Model; c: Case; sim?: number; share?: number; highlight?: boolean; onPin?: (c: Case) => void;
}) {
  const [open, setOpen] = useState(false);
  return (
    <li className={`slip rounded-[var(--radius-slip)] border bg-paper ${highlight ? "border-kerb" : "border-line"}`}>
      <div className="flex gap-3 p-3">
        <div className="flex w-14 shrink-0 flex-col items-start gap-1.5">
          <PenaltyGlyph cls={c.cls} title={model.class_names[c.cls]} />
          {sim !== undefined && (
            <span className="cond text-[13px] leading-tight text-muted" title="Cosine similarity of the incident descriptions">
              {Math.round(sim * 100)}% alike
            </span>
          )}
        </div>
        <div className="min-w-0 flex-1">
          <CaseMeta c={c} />
          <p className="quote mt-1 text-[16px] leading-snug">&ldquo;{c.fact}&rdquo;</p>
          <p className="mt-1.5 text-[15px]">
            <span className="text-muted">Held: </span>
            <span className="font-medium">{c.decision}</span>
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1 text-[14px]">
            {c.reason && (
              <button type="button" onClick={() => setOpen((o) => !o)} aria-expanded={open}
                className="min-h-8 text-asphalt underline decoration-line underline-offset-4 hover:decoration-asphalt">
                {open ? "Hide the stewards' reasons" : "The stewards' reasons"}
              </button>
            )}
            <a href={c.url} target="_blank" rel="noreferrer" className="min-h-8 py-1.5 text-asphalt underline decoration-line underline-offset-4 hover:decoration-asphalt">
              FIA document {c.doc ?? ""}
            </a>
            {onPin && c.circuit && c.turn && (
              <button type="button" onClick={() => onPin(c)} className="min-h-8 text-asphalt underline decoration-line underline-offset-4 hover:decoration-asphalt">
                Show on the map
              </button>
            )}
            {share !== undefined && share > 0 && (
              <span className="cond ml-auto text-muted" title="Share of the precedent vote this case carries">vote {pct(share)}</span>
            )}
          </div>
          {open && <p className="quote mt-2 border-l-2 border-line pl-3 text-[15px] leading-relaxed text-muted">{c.reason}</p>}
        </div>
      </div>
    </li>
  );
}

export function Precedents({ model, neighbours, onPin, runKey }: {
  model: Model; neighbours: Neighbour[]; onPin?: (c: Case) => void; runKey: string;
}) {
  const ref = useRef<HTMLOListElement>(null);
  const [all, setAll] = useState(false);
  const shown = all ? neighbours : neighbours.slice(0, 6);
  const total = neighbours.reduce((a, n) => a + n.weight, 0) || 1;
  // each slip lands in turn, closest first: the stagger is the order the vote is counted in
  useAnime(ref, () => {
    animate(".slip", { opacity: [0, 1], translateY: [10, 0], duration: 240, delay: stagger(60), ease: "outQuad" });
  }, [runKey]);
  return (
    <>
      <ol ref={ref} className="space-y-2" aria-label="Closest past decisions">
        {shown.map((n) => (
          <Slip key={n.c.id} model={model} c={n.c} sim={n.sim} share={n.weight / total} onPin={onPin} />
        ))}
      </ol>
      {neighbours.length > shown.length && (
        <button type="button" onClick={() => setAll(true)} className="mt-2 min-h-10 rounded-[4px] border border-edge bg-paper px-3 text-[15px] hover:bg-raised">
          Show all {neighbours.length} cases that voted
        </button>
      )}
    </>
  );
}
