"""Data Dragon(ko_KR) 원본에서 앱이 쓰는 작은 JSON 데이터를 만든다.

사용법:
    python tools/build_data.py            # data/_raw/*.json -> data/champions_ko.json, data/items_ko.json
원본: https://ddragon.leagueoflegends.com/cdn/<version>/data/ko_KR/champion.json / item.json
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
RAW = os.path.join(ROOT, "data", "_raw")
OUT = os.path.join(ROOT, "data")

# 추천에 직접 쓰는 아이템(구매 가능한 완성템 위주). ID는 Data Dragon item.json 기준.
RECOMMEND_ITEM_IDS = [
    # 방어 - AD(방어력)
    "3075",  # 가시 갑옷 (반사 + 치유 감소)
    "3143",  # 란두인의 예언
    "3068",  # 태양불꽃 방패
    "3110",  # 얼어붙은 심장
    "2502",  # 끝없는 절망
    "3742",  # 망자의 갑옷
    "3047",  # 판금 장화
    "3001",  # 저녁갑주 (방어+마방)
    "3026",  # 수호 천사
    "6333",  # 죽음의 무도
    # 방어 - AP(마법 저항)
    "3102",  # 밴시의 장막
    "3065",  # 정령의 형상
    "4401",  # 대자연의 힘
    "2504",  # 케이닉 루컨
    "6664",  # 공허한 광휘
    "3111",  # 헤르메스의 발걸음
    "3173",  # 사슬끈 분쇄자
    "3156",  # 맬모셔스의 아귀
    "3139",  # 헤르메스의 시미터
    "3091",  # 마법사의 최후
    "3157",  # 존야의 모래시계 (AP + 방어)
    # 체력/탱커
    "3083",  # 워모그의 갑옷
    "3084",  # 강철심장
    "3053",  # 스테락의 도전
    # 힐/치유 감소
    "3165",  # 모렐로노미콘
    "3033",  # 필멸자의 운명
    # 탱커 상대(방어력 관통/%체력)
    "3135",  # 공허의 지팡이
    "3036",  # 도미닉 경의 인사
    "6653",  # 리안드리의 고통
    "3071",  # 칠흑의 양날 도끼
    "3153",  # 몰락한 왕의 검
    # 서폿/팀 아이템
    "3050",  # 지크의 융합
    "3190",  # 강철의 솔라리 펜던트
    "3109",  # 기사의 맹세
    "3222",  # 미카엘의 축복
    # 딜템 참고(적 핵심 아이템/내 구매 타이밍 안내용)
    "3089",  # 라바돈의 죽음모자
    "4645",  # 그림자불꽃
    "3100",  # 리치베인
    "3116",  # 라일라이의 수정홀
    "3152",  # 마법공학 로켓 벨트
    "6657",  # 영겁의 지팡이
    "3031",  # 무한의 대검
    "6672",  # 크라켄 학살자
    "6673",  # 불멸의 철갑궁
    "3032",  # 윤 탈 야생화살
    "3087",  # 스태틱의 단검
    "3508",  # 정수 약탈자
    "3748",  # 거대한 히드라
    "3074",  # 굶주린 히드라
    "3161",  # 쇼진의 창
    "4633",  # 균열 생성기
    "3009",  # 신속의 장화
    "3117",  # 기동력의 장화
    "3158",  # 명석함의 아이오니아 장화
    "3020",  # 마법사의 신발
]


def build():
    cd = json.load(open(os.path.join(RAW, "champion_ko.json"), encoding="utf-8"))
    itd = json.load(open(os.path.join(RAW, "item_ko.json"), encoding="utf-8"))
    version = cd["version"]

    champs = {}
    for cid, c in cd["data"].items():
        champs[cid] = {
            "key": str(c["key"]),
            "ko": c["name"],
            "tags": list(c.get("tags", [])),
            "range": int(round(c["stats"].get("attackrange", 0))),
            "partype": c.get("partype", ""),
            "attack": c.get("info", {}).get("attack", 0),
            "magic": c.get("info", {}).get("magic", 0),
            "defense": c.get("info", {}).get("defense", 0),
        }

    items = {}
    all_items = itd["data"]
    for iid in RECOMMEND_ITEM_IDS:
        x = all_items.get(iid)
        if not x:
            print("missing item", iid, file=sys.stderr)
            continue
        items[iid] = {
            "name": x["name"],
            "cost": int(x.get("gold", {}).get("total", 0)),
            "tags": list(x.get("tags", [])),
        }

    # 서머너스 리프트에서 살 수 있는 완성템(파워스파이크/완성 알림 판별용)
    sr_completed = {}
    for iid, x in all_items.items():
        if len(iid) > 4:
            continue
        if not x.get("maps", {}).get("11"):
            continue
        if x.get("consumable") or x.get("requiredAlly"):
            continue
        if x.get("inStore") is False:
            continue
        cost = int(x.get("gold", {}).get("total", 0))
        if cost < 2000 or "into" in x:
            continue
        sr_completed[iid] = {"name": x["name"], "cost": cost}

    os.makedirs(OUT, exist_ok=True)
    with open(os.path.join(OUT, "champions_ko.json"), "w", encoding="utf-8") as f:
        json.dump({"version": version, "champions": champs}, f, ensure_ascii=False, indent=0)
    with open(os.path.join(OUT, "items_ko.json"), "w", encoding="utf-8") as f:
        json.dump(
            {"version": version, "items": items, "sr_completed": sr_completed},
            f,
            ensure_ascii=False,
            indent=0,
        )
    print("champions:", len(champs), "recommend items:", len(items), "sr completed:", len(sr_completed))

    # 상성 표(data/counters_src.json) -> counters_ko.json (챔프 키 검증 포함)
    csrc = os.path.join(OUT, "counters_src.json")
    if os.path.exists(csrc):
        c = json.load(open(csrc, encoding="utf-8"))
        bad = []
        for k in list(c.get("specific", {})):
            if k not in champs:
                bad.append(k)
            else:
                for p in c["specific"][k].get("picks", []):
                    if p not in champs:
                        bad.append("%s->%s" % (k, p))
        for tag, rule in c.get("by_tag", {}).items():
            for p in rule.get("picks", []):
                if p not in champs:
                    bad.append("%s->%s" % (tag, p))
        if bad:
            print("WARNING unknown champion keys in counters:", bad, file=sys.stderr)
        with open(os.path.join(OUT, "counters_ko.json"), "w", encoding="utf-8") as f:
            json.dump(c, f, ensure_ascii=False, indent=1)
        print("counters:", len(c.get("specific", {})), "specific,", len(c.get("by_tag", {})), "by_tag")


if __name__ == "__main__":
    build()
