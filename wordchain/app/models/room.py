from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from typing import Dict, Set, Optional, List

from fastapi import WebSocket

@dataclass
class RoomState:
    current_word: str = ""
    used: Set[str] = field(default_factory=set)

    clients: Set[WebSocket] = field(default_factory=set)
    ws_to_name: Dict[WebSocket, str] = field(default_factory=dict)

    # 턴제
    players: List[str] = field(default_factory=list)
    turn_index: int = 0

    # 시간 제한
    time_limit_sec: int = 10
    game_active: bool = False

    # 단어 길이 제한
    min_len: int = 2
    max_len: int = 6

    # 타이머 관리
    timer_task: Optional[asyncio.Task] = None
    timer_seq: int = 0
    deadline_ts: Optional[float] = None
