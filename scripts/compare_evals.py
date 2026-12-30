"""Compare eval runs against a baseline, with 95% error bars and significance tests.

For each metric: every run's rate with a bootstrap interval, then each run minus the
baseline, question by question (paired bootstrap), and for yes/no metrics a McNemar p-value.
Writes the tables to evals/comparison.md for the report. Reads only the saved results.csv
files, so it's free and instant to rerun.

Run from the repo root:
    python scripts/compare_evals.py baseline tokenizer-fix dedupe chunks150
    python scripts/compare_evals.py baseline baseline-repeat         # run-to-run noise, same setup
    python scripts/compare_evals.py baseline --calibrate             # your grades vs the judge's
"""
from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from due_diligent import config
from due_diligent.stats import agreement, bootstrap_ci, mcnemar_exact, paired_bootstrap_diff

# metric name: (how to get one value per question from results.csv, is it yes/no?)
METRICS = {
    "hit_rate": (lambda r: r["hit"].map({True: 1.0, False: 0.0, "True": 1.0, "False": 0.0}), True),
    "keyword_hit_20": (lambda r: r["keyword_rank"].notna().astype(float).where(r["hit"].notna()), True),
    "accuracy": (lambda r: r["correct"], False),
    "numeric_accuracy": (lambda r: r["correct"].where(r["kind"] == "numeric"), True),
    "written_accuracy": (lambda r: r["correct"].where((r["kind"] != "numeric") & (r["expect"] == "answer")), False),
    "citation_support": (lambda r: r["citation_support"], False),
}


def load(name: str) -> pd.DataFrame:
    path = Path(config.EVAL_RUNS_DIR) / name / "results.csv"
    if not path.exists():
        raise SystemExit(f"No results at {path}: run python scripts/run_eval.py {name} first.")
    return pd.read_csv(path).set_index("id")


def pct(x: float) -> str:
    return "–" if pd.isna(x) else f"{x * 100:.0f}%"


def interval(mean: float, low: float, high: float, signed: bool = False) -> str:
    if pd.isna(mean):
        return "–"
    sign = "+" if signed and mean > 0 else ""
    return f"{sign}{mean * 100:.0f} [{low * 100:+.0f}, {high * 100:+.0f}]" if signed \
        else f"{pct(mean)} [{pct(low)}, {pct(high)}]"


def compare(names: list[str]) -> str:
    runs = {name: load(name) for name in names}
    baseline_name = names[0]
    ids = runs[baseline_name].index
    for name, run in runs.items():
        if not run.index.equals(ids):
            raise SystemExit(f"{name} doesn't have the same questions as {baseline_name}; "
                             "paired comparisons need the same question set.")

    lines = ["## Each run, with 95% bootstrap intervals", "",
             "| metric | " + " | ".join(names) + " |", "|---|" + "---|" * len(names)]
    for metric, (values_of, _) in METRICS.items():
        cells = [interval(*bootstrap_ci(values_of(run))) for run in runs.values()]
        lines.append(f"| {metric} | " + " | ".join(cells) + " |")

    lines += ["", f"## Change vs {baseline_name}, in percentage points (paired, 95% interval)", "",
              "A change is only clearly real if its interval doesn't include 0. "
              "p is McNemar's exact test (yes/no metrics only); fixed/broken count the questions that flipped.", "",
              "| metric | " + " | ".join(names[1:]) + " |", "|---|" + "---|" * (len(names) - 1)]
    base = runs[baseline_name]
    for metric, (values_of, binary) in METRICS.items():
        cells = []
        for name in names[1:]:
            before, after = values_of(base), values_of(runs[name])
            cell = interval(*paired_bootstrap_diff(before, after), signed=True)
            if binary:
                fixed, broken, p = mcnemar_exact(before, after)
                cell += f", +{fixed}/-{broken}, p={p:.2f}"
            cells.append(cell)
        lines.append(f"| {metric} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def calibrate(name: str) -> str:
    """Your hand grades vs the judge's on one run: agreement, kappa and every disagreement."""
    run = load(name)
    graded = run[run["hand_grade"].notna() & (run["hand_grade"].astype(str).str.strip() != "")]
    if graded.empty:
        raise SystemExit(f"Fill in hand_grade (yes / partly / no) in {config.EVAL_RUNS_DIR}/{name}/results.csv first.")
    hand = graded["hand_grade"].astype(str).str.strip().str.lower()
    share, kappa, n = agreement(list(hand), list(graded["judge_grade"]))
    lines = [f"## Judge vs hand grades on {name}", "",
             f"Agreement {share:.0%} on {n} answers, Cohen's kappa {kappa:.2f}.", "",
             "| id | yours | judge | judge's reason |", "|---|---|---|---|"]
    for qid, row in graded.iterrows():
        if hand[qid] != row["judge_grade"]:
            lines.append(f"| {qid} | {hand[qid]} | {row['judge_grade']} | {row['judge_reason']} |")
    if "hand_citations_ok" in graded:
        cites = graded["hand_citations_ok"].dropna().astype(str).str.strip().str.lower()
        cites = cites[cites.isin(["yes", "no"])]
        if len(cites):
            judge_ok = graded.loc[cites.index, "citation_support"].eq(1.0).map({True: "yes", False: "no"})
            share, kappa, n = agreement(list(cites), list(judge_ok))
            lines += ["", f"Citations (yours: all supported? vs judge: support = 100%): "
                          f"agreement {share:.0%} on {n}, kappa {kappa:.2f}."]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("runs", nargs="+", help="run names; the first is the baseline")
    parser.add_argument("--calibrate", action="store_true", help="compare hand grades with the judge on the first run")
    parser.add_argument("--out", default="evals/comparison.md")
    args = parser.parse_args()

    report = calibrate(args.runs[0]) if args.calibrate else compare(args.runs)
    print(report)
    if not args.calibrate:
        Path(args.out).write_text(report + "\n")
        print(f"\nSaved to {args.out}")


if __name__ == "__main__":
    main()