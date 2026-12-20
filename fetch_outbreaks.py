import json
import os
import re
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
from urllib.parse import quote, urlparse
import requests


def mask_secrets(text):
    return re.sub(r"((?:serviceKey|api[_-]?key|access[_-]?token)=)[^&\s\"'<>]+", r"\1***", str(text), flags=re.IGNORECASE)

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
    "경주": (35.8562, 129.2247, "경북 경주"),
    "포항": (36.0190, 129.3435, "경북 포항"),
    "영천": (35.9734, 128.9386, "경북 영천"),
    "경산": (35.8251, 128.7415, "경북 경산"),
    "안동": (36.5684, 128.7294, "경북 안동"),
    "구미": (36.1195, 128.3446, "경북 구미"),
    "영주": (36.8057, 128.6241, "경북 영주"),
    "문경": (36.5866, 128.1868, "경북 문경"),
    "예천": (36.6574, 128.4524, "경북 예천"),
    "의성": (36.3525, 128.6971, "경북 의성"),
    "청송": (36.4361, 129.0570, "경북 청송"),
    "영양": (36.6666, 129.1125, "경북 영양"),
    "영덕": (36.4150, 129.3650, "경북 영덕"),
    "청도": (35.6474, 128.7340, "경북 청도"),
    "고령": (35.7266, 128.2632, "경북 고령"),
    "칠곡": (35.9955, 128.4016, "경북 칠곡"),
    "군위": (36.2429, 128.5725, "경북 군위"),
    "봉화": (36.8934, 128.7324, "경북 봉화"),
    "울진": (36.9931, 129.4005, "경북 울진"),
    "창원": (35.2280, 128.6811, "경남 창원"),
    "김해": (35.2285, 128.8894, "경남 김해"),
    "양산": (35.3350, 129.0379, "경남 양산"),
    "거제": (34.8806, 128.6212, "경남 거제"),
    "통영": (34.8544, 128.4331, "경남 통영"),
    "사천": (35.0037, 128.0642, "경남 사천"),
    "창녕": (35.5446, 128.4923, "경남 창녕"),
    "남해": (34.8377, 127.8924, "경남 남해"),
    "하동": (35.0673, 127.7513, "경남 하동"),
    "산청": (35.4156, 127.8734, "경남 산청"),
    "함양": (35.5206, 127.7252, "경남 함양"),
    "거창": (35.6866, 127.9096, "경남 거창"),
    "합천": (35.5666, 128.1658, "경남 합천"),
    "의령": (35.3222, 128.2616, "경남 의령"),
    "목포": (34.8118, 126.3922, "전남 목포"),
    "여수": (34.7604, 127.6622, "전남 여수"),
    "순천": (34.9506, 127.4872, "전남 순천"),
    "광양": (34.9407, 127.6959, "전남 광양"),
    "고흥": (34.6111, 127.2863, "전남 고흥"),
    "보성": (34.7715, 127.0800, "전남 보성"),
    "장흥": (34.6817, 126.9072, "전남 장흥"),
    "강진": (34.6421, 126.7673, "전남 강진"),
    "해남": (34.5734, 126.5987, "전남 해남"),
    "영암": (34.8003, 126.6969, "전남 영암"),
    "무안": (34.9904, 126.4817, "전남 무안"),
    "함평": (35.0659, 126.5167, "전남 함평"),
    "영광": (35.2772, 126.5120, "전남 영광"),
    "장성": (35.3019, 126.7848, "전남 장성"),
    "완도": (34.3111, 126.7550, "전남 완도"),
    "진도": (34.4869, 126.2633, "전남 진도"),
    "곡성": (35.2819, 127.2923, "전남 곡성"),
    "구례": (35.2026, 127.4626, "전남 구례"),
    "전주": (35.8242, 127.1480, "전북 전주"),
    "군산": (35.9677, 126.7368, "전북 군산"),
    "남원": (35.4164, 127.3904, "전북 남원"),
    "고창": (35.4358, 126.7019, "전북 고창"),
    "부안": (35.7318, 126.7330, "전북 부안"),
    "임실": (35.6173, 127.2892, "전북 임실"),
    "순창": (35.3745, 127.1374, "전북 순창"),
    "진안": (35.7918, 127.4248, "전북 진안"),
    "무주": (36.0069, 127.6608, "전북 무주"),
    "장수": (35.6474, 127.5214, "전북 장수"),
    "공주": (36.4465, 127.1190, "충남 공주"),
    "보령": (36.3334, 126.6128, "충남 보령"),
    "서산": (36.7848, 126.4503, "충남 서산"),
    "당진": (36.8932, 126.6285, "충남 당진"),
    "금산": (36.1089, 127.4883, "충남 금산"),
    "서천": (36.0803, 126.6915, "충남 서천"),
    "청양": (36.4592, 126.8023, "충남 청양"),
    "홍성": (36.6014, 126.6608, "충남 홍성"),
    "예산": (36.6828, 126.8487, "충남 예산"),
    "태안": (36.7456, 126.2980, "충남 태안"),
    "보은": (36.4894, 127.7295, "충북 보은"),
    "옥천": (36.3064, 127.5714, "충북 옥천"),
    "영동": (36.1750, 127.7765, "충북 영동"),
    "증평": (36.7854, 127.5815, "충북 증평"),
    "괴산": (36.8154, 127.7875, "충북 괴산"),
    "단양": (36.9846, 128.3656, "충북 단양"),
    "수원": (37.2636, 127.0286, "경기 수원"),
    "성남": (37.4201, 127.1265, "경기 성남"),
    "용인": (37.2411, 127.1776, "경기 용인"),
    "안성": (37.0080, 127.2797, "경기 안성"),
    "오산": (37.1498, 127.0772, "경기 오산"),
    "안양": (37.3943, 126.9568, "경기 안양"),
    "부천": (37.5034, 126.7660, "경기 부천"),
    "광명": (37.4786, 126.8644, "경기 광명"),
    "시흥": (37.3800, 126.8029, "경기 시흥"),
    "안산": (37.3219, 126.8309, "경기 안산"),
    "하남": (37.5393, 127.2149, "경기 하남"),
    "양평": (37.4917, 127.4875, "경기 양평"),
    "가평": (37.8315, 127.5095, "경기 가평"),
    "남양주": (37.6360, 127.2165, "경기 남양주"),
    "구리": (37.5943, 127.1296, "경기 구리"),
    "의정부": (37.7381, 127.0337, "경기 의정부"),
    "양주": (37.7853, 127.0458, "경기 양주"),
    "동두천": (37.9036, 127.0603, "경기 동두천"),
    "포천": (37.8949, 127.2003, "경기 포천"),
    "연천": (38.0966, 127.0750, "경기 연천"),
    "파주": (37.7599, 126.7800, "경기 파주"),
    "고양": (37.6584, 126.8320, "경기 고양"),
    "김포": (37.6152, 126.7156, "경기 김포"),
    "속초": (38.2070, 128.5918, "강원 속초"),
    "동해": (37.5247, 129.1143, "강원 동해"),
    "태백": (37.1641, 128.9856, "강원 태백"),
    "삼척": (37.4499, 129.1652, "강원 삼척"),
    "홍천": (37.6972, 127.8888, "강원 홍천"),
    "양구": (38.1100, 127.9896, "강원 양구"),
    "인제": (38.0696, 128.1706, "강원 인제"),
    "제주": (33.4996, 126.5312, "제주"),
    "서귀포": (33.2541, 126.5601, "제주 서귀포"),
}

