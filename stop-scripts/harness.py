#!/usr/bin/env python3
"""停录脚本共享夹具（环录匣 / ReelRing）。

每个停录脚本用 ``Stack`` 拉起一套完全独立的现场：
  * 独立 sqlite 数据目录（停录脚本自己的 runs/<场景>-<时间>/reelring.db）；
  * 后端 uvicorn（/workspace/.venv 里的依赖）；
  * 前端 vite dev server（通过 VITE_API_TARGET 把 /api 代理到后端）；
  * 一个 Playwright Chromium 页面，用于「从页面走完」的断言。

脚本既可以用 ``st.api`` 直接读 API 数字，也可以用 ``st.page`` 点真实页面。
所有断言失败由 Reporter 收集，脚本退出码非 0。
"""
from __future__ import annotations

import os
import shutil
import signal
import socket
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import httpx

# 本机是极简 Debian 容器，Chromium 运行库以 deb 解包方式放在 /tmp/pwlibs/root；
# 若存在则注入 LD_LIBRARY_PATH，保证 Playwright 驱动 node 与 chromium 能加载到库。
_PW_LIB_DIRS = (
    "/tmp/pwlibs/root/lib/x86_64-linux-gnu",
    "/tmp/pwlibs/root/usr/lib/x86_64-linux-gnu",
)
_pw_libs = [d for d in _PW_LIB_DIRS if Path(d).is_dir()]
if _pw_libs:
    os.environ["LD_LIBRARY_PATH"] = ":".join(_pw_libs) + ":" + os.environ.get("LD_LIBRARY_PATH", "")
# 极简容器没有 /etc/fonts 配置；用本地解包的 fontconfig 配置与 DejaVu 字体，
# 否则 Chromium 渲染进程会在 SkFontMgr 处 FATAL 退出。
_pw_fonts_conf = Path("/tmp/pwlibs/fonts.conf")
if _pw_fonts_conf.is_file():
    os.environ["FONTCONFIG_FILE"] = str(_pw_fonts_conf)
    Path("/tmp/pwlibs/fccache").mkdir(parents=True, exist_ok=True)
# 浏览器装在默认 ~/.cache/ms-playwright；显式钉住，避免被其它缓存变量改道。
_pw_browsers = Path.home() / ".cache" / "ms-playwright"
if _pw_browsers.is_dir():
    os.environ["PLAYWRIGHT_BROWSERS_PATH"] = str(_pw_browsers)

REPO = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO / "backend"
FRONTEND_DIR = REPO / "frontend"
SCRIPT_DIR = Path(__file__).resolve().parent
RUNS_DIR = SCRIPT_DIR / "runs"
VENV_PY = REPO / ".venv" / "bin" / "python"

# 本张单指定的唯一收口态度（实现与脚本都只认这一个）。
ATTITUDE = "收成空洞"
ALT_ATTITUDE = "继续写入"


def free_port() -> int:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.bind(("127.0.0.1", 0))
    port = int(s.getsockname()[1])
    s.close()
    return port


def _wait_url(url: str, *, timeout: float = 90.0, expect_json: bool = False,
              want_status: int = 200) -> None:
    deadline = time.time() + timeout
    last: Exception | None = None
    while time.time() < deadline:
        try:
            r = httpx.get(url, timeout=5)
            if r.status_code == want_status:
                if not expect_json:
                    return
                try:
                    if r.json():
                        return
                except Exception:
                    return
        except Exception as e:  # noqa: BLE001 - 启动轮询，任何异常都重试
            last = e
        time.sleep(0.5)
    raise RuntimeError(f"等待服务就绪超时: {url} last={last!r}")


class Reporter:
    """收集断言结果，最后统一打印并给出退出码。"""

    def __init__(self, name: str):
        self.name = name
        self.failed: list[str] = []
        self.passed = 0

    def check(self, cond: bool, label: str, detail: str = "") -> bool:
        if cond:
            self.passed += 1
            print(f"  PASS  {label}")
        else:
            self.failed.append(f"{label} {detail}".strip())
            print(f"  FAIL  {label}  {detail}")
        return bool(cond)

    def check_eq(self, got: Any, want: Any, label: str) -> bool:
        return self.check(got == want, f"{label}（得到 {got!r}，想要 {want!r}）")

    def summary(self) -> int:
        print(f"\n===== {self.name}: {self.passed} 通过 / {len(self.failed)} 失败 =====")
        for f in self.failed:
            print(f"  ✗ {f}")
        return 1 if self.failed else 0


