#!/usr/bin/env python3
"""Blind an iteration's answers for grading, and write grades back.

blind.py prepare <iteration_dir> [--force] [--no-input-check]
    Copies each usable run's outputs/response.md to
    <iteration_dir>/_blind/eval-XX/sample-NN.md in a shuffled order (seeded
    by eval name). Hand graders only _blind/. The label -> run mapping goes
    to <iteration_dir>/_blind_key.json, outside _blind/, so a grader can't
    read which config wrote which sample.

    A run is skipped, with a warning, if:
    - it didn't finish cleanly;
    - it was made from a different prompt or input files than evals.json has
      now (--no-input-check allows runs from before run.json recorded inputs);
    - it was made with different plugin contents than the newest run of the
      same model/eval/config, e.g. a leftover run-2 from before a skill edit.
    Preparing also deletes every grading.json in the iteration, so only runs
    in the new key can carry grades. It refuses to replace an existing
    _blind/ without --force, because re-preparing reshuffles labels and any
    grades made against the old key would land on the wrong runs.

blind.py apply <iteration_dir> <grades.json>
    grades.json: {"<eval dir name>": {"sample-NN": [{"text", "passed", "evidence"}, ...]}}
    Writes grading.json into each run dir in the schema that
    aggregate_benchmark.py and the viewer read. Before writing anything, it
    checks every label against the key, that each run's answer is still the
    one the grader saw, and that each expectation has a string "text" and a
    bool "passed". If any check fails, nothing is written.
"""

import argparse
import hashlib
import json
import random
import shutil
import sys
import tempfile
from pathlib import Path

from run_evals import EVALS_DIR, completed, inputs_hash, write_json_atomic

KEY_NAME = "_blind_key.json"


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def real_dirs(parent: Path, pattern: str):
    # Skip symlinks: everything written here must stay inside the iteration.
    return sorted(p for p in parent.glob(pattern) if p.is_dir() and not p.is_symlink())


def runs(iteration: Path):
    for model_dir in real_dirs(iteration, "*"):
        if model_dir.name.startswith("_"):
            continue
        for eval_dir in real_dirs(model_dir, "eval-*"):
            for config_dir in real_dirs(eval_dir, "*"):
                for run_dir in real_dirs(config_dir, "run-*"):
                    yield eval_dir.name, run_dir


def load_info(run_dir: Path) -> dict:
    try:
        return json.loads((run_dir / "run.json").read_text())
    except (OSError, json.JSONDecodeError):
        return {}


def prepare(iteration: Path, force: bool = False, input_check: bool = True):
    iteration = iteration.resolve()
    blind = iteration / "_blind"
    key_path = iteration / KEY_NAME
    if (blind.exists() or key_path.exists()) and not force:
        sys.exit(
            f"{blind} already exists. Re-preparing reshuffles the labels, so grades "
            "made against the current key would land on the wrong runs. "
            "Pass --force if you mean it."
        )
    evals = json.loads((EVALS_DIR / "evals.json").read_text())["evals"]
    by_dir = {f"eval-{e['id']:02d}-{e['name']}": e for e in evals}

    all_runs = list(runs(iteration))
    # Newest plugin hash per model/eval/config group, by run.json mtime.
    newest = {}
    for _, run_dir in all_runs:
        info = load_info(run_dir)
        if not info:
            continue
        group = run_dir.parent
        mtime = (run_dir / "run.json").stat().st_mtime
        if group not in newest or mtime > newest[group][0]:
            newest[group] = (mtime, info.get("plugin_hash"))

    by_eval, skipped = {}, []
    for eval_name, run_dir in all_runs:
        ev = by_dir.get(eval_name)
        if ev is None:
            skipped.append((run_dir, "eval no longer in evals.json"))
            continue
        expect = {"inputs": inputs_hash(ev)} if input_check else {}
        group = run_dir.parent
        if group in newest:
            expect["plugin_hash"] = newest[group][1]
        # Failed, timed-out or empty runs are infrastructure problems, not
        # samples; runs made from an older prompt or skill would be graded
        # next to runs they shouldn't be compared with.
        if completed(run_dir, expect) is None:
            skipped.append(
                (
                    run_dir,
                    "incomplete, or made from older eval inputs or plugin contents",
                )
            )
            continue
        by_eval.setdefault(eval_name, []).append(run_dir)
    for d, why in skipped:
        print(f"warning: skipping {d}: {why}", file=sys.stderr)

    # Build into a temp dir and swap it in at the end, so a failure part-way
    # never leaves a half-built _blind/ behind.
    tmp = Path(tempfile.mkdtemp(dir=iteration, prefix="._blind."))
    try:
        key = {}
        for eval_name, dirs in by_eval.items():
            rng = random.Random(eval_name)
            dirs = dirs[:]
            rng.shuffle(dirs)
            out = tmp / eval_name
            out.mkdir()
            for i, d in enumerate(dirs, 1):
                label = f"sample-{i:02d}"
                src = d / "outputs" / "response.md"
                sample = out / f"{label}.md"
                shutil.copy(src, sample)
                # Hash what the grader will see, not the source, which a
                # concurrent rerun could replace after the copy.
                key.setdefault(eval_name, {})[label] = {
                    "run": str(d),
                    "sha256": sha(sample),
                }
    except BaseException:
        shutil.rmtree(tmp, ignore_errors=True)
        raise
    # Only runs in the new key may carry grades.
    for _, run_dir in all_runs:
        g = run_dir / "grading.json"
        if g.is_file() or g.is_symlink():
            g.unlink()
    if blind.exists():
        shutil.rmtree(blind)
    tmp.rename(blind)
    write_json_atomic(key_path, key)
    print(json.dumps({k: len(v) for k, v in key.items()}, indent=2))


