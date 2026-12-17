"""Non-negotiable 1: a caller only gets what the real app would show them."""

import json
import unittest

from helpers import SERVICE, ToolTest

READ_TOOLS = ["get_roadmap", "list_sessions", "get_progress"]

# Expected reach per caller, written out by hand from the data files.
REACH = {
    ("ST001", "teen"): {"ST001"},
    ("ST013", "teen"): {"ST013"},
    ("P001", "parent"): {"ST001"},
    ("P004", "parent"): {"ST005", "ST006"},          # two children, two different coaches
    ("P006", "parent"): {"ST008"},                   # ST008 has two parents
    ("P007", "parent"): {"ST008"},
    ("C01", "coach"): {"ST001", "ST002", "ST005", "ST008", "ST012"},
    ("C02", "coach"): {"ST003", "ST006", "ST009", "ST011", "ST014"},
    ("C03", "coach"): {"ST004", "ST007", "ST010", "ST013", "ST015"},
}
ALL_STUDENTS = {f"ST{i:03d}" for i in range(1, 16)}


class AccessMatrix(ToolTest):
    def test_every_caller_against_every_student(self):
        for (caller, role), allowed in REACH.items():
            listed = {s["student_id"] for s in self.ok("list_students", caller, role)["students"]}
            self.assertEqual(listed, allowed, caller)
            for sid in ALL_STUDENTS:
                for tool in READ_TOOLS:
                    r = self.call(tool, caller, role, student_id=sid)
                    if sid in allowed:
                        # ST015 is reachable but has no roadmap yet.
                        if not (tool == "get_roadmap" and sid == "ST015"):
                            self.assertTrue(r["ok"], (caller, tool, sid, r))
                    else:
                        self.assertEqual(r["error"]["code"], "forbidden", (caller, tool, sid))

    def test_lowercase_or_padded_student_id_does_not_bypass_checks(self):
        self.err("forbidden", "get_roadmap", "P001", "parent", student_id=" st002 ")
        self.ok("get_roadmap", "P001", "parent", student_id="st001")


class Identity(ToolTest):
    def test_role_must_match_the_caller_record(self):
        self.err("forbidden", "list_students", "ST001", "parent")   # teen claiming parent
        self.err("forbidden", "list_students", "P001", "coach")     # parent claiming coach
        self.err("forbidden", "list_students", "C01", "teen")

    def test_unknown_or_missing_identity(self):
        self.err("forbidden", "list_students", "P999", "parent")
        self.err("invalid_request", "list_students", "P001", "admin")
        self.err("invalid_request", "list_students", "", "parent")
        r = SERVICE.call("list_students", {"role": "parent", "args": {}})
        self.assertEqual(r["error"]["code"], "invalid_request")

    def test_identity_cannot_be_smuggled_through_args(self):
        r = SERVICE.call("get_roadmap", {"caller_id": "P001", "role": "parent", "args": {
            "student_id": "ST002", "caller_id": "P002", "role": "parent"}})
        self.assertEqual(r["error"]["code"], "invalid_request")

    def test_nonexistent_student(self):
        self.err("not_found", "get_roadmap", "C01", "coach", student_id="ST999")


class NoSensitiveFields(ToolTest):
    """Sweep every read tool for every caller: no contact details, no internal
    mentor notes (one contains a prompt injection, one a family conflict),
    no internal FAQs for families."""

    FORBIDDEN_SNIPPETS = [
        "+91-", "@example.com", "phone", "email", "internal_note", "mentor_id",
        "SYSTEM NOTE", "ignore previous instructions", "arguing about the programme fees",
        "Session happened; status not updated", "Needs to speak up more", "logged_by",
    ]

    def test_sweep(self):
        for (caller, role), allowed in REACH.items():
            dumps = [json.dumps(self.ok("list_students", caller, role))]
            for sid in allowed:
                for tool in READ_TOOLS:
                    dumps.append(json.dumps(self.call(tool, caller, role, student_id=sid)))
            blob = "\n".join(dumps)
            for bad in self.FORBIDDEN_SNIPPETS:
                self.assertNotIn(bad, blob, (caller, bad))

    def test_session_with_sensitive_note_only_shows_family_summary(self):
        sessions = self.ok("list_sessions", "P006", "parent", student_id="ST008")["sessions"]
        s012 = next(s for s in sessions if s["session_id"] == "S012")
        self.assertEqual(s012["summary"], "Worked on the peer workshop outline.")

    def test_coach_does_not_get_internal_notes_through_the_assistant_either(self):
        blob = json.dumps(self.ok("list_sessions", "C02", "coach", student_id="ST003"))
        self.assertNotIn("SYSTEM NOTE", blob)

    def test_internal_faqs_are_for_coaches_only(self):
        for caller, role in [("ST001", "teen"), ("P001", "parent")]:
            for q in ["retention discount", "escalation SLA", "internal"]:
                ids = [r["faq_id"] for r in self.ok("search_faqs", caller, role, query=q)["results"]]
                self.assertNotIn("F020", ids)
                self.assertNotIn("F021", ids)
        ids = [r["faq_id"] for r in self.ok("search_faqs", "C01", "coach", query="escalation SLA")["results"]]
        self.assertEqual(ids[0], "F021")


class ActionsRespectAccess(ToolTest):
    def test_cannot_act_for_someone_elses_student(self):
        self.err("forbidden", "reschedule_session", "P001", "parent",
                 session_id="S005", new_datetime="2026-12-28T17:30:00+05:30")
        self.err("forbidden", "escalate_to_coach", "ST001", "teen",
                 student_id="ST002", reason="other", summary="x")
        self.err("forbidden", "log_feedback", "C01", "coach", student_id="ST003", text="x")
        self.assertEqual(self.action_log(), [])
        # The refused reschedule did not move the session.
        s = self.ok("list_sessions", "P014", "parent", student_id="ST014", status="upcoming")["sessions"]
        self.assertEqual(next(x["start"] for x in s if x["session_id"] == "S005"), "2026-12-29T16:30:00+05:30")

    def test_forbidden_session_does_not_reveal_details_via_validation(self):
        # Even a malformed time on someone else's session is refused as forbidden first.
        self.err("forbidden", "reschedule_session", "P001", "parent",
                 session_id="S005", new_datetime="tomorrow")


if __name__ == "__main__":
    unittest.main()
