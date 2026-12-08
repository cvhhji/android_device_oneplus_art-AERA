from pathlib import Path


def patch(android):
    path = Path(android) / "bootable/recovery/aeraui/features/browser/web_scene.cpp"
    text = path.read_text(encoding="utf-8")
    pairs = (
        ("(y - s->view_top) * web::kViewHeight / s->view_height", "(y - s->view_top) * web::kViewWidth / s->view_width", 2),
        ("(touch_y[0] - s->view_top) * web::kViewHeight / s->view_height", "(touch_y[0] - s->view_top) * web::kViewWidth / s->view_width", 1),
        ("(point.y - bounds.y1) * web::kViewHeight /\n        s->view_height", "(point.y - bounds.y1) * web::kViewWidth /\n        s->view_width", 1),
    )
    for before, after, count in pairs:
        if text.count(after) == count and before not in text:
            continue
        if text.count(before) != count or after in text:
            raise ValueError("The pinned browser input geometry changed")
        text = text.replace(before, after)
    path.write_text(text, encoding="utf-8", newline="\n")
