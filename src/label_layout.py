"""Collision-free name labels for scatter charts (presentation only).

Works in approximate screen pixels: each label is tried at several offsets around its dot and
takes the first spot that overlaps no placed label, no highlighted dot and stays inside the plot.
Returns label boxes in data units so Altair can draw a translucent pill, the text and a leader line.
"""

import pandas as pd

CHAR_PX, LABEL_H, PAD = 7.4, 22, 8
OFFSETS = [(16, -26), (16, 26), (-16, -26), (-16, 26), (16, -52), (16, 52), (-16, -52), (-16, 52),
           (0, -40), (0, 40), (24, 0), (-24, 0)]


def _overlaps(a, b):
    return not (a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1])


def place_labels(points, x, y, text, xdom, ydom, width=1100, height=500, avoid=None):
    """points: rows to label. avoid: rows whose dots labels must not cover (defaults to points).

    Returns points with px box columns converted back to data units: x0, x1 (pill left/right), yc (pill
    center), y0, y1 (pill bottom/top), tx (text anchor, left aligned), and ax, ay (leader end at the pill).
    Labels that fit nowhere are dropped (they stay available on hover)."""
    sx = lambda v: (v - xdom[0]) / (xdom[1] - xdom[0]) * width  # noqa: E731
    sy = lambda v: (ydom[1] - v) / (ydom[1] - ydom[0]) * height  # noqa: E731
    ux = lambda px: xdom[0] + px / width * (xdom[1] - xdom[0])  # noqa: E731
    uy = lambda py: ydom[1] - py / height * (ydom[1] - ydom[0])  # noqa: E731
    avoid = points if avoid is None else avoid
    dots = [(sx(r[x]) - 9, sy(r[y]) - 9, sx(r[x]) + 9, sy(r[y]) + 9) for _, r in avoid.iterrows()]
    placed, rows = [], []
    for _, r in points.iterrows():
        px, py = sx(r[x]), sy(r[y])
        w = len(str(r[text])) * CHAR_PX + 2 * PAD
        for dx, dy in OFFSETS:
            left = px + dx if dx > 0 else px + dx - w if dx < 0 else px - w / 2
            top = py + dy - LABEL_H / 2
            box = (left, top, left + w, top + LABEL_H)
            if box[0] < 0 or box[2] > width or box[1] < 0 or box[3] > height:
                continue
            if any(_overlaps(box, o) for o in placed + dots):
                continue
            placed.append(box)
            # leader line ends on the pill edge nearest the dot
            ax = min(max(px, box[0]), box[2])
            ay = box[3] if py > box[3] else box[1] if py < box[1] else top + LABEL_H / 2
            rows.append({**r.to_dict(), "x0": ux(box[0]), "x1": ux(box[2]), "y0": uy(box[3]), "y1": uy(box[1]),
                         "yc": uy(top + LABEL_H / 2), "tx": ux(box[0] + PAD), "ax": ux(ax), "ay": uy(ay)})
            break
    return pd.DataFrame(rows)
