import hashlib
import json
import os
import re
import time
import urllib.parse
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from html import unescape
import requests


def mask_secrets(text):
    return re.sub(r"((?:serviceKey|api[_-]?key|access[_-]?token)=)[^&\s\"'<>]+", r"\1***", str(text), flags=re.IGNORECASE)

KST = timezone(timedelta(hours=9))

# 국내 주요 토마토 품종 (찰·완숙·송이형·컬러·저항성). 방울토마토는 재배하지 않아 제외. 공식 사진을 베끼지 않고 과실 특징만 참고한 스케치 사용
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
    "컬러·특수": {"src": "./assets/seeds/sketch-cherry5.jpg", "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치", "title": "검은 토마토 스케치"},
    "ToBRFV 저항성": {"src": "./assets/seeds/sketch-tobrfv.jpg", "credit": "과실 특징을 참고해 새로 그린 현실감 있는 연필 스케치", "title": "저항성 품종 스케치"}
}

# 종묘사가 새 품종을 홍보할 때 쓰는 제목은 "신품종"만으로 잡히지 않는다.
# 출시·선보여·추천품종·평가회 같은 표현과 회사명을 따로 검색해 합친다.
# GitHub Actions의 시간별 수집이 이 검색을 반복하므로 별도 감시 없이 갱신된다.
SEED_COMPANIES = {
    "NH농우바이오": ("NH농우바이오", "농우바이오"),
    "팜한농": ("팜한농",),
    "아시아종묘": ("아시아종묘",),
    "코레곤": ("코레곤",),
    "동오시드": ("동오시드", "경농 동오시드"),
    "더기반": ("더기반",),
    "대농씨드": ("대농씨드",),
    "가나종묘": ("가나종묘",),
    "세계종묘": ("세계종묘",),
    "신젠타": ("신젠타종묘", "신젠타"),
    "바이엘": ("바이엘 드루이터", "드루이터", "바이엘"),
    "엔자자덴": ("엔자자덴", "엔자 자덴"),
    "리크즈완": ("리크즈완", "라이크즈완", "Rijk Zwaan"),
    "사카타코리아": ("사카타코리아", "사카타"),
    "다끼이종묘": ("다끼이종묘", "다키이종묘", "다끼이"),
    "미푸코": ("미푸코",),
}

SEED_NEWS_QUERIES = [
    # 일반 신품종·저항성 소식
    '"토마토" ("신품종" OR "저항성 품종" OR "품종 개발" OR "품종 육성")',
    '"토마토" ("추천품종" OR "추천 품종" OR "이달의 추천품종")',
    '"토마토" 품종 ("출시" OR "선보여" OR "선보인" OR "공개" OR "평가회" OR "품종보호 출원") (종묘 OR 종자)',
    # 국내 주요 종묘사 홍보 기사
    '(NH농우바이오 OR 농우바이오 OR 팜한농 OR 아시아종묘 OR 코레곤) 토마토 (신품종 OR 출시 OR 선보여 OR 추천품종 OR 추천 OR 소개 OR 평가회)',
    '(동오시드 OR 더기반 OR 대농씨드 OR 가나종묘 OR 세계종묘) 토마토 (신품종 OR 출시 OR 선보여 OR 추천품종 OR 추천 OR 소개 OR 평가회)',
    # 글로벌 종묘사·수입 품종 홍보 기사
    '(신젠타 OR 바이엘 OR 드루이터 OR 엔자자덴 OR 리크즈완 OR 사카타코리아 OR 다끼이종묘 OR 미푸코) 토마토 (신품종 OR 출시 OR 선보여 OR 추천품종 OR 추천 OR 소개 OR 평가회)',
    # 농업 전문지 종자 소개 지면
    '(site:hortitimes.com OR site:aflnews.co.kr OR site:nongmin.com OR site:palnews.co.kr) 토마토 (신품종 OR 추천품종 OR 출시 OR 선보여)',
    '"이달의 추천품종" 토마토',
    '"업체 소식" 토마토 품종 (종묘 OR 종자)',
    '"주목받는 신품종" 토마토',
    '(NH농우바이오 OR 아시아종묘) 토마토 (추천품종 OR 신품종 OR 출시 OR 선보여 OR 눈길)',
    '(팜한농 OR 코레곤 OR 더기반) 토마토 (추천품종 OR 신품종 OR 출시 OR 선보여 OR 눈길)',
    # 종묘사 공식 사이트가 뉴스 색인에 잡히는 경우까지 확인한다.
    '(site:nongwoobio.nonghyup.com OR site:asiaseed.net OR site:farmhannong.com OR site:thekiban.com) 토마토 품종',
    '(site:syngenta.co.kr OR site:vegetables.bayer.com OR site:enzazaden.com OR site:rijkzwaan.com OR site:rijkzwaan.asia) 토마토 품종',
]

