# 자동 수집 스케줄이 누락될 때 수동 푸시로 수집을 다시 트리거할 수 있다.
import json
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from statistics import mean
import requests

KST = timezone(timedelta(hours=9))
API_KEY = os.environ.get("DATA_GO_KR_API_KEY", "").strip()
API_URL = "https://apis.data.go.kr/B552845/katSale/trades"
# 대체 경로 감시: 최근일자 도·소매가격정보. 경락(katSale)이 죽어 있을
# 때만 실행당 1건 찔러 살아났는지 data/api-status.json에 남긴다.
RECENT_API_URL = "https://apis.data.go.kr/B552845/recent/price"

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
#
# 공공데이터 API가 느린 날에는 호출 1건이 수십 초씩 매달린다. 전체 시간
# 예산을 두고, 최신 스냅샷을 먼저 저장한 뒤 예산이 남을 때만 과거
# 백필·등급 재수집 같은 부가 작업을 한다. 예산을 넘기면 부가 작업을
# 건너뛰고 정상 종료해, 워크플로우 시간초과로 커밋 자체가 날아가지
# 않게 한다.
TIME_BUDGET_SEC = int(os.environ.get("PRICE_TIME_BUDGET_SEC", "480"))
STARTED_AT = time.monotonic()
API_STATS = {"calls": 0, "timeouts": 0, "failures": 0, "slow": 0}


def elapsed_sec():
    return time.monotonic() - STARTED_AT


def budget_exceeded():
    return elapsed_sec() >= TIME_BUDGET_SEC


def api_is_slow():
    return API_STATS["timeouts"] > 0 or API_STATS["slow"] >= 3


_thread_local = threading.local()


def session():
    # 시장별 병렬 조회용 스레드별 세션
    if not hasattr(_thread_local, "session"):
        _thread_local.session = requests.Session()
    return _thread_local.session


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


class ApiResponseError(Exception):
    """공공데이터 API가 HTTP 200으로 돌려주는 오류 응답.

    resultCode가 정상(00)도 데이터 없음(03)도 아니면 거래가 없는 게
    아니라 수집이 실패한 것이다. 빈 리스트로 돌려주면 비거래일로
    기록되거나 빈 스냅샷이 기존 시세를 덮어쓸 수 있어, 반드시
    실패(None)로 구분한다.
    """

    # 일시 오류라 재시도하면 풀릴 수 있는 코드:
    # 01 애플리케이션 오류, 02 DB 오류, 04 HTTP 오류,
    # 05 서비스 시간초과, 22 요청 제한 초과, 99 알 수 없는 오류.
    RETRYABLE_CODES = {"01", "02", "04", "05", "22", "99"}

    def __init__(self, code, message=""):
        self.code = str(code or "").strip()
        super().__init__(
            f"API resultCode={self.code or '?'} {str(message or '').strip()}".strip()
        )

    @property
    def retryable(self):
        return self.code in self.RETRYABLE_CODES


def extract_items(payload):
    """API 응답에서 거래 목록만 꺼낸다. 오류 응답이면 예외를 던진다."""
    if not isinstance(payload, dict):
        raise ApiResponseError("", f"예상과 다른 응답 형식: {type(payload).__name__}")

    # 키 미등록·만료 등은 OpenAPI_ServiceResponse 껍데기로 온다.
    service_error = payload.get("OpenAPI_ServiceResponse")
    if isinstance(service_error, dict):
        header = service_error.get("cmmMsgHeader") or {}
        raise ApiResponseError(
            header.get("returnReasonCode"),
            header.get("returnAuthMsg") or header.get("errMsg") or "서비스 오류",
        )

    response = payload.get("response")
    if not isinstance(response, dict):
        raise ApiResponseError("", "response 항목이 없는 응답")
    header = response.get("header") or {}
    code = str(header.get("resultCode") or "").strip()
    if code == "03":  # 데이터 없음: 진짜 비거래일
        return []
    if code and code not in ("00", "0"):
        raise ApiResponseError(code, header.get("resultMsg"))

    body = response.get("body")
    if not isinstance(body, dict):
        raise ApiResponseError(code, "body 항목이 없는 응답")
    try:
        total_count = int(body.get("totalCount"))
    except (TypeError, ValueError):
        total_count = None
    items = body.get("items")
    if items in (None, "", {}):
        if total_count == 0:
            return []
        raise ApiResponseError(code, "items가 비어 있는데 totalCount가 0이 아님")
    if not isinstance(items, dict):
        raise ApiResponseError(code, "items 형식이 예상과 다름")
    item = items.get("item")
    if item is None:
        if total_count == 0:
            return []
        raise ApiResponseError(code, "item이 없는데 totalCount가 0이 아님")
    if isinstance(item, dict):
        return [item]
    if isinstance(item, list):
        return item
    raise ApiResponseError(code, "item 형식이 예상과 다름")


