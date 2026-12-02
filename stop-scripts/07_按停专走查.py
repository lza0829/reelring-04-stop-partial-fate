#!/usr/bin/env python3
"""停录脚本 07：只属于按停的专走查（工单最后一段）。

场面：前挡半截停在第 2 帧，后挡半截停在第 3 帧，只按前挡的停。
  A. 卡面单列「这次被停的槽（前挡 槽2 第2帧）」和「后挡仍在录的槽（槽0 第3帧）」；
  B. 采集回执写明收口听的是「收成空洞」，这句话与片段册行、索引行逐字相同；
  C. 在「机位已经变成停录、片段册还没改完」的接缝把这次停掐断
     （after_camera_crash：后端在阶段一提交后直接退出进程）；
     重新拉起进程 → 启动恢复把这次未完成的停回滚：机位回到录制中、第2帧还在；
  D. 故障随旧进程消失；干净地只按前挡停 → 收口成立，三页同句；
  E. 再把进程停掉拉起 → 这条收口（回执话术/空洞/未提交/停录）还在；
  F. 后挡第 3 帧在整段走查里始终是 写入中/3帧/未提交，绝不变空洞、绝不被提交索引。

先在现页面上运行应当失败（无故障台、无回执、无两阶段收口与启动恢复）。
"""
import time

from harness import (
    Stack, script_main, push_frame_page, start_camera_page,
    find_segment, index_line_for_segment, latest_receipt,
    assert_sentence_on_three_surfaces, assert_slot_color,
)


