#!/usr/bin/env python3
"""Backfill historical tomato wholesale prices into monthly aggregates.

The public-data API key is only available as the GitHub Actions secret
DATA_GO_KR_API_KEY. This script is therefore meant to run in Actions
(see .github/workflows/backfill-prices.yml), in resumable chunks bounded
by --max-calls so a run stays within the data.go.kr daily quota.

Results go to data/price-aggregates.json as monthly sums/counts per
market/corporation (eastern/western 5kg daily-average prices), which the
site's quarterly and yearly/seasonal charts merge with the recent daily
history in data/prices.json. Storing monthly aggregates instead of daily
snapshots keeps the file small (hundreds of KB instead of tens of MB).

Call pattern (same probe strategy as fetch_prices.py):
  - 1 call to Seoul Garak market for the date; if it has no trades the
    day is treated as a non-trading day and skipped.
  - Otherwise 6 more calls for the other markets (7 total per trading day).
Pagination is followed if a market/day ever exceeds 1000 rows.
"""

import argparse
import json
import os
import time
from datetime import date, datetime, timedelta, timezone

import requests

from fetch_prices import API_KEY, API_URL, MARKETS, mask_secrets, normalize_size_name, summarize_records

KST = timezone(timedelta(hours=9))
OUT_PATH = "data/price-aggregates.json"
PRICES_PATH = "data/prices.json"
SESSION = requests.Session()


class ApiError(Exception):
    def __init__(self, message, fatal=False, transient=False, calls=0):
        super().__init__(mask_secrets(message))
        self.fatal = fatal
        self.transient = transient
        self.calls = calls


def fetch_market_trades_counted(date_str, market_code):
    """Return (items, api_calls). Raises ApiError on API/HTTP errors."""
    items = []
    calls = 0
    page = 1
    while True:
        params = {
            "serviceKey": API_KEY,
            "returnType": "json",
            "pageNo": page,
            "numOfRows": 1000,
            "cond[trd_clcln_ymd::EQ]": date_str,
            "cond[whsl_mrkt_cd::EQ]": market_code,
            "cond[gds_lclsf_cd::EQ]": "08",
            "cond[gds_mclsf_cd::EQ]": "03",
        }
        resp = None
        last_error = None
        for attempt in range(3):
            calls += 1
            try:
                resp = SESSION.get(API_URL, params=params, timeout=30)
                break
            except (requests.Timeout, requests.ConnectionError) as e:
                last_error = e
                if attempt < 2:
                    time.sleep(2 * (attempt + 1))
            except requests.RequestException as e:
                raise ApiError(
                    f"request failed: {mask_secrets(e)}", transient=True, calls=calls
                ) from None
        if resp is None:
            raise ApiError(
                f"request failed after 3 attempts: {mask_secrets(last_error)}",
                transient=True, calls=calls,
            ) from None
        if resp.status_code == 429:
            raise ApiError("HTTP 429 (rate/quota limit)", calls=calls)
        if resp.status_code in (401, 403):
            raise ApiError(f"HTTP {resp.status_code} (auth)", fatal=True, calls=calls)
        if resp.status_code != 200:
            raise ApiError(f"HTTP {resp.status_code}", calls=calls)
        try:
            payload = resp.json()
        except ValueError as e:
            raise ApiError(
                f"non-JSON response: {mask_secrets(resp.text[:200])}", calls=calls
            ) from None

        response = payload.get("response", {})
        header = response.get("header", {})
        result_code = str(header.get("resultCode", "00"))
        if result_code not in ("00", "0"):
            msg = header.get("resultMsg", "")
            # 22 = limited number of service requests exceeds (quota),
            # 30/31/32 = key not registered / expired / IP not allowed.
            fatal = result_code in ("30", "31", "32")
            raise ApiError(
                f"resultCode={result_code} {mask_secrets(msg)}", fatal=fatal, calls=calls
            )

        body = response.get("body", {})
        raw = body.get("items", {}).get("item", [])
        if isinstance(raw, dict):
            raw = [raw]
        elif not isinstance(raw, list):
            raw = []
        items.extend(raw)

        total = body.get("totalCount")
        try:
            total = int(total)
        except (TypeError, ValueError):
            total = len(items)
        if len(items) >= total or not raw:
            return items, calls
        page += 1


def load_aggregates():
    if os.path.exists(OUT_PATH):
        with open(OUT_PATH, encoding="utf-8") as f:
            data = json.load(f)
        data.setdefault("markets", {})
        cov = data.setdefault("coverage", {})
        cov.setdefault("processed_dates", [])
        return data
    return {
        "updated_at": None,
        "source": "data.go.kr katSale trades, monthly aggregates of daily 5kg averages",
        "coverage": {
            "start": None,
            "end_exclusive": None,
            "processed_dates": [],
        },
        "markets": {},
    }


def _mask_strings(obj):
    if isinstance(obj, str):
        return mask_secrets(obj)
    if isinstance(obj, dict):
        return {k: _mask_strings(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_mask_strings(v) for v in obj]
    return obj


def save_aggregates(data):
    data = _mask_strings(data)
    os.makedirs("data", exist_ok=True)
    data["coverage"]["processed_dates"] = sorted(
        set(data["coverage"]["processed_dates"])
    )
    tmp = OUT_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=1, sort_keys=True)
    os.replace(tmp, OUT_PATH)


