#!/usr/bin/env python3
"""Run the api-review evals through `claude -p` and record results.

Each run happens in a fresh scratch directory that holds only the eval's
input files. `--setting-sources project` plus a directory with no project
settings keeps the user's installed plugins (including any installed copy
of api-design) out of the run, so a config sees only the plugin passed via
--plugin-dir.

Layout written:

  <workspace>/iteration-<N>/<model>/eval-<id>-<name>/eval_metadata.json
  <workspace>/iteration-<N>/<model>/eval-<id>-<name>/<config>/run-<k>/
      eval_metadata.json    copy for generate_review.py, which looks here
      outputs/response.md   final answer
      transcript.jsonl      raw stream-json
      transcript.md         prompt, tool calls, answer
      timing.json           duration and tokens
      run.json              status, tool counts, and the inputs it was made from

<model> is the model ID without the "claude-" prefix (e.g. opus-5-6), so two
versions of the same family never share a directory. The skill-creator's
aggregate_benchmark.py expects eval-* directly under its argument, so run it
once per model on iteration-<N>/<model>. generate_review.py takes either.
aggregate_benchmark.py sorts config names and reports first minus second,
so name them to sort skill-first (new_skill, old_skill; with_skill,
without_skill). With "no_skill" first, the delta's sign flips.

Resuming: rerunning the same command reuses a run only if it finished cleanly
(exit 0, a non-error result, a non-empty answer) and was made with the same
config, model, rep, plugin path, plugin contents, prompt and input files.
Any other run directory is cleared (including a stale grading.json) and run
again. eval_metadata.json is rewritten on every invocation, so assertion
edits show up without re-running.

Usage:
  run_evals.py --workspace DIR --iteration 1 \\
      --config new_skill=/path/to/plugin --config old_skill=/path/to/old-plugin \\
      --models claude-opus-5-6,claude-sonnet-5-6 --reps 2 --parallel 8
"""

import argparse
import concurrent.futures as cf
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

EVALS_DIR = Path(__file__).resolve().parent
# Config names, model dirs and eval names become directory names, and retries
# delete run dirs. Allow only a single, lowercase, safe path component:
# lowercase because macOS filesystems are case-insensitive by default, so
# "Old" and "old" would otherwise share a directory.
SAFE_NAME = re.compile(r"[a-z0-9][a-z0-9._-]*")
# Config dirs sit next to eval_metadata.json, so config names get no dots.
SAFE_CONFIG = re.compile(r"[a-z0-9][a-z0-9_-]*")
TOOLS = "Read,Glob,Grep,Skill"
SKILL_NAME = "api-review"
# Parts of a plugin dir that don't affect the skill under test.
PLUGIN_HASH_SKIP = {"evals", "tests", ".DS_Store", "__pycache__"}
# Bump when the claude invocation below changes (tools, flags), so runs made
# with the old invocation are not reused.
RUNNER_VERSION = "2"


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


def plugin_hash(plugin: str) -> str:
    """Hash the plugin's contents, so editing the skill invalidates old runs."""
    if not plugin:
        return ""
    root = Path(plugin)
    h = hashlib.sha256()
    seen = set()
    # Follow symlinked dirs (claude --plugin-dir does), guarding against cycles.
    for dirpath, dirnames, filenames in os.walk(root, followlinks=True):
        real = os.path.realpath(dirpath)
        if real in seen:
            dirnames[:] = []
            continue
        seen.add(real)
        dirnames[:] = sorted(d for d in dirnames if d not in PLUGIN_HASH_SKIP)
        for name in sorted(filenames):
            if name in PLUGIN_HASH_SKIP:
                continue
            p = Path(dirpath) / name
            if p.is_file():
                h.update(str(p.relative_to(root)).encode())
                h.update(p.read_bytes())
    return h.hexdigest()[:16]


def completed(run_dir: Path, expect=None):
    """Return the saved run.json if the run finished cleanly, else None.

    `expect` maps run.json keys to required values (config, model, rep,
    plugin, plugin_hash, inputs). Any mismatch counts as not done.
    """
    try:
        info = json.loads((run_dir / "run.json").read_text())
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(info, dict):
        return None
    answer = run_dir / "outputs" / "response.md"
    ok = (
        info.get("exit_code") == 0
        and not info.get("is_error", False)
        and info.get("answer_chars", 0) > 0
        # run.json alone isn't enough: the answer must still be there.
        and answer.is_file()
        and len(answer.read_text()) == info.get("answer_chars")
    )
    for k, v in (expect or {}).items():
        if info.get(k) != v:
            ok = False
    return info if ok else None


def write_json_atomic(path: Path, data) -> None:
    """Write via a temp file + os.replace: never follows a symlink at `path`,
    and parallel writers never leave a half-written file."""
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.")
    with os.fdopen(fd, "w") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


