from __future__ import annotations

import collections
import datetime as dt
import hashlib
import json
import math
import os
import platform
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .environment import VERIFIER_VERSION, make_task, replay, solve_reference, verify_schedule

ROOT = Path(__file__).resolve().parents[1]
PROMPT_VERSION = "schedule-prompt-v1"


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def digest(value: object) -> str:
    return hashlib.sha256(canonical(value).encode("utf-8")).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    if not path.exists():
        return []
    result = []
    for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            raise ValueError(f"Blank JSONL line: {path}:{line_number}")
        try:
            item = json.loads(line)
        except ValueError as exc:
            raise ValueError(f"Invalid JSONL: {path}:{line_number}") from exc
        if type(item) is not dict:
            raise ValueError(f"Expected object: {path}:{line_number}")
        result.append(item)
    return result


def write_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def write_jsonl(path: Path, values: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(canonical(value) + "\n" for value in values), encoding="utf-8")


def build_messages(task: dict) -> list[dict]:
    public_task = {key: task[key] for key in ("slots", "rooms", "events")}
    return [
        {"role": "system", "content": "Solve the scheduling task. Return ONLY one JSON object, without markdown or explanation."},
        {"role": "user", "content": (
            "Assign every event exactly once. Each event lasts one slot.\n"
            "Rules: use only listed IDs; event slot must be in its available list; room must be in "
            "event.allowed_rooms; slot must also be in room.available; event.size <= room.capacity; "
            "no two events may share a room at the same slot; no teacher may teach two events at the same slot.\n"
            'Output format: {"schedule":[{"event":"E1","slot":"S1","room":"R1"},...]}\n'
            "Find a schedule satisfying ALL rules. Task:\n" + canonical(public_task)
        )},
    ]


def local_json(url: str, payload: dict | None = None, timeout: float = 120) -> dict:
    parsed = urllib.parse.urlparse(url)
    if parsed.hostname not in {"127.0.0.1", "localhost", "::1"} or parsed.scheme != "http":
        raise ValueError("Only a local HTTP model endpoint is allowed")
    request = urllib.request.Request(
        url, data=canonical(payload).encode("utf-8") if payload is not None else None,
        headers={"Content-Type": "application/json"},
    )
    # Local inference must not pass through a system HTTP proxy.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


def code_hashes() -> dict:
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(Path(__file__).parent.glob("*.py"))}


def generate(run_dir: Path, *, tasks: int, attempts: int, seed_start: int,
             difficulty: str, temperature: float, endpoint: str, model: str,
             max_tokens: int = 384, timeout: float = 120) -> dict:
    if tasks < 1 or attempts < 1 or seed_start < 0:
        raise ValueError("tasks/attempts must be positive and seed-start nonnegative")
    if not math.isfinite(temperature) or not 0 <= temperature <= 2:
        raise ValueError("temperature must be finite, between 0 and 2")
    if max_tokens < 1 or timeout <= 0:
        raise ValueError("max-tokens and timeout must be positive")
    endpoint = endpoint.rstrip("/")
    task_list = [make_task(seed_start + i, difficulty) for i in range(tasks)]
    for task in task_list:
        reference = solve_reference(task)
        if reference is None or not verify_schedule(task, canonical({"schedule": reference})).passed:
            raise RuntimeError(f"Task failed reference check: {task['task_id']}")
    config = {"tasks": tasks, "attempts_per_task": attempts, "seed_start": seed_start,
              "difficulty": difficulty, "temperature": temperature, "top_p": .9,
              "max_tokens": max_tokens, "timeout_seconds": timeout,
              "endpoint": endpoint, "model": model, "sampling_seed_base": 19000,
              "prompt_version": PROMPT_VERSION, "task_hash": digest(task_list)}
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = run_dir / "manifest.json"
    raw_path = run_dir / "raw.jsonl"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest["config"] != config or manifest["code_sha256"] != code_hashes():
            raise ValueError("Resume config/code differs; use a new run directory")
        if read_jsonl(run_dir / "tasks.jsonl") != task_list:
            raise ValueError("Saved tasks differ from generation config")
    else:
        if raw_path.exists():
            raise ValueError("raw.jsonl exists without a manifest")
        health = local_json(endpoint + "/health", timeout=10)
        models = local_json(endpoint + "/v1/models", timeout=10)
        properties = local_json(endpoint + "/props", timeout=10)
        if health.get("status") != "ok":
            raise ValueError(f"Local server is not ready: {health}")
        if model not in [item["id"] for item in models.get("data", [])]:
            raise ValueError(f"Requested model {model!r} is not loaded: {models}")
        runtime_lock = ROOT / "runtime.lock.json"
        server_launch = ROOT.parent / ".local" / "server.json"
        manifest = {"schema_version": 1, "source": "local_llm", "config": config,
                    "created_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
                    "python": platform.python_version(), "platform": platform.platform(),
                    "code_sha256": code_hashes(), "health": health, "loaded_models": models,
                    "server_properties": properties,
                    "server_launch": json.loads(server_launch.read_text(encoding="utf-8-sig"))
                    if server_launch.exists() else None,
                    "runtime_lock": json.loads(runtime_lock.read_text(encoding="utf-8"))
                    if runtime_lock.exists() else None}
        write_json(manifest_path, manifest)
        write_jsonl(run_dir / "tasks.jsonl", task_list)
    raw = read_jsonl(raw_path)
    done = {(item["task_id"], item["attempt"]) for item in raw}
    if len(done) != len(raw):
        raise ValueError("Duplicate task/attempt in raw data")
    expected = {(task["task_id"], attempt) for task in task_list for attempt in range(attempts)}
    if not done <= expected:
        raise ValueError("Unexpected task/attempt in raw data")
    with raw_path.open("a", encoding="utf-8", newline="\n") as stream:
        for task in task_list:
            for attempt in range(attempts):
                if (task["task_id"], attempt) in done:
                    continue
                request = {"model": model, "messages": build_messages(task),
                           "temperature": temperature, "top_p": .9,
                           "seed": 19000 + task["seed"] * attempts + attempt,
                           "max_tokens": max_tokens, "stream": False}
                started = time.perf_counter()
                response, error, output = None, None, None
                try:
                    response = local_json(endpoint + "/v1/chat/completions", request, timeout)
                    output = response["choices"][0]["message"]["content"]
                    if type(output) is not str:
                        raise ValueError("Model content must be a string")
                except Exception as exc:
                    error = {"type": type(exc).__name__, "message": str(exc)[:500]}
                record = {"record_id": digest({"config": config, "task_id": task["task_id"],
                                               "attempt": attempt})[:24],
                          "source": "local_llm", "task_id": task["task_id"], "attempt": attempt,
                          "request": request, "response": response, "raw_output": output,
                          "error": error, "elapsed_seconds": round(time.perf_counter() - started, 4)}
                stream.write(canonical(record) + "\n")
                stream.flush()
                os.fsync(stream.fileno())
                verdict = grade_record(task, record)
                print(f"{len(done)+1}/{tasks*attempts} {task['task_id']} attempt={attempt} "
                      f"{verdict['code']} {record['elapsed_seconds']:.1f}s", flush=True)
                done.add((task["task_id"], attempt))
    return filter_run(run_dir)


