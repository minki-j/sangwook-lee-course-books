#!/usr/bin/env python3
"""Build the course list (one entry per section) and syllabus texts for the viewer."""

from __future__ import annotations

import json
import re
from collections import Counter
from html import unescape
from pathlib import Path

ROOT = Path("/Users/minkijung/Documents/이상욱-강의계획서")
DATA = ROOT / "데이터"
PORTAL = DATA / "portal"
TERM_CODE = {"1": "10", "2": "20"}
EMPTY = {"", ".", "..", "-", "첨부파일 참조.", "첨부파일 참조"}

PUA = {
    "\U000f0854": "『",
    "\U000f0855": "』",
    "\U000f02ee": "•",
    "\U000f0070": "★",
    "\U000f0e7c": "『",
    "\U000f0e7d": "』",
    chr(985172): "『",
    chr(985173): "』",
}
LINE_START = re.compile(
    r"^(★|※|■|□|▶|◎|◆|●|○|❍|❊|§|«|•|-|\*|/\$|\[|제\s*\d+\s*주|\(\d+\)|\d+[.)]\s|[가-하][.)]\s|Week\s*\d)"
)


def read_listing() -> list[dict]:
    items, cur = [], None
    for line in (ROOT / "목록.md").read_text(encoding="utf-8").splitlines():
        m = re.match(r"### (\d{4})-(\d)학기(.*)", line)
        if m:
            cur = (int(m.group(1)), m.group(2), m.group(3).strip())
            continue
        m = re.match(r"- \[(\S+) (.+?)\]\((\S+)\)(.*)", line)
        if m and cur:
            suup = re.search(r"suup=(\d+)", m.group(3)).group(1)
            note = m.group(4).strip()
            items.append(
                {
                    "year": cur[0],
                    "term": cur[1],
                    "campus": cur[2] or "서울",
                    "code": m.group(1),
                    "name": m.group(2).strip(),
                    "url": m.group(3),
                    "suup": suup,
                    "listing_note": note[1:].strip() if note.startswith("—") else "",
                }
            )
    return items


def clean_field(value) -> str:
    if value is None:
        return ""
    s = unescape(str(value)).replace("<br>", "\n").replace("\r", "")
    for k, v in PUA.items():
        s = s.replace(k, v)
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n{3,}", "\n\n", s).strip()
    s = re.sub(r"^\.(?=\S)", "", s)
    if s in EMPTY or (len(s) < 40 and re.search(r"첨부.*참조", s)):
        return ""
    return s


def ds(d: dict, name: str) -> list[dict]:
    try:
        return d[name][0]["list"] or []
    except (KeyError, IndexError, TypeError):
        return []


def reflow(t: str) -> str:
    """PDF extraction breaks lines at the page width; a trailing space marks a break between words."""
    out: list[str] = []
    prev: str | None = None
    for line in t.split("\n"):
        s = line.strip()
        if not s:
            out.append("")
            prev = None
            continue
        ends_paragraph = prev is not None and not prev.endswith(" ") and prev.rstrip().endswith(("다.", "요.", ":", ")"))
        if prev is not None and len(prev.strip()) >= 25 and not ends_paragraph and not LINE_START.match(s):
            out[-1] += (" " if prev.endswith(" ") else "") + s
        else:
            out.append(s)
        prev = line
    return "\n".join(out)


def fix_text(raw: str, from_pdf: bool) -> str:
    t = raw.replace("\r", "")
    for k, v in PUA.items():
        t = t.replace(k, v)
    t = re.sub(r"(?m)^(\s*)\uf000(?=더 )", r"\1• ", t)
    if from_pdf:
        t = reflow(t)
    parts = t.split("\uf000")
    t = parts[0] + "".join(("『" if i % 2 == 0 else "』") + p for i, p in enumerate(parts[1:]))
    t = re.sub(r"[ \t]+", " ", t)
    t = re.sub(r"\n{3,}", "\n\n", t)
    return t.strip()


