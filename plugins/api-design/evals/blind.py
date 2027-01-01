#!/usr/bin/env python3
"""Blind an iteration's answers for grading, and write grades back.

blind.py prepare <iteration_dir>
    Copies every run's outputs/response.md to
    <iteration_dir>/_blind/eval-XX/sample-NN.md in a shuffled order
    (seeded by eval name) and writes the label -> run mapping to
    <iteration_dir>/_blind/key.json. Graders see only the samples.

blind.py apply <iteration_dir> <grades.json>
    grades.json: {"<eval dir name>": {"sample-NN": [{"text", "passed", "evidence"}, ...]}}
    Writes grading.json into each run dir in the schema that
    aggregate_benchmark.py and the viewer read.
"""

import json
import random
import shutil
import sys
from pathlib import Path

from run_evals import completed


def runs(iteration: Path):
    for model_dir in sorted(
        p for p in iteration.iterdir() if p.is_dir() and not p.name.startswith("_")
    ):
        for eval_dir in sorted(model_dir.glob("eval-*")):
            for run_dir in sorted(eval_dir.glob("*/run-*")):
                yield eval_dir.name, run_dir


def prepare(iteration: Path):
    blind = iteration / "_blind"
    if blind.exists():
        shutil.rmtree(blind)
    # Create it up front: if every run is skipped, key.json is still written (empty).
    blind.mkdir(parents=True)
    by_eval = {}
    skipped = []
    for eval_name, run_dir in runs(iteration):
        # Failed, timed-out or empty runs are infrastructure problems, not samples.
        if completed(run_dir) is None:
            skipped.append(str(run_dir))
            continue
        by_eval.setdefault(eval_name, []).append(run_dir)
    for d in skipped:
        print(f"warning: skipping incomplete run {d}", file=sys.stderr)
    key = {}
    for eval_name, dirs in by_eval.items():
        rng = random.Random(eval_name)
        dirs = dirs[:]
        rng.shuffle(dirs)
        out = blind / eval_name
        out.mkdir(parents=True)
        for i, d in enumerate(dirs, 1):
            label = f"sample-{i:02d}"
            shutil.copy(d / "outputs" / "response.md", out / f"{label}.md")
            key.setdefault(eval_name, {})[label] = str(d)
    (blind / "key.json").write_text(json.dumps(key, indent=2))
    print(json.dumps({k: len(v) for k, v in key.items()}, indent=2))


def apply(iteration: Path, grades_path: Path):
    key = json.loads((iteration / "_blind" / "key.json").read_text())
    grades = json.loads(grades_path.read_text())
    written = 0
    for eval_name, samples in grades.items():
        for label, exps in samples.items():
            run_dir = Path(key[eval_name][label])
            passed = sum(1 for e in exps if e["passed"])
            run = json.loads((run_dir / "run.json").read_text())
            timing = json.loads((run_dir / "timing.json").read_text())
            grading = {
                "expectations": exps,
                "summary": {
                    "passed": passed,
                    "failed": len(exps) - passed,
                    "total": len(exps),
                    "pass_rate": round(passed / len(exps), 4) if exps else 0.0,
                },
                "execution_metrics": {
                    "tool_calls": run["tool_counts"],
                    "total_tool_calls": sum(run["tool_counts"].values()),
                    "errors_encountered": 0 if run["exit_code"] == 0 else 1,
                    "output_chars": run["answer_chars"],
                },
                "timing": {"total_duration_seconds": timing["total_duration_seconds"]},
                "skill_triggered": run["skill_triggered"],
            }
            (run_dir / "grading.json").write_text(json.dumps(grading, indent=2))
            written += 1
    print(f"wrote {written} grading.json files")


if __name__ == "__main__":
    # Resolve so key.json holds absolute paths that work from any cwd.
    cmd, it = sys.argv[1], Path(sys.argv[2]).resolve()
    prepare(it) if cmd == "prepare" else apply(it, Path(sys.argv[3]))
