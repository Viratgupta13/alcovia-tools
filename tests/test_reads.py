"""Non-negotiable 2: read tools return what the data supports, and say so when
it does not. Most cases come from a specific quirk in data/."""

import json
import unittest
from pathlib import Path

from helpers import SERVICE, ToolTest

SAMPLES = json.loads((Path(__file__).parent.parent / "data" / "sample_calls.json").read_text())


class SampleCalls(ToolTest):
    def test_every_sample_call_matches(self):
        for sample in SAMPLES:
            SERVICE.reset()
            got = SERVICE.call(sample["tool"], sample["request"])
            if sample["tool"] == "search_faqs":
                self.assertEqual(got["data"]["results"][0], sample["response"]["data"]["results"][0])
            else:
                self.assertEqual(got, sample["response"], sample["tool"])


class Students(ToolTest):
    def test_messy_name_is_cleaned(self):
        s = self.ok("list_students", "ST011", "teen")["students"][0]
        self.assertEqual(s["name"], "Aarav Khanna")      # raw: " aarav khanna"

    def test_name_filter_returns_every_match_not_a_guess(self):
        names = {s["student_id"] for s in self.ok("list_students", "C02", "coach", name="aarav")["students"]}
        self.assertEqual(names, {"ST003", "ST011"})

    def test_name_filter_only_searches_callers_students(self):
        self.assertEqual(self.ok("list_students", "P001", "parent", name="Diya")["students"], [])

    def test_omitted_student_id_resolves_only_when_unambiguous(self):
        self.assertEqual(self.ok("get_roadmap", "ST001", "teen")["student_id"], "ST001")
        self.assertEqual(self.ok("get_roadmap", "P001", "parent")["student_id"], "ST001")
        msg = self.err("needs_clarification", "list_sessions", "P004", "parent")
        self.assertIn("ST005", msg)
        self.assertIn("ST006", msg)
        self.err("needs_clarification", "get_progress", "C01", "coach")


class Roadmap(ToolTest):
    def test_new_student_has_no_roadmap(self):
        self.err("not_found", "get_roadmap", "P015", "parent", student_id="ST015")

    def test_milestone_contradicted_by_later_log_is_not_reported_as_done(self):
        goals = self.ok("get_roadmap", "P002", "parent", student_id="ST002")["goals"]
        m = next(m for g in goals for m in g["milestones"] if m["milestone_id"] == "ST002-G1-M2")
        self.assertEqual(m["status"], "unconfirmed")
        self.assertEqual(m["recorded_status"], "done")
        self.assertIn("2026-12-18", m["status_note"])

    def test_other_milestones_untouched(self):
        goals = self.ok("get_roadmap", "P002", "parent", student_id="ST002")["goals"]
        statuses = [m["status"] for g in goals for m in g["milestones"]]
        self.assertEqual(statuses.count("unconfirmed"), 1)


class Sessions(ToolTest):
    def ids(self, caller, role, sid, status=None):
        args = {"student_id": sid}
        if status:
            args["status"] = status
        return [s["session_id"] for s in self.ok("list_sessions", caller, role, **args)["sessions"]]

    def test_duplicate_row_appears_once(self):
        self.assertEqual(self.ids("P012", "parent", "ST012").count("S057"), 1)

    def test_utc_times_are_compared_and_shown_in_ist(self):
        # S007 is 06:00Z = 11:30 IST on 21 Dec, after "now" (10:00 IST): upcoming.
        up = self.ok("list_sessions", "P008", "parent", student_id="ST007", status="upcoming")["sessions"]
        self.assertEqual(up[0]["session_id"], "S007")
        self.assertEqual(up[0]["start"], "2026-12-21T11:30:00+05:30")
        # S008 is 12:30Z on 20 Dec = 18:00 IST: past.
        self.assertIn("S008", self.ids("P010", "parent", "ST010", "past"))
        self.assertNotIn("S008", self.ids("P010", "parent", "ST010", "upcoming"))

    def test_stale_scheduled_session_is_past_and_not_claimed_as_scheduled(self):
        self.assertNotIn("S006", self.ids("P002", "parent", "ST002", "upcoming"))
        s006 = next(s for s in self.ok("list_sessions", "P002", "parent", student_id="ST002",
                                       status="past")["sessions"] if s["session_id"] == "S006")
        self.assertEqual(s006["status"], "unconfirmed")

    def test_cancelled_session_is_not_upcoming(self):
        self.assertEqual(self.ids("P005", "parent", "ST004", "upcoming"), ["S028"])
        self.assertIn("S009", self.ids("P005", "parent", "ST004"))

    def test_sorted_earliest_first(self):
        starts = [s["start"] for s in self.ok("list_sessions", "C01", "coach", student_id="ST001")["sessions"]]
        self.assertEqual(starts, sorted(starts))

    def test_empty_summary_is_null(self):
        s = self.ok("list_sessions", "P009", "parent", student_id="ST009", status="past")["sessions"]
        self.assertIsNone(next(x for x in s if x["session_id"] == "S011")["summary"])

    def test_session_in_winter_break_carries_a_warning(self):
        s = self.ok("list_sessions", "P015", "parent", student_id="ST015")["sessions"][0]
        self.assertEqual(s["session_id"], "S068")
        self.assertIn("winter break", s["status_note"])

    def test_bad_status_filter(self):
        self.err("invalid_request", "list_sessions", "ST001", "teen", status="cancelled")