def add_snapshot(data, date_str, markets_data):
    month = date_str[:7]
    for code, market in markets_data.items():
        m_entry = data["markets"].setdefault(
            code, {"name": market["name"], "corps": {}}
        )
        m_entry["name"] = market["name"]
        for corp_name, summary in market["corps"].items():
            c_entry = m_entry["corps"].setdefault(corp_name, {"months": {}})
            bucket = c_entry["months"].setdefault(
                month,
                {"e_sum": 0, "e_cnt": 0, "w_sum": 0, "w_cnt": 0, "days": 0, "e_sizes": {}, "w_sizes": {}, "e_grade_size": {}, "w_grade_size": {}},
            )
            bucket["days"] += 1
            e_avg = summary["eastern"]["5kg"]["avg"]
            w_avg = summary["western"]["5kg"]["avg"]
            if e_avg:
                bucket["e_sum"] += e_avg
                bucket["e_cnt"] += 1
            if w_avg:
                bucket["w_sum"] += w_avg
                bucket["w_cnt"] += 1
            for prefix, variety in (("e_sizes", "eastern"), ("w_sizes", "western")):
                sizes = bucket.setdefault(prefix, {})
                for size_name, z in (summary[variety]["5kg"].get("sizes") or {}).items():
                    if z.get("avg"):
                        agg = sizes.setdefault(normalize_size_name(size_name, 5), {"sum": 0, "cnt": 0})
                        agg["sum"] += z["avg"]
                        agg["cnt"] += 1
            for prefix, variety in (("e_grade_size", "eastern"), ("w_grade_size", "western")):
                cross = bucket.setdefault(prefix, {})
                for grade_name, size_map in (summary[variety]["5kg"].get("grade_size") or {}).items():
                    grade_bucket = cross.setdefault(grade_name, {})
                    for size_name, z in (size_map or {}).items():
                        if z.get("avg"):
                            agg = grade_bucket.setdefault(normalize_size_name(size_name, 5), {"sum": 0, "cnt": 0})
                            agg["sum"] += z["avg"]
                            agg["cnt"] += 1


def build_snapshot(date_str, garak_items, sleep_s):
    """Fetch remaining markets; return (markets_data, api_calls)."""
    markets_data = {}
    calls = 0
    for code, name in MARKETS.items():
        if code == "110001":
            items = garak_items
        else:
            items, used = fetch_market_trades_counted(date_str, code)
            calls += used
            if sleep_s:
                time.sleep(sleep_s)
        by_corp = {}
        for item in items:
            corp_nm = str(item.get("corp_nm", "")).strip() or "기타법인"
            by_corp.setdefault(corp_nm, []).append(item)
        corps_summary = {"전체": summarize_records(items)}
        for corp_nm in sorted(by_corp):
            corps_summary[corp_nm] = summarize_records(by_corp[corp_nm])
        markets_data[code] = {
            "name": name,
            "total_items": len(items),
            "corps": corps_summary,
        }
    return markets_data, calls