# 확진/발생 판별: "유입 차단", "확산 방지" 같은 예방 보도를 확진으로 오인하지 않도록
# 강한 발생 표현과 예방 표현을 분리한다.
STRONG_PATTERNS = [
    r"확진", r"검출", r"양성\s*판정", r"감염\s*(확인|됐|되었)",
    r"첫\s*발생", r"발생\s*확인", r"발생\s*농가", r"피해\s*농가",
    r"발생(?![\s]*(방지|예방|차단))",
]
PREVENT_PATTERNS = [
    r"유입\s*차단", r"차단", r"방역\s*강화", r"예방", r"예찰",
    r"점검", r"교육", r"미발생", r"발생\s*방지", r"확산\s*방지", r"유입\s*방지",
]

# 도 단위 좌표 (시·군을 특정할 수 없는 강한 발생 보도용)
PROVINCE_COORDS = {
    "경기": (37.4138, 127.5183, "경기도"),
    "강원": (37.8228, 128.1555, "강원도"),
    "충북": (36.8000, 127.7000, "충청북도"),
    "충남": (36.5184, 126.8000, "충청남도"),
    "전북": (35.7175, 127.1530, "전북특별자치도"),
    "전남": (34.8679, 126.9910, "전라남도"),
    "경북": (36.4919, 128.8889, "경상북도"),
    "경남": (35.4606, 128.2132, "경상남도"),
    "제주": (33.4890, 126.4983, "제주특별자치도"),
}
PROVINCE_ALIASES = {
    "경기도": "경기", "강원도": "강원", "강원특별자치도": "강원",
    "충청북도": "충북", "충청남도": "충남", "전북특별자치도": "전북",
    "전라북도": "전북", "전라남도": "전남", "경상북도": "경북",
    "경상남도": "경남", "제주특별자치도": "제주",
    "충북": "충북", "충남": "충남", "전북": "전북", "전남": "전남",
    "경북": "경북", "경남": "경남",
}
# 이미 공식 확진 단계에 권역으로 표시된 도 (도 단위 중복 표시 방지)
REPRESENTED_PROVINCES = {"전북", "충남", "전남", "경남", "경북", "경기", "충북"}

