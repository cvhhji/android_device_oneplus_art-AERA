from pathlib import Path


def patch(android):
    path = Path(android) / "external/lvgl/src/draw/sw/blend/lv_draw_sw_blend.c"
    before = """    lv_layer_t * layer = t->target_layer;
    uint32_t layer_stride_byte = layer->draw_buf->header.stride;
"""
    after = """    lv_layer_t * layer = t->target_layer;
    if(!lv_area_intersect(&blend_area, &blend_area, &layer->buf_area)) {
        LV_PROFILER_DRAW_END;
        return;
    }
    uint32_t layer_stride_byte = layer->draw_buf->header.stride;
"""
    text = path.read_text(encoding="utf-8")
    if after in text:
        return
    if text.count(before) != 1:
        raise ValueError("The pinned LVGL software blend target changed")
    path.write_text(text.replace(before, after, 1), encoding="utf-8", newline="\n")
