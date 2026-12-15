import json
import os
import re
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
import requests


def mask_secrets(text):
    return re.sub(r"((?:serviceKey|api[_-]?key|access[_-]?token)=)[^&\s\"'<>]+", r"\1***", str(text), flags=re.IGNORECASE)

KST = timezone(timedelta(hours=9))

# 기본 토마토 주요 종자 카탈로그 (수경재배 기준)
BASE_SEEDS = [
    {
        "name": "도태랑 다이아",
        "category": "동양계",
        "meta": "분홍 찰토마토 · 과중 230~240g · 코레곤",
        "fruit": "과실 모습: 분홍빛, 둥글고 살짝 납작한 대과. 완숙하면 선홍빛이 돌아요.",
        "desc": "당도와 식미가 우수한 완숙형 찰토마토예요. 잎곰팡이병에 강한 내병계로 알려져 있고, 착과성과 과비대력이 좋아요.",
        "note": "유의사항: 극단적인 저온에서는 기형과가 생길 수 있어요. 야간온도는 최저 12°C 이상을 지켜 주세요.",
        "official_url": "https://www.hortitimes.com/news/articleViewAmp.html?idxno=30729",
        "official_label": "도태랑 다이아 재배 기사 보기"
    },
    {
        "name": "다볼 (Tabol)",
        "category": "서양계",
        "meta": "적색 완숙 · 과중 200~250g · 동오시드",
        "fruit": "과실 모습: 선명한 적색, 둥글고 단단한 대과. 경도가 좋아 저장성이 뛰어나요.",
        "desc": "장기재배에 맞는 무한생장형으로 복합내병성을 갖췄고, 황화잎말림바이러스(TYLCV) 저항성이 검증된 품종이에요.",
        "note": "유의사항: 핑크계 찰토마토가 아니라 적색계예요. 출하처 선호 색상을 먼저 확인하세요.",
        "official_url": "http://www.aflnews.co.kr/news/articleView.html?idxno=128020",
        "official_label": "동오시드 다볼 소개 보기"
    },
    {
        "name": "TY트러스트",
        "category": "서양계",
        "meta": "적색 완숙 · 내바이러스성 유럽계",
        "fruit": "과실 모습: 적색, 과형이 고르고 과육이 단단해 슬라이스용으로 좋아요.",
        "desc": "햄버거·샌드위치용으로 선호되는 단단한 유럽계 품종이에요. 자체 당도는 낮은 편이라 생식용 찰토마토와는 용도가 달라요.",
        "note": "유의사항: 예전에 적혀 있던 TY올스타는 방울토마토 품종이라 뺐어요. TY 표기가 황화잎말림 저항성인지 카탈로그에서 확인하세요.",
        "official_url": "https://kind.krx.co.kr/external/2026/08/14/003523/20260814012414/11012.htm",
        "official_label": "TY트러스트 재배 사례 보기"
    },
    {
        "name": "데프니스 (Dafnis)",
        "category": "서양계",
        "meta": "적색 완숙 · 과중 220~250g · 신젠타",
        "fruit": "과실 모습: 진한 적색, 둥글고 살짝 납작해요. 착색이 균일하고 골패임이 적어요.",
        "desc": "국내 수경재배에서 널리 쓰이는 유럽계 완숙토마토예요. 황화잎말림바이러스에 중도저항성을 보이고 경도와 저장성이 좋아요.",
        "note": "수경 관리 팁: 화방별 적과와 양액 밸런스를 맞추면 상품과율이 높아요.",
        "official_url": "https://agronom.cc/en/sorta/solanum-lycopersicum/dafnis",
        "official_label": "데프니스 품종 정보 보기"
    },
    {
        "name": "메를리스 (Merlice)",
        "category": "서양계",
        "meta": "적색 송이형 · 과중 150~160g · 바이엘 드루이터",
        "fruit": "과실 모습: 적색 둥근 과실이 송이(화방)로 고르게 달려요. 낱개·송이 수확 모두 가능해요.",
        "desc": "대형 송이형 중 생산성이 높은 품종으로, 흰가루병 저항성과 열과 내성이 강점이에요.",
        "note": "유의사항: 데프니스보다 과실이 작아요(150~160g). 대과 출하가 목표면 과중을 먼저 비교하세요.",
        "official_url": "https://www.vegetables.bayer.com/gb/en-uk/products/tomato/details.html/tomato_merlice_united_kingdom_deruiter_all_high-tech_glasshouse_all.html",
        "official_label": "바이엘 공식 메를리스 사진·정보 보기"
    },
    {
        "name": "카프리 (Cappricia RZ)",
        "category": "서양계",
        "meta": "적색 송이형 · 과중 110~120g · 리크즈완",
        "fruit": "과실 모습: 진한 적색, 둥글고 윤기 있는 중소과가 납작한 송이로 달려요.",
        "desc": "송이 모양이 고르고 당도(Brix 4.7 안팎)가 좋은 품종이에요. 열과에 강하고 저장성이 좋아요.",
        "note": "유의사항: 대과종이 아니에요. 과실이 135g을 넘게 굵어지면 열과 위험이 커져요.",
        "official_url": "https://www.hortidaily.com/article/6004479/endurance-of-cappricia-rz-makes-the-difference/",
        "official_label": "카프리 재배 기사 보기"
    },
    {
        "name": "ToBRFV 저항성 신품종 (HR / IR 표기)",
        "category": "ToBRFV 저항성",
        "meta": "엔자 HREZ 등 글로벌 종묘사 신규 라인업",
        "fruit": "과실 모습: 품종마다 달라요. 도입 전 공식 카탈로그 사진으로 과형·과중을 꼭 확인하세요.",
        "desc": "토마토갈색주름과실바이러스(ToBRFV)에 고도저항성(HR) 또는 중도저항성(IR)을 갖춘 품종이 공급되고 있어요. 엔자자덴은 HREZ 표기로 구분해요.",
        "note": "도입 시 체크: 육묘장 주문 전 공식 카탈로그의 ToBRFV(HR/IR) 표기와 무병 종자 검정 여부를 확인하고, 저항성 품종이라도 도구 소독은 병행하세요.",
        "official_url": "https://webkiosk.enzazaden.com/vegetable-seed-catalogue/56495022/65",
        "official_label": "엔자자덴 공식 카탈로그 보기"
    }
]