def valid_expectations(exps) -> bool:
    return isinstance(exps, list) and all(
        isinstance(e, dict)
        and isinstance(e.get("text"), str)
        and isinstance(e.get("passed"), bool)
        for e in exps
    )


def apply(iteration: Path, grades_path: Path):
    iteration = iteration.resolve()
    key_path = iteration / KEY_NAME
    if not key_path.is_file():
        sys.exit(
            f"{key_path} not found; run prepare first (older blind.py versions kept it in _blind/)"
        )
    key = json.loads(key_path.read_text())
    grades = json.loads(grades_path.read_text())

    # Validate everything first, so a bad entry can't leave a half-applied state.
    plan, problems = [], []
    for eval_name, samples in grades.items():
        for label, exps in (samples or {}).items():
            entry = key.get(eval_name, {}).get(label)
            if entry is None:
                problems.append(f"{eval_name}/{label}: not in the key")
                continue
            if not isinstance(entry, dict) or not {"run", "sha256"} <= entry.keys():
                problems.append(
                    f"{eval_name}/{label}: key is from an older blind.py; re-run prepare --force"
                )
                continue
            run_dir = Path(entry["run"])
            if run_dir.resolve() != run_dir or not run_dir.is_relative_to(iteration):
                problems.append(
                    f"{eval_name}/{label}: {run_dir} is outside {iteration}"
                )
                continue
            answer = run_dir / "outputs" / "response.md"
            if not answer.is_file() or sha(answer) != entry["sha256"]:
                problems.append(
                    f"{eval_name}/{label}: {run_dir} no longer holds the answer that was graded"
                )
                continue
            if not valid_expectations(exps):
                problems.append(
                    f"{eval_name}/{label}: expectations must be a list of {{text: str, passed: bool, ...}}"
                )
                continue
            plan.append((run_dir, exps))
    if problems:
        sys.exit("refusing to write any grades:\n  " + "\n  ".join(problems))

    for run_dir, exps in plan:
        passed = sum(1 for e in exps if e["passed"])
        run = load_info(run_dir)
        tools = run.get("tool_counts", {})
        grading = {
            "expectations": exps,
            "summary": {
                "passed": passed,
                "failed": len(exps) - passed,
                "total": len(exps),
                "pass_rate": round(passed / len(exps), 4) if exps else 0.0,
            },
            "execution_metrics": {
                "tool_calls": tools,
                "total_tool_calls": sum(tools.values()),
                "errors_encountered": 0 if run.get("exit_code") == 0 else 1,
                "output_chars": run.get("answer_chars", 0),
            },
            # No "timing" key on purpose: aggregate_benchmark.py then reads
            # timing.json, which has both duration and real token counts.
            "skill_triggered": run.get("skill_triggered", False),
        }
        write_json_atomic(run_dir / "grading.json", grading)
    print(f"wrote {len(plan)} grading.json files")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare", help="blind an iteration's answers")
    p.add_argument("iteration", type=Path)
    p.add_argument("--force", action="store_true", help="replace an existing _blind/")
    p.add_argument(
        "--no-input-check",
        action="store_true",
        help="accept runs made before run.json recorded their inputs",
    )
    a_ = sub.add_parser("apply", help="write grades back into the run dirs")
    a_.add_argument("iteration", type=Path)
    a_.add_argument("grades", type=Path)
    a = ap.parse_args()
    # Resolve so the key holds absolute paths that work from any cwd.
    it = a.iteration.expanduser().resolve()
    if a.cmd == "prepare":
        prepare(it, force=a.force, input_check=not a.no_input_check)
    else:
        apply(it, a.grades.expanduser())


if __name__ == "__main__":
    main()
