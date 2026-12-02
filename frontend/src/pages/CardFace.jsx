import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function CardFace() {
  const [rows, setRows] = useState([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    api("/卡面").then(setRows).catch((e) => setErr(e.message));
  }, []);

  return (
    <section className="sheet">
      <h2>卡面</h2>
      <p className="hint">
        每张卡分别列出<b>这次被停的槽</b>（半截收成空洞、帧数冻结）与<b>仍在录的槽</b>；
        空洞计数只在按停把半截段收成空洞时 +1。
      </p>
      {err && <p className="err">{err}</p>}
      <table>
        <thead>
          <tr><th>卡</th><th>机位</th><th>槽数</th><th>已封口</th><th>在写</th><th>空洞</th><th>机位状态</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td>{r.label}</td>
              <td>{r.camera_name}</td>
              <td className="mono">{r.slot_count}</td>
              <td className="mono" data-testid={`card-sealed-${r.camera_id}`}>{r.sealed}</td>
              <td className="mono" data-testid={`card-writing-${r.camera_id}`}>{r.writing}</td>
              <td className="mono" data-testid={`card-holes-${r.camera_id}`}>{r.holes}</td>
              <td>
                <span
                  className={`tag tag-${r.rec_state}`}
                  data-testid={`card-rec-state-${r.camera_id}`}
                >
                  {r.rec_state}
                </span>
              </td>
            </tr>
          ))}
        </tbody>
      </table>

      {rows.map((r) => (
        <div
          className="card-breakdown"
          key={`break-${r.id}`}
          data-testid={`card-breakdown-${r.camera_id}`}
        >
          <div className="slot-group" data-testid={`stopped-slots-${r.camera_id}`}>
            <h4>
              {r.camera_name} · 这次被停的槽（听「收成空洞」）
              <span className="slot-count">{r.stopped?.length ?? 0}</span>
            </h4>
            <div className="pill-row">
              {(r.stopped || []).map((p) => (
                <span
                  key={p.receipt_id ?? p.segment_id}
                  className="slot-pill pill-stopped"
                  data-testid={`stopped-slot-${r.camera_id}-${p.slot_no}`}
                  data-state="空洞"
                  title={p.sentence}
                >
                  被停槽 槽{p.slot_no} · 第{p.frames}帧 · {p.attitude || "收成空洞"}
                </span>
              ))}
              {(!r.stopped || r.stopped.length === 0) && (
                <span className="hint pill-empty">没有被停收口的槽</span>
              )}
            </div>
          </div>

          <div className="slot-group" data-testid={`recording-slots-${r.camera_id}`}>
            <h4>
              {r.camera_name} · 仍在录的槽
              <span className="slot-count">{r.recording_slots?.length ?? 0}</span>
            </h4>
            <div className="pill-row">
              {(r.recording_slots || []).map((p) => (
                <span
                  key={p.id}
                  className="slot-pill pill-recording"
                  data-testid={`rec-slot-${r.camera_id}-${p.slot_no}`}
                  data-state="写入中"
                >
                  仍在录 · 槽{p.slot_no} · 第{p.frames}帧
                </span>
              ))}
              {(!r.recording_slots || r.recording_slots.length === 0) && (
                <span className="hint pill-empty">没有仍在写的槽</span>
              )}
            </div>
          </div>
        </div>
      ))}
    </section>
  );
}