def main() -> None:
    listing = read_listing()
    desc = json.loads((DATA / "course-descriptions.json").read_text(encoding="utf-8"))
    harvest = {}
    for line in (PORTAL / "harvest-index.jsonl").open(encoding="utf-8"):
        r = json.loads(line)
        c = r["catalog"]
        harvest[(c["year"], c["term"], c["suupNo"])] = r

    inventory = json.loads((DATA / "books-inventory.json").read_text(encoding="utf-8"))
    book_counts = Counter()
    for b in inventory:
        for a in b["appearances"]:
            book_counts[(a["year"], str(a["term"]), a["course_code"], str(a["suup"]))] += 1

    originals = sorted(p.name for p in (ROOT / "원본").iterdir() if not p.name.endswith(".err"))
    courses, texts = [], {}
    for it in listing:
        y, t, code, suup = it["year"], it["term"], it["code"], it["suup"]
        tc = TERM_CODE[t]
        cid = f"{y}-{t}-{code}-{suup}"
        prefix = f"{y}_{tc}_{code}_{suup}_"
        h = harvest.get((str(y), tc, suup), {})
        cat = h.get("catalog") or {}
        sj_path = PORTAL / "syllabi" / f"{y}_{tc}_{code}_{suup}.json"
        sj = json.loads(sj_path.read_text(encoding="utf-8")) if sj_path.exists() else {}
        info = (ds(sj, "DS_L_COURSE_PLAN_INFO") or [{}])[0]
        course = (ds(sj, "DS_L_COURSE") or [{}])[0]
        timing = (ds(sj, "DS_SUUPGG11TTM01") or [{}])[0]

        weeks = []
        for w in ds(sj, "DS_L_COURSE_PLAN_WEEK"):
            subject = clean_field(w.get("subject"))
            if subject:
                weeks.append({"week": w.get("jucha"), "subject": subject})
        portal_books = []
        for bk in ds(sj, "DS_L_COURSE_PLAN_BOOK") + ds(sj, "DS_L_COURSE_PLAN_BOOK_AN"):
            title = clean_field(bk.get("textNm"))
            if title:
                portal_books.append(
                    {
                        "title": title,
                        "author": clean_field(bk.get("textJeoja")),
                        "publisher": clean_field(bk.get("textPublisher")),
                    }
                )
        grading = []
        for key, label in (
            ("attendRatio", "출석"),
            ("midexamRatio", "중간시험"),
            ("finalexamRatio", "기말시험"),
            ("reportRatio", "과제"),
            ("discussRatio", "토론"),
            ("teamprojectRatio", "팀 프로젝트"),
            ("studyactivityRatio", "학습활동"),
            ("quizRatio", "퀴즈"),
            ("etcEvalitemRatio1", "기타"),
        ):
            v = course.get(key)
            if isinstance(v, (int, float)) and v > 0:
                grading.append(f"{label} {int(v)}%")

        files = []
        for name in originals:
            if name.startswith(prefix):
                ext = name.rsplit(".", 1)[-1].lower()
                files.append({"path": f"원본/{name}", "type": ext})
                text_path = None
                for folder in ("본문-추가", "본문"):
                    cand = ROOT / folder / f"{name}.txt"
                    if cand.exists():
                        text_path = cand
                        break
                if text_path:
                    body = fix_text(text_path.read_text(encoding="utf-8", errors="replace"), ext == "pdf")
                    if body:
                        texts.setdefault(cid, []).append({"file": name, "text": body})
        attach_names = [clean_field(a.get("fileNm")) for a in ds(sj, "DS_ATTACH_FILES") if a.get("fileNm")]

        time_str = clean_field(timing.get("suupTimeStr")) or clean_field(cat.get("suupTimes"))
        time_str = re.sub(r"^無 [^,]*,?", "", time_str).strip(" ,")
        name_key = re.sub(r"\s+", "", it["name"])
        courses.append(
            {
                "id": cid,
                "year": y,
                "term": t,
                "code": code,
                "suup": suup,
                "name": it["name"],
                "name_en": clean_field(cat.get("gwamokEnm")),
                "renamed": clean_field(cat.get("chgGwamokNm")),
                "campus": it["campus"],
                "kind": clean_field(cat.get("isuGbNm")) or clean_field(course.get("courseTypeNm")),
                "credits": cat.get("hakjeom") or timing.get("hakjeom") or None,
                "time": time_str,
                "dept": clean_field(cat.get("gnjSosokNm")) or clean_field(timing.get("gnjSosokNm")),
                "portal_url": it["url"],
                "description": desc["courses"].get(f"{code}|{name_key}") or desc["courses"].get(code, ""),
                "topic": desc["topics"].get(f"{y}-{t}-{code}", ""),
                "note": it["listing_note"] if "계획서" in it["listing_note"] else "",
                "book_count": book_counts[(y, t, code, suup)],
                "plan": {
                    "summary": clean_field(info.get("gwamokYoyak") or info.get("lectSummary1")),
                    "goals": clean_field(info.get("gwamokMokpyo")),
                    "overview": clean_field(info.get("gwamokGaeyo")),
                    "detail_goals": [g for g in (clean_field(info.get(f"detailGoal{i}")) for i in (1, 2, 3)) if g],
                    "method": clean_field(info.get("progType")),
                    "grading": grading,
                    "weeks": weeks,
                    "books": portal_books,
                    "attachments": attach_names,
                },
                "files": files,
                "has_text": cid in texts,
            }
        )

    missing_desc = sorted({c["code"] for c in courses if not c["description"]})
    courses.sort(key=lambda c: (c["year"], c["term"], c["code"], c["suup"]))
    (DATA / "courses.json").write_text(json.dumps(courses, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "courses-data.js").write_text(
        "window.COURSES = " + json.dumps(courses, ensure_ascii=False) + ";\n", encoding="utf-8"
    )
    (ROOT / "syllabus-text.js").write_text(
        "window.SYLLABUS_TEXT = " + json.dumps(texts, ensure_ascii=False) + ";\n", encoding="utf-8"
    )
    print("courses", len(courses))
    print("with books", sum(1 for c in courses if c["book_count"]))
    print("with text", len(texts))
    print("with files", sum(1 for c in courses if c["files"]))
    print("missing descriptions", missing_desc)


if __name__ == "__main__":
    main()
