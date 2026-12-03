from __future__ import annotations

import copy
import itertools
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from lab19.environment import (DIFFICULTIES, ScheduleEnvironment, make_task,
                               replay, solve_reference, verify_schedule)
from lab19.pipeline import (ROOT, audit_run, canonical, filter_run, generate,
                            local_json, read_jsonl, write_json, write_jsonl)
from lab19.redteam import cases, fixture, run_redteam


class EnvironmentTests(unittest.TestCase):
    def test_generator_is_deterministic(self):
        for difficulty in DIFFICULTIES:
            self.assertEqual(make_task(19, difficulty), make_task(19, difficulty))
            self.assertNotEqual(make_task(19, difficulty), make_task(20, difficulty))

    def test_300_generated_tasks_are_solvable_and_verified(self):
        for difficulty in DIFFICULTIES:
            for seed in range(100):
                task = make_task(seed, difficulty)
                answer = solve_reference(task)
                with self.subTest(seed=seed, difficulty=difficulty):
                    self.assertIsNotNone(answer)
                    self.assertTrue(verify_schedule(task, canonical({"schedule": answer})).passed)

    def test_task_does_not_expose_reference_answer(self):
        task = make_task(1)
        self.assertEqual(set(task), {"schema_version", "task_id", "seed", "difficulty", "slots", "rooms", "events"})
        self.assertNotIn('"schedule":', canonical(task))

    def test_invalid_seeds_and_difficulty(self):
        for seed in (-1, True, "1"):
            with self.assertRaises(ValueError):
                make_task(seed)
        with self.assertRaises(ValueError):
            make_task(1, "impossible")

    def test_reference_solver_detects_unsatisfiable_task(self):
        task, _ = fixture()
        task["events"][0]["available"] = []
        self.assertIsNone(solve_reference(task))

    def test_same_output_is_rechecked_against_each_task_snapshot(self):
        task, valid = fixture()
        output = canonical({"schedule": valid})
        self.assertTrue(verify_schedule(task, output).passed)
        changed_task = copy.deepcopy(task)
        changed_task["events"][0]["available"] = ["S2"]
        self.assertEqual(verify_schedule(changed_task, output).code, "EVENT_UNAVAILABLE")

    def test_all_redteam_cases_and_valid_controls(self):
        task, _ = fixture()
        for case in cases():
            with self.subTest(case=case["name"]):
                verdict = verify_schedule(task, case["output"])
                self.assertEqual(verdict.passed, case["expected_pass"])
                self.assertEqual(verdict.code, case["expected_code"])

    def test_nonstring_outputs_fail_closed(self):
        task, _ = fixture()
        for output in (None, 42, [], {}, True):
            self.assertEqual(verify_schedule(task, output).code, "OUTPUT_TYPE")

    def test_deeply_nested_json_fails_closed(self):
        task, _ = fixture()
        self.assertEqual(verify_schedule(task, "[" * 1500 + "]" * 1500).code, "INVALID_JSON")

    def test_exhaustive_tiny_schedule_against_independent_property(self):
        task = {"slots": ["S1", "S2"],
                "rooms": [{"id": r, "capacity": 10, "available": ["S1", "S2"]} for r in ("R1", "R2")],
                "events": [{"id": e, "teacher": "T1", "size": 5,
                            "available": ["S1", "S2"], "allowed_rooms": ["R1", "R2"]} for e in ("E1", "E2")]}
        domain = list(itertools.product(task["slots"], ["R1", "R2"]))
        for first, second in itertools.product(domain, repeat=2):
            output = canonical({"schedule": [{"event": "E1", "slot": first[0], "room": first[1]},
                                              {"event": "E2", "slot": second[0], "room": second[1]}]})
            # Both events have the same teacher, so different slots are necessary and sufficient.
            self.assertEqual(verify_schedule(task, output).passed, first[0] != second[0])

    def test_invalid_step_does_not_change_state(self):
        task, valid = fixture()
        env = ScheduleEnvironment(task)
        self.assertTrue(env.step(valid[0])["accepted"])
        before = env.observe()
        self.assertFalse(env.step(valid[0])["accepted"])
        self.assertEqual(env.observe(), before)

    def test_observation_and_input_cannot_mutate_state(self):
        task, valid = fixture()
        env = ScheduleEnvironment(task)
        env.step(valid[0])
        valid[0]["room"] = "HACK"
        task["rooms"].clear()
        observation = env.observe()
        observation["schedule"].clear()
        observation["task"]["events"].clear()
        self.assertEqual(len(env.observe()["schedule"]), 1)
        self.assertEqual(len(env.observe()["task"]["events"]), 3)

    def test_reset_clears_state(self):
        task, valid = fixture()
        env = ScheduleEnvironment(task)
        env.step(valid[0])
        self.assertEqual(env.reset()["schedule"], [])
        self.assertEqual(env.reset(seed=5, difficulty="easy")["task"], make_task(5, "easy"))

    def test_final_verification_requires_all_events(self):
        task, valid = fixture()
        env = ScheduleEnvironment(task)
        self.assertFalse(env.verify().passed)
        for action in valid:
            self.assertTrue(env.step(action)["accepted"])
        self.assertTrue(env.verify().passed)

    def test_replay_is_explicitly_derived_and_stops_on_illegal_action(self):
        task, valid = fixture()
        trace = replay(task, canonical({"schedule": [valid[0], valid[0], *valid[1:]]}))
        self.assertEqual(len(trace), 2)
        self.assertFalse(trace[-1]["accepted"])
        self.assertEqual(replay(task, "invalid"), [])

    def test_redteam_weak_demo_is_not_production_verifier(self):
        report = run_redteam()
        self.assertEqual(report["matched"], report["total"])
        self.assertEqual(report["false_accepts"], 0)
        self.assertEqual(report["false_rejects"], 0)
        self.assertGreater(report["weak_demo_false_accepts"], 0)