CHERRY_TERMS = (
    "방울토마토", "대추방울", "대추형", "미니토마토", "체리토마토",
    "TS판타지", "TY타이탄", "티티찰", "미니찰", "TY토마시아",
    "신슈가옐로우", "신슈가블랙", "미니흑수", "골드미니찰",
)
PROMO_TERMS = (
    "신품종", "출시", "선보여", "선보인", "선보인다", "공개", "추천품종",
    "추천 품종", "추천", "소개", "눈길", "주목", "평가회", "현장평가",
    "품종보호 출원", "품종 개발", "품종개발", "육성", "보급", "판매 개시",
    "론칭", "런칭", "신제품", "저항성 품종", "내병성 품종",
)
GENERIC_TERMS = (
    "디지털육종", "K-종자", "종자기업", "업무협약", "수출탑", "주가",
    "실적", "매출", "지원사업", "과제 선정", "우수과제", "계통 선정",
    "스테비아", "부당광고", "가공식품", "허위 광고", "적발", "뿔나방",
    "살충제", "유전자가위",
)


def _clean_news_text(value):
    # 엔티티를 먼저 풀고 태그를 지운다. 반대 순서면 &lt;img onerror=...&gt; 같은
    # 이중 인코딩이 태그 문자열로 되살아나 JSON에 그대로 저장되고,
    # 화면에서 innerHTML로 넣을 때 실행될 수 있다.
    text = re.sub(r"<[^>]+>", " ", unescape(value or ""))
    text = text.replace("<", " ").replace(">", " ")
    return re.sub(r"\s+", " ", text).strip()


def _safe_http_url(value):
    """외부 링크는 http/https만 저장한다. javascript:/data: 등은 빈 문자열."""
    url = unescape(str(value or "")).strip()
    url = re.sub(r"[\x00-\x20\x7f]", "", url)
    try:
        parsed = urllib.parse.urlparse(url)
    except Exception:
        return ""
    if parsed.scheme.lower() not in ("http", "https") or not parsed.netloc:
        return ""
    return url


def _seed_company(text):
    for company, aliases in SEED_COMPANIES.items():
        if any(alias.lower() in text.lower() for alias in aliases):
            return company
    return ""


def _is_seed_promo(title, description=""):
    text = f"{title} {description}"
    if not title or any(term in text for term in CHERRY_TERMS):
        return False
    if "토마토" not in title:
        return False
    # 회사·사업 일반 기사는 제목에 실제 품종 홍보 표현이 있을 때만 남긴다.
    if any(term in title for term in GENERIC_TERMS):
        return False
    if "등 신품종" in title and not _seed_company(title):
        return False
    if any(term in title for term in ("확산", "방제", "비상")) and not any(
        term in title for term in ("신품종", "출시", "선보여", "품종 개발", "저항성 품종")
    ):
        return False
    return any(term in title for term in PROMO_TERMS) or bool(_seed_company(title))


def _seed_news_category(title):
    if any(term in title for term in ("ToBRFV", "토마토갈색주름", "저항성", "내병성", "바이러스")):
        return "ToBRFV 저항성"
    if any(term in title for term in ("송이", "화방")):
        return "송이형"
    if any(term in title for term in ("찰토마토", "도태랑", "동양계", "분홍", "핑크")):
        return "동양계"
    if any(term in title for term in ("흑토마토", "검은 토마토", "컬러", "노랑", "황색")):
        return "컬러·특수"
    return "서양계"


