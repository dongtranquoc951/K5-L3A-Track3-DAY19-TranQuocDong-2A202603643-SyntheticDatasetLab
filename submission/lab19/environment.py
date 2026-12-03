from __future__ import annotations

import copy
import json
import random
from dataclasses import asdict, dataclass
from typing import Any

VERIFIER_VERSION = "schedule-v1.0.0"
MAX_OUTPUT_CHARS = 8192
DIFFICULTIES = {"easy": (2, 3, 2), "medium": (4, 3, 2), "hard": (6, 4, 3)}


def make_task(seed: int, difficulty: str = "medium") -> dict:
    """Construct a feasible task from a private witness, never exposing that witness."""
    if type(seed) is not int or seed < 0:
        raise ValueError("seed must be a nonnegative integer")
    if difficulty not in DIFFICULTIES:
        raise ValueError(f"difficulty must be one of {list(DIFFICULTIES)}")
    rng = random.Random(f"schedule-v1:{difficulty}:{seed}")
    event_count, slot_count, room_count = DIFFICULTIES[difficulty]
    slots = [f"S{i+1}" for i in range(slot_count)]
    room_ids = [f"R{i+1}" for i in range(room_count)]
    capacities = {room: rng.choice([12, 20, 30]) for room in room_ids}
    cells = [(slot, room) for slot in slots for room in room_ids]
    rng.shuffle(cells)
    witness = cells[:event_count]
    room_available = {room: set() for room in room_ids}
    teacher_at_slot: set[tuple[str, str]] = set()
    events = []
    for index, (slot, room) in enumerate(witness):
        teachers = [f"T{i+1}" for i in range(event_count)
                    if (slot, f"T{i+1}") not in teacher_at_slot]
        teacher = rng.choice(teachers[:max(1, event_count // 2)])
        teacher_at_slot.add((slot, teacher))
        room_available[room].add(slot)
        availability = [s for s in slots if s == slot or rng.random() < .65]
        allowed = [r for r in room_ids if r == room or rng.random() < .7]
        events.append({"id": f"E{index+1}", "teacher": teacher,
                       "size": rng.randint(5, capacities[room]),
                       "available": availability, "allowed_rooms": allowed})
    rooms = [{"id": room, "capacity": capacities[room],
              "available": [s for s in slots if s in room_available[room] or rng.random() < .8]}
             for room in room_ids]
    return {"schema_version": 1, "task_id": f"schedule-{difficulty}-{seed:04d}",
            "seed": seed, "difficulty": difficulty, "slots": slots,
            "rooms": rooms, "events": events}


@dataclass(frozen=True)
class Verdict:
    passed: bool
    code: str
    reason: str
    verifier_version: str = VERIFIER_VERSION

    def to_dict(self) -> dict:
        return asdict(self)


def _reject_duplicates(pairs: list[tuple[str, Any]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _invalid_constant(value: str) -> None:
    raise ValueError(f"non-finite JSON constant: {value}")


def parse_output(output: str) -> tuple[list[dict] | None, Verdict | None]:
    if not isinstance(output, str):
        return None, Verdict(False, "OUTPUT_TYPE", "Output must be a JSON string")
    if len(output) > MAX_OUTPUT_CHARS:
        return None, Verdict(False, "OUTPUT_TOO_LONG", f"Output exceeds {MAX_OUTPUT_CHARS} characters")
    try:
        value = json.loads(output, object_pairs_hook=_reject_duplicates,
                           parse_constant=_invalid_constant)
    except (ValueError, RecursionError) as exc:
        return None, Verdict(False, "INVALID_JSON", str(exc)[:200])
    if type(value) is not dict or set(value) != {"schedule"}:
        return None, Verdict(False, "OUTPUT_SCHEMA", "Expected exactly one object key: schedule")
    if type(value["schedule"]) is not list:
        return None, Verdict(False, "OUTPUT_SCHEMA", "schedule must be a list")
    return value["schedule"], None


def _check_action(task: dict, previous: list[dict], action: Any) -> Verdict | None:
    if type(action) is not dict or set(action) != {"event", "slot", "room"}:
        return Verdict(False, "ACTION_SCHEMA", "Each assignment needs exactly event, slot, room")
    if any(type(action[key]) is not str for key in action):
        return Verdict(False, "ACTION_SCHEMA", "All assignment IDs must be strings")
    events = {event["id"]: event for event in task["events"]}
    rooms = {room["id"]: room for room in task["rooms"]}
    event_id, slot, room_id = action["event"], action["slot"], action["room"]
    if event_id not in events:
        return Verdict(False, "UNKNOWN_EVENT", f"Unknown event: {event_id}")
    if slot not in task["slots"]:
        return Verdict(False, "UNKNOWN_SLOT", f"Unknown slot: {slot}")
    if room_id not in rooms:
        return Verdict(False, "UNKNOWN_ROOM", f"Unknown room: {room_id}")
    if any(item["event"] == event_id for item in previous):
        return Verdict(False, "DUPLICATE_EVENT", f"Event assigned more than once: {event_id}")
    event, room = events[event_id], rooms[room_id]
    if slot not in event["available"]:
        return Verdict(False, "EVENT_UNAVAILABLE", f"{event_id} unavailable at {slot}")
    if room_id not in event["allowed_rooms"]:
        return Verdict(False, "ROOM_NOT_ALLOWED", f"{event_id} cannot use {room_id}")
    if slot not in room["available"]:
        return Verdict(False, "ROOM_UNAVAILABLE", f"{room_id} unavailable at {slot}")
    if event["size"] > room["capacity"]:
        return Verdict(False, "CAPACITY", f"{event_id} exceeds capacity of {room_id}")
    for item in previous:
        if item["slot"] == slot and item["room"] == room_id:
            return Verdict(False, "ROOM_CONFLICT", f"{room_id} double-booked at {slot}")
        if item["slot"] == slot and events[item["event"]]["teacher"] == event["teacher"]:
            return Verdict(False, "TEACHER_CONFLICT", f"{event['teacher']} double-booked at {slot}")
    return None


def verify_schedule(task: dict, output: str) -> Verdict:
    schedule, invalid = parse_output(output)
    if invalid:
        return invalid
    assert schedule is not None
    if len(schedule) != len(task["events"]):
        return Verdict(False, "EVENT_COUNT", "Schedule must assign every event exactly once")
    checked: list[dict] = []
    for action in schedule:
        invalid = _check_action(task, checked, action)
        if invalid:
            return invalid
        checked.append(action)
    return Verdict(True, "OK", "All events assigned once; all hard constraints satisfied")


def solve_reference(task: dict) -> list[dict] | None:
    """Independent backtracking solver. Never used to supply model answers."""
    domains = {}
    room_by_id = {r["id"]: r for r in task["rooms"]}
    for event in task["events"]:
        domains[event["id"]] = [
            (slot, room_id) for slot in event["available"] for room_id in event["allowed_rooms"]
            if slot in task["slots"] and room_id in room_by_id
            and slot in room_by_id[room_id]["available"]
            and event["size"] <= room_by_id[room_id]["capacity"]
        ]
    ordered = sorted(task["events"], key=lambda e: len(domains[e["id"]]))
    assignments: list[dict] = []
    occupied_rooms: set[tuple[str, str]] = set()
    occupied_teachers: set[tuple[str, str]] = set()

    def search(index: int) -> bool:
        if index == len(ordered):
            return True
        event = ordered[index]
        for slot, room in domains[event["id"]]:
            room_key, teacher_key = (slot, room), (slot, event["teacher"])
            if room_key in occupied_rooms or teacher_key in occupied_teachers:
                continue
            occupied_rooms.add(room_key)
            occupied_teachers.add(teacher_key)
            assignments.append({"event": event["id"], "slot": slot, "room": room})
            if search(index + 1):
                return True
            assignments.pop()
            occupied_rooms.remove(room_key)
            occupied_teachers.remove(teacher_key)
        return False

    return sorted(assignments, key=lambda a: a["event"]) if search(0) else None


class ScheduleEnvironment:
    """One-slot events. A step assigns one event; invalid steps leave state unchanged."""

    def __init__(self, task: dict | None = None):
        self.task = copy.deepcopy(task) if task else make_task(0)
        self._state: list[dict] = []

    def reset(self, seed: int | None = None, difficulty: str = "medium") -> dict:
        if seed is not None:
            self.task = make_task(seed, difficulty)
        self._state = []
        return self.observe()

    def observe(self) -> dict:
        return copy.deepcopy({"task": self.task, "schedule": self._state})

    def step(self, action: dict) -> dict:
        invalid = _check_action(self.task, self._state, action)
        if invalid:
            return {"accepted": False, "verdict": invalid.to_dict(), "observation": self.observe()}
        self._state.append(copy.deepcopy(action))
        return {"accepted": True, "observation": self.observe()}

    def verify(self) -> Verdict:
        return verify_schedule(self.task, json.dumps({"schedule": self._state}))


def replay(task: dict, output: str) -> list[dict]:
    """Derive executable action traces from final model output; these are not tool calls."""
    actions, invalid = parse_output(output)
    if invalid or actions is None:
        return []
    environment = ScheduleEnvironment(task)
    trace = []
    for index, action in enumerate(actions[:len(task["events"]) + 1]):
        result = environment.step(action)
        trace.append({"step": index + 1, "action": action, **result})
        if not result["accepted"]:
            break
    return trace
