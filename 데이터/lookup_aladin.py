#!/usr/bin/env python3
"""Look up Aladin product pages and covers for the syllabus book inventory."""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
from html import unescape
from pathlib import Path

ROOT = Path("/Users/minkijung/Documents/이상욱-강의계획서/데이터")
INVENTORY = ROOT / "books-inventory.json"
CACHE = ROOT / "aladin-cache"
COVERS = ROOT / "covers"
OUT = ROOT / "aladin-matches.json"
UA = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)


def fetch(url: str, dest: Path | None = None) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ko-KR,ko;q=0.9"})
    with urllib.request.urlopen(req, timeout=30) as resp:
        data = resp.read()
    if dest is not None:
        dest.write_bytes(data)
    return data


def norm(text: str) -> str:
    text = unescape(text or "").lower()
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"[\s`\"'“”‘’『』「」《》〈〉\[\]\(\){}·•,.:;!?/\\|_+\-]", "", text)
    return text


def parse_results(html: str) -> list[dict]:
    results = []
    for block in re.split(r'<div class="ss_book_box"', html)[1:]:
        item = re.search(r'itemId="(\d+)"', block)
        title = re.search(r'class="bo3"[^>]*>(.*?)</a>', block, re.S)
        cover = re.search(r'class="front_cover[^"]*"[^>]*src="([^"]+)"', block)
        if not cover:
            cover = re.search(r'<img src="(https://image\.aladin\.co\.kr/product/[^"]+)"[^>]*class="i_cover"', block)
        author_line = ""
        lis = re.findall(r"<li>(.*?)</li>", block, re.S)
        for li in lis:
            if "지은이" in li or "지음" in li or "(지은이)" in li or "옮긴이" in li:
                author_line = re.sub(r"<[^>]+>", "", li)
                author_line = unescape(re.sub(r"\s+", " ", author_line)).strip()
                break
        if not item or not title:
            continue
        title_text = unescape(re.sub(r"<[^>]+>", "", title.group(1))).strip()
        cover_url = cover.group(1) if cover else ""
        if cover_url:
            cover_url = cover_url.replace("/cover200/", "/cover500/").replace("/cover150/", "/cover500/")
        results.append(
            {
                "item_id": item.group(1),
                "title": title_text,
                "author_line": author_line,
                "cover_url": cover_url,
                "url": f"https://www.aladin.co.kr/shop/wproduct.aspx?ItemId={item.group(1)}",
            }
        )
    return results


def score(book: dict, hit: dict) -> float:
    title = norm(book["title"])
    hit_title = norm(hit["title"])
    if not title or not hit_title:
        return 0.0
    s = 0.0
    if title == hit_title:
        s += 8
    elif title in hit_title or hit_title in title:
        s += 5
    else:
        # token overlap on original strings
        raw_tokens = [t for t in re.split(r"\s+", book["title"]) if len(t) >= 2]
        if raw_tokens:
            overlap = sum(1 for t in raw_tokens if norm(t) and norm(t) in hit_title)
            s += 3 * overlap / len(raw_tokens)
    author = book.get("authors_from_syllabus") or ""
    author_n = norm(author)
    hit_author = norm(hit.get("author_line") or "")
    if author_n and hit_author:
        parts = [norm(p) for p in re.split(r"[,·/]|외|지음|엮음", author) if len(norm(p)) >= 2]
        if any(p and p in hit_author for p in parts) or author_n[:4] in hit_author:
            s += 3
        else:
            s -= 1
    publisher = norm(book.get("publisher_from_syllabus") or "")
    if publisher and publisher in hit_author:
        s += 1
    # prefer not study guides / comics unless the syllabus title says so
    bad = ["읽기", "해제", "해설", "요약", "큰글자", "만화"]
    if not any(b in book["title"] for b in bad) and any(b in hit["title"] for b in bad):
        s -= 2
    return s


def search(query: str, cache_name: str) -> list[dict]:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / cache_name
    if path.exists() and path.stat().st_size > 1000:
        html = path.read_text(encoding="utf-8", errors="replace")
    else:
        url = "https://www.aladin.co.kr/search/wsearchresult.aspx?" + urllib.parse.urlencode(
            {"SearchTarget": "Book", "SearchWord": query, "x": "0", "y": "0"}
        )
        html = fetch(url).decode("utf-8", errors="replace")
        path.write_text(html, encoding="utf-8")
        time.sleep(0.35)
    return parse_results(html)


def best_match(book: dict) -> dict:
    queries = []
    title = book["title"]
    author = (book.get("authors_from_syllabus") or "").split(",")[0].split("·")[0].strip()
    queries.append(title)
    if author:
        queries.append(f"{title} {author}")
    if book.get("title_en"):
        queries.append(book["title_en"])
    seen = []
    for i, q in enumerate(queries):
        safe = re.sub(r"[^A-Za-z0-9가-힣]+", "_", q)[:80]
        hits = search(q, f"{book['id']}_{i}_{safe}.html")
        seen.extend(hits)
        if hits and score(book, hits[0]) >= 8:
            break
    if not seen:
        return {"matched": False, "query_title": title}
    ranked = sorted(((score(book, h), h) for h in seen), key=lambda x: x[0], reverse=True)
    best_score, best = ranked[0]
    matched = best_score >= 5
    return {
        "matched": matched,
        "score": round(best_score, 2),
        "query_title": title,
        **best,
        "candidates": [
            {"score": round(sc, 2), "title": h["title"], "item_id": h["item_id"], "author_line": h["author_line"]}
            for sc, h in ranked[:5]
        ],
    }


def download_cover(item_id: str, cover_url: str) -> str:
    if not cover_url:
        return ""
    COVERS.mkdir(parents=True, exist_ok=True)
    ext = ".jpg" if ".jpg" in cover_url.lower() else Path(urllib.parse.urlparse(cover_url).path).suffix or ".jpg"
    dest = COVERS / f"{item_id}{ext}"
    if dest.exists() and dest.stat().st_size > 500:
        return str(dest)
    try:
        fetch(cover_url, dest)
        time.sleep(0.15)
        if dest.stat().st_size < 500:
            dest.unlink(missing_ok=True)
            return ""
        return str(dest)
    except Exception:
        return ""


def main() -> None:
    books = json.loads(INVENTORY.read_text(encoding="utf-8"))
    existing = {}
    if OUT.exists():
        existing = {row["id"]: row for row in json.loads(OUT.read_text(encoding="utf-8"))}
    rows = []
    for i, book in enumerate(books, 1):
        if book["id"] in existing and existing[book["id"]].get("done"):
            rows.append(existing[book["id"]])
            continue
        try:
            match = best_match(book)
            cover_path = ""
            if match.get("matched"):
                cover_path = download_cover(match["item_id"], match.get("cover_url") or "")
            row = {"id": book["id"], "title": book["title"], "done": True, "cover_path": cover_path, **match}
        except Exception as exc:
            row = {"id": book["id"], "title": book["title"], "done": False, "matched": False, "error": str(exc)}
        rows.append(row)
        if i % 10 == 0 or i == len(books):
            OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
            matched_n = sum(1 for r in rows if r.get("matched"))
            print(f"{i}/{len(books)} matched={matched_n} last={book['title'][:40]}", flush=True)
    OUT.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    print("DONE", sum(1 for r in rows if r.get("matched")), "/", len(rows))


if __name__ == "__main__":
    main()