class Stack:
    """一套独立的前后端现场。用法::

        with Stack("01-半截文件状态") as st:
            st.start_recording_via_page(1)
            ...
    """

    def __init__(self, name: str, *, browser: bool = True):
        self.name = name
        safe = name.replace("/", "_").replace(" ", "_")
        self.run_dir = RUNS_DIR / f"{safe}-{int(time.time())}-{os.getpid()}"
        self.run_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.run_dir / "reelring.db"
        self.api_port = free_port()
        self.web_port = free_port()
        self.api_base = f"http://127.0.0.1:{self.api_port}"
        self.web_base = f"http://127.0.0.1:{self.web_port}"
        self.api = httpx.Client(base_url=self.api_base, timeout=30.0)
        self._browser_enabled = browser
        self._be: subprocess.Popen | None = None
        self._web: subprocess.Popen | None = None
        self._be_log = None
        self._web_log = None
        self._pw = None
        self.browser = None
        self.context = None
        self.page = None
        self._closed = False

    # ---------- 生命周期 ----------
    def __enter__(self) -> "Stack":
        self.start_backend()
        self.start_web()
        if self._browser_enabled:
            self.start_browser()
        return self

    def __exit__(self, exc_type, exc, tb) -> None:
        self.close()

    def _open_log(self, fname: str):
        return open(self.run_dir / fname, "wb")

    def start_backend(self) -> None:
        env = os.environ.copy()
        env["REELRING_DB"] = str(self.db_path)
        env.setdefault("PYTHONUNBUFFERED", "1")
        self._be_log = self._open_log("backend.log")
        self._be = subprocess.Popen(
            [str(VENV_PY), "-m", "uvicorn", "app.main:app",
             "--host", "127.0.0.1", "--port", str(self.api_port)],
            cwd=str(BACKEND_DIR), env=env,
            stdout=self._be_log, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        _wait_url(f"{self.api_base}/api/健康", timeout=60, expect_json=True)
        print(f"[stack] backend 就绪 {self.api_base} db={self.db_path}")

    def start_web(self) -> None:
        env = os.environ.copy()
        env["VITE_API_TARGET"] = self.api_base
        npm = shutil.which("npm") or "npm"
        self._web_log = self._open_log("web.log")
        self._web = subprocess.Popen(
            [npm, "run", "dev", "--", "--port", str(self.web_port), "--strictPort"],
            cwd=str(FRONTEND_DIR), env=env,
            stdout=self._web_log, stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        _wait_url(f"{self.web_base}/", timeout=120)
        print(f"[stack] web 就绪 {self.web_base}")

    def start_browser(self) -> None:
        from playwright.sync_api import sync_playwright

        self._pw = sync_playwright().start()
        self.browser = self._pw.chromium.launch(headless=True)
        self.context = self.browser.new_context(viewport={"width": 1280, "height": 900})
        self.page = self.context.new_page()

    def new_page(self):
        if self.context is None:
            self.start_browser()
        return self.context.new_page()

    def goto(self, page, path: str = "/") -> None:
        page.goto(self.web_base + path, wait_until="networkidle", timeout=60000)

    def restart_backend(self) -> None:
        """停掉后端进程组，用同一个 DB 再拉起来（验证持久化/启动恢复）。"""
        self.stop_backend()
        self.start_backend()

    def stop_backend(self) -> None:
        if self._be and self._be.poll() is None:
            try:
                os.killpg(os.getpgid(self._be.pid), signal.SIGTERM)
            except ProcessLookupError:
                pass
            try:
                self._be.wait(timeout=15)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(os.getpgid(self._be.pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass
        self._be = None

    def kill_backend_hard(self) -> None:
        """模拟进程被直接停掉（SIGKILL 整个进程组）。"""
        if self._be and self._be.poll() is None:
            try:
                os.killpg(os.getpgid(self._be.pid), signal.SIGKILL)
            except ProcessLookupError:
                pass
            self._be.wait(timeout=15)
        self._be = None

    def wait_backend_exit(self, timeout: float = 20.0) -> int:
        """等待后端自己退出（故障注入的 os._exit 路径），返回退出码。"""
        assert self._be is not None
        return self._be.wait(timeout=timeout)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self.browser:
                self.browser.close()
        except Exception:
            pass
        try:
            if self._pw:
                self._pw.stop()
        except Exception:
            pass
        for p in (self._web,):
            if p and p.poll() is None:
                try:
                    os.killpg(os.getpgid(p.pid), signal.SIGTERM)
                except ProcessLookupError:
                    pass
        self.stop_backend()
        for log in (self._be_log, self._web_log):
            try:
                if log:
                    log.close()
            except Exception:
                pass
        try:
            self.api.close()
        except Exception:
            pass

    # ---------- API 便捷封装 ----------
    def get(self, path: str) -> Any:
        r = self.api.get(path)
        r.raise_for_status()
        return r.json()

    def post(self, path: str, body: dict | None = None, *, expect_error: bool = False):
        r = self.api.post(path, json=body or {})
        if expect_error:
            return r
        r.raise_for_status()
        return r.json()

    def camera(self, camera_id: int) -> dict:
        for c in self.get("/api/机位"):
            if c["id"] == camera_id:
                return c
        raise AssertionError(f"机位 {camera_id} 不存在")

    def segments(self) -> list[dict]:
        return self.get("/api/片段")

    def index_lines(self) -> list[dict]:
        return self.get("/api/索引")

    def receipts(self) -> list[dict]:
        return self.get("/api/停录回执")

    def ops(self) -> list[dict]:
        return self.get("/api/停录操作")

    def card(self, camera_id: int) -> dict:
        for row in self.get("/api/卡面"):
            if row["camera_id"] == camera_id:
                return row
        raise AssertionError(f"卡面 {camera_id} 不存在")

    def ring(self, camera_id: int) -> dict:
        return self.get(f"/api/环面?camera_id={camera_id}")

    def set_fault(self, mode: str) -> dict:
        return self.post("/api/测试/停录断点", {"mode": mode})

    def fault(self) -> str:
        return self.get("/api/测试/停录断点")["fault"]

    # ---------- 页面便捷操作（真实点击） ----------
    def page_click_testid(self, page, testid: str, timeout: float = 15000):
        loc = page.locator(f'[data-testid="{testid}"]').first
        loc.wait_for(state="visible", timeout=timeout)
        loc.click()
        return loc

    def page_text(self, page, testid: str, timeout: float = 15000) -> str:
        loc = page.locator(f'[data-testid="{testid}"]').first
        loc.wait_for(state="visible", timeout=timeout)
        return loc.inner_text().strip()

    def page_has(self, page, testid: str, timeout: float = 15000) -> bool:
        try:
            page.locator(f'[data-testid="{testid}"]').first.wait_for(state="visible", timeout=timeout)
            return True
        except Exception:
            return False


@contextmanager
def script_main(name: str):
    """脚本入口包装：打印场景名，返回 Reporter；异常会被记录为失败并退出 1。"""
    print(f"\n########## 停录脚本：{name} ##########")
    rep = Reporter(name)
    try:
        yield rep
    except Exception as e:  # noqa: BLE001
        import traceback
        traceback.print_exc()
        rep.check(False, "脚本未抛异常跑完", f"抛出 {type(e).__name__}: {e}")
    finally:
        code = rep.summary()
        raise SystemExit(code)


# ---------- 跨脚本复用的业务助手 ----------
def find_segment(st: Stack, segment_id: int) -> dict:
    for s in st.segments():
        if s["id"] == segment_id:
            return s
    raise AssertionError(f"片段 {segment_id} 不存在")


def open_writing_segment(st: Stack, camera_id: int) -> dict:
    rows = [s for s in st.segments() if s["camera_id"] == camera_id and s["state"] == "写入中"]
    if not rows:
        raise AssertionError(f"机位 {camera_id} 没有写入中的段")
    return rows[0]  # /片段 按 id DESC，第一条即最新


def index_line_for_segment(st: Stack, segment_id: int) -> dict:
    rows = [i for i in st.index_lines() if i["segment_id"] == segment_id]
    if not rows:
        raise AssertionError(f"片段 {segment_id} 没有索引行")
    return rows[0]


def latest_receipt(st: Stack, camera_id: int | None = None) -> dict:
    rows = st.receipts()
    if camera_id is not None:
        rows = [r for r in rows if r["camera_id"] == camera_id]
    if not rows:
        raise AssertionError("没有停录回执")
    return rows[0]  # /停录回执 按 id DESC


def start_camera_page(st: Stack, camera_id: int) -> None:
    page = st.page
    st.goto(page, "/cams")
    st.page_click_testid(page, f"start-btn-{camera_id}")
    page.locator(f'[data-testid="camera-row-{camera_id}"][data-rec-state="录制中"]').wait_for(timeout=15000)


def stop_camera_page(st: Stack, camera_id: int) -> str:
    """页面上点停录并等待回执话术出现，返回回执句子。"""
    page = st.page
    st.goto(page, "/cams")
    st.page_click_testid(page, f"stop-btn-{camera_id}")
    page.locator('[data-testid="stop-receipt-sentence"]').wait_for(timeout=15000)
    return st.page_text(page, "stop-receipt-sentence")


def push_frame_page(st: Stack, camera_id: int) -> dict:
    """在真实采集页选择机位、点「送入一帧」，并等该 POST 完成。"""
    page = st.page
    if "/ingest" not in page.url:
        st.goto(page, "/ingest")
    page.locator('[data-testid="ingest-cam-select"]').select_option(str(camera_id))
    with page.expect_response(
        lambda r: r.request.method == "POST" and "/api/" in r.url, timeout=30000
    ) as resp_info:
        st.page_click_testid(page, "push-btn")
    resp = resp_info.value
    if resp.status != 200:
        raise AssertionError(f"送帧失败 status={resp.status} body={resp.text()[:200]}")
    return resp.json()


def assert_sentence_on_three_surfaces(
    rep: Reporter, st: Stack, sentence: str, *,
    seg_id: int, idx_line_id: int, receipt_id: int,
) -> None:
    """同一句话必须原样出现在 片段册行、索引行、采集回执 三处页面上。"""
    page = st.page
    st.goto(page, "/segments")
    got = st.page_text(page, f"seg-note-{seg_id}")
    rep.check_eq(got, sentence, "片段册收口话术 == 采集回执句子")
    st.goto(page, "/index")
    got = st.page_text(page, f"idx-note-{idx_line_id}")
    rep.check_eq(got, sentence, "索引行收口话术 == 采集回执句子")
    st.goto(page, "/receipts")
    got = st.page_text(page, f"receipt-sentence-{receipt_id}")
    rep.check_eq(got, sentence, "回执册句子 == 采集回执句子")


def assert_slot_color(rep: Reporter, st: Stack, camera_id: int, slot_no: int, state: str) -> None:
    """圆盘上指定槽的颜色/状态类必须与文件状态一致。"""
    page = st.page
    st.goto(page, "/")
    page.locator('[data-testid="ring-cam-select"]').select_option(str(camera_id))
    chip = page.locator(f'[data-testid="slot-chip-{camera_id}-{slot_no}"]').first
    chip.wait_for(state="visible", timeout=15000)
    # 切换机位后环面数据是异步刷新的：等到该槽 data-state 正好是期望状态再取色，
    # 避免在「新 cid + 上一台机位旧 face」的短暂陈旧帧上读数。
    try:
        from playwright.sync_api import expect

        expect(chip).to_have_attribute("data-state", state, timeout=15000)
    except Exception:  # noqa: BLE001 - 没等到就让下面的断言如实失败
        pass
    rep.check_eq(chip.get_attribute("data-state"), state, f"圆盘槽 {camera_id}/{slot_no} 的 data-state")
    cls = chip.get_attribute("class") or ""
    rep.check(f"chip-{state}" in cls, f"圆盘槽 {camera_id}/{slot_no} 带状态色类 chip-{state}（class={cls}）")
    bg = chip.evaluate("el => getComputedStyle(el).backgroundColor")
    if state == "空洞":
        rep.check(bg == "rgb(28, 25, 22)", f"空洞槽圆盘颜色为墨黑（实际 {bg}）")
    elif state == "写入中":
        rep.check(bg == "rgb(208, 18, 106)", f"写入中槽圆盘颜色为品红（实际 {bg}）")
    elif state == "已封口":
        rep.check(bg == "rgb(214, 242, 90)", f"已封口槽圆盘颜色为柠黄（实际 {bg}）")

