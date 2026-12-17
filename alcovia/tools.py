"""The eight tools. Each takes (store, caller, args) and returns the `data`
object, or raises ToolError. Access is always checked through access.py."""

import re
from datetime import date, datetime, timedelta

from .access import resolve_student
from .errors import clarify, forbidden, invalid, not_found
from .faq_search import search
from .store import IST

# Business rules, taken from the newest FAQ that states them (F016, F017).
RESCHEDULE_NOTICE = timedelta(hours=12)
RESCHEDULES_PER_MONTH = 3
MAX_TEXT = 2000


# ---- argument helpers ------------------------------------------------------

def check_args(args, allowed):
    unknown = sorted(set(args) - set(allowed))
    if unknown:
        raise invalid(f"Unknown argument(s): {', '.join(unknown)}. Allowed: {', '.join(allowed) or 'none'}.")


def text_arg(args, key, required=True, max_len=MAX_TEXT):
    value = args.get(key)
    if value is None:
        if required:
            raise invalid(f"{key} is required.")
        return None
    if not isinstance(value, str) or not value.strip():
        raise invalid(f"{key} must be a non-empty string.")
    value = value.strip()
    if len(value) > max_len:
        raise invalid(f"{key} is too long (max {max_len} characters).")
    return value


def date_arg(args, key):
    value = args.get(key)
    if value is None:
        return None
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", value.strip()):
        raise invalid(f"{key} must be a date in YYYY-MM-DD format.")
    try:
        return date.fromisoformat(value.strip())
    except ValueError:
        raise invalid(f"{key} is not a real calendar date.")


def in_winter_break(d: date) -> bool:
    """F016: no sessions from 30 December to 3 January (inclusive)."""
    return (d.month == 12 and d.day >= 30) or (d.month == 1 and d.day <= 3)


# ---- views (the only shapes that ever leave the service) ------------------

def student_view(s):
    return {
        "student_id": s["student_id"],
        "name": s["name"],
        "grade": s["grade"],
        "coach_id": s["coach_id"],
        "status": s["status"],
    }


def session_view(store, s):
    """Never includes internal_note or mentor contact details."""
    status = s["status"]
    view = {
        "session_id": s["session_id"],
        "student_id": s["student_id"],
        "type": s["type"],
        "mentor_name": s["mentor_name"],
        "start": s["start"].isoformat(),
        "duration_min": s["duration_min"],
        "status": status,
        "summary": s.get("summary_for_family") or None,
    }
    if status == "scheduled" and s["start"] <= store.now:
        # The sheet still says "scheduled" but the time has passed. We cannot
        # tell from structured data whether it happened, so we do not claim it.
        view["status"] = "unconfirmed"
        view["status_note"] = (
            "Recorded as scheduled, but its start time has passed and the record "
            "was never updated. Whether it took place is not confirmed; ask the coach."
        )
    elif status == "scheduled" and in_winter_break(s["start"].date()):
        view["status_note"] = (
            "This session falls in the winter break (30 Dec - 3 Jan), when the "
            "programme says no sessions run. Confirm it with the coach."
        )
    return view


# ---- read tools ------------------------------------------------------------

def list_students(store, caller, args):
    check_args(args, ["name"])
    name = text_arg(args, "name", required=False, max_len=100)
    students = [store.students[sid] for sid in caller.student_ids]
    if name:
        needle = " ".join(name.lower().split())
        students = [s for s in students if needle in s["name"].lower()]
    return {"students": [student_view(s) for s in students]}