def eval_meta(ev: dict) -> dict:
    return {
        "eval_id": ev["id"],
        "eval_name": ev["name"],
        "prompt": ev["prompt"],
        "assertions": ev.get("assertions", []),
    }


def run_one(job, workspace: Path, iteration: int, timeout: int) -> dict:
    ev, model, config, plugin, phash, rep = job
    root = (workspace / f"iteration-{iteration}").resolve()
    eval_dir = root / model_dir(model) / f"eval-{ev['id']:02d}-{ev['name']}"
    run_dir = eval_dir / config / f"run-{rep}"
    # Names are validated in main(). This guard keeps every write and delete
    # at exactly the expected place even if that is bypassed. It checks the
    # parent first, so nothing is removed under a redirected config dir.
    if run_dir.parent.resolve() != run_dir.parent or eval_dir.resolve().parent != (
        root / model_dir(model)
    ):
        raise ValueError(f"run dir {run_dir} is not at its expected place under {root}")
    # A stray file or symlink where the run dir goes is safe to remove.
    if run_dir.is_symlink() or run_dir.is_file():
        run_dir.unlink()

    eval_dir.mkdir(parents=True, exist_ok=True)
    write_json_atomic(eval_dir / "eval_metadata.json", eval_meta(ev))
    inputs = inputs_hash(ev)
    expect = {
        "config": config,
        "model": model,
        "rep": rep,
        "plugin": plugin,
        "plugin_hash": phash,
        "inputs": inputs,
        "runner": RUNNER_VERSION,
    }
    done = completed(run_dir, expect)
    if done:
        # Reuse the answer, but drop grades made against different assertions.
        try:
            old = json.loads((run_dir / "eval_metadata.json").read_text())
        except (OSError, json.JSONDecodeError):
            old = {}
        if old.get("assertions") != ev.get("assertions", []):
            (run_dir / "grading.json").unlink(missing_ok=True)
        write_json_atomic(run_dir / "eval_metadata.json", eval_meta(ev))
        return done
    # Start clean, so nothing from a failed attempt (e.g. grading.json) survives.
    if run_dir.exists():
        shutil.rmtree(run_dir)
    (run_dir / "outputs").mkdir(parents=True)
    write_json_atomic(run_dir / "eval_metadata.json", eval_meta(ev))

    cwd = Path(tempfile.mkdtemp(prefix=f"apireview-{ev['id']}-"))
    try:
        for f in ev.get("files", []):
            shutil.copy(EVALS_DIR / f, cwd / Path(f).name)
        return _execute(ev, run_dir, cwd, expect, timeout)
    finally:
        shutil.rmtree(cwd, ignore_errors=True)


def _parse_events(out: str):
    events = []
    for line in out.splitlines():
        try:
            e = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(e, dict):
            events.append(e)
    return events


def _execute(ev, run_dir, cwd, expect, timeout) -> dict:
    plugin, model = expect["plugin"], expect["model"]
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
        out, code = proc.stdout or "", proc.returncode
        err = proc.stderr
    except subprocess.TimeoutExpired as e:
        # On timeout the partial output is raw bytes and may end mid-character.
        raw = e.stdout or b""
        out = raw.decode(errors="replace") if isinstance(raw, bytes) else raw
        code, err = -9, "timeout"
    elapsed = time.time() - start
    (run_dir / "transcript.jsonl").write_text(out)

    tool_counts, skill_triggered, md = {}, False, [f"## Prompt\n\n{ev['prompt']}\n"]
    result = {}
    for e in _parse_events(out):
        if e.get("type") == "assistant":
            content = (e.get("message") or {}).get("content") or []
            for block in content if isinstance(content, list) else []:
                if not isinstance(block, dict) or block.get("type") != "tool_use":
                    continue
                name = block.get("name")
                tool_counts[name] = tool_counts.get(name, 0) + 1
                inp = block.get("input", {})
                if name == "Skill" and SKILL_NAME in json.dumps(inp):
                    skill_triggered = True
                md.append(f"- tool_use `{name}`: `{json.dumps(inp)[:300]}`")
        elif e.get("type") == "result":
            result = e

    answer = result.get("result", "") or ""
    if not isinstance(answer, str):
        answer = json.dumps(answer)
    (run_dir / "outputs" / "response.md").write_text(answer)
    md.append(f"\n## Final answer\n\n{answer}\n")
    (run_dir / "transcript.md").write_text("\n".join(md))

    usage = result.get("usage") or {}
    total_tokens = sum(
        usage.get(k, 0) or 0
        for k in (
            "input_tokens",
            "output_tokens",
            "cache_creation_input_tokens",
            "cache_read_input_tokens",
        )
    )
    duration_ms = result.get("duration_ms") or int(elapsed * 1000)
    timing = {
        "total_tokens": total_tokens,
        "output_tokens": usage.get("output_tokens", 0),
        "duration_ms": duration_ms,
        "total_duration_seconds": round(duration_ms / 1000, 1),
        "cost_usd": result.get("total_cost_usd"),
        "num_turns": result.get("num_turns"),
    }
    write_json_atomic(run_dir / "timing.json", timing)
    info = {
        "eval": ev["name"],
        **expect,
        "exit_code": code,
        # A result event can report an error (e.g. max turns) with exit code 0.
        # No result event at all is also an error.
        "is_error": bool(result.get("is_error", not result)),
        "subtype": result.get("subtype"),
        "skill_triggered": skill_triggered,
        "tool_counts": tool_counts,
        "answer_chars": len(answer),
        "stderr_tail": (err or "")[-500:],
    }
    # Written last: its presence marks the run as complete.
    write_json_atomic(run_dir / "run.json", info)
    return info


