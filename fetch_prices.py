# 자동 수집 스케줄이 누락될 때 수동 푸시로 수집을 다시 트리거할 수 있다.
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
# 등급×크기 교차(grade_size)가 없는 과거 날짜는 GRADE_REFETCH_PER_RUN만큼
# 회당 다시 수집해 채운다. 수집 코드 변경 시 워크플로우가 바로 실행된다.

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


# katSale 실제 등급명: 특/상/중/하/5등/등외/기타/6등/7등/8등 등.
# 화면·장부 표기는 특/상/보통/4등으로 유지한다.
# 실제 중은 보통으로, 하·5등·등외·기타·6등 이하는 4등으로 합쳐 저장한다.
GRADE_CODE_NAMES = {"10": "4등", "11": "특", "12": "상", "13": "보통", "14": "4등"}
GRADE_NAME_ALIASES = {
    "특": "특",
    "상": "상", "1등급": "상",
    "보통": "보통", "중": "보통", "2등급": "보통",
    "4등": "4등", "하": "4등", "3등급": "4등", "5등": "4등", "6등": "4등",
    "7등": "4등", "8등": "4등", "등외": "4등", "기타": "4등", "무등급": "4등",
    "등급없음": "4등", "없음": "4등", "미상": "4등", ".": "4등", "": "4등",
}


def extract_grade(r: dict):
    for key in ("grd_nm", "grade_nm", "grd_name"):
        name = str(r.get(key) or "").replace(" ", "").strip()
        if name and name != ".":
            return GRADE_NAME_ALIASES.get(name, "4등")
    code = str(r.get("grd_cd") or r.get("grade_cd") or "").strip()
    return GRADE_CODE_NAMES.get(code, "4등")


# 토마토 크기 표기는 시장마다 특대/대/중/소, 상자당 개수, 코드 등으로
# 섞여 들어온다. 크기 분류표 기준인 특대·1·2·3·4·5·6·기타로 통일한다.
# 특대/대(왕특대과, 개당 250g 이상)는 특대, 대과 1번, 중대과 2번,
# 중과 3번, 중소과 4번, 소과 5번, 극소과 6번으로 본다.
# 개수 표기는 5kg 상자 기준으로 환산한다(개수가 많을수록 작은 크기).
# 분류표 구간: 특대 20개 이하, 1번 21~23개, 2번 24~28개, 3번 29~33개,
# 4번 34~42개, 5번 43~55개, 6번 56개 이상으로 나눈다.
SIZE_ORDER = ["특대", "1", "2", "3", "4", "5", "6", "기타"]
SIZE_NAME_ALIASES = {
    "특대": "특대", "특대과": "특대", "왕특대": "특대", "왕특대과": "특대",
    "특": "특대", "특과": "특대", "대": "특대",
    "대과": "1",
    "중대": "2", "중대과": "2",
    "중": "3", "중과": "3",
    "중소": "4", "중소과": "4",
    "소": "5", "소과": "5",
    "극소": "6", "극소과": "6", "꼬마": "6",
}


def normalize_size_name(name, weight_kg=None):
    text = str(name or "").replace(" ", "").strip()
    if not text or text == ".":
        return "기타"
    if text in SIZE_ORDER:
        return text
    if text in SIZE_NAME_ALIASES:
        return SIZE_NAME_ALIASES[text]

    # "1번", "2호"처럼 번호로 적힌 크기는 그 번호를 그대로 쓴다.
    m = re.fullmatch(r"([1-6])(?:번|호|등급)?", text)
    if m:
        return m.group(1)
    # "1~2번" 같은 범위 표기는 작은 번호 쪽(큰 크기)으로 대표한다.
    m = re.fullmatch(r"([1-6])[~\-–]([1-6])(?:번|호)?", text)
    if m:
        return m.group(1)

    # "11개"처럼 상자당 개수만 적힌 표기. 괄호가 붙은 특수 표기
    # (예: 1개(내,뿌리))는 개수로 보지 않고 기타로 보낸다.
    m = re.fullmatch(r"(\d+(?:\.\d+)?)개", text)
    if m:
        count = float(m.group(1))
        weight = to_float(weight_kg)
        if weight > 0:
            count = count * 5.0 / weight
        if count <= 20:
            return "특대"
        if count <= 23:
            return "1"
        if count <= 28:
            return "2"
        if count <= 33:
            return "3"
        if count <= 42:
            return "4"
        if count <= 55:
            return "5"
        return "6"

    # 100 같은 코드, 기타·혼합·알 수 없는 표기는 기타로 합친다.
    return "기타"