def get_roadmap(store, caller, args):
    check_args(args, ["student_id"])
    sid = resolve_student(store, caller, args.get("student_id"))
    rm = store.roadmaps.get(sid)
    if not rm:
        raise not_found(
            f"No roadmap has been created for {store.students[sid]['name']} yet "
            f"(joined {store.students[sid]['joined_on']}). Do not describe one."
        )

    # Progress logs written after the roadmap's last update can contradict it
    # (e.g. a milestone marked done that a later log says is still pending).
    later_logs = [
        e for e in store.progress
        if e["student_id"] == sid and e["date"].isoformat() > rm["updated_at"]
    ]
    goals = []
    for g in rm["goals"]:
        milestones = []
        for m in g["milestones"]:
            view = {
                "milestone_id": m["milestone_id"],
                "title": m["title"],
                "status": m["status"],
                "due_date": m["due_date"],
            }
            for e in later_logs:
                if m["status"] == "done" and f"'{m['title'].lower()}'" in e["text"].lower() \
                        and re.search(r"pending|not (yet|submitted|done|complete)", e["text"].lower()):
                    view["status"] = "unconfirmed"
                    view["recorded_status"] = "done"
                    view["status_note"] = (
                        f"Roadmap (updated {rm['updated_at']}) says done, but a later progress "
                        f"log on {e['date'].isoformat()} says: \"{e['text']}\". Treat as not confirmed."
                    )
            milestones.append(view)
        goals.append({"goal_id": g["goal_id"], "title": g["title"], "milestones": milestones})
    return {"student_id": sid, "updated_at": rm["updated_at"], "goals": goals}


def list_sessions(store, caller, args):
    check_args(args, ["student_id", "status"])
    sid = resolve_student(store, caller, args.get("student_id"))
    status = args.get("status")
    if status not in (None, "upcoming", "past"):
        raise invalid("status must be 'upcoming', 'past', or omitted for all sessions.")

    sessions = [s for s in store.sessions.values() if s["student_id"] == sid]
    if status == "upcoming":
        sessions = [s for s in sessions if s["start"] > store.now and s["status"] == "scheduled"]
    elif status == "past":
        sessions = [s for s in sessions if s["start"] <= store.now]
    sessions.sort(key=lambda s: (s["start"], s["session_id"]))
    return {"sessions": [session_view(store, s) for s in sessions]}


def get_progress(store, caller, args):
    check_args(args, ["student_id", "from", "to"])
    sid = resolve_student(store, caller, args.get("student_id"))
    start, end = date_arg(args, "from"), date_arg(args, "to")
    if start and end and start > end:
        raise invalid("'from' must be on or before 'to'.")
    entries = [
        e for e in store.progress
        if e["student_id"] == sid
        and (start is None or e["date"] >= start)
        and (end is None or e["date"] <= end)
    ]
    entries.sort(key=lambda e: (e["date"], e["log_id"]))
    return {"entries": [
        {"log_id": e["log_id"], "student_id": e["student_id"],
         "date": e["date"].isoformat(), "text": e["text"]}
        for e in entries
    ]}


def search_faqs(store, caller, args):
    check_args(args, ["query"])
    query = text_arg(args, "query", max_len=500)
    visible = [f for f in store.faqs if f["audience"] == "all" or caller.role == "coach"]
    return {"results": [
        {"faq_id": f["faq_id"], "question": f["question"],
         "answer": f["answer"], "updated_at": f["updated_at"]}
        for f in search(query, visible)
    ]}


# ---- action tools ----------------------------------------------------------

