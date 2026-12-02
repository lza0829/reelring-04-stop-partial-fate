from __future__ import annotations
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel
from app.db import db
from app.services.common import row_dict

router = APIRouter(tags=["卡面"])


@router.get("/卡面")
def cards():
    with db() as conn:
        rows = conn.execute(
            """SELECT m.*, c.name AS camera_name, c.rec_state,
                      (SELECT COUNT(*) FROM segments s
                       WHERE s.camera_id=m.camera_id AND s.state='已封口') AS sealed,
                      (SELECT COUNT(*) FROM segments s
                       WHERE s.camera_id=m.camera_id AND s.state='写入中') AS writing,
                      (SELECT COUNT(*) FROM segments s
                       WHERE s.camera_id=m.camera_id AND s.state='空洞') AS holes
               FROM media_cards m JOIN cameras c ON c.id=m.camera_id
               ORDER BY m.id"""
        ).fetchall()
        out = []
        for r in rows:
            item = row_dict(r)
            cid = int(r["camera_id"])
            # 这次被停的槽：该卡所有「半截收口」回执（最新在前），带槽/帧/话术。
            stopped = conn.execute(
                """SELECT rp.id AS receipt_id, rp.sentence, rp.attitude, rp.kind,
                          rp.frames AS receipt_frames, rp.at,
                          s.id AS segment_id, s.seq, s.slot_no, s.frames AS frames,
                          s.state AS seg_state, s.index_state
                   FROM stop_receipts rp
                   LEFT JOIN segments s ON s.id = rp.segment_id
                   WHERE rp.camera_id=? AND rp.kind='半截收口'
                   ORDER BY rp.id DESC LIMIT 8""",
                (cid,),
            ).fetchall()
            item["stopped"] = [row_dict(x) for x in stopped]
            # 仍在录的槽：当前 state='写入中' 的段。
            recording = conn.execute(
                """SELECT id, slot_no, seq, frames, state, index_state
                   FROM segments
                   WHERE camera_id=? AND state='写入中'
                   ORDER BY id DESC""",
                (cid,),
            ).fetchall()
            item["recording_slots"] = [row_dict(x) for x in recording]
            out.append(item)
        return out


class RuleIn(BaseModel):
    frames_per_seg: int
    full_policy: str


@router.get("/环规")
def get_rules():
    with db() as conn:
        return row_dict(conn.execute("SELECT * FROM ring_rules WHERE id=1").fetchone())


@router.post("/环规")
def save_rules(body: RuleIn):
    if body.frames_per_seg < 2 or body.frames_per_seg > 30:
        raise HTTPException(400, "每段帧数要在 2 到 30")
    if body.full_policy not in ("覆盖最旧", "停录"):
        raise HTTPException(400, "卡满策略只能是覆盖最旧或停录")
    with db() as conn:
        conn.execute(
            "UPDATE ring_rules SET frames_per_seg=?, full_policy=? WHERE id=1",
            (body.frames_per_seg, body.full_policy),
        )
        return row_dict(conn.execute("SELECT * FROM ring_rules WHERE id=1").fetchone())
