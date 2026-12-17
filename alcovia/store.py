"""Loads data/ once, cleans it, and holds the live state plus the action log.

Every quirk of the raw files is fixed here, so the tools only ever see clean
records. See the README for the list of what was found and why each fix is safe.
"""

import copy
import json
import os
import re
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
LOG_PATH = Path(os.environ.get("ALCOVIA_ACTIONS_LOG", ROOT / "actions_log.jsonl"))

IST = timezone(timedelta(hours=5, minutes=30))


def _load(name):
    with open(DATA_DIR / f"{name}.json", encoding="utf-8") as f:
        return json.load(f)


def parse_datetime(value: str) -> datetime:
    """Parse an ISO-8601 timestamp that carries an offset; return it in IST."""
    dt = datetime.fromisoformat(value)
    if dt.tzinfo is None:
        raise ValueError("timestamp has no timezone")
    return dt.astimezone(IST)


def parse_log_date(value: str) -> date:
    """Progress logs mix 2026-12-17 and 17/12/2026. Slashed dates are day-first
    (Indian convention; 17/12/2026 proves the order for this sheet)."""
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", value):
        return date.fromisoformat(value)
    m = re.fullmatch(r"(\d{2})/(\d{2})/(\d{4})", value)
    if m:
        d, mth, y = map(int, m.groups())
        return date(y, mth, d)
    raise ValueError(f"unrecognised date {value!r}")


def clean_name(name: str) -> str:
    name = " ".join(name.split())
    return name.title() if name == name.lower() else name


class Store:
    def __init__(self):
        self.reset()
        self._replay_log()

    # ---- lifecycle -------------------------------------------------------
    def reset(self, clear_log: bool = False):
        meta = _load("meta")
        self.now = parse_datetime(meta["now"])
        self.today = self.now.date()

        self.students = {}
        for s in _load("students"):
            s = dict(s, name=clean_name(s["name"]))
            self.students[s["student_id"]] = s
        self.parents = {p["parent_id"]: p for p in _load("parents")}
        self.coaches = {c["coach_id"]: c for c in _load("coaches")}
        self.roadmaps = {r["student_id"]: r for r in _load("roadmaps")}

        # Sessions: drop exact duplicate rows (S057 appears twice), normalise
        # every start time to IST so comparisons and output are consistent.
        self.sessions = {}
        for s in _load("sessions"):
            if s["session_id"] in self.sessions:
                continue
            s = dict(s)
            s["start"] = parse_datetime(s["start"])
            self.sessions[s["session_id"]] = s

        self.progress = []
        for entry in _load("progress_logs"):
            entry = dict(entry)
            entry["student_id"] = entry["student_id"].strip().upper()
            entry["date"] = parse_log_date(entry["date"])
            self.progress.append(entry)

        self.faqs = self._current_faqs(_load("faqs"))
        self.actions = []
        if clear_log:
            LOG_PATH.write_text("", encoding="utf-8")

    @staticmethod
    def _current_faqs(faqs):
        """Some questions appear twice with different answers (reschedule
        rules, refund policy). Only the most recently updated version is live;
        the older one is superseded and never returned."""
        latest = {}
        for f in faqs:
            key = " ".join(f["question"].lower().split())
            if key not in latest or f["updated_at"] > latest[key]["updated_at"]:
                latest[key] = f
        return sorted(latest.values(), key=lambda f: f["faq_id"])

    def _replay_log(self):
        """Re-apply logged actions so a restart does not silently undo them."""
        if not LOG_PATH.exists():
            return
        for line in LOG_PATH.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            entry = json.loads(line)
            self.actions.append(entry)
            if entry["tool"] == "reschedule_session":
                s = self.sessions.get(entry["args"]["session_id"])
                if s:
                    s["start"] = parse_datetime(entry["result"]["new_start"])

    # ---- action log ------------------------------------------------------
    def next_id(self, tool: str, prefix: str) -> str:
        n = sum(1 for a in self.actions if a["tool"] == tool) + 1
        return f"{prefix}-{n:04d}"

    def record(self, tool, caller_id, role, args, result):
        entry = {
            "at": self.now.isoformat(),
            "tool": tool,
            "caller_id": caller_id,
            "role": role,
            "args": copy.deepcopy(args),
            "result": result,
        }
        self.actions.append(entry)
        with open(LOG_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
