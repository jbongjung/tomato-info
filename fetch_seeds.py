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

# 국내 주요 토마토 품종 (찰·완숙·송이형·방울·컬러·저항성). 공식 사진을 베끼지 않고 과실 특징만 참고한 스케치 사용
BASE_SEEDS = [
    {
        "name": "도태랑 다이아",
        "category": "동양계",
        "meta": "분홍 찰토마토 · 과중 230~240g · 코레곤",
        "fruit": "과실 모습: 분홍빛, 둥글고 살짝 납작한 대과. 은은한 광택, 꼭지 골 얕음",
        "desc": "당도와 식미가 우수한 완숙형 찰토마토. 잎곰팡이병에 강한 내병계로 착과성과 과비대력이 좋아요.",
        "note": "유의사항: 극단적인 저온에서는 기형과가 생길 수 있어 야간 12°C 이상 지켜주세요.",
        "official_url": "https://www.hortitimes.com/news/articleViewAmp.html?idxno=30729",
        "official_label": "도태랑 다이아 재배 기사 보기",
        "photo": {
            "src": "./assets/seeds/sketch-dotaerang.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "도태랑 다이아 스케치"
        }
    },
    {
        "name": "슈퍼도태랑",
        "category": "동양계",
        "meta": "분홍 찰토마토 · 과중 220~240g · 코레곤",
        "fruit": "과실 모습: 분홍빛 대과, 과번무가 적고 지퍼과·기형과 적음",
        "desc": "오래 재배돼 온 도태랑 계열 대표 품종. 조생 대과종으로 재배가 쉬운 편이에요.",
        "note": "유의사항: TYLCV에는 감수성으로 보고돼 있어 매개충 방제가 중요해요.",
        "official_url": "https://www.online-rpd.org/journal/view.php?number=1746&viewtype=pubreader",
        "official_label": "슈퍼도태랑 연구 자료 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink2.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "슈퍼도태랑 스케치"
        }
    },
    {
        "name": "도태랑솔라",
        "category": "동양계",
        "meta": "도색계(분홍) 찰토마토 · 코레곤",
        "fruit": "과실 모습: 분홍빛 둥근 대과",
        "desc": "경기 광주 등 시설재배지에서 재배 사례가 보고된 도태랑 계열 품종이에요.",
        "note": "유의사항: TYLCV 감염이 높게 나타난 시험 사례가 있어 바이러스 방제를 병행하세요.",
        "official_url": "https://www.online-rpd.org/journal/view.php?number=1746&viewtype=pubreader",
        "official_label": "도태랑솔라 재배 사례 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink3.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "도태랑솔라 스케치"
        }
    },
    {
        "name": "도태랑마스터",
        "category": "동양계",
        "meta": "분홍 찰토마토 · 다끼이종묘",
        "fruit": "과실 모습: 분홍빛 대과",
        "desc": "시들음병 race 1 저항성 품종으로 연구에 사용된 도태랑 계열이에요.",
        "note": "유의사항: 저항성 범위는 카탈로그에서 다시 확인하세요.",
        "official_url": "https://koreascience.or.kr/article/JAKO201228448584441.pdf",
        "official_label": "도태랑마스터 연구 자료 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink4.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "도태랑마스터 스케치"
        }
    },
    {
        "name": "도태랑시즌",
        "category": "동양계",
        "meta": "분홍 찰토마토 · 도태랑 계열",
        "fruit": "과실 모습: 분홍빛 둥근 대과",
        "desc": "시판 품종 검정에서 뿌리혹선충 저항성이 확인된 품종 중 하나예요.",
        "note": "유의사항: 현재 공급 여부는 육묘장에 확인하세요.",
        "official_url": "https://koreascience.or.kr/article/JAKO201311637860145.pdf",
        "official_label": "시판 품종 검정 자료 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink5.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "도태랑시즌 스케치"
        }
    },
    {
        "name": "큐피랑",
        "category": "동양계",
        "meta": "분홍 찰토마토 · 농우 계열",
        "fruit": "과실 모습: 분홍빛 대과",
        "desc": "시판 품종 검정에서 뿌리혹선충 저항성이 확인됐어요.",
        "note": "유의사항: 현재 공급 여부는 육묘장에 확인하세요.",
        "official_url": "https://koreascience.or.kr/article/JAKO201311637860145.pdf",
        "official_label": "시판 품종 검정 자료 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink6.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "큐피랑 스케치"
        }
    },
    {
        "name": "마미리오 (Mamirio)",
        "category": "동양계",
        "meta": "분홍 대과 · 과중 200~220g · 신젠타",
        "fruit": "과실 모습: 분홍 대과, 기형과율 낮음",
        "desc": "TYLCV 내병계 분홍 대과. 열과에 강하고 저장성과 생산량이 좋아요.",
        "note": "유의사항: 분홍계라 적색 완숙 출하처와 색상 선호를 먼저 맞추세요.",
        "official_url": "http://www.aflnews.co.kr/news/articleView.html?idxno=89165",
        "official_label": "마미리오 소개 기사 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink7.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "마미리오 (Mamirio) 스케치"
        }
    },
    {
        "name": "러브리240",
        "category": "동양계",
        "meta": "찰토마토 계열 대과",
        "fruit": "과실 모습: 둥근 대과",
        "desc": "시판 품종 검정에서 뿌리혹선충 저항성이 확인된 품종이에요.",
        "note": "유의사항: 현재 공급 여부는 육묘장에 확인하세요.",
        "official_url": "https://koreascience.or.kr/article/JAKO201311637860145.pdf",
        "official_label": "시판 품종 검정 자료 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink8.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "러브리240 스케치"
        }
    },
    {
        "name": "호용",
        "category": "동양계",
        "meta": "찰토마토 계열",
        "fruit": "과실 모습: 둥근 대과",
        "desc": "저장성 비교 연구와 선충 검정에 사용된 시판 품종이에요.",
        "note": "유의사항: 현재 공급 여부는 육묘장에 확인하세요.",
        "official_url": "https://koreascience.or.kr/article/JAKO201311637860145.pdf",
        "official_label": "시판 품종 검정 자료 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink9.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "호용 스케치"
        }
    },
    {
        "name": "핑크스타",
        "category": "동양계",
        "meta": "도색계(분홍) 토마토",
        "fruit": "과실 모습: 분홍빛 대과",
        "desc": "충남도농업기술원이 도색계 재배 품종으로 안내한 품종이에요.",
        "note": "유의사항: 과중·내병성은 카탈로그에서 확인하세요.",
        "official_url": "http://cnnongup.chungnam.go.kr/board/B0003.cs?act=read&articleId=232421",
        "official_label": "충남도 품종 안내 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink1f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "핑크스타 스케치"
        }
    },
    {
        "name": "메가톤",
        "category": "동양계",
        "meta": "도색계(분홍) 토마토",
        "fruit": "과실 모습: 분홍빛 대과",
        "desc": "충남도농업기술원이 도색계 재배 품종으로 안내한 품종이에요.",
        "note": "유의사항: 과중·내병성은 카탈로그에서 확인하세요.",
        "official_url": "http://cnnongup.chungnam.go.kr/board/B0003.cs?act=read&articleId=232421",
        "official_label": "충남도 품종 안내 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink2f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "메가톤 스케치"
        }
    },
    {
        "name": "슈퍼스타",
        "category": "동양계",
        "meta": "도색계(분홍) 토마토",
        "fruit": "과실 모습: 분홍빛 대과",
        "desc": "충남도농업기술원이 도색계 재배 품종으로 안내한 품종이에요.",
        "note": "유의사항: 과중·내병성은 카탈로그에서 확인하세요.",
        "official_url": "http://cnnongup.chungnam.go.kr/board/B0003.cs?act=read&articleId=232421",
        "official_label": "충남도 품종 안내 보기",
        "photo": {
            "src": "./assets/seeds/sketch-pink3f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "슈퍼스타 스케치"
        }
    },
    {
        "name": "다볼 (Tabol)",
        "category": "서양계",
        "meta": "적색 완숙 · 과중 200~250g · 동오시드",
        "fruit": "과실 모습: 선명한 적색, 둥글고 단단한 대과",
        "desc": "장기재배 무한생장형, 복합내병성과 TYLCV 저항성이 검증됐어요.",
        "note": "유의사항: 핑크계 찰토마토가 아니라 적색계예요.",
        "official_url": "http://www.aflnews.co.kr/news/articleView.html?idxno=128020",
        "official_label": "동오시드 다볼 소개 보기",
        "photo": {
            "src": "./assets/seeds/sketch-dabol.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "다볼 (Tabol) 스케치"
        }
    },
    {
        "name": "TY트러스트",
        "category": "서양계",
        "meta": "적색 완숙 · 내바이러스성 유럽계",
        "fruit": "과실 모습: 적색, 과형 고르고 과육 단단해 슬라이스용",
        "desc": "햄버거·샌드위치용으로 선호되는 단단한 유럽계 품종이에요.",
        "note": "유의사항: 생식용 찰토마토와 용도가 달라요.",
        "official_url": "https://kind.krx.co.kr/external/2026/08/14/003523/20260814012414/11012.htm",
        "official_label": "TY트러스트 재배 사례 보기",
        "photo": {
            "src": "./assets/seeds/sketch-tytrust.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "TY트러스트 스케치"
        }
    },
    {
        "name": "데프니스 (Dafnis)",
        "category": "서양계",
        "meta": "적색 완숙 · 과중 220~250g · 신젠타",
        "fruit": "과실 모습: 진한 적색, 둥글고 살짝 납작, 착색 균일",
        "desc": "국내 수경재배에서 널리 쓰이는 유럽계 완숙. TYLCV 중도저항성, 경도와 저장성이 좋아요.",
        "note": "유의사항: 화방별 적과와 양액 밸런스를 맞추면 상품과율이 높아요.",
        "official_url": "https://agronom.cc/en/sorta/solanum-lycopersicum/dafnis",
        "official_label": "데프니스 품종 정보 보기",
        "photo": {
            "src": "./assets/seeds/sketch-dafnis.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "데프니스 (Dafnis) 스케치"
        }
    },
    {
        "name": "메디슨 (Madison)",
        "category": "서양계",
        "meta": "레드계 대과 · 과중 210~240g · 신젠타",
        "fruit": "과실 모습: 적색 대과, 과 균일도 우수",
        "desc": "저장성이 우수해 유통 시 신선도 유지에 유리하고 상품과율이 높아요.",
        "note": "유의사항: 저장성 비교에서 경도 유지가 가장 좋게 보고됐어요.",
        "official_url": "http://www.aflnews.co.kr/news/articleView.html?idxno=89165",
        "official_label": "메디슨 소개 기사 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red2.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "메디슨 (Madison) 스케치"
        }
    },
    {
        "name": "데이로스",
        "category": "서양계",
        "meta": "유럽형 레드계 · 신젠타",
        "fruit": "과실 모습: 적색 대과",
        "desc": "신젠타가 유럽형 레드계로 준비한 TYLCV 대응 품종이에요.",
        "note": "유의사항: 현재 공급 여부는 확인하세요.",
        "official_url": "https://www.aflnews.co.kr/news/articleViewAmp.html?idxno=77359",
        "official_label": "데이로스 소개 기사 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red4.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "데이로스 스케치"
        }
    },
    {
        "name": "TY알토랑",
        "category": "서양계",
        "meta": "완숙토마토 · 농우바이오",
        "fruit": "과실 모습: 적색 완숙 대과",
        "desc": "국산 기술로 개발한 TYLCV 내병성 완숙 품종. 초세가 강하고 이상줄기가 적어요.",
        "note": "유의사항: 과중은 카탈로그에서 확인하세요.",
        "official_url": "http://www.aflnews.co.kr/news/articleView.html?idxno=89165",
        "official_label": "TY알토랑 소개 기사 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red5.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "TY알토랑 스케치"
        }
    },
    {
        "name": "TY자이언츠",
        "category": "서양계",
        "meta": "TYLCV 저항성 완숙 · 미푸코",
        "fruit": "과실 모습: 적색 대과",
        "desc": "Ty-1·Ty-3a 유전자를 보유해 TYLCV 검정에서 증상이 나타나지 않았어요.",
        "note": "유의사항: ToBRFV 저항성과는 별개예요.",
        "official_url": "https://www.online-rpd.org/journal/view.php?number=1746&viewtype=pubreader",
        "official_label": "TY자이언츠 연구 자료 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red6.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "TY자이언츠 스케치"
        }
    },
    {
        "name": "레드칸",
        "category": "서양계",
        "meta": "레드토마토 · 국내 재배 품종",
        "fruit": "과실 모습: 적색 대과",
        "desc": "충남도농업기술원이 레드토마토 재배 품종으로 안내했어요.",
        "note": "유의사항: 과중·내병성은 카탈로그에서 확인하세요.",
        "official_url": "http://cnnongup.chungnam.go.kr/board/B0003.cs?act=read&articleId=232421",
        "official_label": "충남도 품종 안내 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red7.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "레드칸 스케치"
        }
    },
    {
        "name": "아마존",
        "category": "서양계",
        "meta": "레드토마토 · 국내 재배 품종",
        "fruit": "과실 모습: 적색 대과",
        "desc": "충남도농업기술원이 레드토마토 재배 품종으로 안내했어요.",
        "note": "유의사항: 과중·내병성은 카탈로그에서 확인하세요.",
        "official_url": "http://cnnongup.chungnam.go.kr/board/B0003.cs?act=read&articleId=232421",
        "official_label": "충남도 품종 안내 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red8.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "아마존 스케치"
        }
    },
    {
        "name": "TS안데스",
        "category": "서양계",
        "meta": "레드토마토 · 국내 재배 품종",
        "fruit": "과실 모습: 적색 대과",
        "desc": "충남도농업기술원이 레드토마토 재배 품종으로 안내했어요.",
        "note": "유의사항: TS 표기가 어떤 저항성인지 카탈로그에서 확인하세요.",
        "official_url": "http://cnnongup.chungnam.go.kr/board/B0003.cs?act=read&articleId=232421",
        "official_label": "충남도 품종 안내 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red9.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "TS안데스 스케치"
        }
    },
    {
        "name": "토스트",
        "category": "서양계",
        "meta": "레드토마토 · 국내 재배 품종",
        "fruit": "과실 모습: 적색 대과",
        "desc": "충남도농업기술원이 레드토마토 재배 품종으로 안내했어요.",
        "note": "유의사항: 과중·내병성은 카탈로그에서 확인하세요.",
        "official_url": "http://cnnongup.chungnam.go.kr/board/B0003.cs?act=read&articleId=232421",
        "official_label": "충남도 품종 안내 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red1f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "토스트 스케치"
        }
    },
    {
        "name": "찰스톤",
        "category": "서양계",
        "meta": "레드토마토 · 국내 재배 품종",
        "fruit": "과실 모습: 적색 대과",
        "desc": "충남도농업기술원이 레드토마토 재배 품종으로 안내했어요.",
        "note": "유의사항: 과중·내병성은 카탈로그에서 확인하세요.",
        "official_url": "http://cnnongup.chungnam.go.kr/board/B0003.cs?act=read&articleId=232421",
        "official_label": "충남도 품종 안내 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red2f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "찰스톤 스케치"
        }
    },
    {
        "name": "메를리스 (Merlice)",
        "category": "송이형",
        "meta": "적색 송이형 · 과중 150~160g · 바이엘 드루이터",
        "fruit": "과실 모습: 둥근 과실이 큰 송이로 고르게 달리고 광택 강함",
        "desc": "대형 송이형 중 생산성이 높고 흰가루병 저항성과 열과 내성이 강점이에요.",
        "note": "유의사항: 데프니스보다 과실이 작아요.",
        "official_url": "https://www.vegetables.bayer.com/gb/en-uk/products/tomato/details.html/tomato_merlice_united_kingdom_deruiter_all_high-tech_glasshouse_all.html",
        "official_label": "바이엘 공식 메를리스 보기",
        "photo": {
            "src": "./assets/seeds/sketch-merlice.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "메를리스 (Merlice) 스케치"
        }
    },
    {
        "name": "카프리 (Cappricia RZ)",
        "category": "송이형",
        "meta": "적색 송이형 · 과중 110~120g · 리크즈완",
        "fruit": "과실 모습: 진한 적색 둥근 중소과, 납작하고 고른 송이",
        "desc": "송이 모양이 고르고 당도 Brix 4.7 안팎, 열과에 강하고 저장성이 좋아요.",
        "note": "유의사항: 대과종이 아니에요. 135g 넘게 굵어지면 열과 위험이 커져요.",
        "official_url": "https://www.hortidaily.com/article/6004479/endurance-of-cappricia-rz-makes-the-difference/",
        "official_label": "카프리 재배 기사 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cappricia.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "카프리 (Cappricia RZ) 스케치"
        }
    },
    {
        "name": "마리니스 (Marinice)",
        "category": "송이형",
        "meta": "대형 송이형 · 과중 165~170g · 바이엘 드루이터",
        "fruit": "과실 모습: 적색 둥근 과실, 송이 수확",
        "desc": "메를리스 대안으로 소개되는 대형 송이형. 연중·보광 재배에 적합해요.",
        "note": "유의사항: 국내 공급 여부는 확인하세요.",
        "official_url": "https://www.vegetables.bayer.com/us/en-us/products/tomato/details.html/tomato_marinice_usa_deruiter_fresh_market_high-tech_glasshouse_all.html",
        "official_label": "바이엘 공식 마리니스 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cluster3.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "마리니스 (Marinice) 스케치"
        }
    },
    {
        "name": "바운티스 (Bountice)",
        "category": "송이형",
        "meta": "대형 송이형 · 바이엘 드루이터",
        "fruit": "과실 모습: 안팎이 진한 적색(FULLRED) 송이",
        "desc": "메를리스와 같은 작형에 맞는 대형 송이형으로 당도가 좋아요.",
        "note": "유의사항: 국내 공급 여부는 확인하세요.",
        "official_url": "https://www.vegetables.bayer.com/ca/en-ca/products/tomato/details.html/tomato_bountice_canada_deruiter_fresh_market_high-tech_glasshouse_all.html",
        "official_label": "바이엘 공식 바운티스 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cluster4.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "바운티스 (Bountice) 스케치"
        }
    },
    {
        "name": "바베이도스 (Barbados RZ)",
        "category": "송이형",
        "meta": "송이형 · 과중 140~160g · 리크즈완",
        "fruit": "과실 모습: 납작하고 둥근 과실, 균일한 색",
        "desc": "품질이 좋고 길고 규칙적인 송이를 만드는 품종으로 카탈로그에 소개돼요.",
        "note": "유의사항: 국내 공급 여부는 확인하세요.",
        "official_url": "https://www.scribd.com/document/523262690/Organic-Retail-Catalogue-Lr-0",
        "official_label": "리크즈완 카탈로그 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cluster5.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "바베이도스 (Barbados RZ) 스케치"
        }
    },
    {
        "name": "글로리에트 (Gloriette RZ)",
        "category": "송이형",
        "meta": "송이형 · 과중 130~150g · 리크즈완",
        "fruit": "과실 모습: 적색 송이형 중소과",
        "desc": "리크즈완 카탈로그의 송이형 품종이에요.",
        "note": "유의사항: 국내 공급 여부는 확인하세요.",
        "official_url": "https://www.scribd.com/document/523262690/Organic-Retail-Catalogue-Lr-0",
        "official_label": "리크즈완 카탈로그 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cluster6.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "글로리에트 (Gloriette RZ) 스케치"
        }
    },
    {
        "name": "알비스 (Albis RZ)",
        "category": "송이형",
        "meta": "송이형 · 과중 110~130g · 리크즈완",
        "fruit": "과실 모습: 송이당 8~10과 달리는 중소과 송이",
        "desc": "리크즈완 카탈로그의 송이형 품종이에요.",
        "note": "유의사항: 국내 공급 여부는 확인하세요.",
        "official_url": "https://www.scribd.com/document/523262690/Organic-Retail-Catalogue-Lr-0",
        "official_label": "리크즈완 카탈로그 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cluster8.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "알비스 (Albis RZ) 스케치"
        }
    },
    {
        "name": "가헤리스 (Gaheris RZ)",
        "category": "송이형",
        "meta": "송이형 · 과중 120~140g · 리크즈완",
        "fruit": "과실 모습: 적색 송이형 중소과",
        "desc": "리크즈완 카탈로그의 송이형 품종이에요.",
        "note": "유의사항: 국내 공급 여부는 확인하세요.",
        "official_url": "https://www.scribd.com/document/523262690/Organic-Retail-Catalogue-Lr-0",
        "official_label": "리크즈완 카탈로그 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cluster9.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "가헤리스 (Gaheris RZ) 스케치"
        }
    },
    {
        "name": "미니찰",
        "category": "방울토마토",
        "meta": "대추형 방울 · 과중 20~25g · 농우바이오",
        "fruit": "과실 모습: 대추 모양, 껍질 얇고 부드러움",
        "desc": "대추형 방울 시장을 연 국산 품종. 당도 9~10 Brix, 열과가 적어요.",
        "note": "유의사항: 고온기 관리와 적과로 과중을 맞추세요.",
        "official_url": "https://www.nongmin.com/article/20140101045826",
        "official_label": "미니찰 소개 기사 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry1.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "미니찰 스케치"
        }
    },
    {
        "name": "티티찰",
        "category": "방울토마토",
        "meta": "대추형 방울 · 과중 23~25g · 농우바이오",
        "fruit": "과실 모습: 적색 대추형, 당도 9~10 Brix",
        "desc": "TYLCV·TSWV·잎곰팡이병 내병성을 갖춘 대추형 방울이에요.",
        "note": "유의사항: 저항성 표기는 카탈로그에서 확인하세요.",
        "official_url": "http://pdf.medrang.co.kr/KJBS2/2013/045/KJBS.2013.45.2.153.pdf",
        "official_label": "티티찰 연구 자료 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry8.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "티티찰 스케치"
        }
    },
    {
        "name": "베타티니",
        "category": "방울토마토",
        "meta": "대추형 방울 · 과중 23~25g · 피피에스",
        "fruit": "과실 모습: 대추형, 당도 평균 9~10 Brix",
        "desc": "대추형 원조급으로 식미가 우수한 품종이에요.",
        "note": "유의사항: TYLCV 저항성 품종으로 취급하면 안 돼요.",
        "official_url": "https://www.hortitimes.com/news/articleView.html?idxno=8344",
        "official_label": "베타티니 소개 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry1f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "베타티니 스케치"
        }
    },
    {
        "name": "더하드",
        "category": "방울토마토",
        "meta": "대추방울 · 과중 23~27g · NH농우바이오",
        "fruit": "과실 모습: 장동형 대추방울, 경도 강함",
        "desc": "열과와 꼭지빠짐이 적고 ToMV·TYLCV(IR) 등 내병충성이 있어요.",
        "note": "유의사항: 당도는 상대적으로 낮은 편으로 알려져 있어요.",
        "official_url": "http://www.aflnews.co.kr/news/articleView.html?idxno=206207",
        "official_label": "더하드 소개 기사 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry8f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "더하드 스케치"
        }
    },
    {
        "name": "TY노나리",
        "category": "방울토마토",
        "meta": "대추방울 · 내바이러스성",
        "fruit": "과실 모습: 대추형 방울, 과육 단단",
        "desc": "내바이러스성이 뛰어나 주력 품종으로 재배 사례가 보고됐어요.",
        "note": "유의사항: 과중·저항성은 카탈로그에서 확인하세요.",
        "official_url": "https://dart.fss.or.kr/report/viewer.do?rcpNo=20260324000162&dcmNo=11171254&eleId=9&offset=84603&length=65212&dtd=dart4.xsd&displayImage=show",
        "official_label": "재배 사례 공시 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry2.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "TY노나리 스케치"
        }
    },
    {
        "name": "홀리데이",
        "category": "방울토마토",
        "meta": "대추방울 · 국내 대표 종자",
        "fruit": "과실 모습: 대추형 방울",
        "desc": "국내 대추방울 대표 종자 중 하나로 꼽혀요.",
        "note": "유의사항: 과중·저항성은 카탈로그에서 확인하세요.",
        "official_url": "https://dart.fss.or.kr/report/viewer.do?rcpNo=20260324000162&dcmNo=11171254&eleId=9&offset=84603&length=65212&dtd=dart4.xsd&displayImage=show",
        "official_label": "대표 종자 공시 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry2f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "홀리데이 스케치"
        }
    },
    {
        "name": "나이스허니",
        "category": "방울토마토",
        "meta": "대추형 · 과중 15.6g · 충남농업기술원",
        "fruit": "과실 모습: 대추형 고당도, 반촉성 조생",
        "desc": "TSWV 고도저항성, TYLCV 중도저항성 신품종이에요.",
        "note": "유의사항: 보급 단계와 종자 공급을 확인하세요.",
        "official_url": "https://www.rda.go.kr/board/board.do?boardId=farmlcltinfo&prgId=day_farmlcltinfoEntry&currPage=119&dataNo=100000807495&mode=updateCnt",
        "official_label": "농촌진흥청 품종 정보 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry7.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "나이스허니 스케치"
        }
    },
    {
        "name": "나이스맥스",
        "category": "방울토마토",
        "meta": "대추형 · 과중 16.1g · 충남농업기술원",
        "fruit": "과실 모습: 대추형 다수확, 반촉성 조생",
        "desc": "TYLCV·TSWV 모두 중도저항성이에요.",
        "note": "유의사항: 매개충 방제를 병행하세요.",
        "official_url": "https://www.rda.go.kr/board/board.do?boardId=farmlcltinfo&prgId=day_farmlcltinfoEntry&currPage=119&dataNo=100000807495&mode=updateCnt",
        "official_label": "농촌진흥청 품종 정보 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry7f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "나이스맥스 스케치"
        }
    },
    {
        "name": "티와이마이티",
        "category": "방울토마토",
        "meta": "대추형 · 평균 15g · 충남농업기술원",
        "fruit": "과실 모습: 적색 대추형, 당도 평균 8.3 Brix",
        "desc": "열과에 강하고 TYLCV 강한 저항성, TSWV 중도저항성이에요.",
        "note": "유의사항: 종자 공급을 확인하세요.",
        "official_url": "https://www.rda.go.kr/board/board.do?boardId=farmlcltinfo&prgId=day_farmlcltinfoEntry&currPage=83&dataNo=100000803349&mode=updateCnt",
        "official_label": "농촌진흥청 품종 정보 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cluster7.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "티와이마이티 스케치"
        }
    },
    {
        "name": "티와이마시토",
        "category": "방울토마토",
        "meta": "대추방울 · 평균 16g · 충남농업기술원",
        "fruit": "과실 모습: 중과형 대추방울",
        "desc": "수량성과 당도가 우수하고 복합내병성이에요.",
        "note": "유의사항: 종자 공급을 확인하세요.",
        "official_url": "https://www.rda.go.kr/board/board.do?boardId=farmlcltinfo&prgId=day_farmlcltinfoEntry&currPage=83&dataNo=100000803349&mode=updateCnt",
        "official_label": "농촌진흥청 품종 정보 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cluster7f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "티와이마시토 스케치"
        }
    },
    {
        "name": "티와이프리마",
        "category": "방울토마토",
        "meta": "원형 방울 · 과중 15~18g · 충남농업기술원",
        "fruit": "과실 모습: 원형 방울, 과육 단단",
        "desc": "TYLCV·TSWV 강한 복합내병성, 다수확 품종이에요.",
        "note": "유의사항: 종자 공급을 확인하세요.",
        "official_url": "https://www.rda.go.kr/board/board.do?boardId=farmlcltinfo&dataNo=100000807047&mode=updateCnt&prgId=day_farmlcltinfoEntry",
        "official_label": "농촌진흥청 품종 정보 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry9.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "티와이프리마 스케치"
        }
    },
    {
        "name": "TS판타지",
        "category": "방울토마토",
        "meta": "대추형 · 과중 23~27g · NH농우바이오",
        "fruit": "과실 모습: 고온기·여름작기용 대추형",
        "desc": "고온 신장성이 우수하고 복합내병성을 갖췄어요.",
        "note": "유의사항: 신고·출원 단계 보도라 공급을 확인하세요.",
        "official_url": "https://nongmin.com/article/20251030500312",
        "official_label": "TS판타지 소개 기사 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry9f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "TS판타지 스케치"
        }
    },
    {
        "name": "TY토마시아",
        "category": "방울토마토",
        "meta": "대추방울 · 아시아종묘",
        "fruit": "과실 모습: 착과·과실비대 균일한 대추방울",
        "desc": "TYLCV 내병성, 수량성·경도·당도 균형이 좋아요.",
        "note": "유의사항: 과중은 카탈로그에서 확인하세요.",
        "official_url": "http://www.hortitimes.com/news/articleView.html?idxno=33438",
        "official_label": "TY토마시아 소개 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cluster1.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "TY토마시아 스케치"
        }
    },
    {
        "name": "TYTS아리아",
        "category": "방울토마토",
        "meta": "대추방울 신품종 · 농우바이오",
        "fruit": "과실 모습: 과실 균일도·경도·저장성 우수",
        "desc": "TYLCV·TSWV·점무늬병·역병 내병성, 하추재배 적합 중생종이에요.",
        "note": "유의사항: 과중은 카탈로그에서 확인하세요.",
        "official_url": "http://www.aflnews.co.kr/news/articleView.html?idxno=270055",
        "official_label": "TYTS아리아 소개 기사 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cluster2.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "TYTS아리아 스케치"
        }
    },
    {
        "name": "애플노랑 (Apple Yellow)",
        "category": "컬러·특수",
        "meta": "노랑 방울 · 약 20g · 가나종묘",
        "fruit": "과실 모습: 노랑 애플·파프리카형 방울",
        "desc": "2020 AAS 수상, 단맛과 육질이 우수한 컬러 방울이에요.",
        "note": "유의사항: 저항성 표기는 카탈로그에서 확인하세요.",
        "official_url": "https://all-americaselections.org/product/tomato-apple-yellow/",
        "official_label": "AAS 공식 품종 정보 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry3.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "애플노랑 (Apple Yellow) 스케치"
        }
    },
    {
        "name": "신슈가옐로우",
        "category": "컬러·특수",
        "meta": "노란 대추방울 · 아시아종묘",
        "fruit": "과실 모습: 노란 대추형 방울",
        "desc": "높은 당도와 산뜻한 단맛의 컬러 품종이에요.",
        "note": "유의사항: 과중은 카탈로그에서 확인하세요.",
        "official_url": "http://www.hortitimes.com/news/articleView.html?idxno=33438",
        "official_label": "신슈가옐로우 소개 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry4.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "신슈가옐로우 스케치"
        }
    },
    {
        "name": "신슈가블랙",
        "category": "컬러·특수",
        "meta": "흑색 대추방울 · 아시아종묘",
        "fruit": "과실 모습: 흑색 대추형 방울",
        "desc": "진한 색감과 깊은 단맛의 컬러 품종이에요.",
        "note": "유의사항: 과중은 카탈로그에서 확인하세요.",
        "official_url": "http://www.hortitimes.com/news/articleView.html?idxno=33438",
        "official_label": "신슈가블랙 소개 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry6.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "신슈가블랙 스케치"
        }
    },
    {
        "name": "신흑수",
        "category": "컬러·특수",
        "meta": "검은 토마토 · 아시아종묘",
        "fruit": "과실 모습: 검붉은 대과",
        "desc": "라이코펜 함량이 높은 기능성 검은 토마토로 소개돼요.",
        "note": "유의사항: 색이 진해 익음 판단이 어려우니 수확 기준을 맞추세요.",
        "official_url": "https://kind.krx.co.kr/external/2024/08/14/003599/20240814011375/11013.htm",
        "official_label": "아시아종묘 공시 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry5.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "신흑수 스케치"
        }
    },
    {
        "name": "미니흑수",
        "category": "컬러·특수",
        "meta": "흑색 방울 · 아시아종묘",
        "fruit": "과실 모습: 작은 흑색 방울",
        "desc": "기능성 토마토 계열의 미니 흑색 품종이에요.",
        "note": "유의사항: 과중은 카탈로그에서 확인하세요.",
        "official_url": "https://kind.krx.co.kr/external/2024/08/14/003599/20240814011375/11013.htm",
        "official_label": "아시아종묘 공시 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry6f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "미니흑수 스케치"
        }
    },
    {
        "name": "골드미니찰",
        "category": "컬러·특수",
        "meta": "노란 대추방울 · 농우 계열",
        "fruit": "과실 모습: 노란 대추형 방울",
        "desc": "시판 품종 목록에 오른 컬러 방울 품종이에요.",
        "note": "유의사항: 현재 공급 여부는 확인하세요.",
        "official_url": "https://patentimages.storage.googleapis.com/70/75/e7/92ff392d24fdc5/KR20160105119A.pdf",
        "official_label": "시판 품종 목록 보기",
        "photo": {
            "src": "./assets/seeds/sketch-cherry3f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "골드미니찰 스케치"
        }
    },
    {
        "name": "러브리256",
        "category": "컬러·특수",
        "meta": "완숙토마토 · 아시아종묘",
        "fruit": "과실 모습: 적색 완숙 대과",
        "desc": "아시아종묘 완숙토마토 라인업 품종이에요.",
        "note": "유의사항: 과중·내병성은 카탈로그에서 확인하세요.",
        "official_url": "https://kind.krx.co.kr/external/2024/08/14/003599/20240814011375/11013.htm",
        "official_label": "아시아종묘 공시 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red3.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "러브리256 스케치"
        }
    },
    {
        "name": "슈퍼러브",
        "category": "컬러·특수",
        "meta": "완숙토마토 · 아시아종묘",
        "fruit": "과실 모습: 적색 완숙 대과",
        "desc": "아시아종묘 완숙토마토 라인업 품종이에요.",
        "note": "유의사항: 과중·내병성은 카탈로그에서 확인하세요.",
        "official_url": "https://kind.krx.co.kr/external/2024/08/14/003599/20240814011375/11013.htm",
        "official_label": "아시아종묘 공시 보기",
        "photo": {
            "src": "./assets/seeds/sketch-red3f.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "슈퍼러브 스케치"
        }
    },
    {
    "name": "TY샤르망",
    "category": "동양계",
    "meta": "핑크 토마토 · 고구형 · 더기반",
    "fruit": "과실 모습: 분홍빛 고구형 대과",
    "desc": "TYLCV 내병성 핑크 토마토로 상품과율과 수량성이 우수해요. 대한민국우수품종상 수상 품종으로 소개돼요.",
    "note": "유의사항: 과중 공식 자료 미확인.",
    "official_url": "https://www.thekiban.com/",
    "official_label": "더기반 공식 보기",
    "photo": {
        "src": "./assets/seeds/sketch-pink4f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "TY샤르망 스케치"
    }
},
{
    "name": "핑크탑",
    "category": "동양계",
    "meta": "분홍 대과 · 과중 220~240g · NH농우바이오",
    "fruit": "과실 모습: 분홍계 고구형 대과",
    "desc": "중조생종으로 경도·착색·식미·당도가 우수하고 복합내병성이에요.",
    "note": "유의사항: 자료마다 과중 범위가 달라 범위 표기했어요.",
    "official_url": "https://33063590.tistory.com/11032841",
    "official_label": "핑크탑 품종 특성 보기",
    "photo": {
        "src": "./assets/seeds/sketch-pink5f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "핑크탑 스케치"
    }
},
{
    "name": "라피도 (Rapido)",
    "category": "동양계",
    "meta": "핑크 토마토 · 과중 220~240g",
    "fruit": "과실 모습: 핑크빛 대과, 경도 높음",
    "desc": "장기 저장에 적합하고 여름철 착과 안정성과 열과 저항성이 소개돼요.",
    "note": "유의사항: 회사·공급 여부는 확인하세요.",
    "official_url": "https://www.jares.go.kr/main/board/1/96/download/17565/1827",
    "official_label": "전라남도농업기술원 자료 보기",
    "photo": {
        "src": "./assets/seeds/sketch-pink6f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "라피도 (Rapido) 스케치"
    }
},
{
    "name": "탐스런토마토",
    "category": "동양계",
    "meta": "대저 짭짤이용 · 팜한농",
    "fruit": "과실 모습: 고구형, 균일한 착색",
    "desc": "TYLCV·잎곰팡이병에 강하고 조생·착색이 빠르며 당도가 우수해요.",
    "note": "유의사항: 일반 찰토마토보다 대저 짭짤이 재배용으로 소개돼요.",
    "official_url": "https://www.farmhannong.com/kor/pr/news/view.do?seq=6512",
    "official_label": "팜한농 공식 보기",
    "photo": {
        "src": "./assets/seeds/sketch-pink7f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "탐스런토마토 스케치"
    }
},
{
    "name": "244토마토",
    "category": "서양계",
    "meta": "완숙토마토 · 팜한농",
    "fruit": "과실 모습: 과형 균일한 적색 대과",
    "desc": "경도가 우수하고 열과에 강한 완숙토마토예요.",
    "note": "유의사항: 과중 공식 자료 미확인.",
    "official_url": "https://www.farmhannong.com/kor/farm/crops/view.do?cropsCd=CROPS46",
    "official_label": "팜한농 공식 보기",
    "photo": {
        "src": "./assets/seeds/sketch-red4f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "244토마토 스케치"
    }
},
{
    "name": "티와이250",
    "category": "서양계",
    "meta": "완숙 · 과중 250~300g · 아시아종묘",
    "fruit": "과실 모습: 큰 적색 대과, 과육 단단",
    "desc": "조생으로 초세가 강하고 상품성이 우수해요.",
    "note": "유의사항: 과실이 커서 적과 관리가 중요해요.",
    "official_url": "http://www.aflnews.co.kr/news/articleView.html?idxno=89165",
    "official_label": "티와이250 소개 기사 보기",
    "photo": {
        "src": "./assets/seeds/sketch-red5f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "티와이250 스케치"
    }
},
{
    "name": "그랜디스 (Grandice)",
    "category": "송이형",
    "meta": "특대형 송이 · 과중 180~200g · 바이엘 드루이터",
    "fruit": "과실 모습: 큰 송이, 내외부 착색 우수",
    "desc": "수량성이 높고 송이 품질이 우수한 특대형 송이 품종이에요.",
    "note": "유의사항: 해외 카탈로그 품종으로 국내 재배는 확인 안 됐어요.",
    "official_url": "https://www.vegetables.bayer.com/ca/en-ca/products/tomato/details.html/tomato_grandice_canada_deruiter_fresh_market_high-tech_glasshouse_all.html",
    "official_label": "바이엘 공식 그랜디스 보기",
    "photo": {
        "src": "./assets/seeds/sketch-cluster1f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "그랜디스 (Grandice) 스케치"
    }
},
{
    "name": "알브리스 (Albrice)",
    "category": "송이형",
    "meta": "대형 송이 · 과중 150~170g · 바이엘 드루이터",
    "fruit": "과실 모습: 진한 적색 대형 송이",
    "desc": "풍미가 우수하고 흰가루병 중간저항성이 있어요.",
    "note": "유의사항: 해외 카탈로그 품종으로 국내 재배는 확인 안 됐어요.",
    "official_url": "https://www.vegetables.bayer.com/us/en-us/products/tomato/details.html/tomato_albrice_usa_deruiter_fresh_market_high-tech_glasshouse_all.html",
    "official_label": "바이엘 공식 알브리스 보기",
    "photo": {
        "src": "./assets/seeds/sketch-cluster2f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "알브리스 (Albrice) 스케치"
    }
},
{
    "name": "핑크마루 (Pinkmaru)",
    "category": "동양계",
    "meta": "핑크 토마토 · 과중 180~220g · 바이엘 드루이터",
    "fruit": "과실 모습: 분홍빛 대과",
    "desc": "풍미와 외관이 우수하고 수확 후 저장성이 길어요.",
    "note": "유의사항: 해외 카탈로그 품종으로 국내 재배는 확인 안 됐어요.",
    "official_url": "https://www.vegetables.bayer.com/gb/en-uk/products/tomato/details.html/tomato_drtg4876_united_kingdom_deruiter_fresh_market_high-tech_glasshouse_all.html",
    "official_label": "바이엘 공식 핑크마루 보기",
    "photo": {
        "src": "./assets/seeds/sketch-pink8f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "핑크마루 (Pinkmaru) 스케치"
    }
},
{
    "name": "후지마루 (Fujimaru)",
    "category": "동양계",
    "meta": "핑크 비프형 · 과중 190~220g · 바이엘 드루이터",
    "fruit": "과실 모습: 분홍빛 비프형 대과",
    "desc": "조생·수량성이 높고 균일하게 착색돼요.",
    "note": "유의사항: 해외 카탈로그 품종으로 국내 재배는 확인 안 됐어요.",
    "official_url": "https://www.vegetables.bayer.com/ca/en-ca/products/tomato/details.html/tomato_fujimaru_usa_deruiter_fresh_market_high-tech_glasshouse_all.html",
    "official_label": "바이엘 공식 후지마루 보기",
    "photo": {
        "src": "./assets/seeds/sketch-pink9f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "후지마루 (Fujimaru) 스케치"
    }
},
{
    "name": "마르티니크 (Martinique)",
    "category": "송이형",
    "meta": "대형 송이 · 과중 140~170g · 엔자자덴",
    "fruit": "과실 모습: 단단한 선홍색 송이 과실",
    "desc": "절간이 짧고 송이가 균일하며 ToBRFV 고저항성(HREZ) 품종이에요.",
    "note": "유의사항: 해외 품종으로 국내 판매·적응성은 확인 안 됐어요.",
    "official_url": "https://www.enzazaden.com/aus/products-and-services/our-local-varieties/tomatoes/Martinique",
    "official_label": "엔자자덴 공식 보기",
    "photo": {
        "src": "./assets/seeds/sketch-cluster3f.jpg",
        "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
        "title": "마르티니크 (Martinique) 스케치"
    }
},
{
        "name": "ToBRFV 저항성 신품종 (HR / IR 표기)",
        "category": "ToBRFV 저항성",
        "meta": "엔자 HREZ 등 글로벌 종묘사 신규 라인업",
        "fruit": "과실 모습: 품종마다 달라요. 공식 카탈로그 사진으로 과형·과중 확인",
        "desc": "ToBRFV 고도저항성(HR)·중도저항성(IR) 품종이 공급되고 있어요. 국내 상용 품종은 아직 공식 검증이 부족하다는 보도가 있어요.",
        "note": "유의사항: 국내 판매·검정 자료를 회사에 직접 요구하고, 저항성 품종이라도 도구 소독을 병행하세요.",
        "official_url": "https://www.enzazaden.com/za/tobrfv-hrez",
        "official_label": "엔자자덴 공식 HREZ 보기",
        "photo": {
            "src": "./assets/seeds/sketch-tobrfv.jpg",
            "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치",
            "title": "ToBRFV 저항성 신품종 (HR / IR 표기) 스케치"
        }
    }
]

SEED_CATEGORY_PHOTOS = {
    "동양계": {"src": "./assets/seeds/sketch-dotaerang.jpg", "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치", "title": "분홍 찰토마토 스케치"},
    "서양계": {"src": "./assets/seeds/sketch-dabol.jpg", "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치", "title": "적색 완숙 스케치"},
    "송이형": {"src": "./assets/seeds/sketch-merlice.jpg", "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치", "title": "송이형 스케치"},
    "방울토마토": {"src": "./assets/seeds/sketch-cherry1.jpg", "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치", "title": "대추방울 스케치"},
    "컬러·특수": {"src": "./assets/seeds/sketch-cherry9.jpg", "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치", "title": "컬러 방울 스케치"},
    "ToBRFV 저항성": {"src": "./assets/seeds/sketch-tobrfv.jpg", "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치", "title": "저항성 품종 스케치"}
}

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