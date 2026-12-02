"""停录收口编排（环录匣）。

这张单只听**一个态度**，本模块把它钉死为 ``收成空洞``：

* 按停成功后，机位一定是 ``停录``，被停的那个半截段不再能追加帧；
* 有在写段时：段文件状态落成 ``空洞``、帧数原样保留、索引行保持 ``未提交``；
* 没有在写段时：只停机位，旧封口段一律不动；
* 无论哪种，停录都**不会**把索引变成 ``已提交``（只有按门槛送满才提交）；
* 同一句收口话术（``sentence``）逐字写入 ``stop_receipts``、``segments.closure_note``
  与 ``index_lines.closure_note``，页面三处读出的是同一句话。

为了让「停到一半断开」可测且可恢复，停录分两个事务阶段，并落 ``stop_ops`` 台账：

  阶段一（提交即接缝）：机位 -> 停录，插入台账 phase='机位已停'；
  接缝处可注入 ``after_camera_abort``（进程内补偿回滚）或
  ``after_camera_crash``（直接退出进程，模拟被掐断）；
  阶段二（单事务原子收口）：段/索引/回执/台账 -> '已收口'。

进程启动时 ``recover_pending_stops`` 把任何停在 '机位已停' 的台账回滚到
按下之前（机位恢复 from_state，段从未被阶段二改动，第 N 帧还在）。
"""
from __future__ import annotations

import os

from fastapi import HTTPException

from app.db import db
from app.services.common import now_iso, row_dict
from app.services.ring import camera, open_segment

#: 本系统唯一采信的停录收口态度（采集回执/片段册/索引行都必须出现这个词）。
ATTITUDE = "收成空洞"
#: 另一种被工单列出、但本单不采用的态度，仅用于文案对照。
ALT_ATTITUDE = "继续写入"

FAULT_MODES = ("off", "after_camera_abort", "after_camera_crash")
_fault_mode = "off"


class StopInterrupted(Exception):
    """停录在接缝处被掐断、且已完成补偿回滚。"""

    def __init__(self, op_id: int, message: str):
        self.op_id = op_id
        self.message = message
        super().__init__(message)


def fault_mode() -> str:
    return _fault_mode


def set_fault_mode(mode: str) -> str:
    global _fault_mode
    if mode not in FAULT_MODES:
        raise HTTPException(400, f"未知停录断点：{mode}")
    _fault_mode = mode
    return _fault_mode


def crash_now() -> None:
    """模拟进程在接缝被直接掐断（不做任何清理）。"""
    os._exit(1)


def half_sentence(cam_name: str, seq: int, frames: int) -> str:
    return (
        f"本次停录听「{ATTITUDE}」：{cam_name}第{seq}段半截停在第{frames}帧，"
        f"文件收成空洞、冻结{frames}帧，索引保持未提交；停录后该槽不再接收帧。"
    )


def idle_sentence(cam_name: str) -> str:
    return (
        f"本次停录听「{ATTITUDE}」：{cam_name}当前没有在写段，无半截段可收口；"
        f"已封口旧段原样不动，索引不新增提交。"
    )


def _rollback_op(conn, op) -> None:
    """把一条停在接缝的台账补偿回按下之前。段在阶段二之前从未被改，无需回滚段。"""
    if op["phase"] != "机位已停":
        return
    conn.execute(
        "UPDATE cameras SET rec_state=? WHERE id=?",
        (op["from_state"] or "录制中", op["camera_id"]),
    )
    conn.execute(
        "UPDATE stop_ops SET phase='已回滚', updated_at=? WHERE id=?",
        (now_iso(), op["id"]),
    )


def rollback_op(op_id: int) -> None:
    with db() as conn:
        op = conn.execute("SELECT * FROM stop_ops WHERE id=?", (op_id,)).fetchone()
        if op is not None:
            _rollback_op(conn, op)


def recover_pending_stops() -> int:
    """进程拉起时调用：回滚所有未走完阶段二的停录台账。"""
    rolled = 0
    with db() as conn:
        ops = conn.execute("SELECT * FROM stop_ops WHERE phase='机位已停'").fetchall()
        for op in ops:
            _rollback_op(conn, op)
            rolled += 1
    return rolled


