#!/usr/bin/env python3
"""Run the api-review evals through `claude -p` and record results.

Each run happens in a fresh scratch directory that holds only the eval's
input files. `--setting-sources project` plus a directory with no project
settings keeps the user's installed plugins (including any installed copy
of api-design) out of the run, so a config sees only the plugin passed via
--plugin-dir.

Layout written (the skill-creator's aggregate_benchmark.py and
generate_review.py read it):

  <workspace>/iteration-<N>/<model>/eval-<id>-<name>/eval_metadata.json
  <workspace>/iteration-<N>/<model>/eval-<id>-<name>/<config>/run-<k>/
      outputs/response.md   final answer
      transcript.jsonl      raw stream-json
      transcript.md         prompt, tool calls, answer
      timing.json           duration and tokens
      run.json              skill_triggered, tool counts, exit code, inputs

<model> is the model ID without the "claude-" prefix (e.g. opus-5-6), so two
versions of the same family never share a directory.

Rerunning the same command resumes. A run is reused only if it finished
cleanly (exit 0, a non-error result, a non-empty answer) and was made with
the same plugin path, prompt and input files. Any other run directory is
cleared, including a stale grading.json, and run again.

Usage:
  run_evals.py --workspace DIR --iteration 1 \\
      --config no_skill= --config old_skill=/path/to/old-plugin \\
      --models claude-opus-5-6,claude-sonnet-5-6 --reps 2 --parallel 8
"""

import argparse
import concurrent.futures as cf
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
# Config names and model IDs become directory names, and retries delete run
# dirs. Allow only a single safe path component.
SAFE_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]*")
TOOLS = "Read,Glob,Grep,Skill"
SKILL_NAME = "api-review"


def model_dir(model: str) -> str:
    # Keep the version: opus-4-6 and opus-5-6 must not share results.
    return model.removeprefix("claude-")


def inputs_hash(ev: dict) -> str:
    """Hash the prompt and input files, so editing an eval invalidates old runs."""
    h = hashlib.sha256(ev["prompt"].encode())
    for f in ev.get("files", []):
        h.update(f.encode())
        h.update((EVALS_DIR / f).read_bytes())
    return h.hexdigest()[:16]


def completed(run_dir: Path, plugin=None, inputs=None):
    """Return the saved run.json if the run finished cleanly, else None.

    When plugin/inputs are given, a run made with a different plugin path or
    different eval inputs also counts as not done.
    """
    try:
        info = json.loads((run_dir / "run.json").read_text())
    except (OSError, json.JSONDecodeError):
        return None
    ok = (
        info.get("exit_code") == 0
        and not info.get("is_error", False)
        and info.get("answer_chars", 0) > 0
    )
    if plugin is not None and info.get("plugin") != plugin:
        ok = False
    if inputs is not None and info.get("inputs") != inputs:
        ok = False
    return info if ok else None


def run_one(job, workspace: Path, iteration: int, timeout: int) -> dict:
    ev, model, config, plugin, rep = job
    eval_dir = (
        workspace
        / f"iteration-{iteration}"
        / model_dir(model)
        / f"eval-{ev['id']:02d}-{ev['name']}"
    )
    run_dir = eval_dir / config / f"run-{rep}"
    inputs = inputs_hash(ev)
    done = completed(run_dir, plugin, inputs)
    if done:
        return done
    # Start clean, so nothing from a failed attempt (e.g. grading.json) survives.
    if run_dir.exists():
        shutil.rmtree(run_dir)
    (run_dir / "outputs").mkdir(parents=True)
    meta = {
        "eval_id": ev["id"],
        "eval_name": ev["name"],
        "prompt": ev["prompt"],
        "assertions": ev.get("assertions", []),
    }
    (eval_dir / "eval_metadata.json").write_text(json.dumps(meta, indent=2))

    cwd = Path(tempfile.mkdtemp(prefix=f"apireview-{ev['id']}-"))
    try:
        for f in ev.get("files", []):
            shutil.copy(EVALS_DIR / f, cwd / Path(f).name)
        return _execute(ev, model, config, plugin, rep, run_dir, cwd, inputs, timeout)
    finally:
        shutil.rmtree(cwd, ignore_errors=True)


