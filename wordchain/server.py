# from __future__ import annotations

# import asyncio
# import json
# import re
# import time
# from dataclasses import dataclass, field
# from pathlib import Path
# from typing import Dict, Set, Optional, List

# from fastapi import FastAPI, WebSocket, WebSocketDisconnect
# from fastapi.responses import FileResponse
# from fastapi.staticfiles import StaticFiles

# app = FastAPI()

# BASE_DIR = Path(__file__).resolve().parent
# STATIC_DIR = BASE_DIR / "static"

# app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")

# @app.get("/")
# def index():
#     return FileResponse(STATIC_DIR / "index.html")


# HANGUL_RE = re.compile(r"^[가-힣]{2,}$")

# def normalize_word(raw: str) -> str:
#     return re.sub(r"\s+", "", (raw or "").strip())

# def first_char(w: str) -> str:
#     return w[0] if w else ""

# def last_char(w: str) -> str:
#     return w[-1] if w else ""


# @dataclass
# class RoomState:
#     current_word: str = ""
#     used: Set[str] = field(default_factory=set)

#     clients: Set[WebSocket] = field(default_factory=set)
#     ws_to_name: Dict[WebSocket, str] = field(default_factory=dict)

#     # 턴제용
#     players: List[str] = field(default_factory=list)
#     turn_index: int = 0

#     # 시간제한(초): 5, 10 등
#     time_limit_sec: int = 10
#     game_active: bool = False
    
#     # 단어 길이 제한
#     min_len: int = 2
#     max_len: int = 6   

#     # 타이머 관리
#     timer_task: Optional[asyncio.Task] = None
#     timer_seq: int = 0           # 타이머가 갱신될 때마다 증가 (이전 타이머 무효화)
#     deadline_ts: Optional[float] = None  # epoch seconds


# rooms: Dict[str, RoomState] = {}


# def current_player(room: RoomState) -> Optional[str]:
#     if not room.players:
#         return None
#     room.turn_index %= len(room.players)
#     return room.players[room.turn_index]


# async def broadcast(room_id: str, payload: dict):
#     room = rooms.get(room_id)
#     if not room:
#         return
#     msg = json.dumps(payload, ensure_ascii=False)

#     dead: Set[WebSocket] = set()
#     for ws in list(room.clients):
#         try:
#             await ws.send_text(msg)
#         except Exception:
#             dead.add(ws)

#     for ws in dead:
#         room.clients.discard(ws)
#         room.ws_to_name.pop(ws, None)


# async def cancel_timer(room: RoomState):
#     if room.timer_task and not room.timer_task.done():
#         room.timer_task.cancel()
#         try:
#             await room.timer_task
#         except asyncio.CancelledError:
#             pass
#     room.timer_task = None
#     room.deadline_ts = None


# async def arm_timer(room_id: str):
#     """
#     현재 턴 플레이어에게 time_limit_sec 만큼 시간 부여.
#     시간 내 제출 없으면 해당 플레이어 패배 처리.
#     """
#     room = rooms.get(room_id)
#     if not room:
#         return

#     await cancel_timer(room)

#     # 게임이 아니거나 플레이어가 없으면 타이머 없음
#     if not room.game_active or not room.players or room.time_limit_sec <= 0:
#         return

#     room.timer_seq += 1
#     my_seq = room.timer_seq

#     room.deadline_ts = time.time() + room.time_limit_sec
#     turn_player = current_player(room)

#     # 클라이언트에게 현재 턴/데드라인 알림 (UI에서 카운트다운 가능)
#     await broadcast(room_id, {
#         "type": "turn",
#         "turnPlayer": turn_player,
#         "timeLimitSec": room.time_limit_sec,
#         "deadlineMs": int(room.deadline_ts * 1000),
#     })

#     async def _task():
#         try:
#             await asyncio.sleep(room.time_limit_sec)

#             room2 = rooms.get(room_id)
#             if not room2 or not room2.game_active:
#                 return
#             if room2.timer_seq != my_seq:
#                 return  # 이미 다음 턴으로 넘어가서 타이머 갱신됨

#             loser = current_player(room2)
#             room2.game_active = False

#             await broadcast(room_id, {
#                 "type": "game_over",
#                 "reason": "timeout",
#                 "loser": loser,
#                 "message": f"[시스템] 시간 초과! {loser} 님 패배",
#             })
#         except asyncio.CancelledError:
#             return

#     room.timer_task = asyncio.create_task(_task())