def main() -> None:
    with script_main("07 按停专走查：前2后3/接缝掐断拉起回滚/收口持久/后挡不被污染") as rep:
        with Stack("07-stop-dedicated") as st:
            page = st.page

            # ----  setup：前挡 2 帧、后挡 3 帧，都在录 ----
            start_camera_page(st, 1)
            start_camera_page(st, 2)
            for _ in range(2):
                push_frame_page(st, 1)
            for _ in range(3):
                push_frame_page(st, 2)
            front = next(s for s in st.segments() if s["camera_id"] == 1 and s["state"] == "写入中")
            rear = next(s for s in st.segments() if s["camera_id"] == 2 and s["state"] == "写入中")
            fslot, rslot = front["slot_no"], rear["slot_no"]
            rep.check_eq((front["frames"], fslot), (2, 2), "前挡停在第2帧、占槽2（种子占0/1）")
            rep.check_eq((rear["frames"], rslot), (3, 0), "后挡停在第3帧、占槽0")

            # ---- A. 停前卡面先读出两个在录槽 ----
            st.goto(page, "/card")
            rep.check("第2帧" in st.page_text(page, f"rec-slot-1-{fslot}"), "卡面前挡在录槽=第2帧")
            rep.check("第3帧" in st.page_text(page, f"rec-slot-2-{rslot}"), "卡面后挡在录槽=第3帧")
            rep.check_eq(st.page_text(page, "card-holes-1"), "0", "停前前挡空洞=0")
            rep.check_eq(st.page_text(page, "card-holes-2"), "0", "停前后挡空洞=0")

            # ---- C. 武装进程级接缝故障，只按前挡停 ----
            st.set_fault("after_camera_crash")
            st.goto(page, "/cams")
            st.page_click_testid(page, "stop-btn-1")
            exit_code = st.wait_backend_exit(timeout=25)
            rep.check(exit_code == 1 or exit_code < 0,
                      f"后端在接缝被掐断退出（returncode={exit_code}）")
            time.sleep(1.0)

            # ---- 拉起进程（同一 DB）；启动恢复应回滚未完成的停 ----
            st.start_backend()
            rep.check_eq(st.fault(), "off", "新进程故障断点为 off")

            rep.check_eq(st.camera(1)["rec_state"], "录制中", "掐断拉起后前挡机位回到录制中")
            f_rollback = find_segment(st, front["id"])
            rep.check_eq((f_rollback["frames"], f_rollback["state"]), (2, "写入中"),
                         "回滚后第2帧还在、段仍写入中")
            rep.check(not f_rollback.get("closure_note"), "回滚后前挡段无收口话术")
            op = st.ops()[0]
            rep.check_eq((op["camera_id"], op["phase"]), (1, "已回滚"),
                         f"台账记录中断停已回滚（phase={op['phase']}）")

            # 后挡在掐断/恢复全过程中不受影响
            rep.check_eq(st.camera(2)["rec_state"], "录制中", "后挡全程仍录制中")
            r_rollback = find_segment(st, rear["id"])
            rep.check_eq((r_rollback["frames"], r_rollback["state"], r_rollback["index_state"]),
                         (3, "写入中", "未提交"), "后挡第3帧未被掐断事件带走")

            # 页面再读：前挡回到录制中、圆盘槽仍是写入中、帧=2
            st.goto(page, "/cams")
            page.locator('[data-testid="camera-row-1"][data-rec-state="录制中"]').wait_for(timeout=15000)
            rep.check(True, "页面机位行前挡=录制中")
            assert_slot_color(rep, st, 1, fslot, "写入中")
            rep.check_eq(st.page_text(page, f"ring-frames-{fslot}"), "2", "圆盘表前挡槽帧数=2")

            # ---- D. 干净地只按前挡停 ----
            st.goto(page, "/cams")
            st.page_click_testid(page, "stop-btn-1")
            page.locator('[data-testid="stop-receipt-sentence"]').wait_for(timeout=15000)
            sentence = st.page_text(page, "stop-receipt-sentence")
            attitude = st.page_text(page, "stop-receipt-attitude")
            rep.check_eq(attitude, "收成空洞", "采集回执写明收口听的是「收成空洞」")
            rep.check("继续写入" not in sentence or "听的是「收成空洞」" in sentence,
                      "回执句子不含另一种态度的歧义")
            receipt = latest_receipt(st, 1)
            rep.check_eq(receipt["sentence"], sentence, "回执记录与页面句子一致")
            rep.check_eq(receipt["kind"], "半截收口", "本次为半截收口")

            f_closed = find_segment(st, front["id"])
            f_idx = index_line_for_segment(st, front["id"])
            rep.check_eq((f_closed["state"], f_closed["frames"], f_closed["index_state"],
                          f_closed["closure_note"]),
                         ("空洞", 2, "未提交", sentence), "片段册：空洞/2帧/未提交/同句")
            rep.check_eq((f_idx["state"], f_idx["closure_note"]), ("未提交", sentence),
                          "索引行：未提交/同句")

            # B. 三处页面逐字同句
            assert_sentence_on_three_surfaces(
                rep, st, sentence,
                seg_id=front["id"], idx_line_id=f_idx["id"], receipt_id=receipt["id"],
            )
            assert_slot_color(rep, st, 1, fslot, "空洞")
            st.goto(page, "/")
            page.locator('[data-testid="ring-cam-select"]').select_option("1")
            rep.check_eq(st.page_text(page, "ring-cam-state"), "停录", "圆盘 hub 前挡=停录")

            # A. 卡面单列被停槽 + 后挡仍在录槽
            st.goto(page, "/card")
            fp = st.page_text(page, f"stopped-slot-1-{fslot}")
            rep.check(all(k in fp for k in ("被停槽", f"槽{fslot}", "第2帧", "收成空洞")),
                      f"卡面单列这次被停的前挡槽（{fp}）")
            rp = st.page_text(page, f"rec-slot-2-{rslot}")
            rep.check(all(k in rp for k in ("仍在录", f"槽{rslot}", "第3帧")),
                      f"卡面单列后挡仍在录的槽（{rp}）")
            rep.check_eq(st.page_text(page, "card-holes-1"), "1", "卡面前挡空洞=1")
            rep.check_eq(st.page_text(page, "card-holes-2"), "0", "卡面后挡空洞=0")
            rep.check_eq(st.page_text(page, "card-rec-state-2"), "录制中", "卡面后挡=录制中")

            # F. 此刻后挡 3 帧依旧干净
            r_now = find_segment(st, rear["id"])
            r_idx = index_line_for_segment(st, rear["id"])
            rep.check_eq((r_now["frames"], r_now["state"], r_now["index_state"]),
                         (3, "写入中", "未提交"), "后挡第3帧仍写入中/未提交")
            rep.check_eq(r_idx["state"], "未提交", "后挡索引绝未提交")
            c2 = st.card(2)
            rep.check_eq(c2["holes"], 0, "后挡卡空洞计数=0")
            rep.check(len(c2["recording_slots"]) == 1 and c2["recording_slots"][0]["frames"] == 3,
                      "后挡仍在录槽列表只有第3帧那条")

            # ---- E. 进程停掉再拉起，这条收口还在 ----
            st.kill_backend_hard()
            st.start_backend()
            rep.check_eq(st.camera(1)["rec_state"], "停录", "重启后前挡停录还在")
            rep.check_eq(st.camera(2)["rec_state"], "录制中", "重启后后挡录制中还在")
            f_re = find_segment(st, front["id"])
            f_idx_re = index_line_for_segment(st, front["id"])
            rec_re = next(r for r in st.receipts() if r["id"] == receipt["id"])
            rep.check_eq((f_re["state"], f_re["frames"], f_re["closure_note"]),
                         ("空洞", 2, sentence), "重启后前挡收口（空洞/2/同句）还在")
            rep.check_eq((f_idx_re["state"], f_idx_re["closure_note"]),
                         ("未提交", sentence), "重启后索引行收口还在且未提交")
            rep.check_eq(rec_re["sentence"], sentence, "重启后采集回执这句还在")

            st.goto(page, "/receipts")
            rep.check_eq(st.page_text(page, f"receipt-sentence-{receipt['id']}"), sentence,
                         "重启后回执页句子一致")
            st.goto(page, "/segments")
            rep.check_eq(st.page_text(page, f"seg-note-{front['id']}"), sentence,
                         "重启后片段册句子一致")
            st.goto(page, "/index")
            rep.check_eq(st.page_text(page, f"idx-note-{f_idx['id']}"), sentence,
                         "重启后索引行句子一致")

            # F 终检：后挡第3帧在整段走查结束时仍未变空洞、未提交
            r_end = find_segment(st, rear["id"])
            r_idx_end = index_line_for_segment(st, rear["id"])
            rep.check_eq((r_end["frames"], r_end["state"], r_end["index_state"]),
                         (3, "写入中", "未提交"), "终检：后挡第3帧没变空洞、没被提交索引")


if __name__ == "__main__":
    main()