def fetch_market_trades(date_str: str, market_code: str, essential=False):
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
    # 실패하면 None, 거래가 없으면 빈 리스트를 돌려준다. 둘을 구분해야
    # 비거래일을 기록해 매번 다시 조회하지 않고, 실패한 시장 데이터가
    # 빈 값으로 덮이지 않는다.
    # API가 이미 느리다고 판정되면 재시도와 대기 시간을 줄여 전체
    # 예산을 부가 작업이 아니라 최신 스냅샷에 쓴다.
    if essential:
        # 최신 스냅샷은 핵심이라, 느리게라도 응답하는 API를 오래 기다린다.
        # 2026-12-18 오후부터 모든 호출이 30초를 넘겨 매달리는 상태라,
        # 짧게 여러 번 재시도하는 대신 한 번을 90초까지 기다려
        # "느린 것"과 "죽은 것"을 구분하고 호출량도 줄인다.
        max_attempts = 1
        req_timeout = int(os.environ.get("PRICE_ESSENTIAL_TIMEOUT_SEC", "90"))
    else:
        max_attempts = 2 if api_is_slow() else 3
        req_timeout = 10 if api_is_slow() else 15
    last_error = None
    for attempt in range(max_attempts):
        started = time.monotonic()
        try:
            API_STATS["calls"] += 1
            resp = session().get(API_URL, params=params, timeout=req_timeout)
            resp.raise_for_status()
            payload = resp.json()
            if time.monotonic() - started > 8:
                API_STATS["slow"] += 1
            # resultCode가 오류면 거래 없음이 아니라 실패로 던진다.
            return extract_items(payload)
        except (requests.Timeout, requests.ConnectionError) as e:
            API_STATS["timeouts"] += 1
            last_error = e
            if attempt < max_attempts - 1:
                time.sleep(2 * (attempt + 1))
                continue
        except requests.HTTPError as e:
            # 500·429 같은 일시 오류는 시간초과처럼 재시도한다.
            API_STATS["failures"] += 1
            last_error = e
            status = e.response.status_code if e.response is not None else None
            if status == 429 or (status is not None and status >= 500):
                if attempt < max_attempts - 1:
                    time.sleep(2 * (attempt + 1))
                    continue
            break
        except ApiResponseError as e:
            API_STATS["failures"] += 1
            last_error = e
            if e.retryable and attempt < max_attempts - 1:
                time.sleep(2 * (attempt + 1))
                continue
            break
        except Exception as e:
            # JSON이 아닌 응답(오류 페이지 등)도 거래 없음이 아니다.
            API_STATS["failures"] += 1
            last_error = e
            break
    print(
        f"[WARN] {market_code} ({date_str}) fetch failed: "
        f"{mask_secrets(last_error)}"
    )
    return None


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


def build_markets_snapshot(date_str: str, cached_garak=None, prev_markets=None, essential=False):
    markets_data = {}
    has_any_item = False
    failed_markets = 0

    # 시장 7곳을 병렬로 받는다. API가 호출마다 수십 초씩 느려도
    # 순차로 받으면 스냅샷 하나에 수 분이 걸리지만, 병렬이면 가장
    # 느린 시장 시간만큼만 걸린다.
    to_fetch = [
        code for code in MARKETS
        if not (code == "110001" and cached_garak is not None)
    ]
    fetched = {}
    if to_fetch:
        with ThreadPoolExecutor(max_workers=len(to_fetch)) as pool:
            results = pool.map(
                lambda code: fetch_market_trades(date_str, code, essential=essential),
                to_fetch,
            )
            fetched = dict(zip(to_fetch, results))

    for code, name in MARKETS.items():
        if code == "110001" and cached_garak is not None:
            items = cached_garak
        else:
            items = fetched.get(code)

        if items is None:
            failed_markets += 1
            # 같은 거래일의 기존 시장 데이터가 있으면 빈 값으로 덮지 않는다.
            prev = (prev_markets or {}).get(code)
            if prev and prev.get("total_items"):
                print(f"[{date_str}] {name}({code}): fetch failed, keeping previous data")
                markets_data[code] = prev
                continue
            items = []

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

    return markets_data, has_any_item, failed_markets