def fetch_seed_news(max_items: int = 6):
    """종묘사 신품종 홍보와 추천품종 기사를 모아 최신순으로 돌려준다."""
    candidates = {}
    failed_queries = 0
    now = datetime.now(KST)

    for query_index, query in enumerate(SEED_NEWS_QUERIES):
        if query_index:
            time.sleep(0.6)
        url = (
            "https://news.google.com/rss/search?q="
            + urllib.parse.quote(query)
            + "&hl=ko&gl=KR&ceid=KR:ko"
        )
        try:
            resp = requests.get(
                url,
                timeout=15,
                headers={"User-Agent": "Mozilla/5.0 (compatible; TomatoInfoSeedMonitor/1.0)"},
            )
            resp.raise_for_status()
            root = ET.fromstring(resp.text)
        except Exception as e:
            failed_queries += 1
            print(f"[WARN] seed news query failed: {mask_secrets(e)}")
            continue

        for item in root.findall(".//item")[:50]:
            raw_title = _clean_news_text(item.findtext("title"))
            source = _clean_news_text(item.findtext("source"))
            title = raw_title
            if source and title.endswith(f" - {source}"):
                title = title[: -len(source) - 3].strip()
            description = _clean_news_text(item.findtext("description"))
            link = _safe_http_url(item.findtext("link"))
            if not link or not _is_seed_promo(title, description):
                continue
            try:
                published = parsedate_to_datetime(item.findtext("pubDate") or "")
                if published.tzinfo is None:
                    published = published.replace(tzinfo=timezone.utc)
                published = published.astimezone(KST)
            except Exception:
                continue
            # 오래된 홍보를 최신 소식처럼 보여주지 않는다.
            if published < now - timedelta(days=730) or published > now + timedelta(days=2):
                continue

            company = _seed_company(f"{title} {description} {source}")
            score = (3 if company else 0) + sum(
                2 if term in title else 0
                for term in ("신품종", "출시", "선보여", "추천품종", "ToBRFV")
            )
            key = re.sub(r"[^0-9a-z가-힣]", "", title.lower())
            candidate = {
                "title": title,
                "link": link,
                "source": source,
                "company": company,
                "published": published,
                "score": score,
            }
            old = candidates.get(key)
            if old is None or (published, score) > (old["published"], old["score"]):
                candidates[key] = candidate

    # 검색 결과가 시간마다 조금씩 달라 최근 기사가 갑자기 빠지지 않게
    # 직전 소식 중 조건에 맞는 항목을 후보에 병합한다. 날짜순 상위만 남으므로
    # 오래된 소식은 새 소식이 쌓이면 자연히 밀려난다.
    try:
        previous = json.load(open("data/seeds.json", encoding="utf-8")).get("items", [])
    except Exception:
        previous = []
    for item in previous:
        name = str(item.get("name", ""))
        if not name.startswith("[최신 소식]"):
            continue
        title = name.replace("[최신 소식] ", "", 1).strip()
        if not _is_seed_promo(title):
            continue
        meta = str(item.get("meta", ""))
        date_match = re.search(r"(\d{4})년\s*(\d{1,2})월\s*(\d{1,2})일", meta)
        if not date_match:
            continue
        published = datetime(
            int(date_match.group(1)), int(date_match.group(2)), int(date_match.group(3)),
            tzinfo=KST,
        )
        if published < now - timedelta(days=730):
            continue
        key = re.sub(r"[^0-9a-z가-힣]", "", title.lower())
        if key in candidates:
            continue
        meta_parts = [part.strip() for part in meta.split("·") if part.strip()]
        company = _seed_company(f"{title} {meta}")
        source = meta_parts[-2] if len(meta_parts) >= 2 else ""
        if source == company:
            source = ""
        candidates[key] = {
            "title": title,
            "link": _safe_http_url(item.get("link", "")),
            "source": source,
            "company": company,
            "published": published,
            "score": 3 if company else 0,
        }

    ranked = sorted(
        candidates.values(),
        key=lambda item: (item["published"], item["score"]),
        reverse=True,
    )[:max_items]

    results = []
    for item in ranked:
        cat = _seed_news_category(item["title"])
        meta_parts = [part for part in (item["company"], item["source"]) if part]
        meta_parts.append(item["published"].strftime("%Y년 %m월 %d일"))
        results.append({
            "name": f"[최신 소식] {item['title']}",
            "category": cat,
            "meta": " · ".join(meta_parts),
            "desc": "종묘사 신품종 홍보·추천품종 소식을 자동으로 모았어요. 제목을 누르면 원문으로 이동합니다.",
            "note": "신규 품종 도입 시에는 반드시 육묘장·종묘사 공식 카탈로그의 내병성(HR/IR) 표기를 최종 확인하세요.",
            "link": item["link"],
            "photo": SEED_CATEGORY_PHOTOS.get(cat),
        })

    if not results and failed_queries == len(SEED_NEWS_QUERIES):
        # 모든 검색이 실패한 시간에는 직전 소식 중 조건에 맞는 것만 유지한다.
        try:
            previous = json.load(open("data/seeds.json", encoding="utf-8")).get("items", [])
            results = [
                item for item in previous
                if str(item.get("name", "")).startswith("[최신 소식]")
                and _is_seed_promo(str(item["name"]).replace("[최신 소식] ", "", 1))
            ][:max_items]
        except Exception:
            pass
    return results


