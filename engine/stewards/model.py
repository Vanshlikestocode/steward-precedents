"""Precedent retrieval and penalty prediction from the incident description alone.

Input text = session + Fact + Infringement (what is known before the stewards decide). The Decision and Reason are
never model inputs. Three predictors are scored on held-out seasons, each trained only on earlier seasons:

  baseline  most common penalty for that offence in the training seasons (its smoothed frequency as probability)
  precedent the k most similar past decisions vote, weighted by similarity (the engine shown on the site)
  model     logistic regression on the same text features, blended with the precedent vote

  python -m stewards.model backtest     # reports/backtest.json + web/public/data/scorecard.json
  python -m stewards.model export       # web/public/data/model.json (all seasons, for the browser)
"""

from __future__ import annotations

import argparse
import json
import math
from collections import Counter
from pathlib import Path

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

from .fetch import DATA
from .parse import OFFENCE_NAMES, OFFENCES, ON_TRACK, PENALTY_NAMES

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web" / "public" / "data"
# Penalty classes the site predicts. Rare severe outcomes are pooled; "other" decisions are not predicted.
CLASSES = ["nfa", "warning", "reprimand", "fine", "time_5s", "time_10s", "grid", "lap_deleted", "severe"]
CLASS_NAMES = {**{k: PENALTY_NAMES[k] for k in CLASSES if k in PENALTY_NAMES}, "severe": "Drive-through, stop-go, DSQ or longer time penalty"}
SEVERITY = {"nfa": 0, "warning": 1, "reprimand": 1, "fine": 1, "lap_deleted": 2, "time_5s": 3, "time_10s": 4, "grid": 5, "severe": 6}
SESSION_WORDS = {"race": "race", "sprint": "sprint race", "qualifying": "qualifying", "sprint_quali": "sprint qualifying",
                 "practice": "practice", "other": ""}


def target(inc: dict) -> str | None:
    p = inc["penalty"]
    if p in ("drive_through", "dsq", "time_other"):
        return "severe"
    return p if p in CLASSES else None


def text_of(inc: dict) -> str:
    """What is known before the decision: session, Fact, Infringement, and the offence class read from them."""
    return query_text(inc["session_class"], f"{inc['fact']} {inc['infringement']}", inc.get("offence"))


def query_text(session: str, text: str, offence: str | None) -> str:
    return f"{SESSION_WORDS.get(session, '')} {text} {OFFENCE_NAMES.get(offence or '', '')}"


def load(path: Path = DATA / "corpus.jsonl") -> list[dict]:
    return [r for r in (json.loads(line) for line in path.open()) if target(r)]


class Engine:
    def __init__(self, k: int = 12, power: float = 2.0, prior: float = 1.0, c: float = 4.0, blend: float = 0.5):
        self.k, self.power, self.prior, self.c, self.blend = k, power, prior, c, blend

    def fit(self, train: list[dict]) -> Engine:
        self.train = train
        self.vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, token_pattern=r"(?u)\b\w\w+\b")
        self.X = self.vec.fit_transform([text_of(r) for r in train])
        self.y = np.array([CLASSES.index(target(r)) for r in train])
        counts = np.bincount(self.y, minlength=len(CLASSES)) + 1.0
        self.global_prior = counts / counts.sum()
        self.by_offence = {}
        for o in OFFENCES:
            ys = [CLASSES.index(target(r)) for r in train if r["offence"] == o]
            c = np.bincount(np.array(ys, dtype=int), minlength=len(CLASSES)) + self.prior * self.global_prior * len(CLASSES)
            self.by_offence[o] = c / c.sum()
        present = sorted(set(self.y))
        self.lr = LogisticRegression(C=self.c, max_iter=3000)
        self.lr.fit(self.X, self.y)
        self.lr_classes = present
        return self

    def baseline(self, inc: dict) -> np.ndarray:
        return self.by_offence.get(inc["offence"], self.global_prior)

    def neighbours(self, q) -> tuple[np.ndarray, np.ndarray]:
        sims = (self.X @ q.T).toarray().ravel()
        idx = np.argsort(-sims, kind="stable")[: self.k]
        return idx, sims[idx]

    def precedent(self, inc: dict, q=None) -> np.ndarray:
        q = self.vec.transform([text_of(inc)]) if q is None else q
        idx, s = self.neighbours(q)
        w = np.clip(s, 0, None) ** self.power
        p = self.prior * self.baseline(inc) * 0.5  # a weak pull toward the offence's usual outcome
        for i, wi in zip(idx, w):
            p = p.copy()
            p[self.y[i]] += wi
        return p / p.sum()

    def logistic(self, q) -> np.ndarray:
        p = np.full(len(CLASSES), 1e-6)
        p[self.lr_classes] = self.lr.predict_proba(q)[0]
        return p / p.sum()

    def predict(self, inc: dict) -> dict:
        q = self.vec.transform([text_of(inc)])
        pp, pl = self.precedent(inc, q), self.logistic(q)
        pm = self.blend * pl + (1 - self.blend) * pp
        return {"baseline": self.baseline(inc), "precedent": pp, "logistic": pl, "model": pm / pm.sum()}