def load_existing(out_path: str):
    """기존 prices.json에서 history·비거래일·최신 스냅샷을 읽는다."""
    empty = {"history": [], "no_trade_dates": set(),
             "trade_date": None, "markets": {}}
    if not os.path.exists(out_path):
        return empty
    try:
        with open(out_path, "r", encoding="utf-8") as f:
            old = json.load(f)
    except Exception as e:
        print(f"[WARN] Failed to load existing data: {mask_secrets(e)}")
        return empty
    history = []
    if isinstance(old.get("history"), list):
        history = [
            h for h in old["history"]
            if isinstance(h, dict) and h.get("trade_date") and h.get("markets")
        ]
    trade_date = old.get("trade_date")
    if trade_date == "데이터 없음":
        trade_date = None
    if not history and trade_date and old.get("markets"):
        history = [{"trade_date": trade_date, "markets": old["markets"]}]
    return {
        "history": history,
        "no_trade_dates": set(old.get("no_trade_dates") or []),
        "trade_date": trade_date,
        "markets": old.get("markets") or {},
    }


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


def write_result(out_path, trade_date, markets_data, history, no_trade_dates):
    result = {
        "updated_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "trade_date": trade_date or "데이터 없음",
        "default_market": "210009",
        "default_corp_keyword": "중앙청과",
        "markets": markets_data,
        "history": history,
        # 비거래일로 확인된 날짜. 매 실행마다 다시 조회하지 않기 위해
        # 기록한다(최근 날짜는 정산이 늦게 올라올 수 있어 기록하지 않음).
        "no_trade_dates": sorted(no_trade_dates)[-400:],
    }
    tmp_path = out_path + ".tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, out_path)
    print(
        f"Saved data/prices.json (trade_date={result['trade_date']}, "
        f"markets={len(markets_data)}, history_days={len(history)}, "
        f"elapsed={elapsed_sec():.0f}s, api={API_STATS})"
    )
    return result


def find_latest_trade_date(now_kst):
    """최근 7일 중 최신 거래일을 찾는다.

    예전에는 오늘부터 하루씩 순차로 보다가 첫 실패에서 탐색을 접어,
    오늘 조회만 시간초과여도 어제 거래를 찾지 못하고 기존 날짜에
    머물렀다. 이제는 오늘·어제를 병렬로 먼저 보고, 없으면 나머지
    날짜도 병렬로 본다. 한 날짜가 실패해도 다른 날짜가 성공하면
    그 날짜까지는 전진한다(다음 실행이 더 새 날짜를 다시 노린다).
    가락이 비어 있으면 부산 반여도 확인해, 가락만 쉬는 날의
    거래를 놓치지 않는다.

    돌려주는 값: (거래일, 가락 샘플, 실패 횟수).
    가락 샘플이 None이면 스냅샷 단계에서 가락을 다시 받아야 한다.
    """
    dates = [
        (now_kst - timedelta(days=delta)).strftime("%Y-%m-%d")
        for delta in range(0, 7)
    ]
    failures = 0

    def probe(market_code, probe_dates):
        nonlocal failures
        with ThreadPoolExecutor(max_workers=len(probe_dates)) as pool:
            results = list(pool.map(
                lambda d: fetch_market_trades(d, market_code, essential=True),
                probe_dates,
            ))
        failures += sum(1 for r in results if r is None)
        return dict(zip(probe_dates, results))

    garak = {}
    for idx, chunk in enumerate((dates[:2], dates[2:])):
        garak.update(probe("110001", chunk))
        for d in dates:
            if garak.get(d):
                return d, garak[d], failures
        # 오늘·어제 조회가 둘 다 시간초과면 API 자체가 매달린 것이다.
        # 나머지 날짜를 더 두드려도 같은 결과라 호출만 늘어나므로 접는다.
        if idx == 0 and all(garak.get(d) is None for d in chunk):
            return None, None, failures

    # 가락 조회가 전부 실패했으면 API 자체가 막힌 것이므로
    # 부산까지 두드리지 않고 기존 날짜 재시도로 넘긴다.
    if all(garak.get(d) is None for d in dates):
        return None, None, failures

    busan = {}
    for chunk in (dates[:2], dates[2:]):
        busan.update(probe("210009", chunk))
        for d in dates:
            if busan.get(d):
                # 가락이 그날 비었다고 확인됐으면 빈 샘플을 재사용하고,
                # 가락 조회가 실패했던 날이면 스냅샷에서 다시 받는다.
                cached_garak = [] if garak.get(d) == [] else None
                return d, cached_garak, failures
    return None, None, failures


