"""모험에서 처음 택한 유효 행동을 장면당 한 번 기록한다."""
from collections import Counter

BEATS = {"돌격형": "기교형", "기교형": "수비형", "수비형": "돌격형"}
EXCHANGES = {
    frozenset(["돌격형"]): ("rush", "두 목검이 모래바람 한가운데서 맞부딪친다."),
    frozenset(["수비형"]): ("guard", "두 방패 너머로 시선이 오간다. 먼저 움직이는 쪽이 틈을 내준다."),
    frozenset(["기교형"]): ("feint", "두 검객이 반원을 그리며 서로의 발끝을 읽는다."),
    frozenset(["수비형","돌격형"]): ("parry", "정면에서 밀려든 목검이 방패에 걸린다. 반격할 틈이 열린다."),
    frozenset(["기교형","수비형"]): ("flank", "방패가 들리자 녹색 망토가 그 바깥으로 미끄러진다."),
    frozenset(["돌격형","기교형"]): ("press", "허초가 채 끝나기 전에 돌격하는 검이 거리를 좁힌다."),
}


def record(run, event, choice):
    style = choice.get("style")
    if style and event not in run.setdefault("style_events", []):
        run["style_events"].append(event)
        run.setdefault("style_actions", []).append(style)


def dominant(run):
    actions = run.get("style_actions", [])
    counts = Counter(actions)
    return max(reversed(actions), key=counts.get) if counts else "미분류"
