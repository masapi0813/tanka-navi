"""data/ の JSON から静的サイトを site/ に生成する（標準ライブラリのみ）。"""
from __future__ import annotations

import datetime as dt
import html
import json
import os
import shutil
import statistics
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "site"
JST = dt.timezone(dt.timedelta(hours=9))
UNIT_LABEL = {"weight": ("kg", "1kgあたり"), "volume": ("L", "1Lあたり")}
MIN_ITEMS_FOR_PAGE = 3
# 販売先ごとの表記。クレジットは各社の規定のHTMLを改変せずに使う
MARKETS = {
    "yahoo": {
        "name": "Yahoo!ショッピング",
        "button": "Yahoo!ショッピングで見る",
        "affiliate": "バリューコマースを通じたYahoo!ショッピングのアフィリエイト",
        "cookie_note": "リンクをクリックすると、バリューコマース株式会社およびLINEヤフー株式会社によってCookieなどが使用され、購入の計測が行われることがあります。詳しくは各社のプライバシーポリシーをご確認ください。",
        "api": "Yahoo!デベロッパーネットワークの公式API（商品検索）",
        "credit": (
            "<!-- Begin Yahoo! JAPAN Web Services Attribution Snippet -->\n"
            '<span style="margin:15px 15px 15px 15px"><a href="https://developer.yahoo.co.jp/sitemap/">Webサービス by Yahoo! JAPAN</a></span>\n'
            "<!-- End Yahoo! JAPAN Web Services Attribution Snippet -->"
        ),
    },
    "rakuten": {
        "name": "楽天市場",
        "button": "楽天で見る",
        "affiliate": "楽天アフィリエイト",
        "cookie_note": "リンクをクリックすると、楽天グループ株式会社によってCookieなどが使用され、購入の計測が行われることがあります。詳しくは楽天グループ株式会社のプライバシーポリシーをご確認ください。",
        "api": "楽天ウェブサービスの公式API",
        "credit": '<a href="https://webservice.rakuten.co.jp/" target="_blank" rel="noopener">Supported by Rakuten Developers</a>',
    },
}
NAV: list = []
M = MARKETS["yahoo"]  # main() で設定に合わせて差し替える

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


def trend_sentence(series: dict[str, float], u: str) -> str:
    pts = sorted(series.items())
    if len(pts) < 2:
        return ""
    today = pts[-1][1]
    week = [v for d, v in pts[-8:-1]]
    if not week:
        return ""
    ref = week[0]
    diff = today - ref
    if abs(diff) < 0.5:
        return f"最安単価は1週間前とほぼ同じ水準です。"
    word = "値下がり" if diff < 0 else "値上がり"
    return f"最安単価は{len(week)}日前と比べて{abs(diff):,.0f}円/{u}（{abs(diff) / ref * 100:.1f}%）{word}しています。"


def layout(site: dict, title: str, body: str, path: str, description: str, jsonld: list | None = None) -> str:
    base = site["base_url"].rstrip("/")
    depth = path.strip("/").count("/") + 1 if path.strip("/") else 0
    rel = "../" * depth
    canonical = f'<link rel="canonical" href="{e(base + path)}">' if base else ""
    og = (
        f'<meta property="og:type" content="website"><meta property="og:title" content="{e(title)}">'
        f'<meta property="og:description" content="{e(description)}"><meta property="og:site_name" content="{e(site["name"])}">'
        + (f'<meta property="og:url" content="{e(base + path)}">' if base else "")
        + '<meta name="twitter:card" content="summary">'
    )
    gsv = site.get("google_site_verification", "")
    verify = f'<meta name="google-site-verification" content="{e(gsv)}">' if gsv else ""
    ld = "".join(
        f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (jsonld or [])
    )
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(title)}</title>
<meta name="description" content="{e(description)}">
{canonical}
{verify}
{og}
<link rel="stylesheet" href="{rel}style.css">
{ld}
</head>
<body>
<header class="site-header">
  <a class="logo" href="{rel or './'}">{e(site['name'])}</a>
  <span class="tagline">{e(site['tagline'])}</span>
</header>
<p class="pr-note">【PR】当サイトは{M['affiliate']}を利用しており、リンク経由で商品が購入されると運営者に報酬が支払われます。</p>
<main>
{body}
</main>
<footer class="site-footer">
  <p>価格・在庫・ポイント倍率は更新時点のものです。購入前に必ず販売ページでご確認ください。</p>
  <nav class="foot-cats" aria-label="カテゴリ">{"".join(f'<a href="{rel}{slug}/">{e(name)}</a>' for name, slug in NAV)}</nav>
  <p><a href="{rel}sitemap/">サイトマップ</a> ／ <a href="{rel}about/">運営者情報・免責事項</a> ／ <a href="{rel}privacy/">プライバシーポリシー</a></p>
