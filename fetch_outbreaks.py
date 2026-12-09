import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from urllib.parse import quote
import requests

KST = timezone(timedelta(hours=9))

# Google News RSS (API 키 불필요)
RSS_QUERY = '"토마토갈색주름과실바이러스" OR "ToBRFV" OR "토마토 바이러스"'
RSS_URL = f"https://news.google.com/rss/search?q={quote(RSS_QUERY)}&hl=ko&gl=KR&ceid=KR:ko"

# 주요 시·군 좌표 매핑표 (강원·충북·경기 인접 지역 및 전국 토마토 주산지)
REGION_COORDS = {
    "김제": (35.8036, 126.8807, "전북 김제"),
    "익산": (35.9483, 126.9576, "전북 익산"),
    "정읍": (35.5699, 126.8560, "전북 정읍"),
    "완주": (35.9047, 127.1620, "전북 완주"),
    "부여": (36.2757, 126.9098, "충남 부여"),
    "논산": (36.1872, 127.0987, "충남 논산"),
    "천안": (36.8151, 127.1139, "충남 천안"),
    "아산": (36.7898, 127.0018, "충남 아산"),
    "담양": (35.3212, 126.9882, "전남 담양"),
    "화순": (35.0645, 126.9866, "전남 화순"),
    "나주": (35.0158, 126.7108, "전남 나주"),
    "함안": (35.2725, 128.4065, "경남 함안"),
    "진주": (35.1800, 128.1076, "경남 진주"),
    "밀양": (35.5038, 128.7467, "경남 밀양"),
    "상주": (36.4109, 128.1591, "경북 상주"),
    "성주": (35.9191, 128.2829, "경북 성주"),
    "김천": (36.1398, 128.1136, "경북 김천"),
    "화성": (37.1995, 126.8312, "경기 화성"),
    "평택": (36.9921, 127.1129, "경기 평택"),
    "이천": (37.2723, 127.4350, "경기 이천"),
    "여주": (37.2983, 127.6373, "경기 여주"),
    "청주": (36.6424, 127.4890, "충북 청주"),
    "진천": (36.8554, 127.4355, "충북 진천"),
    "음성": (36.9403, 127.6905, "충북 음성"),
    "충주": (36.9910, 127.9259, "충북 충주"),
    "제천": (37.1326, 128.1910, "충북 제천"),
    "원주": (37.3422, 127.9202, "강원 원주"),
    "횡성": (37.4917, 127.9850, "강원 횡성"),
    "영월": (37.1837, 128.4618, "강원 영월"),
    "평창": (37.3705, 128.3900, "강원 평창"),
    "정선": (37.3806, 128.6608, "강원 정선"),
    "춘천": (37.8813, 127.7298, "강원 춘천"),
    "강릉": (37.7519, 128.8761, "강원 강릉"),
    "철원": (38.1466, 127.3133, "강원 철원"),
    "화천": (38.1062, 127.7082, "강원 화천"),
    "부산": (35.1796, 129.0756, "부산"),
    "대구": (35.8714, 128.6014, "대구"),
    "대전": (36.3504, 127.3845, "대전"),
    "세종": (36.4800, 127.2890, "세종"),
}

# 확진/발생 판별 키워드 (단순 예방/교육 기사 필터링용)
ALERT_KEYWORDS = ["확진", "발생", "검출", "확산", "양성", "감염", "유입"]
PREVENT_ONLY_KEYWORDS = ["예찰", "예방", "차단", "교육", "점검", "미발생"]