def stop_camera(camera_id: int, fault: str | None = None) -> dict:
    """执行一次按停。返回回执/台账/机位/片段（无在写段时 segment=None）。"""
    mode = fault if fault is not None else fault_mode()

    # ---- 阶段一：机位翻转 + 台账（独立事务，提交后就是可观测的接缝）----
    with db() as conn:
        cam = camera(conn, camera_id)
        seg = open_segment(conn, camera_id)
        from_state = cam["rec_state"]
        ts = now_iso()
        cur = conn.execute(
            """INSERT INTO stop_ops(camera_id, segment_id, from_state, attitude,
                                    phase, fault, created_at, updated_at)
               VALUES (?, ?, ?, ?, '机位已停', ?, ?, ?)""",
            (
                camera_id,
                seg["id"] if seg is not None else None,
                from_state,
                ATTITUDE,
                mode if mode != "off" else None,
                ts,
                ts,
            ),
        )
        op_id = int(cur.lastrowid)
        conn.execute("UPDATE cameras SET rec_state='停录' WHERE id=?", (camera_id,))

    # ===== 接缝：机位已经是停录，片段册/索引/回执还没改 =====
    if mode == "after_camera_abort":
        rollback_op(op_id)
        raise StopInterrupted(
            op_id,
            f"停录在「机位已停、片段册还没改完」的接缝被掐断（操作 #{op_id}）；"
            f"补偿回滚已完成：机位恢复「{from_state}」，在写段与已写帧原样保留，"
            f"这次停回到按下之前。",
        )
    if mode == "after_camera_crash":
        crash_now()  # 不返回；新进程启动时 recover_pending_stops 兜底

    # ---- 阶段二：片段册 + 索引 + 回执 + 台账，单事务原子收口 ----
    with db() as conn:
        cam = camera(conn, camera_id)
        seg = open_segment(conn, camera_id)  # 阶段一只动机位，段仍是写入中
        if seg is not None:
            sentence = half_sentence(cam["name"], int(seg["seq"]), int(seg["frames"]))
            conn.execute(
                """UPDATE segments
                   SET state='空洞', index_state='未提交',
                       closure_attitude=?, closure_note=?, stopped_at=?
                   WHERE id=?""",
                (ATTITUDE, sentence, now_iso(), seg["id"]),
            )
            # 只给这条段的未提交索引行补同一句话；绝不改提交状态。
            conn.execute(
                "UPDATE index_lines SET closure_note=? "
                "WHERE segment_id=? AND state='未提交'",
                (sentence, seg["id"]),
            )
            cur = conn.execute(
                """INSERT INTO stop_receipts(camera_id, segment_id, op_id, attitude,
                                              kind, frames, sentence, at)
                   VALUES (?, ?, ?, ?, '半截收口', ?, ?, ?)""",
                (camera_id, seg["id"], op_id, ATTITUDE, int(seg["frames"]),
                 sentence, now_iso()),
            )
            receipt_id = int(cur.lastrowid)
            seg_row = conn.execute(
                "SELECT * FROM segments WHERE id=?", (seg["id"],)
            ).fetchone()
        else:
            sentence = idle_sentence(cam["name"])
            cur = conn.execute(
                """INSERT INTO stop_receipts(camera_id, segment_id, op_id, attitude,
                                              kind, frames, sentence, at)
                   VALUES (?, NULL, ?, ?, '无在写段', 0, ?, ?)""",
                (camera_id, op_id, ATTITUDE, sentence, now_iso()),
            )
            receipt_id = int(cur.lastrowid)
            seg_row = None

        conn.execute(
            "UPDATE stop_ops SET phase='已收口', updated_at=? WHERE id=?",
            (now_iso(), op_id),
        )
        conn.execute("UPDATE cameras SET rec_state='停录' WHERE id=?", (camera_id,))

        receipt = conn.execute(
            "SELECT * FROM stop_receipts WHERE id=?", (receipt_id,)
        ).fetchone()
        op_row = conn.execute(
            "SELECT * FROM stop_ops WHERE id=?", (op_id,)
        ).fetchone()
        cam_row = conn.execute(
            "SELECT * FROM cameras WHERE id=?", (camera_id,)
        ).fetchone()

    return {
        "receipt": row_dict(receipt),
        "op": row_dict(op_row),
        "camera": row_dict(cam_row),
        "segment": row_dict(seg_row) if seg_row is not None else None,
        "sentence": sentence,
    }


def list_receipts(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT r.*, c.name AS camera_name,
                  s.seq AS seq, s.slot_no AS slot_no,
                  s.state AS seg_state, s.index_state AS index_state
           FROM stop_receipts r
           JOIN cameras c ON c.id = r.camera_id
           LEFT JOIN segments s ON s.id = r.segment_id
           ORDER BY r.id DESC"""
    ).fetchall()
    return [row_dict(r) for r in rows]


def list_ops(conn) -> list[dict]:
    rows = conn.execute(
        """SELECT o.*, c.name AS camera_name
           FROM stop_ops o
           JOIN cameras c ON c.id = o.camera_id
           ORDER BY o.id DESC"""
    ).fetchall()
    return [row_dict(r) for r in rows]
