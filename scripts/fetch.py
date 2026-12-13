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

from unitparse import normalize, parse_total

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
    headers = {"User-Agent": "tanka-navi/1.0"}
    # 2026年の仕様変更で、アプリに登録したサイトのURLを Referer で送る必要があるとされる
    site = os.environ.get("SITE_URL", "").rstrip("/")
    if site:
        headers["Referer"] = site + "/"
        headers["Origin"] = urllib.parse.urlsplit(site).scheme + "://" + urllib.parse.urlsplit(site).netloc
    req = urllib.request.Request(url, headers=headers)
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
            stats.setdefault("unparsed_samples", [])
            if len(stats["unparsed_samples"]) < 15:
                stats["unparsed_samples"].append(name[:120])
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
    return ranked, stats


def select_sub(items: list[dict], sub: dict) -> list[dict]:
    """サブページの条件（含む語・除外語・総量）で絞り込む。"""
    out = []
    for it in items:
        name = normalize(it["name"])
        if sub.get("include") and not any(normalize(w) in name for w in sub["include"]):
            continue
        if sub.get("exclude") and any(normalize(w) in name for w in sub["exclude"]):
            continue
        if "total" in sub and abs(it["total"] - sub["total"]) > 1e-6:
            continue
        if "min_total" in sub and it["total"] < sub["min_total"]:
            continue
        out.append(it)
    return out[:RANK_SIZE]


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

    stats_path = ROOT / "data/stats.json"
    all_stats = json.loads(stats_path.read_text(encoding="utf-8")) if stats_path.exists() else {}
    day_stats = {}

    def search(kw: str, combos) -> list[dict]:
        got: list[dict] = []
        for sort, page in combos:
            try:
                got += api_search(kw, page, sort)
            except RuntimeError as e:
                print(f"{kw} p{page}: {e}", file=sys.stderr)
            time.sleep(REQUEST_INTERVAL)
        return got

    for cat in config["categories"]:
        raw: list[dict] = []
        for kw in cat["keywords"]:
            raw += search(kw, (("standard", 1), ("standard", 2), ("-reviewCount", 1)))
        for sub in cat.get("subpages", []):
            raw += search(sub["keyword"], (("standard", 1), ("-reviewCount", 1)))
        ranked, stats = build_ranking(cat, raw)
        subs = {sub["slug"]: select_sub(ranked, sub) for sub in cat.get("subpages", [])}
        stats["ranked"] = len(ranked)
        stats["subpages"] = {k: len(v) for k, v in subs.items()}
        day_stats[cat["slug"]] = stats
        print(f"[{cat['slug']}] fetched={stats['fetched']} ranked={len(ranked)} unparsed={stats['unparsed']} subs={stats['subpages']}")
        if not ranked:
            print(f"[{cat['slug']}] 0件のため前回データを維持します", file=sys.stderr)
            continue
        (out_dir / f"{cat['slug']}.json").write_text(
            json.dumps(
                {"updated": now.isoformat(), "pool_size": len(ranked), "items": ranked[:RANK_SIZE],
                 "all_unit_prices": [x["unit_price"] for x in ranked], "sub": subs},
                ensure_ascii=False, indent=1),
            encoding="utf-8",
        )
        history.setdefault(cat["slug"], {})[today] = ranked[0]["unit_price"]
        for k, v in subs.items():
            if v:
                history.setdefault(f"{cat['slug']}/{k}", {})[today] = v[0]["unit_price"]

    all_stats[today] = day_stats
    for old in sorted(all_stats)[:-60]:
        del all_stats[old]
    stats_path.write_text(json.dumps(all_stats, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    history_path.write_text(json.dumps(history, ensure_ascii=False, indent=1, sort_keys=True), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