def grade_record(task: dict, record: dict) -> dict:
    if record.get("error") is not None:
        return {"passed": False, "code": "GENERATION_ERROR", "reason": record["error"]["type"],
                "verifier_version": VERIFIER_VERSION}
    # A truncated answer is rejected even if the prefix happens to be parseable.
    response = record.get("response") or {}
    choices = response.get("choices") or []
    finish_reason = choices[0].get("finish_reason") if choices else None
    if finish_reason != "stop":
        return {"passed": False, "code": "INCOMPLETE_GENERATION", "reason": str(finish_reason),
                "verifier_version": VERIFIER_VERSION}
    return verify_schedule(task, record.get("raw_output")).to_dict()


def derive(run_dir: Path) -> tuple[list[dict], list[dict], list[dict], dict]:
    tasks = read_jsonl(run_dir / "tasks.jsonl")
    by_id = {task["task_id"]: task for task in tasks}
    if len(by_id) != len(tasks):
        raise ValueError("Duplicate task ID")
    raw = read_jsonl(run_dir / "raw.jsonl")
    if len({r["record_id"] for r in raw}) != len(raw):
        raise ValueError("Duplicate record ID")
    if len({(r["task_id"], r["attempt"]) for r in raw}) != len(raw):
        raise ValueError("Duplicate task/attempt")
    graded, accepted, rejected = [], [], []
    seen: set[str] = set()
    for record in raw:
        task = by_id[record["task_id"]]
        verdict = grade_record(task, record)
        item = {**record, "verdict": verdict}
        if verdict["passed"]:
            schedule = json.loads(record["raw_output"])["schedule"]
            normalized = sorted(schedule, key=lambda a: a["event"])
            dedupe_key = digest({"task_id": task["task_id"], "schedule": normalized})
            item["dedupe_key"] = dedupe_key
            if dedupe_key not in seen:
                seen.add(dedupe_key)
                accepted.append({"record_id": record["record_id"], "source": "local_llm",
                                 "task_id": task["task_id"], "task": task,
                                 "messages": record["request"]["messages"] + [
                                     {"role": "assistant", "content": canonical({"schedule": normalized})}],
                                 "schedule": normalized, "verdict": verdict,
                                 "dedupe_key": dedupe_key,
                                 "trace_kind": "replay_of_final_answer",
                                 "replay": replay(task, record["raw_output"])})
            else:
                item["filter_reason"] = "DUPLICATE_VALID_SCHEDULE"
                rejected.append(item)
        else:
            item["filter_reason"] = verdict["code"]
            rejected.append(item)
        graded.append(item)
    completed = [g for g in graded if g["error"] is None]
    passes = [g for g in graded if g["verdict"]["passed"]]
    per_task = []
    for task in tasks:
        records = [g for g in graded if g["task_id"] == task["task_id"]]
        passed = sum(g["verdict"]["passed"] for g in records)
        failed_outputs = sum(g["error"] is None and not g["verdict"]["passed"] for g in records)
        per_task.append({"task_id": task["task_id"], "attempts": len(records),
                         "passes": passed, "failed_outputs": failed_outputs,
                         "errors": sum(g["error"] is not None for g in records)})
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    expected = manifest["config"]["tasks"] * manifest["config"]["attempts_per_task"]
    stats = {"verifier_version": VERIFIER_VERSION, "tasks": len(tasks), "planned_attempts": expected,
             "attempts": len(raw), "complete": len(raw) == expected,
             "completed_responses": len(completed), "generation_errors": len(raw) - len(completed),
             "passes_before_dedupe": len(passes), "failed_outputs": len(completed) - len(passes),
             "accepted_after_dedupe": len(accepted), "duplicates_removed": len(passes) - len(accepted),
             "rejected_total": len(rejected),
             "pass_rate_all_attempts": len(passes) / len(raw) if raw else None,
             "pass_rate_completed_responses": len(passes) / len(completed) if completed else None,
             "tasks_with_pass": sum(t["passes"] > 0 for t in per_task),
             "tasks_with_pass_and_fail": sum(t["passes"] > 0 and t["failed_outputs"] > 0 for t in per_task),
             "rejection_reasons": dict(sorted(collections.Counter(
                 r["filter_reason"] for r in rejected).items())),
             "per_task": per_task,
             "raw_sha256": hashlib.sha256((run_dir / "raw.jsonl").read_bytes()).hexdigest(),
             "tasks_sha256": hashlib.sha256((run_dir / "tasks.jsonl").read_bytes()).hexdigest()}
    return graded, accepted, rejected, stats


