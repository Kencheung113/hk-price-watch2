"""港超市格價王 v2.0 — 全功能單檔版 (Vercel + 手機 PWA + 消委會真實數據)"""
import asyncio
import csv
import io
import json
import os
import re
import sqlite3
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

import httpx
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, Response, StreamingResponse
from pydantic import BaseModel, Field

# =============================================================================
# 1. VERIFIED HK SUPERMARKET STORES, DELIVERY THRESHOLDS & LOCATIONS
# =============================================================================
STORES = {
    "PARKNSHOP": {
        "code": "PARKNSHOP",
        "name": "百佳超級市場 / PNS 網購",
        "shortName": "百佳 / PNS",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#2563eb",
        "freeDeliveryThreshold": 399,
        "primaryLocation": "全港百佳分店及 PNS 網購（滿 $399 免運費）",
        "officialUrl": "https://www.pns.hk/zh-hk/store-finder",
        "deliveryInfo": "PNS 網購買滿 HK$399 免費送貨，或於超過 200 間百佳門市免費自取。",
        "branches": [
            {"name": "銅鑼灣廣場2期店", "address": "香港銅鑼灣駱克道463-483號銅鑼灣廣場2期地庫1層"},
            {"name": "銅鑼灣浣紗花園店", "address": "香港銅鑼灣浣紗街33-45號浣紗花園地下5-7舖"},
        ],
    },
    "WELLCOME": {
        "code": "WELLCOME",
        "name": "惠康超級市場 / 惠康網店",
        "shortName": "惠康",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#dc2626",
        "freeDeliveryThreshold": 500,
        "primaryLocation": "全港惠康分店及惠康網店（滿 $500 免運費）",
        "officialUrl": "https://www.wellcome.com.hk/zh-hant/store_locator",
        "deliveryInfo": "惠康官方網店買滿 HK$500 免運費，最快 24 小時送貨。",
        "branches": [
            {"name": "銅鑼灣謝斐道店", "address": "香港銅鑼灣謝斐道503-505號地下"},
            {"name": "灣仔莊士敦道店", "address": "香港灣仔莊士敦道194-204號地庫"},
        ],
    },
    "JASONS": {
        "code": "JASONS",
        "name": "Market Place",
        "shortName": "Market Place",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#0f766e",
        "freeDeliveryThreshold": 500,
        "primaryLocation": "銅鑼灣京華中心、中環盈置大廈等分店及網店",
        "officialUrl": "https://www.marketplacehk.com/zh-hant/store_locator",
        "deliveryInfo": "設有實體門市及 Market Place 官方網店送貨服務。",
        "branches": [
            {"name": "銅鑼灣京華中心店", "address": "香港銅鑼灣渣甸街5-19號京華中心地庫連地下入口"},
            {"name": "中環盈置大廈店", "address": "香港中環德輔道中77號盈置大廈地庫全層"},
        ],
    },
    "AEON": {
        "code": "AEON",
        "name": "AEON STYLE / 超市",
        "shortName": "AEON",
        "channel": "physical",
        "channelLabel": "實體門市為主",
        "color": "#c026d3",
        "freeDeliveryThreshold": None,
        "primaryLocation": "鰂魚涌康怡廣場(南)、紅磡黃埔新天地等分店",
        "officialUrl": "https://www.aeonstores.com.hk/shop_info",
        "deliveryInfo": "設有實體 Food Marché 超市及 AEONCITY 網購。",
        "branches": [
            {"name": "AEON STYLE 康怡店", "address": "香港鰂魚涌康山道2號康怡廣場(南)"},
            {"name": "AEON STYLE 黃埔店", "address": "九龍紅磡黃埔新天地第5及6期地面及地庫"},
        ],
    },
    "WATSONS": {
        "code": "WATSONS",
        "name": "屈臣氏 Watsons",
        "shortName": "屈臣氏",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#0891b2",
        "freeDeliveryThreshold": 399,
        "primaryLocation": "全港各區屈臣氏門市及網店",
        "officialUrl": "https://www.watsons.com.hk/store-finder",
        "deliveryInfo": "支援網購送貨及門市自取。",
        "branches": [],
    },
    "MANNINGS": {
        "code": "MANNINGS",
        "name": "萬寧 Mannings",
        "shortName": "萬寧",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#ea580c",
        "freeDeliveryThreshold": 399,
        "primaryLocation": "全港各區萬寧門市及官網",
        "officialUrl": "https://www.mannings.com.hk/store-finder",
        "deliveryInfo": "支援萬寧網店送貨及門市自取。",
        "branches": [],
    },
    "DCHFOOD": {
        "code": "DCHFOOD",
        "name": "大昌食品 DCH Food Mart",
        "shortName": "大昌食品",
        "channel": "physical",
        "channelLabel": "實體門市",
        "color": "#ca8a04",
        "freeDeliveryThreshold": None,
        "primaryLocation": "香港各區大昌食品門市",
        "officialUrl": "https://www.dchfoodmart.com/",
        "deliveryInfo": "社區實體食品專門店。",
        "branches": [],
    },
    "SASA": {
        "code": "SASA",
        "name": "莎莎 Sasa",
        "shortName": "莎莎",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#db2777",
        "freeDeliveryThreshold": 300,
        "primaryLocation": "全港各區莎莎門市及網店",
        "officialUrl": "https://www.sasa.com.hk/",
        "deliveryInfo": "支援網店送貨及門市自取。",
        "branches": [],
    },
    "LUNGFUNG": {
        "code": "LUNGFUNG",
        "name": "龍豐集團 Lung Fung",
        "shortName": "龍豐",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#7c3aed",
        "freeDeliveryThreshold": None,
        "primaryLocation": "全港各區龍豐門市及網店",
        "officialUrl": "https://www.lungfung.hk/",
        "deliveryInfo": "支援實體門市及網店送貨。",
        "branches": [],
    },
    "HKTVMALL": {
        "code": "HKTVMALL",
        "name": "HKTVmall（街坊報價）",
        "shortName": "HKTVmall",
        "channel": "online",
        "channelLabel": "網上超市",
        "color": "#16a34a",
        "freeDeliveryThreshold": 500,
        "primaryLocation": "網上超市｜全港送貨・各區 O2O 門市自取",
        "officialUrl": "https://www.hktvmall.com/",
        "deliveryInfo": "可透過「+ 報料」即時加入 HKTVmall 價格作對比。",
        "branches": [],
    },
    "759STORE": {
        "code": "759STORE",
        "name": "759阿信屋（街坊報價）",
        "shortName": "759阿信屋",
        "channel": "physical",
        "channelLabel": "實體門市",
        "color": "#b45309",
        "freeDeliveryThreshold": None,
        "primaryLocation": "全港各區 759阿信屋分店",
        "officialUrl": "https://www.759store.com/",
        "deliveryInfo": "可透過「+ 報料」記錄門市會員折實價。",
        "branches": [],
    },
}

# =============================================================================
# 2. MULTI-BUY OFFER EFFECTIVE UNIT PRICE PARSER
# =============================================================================
def parse_effective_unit_price(single_price: float, offer_text: str) -> tuple[float, bool]:
    """Parse common HK supermarket multi-buy/discount offer strings into effective unit price."""
    if not offer_text or single_price <= 0:
        return round(single_price, 2), False

    best = float(single_price)
    text = offer_text.replace("，", " ").replace(",", " ").replace("＄", "$")

    # Pattern 1: 買2件$42 / 2件$42 / 3支$50 / 2包$35 / 2盒$60
    for m in re.finditer(r"(?:買)?\s*(\d+)\s*(?:件|支|包|盒|罐|樽|袋|條|排)\s*\$?\s*(\d+(?:\.\d+)?)", text):
        qty, total = int(m.group(1)), float(m.group(2))
        if qty >= 2 and total > 0:
            unit = total / qty
            if 0.2 * single_price <= unit < best:
                best = unit

    # Pattern 2: $42/2件 or $42 for 2 / 2 for $42
    for m in re.finditer(r"\$\s*(\d+(?:\.\d+)?)\s*(?:/|for)\s*(\d+)", text, re.IGNORECASE):
        total, qty = float(m.group(1)), int(m.group(2))
        if qty >= 2 and total > 0:
            unit = total / qty
            if 0.2 * single_price <= unit < best:
                best = unit

    for m in re.finditer(r"(\d+)\s*for\s*\$\s*(\d+(?:\.\d+)?)", text, re.IGNORECASE):
        qty, total = int(m.group(1)), float(m.group(2))
        if qty >= 2 and total > 0:
            unit = total / qty
            if 0.2 * single_price <= unit < best:
                best = unit

    # Pattern 3: 買1送1 / 買一送一 / 買2送1 / 買二送一
    if "買1送1" in text or "買一送一" in text or "buy 1 get 1 free" in text.lower():
        best = min(best, single_price / 2.0)
    if "買2送1" in text or "買二送一" in text:
        best = min(best, single_price * 2.0 / 3.0)

    # Pattern 4: 8折 / 85折 / 9折 / 95折
    for m in re.finditer(r"(\d{1,2})\s*折", text):
        d = m.group(1)
        mult = float(d) / 10.0 if len(d) == 1 else float(d) / 100.0
        if 0.3 <= mult < 1.0:
            best = min(best, single_price * mult)

    best = round(best, 2)
    return best, best < round(single_price, 2)


# =============================================================================
# 3. SQLITE STORAGE (VERCEL /tmp SAFE)
# =============================================================================
DB_PATH = Path("/tmp/price_watch_v2.db") if os.environ.get("VERCEL") else (Path(__file__).resolve().parent / "price_watch_v2.db")


def get_conn(db_path: Path = DB_PATH) -> sqlite3.Connection:
    conn = sqlite3.connect(str(db_path))
    conn.row_factory = sqlite3.Row
    return conn


