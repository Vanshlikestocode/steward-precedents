"use client";

import { useMemo, useState } from "react";
import { guessOffence, predict, type Case, type Model, type Query } from "@/lib/engine";
import { EXAM_URL, circuitOf, useCircuits, useJSON, useModel, type Circuits, type LiveEntry } from "@/lib/data";
import { CircuitMap, type TurnPins } from "./CircuitMap";
import { Precedents, Slip } from "./Precedents";
import { Verdict } from "./Verdict";

const SESSIONS = [
  { v: "race", l: "Race" }, { v: "sprint", l: "Sprint" }, { v: "qualifying", l: "Qualifying" }, { v: "practice", l: "Practice" },
];
const EXAMPLES: { label: string; q: Query }[] = [
  { label: "Lap 1 collision at Turn 1", q: { session: "race", offence: "collision", text: "On lap 1 Car 14 braked late into Turn 1, made contact with Car 31 and spun it round. Car 31 lost several positions." } },
  { label: "Off-track overtake", q: { session: "race", offence: "track_limits_advantage", text: "Car 4 overtook Car 16 around the outside of Turn 9 with all four wheels off the track and kept the position." } },
  { label: "Impeding in Q2", q: { session: "qualifying", offence: "impeding", text: "Car 22 was on a slow lap on the racing line at Turn 13 and Car 44, on a fast lap, had to take avoiding action." } },
  { label: "Unsafe release", q: { session: "race", offence: "unsafe_release", text: "Car 81 was released from its pit box into the path of Car 10 in the fast lane; Car 10 had to brake to avoid contact." } },
];
const DEFAULT_EVENT = "Abu Dhabi Grand Prix";

export function Lookup() {
  const { data: model, error } = useModel();
  const { data: circuits } = useCircuits();
  if (error) return <p className="mx-auto max-w-[1440px] px-4 py-10 text-kerb sm:px-6">The case index could not load ({error}). Reload to try again.</p>;
  if (!model || !circuits) return <Loading />;
  return <LookupReady model={model} circuits={circuits} />;
}

function Loading() {
  return (
    <main className="mx-auto max-w-[1440px] px-4 py-10 sm:px-6" aria-busy="true">
      <p className="text-muted">Loading the stewards&apos; decisions…</p>
    </main>
  );
}

