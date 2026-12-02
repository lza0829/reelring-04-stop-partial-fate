#!/usr/bin/env python3
"""停录脚本 03：停前挡不得带走后挡。

前挡开录送 2 帧（半截），后挡开录送 3 帧（半截）；只按前挡的停录。
断言后挡那段：帧数仍=3、文件仍=写入中、索引仍=未提交、机位仍=录制中；
卡面把「本次被停的前挡槽」和「后挡仍在录的槽」单列；后挡空洞数=0。
"""
from harness import (
    Stack, script_main, push_frame_page, start_camera_page,
    latest_receipt, assert_slot_color,
)


def main() -> None:
    with script_main("03 只停前挡：后挡 3 帧不被带走") as rep:
        with Stack("03-rear-isolation") as st:
            page = st.page

            start_camera_page(st, 1)
            start_camera_page(st, 2)
            for _ in range(2):
                push_frame_page(st, 1)
            for _ in range(3):
                push_frame_page(st, 2)

            front = next(s for s in st.segments() if s["camera_id"] == 1 and s["state"] == "写入中")
            rear = next(s for s in st.segments() if s["camera_id"] == 2 and s["state"] == "写入中")
            rep.check_eq(front["frames"], 2, "前挡停前=2帧")
            rep.check_eq(rear["frames"], 3, "后挡停前=3帧")

            # 只停前挡（页面）
            from harness import stop_camera_page
            sentence = stop_camera_page(st, 1)
            receipt = latest_receipt(st, 1)
            rep.check_eq(receipt["segment_id"], front["id"], "回执只绑前挡段")

            # 前挡按态度收口
            fa = next(s for s in st.segments() if s["id"] == front["id"])
            rep.check_eq(fa["state"], "空洞", "前挡半截收成空洞")
            rep.check_eq(fa["frames"], 2, "前挡帧数=2")
            rep.check_eq(fa["closure_note"], sentence, "前挡话术同句")
            rep.check_eq(st.camera(1)["rec_state"], "停录", "前挡机位停录")

            # 后挡原样
            ra = next(s for s in st.segments() if s["id"] == rear["id"])
            rep.check_eq(ra["state"], "写入中", "后挡段仍=写入中（没被收口）")
            rep.check_eq(ra["frames"], 3, "后挡帧数仍=3")
            rep.check_eq(ra["index_state"], "未提交", "后挡索引仍未提交")
            rep.check(not ra.get("closure_note"), "后挡段没有收口话术")
            rep.check_eq(st.camera(2)["rec_state"], "录制中", "后挡机位仍=录制中")
            rear_idx = next(i for i in st.index_lines() if i["segment_id"] == rear["id"])
            rep.check_eq(rear_idx["state"], "未提交", "后挡索引行仍=未提交")

            # 卡面单列
            c1, c2 = st.card(1), st.card(2)
            rep.check_eq(c1["holes"], 1, "前挡卡空洞数=1")
            rep.check_eq(c2["holes"], 0, "后挡卡空洞数=0")
            rep.check(len(c1["stopped"]), 1, "前挡卡面列出 1 个本次被停槽")
            rep.check(len(c2["recording_slots"]), 1, "后挡卡面列出 1 个仍在录槽")
            rep.check_eq(c2["recording_slots"][0]["frames"], 3, "后挡仍在录槽帧数=3")

            st.goto(page, "/card")
            pill_f = st.page_text(page, f"stopped-slot-1-{front['slot_no']}")
            rep.check("被停槽" in pill_f and "第2帧" in pill_f, f"卡面前挡被停槽单列（{pill_f}）")
            pill_r = st.page_text(page, f"rec-slot-2-{rear['slot_no']}")
            rep.check("仍在录" in pill_r and "第3帧" in pill_r, f"卡面后挡在录槽单列（{pill_r}）")
            rep.check_eq(st.page_text(page, "card-rec-state-2"), "录制中", "卡面后挡状态=录制中")

            # 圆盘切到后挡：颜色仍是写入中品红
            assert_slot_color(rep, st, 2, rear["slot_no"], "写入中")
            st.goto(page, "/")
            page.locator('[data-testid="ring-cam-select"]').select_option("2")
            rep.check_eq(st.page_text(page, "ring-cam-state"), "录制中", "圆盘后挡 hub=录制中")

            # 回执册里没有后挡的停录回执
            rep.check(all(r["camera_id"] != 2 for r in st.receipts()), "没有后挡停录回执")


if __name__ == "__main__":
    main()
