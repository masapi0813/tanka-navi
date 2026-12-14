"""商品名から総容量（g または ml）を読み取る。

読み取りに自信がない商品は None を返し、ランキングから外す。
誤った単価を載せるより、載せないほうが安全という方針。
"""
from __future__ import annotations

import re
import unicodedata

_UNIT_FACTORS = {
    "kg": ("weight", 1000.0),
    "キロ": ("weight", 1000.0),
    "g": ("weight", 1.0),
    "グラム": ("weight", 1.0),
    "l": ("volume", 1000.0),
    "リットル": ("volume", 1000.0),
    "ℓ": ("volume", 1000.0),
    "ml": ("volume", 1.0),
    "cc": ("volume", 1.0),
}

_COUNTERS = r"(?:本|袋|個|缶|箱|パック|ケース|セット|入り?|p|pc|pcs|コ)"
_NUM = r"(\d+(?:\.\d+)?)"
_UNIT = r"(kg|キロ|ml|cc|l|ℓ|g|グラム|リットル)"
# 容量の直後に続く「×24本」「x2袋」を任意回数
_MULT = rf"(?:\s*[×x\*]\s*(\d+)\s*{_COUNTERS}?)"
_SIZE_RE = re.compile(rf"{_NUM}\s*{_UNIT}(?![a-wyz])((?:{_MULT})*)")
_MULT_RE = re.compile(rf"[×x\*]\s*(\d+)")
_TOTAL_RE = re.compile(rf"(?:計|合計|総量|総重量|総容量)\s*[:：]?\s*{_NUM}\s*{_UNIT}(?![a-wyz])")
# 容量と離れた位置にある「24本入」「2袋セット」
_COUNT_RE = re.compile(r"(\d+)\s*(?:本|袋|缶|個|パック|ケース|箱)\s*(?:入り?|セット|組)?")


def normalize(text: str) -> str:
    t = unicodedata.normalize("NFKC", text).lower()
    t = t.replace("✕", "×").replace("✖", "×").replace("ｘ", "x")
    t = t.replace(",", "")
    # 「1・5kg」のように「・」を小数点として使う書き方
    t = re.sub(r"(\d)・(\d)", r"\1.\2", t)
    # 「お一人様2袋限り」「3個まで」などの購入制限は数量ではないので消す
    t = re.sub(r"(お一人様|おひとり様|お1人様|1人|一人)\s*\d+\s*\S{0,3}?\s*(限り|まで)", " ", t)
    t = re.sub(r"\d+\s*(個|点|袋|本|セット|ケース)\s*(限り|まで)", " ", t)
    return t


def _to_base(num: str, unit: str) -> tuple[str, float]:
    kind, factor = _UNIT_FACTORS[unit]
    return kind, float(num) * factor


def _resolve_counts(counts: set[int]) -> int | None:
    """商品名に出てくる個数が矛盾しないときだけ、総個数を返す。
    例: {48, 24, 2}（48本 = 24本×2ケース）→ 48、{10, 1}（1ケース10本）→ 10、{6, 10} → 判断できない"""
    c = set(counts)
    if len(c) > 1:
        c.discard(1)  # 「1ケース」「1袋」は数に影響しない
    if len(c) == 1:
        return c.pop()
    top = max(c)
    rest = sorted(c - {top})
    for i, a in enumerate(rest):
        for b in rest[i + 1:]:
            if a * b == top:
                return top
    return None


def parse_total(name: str, kind: str) -> float | None:
    """商品名から総量を返す（weight→g, volume→ml）。読み取れなければ None。"""
    t = normalize(name)

    # 1) 「計10kg」のように合計が明記されていれば最優先
    totals = set()
    for m in _TOTAL_RE.finditer(t):
        k, v = _to_base(m.group(1), m.group(2))
        if k == kind:
            totals.add(round(v, 3))
    if len(totals) == 1:
        return totals.pop()
    if len(totals) > 1:
        return None

    # 2) 容量トークン（直後の掛け算込み）を集める
    candidates = []  # (total, has_multiplier, raw_size)
    for m in _SIZE_RE.finditer(t):
        k, v = _to_base(m.group(1), m.group(2))
        if k != kind or v <= 0:
            continue
        mult = 1
        tail = m.group(3) or ""
        for mm in _MULT_RE.finditer(tail):
            mult *= int(mm.group(1))
        candidates.append((round(v * mult, 3), mult > 1, round(v, 3)))

    if not candidates:
        return None

    explicit = {c[0] for c in candidates if c[1]}
    if len(explicit) == 1:
        total = explicit.pop()
        # 掛け算付きの値より大きい単独表記があれば矛盾の可能性 → 不採用
        others = {c[0] for c in candidates if not c[1]}
        if any(o > total for o in others):
            return None
        return total
    if len(explicit) > 1:
        return None

    sizes = {c[0] for c in candidates}
    if len(sizes) == 1:
        size = sizes.pop()
        # 3) 離れた位置の「24本入」などを1つだけ見つけたら掛ける
        counts = {int(m.group(1)) for m in _COUNT_RE.finditer(t)}
        counts.discard(0)
        if not counts:
            return size
        n = _resolve_counts(counts)
        if n is None:
            return None
        return round(size * n, 3) if n <= 200 else None

    # 4) 「15kg … 5kg 3袋」のように、総量と内訳が離れて書かれている場合。
    #    サイズが2種類で、離れた個数が1つだけあり、小さいサイズ×個数＝大きいサイズなら総量とみなす
    if len(sizes) == 2:
        small, big = sorted(sizes)
        counts = {int(m.group(1)) for m in _COUNT_RE.finditer(t)}
        if len(counts) == 1 and abs(small * counts.pop() - big) < 1e-6:
            return big
    # 5) それ以外（「選べる」など）→ 判断できないので不採用
    return None
