import React, { useEffect, useRef, useState } from "react";
import { api } from "../api";

export default function RingFace() {
  const [cams, setCams] = useState([]);
  const [cid, setCid] = useState(1);
  const [face, setFace] = useState(null);
  const [err, setErr] = useState("");
  // 丢弃过期的环面响应：快速切换机位时，只采纳最新 cid 的数据。
  const faceSeq = useRef(0);

  useEffect(() => {
    api("/机位").then(setCams).catch((e) => setErr(e.message));
  }, []);

  useEffect(() => {
    const seq = ++faceSeq.current;
    api(`/环面?camera_id=${cid}`)
      .then((data) => {
        if (seq === faceSeq.current) setFace(data);
      })
      .catch((e) => {
        if (seq === faceSeq.current) setErr(e.message);
      });
  }, [cid]);

  const switchCamera = (next) => {
    if (next === cid) return;
    // 同一事件里同时换 cid 并清空旧面：避免新 testid 下短暂渲染上一台机位的槽/状态。
    setCid(next);
    setFace(null);
    setErr("");
  };

  const slots = face?.slots || [];
  return (
    <section className="sheet">
      <h2>环面</h2>
      <div className="form-line">
        <select
          data-testid="ring-cam-select"
          value={cid}
          onChange={(e) => switchCamera(Number(e.target.value))}
        >
          {cams.map((c) => (
            <option key={c.id} value={c.id}>{c.name}</option>
          ))}
        </select>
        {face && <span>卡满策略 {face.rules.full_policy} · 每段 {face.rules.frames_per_seg} 帧</span>}
      </div>
      {err && <p className="err">{err}</p>}
      {face && (
        <div className="dial-wrap">
          <div className="dial">
            <div className="dial-hub">
              <div>{face.camera.name}</div>
              <span
                className={`tag tag-${face.camera.rec_state}`}
                data-testid="ring-cam-state"
              >
                {face.camera.rec_state}
              </span>
            </div>
            {slots.map((s, i) => {
              const ang = (Math.PI * 2 * i) / slots.length - Math.PI / 2;
              const x = 130 + Math.cos(ang) * 108;
              const y = 130 + Math.sin(ang) * 108;
              return (
                <div
                  key={s.slot_no}
                  className={`slot-chip chip-${s.state}`}
                  data-testid={`slot-chip-${cid}-${s.slot_no}`}
                  data-state={s.state}
                  style={{ left: x, top: y }}
                >
                  <span className="chip-slot-no">{s.slot_no}</span>
                  <span className="chip-state">{s.state}</span>
                  <span className="chip-frames">{s.frames}帧</span>
                </div>
              );
            })}
          </div>
          <table>
            <thead>
              <tr><th>槽</th><th>片段</th><th>帧</th><th>文件</th><th>索引</th><th>收口话术</th></tr>
            </thead>
            <tbody>
              {slots.map((s) => (
                <tr key={s.slot_no}>
                  <td className="mono">{s.slot_no}</td>
                  <td className="mono">{s.seq ?? "—"}</td>
                  <td data-testid={`ring-frames-${s.slot_no}`}>{s.frames}</td>
                  <td><span className={`tag tag-${s.state}`}>{s.state}</span></td>
                  <td>{s.index_state ? <span className={`tag tag-${s.index_state}`}>{s.index_state}</span> : "—"}</td>
                  <td
                    className="sentence-cell"
                    data-testid={`ring-note-${s.slot_no}`}
                  >
                    {s.closure_note || "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
