#!/usr/bin/env python3
"""停录脚本 05：停的过程进行到一半断开 —— 机位和这段回到按下之前。

故障注入点（由后端测试台提供）：停录两阶段中，第一阶段已把机位提交为
「停录」并写下停录操作台账（接缝：机位已停、片段册/索引/回执还没改），
此刻把这次停掐断（after_camera_abort）。

预期：
  * 停录请求返回错误，页面错误条写明在接缝被掐断并已回滚；
  * 再读机位 = 录制中（不是停录）；
  * 半截段第 2 帧还在、状态仍=写入中、没有收口话术；
  * 停录操作台账最新一条 phase=已回滚，且记录了故障点；
  * 解除故障后正常按停仍能收口（按停不是复位，回滚只针对被掐断的这一次）。

先在现页面/现后端上运行应当失败（没有故障台、没有两阶段停录）。
"""
from harness import Stack, script_main, push_frame_page, start_camera_page


def main() -> None:
    with script_main("05 停到一半掐断：回到按下之前") as rep:
        with Stack("05-stop-abort-rollback") as st:
            page = st.page

            start_camera_page(st, 1)
            push_frame_page(st, 1)
            push_frame_page(st, 1)
            seg = next(s for s in st.segments() if s["camera_id"] == 1 and s["state"] == "写入中")
            rep.check_eq(seg["frames"], 2, "掐断前半截段=第2帧")

            # 武装接缝故障：机位翻转提交后、片段册收口前掐断
            st.set_fault("after_camera_abort")
            rep.check_eq(st.fault(), "after_camera_abort", "故障断点已武装")

            st.goto(page, "/cams")
            st.page_click_testid(page, "stop-btn-1")
            err = page.locator('[data-testid="cam-error"]')
            err.wait_for(state="visible", timeout=15000)
            err_text = err.inner_text().strip()
            rep.check("掐断" in err_text and "回滚" in err_text,
                      f"页面错误条说明接缝掐断+回滚（{err_text}）")

            # --- 再读：机位回到录制中，第 2 帧还在 ---
            rep.check_eq(st.camera(1)["rec_state"], "录制中", "掐断回滚后机位=录制中")
            now_seg = next(s for s in st.segments() if s["id"] == seg["id"])
            rep.check_eq(now_seg["frames"], 2, "第2帧还在")
            rep.check_eq(now_seg["state"], "写入中", "段回到写入中（未被收成空洞）")
            rep.check(not now_seg.get("closure_note"), "段上没有收口话术")
            rep.check_eq(now_seg["index_state"], "未提交", "索引仍未提交")

            ops = [o for o in st.ops() if o["camera_id"] == 1]
            rep.check(len(ops) >= 1, "停录操作台账有记录")
            op = ops[0]  # /停录操作 按 id DESC
            rep.check_eq(op["phase"], "已回滚", f"台账 phase=已回滚（实际 {op['phase']}）")
            rep.check_eq(op["fault"], "after_camera_abort", "台账记录故障点")
            rep.check_eq(op["segment_id"], seg["id"], "台账绑定的正是第2帧那段")

            # 页面刷新后机位标签仍是录制中
            st.goto(page, "/cams")
            page.locator('[data-testid="camera-row-1"][data-rec-state="录制中"]').wait_for(timeout=15000)
            rep.check(True, "机位页刷新后前挡行=录制中")

            # 帧仍可继续写（回滚恢复了按下之前的可写状态）
            resp = push_frame_page(st, 1)
            rep.check_eq(resp["frames"], 3, "回滚后同一段可继续写到第3帧")

            # --- 解除故障，正常停录必须照常收口（证明不是把按停做成复位）---
            st.set_fault("off")
            st.goto(page, "/cams")
            st.page_click_testid(page, "stop-btn-1")
            page.locator('[data-testid="stop-receipt-sentence"]').wait_for(timeout=15000)
            rep.check_eq(st.camera(1)["rec_state"], "停录", "故障解除后正常停→停录")
            final_seg = next(s for s in st.segments() if s["id"] == seg["id"])
            rep.check_eq(final_seg["state"], "空洞", "正常停后半截收成空洞")
            rep.check_eq(final_seg["frames"], 3, "收口帧数=3（回滚后继续写的帧保留）")
            rep.check_eq(final_seg["index_state"], "未提交", "索引保持未提交")


if __name__ == "__main__":
    main()
