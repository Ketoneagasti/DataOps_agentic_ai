"""Retrieve current ServiceNow evidence with hybrid lexical and semantic scoring."""
import math
import re
from collections import Counter

from .memory import similarities
from .tools import _servicenow_get


def _terms(text):
    words = re.findall(r"[a-z][a-z0-9_]{2,}", text.lower())
    return set(words).difference(
        "the and for from with was has this that error failed failure task incident "
        "dag run pipeline issue unable during when".split()
    )


def find_similar_incidents(symptoms: str, exclude_number: str = "") -> dict:
    """Search up to 200 recently updated resolved/closed tickets with closure notes.

    Supply concise symptoms, error codes and task names. Exclude the current INC number.
    """
    query = _terms(symptoms)
    if not query:
        return {"error": "Provide a specific symptom or error code"}
    payload, error = _servicenow_get("v2/table/incident", {
        "sysparm_query": "stateIN6,7^close_notesISNOTEMPTY^ORDERBYDESCsys_updated_on^ORDERBYsys_id",
        "sysparm_fields": "number,short_description,description,close_notes",
        "sysparm_limit": 200,
    })
    if error:
        return {"error": error}
    rows = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(rows, list) or any(not isinstance(row, dict) for row in rows):
        return {"error": "Unexpected ServiceNow history response"}

    documents = []
    frequency = Counter()
    for row in rows:
        number = row.get("number")
        if not number or number == exclude_number.strip().upper() or not row.get("close_notes"):
            continue
        terms = _terms(f"{row.get('short_description', '')} {row.get('description', '')}")
        documents.append((row, terms))
        frequency.update(terms)

    if not documents:
        return {"reviewed": 0, "matches": []}
    texts = [f"{row.get('short_description') or ''} {row.get('description') or ''}".strip()[:4000]
             for row, _ in documents]
    metadata = {"reviewed": len(documents), "retrieval": "hybrid"}
    try:
        scores, metadata["indexed"] = similarities(symptoms[:4000], texts)
    except Exception as exc:
        # Optional native inference or a locked cache must not block ticket lookup.
        scores = [0.0] * len(documents)
        metadata.update(retrieval="keyword", warning=f"Semantic search unavailable ({type(exc).__name__})")
    # A weaker paraphrase is useful only as a single fallback lead.
    weak = []
    ranked = []
    for (row, terms), similarity in zip(documents, scores, strict=True):
        shared = terms & query
        identifier = any("_" in t or any(c.isdigit() for c in t) for t in shared)
        lexical = identifier or len(shared) >= 2
        if not lexical and (similarity < 0.39 or not terms):
            continue
        score = sum((1 + math.log((1 + len(documents)) / (1 + frequency[t])))
                    * (2 if "_" in t else 1) for t in shared)
        # Keep exact diagnostic identifiers ahead of broad paraphrases.
        rank = int(identifier) + 0.65 * max(0, similarity) + 0.35 * score / (score + 3)
        tentative = not lexical and similarity < 0.55
        bucket = weak if tentative else ranked
        bucket.append((rank, {
            "tentative": tentative,
            "basis": "identifier" if identifier else "shared terms" if lexical else "semantic",
            "cosine_similarity": round(similarity, 3) if metadata["retrieval"] == "hybrid" else None,
            "number": row["number"],
            "summary": (row.get("short_description") or "")[:300],
            "matched_terms": sorted(shared)[:15],
            "resolution": row["close_notes"][:1200],
        }))
    if not ranked and weak:
        ranked = [max(weak, key=lambda pair: pair[0])]
    ranked.sort(key=lambda pair: pair[0], reverse=True)
    return {**metadata, "matches": [item for _, item in ranked[:3]]}
