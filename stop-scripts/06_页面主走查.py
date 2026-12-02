#!/usr/bin/env python3
"""停录脚本 06：从页面走完的主走查（对应工单「从页面走完」整段）。

流程（全部经真实页面点击/选择）：
  1. 前挡开录送入未满 2 帧；后挡开录送入 3 帧；
  2. 只停前挡；立刻在采集页给两台各送一帧：
     前挡 409/错误条被拒；后挡收下（3→4，触门槛自动封口并提交索引）；
  3. 再只把前挡开录，新来的帧进【新段】，旧半截（空洞）帧数不变，种子封口段不变；
  4. 然后只停后挡（此时它没有在写段）；
  5. 同一次刷新口径下：圆盘前挡被停槽颜色、片段册行、索引行、机位状态全部一致，
     回执话术三处同句；卡面空洞数只在收成空洞时 +1；
  6. 把后端进程停掉再拉起（同一 DB）：停录状态与这段收口、回执话术都还在。
"""
import time

from harness import (
    Stack, script_main, push_frame_page, start_camera_page,
    stop_camera_page, find_segment, index_line_for_segment,
    latest_receipt, assert_sentence_on_three_surfaces, assert_slot_color,
)


def main() -> None:
    with script_main("06 页面主走查：双机/停前挡/拒绝对照/开录新段/停后挡/重启持久") as rep:
        with Stack("06-page-walkthrough") as st:
            page = st.page

            # 1. 双机开录 + 不同帧数
            start_camera_page(st, 1)
            start_camera_page(st, 2)
            for _ in range(2):
                push_frame_page(st, 1)
            for _ in range(3):
                push_frame_page(st, 2)
            f1 = next(s for s in st.segments() if s["camera_id"] == 1 and s["state"] == "写入中")
            r1 = next(s for s in st.segments() if s["camera_id"] == 2 and s["state"] == "写入中")
            rep.check_eq(f1["frames"], 2, "前挡半截=2帧")
            rep.check_eq(r1["frames"], 3, "后挡半截=3帧")

            seed_front = {s["id"]: (s["frames"], s["state"], s["index_state"])
                          for s in st.segments() if s["camera_id"] == 1 and s["id"] in (1, 2)}

            # 2. 只停前挡
            sentence_f1 = stop_camera_page(st, 1)
            rec_f1 = latest_receipt(st, 1)
            rep.check_eq(rec_f1["attitude"], "收成空洞", "前挡停录回执=收成空洞")
            f1_after = find_segment(st, f1["id"])
            rep.check_eq((f1_after["state"], f1_after["frames"]), ("空洞", 2),
                         "前挡半截收成空洞且2帧")

            # 立刻给两台各送一帧（页面）
            st.goto(page, "/ingest")
            page.locator('[data-testid="ingest-cam-select"]').select_option("1")
            st.page_click_testid(page, "push-btn")
            err = page.locator('[data-testid="ingest-error"]')
            err.wait_for(state="visible", timeout=15000)
            rep.check("未在录制" in err.inner_text() or "停录" in err.inner_text(),
                      "立刻再给前挡送帧→页面拒绝")

            page.locator('[data-testid="ingest-cam-select"]').select_option("2")
            with page.expect_response(lambda r: r.request.method == "POST" and "/api/" in r.url,
                                      timeout=30000) as ri:
                st.page_click_testid(page, "push-btn")
            rear_push = ri.value.json()
            rep.check_eq(rear_push["frames"], 4, "后挡那帧被收下→4帧")
            rep.check_eq(rear_push["state"], "已封口", "后挡送满门槛自动封口")
            rep.check_eq(rear_push["index_state"], "已提交", "后挡满段自动提交索引")

            r1_after = find_segment(st, r1["id"])
            rep.check_eq((r1_after["frames"], r1_after["state"], r1_after["index_state"]),
                         (4, "已封口", "已提交"), "后挡段 3→4 封口提交")
            r1_idx = index_line_for_segment(st, r1["id"])
            rep.check_eq(r1_idx["state"], "已提交", "后挡索引行已提交")

            # 3. 再只开前挡；新帧进新段
            start_camera_page(st, 1)
            f2 = push_frame_page(st, 1)
            rep.check(f2["id"] != f1["id"], f"前挡重开后新帧进新段（新段 id={f2['id']} != 旧段 {f1['id']}）")
            f2_row = find_segment(st, f2["id"])
            rep.check_eq((f2_row["camera_id"], f2_row["frames"], f2_row["state"]),
                         (1, 1, "写入中"), "新段属于前挡、1帧、写入中")
            rep.check(f2_row["slot_no"] != f1["slot_no"],
                      f"新段占新槽 {f2_row['slot_no']} != 旧空洞槽 {f1['slot_no']}")

            f1_unchanged = find_segment(st, f1["id"])
            rep.check_eq((f1_unchanged["state"], f1_unchanged["frames"], f1_unchanged["closure_note"]),
                         ("空洞", 2, sentence_f1), "停之前的半截帧没被改写：旧空洞段仍是2帧同话术")
            for sid, triple in seed_front.items():
                a = find_segment(st, sid)
                rep.check_eq((a["frames"], a["state"], a["index_state"]), triple,
                             f"种子封口旧段 {sid} 帧数/状态不变")

            # 4. 只停后挡（无在写段）
            sentence_r = stop_camera_page(st, 2)
            rec_r = latest_receipt(st, 2)
            rep.check_eq(rec_r["kind"], "无在写段", "后挡封口后停：无在写段回执")
            rep.check_eq(st.camera(2)["rec_state"], "停录", "后挡机位停录")
            r1_final = find_segment(st, r1["id"])
            rep.check_eq((r1_final["state"], r1_final["frames"], r1_final["index_state"]),
                         ("已封口", 4, "已提交"), "后挡已封口段不被这次停带走")

            # 5. 同一次刷新口径的一致性（逐页重新加载，读同一批已提交数据）
            f1_idx = index_line_for_segment(st, f1["id"])
            assert_sentence_on_three_surfaces(
                rep, st, sentence_f1,
                seg_id=f1["id"], idx_line_id=f1_idx["id"], receipt_id=rec_f1["id"],
            )
            assert_slot_color(rep, st, 1, f1["slot_no"], "空洞")

            st.goto(page, "/cams")
            page.locator('[data-testid="camera-row-1"][data-rec-state="录制中"]').wait_for(timeout=15000)
            page.locator('[data-testid="camera-row-2"][data-rec-state="停录"]').wait_for(timeout=15000)
            rep.check(True, "机位页同刷新：前挡=录制中（新段在录）、后挡=停录")

            st.goto(page, "/card")
            rep.check_eq(st.page_text(page, "card-holes-1"), "1", "卡面前挡空洞=1（本次停贡献的那个）")
            rep.check_eq(st.page_text(page, "card-holes-2"), "0", "卡面后挡空洞=0（满段封口不是空洞）")
            rep.check_eq(st.page_text(page, "card-sealed-2"), "1", "卡面后挡已封口=1")
            rep.check(st.page_has(page, f"stopped-slot-1-{f1['slot_no']}"), "前挡被停槽在卡面单列")
            rep.check(st.page_has(page, f"rec-slot-1-{f2_row['slot_no']}"), "前挡新段在卡面列为仍在录槽")
            rep.check(page.locator(f'[data-testid="rec-slot-2-{r1["slot_no"]}"]').count() == 0,
                      "后挡没有仍在录槽（已封口）")

            # 6. 进程停掉再拉起：收口与停录还在
            st.restart_backend()
            time.sleep(0.5)
            rep.check_eq(st.camera(1)["rec_state"], "录制中", "重启后前挡机位状态还在（录制中）")
            rep.check_eq(st.camera(2)["rec_state"], "停录", "重启后后挡停录还在")
            f1_re = find_segment(st, f1["id"])
            rep.check_eq((f1_re["state"], f1_re["frames"], f1_re["closure_note"]),
                         ("空洞", 2, sentence_f1), "重启后前挡半截收口（空洞/2帧/同句）还在")
            f1_idx_re = index_line_for_segment(st, f1["id"])
            rep.check_eq((f1_idx_re["state"], f1_idx_re["closure_note"]),
                         ("未提交", sentence_f1), "重启后索引行未提交且话术还在")
            recs = st.receipts()
            rec_f1_after = next(r for r in recs if r["id"] == rec_f1["id"])
            rep.check_eq(rec_f1_after["sentence"], sentence_f1, "重启后采集回执句子还在")

            st.goto(page, "/receipts")
            rep.check_eq(st.page_text(page, f"receipt-sentence-{rec_f1['id']}"), sentence_f1,
                         "重启后回执页仍读出同一句")
            st.goto(page, "/segments")
            rep.check_eq(st.page_text(page, f"seg-note-{f1['id']}"), sentence_f1,
                         "重启后片段册话术仍与回执相同")


if __name__ == "__main__":
    main()
