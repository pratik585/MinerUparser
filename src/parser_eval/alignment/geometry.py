from __future__ import annotations

__all__ = [
    "sanitize_bbox",
    "bbox_area",
    "compute_iou",
    "compute_iop",
    "compute_iog",
]


def sanitize_bbox(bbox: tuple[float, float, float, float]) -> tuple[float, float, float, float]:
    """Clamps coordinates to [0.0, 1.0] and guarantees x0 <= x1, y0 <= y1."""
    x0, y0, x1, y1 = [min(1.0, max(0.0, float(v))) for v in bbox]
    return (min(x0, x1), min(y0, y1), max(x0, x1), max(y0, y1))


def bbox_area(bbox: tuple[float, float, float, float]) -> float:
    """Computes normalized area of a [x0, y0, x1, y1] box."""
    x0, y0, x1, y1 = sanitize_bbox(bbox)
    return max(0.0, x1 - x0) * max(0.0, y1 - y0)


def compute_iou(
    box_a: tuple[float, float, float, float],
    box_b: tuple[float, float, float, float],
) -> float:
    """Computes Intersection-over-Union (IoU) with zero-area protection."""
    ax0, ay0, ax1, ay1 = sanitize_bbox(box_a)
    bx0, by0, bx1, by1 = sanitize_bbox(box_b)

    inter_area = max(0.0, min(ax1, bx1) - max(ax0, bx0)) * max(0.0, min(ay1, by1) - max(ay0, by0))
    if inter_area <= 0.0:
        return 0.0

    area_a = (ax1 - ax0) * (ay1 - ay0)
    area_b = (bx1 - bx0) * (by1 - by0)
    union_area = area_a + area_b - inter_area
    return inter_area / union_area if union_area > 1e-9 else 0.0


def compute_iop(
    gt_box: tuple[float, float, float, float],
    pred_box: tuple[float, float, float, float],
) -> float:
    """Intersection-over-Prediction: fraction of pred_box area inside gt_box."""
    ax0, ay0, ax1, ay1 = sanitize_bbox(gt_box)
    bx0, by0, bx1, by1 = sanitize_bbox(pred_box)

    inter_area = max(0.0, min(ax1, bx1) - max(ax0, bx0)) * max(0.0, min(ay1, by1) - max(ay0, by0))
    pred_area = (bx1 - bx0) * (by1 - by0)
    return inter_area / pred_area if pred_area > 1e-9 else 0.0


def compute_iog(
    gt_box: tuple[float, float, float, float],
    pred_box: tuple[float, float, float, float],
) -> float:
    """Intersection-over-GT: fraction of gt_box area inside pred_box."""
    ax0, ay0, ax1, ay1 = sanitize_bbox(gt_box)
    bx0, by0, bx1, by1 = sanitize_bbox(pred_box)

    inter_area = max(0.0, min(ax1, bx1) - max(ax0, bx0)) * max(0.0, min(ay1, by1) - max(ay0, by0))
    gt_area = (ax1 - ax0) * (ay1 - ay0)
    return inter_area / gt_area if gt_area > 1e-9 else 0.0