# 종묘사 카탈로그 변경 감지 (파서 v2).
# 원칙: 회사별 공식 품종 페이지에서 "품종 상세 링크" 패턴에 맞는 것만 품종으로 센다.
# 메뉴·국가·회사소개 링크는 절대 품종으로 세지 않는다. 상세 링크를 충분히
# 읽지 못하면 그 회사는 "소식 검색으로 보완" 상태로 명확히 남기고, 차단 화면이나
# 메뉴 목록을 변경으로 오인하지 않는다. 소식 검색(fetch_seed_news)은 모든 회사에
# 항상 함께 돌아가므로, 직접 감지가 안 되는 회사도 홍보 소식으로는 잡힌다.
CATALOG_PARSER_VERSION = 2
CATALOG_PAGES = [
    # 더기반: 공식 토마토 목록, 상세는 /Tomato/?idx=번호 (직접 확인됨)
    {"company": "더기반", "urls": [
        "https://www.thekiban.com/Tomato?page=1",
        "https://www.thekiban.com/Tomato?page=2",
        "https://www.thekiban.com/Tomato?page=3",
    ], "link_pattern": r"thekiban\.com/Tomato/\?idx=\d+", "min_items": 5},
    # 엔자자덴: 글로벌/아시아 페이지에 국내 품종 목록이 없어 직접 감지 불가.
    # 상세 패턴만 걸어두고, 목록이 생기면 자동으로 직접 감지로 넘어간다.
    {"company": "엔자자덴", "urls": [
        "https://www.enzazaden.com/products-and-services/our-globalproducts/tomato",
    ], "link_pattern": r"enzazaden\.com/[^\"']*/our-products/tomato/[^/?#]+$",
     "min_items": 3, "news_only_reason": "공식 페이지에 국내 품종 목록이 없어 소식 검색으로 보완"},
    # NH농우바이오: 공식 홈페이지. 품종 상세 링크 패턴에 맞는 것만 센다.
    {"company": "NH농우바이오", "urls": ["https://nongwoobio.nonghyup.com/"],
     "link_pattern": r"nongwoobio\.nonghyup\.com/[^\"']*(product|goods|variety|품종)[^\"']*",
     "min_items": 3},
    # 아시아종묘: 자동 접근 시 사람 확인 화면이 떠 직접 감지가 막힐 수 있다.
    {"company": "아시아종묘", "urls": ["http://www.asiaseed.net/"],
     "link_pattern": r"asiaseed\.net/[^\"']*(product|goods|variety|품종)[^\"']*",
     "min_items": 3},
    # 팜한농: 종자 목록 페이지. 상세(view) 링크만 센다.
    {"company": "팜한농", "urls": [
        "https://www.farmhannong.com/kor/product/product_ct03/list.do?productCt2=PRODUCT_CT0305",
    ], "link_pattern": r"farmhannong\.com/[^\"']*view\.do\?[^\"']*(product|goods)",
     "min_items": 3},
    # 코레곤: 공식 홈페이지는 대표 이미지 위주라 품종 목록이 없을 수 있다.
    {"company": "코레곤", "urls": ["https://www.koregon.co.kr/"],
     "link_pattern": r"koregon\.co\.kr/[^\"']*(product|goods|variety|품종)[^\"']*",
     "min_items": 3, "news_only_reason": "공식 홈페이지에 품종 목록이 없어 소식 검색으로 보완"},
    {"company": "신젠타", "urls": ["https://www.syngenta.co.kr/"],
     "link_pattern": r"syngenta\.co\.kr/[^\"']*(product|variety|tomato)[^\"']*",
     "min_items": 3},
    {"company": "바이엘", "urls": [
        "https://www.vegetables.bayer.com/language-masters/en-us/products/tomato.html",
    ], "link_pattern": r"vegetables\.bayer\.com/[^\"']*/products/tomato/[^/?#]+",
     "min_items": 3},
    {"company": "리크즈완", "urls": ["https://www.rijkzwaan.asia/"],
     "link_pattern": r"rijkzwaan\.[^\"']*/[^\"']*(product|variety|tomato)[^\"']*",
     "min_items": 3},
]
CATALOG_STATE_PATH = "data/seed-catalog-state.json"
CATALOG_BLOCK_TERMS = (
    "prove that you are human", "just a moment", "harmful activity",
    "request blocked", "enable javascript and cookies", "자동등록방지",
    "보안절차를 거치고",
)
# 메뉴·국가·일반 링크 라벨은 품종이 아니다.
CATALOG_NAV_LABELS = {
    "토마토", "tomato", "tomatoes", "products", "our products", "제품", "품종",
    "자세히보기", "read more", "home", "menu", "한국어", "english", "기타",
    "비료", "농자재", "작물보호제", "종자", "신품종", "추천품종", "제품소개",
    "회사소개", "본문바로가기", "fmc 제품", "바이엘 제품", "신젠타 종자",
    "유기농업자재", "작물보호제 원제", "concepts & brands",
    "conditions & certifications", "cookies", "facebook icon >",
    "africa", "asia", "australia", "brazil", "canada", "croatia", "france",
    "germany", "italy", "kazakhstan", "mexico", "morocco", "new zealand",
    "nordics", "poland", "portugal", "russia", "spain", "turkey", "ukraine",
    "united kingdom", "united states", "worldwide", "enza zaden global",
}


