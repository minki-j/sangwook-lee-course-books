#!/usr/bin/env python3
"""Build a crawler-visible index.html from 뷰어.html and catalog.json.

Usage:
    python3 데이터/build_site.py <output html path>
"""

from __future__ import annotations

import html
import json
import re
import sys
import unicodedata
from pathlib import Path
from urllib.parse import quote

MIN_COUNT = 4
MIN_LATEST_YEAR = 2020

GRID_EMPTY = '<div class="grid" id="grid"></div>'
GRID_OPEN = '<div class="grid" id="grid">'
LEVELS = ("입문", "중급", "상급")
# Characters encodeURI leaves unescaped (ECMA-262).
_ENCODEURI_SAFE = ";/?:@&=+$,-_.!~*'()#"


def encode_uri(value: str) -> str:
    return quote(value, safe=_ENCODEURI_SAFE, encoding="utf-8")


def esc(value) -> str:
    return html.escape("" if value is None else str(value), quote=True)


def term_rank(appearance: dict) -> int:
    return int(appearance["year"]) * 10 + int(appearance["term"])


def last_appearance(book: dict) -> dict:
    appearances = book.get("appearances") or []
    if not appearances:
        raise ValueError("book %r has no appearances" % (book.get("title") or book.get("id"),))
    return max(appearances, key=term_rank)


def title_sort_key(title: str):
    """Approximate Intl.Collator('ko', {numeric: true, ignorePunctuation: true})."""
    text = unicodedata.normalize("NFC", title or "")
    key = []
    for chunk in re.split(r"(\d+)", text):
        if not chunk:
            continue
        if chunk.isdigit():
            key.append((1, int(chunk), ""))
            continue
        cleaned = "".join(
            ch
            for ch in chunk
            if not ch.isspace() and unicodedata.category(ch)[0] not in ("P", "S", "Z")
        )
        key.append((0, 0, cleaned.casefold()))
    return key


def load_books(catalog_path: Path) -> list:
    data = json.loads(catalog_path.read_text(encoding="utf-8"))
    if isinstance(data, list):
        return data
    if isinstance(data, dict) and isinstance(data.get("books"), list):
        return data["books"]
    raise SystemExit("catalog.json must be a list of books or a dict with key 'books'")


def select_books(books: list) -> list:
    selected = []
    for book in books:
        if int(book.get("count") or 0) < MIN_COUNT:
            continue
        last = last_appearance(book)
        if int(last["year"]) < MIN_LATEST_YEAR:
            continue
        selected.append(book)
    selected.sort(
        key=lambda book: (
            -term_rank(last_appearance(book)),
            -int(book.get("count") or 0),
            title_sort_key(book.get("title") or ""),
        )
    )
    return selected


def ordered_tags(book: dict) -> list:
    primary = book.get("primary_tag") or ""
    tags = list(book.get("tags") or [])
    ordered = []
    if primary:
        ordered.append(primary)
    for tag in tags:
        if tag and tag != primary:
            ordered.append(tag)
    return ordered


def unique_course_names(book: dict) -> list:
    names = []
    seen = set()
    for appearance in sorted(book.get("appearances") or [], key=term_rank, reverse=True):
        name = appearance.get("course_name") or ""
        if name not in seen:
            seen.add(name)
            names.append(name)
    return names


def cover_html(book: dict) -> str:
    title = book.get("title") or ""
    aladin_url = book.get("aladin_url") or ""
    cover = book.get("cover") or ""
    if aladin_url:
        open_tag = (
            '<a class="cover" href="%s" target="_blank" rel="noopener noreferrer">'
            % esc(aladin_url)
        )
        close_tag = "</a>"
    else:
        open_tag = '<div class="cover">'
        close_tag = "</div>"
    if cover:
        src = encode_uri("데이터/" + cover)
        inner = (
            '<img src="%s" alt="%s" loading="lazy" decoding="async">'
            % (esc(src), esc("『%s』 표지" % title))
        )
    else:
        inner = '<div class="none">%s</div>' % esc(title)
    return open_tag + inner + close_tag


def by_html(book: dict) -> str:
    parts = [esc(book.get("author") or "")]
    translator = book.get("translator") or ""
    publisher = book.get("publisher") or ""
    if translator:
        parts.append("<br>%s 옮김" % esc(translator))
    if publisher:
        parts.append('<br><span class="pub">%s</span>' % esc(publisher))
    return '<p class="by">%s</p>' % "".join(parts)


def tags_html(book: dict) -> str:
    bits = []
    level = book.get("level") or ""
    if level:
        idx = LEVELS.index(level) if level in LEVELS else -1
        bars = "".join(
            '<i class="on"></i>' if i <= idx else "<i></i>" for i in range(len(LEVELS))
        )
        bits.append(
            '<span class="level"><span class="meter" aria-hidden="true">%s</span>%s</span>'
            % (bars, esc(level))
        )
    for tag in ordered_tags(book):
        bits.append('<span class="tag" data-tag="%s">%s</span>' % (esc(tag), esc(tag)))
    return '<div class="tags">%s</div>' % "".join(bits)


def card_html(book: dict) -> str:
    title = book.get("title") or ""
    title_en = book.get("title_en") or ""
    last = last_appearance(book)
    lines = [
        '<article class="card">',
        '<div class="card-head">',
        cover_html(book),
        "<div>",
        "<h2>%s</h2>" % esc(title),
    ]
    if title_en and title_en != title:
        lines.append('<p class="en">%s</p>' % esc(title_en))
    lines.append(by_html(book))
    lines.append(tags_html(book))
    lines.append("</div>")
    lines.append("</div>")
    lines.append('<p class="summary">%s</p>' % esc(book.get("summary") or ""))
    lines.append(
        '<div class="usage"><p><span><b>%s회</b> 지정</span>'
        "<span>최근 %s년 %s학기</span></p>"
        '<span class="strip"></span></div>'
        % (esc(book.get("count") or 0), esc(last["year"]), esc(last["term"]))
    )
    course_names = unique_course_names(book)
    lines.append(
        '<div class="course-toggle"><p class="link">사용한 강좌: %s</p></div>'
        % esc(", ".join(course_names))
    )
    lines.append("</article>")
    return "".join(lines)


def build(output_path: Path) -> int:
    root = Path(__file__).resolve().parent.parent
    viewer_path = root / "뷰어.html"
    catalog_path = root / "catalog.json"
    if not viewer_path.is_file():
        raise SystemExit("뷰어.html not found at %s" % viewer_path)
    if not catalog_path.is_file():
        raise SystemExit("catalog.json not found at %s" % catalog_path)

    source = viewer_path.read_bytes()
    marker = GRID_EMPTY.encode("utf-8")
    count = source.count(marker)
    if count != 1:
        raise SystemExit(
            'expected exactly one %s in 뷰어.html, found %d' % (GRID_EMPTY, count)
        )

    books = select_books(load_books(catalog_path))
    inner = "".join(card_html(book) for book in books)
    replacement = (GRID_OPEN + inner + "</div>").encode("utf-8")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(source.replace(marker, replacement, 1))
    print(len(books))
    return len(books)


def main(argv: list) -> None:
    if len(argv) != 2:
        raise SystemExit("usage: python3 데이터/build_site.py <output html path>")
    build(Path(argv[1]))


if __name__ == "__main__":
    main(sys.argv)