def probe_recent_api():
    """최근일자 도·소매 API가 살아났는지 1건만 확인해 상태 파일에 남긴다.

    경락 API가 죽어 있을 때만 호출하므로 평소 호출량은 늘지 않는다.
    살아 있으면 토마토(품목코드 225) 응답 일부를 함께 저장해, 외부
    감시가 임시 카드(KAMIS 중도매인 가격, 출처 표시)를 붙일 수 있게 한다.
    """
    status = {
        "checked_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "kat_sale": "down",
        "recent": {"alive": False},
    }
    params = {
        "serviceKey": API_KEY,
        "returnType": "json",
        "pageNo": 1,
        "numOfRows": 10,
        "cond[item_cd::EQ]": "225",
    }
    started = time.monotonic()
    try:
        resp = session().get(RECENT_API_URL, params=params, timeout=90)
        resp.raise_for_status()
        items = extract_items(resp.json())
        status["recent"] = {
            "alive": True,
            "elapsed_sec": round(time.monotonic() - started, 1),
            "items": items[:10],
        }
        print(f"[PROBE] 최근일자 도·소매 API 응답 OK ({len(items)}건)")
    except Exception as e:
        status["recent"] = {
            "alive": False,
            "elapsed_sec": round(time.monotonic() - started, 1),
            "error": mask_secrets(e)[:200],
        }
        print(f"[PROBE] 최근일자 도·소매 API도 응답 없음: {mask_secrets(e)}")
    try:
        with open("data/api-status.json", "w", encoding="utf-8") as f:
            json.dump(status, f, ensure_ascii=False, indent=2)
    except Exception as e:
        print(f"[WARN] api-status.json 저장 실패: {mask_secrets(e)}")
    return status


