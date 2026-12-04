// Browser port of engine/stewards/model.py (Engine.predict). Same TF-IDF (scikit-learn's tokenisation, 1-2 grams,
// sublinear tf, l2 norm), the same precedent vote and logistic blend. parity.test.ts checks it against Python.

export type Case = {
  id: string; season: number; event: string; doc: number | null; session: string; sc: string; driver: string;
  competitor: string; fact: string; infringement: string; decision: string; reason: string; penalty: string; cls: string;
  offence: string; points: number; turn: number | null; circuit: string | null; url: string; published: string | null;
  circ: string[]; v: [number, number][];
};

export type Model = {
  params: { k: number; power: number; prior: number; c: number; blend: number };
  classes: string[]; class_names: Record<string, string>; offence_names: Record<string, string>; on_track: string[];
  session_words: Record<string, string>; terms: string[]; idf: number[]; coef: number[][]; intercept: number[];
  baseline: Record<string, number[]>; global_prior: number[]; cases: Case[];
  coverage: Record<string, { documents: number; downloaded: number; incidents: number }>;
};

export type Query = { session: string; text: string; offence: string };
export type Neighbour = { c: Case; sim: number; weight: number };
export type Prediction = {
  model: number[]; precedent: number[]; logistic: number[]; baseline: number[];
  neighbours: Neighbour[]; matched: string[]; queryText: string;
};

const index = new WeakMap<Model, Map<string, number>>();

function termIndex(m: Model) {
  let t = index.get(m);
  if (!t) {
    t = new Map(m.terms.map((term, i) => [term, i]));
    index.set(m, t);
  }
  return t;
}

// scikit-learn: lowercase, token_pattern (?u)\b\w\w+\b, then word n-grams over the token list
export function tokens(text: string): string[] {
  return text.toLowerCase().match(/[\p{L}\p{N}_]{2,}/gu) ?? [];
}

export function vectorize(m: Model, text: string): Map<number, number> {
  const toks = tokens(text);
  const grams = [...toks];
  for (let i = 0; i + 1 < toks.length; i++) grams.push(`${toks[i]} ${toks[i + 1]}`);
  const ti = termIndex(m);
  const tf = new Map<number, number>();
  for (const g of grams) {
    const j = ti.get(g);
    if (j !== undefined) tf.set(j, (tf.get(j) ?? 0) + 1);
  }
  let norm = 0;
  for (const [j, c] of tf) {
    const w = (1 + Math.log(c)) * m.idf[j];
    tf.set(j, w);
    norm += w * w;
  }
  norm = Math.sqrt(norm) || 1;
  for (const [j, w] of tf) tf.set(j, w / norm);
  return tf;
}

export function queryText(m: Model, q: Query): string {
  return `${m.session_words[q.session] ?? ""} ${q.text} ${m.offence_names[q.offence] ?? ""}`;
}

export function predict(m: Model, q: Query): Prediction {
  const text = queryText(m, q);
  const x = vectorize(m, text);
  const base = m.baseline[q.offence] ?? m.global_prior;

  // precedent vote: top-k cosine neighbours, weight = sim^power, plus a weak pull toward the offence's usual outcome
  const sims = m.cases.map((c, i) => {
    let s = 0;
    for (const [j, v] of c.v) {
      const xv = x.get(j);
      if (xv !== undefined) s += xv * v;
    }
    return { i, s };
  });
  sims.sort((a, b) => b.s - a.s || a.i - b.i);
  const top = sims.slice(0, m.params.k);
  const pp = base.map((b) => m.params.prior * b * 0.5);
  const neighbours: Neighbour[] = top.map(({ i, s }) => {
    const w = Math.max(s, 0) ** m.params.power;
    pp[m.classes.indexOf(m.cases[i].cls)] += w;
    return { c: m.cases[i], sim: s, weight: w };
  });
  const ps = pp.reduce((a, b) => a + b, 0);
  const precedent = pp.map((v) => v / ps);

  // logistic regression (multinomial softmax)
  const z = m.intercept.map((b, k) => {
    let s = b;
    for (const [j, v] of x) s += m.coef[k][j] * v;
    return s;
  });
  const zmax = Math.max(...z);
  const e = z.map((v) => Math.exp(v - zmax));
  const es = e.reduce((a, b) => a + b, 0);
  const logistic = e.map((v) => Math.max(v / es, 1e-6));
  const ls = logistic.reduce((a, b) => a + b, 0);
  const lnorm = logistic.map((v) => v / ls);

  const blend = m.params.blend;
  const mix = lnorm.map((v, k) => blend * v + (1 - blend) * precedent[k]);
  const ms = mix.reduce((a, b) => a + b, 0);
  const matched = [...x.keys()].sort((a, b) => (x.get(b) ?? 0) - (x.get(a) ?? 0)).map((j) => m.terms[j]);
  return { model: mix.map((v) => v / ms), precedent, logistic: lnorm, baseline: base, neighbours, matched, queryText: text };
}

export function argmax(p: number[]): number {
  return p.reduce((best, v, i) => (v > p[best] ? i : best), 0);
}

// The offence picker's guess from free text, so a user who writes "hit him at turn 1" starts from "collision".
const OFFENCE_HINTS: [string, RegExp][] = [
  ["pit_lane_speeding", /pit ?lane speed|speeding|km\/h/i],
  ["unsafe_release", /unsafe(ly)? releas/i],
  ["impeding", /imped|blocked .* (flying|fast|quali)|in the way/i],
  ["forcing_off", /forc\w*\b.*\boff\b|push\w*\b.*\boff\b|ran\b.*\boff the (road|track)|squeez/i],
  ["collision", /collision|collided|contact|crash|hit |hits |tagged|punted|spun .* round|divebomb|dive-bomb/i],
  ["track_limits_repeated", /track limits/i],
  ["track_limits_advantage", /off (the )?track|left the track|outside the track|cut (the )?(corner|chicane)|advantage/i],
  ["yellow_flag", /yellow/i],
  ["red_flag", /red flag/i],
  ["safety_car_vsc", /safety car|\bvsc\b|\bsc\b/i],
  ["blue_flags", /blue flag/i],
  ["start_procedure", /false start|jump(ed)? start|grid box|formation/i],
  ["erratic_driving", /weav|change of direction|brake[- ]?test|erratic|moving under braking|dangerous/i],
  ["pit_entry_exit", /pit (entry|exit)|crossed the line|white line/i],
];

export function guessOffence(text: string): string | null {
  for (const [o, re] of OFFENCE_HINTS) if (re.test(text)) return o;
  return null;
}