def _execute(ev, model, config, plugin, rep, run_dir, cwd, inputs, timeout) -> dict:
    cmd = [
        "claude",
        "-p",
        "--model",
        model,
        "--setting-sources",
        "project",
        "--strict-mcp-config",
        "--no-session-persistence",
        "--tools",
        TOOLS,
        "--output-format",
        "stream-json",
        "--verbose",
    ]
    if plugin:
        # --add-dir lets the run read the skill's reference files. Without it,
        # -p mode denies reads outside the run's cwd, which an interactive user
        # would have approved, and the run answers from SKILL.md alone.
        # --add-dir is variadic, so it must be followed by another flag, not the prompt.
        cmd[2:2] = ["--add-dir", plugin, "--plugin-dir", plugin]
    cmd.append(ev["prompt"])

    start = time.time()
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, capture_output=True, text=True, timeout=timeout, check=False
        )
        out, code = proc.stdout, proc.returncode
        err = proc.stderr
    except subprocess.TimeoutExpired as e:
        # On timeout the partial output is raw bytes and may end mid-character.
        raw = e.stdout or b""
        out = raw.decode(errors="replace") if isinstance(raw, bytes) else raw
        code, err = -9, "timeout"
    elapsed = time.time() - start
    (run_dir / "transcript.jsonl").write_text(out)

    events = []
    for line in out.splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            pass

    tool_counts, skill_triggered, md = {}, False, [f"## Prompt\n\n{ev['prompt']}\n"]
    result = {}
    for e in events:
        if e.get("type") == "assistant":
            for block in e.get("message", {}).get("content", []):
                if block.get("type") == "tool_use":
                    name = block.get("name")
                    tool_counts[name] = tool_counts.get(name, 0) + 1
                    inp = block.get("input", {})
                    if name == "Skill" and SKILL_NAME in json.dumps(inp):
                        skill_triggered = True
                    md.append(f"- tool_use `{name}`: `{json.dumps(inp)[:300]}`")
        elif e.get("type") == "result":
            result = e

    answer = result.get("result", "") or ""
    (run_dir / "outputs" / "response.md").write_text(answer)
    md.append(f"\n## Final answer\n\n{answer}\n")
    (run_dir / "transcript.md").write_text("\n".join(md))

    usage = result.get("usage", {}) or {}
    total_tokens = sum(
        usage.get(k, 0) or 0
        for k in (
            "input_tokens",
            "output_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
        )
    )
    timing = {
        "total_tokens": total_tokens,
        "output_tokens": usage.get("output_tokens", 0),
        "duration_ms": result.get("duration_ms", int(elapsed * 1000)),
        "total_duration_seconds": round(
            result.get("duration_ms", elapsed * 1000) / 1000, 1
        ),
        "cost_usd": result.get("total_cost_usd"),
        "num_turns": result.get("num_turns"),
    }
    (run_dir / "timing.json").write_text(json.dumps(timing, indent=2))
    info = {
        "eval": ev["name"],
        "model": model,
        "config": config,
        "rep": rep,
        "plugin": plugin,
        "inputs": inputs,
        "exit_code": code,
        # A result event can report an error (e.g. max turns) with exit code 0.
        "is_error": bool(result.get("is_error", not result)),
        "subtype": result.get("subtype"),
        "skill_triggered": skill_triggered,
        "tool_counts": tool_counts,
        "answer_chars": len(answer),
        "stderr_tail": (err or "")[-500:],
    }
    # Written last: its presence marks the run as complete.
    (run_dir / "run.json").write_text(json.dumps(info, indent=2))
    return info


def parse_configs(ap, raw):
    # Runs execute in a scratch cwd, so a relative plugin path would point
    # nowhere there. Resolve it against the directory the runner was started in.
    configs, seen = [], set()
    for c in raw:
        name, sep, plugin = c.partition("=")
        if not sep or not name:
            ap.error(f"--config {c!r}: expected name=plugin_dir (or name= for none)")
        if not SAFE_NAME.fullmatch(name):
            ap.error(
                f"--config {name!r}: name must be one path component ([A-Za-z0-9._-], no leading '.' or '-')"
            )
        if name in seen:
            ap.error(f"--config {name}: duplicate config name")
        seen.add(name)
        if plugin:
            path = Path(plugin).expanduser().resolve()
            if not (path / ".claude-plugin" / "plugin.json").is_file():
                ap.error(
                    f"--config {name}: not a plugin dir (no .claude-plugin/plugin.json): {plugin}"
                )
            plugin = str(path)
        configs.append((name, plugin))
    return configs


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workspace", required=True, type=Path)
    ap.add_argument("--iteration", required=True, type=int)
    ap.add_argument(
        "--config",
        action="append",
        required=True,
        help="name=plugin_dir (empty for no plugin)",
    )
    ap.add_argument("--models", default="claude-opus-5-6,claude-sonnet-5-6")
    ap.add_argument("--reps", type=int, default=2)
    ap.add_argument(
        "--evals", default="", help="comma-separated eval ids (default all)"
    )
    ap.add_argument("--parallel", type=int, default=8)
    ap.add_argument("--timeout", type=int, default=1200)
    a = ap.parse_args()

    evals = json.loads((EVALS_DIR / "evals.json").read_text())["evals"]
    if a.evals:
        keep = {int(x) for x in a.evals.split(",")}
        evals = [e for e in evals if e["id"] in keep]
    configs = parse_configs(ap, a.config)
    models = list(dict.fromkeys(m.strip() for m in a.models.split(",") if m.strip()))
    for m in models:
        if not SAFE_NAME.fullmatch(m):
            ap.error(f"--models: {m!r} is not a valid model ID")
    jobs = [
        (ev, m, name, plugin, rep)
        for rep in range(1, a.reps + 1)
        for ev in evals
        for m in models
        for name, plugin in configs
    ]
    print(f"{len(jobs)} runs, parallel={a.parallel}", flush=True)
    with cf.ThreadPoolExecutor(a.parallel) as pool:
        futs = {
            pool.submit(run_one, j, a.workspace, a.iteration, a.timeout): j
            for j in jobs
        }
        for i, f in enumerate(cf.as_completed(futs), 1):
            try:
                r = f.result()
                print(
                    f"[{i}/{len(jobs)}] {r['model']} {r['config']} {r['eval']} rep{r['rep']} "
                    f"exit={r['exit_code']} error={r.get('is_error')} "
                    f"skill={r['skill_triggered']} chars={r['answer_chars']}",
                    flush=True,
                )
            except Exception as ex:  # noqa: BLE001  keep going; a rerun retries it
                j = futs[f]
                print(
                    f"[{i}/{len(jobs)}] ERROR {j[1]} {j[2]} {j[0]['name']} rep{j[4]}: {ex}",
                    flush=True,
                )


if __name__ == "__main__":
    main()
