"""Panel layout presets.

Rects are normalized [x, y, w, h] inside the page content box. Gaps are part of
the coordinates, so the renderer can simply draw each rect and let the paper
show through as the gutter.
"""
from __future__ import annotations

from .constants import ANGLES, SHOTS


def _bounds(weights: list[float], gap: float) -> list[tuple[float, float]]:
    n = len(weights)
    total_gap = gap * (n - 1)
    usable = 1.0 - total_gap
    out: list[tuple[float, float]] = []
    cursor = 0.0
    for i, weight in enumerate(weights):
        length = usable * weight / sum(weights)
        out.append((cursor, length))
        cursor += length
        if i < n - 1:
            cursor += gap
    return out


def grid(cols: int, rows: int, gap: float = 0.018,
         row_weights: list[float] | None = None) -> list[list[float]]:
    xs = _bounds([1.0] * cols, gap)
    ys = _bounds(row_weights or [1.0] * rows, gap)
    rects: list[list[float]] = []
    for y, h in ys:
        for x, w in xs:
            rects.append([round(x, 4), round(y, 4), round(w, 4), round(h, 4)])
    return rects


def tier(top_ratio: float = 0.48, gap: float = 0.018) -> list[list[float]]:
    top_h = (1.0 - gap) * top_ratio
    bottom_h = 1.0 - top_h - gap
    half = (1.0 - gap) / 2
    return [
        [0.0, 0.0, 1.0, round(top_h, 4)],
        [0.0, round(top_h + gap, 4), round(half, 4), round(bottom_h, 4)],
        [round(half + gap, 4), round(top_h + gap, 4), round(half, 4), round(bottom_h, 4)],
    ]


def tier_reverse(bottom_ratio: float = 0.48, gap: float = 0.018) -> list[list[float]]:
    bottom_h = (1.0 - gap) * bottom_ratio
    top_h = 1.0 - bottom_h - gap
    half = (1.0 - gap) / 2
    return [
        [0.0, 0.0, round(half, 4), round(top_h, 4)],
        [round(half + gap, 4), 0.0, round(half, 4), round(top_h, 4)],
        [0.0, round(top_h + gap, 4), 1.0, round(bottom_h, 4)],
    ]


def strips(n: int, gap: float = 0.018) -> list[list[float]]:
    ys = _bounds([1.0] * n, gap)
    return [[0.0, round(y, 4), 1.0, round(h, 4)] for y, h in ys]


def vertical_strips(n: int, gap: float = 0.018) -> list[list[float]]:
    xs = _bounds([1.0] * n, gap)
    return [[round(x, 4), 0.0, round(w, 4), 1.0] for x, w in xs]


def _action_5() -> list[list[float]]:
    gap = 0.018
    ys = _bounds([0.38, 0.30, 0.32], gap)
    out: list[list[float]] = []
    out.append([0.0, ys[0][0], 1.0, ys[0][1]])
    xs = _bounds([1.0, 1.0, 1.0], gap)
    for x, w in xs:
        out.append([x, ys[1][0], w, ys[1][1]])
    out.append([0.0, ys[2][0], 1.0, ys[2][1]])
    return [[round(v, 4) for v in r] for r in out]


def _focus_1_3() -> list[list[float]]:
    gap = 0.018
    top = 0.56
    top_h = (1.0 - gap) * top
    bottom_h = 1.0 - top_h - gap
    out = [[0.0, 0.0, 1.0, round(top_h, 4)]]
    xs = _bounds([1.0, 1.0, 1.0], gap)
    for x, w in xs:
        out.append([x, round(top_h + gap, 4), w, round(bottom_h, 4)])
    return out


LAYOUTS: dict[str, dict] = {
    "grid_2x2": {"desc": "四格等分：稳定对话/建立秩序", "rects": grid(2, 2)},
    "grid_2x3": {"desc": "六格：信息密集日常", "rects": grid(2, 3)},
    "grid_3x3": {"desc": "九格：快速蒙太奇，慎用", "rects": grid(3, 3)},
    "tier_1_2": {"desc": "上大下二：先建立再反应", "rects": tier(0.48)},
    "tier_2_1": {"desc": "上二下大：先对话后揭示", "rects": tier_reverse(0.48)},
    "strip_3": {"desc": "三横条：纵向时间流", "rects": strips(3)},
    "strip_4": {"desc": "四横条：心理压迫/连续特写", "rects": strips(4)},
    "action_5": {"desc": "战斗五格：宽→三连→宽", "rects": _action_5()},
    "focus_1_3": {"desc": "一大三小：情绪+反应", "rects": _focus_1_3()},
    "dialogue_3": {"desc": "上宽下双：对话为主", "rects": tier(0.42)},
    "psych_4": {"desc": "四竖格：疏离/焦虑", "rects": vertical_strips(4)},
    "inset": {"desc": "大场景+嵌入特写", "rects": [
        [0.0, 0.0, 1.0, 1.0],
        [0.62, 0.06, 0.32, 0.32],
    ]},
    "splash": {"desc": "整页大图", "rects": [[0.0, 0.0, 1.0, 1.0]]},
    "spread_half": {"desc": "跨页的一半", "rects": [[0.0, 0.0, 1.0, 1.0]]},
}


def layout_names() -> list[str]:
    return sorted(LAYOUTS)


def rects_for(layout: str, count: int | None = None) -> list[list[float]]:
    if layout not in LAYOUTS:
        raise KeyError(f"unknown layout {layout!r}; choose from {', '.join(layout_names())}")
    rects = [list(r) for r in LAYOUTS[layout]["rects"]]
    if count is not None and count > 0:
        if count > len(rects):
            raise ValueError(f"layout {layout!r} has {len(rects)} panels, requested {count}")
        rects = rects[:count]
    return rects


def describe_layouts() -> str:
    lines = ["layout\tpanels\tdescription"]
    for name in layout_names():
        item = LAYOUTS[name]
        lines.append(f"{name}\t{len(item['rects'])}\t{item['desc']}")
    return "\n".join(lines)


def shot_zh(shot: str, angle: str) -> str:
    shot_map = {
        "extreme_wide": "大远景",
        "wide": "远景",
        "full": "全景",
        "medium": "中景",
        "medium_close": "中近景",
        "close": "近景",
        "extreme_close": "大特写",
    }
    angle_map = {
        "eye": "平视",
        "low": "仰视",
        "high": "俯视",
        "birds": "鸟瞰",
        "over_shoulder": "过肩",
        "dutch": "荷兰角",
        "pov": "主观视角",
    }
    if shot not in SHOTS:
        raise ValueError(f"unknown shot {shot!r}")
    if angle not in ANGLES:
        raise ValueError(f"unknown angle {angle!r}")
    return f"{shot_map[shot]}，{angle_map[angle]}"
