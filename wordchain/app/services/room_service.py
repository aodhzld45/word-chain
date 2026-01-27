from __future__ import annotations

import re
from typing import Dict, Optional

from app.core.regex import HANGUL_RE
from app.models.room import RoomState

# 전역 방 상태 저장소
rooms: Dict[str, RoomState] = {}

def normalize_word(raw: str) -> str:
    return re.sub(r"\s+", "", (raw or "").strip())


def first_char(w: str) -> str:
    return w[0] if w else ""


def last_char(w: str) -> str:
    return w[-1] if w else ""

# --- 두음법칙 유틸 ---

# '녀/뇨/뉴/니' 계열이 단어 첫머리에서 '여/요/유/이'로 허용
_DUEUM_N = {
    "녀": "여",
    "뇨": "요",
    "뉴": "유",
    "니": "이",
}

# '랴/려/례/료/류/리' 계열이 단어 첫머리에서 '야/여/예/요/유/이'로 허용
_DUEUM_R = {
    "랴": "야",
    "려": "여",
    "례": "예",
    "료": "요",
    "류": "유",
    "리": "이",
}

_DUEUM_R_TO_N = {
    "라": "나",
    "래": "내",
    "로": "노",
    "뢰": "뇌",
    "루": "누",
    "르": "느",
}

def dueum_variants(first_syllable: str) -> set[str]:
    """
    단어 '첫 음절'에 대해 두음법칙으로 허용되는 대체 음절들을 반환.
    (원래 음절 포함)
    """
    s = first_syllable or ""
    variants = {s}
    if s in _DUEUM_N:
        variants.add(_DUEUM_N[s])
    if s in _DUEUM_R:
        variants.add(_DUEUM_R[s])
    if s in _DUEUM_R_TO_N:
        variants.add(_DUEUM_R_TO_N[s])
    return variants

def match_first_with_dueum(expected: str, actual_first: str, allow_dueum: bool = True) -> bool:
    """
    expected(이전 단어 끝 글자)로 actual_first(다음 단어 첫 글자)가 시작 가능한지 판단.
    allow_dueum=True면 actual_first가 두음 변환으로 expected와 매칭되는 것도 허용.
    """
    if expected == actual_first:
        return True
    if not allow_dueum:
        return False
    return (
        expected in dueum_variants(actual_first)
        or actual_first in dueum_variants(expected)
    )

def current_player(room: RoomState) -> Optional[str]:
    if not room.players:
        return None
    room.turn_index %= len(room.players)
    return room.players[room.turn_index]


def validate_move(room: RoomState, word: str) -> Optional[str]:
    w = normalize_word(word)

    # 길이 제한
    if len(w) < room.min_len:
        return f"{room.min_len}글자 이상 단어만 가능해요."
    if room.max_len > 0 and len(w) > room.max_len:
        return f"{room.max_len}글자 이하 단어만 가능해요."

    # 한글 검증
    if not HANGUL_RE.match(w):
        return "한글 2글자 이상 단어만 가능해요."

    # 끝말 규칙 - 두음 법칙
    if room.current_word:
        need = last_char(room.current_word)
        next_first = first_char(w)
        if not match_first_with_dueum(need, next_first, allow_dueum=True):
            return f"규칙 위반! '{need}'(으)로 시작해야 해요. (두음 허용)"

    # 중복 단어
    if w in room.used:
        return "이미 사용된 단어예요."
    
    return None