# 품종 대표 사진: 종묘사 공식 사진은 저작권 때문에 직접 넣지 않고, 과실 형태가 맞는 CC 사진 + 공식 링크로 안내
SEED_PHOTOS = [
    {
        "src": "./assets/seeds/seed-pink.jpg",
        "credit": "colleen_taugher · CC BY",
        "source_url": "https://www.flickr.com/photos/70268842@N00/3895010111",
        "title": "Pink Tomatoes"
    },
    {
        "src": "./assets/seeds/seed-beef.jpg",
        "credit": "Andy Li · CC0",
        "source_url": "https://commons.wikimedia.org/wiki/File:Beef_Tomatoes_-_The_Fruit_Bowl,_Brighton_2024-03-16.jpg",
        "title": "Beef Tomatoes"
    },
    {
        "src": "./assets/seeds/seed-large.jpg",
        "credit": "Muffet · CC BY",
        "source_url": "https://www.flickr.com/photos/53133240@N00/6968186647",
        "title": "pile of red"
    },
    {
        "src": "./assets/seeds/seed-red-vine.jpg",
        "credit": "Jnzl's Photos · CC BY",
        "source_url": "https://www.flickr.com/photos/102748040@N03/20439257544",
        "title": "Red tomato on vine"
    },
    {
        "src": "./assets/seeds/seed-hydro.jpg",
        "credit": "Starr Environmental · CC BY",
        "source_url": "https://www.flickr.com/photos/97499887@N06/52457709445",
        "title": "Hydroponics greenhouse tomato fruit"
    },
    {
        "src": "./assets/seeds/seed-cherry.jpg",
        "credit": "F. D. Richards · CC BY-SA",
        "source_url": "https://www.flickr.com/photos/50697352@N00/52337849395",
        "title": "Gardener's Delight tomato"
    },
    {
        "src": "./assets/seeds/seed-large.jpg",
        "credit": "Muffet · CC BY",
        "source_url": "https://www.flickr.com/photos/53133240@N00/6968186647",
        "title": "pile of red"
    }
]
SEED_CATEGORY_PHOTOS = {
    "동양계": {
        "src": "./assets/seeds/seed-pink.jpg",
        "credit": "colleen_taugher · CC BY",
        "source_url": "https://www.flickr.com/photos/70268842@N00/3895010111",
        "title": "Pink Tomatoes"
    },
    "서양계": {
        "src": "./assets/seeds/seed-large.jpg",
        "credit": "Muffet · CC BY",
        "source_url": "https://www.flickr.com/photos/53133240@N00/6968186647",
        "title": "pile of red"
    },
    "ToBRFV 저항성": {
        "src": "./assets/seeds/seed-hydro.jpg",
        "credit": "Starr Environmental · CC BY",
        "source_url": "https://www.flickr.com/photos/97499887@N06/52457709445",
        "title": "Hydroponics greenhouse tomato fruit"
    }
}
for _i, _seed in enumerate(BASE_SEEDS):
    _seed["photo"] = SEED_PHOTOS[_i]

def fetch_seed_news(query: str, max_items: int = 3):
    encoded = urllib.parse.quote(query)
    url = f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
    results = []
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        for item in root.findall(".//item")[:max_items]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            if not title:
                continue
            cat = "ToBRFV 저항성" if ("ToBRFV" in title or "저항성" in title or "바이러스" in title) else "서양계"
            if "찰토마토" in title or "도태랑" in title or "동양" in title:
                cat = "동양계"
            results.append({
                "name": f"[최신 소식] {title}",
                "category": cat,
                "meta": f"자동 수집 종자·신품종 동향 ({pub_date[:16]})",
                "desc": "구글 뉴스 RSS에서 매일 오전 자동으로 수집된 토마토 신품종·저항성 종자 관련 최신 소식입니다. 제목을 누르면 원문 기사로 이동합니다.",
                "note": "신규 품종 도입 시에는 반드시 육묘장·종묘사 공식 카탈로그의 내병성(HR/IR) 표기를 최종 확인하세요.",
                "link": link,
                "photo": SEED_CATEGORY_PHOTOS.get(cat)
            })
    except Exception as e:
        print(f"[WARN] seed news fetch failed: {mask_secrets(e)}")
    return results


def main():
    now_kst = datetime.now(KST)
    items = list(BASE_SEEDS)

    # 매일 최신 토마토 신품종 / ToBRFV 저항성 종자 소식을 자동 추가
    news_items = fetch_seed_news("토마토 신품종 OR ToBRFV 저항성 품종", max_items=3)
    items.extend(news_items)

    payload = {
        "updated_at": now_kst.strftime("%Y-%m-%d %H:%M KST"),
        "count": len(items),
        "items": items
    }

    os.makedirs("data", exist_ok=True)
    out_path = "data/seeds.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)

    print(f"Saved {out_path} ({len(items)} items)")


if __name__ == "__main__":
    main()