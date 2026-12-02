#!/usr/bin/env python3
"""停录脚本 02：这台没有在写段时按停 —— 已封口的旧段不许动。

两个子场面：
  A. 全新现场（种子里前挡只有两条已封口 4 帧/已提交旧段，机位停录），
     直接在页面按前挡停录：回执类型=无在写段，不新增片段/索引行，
     种子旧段的帧数、状态、时间戳原样；
  B. 后挡开录后连送 4 帧把段送满（环规门槛），自动封口并提交索引；
     此时再按后挡停（没有在写段）：那条满段仍为 已封口/4 帧/已提交。

先在现页面上运行应当失败（旧实现停录不出回执、也没有收口话术）。
"""
from harness import (
    Stack, script_main, push_frame_page, start_camera_page, latest_receipt,
)


def main() -> None:
    with script_main("02 没有在写段时停：旧封口不动") as rep:
        with Stack("02-idle-stop") as st:
            page = st.page

            before_segs = {s["id"]: dict(s) for s in st.segments()}
            before_idx = {i["id"]: dict(i) for i in st.index_lines()}
            rep.check_eq(before_segs[1]["state"], "已封口", "种子前挡旧段1=已封口")
            rep.check_eq(before_segs[1]["frames"], 4, "种子旧段1=4帧")
            rep.check_eq(before_segs[1]["index_state"], "已提交", "种子旧段1索引=已提交")
            rep.check_eq(before_segs[2]["frames"], 4, "种子旧段2=4帧")

            # --- A. 没有在写段，页面直接按停前挡 ---
            st.goto(page, "/cams")
            st.page_click_testid(page, "stop-btn-1")
            page.locator('[data-testid="stop-receipt-sentence"]').wait_for(timeout=15000)
            receipt = latest_receipt(st, 1)
            rep.check_eq(receipt["kind"], "无在写段", "无写段时停：回执类型=无在写段")
            rep.check("收成空洞" in receipt["sentence"], "回执仍声明所听收口态度=收成空洞")
            rep.check_eq(receipt["segment_id"], None, "无写段回执不绑定片段")

            after_segs = {s["id"]: s for s in st.segments()}
            after_idx = {i["id"]: i for i in st.index_lines()}
            for sid in (1, 2):
                b, a = before_segs[sid], after_segs.get(sid)
                rep.check(a is not None, f"旧段 {sid} 仍在片段册")
                if a:
                    rep.check_eq(a["frames"], b["frames"], f"旧段 {sid} 帧数不变")
                    rep.check_eq(a["state"], b["state"], f"旧段 {sid} 文件状态不变")
                    rep.check_eq(a["index_state"], b["index_state"], f"旧段 {sid} 索引状态不变")
                    rep.check_eq(a["sealed_at"], b["sealed_at"], f"旧段 {sid} 封口时间不变")
            for iid, b in before_idx.items():
                a = after_idx.get(iid)
                rep.check(a is not None and a["state"] == b["state"],
                          f"旧索引行 {iid} 状态不变（{b['state']}）")
            rep.check_eq(len(st.segments()), len(before_segs), "停空机不新增片段行")
            rep.check_eq(len(st.index_lines()), len(before_idx), "停空机不新增索引行")
            rep.check_eq(st.camera(1)["rec_state"], "停录", "前挡机位=停录")

            # --- B. 后挡送满 4 帧（不按停）→ 门槛自动封口并提交 ---
            start_camera_page(st, 2)
            for _ in range(4):
                push_frame_page(st, 2)
            rear = next(s for s in st.segments() if s["camera_id"] == 2 and s["seq"] == 1)
            rep.check_eq(rear["frames"], 4, "后挡送满=4帧")
            rep.check_eq(rear["state"], "已封口", "按门槛送满自动封口")
            rep.check_eq(rear["index_state"], "已提交", "送满自动提交索引")
            rear_idx = next(i for i in st.index_lines() if i["segment_id"] == rear["id"])
            rep.check_eq(rear_idx["state"], "已提交", "后挡满段索引行=已提交")

            # --- 此时后挡已无在写段，按停 ---
            st.goto(page, "/cams")
            st.page_click_testid(page, "stop-btn-2")
            page.locator('[data-testid="stop-receipt-sentence"]').wait_for(timeout=15000)
            r2 = latest_receipt(st, 2)
            rep.check_eq(r2["kind"], "无在写段", "满段封口后再停：回执=无在写段")
            rear_after = next(s for s in st.segments() if s["id"] == rear["id"])
            rep.check_eq(rear_after["state"], "已封口", "后挡满段停后仍=已封口")
            rep.check_eq(rear_after["frames"], 4, "后挡满段帧数仍=4")
            rep.check_eq(rear_after["index_state"], "已提交", "后挡满段索引仍=已提交（停不推翻提交）")
            rep.check_eq(st.camera(2)["rec_state"], "停录", "后挡机位=停录")

            st.goto(page, "/card")
            rep.check_eq(st.page_text(page, "card-sealed-2"), "1", "卡面后挡已封口计数=1")
            rep.check_eq(st.page_text(page, "card-holes-2"), "0", "无半截停：后挡空洞数=0")


if __name__ == "__main__":
    main()
