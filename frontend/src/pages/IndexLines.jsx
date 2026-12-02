import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function IndexLines() {
  const [rows, setRows] = useState([]);
  const [err, setErr] = useState("");
  useEffect(() => {
    api("/索引").then(setRows).catch((e) => setErr(e.message));
  }, []);
  return (
    <section className="sheet">
      <h2>索引行</h2>
      <p className="hint">
        按停收成的空洞段，索引行始终是「未提交」；只有片段按环规送满帧数才会自动提交。
        收口话术与片段册、采集回执逐字相同。
      </p>
      {err && <p className="err">{err}</p>}
      <table>
        <thead>
          <tr><th>机位</th><th>片段序号</th><th>槽</th><th>文件状态</th><th>索引</th><th>时间</th><th>收口话术</th></tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} data-testid={`idx-row-${r.id}`} data-state={r.state}>
              <td>{r.camera_name}</td>
              <td className="mono">{r.seq}</td>
              <td className="mono">{r.slot_no}</td>
              <td><span className={`tag tag-${r.seg_state}`}>{r.seg_state}</span></td>
              <td><span className={`tag tag-${r.state}`}>{r.state}</span></td>
              <td className="mono">{r.at}</td>
              <td className="sentence-cell" data-testid={`idx-note-${r.id}`}>
                {r.closure_note || "—"}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