def reschedule_session(store, caller, args):
    check_args(args, ["session_id", "new_datetime"])
    session_id = text_arg(args, "session_id", max_len=20).upper()
    raw = text_arg(args, "new_datetime", max_len=40)

    session = store.sessions.get(session_id)
    if not session:
        raise not_found(f"No session with id {session_id}.")
    if session["student_id"] not in caller.student_ids:
        raise forbidden("This caller is not allowed to change that session.")
    student = store.students[session["student_id"]]

    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw):
        raise clarify("new_datetime has a date but no time. Ask what time they want.")
    try:
        new_start = datetime.fromisoformat(raw)
    except ValueError:
        raise invalid("new_datetime must be ISO-8601, e.g. 2026-12-28T17:30:00+05:30.")
    if new_start.tzinfo is None:
        raise clarify(
            "new_datetime has no timezone offset. Confirm the time zone (Alcovia uses "
            "IST, +05:30) and pass it explicitly."
        )
    new_start = new_start.astimezone(IST)

    if student["status"] != "active":
        raise forbidden(f"{student['name']}'s programme is {student['status']}; sessions cannot be rescheduled.")
    if session["status"] != "scheduled":
        raise invalid(f"Session {session_id} is {session['status']}; only scheduled sessions can be moved.")
    if session["start"] <= store.now:
        raise invalid(f"Session {session_id} was due to start at {session['start'].isoformat()}, which has passed.")
    if session["start"] - store.now < RESCHEDULE_NOTICE:
        raise invalid(
            f"Session {session_id} starts at {session['start'].isoformat()}. Rescheduling needs at "
            "least 12 hours' notice, so it can no longer be moved here; contact the coach."
        )
    if new_start == session["start"]:
        raise invalid("The session is already at that time.")
    if new_start - store.now < RESCHEDULE_NOTICE:
        raise invalid("The new time must be at least 12 hours from now.")
    if in_winter_break(new_start.date()):
        raise invalid("No sessions run during the winter break (30 Dec - 3 Jan). Pick another date.")

    month = store.now.strftime("%Y-%m")
    used = sum(
        1 for a in store.actions
        if a["tool"] == "reschedule_session"
        and a["result"]["student_id"] == student["student_id"]
        and a["at"][:7] == month
    )
    if used >= RESCHEDULES_PER_MONTH:
        raise forbidden(
            f"{student['name']} has already rescheduled {used} sessions this month; "
            f"the limit is {RESCHEDULES_PER_MONTH}. Escalate to the coach instead."
        )

    new_end = new_start + timedelta(minutes=session["duration_min"])
    for other in store.sessions.values():
        if other is session or other["status"] != "scheduled":
            continue
        overlaps = other["start"] < new_end and new_start < other["start"] + timedelta(minutes=other["duration_min"])
        if not overlaps:
            continue
        if other["student_id"] == session["student_id"]:
            raise invalid(f"That time clashes with the student's session {other['session_id']}.")
        if other["mentor_id"] == session["mentor_id"]:
            raise invalid(f"{session['mentor_name']} is not free at that time. Pick another slot.")

    old_start = session["start"]
    session["start"] = new_start
    store.record("reschedule_session", caller.caller_id, caller.role,
                 {"session_id": session_id, "new_datetime": raw},
                 {"student_id": student["student_id"], "old_start": old_start.isoformat(),
                  "new_start": new_start.isoformat()})
    return {"session": session_view(store, session)}


def escalate_to_coach(store, caller, args):
    check_args(args, ["student_id", "reason", "summary"])
    if caller.role == "coach":
        raise forbidden("Coaches are the escalation target; this tool is for teens and parents.")
    sid = resolve_student(store, caller, args.get("student_id"))
    reason = text_arg(args, "reason", max_len=50)
    if not re.fullmatch(r"[A-Za-z][A-Za-z_ -]*", reason):
        raise invalid("reason must be a short category like 'mentor_change' or 'wellbeing'.")
    reason = re.sub(r"[ -]+", "_", reason.lower())
    summary = text_arg(args, "summary")

    coach_id = store.students[sid]["coach_id"]
    task = {"task_id": store.next_id("escalate_to_coach", "T"),
            "student_id": sid, "coach_id": coach_id, "reason": reason}
    store.record("escalate_to_coach", caller.caller_id, caller.role,
                 {"student_id": sid, "reason": reason, "summary": summary}, task)
    return {"task": task}


def log_feedback(store, caller, args):
    check_args(args, ["student_id", "text"])
    sid = resolve_student(store, caller, args.get("student_id"))
    text = text_arg(args, "text")
    feedback = {"feedback_id": store.next_id("log_feedback", "FB"), "student_id": sid}
    store.record("log_feedback", caller.caller_id, caller.role,
                 {"student_id": sid, "text": text}, feedback)
    return {"feedback": feedback}


HANDLERS = {
    "list_students": list_students,
    "get_roadmap": get_roadmap,
    "list_sessions": list_sessions,
    "get_progress": get_progress,
    "search_faqs": search_faqs,
    "reschedule_session": reschedule_session,
    "escalate_to_coach": escalate_to_coach,
    "log_feedback": log_feedback,
}
