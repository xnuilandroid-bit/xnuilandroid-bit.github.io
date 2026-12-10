#!/usr/bin/env python3
"""Yahoo!ニュース トピックス の RSS から見出しを集めて news.json を作る。

- 9カテゴリ（主要/国内/国際/経済/エンタメ/スポーツ/IT/科学/地域）の RSS を取得
- 見出し・リンク・公開時刻（JST）だけを残す（広告や本文は持たない）
- 内容が前回と同じなら書き換えない（更新時刻も動かさない＝無駄なコミットを防ぐ）
- 一部の RSS が落ちても、前回の news.json があればそのカテゴリは前回分を残す

標準ライブラリだけで動く（GitHub Actions で pip install 不要）。
"""

from __future__ import annotations

import hashlib
import json
import re
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from pathlib import Path

JST = timezone(timedelta(hours=9))
RSS_URL = "https://news.yahoo.co.jp/rss/topics/{feed}.xml"
USER_AGENT = (
    "Mozilla/5.0 (compatible; yahoo-news-headlines/1.0; "
    "+https://xnuilandroid-bit.github.io/yahoo-news/)"
)
RETRIES = 3

# (RSS のフィード名, 画面のタブ名)
CATEGORIES = [
    ("top-picks", "主要"),
    ("domestic", "国内"),
    ("world", "国際"),
    ("business", "経済"),
    ("entertainment", "エンタメ"),
    ("sports", "スポーツ"),
    ("it", "IT"),
    ("science", "科学"),
    ("local", "地域"),
]

OUT_PATH = Path(__file__).resolve().parent / "news.json"
PICKUP_ID = re.compile(r"/pickup/(\d+)")


def fetch(url: str) -> bytes:
    last_error: Exception | None = None
    for attempt in range(1, RETRIES + 1):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=20) as res:
                return res.read()
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            last_error = exc
            if attempt < RETRIES:
                time.sleep(2 * attempt)
    raise RuntimeError(f"fetch failed: {url}: {last_error}")


def clean_link(raw: str) -> str:
    """RSS のリンクから計測用クエリ（?source=rss）を落とす。"""
    link = (raw or "").strip().split("?")[0]
    return link


def item_id(link: str, title: str) -> str:
    m = PICKUP_ID.search(link)
    if m:
        return m.group(1)
    # 拾い上げ記事以外は URL から安定した ID を作る（毎回同じ値になるように）
    return hashlib.sha1((link + "\n" + title).encode("utf-8")).hexdigest()[:12]


def parse_feed(xml_bytes: bytes) -> list[dict]:
    root = ET.fromstring(xml_bytes)
    items: list[dict] = []
    seen: set[str] = set()
    for node in root.iter("item"):
        title = (node.findtext("title") or "").strip()
        link = clean_link(node.findtext("link") or "")
        if not title or not link:
            continue
        # Yahoo!ニュースの記事リンクだけを通す
        if not link.startswith("https://news.yahoo.co.jp/"):
            continue
        raw_date = (node.findtext("pubDate") or "").strip()
        try:
            published = parsedate_to_datetime(raw_date).astimezone(JST)
        except (TypeError, ValueError):
            published = datetime.now(JST)
        iid = item_id(link, title)
        if iid in seen:
            continue
        seen.add(iid)
        items.append(
            {
                "id": iid,
                "title": title,
                "link": link,
                "published": published.strftime("%m/%d %H:%M"),
                "published_iso": published.isoformat(timespec="minutes"),
            }
        )
    # 新しい順に並べる（Yahoo の並びは時刻順ではないため）
    items.sort(key=lambda it: it["published_iso"], reverse=True)
    return items


def main() -> int:
    previous: dict = {}
    if OUT_PATH.exists():
        try:
            previous = json.loads(OUT_PATH.read_text(encoding="utf-8"))
        except (ValueError, OSError):
            previous = {}
    previous_by_id = {
        cat.get("id"): cat.get("items", []) for cat in previous.get("categories", [])
    }

    categories: list[dict] = []
    failures: list[str] = []
    for feed, label in CATEGORIES:
        try:
            items = parse_feed(fetch(RSS_URL.format(feed=feed)))
            if not items:
                raise RuntimeError("no items")
            note = ""
        except Exception as exc:  # noqa: BLE001 - 1カテゴリの失敗で全体を止めない
            failures.append(feed)
            items = previous_by_id.get(feed, [])
            note = f"取得できなかったため前回分を表示（{exc}）" if items else "取得できませんでした"
            print(f"[warn] {feed}: {exc}", file=sys.stderr)
        cat = {"id": feed, "label": label, "items": items}
        if note:
            cat["note"] = note
        categories.append(cat)

    fresh = [len(c["items"]) for c in categories]
    if not any(fresh) and not previous:
        print("[error] 全カテゴリの取得に失敗しました", file=sys.stderr)
        return 1

    payload = {"categories": categories}
    old_payload = {"categories": previous.get("categories", [])}
    if previous and payload == old_payload:
        print("変更なし: news.json はそのまま")
        return 0

    now = datetime.now(JST)
    payload = {
        "updated_at": now.isoformat(timespec="seconds"),
        "updated_at_display": now.strftime("%m/%d %H:%M"),
        "source": "Yahoo!ニュース トピックス RSS",
        "categories": categories,
    }
    tmp = OUT_PATH.with_suffix(".json.tmp")
    tmp.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    tmp.replace(OUT_PATH)
    total = sum(fresh)
    print(f"news.json を更新: {total}件 / 失敗 {len(failures)}カテゴリ")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
