"""
Fetches live Indian Mutual Fund/ETF NAVs (AMFI via api.mfapi.in) and
NSE Equity close/last prices (Yahoo Finance chart API) and writes prices.json
for StayVested on GitHub Pages. Falls back cleanly per-asset if any endpoint
is temporarily unreachable so existing values are never wiped.
"""
import json
import pathlib
import urllib.request
from datetime import datetime, timezone, timedelta

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT_FILE = ROOT / "prices.json"
IST = timezone(timedelta(hours=5, minutes=30))

MF_SCHEMES = {
    "h1": {"code": "122639", "name": "Parag Parikh Flexi Cap Fund (Direct)", "defaultUnits": 5735.0},
    "h2": {"code": "140084", "name": "Nippon India ETF Nifty 50 BeES", "defaultUnits": 853.0},
    "h5": {"code": "120503", "name": "Axis Long Term Equity ELSS (Lock-in)", "defaultUnits": 1260.0},
    "h_spare": {"code": "120684", "name": "ICICI Prudential Nifty Next 50 Index Fund", "defaultUnits": 4430.0},
}

NSE_STOCKS = {
    "h3": {"symbol": "HDFCBANK.NS", "name": "HDFC Bank Ltd. (Group-1)", "defaultUnits": 171},
    "h4": {"symbol": "INFY.NS", "name": "Infosys Ltd. (Group-1)", "defaultUnits": 91},
}


def fetch_json(url: str) -> dict:
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": "Mozilla/5.0 (compatible; StayVestedUpdater/1.0)",
            "Accept": "application/json",
        },
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fetch_mf_nav(code: str):
    data = fetch_json(f"https://api.mfapi.in/mf/{code}/latest")
    rows = data.get("data") or []
    if not rows:
        raise ValueError(f"No NAV rows for scheme {code}")
    latest = rows[0]
    return float(latest["nav"]), latest["date"], "AMFI / MFAPI"


def fetch_nse_price(symbol: str):
    data = fetch_json(f"https://query1.finance.yahoo.com/v8/finance/chart/{symbol}?interval=1d&range=2d")
    meta = data["chart"]["result"][0]["meta"]
    price = float(meta["regularMarketPrice"])
    ts = int(meta.get("regularMarketTime") or 0)
    dt_str = datetime.fromtimestamp(ts, IST).strftime("%d-%m-%Y %H:%M IST") if ts else datetime.now(IST).strftime("%d-%m-%Y %H:%M IST")
    return price, dt_str, "NSE / Yahoo Finance"


def main():
    existing = {}
    if OUT_FILE.exists():
        try:
            existing = json.loads(OUT_FILE.read_text(encoding="utf-8"))
        except Exception:
            existing = {}

    prev_assets = existing.get("assets", {})
    assets = {}

    for hid, cfg in MF_SCHEMES.items():
        prev = prev_assets.get(hid, {})
        units = float(prev.get("units", cfg["defaultUnits"]))
        try:
            nav, as_of, source = fetch_mf_nav(cfg["code"])
            assets[hid] = {
                "price": round(nav, 4),
                "units": units,
                "value": round(nav * units, 2),
                "asOf": as_of,
                "source": source,
                "live": True,
            }
            print(f"[OK] {hid} ({cfg['code']}): ₹{nav:.4f} x {units} = ₹{nav * units:,.2f} ({as_of})")
        except Exception as e:
            print(f"[WARN] {hid} failed ({e}); keeping previous/fallback")
            if prev:
                assets[hid] = prev

    for hid, cfg in NSE_STOCKS.items():
        prev = prev_assets.get(hid, {})
        units = float(prev.get("units", cfg["defaultUnits"]))
        try:
            price, as_of, source = fetch_nse_price(cfg["symbol"])
            assets[hid] = {
                "price": round(price, 2),
                "units": units,
                "value": round(price * units, 2),
                "asOf": as_of,
                "source": source,
                "live": True,
            }
            print(f"[OK] {hid} ({cfg['symbol']}): ₹{price:.2f} x {units} = ₹{price * units:,.2f} ({as_of})")
        except Exception as e:
            print(f"[WARN] {hid} failed ({e}); keeping previous/fallback")
            if prev:
                assets[hid] = prev

    payload = {
        "updatedAtIso": datetime.now(IST).isoformat(timespec="seconds"),
        "updatedAtLabel": datetime.now(IST).strftime("%d %b %Y, %I:%M %p IST"),
        "assets": assets,
    }
    OUT_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Wrote {OUT_FILE} ({len(assets)} live assets)")


if __name__ == "__main__":
    main()
