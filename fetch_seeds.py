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
        "name": "도태랑 다이아 (도태랑 계열)",
        "category": "동양계",
        "meta": "분홍색 찰토마토 · 식미·당도 우수",
        "desc": "국내 찰토마토 대표 계통으로 과육이 쫀득하고 당산비 균형이 좋아 직거래 및 도매시장 선호도가 높습니다. 저온기 착과력과 비대력이 안정적입니다.",
        "note": "수경 관리 팁: 과습 시 열과가 생길 수 있어 흐린 날 관수량 조절과 칼슘 공급이 중요합니다."
    },
    {
        "name": "다볼 (Dabol)",
        "category": "동양계",
        "meta": "분홍색 찰토마토 · 다수확·저온 신장성",
        "desc": "겨울·촉성 재배에서 저온 착과성과 수량성이 뛰어나 시설 농가에서 널리 쓰입니다. 과형이 균일하고 초세가 안정적입니다.",
        "note": "유의사항: 초세가 강해질 수 있어 초기 질소 과다를 피하고 적정 EC 관리가 필요합니다."
    },
    {
        "name": "TY올스타 / TY트러스트 계열",
        "category": "동양계",
        "meta": "TYLCV(황화잎말림) 내병성 찰토마토",
        "desc": "담배가루이가 옮기는 황화잎말림바이러스(TYLCV) 저항성을 갖춘 동양계 품종군으로, 여름·억제 작기나 가루이 밀도가 높은 시기에 유리합니다.",
        "note": "유의사항: TYLCV 저항성 품종이라도 ToBRFV와는 별개이므로 접촉 방역은 동일하게 유지해야 합니다."
    },
    {
        "name": "데프니스 (Daphnis)",
        "category": "서양계",
        "meta": "적색 완숙토마토 · 수경재배 대표 유럽계",
        "desc": "네덜란드계 완숙토마토 중 국내 수경재배 하우스에서 가장 널리 재배되는 품종 중 하나입니다. 경도와 저장성이 뛰어나고 200~230g 내외의 균일한 과형을 유지합니다.",
        "note": "수경 관리 팁: 연속 착과력이 좋아 화방별 적과와 충분한 일조·양액 밸런스를 맞추면 상품과율이 높습니다."
    },
    {
        "name": "메를리스 / 엔자(Enza) 완숙 계열",
        "category": "서양계",
        "meta": "적색 완숙 · 고경도·장기재배 적합",
        "desc": "장기 수경재배에 맞춰 육성된 유럽계 품종군으로, 상단 화방까지 과실 크기 편차가 적고 꼭지 빠짐·열과에 비교적 강합니다.",
        "note": "유의사항: 겨울철 저일조기에는 착색 지연을 막기 위해 야간 온도 편차와 환기 관리를 신경 써야 합니다."
    },
    {
        "name": "타이탄 / 카프리 (대과 완숙 계열)",
        "category": "서양계",
        "meta": "적색 대과종 · 단단한 과육·운송성 강점",
        "desc": "과실이 크고 단단해 장거리 도매시장(부산 등) 출하 시 물러짐이 적습니다. 생식용뿐 아니라 식자재·가공 수요에도 두루 쓰입니다.",
        "note": "유의사항: 대과 특성상 칼슘 결핍(배꼽썩음과) 예방을 위해 배지 수분 급변을 피해야 합니다."
    },
    {
        "name": "ToBRFV 저항성 신품종 (HR / IR 표기)",
        "category": "ToBRFV 저항성",
        "meta": "글로벌 종묘사(신젠타·바스프·엔자·리크즈완 등) 신규 라인업",
        "desc": "기존 토마토 모자이크 저항성(Tm-2²)만으로는 ToBRFV 감염을 막기 어렵기 때문에, 최근 종묘사들이 ToBRFV 고도저항성(HR) 또는 중도저항성(IR) 품종을 공급하고 있습니다.",
        "note": "도입 시 체크: 육묘장 주문 전 공식 카탈로그의 ToBRFV(HR/IR) 표기와 무병 종자 검정 여부를 확인하고, 저항성 품종이라도 인부·도구 소독은 병행해야 합니다."
    }
]

# 품종 대표 사진 (실제 품종 사진이 아닌 계통 대표 이미지, 출처 표기)
SEED_PHOTOS = [
    {
        "src": "./assets/seeds/seed-pink.jpg",
        "credit": "colleen_taugher · CC BY",
        "source_url": "https://www.flickr.com/photos/70268842@N00/3895010111",
        "title": "Pink Tomatoes"
    },
    {
        "src": "./assets/seeds/seed-vine-pink.jpg",
        "credit": "ndrwfgg · CC BY",
        "source_url": "https://www.flickr.com/photos/69024001@N00/66458067",
        "title": "tomatoes"
    },
    {
        "src": "./assets/seeds/seed-greenhouse.jpg",
        "credit": "U.S. Department of Agriculture · CC0 1.0",
        "source_url": "https://www.rawpixel.com/image/8731904/photo-image-plant-public-domain",
        "title": "Tomato plants, greenhouse farming"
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
        "title": "starr-220617-0294-Solanum_lycopersicum-fruit-Hydroponics_Greenhouse_Sand_Island-Midway_Atoll"
    },
    {
        "src": "./assets/seeds/seed-large.jpg",
        "credit": "Muffet · CC BY",
        "source_url": "https://www.flickr.com/photos/53133240@N00/6968186647",
        "title": "pile of red"
    },
    {
        "src": "./assets/seeds/seed-seedlings.jpg",
        "credit": "jspatchwork · CC BY",
        "source_url": "https://www.flickr.com/photos/23126594@N00/388148303",
        "title": "20070212 tomato seedlings"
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
        "src": "./assets/seeds/seed-cherry.jpg",
        "credit": "F. D. Richards · CC BY-SA",
        "source_url": "https://www.flickr.com/photos/50697352@N00/52337849395",
        "title": "Solanum lycopersicum 'Gardener’s Delight' WW36 Tomato g2-"
    },
    "ToBRFV 저항성": {
        "src": "./assets/seeds/seed-seedlings2.jpg",
        "credit": "RuTemple · CC BY",
        "source_url": "https://www.flickr.com/photos/25328365@N00/2422194072",
        "title": "seedlings-0414"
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