# 같은 이름이 두 도에 있는 지역은 도 이름이 붙을 때만 매칭한다.
AMBIGUOUS_REGIONS = {
    "강원 고성": (38.3806, 128.4678, "강원 고성"),
    "경남 고성": (34.9731, 128.3222, "경남 고성"),
    "경기 광주": (37.4294, 127.2550, "경기 광주"),
    "전남 광주": (35.1595, 126.8526, "전남 광주"),
    "광주광역시": (35.1595, 126.8526, "전남 광주"),
}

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
    # 엔티티를 먼저 풀고 태그를 지운다(&lt;img&gt; 이중 인코딩이 태그로 되살아나지 않게).
    cleaned = re.sub(r"<[^>]+>", "", unescape(text or ""))
    return cleaned.replace("<", "").replace(">", "").strip()


def safe_http_url(value) -> str:
    """뉴스 링크는 http/https만 저장한다. javascript:/data: 등은 빈 문자열."""
    url = re.sub(r"[\x00-\x20\x7f]", "", unescape(str(value or "")).strip())
    try:
        parsed = urlparse(url)
    except Exception:
        return ""
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    return url



def title_core(title: str) -> str:
    """Google News 제목 끝의 ' - 언론사' 꼬리를 제거한다 (언론사명의 지역 오탐 방지)."""
    return re.sub(r"\s+-\s+[^-]+$", "", title or "").strip()


def classify_title(core: str) -> str:
    """detected(강한 발생 표현) / watch(예방·차단 보도) / none 으로 분류한다."""
    if any(re.search(pat, core) for pat in STRONG_PATTERNS):
        return "detected"
    if any(re.search(pat, core) for pat in PREVENT_PATTERNS):
        return "watch"
    return "none"


def extract_regions(core: str):
    """제목에서 시·군 지역명을 추출한다. 반환: (지역명 목록, {지역명: 좌표튜플})"""
    found = {}
    for phrase, coord in AMBIGUOUS_REGIONS.items():
        if phrase in core:
            found[phrase.split()[-1]] = coord
    for name in sorted(REGION_COORDS, key=len, reverse=True):
        if name in found:
            continue
        pat = rf"(?<![가-힣]){re.escape(name)}(?:시|군|구)?(?:에서|서도|서|으로|로|의|은|는|이|가|을|를|도)?(?![가-힣])"
        if re.search(pat, core):
            found[name] = REGION_COORDS[name]
    return list(found.keys()), found


def extract_provinces(core: str):
    """도 단위 언급 추출. '강원인접지역'처럼 인접을 뜻하는 표현은 제외한다."""
    found = []
    for alias in sorted(PROVINCE_ALIASES, key=len, reverse=True):
        pat = rf"(?<![가-힣]){re.escape(alias)}(?:도내|서도|서|도|에서|의|은|는|이|가)?(?![가-힣])"
        # '강원인접'은 강원 발생이 아니므로 제외
        if re.search(rf"{re.escape(alias)}인접", core):
            continue
        if re.search(pat, core):
            prov = PROVINCE_ALIASES[alias]
            if prov not in found:
                found.append(prov)
    return found


def fetch_rss_news():
    try:
        resp = requests.get(RSS_URL, timeout=20, headers={"User-Agent": "Mozilla/5.0"})
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
    except Exception as e:
        print(f"[WARN] RSS fetch failed: {mask_secrets(e)}")
        return None

    articles = []
    for item in root.findall("./channel/item")[:40]:
        title = strip_html(item.findtext("title", ""))
        link = safe_http_url(item.findtext("link", ""))
        pub_raw = (item.findtext("pubDate", "") or "").strip()
        source = strip_html(item.findtext("source", ""))

        pub_str = ""
        try:
            dt = parsedate_to_datetime(pub_raw).astimezone(KST)
            pub_str = dt.strftime("%Y-%m-%d")
        except Exception:
            pub_str = pub_raw[:16]

        core = title_core(title)
        matched_regions, _coords = extract_regions(core)
        provinces = extract_provinces(core)
        kind = classify_title(core)

        articles.append({
            "title": title,
            "link": link,
            "date": pub_str,
            "source": source,
            "regions": matched_regions,
            "provinces": provinces,
            "kind": kind,
            "is_alert": kind == "detected",
        })

    articles.sort(key=lambda a: a["date"], reverse=True)
    return articles


