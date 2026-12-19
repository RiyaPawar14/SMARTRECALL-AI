"""
Reusable search and normalization utilities for concepts (with alias support),
subjects, students, quiz history, and revision activities.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Optional


def normalize_query(query: Optional[str]) -> str:
    """Normalize leading/trailing whitespace, internal spaces, and case."""
    if not query:
        return ""
    return re.sub(r"\s+", " ", query.strip()).lower()


def matches_query(query: str, *fields: Optional[str]) -> bool:
    """Return True if normalized `query` is empty or matches any field partially."""
    norm = normalize_query(query)
    if not norm:
        return True
    for field in fields:
        if field and norm in str(field).lower():
            return True
    return False


def parse_aliases(aliases_str: Optional[str]) -> List[str]:
    if not aliases_str:
        return []
    return [a.strip() for a in str(aliases_str).split(",") if a.strip()]


def search_concepts(concepts: List[Dict[str, Any]], query: Optional[str]) -> List[Dict[str, Any]]:
    """
    Search concepts across concept_name, subject_name, description,
    and explicitly configured aliases/synonyms.
    """
    norm = normalize_query(query)
    if not norm:
        return list(concepts)

    results: List[Dict[str, Any]] = []
    for c in concepts:
        aliases_text = c.get("aliases", "")
        if matches_query(
            norm,
            c.get("concept_name"),
            c.get("subject_name"),
            c.get("description"),
            aliases_text,
        ):
            results.append(c)
    return results


def search_records(
    records: List[Dict[str, Any]],
    query: Optional[str],
    keys: List[str],
) -> List[Dict[str, Any]]:
    """Filter arbitrary dictionary records by case-insensitive partial match across `keys`."""
    norm = normalize_query(query)
    if not norm:
        return list(records)
    return [
        r for r in records
        if matches_query(norm, *(str(r.get(k, "")) for k in keys))
    ]