</footer>
<div class="credit">{M['credit']}</div>
</body>
</html>
"""


def item_rows(items: list[dict], unit: str, median: float | None = None) -> str:
    u, _ = UNIT_LABEL[unit]
    rows = []
    for i, it in enumerate(items, 1):
        img = (
            f'<img src="{e(it["image"])}" alt="{e(it["name"][:40])}" loading="lazy" width="100" height="100">'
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
    {badge(it['unit_price'], median)}
    <div class="muted">{it['price']:,}円 ・ {fmt_total(it['total'], unit)}</div>
    <a class="btn" href="{e(it['url'])}" target="_blank" rel="nofollow sponsored noopener">{M['button']}</a>
  </div>
</li>"""
        )
    return "\n".join(rows)


def badge(price: float, median: float | None) -> str:
    """カテゴリ全体の単価の中央値と比べた割合（データから計算した事実だけを表示）。"""
    if not median or price >= median:
        return ""
    return f'<div class="off">中央値より{(1 - price / median) * 100:.0f}%安い</div>'


def summary_sentence(label: str, items: list[dict], prices: list[float], unit: str) -> str:
    """データから毎日変わる要約文を作る（ページごとに固有の本文になる）。"""
    if not items:
        return ""
    u, per = UNIT_LABEL[unit]
    top = min(items, key=lambda x: x["unit_price"])
    s = (
        f"本日の{e(label)}の最安は<strong>{per}{top['unit_price']:,.0f}円</strong>"
        f"（{e(top['shop'])}・{fmt_total(top['total'], unit)} {top['price']:,}円）です。"
    )
    if len(prices) >= 5:
        med = statistics.median(prices)
        s += (
            f"比較した{len(prices)}商品の単価の中央値は{med:,.0f}円/{u}で、"
            f"最安の商品は中央値より{(1 - top['unit_price'] / med) * 100:.0f}%安くなっています。"
        )
    return f"<p class=\"summary\">{s}</p>"


def ld_itemlist(items: list[dict], base: str, path: str) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "ItemList",
        "url": base + path if base else path,
        "numberOfItems": len(items),
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": it["name"][:100], "url": it["url"]}
            for i, it in enumerate(items, 1)
        ],
    }


def ld_breadcrumb(crumbs: list[tuple[str, str]], base: str) -> dict:
    return {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i, "name": n, **({"item": base + p} if base else {})}
            for i, (n, p) in enumerate(crumbs, 1)
        ],
    }


def load(path: Path, default):
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else default


def fmt_updated(iso: str | None) -> str | None:
    if not iso:
        return None
    return dt.datetime.fromisoformat(iso).astimezone(JST).strftime("%Y年%m月%d日 %H:%M")


