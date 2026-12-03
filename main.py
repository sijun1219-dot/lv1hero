"""레벨 1 용사 — 카카오톡 챗봇 스킬 서버.

카카오 챗봇 관리자센터의 스킬 URL에  https://<서버 주소>/skill  을 등록한다.
유저 진행 상황은 Supabase의 players 테이블에 저장한다.
(SUPABASE_URL / SUPABASE_KEY 환경 변수가 없으면 서버 메모리에만 저장한다. 테스트용.)
"""
import logging
import os

import httpx
from fastapi import FastAPI, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.staticfiles import StaticFiles

from threading import Lock
from copy import deepcopy
import arena
import game

logging.basicConfig(level=logging.INFO)
log = logging.getLogger("level1-hero")

SUPABASE_URL = os.environ.get("SUPABASE_URL", "").rstrip("/")
SUPABASE_KEY = os.environ.get("SUPABASE_KEY", "")
USE_DB = bool(SUPABASE_URL and SUPABASE_KEY)

app = FastAPI()

# 이벤트 이미지: 저장소의 images 폴더를 https://<서버 주소>/img/ 로 내보낸다
SQUARE_IMAGE_PATH = "/art/261203-v5"
if game.IMAGE_DIR.is_dir():
    app.mount(SQUARE_IMAGE_PATH, StaticFiles(directory=game.IMAGE_DIR), name="square_art")
    app.mount("/img", StaticFiles(directory=game.IMAGE_DIR), name="img")
# 이미지 주소 앞에 붙일 서버 주소. Render가 RENDER_EXTERNAL_URL을 자동으로 넣어 준다.
PUBLIC_URL = (os.environ.get("PUBLIC_URL") or os.environ.get("RENDER_EXTERNAL_URL") or "").rstrip("/")
_memory = {}
_http = httpx.Client(timeout=3.0)


def _headers(extra=None):
    h = {"apikey": SUPABASE_KEY, "Authorization": f"Bearer {SUPABASE_KEY}",
         "Content-Type": "application/json"}
    h.update(extra or {})
    return h


def load_state(user_id):
    if not USE_DB:
        return dict(_memory.get(user_id, {}))
    r = _http.get(f"{SUPABASE_URL}/rest/v1/players",
                  params={"user_id": f"eq.{user_id}", "select": "state"}, headers=_headers())
    r.raise_for_status()
    rows = r.json()
    return rows[0]["state"] if rows else {}


def save_state(user_id, state):
    if not USE_DB:
        _memory[user_id] = dict(state)
        return
    r = _http.post(f"{SUPABASE_URL}/rest/v1/players",
                   params={"on_conflict": "user_id"},
                   headers=_headers({"Prefer": "resolution=merge-duplicates,return=minimal"}),
                   json={"user_id": user_id, "state": state})
    r.raise_for_status()


_wallet_lock = Lock()


def update_wallet(key, change):
    # Conditional writes keep purchases and the daily reward idempotent across workers.
    with _wallet_lock:
        for _ in range(6):
            previous = load_state(key)
            current = deepcopy(previous)
            notice = change(current)
            if current == previous:
                return current, notice
            version = previous.get("version", 0)
            current["version"] = version + 1
            if not USE_DB:
                save_state(key, current)
                return current, notice
            url = f"{SUPABASE_URL}/rest/v1/players"
            if not previous:
                response = _http.post(url, headers=_headers({"Prefer":"resolution=ignore-duplicates,return=representation"}),
                                      params={"on_conflict":"user_id"}, json={"user_id":key, "state":current})
            else:
                response = _http.patch(url, headers=_headers({"Prefer":"return=representation"}),
                                       params={"user_id":"eq."+key, "state->>version":"eq."+str(version)},
                                       json={"state":current})
            response.raise_for_status()
            if response.json():
                return current, notice
    raise RuntimeError("동시 변경된 인장 지갑")


def hero_standing(key):
    if USE_DB:
        response = _http.post(f"{SUPABASE_URL}/rest/v1/rpc/hero_standing",
                              headers=_headers(), json={"member_key":key})
        response.raise_for_status()
        rows = response.json()
        return rows[0] if rows else {}
    heroes = sorted(((k, v) for k, v in list(_memory.items()) if k.startswith("hero:")),
                    key=lambda pair: (-pair[1]["power"], pair[0]))
    for position, (member, hero) in enumerate(heroes, 1):
        if member == key:
            return {"position":position, "population":len(heroes), "hero":hero}
    return {}


def arena_members(prefix):
    if not USE_DB:
        return [row for key, row in list(_memory.items()) if key.startswith(prefix)]
    rows = []
    while True:
        response = _http.get(f"{SUPABASE_URL}/rest/v1/players",
                             params={"user_id": "like." + prefix + "*", "select": "state",
                                     "order": "user_id.asc", "limit": 100, "offset": len(rows)},
                             headers=_headers())
        response.raise_for_status()
        page = response.json()
        rows.extend(item["state"] for item in page)
        if len(page) < 100:
            return rows