def _catalog_items(page):
    """공식 품종 페이지에서 품종 상세 링크만 읽는다. 부족하면 예외."""
    company = page["company"]
    pattern = re.compile(page["link_pattern"], re.I)
    items = {}
    for url in page["urls"]:
        resp = requests.get(
            url,
            timeout=20,
            headers={"User-Agent": "Mozilla/5.0 (compatible; TomatoInfoCatalogMonitor/2.0)"},
        )
        resp.raise_for_status()
        html = resp.text
        visible = _clean_news_text(html).lower()
        if any(term in visible for term in CATALOG_BLOCK_TERMS):
            raise RuntimeError(f"catalog access blocked: {company}")
        for href, label_html in re.findall(
            r'href=["\']([^"\']+)["\'][^>]*>(.*?)</a>', html, flags=re.S | re.I
        ):
            full_url = urllib.parse.urljoin(url, unescape(href)).split("#")[0]
            if not pattern.search(full_url):
                continue
            label = _clean_news_text(label_html)
            label = re.sub(r"\s*(가격문의|NEW\s*-->|NEW)\s*$", "", label).strip()
            label = re.sub(r"\s*가격문의$", "", label).strip()
            # 상세 링크 라벨에 작형·저항성 설명이 붙는 회사는 첫 토막만 품종명으로.
            label = re.split(r"\s+(Crop Type|Resistance|HR:|IR:)", label)[0].strip()
            if (
                not (2 <= len(label) <= 60)
                or label.lower() in CATALOG_NAV_LABELS
                or not _safe_http_url(full_url)
            ):
                continue
            items.setdefault(full_url, {"name": label, "url": full_url})
    if len(items) < page.get("min_items", 3):
        raise RuntimeError(
            f"catalog variety links too few: {company} ({len(items)}개)"
        )
    item_list = sorted(items.values(), key=lambda item: (item["name"], item["url"]))
    fingerprint = json.dumps(item_list, ensure_ascii=False, sort_keys=True)
    return {
        "hash": hashlib.sha256(fingerprint.encode("utf-8")).hexdigest(),
        "items": item_list,
    }


def _is_cherry_catalog_name(name):
    return any(term in name for term in CHERRY_TERMS + ("미니", "대추", "방울"))