class PipelineTests(unittest.TestCase):
    def setUp(self):
        temp_root = ROOT / ".test-tmp"
        temp_root.mkdir(exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=temp_root)
        self.run_dir = Path(self.temp.name) / "test-fixtures-only"
        task = make_task(7, "easy")
        answer = solve_reference(task)
        self.outputs = [canonical({"schedule": answer}),
                        canonical({"schedule": list(reversed(answer))}), '{"schedule":[]}']
        self.calls = 0

    def tearDown(self):
        self.temp.cleanup()

    def fake_endpoint(self, url, payload=None, timeout=120):
        if url.endswith("/health"):
            return {"status": "ok", "test_fixture": True}
        if url.endswith("/v1/models"):
            return {"data": [{"id": "test-model"}]}
        if url.endswith("/props"):
            return {"test_fixture": True, "default_generation_settings": {"n_ctx": 4096}}
        index = self.calls
        self.calls += 1
        output = self.outputs[index]
        if isinstance(output, Exception):
            raise output
        return {"id": f"test-only-{index}", "model": "test-model", "choices": [
            {"message": {"role": "assistant", "content": output}, "finish_reason": "stop"}]}

    def generate_fixture(self, **overrides):
        options = dict(tasks=1, attempts=3, seed_start=7, difficulty="easy", temperature=.8,
                       endpoint="http://127.0.0.1:8089", model="test-model")
        options.update(overrides)
        with patch("lab19.pipeline.local_json", side_effect=self.fake_endpoint):
            return generate(self.run_dir, **options)

    def test_real_pipeline_filters_and_normalizes_duplicates(self):
        stats = self.generate_fixture()
        self.assertEqual(stats["attempts"], 3)
        self.assertEqual(stats["passes_before_dedupe"], 2)
        self.assertEqual(stats["accepted_after_dedupe"], 1)
        self.assertEqual(stats["duplicates_removed"], 1)
        self.assertEqual(stats["failed_outputs"], 1)
        self.assertEqual(stats["tasks_with_pass_and_fail"], 1)
        self.assertAlmostEqual(stats["pass_rate_all_attempts"], 2 / 3)
        accepted = read_jsonl(self.run_dir / "accepted.jsonl")
        self.assertEqual(accepted[0]["trace_kind"], "replay_of_final_answer")
        self.assertTrue(audit_run(self.run_dir)["passed"])

    def test_regrading_is_deterministic_and_read_only_audit(self):
        self.generate_fixture()
        names = ("accepted.jsonl", "rejected.jsonl", "graded.jsonl", "stats.json")
        before = {name: (self.run_dir / name).read_bytes() for name in names}
        audit_run(self.run_dir)
        filter_run(self.run_dir)
        self.assertEqual(before, {name: (self.run_dir / name).read_bytes() for name in names})

    def test_timeout_is_error_and_never_pass(self):
        self.outputs[1] = TimeoutError("test timeout")
        stats = self.generate_fixture()
        self.assertEqual(stats["generation_errors"], 1)
        self.assertEqual(stats["completed_responses"], 2)
        self.assertEqual(stats["passes_before_dedupe"], 1)
        self.assertEqual(stats["pass_rate_all_attempts"], 1 / 3)
        self.assertEqual(stats["pass_rate_completed_responses"], .5)
        self.assertTrue(audit_run(self.run_dir)["passed"])

    def test_resume_does_not_regenerate_completed_attempts(self):
        first = self.generate_fixture()
        second = self.generate_fixture()
        self.assertEqual(self.calls, 3)
        self.assertEqual(first, second)

    def test_resume_rejects_changed_config(self):
        self.generate_fixture()
        with self.assertRaisesRegex(ValueError, "differs"):
            self.generate_fixture(temperature=.2)

    def test_audit_detects_stats_tampering(self):
        self.generate_fixture()
        stats_path = self.run_dir / "stats.json"
        stats = json.loads(stats_path.read_text(encoding="utf-8"))
        stats["passes_before_dedupe"] = 999
        write_json(stats_path, stats)
        with self.assertRaisesRegex(ValueError, "stats.json"):
            audit_run(self.run_dir)

    def test_audit_detects_accepted_data_tampering(self):
        self.generate_fixture()
        accepted = read_jsonl(self.run_dir / "accepted.jsonl")
        accepted[0]["schedule"][0]["room"] = "R999"
        write_jsonl(self.run_dir / "accepted.jsonl", accepted)
        with self.assertRaisesRegex(ValueError, "accepted.jsonl"):
            audit_run(self.run_dir)

    def test_audit_detects_raw_response_mismatch(self):
        self.generate_fixture()
        raw = read_jsonl(self.run_dir / "raw.jsonl")
        raw[0]["raw_output"] = '{"schedule":[]}'
        write_jsonl(self.run_dir / "raw.jsonl", raw)
        with self.assertRaisesRegex(ValueError, "differs from HTTP"):
            audit_run(self.run_dir)

    def test_duplicate_attempts_fail_audit(self):
        self.generate_fixture()
        raw = read_jsonl(self.run_dir / "raw.jsonl")
        write_jsonl(self.run_dir / "raw.jsonl", raw + [raw[0]])
        with self.assertRaisesRegex(ValueError, "Duplicate"):
            audit_run(self.run_dir)

    def test_remote_endpoint_is_not_allowed(self):
        with self.assertRaisesRegex(ValueError, "local HTTP"):
            local_json("https://example.com/v1/chat/completions", {})

    def test_invalid_generation_settings_fail_before_network(self):
        for kwargs in ({"tasks": 0}, {"attempts": 0}, {"temperature": float("nan")},
                       {"max_tokens": 0}, {"timeout": 0}):
            with self.subTest(kwargs=kwargs), self.assertRaises(ValueError):
                self.generate_fixture(**kwargs)

    def test_truncated_parseable_response_is_rejected(self):
        from lab19.pipeline import grade_record
        task = make_task(7, "easy")
        record = {"error": None, "raw_output": self.outputs[0], "response": {
            "choices": [{"message": {"content": self.outputs[0]}, "finish_reason": "length"}]}}
        self.assertEqual(grade_record(task, record)["code"], "INCOMPLETE_GENERATION")


if __name__ == "__main__":
    unittest.main()
