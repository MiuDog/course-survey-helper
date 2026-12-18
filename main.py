"""
課程教學意見調查 ＋ 核心能力自評 — Playwright 輔助填寫腳本（免擴充功能）

執行方式：
    python main.py
"""

import json
import random
import re
import sys
import time
from pathlib import Path
from typing import Any, TypedDict, cast
from playwright.sync_api import (
    Browser,
    BrowserContext,
    Dialog,
    Frame,
    Page,
    Playwright,
    sync_playwright,
)

reconfigure: Any = getattr(sys.stdout, "reconfigure", None)
if callable(reconfigure):
    try:
        reconfigure(line_buffering=True)
    except Exception:
        pass

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"
HELPERS_PATH = BASE_DIR / "dom_helpers.js"


class Config(TypedDict):
    entry_url: str
    default_radio_index: int
    default_comment_text: str
    core_score_min: int
    core_score_max: int
    submit_delay_min_sec: float
    submit_delay_max_sec: float


class SurveyTask(TypedDict):
    idx: int
    type: str
    token: str
    key: str
    course: str
    teacher: str


class UserAction(TypedDict):
    doCourse: bool
    doCore: bool
    coreMin: int
    coreMax: int


def log(msg: str) -> None:
    print(msg, flush=True)


def load_config() -> Config:
    default_cfg: Config = {
        "entry_url": "",
        "default_radio_index": 0,
        "default_comment_text": "無",
        "core_score_min": 4,
        "core_score_max": 5,
        "submit_delay_min_sec": 1.5,
        "submit_delay_max_sec": 3.0,
    }
    if CONFIG_PATH.exists():
        try:
            raw: Any = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                merged: dict[str, Any] = {**default_cfg, **cast(dict[str, Any], raw)}
                return cast(Config, merged)
        except Exception as e:
            log(f"⚠️ 讀取 config.json 失敗，將使用預設值：{e}")
    return default_cfg


def load_js_helpers() -> str:
    if not HELPERS_PATH.exists():
        raise FileNotFoundError(f"找不到前端腳本檔案：{HELPERS_PATH}")
    return HELPERS_PATH.read_text(encoding="utf-8")


def human_delay(cfg: Config) -> None:
    """加入隨機延遲以模擬正常人工操作速度，避免對伺服器造成瞬時負載。"""
    lo = max(1.0, float(cfg.get("submit_delay_min_sec", 1.5)))
    hi = max(lo, float(cfg.get("submit_delay_max_sec", 3.0)))
    wait_sec = random.uniform(lo, hi)
    time.sleep(wait_sec)


def launch_browser(p: Playwright) -> Browser:
    """優先使用 Playwright Chromium，若未下載則自動改用系統內建 Edge / Chrome。"""
    for channel in (None, "msedge", "chrome"):
        try:
            if channel is None:
                return p.chromium.launch(headless=False)
            return p.chromium.launch(channel=channel, headless=False)
        except Exception:
            continue
    raise RuntimeError("無法啟動瀏覽器，請執行 `playwright install chromium` 後再試。")


def find_list_frame(context: BrowserContext) -> tuple[Page, Frame] | tuple[None, None]:
    """在所有開啟的分頁與其所有 frame 中尋找課程列表頁。"""
    for pg in list(context.pages):
        if pg.is_closed():
            continue
        for frame in pg.frames:
            try:
                if frame.locator('a[onclick*="go("]').count() > 0:
                    return pg, frame
            except Exception:
                continue
    return None, None


def scan_unfilled_tasks(list_frame: Frame) -> list[SurveyTask]:
    """掃描列表頁上所有未填寫的 course 與 core 按鈕。"""
    result = list_frame.evaluate(
        r"""() => {
          const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
          const links = Array.from(document.querySelectorAll('a[onclick*="go("]'));
          const out = [];
          links.forEach((a, idx) => {
            const onclick = a.getAttribute("onclick") || "";
            const m = onclick.match(/go\(\s*['"](course|core)['"]\s*,\s*['"]([^'"]+)['"]\s*\)/);
            if (!m) return;
            const txt = clean(a.textContent);
            const skip =
              a.classList.contains("disabled") ||
              a.classList.contains("btn-filled") ||
              txt.includes("已填") ||
              txt.includes("免填") ||
              txt.includes("未開放") ||
              txt.includes("已截止");
            if (skip) return;
            const row = a.closest(".row");
            const code = clean(row?.querySelector("p.text-muted.small")?.textContent).replace("科目代碼", "").trim();
            const course = clean(row?.querySelector("h4")?.textContent) || "(未知課程)";
            const teacher = clean(row?.querySelector(".text-warning")?.textContent) || "";
            out.push({
              idx,
              type: m[1],
              token: m[2],
              key: `${m[1]}|${code}|${course}|${teacher}`,
              course,
              teacher,
            });
          });
          return out;
        }"""
    )
    return cast(list[SurveyTask], result)