class Progress(ToolTest):
    def test_lowercase_student_id_in_logs_is_counted(self):
        ids = [e["log_id"] for e in self.ok("get_progress", "P003", "parent", student_id="ST003")["entries"]]
        self.assertIn("L010", ids)                       # stored as "st003"

    def test_day_first_dates_are_normalised_and_filtered(self):
        entries = self.ok("get_progress", "P002", "parent", student_id="ST002",
                          **{"from": "2026-12-15", "to": "2026-12-17"})["entries"]
        self.assertEqual([(e["log_id"], e["date"]) for e in entries], [("L006", "2026-12-17")])

    def test_bounds_are_inclusive_and_sorted(self):
        entries = self.ok("get_progress", "C01", "coach", student_id="ST001",
                          **{"from": "2026-10-30", "to": "2026-11-22"})["entries"]
        self.assertEqual([e["log_id"] for e in entries], ["L001", "L003", "L002"])

    def test_empty_range_is_empty_not_a_guess(self):
        self.assertEqual(self.ok("get_progress", "ST001", "teen", **{"from": "2027-01-01"})["entries"], [])

    def test_invalid_ranges(self):
        self.err("invalid_request", "get_progress", "ST001", "teen", **{"from": "2026-12-10", "to": "2026-12-01"})
        self.err("invalid_request", "get_progress", "ST001", "teen", **{"from": "10/12/2026"})
        self.err("invalid_request", "get_progress", "ST001", "teen", **{"to": "2026-02-30"})


class Faqs(ToolTest):
    def first(self, query, caller="P001", role="parent"):
        results = self.ok("search_faqs", caller, role, query=query)["results"]
        return results[0]["faq_id"] if results else None

    def all_ids(self, query, caller="P001", role="parent"):
        return [r["faq_id"] for r in self.ok("search_faqs", caller, role, query=query)["results"]]

    def test_superseded_policies_are_never_returned(self):
        self.assertEqual(self.first("how do I reschedule a session"), "F017")   # not F002 (2025)
        self.assertEqual(self.first("refund policy"), "F018")                   # not F003 (2025)
        for q in ["reschedule", "refund", "notice", "money back"]:
            ids = self.all_ids(q)
            self.assertNotIn("F002", ids)
            self.assertNotIn("F003", ids)

    def test_everyday_wording(self):
        self.assertEqual(self.first("can we move a session"), "F017")
        self.assertEqual(self.first("christmas holidays"), "F016")
        self.assertEqual(self.first("how much does it cost"), "F014")
        self.assertEqual(self.first("change my mentor"), "F010")
        self.assertEqual(self.first("discount for my second child sibling"), "F015")

    def test_unrelated_query_gets_nothing(self):
        for q in ["what's the weather today", "hello", "who won the cricket match"]:
            self.assertEqual(self.all_ids(q), [], q)

    def test_empty_query(self):
        self.err("invalid_request", "search_faqs", "P001", "parent", query="  ")
        self.err("invalid_request", "search_faqs", "P001", "parent")


if __name__ == "__main__":
    unittest.main()