# def validate_move(room: RoomState, word: str) -> Optional[str]:
    
#     w = normalize_word(word)
#     # 길이 제한
#     if len(w) < room.min_len:
#         return f"{room.min_len}글자 이상 단어만 가능해요."
#     if room.max_len > 0 and len(w) > room.max_len:
#         return f"{room.max_len}글자 이하 단어만 가능해요."
    
#     if not HANGUL_RE.match(w):
#         return "한글 2글자 이상 단어만 가능해요."
#     if room.current_word:
#         need = last_char(room.current_word)
#         if first_char(w) != need:
#             return f"규칙 위반! '{need}'(으)로 시작해야 해요."
#     if w in room.used:
#         return "이미 사용된 단어예요."
#     return None


# @app.websocket("/ws")
# async def ws_endpoint(websocket: WebSocket):
#     room_id = websocket.query_params.get("room", "demo").strip() or "demo"
#     name = websocket.query_params.get("name", "익명").strip() or "익명"

#     await websocket.accept()

#     room = rooms.setdefault(room_id, RoomState())
#     room.clients.add(websocket)
#     room.ws_to_name[websocket] = name

#     # 방 플레이어 목록 등록(닉네임 기준 단순 유니크)
#     if name not in room.players:
#         room.players.append(name)

#     # 접속자에게 현재 상태 보내기
#     await websocket.send_text(json.dumps({
#         "type": "state",
#         "room": room_id,
#         "currentWord": room.current_word,
#         "usedCount": len(room.used),
#         "players": room.players,
#         "turnPlayer": current_player(room),
#         "timeLimitSec": room.time_limit_sec,
#         "minLen": room.min_len,
#         "maxLen": room.max_len,
#         "gameActive": room.game_active,
#         "deadlineMs": int(room.deadline_ts * 1000) if room.deadline_ts else None,
#         "log": [f"[시스템] '{room_id}' 방 접속: {name}"],
#     }, ensure_ascii=False))

#     await broadcast(room_id, {
#         "type": "log",
#         "log": [f"[시스템] {name} 님이 입장했습니다."],
#         "players": room.players,
#     })

#     # 게임 중이면 접속자 추가로 인해 턴/타이머를 바꿀 필요는 없고(정책),
#     # 필요 시 별도 정책으로 변경 가능.

#     try:
#         while True:
#             raw = await websocket.receive_text()
#             data = json.loads(raw)
#             msg_type = data.get("type")

#             # 시간제한 설정: {type:"set_time_limit", seconds:5}
#             if msg_type == "set_time_limit":
#                 sec = int(data.get("seconds", 10))
#                 if sec not in (5, 10, 15, 20, 30):
#                     await websocket.send_text(json.dumps({"type": "error", "message": "허용 시간: 5/10/15/20/30"}, ensure_ascii=False))
#                     continue
#                 room.time_limit_sec = sec
#                 await broadcast(room_id, {
#                     "type": "config",
#                     "timeLimitSec": room.time_limit_sec,
#                     "log": [f"[시스템] 시간 제한이 {sec}초로 설정됨"],
#                 })
#                 # 게임 중이면 현재 턴부터 새 시간으로 재설정
#                 if room.game_active:
#                     await arm_timer(room_id)
#                 continue
            
#             # 길이 제한 설정: {type:"set_word_limit", min:2, max:6}
#             if msg_type == "set_word_limit":
#                 min_len = int(data.get("min", 2))
#                 max_len = int(data.get("max", 6))

#                 if min_len < 2 or max_len < min_len or max_len > 20:
#                     await websocket.send_text(json.dumps({"type":"error","message":"허용 범위: min>=2, max>=min, max<=20"}, ensure_ascii=False))
#                     continue

#                 room.min_len = min_len
#                 room.max_len = max_len

#                 await broadcast(room_id, {
#                     "type": "config",
#                     "minLen": room.min_len,
#                     "maxLen": room.max_len,
#                     "log": [f"[시스템] 단어 길이 제한: {min_len}~{max_len}글자"],
#                 })
#                 continue
            
#             if msg_type == "reset":
#                 room.current_word = ""
#                 room.used.clear()
#                 room.game_active = False
#                 room.turn_index = 0
#                 await cancel_timer(room)

