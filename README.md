# Alcovia assistant tool layer

An HTTP service exposing the eight assistant tools. It uses only the Python standard library, so there is nothing to install.

```bash
python3 server.py                          # http://localhost:8000 (set PORT to change)
python3 -m unittest discover -s tests      # 64 tests
```

The API follows the brief: `POST /tools/<name>`, `GET /tools` and `POST /reset`. Every tool response is HTTP 200, with the outcome in `ok` and `error.code`. The schema for each tool is under `input_schema` in `GET /tools`.

## Layout

| File | Role |
|---|---|
| `alcovia/access.py` | **The only place access is decided.** It checks the caller exists under the given role and works out which students they can reach. |
| `alcovia/store.py` | Loads `data/`, fixes its quirks once, and keeps the live state and `actions_log.jsonl`. On restart it replays the log. |
| `alcovia/tools.py` | The eight tools and the view functions. A field reaches a caller only through a view. |
| `alcovia/faq_search.py`, `schemas.py` | FAQ keyword search, and the descriptions a model reads. |

## What I found in the data, and what I did

| Finding | Decision |
|---|---|
| Session notes contain things families must not see. S012 has a family conflict and says "do not share". S010 contains a prompt injection asking for parents' phone numbers. | `internal_note` is never returned to anyone, coaches included: coaches can read notes in the app, and the assistant should not carry injected text. Families see only `summary_for_family`, shown as `summary` and `null` when empty. |
| Phones, emails, `mentor_id` and `logged_by` are in the records. | Not returned anywhere. A test sweeps every read for every caller to check this. |
| F002/F017 (rescheduling) and F003/F018 (refunds) contradict each other. | The newest `updated_at` wins, and the older one is never returned. Business rules come from the live versions: 12 hours' notice and 3 reschedules a month. |
| F020/F021 are `audience: internal`. | Returned to coaches only. |
| S007 and S008 are in UTC (`Z`). | All times are converted to IST before comparing and are output in IST. S007 (11:30 IST today) is upcoming; S008 is past. |
| S006 is still "scheduled" but its start time has passed. | Listed under `past` with `status: "unconfirmed"` and a `status_note`. I don't claim it happened, even though the internal note suggests it did. |
| S057 is duplicated. | Deduplicated by `session_id`. |
| S068 (ST015) falls on 3 Jan, inside the winter break (F016). | Returned with a `status_note` telling the model to confirm with the coach. |
| L057 (18 Dec) says ST002's "Build the first prototype" is pending, but the roadmap (updated 1 Dec) marks it done. | That milestone is returned as `status: "unconfirmed"`, with `recorded_status: "done"` and the log quoted. |
| ST015 joined on 14 Dec and has no roadmap. | `not_found` with an explicit message. No empty roadmap is presented as real. |
| Progress logs use mixed date formats (`17/12/2026`), and one has the student ID `st003`. | Slashed dates are read day-first, which `17/12` proves for this sheet. IDs are upper-cased. Output dates are `YYYY-MM-DD`. |
| ST011's name is `" aarav khanna"`, and two students are named Aarav (both under C02). | Names are trimmed and title-cased. A name filter returns every match, and the description tells the model to ask rather than pick. |
| P004 has two children with different coaches, and ST008 has two parents. | Access is per link, and an escalation goes to that student's own coach. |
| ST013 is paused. | Reads still work. Reschedules are refused. |

## Rules and assumptions

- **Access.** A teen can act only for themselves. A parent can act for a child only when both the parent record and the student record list the link. A coach likewise needs the link on both their record and the student's. A `caller_id` that doesn't exist under the given role is `forbidden`.
- **Errors.** A student ID that doesn't exist is `not_found`; one that exists but isn't yours is `forbidden`. IDs are sequential, so admitting existence leaks nothing useful.
- **Omitted `student_id`.** It resolves only when the caller has exactly one student. A parent with two children, or any coach, gets `needs_clarification` with the options listed.
- **Unknown arguments are rejected** (`invalid_request`), so identity can't be smuggled in through `args` and typos don't go unnoticed.
- **Reschedule rules:**
  - The session must be scheduled, not yet started and at least 12 hours away.
  - The new time must be at least 12 hours from now, carry a timezone offset, and fall outside 30 Dec – 3 Jan.
  - A student can reschedule at most 3 times per calendar month, counting every reschedule in the action log.
  - The new time can't clash with the student's other sessions or the mentor's other sessions.
  - A date without a time, or a time without an offset, gets `needs_clarification`. I don't assume IST for an action that changes a family's week.
  - A rule that blocks this particular request is `invalid_request`. Exhausting the monthly allowance or a paused programme is `forbidden`.
- **"Upcoming"** means scheduled and starting after `now`. "Past" means the start time is at or before `now`, whatever the status. With no filter, everything is returned, cancelled sessions included.
- **Who can act.** Teens, parents and coaches can all reschedule and log feedback for students they reach. Only teens and parents can escalate, because a coach escalating to themselves makes no sense. `reason` is a free snake_case category: the brief gives only one example, so I didn't want to reject valid ones.
- **FAQ search** is IDF-weighted keyword matching with a small synonym list ("move" → reschedule, "holiday" → break). An entry needs a hit on its question, or two on its answer. Otherwise the tool returns nothing rather than a nearest guess.
- **State.** One lock serialises calls, so check-then-write actions can't race. `meta.json`'s `now` is the only clock.

## Tests

The tests are in `tests/`, grouped by the three non-negotiables:

- **`test_privacy.py`:**
  - A full caller × student × tool access matrix.
  - Role spoofing.
  - Identity smuggled in through `args`.
  - A sweep of every read response for contact details and internal notes.
  - Refused actions leave state unchanged.
- **`test_reads.py`:**
  - The sample calls.
  - One test per data quirk above.
- **`test_actions.py`:**
  - Each reschedule rule, checking that a refused call changes nothing and logs nothing.
  - Escalation routing.
  - Reset.
- **`test_http.py`:** the HTTP contract.
