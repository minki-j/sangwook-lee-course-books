#!/usr/bin/env python3
"""Merge inventory, enrichment, and Aladin matches into catalog JSON and Excel."""

from __future__ import annotations

import json
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.datavalidation import DataValidation

ROOT = Path("/Users/minkijung/Documents/이상욱-강의계획서")
DATA = ROOT / "데이터"


def appearance_label(a: dict) -> str:
    term = {"1": "1학기", "2": "2학기", "여름": "여름", "겨울": "겨울"}.get(str(a.get("term")), str(a.get("term")))
    return f"{a.get('year')}-{term} {a.get('course_code')} {a.get('course_name')}"


def main() -> None:
    inventory = json.loads((DATA / "books-inventory.json").read_text(encoding="utf-8"))
    enrichment = {e["id"]: e for e in json.loads((DATA / "books-enrichment.json").read_text(encoding="utf-8"))}
    aladin = {r["id"]: r for r in json.loads((DATA / "aladin-matches.json").read_text(encoding="utf-8"))}
    levels_path = DATA / "levels.json"
    levels = {r["id"]: r for r in json.loads(levels_path.read_text(encoding="utf-8"))} if levels_path.exists() else {}

    catalog = []
    for book in inventory:
        en = enrichment.get(book["id"], {})
        ad = aladin.get(book["id"], {})
        author = en.get("author") or book.get("authors_from_syllabus") or ""
        translator = en.get("translator") or book.get("translators_from_syllabus") or ""
        cover_rel = ad.get("cover_path") or ""
        catalog.append(
            {
                "id": book["id"],
                "title": book["title"],
                "title_en": book.get("title_en") or "",
                "author": author,
                "translator": translator,
                "publisher": book.get("publisher_from_syllabus") or "",
                "count": book["count"],
                "summary": en.get("summary") or "",
                "tags": en.get("tags") or [],
                "primary_tag": en.get("primary_tag") or "철학 고전·인식론",
                "level": levels.get(book["id"], {}).get("level", ""),
                "level_note": levels.get(book["id"], {}).get("why", ""),
                "identified": bool(en.get("identified", True)),
                "aladin_url": ad.get("url") or "",
                "aladin_matched": bool(ad.get("matched")),
                "aladin_title": ad.get("aladin_title") or "",
                "cover": cover_rel,
                "appearances": book.get("appearances") or [],
                "appearance_text": " · ".join(appearance_label(a) for a in book.get("appearances") or []),
                "notes": book.get("notes") or "",
            }
        )

    catalog.sort(key=lambda b: (-b["count"], b["title"]))
    (DATA / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")

    wb = Workbook()
    ws = wb.active
    ws.title = "최종목록"
    headers = [
        "횟수",
        "제목",
        "원제",
        "저자",
        "역자",
        "출판사_강의계획서",
        "대표태그",
        "난이도",
        "태그",
        "요약",
        "알라딘",
        "알라딘확인",
        "표지파일",
        "지정된 수업",
        "비고",
    ]
    ws.append(headers)
    header_fill = PatternFill("solid", fgColor="1F4E79")
    header_font = Font(color="FFFFFF", bold=True)
    for col, _ in enumerate(headers, 1):
        cell = ws.cell(1, col)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical="center", wrap_text=True)

    for book in catalog:
        ws.append(
            [
                book["count"],
                book["title"],
                book["title_en"],
                book["author"],
                book["translator"],
                book["publisher"],
                book["primary_tag"],
                book["level"],
                ", ".join(book["tags"]),
                book["summary"],
                book["aladin_url"],
                "확인" if book["aladin_matched"] else "검색",
                book["cover"],
                book["appearance_text"],
                book["notes"],
            ]
        )
        row = ws.max_row
        url = book["aladin_url"]
        if url:
            cell = ws.cell(row, 11)
            cell.hyperlink = url
            cell.font = Font(color="0563C1", underline="single")
        ws.cell(row, 10).alignment = Alignment(wrap_text=True, vertical="top")
        ws.cell(row, 14).alignment = Alignment(wrap_text=True, vertical="top")

    widths = [8, 36, 28, 24, 18, 18, 12, 8, 22, 70, 18, 12, 22, 55, 28]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}{ws.max_row}"
    ws.row_dimensions[1].height = 22

    # appearances sheet
    wa = wb.create_sheet("지정내역")
    wa.append(["제목", "저자", "연도", "학기", "학수번호", "수업명", "수업번호", "역할"])
    for col in range(1, 9):
        cell = wa.cell(1, col)
        cell.fill = header_fill
        cell.font = header_font
    for book in catalog:
        for a in book["appearances"]:
            wa.append(
                [
                    book["title"],
                    book["author"],
                    a.get("year"),
                    a.get("term"),
                    a.get("course_code"),
                    a.get("course_name"),
                    a.get("suup"),
                    a.get("role"),
                ]
            )
    for i, w in enumerate([36, 24, 8, 8, 12, 28, 12, 12], 1):
        wa.column_dimensions[get_column_letter(i)].width = w
    wa.freeze_panes = "A2"
    wa.auto_filter.ref = f"A1:H{wa.max_row}"

    # summary sheet
    ws2 = wb.create_sheet("집계")
    ws2.append(["항목", "값"])
    ws2.append(["고유 도서", len(catalog)])
    ws2.append(["분반 출현 합계", sum(b["count"] for b in catalog)])
    ws2.append(["알라딘 상품 확인", sum(1 for b in catalog if b["aladin_matched"])])
    ws2.append(["표지 있음", sum(1 for b in catalog if b["cover"])])
    for tag in ["과학철학", "마음철학", "기술", "정보철학", "윤리학", "정치·경제·사회", "진화와 인간 본성", "뇌·심리·행동", "철학 고전·인식론", "과학사·과학과 사회", "환경·기후·건강", "역사·문화·인류학", "문학·SF"]:
        ws2.append([f"대표태그 {tag}", sum(1 for b in catalog if b["primary_tag"] == tag)])
    for level in ["입문", "중급", "상급"]:
        ws2.append([f"난이도 {level}", sum(1 for b in catalog if b["level"] == level)])
    ws2.column_dimensions["A"].width = 24
    ws2.column_dimensions["B"].width = 12

    courses_path = DATA / "courses.json"
    if courses_path.exists():
        courses = json.loads(courses_path.read_text(encoding="utf-8"))
        wc = wb.create_sheet("강좌")
        course_headers = ["연도", "학기", "학수번호", "수업번호", "과목명", "영문명", "이수구분", "학점", "설명", "이번 학기 주제", "지정 도서 수", "계획서 원본", "포털 계획서"]
        wc.append(course_headers)
        for col in range(1, len(course_headers) + 1):
            cell = wc.cell(1, col)
            cell.fill = header_fill
            cell.font = header_font
        for c in courses:
            wc.append(
                [
                    c["year"],
                    f"{c['term']}학기",
                    c["code"],
                    c["suup"],
                    c["name"] + (f" ({c['campus']})" if c["campus"] != "서울" else ""),
                    c["name_en"],
                    c["kind"],
                    c["credits"],
                    c["description"],
                    c["topic"],
                    c["book_count"],
                    ", ".join(f["path"] for f in c["files"]),
                    c["portal_url"],
                ]
            )
            row = wc.max_row
            wc.cell(row, 9).alignment = Alignment(wrap_text=True, vertical="top")
            link = wc.cell(row, 13)
            link.hyperlink = c["portal_url"]
            link.value = "열기"
            link.font = Font(color="0563C1", underline="single")
        for i, w in enumerate([7, 7, 11, 9, 28, 30, 12, 6, 70, 36, 11, 40, 10], 1):
            wc.column_dimensions[get_column_letter(i)].width = w
        wc.freeze_panes = "A2"
        wc.auto_filter.ref = f"A1:{get_column_letter(len(course_headers))}{wc.max_row}"
        ws2.append(["강좌(분반)", len(courses)])
        ws2.append(["지정 도서가 있는 강좌", sum(1 for c in courses if c["book_count"])])

    (ROOT / "catalog-data.js").write_text(
        "window.CATALOG = " + json.dumps(catalog, ensure_ascii=False) + ";\n", encoding="utf-8"
    )

    out = ROOT / "이상욱-추천도서-최종목록.xlsx"
    wb.save(out)
    print("books", len(catalog))
    print("excel", out)
    print("matched", sum(1 for b in catalog if b["aladin_matched"]))
    print("covers", sum(1 for b in catalog if b["cover"]))


if __name__ == "__main__":
    main()
