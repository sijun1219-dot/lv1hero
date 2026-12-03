"""광장 친선전. 한 참가자의 등록만 한 행으로 갱신한다."""
import hashlib
import random
import re
import secrets
import honors
import styles
from game import hero_grade

MENU = ["대표 등록", "무작위 대결", "지정 대결", "광장"]
COMMANDS = {"결투장", "대표 등록", "무작위 대결", "지정 대결", "결투방 개설"}


def digest(value, size):
    return hashlib.sha256(value.encode()).hexdigest()[:size]


def screen(text, buttons=MENU):
    return {"texts": [text], "buttons": buttons}


def play(text, state, uid, group, load, save, members, rng=random, wallet_update=None, standing=None):
    personal = text in ("/프로필", "프로필", "투구 보기", "명예 공방", "쌍검의 월계관 구매") or text in {n+" 구매" for n in honors.GOODS}
    if not personal and text not in COMMANDS and not text.startswith(("결투방 입장 ", "대결 ", "도전하기 ")):
        return None
    if not uid or uid == "anonymous":
        return screen("플레이어를 확인할 수 없어요.", ["광장"])
    room = digest("group:"+group, 20) if group else state.get("arena_room")
    account = digest(uid, 32)
    wallet_key = "honors:"+account
    if personal:
        wallet = load(wallet_key) or {}
        notice = ""
        if "쌍검의 월계관" in wallet.get("owned", []):
            wallet, notice = wallet_update(wallet_key, honors.refund_badge)
        if text == "투구 보기":
            reply = honors.helm_screen(standing("hero:"+account))
            if notice:
                reply["texts"].append(notice)
            return reply
        if text in ("/프로필", "프로필"):
            record = standing("hero:"+account)
            hero = record.get("hero")
            if not hero and room:
                hero = load("duel:"+room+":"+digest(room+":"+uid, 10).upper())
            reply = honors.profile(hero, wallet, bool(state.get("run")), state.get("mode") == "pick_attr",
                                   record.get("position"), record.get("population", 0))
            if hero and not record:
                reply["texts"].append("전체 순위에 참가하려면 대표 용사를 다시 등록해 주세요.")
            if notice:
                reply["texts"].append(notice)
            return reply
        if text == "쌍검의 월계관 구매":
            return honors.shop(wallet, notice or "휘장은 전체 순위에 따라 지급됩니다.")
        if text.endswith(" 구매"):
            wallet, notice = wallet_update(wallet_key, lambda w: honors.buy(w, text[:-3]))
        return honors.shop(wallet, notice)
    if state.get("run"):
        return screen("모험을 마치고 광장에 돌아오면 결투에 참가할 수 있어요.", ["이어하기"])
    if not group and text == "결투방 개설":
        code = secrets.token_hex(5).upper()
        save("arena-room:"+code, {"open": True})
        state["arena_room"] = room = code
    if not group and text.startswith("결투방 입장 "):
        code = text.split()[-1].upper()
        if not re.fullmatch("[0-9A-F]{10}", code) or not load("arena-room:"+code):
            return screen("결투방 코드를 다시 확인해 주세요.", ["결투장", "광장"])
        state["arena_room"] = room = code
    if not room:
        return screen("이 채팅에서는 결투방 코드를 사용해요. 방을 개설해 친구에게 코드를 알려주거나 ‘결투방 입장 코드’를 입력하세요.", ["결투방 개설", "광장"])
    prefix = "duel:"+room+":"
    alias = digest(room+":"+uid, 10).upper()
    key = prefix+alias
    if text == "대표 등록":
        report = state.get("meta", {}).get("last_hero_report", {})
        match = re.search(r"(\d+)점$", report.get("title", ""))
        if not match:
            return screen("모험을 한 판 마친 뒤 마지막 용사를 등록해 주세요.")
        meta = state["meta"]
        power = int(match[1]) + meta.get("transmission", 0) - meta.get("report_training", 0)
        grade, name, line = hero_grade(power, meta.get("report_ending"))
        title = f"{grade} · {name} | {power}점"
        hero = {"style":meta.get("report_style","미분류"), "account":account, "alias":alias, "power":power, "title":title, "story":(line + "\n\n" + report.get("desc", "").partition("\n\n")[2]).split("\n선택 ")[0].strip()}
        save(key, hero)
        save("hero:"+account, hero)
        return screen(f"{title}\n대표 등록 완료 · 내 용사 코드 {alias}")
    if text.startswith("도전하기 "):
        token = text.split(" ", 1)[1]

        def resolve(wallet):
            duel = wallet.get("challenge", {})
            if duel.get("token") != token or duel.get("room") != room:
                return "이미 끝났거나 교체된 명함이에요. 상대를 다시 골라 주세요."
            if "result" in duel:
                return duel["result"]
            me, other = duel["me"], duel["other"]
            a, b = (h["power"] + rng.randint(0, 30) for h in (me, other))
            left, right = me.get("style"), other.get("style")
            paired = left in styles.BEATS and right in styles.BEATS and abs(me["power"]-other["power"]) <= 30
            advantage = ""
            if paired and left != right:
                if styles.BEATS[left] == right:
                    a += 5
                    advantage = " · 내 상성 +5"
                else:
                    b += 5
                    advantage = " · 상대 상성 +5"
            result = "승리" if a > b else "패배" if a < b else "무승부"
            if abs(me["power"] - other["power"]) > 30:
                scene = "rout"
                title = "압도적인 승리" if a > b else "일방적인 패배"
                line = "모래 위에 목검이 떨어진다. 관중석의 함성이 채 잦기도 전에 심판이 기를 들었다."
            elif a > b:
                scene, title, line = "win", "친선전 · 승리", "상대가 먼저 검을 내렸다. 관중석에서 당신의 이름을 부른다."
            elif a < b:
                scene, title, line = "loss", "친선전 · 패배", "한 박자 빨랐다. 상대에게 목례하자 관중들이 두 용사에게 박수를 보낸다."
            else:
                scene, title, line = "draw", "친선전 · 무승부", "마지막 종이 울린다. 두 용사가 경기장 한가운데서 검 끝을 가볍게 맞댄다."
            if paired:
                scene, line = styles.EXCHANGES[frozenset((left, right))]
                line += f"\n나 {left} · 상대 {right}{advantage}"
            duel["result_card"] = {"title":title, "desc":line, "image":f"/img/duel_{scene}.jpg", "buttons":[]}
            duel["result"] = (f"친선전 · {result}\n내 용사 {me['alias']} · {me['title']}"
                              f"\n상대 {other['alias']} · {other['title']}"
                              f"\n\n전투력 + 기세(0~30){advantage}\n나 {a} · 상대 {b}" + honors.award(wallet))
            return duel["result"]

        wallet, message = wallet_update(wallet_key, resolve)
        reply = screen(message)
        ticket = wallet.get("challenge", {})
        if ticket.get("room") == room and ticket.get("token") == token and ticket.get("result_card"):
            reply["card"] = ticket["result_card"]
        return reply
    if text in ("무작위 대결","지정 대결") or text.startswith("대결 "):
        me = load(key)
        if not me:
            return screen("먼저 마지막 회차의 용사를 대표로 등록해 주세요.")
        if text.startswith("대결 "):
            target = text[3:].strip().upper()
            if target == alias:
                return screen("다른 용사의 코드를 골라 주세요.")
            opponent = load(prefix+target) if re.fullmatch("[A-F0-9]{10}",target) else None
            if not opponent:
                return screen("이 결투방에 등록된 용사 코드를 확인해 주세요.")
        else:
            others = [m for m in members(prefix) if m["alias"] != alias]
            if not others:
                return screen("아직 상대가 없어요. 같은 방에서 친구가 ‘대표 등록’을 누르면 대결할 수 있어요.")
            if text == "지정 대결":
                picks = rng.sample(others,min(8,len(others)))
                return screen("상대를 선택하거나 ‘대결 용사코드’를 입력하세요.\n"+"\n".join(f"{m['alias']} · {m['title']}" for m in picks),["대결 "+m["alias"] for m in picks]+["결투장"])
            opponent = rng.choice(others)
        owner = opponent.get("account")
        rank = standing("hero:"+owner) if owner else {}
        wallet = load("honors:"+owner) if owner else {}
        decorations = [name for name in honors.GOODS if name in (wallet or {}).get("owned", [])]
        lines = ["용사 코드 · "+opponent["alias"], "전투 스타일 · "+opponent.get("style","미분류"), "돌격 > 기교 > 수비 > 돌격"]
        if decorations:
            lines.append("칭호 ❖ " + " · ".join(decorations))
        if rank:
            pos = rank["position"]
            lines.append(f"전체 {pos:,}위 · {honors.helm(pos)[1]}")
        elif not owner:
            lines.append("상대가 대표를 다시 등록하면 순위 장식이 표시돼요.")
        token = secrets.token_hex(4)
        ticket = {"room":room, "token":token, "me":me, "other":opponent}
        wallet_update(wallet_key, lambda w: w.update(challenge=ticket))
        grade = opponent["title"].split(" · ")[0]
        return {"texts":["결투 상대가 나타났습니다."], "buttons":["지정 대결","무작위 대결","광장"],
                "card":{"title":opponent["title"], "desc":"\n".join(lines),
                        "image":f"/img/rank_{grade}.jpg", "buttons":["도전하기 "+token]}}
    details = "" if group else f"\n친구 초대 · 결투방 입장 {room}"
    return screen("광장 결투장\n마지막 모험의 용사를 등록하고 같은 방의 대표 용사에게 도전하세요."+details)
