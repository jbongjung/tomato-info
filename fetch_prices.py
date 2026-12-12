import json
import os
import re
import time
from datetime import datetime, timedelta, timezone
from statistics import mean
import requests

KST = timezone(timedelta(hours=9))
API_KEY = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
API_URL = "https://apis.data.go.kr/B552845/katSale/trades"

# 주요 공영도매시장 목록 (부산 반여도매시장 최우선)
MARKETS = {
    "210009": "부산 반여도매시장",
    "210001": "부산 엄궁도매시장",
    "110001": "서울 가락도매시장",
    "110008": "서울 강서도매시장",
    "220001": "대구 북부도매시장",
    "250001": "대전 오정도매시장",
    "320201": "강원 원주도매시장",
}

EASTERN_KEYWORDS = ["찰토마토", "토마토(일반)", "일반", "동양"]
WESTERN_KEYWORDS = ["완숙", "유럽", "서양"]
BACKFILL_DAYS = int(os.environ.get("PRICE_BACKFILL_DAYS", "180"))

SESSION = requests.Session()


def mask_secrets(text):
    """Mask API keys in error messages/URLs before logging or saving.

    requests exceptions embed the full request URL, including the
    serviceKey query parameter, so any exception text that is printed
    or stored must go through this first.
    """
    masked = str(text)
    if API_KEY:
        masked = masked.replace(API_KEY, "***")
    masked = re.sub(
        r"(serviceKey=)[^&\s\"'<>]+", r"\1***", masked, flags=re.IGNORECASE
    )
    masked = re.sub(
        r"((?:api[_-]?key|access[_-]?token)=)[^&\s\"'<>]+",
        r"\1***",
        masked,
        flags=re.IGNORECASE,
    )
    return masked


def classify_variety(name: str):
    if not name:
        return None
    if "방울" in name or "대추" in name:
        return None
    if any(k in name for k in WESTERN_KEYWORDS):
        return "western"
    if any(k in name for k in EASTERN_KEYWORDS) or name == "토마토":
        return "eastern"
    return "eastern"


def to_float(val):
    try:
        return float(val)
    except (ValueError, TypeError):
        return 0.0


def extract_price(r: dict):
    for key in ("avgprc", "avg_prc", "scsbd_prc", "hgprc", "max_prc"):
        p = to_float(r.get(key))
        if p > 0:
            return p
    return 0.0


def extract_high_price(r: dict):
    for key in ("hgprc", "max_prc", "avgprc", "scsbd_prc"):
        p = to_float(r.get(key))
        if p > 0:
            return p
    return 0.0


def extract_weight(r: dict):
    for key in ("unit_qty", "unit_sz", "qty"):
        w = to_float(r.get(key))
        if w > 0:
            return w
    return 0.0


def fetch_market_trades(date_str: str, market_code: str):
    params = {
        "serviceKey": API_KEY,
        "returnType": "json",
        "pageNo": 1,
        "numOfRows": 1000,
        "cond[trd_clcln_ymd::EQ]": date_str,
        "cond[whsl_mrkt_cd::EQ]": market_code,
        "cond[gds_lclsf_cd::EQ]": "08",
        "cond[gds_mclsf_cd::EQ]": "03",
    }
    last_error = None
    for attempt in range(3):
        try:
            resp = SESSION.get(API_URL, params=params, timeout=20)
            resp.raise_for_status()
            payload = resp.json()
            items = (
                payload.get("response", {})
                .get("body", {})
                .get("items", {})
                .get("item", [])
            )
            if isinstance(items, dict):
                return [items]
            return items if isinstance(items, list) else []
        except (requests.Timeout, requests.ConnectionError) as e:
            last_error = e
            if attempt < 2:
                time.sleep(2 * (attempt + 1))
                continue
        except Exception as e:
            last_error = e
            break
    print(
        f"[WARN] {market_code} ({date_str}) fetch failed: "
        f"{mask_secrets(last_error)}"
    )
    return []


def summarize_records(records):
    eastern_records = []
    western_records = []

    for item in records:
        variety_name = str(item.get("gds_sclsf_nm", "")).strip()
        group = classify_variety(variety_name)
        if group == "eastern":
            eastern_records.append(item)
        elif group == "western":
            western_records.append(item)

    def summarize_group(recs):
        avg_5kg, max_5kg = [], []
        avg_10kg, max_10kg = [], []

        for r in recs:
            price = extract_price(r)
            high = extract_high_price(r)
            qty = extract_weight(r)
            if price <= 0 or qty <= 0:
                continue

            if 4.5 <= qty <= 5.5:
                avg_5kg.append(price)
                max_5kg.append(high)
            elif 9.5 <= qty <= 10.5:
                avg_10kg.append(price)
                max_10kg.append(high)

        def calc(avgs, highs):
            if not avgs:
                return {"avg": None, "min": None, "max": None, "count": 0}
            return {
                "avg": round(mean(avgs)),
                "min": round(min(avgs)),
                "max": round(max(highs)),
                "count": len(avgs),
            }

        return {"5kg": calc(avg_5kg, max_5kg), "10kg": calc(avg_10kg, max_10kg)}

    return {
        "eastern": summarize_group(eastern_records),
        "western": summarize_group(western_records),
    }


