import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Receipts() {
  const [rows, setRows] = useState([]);
  const [err, setErr] = useState("");

  const load = () => api("/停录回执").then(setRows).catch((e) => setErr(e.message));
  useEffect(() => {
    load();
    const t = setInterval(load, 4000);
    return () => clearInterval(t);
  }, []);

  return (
    <section className="sheet">
      <h2>采集回执 · 停录收口</h2>
      <p className="hint">
        每条按停都留下一张回执；回执里写明这次收口听的是哪种态度，那句话与「片段册」行、「索引」行逐字相同。
        本系统只采信一种态度：<b>收成空洞</b>（半截段记为空洞、帧数保留、索引保持未提交）。
      </p>
      {err && <p className="err" data-testid="receipts-error">{err}</p>}
      <table>
        <thead>
          <tr>
            <th>回执</th><th>时间</th><th>机位</th><th>片段</th><th>槽</th>
            <th>类型</th><th>帧数</th><th>收口态度</th><th>收口话术（与片段册/索引行同句）</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} data-testid={`receipt-row-${r.id}`} data-attitude={r.attitude}>
              <td className="mono">#{r.id}</td>
              <td className="mono">{r.at}</td>
              <td>{r.camera_name}</td>
              <td className="mono">{r.seq ?? "—"}</td>
              <td className="mono">{r.slot_no ?? "—"}</td>
              <td><span className={`tag tag-${r.kind === "半截收口" ? "空洞" : "停录"}`}>{r.kind}</span></td>
              <td>{r.frames}</td>
              <td><span className="tag tag-空洞" data-testid={`receipt-attitude-${r.id}`}>{r.attitude}</span></td>
              <td className="sentence-cell" data-testid={`receipt-sentence-${r.id}`}>{r.sentence}</td>
            </tr>
          ))}
          {rows.length === 0 && (
            <tr><td colSpan={9} className="hint">还没有停录回执。去「机位」页按一次停录。</td></tr>
          )}
        </tbody>
      </table>
    </section>
  );
}
