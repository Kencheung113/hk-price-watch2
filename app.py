"""港超市格價王 — 單檔全端版 (FastAPI + 香港消委會開放數據 + 手機 PWA)"""
import asyncio
import csv
import io
import json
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
# 1. VERIFIED HK SUPERMARKET STORES & LOCATIONS
# =============================================================================
STORES = {
    "PARKNSHOP": {
        "code": "PARKNSHOP",
        "name": "百佳超級市場 / PNS 網購",
        "shortName": "百佳 / PNS",
        "channel": "hybrid",  # physical + online
        "channelLabel": "實體門市＋網購",
        "color": "#2563eb",
        "primaryLocation": "全港分店（如銅鑼灣廣場2期地庫）及 PNS 網購（滿$399免運費）",
        "officialUrl": "https://www.pns.hk/zh-hk/store-finder",
        "deliveryInfo": "PNS 網購買滿 HK$399 免費送貨，或於超過 200 間百佳門市自取。",
        "branches": [
            {"name": "銅鑼灣廣場2期店", "address": "香港銅鑼灣駱克道463-483號銅鑼灣廣場2期地庫1層", "hours": "08:00 - 22:30"},
            {"name": "銅鑼灣浣紗花園店", "address": "香港銅鑼灣浣紗街33-45號浣紗花園地下5-7舖", "hours": "08:00 - 22:00"},
            {"name": "堅尼地城聯德新樓店", "address": "香港堅尼地城士美菲路45-47號聯德新樓地下A5A舖", "hours": "08:00 - 22:00"},
        ],
    },
    "WELLCOME": {
        "code": "WELLCOME",
        "name": "惠康超級市場 / 惠康網店",
        "shortName": "惠康",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#dc2626",
        "primaryLocation": "全港分店（如銅鑼灣謝斐道503-505號）及惠康網店（滿$500免運費）",
        "officialUrl": "https://www.wellcome.com.hk/zh-hant/store_locator",
        "deliveryInfo": "惠康官方網店買滿 HK$500 免運費，最快 24 小時送貨。",
        "branches": [
            {"name": "銅鑼灣謝斐道店", "address": "香港銅鑼灣謝斐道503-505號地下", "hours": "08:00 - 23:00"},
            {"name": "灣仔莊士敦道店", "address": "香港灣仔莊士敦道194-204號地庫", "hours": "09:00 - 22:00"},
            {"name": "灣仔軒尼詩道店", "address": "香港灣仔軒尼詩道418-428號地庫", "hours": "08:00 - 22:30"},
        ],
    },
    "JASONS": {
        "code": "JASONS",
        "name": "Market Place",
        "shortName": "Market Place",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#0f766e",
        "primaryLocation": "銅鑼灣京華中心地庫、中環盈置大廈地庫等分店及網店",
        "officialUrl": "https://www.marketplacehk.com/zh-hant/store_locator",
        "deliveryInfo": "設有實體門市及 Market Place 官方網店送貨服務。",
        "branches": [
            {"name": "銅鑼灣京華中心店", "address": "香港銅鑼灣渣甸街5-19號京華中心地庫連地下入口", "hours": "08:00 - 23:00"},
            {"name": "中環盈置大廈店", "address": "香港中環德輔道中77號盈置大廈地庫全層", "hours": "08:00 - 21:00"},
        ],
    },
    "AEON": {
        "code": "AEON",
        "name": "AEON STYLE / 超市",
        "shortName": "AEON",
        "channel": "physical",
        "channelLabel": "實體門市為主",
        "color": "#c026d3",
        "primaryLocation": "鰂魚涌康怡廣場(南)、紅磡黃埔新天地等分店",
        "officialUrl": "https://www.aeonstores.com.hk/shop_info",
        "deliveryInfo": "設有實體 Food Marché 超市及 AEONCITY 網購。",
        "branches": [
            {"name": "AEON STYLE 康怡店", "address": "香港鰂魚涌康山道2號康怡廣場(南)", "hours": "08:30 - 22:30"},
            {"name": "AEON STYLE 黃埔店", "address": "九龍紅磡黃埔新天地第5及6期地面及地庫", "hours": "08:30 - 22:30"},
        ],
    },
    "WATSONS": {
        "code": "WATSONS",
        "name": "屈臣氏 Watsons",
        "shortName": "屈臣氏",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#0891b2",
        "primaryLocation": "全港各區屈臣氏門市及屈臣氏網店",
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
        "primaryLocation": "全港各區萬寧門市及萬寧官網",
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
        "primaryLocation": "香港各區大昌食品門市",
        "officialUrl": "https://www.dchfoodmart.com/",
        "deliveryInfo": "主要為社區實體食品專門店。",
        "branches": [],
    },
    "SASA": {
        "code": "SASA",
        "name": "莎莎 Sasa",
        "shortName": "莎莎",
        "channel": "hybrid",
        "channelLabel": "實體門市＋網購",
        "color": "#db2777",
        "primaryLocation": "全港各區莎莎門市及莎莎網店",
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
        "primaryLocation": "全港各區龍豐藥房／百貨門市及網店",
        "officialUrl": "https://www.lungfung.hk/",
        "deliveryInfo": "支援實體門市及網店送貨。",
        "branches": [],
    },
    "HKTVMALL": {
        "code": "HKTVMALL",
        "name": "HKTVmall（街坊報價／自訂）",
        "shortName": "HKTVmall",
        "channel": "online",
        "channelLabel": "網上超市",
        "color": "#16a34a",
        "primaryLocation": "網上超市｜全港送貨・各區 O2O 門市自取",
        "officialUrl": "https://www.hktvmall.com/",
        "deliveryInfo": "可透過 App 內「報料」功能加入 HKTVmall 即時價格作對比。",
        "branches": [],
    },
}

