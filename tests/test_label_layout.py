"""Scatter name labels never overlap each other or the highlighted dots, and stay inside the plot."""

import pandas as pd

from src.label_layout import CHAR_PX, LABEL_H, place_labels


def _px_boxes(lab, xdom, ydom, width=1100, height=500):
    sx = lambda v: (v - xdom[0]) / (xdom[1] - xdom[0]) * width  # noqa: E731
    sy = lambda v: (ydom[1] - v) / (ydom[1] - ydom[0]) * height  # noqa: E731
    return [(sx(r.x0), sy(r.y1), sx(r.x1), sy(r.y0)) for r in lab.itertuples()]


def test_crowded_labels_do_not_collide():
    # the reported case: three names within a few pixels of each other
    pts = pd.DataFrame({"trust": [.135, .156, .162, .10], "impact": [-.9, -1.0, -1.1, -1.05],
                        "player": ["Jordan Walsh", "Baylor Scheierman", "Anfernee Simons", "Xavier Tillman"]})
    xdom, ydom = (0, .3), (-5, 2.5)
    lab = place_labels(pts, "trust", "impact", "player", xdom, ydom)
    assert len(lab) == 4
    boxes = _px_boxes(lab, xdom, ydom)
    for i in range(len(boxes)):
        a = boxes[i]
        assert 0 <= a[0] and a[2] <= 1100 and 0 <= a[1] and a[3] <= 500
        for b in boxes[i + 1:]:
            assert a[2] <= b[0] + 1e-6 or b[2] <= a[0] + 1e-6 or a[3] <= b[1] + 1e-6 or b[3] <= a[1] + 1e-6
    # no pill covers any dot
    sx = lambda v: v / .3 * 1100  # noqa: E731
    sy = lambda v: (2.5 - v) / 7.5 * 500  # noqa: E731
    for r in pts.itertuples():
        for b in boxes:
            assert not (b[0] < sx(r.trust) < b[2] and b[1] < sy(r.impact) < b[3])
    assert abs((boxes[0][3] - boxes[0][1]) - LABEL_H) < 1e-6
    assert boxes[1][2] - boxes[1][0] > len("Baylor Scheierman") * CHAR_PX


def test_label_with_no_room_is_dropped():
    pts = pd.DataFrame({"trust": [.5], "impact": [0.0], "player": ["A very long name that cannot fit anywhere"]})
    assert place_labels(pts, "trust", "impact", "player", (0, 1), (-1, 1), width=120, height=40).empty
