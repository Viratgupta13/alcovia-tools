"""Who may act for whom. Every tool goes through this module; nothing else
decides access.

Rules:
- teen:   only themselves.
- parent: only students that list them as a parent AND that they list as a
          child (both sides of the link must agree).
- coach:  only students assigned to them, on both the coach and student record.
A caller_id that does not exist under the given role is refused outright.
"""

from .errors import clarify, forbidden, invalid, not_found

ROLES = ("teen", "parent", "coach")


class Caller:
    def __init__(self, caller_id, role, student_ids):
        self.caller_id = caller_id
        self.role = role
        self.student_ids = student_ids  # sorted list of students in reach


def authenticate(store, caller_id, role) -> Caller:
    if not isinstance(role, str) or role not in ROLES:
        raise invalid(f"role must be one of {', '.join(ROLES)}.")
    if not isinstance(caller_id, str) or not caller_id.strip():
        raise invalid("caller_id is required.")
    cid = caller_id.strip().upper()

    if role == "teen":
        s = store.students.get(cid)
        if not s:
            raise forbidden("Unknown caller: no teen account with this id.")
        reach = [cid]
    elif role == "parent":
        p = store.parents.get(cid)
        if not p:
            raise forbidden("Unknown caller: no parent account with this id.")
        reach = [
            sid for sid in p["student_ids"]
            if sid in store.students and cid in store.students[sid]["parent_ids"]
        ]
    else:
        c = store.coaches.get(cid)
        if not c:
            raise forbidden("Unknown caller: no coach account with this id.")
        reach = [
            sid for sid in c["student_ids"]
            if sid in store.students and store.students[sid]["coach_id"] == cid
        ]
    return Caller(cid, role, sorted(reach))


def resolve_student(store, caller: Caller, student_id) -> str:
    """Return the student id the caller is asking about, or refuse.

    If student_id is omitted and the caller can act for exactly one student,
    that student is meant. If they can act for several, we ask instead of
    guessing.
    """
    if student_id is None:
        if len(caller.student_ids) == 1:
            return caller.student_ids[0]
        if not caller.student_ids:
            raise forbidden("This caller is not linked to any student.")
        names = ", ".join(
            f"{store.students[s]['name']} ({s})" for s in caller.student_ids
        )
        raise clarify(f"Which student? This caller can act for: {names}. Pass student_id.")

    if not isinstance(student_id, str) or not student_id.strip():
        raise invalid("student_id must be a non-empty string like 'ST001'.")
    sid = student_id.strip().upper()
    if sid not in store.students:
        raise not_found(f"No student with id {sid}.")
    if sid not in caller.student_ids:
        raise forbidden("This caller is not allowed to see or act for that student.")
    return sid
