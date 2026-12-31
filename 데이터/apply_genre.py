#!/usr/bin/env python3
"""Replace the catch-all 일반 tag with one of the nine finer categories."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path

DATA = Path("/Users/minkijung/Documents/이상욱-강의계획서/데이터")
GENRES = [
    "윤리학",
    "정치·경제·사회",
    "진화와 인간 본성",
    "뇌·심리·행동",
    "철학 고전·인식론",
    "과학사·과학과 사회",
    "환경·기후·건강",
    "역사·문화·인류학",
    "문학·SF",
]
ALLOWED = set(GENRES)
# Manual corrections to the batch output.
OVERRIDES = {
    "대화를-잃어버린-사람들": "뇌·심리·행동",
    "외로워지는-사람들": "뇌·심리·행동",
    "디지털-미니멀리즘": "뇌·심리·행동",
}


def load_assignments() -> dict[str, str]:
    assigned: dict[str, str] = {}
    for i in range(1, 5):
        path = DATA / "genre" / f"out-{i}.json"
        rows = json.loads(path.read_text(encoding="utf-8"))
        for row in rows:
            gid = row["id"]
            genre = row["genre"]
            if genre not in ALLOWED:
                raise SystemExit(f"unknown genre {genre!r} for {gid}")
            if gid in assigned:
                raise SystemExit(f"duplicate id {gid}")
            assigned[gid] = genre
    expected = {row["id"] for row in json.loads((DATA / "genre" / "all-in.json").read_text(encoding="utf-8"))}
    missing = expected - set(assigned)
    extra = set(assigned) - expected
    if missing or extra:
        raise SystemExit(f"id mismatch missing={sorted(missing)[:8]} extra={sorted(extra)[:8]}")
    unknown = set(OVERRIDES) - expected
    if unknown:
        raise SystemExit(f"override ids not found: {sorted(unknown)}")
    assigned.update(OVERRIDES)
    return assigned


def replace_tag(tags: list[str], genre: str) -> list[str]:
    out = []
    seen = set()
    for tag in tags:
        next_tag = genre if tag == "일반" else tag
        if next_tag in seen:
            continue
        seen.add(next_tag)
        out.append(next_tag)
    if genre not in seen:
        out.append(genre)
    return out


def main() -> None:
    assigned = load_assignments()
    path = DATA / "books-enrichment.json"
    enrichment = json.loads(path.read_text(encoding="utf-8"))
    changed = 0
    for book in enrichment:
        genre = assigned.get(book["id"])
        tags = book.get("tags") or []
        if "일반" not in tags and book.get("primary_tag") != "일반":
            if genre:
                raise SystemExit(f"{book['id']} was classified but is not tagged 일반")
            continue
        if not genre:
            raise SystemExit(f"{book['id']} is tagged 일반 but has no genre")
        book["tags"] = replace_tag(tags, genre)
        if book.get("primary_tag") == "일반":
            book["primary_tag"] = genre
        changed += 1

    leftover = [b["id"] for b in enrichment if "일반" in (b.get("tags") or []) or b.get("primary_tag") == "일반"]
    if leftover:
        raise SystemExit(f"일반 still present: {leftover[:8]}")

    path.write_text(json.dumps(enrichment, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    primary = Counter(b.get("primary_tag") for b in enrichment)
    tagged = Counter(t for b in enrichment for t in (b.get("tags") or []))
    print("updated", changed)
    print("primary", dict(primary))
    print("tagged", {g: tagged[g] for g in GENRES})


if __name__ == "__main__":
    main()