def init_db(db_path: Path = DB_PATH) -> None:
    with get_conn(db_path) as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS products (
                code TEXT PRIMARY KEY,
                brand TEXT NOT NULL,
                name TEXT NOT NULL,
                cat1 TEXT NOT NULL,
                cat2 TEXT DEFAULT '',
                cat3 TEXT DEFAULT '',
                prices_json TEXT NOT NULL,
                offers_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS price_changes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                product_code TEXT NOT NULL,
                product_name TEXT NOT NULL,
                supermarket_code TEXT NOT NULL,
                old_price REAL NOT NULL,
                new_price REAL NOT NULL,
                diff REAL NOT NULL,
                source TEXT NOT NULL DEFAULT 'official',
                changed_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS sync_meta (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            );
            """
        )


def upsert_products_and_detect_changes(
    items: list[dict[str, Any]],
    source: str = "official",
    db_path: Path = DB_PATH,
) -> dict[str, Any]:
    now_iso = datetime.now(timezone.utc).isoformat()
    detected_changes: list[dict[str, Any]] = []
    with get_conn(db_path) as conn:
        existing_rows = conn.execute("SELECT code, prices_json, offers_json FROM products").fetchall()
        existing_prices = {r["code"]: json.loads(r["prices_json"]) for r in existing_rows}
        existing_offers = {r["code"]: json.loads(r["offers_json"]) for r in existing_rows}

        for item in items:
            code = item["code"]
            new_prices: dict[str, float] = item["prices"]
            old_prices = existing_prices.get(code, {})
            for scode, new_p in new_prices.items():
                if scode in old_prices:
                    old_p = float(old_prices[scode])
                    diff = round(float(new_p) - old_p, 2)
                    if abs(diff) >= 0.01:
                        change = {
                            "product_code": code,
                            "product_name": f"{item['brand']} {item['name']}".strip(),
                            "supermarket_code": scode,
                            "old_price": old_p,
                            "new_price": float(new_p),
                            "diff": diff,
                            "source": source,
                            "changed_at": now_iso,
                        }
                        detected_changes.append(change)
                        conn.execute(
                            """
                            INSERT INTO price_changes
                            (product_code, product_name, supermarket_code, old_price, new_price, diff, source, changed_at)
                            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                            """,
                            (
                                change["product_code"], change["product_name"], change["supermarket_code"],
                                change["old_price"], change["new_price"], change["diff"],
                                change["source"], change["changed_at"],
                            ),
                        )

            merged_prices = dict(old_prices) if source == "user_report" else {}
            merged_prices.update(new_prices)
            merged_offers = dict(existing_offers.get(code, {})) if source == "user_report" else {}
            merged_offers.update(item.get("offers", {}))

            conn.execute(
                """
                INSERT INTO products (code, brand, name, cat1, cat2, cat3, prices_json, offers_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    brand=excluded.brand, name=excluded.name,
                    cat1=excluded.cat1, cat2=excluded.cat2, cat3=excluded.cat3,
                    prices_json=excluded.prices_json, offers_json=excluded.offers_json,
                    updated_at=excluded.updated_at
                """,
                (
                    code, item["brand"], item["name"], item["cat1"],
                    item.get("cat2", ""), item.get("cat3", ""),
                    json.dumps(merged_prices, ensure_ascii=False),
                    json.dumps(merged_offers, ensure_ascii=False),
                    now_iso,
                ),
            )
        conn.execute("INSERT OR REPLACE INTO sync_meta (key, value) VALUES ('last_sync', ?)", (now_iso,))
        conn.execute("INSERT OR REPLACE INTO sync_meta (key, value) VALUES ('product_count', ?)", (str(len(items)),))
    return {"synced": len(items), "changes": detected_changes, "synced_at": now_iso}


# =============================================================================
# 4. OFFICIAL HK CONSUMER COUNCIL OPEN DATA FETCHER
# =============================================================================
OFFICIAL_JSON_URL = "https://online-price-watch.consumer.org.hk/opw/opendata/pricewatch.json"
OFFICIAL_CSV_ZH_URL = "https://online-price-watch.consumer.org.hk/opw/opendata/pricewatch_zh-Hant.csv"


def _pick_lang(val: Any) -> str:
    if isinstance(val, dict):
        return str(val.get("zh-Hant") or val.get("en") or val.get("zh-Hans") or "").strip()
    return str(val or "").strip()


def parse_pricewatch_json(raw_data: list[dict[str, Any]]) -> list[dict[str, Any]]:
    parsed: list[dict[str, Any]] = []
    for row in raw_data:
        code = str(row.get("code") or "").strip()
        if not code:
            continue
        prices: dict[str, float] = {}
        for p in row.get("prices") or []:
            scode = str(p.get("supermarketCode") or "").strip().upper()
            try:
                val = float(p.get("price"))
                if scode and val > 0:
                    prices[scode] = round(val, 2)
            except (TypeError, ValueError):
                continue
        if not prices:
            continue
        offers: dict[str, str] = {}
        for o in row.get("offers") or []:
            scode = str(o.get("supermarketCode") or "").strip().upper()
            text = _pick_lang(o)
            if scode and text:
                offers[scode] = text
        parsed.append({
            "code": code,
            "brand": _pick_lang(row.get("brand")),
            "name": _pick_lang(row.get("name")),
            "cat1": _pick_lang(row.get("cat1Name")) or "其他",
            "cat2": _pick_lang(row.get("cat2Name")),
            "cat3": _pick_lang(row.get("cat3Name")),
            "prices": prices,
            "offers": offers,
        })
    return parsed


def parse_pricewatch_csv(csv_text: str) -> list[dict[str, Any]]:
    reader = csv.DictReader(io.StringIO(csv_text.lstrip("\ufeff")))
    grouped: dict[str, dict[str, Any]] = {}
    for row in reader:
        code = (row.get("貨品編號") or row.get("Product Code") or "").strip()
        if not code:
            continue
        scode = (row.get("超市代號") or row.get("Supermarket Code") or "").strip().upper()
        try:
            price = float(row.get("價格") or row.get("Price") or "")
        except ValueError:
            continue
        if not scode or price <= 0:
            continue
        if code not in grouped:
            grouped[code] = {
                "code": code,
                "brand": (row.get("品牌") or row.get("Brand") or "").strip(),
                "name": (row.get("貨品名稱") or row.get("Product Name") or "").strip(),
                "cat1": (row.get("貨品分類1") or row.get("Category 1") or "其他").strip(),
                "cat2": (row.get("貨品分類2") or row.get("Category 2") or "").strip(),
                "cat3": (row.get("貨品分類3") or row.get("Category 3") or "").strip(),
                "prices": {},
                "offers": {},
            }
        grouped[code]["prices"][scode] = round(price, 2)
        offer = (row.get("優惠") or row.get("Offers") or "").strip()
        if offer:
            grouped[code]["offers"][scode] = offer
    return list(grouped.values())


async def fetch_official_pricewatch(timeout: float = 30.0) -> list[dict[str, Any]]:
    headers = {"User-Agent": "HK-Supermarket-Price-Watch/2.0 (+https://data.gov.hk)"}
    async with httpx.AsyncClient(timeout=timeout, headers=headers, follow_redirects=True) as client:
        try:
            resp = await client.get(OFFICIAL_JSON_URL)
            resp.raise_for_status()
            data = resp.json()
            if isinstance(data, list) and data:
                return parse_pricewatch_json(data)
        except Exception:
            pass
        resp_csv = await client.get(OFFICIAL_CSV_ZH_URL)
        resp_csv.raise_for_status()
        return parse_pricewatch_csv(resp_csv.text)



# =============================================================================
# 4B. SUPABASE PERMANENT HISTORY & USER REPORTS (REST API, ZERO EXTRA PACKAGES)
# =============================================================================
SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "").strip()


def supabase_enabled() -> bool:
    return bool(SUPABASE_URL and SUPABASE_KEY)


def _sb_headers(prefer: str = "") -> dict[str, str]:
    h = {
        "apikey": SUPABASE_KEY,
        "Content-Type": "application/json",
    }
    if not SUPABASE_KEY.startswith(("sb_secret_", "sb_publishable_")):
        h["Authorization"] = f"Bearer {SUPABASE_KEY}"
    if prefer:
        h["Prefer"] = prefer
    return h


async def save_snapshot_to_supabase(items: list[dict[str, Any]]) -> dict[str, Any]:
    if not supabase_enabled() or not items:
        return {"saved": 0, "error": None}
    today_str = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    rows = []
    for item in items:
        code = item["code"]
        offers = item.get("offers") or {}
        for scode, sp in (item.get("prices") or {}).items():
            offer_text = offers.get(scode, "")
            eff, _ = parse_effective_unit_price(float(sp), offer_text)
            rows.append({
                "snapshot_date": today_str,
                "product_code": code,
                "supermarket_code": scode,
                "single_price": round(float(sp), 2),
                "effective_price": eff,
                "offer": offer_text[:200],
            })
    url = f"{SUPABASE_URL}/rest/v1/price_history?on_conflict=snapshot_date,product_code,supermarket_code"
    headers = _sb_headers("resolution=merge-duplicates,return=minimal")
    sem = asyncio.Semaphore(5)
    saved = 0
    last_err = None

    async with httpx.AsyncClient(timeout=20.0) as client:
        async def send_batch(batch):
            nonlocal saved, last_err
            async with sem:
                resp = await client.post(url, headers=headers, json=batch)
                if resp.status_code < 300:
                    saved += len(batch)
                else:
                    last_err = f"HTTP {resp.status_code}: {resp.text[:160]}"

        batches = [rows[i : i + 1000] for i in range(0, len(rows), 1000)]
        await asyncio.gather(*(send_batch(b) for b in batches))
    return {"saved": saved, "error": last_err}


async def save_user_report_to_supabase(item: dict[str, Any], scode: str, price: float, offer: str) -> None:
    if not supabase_enabled():
        return
    url = f"{SUPABASE_URL}/rest/v1/user_reports"
    payload = {
        "code": item["code"],
        "brand": item["brand"],
        "name": item["name"],
        "cat1": item["cat1"],
        "supermarket_code": scode,
        "price": round(float(price), 2),
        "offer": offer[:200],
    }
    async with httpx.AsyncClient(timeout=10.0) as client:
        await client.post(url, headers=_sb_headers("return=minimal"), json=payload)


async def load_user_reports_from_supabase() -> list[dict[str, Any]]:
    if not supabase_enabled():
        return []
    url = f"{SUPABASE_URL}/rest/v1/user_reports?select=*&order=reported_at.desc&limit=500"
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.get(url, headers=_sb_headers())
        if resp.status_code >= 300:
            return []
        rows = resp.json()
    grouped: dict[str, dict[str, Any]] = {}
    for r in rows:
        code = r["code"]
        scode = r["supermarket_code"]
        if code not in grouped:
            grouped[code] = {
                "code": code,
                "brand": r.get("brand") or "",
                "name": r.get("name") or "",
                "cat1": r.get("cat1") or "街坊報價",
                "prices": {},
                "offers": {},
            }
        if scode not in grouped[code]["prices"]:
            grouped[code]["prices"][scode] = float(r["price"])
            if r.get("offer"):
                grouped[code]["offers"][scode] = r["offer"]
    return list(grouped.values())

# =============================================================================
# 5. EMBEDDED MOBILE PWA ASSETS
# =============================================================================
INDEX_HTML = '<!DOCTYPE html>\n<html lang="zh-HK">\n<head>\n  <meta charset="UTF-8" />\n  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />\n  <meta name="theme-color" content="#059669" />\n  <meta name="apple-mobile-web-app-capable" content="yes" />\n  <meta name="apple-mobile-web-app-status-bar-style" content="default" />\n  <meta name="apple-mobile-web-app-title" content="超市格價王" />\n  <link rel="manifest" href="/manifest.json" />\n  <link rel="apple-touch-icon" href="/static/icon.svg" />\n  <title>港超市格價王 · 全網跨平台格價版</title>\n  <script src="https://cdn.tailwindcss.com/3.4.17"></script>\n  <script src="https://unpkg.com/html5-qrcode@2.3.8/html5-qrcode.min.js"></script>\n  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>\n  <style>\n    body {\n      font-family: -apple-system, BlinkMacSystemFont, "PingFang HK", "Noto Sans TC", sans-serif;\n      background-color: #f8fafc;\n      padding-bottom: calc(76px + env(safe-area-inset-bottom));\n    }\n    .bottom-nav { padding-bottom: env(safe-area-inset-bottom); }\n    .no-scrollbar::-webkit-scrollbar { display: none; }\n    .no-scrollbar { -ms-overflow-style: none; scrollbar-width: none; }\n  </style>\n</head>\n<body class="text-slate-900">\n  <!-- Top App Bar -->\n  <header class="sticky top-0 z-30 bg-emerald-600 text-white shadow-sm">\n    <div class="max-w-3xl mx-auto px-3.5 py-2.5 flex items-center justify-between gap-2">\n      <div class="min-w-0">\n        <h1 class="text-base font-bold leading-tight truncate">港超市格價王</h1>\n        <p id="syncStatusText" class="text-[11px] text-emerald-100 truncate">正在同步香港消委會開放數據...</p>\n      </div>\n      <div class="flex items-center gap-1.5 shrink-0">\n        <button id="gpsBtn" class="px-2 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-[11px] font-semibold active:scale-95 transition" title="啟用 GPS 搵最近分店">\n          📍 定位\n        </button>\n        <button id="refreshBtn" class="px-2 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-[11px] font-semibold active:scale-95 transition">\n          同步\n        </button>\n        <button id="openReportBtn" class="px-2.5 py-1.5 rounded-lg bg-white text-emerald-700 text-[11px] font-bold active:scale-95 transition">\n          + 報料\n        </button>\n      </div>\n    </div>\n  </header>\n\n  <main class="max-w-3xl mx-auto px-3 sm:px-4 py-3.5 space-y-3.5">\n    <!-- TAB 1: COMPARE -->\n    <section id="view-compare" class="space-y-3">\n      <!-- Search + Barcode Scan + Sort -->\n      <div class="flex gap-1.5">\n        <div class="relative flex-1">\n          <input id="searchInput" type="search" placeholder="搜尋全庫幾千款商品、品牌或條碼..."\n            class="w-full bg-white border border-slate-200 rounded-xl pl-3.5 pr-10 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500" />\n          <button id="openScannerBtn" title="手機鏡頭掃描條碼"\n            class="absolute right-1.5 top-1/2 -translate-y-1/2 px-2 py-1 rounded-lg bg-slate-100 hover:bg-emerald-50 text-slate-700 text-xs font-bold">\n            📷\n          </button>\n        </div>\n        <select id="sortSelect" class="bg-white border border-slate-200 rounded-xl px-2 py-2 text-xs font-semibold text-slate-700">\n          <option value="savings">慳最多</option>\n          <option value="cheapest">最平價</option>\n          <option value="name">名稱</option>\n        </select>\n      </div>\n\n      <!-- Smart Pricing Mode & Favorites Toggle -->\n      <div class="flex flex-wrap items-center justify-between gap-2 bg-white rounded-2xl border border-slate-200 px-3 py-2">\n        <label class="inline-flex items-center gap-1.5 text-xs font-semibold text-slate-800 cursor-pointer">\n          <input id="promoModeToggle" type="checkbox" checked class="rounded text-emerald-600 focus:ring-emerald-500" />\n          <span>計埋多件優惠折實均價</span>\n        </label>\n        <div class="flex items-center gap-2">\n          <label class="inline-flex items-center gap-1 text-xs font-semibold text-amber-700 cursor-pointer">\n            <input id="favOnlyToggle" type="checkbox" class="rounded text-amber-600 focus:ring-amber-500" />\n            <span>⭐ 只睇收藏</span>\n          </label>\n          <button id="openAlertSettingsBtn" class="text-[11px] font-semibold text-indigo-600 underline">提醒設定</button>\n        </div>\n      </div>\n\n      <!-- Store Filter Bar (Single or Multi Select) -->\n      <div class="bg-white rounded-2xl border border-slate-200 p-3 space-y-2">\n        <div class="flex items-center justify-between gap-2">\n          <span class="text-xs font-bold text-slate-700">篩選超市（可單選或多選）</span>\n          <div class="flex items-center gap-2">\n            <label class="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-600">\n              <input id="singleModeToggle" type="checkbox" class="rounded text-emerald-600" />\n              單選模式\n            </label>\n            <button id="selectAllBtn" class="text-[11px] font-semibold text-emerald-700">全選</button>\n          </div>\n        </div>\n        <div id="storeChips" class="flex flex-wrap gap-1.5"></div>\n      </div>\n\n      <!-- Level 1 Category Pills -->\n      <div id="categoryBar" class="flex gap-1.5 overflow-x-auto no-scrollbar pb-0.5"></div>\n      <!-- Level 2 Sub-Category Pills (shown when Cat1 selected) -->\n      <div id="subCategoryBar" class="hidden flex gap-1.5 overflow-x-auto no-scrollbar pb-0.5"></div>\n\n      <!-- Result Count & GPS Banner -->\n      <div class="flex items-center justify-between text-xs text-slate-500 px-1">\n        <span id="resultCountText">載入中...</span>\n        <span id="gpsStatusLabel" class="text-[11px] text-emerald-700 font-medium"></span>\n      </div>\n\n      <!-- Global Multi-Platform Quick Search Box (for ANY keyword, even outside Consumer Council) -->\n      <div id="multiPlatformBox" class="hidden bg-indigo-50/80 border border-indigo-200 rounded-2xl p-3.5 space-y-2.5">\n        <div class="flex items-center justify-between gap-2">\n          <p id="multiPlatformTitle" class="text-xs font-bold text-indigo-950 truncate"></p>\n          <button id="quickAddFromSearchBtn" class="shrink-0 px-2.5 py-1 rounded-lg bg-indigo-600 text-white text-[11px] font-bold hover:bg-indigo-700">+ 存入自訂追蹤</button>\n        </div>\n        <div id="multiPlatformLinks" class="flex flex-wrap gap-1.5"></div>\n      </div>\n\n      <!-- Product Cards -->\n      <div id="productList" class="space-y-3"></div>\n\n      <!-- Load More Button -->\n      <div id="loadMoreWrap" class="hidden text-center pt-1 pb-2">\n        <button id="loadMoreBtn" class="w-full sm:w-auto px-6 py-2.5 rounded-xl bg-white border border-slate-300 text-xs font-bold text-slate-700 hover:bg-slate-50 shadow-xs">\n          載入更多商品\n        </button>\n      </div>\n    </section>\n\n    <!-- TAB 2: WATCHLIST & PRICE ALERTS -->\n    <section id="view-watchlist" class="hidden space-y-3">\n      <div class="bg-white rounded-2xl border border-slate-200 p-4 flex items-center justify-between gap-2">\n        <div>\n          <h2 class="text-sm font-bold text-slate-900">⭐ 常買收藏清單 & 目標價追蹤</h2>\n          <p class="text-xs text-slate-500 mt-0.5">收藏貨品保存喺你部手機；設定心水目標價，一跌穿即刻提示！</p>\n        </div>\n        <button id="checkAlertsBtn" class="shrink-0 px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-bold">檢查目標價</button>\n      </div>\n      <div id="watchlistItems" class="space-y-2.5"></div>\n\n      <div class="bg-white rounded-2xl border border-slate-200 p-4 space-y-2">\n        <h3 class="text-xs font-bold text-slate-700">🔔 最近實時變價紀錄</h3>\n        <div id="changesList" class="space-y-2"></div>\n      </div>\n    </section>\n\n    <!-- TAB 3: STORES / LOCATIONS -->\n    <section id="view-stores" class="hidden space-y-3">\n      <div class="bg-white rounded-2xl border border-slate-200 p-4 flex items-center justify-between gap-2">\n        <div>\n          <h2 class="text-sm font-bold text-slate-900">📍 超市分店位置及網店免運資料</h2>\n          <p class="text-xs text-slate-500 mt-0.5">啟用 GPS 後，按「搵附近最近分店」會直接用 Google Maps 幫你導航去最近門市。</p>\n        </div>\n        <button id="gpsBtnTab" class="shrink-0 px-3 py-1.5 rounded-xl bg-emerald-600 text-white text-xs font-bold">更新定位</button>\n      </div>\n      <div id="storesList" class="space-y-3"></div>\n    </section>\n\n    <!-- TAB 4: SMART BASKET (WITH FREE DELIVERY TRACKER) -->\n    <section id="view-basket" class="hidden space-y-3">\n      <div id="basketSummary" class="bg-emerald-600 text-white rounded-2xl p-4 shadow-sm"></div>\n      <div id="deliveryTracker" class="space-y-2"></div>\n      <div id="basketItems" class="space-y-2.5"></div>\n    </section>\n  </main>\n\n  <!-- Mobile Bottom Navigation -->\n  <nav class="bottom-nav fixed bottom-0 inset-x-0 z-30 bg-white border-t border-slate-200">\n    <div class="max-w-3xl mx-auto grid grid-cols-4 text-center">\n      <button data-nav="compare" class="nav-btn py-2.5 text-xs font-bold text-emerald-600">🛒 格價</button>\n      <button data-nav="watchlist" class="nav-btn py-2.5 text-xs font-medium text-slate-500">⭐ 追蹤 (<span id="navFavCount">0</span>)</button>\n      <button data-nav="stores" class="nav-btn py-2.5 text-xs font-medium text-slate-500">📍 位置</button>\n      <button data-nav="basket" class="nav-btn py-2.5 text-xs font-medium text-slate-500">🛍️ 籃 (<span id="navBasketCount">0</span>)</button>\n    </div>\n  </nav>\n\n  <!-- Barcode Scanner Modal -->\n  <div id="scannerModal" class="fixed inset-0 z-50 hidden bg-slate-900/75 flex items-center justify-center p-4">\n    <div class="bg-white rounded-2xl w-full max-w-md p-4 space-y-3">\n      <div class="flex items-center justify-between">\n        <h3 class="text-sm font-bold">📷 掃描商品條碼格價</h3>\n        <button id="closeScannerBtn" class="text-slate-500 hover:text-slate-800 text-lg font-bold">&times;</button>\n      </div>\n      <div id="qr-reader" class="w-full rounded-xl overflow-hidden bg-slate-100 min-h-[240px]"></div>\n      <p id="scannerStatus" class="text-xs text-slate-500 text-center">請將鏡頭對準商品包裝條碼（EAN-13 / UPC）</p>\n    </div>\n  </div>\n\n  <!-- Report Live Store Price Modal -->\n  <div id="reportModal" class="fixed inset-0 z-50 hidden bg-slate-900/50 flex items-end sm:items-center justify-center p-0 sm:p-4">\n    <div class="bg-white rounded-t-2xl sm:rounded-2xl w-full max-w-md p-5 space-y-4">\n      <div class="flex items-center justify-between">\n        <h3 class="text-base font-bold">街坊即場報價（實體店 / HKTVmall / 759）</h3>\n        <button id="closeReportBtn" class="text-slate-400 hover:text-slate-700 text-lg font-bold">&times;</button>\n      </div>\n      <form id="reportForm" class="space-y-3">\n        <input id="repBrand" type="text" placeholder="品牌（例如：金象牌）" class="w-full px-3 py-2 border border-slate-200 rounded-xl text-sm" />\n        <input id="repName" type="text" required placeholder="商品名稱 *" class="w-full px-3 py-2 border border-slate-200 rounded-xl text-sm" />\n        <div class="grid grid-cols-2 gap-2">\n          <select id="repStore" class="px-3 py-2 border border-slate-200 rounded-xl text-sm"></select>\n          <input id="repPrice" type="number" step="0.1" min="0.1" required placeholder="單件價 HK$ *" class="px-3 py-2 border border-slate-200 rounded-xl text-sm" />\n        </div>\n        <input id="repOffer" type="text" placeholder="優惠備註（例如：買2件$42、買1送1、85折）" class="w-full px-3 py-2 border border-slate-200 rounded-xl text-sm" />\n        <button type="submit" class="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-bold hover:bg-emerald-700">即時提交並更新格價</button>\n      </form>\n    </div>\n  </div>\n\n  <!-- Telegram Alert Settings Modal -->\n  <div id="alertSettingsModal" class="fixed inset-0 z-50 hidden bg-slate-900/50 flex items-end sm:items-center justify-center p-0 sm:p-4">\n    <div class="bg-white rounded-t-2xl sm:rounded-2xl w-full max-w-md p-5 space-y-3.5">\n      <div class="flex items-center justify-between">\n        <h3 class="text-base font-bold">🔔 目標價 Telegram 通知設定（選填）</h3>\n        <button id="closeAlertSettingsBtn" class="text-slate-400 hover:text-slate-700 text-lg font-bold">&times;</button>\n      </div>\n      <p class="text-xs text-slate-500">設定你嘅 Telegram Bot Token 同 Chat ID（僅儲存於你手機），當收藏商品跌穿目標價時可一鍵推送通知去你 Telegram。</p>\n      <input id="tgTokenInput" type="text" placeholder="Telegram Bot Token" class="w-full px-3 py-2 border border-slate-200 rounded-xl text-xs font-mono" />\n      <input id="tgChatInput" type="text" placeholder="Telegram Chat ID" class="w-full px-3 py-2 border border-slate-200 rounded-xl text-xs font-mono" />\n      <div class="flex gap-2">\n        <button id="saveTgBtn" class="flex-1 py-2 rounded-xl bg-emerald-600 text-white text-xs font-bold">儲存設定</button>\n        <button id="testTgBtn" class="px-4 py-2 rounded-xl bg-slate-100 text-slate-700 text-xs font-bold">發送測試</button>\n      </div>\n    </div>\n  </div>\n\n  <!-- Historical Price Trend Modal -->\n  <div id="historyModal" class="fixed inset-0 z-50 hidden bg-slate-900/60 flex items-end sm:items-center justify-center p-0 sm:p-4">\n    <div class="bg-white rounded-t-2xl sm:rounded-2xl w-full max-w-lg p-5 space-y-3.5 max-h-[88vh] overflow-y-auto">\n      <div class="flex items-start justify-between gap-2">\n        <div class="min-w-0">\n          <h3 id="histTitle" class="text-sm font-bold text-slate-900 truncate">歷史價格走勢</h3>\n          <p id="histSub" class="text-[11px] text-slate-500 mt-0.5">載入中...</p>\n        </div>\n        <button id="closeHistoryBtn" class="text-slate-400 hover:text-slate-700 text-lg font-bold">&times;</button>\n      </div>\n      <div class="relative h-60 w-full bg-slate-50 rounded-xl p-2.5 border border-slate-100">\n        <canvas id="historyChartCanvas"></canvas>\n      </div>\n      <div id="histSummary" class="text-xs text-slate-600 bg-slate-50 rounded-xl p-3"></div>\n    </div>\n  </div>\n\n  <div id="toast" class="fixed bottom-20 left-1/2 -translate-x-1/2 z-50 hidden bg-slate-900 text-white text-xs font-semibold px-4 py-2 rounded-full shadow-lg"></div>\n\n  <script>\n    const appState = {\n      stores: [],\n      storeMap: {},\n      selectedStores: new Set(),\n      singleMode: false,\n      promoMode: true,\n      favOnly: false,\n      categories: [],\n      subCatMap: {},\n      activeCat1: \'\',\n      activeCat2: \'\',\n      search: \'\',\n      sort: \'savings\',\n      products: [],\n      totalProducts: 0,\n      offset: 0,\n      limit: 50,\n      hasMore: false,\n      changes: [],\n      favorites: {}, // { code: { item, targetPrice: number|null } }\n      basket: {},    // { code: { item, qty: number } }\n      userLoc: null, // { lat, lng }\n      tgConfig: { token: \'\', chatId: \'\' },\n      activeTab: \'compare\',\n      scanner: null\n    };\n\n    function saveLocal() {\n      try {\n        localStorage.setItem(\'hk_pw_favs_v2\', JSON.stringify(appState.favorites));\n        localStorage.setItem(\'hk_pw_basket_v2\', JSON.stringify(appState.basket));\n        localStorage.setItem(\'hk_pw_tg_v2\', JSON.stringify(appState.tgConfig));\n      } catch (e) {}\n    }\n\n    function loadLocal() {\n      try {\n        appState.favorites = JSON.parse(localStorage.getItem(\'hk_pw_favs_v2\') || \'{}\');\n        appState.basket = JSON.parse(localStorage.getItem(\'hk_pw_basket_v2\') || \'{}\');\n        appState.tgConfig = JSON.parse(localStorage.getItem(\'hk_pw_tg_v2\') || \'{"token":"","chatId":""}\');\n      } catch (e) {}\n    }\n\n    function showToast(msg) {\n      const el = document.getElementById(\'toast\');\n      el.textContent = msg;\n      el.classList.remove(\'hidden\');\n      clearTimeout(el._t);\n      el._t = setTimeout(() => el.classList.add(\'hidden\'), 2600);\n    }\n\n    async function fetchJSON(url, opts) {\n      const r = await fetch(url, opts);\n      if (!r.ok) throw new Error(`HTTP ${r.status}`);\n      return r.json();\n    }\n\n    const EXTERNAL_PLATFORMS = [\n      { name: \'HKTVmall\', color: \'bg-emerald-50 text-emerald-800 border-emerald-200\', url: q => `https://www.hktvmall.com/hktv/zh/search_a?keyword=${encodeURIComponent(q)}` },\n      { name: \'PNS 網購\', color: \'bg-blue-50 text-blue-800 border-blue-200\', url: q => `https://www.pns.hk/zh-hk/search?text=${encodeURIComponent(q)}` },\n      { name: \'惠康網店\', color: \'bg-red-50 text-red-800 border-red-200\', url: q => `https://www.wellcome.com.hk/zh-hant/search?keyword=${encodeURIComponent(q)}` },\n      { name: \'Price.com.hk\', color: \'bg-amber-50 text-amber-800 border-amber-200\', url: q => `https://www.price.com.hk/search.php?g=A&q=${encodeURIComponent(q)}` },\n      { name: \'iHerb\', color: \'bg-lime-50 text-lime-800 border-lime-200\', url: q => `https://hk.iherb.com/search?kw=${encodeURIComponent(q)}` },\n      { name: \'Amazon\', color: \'bg-slate-100 text-slate-800 border-slate-300\', url: q => `https://www.amazon.com/s?k=${encodeURIComponent(q)}` }\n    ];\n\n    function buildExternalLinksHtml(query, compact = false) {\n      const list = compact ? EXTERNAL_PLATFORMS.slice(0, 5) : EXTERNAL_PLATFORMS;\n      return list.map(pf => `\n        <a href="${pf.url(query)}" target="_blank" rel="noopener"\n          class="inline-flex items-center px-2 ${compact ? \'py-0.5 text-[10px]\' : \'py-1 text-xs\'} rounded-lg border font-semibold ${pf.color} hover:opacity-80 transition">\n          ${pf.name} ↗\n        </a>\n      `).join(\'\');\n    }\n\n    function renderMultiPlatformBox() {\n      const box = document.getElementById(\'multiPlatformBox\');\n      const q = appState.search.trim();\n      if (!q) {\n        box.classList.add(\'hidden\');\n        return;\n      }\n      box.classList.remove(\'hidden\');\n      document.getElementById(\'multiPlatformTitle\').textContent = `🔍 全網跨平台即時搜價：「${q}」`;\n      document.getElementById(\'multiPlatformLinks\').innerHTML = buildExternalLinksHtml(q, false);\n    }\n\n    function getMapSearchUrl(storeName, address) {\n      if (appState.userLoc) {\n        return `https://www.google.com/maps/search/${encodeURIComponent(storeName)}/@${appState.userLoc.lat},${appState.userLoc.lng},15z`;\n      }\n      return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(storeName + \' \' + (address || \'香港\'))}`;\n    }\n\n    function requestGPS() {\n      if (!navigator.geolocation) {\n        showToast(\'你嘅瀏覽器唔支援 GPS 定位\');\n        return;\n      }\n      showToast(\'正在取得你嘅位置...\');\n      navigator.geolocation.getCurrentPosition(\n        pos => {\n          appState.userLoc = {\n            lat: Number(pos.coords.latitude.toFixed(5)),\n            lng: Number(pos.coords.longitude.toFixed(5))\n          };\n          document.getElementById(\'gpsStatusLabel\').textContent = \'📍 已啟用附近門市導航\';\n          showToast(\'定位成功！撳任何超市地圖即刻搵你附近最近分店\');\n          renderProducts();\n          renderStoresTab();\n        },\n        () => showToast(\'未能取得定位，請檢查瀏覽器定位權限\'),\n        { enableHighAccuracy: true, timeout: 8000 }\n      );\n    }\n\n    async function loadInitial() {\n      loadLocal();\n      updateBadges();\n      try {\n        const [health, storesData, catData] = await Promise.all([\n          fetchJSON(\'/api/health\'),\n          fetchJSON(\'/api/stores\'),\n          fetchJSON(\'/api/categories\')\n        ]);\n        appState.stores = storesData.stores;\n        appState.storeMap = Object.fromEntries(appState.stores.map(s => [s.code, s]));\n        if (appState.selectedStores.size === 0) {\n          appState.selectedStores = new Set(appState.stores.map(s => s.code));\n        }\n        appState.categories = catData.cat1 || [];\n        appState.subCatMap = catData.cat2ByCat1 || {};\n\n        const dbTag = health.supabase_connected ? \' · ☁️ Supabase 永久歷史已連線\' : \'\';\n        document.getElementById(\'syncStatusText\').textContent = health.products_in_db\n          ? `已同步 ${health.products_in_db.toLocaleString()} 款商品${dbTag}`\n          : \'準備同步消委會開放數據...\';\n\n        renderStoreChips();\n        renderCategories();\n        renderStoresTab();\n        populateReportStores();\n        await Promise.all([loadProducts(true), loadChanges()]);\n      } catch (err) {\n        document.getElementById(\'syncStatusText\').textContent = \'連線失敗，請按「同步」重試\';\n      }\n    }\n\n    async function loadProducts(reset = true) {\n      if (reset) {\n        appState.offset = 0;\n        appState.products = [];\n      }\n      const params = new URLSearchParams({\n        q: appState.search,\n        stores: Array.from(appState.selectedStores).join(\',\'),\n        cat1: appState.activeCat1,\n        cat2: appState.activeCat2,\n        sort: appState.sort,\n        use_promo: appState.promoMode ? \'1\' : \'0\',\n        limit: String(appState.limit),\n        offset: String(appState.offset)\n      });\n      if (appState.favOnly) {\n        const favCodes = Object.keys(appState.favorites);\n        if (favCodes.length === 0) {\n          appState.products = [];\n          appState.totalProducts = 0;\n          appState.hasMore = false;\n          renderProducts();\n          return;\n        }\n        params.set(\'codes\', favCodes.join(\',\'));\n      }\n      const data = await fetchJSON(`/api/products?${params.toString()}`);\n      appState.products = reset ? data.items : [...appState.products, ...data.items];\n      appState.totalProducts = data.total;\n      appState.hasMore = data.hasMore;\n      appState.offset = appState.products.length;\n\n      // Sync latest prices into saved favorites & basket\n      for (const item of appState.products) {\n        if (appState.favorites[item.code]) appState.favorites[item.code].item = item;\n        if (appState.basket[item.code]) appState.basket[item.code].item = item;\n      }\n      saveLocal();\n      renderProducts();\n    }\n\n    async function loadChanges() {\n      const data = await fetchJSON(\'/api/changes?limit=40\');\n      appState.changes = data.changes;\n      renderChanges();\n    }\n\n    function updateBadges() {\n      const favCount = Object.keys(appState.favorites).length;\n      const basketCount = Object.values(appState.basket).reduce((a, b) => a + (b.qty || 0), 0);\n      document.getElementById(\'navFavCount\').textContent = String(favCount);\n      document.getElementById(\'navBasketCount\').textContent = String(basketCount);\n    }\n\n    function renderStoreChips() {\n      const el = document.getElementById(\'storeChips\');\n      el.innerHTML = appState.stores.map(s => {\n        const active = appState.selectedStores.has(s.code);\n        return `\n          <div class="inline-flex items-center rounded-lg border text-xs overflow-hidden ${active ? \'bg-slate-900 text-white border-slate-900\' : \'bg-slate-50 text-slate-600 border-slate-200\'}">\n            <button data-toggle-store="${s.code}" class="px-2 py-1 font-semibold flex items-center gap-1">\n              <span class="w-2 h-2 rounded-full" style="background:${s.color}"></span>\n              ${s.shortName}\n            </button>\n            <button data-only-store="${s.code}" class="px-1.5 py-1 text-[10px] border-l ${active ? \'border-slate-700 text-slate-300\' : \'border-slate-200 text-slate-400\'}">只睇</button>\n          </div>\n        `;\n      }).join(\'\');\n    }\n\n    function renderCategories() {\n      const el = document.getElementById(\'categoryBar\');\n      const allCats = [\'全部\', ...appState.categories];\n      el.innerHTML = allCats.map(c => {\n        const val = c === \'全部\' ? \'\' : c;\n        const active = appState.activeCat1 === val;\n        return `<button data-cat1="${val}" class="shrink-0 px-3 py-1.5 rounded-xl text-xs font-semibold ${active ? \'bg-emerald-600 text-white\' : \'bg-white border border-slate-200 text-slate-600\'}">${c}</button>`;\n      }).join(\'\');\n\n      const subEl = document.getElementById(\'subCategoryBar\');\n      const subs = appState.activeCat1 ? (appState.subCatMap[appState.activeCat1] || []) : [];\n      if (subs.length > 0) {\n        subEl.classList.remove(\'hidden\');\n        subEl.innerHTML = [\'全部子分類\', ...subs].map(sc => {\n          const val = sc === \'全部子分類\' ? \'\' : sc;\n          const active = appState.activeCat2 === val;\n          return `<button data-cat2="${val}" class="shrink-0 px-2.5 py-1 rounded-lg text-[11px] font-semibold ${active ? \'bg-slate-900 text-white\' : \'bg-slate-100 text-slate-600\'}">${sc}</button>`;\n        }).join(\'\');\n      } else {\n        subEl.classList.add(\'hidden\');\n        subEl.innerHTML = \'\';\n      }\n    }\n\n    function renderProducts() {\n      renderMultiPlatformBox();\n      document.getElementById(\'resultCountText\').textContent =\n        `顯示 ${appState.products.length} / 共 ${appState.totalProducts.toLocaleString()} 款商品`;\n\n      const loadMoreWrap = document.getElementById(\'loadMoreWrap\');\n      if (appState.hasMore) {\n        loadMoreWrap.classList.remove(\'hidden\');\n        document.getElementById(\'loadMoreBtn\').textContent =\n          `載入更多商品（尚餘 ${(appState.totalProducts - appState.products.length).toLocaleString()} 款）`;\n      } else {\n        loadMoreWrap.classList.add(\'hidden\');\n      }\n\n      const el = document.getElementById(\'productList\');\n      if (!appState.products.length) {\n        el.innerHTML = \'<div class="bg-white rounded-2xl border border-slate-200 p-8 text-center text-xs text-slate-500">搵唔到符合條件嘅商品。你可以清除篩選、掃碼或者按右上角「+ 報料」自行加入。</div>\';\n        return;\n      }\n\n      el.innerHTML = appState.products.map(p => {\n        const isFav = Boolean(appState.favorites[p.code]);\n        const target = appState.favorites[p.code]?.targetPrice;\n        const hitTarget = target && p.cheapest.effectivePrice <= target;\n        const qty = appState.basket[p.code]?.qty || 0;\n\n        return `\n          <article class="bg-white rounded-2xl border ${hitTarget ? \'border-amber-400 ring-2 ring-amber-200\' : \'border-slate-200\'} p-3.5 shadow-xs space-y-2.5">\n            <div class="flex items-start justify-between gap-2">\n              <div class="min-w-0">\n                <div class="flex flex-wrap items-center gap-1">\n                  <span class="text-[10px] font-semibold bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded">${p.cat1}${p.cat2 ? \' · \' + p.cat2 : \'\'}</span>\n                  ${hitTarget ? `<span class="text-[10px] font-bold bg-amber-100 text-amber-800 px-1.5 py-0.5 rounded">🎯 低過目標價 $${target}</span>` : \'\'}\n                </div>\n                <h3 class="text-sm font-bold text-slate-900 mt-1">${p.brand ? p.brand + \' · \' : \'\'}${p.name}</h3>\n              </div>\n              <div class="text-right shrink-0">\n                ${p.savings > 0 ? `<span class="text-[10px] font-bold bg-emerald-50 text-emerald-700 px-2 py-0.5 rounded-full">慳 $${p.savings.toFixed(1)}</span>` : \'\'}\n                <div class="text-lg font-extrabold text-emerald-600 font-mono">$${p.cheapest.effectivePrice.toFixed(1)}</div>\n                ${p.cheapest.promoUsed ? \'<div class="text-[10px] text-amber-700 font-semibold">優惠折實均價</div>\' : \'\'}\n              </div>\n            </div>\n\n            <div class="space-y-1.5">\n              ${p.entries.map((entry, i) => {\n                const st = appState.storeMap[entry.supermarketCode] || { name: entry.supermarketCode, primaryLocation: \'\', channelLabel: \'\' };\n                const best = i === 0;\n                const mapHref = getMapSearchUrl(st.name, st.branches?.[0]?.address || \'\');\n                return `\n                  <div class="rounded-xl px-3 py-2 flex items-center justify-between gap-2 ${best ? \'bg-emerald-50 border border-emerald-200\' : \'bg-slate-50 border border-slate-100\'}">\n                    <div class="min-w-0 flex-1">\n                      <div class="flex flex-wrap items-center gap-1">\n                        ${best ? \'<span class="px-1.5 py-0.5 rounded bg-emerald-600 text-white text-[10px] font-bold">最平</span>\' : \'\'}\n                        <span class="text-xs font-bold">${st.name}</span>\n                        <span class="text-[10px] text-slate-500">${st.channelLabel}</span>\n                      </div>\n                      <a href="${mapHref}" target="_blank" rel="noopener" class="text-[11px] text-slate-500 hover:text-emerald-700 truncate block mt-0.5 underline decoration-dotted">\n                        📍 ${appState.userLoc ? \'撳此導航去附近最近 \' + st.shortName : st.primaryLocation}\n                      </a>\n                      ${entry.offer ? `<p class="text-[10px] text-amber-700 font-medium mt-0.5">🏷️ ${entry.offer}</p>` : \'\'}\n                    </div>\n                    <div class="text-right shrink-0">\n                      <div class="font-mono font-bold ${best ? \'text-emerald-700\' : \'text-slate-800\'}">$${entry.effectivePrice.toFixed(1)}</div>\n                      ${entry.promoUsed ? `<div class="text-[10px] text-slate-400 line-through font-mono">單件 $${entry.singlePrice.toFixed(1)}</div>` : \'\'}\n                    </div>\n                  </div>\n                `;\n              }).join(\'\')}\n            </div>\n\n            <!-- Multi-platform 1-tap live search row -->\n            <div class="flex flex-wrap items-center gap-1 pt-1">\n              <span class="text-[10px] text-slate-400 font-semibold mr-0.5">外網實時搜價：</span>\n              ${buildExternalLinksHtml((p.brand ? p.brand + \' \' : \'\') + p.name, true)}\n            </div>\n\n            <div class="flex items-center justify-between pt-1 border-t border-slate-100">\n              <div class="flex items-center gap-1.5">\n                <button data-toggle-fav="${p.code}" class="px-2.5 py-1.5 rounded-xl text-xs font-bold ${isFav ? \'bg-amber-100 text-amber-800\' : \'bg-slate-100 text-slate-600\'}">\n                  ${isFav ? \'⭐ 已收藏\' : \'☆ 收藏\'}\n                </button>\n                <button data-open-history="${p.code}" data-open-history-name="${(p.brand ? p.brand + \' · \' : \'\') + p.name}" class="px-2.5 py-1.5 rounded-xl text-xs font-bold bg-indigo-50 text-indigo-700">\n                  📈 歷史走勢\n                </button>\n              </div>\n              <button data-add-basket="${p.code}" class="px-3 py-1.5 rounded-xl text-xs font-bold ${qty > 0 ? \'bg-emerald-100 text-emerald-800\' : \'bg-slate-900 text-white\'}">\n                ${qty > 0 ? `格價籃 (${qty}) +1` : \'+ 加入格價籃\'}\n              </button>\n            </div>\n          </article>\n        `;\n      }).join(\'\');\n    }\n\n    function renderWatchlist() {\n      const el = document.getElementById(\'watchlistItems\');\n      const favList = Object.entries(appState.favorites);\n      if (!favList.length) {\n        el.innerHTML = \'<div class="bg-white rounded-2xl border border-slate-200 p-8 text-center text-xs text-slate-500">仲未收藏任何常買商品。返去「格價」頁面按「☆ 收藏追蹤」就可以設定心水目標價。</div>\';\n        return;\n      }\n      el.innerHTML = favList.map(([code, entry]) => {\n        const p = entry.item;\n        const bestPrice = p.cheapest?.effectivePrice ?? 0;\n        const hit = entry.targetPrice && bestPrice <= entry.targetPrice;\n        const stName = appState.storeMap[p.cheapest?.supermarketCode]?.shortName || p.cheapest?.supermarketCode || \'\';\n        return `\n          <div class="bg-white rounded-2xl border ${hit ? \'border-amber-400 bg-amber-50/40\' : \'border-slate-200\'} p-3.5 space-y-2">\n            <div class="flex items-start justify-between gap-2">\n              <div class="min-w-0">\n                <p class="text-sm font-bold text-slate-900 truncate">${p.brand ? p.brand + \' · \' : \'\'}${p.name}</p>\n                <p class="text-xs text-emerald-700 font-semibold mt-0.5">現時最平：${stName} $${bestPrice.toFixed(1)}</p>\n              </div>\n              <button data-remove-fav="${code}" class="text-xs text-red-500 font-semibold shrink-0">移除</button>\n            </div>\n            <div class="flex items-center gap-2 pt-1">\n              <span class="text-xs text-slate-600 shrink-0">目標價 HK$</span>\n              <input type="number" step="0.5" min="0" data-target-input="${code}" value="${entry.targetPrice ?? \'\'}" placeholder="例如 ${(bestPrice * 0.9).toFixed(1)}"\n                class="w-28 px-2.5 py-1 text-xs border border-slate-200 rounded-lg font-mono" />\n              ${hit ? \'<span class="text-xs font-bold text-amber-700">🎯 已達標！</span>\' : \'\'}\n            </div>\n          </div>\n        `;\n      }).join(\'\');\n    }\n\n    function renderChanges() {\n      const el = document.getElementById(\'changesList\');\n      if (!appState.changes.length) {\n        el.innerHTML = \'<p class="text-xs text-slate-400 py-3 text-center">暫未有變價紀錄，當數據更新或街坊報價時會自動記錄。</p>\';\n        return;\n      }\n      el.innerHTML = appState.changes.map(c => {\n        const drop = c.diff < 0;\n        const st = appState.storeMap[c.supermarket_code]?.shortName || c.supermarket_code;\n        return `\n          <div class="p-2.5 rounded-xl bg-slate-50 flex items-center justify-between gap-2 text-xs">\n            <div class="min-w-0">\n              <span class="px-1.5 py-0.5 rounded font-bold ${drop ? \'bg-emerald-100 text-emerald-700\' : \'bg-red-100 text-red-600\'}">${drop ? \'▼ 減價\' : \'▲ 加價\'}</span>\n              <span class="font-bold ml-1">${st}</span>\n              <p class="text-slate-700 truncate mt-0.5">${c.product_name}</p>\n            </div>\n            <div class="text-right font-mono shrink-0">\n              <span class="text-slate-400 line-through">$${Number(c.old_price).toFixed(1)}</span>\n              <div class="font-bold ${drop ? \'text-emerald-600\' : \'text-red-600\'}">$${Number(c.new_price).toFixed(1)}</div>\n            </div>\n          </div>\n        `;\n      }).join(\'\');\n    }\n\n    function renderStoresTab() {\n      const el = document.getElementById(\'storesList\');\n      el.innerHTML = appState.stores.map(s => {\n        const nearbyUrl = getMapSearchUrl(s.name, s.branches?.[0]?.address || \'\');\n        return `\n          <div class="bg-white rounded-2xl border border-slate-200 p-4 space-y-2.5">\n            <div class="flex items-center justify-between gap-2">\n              <div class="flex items-center gap-2 min-w-0">\n                <span class="w-3 h-3 rounded-full shrink-0" style="background:${s.color}"></span>\n                <h3 class="text-sm font-bold truncate">${s.name}</h3>\n              </div>\n              <button data-only-store-go="${s.code}" class="shrink-0 px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-xs font-semibold">只睇呢間</button>\n            </div>\n            <p class="text-xs text-slate-600">${s.deliveryInfo}</p>\n            <div class="flex flex-wrap gap-2">\n              <a href="${nearbyUrl}" target="_blank" rel="noopener" class="px-3 py-1.5 rounded-xl bg-slate-900 text-white text-xs font-bold">\n                📍 ${appState.userLoc ? \'搵我附近最近分店\' : \'喺 Google Maps 搜尋分店\'}\n              </a>\n              <a href="${s.officialUrl}" target="_blank" rel="noopener" class="px-3 py-1.5 rounded-xl bg-slate-100 text-slate-700 text-xs font-semibold">\n                官方門市／網店\n              </a>\n            </div>\n          </div>\n        `;\n      }).join(\'\');\n    }\n\n    function renderBasket() {\n      updateBadges();\n      const entries = Object.values(appState.basket);\n      const sumEl = document.getElementById(\'basketSummary\');\n      const delivEl = document.getElementById(\'deliveryTracker\');\n      const itemsEl = document.getElementById(\'basketItems\');\n\n      if (!entries.length) {\n        sumEl.innerHTML = \'<p class="text-sm font-bold">格價籃係空嘅</p><p class="text-xs text-emerald-100 mt-1">加入心水貨品後，系統會自動比較跨店最平總額同網店免運費門檻。</p>\';\n        delivEl.innerHTML = \'\';\n        itemsEl.innerHTML = \'\';\n        return;\n      }\n\n      const splitTotal = entries.reduce((acc, e) => acc + (e.item.cheapest?.effectivePrice || 0) * e.qty, 0);\n      sumEl.innerHTML = `\n        <div class="flex items-center justify-between">\n          <div>\n            <p class="text-xs text-emerald-100">跨超市自動選最平總額</p>\n            <p class="text-2xl font-extrabold font-mono mt-0.5">$${splitTotal.toFixed(1)}</p>\n          </div>\n          <button id="clearBasketBtn" class="px-3 py-1.5 rounded-xl bg-emerald-700 text-xs font-bold">清空</button>\n        </div>\n      `;\n\n      // Calculate single-store totals & free-delivery threshold progress\n      const storeTotals = {};\n      for (const s of appState.stores) {\n        if (s.freeDeliveryThreshold) storeTotals[s.code] = { total: 0, covered: 0, threshold: s.freeDeliveryThreshold, name: s.shortName };\n      }\n      for (const { item, qty } of entries) {\n        for (const entry of (item.entries || [])) {\n          if (storeTotals[entry.supermarketCode]) {\n            storeTotals[entry.supermarketCode].total += entry.effectivePrice * qty;\n            storeTotals[entry.supermarketCode].covered += 1;\n          }\n        }\n      }\n\n      delivEl.innerHTML = Object.entries(storeTotals)\n        .filter(([, info]) => info.covered > 0)\n        .map(([, info]) => {\n          const pct = Math.min(100, Math.round((info.total / info.threshold) * 100));\n          const remain = Math.max(0, info.threshold - info.total);\n          return `\n            <div class="bg-white rounded-2xl border border-slate-200 p-3.5 space-y-1.5">\n              <div class="flex items-center justify-between text-xs">\n                <span class="font-bold text-slate-800">🚚 ${info.name} 網店免運門檻（滿 $${info.threshold}）</span>\n                <span class="font-mono font-bold ${remain === 0 ? \'text-emerald-600\' : \'text-amber-600\'}">\n                  ${remain === 0 ? \'已達免運 ✅\' : `仲差 $${remain.toFixed(1)}`}\n                </span>\n              </div>\n              <div class="w-full h-2 bg-slate-100 rounded-full overflow-hidden">\n                <div class="h-full ${remain === 0 ? \'bg-emerald-500\' : \'bg-amber-400\'} transition-all" style="width:${pct}%"></div>\n              </div>\n              <p class="text-[11px] text-slate-500">籃內有 ${info.covered}/${entries.length} 款於此店有售，合計 $${info.total.toFixed(1)}</p>\n            </div>\n          `;\n        }).join(\'\');\n\n      itemsEl.innerHTML = entries.map(({ item, qty }) => {\n        const st = appState.storeMap[item.cheapest?.supermarketCode]?.shortName || item.cheapest?.supermarketCode || \'\';\n        return `\n          <div class="bg-white rounded-xl border border-slate-200 p-3 flex items-center justify-between gap-2 text-xs">\n            <div class="min-w-0">\n              <p class="font-bold truncate">${item.brand ? item.brand + \' · \' : \'\'}${item.name}</p>\n              <p class="text-emerald-700">最平：${st} ($${(item.cheapest?.effectivePrice || 0).toFixed(1)} × ${qty})</p>\n            </div>\n            <div class="flex items-center gap-2 shrink-0">\n              <button data-dec-basket="${item.code}" class="w-6 h-6 rounded-lg bg-slate-100 font-bold">-</button>\n              <span class="font-bold">${qty}</span>\n              <button data-inc-basket="${item.code}" class="w-6 h-6 rounded-lg bg-slate-100 font-bold">+</button>\n            </div>\n          </div>\n        `;\n      }).join(\'\');\n    }\n\n    function populateReportStores() {\n      document.getElementById(\'repStore\').innerHTML = appState.stores\n        .map(s => `<option value="${s.code}">${s.shortName}</option>`)\n        .join(\'\');\n    }\n\n    function switchTab(tab) {\n      appState.activeTab = tab;\n      [\'compare\', \'watchlist\', \'stores\', \'basket\'].forEach(t => {\n        document.getElementById(`view-${t}`).classList.toggle(\'hidden\', t !== tab);\n      });\n      document.querySelectorAll(\'.nav-btn\').forEach(b => {\n        const active = b.dataset.nav === tab;\n        b.className = active ? \'nav-btn py-2.5 text-xs font-bold text-emerald-600\' : \'nav-btn py-2.5 text-xs font-medium text-slate-500\';\n      });\n      if (tab === \'watchlist\') { renderWatchlist(); loadChanges(); }\n      if (tab === \'basket\') renderBasket();\n    }\n\n    async function startScanner() {\n      document.getElementById(\'scannerModal\').classList.remove(\'hidden\');\n      document.getElementById(\'scannerStatus\').textContent = \'正在啟動手機鏡頭...\';\n      try {\n        if (typeof Html5Qrcode === \'undefined\') {\n          document.getElementById(\'scannerStatus\').textContent = \'掃碼元件未載入，請檢查網絡連線。\';\n          return;\n        }\n        appState.scanner = new Html5Qrcode(\'qr-reader\');\n        await appState.scanner.start(\n          { facingMode: \'environment\' },\n          { fps: 10, qrbox: { width: 240, height: 120 } },\n          async decodedText => {\n            stopScanner();\n            showToast(`已掃描條碼 ${decodedText}，正在辨識商品...`);\n            let finalQuery = decodedText;\n            try {\n              const info = await fetchJSON(`/api/barcode/${encodeURIComponent(decodedText)}`);\n              if (info && info.found && info.query) {\n                finalQuery = info.query;\n                showToast(`已辨識：${finalQuery}`);\n              }\n            } catch (e) {}\n            document.getElementById(\'searchInput\').value = finalQuery;\n            appState.search = finalQuery;\n            loadProducts(true);\n          },\n          () => {}\n        );\n        document.getElementById(\'scannerStatus\').textContent = \'請將鏡頭對準商品條碼\';\n      } catch (err) {\n        document.getElementById(\'scannerStatus\').textContent = \'無法開啟鏡頭，請允許瀏覽器使用相機權限。\';\n      }\n    }\n\n    async function stopScanner() {\n      if (appState.scanner) {\n        try { await appState.scanner.stop(); } catch (e) {}\n        try { appState.scanner.clear(); } catch (e) {}\n        appState.scanner = null;\n      }\n      document.getElementById(\'scannerModal\').classList.add(\'hidden\');\n    }\n\n    async function sendTelegramAlert(message) {\n      if (!appState.tgConfig.token || !appState.tgConfig.chatId) {\n        showToast(\'請先喺「提醒設定」填入 Telegram Bot Token 同 Chat ID\');\n        return;\n      }\n      try {\n        await fetchJSON(\'/api/notify/telegram\', {\n          method: \'POST\',\n          headers: { \'Content-Type\': \'application/json\' },\n          body: JSON.stringify({\n            bot_token: appState.tgConfig.token,\n            chat_id: appState.tgConfig.chatId,\n            message\n          })\n        });\n        showToast(\'已發送 Telegram 通知！\');\n      } catch (e) {\n        showToast(\'Telegram 發送失敗，請檢查 Token 或 Chat ID\');\n      }\n    }\n\n    // Event bindings\n    document.querySelectorAll(\'.nav-btn\').forEach(b => b.addEventListener(\'click\', () => switchTab(b.dataset.nav)));\n    document.getElementById(\'gpsBtn\').addEventListener(\'click\', requestGPS);\n    document.getElementById(\'gpsBtnTab\').addEventListener(\'click\', requestGPS);\n    document.getElementById(\'openScannerBtn\').addEventListener(\'click\', startScanner);\n    document.getElementById(\'closeScannerBtn\').addEventListener(\'click\', stopScanner);\n    document.getElementById(\'loadMoreBtn\').addEventListener(\'click\', () => loadProducts(false));\n\n    let searchTimer = null;\n    document.getElementById(\'searchInput\').addEventListener(\'input\', e => {\n      appState.search = e.target.value;\n      clearTimeout(searchTimer);\n      searchTimer = setTimeout(() => loadProducts(true), 250);\n    });\n    document.getElementById(\'sortSelect\').addEventListener(\'change\', e => {\n      appState.sort = e.target.value;\n      loadProducts(true);\n    });\n    document.getElementById(\'promoModeToggle\').addEventListener(\'change\', e => {\n      appState.promoMode = e.target.checked;\n      loadProducts(true);\n    });\n    document.getElementById(\'favOnlyToggle\').addEventListener(\'change\', e => {\n      appState.favOnly = e.target.checked;\n      loadProducts(true);\n    });\n    document.getElementById(\'singleModeToggle\').addEventListener(\'change\', e => {\n      appState.singleMode = e.target.checked;\n      if (appState.singleMode && appState.selectedStores.size > 1) {\n        appState.selectedStores = new Set([Array.from(appState.selectedStores)[0]]);\n        renderStoreChips();\n        loadProducts(true);\n      }\n    });\n    document.getElementById(\'selectAllBtn\').addEventListener(\'click\', () => {\n      appState.singleMode = false;\n      document.getElementById(\'singleModeToggle\').checked = false;\n      appState.selectedStores = new Set(appState.stores.map(s => s.code));\n      renderStoreChips();\n      loadProducts(true);\n    });\n    document.getElementById(\'refreshBtn\').addEventListener(\'click\', async () => {\n      showToast(\'正在向消委會同步最新價格...\');\n      try {\n        const res = await fetchJSON(\'/api/refresh\', { method: \'POST\' });\n        showToast(res.cloud_error ? `同步完成，但寫入雲端失敗：${res.cloud_error}` : `已同步 ${res.synced.toLocaleString()} 款並寫入 ${res.cloud_saved_rows || 0} 筆雲端歷史`);\n        await loadInitial();\n      } catch (e) {\n        showToast(\'同步失敗，請稍後再試\');\n      }\n    });\n\n    document.getElementById(\'openReportBtn\').addEventListener(\'click\', () => document.getElementById(\'reportModal\').classList.remove(\'hidden\'));\n    document.getElementById(\'quickAddFromSearchBtn\').addEventListener(\'click\', () => {\n      document.getElementById(\'repName\').value = appState.search.trim();\n      document.getElementById(\'reportModal\').classList.remove(\'hidden\');\n    });\n    document.getElementById(\'closeReportBtn\').addEventListener(\'click\', () => document.getElementById(\'reportModal\').classList.add(\'hidden\'));\n    document.getElementById(\'reportForm\').addEventListener(\'submit\', async e => {\n      e.preventDefault();\n      await fetchJSON(\'/api/report\', {\n        method: \'POST\',\n        headers: { \'Content-Type\': \'application/json\' },\n        body: JSON.stringify({\n          brand: document.getElementById(\'repBrand\').value,\n          name: document.getElementById(\'repName\').value,\n          supermarket_code: document.getElementById(\'repStore\').value,\n          price: parseFloat(document.getElementById(\'repPrice\').value),\n          offer: document.getElementById(\'repOffer\').value\n        })\n      });\n      document.getElementById(\'reportForm\').reset();\n      document.getElementById(\'reportModal\').classList.add(\'hidden\');\n      showToast(\'已提交報價並即時更新！\');\n      await loadProducts(true);\n    });\n\n    document.getElementById(\'openAlertSettingsBtn\').addEventListener(\'click\', () => {\n      document.getElementById(\'tgTokenInput\').value = appState.tgConfig.token || \'\';\n      document.getElementById(\'tgChatInput\').value = appState.tgConfig.chatId || \'\';\n      document.getElementById(\'alertSettingsModal\').classList.remove(\'hidden\');\n    });\n    document.getElementById(\'closeAlertSettingsBtn\').addEventListener(\'click\', () => document.getElementById(\'alertSettingsModal\').classList.add(\'hidden\'));\n    document.getElementById(\'saveTgBtn\').addEventListener(\'click\', () => {\n      appState.tgConfig = {\n        token: document.getElementById(\'tgTokenInput\').value.trim(),\n        chatId: document.getElementById(\'tgChatInput\').value.trim()\n      };\n      saveLocal();\n      document.getElementById(\'alertSettingsModal\').classList.add(\'hidden\');\n      showToast(\'已儲存 Telegram 通知設定\');\n    });\n    document.getElementById(\'testTgBtn\').addEventListener(\'click\', () => {\n      appState.tgConfig = {\n        token: document.getElementById(\'tgTokenInput\').value.trim(),\n        chatId: document.getElementById(\'tgChatInput\').value.trim()\n      };\n      saveLocal();\n      sendTelegramAlert(\'✅ 港超市格價王 Telegram 減價通知測試成功！\');\n    });\n    document.getElementById(\'checkAlertsBtn\').addEventListener(\'click\', () => {\n      const hits = Object.values(appState.favorites).filter(f => f.targetPrice && (f.item.cheapest?.effectivePrice <= f.targetPrice));\n      if (!hits.length) {\n        showToast(\'暫時未有收藏商品跌穿目標價\');\n        return;\n      }\n      const lines = hits.map(h => `🎯 ${h.item.name} 現價 $${h.item.cheapest.effectivePrice.toFixed(1)}（目標 $${h.targetPrice}）`);\n      showToast(`搵到 ${hits.length} 款達標減價商品！`);\n      if (appState.tgConfig.token && appState.tgConfig.chatId) {\n        sendTelegramAlert(\'港超市格價王減價提醒：\\n\' + lines.join(\'\\n\'));\n      }\n    });\n\n    document.addEventListener(\'input\', e => {\n      const inp = e.target.closest(\'[data-target-input]\');\n      if (inp) {\n        const code = inp.dataset.targetInput;\n        const val = parseFloat(inp.value);\n        if (appState.favorites[code]) {\n          appState.favorites[code].targetPrice = !Number.isNaN(val) && val > 0 ? val : null;\n          saveLocal();\n        }\n      }\n    });\n\n    document.addEventListener(\'click\', e => {\n      const tStore = e.target.closest(\'[data-toggle-store]\');\n      if (tStore) {\n        const c = tStore.dataset.toggleStore;\n        if (appState.singleMode) appState.selectedStores = new Set([c]);\n        else appState.selectedStores.has(c) ? appState.selectedStores.delete(c) : appState.selectedStores.add(c);\n        renderStoreChips();\n        loadProducts(true);\n        return;\n      }\n      const oStore = e.target.closest(\'[data-only-store]\');\n      if (oStore) {\n        appState.selectedStores = new Set([oStore.dataset.onlyStore]);\n        renderStoreChips();\n        loadProducts(true);\n        return;\n      }\n      const oGo = e.target.closest(\'[data-only-store-go]\');\n      if (oGo) {\n        appState.selectedStores = new Set([oGo.dataset.onlyStoreGo]);\n        renderStoreChips();\n        switchTab(\'compare\');\n        loadProducts(true);\n        return;\n      }\n      const c1 = e.target.closest(\'[data-cat1]\');\n      if (c1) {\n        appState.activeCat1 = c1.dataset.cat1;\n        appState.activeCat2 = \'\';\n        renderCategories();\n        loadProducts(true);\n        return;\n      }\n      const c2 = e.target.closest(\'[data-cat2]\');\n      if (c2) {\n        appState.activeCat2 = c2.dataset.cat2;\n        renderCategories();\n        loadProducts(true);\n        return;\n      }\n      const favBtn = e.target.closest(\'[data-toggle-fav]\');\n      if (favBtn) {\n        const code = favBtn.dataset.toggleFav;\n        if (appState.favorites[code]) {\n          delete appState.favorites[code];\n          showToast(\'已取消收藏\');\n        } else {\n          const item = appState.products.find(p => p.code === code);\n          if (item) {\n            appState.favorites[code] = { item, targetPrice: null };\n            showToast(\'已加入常買收藏清單\');\n          }\n        }\n        saveLocal();\n        updateBadges();\n        renderProducts();\n        return;\n      }\n      const remFav = e.target.closest(\'[data-remove-fav]\');\n      if (remFav) {\n        delete appState.favorites[remFav.dataset.removeFav];\n        saveLocal();\n        updateBadges();\n        renderWatchlist();\n        return;\n      }\n      const addB = e.target.closest(\'[data-add-basket]\');\n      if (addB) {\n        const code = addB.dataset.addBasket;\n        const item = appState.products.find(p => p.code === code);\n        if (item) {\n          appState.basket[code] = { item, qty: (appState.basket[code]?.qty || 0) + 1 };\n          saveLocal();\n          updateBadges();\n          renderProducts();\n          showToast(\'已加入格價籃\');\n        }\n        return;\n      }\n      const incB = e.target.closest(\'[data-inc-basket]\');\n      if (incB) {\n        const code = incB.dataset.incBasket;\n        if (appState.basket[code]) { appState.basket[code].qty += 1; saveLocal(); renderBasket(); }\n        return;\n      }\n      const decB = e.target.closest(\'[data-dec-basket]\');\n      if (decB) {\n        const code = decB.dataset.decBasket;\n        if (appState.basket[code]) {\n          if (appState.basket[code].qty > 1) appState.basket[code].qty -= 1;\n          else delete appState.basket[code];\n          saveLocal();\n          renderBasket();\n        }\n        return;\n      }\n      const histBtn = e.target.closest(\'[data-open-history]\');\n      if (histBtn) {\n        openHistoryModal(histBtn.dataset.openHistory, histBtn.dataset.openHistoryName);\n        return;\n      }\n      if (e.target.closest(\'#clearBasketBtn\')) {\n        appState.basket = {};\n        saveLocal();\n        renderBasket();\n        showToast(\'已清空格價籃\');\n      }\n    });\n\n    let histChartInst = null;\n    document.getElementById(\'closeHistoryBtn\').addEventListener(\'click\', () => {\n      document.getElementById(\'historyModal\').classList.add(\'hidden\');\n    });\n\n    async function openHistoryModal(code, title) {\n      document.getElementById(\'histTitle\').textContent = \'📈 \' + title;\n      document.getElementById(\'histSub\').textContent = \'正在讀取雲端歷史價格...\';\n      document.getElementById(\'histSummary\').textContent = \'\';\n      document.getElementById(\'historyModal\').classList.remove(\'hidden\');\n      try {\n        const data = await fetchJSON(`/api/history/${encodeURIComponent(code)}?days=30`);\n        document.getElementById(\'histSub\').textContent = data.source === \'supabase\'\n          ? `☁️ 已連線 Supabase（已累積 ${data.dates.length} 日歷史紀錄）`\n          : (data.supabase_connected\n              ? `Supabase 寫入異常：${data.supabase_error || \'請按右上角「同步」重試\'}`\n              : \'尚未接駁 Supabase（現顯示今日快照）\');\n\n        if (histChartInst) { histChartInst.destroy(); histChartInst = null; }\n        const ctx = document.getElementById(\'historyChartCanvas\').getContext(\'2d\');\n        const datasets = Object.entries(data.series).map(([scode, vals]) => {\n          const st = appState.storeMap[scode] || { shortName: scode, color: \'#059669\' };\n          return {\n            label: st.shortName,\n            data: vals,\n            borderColor: st.color,\n            backgroundColor: st.color + \'22\',\n            borderWidth: 2,\n            tension: 0.25,\n            spanGaps: true,\n            pointRadius: 3\n          };\n        });\n        histChartInst = new Chart(ctx, {\n          type: \'line\',\n          data: { labels: data.dates, datasets },\n          options: {\n            responsive: true,\n            maintainAspectRatio: false,\n            interaction: { mode: \'index\', intersect: false },\n            plugins: { legend: { position: \'bottom\', labels: { boxWidth: 10, font: { size: 11 } } } },\n            scales: { y: { ticks: { callback: v => \'$\' + v } } }\n          }\n        });\n\n        if (data.lowest) {\n          const lowSt = appState.storeMap[data.lowest.supermarket_code]?.shortName || data.lowest.supermarket_code;\n          document.getElementById(\'histSummary\').innerHTML =\n            `🏆 <strong>紀錄最低價：</strong>${lowSt} <strong class="text-emerald-700 font-mono">$${Number(data.lowest.effective_price).toFixed(1)}</strong>（日期：${data.lowest.snapshot_date}）`;\n        } else {\n          document.getElementById(\'histSummary\').textContent = \'暫無足夠歷史數據，請等待明日自動同步或按「同步」。\';\n        }\n      } catch (err) {\n        document.getElementById(\'histSub\').textContent = \'讀取歷史數據失敗\';\n      }\n    }\n\n    if (\'serviceWorker\' in navigator) {\n      navigator.serviceWorker.register(\'/sw.js\').catch(() => {});\n    }\n\n    loadInitial();\n  </script>\n</body>\n</html>\n'
MANIFEST_JSON = '{\n  "name": "港超市格價王",\n  "short_name": "超市格價王",\n  "description": "接駁香港消委會開放數據，支援多件優惠折實價、手機掃碼、GPS最近門市、常買收藏目標價及網店免運費計算。",\n  "start_url": "/",\n  "display": "standalone",\n  "background_color": "#f8fafc",\n  "theme_color": "#059669",\n  "orientation": "portrait",\n  "icons": [{"src": "/static/icon.svg", "sizes": "any", "type": "image/svg+xml", "purpose": "any maskable"}]\n}'
SW_JS = "const CACHE_NAME = 'hk-price-watch-v2';\nself.addEventListener('install', e => { self.skipWaiting(); });\nself.addEventListener('activate', e => { e.waitUntil(self.clients.claim()); });\nself.addEventListener('fetch', e => {\n  if (e.request.url.includes('/api/')) return;\n  e.respondWith(fetch(e.request).catch(() => caches.match(e.request)));\n});"
ICON_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">\n  <rect width="512" height="512" rx="112" fill="#059669"/>\n  <path d="M132 164h28l34 154h164l28-112H180" fill="none" stroke="#ffffff" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"/>\n  <circle cx="216" cy="376" r="24" fill="#ffffff"/>\n  <circle cx="336" cy="376" r="24" fill="#ffffff"/>\n  <circle cx="372" cy="140" r="44" fill="#fbbf24"/>\n  <text x="372" y="156" text-anchor="middle" font-family="sans-serif" font-size="44" font-weight="bold" fill="#0f172a">$</text>\n</svg>'

# =============================================================================
# 6. FASTAPI APPLICATION
# =============================================================================
_SYNC_LOCK = asyncio.Lock()


async def sync_official_data(save_cloud_snapshot: bool = False) -> dict:
    items = await fetch_official_pricewatch()
    res = upsert_products_and_detect_changes(items, source="official")
    if supabase_enabled():
        try:
            reports = await load_user_reports_from_supabase()
            if reports:
                upsert_products_and_detect_changes(reports, source="user_report")
        except Exception as exc:
            print(f"[supabase warning] load reports failed: {exc}")
        if save_cloud_snapshot:
            try:
                cloud_res = await save_snapshot_to_supabase(items)
                res["cloud_saved_rows"] = cloud_res["saved"]
                res["cloud_error"] = cloud_res["error"]
            except Exception as exc:
                res["cloud_saved_rows"] = 0
                res["cloud_error"] = str(exc)
    return res


async def ensure_data_loaded() -> None:
    init_db()
    with get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
        row = conn.execute("SELECT value FROM sync_meta WHERE key = 'last_sync'").fetchone()
    stale = True
    if count > 0 and row:
        try:
            age = (datetime.now(timezone.utc) - datetime.fromisoformat(row["value"])).total_seconds()
            stale = age > 1800
        except Exception:
            stale = False
    if count == 0 or stale:
        async with _SYNC_LOCK:
            with get_conn() as conn:
                recheck = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
            if recheck == 0 or stale:
                try:
                    await sync_official_data()
                except Exception as exc:
                    print(f"[sync warning] Lazy sync failed: {exc}")


@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    yield


app = FastAPI(title="港超市格價王 v2 API", version="2.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class PriceReportPayload(BaseModel):
    code: Optional[str] = None
    brand: str = Field("", max_length=80)
    name: str = Field(..., min_length=1, max_length=140)
    cat1: str = Field("街坊報價", max_length=60)
    supermarket_code: str = Field(..., min_length=2, max_length=30)
    price: float = Field(..., gt=0)
    offer: str = Field("", max_length=120)


class TelegramNotifyPayload(BaseModel):
    bot_token: str = Field(..., min_length=10)
    chat_id: str = Field(..., min_length=1)
    message: str = Field(..., min_length=1, max_length=2000)


@app.get("/api/health")
async def health():
    await ensure_data_loaded()
    with get_conn() as conn:
        meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM sync_meta").fetchall()}
        total = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
    return {"status": "ok", "source": OFFICIAL_JSON_URL, "products_in_db": total, "last_sync": meta.get("last_sync"), "supabase_connected": supabase_enabled()}


@app.get("/api/stores")
def get_stores():
    return {"stores": list(STORES.values())}


@app.get("/api/categories")
async def get_categories():
    await ensure_data_loaded()
    with get_conn() as conn:
        rows = conn.execute("SELECT DISTINCT cat1, cat2 FROM products ORDER BY cat1, cat2").fetchall()
    cat1_set: list[str] = []
    cat2_map: dict[str, list[str]] = {}
    for r in rows:
        c1, c2 = r["cat1"], r["cat2"]
        if c1 and c1 not in cat2_map:
            cat1_set.append(c1)
            cat2_map[c1] = []
        if c1 and c2 and c2 not in cat2_map[c1]:
            cat2_map[c1].append(c2)
    return {"cat1": cat1_set, "cat2ByCat1": cat2_map}


@app.get("/api/products")
async def list_products(
    q: str = Query(""),
    stores: str = Query(""),
    cat1: str = Query(""),
    cat2: str = Query(""),
    codes: str = Query(""),
    use_promo: int = Query(1),
    sort: str = Query("savings"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    await ensure_data_loaded()
    selected = {s.strip().upper() for s in stores.split(",") if s.strip()} if stores else set(STORES.keys())
    code_filter = {c.strip() for c in codes.split(",") if c.strip()} if codes else None

    with get_conn() as conn:
        sql = "SELECT * FROM products WHERE 1=1"
        params: list = []
        if cat1:
            sql += " AND cat1 = ?"
            params.append(cat1)
        if cat2:
            sql += " AND cat2 = ?"
            params.append(cat2)
        if q.strip():
            like = f"%{q.strip()}%"
            sql += " AND (name LIKE ? OR brand LIKE ? OR code LIKE ? OR cat1 LIKE ? OR cat2 LIKE ?)"
            params.extend([like, like, like, like, like])
        rows = conn.execute(sql, params).fetchall()

    results = []
    for r in rows:
        if code_filter is not None and r["code"] not in code_filter:
            continue
        all_prices: dict[str, float] = json.loads(r["prices_json"])
        all_offers: dict[str, str] = json.loads(r["offers_json"])
        entries = []
        for scode, sp in all_prices.items():
            if scode not in selected:
                continue
            offer_text = all_offers.get(scode, "")
            eff_price, promo_used = (
                parse_effective_unit_price(float(sp), offer_text) if use_promo else (round(float(sp), 2), False)
            )
            entries.append({
                "supermarketCode": scode,
                "singlePrice": round(float(sp), 2),
                "effectivePrice": eff_price,
                "promoUsed": promo_used,
                "offer": offer_text,
            })
        if not entries:
            continue
        entries.sort(key=lambda e: (e["effectivePrice"], e["singlePrice"]))
        cheapest = entries[0]
        priciest = entries[-1]
        savings = round(priciest["effectivePrice"] - cheapest["effectivePrice"], 2)
        results.append({
            "code": r["code"],
            "brand": r["brand"],
            "name": r["name"],
            "cat1": r["cat1"],
            "cat2": r["cat2"],
            "entries": entries,
            "cheapest": cheapest,
            "savings": savings,
            "updatedAt": r["updated_at"],
        })

    if sort == "cheapest":
        results.sort(key=lambda x: x["cheapest"]["effectivePrice"])
    elif sort == "name":
        results.sort(key=lambda x: x["name"])
    else:
        results.sort(key=lambda x: (-x["savings"], x["cheapest"]["effectivePrice"]))

    total = len(results)
    page_items = results[offset : offset + limit]
    return {"total": total, "hasMore": (offset + len(page_items)) < total, "items": page_items}


@app.get("/api/changes")
def list_changes(limit: int = Query(30, ge=1, le=100)):
    init_db()
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM price_changes ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return {"changes": [dict(r) for r in rows]}


@app.post("/api/refresh")
async def manual_refresh():
    try:
        res = await sync_official_data(save_cloud_snapshot=True)
        return {"ok": True, "synced": res["synced"], "new_changes": len(res["changes"]), "cloud_saved_rows": res.get("cloud_saved_rows", 0), "cloud_error": res.get("cloud_error"), "synced_at": res["synced_at"]}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"無法連接消委會開放數據：{exc}")


@app.post("/api/report")
async def submit_user_report(payload: PriceReportPayload):
    init_db()
    scode = payload.supermarket_code.strip().upper()
    if scode not in STORES:
        raise HTTPException(status_code=400, detail=f"不支援的超市代號：{scode}")
    code = payload.code or f"USER-{abs(hash(payload.brand + payload.name)) % 1000000}"
    item = {
        "code": code,
        "brand": payload.brand.strip(),
        "name": payload.name.strip(),
        "cat1": payload.cat1.strip() or "街坊報價",
        "prices": {scode: round(payload.price, 2)},
        "offers": {scode: payload.offer.strip()} if payload.offer.strip() else {},
    }
    res = upsert_products_and_detect_changes([item], source="user_report")
    if supabase_enabled():
        try:
            await save_user_report_to_supabase(item, scode, payload.price, payload.offer.strip())
            await save_snapshot_to_supabase([item])
        except Exception as exc:
            print(f"[supabase warning] report persist failed: {exc}")
    return {"ok": True, "code": code, "changes": res["changes"]}


@app.post("/api/notify/telegram")
async def notify_telegram(payload: TelegramNotifyPayload):
    url = f"https://api.telegram.org/bot{payload.bot_token}/sendMessage"
    async with httpx.AsyncClient(timeout=10.0) as client:
        r = await client.post(url, json={"chat_id": payload.chat_id, "text": payload.message})
        if r.status_code >= 400:
            raise HTTPException(status_code=502, detail="Telegram API 回傳錯誤")
    return {"ok": True}



@app.get("/api/cron/daily-sync")
async def cron_daily_sync():
    try:
        res = await sync_official_data(save_cloud_snapshot=True)
        return Response(
            content=json.dumps({
                "ok": True,
                "synced": res["synced"],
                "cloud_saved_rows": res.get("cloud_saved_rows", 0),
                "cloud_error": res.get("cloud_error"),
                "supabase_connected": supabase_enabled(),
                "synced_at": res["synced_at"],
            }, ensure_ascii=False),
            media_type="application/json",
            headers={"Cache-Control": "no-store"},
        )
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"每日同步失敗：{exc}")


@app.get("/api/history/{product_code}")
async def get_product_history(product_code: str, days: int = Query(30, ge=1, le=365)):
    if supabase_enabled():
        url = (
            f"{SUPABASE_URL}/rest/v1/price_history"
            f"?product_code=eq.{product_code}&order=snapshot_date.asc&limit={days * 15}"
        )
        async with httpx.AsyncClient(timeout=12.0) as client:
            resp = await client.get(url, headers=_sb_headers())
        if resp.status_code < 300:
            rows = resp.json()
            if rows:
                dates = sorted({r["snapshot_date"] for r in rows})[-days:]
                date_idx = {d: i for i, d in enumerate(dates)}
                series: dict[str, list[Optional[float]]] = {}
                lowest = None
                for r in rows:
                    d = r["snapshot_date"]
                    if d not in date_idx:
                        continue
                    sc = r["supermarket_code"]
                    val = float(r["effective_price"])
                    if sc not in series:
                        series[sc] = [None] * len(dates)
                    series[sc][date_idx[d]] = val
                    if lowest is None or val < float(lowest["effective_price"]):
                        lowest = r
                return {"source": "supabase", "dates": dates, "series": series, "lowest": lowest}

    await ensure_data_loaded()
    with get_conn() as conn:
        row = conn.execute("SELECT prices_json, offers_json FROM products WHERE code = ?", (product_code,)).fetchone()
    if not row:
        return {"source": "local", "dates": [], "series": {}, "lowest": None}
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    prices = json.loads(row["prices_json"])
    offers = json.loads(row["offers_json"])
    series = {}
    lowest = None
    for sc, sp in prices.items():
        eff, _ = parse_effective_unit_price(float(sp), offers.get(sc, ""))
        series[sc] = [eff]
        if lowest is None or eff < lowest["effective_price"]:
            lowest = {"supermarket_code": sc, "effective_price": eff, "snapshot_date": today}
    sb_err = None
    if supabase_enabled():
        try:
            seed_res = await save_snapshot_to_supabase([{
                "code": product_code,
                "prices": prices,
                "offers": offers,
            }])
            if seed_res["saved"] > 0:
                return {"source": "supabase", "supabase_connected": True, "dates": [today], "series": series, "lowest": lowest}
            sb_err = seed_res["error"]
        except Exception as exc:
            sb_err = str(exc)
    return {"source": "local", "supabase_connected": supabase_enabled(), "supabase_error": sb_err, "dates": [today], "series": series, "lowest": lowest}



@app.get("/api/barcode/{barcode}")
async def lookup_barcode(barcode: str):
    clean = re.sub(r"[^0-9A-Za-z]", "", barcode)[:32]
    if not clean:
        return {"found": False, "barcode": barcode, "query": ""}
    url = f"https://world.openfoodfacts.org/api/v2/product/{clean}.json?fields=product_name,product_name_zh,brands,quantity"
    try:
        async with httpx.AsyncClient(timeout=8.0, headers={"User-Agent": "HK-Supermarket-Price-Watch/2.2"}) as client:
            r = await client.get(url)
        if r.status_code == 200:
            data = r.json()
            if data.get("status") == 1 and data.get("product"):
                prod = data["product"]
                brand = (prod.get("brands") or "").split(",")[0].strip()
                name = (prod.get("product_name_zh") or prod.get("product_name") or "").strip()
                query = f"{brand} {name}".strip() or clean
                return {"found": True, "barcode": clean, "brand": brand, "name": name, "query": query}
    except Exception:
        pass
    return {"found": False, "barcode": clean, "query": clean}


@app.get("/manifest.json")
def manifest():
    return Response(content=MANIFEST_JSON, media_type="application/manifest+json")


@app.get("/sw.js")
def service_worker():
    return Response(content=SW_JS, media_type="application/javascript")


@app.get("/static/icon.svg")
def icon():
    return Response(content=ICON_SVG, media_type="image/svg+xml")


@app.get("/", response_class=HTMLResponse)
def index():
    return HTMLResponse(content=INDEX_HTML)