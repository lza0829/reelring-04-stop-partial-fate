#!/usr/bin/env python3
"""停录脚本 04：停完立刻再给已停的前挡送帧必须被拒绝，旧封口帧数不变。

  * 前挡开录送 2 帧 → 页面停前挡（收成空洞）；
  * API 直接 POST 送帧 → 409，且提示机位未在录制/停录；
  * 采集页选前挡点「送入一帧」→ 页面错误条可见，不产生新帧；
  * 半截段仍是 空洞/2 帧；种子两条已封口旧段仍是 4 帧/已提交；
  * 前挡片段总数不增加；
  * 对照：后挡开录后送帧仍 200（拒绝是按机位的，不是全局停摆）。
"""
from harness import (
    Stack, script_main, push_frame_page, start_camera_page,
    stop_camera_page, find_segment,
)


def main() -> None:
    with script_main("04 停后再送帧被拒绝、旧封口不变") as rep:
        with Stack("04-push-rejected") as st:
            page = st.page

            start_camera_page(st, 1)
            push_frame_page(st, 1)
            push_frame_page(st, 1)
            seg = next(s for s in st.segments() if s["camera_id"] == 1 and s["state"] == "写入中")
            sentence = stop_camera_page(st, 1)
            rep.check(bool(sentence), "停录回执话术已出现")

            seed_before = {s["id"]: (s["frames"], s["state"], s["index_state"])
                           for s in st.segments() if s["camera_id"] == 1}
            count_before = len([s for s in st.segments() if s["camera_id"] == 1])

            # --- API 直送：必须 409 ---
            r = st.post("/api/采集/送帧", {"camera_id": 1}, expect_error=True)
            rep.check_eq(r.status_code, 409, "停录后送帧 HTTP 409")
            detail = r.json().get("detail", "")
            rep.check("未在录制" in detail or "停录" in detail, f"409 说明指向机位状态（{detail}）")

            # --- 页面送帧：错误条 ---
            st.goto(page, "/ingest")
            page.locator('[data-testid="ingest-cam-select"]').select_option("1")
            st.page_click_testid(page, "push-btn")
            err = page.locator('[data-testid="ingest-error"]')
            err.wait_for(state="visible", timeout=15000)
            err_text = err.inner_text().strip()
            rep.check("未在录制" in err_text or "停录" in err_text,
                      f"采集页显示拒绝原因（{err_text}）")
            rep.check(page.locator('[data-testid="ingest-last"]').count() == 0,
                      "被拒后没有成功回执面板")

            # --- 数字不变 ---
            seg_after = find_segment(st, seg["id"])
            rep.check_eq(seg_after["frames"], 2, "半截段帧数仍是 2（没被追加）")
            rep.check_eq(seg_after["state"], "空洞", "半截段仍是空洞收口")
            rep.check_eq(seg_after["closure_note"], sentence, "收口话术仍在")

            for sid, (frames, state, idx_state) in seed_before.items():
                if sid == seg["id"]:
                    continue
                a = find_segment(st, sid)
                rep.check_eq((a["frames"], a["state"], a["index_state"]),
                             (frames, state, idx_state),
                             f"旧封口段 {sid} 帧数/状态/索引不变（{frames}帧 {state}/{idx_state}）")
            count_after = len([s for s in st.segments() if s["camera_id"] == 1])
            rep.check_eq(count_after, count_before, "前挡片段总数没有增加")
            rep.check_eq(st.camera(1)["rec_state"], "停录", "前挡仍停录")

            # --- 对照：后挡在录，送帧照常收下 ---
            start_camera_page(st, 2)
            resp = push_frame_page(st, 2)
            rep.check_eq(resp["frames"], 1, "后挡在录：第一帧被收下（frames=1）")
            rep.check_eq(resp["state"], "写入中", "后挡段写入中")
            rep.check_eq(st.camera(2)["rec_state"], "录制中", "后挡仍录制中")


if __name__ == "__main__":
    main()