# =============================================================================
# 2. SQLITE SNAPSHOT & PRICE CHANGE DETECTION
# =============================================================================
import os
DB_PATH = Path("/tmp/price_watch.db") if os.environ.get("VERCEL") else (Path(__file__).resolve().parent / "price_watch.db")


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
        existing_rows = conn.execute("SELECT code, prices_json FROM products").fetchall()
        existing_map = {r["code"]: json.loads(r["prices_json"]) for r in existing_rows}

        for item in items:
            code = item["code"]
            new_prices: dict[str, float] = item["prices"]
            old_prices = existing_map.get(code, {})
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
                                change["product_code"],
                                change["product_name"],
                                change["supermarket_code"],
                                change["old_price"],
                                change["new_price"],
                                change["diff"],
                                change["source"],
                                change["changed_at"],
                            ),
                        )

            merged_prices = dict(old_prices) if source == "user_report" else {}
            merged_prices.update(new_prices)
            conn.execute(
                """
                INSERT INTO products (code, brand, name, cat1, cat2, cat3, prices_json, offers_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(code) DO UPDATE SET
                    brand=excluded.brand,
                    name=excluded.name,
                    cat1=excluded.cat1,
                    cat2=excluded.cat2,
                    cat3=excluded.cat3,
                    prices_json=excluded.prices_json,
                    offers_json=excluded.offers_json,
                    updated_at=excluded.updated_at
                """,
                (
                    code,
                    item["brand"],
                    item["name"],
                    item["cat1"],
                    item.get("cat2", ""),
                    item.get("cat3", ""),
                    json.dumps(merged_prices, ensure_ascii=False),
                    json.dumps(item.get("offers", {}), ensure_ascii=False),
                    now_iso,
                ),
            )
        conn.execute("INSERT OR REPLACE INTO sync_meta (key, value) VALUES ('last_sync', ?)", (now_iso,))
        conn.execute("INSERT OR REPLACE INTO sync_meta (key, value) VALUES ('product_count', ?)", (str(len(items)),))
    return {"synced": len(items), "changes": detected_changes, "synced_at": now_iso}


