# Precedent

**[Try it live](https://steward-precedents.vercel.app)**: no sign-up needed.

[![Precedent home page](docs/images/home.jpg)](https://steward-precedents.vercel.app)

**What did the stewards do last time?** A free, public search of Formula One stewards' decisions, built from the
FIA's published decision documents. No sign-up.

Describe an incident (or pick one from this weekend) and Precedent finds the most similar past stewards' decisions,
shows what each one got with a link to the FIA document, and predicts the penalty with a probability built from
those cases. The circuit map pins every decision at the turn where it happened.

Live: https://steward-precedents.vercel.app. Scorecard: `/scorecard`. Live exam: `/exam`.

## Why this exists

Every race weekend fans and writers argue that a penalty was inconsistent with an earlier one. The FIA keeps its own precedent archive internal;
the public only has the decision PDFs, one by one. Precedent reads all of them and puts them side by side.

## How accurate it is

Held-out test: each season of 2025 and 2026 is predicted by an engine trained only on the seasons before it
(from 2023), from the incident as the FIA described it before the outcome (session, Fact, Infringement). Settings were
tuned on 2024 only. The baseline knows the offence and always says its most common penalty.

| On-track judgement calls, 2025-2026 (401 incidents) | Right first time | In top two | Log loss |
|---|---|---|---|
| Precedent engine (published) | 58% | 75% | 1.227 |
| Logistic model alone | 59% | 75% | 1.207 |
| Precedent vote alone | 42% | 66% | 1.590 |
| Baseline: most common for the offence | 40% | 59% | 1.634 |

On all 555 held-out decisions, including fixed-tariff offences, the engine is right 67% of the time against 48%.

Where it is wrong:
- The stewards change tariffs. In 2026 "exceeded the time limit between the Safety Car lines" got warnings where
  earlier seasons got reprimands, and the engine said reprimand with confidence, several times.
- Erratic driving (32%) and yellow flags (45%, behind the 50% baseline) are poorly predicted: the Fact rarely says
  how dangerous the move was, and that is what decides the penalty.
- Track-limits lap deletions written as a table of cars and times parse badly and are predicted as no further action.
- The logistic model alone is slightly better than the published blend; the blend is kept because its precedents are
  what the page shows as the reasoning.

The full scorecard, with calibration, per-offence results, confusion and the worst misses, is on `/scorecard`.

## How it works

`engine/stewards/` (Python):

| Module | What it does |
|---|---|
| `fetch.py` | Polite, cached crawl of the FIA's public F1 document pages (one request every 3 s or slower, backs off on 429) |
| `parse.py` | Decision PDF -> structured incident: driver, session, Fact, Infringement, Decision, Reason, cited articles, turn, penalty class, offence class by rules |
| `llm.py` | Merges into `data/corpus.jsonl`. Optional offline labelling with a local Ollama model for incidents the rules leave in a generic bucket: not used yet, because llama3.2 got about 3 of 8 hand-checked labels right and llama3 8B was too slow, so offences are labelled by rules |
| `model.py` | TF-IDF retrieval + precedent vote + logistic model; held-out backtest against the "most common penalty for the offence" baseline |
| `export.py` | Everything the browser needs to run the same engine (`web/public/data/model.json`) and parity fixtures |
| `circuits.py` | Circuit outlines (bacinger/f1-circuits, MIT) with turn positions estimated from the outline's sharpest bends |
| `live.py` | The live exam: predicts each summons before its decision is published, then scores it |

`web/` (Next.js 16, Tailwind 4): the lookup, the live exam ledger and the scorecard. `web/src/lib/engine.ts` is a
browser port of the engine, checked against Python by `parity.test.ts`. No paid API is in the request path: every
prediction runs in the visitor's browser.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install requests pypdf numpy scikit-learn pytest ruff playwright
PYTHONPATH=engine .venv/bin/python -m stewards.fetch index      # event pages -> data/index.json
PYTHONPATH=engine .venv/bin/python -m stewards.fetch pdf        # ~680 MB of decision PDFs, rate-limited
PYTHONPATH=engine .venv/bin/python -m stewards.parse            # -> data/incidents.jsonl
PYTHONPATH=engine .venv/bin/python -m stewards.llm merge          # -> data/corpus.jsonl (rules only unless data/labels.jsonl exists)
PYTHONPATH=engine .venv/bin/python -m stewards.model backtest   # scorecard
PYTHONPATH=engine .venv/bin/python -m stewards.model export     # browser model
PYTHONPATH=engine .venv/bin/python -m stewards.circuits
cd web && npm install && npm run dev
```

Checks: `pytest`, `ruff check engine tests`, `node --experimental-strip-types web/src/lib/parity.test.ts`,
`npm run build`, and `python tests/e2e/journey.py --web http://localhost:3701` against `next start -p 3701`.

## Data and limits

Source: the FIA's public stewards' decision documents (each case links to its PDF). The FIA lists 2,065 decision
documents for 2019-2026; the FIA throttles downloads, so the corpus fills in season by season, newest first, with
Internet Archive copies when the FIA says to slow down. The scorecard page shows, per season, how many are downloaded
and parsed; seasons with only a handful parsed are searchable but left out of the backtest. Circuit outlines from
[bacinger/f1-circuits](https://github.com/bacinger/f1-circuits) (MIT); turn positions are estimated from the outline,
so a pin can sit one corner off. Independent and non-commercial; not affiliated with the FIA, Formula 1 or any team.

## Licence

MIT
