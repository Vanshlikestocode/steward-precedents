"use client";

import { pct, useJSON, useModel } from "@/lib/data";
import dynamic from "next/dynamic";
import { PenaltyGlyph } from "./PenaltyGlyph";

const CalibrationChart = dynamic(() => import("./CalibrationChart").then((m) => m.CalibrationChart), { ssr: false });

type S = { n: number; accuracy: number; top2: number; log_loss: number; brier: number; severity_mae: number };
type Card = {
  params: Record<string, number>; seasons: number[]; tune_season: number; trained_from: number; classes: string[]; class_names: Record<string, string>;
  all: Record<string, S>; on_track: Record<string, S>; by_season: Record<string, Record<string, S>>;
  per_offence: { offence: string; n: number; model: number; baseline: number; outcomes: Record<string, number> }[];
  worst: { id: string; season: number; event: string; fact: string; actual: string; predicted: string; p_actual: number; baseline: string; url: string }[];
  confusion: number[][];
  calibration: { model: { p: number; hit: number; n: number }[]; baseline: { p: number; hit: number; n: number }[] };
};

const ROWS: [string, string][] = [
  ["model", "Precedent engine (published)"], ["precedent", "Precedent vote alone"], ["logistic", "Logistic model alone"],
  ["baseline", "Baseline: most common for the offence"],
];