# =============================================================================
# 3. OFFICIAL HK CONSUMER COUNCIL OPEN DATA FETCHER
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
    headers = {"User-Agent": "HK-Supermarket-Price-Watch/1.0 (+https://data.gov.hk)"}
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
# 4. EMBEDDED MOBILE PWA ASSETS
# =============================================================================
INDEX_HTML = '<!DOCTYPE html>\n<html lang="zh-HK">\n<head>\n  <meta charset="UTF-8" />\n  <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />\n  <meta name="theme-color" content="#059669" />\n  <meta name="apple-mobile-web-app-capable" content="yes" />\n  <meta name="apple-mobile-web-app-status-bar-style" content="default" />\n  <meta name="apple-mobile-web-app-title" content="超市格價王" />\n  <link rel="manifest" href="/manifest.json" />\n  <link rel="apple-touch-icon" href="/static/icon.svg" />\n  <title>港超市格價王 · 實時真實數據版</title>\n  <script src="https://cdn.tailwindcss.com/3.4.17"></script>\n  <style>\n    body {\n      font-family: -apple-system, BlinkMacSystemFont, "PingFang HK", "Noto Sans TC", sans-serif;\n      background-color: #f8fafc;\n      padding-bottom: calc(72px + env(safe-area-inset-bottom));\n    }\n    .bottom-nav { padding-bottom: env(safe-area-inset-bottom); }\n    .no-scrollbar::-webkit-scrollbar { display: none; }\n    .no-scrollbar { -ms-overflow-style: none; scrollbar-width: none; }\n  </style>\n</head>\n<body class="text-slate-900">\n  <!-- Mobile Top App Bar -->\n  <header class="sticky top-0 z-30 bg-emerald-600 text-white shadow-sm">\n    <div class="max-w-3xl mx-auto px-4 py-3 flex items-center justify-between gap-2">\n      <div>\n        <h1 class="text-base font-bold leading-tight">港超市格價王</h1>\n        <p id="syncStatusText" class="text-[11px] text-emerald-100">正在連線香港消委會開放數據...</p>\n      </div>\n      <div class="flex items-center gap-2">\n        <button id="refreshBtn" class="px-2.5 py-1.5 rounded-lg bg-emerald-700 hover:bg-emerald-800 text-xs font-semibold active:scale-95 transition">\n          立即同步\n        </button>\n        <button id="openReportBtn" class="px-2.5 py-1.5 rounded-lg bg-white text-emerald-700 text-xs font-bold active:scale-95 transition">\n          + 報料\n        </button>\n      </div>\n    </div>\n  </header>\n\n  <main class="max-w-3xl mx-auto px-3 sm:px-4 py-4 space-y-4">\n    <!-- TAB: COMPARE -->\n    <section id="view-compare" class="space-y-3">\n      <!-- Search Bar -->\n      <div class="flex gap-2">\n        <input id="searchInput" type="search" placeholder="搜尋真實商品（例如：米、維他奶、紙巾、咖啡）..."\n          class="flex-1 bg-white border border-slate-200 rounded-xl px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-emerald-500" />\n        <select id="sortSelect" class="bg-white border border-slate-200 rounded-xl px-2.5 py-2 text-xs font-semibold text-slate-700">\n          <option value="savings">慳最多</option>\n          <option value="cheapest">最平價</option>\n          <option value="name">名稱</option>\n        </select>\n      </div>\n\n      <!-- Store Filter Bar (Single or Multi Select) -->\n      <div class="bg-white rounded-2xl border border-slate-200 p-3 space-y-2">\n        <div class="flex items-center justify-between gap-2">\n          <span class="text-xs font-bold text-slate-700">篩選超市（可單選或多選）</span>\n          <div class="flex items-center gap-2">\n            <label class="inline-flex items-center gap-1 text-[11px] font-semibold text-slate-600">\n              <input id="singleModeToggle" type="checkbox" class="rounded text-emerald-600" />\n              單選模式\n            </label>\n            <button id="selectAllBtn" class="text-[11px] font-semibold text-emerald-700">全選</button>\n          </div>\n        </div>\n        <div id="storeChips" class="flex flex-wrap gap-1.5"></div>\n      </div>\n\n      <!-- Category Pills -->\n      <div id="categoryBar" class="flex gap-1.5 overflow-x-auto no-scrollbar pb-0.5"></div>\n\n      <!-- Results Count -->\n      <div class="flex items-center justify-between text-xs text-slate-500 px-1">\n        <span id="resultCountText">載入中...</span>\n        <span class="text-[11px]">數據來源：消委會格價資訊通</span>\n      </div>\n\n      <!-- Product Cards -->\n      <div id="productList" class="space-y-3"></div>\n    </section>\n\n    <!-- TAB: CHANGES -->\n    <section id="view-changes" class="hidden space-y-3">\n      <div class="bg-white rounded-2xl border border-slate-200 p-4">\n        <h2 class="text-sm font-bold text-slate-900">實時變價紀錄</h2>\n        <p class="text-xs text-slate-500 mt-0.5">每次系統自動同步或街坊報價發現加價／減價，都會即時推送到呢度。</p>\n      </div>\n      <div id="changesList" class="space-y-2"></div>\n    </section>\n\n    <!-- TAB: STORES / LOCATIONS -->\n    <section id="view-stores" class="hidden space-y-3">\n      <div class="bg-white rounded-2xl border border-slate-200 p-4">\n        <h2 class="text-sm font-bold text-slate-900">超市分店位置及網店資料</h2>\n        <p class="text-xs text-slate-500 mt-0.5">點擊分店即可開啟 Google Maps 導航，或按「只睇呢間」單獨格價。</p>\n      </div>\n      <div id="storesList" class="space-y-3"></div>\n    </section>\n\n    <!-- TAB: BASKET -->\n    <section id="view-basket" class="hidden space-y-3">\n      <div id="basketSummary" class="bg-emerald-600 text-white rounded-2xl p-4 shadow-sm"></div>\n      <div id="basketItems" class="space-y-2.5"></div>\n    </section>\n  </main>\n\n  <!-- Mobile Bottom Navigation Bar -->\n  <nav class="bottom-nav fixed bottom-0 inset-x-0 z-30 bg-white border-t border-slate-200">\n    <div class="max-w-3xl mx-auto grid grid-cols-4 text-center">\n      <button data-nav="compare" class="nav-btn py-2.5 text-xs font-bold text-emerald-600">🛒 格價</button>\n      <button data-nav="changes" class="nav-btn py-2.5 text-xs font-medium text-slate-500">🔔 變價</button>\n      <button data-nav="stores" class="nav-btn py-2.5 text-xs font-medium text-slate-500">📍 位置</button>\n      <button data-nav="basket" class="nav-btn py-2.5 text-xs font-medium text-slate-500">🛍️ 籃 (<span id="navBasketCount">0</span>)</button>\n    </div>\n  </nav>\n\n  <!-- Report Live Store Price Modal -->\n  <div id="reportModal" class="fixed inset-0 z-50 hidden bg-slate-900/50 flex items-end sm:items-center justify-center p-0 sm:p-4">\n    <div class="bg-white rounded-t-2xl sm:rounded-2xl w-full max-w-md p-5 space-y-4">\n      <div class="flex items-center justify-between">\n        <h3 class="text-base font-bold">街坊即場報價（實體店 / HKTVmall）</h3>\n        <button id="closeReportBtn" class="text-slate-400 hover:text-slate-700 text-lg font-bold">&times;</button>\n      </div>\n      <form id="reportForm" class="space-y-3">\n        <input id="repBrand" type="text" placeholder="品牌（例如：金象牌）" class="w-full px-3 py-2 border border-slate-200 rounded-xl text-sm" />\n        <input id="repName" type="text" required placeholder="商品名稱 *" class="w-full px-3 py-2 border border-slate-200 rounded-xl text-sm" />\n        <div class="grid grid-cols-2 gap-2">\n          <select id="repStore" class="px-3 py-2 border border-slate-200 rounded-xl text-sm"></select>\n          <input id="repPrice" type="number" step="0.1" min="0.1" required placeholder="價錢 HK$ *" class="px-3 py-2 border border-slate-200 rounded-xl text-sm" />\n        </div>\n        <input id="repOffer" type="text" placeholder="優惠備註（選填，例如：買2件$40）" class="w-full px-3 py-2 border border-slate-200 rounded-xl text-sm" />\n        <button type="submit" class="w-full py-2.5 rounded-xl bg-emerald-600 text-white text-sm font-bold hover:bg-emerald-700">即時提交並廣播更新</button>\n      </form>\n    </div>\n  </div>\n\n  <div id="toast" class="fixed bottom-20 left-1/2 -translate-x-1/2 z-50 hidden bg-slate-900 text-white text-xs font-semibold px-4 py-2 rounded-full shadow-lg"></div>\n\n  <script>\n    const appState = {\n      stores: [],\n      storeMap: {},\n      selectedStores: new Set(),\n      singleMode: false,\n      categories: [],\n      activeCategory: \'\',\n      search: \'\',\n      sort: \'savings\',\n      products: [],\n      changes: [],\n      basket: {},\n      activeTab: \'compare\'\n    };\n\n    function showToast(msg) {\n      const el = document.getElementById(\'toast\');\n      el.textContent = msg;\n      el.classList.remove(\'hidden\');\n      clearTimeout(el._t);\n      el._t = setTimeout(() => el.classList.add(\'hidden\'), 2500);\n    }\n\n    async function fetchJSON(url, opts) {\n      const r = await fetch(url, opts);\n      if (!r.ok) throw new Error(`HTTP ${r.status}`);\n      return r.json();\n    }\n\n    async function loadInitial() {\n      try {\n        const [health, storesData, catData] = await Promise.all([\n          fetchJSON(\'/api/health\'),\n          fetchJSON(\'/api/stores\'),\n          fetchJSON(\'/api/categories\')\n        ]);\n        appState.stores = storesData.stores;\n        appState.storeMap = Object.fromEntries(appState.stores.map(s => [s.code, s]));\n        appState.selectedStores = new Set(appState.stores.map(s => s.code));\n        appState.categories = catData.categories;\n\n        const syncText = health.last_sync\n          ? `已同步 ${health.products_in_db} 項真實商品`\n          : \'等待初次同步（按「立即同步」下載最新價錢）\';\n        document.getElementById(\'syncStatusText\').textContent = syncText;\n\n        renderStoreChips();\n        renderCategories();\n        renderStoresTab();\n        populateReportStores();\n        await Promise.all([loadProducts(), loadChanges()]);\n      } catch (err) {\n        document.getElementById(\'syncStatusText\').textContent = \'連線後端失敗，請確認伺服器已啟動\';\n      }\n    }\n\n    async function loadProducts() {\n      const params = new URLSearchParams({\n        q: appState.search,\n        stores: Array.from(appState.selectedStores).join(\',\'),\n        cat1: appState.activeCategory,\n        sort: appState.sort,\n        limit: \'60\'\n      });\n      const data = await fetchJSON(`/api/products?${params.toString()}`);\n      appState.products = data.items;\n      document.getElementById(\'resultCountText\').textContent = `顯示 ${data.items.length} / 共 ${data.total} 項商品`;\n      renderProducts();\n    }\n\n    async function loadChanges() {\n      const data = await fetchJSON(\'/api/changes?limit=40\');\n      appState.changes = data.changes;\n      renderChanges();\n    }\n\n    function renderStoreChips() {\n      const el = document.getElementById(\'storeChips\');\n      el.innerHTML = appState.stores.map(s => {\n        const active = appState.selectedStores.has(s.code);\n        return `\n          <div class="inline-flex items-center rounded-lg border text-xs overflow-hidden ${active ? \'bg-slate-900 text-white border-slate-900\' : \'bg-slate-50 text-slate-600 border-slate-200\'}">\n            <button data-toggle-store="${s.code}" class="px-2.5 py-1 font-semibold flex items-center gap-1">\n              <span class="w-2 h-2 rounded-full" style="background:${s.color}"></span>\n              ${s.shortName}\n            </button>\n            <button data-only-store="${s.code}" class="px-1.5 py-1 text-[10px] border-l ${active ? \'border-slate-700 text-slate-300\' : \'border-slate-200 text-slate-400\'}">只睇</button>\n          </div>\n        `;\n      }).join(\'\');\n    }\n\n    function renderCategories() {\n      const el = document.getElementById(\'categoryBar\');\n      const allCats = [\'全部\', ...appState.categories.slice(0, 14)];\n      el.innerHTML = allCats.map(c => {\n        const val = c === \'全部\' ? \'\' : c;\n        const active = appState.activeCategory === val;\n        return `<button data-cat="${val}" class="shrink-0 px-3 py-1.5 rounded-xl text-xs font-semibold ${active ? \'bg-emerald-600 text-white\' : \'bg-white border border-slate-200 text-slate-600\'}">${c}</button>`;\n      }).join(\'\');\n    }\n\n    function renderProducts() {\n      const el = document.getElementById(\'productList\');\n      if (!appState.products.length) {\n        el.innerHTML = \'<div class="bg-white rounded-2xl border border-slate-200 p-8 text-center text-xs text-slate-500">暫時未有符合條件嘅商品。如果剛啟動伺服器，請按右上角「立即同步」下載最新消委會數據。</div>\';\n        return;\n      }\n      el.innerHTML = appState.products.map(p => {\n        const entries = Object.entries(p.prices).sort((a, b) => a[1] - b[1]);\n        const qty = appState.basket[p.code]?.qty || 0;\n        return `\n          <article class="bg-white rounded-2xl border border-slate-200 p-3.5 shadow-xs space-y-2.5">\n            <div class="flex items-start justify-between gap-2">\n              <div class="min-w-0">\n                <span class="text-[10px] font-semibold bg-slate-100 text-slate-600 px-1.5 py-0.5 rounded">${p.cat1}</span>\n                <h3 class="text-sm font-bold text-slate-900 mt-1">${p.brand ? p.brand + \' · \' : \'\'}${p.name}</h3>\n              </div>\n              <div class="text-right shrink-0">\n                ${p.savings > 0 ? `<span class="text-[10px] font-bold bg-emerald-50 text-emerald-700 px-2 py-0.5 rounded-full">慳 $${p.savings.toFixed(1)}</span>` : \'\'}\n                <div class="text-lg font-extrabold text-emerald-600 font-mono">$${p.cheapest.price.toFixed(1)}</div>\n              </div>\n            </div>\n            <div class="space-y-1.5">\n              ${entries.map(([scode, price], i) => {\n                const st = appState.storeMap[scode] || { name: scode, primaryLocation: \'\', channelLabel: \'\' };\n                const offer = p.offers[scode];\n                const best = i === 0;\n                return `\n                  <div class="rounded-xl px-3 py-2 flex items-center justify-between gap-2 ${best ? \'bg-emerald-50 border border-emerald-200\' : \'bg-slate-50 border border-slate-100\'}">\n                    <div class="min-w-0">\n                      <div class="flex flex-wrap items-center gap-1">\n                        ${best ? \'<span class="px-1.5 py-0.5 rounded bg-emerald-600 text-white text-[10px] font-bold">最平</span>\' : \'\'}\n                        <span class="text-xs font-bold">${st.name}</span>\n                        <span class="text-[10px] text-slate-500">${st.channelLabel}</span>\n                      </div>\n                      <p class="text-[11px] text-slate-500 truncate mt-0.5">📍 ${st.primaryLocation}</p>\n                      ${offer ? `<p class="text-[10px] text-amber-700 font-medium mt-0.5">優惠：${offer}</p>` : \'\'}\n                    </div>\n                    <div class="text-right shrink-0 font-mono font-bold ${best ? \'text-emerald-700\' : \'text-slate-800\'}">$${price.toFixed(1)}</div>\n                  </div>\n                `;\n              }).join(\'\')}\n            </div>\n            <div class="flex justify-end pt-1">\n              <button data-add-basket="${p.code}" class="px-3 py-1.5 rounded-xl text-xs font-bold ${qty > 0 ? \'bg-emerald-100 text-emerald-800\' : \'bg-slate-900 text-white\'}">\n                ${qty > 0 ? `已加入格價籃 (${qty}) +1` : \'+ 加入格價籃\'}\n              </button>\n            </div>\n          </article>\n        `;\n      }).join(\'\');\n    }\n\n    function renderChanges() {\n      const el = document.getElementById(\'changesList\');\n      if (!appState.changes.length) {\n        el.innerHTML = \'<div class="bg-white rounded-2xl border border-slate-200 p-8 text-center text-xs text-slate-500">暫未有變價紀錄，當下次同步發現價錢變動時會自動顯示。</div>\';\n        return;\n      }\n      el.innerHTML = appState.changes.map(c => {\n        const drop = c.diff < 0;\n        const st = appState.storeMap[c.supermarket_code]?.shortName || c.supermarket_code;\n        return `\n          <div class="bg-white rounded-xl border border-slate-200 p-3 flex items-center justify-between gap-2 text-xs">\n            <div class="min-w-0">\n              <span class="px-1.5 py-0.5 rounded font-bold ${drop ? \'bg-emerald-50 text-emerald-700\' : \'bg-red-50 text-red-600\'}">${drop ? \'▼ 減價\' : \'▲ 加價\'}</span>\n              <span class="font-bold ml-1">${st}</span>\n              <p class="text-slate-700 truncate mt-0.5">${c.product_name}</p>\n            </div>\n            <div class="text-right font-mono shrink-0">\n              <span class="text-slate-400 line-through">$${Number(c.old_price).toFixed(1)}</span>\n              <div class="font-bold ${drop ? \'text-emerald-600\' : \'text-red-600\'}">$${Number(c.new_price).toFixed(1)}</div>\n            </div>\n          </div>\n        `;\n      }).join(\'\');\n    }\n\n    function renderStoresTab() {\n      const el = document.getElementById(\'storesList\');\n      el.innerHTML = appState.stores.map(s => `\n        <div class="bg-white rounded-2xl border border-slate-200 p-4 space-y-2.5">\n          <div class="flex items-center justify-between">\n            <div class="flex items-center gap-2">\n              <span class="w-3 h-3 rounded-full" style="background:${s.color}"></span>\n              <h3 class="text-sm font-bold">${s.name}</h3>\n            </div>\n            <button data-only-store-go="${s.code}" class="px-2.5 py-1 rounded-lg bg-emerald-600 text-white text-xs font-semibold">只睇呢間</button>\n          </div>\n          <p class="text-xs text-slate-600">${s.deliveryInfo}</p>\n          ${s.branches && s.branches.length ? `\n            <div class="space-y-1.5">\n              ${s.branches.map(b => `\n                <div class="p-2.5 rounded-xl bg-slate-50 flex items-center justify-between gap-2 text-xs">\n                  <div>\n                    <p class="font-bold">${b.name}</p>\n                    <p class="text-slate-500 text-[11px]">${b.address}</p>\n                  </div>\n                  <a href="https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(s.name + \' \' + b.address)}" target="_blank" rel="noopener"\n                     class="shrink-0 px-2.5 py-1 rounded-lg bg-white border border-slate-200 font-semibold text-emerald-700">地圖</a>\n                </div>\n              `).join(\'\')}\n            </div>\n          ` : \'\'}\n          <a href="${s.officialUrl}" target="_blank" rel="noopener" class="inline-block text-xs font-semibold text-indigo-600 underline">查看官方全部門市／網店</a>\n        </div>\n      `).join(\'\');\n    }\n\n    function renderBasket() {\n      const entries = Object.values(appState.basket);\n      const totalQty = entries.reduce((a, b) => a + b.qty, 0);\n      document.getElementById(\'navBasketCount\').textContent = String(totalQty);\n      const sumEl = document.getElementById(\'basketSummary\');\n      const itemsEl = document.getElementById(\'basketItems\');\n      if (!entries.length) {\n        sumEl.innerHTML = \'<p class="text-sm font-bold">格價籃係空嘅</p><p class="text-xs text-emerald-100 mt-1">返去「格價」分頁加入貨品，自動計最抵買組合。</p>\';\n        itemsEl.innerHTML = \'\';\n        return;\n      }\n      const total = entries.reduce((acc, e) => acc + e.item.cheapest.price * e.qty, 0);\n      sumEl.innerHTML = `<p class="text-xs text-emerald-100">跨超市自動選最平總額</p><p class="text-2xl font-extrabold font-mono mt-1">$${total.toFixed(1)}</p>`;\n      itemsEl.innerHTML = entries.map(({ item, qty }) => {\n        const st = appState.storeMap[item.cheapest.supermarketCode]?.shortName || item.cheapest.supermarketCode;\n        return `\n          <div class="bg-white rounded-xl border border-slate-200 p-3 flex items-center justify-between gap-2 text-xs">\n            <div class="min-w-0">\n              <p class="font-bold truncate">${item.name}</p>\n              <p class="text-emerald-700">最平：${st} ($${item.cheapest.price.toFixed(1)} × ${qty})</p>\n            </div>\n            <button data-remove-basket="${item.code}" class="text-red-500 font-semibold shrink-0">移除</button>\n          </div>\n        `;\n      }).join(\'\');\n    }\n\n    function populateReportStores() {\n      document.getElementById(\'repStore\').innerHTML = appState.stores\n        .map(s => `<option value="${s.code}">${s.shortName}</option>`)\n        .join(\'\');\n    }\n\n    function switchTab(tab) {\n      appState.activeTab = tab;\n      [\'compare\', \'changes\', \'stores\', \'basket\'].forEach(t => {\n        document.getElementById(`view-${t}`).classList.toggle(\'hidden\', t !== tab);\n      });\n      document.querySelectorAll(\'.nav-btn\').forEach(b => {\n        const active = b.dataset.nav === tab;\n        b.className = active ? \'nav-btn py-2.5 text-xs font-bold text-emerald-600\' : \'nav-btn py-2.5 text-xs font-medium text-slate-500\';\n      });\n      if (tab === \'basket\') renderBasket();\n      if (tab === \'changes\') loadChanges();\n    }\n\n    // Event bindings\n    document.querySelectorAll(\'.nav-btn\').forEach(b => b.addEventListener(\'click\', () => switchTab(b.dataset.nav)));\n\n    let searchTimer = null;\n    document.getElementById(\'searchInput\').addEventListener(\'input\', e => {\n      appState.search = e.target.value;\n      clearTimeout(searchTimer);\n      searchTimer = setTimeout(loadProducts, 250);\n    });\n    document.getElementById(\'sortSelect\').addEventListener(\'change\', e => {\n      appState.sort = e.target.value;\n      loadProducts();\n    });\n    document.getElementById(\'singleModeToggle\').addEventListener(\'change\', e => {\n      appState.singleMode = e.target.checked;\n      if (appState.singleMode && appState.selectedStores.size > 1) {\n        appState.selectedStores = new Set([Array.from(appState.selectedStores)[0]]);\n        renderStoreChips();\n        loadProducts();\n      }\n    });\n    document.getElementById(\'selectAllBtn\').addEventListener(\'click\', () => {\n      appState.singleMode = false;\n      document.getElementById(\'singleModeToggle\').checked = false;\n      appState.selectedStores = new Set(appState.stores.map(s => s.code));\n      renderStoreChips();\n      loadProducts();\n    });\n\n    document.getElementById(\'refreshBtn\').addEventListener(\'click\', async () => {\n      showToast(\'正在向消委會開放數據同步最新價格...\');\n      try {\n        const res = await fetchJSON(\'/api/refresh\', { method: \'POST\' });\n        showToast(`同步完成：共 ${res.synced} 項商品`);\n        await loadInitial();\n      } catch (e) {\n        showToast(\'同步失敗，請稍後再試\');\n      }\n    });\n\n    document.getElementById(\'openReportBtn\').addEventListener(\'click\', () => {\n      document.getElementById(\'reportModal\').classList.remove(\'hidden\');\n    });\n    document.getElementById(\'closeReportBtn\').addEventListener(\'click\', () => {\n      document.getElementById(\'reportModal\').classList.add(\'hidden\');\n    });\n\n    document.getElementById(\'reportForm\').addEventListener(\'submit\', async e => {\n      e.preventDefault();\n      const payload = {\n        brand: document.getElementById(\'repBrand\').value,\n        name: document.getElementById(\'repName\').value,\n        supermarket_code: document.getElementById(\'repStore\').value,\n        price: parseFloat(document.getElementById(\'repPrice\').value),\n        offer: document.getElementById(\'repOffer\').value\n      };\n      await fetchJSON(\'/api/report\', {\n        method: \'POST\',\n        headers: { \'Content-Type\': \'application/json\' },\n        body: JSON.stringify(payload)\n      });\n      document.getElementById(\'reportForm\').reset();\n      document.getElementById(\'reportModal\').classList.add(\'hidden\');\n      showToast(\'已提交報價並即時更新！\');\n      await loadProducts();\n    });\n\n    document.addEventListener(\'click\', e => {\n      const tStore = e.target.closest(\'[data-toggle-store]\');\n      if (tStore) {\n        const c = tStore.dataset.toggleStore;\n        if (appState.singleMode) {\n          appState.selectedStores = new Set([c]);\n        } else {\n          appState.selectedStores.has(c) ? appState.selectedStores.delete(c) : appState.selectedStores.add(c);\n        }\n        renderStoreChips();\n        loadProducts();\n        return;\n      }\n      const oStore = e.target.closest(\'[data-only-store]\');\n      if (oStore) {\n        appState.selectedStores = new Set([oStore.dataset.onlyStore]);\n        renderStoreChips();\n        loadProducts();\n        return;\n      }\n      const oGo = e.target.closest(\'[data-only-store-go]\');\n      if (oGo) {\n        appState.selectedStores = new Set([oGo.dataset.onlyStoreGo]);\n        renderStoreChips();\n        switchTab(\'compare\');\n        loadProducts();\n        return;\n      }\n      const cat = e.target.closest(\'[data-cat]\');\n      if (cat) {\n        appState.activeCategory = cat.dataset.cat;\n        renderCategories();\n        loadProducts();\n        return;\n      }\n      const addB = e.target.closest(\'[data-add-basket]\');\n      if (addB) {\n        const code = addB.dataset.addBasket;\n        const item = appState.products.find(p => p.code === code);\n        if (item) {\n          appState.basket[code] = { item, qty: (appState.basket[code]?.qty || 0) + 1 };\n          renderProducts();\n          renderBasket();\n          showToast(\'已加入格價籃\');\n        }\n        return;\n      }\n      const remB = e.target.closest(\'[data-remove-basket]\');\n      if (remB) {\n        delete appState.basket[remB.dataset.removeBasket];\n        renderBasket();\n        renderProducts();\n      }\n    });\n\n    // Live Server-Sent Events (SSE) subscription\n    function connectSSE() {\n      try {\n        const es = new EventSource(\'/api/stream\');\n        es.addEventListener(\'price_changes\', () => {\n          showToast(\'偵測到最新變價，已自動更新！\');\n          loadProducts();\n          loadChanges();\n        });\n        es.addEventListener(\'user_report\', () => {\n          loadProducts();\n          loadChanges();\n        });\n      } catch (e) {}\n    }\n\n    // Register PWA Service Worker for Mobile Home Screen install\n    if (\'serviceWorker\' in navigator) {\n      navigator.serviceWorker.register(\'/sw.js\').catch(() => {});\n    }\n\n    loadInitial();\n    connectSSE();\n  </script>\n</body>\n</html>\n'
MANIFEST_JSON = '{\n  "name": "港超市格價王",\n  "short_name": "超市格價王",\n  "description": "接駁香港消委會格價資訊通真實數據，實時追蹤超市變價、自動選最平及顯示分店位置。",\n  "start_url": "/",\n  "display": "standalone",\n  "background_color": "#f8fafc",\n  "theme_color": "#059669",\n  "orientation": "portrait",\n  "icons": [\n    {\n      "src": "/static/icon.svg",\n      "sizes": "any",\n      "type": "image/svg+xml",\n      "purpose": "any maskable"\n    }\n  ]\n}\n'
SW_JS = "const CACHE_NAME = 'hk-price-watch-v1';\nconst ASSETS = ['/', '/manifest.json', '/static/icon.svg'];\n\nself.addEventListener('install', event => {\n  event.waitUntil(caches.open(CACHE_NAME).then(cache => cache.addAll(ASSETS)));\n  self.skipWaiting();\n});\n\nself.addEventListener('activate', event => {\n  event.waitUntil(self.clients.claim());\n});\n\nself.addEventListener('fetch', event => {\n  if (event.request.url.includes('/api/')) {\n    return; // Always fetch live API data from network\n  }\n  event.respondWith(\n    fetch(event.request).catch(() => caches.match(event.request))\n  );\n});\n"
ICON_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 512 512">\n  <rect width="512" height="512" rx="112" fill="#059669"/>\n  <path d="M132 164h28l34 154h164l28-112H180" fill="none" stroke="#ffffff" stroke-width="30" stroke-linecap="round" stroke-linejoin="round"/>\n  <circle cx="216" cy="376" r="24" fill="#ffffff"/>\n  <circle cx="336" cy="376" r="24" fill="#ffffff"/>\n  <circle cx="372" cy="140" r="44" fill="#fbbf24"/>\n  <text x="372" y="156" text-anchor="middle" font-family="sans-serif" font-size="44" font-weight="bold" fill="#0f172a">$</text>\n</svg>\n'

