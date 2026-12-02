#!/usr/bin/env python3
"""停录脚本 01：段里已有帧但没满时按停 —— 半截段的文件状态。

所听态度（唯一）：收成空洞。
  * 前挡开录，送入 2 帧（环规每段 4 帧，未满）；
  * 页面上只按前挡的「停录」；
  * 停完：机位=停录；半截段文件状态=空洞、帧数仍=2、索引保持未提交；
  * 同一句收口话术必须原样出现在 采集回执 / 片段册行 / 索引行；
  * 圆盘前挡该槽颜色=空洞墨黑，卡面空洞数 +1。

先在现页面（未实现停录收口）上运行应当失败；实现到与「收成空洞」一致后通过。
"""
from harness import (
    Stack, script_main, find_segment, index_line_for_segment,
    latest_receipt, stop_camera_page, assert_sentence_on_three_surfaces,
    assert_slot_color,
)


def main() -> int:
    with script_main("01 有半截帧未满时停：文件状态收成空洞") as rep:
        with Stack("01-half-file-state") as st:
            page = st.page

            # --- 从页面开录前挡，送 2 帧 ---
            from harness import start_camera_page, push_frame_page
            start_camera_page(st, 1)
            push_frame_page(st, 1)
            push_frame_page(st, 1)

            seg = next(s for s in st.segments() if s["camera_id"] == 1 and s["state"] == "写入中")
            rep.check_eq(seg["frames"], 2, "前挡半截段停前帧数=2")
            slot = seg["slot_no"]

            # --- 页面按停 ---
            sentence = stop_camera_page(st, 1)
            receipt = latest_receipt(st, 1)

            # --- API 数字：文件 / 索引 / 机位 / 回执 ---
            rep.check_eq(receipt["attitude"], "收成空洞", "回执写明收口态度=收成空洞")
            rep.check_eq(receipt["kind"], "半截收口", "回执类型=半截收口")
            rep.check_eq(receipt["frames"], 2, "回执记住半截帧数=2")
            rep.check_eq(receipt["sentence"], sentence, "页面回执话术与回执记录同句")

            seg_after = find_segment(st, seg["id"])
            rep.check_eq(seg_after["state"], "空洞", "停后半截段文件状态=空洞")
            rep.check_eq(seg_after["frames"], 2, "停后帧数不丢不改=2")
            rep.check_eq(seg_after["index_state"], "未提交", "索引状态保持未提交（停不得提交索引）")
            rep.check_eq(seg_after["closure_note"], sentence, "片段册行收口话术=回执句子")

            idx = index_line_for_segment(st, seg["id"])
            rep.check_eq(idx["state"], "未提交", "索引行状态=未提交")
            rep.check_eq(idx["closure_note"], sentence, "索引行收口话术=回执句子")

            rep.check_eq(st.camera(1)["rec_state"], "停录", "机位停录")

            # --- 三处页面同一句话 + 圆盘颜色 + 卡面计数 ---
            assert_sentence_on_three_surfaces(
                rep, st, sentence,
                seg_id=seg["id"], idx_line_id=idx["id"], receipt_id=receipt["id"],
            )
            assert_slot_color(rep, st, 1, slot, "空洞")

            st.goto(page, "/cams")
            page.locator('[data-testid="camera-row-1"][data-rec-state="停录"]').wait_for(timeout=15000)
            rep.check(True, "机位页前挡行状态标签=停录")

            st.goto(page, "/card")
            rep.check_eq(st.page_text(page, "card-holes-1"), "1", "卡面前挡空洞数=1（收成空洞才多一个）")
            pill = st.page_text(page, f"stopped-slot-1-{slot}")
            rep.check("被停槽" in pill and "第2帧" in pill and "收成空洞" in pill,
                      f"卡面单列本次被停槽（{pill}）")


if __name__ == "__main__":
    main()