def scores(probs: list[np.ndarray], ys: list[int]) -> dict:
    P, y = np.array(probs), np.array(ys)
    onehot = np.eye(len(CLASSES))[y]
    top = P.argmax(1)
    top2 = np.argsort(-P, 1)[:, :2]
    sev = np.array([SEVERITY[c] for c in CLASSES])
    return {"n": len(y), "accuracy": float((top == y).mean()), "top2": float((top2 == y[:, None]).any(1).mean()),
            "log_loss": float(-np.log(np.clip(P[np.arange(len(y)), y], 1e-9, 1)).mean()),
            "brier": float(((P - onehot) ** 2).sum(1).mean()),
            "severity_mae": float(np.abs(sev[top] - sev[y]).mean())}


def evaluate(rows: list[dict], test_season: int, params: dict, keep: bool = False) -> tuple[dict, list[dict]]:
    train = [r for r in rows if r["season"] < test_season]
    test = [r for r in rows if r["season"] == test_season]
    eng = Engine(**params).fit(train)
    out = {m: [] for m in ("baseline", "precedent", "logistic", "model")}
    ys, preds = [], []
    for r in test:
        p = eng.predict(r)
        y = CLASSES.index(target(r))
        ys.append(y)
        for m, v in out.items():
            v.append(p[m])
        if keep:
            preds.append({"id": r["id"], "season": r["season"], "event": r["event"], "offence": r["offence"], "on_track": r["offence"] in ON_TRACK,
                          "fact": r["fact"], "actual": CLASSES[y], "predicted": CLASSES[int(p["model"].argmax())],
                          "p_actual": float(p["model"][y]), "p_top": float(p["model"].max()),
                          "baseline": CLASSES[int(p["baseline"].argmax())], "baseline_p": float(p["baseline"].max()), "url": r["url"]})
    return {m: (out[m], ys) for m in out}, preds


def backtest(rows: list[dict], seasons: list[int], params: dict) -> dict:
    allp = {m: ([], []) for m in ("baseline", "precedent", "logistic", "model")}
    sub = {m: ([], []) for m in allp}
    preds = []
    by_season = {}
    for s in seasons:
        res, pr = evaluate(rows, s, params, keep=True)
        preds += pr
        by_season[s] = {m: scores(*res[m]) for m in res}
        on = [p["on_track"] for p in pr]
        for m in res:
            allp[m][0].extend(res[m][0])
            allp[m][1].extend(res[m][1])
            sub[m][0].extend(x for x, o in zip(res[m][0], on) if o)
            sub[m][1].extend(x for x, o in zip(res[m][1], on) if o)
    return {"all": {m: scores(*allp[m]) for m in allp}, "on_track": {m: scores(*sub[m]) for m in sub},
            "by_season": by_season, "predictions": preds}


