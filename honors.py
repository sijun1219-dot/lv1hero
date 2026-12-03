"""대표 용사 명함과 계정 공용 장식."""
from datetime import datetime
from zoneinfo import ZoneInfo

GOODS = {
    "황혼의 도전자": (3, "칭호"),
}


HELMS = (
    (10, "태양제관의 투구", "금빛 깃이 펼쳐지면 광장의 모든 검이 태양을 향해 고개를 든다.", "helm0"),
    (50, "월식군주의 투구", "두 은빛 초승달 사이로 보랏빛 별 하나가 타오른다.", "helm1"),
    (100, "홍련불사조의 투구", "재 속에서 되살아난 불새가 그 주인의 이마에 내려앉았다.", "helm2"),
    (300, "벽뢰창룡의 투구", "푸른 용비늘을 두드리면 먼 하늘에서 우레가 답한다.", "helm3"),
    (1000, "폭풍그리핀의 투구", "폭풍을 가른 은빛 부리 아래 매서운 시선이 머문다.", "helm4"),
    (3000, "서리송곳니의 투구", "서릿발 서린 은빛 늑대의 이빨 사이로 설원의 푸른 달이 비친다.", "helm_frostwolf"),
    (6000, "적사매의 투구", "붉은 모래바람이 잠들면 구릿빛 매의 깃 위로 마지막 햇살이 내려앉는다.", "helm_duskfalcon"),
    (10000, "녹림왕의 뿔투구", "오래된 숲이 가장 곧은 뿔을 내어 길을 지키는 이에게 씌웠다.", "helm5"),
    (None, "녹슨 철투구", "불빛 아래 붉은 녹이 드러난다. 움푹 팬 자국마다 누군가의 첫 전투가 남아 있다.", "helm_rusted"),
)


def helm(position):
    for index, (limit, name, lore, asset) in enumerate(HELMS):
        if limit is None or position <= limit:
            return index, name, lore


def helm_screen(record):
    if not record:
        return {"texts":["대표 용사를 등록하면 전체 순위에 맞는 투구를 받을 수 있어요."], "buttons":["/프로필"]}
    position = record["position"]
    index, name, lore = helm(position)
    lower = 1 if index == 0 else HELMS[index-1][0] + 1
    upper = HELMS[index][0]
    band = f"{lower:,}~{upper:,}위" if upper else f"{lower:,}위 이하"
    return {"texts":[], "buttons":["/프로필"], "card":{"title":"✦ "+name+" ✦",
            "desc":f"현재 전체 {position:,}위 / {record['population']:,}명\n수여 구간 · {band}\n\n{lore}",
            "image":f"/img/{HELMS[index][3]}.jpg", "buttons":[] }}


def refund_badge(wallet):
    if "쌍검의 월계관" in wallet.get("owned", []):
        wallet["owned"].remove("쌍검의 월계관")
        wallet["seals"] = wallet.get("seals", 0) + 6
        return "기존 구매 휘장 환급 · 인장 +6"
    return ""


def award(wallet):
    day = datetime.now(ZoneInfo("Asia/Seoul")).date().isoformat()
    if wallet.get("day") == day:
        return ""
    wallet["day"] = day
    wallet["seals"] = wallet.get("seals", 0) + 3
    return "\n오늘의 첫 친선전 · 결투의 인장 +3"


def buy(wallet, name):
    price, kind = GOODS[name]
    owned = wallet.setdefault("owned", [])
    if name in owned:
        return "이미 명함에 새긴 장식이에요."
    if wallet.get("seals", 0) < price:
        return "결투의 인장이 부족해요. 매일 첫 친선전에서 3개를 받아요."
    wallet["seals"] -= price
    owned.append(name)
    return f"{kind} 〈{name}〉을 명함에 새겼어요."


def shop(wallet, notice=""):
    buttons = [name+" 구매" for name in GOODS if name not in wallet.get("owned", [])]
    return {"texts": [line for line in (notice, f"명예 공방 · 결투의 인장 {wallet.get('seals',0)}개\n칭호 〈황혼의 도전자〉 · 인장 3개\n휘장은 전체 전투력 순위에 따라 표시됩니다.\n구매하면 대표 용사 명함에 자동으로 장식됩니다.") if line],
            "buttons": buttons + ["/프로필"]}


def profile(hero, wallet, active, picking, position=None, population=0):
    nav = ["이어하기"] if active or picking else ["결투장", "광장"]
    if not hero:
        return {"texts":["대표 용사의 자리가 비어 있어요. 모험을 마친 뒤 광장 결투장에서 ‘대표 등록’을 누르세요."], "buttons":nav}
    grade, _, rest = hero["title"].partition(" · ")
    name = rest.split(" | ")[0]
    owned = wallet.get("owned", [])
    lines = [f"{grade}등급   ◆   전투력 {hero['power']}"]
    lines.append("전투 스타일 · "+hero.get("style","미분류"))
    if "황혼의 도전자" in owned:
        lines.append("칭호  ❖  황혼의 도전자")
    if position:
        lines.append(f"전체 {population}명 중 {position}위")
        lines.append("순위 휘장  ✦  " + helm(position)[1])
    if hero.get("story"):
        lines.extend(["", hero["story"]])
    lines.append(f"용사 코드 · {hero['alias']}")
    return {"texts":[], "buttons":nav + ["명예 공방","기록"],
            "card":{"title":"✦ "+name+" ✦", "desc":"\n".join(lines),
                    "image":f"/img/rank_{grade}.jpg", "buttons":["투구 보기"] if position else []}}
