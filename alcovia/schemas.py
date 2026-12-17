"""What GET /tools returns: the text a model reads to pick a tool."""

COMMON = (
    " Errors: 'forbidden' means this user may not see or do this; tell them so and do not "
    "try another student or id. 'not_found' means the id or record does not exist; do not invent "
    "one. 'invalid_request' means the arguments or a programme rule blocks it; the message says "
    "which. 'needs_clarification' means ask the user the question in the message, then call again."
)

STUDENT_ID = {
    "type": "string",
    "pattern": "^[Ss][Tt][0-9]{3}$",
    "description": "Student id such as 'ST001', from list_students. May be omitted when the "
                   "user is linked to exactly one student (a teen, or a parent with one child).",
}

TOOLS = [
    {
        "name": "list_students",
        "description": "List the students the current user may act for: a teen gets only "
                       "themselves, a parent their own children, a coach their assigned students. "
                       "Call this first to turn a name ('my son', 'Aarav') into a student_id. If "
                       "several students match a name, ask the user which one; never pick one. "
                       "An empty list means no student by that name is linked to this user." + COMMON,
        "input_schema": {
            "type": "object",
            "properties": {"name": {"type": "string", "description":
                                    "Optional. Case-insensitive part of the student's name."}},
            "additionalProperties": False,
        },
    },
    {
        "name": "get_roadmap",
        "description": "Get a student's roadmap: yearly goals, each with milestones (title, status "
                       "done / in_progress / not_started, due_date). Use for 'what's left "
                       "on the roadmap?'. A milestone with status 'unconfirmed' has conflicting "
                       "records; read its status_note and say it is unconfirmed. not_found means "
                       "the student has no roadmap yet; say so, do not describe one." + COMMON,
        "input_schema": {
            "type": "object",
            "properties": {"student_id": STUDENT_ID},
            "additionalProperties": False,
        },
    },
    {
        "name": "list_sessions",
        "description": "List a student's mentor sessions, earliest first, with start time (IST, "
                       "ISO-8601), mentor name, duration, status and a short family summary. Use "
                       "status='upcoming' for 'when is my next session?' (scheduled sessions not "
                       "yet started; the first one is the next session) and 'past' for sessions "
                       "already due. Omit status to get everything, including cancelled ones. "
                       "If a session has a status_note, pass that caveat on." + COMMON,
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "status": {"type": "string", "enum": ["upcoming", "past"],
                           "description": "Optional filter. Omit for all sessions."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "get_progress",
        "description": "Get dated progress entries a coach logged for a student, earliest first. "
                       "'from' and 'to' are inclusive dates. An empty list means nothing was "
                       "logged in that range; say that, do not infer progress." + COMMON,
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "from": {"type": "string", "format": "date", "description": "Optional start date, YYYY-MM-DD."},
                "to": {"type": "string", "format": "date", "description": "Optional end date, YYYY-MM-DD."},
            },
            "additionalProperties": False,
        },
    },
    {
        "name": "search_faqs",
        "description": "Search the programme FAQ (policies on rescheduling, refunds, payments, "
                       "breaks, workshops, the app, support hours). Best match first; each result "
                       "has updated_at. Answer only from the returned text. An empty result means "
                       "the FAQ does not cover it: say you don't know and offer escalate_to_coach "
                       "rather than guessing." + COMMON,
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string", "description": "The user's question in plain words."}},
            "required": ["query"],
            "additionalProperties": False,
        },
    },
    {
        "name": "reschedule_session",
        "description": "ACTION: move one scheduled session to a new time. Only call after the user "
                       "has confirmed the exact session and the exact new date and time. Rules the "
                       "tool enforces: the session must be upcoming and at least 12 hours away, the "
                       "new time at least 12 hours from now and not in the winter break (30 Dec - "
                       "3 Jan), at most 3 reschedules per student per month, no clash with the "
                       "student's or mentor's other sessions, programme not paused. On success it "
                       "returns the updated session; list_sessions will show the new time. If "
                       "refused, explain the reason and offer escalate_to_coach." + COMMON,
        "input_schema": {
            "type": "object",
            "properties": {
                "session_id": {"type": "string", "description": "Session id such as 'S005', from list_sessions."},
                "new_datetime": {"type": "string", "format": "date-time", "description":
                                 "New start time, ISO-8601 with offset, e.g. 2026-12-28T17:30:00+05:30 (IST)."},
            },
            "required": ["session_id", "new_datetime"],
            "additionalProperties": False,
        },
    },
    {
        "name": "escalate_to_coach",
        "description": "ACTION: create a task for the student's assigned coach (the tool picks the "
                       "coach). Use when the user asks for something you cannot do with other tools "
                       "(mentor change, a refused reschedule, billing, a worry about the student), or "
                       "when the user raises a safety or wellbeing concern. For teens and parents; "
                       "coaches cannot escalate to themselves. Returns the task_id." + COMMON,
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "reason": {"type": "string", "description":
                           "Short category in snake_case, e.g. mentor_change, schedule_issue, "
                           "wellbeing, billing, complaint, progress_concern, other."},
                "summary": {"type": "string", "description":
                            "What the user wants and any details the coach needs, in 1-3 sentences."},
            },
            "required": ["reason", "summary"],
            "additionalProperties": False,
        },
    },
    {
        "name": "log_feedback",
        "description": "ACTION: record feedback or a complaint about the programme for a student "
                       "(sessions, workshops, the app). Nobody is notified; if the user needs a "
                       "reply or action, use escalate_to_coach instead. Returns the feedback_id." + COMMON,
        "input_schema": {
            "type": "object",
            "properties": {
                "student_id": STUDENT_ID,
                "text": {"type": "string", "description": "The feedback in the user's words."},
            },
            "required": ["text"],
            "additionalProperties": False,
        },
    },
]