function Table({ s, caption }: { s: Record<string, S>; caption: string }) {
  const best = (k: keyof S, low = false) => Math.max(...ROWS.map(([m]) => (low ? -s[m][k] : s[m][k])));
  const cell = (m: string, k: keyof S, low = false, f: (v: number) => string = pct) => {
    const v = s[m][k];
    const top = (low ? -v : v) === best(k, low);
    return <td className={`px-3 py-2 text-right ${top ? "font-bold" : ""}`}>{f(v)}</td>;
  };
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] border-collapse text-[15px]">
        <caption className="mb-2 text-left text-muted">{caption}</caption>
        <thead className="cond text-left text-muted">
          <tr className="border-b border-asphalt">
            <th className="px-3 py-2 font-medium">Predictor</th>
            <th className="px-3 py-2 text-right font-medium">Right first time</th>
            <th className="px-3 py-2 text-right font-medium">In top two</th>
            <th className="px-3 py-2 text-right font-medium">Log loss (lower is better)</th>
            <th className="px-3 py-2 text-right font-medium">Brier (lower is better)</th>
            <th className="px-3 py-2 text-right font-medium">Severity steps off</th>
          </tr>
        </thead>
        <tbody>
          {ROWS.map(([m, label]) => (
            <tr key={m} className={`border-b border-line ${m === "model" ? "bg-paper" : ""}`}>
              <th scope="row" className="px-3 py-2 text-left font-medium">{label}</th>
              {cell(m, "accuracy")}
              {cell(m, "top2")}
              {cell(m, "log_loss", true, (v) => v.toFixed(3))}
              {cell(m, "brier", true, (v) => v.toFixed(3))}
              {cell(m, "severity_mae", true, (v) => v.toFixed(2))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function Scorecard() {
  const { data: card, error } = useJSON<Card>("/data/scorecard.json");
  const { data: model } = useModel();
  if (error) return <p className="mx-auto max-w-[1100px] px-4 py-10 text-kerb sm:px-6">The scorecard could not load ({error}).</p>;
  if (!card) return <p className="mx-auto max-w-[1100px] px-4 py-10 text-muted sm:px-6">Loading the scorecard…</p>;
  const m = card.on_track.model, b = card.on_track.baseline;
  const names = model?.offence_names ?? {};
  const span = `${card.seasons[0]}–${card.seasons[card.seasons.length - 1]}`;
  const maxConf = Math.max(1, ...card.confusion.flat());

  return (
    <main className="mx-auto max-w-[1100px] px-4 py-6 sm:px-6">
      <h1 className="text-[32px] font-bold leading-tight tracking-tight sm:text-[40px]">How often it is right</h1>
      <p className="mt-2 max-w-[70ch] text-[17px] text-muted">
        Each season from {span} was predicted by an engine that had only seen the seasons before it (from {card.trained_from}), using
        nothing but the incident as the FIA described it before the outcome: the session, the Fact and the Infringement. Settings were
        tuned on {card.tune_season} only. The headline is the on-track judgement calls (collisions, track limits, impeding, unsafe releases and the
        like); fixed-tariff offences such as pit-lane speeding or power-unit changes are easy and are shown separately.
      </p>

      <section className="mt-6 rounded-[var(--radius-panel)] bg-paper p-5" aria-label="Headline">
        <p className="text-[17px]">
          On {m.n.toLocaleString()} on-track incidents in {span}, the engine named the stewards&apos; outcome first{" "}
          <strong>{pct(m.accuracy)}</strong> of the time; the baseline, which knows the offence and always says its most common
          penalty, managed <strong>{pct(b.accuracy)}</strong>.{" "}
          {m.log_loss < b.log_loss
            ? `Its probabilities are also sharper: log loss ${m.log_loss.toFixed(3)} against ${b.log_loss.toFixed(3)}.`
            : `But its probabilities are not better calibrated than the baseline's (log loss ${m.log_loss.toFixed(3)} against ${b.log_loss.toFixed(3)}).`}
        </p>
      </section>

      {model?.coverage && <Coverage cov={model.coverage} />}

      <section className="mt-8 space-y-8">
        <Table s={card.on_track} caption={`On-track incidents, ${span} (held out)`} />
        <Table s={card.all} caption={`Every decision, ${span} (held out)`} />
      </section>

      <h2 className="mt-10 text-xl font-bold">Can you trust the percentage?</h2>
      <CalibrationChart model={card.calibration.model} baseline={card.calibration.baseline} />

      <h2 className="mt-10 text-xl font-bold">By season</h2>
      <div className="overflow-x-auto">
        <table className="mt-2 w-full min-w-[480px] border-collapse text-[15px]">
          <thead className="cond text-left text-muted">
            <tr className="border-b border-asphalt">
              <th className="px-3 py-2 font-medium">Season</th><th className="px-3 py-2 text-right font-medium">Decisions</th>
              <th className="px-3 py-2 text-right font-medium">Engine right</th><th className="px-3 py-2 text-right font-medium">Baseline right</th>
              <th className="px-3 py-2 text-right font-medium">Engine log loss</th><th className="px-3 py-2 text-right font-medium">Baseline log loss</th>
            </tr>
          </thead>
          <tbody>
            {Object.entries(card.by_season).map(([y, s]) => (
              <tr key={y} className="border-b border-line">
                <th scope="row" className="px-3 py-2 text-left font-medium">{y}</th>
                <td className="px-3 py-2 text-right">{s.model.n}</td>
                <td className="px-3 py-2 text-right">{pct(s.model.accuracy)}</td><td className="px-3 py-2 text-right">{pct(s.baseline.accuracy)}</td>
                <td className="px-3 py-2 text-right">{s.model.log_loss.toFixed(3)}</td><td className="px-3 py-2 text-right">{s.baseline.log_loss.toFixed(3)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2 className="mt-10 text-xl font-bold">By offence</h2>
      <p className="max-w-[70ch] text-[15px] text-muted">Where the engine beats the baseline and where it does not. Offences with fewer than five held-out cases are left out.</p>
      <div className="overflow-x-auto">
        <table className="mt-2 w-full min-w-[640px] border-collapse text-[15px]">
          <thead className="cond text-left text-muted">
            <tr className="border-b border-asphalt">
              <th className="px-3 py-2 font-medium">Offence</th><th className="px-3 py-2 text-right font-medium">Cases</th>
              <th className="px-3 py-2 text-right font-medium">Engine right</th><th className="px-3 py-2 text-right font-medium">Baseline right</th>
              <th className="px-3 py-2 font-medium">What the stewards gave</th>
            </tr>
          </thead>
          <tbody>
            {card.per_offence.map((o) => (
              <tr key={o.offence} className="border-b border-line align-top">
                <th scope="row" className="px-3 py-2 text-left font-medium">{names[o.offence] ?? o.offence}</th>
                <td className="px-3 py-2 text-right">{o.n}</td>
                <td className={`px-3 py-2 text-right ${o.model > o.baseline ? "font-bold" : ""}`}>{pct(o.model)}</td>
                <td className={`px-3 py-2 text-right ${o.baseline > o.model ? "font-bold" : ""}`}>{pct(o.baseline)}</td>
                <td className="px-3 py-2">
                  <span className="flex flex-wrap gap-1.5">
                    {Object.entries(o.outcomes).map(([c, n]) => (
                      <span key={c} className="cond inline-flex items-center gap-1 text-[14px]"><PenaltyGlyph cls={c} title={card.class_names[c]} />{n}</span>
                    ))}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2 className="mt-10 text-xl font-bold">What it confuses</h2>
      <p className="max-w-[70ch] text-[15px] text-muted">On-track incidents: rows are what the stewards decided, columns what the engine said first.</p>
      <div className="overflow-x-auto">
        <table className="cond mt-2 border-collapse text-[14px]">
          <thead>
            <tr>
              <th className="p-1" />
              {card.classes.map((c) => <th key={c} className="p-1"><PenaltyGlyph cls={c} title={card.class_names[c]} /></th>)}
            </tr>
          </thead>
          <tbody>
            {card.confusion.map((row, i) => (
              <tr key={card.classes[i]}>
                <th scope="row" className="p-1 text-left"><PenaltyGlyph cls={card.classes[i]} title={card.class_names[card.classes[i]]} /></th>
                {row.map((v, j) => (
                  <td key={j} className={`h-9 w-11 border border-concrete text-center ${i === j && v ? "font-bold" : ""}`}
                    style={{ background: v ? `color-mix(in srgb, ${i === j ? "var(--color-asphalt)" : "var(--color-kerb)"} ${Math.round(15 + 70 * v / maxConf)}%, var(--color-paper))` : "var(--color-paper)", color: v / maxConf > 0.45 ? "var(--color-paper)" : undefined }}>
                    {v || ""}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <h2 className="mt-10 text-xl font-bold">Where it was most wrong</h2>
      <p className="max-w-[70ch] text-[15px] text-muted">The on-track cases where the engine gave the real outcome the least probability.</p>
      <ol className="mt-3 space-y-2">
        {card.worst.map((w) => (
          <li key={w.id} className="rounded-[var(--radius-slip)] border border-line bg-paper p-3">
            <p className="cond text-[14px] text-muted">{w.season} {w.event.replace(/ Grand Prix$/, "")}</p>
            <p className="quote text-[16px]">&ldquo;{w.fact}&rdquo;</p>
            <p className="mt-1 flex flex-wrap items-center gap-2 text-[15px]">
              Stewards: <PenaltyGlyph cls={w.actual} /> {card.class_names[w.actual]}. Engine said <PenaltyGlyph cls={w.predicted} />{" "}
              {card.class_names[w.predicted]} and gave the real outcome {pct(w.p_actual)}.{" "}
              <a href={w.url} target="_blank" rel="noreferrer" className="underline underline-offset-4">FIA document</a>
            </p>
          </li>
        ))}
      </ol>
    </main>
  );
}

// Honest about what is in the corpus: the FIA lists every decision document, not all are downloaded or parsed yet.
function Coverage({ cov }: { cov: Record<string, { documents: number; downloaded: number; incidents: number }> }) {
  const rows = Object.entries(cov);
  const total = (k: "documents" | "downloaded" | "incidents") => rows.reduce((a, [, c]) => a + c[k], 0);
  return (
    <section id="coverage" className="mt-8 scroll-mt-20">
      <h2 className="text-xl font-bold">What the data covers</h2>
      <p className="max-w-[70ch] text-[15px] text-muted">
        The FIA lists {total("documents").toLocaleString()} decision documents since 2019. So far {total("downloaded").toLocaleString()} are
        downloaded and {total("incidents").toLocaleString()} are parsed into incidents (a document can fail to parse, or repeat an earlier one).
        Seasons with only a few documents are in the search corpus but not in the scorecard. Offences are labelled by rules; labelling with a
        local language model is planned.
      </p>
      <div className="mt-3 overflow-x-auto">
        <table className="w-full text-[14px] sm:text-[15px]">
          <thead className="text-left text-muted">
            <tr><th className="px-3 py-2 font-medium">Season</th><th className="px-3 py-2 text-right font-medium">FIA decision documents</th>
              <th className="px-3 py-2 text-right font-medium">Downloaded</th><th className="px-3 py-2 text-right font-medium">Parsed incidents</th></tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map(([s, c]) => (
              <tr key={s}><td className="px-3 py-2">{s}</td><td className="px-3 py-2 text-right">{c.documents}</td>
                <td className="px-3 py-2 text-right">{c.downloaded}</td><td className="px-3 py-2 text-right">{c.incidents}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