def main() -> None:
    config = load(ROOT / "config/categories.json", {})
    site = dict(config["site"])
    global M
    M = MARKETS[site.get("marketplace", "yahoo")]
    site["base_url"] = os.environ.get("SITE_URL", site.get("base_url", "")).rstrip("/")
    base = site["base_url"]
    history = load(ROOT / "data/history.json", {})

    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    shutil.copy(ROOT / "static/style.css", OUT / "style.css")
    (OUT / ".nojekyll").write_text("")

    def write(path: str, html_text: str) -> None:
        d = OUT / path.strip("/")
        d.mkdir(parents=True, exist_ok=True)
        (d / "index.html").write_text(html_text, encoding="utf-8")
        pages.append(path)

    cards = []
    pages: list[str] = []
    global NAV
    NAV = [(c["name"], c["slug"]) for c in config["categories"]]
    sitemap_groups = []
    pool_total = 0
    for cat in config["categories"]:
        data = load(ROOT / f"data/items/{cat['slug']}.json", {"updated": None, "items": [], "sub": {}})
        items = data["items"]
        u, per = UNIT_LABEL[cat["unit"]]
        updated = fmt_updated(data["updated"])
        updated_html = f'<p class="updated">最終更新: {updated}（毎日自動更新）</p>' if updated else ""
        cat_path = f"/{cat['slug']}/"

        # 条件別ページ（十分な商品数があるものだけ）
        median = statistics.median(data["all_unit_prices"]) if len(data.get("all_unit_prices", [])) >= 5 else None
        live_subs = [
            s for s in site.get("rankings", []) + cat.get("subpages", [])
            if len(data.get("sub", {}).get(s["slug"], [])) >= MIN_ITEMS_FOR_PAGE
        ]
        others = "".join(
            f'<a class="chip" href="{{up}}{c["slug"]}/">{e(c["name"])}</a>' for c in config["categories"] if c is not cat
        )
        related = f'<nav class="chips related" aria-label="ほかのカテゴリ"><span class="muted small">ほかのカテゴリ:</span>{others}</nav>' 

        def sub_nav(current: str | None) -> str:
            if not live_subs:
                return ""
            links = []
            for s in live_subs:
                label = f"{cat['name']} {s['name']}"
                href = f"{'../' if current else ''}{s['slug']}/"
                if s["slug"] == current:
                    links.append(f'<span class="chip on">{e(label)}</span>')
                else:
                    links.append(f'<a class="chip" href="{href}">{e(label)}</a>')
            all_link = (
                f'<a class="chip" href="../">{e(cat["name"])}すべて</a>' if current else
                f'<span class="chip on">{e(cat["name"])}すべて</span>'
            )
            return f'<nav class="chips" aria-label="条件で絞り込む">{all_link}{"".join(links)}</nav>'

        for s in live_subs:
            sitems = data["sub"][s["slug"]]
            label = f"{cat['name']} {s['name']}"
            path = f"{cat_path}{s['slug']}/"
            hist = history.get(f"{cat['slug']}/{s['slug']}", {})
            low = min(x["unit_price"] for x in sitems)
            heading = s.get("heading", "単価の安い順")
            if s.get("sort"):
                title = f"{label}ランキング（{per}の価格つき）【毎日更新】｜{site['name']}"
                h1 = f"{label}ランキング"
            else:
                title = f"{label}の{per}最安ランキング【毎日更新】｜{site['name']}"
                h1 = f"{label}の{per}価格ランキング"
            desc = (
                f"{M['name']}の{label}を{per}の価格つきで比較（{heading}）。この中の最安は{per}{low:,.0f}円。"
                f"送料無料の商品だけを毎日自動更新しています。"
            )
            note = f'<p>{e(s["note"])}</p>' if s.get("note") else ""
            body = f"""
<nav class="crumb"><a href="../../">トップ</a> › <a href="../">{e(cat['name'])}</a> › {e(s['name'])}</nav>
<h1>{e(h1)}</h1>
{updated_html}
{summary_sentence(label, sitems, [x['unit_price'] for x in sitems], cat['unit'])}
{note}
{sub_nav(s['slug'])}
<section><h2>{e(label)} {e(heading)}</h2><ol class="items">{item_rows(sitems, cat['unit'], median)}</ol></section>
<section class="trend"><h2>{e(label)}の最安単価の推移</h2><p>{trend_sentence(hist, u)}</p>{sparkline(hist)}</section>
<section class="guide"><h2>{e(cat['name'])}の選び方</h2><p>{e(cat['guide'])}</p></section>
<p class="method">※ 送料無料の商品のみを対象に、商品名から容量を読み取って{per}の価格を計算しています。容量が読み取れない商品や「選べる」商品は除外しています。「中央値より○%安い」は、{e(cat['name'])}全体で比較した商品の単価の中央値との比較です。</p>
{related.replace("{up}", "../../")}
"""
            jsonld = [
                ld_breadcrumb([("トップ", "/"), (cat["name"], cat_path), (s["name"], path)], base),
                ld_itemlist(sitems, base, path),
            ]
            write(path, layout(site, title, body, path, desc, jsonld))

        title = f"{cat['name']}の{per}価格ランキング【毎日更新】｜{site['name']}"
        hist = history.get(cat["slug"], {})
        if items:
            listing = f'<ol class="items">{item_rows(items, cat["unit"], median)}</ol>'
        else:
            listing = '<p class="empty">データを準備中です。次回の自動更新をお待ちください。</p>'
        body = f"""
<nav class="crumb"><a href="../">トップ</a> › {e(cat['name'])}</nav>
<h1>{e(cat['name'])}の{per}価格ランキング</h1>
{updated_html}
{summary_sentence(cat['name'], items, data.get('all_unit_prices', []), cat['unit'])}
{sub_nav(None)}
<section><h2>ランキング</h2>{listing}</section>
<section class="trend"><h2>最安単価の推移</h2><p>{trend_sentence(hist, u)}</p>{sparkline(hist)}</section>
<section class="guide"><h2>{e(cat['name'])}の選び方</h2><p>{e(cat['guide'])}</p></section>
<p class="method">{M['name']}で販売中の{e(cat['name'])}を、送料無料の商品に絞って{per}の価格が安い順に並べています。</p>
<p class="method">※ 商品名から容量を自動で読み取って計算しているため、容量を判別できない商品や「選べる」タイプの商品は対象外です。「中央値より○%安い」は、比較した全商品の単価の中央値との比較です。</p>
{related.replace("{up}", "../")}
"""
        desc = f"{M['name']}の{cat['name']}を{per}の価格で比較。送料無料の商品を単価の安い順に毎日自動更新。"
        jsonld = [ld_breadcrumb([("トップ", "/"), (cat["name"], cat_path)], base)]
        if items:
            jsonld.append(ld_itemlist(items, base, cat_path))
        write(cat_path, layout(site, title, body, cat_path, desc, jsonld))

        pool_total += data.get("pool_size", 0)
        sitemap_groups.append(
            f'<h2><a href="../{cat["slug"]}/">{e(cat["name"])}</a></h2><ul class="sitemap">'
            + "".join(f'<li><a href="../{cat["slug"]}/{x["slug"]}/">{e(cat["name"])} {e(x["name"])}</a></li>' for x in live_subs)
            + "</ul>"
        )
        top = items[0] if items else None
        best = (
            f'<a class="card-img" href="{cat["slug"]}/">'
            + (f'<img src="{e(top["image"])}" alt="" loading="lazy" width="96" height="96">' if top["image"] else "")
            + f'<span><span class="muted small">本日の単価No.1</span><br><strong class="best">{top["unit_price"]:,.0f}円</strong>/{u}'
            + (f'<br>{badge(top["unit_price"], median)}' if median else "")
            + f'</span></a><p class="muted small clamp">{e(top["name"][:60])}</p>'
            if top
            else '<p class="muted">準備中</p>'
        )
        sublinks = "".join(f'<li><a href="{cat["slug"]}/{s["slug"]}/">{e(s["name"])}</a></li>' for s in live_subs)
        cards.append(
            f'<div class="card"><h2><a href="{cat["slug"]}/">{e(cat["name"])}</a></h2>{best}'
            f'{"<ul class=sublinks>" + sublinks + "</ul>" if sublinks else ""}'
            f'<a class="more" href="{cat["slug"]}/">ランキングを見る →</a></div>'
        )

    index_body = f"""
<section class="hero">
  <h1>{e(site['name'])}</h1>
  <p>同じ商品でも、容量やセット数が違うと本当に安いのはどれか分かりにくいもの。
  {e(site['name'])}は{M['name']}の商品を<strong>1kgあたり・1Lあたりの価格</strong>に換算し、送料無料の商品だけで毎日ランキングにしています。</p>
</section>
{f'<p class="stat">{len(cards)}カテゴリ・送料無料の{pool_total:,}商品を毎日比較しています。</p>' if pool_total else ""}
<div class="cards">{''.join(cards)}</div>
<p class="more-links"><a href="sitemap/">すべてのランキング一覧（サイトマップ）→</a></p>
"""
    web = {"@context": "https://schema.org", "@type": "WebSite", "name": site["name"], **({"url": base + "/"} if base else {})}
    write("/", layout(site, f"{site['name']}｜{site['tagline']}", index_body, "/", site["tagline"], [web]))

    static_pages = {
        "about": (
            "運営者情報・免責事項",
            f"""<h1>運営者情報・免責事項</h1>
<h2>このサイトについて</h2>
<p>{e(site['name'])}は、{M['name']}の商品を単価（1kgあたり・1Lあたり）で比較するサイトです。商品情報は{M['api']}から取得し、毎日自動で更新しています。</p>
<h2>広告について</h2>
<p>当サイトは{M['affiliate']}に参加しています。商品リンクから購入された場合、運営者が報酬を受け取ることがあります。ランキングの順位は単価の計算結果だけで決まり、報酬の額によって変わることはありません。</p>
<h2>免責事項</h2>
<p>単価は商品名から容量を自動で読み取って計算しているため、誤りが含まれる可能性があります。価格・在庫・送料・ポイント倍率は更新時点の情報です。購入前に必ず販売ページで内容をご確認ください。当サイトの情報を利用したことで生じた損害について、運営者は責任を負いかねます。</p>""",
        ),
        "privacy": (
            "プライバシーポリシー",
            f"""<h1>プライバシーポリシー</h1>
<p>当サイトは{M['affiliate']}を利用しています。{M['cookie_note']}</p>
<p>当サイト自体は、お問い合わせなどで個人情報を収集していません。</p>""",
        ),
    }
    static_pages["sitemap"] = (
        "サイトマップ（ランキング一覧）",
        "<h1>サイトマップ（ランキング一覧）</h1>" + "".join(sitemap_groups)
        + '<h2>このサイトについて</h2><ul class="sitemap"><li><a href="../about/">運営者情報・免責事項</a></li>'
        '<li><a href="../privacy/">プライバシーポリシー</a></li></ul>',
    )
    for slug, (title, body) in static_pages.items():
        path = f"/{slug}/"
        write(path, layout(site, f"{title}｜{site['name']}", body, path, title))

    if base:
        today = dt.datetime.now(JST).strftime("%Y-%m-%d")
        urls = "".join(f"<url><loc>{e(base + p)}</loc><lastmod>{today}</lastmod></url>" for p in pages)
        (OUT / "sitemap.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
            encoding="utf-8",
        )
        (OUT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {base}/sitemap.xml\n")
    print(f"built {len(pages)} pages -> {OUT}")


if __name__ == "__main__":
    main()