# =============================================================================
# 5. FASTAPI APPLICATION & LIVE SSE STREAM
# =============================================================================
SSE_SUBSCRIBERS: list[asyncio.Queue] = []


async def broadcast_event(event_type: str, payload: dict) -> None:
    msg = f"event: {event_type}\ndata: {json.dumps(payload, ensure_ascii=False)}\n\n"
    dead: list[asyncio.Queue] = []
    for q in SSE_SUBSCRIBERS:
        try:
            q.put_nowait(msg)
        except Exception:
            dead.append(q)
    for q in dead:
        if q in SSE_SUBSCRIBERS:
            SSE_SUBSCRIBERS.remove(q)


async def sync_official_data() -> dict:
    items = await fetch_official_pricewatch()
    result = upsert_products_and_detect_changes(items, source="official")
    if result["changes"]:
        await broadcast_event("price_changes", {"changes": result["changes"][:20], "synced_at": result["synced_at"]})
    else:
        await broadcast_event("synced", {"synced": result["synced"], "synced_at": result["synced_at"]})
    return result


async def periodic_sync_loop() -> None:
    while True:
        try:
            await sync_official_data()
        except Exception as exc:
            print(f"[sync warning] Failed to fetch Consumer Council data: {exc}")
        await asyncio.sleep(1800)


