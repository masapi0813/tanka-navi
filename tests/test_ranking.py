import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from fetch import build_ranking, select_sub  # noqa: E402

CAT = {"unit": "weight", "ng_words": ["選べる"], "min_total": 2000, "max_total": 60000}


def item(code, name, price, postage=0, reviews=0):
    return {"itemCode": code, "itemName": name, "itemPrice": price, "postageFlag": postage,
            "itemUrl": f"https://example.invalid/{code}", "reviewCount": reviews,
            "reviewAverage": 4.5, "pointRate": 1, "shopName": "s", "mediumImageUrls": []}


def test_ranking_filters_and_sorts():
    raw = [
        item("a", "米 5kg", 4000),             # 800円/kg
        item("b", "米 10kg (5kg×2袋)", 7000),  # 700円/kg
        item("b", "米 10kg (5kg×2袋)", 7000),  # 重複
        item("c", "米 5kg", 3000, postage=1),  # 送料別 → 除外
        item("d", "選べる 米 5kg 10kg", 3000),  # NGワード
        item("e", "米 おいしい", 1000),         # 容量不明
        item("f", "米 1kg", 500),               # 範囲外
    ]
    ranked, stats = build_ranking(CAT, raw)
    assert [r["code"] for r in ranked] == ["b", "a"]
    assert ranked[0]["unit_price"] == 700.0
    assert {k: stats[k] for k in ("fetched", "ng", "unparsed", "postage", "out_of_range")} == \
        {"fetched": 7, "ng": 1, "unparsed": 1, "postage": 1, "out_of_range": 1}
    assert stats["unparsed_samples"] == ["米 おいしい"]


def test_select_sub():
    items = [
        {"name": "無洗米 10kg", "total": 10000},
        {"name": "コシヒカリ 5kg", "total": 5000},
        {"name": "ｺｼﾋｶﾘ 無洗米 5kg", "total": 5000},
    ]
    assert [i["name"] for i in select_sub(items, {"total": 10000})] == ["無洗米 10kg"]
    assert len(select_sub(items, {"include": ["コシヒカリ"]})) == 2  # 半角カナも一致
    assert len(select_sub(items, {"include": ["無洗米"], "exclude": ["10kg"]})) == 1
    assert len(select_sub(items, {"min_total": 6000})) == 1