def wait_for_course_form_frame(context: BrowserContext, timeout: float = 10.0) -> Frame | None:
    """等待『期末教學意見』表單載入完成並回傳其 Frame。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for pg in list(context.pages):
            if pg.is_closed():
                continue
            for frame in pg.frames:
                try:
                    if frame.locator('a[onclick*="go("]').count() > 0:
                        continue
                    if "input.stucmt" in (frame.url or "") or frame.locator('input[type="radio"]').count() > 0:
                        has_btn = frame.locator("button, input[type='submit'], input[type='button']").count() > 0
                        if has_btn and frame.locator('input[type="radio"], textarea').count() > 0:
                            return frame
                except Exception:
                    continue
        time.sleep(0.1)
    return None


def wait_for_core_form_frame(context: BrowserContext, timeout: float = 12.0) -> Frame | None:
    """等待『核心能力』表單載入完成並回傳其 Frame。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        for pg in list(context.pages):
            if pg.is_closed():
                continue
            for frame in pg.frames:
                try:
                    if frame.locator('a[onclick*="go("]').count() > 0:
                        continue
                    if frame.locator("select").count() > 0:
                        has_submit = (
                            frame.locator('input[type="submit"], input[type="button"], button').count() > 0
                        )
                        if has_submit:
                            return frame
                except Exception:
                    continue
        time.sleep(0.1)
    return None


def dismiss_list_modal(list_frame: Frame) -> None:
    """關閉列表頁每次載入時自動跳出的提示 Modal，避免遮擋點擊。"""
    try:
        list_frame.evaluate(
            r"""() => {
              const btn = document.querySelector('#myModal button[data-bs-dismiss="modal"], .modal.show button[data-bs-dismiss="modal"]');
              if (btn) btn.click();
              document.querySelectorAll('#myModal, .modal.show, .modal-backdrop').forEach(el => el.remove());
              document.body.classList.remove('modal-open');
              document.body.style.overflow = '';
            }"""
        )
    except Exception:
        pass


def fill_and_submit_core_frame(frame: Frame, min_score: int, max_score: int) -> str:
    """在核心能力表單內隨機填寫下拉選單，並點擊送出。"""
    lo, hi = min(min_score, max_score), max(min_score, max_score)
    result: dict[str, Any] = frame.evaluate(
        r"""({ lo, hi }) => {
          const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
          const parseScore = (opt) => {
            const v = clean(opt.value);
            if (/^[1-5]$/.test(v)) return Number(v);
            const m = clean(opt.text).match(/(?:^|[^\d])([1-5])(?:[^\d]|$)/);
            return m ? Number(m[1]) : null;
          };

          const scores = [];
          const selects = Array.from(document.querySelectorAll("select")).filter((s) => !s.disabled);
          for (const sel of selects) {
            const opts = Array.from(sel.options).filter(
              (o) => !o.disabled && o.value !== "" && !clean(o.text).includes("請選擇")
            );
            if (opts.length === 0) continue;
            const inRange = opts.filter((o) => {
              const sc = parseScore(o);
              return sc !== null && sc >= lo && sc <= hi;
            });
            const pool = inRange.length > 0 ? inRange : opts;
            const chosen = pool[Math.floor(Math.random() * pool.length)];
            sel.value = chosen.value;
            sel.dispatchEvent(new Event("input", { bubbles: true }));
            sel.dispatchEvent(new Event("change", { bubbles: true }));
            const sc = parseScore(chosen);
            scores.push(sc !== null ? sc : clean(chosen.text));
          }
          return { count: scores.length, scores };
        }""",
        {"lo": lo, "hi": hi},
    )

    submit_loc = frame.locator(
        'input[type="submit"], input[type="button"], button'
    ).filter(has_text=re.compile(r"(完成送出|確認送出|送出|儲存|存檔|提交)"))

    clicked = False
    try:
        if submit_loc.count() > 0:
            submit_loc.first.click(timeout=5000)
            clicked = True
    except Exception:
        pass

    if not clicked:
        frame.evaluate(
            r"""() => {
              const clean = (s) => (s || "").replace(/\s+/g, " ").trim();
              const btns = Array.from(document.querySelectorAll('input[type="submit"], input[type="button"], button'));
              const btn =
                btns.find((b) => /(完成送出|確認送出|送出|儲存|存檔|提交)/.test(clean(b.value || b.innerText))) ||
                btns.find((b) => b.type === "submit");
              if (btn) btn.click();
              else {
                const form = document.querySelector("form");
                if (form) form.submit();
              }
            }"""
        )

    deadline = time.time() + 6.0
    while time.time() < deadline:
        try:
            if frame.is_detached() or frame.locator("select").count() == 0:
                break
        except Exception:
            break
        time.sleep(0.15)

    return f"下拉{result['count']}題 {result['scores']}"