def default_end_date():
    """Day before the earliest daily history in prices.json."""
    try:
        with open(PRICES_PATH, encoding="utf-8") as f:
            history = json.load(f).get("history", [])
        dates = sorted(h["trade_date"] for h in history if h.get("trade_date"))
        if dates:
            return date.fromisoformat(dates[0]) - timedelta(days=1)
    except Exception as e:
        print(f"[WARN] could not read {PRICES_PATH}: {mask_secrets(e)}")
    return datetime.now(KST).date() - timedelta(days=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--start", default=os.environ.get("BACKFILL_START") or "2021-01-01"
    )
    parser.add_argument(
        "--end",
        default=os.environ.get("BACKFILL_END") or "",
        help="inclusive end date; default: day before earliest prices.json history",
    )
    parser.add_argument(
        "--max-calls",
        type=int,
        default=int(os.environ.get("BACKFILL_MAX_CALLS") or "700"),
        help="stop this chunk before exceeding this many API calls",
    )
    parser.add_argument("--sleep", type=float, default=0.05)
    args = parser.parse_args()

    # 최신 시세 수집이 하루 넘게 멈춰 있으면 백필은 양보한다.
    # API가 매달린 동안 백필까지 같은 키로 두드리면 쿼터·부하만 늘고,
    # 시세가 회복되면 다음 예약 실행부터 자동으로 이어서 채운다.
    try:
        with open(PRICES_PATH, encoding="utf-8") as f:
            updated_at = json.load(f).get("updated_at", "")
        stamp = datetime.strptime(updated_at, "%Y-%m-%d %H:%M KST")
        stamp = stamp.replace(tzinfo=KST)
        if datetime.now(KST) - stamp > timedelta(hours=24):
            print(
                f"[SKIP] 최신 시세가 {updated_at}에 멈춰 있어 백필을 쉽니다. "
                "시세 수집이 회복되면 자동으로 재개됩니다."
            )
            return
    except Exception as e:
        print(f"[WARN] 시세 신선도 확인 실패, 백필을 계속합니다: {mask_secrets(e)}")

    start = date.fromisoformat(args.start)
    end = date.fromisoformat(args.end) if args.end else default_end_date()
    if end < start:
        print(f"Nothing to backfill: start={start} end={end}")
        return

    data = load_aggregates()
    processed = set(data["coverage"]["processed_dates"])
    total_days = (end - start).days + 1
    remaining_before = sum(
        1
        for i in range(total_days)
        if (start + timedelta(days=i)).isoformat() not in processed
    )
    if remaining_before == 0:
        # Scheduled runs keep firing after the backfill completes;
        # exit without API calls and without touching the aggregates
        # file so the commit step has nothing to push.
        print(f"Backfill already complete: {start}..{end}, remaining=0")
        return

    if not API_KEY:
        raise SystemExit("DATA_GO_KR_API_KEY 환경변수가 설정되지 않았습니다.")
    print(
        f"Backfill {start}..{end} ({total_days} calendar days), "
        f"{remaining_before} unprocessed, max_calls={args.max_calls}"
    )
    # Rough estimate: ~84% trading days at 7 calls, rest at 1 call.
    print(f"Estimated total calls for remaining range: ~{round(remaining_before * 6.0)}")

    calls = 0
    done_this_run = 0
    trading_days = 0
    skipped_transient = 0
    consecutive_transient = 0
    stop_reason = "range complete"
    current = start
    while current <= end:
        date_str = current.isoformat()
        current += timedelta(days=1)
        if date_str in processed:
            continue
        # Reserve a full trading day's calls so a chunk never half-adds a date.
        if calls > 0 and calls + 7 > args.max_calls:
            stop_reason = f"max_calls={args.max_calls} reached"
            break
        try:
            garak_items, used = fetch_market_trades_counted(date_str, "110001")
            calls += used
            if args.sleep:
                time.sleep(args.sleep)
            if not garak_items:
                consecutive_transient = 0
                processed.add(date_str)
                done_this_run += 1
                continue
            markets_data, used = build_snapshot(date_str, garak_items, args.sleep)
            calls += used
        except ApiError as e:
            calls += getattr(e, 'calls', 0) or 0
            # Transient network errors (timeout/connection after retries):
            # skip this date without marking it processed so a later run
            # retries it, and keep going. Only stop after several in a
            # row, saving whatever this chunk completed.
            if e.transient and not e.fatal:
                consecutive_transient += 1
                skipped_transient += 1
                print(
                    f"[WARN] transient error at {date_str}, skipping for "
                    f"now ({consecutive_transient} in a row): "
                    f"{mask_secrets(e)}"
                )
                if consecutive_transient < 5:
                    continue
            stop_reason = mask_secrets(f"API error at {date_str}: {e}")
            print(f"[STOP] {stop_reason}")
            if e.fatal and done_this_run == 0:
                # Still save (masked) state before exiting so no stale
                # unmasked record remains in the aggregates file.
                data["coverage"]["processed_dates"] = sorted(processed)
                data["updated_at"] = datetime.now(KST).strftime(
                    "%Y-%m-%d %H:%M KST"
                )
                data["last_run"] = {
                    "range": f"{start}..{end}",
                    "api_calls": calls,
                    "processed_this_run": done_this_run,
                    "trading_days_this_run": trading_days,
                    "skipped_transient": skipped_transient,
                    "remaining_unprocessed": remaining_before - done_this_run,
                    "stop_reason": stop_reason,
                }
                save_aggregates(data)
                raise SystemExit(stop_reason)
            break
        consecutive_transient = 0
        add_snapshot(data, date_str, markets_data)
        processed.add(date_str)
        done_this_run += 1
        trading_days += 1
        if done_this_run % 50 == 0:
            print(f"  {date_str}: processed={done_this_run} calls={calls}")

    cov = data["coverage"]
    cov["processed_dates"] = sorted(processed)
    in_range = [d for d in processed if start.isoformat() <= d <= end.isoformat()]
    if in_range:
        cov["start"] = min(cov.get("start") or in_range[0], in_range[0])
        # end_exclusive = day after the latest processed date in this range;
        # the frontend uses it to avoid double-counting daily history.
        latest = max(in_range)
        cov["end_exclusive"] = (
            date.fromisoformat(latest) + timedelta(days=1)
        ).isoformat()
    data["updated_at"] = datetime.now(KST).strftime("%Y-%m-%d %H:%M KST")
    data["last_run"] = {
        "range": f"{start}..{end}",
        "api_calls": calls,
        "processed_this_run": done_this_run,
        "trading_days_this_run": trading_days,
        "skipped_transient": skipped_transient,
        "remaining_unprocessed": remaining_before - done_this_run,
        "stop_reason": stop_reason,
    }
    save_aggregates(data)
    print(
        f"Saved {OUT_PATH}: calls={calls} processed={done_this_run} "
        f"trading={trading_days} remaining={remaining_before - done_this_run} "
        f"stop={mask_secrets(stop_reason)}"
    )


if __name__ == "__main__":
    main()