def filter_run(run_dir: Path) -> dict:
    graded, accepted, rejected, stats = derive(run_dir)
    write_jsonl(run_dir / "graded.jsonl", graded)
    write_jsonl(run_dir / "accepted.jsonl", accepted)
    write_jsonl(run_dir / "rejected.jsonl", rejected)
    write_json(run_dir / "stats.json", stats)
    return stats


def audit_run(run_dir: Path) -> dict:
    """Read-only recomputation: validate provenance, saved verdicts, filtering, and counts."""
    manifest = json.loads((run_dir / "manifest.json").read_text(encoding="utf-8"))
    config = manifest["config"]
    tasks = read_jsonl(run_dir / "tasks.jsonl")
    expected_tasks = [make_task(config["seed_start"] + i, config["difficulty"])
                      for i in range(config["tasks"])]
    if tasks != expected_tasks or digest(tasks) != config["task_hash"]:
        raise ValueError("Task data does not match seeded generator/config")
    expected_pairs = {(task["task_id"], a) for task in tasks for a in range(config["attempts_per_task"])}
    by_id = {t["task_id"]: t for t in tasks}
    raw = read_jsonl(run_dir / "raw.jsonl")
    for record in raw:
        task = by_id[record["task_id"]]
        if (record["task_id"], record["attempt"]) not in expected_pairs:
            raise ValueError("Unexpected task/attempt")
        expected_request = {"model": config["model"], "messages": build_messages(task),
                            "temperature": config["temperature"], "top_p": config["top_p"],
                            "seed": config["sampling_seed_base"] + task["seed"] * config["attempts_per_task"] + record["attempt"],
                            "max_tokens": config["max_tokens"], "stream": False}
        expected_id = digest({"config": config, "task_id": task["task_id"], "attempt": record["attempt"]})[:24]
        if record["source"] != "local_llm" or record["request"] != expected_request or record["record_id"] != expected_id:
            raise ValueError("Record provenance/request mismatch")
        if record["error"] is None:
            if record["raw_output"] != record["response"]["choices"][0]["message"]["content"]:
                raise ValueError("Saved raw output differs from HTTP response")
    graded, accepted, rejected, stats = derive(run_dir)
    for name, expected in (("graded.jsonl", graded), ("accepted.jsonl", accepted), ("rejected.jsonl", rejected)):
        if read_jsonl(run_dir / name) != expected:
            raise ValueError(f"Audit mismatch: {name}")
    if json.loads((run_dir / "stats.json").read_text(encoding="utf-8")) != stats:
        raise ValueError("Audit mismatch: stats.json")
    if not stats["complete"]:
        raise ValueError("Generation is incomplete")
    return {"passed": True, "records_rechecked": len(graded),
            "accepted_rechecked": len(accepted), "raw_sha256": stats["raw_sha256"],
            "code_matches_manifest": manifest["code_sha256"] == code_hashes(),
            "note": "Recomputes saved outputs; does not independently attest model origin."}