def build_markets_snapshot(date_str: str, cached_garak=None):
    markets_data = {}
    has_any_item = False

    for code, name in MARKETS.items():
        if code == "110001" and cached_garak is not None:
            items = cached_garak
        else:
            items = fetch_market_trades(date_str, code)

        if items:
            has_any_item = True
        print(f"[{date_str}] {name}({code}): {len(items)} items")

        by_corp = {}
        for item in items:
            corp_nm = str(item.get("corp_nm", "")).strip() or "기타법인"
            by_corp.setdefault(corp_nm, []).append(item)

        corps_summary = {"전체": summarize_records(items)}
        for corp_nm in sorted(by_corp.keys()):
            corps_summary[corp_nm] = summarize_records(by_corp[corp_nm])

        markets_data[code] = {
            "name": name,
            "total_items": len(items),
            "corps": corps_summary,
        }

    return markets_data, has_any_item


def load_existing_history(out_path: str):
    if not os.path.exists(out_path):
        return []
    try:
        with open(out_path, "r", encoding="utf-8") as f:
            old_data = json.load(f)
        if isinstance(old_data.get("history"), list):
            return [
                h for h in old_data["history"]
                if isinstance(h, dict) and h.get("trade_date") and h.get("markets")
            ]
        if old_data.get("trade_date") and old_data.get("trade_date") != "데이터 없음" and old_data.get("markets"):
            return [{
                "trade_date": old_data["trade_date"],
                "markets": old_data["markets"],
            }]
    except Exception as e:
        print(f"[WARN] Failed to load existing history: {mask_secrets(e)}")
    return []


def upsert_history(history: list, trade_date: str, markets_data: dict):
    if not trade_date or not markets_data:
        return history
    filtered = [h for h in history if h.get("trade_date") != trade_date]
    filtered.append({
        "trade_date": trade_date,
        "markets": markets_data,
    })
    filtered.sort(key=lambda x: x.get("trade_date", ""))
    return filtered[-365:]


def main():
    if not API_KEY:
        raise RuntimeError("DATA_GO_KR_API_KEY 환경변수가 설정되지 않았습니다.")

    os.makedirs("data", exist_ok=True)
    out_path = "data/prices.json"
    history = load_existing_history(out_path)
    existing_dates = {h.get("trade_date") for h in history}

    now_kst = datetime.now(KST)
    target_date = None
    target_garak_sample = None

    # 최근 7일 중 최신 거래일 탐색 (가락시장 기준)
    for delta in range(0, 7):
        d = (now_kst - timedelta(days=delta)).strftime("%Y-%m-%d")
        sample = fetch_market_trades(d, "110001")
        if sample:
            target_date = d
            target_garak_sample = sample
            break

    markets_data = {}
    if target_date:
        markets_data, _ = build_markets_snapshot(target_date, cached_garak=target_garak_sample)
        history = upsert_history(history, target_date, markets_data)
        existing_dates.add(target_date)

    # 최근 180일(약 6개월) 중 아직 history에 없는 거래일 백필
    for delta in range(1, BACKFILL_DAYS + 1):
        d = (now_kst - timedelta(days=delta)).strftime("%Y-%m-%d")
        if d in existing_dates:
            continue
        garak_sample = fetch_market_trades(d, "110001")
        if not garak_sample:
            continue
        snap_markets, has_items = build_markets_snapshot(d, cached_garak=garak_sample)
        if has_items:
            history = upsert_history(history, d, snap_markets)
            existing_dates.add(d)
            time.sleep(0.05)

    result = {
        "updated_at": now_kst.strftime("%Y-%m-%d %H:%M KST"),
        "trade_date": target_date or "데이터 없음",
        "default_market": "210009",
        "default_corp_keyword": "중앙청과",
        "markets": markets_data,
        "history": history,
    }

    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(
        f"Saved data/prices.json (trade_date={result['trade_date']}, "
        f"markets={len(markets_data)}, history_days={len(history)})"
    )


if __name__ == "__main__":
    main()