def tune(rows: list[dict], season: int) -> dict:
    """Pick hyperparameters on one season (trained on the seasons before it) by log loss; test seasons never touch this."""
    best, best_ll = None, math.inf
    for k in (8, 12, 20):
        for power in (1.0, 2.0, 4.0):
            for c in (1.0, 4.0, 16.0):
                for blend in (0.25, 0.5, 0.75):
                    params = {"k": k, "power": power, "c": c, "blend": blend}
                    res, _ = evaluate(rows, season, params)
                    ll = scores(*res["model"])["log_loss"]
                    if ll < best_ll:
                        best, best_ll = params, ll
    print(f"tuned on {season}: {best} (log loss {best_ll:.3f})")
    return best


def per_offence(preds: list[dict]) -> list[dict]:
    out = []
    for o in OFFENCES:
        ps = [p for p in preds if p["offence"] == o]
        if len(ps) < 5:
            continue
        out.append({"offence": o, "n": len(ps), "model": sum(p["predicted"] == p["actual"] for p in ps) / len(ps),
                    "baseline": sum(p["baseline"] == p["actual"] for p in ps) / len(ps),
                    "outcomes": dict(Counter(p["actual"] for p in ps).most_common())})
    return sorted(out, key=lambda r: -r["n"])


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["backtest", "export"])
    a = ap.parse_args()
    rows = load()
    params_file = ROOT / "reports" / "params.json"
    if a.cmd == "backtest":
        counts = Counter(r["season"] for r in rows)
        have = sorted(s for s, n in counts.items() if n >= 50)
        rows = [r for r in rows if r["season"] in have]  # a season with only a handful of documents parsed is left out of the backtest
        # tune on 2023 when earlier full seasons exist to train it; with only recent seasons, on the second one
        tune_season = 2023 if have[0] < 2023 else have[1]
        params = tune(rows, tune_season)
        seasons = [s for s in have if s > tune_season]
        bt = backtest(rows, seasons, params)
        (ROOT / "reports").mkdir(exist_ok=True)
        params_file.write_text(json.dumps(params))
        worst = sorted([p for p in bt["predictions"] if p["on_track"]], key=lambda p: p["p_actual"])[:15]
        card = {"params": params, "seasons": seasons, "tune_season": tune_season, "trained_from": min(r["season"] for r in rows),
                "classes": CLASSES, "class_names": CLASS_NAMES, "all": bt["all"], "on_track": bt["on_track"],
                "by_season": bt["by_season"], "per_offence": per_offence(bt["predictions"]), "worst": worst,
                "confusion": confusion(bt["predictions"]), "calibration": calibration(bt["predictions"])}
        (ROOT / "reports" / "backtest.json").write_text(json.dumps(bt, indent=1, default=float))
        WEB.mkdir(parents=True, exist_ok=True)
        (WEB / "scorecard.json").write_text(json.dumps(card, default=float))
        for scope in ("all", "on_track"):
            print(scope)
            for m, s in card[scope].items():
                print(f"  {m:10s} n={s['n']} acc {s['accuracy']:.3f} top2 {s['top2']:.3f} logloss {s['log_loss']:.3f} "
                      f"brier {s['brier']:.3f} sevMAE {s['severity_mae']:.2f}")
    else:
        from .export import export

        export(rows, json.loads(params_file.read_text()))


def calibration(preds: list[dict]) -> dict:
    """Top-choice probability against how often the top choice was right, in 10-point bins (on-track cases)."""
    out = {}
    for name, pk, ck in (("model", "p_top", "predicted"), ("baseline", "baseline_p", "baseline")):
        bins = []
        for lo in np.arange(0, 1, 0.1):
            ps = [p for p in preds if p["on_track"] and lo <= p[pk] < lo + 0.1]
            if len(ps) >= 5:
                bins.append({"p": float(np.mean([p[pk] for p in ps])), "hit": sum(p[ck] == p["actual"] for p in ps) / len(ps), "n": len(ps)})
        out[name] = bins
    return out


def confusion(preds: list[dict]) -> list[list[int]]:
    m = [[0] * len(CLASSES) for _ in CLASSES]
    for p in preds:
        if p["on_track"]:
            m[CLASSES.index(p["actual"])][CLASSES.index(p["predicted"])] += 1
    return m


if __name__ == "__main__":
    main()
