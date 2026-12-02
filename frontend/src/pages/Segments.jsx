import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Segments() {
  const [rows, setRows] = useState([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    api("/片段").then(setRows).catch((e) => setErr(e.message));
  }, []);
  return (
    <section className="sheet">
      <h2>片段册</h2>
      <p className="hint">
        停录收口只听一个态度：<b>收成空洞</b>。半截段在这里落成「空洞」、帧数冻结、索引保持未提交；
        收口话术与采集回执、索引行逐字相同。
      </p>
      {err && <p className="err">{err}</p>}
      <table>
        <thead>
          <tr><th>机位</th><th>序号</th><th>槽</th><th>帧</th><th>文件状态</th><th>索引</th><th>开写</th><th>封口</th><th>收口话术</th></tr>
        </thead>
        <tbody>
          {rows.map((s) => (
            <tr key={s.id} data-testid={`seg-row-${s.id}`} data-state={s.state}>
              <td>{s.camera_name}</td>
              <td className="mono">{s.seq}</td>
              <td className="mono">{s.slot_no}</td>
              <td className="mono">{s.frames}</td>
              <td><span className={`tag tag-${s.state}`}>{s.state}</span></td>
              <td><span className={`tag tag-${s.index_state}`}>{s.index_state}</span></td>
              <td className="mono">{s.opened_at}</td>
              <td className="mono">{s.sealed_at || "—"}</td>
              <td className="sentence-cell" data-testid={`seg-note-${s.id}`}>
                {s.closure_note || "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