def kakao_response(reply, base_url=""):
    """게임 엔진의 결과를 카카오 스킬 응답(JSON)으로 바꾼다.
    말풍선은 최대 3개, 한 개는 1000자까지, 버튼은 최대 10개·14자까지."""
    card = reply.get("card")
    texts = [t[:1000] for t in reply["texts"]][-(2 if card else 3):]
    outputs = [{"simpleText": {"text": t}} for t in texts]
    if card:
        body = {
            "title": card["title"][:50],
            "description": card["desc"],
            "buttons": [{"label": "도전하기" if b.startswith("도전하기 ") else b[:14], "action": "message", "messageText": b}
                        for b in card["buttons"][:3]],
            "buttonLayout": "vertical",
        }
        if card.get("image"):      # 이미지가 있으면 이미지 카드, 없으면 글 카드
            image = card["image"]
            if image.startswith("/"):          # images 폴더의 파일이면 서버 주소를 앞에 붙인다
                if image.startswith("/img/"):
                    image = SQUARE_IMAGE_PATH + image[4:]
                image = (PUBLIC_URL or base_url) + image
            body["thumbnail"] = {"imageUrl": image, "fixedRatio": True}
            body["description"] = card["desc"][:230]
            outputs.append({"basicCard": body})
        else:
            outputs.append({"textCard": body})
    if reply.get("hero_report"):
        report = reply["hero_report"]
        item = {"title": report["title"], "description": report["desc"],
                "thumbnail": {"imageUrl": (PUBLIC_URL or base_url) + SQUARE_IMAGE_PATH + "/" + report["image"].split("/")[-1], "fixedRatio": True}}
        if card:
            # Keep the ending artwork and the full verdict within three Kakao bubbles.
            if len(outputs) == 3 and len(outputs[0]["simpleText"]["text"]) + len(outputs[1]["simpleText"]["text"]) + 2 <= 1000:
                outputs[:2] = [{"simpleText": {"text": "\n\n".join(x["simpleText"]["text"] for x in outputs[:2])}}]
            if len(outputs) == 3:
                outputs[-1] = {"carousel": {"type": "basicCard", "items": [outputs[-1]["basicCard"], item]}}
            else:
                outputs.append({"basicCard": item})
        else:
            if len(outputs) == 3:
                outputs[0:2] = [{"simpleText": {"text": "\n\n".join(x["simpleText"]["text"] for x in outputs[:2])[:1000]}}]
            outputs.append({"basicCard": item})
    if not outputs:
        outputs = [{"simpleText": {"text": "…"}}]
    return {
        "version": "2.0",
        "template": {
            "outputs": outputs,
            "quickReplies": [
                {"label": "도전하기" if b.startswith("도전하기 ") else b[:14], "action": "message", "messageText": b}
                for b in reply["buttons"][:10]
            ],
        },
    }


def is_welcome(body, utterance):
    """웰컴 블록(채팅방 첫 입장) 요청인지. 블록 이름이 조금 달라도 잡히게 넓게 본다."""
    names = [(body.get("intent") or {}).get("name") or "",
             ((body.get("userRequest") or {}).get("block") or {}).get("name") or ""]
    if any("웰컴" in n or "welcome" in n.lower() for n in names):
        return True
    return utterance == ""


@app.get("/")
def health():
    images = sum(1 for e in game.DATA["events"].values() if e.get("image"))
    return {"ok": True, "events": len(game.DATA["events"]), "images": images, "db": USE_DB}


@app.post("/skill")
async def skill(request: Request):
    try:
        body = await request.json()
        utterance = ((body.get("userRequest") or {}).get("utterance") or "").strip()
        log.info("skill in: intent=%r block=%r utterance=%r",
                 (body.get("intent") or {}).get("name"),
                 ((body.get("userRequest") or {}).get("block") or {}).get("name"),
                 utterance)

        proto = request.headers.get("x-forwarded-proto", request.url.scheme)
        host = request.headers.get("x-forwarded-host") or request.headers.get("host", "")
        base_url = f"{proto}://{host}"

        # 웰컴 블록(채팅방 첫 입장)이면 환영 카드를 보여 준다.
        # '시작' 같은 명령어는 게임 엔진이 처리하도록 그대로 넘긴다 (진행 중인 판 보호).
        if is_welcome(body, utterance):
            return kakao_response(game.intro_screen(), base_url)

        user = (body.get("userRequest") or {}).get("user") or {}
        user_id = user.get("id") or "anonymous"
        state = await run_in_threadpool(load_state, user_id)
        req = body.get("userRequest") or {}
        group = (req.get("botGroupKey") or (req.get("user") or {}).get("properties", {}).get("botGroupKey")
                 or body.get("botGroupKey"))
        reply = await run_in_threadpool(arena.play, utterance, state, user_id, group,
                                        load_state, save_state, arena_members, wallet_update=update_wallet, standing=hero_standing)
        if reply is not None:
            if utterance == "결투방 개설" or utterance.startswith("결투방 입장 "):
                await run_in_threadpool(save_state, user_id, state)
            return kakao_response(reply, base_url)
        reply = game.handle(state, utterance)
        await run_in_threadpool(save_state, user_id, state)
        return kakao_response(reply, base_url)
    except Exception:
        log.exception("skill error")
        return kakao_response({
            "texts": ["잠시 문제가 생겼어요. 조금 뒤에 '이어하기'를 눌러 주세요."],
            "buttons": ["이어하기"],
        })