def ensure_back_to_list(
    context: BrowserContext,
    root_list_frame: Frame,
    list_url: str,
    timeout: float = 6.0,
) -> tuple[Page, Frame] | tuple[None, None]:
    """確保回到課程列表頁。"""
    deadline = time.time() + 1.5
    while time.time() < deadline:
        pg, lf = find_list_frame(context)
        if pg and lf:
            dismiss_list_modal(lf)
            return pg, lf
        time.sleep(0.1)

    try:
        root_list_frame.goto(list_url, wait_until="domcontentloaded", timeout=10000)
    except Exception:
        for pg in list(context.pages):
            if not pg.is_closed():
                pg.goto(list_url, wait_until="domcontentloaded", timeout=10000)
                break

    deadline = time.time() + timeout
    while time.time() < deadline:
        pg, lf = find_list_frame(context)
        if pg and lf:
            dismiss_list_modal(lf)
            return pg, lf
        time.sleep(0.1)
    return None, None


def wait_user_confirm_in_browser(
    ui_frame: Frame,
    course_count: int,
    core_count: int,
    has_preview: bool,
    cfg: Config,
) -> UserAction:
    """在問卷頁框內顯示浮動控制條，等使用者確認內容並點擊執行。"""
    ui_frame.evaluate(
        r"""({ courseCount, coreCount, hasPreview, defMin, defMax }) => {
          const old = document.getElementById("pw_survey_bar");
          if (old) old.remove();
          window.__pwUserAction = null;

          const opts = (sel) =>
            [1, 2, 3, 4, 5]
              .map((n) => `<option value="${n}" ${n === sel ? "selected" : ""}>${n}</option>`)
              .join("");

          const bar = document.createElement("div");
          bar.id = "pw_survey_bar";
          bar.style.cssText = [
            "position:fixed", "top:12px", "right:16px", "z-index:2147483647",
            "background:#0f172a", "color:#f8fafc", "padding:10px 14px",
            "border-radius:10px", "box-shadow:0 10px 30px rgba(0,0,0,0.45)",
            "border:2px solid #22c55e", "display:flex", "flex-direction:column",
            "gap:6px", "font-family:system-ui,'Microsoft JhengHei',sans-serif", "font-size:13px"
          ].join(";");

          bar.innerHTML = `
            <div style="display:flex;align-items:center;gap:10px;">
              ${
                courseCount > 0
                  ? `<label style="display:flex;align-items:center;gap:4px;cursor:pointer;">
                       <input type="checkbox" id="pw_do_course" checked />
                       期末教學意見 (${courseCount})
                     </label>`
                  : ""
              }
              ${
                coreCount > 0
                  ? `<label style="display:flex;align-items:center;gap:4px;cursor:pointer;">
                       <input type="checkbox" id="pw_do_core" checked />
                       核心能力 (${coreCount}) 隨機
                       <select id="pw_core_min" style="color:#0f172a;">${opts(defMin)}</select>
                       ~
                       <select id="pw_core_max" style="color:#0f172a;">${opts(defMax)}</select>
                     </label>`
                  : ""
              }
              <button id="__pw_go__" style="background:#22c55e;color:#052e16;border:none;border-radius:7px;padding:6px 14px;font-weight:700;cursor:pointer;">
                ⚡ ${hasPreview ? "確認樣板並依序送出" : "依序自動填寫送出"}
              </button>
            </div>
            <div style="font-size:11px;color:#94a3b8;text-align:right;">
              點擊送出即代表您已確認填答內容符合不當言詞與相關責任規範
            </div>
          `;

          document.body.appendChild(bar);
          bar.querySelector("#__pw_go__").onclick = () => {
            window.__pwUserAction = {
              doCourse: Boolean(bar.querySelector("#pw_do_course")?.checked),
              doCore: Boolean(bar.querySelector("#pw_do_core")?.checked),
              coreMin: Number(bar.querySelector("#pw_core_min")?.value || defMin),
              coreMax: Number(bar.querySelector("#pw_core_max")?.value || defMax),
            };
            bar.remove();
          };
        }""",
        {
            "courseCount": course_count,
            "coreCount": core_count,
            "hasPreview": has_preview,
            "defMin": cfg["core_score_min"],
            "defMax": cfg["core_score_max"],
        },
    )

    log("👉 請在問卷畫面右上角確認內容後，點擊綠色按鈕開始執行...")
    while True:
        action = ui_frame.evaluate("() => window.__pwUserAction")
        if action:
            return cast(UserAction, action)
        time.sleep(0.15)