function LookupReady({ model, circuits }: { model: Model; circuits: Circuits }) {
  const [draft, setDraft] = useState<Query>(EXAMPLES[0].q);
  const [offenceTouched, setOffenceTouched] = useState(false); // once the user picks an offence, typing stops re-guessing it
  const [query, setQuery] = useState<Query>(EXAMPLES[0].q);
  const [real, setReal] = useState<Case | null>(null);
  const [run, setRun] = useState(0);
  const [event, setEvent] = useState(DEFAULT_EVENT);
  const [season, setSeason] = useState(2026);
  const [turn, setTurn] = useState<string | null>(null);
  const { data: exam } = useJSON<{ entries: LiveEntry[] }>(EXAM_URL);
  const live = (exam?.entries ?? []).filter((e) => e.kind === "summons").slice(-4).reverse();

  const pred = useMemo(() => {
    const p = predict(model, query);
    // a real past case must not find itself
    return real ? { ...p, neighbours: p.neighbours.filter((n) => n.c.id !== real.id) } : p;
  }, [model, query, real]);

  const cid = circuitOf(circuits, season, event);
  const circuit = cid ? circuits.circuits[cid] : undefined;
  const atCircuit = useMemo(() => model.cases.filter((c) => c.circuit === cid), [model, cid]);
  const pins = useMemo(() => {
    const p: TurnPins = {};
    for (const c of atCircuit) if (c.turn && circuit?.turns[String(c.turn)]) p[c.turn] = (p[c.turn] ?? 0) + 1;
    return p;
  }, [atCircuit, circuit]);
  const turnCases = turn ? atCircuit.filter((c) => String(c.turn) === turn).sort((a, b) => b.season - a.season) : [];
  const mentioned = query.text.match(/\b(?:T|turn\s*)(\d{1,2})\b/i)?.[1] ?? null;
  const events = useMemo(() => [...new Set([DEFAULT_EVENT, ...model.cases.map((c) => c.event)])].filter((e) => circuits.events[e]).sort(), [model, circuits]);

  const submit = (q: Query, c: Case | null = null) => {
    setQuery(q);
    setReal(c);
    setRun((r) => r + 1);
  };
  const setText = (text: string) => {
    const g = guessOffence(text);
    setDraft((d) => ({ ...d, text, offence: offenceTouched || !g ? d.offence : g }));
  };
  const tryReal = () => {
    const pool = model.cases.filter((c) => c.season >= 2025 && model.on_track.includes(c.offence) && c.fact.length > 40);
    const c = pool[Math.floor(Math.random() * pool.length)];
    const q = { session: c.sc === "sprint_quali" ? "qualifying" : c.sc, text: `${c.fact} ${c.infringement}`.trim(), offence: c.offence };
    setDraft(q);
    setOffenceTouched(false);
    submit(q, c);
    if (c.circuit) {
      setEvent(c.event);
      setSeason(c.season);
      setTurn(c.turn ? String(c.turn) : null);
    }
  };
  const pin = (c: Case) => {
    setEvent(c.event);
    setSeason(c.season);
    setTurn(String(c.turn));
    document.getElementById("map")?.scrollIntoView({ behavior: "smooth", block: "start" });
  };

  return (
    <main className="mx-auto grid max-w-[1440px] gap-6 px-4 py-6 sm:px-6 lg:grid-cols-[minmax(0,1.05fr)_minmax(0,1fr)] lg:gap-8">
      {/* the lookup: first on phones, right column on desktop */}
      <div className="order-1 min-w-0 lg:order-2">
        <h1 className="text-[32px] font-bold leading-[1.1] tracking-tight sm:text-[40px]">What did the stewards do last time?</h1>
        <p className="mt-2 max-w-[60ch] text-[17px] text-muted">
          A free, public search of F1 stewards&apos; decisions from the FIA&apos;s published documents. Describe an incident. It is matched against {model.cases.length.toLocaleString()} parsed stewards&apos; decisions; the
          closest cases and what they got become the prediction.{" "}
          {model.coverage && <a href="/scorecard#coverage" className="underline underline-offset-4">Which seasons are in so far</a>}
        </p>

        <form className="mt-5 rounded-[var(--radius-panel)] border border-edge bg-raised p-4" onSubmit={(e) => {
          e.preventDefault();
          submit(draft);
        }}>
          <label htmlFor="incident" className="text-sm font-medium">What happened</label>
          <textarea id="incident" rows={3} value={draft.text} onChange={(e) => setText(e.target.value)} required minLength={8}
            className="quote mt-1 block w-full resize-y rounded-[4px] border border-edge bg-raised p-2.5 text-[17px] leading-snug" />
          <div className="mt-3 flex flex-wrap items-end gap-3">
            <fieldset>
              <legend className="text-sm font-medium">Session</legend>
              <div className="mt-1 flex overflow-hidden rounded-[4px] border border-edge">
                {SESSIONS.map((s) => (
                  <label key={s.v} className={`cond min-h-10 cursor-pointer px-3 py-2 text-[15px] has-[:focus-visible]:outline has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-kerb ${draft.session === s.v ? "bg-asphalt text-paper" : "bg-raised"}`}>
                    <input type="radio" name="session" value={s.v} checked={draft.session === s.v} className="sr-only"
                      onChange={() => setDraft((d) => ({ ...d, session: s.v }))} />
                    {s.l}
                  </label>
                ))}
              </div>
            </fieldset>
            <label className="min-w-[12rem] flex-1">
              <span className="text-sm font-medium">Offence</span>
              <select value={draft.offence} onChange={(e) => {
                setOffenceTouched(true);
                setDraft((d) => ({ ...d, offence: e.target.value }));
              }} className="mt-1 block min-h-10 w-full rounded-[4px] border border-edge bg-raised px-2 text-[16px]">
                {Object.entries(model.offence_names).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
              </select>
            </label>
            <button type="submit" className="min-h-10 rounded-[4px] bg-asphalt px-4 font-bold text-paper hover:bg-kerb">Find precedents</button>
          </div>
          <div className="mt-3 flex flex-wrap items-center gap-2 text-[14px]">
            <span className="text-muted">Examples:</span>
            {EXAMPLES.map((ex) => (
              <button key={ex.label} type="button" onClick={() => {
                setDraft(ex.q);
                setOffenceTouched(false);
                submit(ex.q);
              }} className="cond min-h-8 rounded-[4px] border border-line bg-paper px-2.5 hover:border-asphalt">{ex.label}</button>
            ))}
            {live.map((e) => (
              <button key={e.key} type="button" onClick={() => {
                const q = { session: e.session_class === "sprint_quali" ? "qualifying" : e.session_class, text: `${e.fact} ${e.infringement}`.trim(), offence: e.offence };
                setDraft(q);
                setOffenceTouched(false);
                submit(q);
                setEvent(DEFAULT_EVENT);
                setSeason(2026);
              }} className="cond min-h-8 rounded-[4px] border border-kerb bg-paper px-2.5 font-medium text-kerb hover:bg-kerb-tint">
                Live: {e.title.replace(/^Doc \d+ - Summons - /, "")}
              </button>
            ))}
            <button type="button" onClick={tryReal} className="cond min-h-8 rounded-[4px] border border-asphalt bg-paper px-2.5 font-medium hover:bg-kerb-tint">
              A real 2025-26 case
            </button>
          </div>
        </form>

        <div className="mt-4">
          <Verdict key={run} model={model} pred={pred} revealed={real?.cls ?? null} />
        </div>

        <h2 className="mt-6 text-xl font-bold">The closest past decisions</h2>
        <p className="mb-3 text-[15px] text-muted">
          These are the cases the prediction is built from: each one votes for its own outcome, weighted by how alike it is.
          {real && " The case you picked is left out of its own search."}
        </p>
        <Precedents key={run} model={model} neighbours={pred.neighbours} onPin={pin} runKey={`${run}`} />
        <details className="mt-4 text-[15px] text-muted">
          <summary className="cursor-pointer text-asphalt">How the prediction is made</summary>
          <p className="mt-2 max-w-[70ch]">
            The description, the session and the offence are turned into word and word-pair weights (TF-IDF). The {model.params.k} most
            similar past decisions vote for their outcomes, weighted by similarity to the power of {model.params.power}; a logistic model on the
            same words gives a second opinion, and the two are averaged ({Math.round(model.params.blend * 100)}% logistic). Words that
            matched: <span className="cond text-asphalt">{pred.matched.slice(0, 14).join(", ") || "none"}</span>.
          </p>
        </details>
      </div>

      {/* the canvas: the circuit with every decision pinned at its turn */}
      <section id="map" className="order-2 min-w-0 lg:order-1 lg:sticky lg:top-4 lg:self-start" aria-label="Decisions by turn">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <h2 className="text-xl font-bold">{event.replace(/ Grand Prix$/, "")}: decisions by turn</h2>
          <label className="text-sm">
            <span className="sr-only">Circuit</span>
            <select value={event} onChange={(e) => {
              setEvent(e.target.value);
              setSeason(2026);
              setTurn(null);
            }} className="min-h-10 rounded-[4px] border border-edge bg-paper px-2 text-[15px]">
              {events.map((e) => <option key={e} value={e}>{e.replace(/ Grand Prix$/, "")}</option>)}
            </select>
          </label>
        </div>
        <p className="text-[15px] text-muted">
          {atCircuit.length} parsed decisions here, {Object.values(pins).reduce((a, b) => a + b, 0)} of them name a turn. Pick a turn
          to read them.
        </p>
        <div className="mt-2 aspect-[4/3] w-full rounded-[var(--radius-panel)] bg-gravel/60 p-2">
          {circuit ? (
            <CircuitMap circuit={circuit} name={`${event}${season}`} pins={pins} selected={turn} onSelect={setTurn} highlight={mentioned} />
          ) : (
            <p className="p-6 text-muted">No outline for this circuit.</p>
          )}
        </div>
        {turn && (
          <div className="mt-3">
            <h3 className="font-bold">Turn {turn}: {turnCases.length} decision{turnCases.length === 1 ? "" : "s"}</h3>
            <ol className="mt-2 max-h-[60vh] space-y-2 overflow-y-auto pr-1">
              {turnCases.map((c) => <Slip key={c.id} model={model} c={c} />)}
            </ol>
          </div>
        )}
      </section>
    </main>
  );
}
