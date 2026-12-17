"""Small keyword search over FAQ entries.

Score = sum of IDF weights of query terms found in the question (counted
double) or answer. An entry is returned only if a meaningful term matches; a
query that shares no real word with any FAQ gets no results rather than the
"closest" unrelated entry.
"""

import math
import re

STOPWORDS = set("""
a an the is are was were be been do does did can could should would will i my me we our us you your
he she his her it its they them their to of in on at for from with by about and or but if how what
when where which who why this that these those there any some as so get got have has had much many
long often per not no yes am into than then just also
""".split())

# A few everyday words families use for the same idea.
SYNONYMS = {
    "move": "reschedule", "shift": "reschedule", "postpone": "reschedule", "change": "reschedule",
    "rebook": "reschedule", "holiday": "break", "holidays": "break", "vacation": "break",
    "christmas": "break", "fee": "payment", "fees": "payment", "pay": "payment", "price": "payment",
    "cost": "payment", "money": "refund", "duration": "long", "minutes": "long",
    "skip": "miss", "absent": "miss", "privacy": "protect", "brother": "sibling",
    "sister": "sibling", "college": "university", "stop": "pause",
}


def _stem(word):
    for suffix in ("ing", "ed", "es", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 4:
            return word[: -len(suffix)]
    return word


def terms(text):
    out = set()
    for w in re.findall(r"[a-z0-9]+", text.lower()):
        if w in STOPWORDS or len(w) < 2:
            continue
        out.add(_stem(SYNONYMS.get(w, w)))
    return out


def search(query, faqs, limit=5):
    q = terms(query)
    if not q:
        return []
    docs = [(f, terms(f["question"]), terms(f["answer"])) for f in faqs]
    n = len(docs) or 1

    def idf(t):
        df = sum(1 for _, qt, at in docs if t in qt or t in at)
        return math.log(1 + n / (1 + df))

    scored = []
    for f, qt, at in docs:
        q_hits = q & qt
        a_hits = (q & at) - qt
        score = sum(2 * idf(t) for t in q_hits) + sum(idf(t) for t in a_hits)
        # Require a hit on the question itself, or at least two answer terms.
        if q_hits or len(a_hits) >= 2:
            scored.append((score, f["updated_at"], f))
    scored.sort(key=lambda x: (-x[0], x[2]["faq_id"]))
    return [f for _, _, f in scored[:limit]]