def extract_size(r: dict, weight_kg=None):
    if weight_kg is None:
        weight_kg = extract_weight(r)
    for key in ("sz_nm", "size_nm", "sz_name"):
        name = str(r.get(key) or "").strip()
        if name and name != ".":
            return normalize_size_name(name, weight_kg)
    code = str(r.get("sz_cd") or r.get("size_cd") or "").strip()
    return normalize_size_name(code, weight_kg)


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
        buckets = {"5kg": ([], []), "10kg": ([], [])}
        grade_buckets = {"5kg": {}, "10kg": {}}
        size_buckets = {"5kg": {}, "10kg": {}}
        grade_size_buckets = {"5kg": {}, "10kg": {}}

        for r in recs:
            price = extract_price(r)
            high = extract_high_price(r)
            qty = extract_weight(r)
            if price <= 0 or qty <= 0:
                continue

            if 4.5 <= qty <= 5.5:
                wkey = "5kg"
            elif 9.5 <= qty <= 10.5:
                wkey = "10kg"
            else:
                continue
            buckets[wkey][0].append(price)
            buckets[wkey][1].append(high)
            grade = extract_grade(r)
            g = grade_buckets[wkey].setdefault(grade, ([], []))
            g[0].append(price)
            g[1].append(high)
            size = extract_size(r, qty)
            z = size_buckets[wkey].setdefault(size, ([], []))
            z[0].append(price)
            z[1].append(high)
            gs = grade_size_buckets[wkey].setdefault(grade, {}).setdefault(size, ([], []))
            gs[0].append(price)
            gs[1].append(high)

        def calc(avgs, highs):
            if not avgs:
                return {"avg": None, "min": None, "max": None, "count": 0}
            return {
                "avg": round(mean(avgs)),
                "min": round(min(avgs)),
                "max": round(max(highs)),
                "count": len(avgs),
            }

        result = {}
        for wkey in ("5kg", "10kg"):
            entry = calc(*buckets[wkey])
            # 등급별 평균가 (장부 자동채우기용). 기존 avg/min/max/count는 그대로 유지.
            entry["grades"] = {
                grade: calc(*vals)
                for grade, vals in sorted(grade_buckets[wkey].items())
            }
            entry["sizes"] = {
                size: calc(*size_buckets[wkey][size])
                for size in SIZE_ORDER
                if size in size_buckets[wkey]
            }
            # 등급×크기 교차 평균가 (오늘 요약 표·그래프·장부 자동채우기용)
            entry["grade_size"] = {
                grade: {
                    size: calc(*vals[size])
                    for size in SIZE_ORDER
                    if size in vals
                }
                for grade, vals in sorted(grade_size_buckets[wkey].items())
            }
            result[wkey] = entry
        return result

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
        grades_seen = sorted({extract_grade(it) for it in items})
        sizes_seen = [z for z in SIZE_ORDER if z in {extract_size(it) for it in items}]
        print(f"[{date_str}] {name}({code}): {len(items)} items, grades={grades_seen}, sizes={sizes_seen}")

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

    # 등급 정보가 없는 과거 history는 회당 제한을 두고 다시 수집해 등급별 가격을 채운다
    def entry_has_grades(entry):
        for market in (entry.get("markets") or {}).values():
            for corp in (market.get("corps") or {}).values():
                for variety in ("eastern", "western"):
                    entry5 = corp.get(variety, {}).get("5kg", {}) or {}
                    if entry5.get("grades") and entry5.get("sizes") and entry5.get("grade_size"):
                        return True
        return False

    grade_refetch_left = int(os.environ.get("GRADE_REFETCH_PER_RUN", "30"))
    dates_without_grades = {
        h["trade_date"] for h in history if not entry_has_grades(h)
    }

    # 최근 180일(약 6개월) 중 아직 history에 없는 거래일 백필
    for delta in range(1, BACKFILL_DAYS + 1):
        d = (now_kst - timedelta(days=delta)).strftime("%Y-%m-%d")
        if d in existing_dates:
            if d in dates_without_grades and grade_refetch_left > 0:
                grade_refetch_left -= 1
            else:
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