# 기본 공식 타임라인 (2026.10 ~ 2026.12 초)
BASE_STAGES = [
    {
        "date": "2026.10 중순",
        "summary": "전북 김제 시설하우스에서 국내 최초 토마토갈색주름과실바이러스(ToBRFV) 확진 보고.",
        "points": [
            {"name": "전북 김제 (최초 발생)", "lat": 35.8036, "lng": 126.8807, "radius": 14000, "type": "confirmed", "desc": "국내 첫 확진 (2026.10)"}
        ],
    },
    {
        "date": "2026.11 초",
        "summary": "전북·전남·충남권 주요 토마토 주산지 육묘·유통 경로를 따라 인접 시군으로 확산 시작.",
        "points": [
            {"name": "전북 김제", "lat": 35.8036, "lng": 126.8807, "radius": 18000, "type": "confirmed", "desc": "초기 집중 발생지"},
            {"name": "충남 부여·논산권", "lat": 36.2757, "lng": 126.9098, "radius": 15000, "type": "confirmed", "desc": "충남권 시설단지 확산"},
            {"name": "전남 담양·화순권", "lat": 35.3212, "lng": 126.9882, "radius": 13000, "type": "confirmed", "desc": "호남권 확산"},
        ],
    },
    {
        "date": "2026.11 하순",
        "summary": "경남·경북 등 영남권 시설하우스 단지로 확산하며 전국 단위 방역 비상 단계 격상.",
        "points": [
            {"name": "전북 김제", "lat": 35.8036, "lng": 126.8807, "radius": 18000, "type": "confirmed", "desc": "초기 집중 발생지"},
            {"name": "충남 부여·논산권", "lat": 36.2757, "lng": 126.9098, "radius": 17000, "type": "confirmed", "desc": "충남권 확산"},
            {"name": "전남권", "lat": 35.3212, "lng": 126.9882, "radius": 15000, "type": "confirmed", "desc": "호남권 확산"},
            {"name": "경남 함안·진주권", "lat": 35.2725, "lng": 128.4065, "radius": 15000, "type": "confirmed", "desc": "영남권 확산"},
            {"name": "경북 상주·성주권", "lat": 36.4109, "lng": 128.1591, "radius": 13000, "type": "confirmed", "desc": "경북권 확산"},
        ],
    },
    {
        "date": "2026.12 초",
        "summary": "전국 8개 시도 580여 개 농가로 확산. 강원 인접 지역인 경기(화성) 및 충북 지역에서도 확진 사례 보고.",
        "points": [
            {"name": "전북 김제", "lat": 35.8036, "lng": 126.8807, "radius": 20000, "type": "confirmed", "desc": "최초 발생 및 확산"},
            {"name": "충남권", "lat": 36.2757, "lng": 126.9098, "radius": 18000, "type": "confirmed", "desc": "충남 주산지"},
            {"name": "전남권", "lat": 35.3212, "lng": 126.9882, "radius": 16000, "type": "confirmed", "desc": "전남 주산지"},
            {"name": "경남권", "lat": 35.2725, "lng": 128.4065, "radius": 16000, "type": "confirmed", "desc": "경남 주산지"},
            {"name": "경북권", "lat": 36.4109, "lng": 128.1591, "radius": 15000, "type": "confirmed", "desc": "경북 주산지"},
            {"name": "경기 화성", "lat": 37.1995, "lng": 126.8312, "radius": 15000, "type": "confirmed", "desc": "수도권 확진 보고 (인접 도)"},
            {"name": "충북 청주·진천권", "lat": 36.6424, "lng": 127.4890, "radius": 15000, "type": "confirmed", "desc": "충북 확진 보고 (강원 인접)"},
        ],
    },
]

CONFIRMED_NAMES = {"김제", "부여", "논산", "담양", "화순", "함안", "진주", "상주", "성주", "화성", "청주", "진천"}


def strip_html(text: str) -> str:
    return re.sub(r"<[^>]+>", "", text or "").strip()


def fetch_rss_news():
    try:
        resp = requests.get(RSS_URL, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
    except Exception as e:
        print(f"[WARN] RSS fetch failed: {e}")
        return []

    articles = []
    for item in root.findall("./channel/item")[:25]:
        title = strip_html(item.findtext("title", ""))
        link = (item.findtext("link", "") or "").strip()
        pub_raw = (item.findtext("pubDate", "") or "").strip()
        source = strip_html(item.findtext("source", ""))

        pub_str = ""
        try:
            dt = parsedate_to_datetime(pub_raw).astimezone(KST)
            pub_str = dt.strftime("%Y-%m-%d")
        except Exception:
            pub_str = pub_raw[:16]

        matched_regions = [r for r in REGION_COORDS.keys() if r in title]
        has_alert = any(k in title for k in ALERT_KEYWORDS)
        is_prevent_only = (not has_alert) and any(k in title for k in PREVENT_ONLY_KEYWORDS)

        articles.append({
            "title": title,
            "link": link,
            "date": pub_str,
            "source": source,
            "regions": matched_regions,
            "is_alert": has_alert and not is_prevent_only,
        })

    return articles


def main():
    now_kst = datetime.now(KST)
    articles = fetch_rss_news()
    print(f"Fetched {len(articles)} news articles from Google News RSS")

    # 최신 단계: 기존 공식 발생지 + 뉴스에서 새로 감지된 지역 병합
    latest_points = list(BASE_STAGES[-1]["points"])
    detected_new = {}

    for art in articles:
        if not art["is_alert"]:
            continue
        for r in art["regions"]:
            if r in CONFIRMED_NAMES:
                continue
            if r not in detected_new:
                lat, lng, full_name = REGION_COORDS[r]
                detected_new[r] = {
                    "name": f"{full_name} (뉴스 감지)",
                    "lat": lat,
                    "lng": lng,
                    "radius": 13000,
                    "type": "detected",
                    "desc": f"[{art['date']}] {art['title'][:50]}...",
                }

    latest_points.extend(detected_new.values())

    if detected_new:
        new_list = ", ".join(detected_new.keys())
        latest_summary = f"자동 뉴스 추적 결과 신규 언급 지역({new_list})이 감지되었습니다. 하단 최신 기사 링크에서 실제 확진 여부를 확인하세요."
    else:
        latest_summary = "강원도 내 공식 발생은 미확인 상태입니다. 매일 오전 8시 뉴스 RSS를 통해 신규 발생 보도를 자동 추적합니다."

    stages = BASE_STAGES + [
        {
            "date": now_kst.strftime("%Y.%m.%d (최신)"),
            "summary": latest_summary,
            "points": latest_points,
        }
    ]

    result = {
        "updated_at": now_kst.strftime("%Y-%m-%d %H:%M KST"),
        "new_detected_count": len(detected_new),
        "stages": stages,
        "news": articles[:8],
    }

    os.makedirs("data", exist_ok=True)
    with open("data/outbreaks.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"Saved data/outbreaks.json (new_detected={len(detected_new)}, news={len(result['news'])})")


if __name__ == "__main__":
    main()
