#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
「マイ番組表」の静的データ生成スクリプト。

今日・明日・あさって（JST・朝4時区切り）の 3 日分について、
  地デジ（愛知7局） / BS / ABEMA無料
の番組表を取得し、data/{tab}_{date}.json と data/manifest.json を書き出す。

データ源
  地デジ・BS : https://bangumi.org （番組表HTMLを解析）
  ABEMA      : https://api.abema.io （ゲストトークン + /v1/timetable/dataSet）

標準ライブラリのみで動作する（GitHub Actions で pip install 不要）。
"""

import base64
import gzip
import hashlib
import hmac
import html as html_lib
import json
import os
import re
import sys
import time
import unicodedata
import urllib.error
import urllib.request
import uuid
from datetime import datetime, timedelta, timezone

JST = timezone(timedelta(hours=9))
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")

UA = (
    "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Mobile Safari/537.36"
)

# --- 放送局の色（系統色。重複は自動で色相をずらして局ごとに別色にする） ---
STATION_COLORS = {
    "東海テレビ": "#0E9F6E",
    "NHKEテレ": "#0AA5C6",
    "NHKEテレビ": "#0AA5C6",
    "NHK総合": "#1D4ED8",
    "中京テレビ": "#F39800",
    "CBCテレビ": "#E60012",
    "メ〜テレ": "#E4007F",
    "テレビ愛知": "#7E3AF2",
    "NHKBS": "#0284C7",
    "BS日テレ": "#EA580C",
    "BS朝日": "#DC2626",
    "BS-TBS": "#2563EB",
    "BSテレ東": "#7C3AED",
    "BSフジ": "#DB2777",
    "BS10": "#059669",
    "BS11": "#D97706",
    "BS12": "#0891B2",
    "J:COMBS": "#10B981",
    "WOWOW": "#4F46E5",
    "JSPORTS": "#16A34A",
    "BSアニマックス": "#E11D48",
    "時代劇": "#B45309",
    "ディズニー": "#6366F1",
    "グリーン": "#15803D",
    "BS釣り": "#0369A1",
}

ABEMA_PALETTE = [
    "#2563EB", "#DC2626", "#059669", "#D97706", "#7C3AED",
    "#DB2777", "#0891B2", "#EA580C", "#4F46E5", "#16A34A",
    "#0284C7", "#E11D48", "#0D9488", "#9333EA", "#CA8A04",
]

TD_EXCLUDE_KEYWORDS = ("三重テレビ", "ぎふチャン", "放送大学")
BS_EXCLUDE_KEYWORDS = (
    "放送大学", "よしもと",
    "WOWOW", "プレミアム", "グリーン", "アニマックス",
    "J SPORTS", "釣りビジョン", "時代劇", "ディズニー",
    "日本映画", "スター", "スカパー", "衛星劇場",
)

# ABEMAの除外指定（チャンネルIDとチャンネル名の両方で判定する）
ABEMA_EXCLUDE_IDS = {
    "abema-news",
    "news-plus",
    "chibimaruko",
    "atashinchi",
    "conan",
    "onepiece",
}
ABEMA_EXCLUDE_ID_PREFIXES = ("pokemon",)
ABEMA_EXCLUDE_NAME_KEYWORDS = (
    "ABEMA NEWS",          # ABEMA NEWS / ABEMA NEWS会見
    "ちびまる子ちゃん",
    "あたしンち",
    "ポケモン",             # ポケットモンスター
    "ポケットモンスター",
    "コナン",               # 名探偵コナン
    "ONE PIECE",
    "ワンピース",
)

ABEMA_SECRET = (
    b"v+Gjs=25Aw5erR!J8ZuvRrCx*rGswhB&qdHd_SYerEWdU&a?3DzN9BRbp5KwY4hEmcj5"
    b"#fykMjJ=AuWz5GSMY-d@H7DMEh3M@9n2G552Us$$k9cD=3TxwWe86!x#Zyhe"
)


# --------------------------------------------------------------------------
# HTTP（標準ライブラリ）
# --------------------------------------------------------------------------
def http_get(url: str, headers=None, timeout: int = 20) -> str:
    h = {"User-Agent": UA, "Accept-Encoding": "gzip"}
    if headers:
        h.update(headers)
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        enc = (resp.headers.get("Content-Encoding") or "").lower()
    if enc == "gzip" or raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return raw.decode("utf-8", "replace")


def http_post_json(url: str, payload: dict, headers=None, timeout: int = 20) -> dict:
    h = {
        "User-Agent": UA,
        "Content-Type": "application/json",
        "Accept-Encoding": "gzip",
    }
    if headers:
        h.update(headers)
    req = urllib.request.Request(
        url, data=json.dumps(payload).encode("utf-8"), headers=h, method="POST"
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        raw = resp.read()
        enc = (resp.headers.get("Content-Encoding") or "").lower()
    if enc == "gzip" or raw[:2] == b"\x1f\x8b":
        raw = gzip.decompress(raw)
    return json.loads(raw.decode("utf-8", "replace"))


# --------------------------------------------------------------------------
# 色
# --------------------------------------------------------------------------
def _rgb(hex_color: str):
    hex_color = hex_color.lstrip("#")
    return tuple(int(hex_color[i:i + 2], 16) / 255.0 for i in (0, 2, 4))


def _hue(hex_color: str) -> float:
    r, g, b = _rgb(hex_color)
    mx, mn = max(r, g, b), min(r, g, b)
    if mx == mn:
        return 0.0
    d = mx - mn
    if mx == r:
        h = ((g - b) / d) % 6
    elif mx == g:
        h = (b - r) / d + 2
    else:
        h = (r - g) / d + 4
    return h * 60.0


def _with_hue(hex_color: str, hue_deg: float) -> str:
    r, g, b = _rgb(hex_color)
    mx, mn = max(r, g, b), min(r, g, b)
    light = (mx + mn) / 2.0
    sat = 0.0 if mx == mn else (mx - mn) / (1 - abs(2 * light - 1))
    h = (hue_deg % 360.0) / 360.0
    c = (1 - abs(2 * light - 1)) * sat
    x = c * (1 - abs((h * 6) % 2 - 1))
    m = light - c / 2
    if h < 1 / 6:
        rr, gg, bb = c, x, 0
    elif h < 2 / 6:
        rr, gg, bb = x, c, 0
    elif h < 3 / 6:
        rr, gg, bb = 0, c, x
    elif h < 4 / 6:
        rr, gg, bb = 0, x, c
    elif h < 5 / 6:
        rr, gg, bb = x, 0, c
    else:
        rr, gg, bb = c, 0, x
    return "#%02X%02X%02X" % (
        round((rr + m) * 255),
        round((gg + m) * 255),
        round((bb + m) * 255),
    )


def _hue_dist(a: float, b: float) -> float:
    d = abs(a - b) % 360.0
    return min(d, 360.0 - d)


def family_color(name: str, idx: int, use_abema_palette: bool = False) -> str:
    if use_abema_palette:
        return ABEMA_PALETTE[idx % len(ABEMA_PALETTE)]
    key = re.sub(r"\s+", "", unicodedata.normalize("NFKC", name)).upper()
    for k, color in STATION_COLORS.items():
        if re.sub(r"\s+", "", k).upper() in key:
            return color
    return ABEMA_PALETTE[idx % len(ABEMA_PALETTE)]


def assign_distinct_colors(names, use_abema_palette: bool = False):
    """局ごとに必ず別の色相になるよう割り当てる（系統色はできるだけ保つ）。"""
    used = []
    out = []
    for i, name in enumerate(names):
        base = family_color(name, i, use_abema_palette)
        hue = _hue(base)
        if not any(_hue_dist(hue, u) < 9 for u in used):
            out.append(base)
            used.append(hue)
            continue
        chosen = None
        for k in range(1, 25):
            for sign in (1, -1):
                h2 = (hue + sign * 13 * k) % 360.0
                if not any(_hue_dist(h2, u) < 9 for u in used):
                    chosen = _with_hue(base, h2)
                    used.append(h2)
                    break
            if chosen:
                break
        if chosen is None:
            chosen = _with_hue(base, (hue + 47 * i) % 360.0)
            used.append(_hue(chosen))
        out.append(chosen)
    return out


# --------------------------------------------------------------------------
# テキスト整形
# --------------------------------------------------------------------------
def clean_text(raw: str) -> str:
    txt = re.sub(r"<[^>]+>", "", raw)
    txt = html_lib.unescape(txt)
    txt = unicodedata.normalize("NFKC", txt)
    return re.sub(r"\s+", " ", txt).strip()


CHANNEL_RENAMES = {
    "NHKEテレ..": "NHK Eテレ",
    "NHKEテレビ": "NHK Eテレ",
    "NHK総合1..": "NHK総合",
    "東海テレビ011": "東海テレビ",
    "中京テレビ1": "中京テレビ",
    "テレビ愛知1": "テレビ愛知",
    "テレビ愛知10": "テレビ愛知",
    "BS朝日1": "BS朝日",
    "BSフジ・181": "BSフジ",
    "WOWOWプ..": "WOWOWプライム",
    "BS11イ..": "BS11イレブン",
    "BS12ト..": "BS12トゥエルビ",
}


def clean_channel_name(raw: str) -> str:
    name = re.sub(r"^\d+\s+", "", raw.strip())        # 先頭の列番号を落とす
    for old, new in CHANNEL_RENAMES.items():
        if old in name:
            name = name.replace(old, new)
    name = re.sub(r"\.+$", "", name).strip()          # 末尾の「..」を落とす
    name = re.sub(r"^(NHK)\s+Eテレ$", r"\1 Eテレ", name)
    return name


# --------------------------------------------------------------------------
# 番組表の取得・解析（bangumi.org）
# --------------------------------------------------------------------------
def fetch_bangumi(tab: str, date_str: str):
    if tab == "td":
        url = (
            "https://bangumi.org/epg/areaUpdate"
            f"?si_type=3&broad_cast_date={date_str}&ggm_group_id=73"
        )
    else:
        url = f"https://bangumi.org/epg/bs?broad_cast_date={date_str}"
    return parse_bangumi_epg(http_get(url), date_str, is_bs=(tab == "bs"))


def parse_bangumi_epg(html_text: str, date_str_ref: str, is_bs: bool = False):
    chs_raw = re.findall(
        r'<li[^>]*class="js_channel[^"]*"[^>]*>(.*?)</li>', html_text, re.S
    )
    channels = []
    for i, c in enumerate(chs_raw):
        name = clean_channel_name(clean_text(c))
        if name:
            channels.append((i, name))

    line_blocks = re.findall(
        r'<ul\s+id="program_line_(\d+)"[^>]*>(.*?)</ul>', html_text, re.S
    )
    lines_map = {int(num): body for num, body in line_blocks}

    excludes = BS_EXCLUDE_KEYWORDS if is_bs else TD_EXCLUDE_KEYWORDS
    picked = [
        (col, name) for col, name in channels
        if not any(kw in name for kw in excludes)
    ]
    colors = assign_distinct_colors([n for _, n in picked])

    result = []
    for (col_num, ch_name), color in zip(picked, colors):
        body = lines_map.get(col_num, "")
        if not body:
            continue
        progs = []
        for m in re.finditer(
            r'<li[^>]*\bs="(\d{12})"\s+e="(\d{12})"[^>]*>(.*?)</li>', body, re.S
        ):
            s_str, e_str, inner = m.group(1), m.group(2), m.group(3)
            t_m = re.search(r'<p\s+class="program_title"[^>]*>(.*?)</p>', inner, re.S)
            d_m = re.search(r'<p\s+class="program_detail"[^>]*>(.*?)</p>', inner, re.S)
            g_m = re.search(r'<div\s+class="program_time\s+([^"]+)"', inner)
            u_m = re.search(r'href="(/tv_events/[^"?]+)', inner)
            title = clean_text(t_m.group(1)) if t_m else ""
            if not title:
                continue
            detail = clean_text(d_m.group(1)) if d_m else ""
            genre = (g_m.group(1) or "").strip() if g_m else ""
            item = {"s": s_str[8:], "e": e_str[8:], "t": title[:44]}
            if s_str[:8] != date_str_ref:
                item["sd"] = s_str[:8]
            if detail:
                item["d"] = detail[:(18 if is_bs else 38)]
            if genre and genre != "no_genre":
                item["g"] = genre
            if u_m:
                item["u"] = u_m.group(1).replace("/tv_events/", "")
            progs.append(item)

        progs.sort(key=lambda p: (p.get("sd", date_str_ref), p["s"]))
        if not progs:
            continue
        result.append({
            "id": f"{'bs' if is_bs else 'td'}_{col_num}",
            "name": ch_name,
            "color": color,
            "programs": progs,
        })
    return result


# --------------------------------------------------------------------------
# ABEMA（無料番組表）
# --------------------------------------------------------------------------
def abema_app_key_secret(device_id: str) -> str:
    stamp = int((time.time() // 3600 + 1) * 3600)
    when = time.gmtime(stamp)

    def b64(v: bytes) -> bytes:
        return base64.urlsafe_b64encode(v).rstrip(b"=")

    tmp = hmac.new(ABEMA_SECRET, ABEMA_SECRET, hashlib.sha256).digest()
    for _ in range(when.tm_mon):
        tmp = hmac.new(ABEMA_SECRET, tmp, hashlib.sha256).digest()
    tmp = hmac.new(
        ABEMA_SECRET, b64(tmp) + device_id.encode(), hashlib.sha256
    ).digest()
    for _ in range(when.tm_mday % 5):
        tmp = hmac.new(ABEMA_SECRET, tmp, hashlib.sha256).digest()
    tmp = hmac.new(ABEMA_SECRET, b64(tmp) + str(stamp).encode(), hashlib.sha256).digest()
    for _ in range(when.tm_hour % 5):
        tmp = hmac.new(ABEMA_SECRET, tmp, hashlib.sha256).digest()
    return b64(tmp).decode()


def fetch_abema_dataset() -> dict:
    dev_id = str(uuid.uuid4())
    tok = http_post_json(
        "https://api.abema.io/v1/users",
        {"deviceId": dev_id, "applicationKeySecret": abema_app_key_secret(dev_id)},
    )["token"]
    return http_get_json(
        "https://api.abema.io/v1/timetable/dataSet?debug=false",
        headers={"Authorization": f"bearer {tok}"},
    )


def http_get_json(url: str, headers=None, timeout: int = 25) -> dict:
    return json.loads(http_get(url, headers=headers, timeout=timeout))


def abema_excluded(cid: str, name: str) -> bool:
    cid_l = (cid or "").strip().lower()
    name_n = unicodedata.normalize("NFKC", name or "")
    if cid_l in ABEMA_EXCLUDE_IDS:
        return True
    if any(cid_l.startswith(p) for p in ABEMA_EXCLUDE_ID_PREFIXES):
        return True
    if any(kw in name_n for kw in ABEMA_EXCLUDE_NAME_KEYWORDS):
        return True
    return False


def build_abema(ds: dict, date_str: str):
    day_start = datetime.strptime(date_str, "%Y%m%d").replace(hour=4, minute=0, tzinfo=JST)
    day_end = day_start + timedelta(days=1)
    ts_start = int(day_start.timestamp())
    ts_end = int(day_end.timestamp())

    ch_map = {}
    for ch in sorted(ds.get("channels", []), key=lambda x: x.get("order", 999)):
        cid = ch["id"]
        cname = unicodedata.normalize("NFKC", ch.get("name", cid)).replace("チャンネル", "")
        if cid.lower() == "mahjong" or "麻雀" in cname:
            break
        if abema_excluded(cid, cname) or abema_excluded(cid, ch.get("name", "")):
            continue
        ch_map[cid] = {
            "id": f"abema_{cid}",
            "name": cname,
            "order": ch.get("order", 999),
            "programs": [],
        }

    roster = [c for c in sorted(ch_map.values(), key=lambda x: x["order"])]
    colors = assign_distinct_colors([c["name"] for c in roster], use_abema_palette=True)
    for ch, color in zip(roster, colors):
        ch["color"] = color

    for sl in ds.get("slots", []):
        cid = sl.get("channelId")
        if cid not in ch_map:
            continue
        sa = sl.get("startAt", 0)
        ea = sl.get("endAt", 0)
        if ea <= ts_start or sa >= ts_end:
            continue
        s_dt = datetime.fromtimestamp(sa, JST)
        e_dt = datetime.fromtimestamp(ea, JST)
        title = unicodedata.normalize("NFKC", sl.get("title", "")).strip()
        if not title:
            continue
        desc = unicodedata.normalize(
            "NFKC", sl.get("highlight") or sl.get("content") or ""
        ).strip()
        item = {
            "s": s_dt.strftime("%H%M"),
            "e": e_dt.strftime("%H%M"),
            "sd": s_dt.strftime("%Y%m%d"),
            "t": title[:46],
            "u": sl.get("id", ""),
        }
        if desc and desc != title:
            item["d"] = desc[:48]
        ch_map[cid]["programs"].append(item)

    out = []
    for ch in roster:
        if not ch["programs"]:
            continue
        ch["programs"].sort(key=lambda p: (p["sd"], p["s"]))
        ch.pop("order", None)
        out.append(ch)
    return out


# --------------------------------------------------------------------------
# 日付
# --------------------------------------------------------------------------
def get_dates():
    now = datetime.now(JST)
    base = (now - timedelta(days=1)).date() if now.hour < 4 else now.date()
    prefixes = ["今日", "明日", "あさって"]
    out = []
    for i in range(7):
        d = base + timedelta(days=i)
        wd = "月火水木金土日"[d.weekday()]
        if i < len(prefixes):
            label = f"{prefixes[i]} ({d.month}/{d.day} {wd})"
        else:
            label = f"{d.month}/{d.day} ({wd})"
        out.append({
            "code": d.strftime("%Y%m%d"),
            "label": label,
        })
    return out


# --------------------------------------------------------------------------
# main
# --------------------------------------------------------------------------
def write_json(path: str, obj) -> None:
    tmp = f"{path}.tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, separators=(",", ":"))
    os.replace(tmp, path)


def main() -> int:
    os.makedirs(DATA_DIR, exist_ok=True)
    dates = get_dates()
    generated = datetime.now(JST).isoformat(timespec="seconds")

    abema_ds = None
    try:
        abema_ds = fetch_abema_dataset()
        print(f"ABEMA: dataset slots={len(abema_ds.get('slots', []))}")
    except Exception as e:  # noqa: BLE001
        print(f"ABEMA dataset 取得失敗: {e}", file=sys.stderr)

    counts = {}
    failures = []
    wrote = 0

    for d in dates:
        code = d["code"]
        for tab in ("td", "bs", "abema"):
            name = f"{tab}_{code}"
            try:
                if tab == "abema":
                    if abema_ds is None:
                        raise RuntimeError("ABEMA dataset なし")
                    channels = build_abema(abema_ds, code)
                else:
                    channels = fetch_bangumi(tab, code)
                if not channels:
                    raise RuntimeError("番組が 0 件")
                payload = {
                    "tab": tab,
                    "date": code,
                    "generated": generated,
                    "channels": channels,
                }
                write_json(os.path.join(DATA_DIR, f"{name}.json"), payload)
                counts[name] = len(channels)
                wrote += 1
                print(f"OK   {name}: {len(channels)}局")
            except Exception as e:  # noqa: BLE001
                failures.append(f"{name}: {e}")
                print(f"NG   {name}: {e}", file=sys.stderr)

    manifest = {
        "generated": generated,
        "dates": dates,
        "tabs": ["td", "bs", "abema"],
        "counts": counts,
        "failed": failures,
    }
    write_json(os.path.join(DATA_DIR, "manifest.json"), manifest)

    keep_codes = {d["code"] for d in dates}
    for fname in os.listdir(DATA_DIR):
        if fname == "manifest.json" or not fname.endswith(".json"):
            continue
        m = re.match(r"^(?:td|bs|abema)_(\d{8})\.json$", fname)
        if m and m.group(1) not in keep_codes:
            try:
                os.remove(os.path.join(DATA_DIR, fname))
            except OSError:
                pass

    print(f"manifest.json 更新（{wrote} ファイル / 失敗 {len(failures)} 件）")

    if wrote == 0:
        print("すべての取得に失敗しました", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
