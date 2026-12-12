"""data/ の JSON から静的サイトを site/ に生成する（標準ライブラリのみ）。"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site"
JST = dt.timezone(dt.timedelta(hours=9))
UNIT_LABEL = {"weight": ("kg", "1kgあたり"), "volume": ("L", "1Lあたり")}

e = html.escape


def fmt_total(total: float, unit: str) -> str:
    if unit == "weight":
        return f"{total / 1000:g}kg" if total >= 1000 else f"{total:g}g"
    return f"{total / 1000:g}L" if total >= 1000 else f"{total:g}ml"


def stars(avg: float, count: int) -> str:
    if count == 0:
        return '<span class="muted">レビューなし</span>'
    return f'★{avg:.2f} <span class="muted">({count:,}件)</span>'


def sparkline(series: dict[str, float]) -> str:
    """最安単価の推移を小さな折れ線で描く。"""
    pts = sorted(series.items())[-60:]
    if len(pts) < 2:
        return '<p class="muted">価格推移は、データが2日分以上たまると表示されます。</p>'
    w, h, pad = 600, 140, 24
    vals = [v for _, v in pts]
    lo, hi = min(vals), max(vals)
    span = (hi - lo) or 1
    xy = [
        (pad + i * (w - 2 * pad) / (len(pts) - 1), h - pad - (v - lo) * (h - 2 * pad) / span)
        for i, (_, v) in enumerate(pts)
    ]
    path = " ".join(f"{'M' if i == 0 else 'L'}{x:.1f},{y:.1f}" for i, (x, y) in enumerate(xy))
    lx, ly = xy[-1]
    return (
        f'<svg class="spark" viewBox="0 0 {w} {h}" role="img" '
        f'aria-label="最安単価の推移 {e(pts[0][0])}〜{e(pts[-1][0])}">'
        f'<path d="{path}" fill="none" stroke="currentColor" stroke-width="2"/>'
        f'<circle cx="{lx:.1f}" cy="{ly:.1f}" r="4" fill="currentColor"/>'
        f'<text x="{pad}" y="14" class="ax">最高 {hi:,.0f}円</text>'
        f'<text x="{pad}" y="{h - 4}" class="ax">最安 {lo:,.0f}円</text>'
        f'<text x="{w - pad}" y="{h - 4}" text-anchor="end" class="ax">{e(pts[-1][0])}</text>'
        "</svg>"
    )


def layout(site: dict, title: str, body: str, path: str, description: str) -> str:
    base = site["base_url"].rstrip("/")
    canonical = f'<link rel="canonical" href="{e(base + path)}">' if base else ""
    rel = "../" * path.strip("/").count("/") + ("../" if path.strip("/") else "")
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
{canonical}
<link rel="stylesheet" href="{rel}style.css">
</head>
<body>
<header class="site-header">
  <a class="logo" href="{rel or './'}">{e(site['name'])}</a>
  <span class="tagline">{e(site['tagline'])}</span>
</header>
<p class="pr-note">【PR】当サイトは楽天アフィリエイトを利用しており、リンク経由で商品が購入されると運営者に報酬が支払われます。</p>
<main>
{body}
</main>
<footer class="site-footer">
  <p>価格・在庫・ポイント倍率は更新時点のものです。購入前に必ず販売ページでご確認ください。</p>
  <p><a href="{rel}about/">運営者情報・免責事項</a> ／ <a href="{rel}privacy/">プライバシーポリシー</a></p>
  <p class="credit"><a href="https://webservice.rakuten.co.jp/" target="_blank" rel="noopener">Supported by Rakuten Developers</a></p>
</footer>
</body>
</html>
"""


def item_rows(items: list[dict], unit: str) -> str:
    u, _ = UNIT_LABEL[unit]
    rows = []
    for i, it in enumerate(items, 1):
        img = (
            f'<img src="{e(it["image"])}" alt="" loading="lazy" width="100" height="100">'
            if it["image"]
            else ""
        )
        rows.append(
            f"""<li class="item">
  <div class="rank">{i}</div>
  <div class="thumb">{img}</div>
  <div class="info">
    <a class="name" href="{e(it['url'])}" target="_blank" rel="nofollow sponsored noopener">{e(it['name'][:90])}</a>
    <div class="shop muted">{e(it['shop'])}</div>
    <div class="meta">{stars(it['review_avg'], it['review_count'])}
      {'<span class="pt">ポイント' + str(it['point_rate']) + '倍</span>' if it['point_rate'] > 1 else ''}</div>
  </div>
  <div class="price">
    <div class="unit"><strong>{it['unit_price']:,.0f}円</strong><span>/{u}</span></div>
    <div class="muted">{it['price']:,}円 ・ {fmt_total(it['total'], unit)}</div>
    <a class="btn" href="{e(it['url'])}" target="_blank" rel="nofollow sponsored noopener">楽天で見る</a>
  </div>
</li>"""
        )
    return "\n".join(rows)