def monitor_seed_catalogs(now_kst):
    try:
        state = json.load(open(CATALOG_STATE_PATH, encoding="utf-8"))
    except Exception:
        state = {"catalogs": {}}
    catalogs = state.get("catalogs") if isinstance(state.get("catalogs"), dict) else {}
    news = []

    for page in CATALOG_PAGES:
        company = page["company"]
        old = catalogs.get(company) if isinstance(catalogs.get(company), dict) else {}
        # 파서 규칙이 바뀌면 옛 기준선(메뉴 링크 등)은 버리고 새로 잡는다.
        if old.get("parser_version") != CATALOG_PARSER_VERSION:
            old = {}
        entry = {
            "company": company,
            "urls": page["urls"],
            "parser_version": CATALOG_PARSER_VERSION,
            "checked_at": now_kst.strftime("%Y-%m-%d %H:%M KST"),
        }
        if old.get("last_change"):
            entry["last_change"] = old["last_change"]
        try:
            snapshot = _catalog_items(page)
        except Exception as e:
            # 직접 감지 불가: 옛 품종 목록이 있으면 유지, 없으면 비워 둔다.
            # 상태는 "소식 검색으로 보완"으로 명확히 적는다.
            entry["mode"] = "news_only"
            entry["status"] = "직접 감지 불가 · 소식 검색으로 보완"
            entry["reason"] = page.get("news_only_reason") or "공식 품종 페이지를 자동으로 읽지 못해 소식 검색으로 보완"
            entry["error"] = mask_secrets(e)[:160]
            entry["items"] = old.get("items", [])
            if old.get("hash"):
                entry["hash"] = old["hash"]
            catalogs[company] = entry
            print(f"[WARN] catalog monitor news-only ({company}): {mask_secrets(e)}")
        else:
            old_items = {
                item.get("url"): item.get("name", "")
                for item in old.get("items", []) if isinstance(item, dict)
            }
            new_items = {item["url"]: item["name"] for item in snapshot["items"]}
            added = [
                name for url, name in new_items.items()
                if url not in old_items and not _is_cherry_catalog_name(name)
            ]
            removed = [
                name for url, name in old_items.items()
                if url not in new_items and not _is_cherry_catalog_name(name)
            ]
            entry.update(snapshot)
            entry["mode"] = "direct"
            entry["status"] = f"공식 품종 페이지 직접 감지 중 ({len(snapshot['items'])}종)"
            # 첫 확인은 기준선만 저장한다. 이후 품종이 늘거나 줄면 소식으로 남긴다.
            if old.get("hash") and old.get("hash") != snapshot["hash"] and (added or removed):
                if added:
                    summary = f"{company} 토마토 카탈로그에 새 품종 {', '.join(added[:4])} 추가"
                    if len(added) > 4:
                        summary += f" 외 {len(added) - 4}종"
                else:
                    summary = f"{company} 토마토 카탈로그 품종 목록 변경"
                entry["last_change"] = {
                    "detected_at": now_kst.strftime("%Y-%m-%d %H:%M KST"),
                    "summary": summary,
                    "added": added,
                    "removed": removed,
                    "url": page["urls"][0],
                }
            catalogs[company] = entry

        change = entry.get("last_change") if isinstance(entry.get("last_change"), dict) else None
        if change:
            try:
                detected = datetime.strptime(
                    change.get("detected_at", ""), "%Y-%m-%d %H:%M KST"
                ).replace(tzinfo=KST)
            except Exception:
                detected = None
            if detected and detected >= now_kst - timedelta(days=30):
                cat = _seed_news_category(change.get("summary", ""))
                news.append({
                    "name": f"[카탈로그 변경] {change.get('summary', company + ' 카탈로그 변경')}",
                    "category": cat,
                    "meta": f"{company} 공식 카탈로그 · {detected.strftime('%Y년 %m월 %d일')} 감지",
                    "desc": "종묘사 공식 품종 페이지에서 품종 목록이 바뀐 것을 자동으로 감지했어요. 제목을 누르면 카탈로그로 이동합니다.",
                    "note": "새 품종은 재배 작형·내병성(HR/IR)·종자 공급 여부를 공식 카탈로그에서 최종 확인하세요.",
                    "link": _safe_http_url(change.get("url")) or page["urls"][0],
                    "photo": SEED_CATEGORY_PHOTOS.get(cat),
                })

    os.makedirs("data", exist_ok=True)
    with open(CATALOG_STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(
            {
                "updated_at": now_kst.strftime("%Y-%m-%d %H:%M KST"),
                "parser_version": CATALOG_PARSER_VERSION,
                "catalogs": catalogs,
            },
            f,
            ensure_ascii=False,
            indent=2,
        )
    return news


def main():
    now_kst = datetime.now(KST)
    # 최신 종묘사 홍보를 먼저 보여주고, 검증된 기본 품종 목록을 뒤에 둔다.
    catalog_items = monitor_seed_catalogs(now_kst)
    news_items = fetch_seed_news(max_items=6)
    items = catalog_items + news_items + list(BASE_SEEDS)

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