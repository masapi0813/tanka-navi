"""バリューコマースの affiliate_id をAPIにどの形式で渡すと有効になるかを試す診断用スクリプト。
sid/pid は公開リンクにも含まれる値。Client ID は環境変数から読み、表示しない。"""
import json, os, time, urllib.parse, urllib.request

SID, PID = "3792763", "892780458"
CANDIDATES = {
    "referral_noscheme": f"//ck.jp.ap.valuecommerce.com/servlet/referral?sid={SID}&pid={PID}&vc_url=",
    "referral_https": f"https://ck.jp.ap.valuecommerce.com/servlet/referral?sid={SID}&pid={PID}&vc_url=",
    "sid_pid": f"sid={SID}&pid={PID}",
    "pid_only": PID,
    "sid_only": SID,
}
for label, aff in CANDIDATES.items():
    q = urllib.parse.urlencode({"appid": os.environ["YAHOO_APP_ID"], "query": "米 5kg", "results": "2",
                                "affiliate_type": "vc", "affiliate_id": aff})
    try:
        with urllib.request.urlopen("https://shopping.yahooapis.jp/ShoppingWebService/V3/itemSearch?" + q, timeout=30) as r:
            hits = json.load(r).get("hits", [])
        url = hits[0]["url"] if hits else "(no hits)"
    except Exception as e:
        url = f"(error {type(e).__name__}: {str(e)[:120]})"
    print(f"{label}: valuecommerce={'valuecommerce' in url} url={url[:200]}")
    time.sleep(1.5)