#                 await broadcast(room_id, {
#                     "type": "state",
#                     "room": room_id,
#                     "currentWord": "",
#                     "usedCount": 0,
#                     "players": room.players,
#                     "turnPlayer": current_player(room),
#                     "timeLimitSec": room.time_limit_sec,
#                     "minLen": room.min_len,
#                     "maxLen": room.max_len,
#                     "deadlineMs": None,
#                     "gameActive": room.game_active,
#                     "log": [f"[시스템] {name} 님이 리셋했습니다."],
#                 })
#                 continue

#             if msg_type == "start":
#                 start_word = normalize_word(data.get("word", ""))
                
#                 #  방 설정 반영한 검증으로 변경
#                 tmp_room = RoomState(min_len=room.min_len, max_len=room.max_len)
#                 err = validate_move(tmp_room, start_word)
#                 if err:
#                     await websocket.send_text(json.dumps({"type": "error", "message": err}, ensure_ascii=False))
#                     continue
                
#                 room.current_word = start_word
#                 room.used = {start_word}
#                 room.game_active = True
#                 room.turn_index = 0  # 첫 턴은 players[0]

#                 await broadcast(room_id, {
#                     "type": "state",
#                     "room": room_id,
#                     "currentWord": room.current_word,
#                     "usedCount": len(room.used),
#                     "players": room.players,
#                     "turnPlayer": current_player(room),
#                     "timeLimitSec": room.time_limit_sec,
#                     "minLen": room.min_len,
#                     "maxLen": room.max_len,
#                     "deadlineMs": None,
#                     "gameActive": room.game_active,
#                     "log": [f"[시스템] 게임 시작: {name} → {start_word}"],
#                 })

#                 # 첫 턴 타이머 가동
#                 await arm_timer(room_id)
#                 continue

#             if msg_type == "play":
#                 if not room.game_active:
#                     await websocket.send_text(json.dumps({"type": "error", "message": "게임이 시작되지 않았어요. start를 먼저 하세요."}, ensure_ascii=False))
#                     continue

#                 # 턴 검사
#                 turn_player = current_player(room)
#                 if turn_player != name:
#                     await websocket.send_text(json.dumps({"type": "error", "message": f"지금은 {turn_player} 차례예요."}, ensure_ascii=False))
#                     continue

#                 word = normalize_word(data.get("word", ""))
#                 if not room.current_word:
#                     await websocket.send_text(json.dumps({"type": "error", "message": "먼저 시작 단어를 설정해 주세요."}, ensure_ascii=False))
#                     continue

#                 err = validate_move(room, word)
#                 if err:
#                     await websocket.send_text(json.dumps({"type": "error", "message": err}, ensure_ascii=False))
#                     continue

#                 room.current_word = word
#                 room.used.add(word)

#                 # 다음 턴으로
#                 room.turn_index = (room.turn_index + 1) % max(1, len(room.players))

#                 await broadcast(room_id, {
#                     "type": "state",
#                     "room": room_id,
#                     "currentWord": room.current_word,
#                     "usedCount": len(room.used),
#                     "players": room.players,
#                     "turnPlayer": current_player(room),
#                     "timeLimitSec": room.time_limit_sec,
#                     "minLen": room.min_len,
#                     "maxLen": room.max_len,
#                     "deadlineMs": None,
#                     "gameActive": room.game_active,
#                     "log": [f"{name}: {word}"],
#                 })

#                 # 다음 턴 타이머 재가동
#                 await arm_timer(room_id)
#                 continue

#             await websocket.send_text(json.dumps({"type": "error", "message": "알 수 없는 메시지 타입"}, ensure_ascii=False))

#     except WebSocketDisconnect:
#         room.clients.discard(websocket)
#         left_name = room.ws_to_name.pop(websocket, name)

#         # 플레이어 목록에서도 제거(동명이인/다중세션 고려 안 하는 간단 정책)
#         if left_name in room.players:
#             idx = room.players.index(left_name)
#             room.players.remove(left_name)
#             # 턴 인덱스 보정
#             if room.players:
#                 if idx < room.turn_index:
#                     room.turn_index -= 1
#                 room.turn_index %= len(room.players)
#             else:
#                 room.turn_index = 0

#         await broadcast(room_id, {
#             "type": "log",
#             "log": [f"[시스템] {left_name} 님이 퇴장했습니다."],
#             "players": room.players,
#         })

#         # 게임 중인데 현재 턴 플레이어가 나가면 → 다음 사람 턴으로 넘기고 타이머 재가동
#         if room.game_active and room.players:
#             await arm_timer(room_id)
#         else:
#             await cancel_timer(room)
