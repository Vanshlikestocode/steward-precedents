"use client";

import { useEffect, useState } from "react";
import { EXAM_URL, pct, useModel } from "@/lib/data";
import type { Model } from "@/lib/engine";
import { PenaltyGlyph } from "./PenaltyGlyph";

type Outcome = { key: string; title: string; fia_published: string; url: string; seen_at: string; text: string; cls: string };
type Entry = {
  key: string; kind: "summons" | "blind"; title: string; fia_published: string; url: string; predicted_at: string;
  cars: number[]; driver: string; session: string; fact: string; infringement: string; offence: string; turn: number | null;
  probs: Record<string, number>; predicted: string; p: number; baseline: string; baseline_p: number;
  precedents: { id: string; sim: number; cls: string }[]; decision: Outcome | null; result?: "hit" | "miss";
};
type ExamFile = { event: string; season: number; started: string; updated: string; entries: Entry[] };

// The exam ledger is committed to the public repo as it is written, so the commit history is the timestamp proof.
const REPO_URL = process.env.NEXT_PUBLIC_REPO_URL || "";

function useExam() {
  const [state, setState] = useState<{ data: ExamFile | null; error: string | null; at: number }>({ data: null, error: null, at: 0 });
  useEffect(() => {
    let live = true;
    const load = () => fetch(`${EXAM_URL}?t=${Math.floor(Date.now() / 60000)}`, { cache: "no-store" })
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(String(r.status)))))
      .then((data) => live && setState({ data, error: null, at: Date.now() }))
      .catch((e) => live && setState((s) => ({ ...s, error: String(e) })));
    load();
    const t = setInterval(load, 60_000);
    return () => {
      live = false;
      clearInterval(t);
    };
  }, []);
  return state;
}

const utc = (iso: string) => iso.replace("T", " ").replace("Z", " UTC");

export function Exam() {
  const { data: model } = useModel();
  const { data: exam, error } = useExam();
  const scored = exam?.entries.filter((e) => e.kind === "summons" && e.decision) ?? [];
  const pending = exam?.entries.filter((e) => e.kind === "summons" && !e.decision) ?? [];
  const blind = exam?.entries.filter((e) => e.kind === "blind") ?? [];
  const hits = scored.filter((e) => e.result === "hit").length;
  const baseHits = scored.filter((e) => e.baseline === e.decision?.cls).length;

  return (
    <main className="mx-auto max-w-[1100px] px-4 py-6 sm:px-6">
      <h1 className="text-[32px] font-bold leading-tight tracking-tight sm:text-[40px]">Abu Dhabi 2026: the live exam</h1>
      <p className="mt-2 max-w-[70ch] text-[17px] text-muted">
        When the stewards summon a driver, the FIA publishes the summons before the hearing. Each one is read here within minutes,
        the penalty is predicted from the summons alone, and the prediction is written down with its time before the decision
        appears. Then the decision is scored, right or wrong.
        {REPO_URL && <> Every entry is committed to the <a className="underline underline-offset-4" href={`${REPO_URL}/commits/main/web/public/data/exam.json`}>public history</a> as it is made.</>}
      </p>

      <section className="mt-6 grid gap-3 sm:grid-cols-3" aria-label="Exam score">
        <Stat label="Predictions scored" value={String(scored.length)} note={`${pending.length} waiting for a decision`} />
        <Stat label="Model right" value={scored.length ? `${hits} of ${scored.length}` : "none yet"} note={scored.length ? pct(hits / scored.length) : "scored after each decision"} />
        <Stat label="Baseline right" value={scored.length ? `${baseHits} of ${scored.length}` : "none yet"} note="most common outcome for the offence" />
      </section>

      {error && !exam && <p className="mt-6 text-kerb">The exam ledger could not load ({error}). It refreshes every minute.</p>}
      {exam && model && (
        <>
          <Ledger model={model} title="Waiting for the stewards" entries={pending} empty="No open investigations right now. The watcher checks the FIA's document page every 3 minutes through the weekend." />
          <Ledger model={model} title="Decided" entries={scored} empty="Nothing decided yet." />
          <h2 className="mt-10 text-xl font-bold">Decisions that came without a summons</h2>
          <p className="max-w-[70ch] text-[15px] text-muted">
            Most in-race penalties are issued without a hearing, so there is nothing to predict from beforehand. These are predicted
            from the decision&apos;s Fact alone, with the outcome hidden from the model, after publication. They are shown for
            interest and are not part of the exam score.
          </p>
          <Ledger model={model} entries={blind} empty="None yet." />
          <p className="mt-6 text-sm text-muted">Ledger updated {utc(exam.updated)}. This page refreshes every minute.</p>
          <History model={model} event={exam.event} season={exam.season} />
        </>
      )}
    </main>
  );
}

