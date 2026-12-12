#!/usr/bin/env python3
"""안드로이드 앱 푸시 알림용 작은 요약 파일(data/alerts.json) 생성.

prices.json(수 MB)을 폰이 주기적으로 내려받지 않도록, 알림 판단에 필요한
값만 추린다. update-prices 워크플로우가 가격·소식 수집 뒤에 실행한다.
"""
import json
import os
from datetime import datetime, timedelta, timezone

KST = timezone(timedelta(hours=9))

GANGWON_REGIONS = {
    "춘천", "원주", "강릉", "동해", "태백", "속초", "삼척", "홍천", "횡성",
    "영월", "평창", "정선", "철원", "화천", "양구", "인제", "고성", "양양",
}


def load(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return default


def virus_news(outbreaks):
    """신규 바이러스 뉴스 전체(확진·예방 구분). 앱이 처음 본 것만 푸시한다."""
    items = []
    for art in outbreaks.get("news", [])[:20]:
        regions = sorted(set(art.get("regions") or []))
        items.append({
            "title": art.get("title", ""),
            "date": art.get("date", ""),
            "link": art.get("link", ""),
            "kind": art.get("kind", ""),
            "regions": regions,
            "source": art.get("source", ""),
        })
    return items


def gangwon_detected_news(outbreaks):
    items = []
    for art in outbreaks.get("news", []):
        if art.get("kind") != "detected":
            continue
        regions = set(art.get("regions") or [])
        provinces = set(art.get("provinces") or [])
        title = art.get("title", "")
        # 제목의 "강원 인접지역" 같은 표현까지 잡으면 오알림이 되므로
        # 지역·도 추출 결과만으로 판단한다.
        if not (regions & GANGWON_REGIONS or "강원" in provinces):
            continue
        items.append({
            "title": title,
            "date": art.get("date", ""),
            "link": art.get("link", ""),
            "regions": sorted(regions & GANGWON_REGIONS),
        })
    return items[:10]


def eastern5_avg(markets, market_code):
    market = (markets or {}).get(market_code) or {}
    corps = market.get("corps") or {}
    # 기본 시장(부산 반여)의 '전체' 법인 찰토마토 5kg 평균을 대표값으로 쓴다.
    entry = ((corps.get("전체") or {}).get("eastern") or {}).get("5kg") or {}
    return market.get("name", ""), entry.get("avg")


def price_summary(prices):
    market_code = prices.get("default_market") or "210009"
    trade_date = prices.get("trade_date", "")
    name, avg = eastern5_avg(prices.get("markets"), market_code)
    prev_date, prev_avg = "", None
    for h in sorted(prices.get("history", []), key=lambda x: x.get("trade_date", "")):
        if h.get("trade_date", "") >= trade_date:
            continue
        _, a = eastern5_avg(h.get("markets"), market_code)
        if a:
            prev_date, prev_avg = h["trade_date"], a
    pct = None
    if avg and prev_avg:
        pct = round((avg - prev_avg) / prev_avg * 100, 1)
    return {
        "trade_date": trade_date,
        "market": name,
        "variety": "찰토마토 5kg",
        "avg": avg,
        "prev_date": prev_date,
        "prev_avg": prev_avg,
        "pct": pct,
    }


def main():
    prices = load("data/prices.json", {})
    outbreaks = load("data/outbreaks.json", {})
    result = {
        "updated_at": datetime.now(KST).strftime("%Y-%m-%d %H:%M KST"),
        "gangwon_detected": gangwon_detected_news(outbreaks),
        "virus_news": virus_news(outbreaks),
        "price": price_summary(prices),
    }
    os.makedirs("data", exist_ok=True)
    with open("data/alerts.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"Saved data/alerts.json (gangwon={len(result['gangwon_detected'])}, "
          f"virus_news={len(result['virus_news'])}, "
          f"price_pct={result['price']['pct']})")


if __name__ == "__main__":
    main()
