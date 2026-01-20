from __future__ import annotations

import asyncio
import time

from app.services.room_service import rooms, current_player
from app.services.ws_broadcast import broadcast


async def cancel_timer(room):
    if room.timer_task and not room.timer_task.done():
        room.timer_task.cancel()
        try:
            await room.timer_task
        except asyncio.CancelledError:
            pass
    room.timer_task = None
    room.deadline_ts = None


async def arm_timer(room_id: str):
    """
    현재 턴 플레이어에게 time_limit_sec 만큼 시간 부여.
    시간 내 제출 없으면 해당 플레이어 패배 처리.
    """
    room = rooms.get(room_id)
    if not room:
        return

    await cancel_timer(room)

    if not room.game_active or not room.players or room.time_limit_sec <= 0:
        return

    room.timer_seq += 1
    my_seq = room.timer_seq

    room.deadline_ts = time.time() + room.time_limit_sec
    turn_player = current_player(room)

    await broadcast(room_id, {
        "type": "turn",
        "turnPlayer": turn_player,
        "timeLimitSec": room.time_limit_sec,
        "deadlineMs": int(room.deadline_ts * 1000),
    })

    async def _task():
        try:
            await asyncio.sleep(room.time_limit_sec)

            room2 = rooms.get(room_id)
            if not room2 or not room2.game_active:
                return
            if room2.timer_seq != my_seq:
                return

            loser = current_player(room2)
            room2.game_active = False

            await broadcast(room_id, {
                "type": "game_over",
                "reason": "timeout",
                "loser": loser,
                "message": f"[시스템] 시간 초과! {loser} 님 패배",
            })
        except asyncio.CancelledError:
            return

    room.timer_task = asyncio.create_task(_task())
