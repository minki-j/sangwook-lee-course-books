#!/usr/bin/env python3
"""Add the 정보철학 tag to books-enrichment.json.

PRIMARY books are about information, computation, digital media, networks, data or platforms
themselves. SECONDARY books keep their primary tag and gain 정보철학 as an extra tag.
Books about AI or robots as such stay under 기술.
"""

from __future__ import annotations

import json
from pathlib import Path

DATA = Path("/Users/minkijung/Documents/이상욱-강의계획서/데이터")
TAG = "정보철학"

PRIMARY = [
    "인포메이션",
    "정보철학 입문",
    "The Philosophy of Information",
    "생각하지 않는 사람들",
    "감시 자본주의 시대",
    "네트워크 혁명, 그 열림과 닫힘",
    "수학자, 컴퓨터를 만들다: 라이프니츠에서 튜링까지",
    "이노베이터",
    "생각하는 기계",
    "앨런 튜링의 이미테이션 게임",
    "인간의 인간적 활용",
    "대화를 잃어버린 사람들",
    "외로워지는 사람들",
    "인스타 브레인",
    "디지털 미니멀리즘",
    "주목하지 않을 권리",
    "멈추지 못하는 사람들",
    "불안 세대",
    "시스템 에러",
    "자유문화",
    "넥서스",
    "안녕, 인간",
    "경험의 멸종",
]

SECONDARY = [
    "죽도록 즐기기",
    "플랫폼 제국의 미래",
    "머신, 플랫폼, 크라우드",
    "유튜브 레볼루션",
    "위키노믹스",
    "한계비용 제로사회",
    "펭귄과 리바이어던",
    "마스터 알고리즘",
    "AI 지도책",
    "AI는 인간을 먹고 자란다",
    "AI, 편견을 넘다",
    "알고리즘, 패러다임, 법",
    "인공지능 시대의 철학자들",
    "포스트휴먼이 몰려온다",
    "포스트휴먼으로 살아가기",
    "인공지능 시대의 인간학",
    "계산가능성과 논리",
    "초연결 혁명, 미래지도",
    "가상현실의 철학적 의미",
    "리얼리티 플러스",
    "공간의 역사",
    "포스트 자본주의 새로운 시작",
    "제2의 기계 시대",
    "인에비터블, 미래의 정체",
]


def main() -> None:
    inventory = json.loads((DATA / "books-inventory.json").read_text(encoding="utf-8"))
    title_to_ids: dict[str, list[str]] = {}
    for b in inventory:
        title_to_ids.setdefault(b["title"], []).append(b["id"])

    path = DATA / "books-enrichment.json"
    enrichment = json.loads(path.read_text(encoding="utf-8"))
    by_id = {e["id"]: e for e in enrichment}

    missing = [t for t in PRIMARY + SECONDARY if t not in title_to_ids]
    if missing:
        raise SystemExit(f"titles not in inventory: {missing}")

    for title in PRIMARY:
        for bid in title_to_ids[title]:
            e = by_id[bid]
            e["tags"] = [TAG] + [t for t in e["tags"] if t != TAG]
            e["primary_tag"] = TAG
    for title in SECONDARY:
        for bid in title_to_ids[title]:
            e = by_id[bid]
            if TAG not in e["tags"]:
                e["tags"] = e["tags"] + [TAG]

    path.write_text(json.dumps(enrichment, ensure_ascii=False, indent=2), encoding="utf-8")
    print("primary", len(PRIMARY), "secondary", len(SECONDARY))


if __name__ == "__main__":
    main()
