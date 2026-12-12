"""楽天市場 商品検索API から商品を取得し、単価ランキングを data/ に保存する。

必要な環境変数（GitHub の Secrets に登録する）:
  RAKUTEN_APP_ID       楽天ウェブサービスのアプリID（applicationId）
  RAKUTEN_ACCESS_KEY   楽天ウェブサービスのアクセスキー（accessKey）
  RAKUTEN_AFFILIATE_ID 楽天アフィリエイトID（affiliateId）。あると affiliateUrl が返る
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from unitparse import parse_total

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = os.environ.get(
    "RAKUTEN_ENDPOINT",
    "https://openapi.rakuten.co.jp/ichibams/api/IchibaItem/Search/20220601",
)
JST = dt.timezone(dt.timedelta(hours=9))
REQUEST_INTERVAL = 1.2  # 秒。APIの利用規約上、連続アクセスは控えめに
RANK_SIZE = 30


def api_search(keyword: str, page: int, sort: str) -> list[dict]:
    params = {
        "applicationId": os.environ["RAKUTEN_APP_ID"],
        "accessKey": os.environ["RAKUTEN_ACCESS_KEY"],
        "format": "json",
        "formatVersion": "2",
        "keyword": keyword,
        "hits": "30",
        "page": str(page),
        "sort": sort,
        "availability": "1",
        "imageFlag": "1",
    }
    aff = os.environ.get("RAKUTEN_AFFILIATE_ID")
    if aff:
        params["affiliateId"] = aff
    url = ENDPOINT + "?" + urllib.parse.urlencode(params)
    req = urllib.request.Request(url, headers={"User-Agent": "tanka-navi/1.0"})
    for attempt in range(3):
        try:
            with urllib.request.urlopen(req, timeout=30) as r:
                body = json.load(r)
            return body.get("Items", [])
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", "replace")[:300]
            if e.code == 429 and attempt < 2:
                time.sleep(5 * (attempt + 1))
                continue
            if e.code == 404:  # 該当なし
                return []
            raise RuntimeError(f"API error {e.code}: {detail}") from None
    return []


def _image(item: dict) -> str:
    imgs = item.get("mediumImageUrls") or []
    if not imgs:
        return ""
    first = imgs[0]
    url = first.get("imageUrl", "") if isinstance(first, dict) else str(first)
    return url.replace("?_ex=128x128", "?_ex=200x200")


def build_ranking(cat: dict, raw_items: list[dict]) -> tuple[list[dict], dict]:
    seen = set()
    ranked = []
    stats = {"fetched": len(raw_items), "ng": 0, "unparsed": 0, "postage": 0, "out_of_range": 0}
    for it in raw_items:
        code = it.get("itemCode")
        if not code or code in seen:
            continue
        seen.add(code)
        name = it.get("itemName", "")
        if any(w in name for w in cat["ng_words"]):
            stats["ng"] += 1
            continue
        # 送料別の商品は実際の単価が分からないので除外
        if it.get("postageFlag") != 0:
            stats["postage"] += 1
            continue
        total = parse_total(name, cat["unit"])
        if total is None:
            stats["unparsed"] += 1
            continue
        if not (cat["min_total"] <= total <= cat["max_total"]):
            stats["out_of_range"] += 1
            continue
        price = int(it.get("itemPrice", 0))
        if price <= 0:
            continue
        unit_price = price / (total / 1000.0)  # 円/kg または 円/L
        ranked.append(
            {
                "code": code,
                "name": name,
                "shop": it.get("shopName", ""),
                "price": price,
                "total": total,
                "unit_price": round(unit_price, 1),
                "url": it.get("affiliateUrl") or it.get("itemUrl"),
                "image": _image(it),
                "review_avg": float(it.get("reviewAverage") or 0),
                "review_count": int(it.get("reviewCount") or 0),
                "point_rate": int(it.get("pointRate") or 1),
            }
        )
    ranked.sort(key=lambda x: (x["unit_price"], -x["review_count"]))
    return ranked[:RANK_SIZE], stats


def main() -> int:
    for var in ("RAKUTEN_APP_ID", "RAKUTEN_ACCESS_KEY"):
        if not os.environ.get(var):
            # キー登録前でもサイトの枠組みは公開できるよう、失敗扱いにしない
            print(f"::warning::{var} が未設定のため、商品の取得をスキップしました")
            return 0
    config = json.loads((ROOT / "config/categories.json").read_text(encoding="utf-8"))
    now = dt.datetime.now(JST)
    out_dir = ROOT / "data/items"
    out_dir.mkdir(parents=True, exist_ok=True)
    history_path = ROOT / "data/history.json"
    history = json.loads(history_path.read_text(encoding="utf-8")) if history_path.exists() else {}
    today = now.strftime("%Y-%m-%d")

    for cat in config["categories"]:
        raw: list[dict] = []
        for kw in cat["keywords"]:
            for sort, page in (("standard", 1), ("standard", 2), ("-reviewCount", 1)):
                try:
                    raw += api_search(kw, page, sort)
                except RuntimeError as e:
                    print(f"[{cat['slug']}] {kw} p{page}: {e}", file=sys.stderr)
                time.sleep(REQUEST_INTERVAL)
        ranked, stats = build_ranking(cat, raw)
        print(f"[{cat['slug']}] {stats} -> ranked {len(ranked)}")
        if not ranked:
            print(f"[{cat['slug']}] 0件のため前回データを維持します", file=sys.stderr)
            continue
        (out_dir / f"{cat['slug']}.json").write_text(
            json.dumps({"updated": now.isoformat(), "items": ranked}, ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        history.setdefault(cat["slug"], {})[today] = ranked[0]["unit_price"]

    history_path.write_text(json.dumps(history, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