def main():
    if not API_KEY:
        raise RuntimeError("DATA_GO_KR_API_KEY 환경변수가 설정되지 않았습니다.")

    os.makedirs("data", exist_ok=True)
    out_path = "data/prices.json"
    existing = load_existing(out_path)
    history = existing["history"]
    no_trade_dates = existing["no_trade_dates"]
    existing_dates = {h.get("trade_date") for h in history}

    now_kst = datetime.now(KST)
    target_date, target_garak_sample, search_failures = \
        find_latest_trade_date(now_kst)
    if search_failures:
        print(
            f"[WARN] 최신 거래일 탐색 중 {search_failures}건 실패"
            f"(target={target_date})."
        )

    if (target_date and existing["trade_date"]
            and target_date < existing["trade_date"]):
        # 더 새 거래일을 이미 갖고 있는데 오늘 조회만 실패해 옛 날짜가
        # 잡힌 경우다. 거래일을 거꾸로 돌리지 않고 기존 날짜를 다시 받는다.
        print(
            f"[WARN] 탐색 결과 {target_date}가 기존 거래일 "
            f"{existing['trade_date']}보다 옛 날짜라 기존 날짜를 유지합니다."
        )
        target_date = existing["trade_date"]
        target_garak_sample = None

    # 탐색이 전부 시간초과면 스냅샷으로 다시 두드리지 않는다.
    # 같은 API가 매달린 상태라 시장 7곳을 또 조회해도 호출만 늘고,
    # 아래에서 기존 데이터를 그대로 둔 채 경고로 종료한다.

    if not target_date:
        if search_failures:
            # 경락이 죽어 있으면 대체 경로(최근일자)도 1건만 확인한다.
            probe_recent_api()
            # 확인 자체가 실패한 것이므로 updated_at을 올리지 않는다.
            # 오래된 데이터가 신선한 것처럼 보이면 안 된다.
            raise SystemExit(
                "최신 거래일을 확인하지 못했습니다(API 응답 지연). "
                "기존 데이터는 그대로 둡니다."
            )
        # API는 응답했지만 최근 7일 거래가 없는 경우: 확인 시각만 갱신.
        write_result(out_path, existing["trade_date"], existing["markets"],
                     history, no_trade_dates)
        return

    # 1단계: 최신 스냅샷을 먼저 저장한다. 뒤의 부가 작업이 시간초과로
    # 죽어도 워크플로우가 이 스냅샷부터 커밋할 수 있게 하기 위해서다.
    prev_markets = existing["markets"] if existing["trade_date"] == target_date else None
    markets_data, fetched_any, failed = build_markets_snapshot(
        target_date, cached_garak=target_garak_sample,
        prev_markets=prev_markets, essential=True,
    )
    if not fetched_any:
        # 한 시장도 못 받았으면(전부 실패했거나 전부 비어 있으면)
        # updated_at을 올리지 않고, 빈 스냅샷으로 기존 시세를 덮지 않는다.
        raise SystemExit(
            "시세 스냅샷을 한 시장도 받지 못했습니다(API 응답 지연). "
            "기존 데이터는 그대로 둡니다."
        )
    history = upsert_history(history, target_date, markets_data)
    existing_dates.add(target_date)
    write_result(out_path, target_date, markets_data, history, no_trade_dates)

    # 2단계(부가 작업): 과거 누락일 백필·등급 재수집.
    # API가 느리거나 예산 절반을 이미 썼으면 이번 회차는 건너뛴다.
    # 다음 예약 실행이 이어서 채우므로 데이터가 사라지지 않는다.
    if api_is_slow() or failed or elapsed_sec() > TIME_BUDGET_SEC / 2:
        print(
            f"[SKIP] API 지연 감지(elapsed={elapsed_sec():.0f}s, "
            f"failed_markets={failed}, api={API_STATS}). "
            "과거 백필·등급 재수집은 다음 실행으로 미룹니다."
        )
        return

    def entry_has_grades(entry):
        for market in (entry.get("markets") or {}).values():
            for corp in (market.get("corps") or {}).values():
                for variety in ("eastern", "western"):
                    entry5 = corp.get(variety, {}).get("5kg", {}) or {}
                    if entry5.get("grades") and entry5.get("sizes") and entry5.get("grade_size"):
                        return True
        return False

    grade_refetch_left = int(os.environ.get("GRADE_REFETCH_PER_RUN", "10"))
    dates_without_grades = {
        h["trade_date"] for h in history if not entry_has_grades(h)
    }

    optional_failures = 0
    for delta in range(1, BACKFILL_DAYS + 1):
        if budget_exceeded():
            print(f"[SKIP] 시간 예산 {TIME_BUDGET_SEC}s 도달, 부가 작업을 마칩니다.")
            break
        d = (now_kst - timedelta(days=delta)).strftime("%Y-%m-%d")
        if d in no_trade_dates:
            continue
        if d in existing_dates:
            if d in dates_without_grades and grade_refetch_left > 0:
                grade_refetch_left -= 1
            else:
                continue
        garak_sample = fetch_market_trades(d, "110001")
        if garak_sample is None:
            optional_failures += 1
            if optional_failures >= 2:
                print("[SKIP] 부가 작업 중 API 지연이 반복돼 중단합니다.")
                break
            continue
        if not garak_sample:
            # 정산이 늦게 올라올 수 있는 최근 10일은 비거래일로 확정하지 않는다.
            # 그보다 오래된 날짜는 부산 반여까지 비었을 때만 비거래일로
            # 기록해, 가락만 쉬는 날의 다른 시장 거래를 놓치지 않는다.
            if delta > 10:
                busan_sample = fetch_market_trades(d, "210009")
                if busan_sample is None:
                    optional_failures += 1
                    if optional_failures >= 2:
                        print("[SKIP] 부가 작업 중 API 지연이 반복돼 중단합니다.")
                        break
                    continue
                if not busan_sample:
                    no_trade_dates.add(d)
                    continue
                garak_sample = []
            else:
                continue
        snap_markets, has_items, snap_failed = build_markets_snapshot(
            d, cached_garak=garak_sample
        )
        if has_items:
            history = upsert_history(history, d, snap_markets)
            existing_dates.add(d)
            time.sleep(0.05)
        if snap_failed:
            optional_failures += 1
            if optional_failures >= 2:
                print("[SKIP] 부가 작업 중 시장 수집 실패가 반복돼 중단합니다.")
                break

    write_result(out_path, target_date, markets_data, history, no_trade_dates)


if __name__ == "__main__":
    main()