def main():
    now_kst = datetime.now(KST)
    articles = fetch_rss_news()
    if not articles:
        # RSS 실패/0건이면 기존 소식과 지도 points를 지우지 않는다.
        # (수집이 비었다고 해서 실제 소식이 사라진 것은 아니므로 파일 자체를 유지)
        if os.path.exists("data/outbreaks.json"):
            print("[WARN] RSS returned no articles; keeping existing data/outbreaks.json unchanged")
            return
        articles = []
    print(f"Fetched {len(articles)} news articles from Google News RSS")

    # 최신 단계: 기존 공식 발생지 + 뉴스에서 새로 감지된 지역 병합
    # - detected(주황): 강한 발생 표현이 있는 신규 시·군
    # - watch(노랑): 예방·차단 보도만 있는 신규 시·군 (확진 아님을 명시)
    latest_points = list(BASE_STAGES[-1]["points"])
    detected_new = {}
    watch_new = {}

    for art in articles:
        core = title_core(art["title"])
        _names, coords = extract_regions(core)
        if art["kind"] == "detected":
            added_city = False
            for r, (lat, lng, full_name) in coords.items():
                if r in CONFIRMED_NAMES:
                    continue
                added_city = True
                if r not in detected_new:
                    detected_new[r] = {
                        "name": f"{full_name} (뉴스 감지)",
                        "lat": lat,
                        "lng": lng,
                        "radius": 13000,
                        "type": "detected",
                        "desc": f"[{art['date']}] {core[:50]}... (뉴스 기반, 공식 확인 필요)",
                        "region": r,
                        "news_title": core,
                        "news_date": art["date"],
                        "news_link": art["link"],
                    }
            if not added_city:
                # 시·군 특정 없이 도 단위 발생 보도면, 아직 표시 안 된 도만 큰 원으로 표시
                for prov in art.get("provinces", []):
                    if prov in REPRESENTED_PROVINCES or prov in detected_new:
                        continue
                    lat, lng, full_name = PROVINCE_COORDS[prov]
                    detected_new[prov] = {
                        "name": f"{full_name} (뉴스 감지)",
                        "lat": lat,
                        "lng": lng,
                        "radius": 30000,
                        "type": "detected",
                        "desc": f"[{art['date']}] {core[:50]}... (도 단위 보도, 공식 확인 필요)",
                        "region": prov,
                        "news_title": core,
                        "news_date": art["date"],
                        "news_link": art["link"],
                    }
        elif art["kind"] == "watch":
            for r, (lat, lng, full_name) in coords.items():
                if r in CONFIRMED_NAMES or r in detected_new or r in watch_new:
                    continue
                watch_new[r] = {
                    "name": f"{full_name} (예방·차단 보도)",
                    "lat": lat,
                    "lng": lng,
                    "radius": 12000,
                    "type": "watch",
                    "desc": f"[{art['date']}] 예방·차단 보도 (확진 아님): {core[:50]}...",
                    "region": r,
                    "news_title": core,
                    "news_date": art["date"],
                    "news_link": art["link"],
                }

    # 같은 지역이 확진 감지로 승격됐으면 watch 중복 제거
    for r in list(watch_new):
        if r in detected_new:
            del watch_new[r]

    latest_points.extend(detected_new.values())
    latest_points.extend(watch_new.values())

    summary_parts = []
    if detected_new:
        summary_parts.append(
            f"뉴스에서 신규 발생 언급 지역({', '.join(detected_new.keys())})이 감지되었습니다. 실제 확진 여부는 기사 링크에서 확인하세요."
        )
    if watch_new:
        summary_parts.append(
            f"예방·차단 보도가 나온 지역({', '.join(watch_new.keys())})은 노란 원으로 표시했습니다 (확진 아님)."
        )
    if summary_parts:
        latest_summary = " ".join(summary_parts)
    else:
        latest_summary = "강원도 내 공식 발생은 미확인 상태입니다. 4시간마다 뉴스 RSS를 통해 신규 발생·예방 보도를 자동 추적합니다."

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
        "new_watch_count": len(watch_new),
        "stages": stages,
        "news": articles[:40]  # 상한 40건, 매 실행 교체 저장 (누적 아님),
    }

    os.makedirs("data", exist_ok=True)
    with open("data/outbreaks.json", "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"Saved data/outbreaks.json (new_detected={len(detected_new)}, new_watch={len(watch_new)}, news={len(result['news'])})")


if __name__ == "__main__":
    main()
