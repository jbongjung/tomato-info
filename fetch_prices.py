import json
import os
from datetime import datetime, timedelta, timezone
from statistics import mean
import requests

KST = timezone(timedelta(hours=9))
API_KEY = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
API_URL = "https://apis.data.go.kr/B552845/katSale/trades"

EASTERN_KEYWORDS = ["찰토마토", "토마토(일반)", "일반", "동양"]
WESTERN_KEYWORDS = ["완숙", "유럽", "서양"]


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


def fetch_api(params: dict, label: str):
    resp = requests.get(API_URL, params=params, timeout=20)
    resp.raise_for_status()
    payload = resp.json()
    items = (
        payload.get("response", {})
        .get("body", {})
        .get("items", {})
        .get("item", [])
    )
    if isinstance(items, dict):
        items = [items]
    elif not isinstance(items, list):
        items = []
    print(f"[{label}] count={len(items)} | raw={resp.text[:350]}")
    return items


def extract_price(r: dict):
    for key in ("avg_prc", "scsbd_prc", "max_prc"):
        val = r.get(key)
        if val not in (None, "", 0, "0"):
            try:
                p = float(val)
                if p > 0:
                    return p
            except (ValueError, TypeError):
                pass
    return 0.0


def summarize(records):
    prices_5kg = []
    prices_10kg = []

    for r in records:
        price = extract_price(r)
        try:
            qty = float(r.get("unit_qty", 0))
        except (ValueError, TypeError):
            continue
        if price <= 0 or qty <= 0:
            continue

        if 4.5 <= qty <= 5.5:
            prices_5kg.append(price)
        elif 9.5 <= qty <= 10.5:
            prices_10kg.append(price)

    def calc(arr):
        if not arr:
            return {"avg": None, "min": None, "max": None, "count": 0}
        return {
            "avg": round(mean(arr)),
            "min": round(min(arr)),
            "max": round(max(arr)),
            "count": len(arr),
        }

    return {"5kg": calc(prices_5kg), "10kg": calc(prices_10kg)}


def main():
    if not API_KEY:
        raise RuntimeError("DATA_GO_KR_API_KEY 환경변수가 설정되지 않았습니다.")

    now_kst = datetime.now(KST)
    target_date = None
    items = []

    # 1) 최근 10일간 토마토(대분류 08, 중분류 03) 탐색
    for delta in range(0, 10):
        d = (now_kst - timedelta(days=delta)).strftime("%Y-%m-%d")
        fetched = fetch_api(
            {
                "serviceKey": API_KEY,
                "returnType": "json",
                "pageNo": 1,
                "numOfRows": 1000,
                "cond[trd_clcln_ymd::EQ]": d,
                "cond[gds_lclsf_cd::EQ]": "08",
                "cond[gds_mclsf_cd::EQ]": "03",
            },
            f"date={d}",
        )
        if fetched:
            target_date = d
            items = fetched
            break

    # 2) 그래도 0건이면 날짜 조건 없이 최신 데이터 3건 확인
    if not items:
        fetch_api(
            {
                "serviceKey": API_KEY,
                "returnType": "json",
                "pageNo": 1,
                "numOfRows": 3,
            },
            "no-filter-sample",
        )

    eastern_records = []
    western_records = []

    for item in items:
        variety_name = str(item.get("gds_sclsf_nm", "")).strip()
        group = classify_variety(variety_name)
        if group == "eastern":
            eastern_records.append(item)
        elif group == "western":
            western_records.append(item)

    result = {
        "updated_at": now_kst.strftime("%Y-%m-%d %H:%M KST"),
        "trade_date": target_date or "데이터 없음",
        "eastern": summarize(eastern_records),
        "western": summarize(western_records),
    }

    os.makedirs("data", exist_ok=True)
    with open("data/prices.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"Saved data/prices.json (trade_date={result['trade_date']})")


if __name__ == "__main__":
    main()
