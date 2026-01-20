from __future__ import annotations

import json
from fastapi import APIRouter, WebSocket, WebSocketDisconnect

from app.models.room import RoomState
from app.services.room_service import rooms, current_player, normalize_word, validate_move
from app.services.ws_broadcast import broadcast
from app.services.timer_service import arm_timer, cancel_timer

router = APIRouter()


@router.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    room_id = websocket.query_params.get("room", "demo").strip() or "demo"
    name = websocket.query_params.get("name", "익명").strip() or "익명"

    await websocket.accept()

    room = rooms.setdefault(room_id, RoomState())
    room.clients.add(websocket)
    room.ws_to_name[websocket] = name

    if name not in room.players:
        room.players.append(name)

    await websocket.send_text(json.dumps({
        "type": "state",
        "room": room_id,
        "currentWord": room.current_word,
        "usedCount": len(room.used),
        "players": room.players,
        "turnPlayer": current_player(room),
        "timeLimitSec": room.time_limit_sec,
        "minLen": room.min_len,
        "maxLen": room.max_len,
        "gameActive": room.game_active,
        "deadlineMs": int(room.deadline_ts * 1000) if room.deadline_ts else None,
        "log": [f"[시스템] '{room_id}' 방 접속: {name}"],
    }, ensure_ascii=False))

    await broadcast(room_id, {
        "type": "log",
        "log": [f"[시스템] {name} 님이 입장했습니다."],
        "players": room.players,
    })

    try:
        while True:
            raw = await websocket.receive_text()
            data = json.loads(raw)
            msg_type = data.get("type")

            if msg_type == "set_time_limit":
                sec = int(data.get("seconds", 10))
                if sec not in (5, 10, 15, 20, 30):
                    await websocket.send_text(json.dumps({
                        "type": "error",
                        "message": "허용 시간: 5/10/15/20/30"
                    }, ensure_ascii=False))
                    continue

                room.time_limit_sec = sec
                await broadcast(room_id, {
                    "type": "config",
                    "timeLimitSec": room.time_limit_sec,
                    "log": [f"[시스템] 시간 제한이 {sec}초로 설정됨"],
                })

                if room.game_active:
                    await arm_timer(room_id)
                continue

            if msg_type == "set_word_limit":
                min_len = int(data.get("min", 2))
                max_len = int(data.get("max", 6))

                if min_len < 2 or max_len < min_len or max_len > 20:
                    await websocket.send_text(json.dumps({
                        "type": "error",
                        "message": "허용 범위: min>=2, max>=min, max<=20"
                    }, ensure_ascii=False))
                    continue

                room.min_len = min_len
                room.max_len = max_len

                await broadcast(room_id, {
                    "type": "config",
                    "minLen": room.min_len,
                    "maxLen": room.max_len,
                    "log": [f"[시스템] 단어 길이 제한: {min_len}~{max_len}글자"],
                })
                continue

            if msg_type == "reset":
                room.current_word = ""
                room.used.clear()
                room.game_active = False
                room.turn_index = 0
                await cancel_timer(room)

                await broadcast(room_id, {
                    "type": "state",
                    "room": room_id,
                    "currentWord": "",
                    "usedCount": 0,
                    "players": room.players,
                    "turnPlayer": current_player(room),
                    "timeLimitSec": room.time_limit_sec,
                    "minLen": room.min_len,
                    "maxLen": room.max_len,
                    "deadlineMs": None,
                    "gameActive": room.game_active,
                    "log": [f"[시스템] {name} 님이 리셋했습니다."],
                })
                continue

            if msg_type == "start":
                start_word = normalize_word(data.get("word", ""))

                # ✅ start도 방 설정(room.min_len/max_len) 그대로 검증
                err = validate_move(room, start_word)
                if err:
                    await websocket.send_text(json.dumps({"type": "error", "message": err}, ensure_ascii=False))
                    continue

                room.current_word = start_word
                room.used = {start_word}
                room.game_active = True
                room.turn_index = 0

                await broadcast(room_id, {
                    "type": "state",
                    "room": room_id,
                    "currentWord": room.current_word,
                    "usedCount": len(room.used),
                    "players": room.players,
                    "turnPlayer": current_player(room),
                    "timeLimitSec": room.time_limit_sec,
                    "minLen": room.min_len,
                    "maxLen": room.max_len,
                    "deadlineMs": None,
                    "gameActive": room.game_active,
                    "log": [f"[시스템] 게임 시작: {name} → {start_word}"],
                })

                await arm_timer(room_id)
                continue

            if msg_type == "play":
                if not room.game_active:
                    await websocket.send_text(json.dumps({
                        "type": "error",
                        "message": "게임이 시작되지 않았어요. start를 먼저 하세요."
                    }, ensure_ascii=False))
                    continue

                turn_player = current_player(room)
                if turn_player != name:
                    await websocket.send_text(json.dumps({
                        "type": "error",
                        "message": f"지금은 {turn_player} 차례예요."
                    }, ensure_ascii=False))
                    continue

                word = normalize_word(data.get("word", ""))
                if not room.current_word:
                    await websocket.send_text(json.dumps({
                        "type": "error",
                        "message": "먼저 시작 단어를 설정해 주세요."
                    }, ensure_ascii=False))
                    continue

                err = validate_move(room, word)
                if err:
                    await websocket.send_text(json.dumps({"type": "error", "message": err}, ensure_ascii=False))
                    continue

                room.current_word = word
                room.used.add(word)

                room.turn_index = (room.turn_index + 1) % max(1, len(room.players))

                await broadcast(room_id, {
                    "type": "state",
                    "room": room_id,
                    "currentWord": room.current_word,
                    "usedCount": len(room.used),
                    "players": room.players,
                    "turnPlayer": current_player(room),
                    "timeLimitSec": room.time_limit_sec,
                    "minLen": room.min_len,
                    "maxLen": room.max_len,
                    "deadlineMs": None,
                    "gameActive": room.game_active,
                    "log": [f"{name}: {word}"],
                })

                await arm_timer(room_id)
                continue

            await websocket.send_text(json.dumps({"type": "error", "message": "알 수 없는 메시지 타입"}, ensure_ascii=False))

    except WebSocketDisconnect:
        room.clients.discard(websocket)
        left_name = room.ws_to_name.pop(websocket, name)

        if left_name in room.players:
            idx = room.players.index(left_name)
            room.players.remove(left_name)
            if room.players:
                if idx < room.turn_index:
                    room.turn_index -= 1
                room.turn_index %= len(room.players)
            else:
                room.turn_index = 0

        await broadcast(room_id, {
            "type": "log",
            "log": [f"[시스템] {left_name} 님이 퇴장했습니다."],
            "players": room.players,
        })

        if room.game_active and room.players:
            await arm_timer(room_id)
        else:
            await cancel_timer(room)