def check_name(ap, what: str, value: str) -> None:
    if not SAFE_NAME.fullmatch(value):
        ap.error(
            f"{what} {value!r}: must be one lowercase path component "
            "([a-z0-9._-], starting with a letter or digit)"
        )


def parse_configs(ap, raw):
    # Runs execute in a scratch cwd, so a relative plugin path would point
    # nowhere there. Resolve it against the directory the runner was started in.
    configs, seen = [], set()
    for c in raw:
        name, sep, plugin = c.partition("=")
        if not sep or not name:
            ap.error(f"--config {c!r}: expected name=plugin_dir (or name= for none)")
        if not SAFE_CONFIG.fullmatch(name):
            ap.error(
                f"--config {name!r}: must be lowercase [a-z0-9_-], starting with a letter or digit"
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


def parse_models(ap, raw: str):
    models = list(dict.fromkeys(m.strip() for m in raw.split(",") if m.strip()))
    dirs = {}
    for m in models:
        # Validate the directory component the results go to, not just the raw
        # ID: "claude-.." would become "..".
        d = model_dir(m)
        check_name(ap, "--models", d)
        if d in dirs:
            ap.error(f"--models: {dirs[d]!r} and {m!r} both write to {d}/")
        dirs[d] = m
    return models


def validate_evals(ap, evals):
    dirs, seen_ids = set(), set()
    for ev in evals:
        if not isinstance(ev.get("id"), int) or ev["id"] in seen_ids:
            ap.error(f"evals.json: eval id {ev.get('id')!r} is missing or duplicated")
        seen_ids.add(ev["id"])
        check_name(ap, "evals.json name", str(ev.get("name", "")))
        d = f"eval-{ev['id']:02d}-{ev['name']}"
        if d in dirs:
            ap.error(f"evals.json: two evals map to {d}")
        dirs.add(d)
        names = set()
        for f in ev.get("files", []):
            src = (EVALS_DIR / f).resolve()
            # Input files are copied into the run for the model to read, so
            # they must come from this evals dir, not from anywhere on disk.
            if not src.is_relative_to(EVALS_DIR) or not src.is_file():
                ap.error(
                    f"eval {ev['id']}: input file {f!r} is not a file under {EVALS_DIR}"
                )
            # Casefold: the scratch dir may be on a case-insensitive filesystem.
            key = Path(f).name.casefold()
            if key in names:
                ap.error(f"eval {ev['id']}: two input files are named {Path(f).name}")
            names.add(key)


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
    a.workspace = a.workspace.expanduser().resolve()
    if a.iteration < 0 or a.reps < 1 or a.parallel < 1:
        ap.error("--iteration must be >= 0, and --reps and --parallel >= 1")

    evals = json.loads((EVALS_DIR / "evals.json").read_text())["evals"]
    validate_evals(ap, evals)
    if a.evals:
        keep = {int(x) for x in a.evals.split(",")}
        evals = [e for e in evals if e["id"] in keep]
    configs = parse_configs(ap, a.config)
    models = parse_models(ap, a.models)
    hashes = {plugin: plugin_hash(plugin) for _, plugin in configs}
    jobs = [
        (ev, m, name, plugin, hashes[plugin], rep)
        for rep in range(1, a.reps + 1)
        for ev in evals
        for m in models
        for name, plugin in configs
    ]
    print(f"{len(jobs)} runs, parallel={a.parallel}", flush=True)
    pool = cf.ThreadPoolExecutor(a.parallel)
    futs = {
        pool.submit(run_one, j, a.workspace, a.iteration, a.timeout): j for j in jobs
    }
    try:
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
                    f"[{i}/{len(jobs)}] ERROR {j[1]} {j[2]} {j[0]['name']} rep{j[5]}: {ex}",
                    flush=True,
                )
    except KeyboardInterrupt:
        # Don't launch queued jobs. Running claude children get the terminal's
        # SIGINT too; a rerun resumes whatever didn't finish.
        pool.shutdown(wait=False, cancel_futures=True)
        raise
    pool.shutdown()


if __name__ == "__main__":
    main()