function Stat({ label, value, note }: { label: string; value: string; note: string }) {
  return (
    <div className="rounded-[var(--radius-panel)] bg-paper p-4">
      <p className="text-sm text-muted">{label}</p>
      <p className="text-3xl font-medium">{value}</p>
      <p className="text-sm text-muted">{note}</p>
    </div>
  );
}

function Ledger({ model, title, entries, empty }: { model: Model; title?: string; entries: Entry[]; empty: string }) {
  return (
    <section className="mt-8">
      {title && <h2 className="text-xl font-bold">{title}</h2>}
      {entries.length === 0 ? (
        <p className="mt-2 text-muted">{empty}</p>
      ) : (
        <ol className="mt-3 space-y-3">
          {[...entries].reverse().map((e) => (
            <li key={e.key} className={`rounded-[var(--radius-slip)] border bg-paper p-4 ${e.result === "miss" ? "border-kerb" : "border-line"}`}>
              <div className="flex flex-wrap items-baseline justify-between gap-2">
                <a href={e.url} className="font-medium underline decoration-line underline-offset-4 hover:decoration-asphalt" target="_blank" rel="noreferrer">{e.title}</a>
                <span className="cond text-[14px] text-muted">predicted {utc(e.predicted_at)}</span>
              </div>
              <p className="quote mt-1 text-[16px]">&ldquo;{e.fact}&rdquo;</p>
              <div className="mt-3 grid gap-3 sm:grid-cols-2">
                <div>
                  <p className="text-sm text-muted">Predicted</p>
                  <p className="flex items-center gap-2 font-medium"><PenaltyGlyph cls={e.predicted} />{model.class_names[e.predicted]}, {pct(e.p)}</p>
                  <p className="text-sm text-muted">Baseline: {model.class_names[e.baseline]} ({pct(e.baseline_p)})</p>
                </div>
                <div>
                  <p className="text-sm text-muted">Decision</p>
                  {e.decision ? (
                    <>
                      <p className="flex items-center gap-2 font-medium">
                        <PenaltyGlyph cls={e.decision.cls} />{model.class_names[e.decision.cls]}
                        <span className={e.result === "hit" ? "text-go" : "text-kerb"}>{e.result === "hit" ? "right" : "wrong"}</span>
                      </p>
                      <p className="text-sm text-muted">
                        <a href={e.decision.url} target="_blank" rel="noreferrer" className="underline underline-offset-4">{e.decision.title}</a>, published {e.decision.fia_published} CET
                      </p>
                    </>
                  ) : (
                    <p className="font-medium text-amber">Pending</p>
                  )}
                </div>
              </div>
            </li>
          ))}
        </ol>
      )}
    </section>
  );
}

// What this circuit's stewards have done before: the prior the exam is up against.
function History({ model, event, season }: { model: Model; event: string; season: number }) {
  const past = model.cases.filter((c) => c.event === event && c.season < season);
  if (!past.length) return null;
  const byOffence = new Map<string, typeof past>();
  for (const c of past) byOffence.set(c.offence, [...(byOffence.get(c.offence) ?? []), c]);
  const rows = [...byOffence.entries()].sort((a, b) => b[1].length - a[1].length);
  return (
    <section className="mt-10">
      <h2 className="text-xl font-bold">{event.replace(/ Grand Prix$/, "")} before {season}: {past.length} decisions</h2>
      <p className="max-w-[70ch] text-[15px] text-muted">Every earlier decision at this event, by offence; each mark is one decision, in the flag language.</p>
      <ul className="mt-3 divide-y divide-line rounded-[var(--radius-panel)] bg-paper px-4">
        {rows.map(([o, cs]) => (
          <li key={o} className="flex flex-wrap items-center gap-x-4 gap-y-2 py-2.5">
            <span className="w-56 shrink-0 font-medium">{model.offence_names[o] ?? o}</span>
            <span className="flex flex-wrap gap-1">
              {cs.sort((a, b) => a.season - b.season).map((c) => (
                <a key={c.id} href={c.url} target="_blank" rel="noreferrer" title={`${c.season}: ${c.fact} -> ${c.decision}`}>
                  <PenaltyGlyph cls={c.cls} />
                </a>
              ))}
            </span>
          </li>
        ))}
      </ul>
    </section>
  );
}
