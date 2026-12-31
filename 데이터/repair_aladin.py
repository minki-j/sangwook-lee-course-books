#!/usr/bin/env python3
"""Repair Aladin matches: recover covers, search foreign books, fill gaps."""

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
        cover = re.search(r'<img[^>]+src="(https://image\.aladin\.co\.kr/product/[^"]+)"[^>]*class="front_cover', block)
        if not cover:
            cover = re.search(r'class="front_cover[^"]*"[^>]*src="([^"]+)"', block)
        if not cover:
            cover = re.search(r'<img src="(https://image\.aladin\.co\.kr/product/[^"]+)"[^>]*class="i_cover"', block)
        author_line = ""
        for li in re.findall(r"<li>(.*?)</li>", block, re.S):
            if "지은이" in li or "(지은이)" in li or "옮긴이" in li:
                author_line = unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", "", li))).strip()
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
                "aladin_title": title_text,
                "author_line": author_line,
                "cover_url": cover_url,
                "url": f"https://www.aladin.co.kr/shop/wproduct.aspx?ItemId={item.group(1)}",
            }
        )
    return results


def score(book: dict, hit: dict) -> float:
    title = norm(book["title"])
    hit_title = norm(hit["aladin_title"])
    if not title or not hit_title:
        return 0.0
    s = 0.0
    if title == hit_title:
        s += 8
    elif title in hit_title or hit_title in title:
        s += 5
    else:
        raw_tokens = [t for t in re.split(r"\s+", book["title"]) if len(t) >= 2]
        if raw_tokens:
            overlap = sum(1 for t in raw_tokens if norm(t) and norm(t) in hit_title)
            s += 3 * overlap / len(raw_tokens)
    author = book.get("authors_from_syllabus") or book.get("author") or ""
    hit_author = norm(hit.get("author_line") or "")
    if author and hit_author:
        parts = [norm(p) for p in re.split(r"[,·/]|외|지음|엮음|\(|\)", author) if len(norm(p)) >= 2]
        if any(p and p in hit_author for p in parts):
            s += 3
    bad = ["읽기", "해제", "해설", "요약", "큰글자", "만화"]
    if not any(b in book["title"] for b in bad) and any(b in hit["aladin_title"] for b in bad):
        s -= 2
    # exact title is enough even if author line failed
    if title == hit_title:
        s = max(s, 8)
    return s


def search(query: str, target: str, cache_name: str) -> list[dict]:
    CACHE.mkdir(parents=True, exist_ok=True)
    path = CACHE / cache_name
    if path.exists() and path.stat().st_size > 1000:
        html = path.read_text(encoding="utf-8", errors="replace")
    else:
        url = "https://www.aladin.co.kr/search/wsearchresult.aspx?" + urllib.parse.urlencode(
            {"SearchTarget": target, "SearchWord": query}
        )
        html = fetch(url).decode("utf-8", errors="replace")
        path.write_text(html, encoding="utf-8")
        time.sleep(0.35)
    return parse_results(html)


def download_cover(item_id: str, cover_url: str) -> str:
    if not item_id:
        return ""
    COVERS.mkdir(parents=True, exist_ok=True)
    dest = COVERS / f"{item_id}.jpg"
    if dest.exists() and dest.stat().st_size > 500:
        return f"covers/{item_id}.jpg"
    urls = []
    if cover_url:
        urls.append(cover_url)
        urls.append(cover_url.replace("/cover500/", "/cover200/"))
    for url in urls:
        try:
            fetch(url, dest)
            time.sleep(0.12)
            if dest.exists() and dest.stat().st_size > 500:
                return f"covers/{item_id}.jpg"
        except Exception:
            continue
    dest.unlink(missing_ok=True)
    return ""


def looks_english(title: str) -> bool:
    letters = re.findall(r"[A-Za-z]", title)
    hangul = re.findall(r"[가-힣]", title)
    return len(letters) >= 6 and len(letters) > len(hangul)


def best_from_hits(book: dict, hits: list[dict]) -> dict | None:
    if not hits:
        return None
    ranked = sorted(((score(book, h), h) for h in hits), key=lambda x: x[0], reverse=True)
    best_score, best = ranked[0]
    if best_score < 5:
        return None
    return {"score": round(best_score, 2), **best, "candidates": [
        {"score": round(sc, 2), "aladin_title": h["aladin_title"], "item_id": h["item_id"]}
        for sc, h in ranked[:5]
    ]}


def main() -> None:
    books = {b["id"]: b for b in json.loads(INVENTORY.read_text(encoding="utf-8"))}
    rows = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else []
    by_id = {r["id"]: r for r in rows}

    repaired = []
    for i, book in enumerate(books.values(), 1):
        row = by_id.get(book["id"], {"id": book["id"], "title": book["title"]})
        hits = []
        # reparse existing caches for this id
        for path in CACHE.glob(f"{book['id']}_*.html"):
            hits.extend(parse_results(path.read_text(encoding="utf-8", errors="replace")))
        match = best_from_hits(book, hits)
        if match is None or looks_english(book["title"]) or looks_english(book.get("title_en") or ""):
            q = book.get("title_en") or book["title"]
            if looks_english(q) or match is None:
                foreign = search(q, "Foreign", f"{book['id']}_foreign_{re.sub(r'[^A-Za-z0-9가-힣]+', '_', q)[:60]}.html")
                hits.extend(foreign)
                match = best_from_hits(book, hits) or match
        if match is None and not looks_english(book["title"]):
            # retry Korean search if first pass missed
            extra = search(book["title"], "Book", f"{book['id']}_retry_{re.sub(r'[^A-Za-z0-9가-힣]+', '_', book['title'])[:60]}.html")
            match = best_from_hits(book, extra)
        cover_path = ""
        if match:
            cover_path = download_cover(match["item_id"], match.get("cover_url") or "")
            row = {
                "id": book["id"],
                "title": book["title"],
                "matched": True,
                "done": True,
                "cover_path": cover_path,
                "score": match["score"],
                "item_id": match["item_id"],
                "aladin_title": match["aladin_title"],
                "author_line": match.get("author_line") or "",
                "cover_url": match.get("cover_url") or "",
                "url": match["url"],
                "candidates": match.get("candidates") or [],
            }
        else:
            # keep a search link even if no confident product match
            q = book["title"]
            row = {
                "id": book["id"],
                "title": book["title"],
                "matched": False,
                "done": True,
                "cover_path": "",
                "url": "https://www.aladin.co.kr/search/wsearchresult.aspx?"
                + urllib.parse.urlencode({"SearchTarget": "Book", "SearchWord": q}),
            }
        repaired.append(row)
        if i % 20 == 0 or i == len(books):
            OUT.write_text(json.dumps(repaired, ensure_ascii=False, indent=2), encoding="utf-8")
            print(
                f"{i}/{len(books)} matched={sum(1 for r in repaired if r.get('matched'))} "
                f"covers={sum(1 for r in repaired if r.get('cover_path'))}",
                flush=True,
            )
    OUT.write_text(json.dumps(repaired, ensure_ascii=False, indent=2), encoding="utf-8")
    print("DONE")


if __name__ == "__main__":
    main()