def load(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def main() -> None:
    config = load(ROOT / "config/categories.json", {})
    site = dict(config["site"])
    site["base_url"] = os.environ.get("SITE_URL", site.get("base_url", ""))
    history = load(ROOT / "data/history.json", {})

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    shutil.copy(ROOT / "static/style.css", OUT / "style.css")
    (OUT / ".nojekyll").write_text("")

    cards = []
    pages = ["/"]
    for cat in config["categories"]:
        data = load(ROOT / f"data/items/{cat['slug']}.json", {"updated": None, "items": []})
        items = data["items"]
        u, per = UNIT_LABEL[cat["unit"]]
        updated = (
            dt.datetime.fromisoformat(data["updated"]).astimezone(JST).strftime("%Y年%m月%d日 %H:%M")
            if data["updated"]
            else None
        )
        path = f"/{cat['slug']}/"
        pages.append(path)
        title = f"{cat['name']}の{per}価格ランキング【毎日更新】| {site['name']}"
        if items:
            listing = f'<ol class="items">{item_rows(items, cat["unit"])}</ol>'
        else:
            listing = '<p class="empty">データを準備中です。次回の自動更新をお待ちください。</p>'
        body = f"""
<nav class="crumb"><a href="../">トップ</a> › {e(cat['name'])}</nav>
<h1>{e(cat['name'])}の{per}価格ランキング</h1>
<p class="updated">{'最終更新: ' + updated + '（毎日自動更新）' if updated else ''}</p>
<p>楽天市場で販売中の{e(cat['name'])}を、<strong>送料込みの商品</strong>に絞って{per}の価格が安い順に並べています。
商品名から容量を自動で読み取って計算しているため、容量を判別できない商品や「選べる」タイプの商品は対象外です。</p>
<section class="trend"><h2>最安単価の推移</h2>{sparkline(history.get(cat['slug'], {}))}</section>
<section><h2>ランキング</h2>{listing}</section>
<section class="guide"><h2>{e(cat['name'])}の選び方</h2><p>{e(cat['guide'])}</p></section>
"""
        out = OUT / cat["slug"]
        out.mkdir()
        desc = f"楽天市場の{cat['name']}を{per}の価格で比較。送料込みの商品を単価の安い順に毎日自動更新。"
        (out / "index.html").write_text(layout(site, title, body, path, desc), encoding="utf-8")

        top = items[0] if items else None
        best = (
            f'<p class="best">最安 <strong>{top["unit_price"]:,.0f}円</strong>/{u}</p>'
            f'<p class="muted small">{e(top["name"][:40])}…</p>'
            if top
            else '<p class="muted">準備中</p>'
        )
        cards.append(
            f'<a class="card" href="{cat["slug"]}/"><h2>{e(cat["name"])}</h2>{best}<span class="more">ランキングを見る →</span></a>'
        )

    index_body = f"""
<section class="hero">
  <h1>{e(site['name'])}</h1>
  <p>同じ商品でも、容量やセット数が違うと本当に安いのはどれか分かりにくいもの。
  {e(site['name'])}は楽天市場の商品を<strong>1kgあたり・1Lあたりの価格</strong>に換算し、送料込みの商品だけで毎日ランキングにしています。</p>
</section>
<div class="cards">{''.join(cards)}</div>
"""
    (OUT / "index.html").write_text(
        layout(site, f"{site['name']}｜{site['tagline']}", index_body, "/", site["tagline"]),
        encoding="utf-8",
    )

    static_pages = {
        "about": (
            "運営者情報・免責事項",
            f"""<h1>運営者情報・免責事項</h1>
<h2>このサイトについて</h2>
<p>{e(site['name'])}は、楽天市場の商品を単価（1kgあたり・1Lあたり）で比較するサイトです。商品情報は楽天ウェブサービスの公式APIから取得し、毎日自動で更新しています。</p>
<h2>広告について</h2>
<p>当サイトは楽天アフィリエイトに参加しています。商品リンクから購入された場合、運営者が報酬を受け取ることがあります。ランキングの順位は単価の計算結果だけで決まり、報酬の額によって変わることはありません。</p>
<h2>免責事項</h2>
<p>単価は商品名から容量を自動で読み取って計算しているため、誤りが含まれる可能性があります。価格・在庫・送料・ポイント倍率は更新時点の情報です。購入前に必ず販売ページで内容をご確認ください。当サイトの情報を利用したことで生じた損害について、運営者は責任を負いかねます。</p>""",
        ),
        "privacy": (
            "プライバシーポリシー",
            """<h1>プライバシーポリシー</h1>
<p>当サイトは楽天アフィリエイトを利用しています。リンクをクリックすると、楽天グループ株式会社によってCookieなどが使用され、購入の計測が行われることがあります。詳しくは楽天グループ株式会社のプライバシーポリシーをご確認ください。</p>
<p>当サイト自体は、お問い合わせなどで個人情報を収集していません。</p>""",
        ),
    }
    for slug, (title, body) in static_pages.items():
        out = OUT / slug
        out.mkdir()
        path = f"/{slug}/"
        pages.append(path)
        (out / "index.html").write_text(
            layout(site, f"{title}｜{site['name']}", body, path, title), encoding="utf-8"
        )

    base = site["base_url"].rstrip("/")
    if base:
        urls = "".join(f"<url><loc>{e(base + p)}</loc></url>" for p in pages)
        (OUT / "sitemap.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
            encoding="utf-8",
        )
        (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n")
    print(f"built {len(pages)} pages -> {OUT}")


if __name__ == "__main__":
    main()
