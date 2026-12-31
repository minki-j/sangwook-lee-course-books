#!/usr/bin/env python3
"""Merge the per-chunk difficulty ratings into levels.json and apply manual corrections."""

from __future__ import annotations

import json
from pathlib import Path

DATA = Path("/Users/minkijung/Documents/이상욱-강의계획서/데이터")

OVERRIDES = {
    "마음과 몸": ("중급", "논증 중심 심신문제 입문서"),
    "리얼리티 플러스": ("중급", "논증이 긴 가상현실 철학서"),
    "표상하기와 개입하기": ("중급", "과학철학 입문 강의 교재"),
}


def main() -> None:
    rows = []
    for i in range(1, 5):
        rows += json.loads((DATA / "level" / f"out-{i}.json").read_text(encoding="utf-8"))
    titles = {b["id"]: b["title"] for b in json.loads((DATA / "books-inventory.json").read_text(encoding="utf-8"))}
    assert len(rows) == len(titles) and {r["id"] for r in rows} == set(titles), "ratings do not cover every book"
    applied = 0
    for r in rows:
        if titles[r["id"]] in OVERRIDES:
            r["level"], r["why"] = OVERRIDES[titles[r["id"]]]
            applied += 1
    (DATA / "levels.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
    print("books", len(rows), "overrides", applied)


if __name__ == "__main__":
    main()
