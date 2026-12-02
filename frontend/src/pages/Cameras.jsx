import React, { useEffect, useState } from "react";
import { api } from "../api";

export default function Cameras() {
  const [rows, setRows] = useState([]);
  const [name, setName] = useState("");
  const [mount, setMount] = useState("侧向");
  const [err, setErr] = useState("");
  // 最近一次按停的收口回执（成功才出现）；话术元素只放句子本身，便于与片段册/索引逐字比对。
  const [stopInfo, setStopInfo] = useState(null);

  const load = () => api("/机位").then(setRows).catch((e) => setErr(e.message));
  useEffect(() => {
    load();
  }, []);

  const act = async (path, body) => {
    setErr("");
    try {
      await api(path, { method: "POST", body: body ? JSON.stringify(body) : undefined });
      setName("");
      await load();
    } catch (e) {
      setErr(e.message);
    }
  };

  // 按停走两阶段收口编排：成功拿到回执话术；接缝掐断等失败显示后端的回滚说明。
  const stopCam = async (c) => {
    setErr("");
    setStopInfo(null);
    try {
      const data = await api(`/机位/${c.id}/停录`, { method: "POST" });
      setStopInfo({
        camera_id: c.id,
        attitude: data.attitude || data.receipt?.attitude,
        kind: data.receipt?.kind || "",
        frames: data.receipt?.frames ?? 0,
        sentence: data.sentence,
      });
      await load();
    } catch (e) {
      setErr(e.message);
      await load();
    }
  };

  return (
    <section className="sheet">
      <h2>机位</h2>
      <div className="form-line">
        <input placeholder="名称" value={name} onChange={(e) => setName(e.target.value)} />
        <input placeholder="安装位" value={mount} onChange={(e) => setMount(e.target.value)} />
        <button onClick={() => name.trim() && act("/机位", { name: name.trim(), mount: mount.trim() || "侧向" })}>登记</button>
      </div>

      {err && (
        <p className="err" data-testid="cam-error" role="alert">
          {err}
        </p>
      )}

      {stopInfo && (
        <div className="stop-banner" data-testid="stop-receipt-banner" data-camera-id={stopInfo.camera_id}>
          <div className="stop-banner-head">
            <span className="tag tag-空洞" data-testid="stop-receipt-attitude">
              {stopInfo.attitude}
            </span>
            <span className="stop-banner-meta">
              {stopInfo.kind}
              {stopInfo.kind === "半截收口" ? ` · 冻结 ${stopInfo.frames} 帧` : ""}
            </span>
          </div>
          <p className="stop-sentence" data-testid="stop-receipt-sentence">
            {stopInfo.sentence}
          </p>
        </div>
      )}

      <table>
        <thead>
          <tr><th>名称</th><th>安装</th><th>卡</th><th>槽</th><th>状态</th><th></th></tr>
        </thead>
        <tbody>
          {rows.map((c) => (
            <tr key={c.id} data-testid={`camera-row-${c.id}`} data-rec-state={c.rec_state}>
              <td>{c.name}</td>
              <td>{c.mount}</td>
              <td>{c.card_label}</td>
              <td className="mono">{c.slot_count}</td>
              <td><span className={`tag tag-${c.rec_state}`}>{c.rec_state}</span></td>
              <td className="row-actions">
                <button data-testid={`start-btn-${c.id}`} onClick={() => act(`/机位/${c.id}/开录`)}>开录</button>
                <button
                  className="ghost"
                  data-testid={`stop-btn-${c.id}`}
                  onClick={() => stopCam(c)}
                >
                  停录
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}
