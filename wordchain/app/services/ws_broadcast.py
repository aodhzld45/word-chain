from __future__ import annotations

import json
from typing import Set

from fastapi import WebSocket

from app.services.room_service import rooms


async def broadcast(room_id: str, payload: dict):
    room = rooms.get(room_id)
    if not room:
        return

    msg = json.dumps(payload, ensure_ascii=False)

    dead: Set[WebSocket] = set()
    for ws in list(room.clients):
        try:
            await ws.send_text(msg)
        except Exception:
            dead.add(ws)

    for ws in dead:
        room.clients.discard(ws)
        room.ws_to_name.pop(ws, None)