def main() -> None:
    cfg = load_config()
    js_helpers = load_js_helpers()
    entry_url = cfg.get("entry_url", "").strip()
    if not entry_url:
        entry_url = input("請貼上學校單一入口 (SSO) 或問卷系統網址：").strip()
    if not entry_url.startswith("http"):
        entry_url = "https://" + entry_url

    log("🔄 正在啟動瀏覽器，請稍候...")
    with sync_playwright() as p:
        browser = launch_browser(p)
        context = browser.new_context(viewport={"width": 1280, "height": 860})

        def attach_dialog_handler(pg: Page) -> None:
            def on_dialog(dialog: Dialog) -> None:
                log(f"  💬 自動確認彈窗：{dialog.message}")
                try:
                    dialog.accept()
                except Exception:
                    pass

            pg.on("dialog", on_dialog)

        context.on("page", attach_dialog_handler)
        page = context.new_page()
        attach_dialog_handler(page)

        log(f"🚀 已開啟瀏覽器，正在前往 {entry_url} ...")
        page.goto(entry_url, wait_until="domcontentloaded")
        log("👉 請在瀏覽器中完成登入，並手動導覽至【教學意見調查】課程列表頁。")

        list_frame: Frame | None = None
        last_status_time = 0.0
        while list_frame is None:
            _, list_frame = find_list_frame(context)
            if list_frame is None:
                now = time.time()
                if now - last_status_time >= 4.0:
                    last_status_time = now
                    page_count = len([pg for pg in context.pages if not pg.is_closed()])
                    frame_count = sum(len(pg.frames) for pg in context.pages if not pg.is_closed())
                    log(f"⏳ 等待偵測課程列表頁...（目前開啟 {page_count} 個分頁 / {frame_count} 個頁框）")
                time.sleep(0.3)

        dismiss_list_modal(list_frame)
        root_list_frame = list_frame
        list_url = list_frame.url
        tasks = scan_unfilled_tasks(list_frame)
        course_tasks = [t for t in tasks if t["type"] == "course"]
        core_tasks = [t for t in tasks if t["type"] == "core"]

        if not tasks:
            log("🎉 目前沒有任何未填寫的問卷。")
            input("按 Enter 關閉瀏覽器...")
            browser.close()
            return

        log(f"\n✅ 偵測到課程列表！未填寫：期末教學意見 {len(course_tasks)} 份｜核心能力 {len(core_tasks)} 份")
        course_template: Any = None
        first_course_frame: Frame | None = None

        if course_tasks:
            first_task = course_tasks[0]
            log(f"📝 正在開啟第 1 份期末教學意見作為預覽樣板：{first_task['course']}（{first_task['teacher']}）...")
            list_frame.evaluate(
                "({ type, token }) => go(type, token)",
                {"type": first_task["type"], "token": first_task["token"]},
            )
            first_course_frame = wait_for_course_form_frame(context)
            if first_course_frame:
                first_course_frame.evaluate(js_helpers)
                first_course_frame.evaluate(
                    "({ radioIndex, commentText }) => window.__surveyPrefillDefault({ radioIndex, commentText })",
                    {
                        "radioIndex": cfg["default_radio_index"],
                        "commentText": cfg["default_comment_text"],
                    },
                )

        ui_frame = first_course_frame or list_frame
        action = wait_user_confirm_in_browser(
            ui_frame,
            course_count=len(course_tasks),
            core_count=len(core_tasks),
            has_preview=first_course_frame is not None,
            cfg=cfg,
        )

        # 處理所有「期末教學意見」
        if action["doCourse"] and course_tasks:
            if first_course_frame:
                first_course_frame.evaluate(js_helpers)
                course_template = first_course_frame.evaluate("() => window.__surveyCaptureTemplate()")
                log(f"\n📤 [期末教學意見] 送出第 1 份樣板：{course_tasks[0]['course']} ...")
                first_course_frame.evaluate("() => window.__surveyClickSubmit()")
                human_delay(cfg)
                _, list_frame = ensure_back_to_list(context, root_list_frame, list_url)
            else:
                _, list_frame = ensure_back_to_list(context, root_list_frame, list_url)

            tried_courses: set[str] = {course_tasks[0]["key"]} if first_course_frame else set()
            while list_frame:
                dismiss_list_modal(list_frame)
                remaining = [
                    t for t in scan_unfilled_tasks(list_frame)
                    if t["type"] == "course" and t["key"] not in tried_courses
                ]
                if not remaining:
                    break
                task = remaining[0]
                tried_courses.add(task["key"])
                log(f"⏳ [期末教學意見] 填寫中：{task['course']}（{task['teacher']}）...")
                list_frame.evaluate(
                    "({ type, token }) => go(type, token)",
                    {"type": task["type"], "token": task["token"]},
                )
                cf = wait_for_course_form_frame(context)
                if not cf:
                    log(f"  ⚠️ 找不到表單，跳過：{task['course']}")
                    _, list_frame = ensure_back_to_list(context, root_list_frame, list_url)
                    continue
                cf.evaluate(js_helpers)
                if course_template:
                    stat = cf.evaluate("(tpl) => window.__surveyApplyTemplate(tpl)", course_template)
                else:
                    cf.evaluate(
                        "({ radioIndex, commentText }) => window.__surveyPrefillDefault({ radioIndex, commentText })",
                        {
                            "radioIndex": cfg["default_radio_index"],
                            "commentText": cfg["default_comment_text"],
                        },
                    )
                    stat = "預設值"
                cf.evaluate("() => window.__surveyClickSubmit()")
                log(f"  ✅ 已送出：{task['course']} ({stat})")
                human_delay(cfg)
                _, list_frame = ensure_back_to_list(context, root_list_frame, list_url)
        else:
            _, list_frame = ensure_back_to_list(context, root_list_frame, list_url)

        # 處理所有「核心能力」
        if action["doCore"]:
            c_min, c_max = action["coreMin"], action["coreMax"]
            log(f"\n🎯 開始填寫「核心能力」（隨機分數範圍：{min(c_min, c_max)} ~ {max(c_min, c_max)}）...")
            tried_cores: set[str] = set()
            while list_frame:
                dismiss_list_modal(list_frame)
                remaining_cores = [
                    t for t in scan_unfilled_tasks(list_frame)
                    if t["type"] == "core" and t["key"] not in tried_cores
                ]
                if not remaining_cores:
                    break
                task = remaining_cores[0]
                tried_cores.add(task["key"])
                log(f"⏳ [核心能力] 載入中：{task['course']}（{task['teacher']}）...")
                list_frame.evaluate(
                    "({ type, token }) => go(type, token)",
                    {"type": task["type"], "token": task["token"]},
                )
                core_frame = wait_for_core_form_frame(context)
                if not core_frame:
                    log(f"  ⚠️ 等待核心能力表單逾時，跳過：{task['course']}")
                    _, list_frame = ensure_back_to_list(context, root_list_frame, list_url)
                    continue
                stat = fill_and_submit_core_frame(core_frame, c_min, c_max)
                log(f"  ✅ 已送出：{task['course']} ({stat})")
                human_delay(cfg)
                _, list_frame = ensure_back_to_list(context, root_list_frame, list_url)

        log("\n🎉 全部任務執行完畢！請在瀏覽器中確認所有項目皆已顯示「已填」。")
        input("確認無誤後，按 Enter 關閉瀏覽器...")
        browser.close()


if __name__ == "__main__":
    main()