_SYNC_LOCK = asyncio.Lock()


async def ensure_data_loaded() -> None:
    """Serverless-safe lazy sync: ensures DB has live Consumer Council data even on cold starts."""
    init_db()
    with get_conn() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
        row = conn.execute("SELECT value FROM sync_meta WHERE key = 'last_sync'").fetchone()
    stale = True
    if count > 0 and row:
        try:
            last_dt = datetime.fromisoformat(row["value"])
            age = (datetime.now(timezone.utc) - last_dt).total_seconds()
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
    task = None
    if not os.environ.get("VERCEL"):
        task = asyncio.create_task(periodic_sync_loop())
    try:
        yield
    finally:
        if task:
            task.cancel()


app = FastAPI(title="港超市格價王 API", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


class PriceReportPayload(BaseModel):
    code: Optional[str] = None
    brand: str = Field("", max_length=80)
    name: str = Field(..., min_length=1, max_length=140)
    cat1: str = Field("街坊報價", max_length=60)
    supermarket_code: str = Field(..., min_length=2, max_length=30)
    price: float = Field(..., gt=0)
    offer: str = Field("", max_length=120)


@app.get("/api/health")
async def health():
    await ensure_data_loaded()
    with get_conn() as conn:
        meta = {r["key"]: r["value"] for r in conn.execute("SELECT key, value FROM sync_meta").fetchall()}
        total = conn.execute("SELECT COUNT(*) AS c FROM products").fetchone()["c"]
    return {"status": "ok", "source": OFFICIAL_JSON_URL, "products_in_db": total, "last_sync": meta.get("last_sync")}


@app.get("/api/stores")
def get_stores():
    return {"stores": list(STORES.values())}


@app.get("/api/categories")
async def get_categories():
    await ensure_data_loaded()
    with get_conn() as conn:
        rows = conn.execute("SELECT DISTINCT cat1 FROM products ORDER BY cat1").fetchall()
    return {"categories": [r["cat1"] for r in rows if r["cat1"]]}


@app.get("/api/products")
async def list_products(
    q: str = Query(""),
    stores: str = Query(""),
    cat1: str = Query(""),
    sort: str = Query("savings"),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
):
    await ensure_data_loaded()
    selected = {s.strip().upper() for s in stores.split(",") if s.strip()} if stores else set(STORES.keys())
    with get_conn() as conn:
        sql = "SELECT * FROM products WHERE 1=1"
        params: list = []
        if cat1:
            sql += " AND cat1 = ?"
            params.append(cat1)
        if q.strip():
            like = f"%{q.strip()}%"
            sql += " AND (name LIKE ? OR brand LIKE ? OR cat1 LIKE ? OR cat2 LIKE ?)"
            params.extend([like, like, like, like])
        rows = conn.execute(sql, params).fetchall()

    results = []
    for r in rows:
        all_prices: dict[str, float] = json.loads(r["prices_json"])
        all_offers: dict[str, str] = json.loads(r["offers_json"])
        filtered_prices = {k: v for k, v in all_prices.items() if k in selected}
        if not filtered_prices:
            continue
        sorted_entries = sorted(filtered_prices.items(), key=lambda kv: kv[1])
        cheapest_code, cheapest_price = sorted_entries[0]
        priciest_price = sorted_entries[-1][1]
        savings = round(priciest_price - cheapest_price, 2)
        savings_pct = round((savings / priciest_price) * 100) if priciest_price > 0 else 0
        results.append({
            "code": r["code"],
            "brand": r["brand"],
            "name": r["name"],
            "cat1": r["cat1"],
            "cat2": r["cat2"],
            "prices": filtered_prices,
            "offers": {k: v for k, v in all_offers.items() if k in selected},
            "cheapest": {"supermarketCode": cheapest_code, "price": cheapest_price},
            "savings": savings,
            "savingsPct": savings_pct,
            "updatedAt": r["updated_at"],
        })

    if sort == "cheapest":
        results.sort(key=lambda x: x["cheapest"]["price"])
    elif sort == "name":
        results.sort(key=lambda x: x["name"])
    else:
        results.sort(key=lambda x: (-x["savings"], x["cheapest"]["price"]))

    return {"total": len(results), "items": results[offset : offset + limit]}


@app.get("/api/changes")
def list_changes(limit: int = Query(30, ge=1, le=100)):
    with get_conn() as conn:
        rows = conn.execute("SELECT * FROM price_changes ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return {"changes": [dict(r) for r in rows]}


@app.post("/api/refresh")
async def manual_refresh():
    try:
        res = await sync_official_data()
        return {"ok": True, "synced": res["synced"], "new_changes": len(res["changes"]), "synced_at": res["synced_at"]}
    except Exception as exc:
        raise HTTPException(status_code=502, detail=f"無法連接消委會開放數據：{exc}")


@app.post("/api/report")
async def submit_user_report(payload: PriceReportPayload):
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
    await broadcast_event("user_report", {"item": item, "changes": res["changes"]})
    return {"ok": True, "code": code, "changes": res["changes"]}


@app.get("/api/stream")
async def price_stream():
    queue: asyncio.Queue = asyncio.Queue()
    SSE_SUBSCRIBERS.append(queue)

    async def event_generator():
        try:
            yield "event: connected\ndata: {}\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=25.0)
                    yield msg
                except asyncio.TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            if queue in SSE_SUBSCRIBERS:
                SSE_SUBSCRIBERS.remove(queue)

    return StreamingResponse(event_generator(), media_type="text/event-stream")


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
