#!/usr/bin/env python3
"""VoxPill — 全局伪流式语音输入：按住右 Ctrl 预览，松开提交 final。

PC 麦克风 → static X-ASR accumulated-audio previews + final → 文本注入。常驻进程，开机自启，
托盘图标可右键退出。脱胎自 Buddy 的 companion，完全不依赖硬件 / 串口 / BLE。

热键用 GetAsyncKeyState **轮询真实物理键态**（而非监听键盘事件），所以天生免疫
"按住时焦点被抢走、keyup 事件丢失导致录音卡死"的 stuck-key 问题——物理松开必停。

线程：
  - 主线程：托盘图标消息循环（pystray.Icon.run，Windows 要求跑在主线程）
  - 轮询线程：每 20ms 读热键物理状态，按下沿开录音、松开沿把成段 PCM 入队
  - 采集线程：把 chunk queue 追加到有界 PCM buffer
  - 预览线程：定时把累积 PCM 交给 static X-ASR，结果发给 no-focus overlay
  - 消费线程：用同一 static X-ASR 识别完整 final → 注入 → overlay 退场
  - PortAudio 回调线程：只复制 PCM chunk 并入队
  缺 pystray/pillow 时退化为：主线程消费 + Ctrl+C 退出。

    uv run python -u main.py
"""
import sys

# GUI helpers own their process main thread and never load ASR or start a tray.
if __name__ == "__main__" and len(sys.argv) > 1 and sys.argv[1] in {"--overlay-worker", "--smoke-overlay", "--smoke-overlay-client"}:
    from overlay_unix import run_worker
    if sys.argv[1] == "--smoke-overlay-client":
        import time
        from overlay_unix import LiquidGlassOverlay
        client = LiquidGlassOverlay(theme="dark")
        client.show(1)
        client.partial(1, "跨进程字幕 IPC smoke test")
        time.sleep(0.3)
        client.finalizing(1, "字幕完成")
        client.committed(1, "字幕完成")
        client.close()
        assert client._process.returncode == 0
    elif sys.argv[1] == "--smoke-overlay":
        run_worker(sys.argv[3] if len(sys.argv) > 3 else "dark", sys.argv[2])
    else:
        run_worker(sys.argv[2])
    raise SystemExit(0)

from array import array
from dataclasses import dataclass, field
import itertools
import math
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path

import sounddevice as sd

import inject
from hotkey import HotkeyGate, HotkeySelection, parse_hotkey, hotkey_label, save_hotkey
from hotkey_dialog import show_hotkey_dialog
from hotwords import load_hotwords
from asr import (
    BoundedPcmBuffer,
    OfflineAsr,
    RecognitionConfig,
    SR,
    has_acoustic_activity,
    run_pseudo_streaming_preview,
)
from process_qos import enable_high_qos
if sys.platform == "win32":
    from overlay import LiquidGlassOverlay
else:
    from overlay_unix import LiquidGlassOverlay



def packaged_activity_smoke() -> bool:
    """Exercise the frozen WebRTC wrapper and native extension without a mic."""
    config = RecognitionConfig()
    silence = bytes(SR * 2)
    voiced = array(
        "h",
        (
            int(
                260
                * (
                    math.sin(2 * math.pi * 220 * index / SR)
                    + 0.45 * math.sin(2 * math.pi * 440 * index / SR)
                    + 0.2 * math.sin(2 * math.pi * 660 * index / SR)
                )
                / 1.65
            )
            for index in range(SR)
        ),
    ).tobytes()
    return not has_acoustic_activity(silence, config) and has_acoustic_activity(
        voiced, config
    )

try:
    import tomllib
except ModuleNotFoundError:               # Python < 3.11
    tomllib = None

try:
    import pystray
    import tray
    TRAY_OK = pystray.Icon.HAS_MENU
except Exception:                         # 缺 pystray/pillow → 退化到 Ctrl+C 模式
    TRAY_OK = False

if sys.stdout is not None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app_paths import RESOURCE_DIR, CONFIG_PATH, DATA_DIR, HOTWORDS_PATH

TOKENS_PATH = RESOURCE_DIR / "models" / "asr" / "tokens.txt"
if sys.platform == "win32":
    from desktop_windows import key_down, foreground_target, activate_target
else:
    from desktop_unix import key_down, foreground_target, activate_target
    from desktop_unix import validate_hotkey as parse_hotkey

# 按键名 → Windows Virtual-Key Code。按住该键录音，松开转写。
# 0xA2/0xA3 区分左右 Ctrl；0x11 是任意 Ctrl。
POLL_S = 0.02   # 物理键态轮询间隔（s）；20ms 的按下→录音延迟无感
VK_LBUTTON = 0x01
HOTKEY_STABLE_S = 0.06
MOUSE_GUARD_S = 0.12

_logfile = None


@dataclass
class DecodeJob:
    session_id: int
    target_hwnd: object
    pcm_buffer: BoundedPcmBuffer
    chunks: queue.SimpleQueue = field(default_factory=queue.SimpleQueue)
    capture_done: threading.Event = field(default_factory=threading.Event)
    recording_done: threading.Event = field(default_factory=threading.Event)
    preview_lock: threading.Lock = field(default_factory=threading.Lock)
    error: BaseException | None = None


def say(*a):
    msg = " ".join(str(x) for x in a)
    if sys.stdout is not None:
        print(msg, flush=True)
    if _logfile is not None:          # 无框(vbs)模式下日志落文件，出问题能查
        try:
            _logfile.write(time.strftime("%H:%M:%S ") + msg + "\n")
            _logfile.flush()
        except Exception:
            pass


def load_config():
    if tomllib is None:
        return {}
    path = CONFIG_PATH if CONFIG_PATH.exists() else RESOURCE_DIR / "config.toml"
    if not path.exists():
        return {}
    with open(path, "rb") as f:
        return tomllib.load(f)


def parse_device(d):
    if d is None or d == "":
        return None
    try:
        return int(d)
    except (ValueError, TypeError):
        return d


def main():
    global _logfile
    if sys.platform != "win32":
        from desktop_unix import check_desktop
        check_desktop()
    try:    # 每次启动覆盖：日志只留本次运行，足够排查无框模式的问题
        _logfile = open(DATA_DIR / "voxpill.log", "w", encoding="utf-8")
    except Exception:
        _logfile = None

    cfg = load_config()
    hk, bh, au = cfg.get("hotkey", {}), cfg.get("behavior", {}), cfg.get("audio", {})
    ov = cfg.get("overlay", {})
    recognition_cfg = RecognitionConfig.from_mapping(cfg.get("recognition", {}))
    max_pcm_bytes = int(SR * 2 * recognition_cfg.max_audio_seconds)

    key_name = str(hk.get("key", "ctrl_r")).lower()
    try:
        hotkey_codes = parse_hotkey(key_name)
    except ValueError:
        say(f"[config] 不认识的 key='{key_name}'，回退到 ctrl_r")
        key_name, hotkey_codes = "ctrl_r", parse_hotkey("ctrl_r")
    selection = HotkeySelection(key_name)
    hotkey_changes = queue.SimpleQueue()
    auto_enter = bool(bh.get("auto_enter", False))
    restore_clipboard = bool(bh.get("restore_clipboard", False))
    min_bytes = int(SR * 2 * float(bh.get("min_seconds", 0.3)))
    inject_method = str(bh.get("inject_method", "paste")).lower()
    device = parse_device(au.get("device"))

    enable_high_qos(say)
    glass = LiquidGlassOverlay(say, theme=str(ov.get("theme", "auto")).lower())
    try:
        hotwords = load_hotwords(HOTWORDS_PATH, TOKENS_PATH)
    except (OSError, ValueError) as exc:
        say(f"[settings] 无法读取热词，使用默认识别：{exc}")
        hotwords = ()
    asr = OfflineAsr(RESOURCE_DIR, say, hotwords=hotwords)
    if hotwords:
        say(f"[asr] 已启用 {len(hotwords)} 个热词")
    say(f"\n就绪 — 按住 {key_name} 说话，松开提交。\n")

    work = queue.Queue()
    st = {
        "stream": None,
        "icon": None,
        "job": None,
        "icon_active": False,
        "icon_dark": None,
    }
    stop_flag = threading.Event()
    cleanup_started = threading.Event()
    settings_open = threading.Event()
    session_ids = itertools.count(1)
    workers: set[threading.Thread] = set()
    workers_lock = threading.Lock()

    def launch_worker(target, *, name, args=()):
        def run():
            try:
                target(*args)
            finally:
                with workers_lock:
                    workers.discard(threading.current_thread())

        thread = threading.Thread(target=run, name=name, daemon=True)
        with workers_lock:
            workers.add(thread)
        thread.start()
        return thread

    def set_icon(active=None, *, force=False):
        state_changed = active is not None and bool(active) != st["icon_active"]
        if active is not None:
            st["icon_active"] = bool(active)
        if not TRAY_OK:
            return
        dark = tray.system_prefers_dark()
        ic = st["icon"]
        if ic is not None and (force or state_changed or dark != st["icon_dark"]):
            try:
                ic.icon = tray.make_image(st["icon_active"], dark=dark)
                st["icon_dark"] = dark
            except Exception:
                pass

    def audio_cb(indata, n, t, status):
        del n, t
        if status:
            say(f"[audio] {status}")
        job = st["job"]
        if job is not None:
            pcm = indata.copy().tobytes()
            job.chunks.put(pcm)

    def capture_job(job):
        try:
            while True:
                pcm = job.chunks.get()
                if pcm is None:
                    break
                job.pcm_buffer.append(pcm)
        except BaseException as exc:
            job.error = exc
        finally:
            job.capture_done.set()

    def preview_job(job):
        def publish_preview(text):
            if stop_flag.is_set():
                return
            duration = job.pcm_buffer.total_bytes / (SR * 2)
            say(f"[asr] preview ready ({duration:.1f}s captured)")
            glass.partial(job.session_id, text)

        def log_preview_timing(timing):
            duration = job.pcm_buffer.total_bytes / (SR * 2)
            say(
                "[perf] preview "
                f"audio={duration:.1f}s gate={timing.gate_seconds:.3f}s "
                f"decode={timing.decode_seconds:.3f}s "
                f"total={timing.total_seconds:.3f}s"
            )

        run_pseudo_streaming_preview(
            asr,
            job.pcm_buffer,
            job.recording_done,
            recognition_cfg,
            publish_preview,
            say,
            job.preview_lock,
            log_preview_timing,
        )

    def start_rec():
        session_id = next(session_ids)
        job = DecodeJob(
            session_id,
            foreground_target(),
            BoundedPcmBuffer(max_pcm_bytes),
        )
        st["job"] = job
        glass.show(session_id)
        try:
            stream = sd.InputStream(
                samplerate=SR, channels=1, dtype="int16",
                device=device, callback=audio_cb
            )
            stream.start()
            st["stream"] = stream
            launch_worker(
                capture_job,
                args=(job,),
                name=f"voxpill-capture-{session_id}",
            )
            launch_worker(
                preview_job,
                args=(job,),
                name=f"voxpill-preview-{session_id}",
            )
            set_icon(True)
            say("● REC")
        except Exception:
            st["job"] = None
            glass.dismiss(session_id)
            raise

    def stop_rec():
        stream = st["stream"]
        job = st["job"]
        st["stream"] = None
        st["job"] = None
        set_icon(False)
        if job is not None:
            with job.preview_lock:
                job.recording_done.set()
        if stream is not None:
            try:
                stream.stop()      # 阻塞到回调结束，之后读 frames 无竞争
                stream.close()
            except Exception as e:  # USB 麦克风中途拔出等：别让轮询线程崩
                say(f"[audio] 关闭录音异常：{e}")
        if job is not None:
            job.chunks.put(None)
            glass.finalizing(job.session_id)
        return job

    def poll_loop():
        nonlocal hotkey_codes
        # 直接读物理键态：松开就一定停，免疫丢失的 keyup（stuck-key）。
        gate = HotkeyGate(HOTKEY_STABLE_S, MOUSE_GUARD_S)
        next_theme_check = 0.0
        wait_for_release = False
        while not stop_flag.is_set():
            checked_at = time.perf_counter()
            if checked_at >= next_theme_check:
                set_icon()
                next_theme_check = checked_at + 1.0
            while not hotkey_changes.empty():
                selection.pending = hotkey_changes.get()
            if selection.apply_pending(gate.recording, key_down):
                hotkey_codes = parse_hotkey(selection.key)
                gate.candidate_since = None
                say(f"[hotkey] 已切换为 {selection.key}")
                if st["icon"] is not None:
                    st["icon"].update_menu()
            left = key_down(VK_LBUTTON)
            if settings_open.is_set():
                wait_for_release = True
            elif wait_for_release and not any(key_down(vk) for vk in range(8, 255)):
                wait_for_release = False
            now = all(key_down(vk) for vk in hotkey_codes)
            if wait_for_release and not gate.recording:
                now = False
            action = gate.update(checked_at, now, left)
            if action == "start":
                try:
                    start_rec()
                except Exception as e:   # 麦克风被占用/无权限：别让轮询线程崩
                    gate.recording = False
                    say(f"[audio] 打不开麦克风：{e}")
            elif action == "stop":
                job = stop_rec()
                if job is not None:
                    work.put(job)
            time.sleep(POLL_S)

    def consume_loop():
        while not stop_flag.is_set():
            try:
                # 带 timeout：无 timeout 的 get 在 Windows 下吞掉 Ctrl+C，杀不掉进程
                job = work.get(timeout=0.5)
            except queue.Empty:
                continue
            try:
                job.capture_done.wait()
                dur = job.pcm_buffer.total_bytes / (SR * 2)
                if job.error is not None:
                    glass.dismiss(job.session_id)
                    raise job.error
                if job.pcm_buffer.total_bytes < min_bytes:
                    say(f"■ ({dur:.1f}s) 太短，忽略")
                    glass.dismiss(job.session_id)
                    continue
                if not job.pcm_buffer.eligible:
                    say("[audio] recording exceeded configured PCM limit; ignored")
                    glass.dismiss(job.session_id)
                    continue
                pcm = job.pcm_buffer.to_bytes()
                if not has_acoustic_activity(pcm, recognition_cfg):
                    say(f"■ ({dur:.1f}s) no speech; ignored")
                    glass.dismiss(job.session_id)
                    continue
                final_timing = []
                try:
                    text = asr.recognize(
                        pcm,
                        priority="final",
                        on_timing=final_timing.append,
                    ).strip()
                except Exception as exc:
                    say(
                        "[asr] final recognition failed: "
                        f"{type(exc).__name__}: {exc}"
                    )
                    text = ""
                if final_timing:
                    timing = final_timing[0]
                    say(
                        "[perf] final "
                        f"audio={dur:.1f}s gate={timing.gate_seconds:.3f}s "
                        f"decode={timing.decode_seconds:.3f}s "
                        f"total={timing.total_seconds:.3f}s"
                    )
                if text:
                    say(f"[asr] final ready ({dur:.1f}s audio)")
                    glass.finalizing(job.session_id, text)
                say(f'  → "{text}"')
                if text:
                    # 推理较慢时，用户可能已经按住热键开始下一句。等这次录音
                    # 松开后再注入，避免上一句在讲话过程中突然插入当前窗口。
                    while (settings_open.is_set() or any(key_down(vk) for vk in hotkey_codes)) and not stop_flag.wait(POLL_S):
                        pass
                    if stop_flag.is_set():
                        glass.dismiss(job.session_id)
                        continue
                    if not activate_target(job.target_hwnd):
                        glass.dismiss(job.session_id)
                        raise RuntimeError("录音开始时的目标窗口已失效或无法恢复焦点")
                    if inject_method == "unicode":
                        inject.type_unicode(text)
                    else:
                        inject.paste_text(text, restore_clipboard=restore_clipboard)
                    if auto_enter:
                        inject.press_enter()
                    glass.committed(job.session_id, text)
                else:
                    glass.dismiss(job.session_id)
            except Exception as e:
                # 单次音频、模型或剪贴板异常不能杀掉常驻消费线程；否则后续
                # 录音只会不断排队，表面上就像 VoxPill 永久“卡住”。
                say(f"[worker] 本次转写/注入失败：{type(e).__name__}: {e}")
            finally:
                work.task_done()

    def cleanup():
        if cleanup_started.is_set():
            return
        cleanup_started.set()
        stop_flag.set()
        job = st["job"]
        st["job"] = None
        if job is not None:
            with job.preview_lock:
                job.recording_done.set()
        stream = st["stream"]             # 原子取，避免与 poll 线程 double-stop
        st["stream"] = None
        if stream is not None:            # 退出时还在录音 → 兜底停流
            try:
                stream.stop()
                stream.close()
            except Exception:
                pass
        if job is not None:
            job.chunks.put(None)
            glass.dismiss(job.session_id)
        current = threading.current_thread()
        with workers_lock:
            pending = list(workers)
        for worker in pending:
            if worker is not current:
                worker.join(timeout=2.0)
        glass.close()

    launch_worker(poll_loop, name="voxpill-hotkey-poll")

    if TRAY_OK:
        # 托盘图标占用主线程消息循环，消费循环挪到后台线程。
        launch_worker(consume_loop, name="voxpill-final-consumer")

        def on_quit(icon, item):
            say("退出。")
            cleanup()
            icon.stop()

        def open_settings(option):
            if settings_open.is_set():
                return
            settings_open.set()

            def run_settings():
                nonlocal hotwords
                try:
                    command = [sys.executable]
                    if not getattr(sys, "frozen", False):
                        command.append(str(Path(__file__).resolve()))
                    command.append(option)
                    if option == "--configure-hotkey":
                        command.append(selection.key)
                    # Tk owns the child process main thread; its interpreter
                    # must never be garbage-collected by an audio/poll worker.
                    with subprocess.Popen(command, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as child:
                        while child.poll() is None:
                            if stop_flag.wait(0.1):
                                child.terminate()
                                child.wait()
                                return
                        if child.returncode == 2:
                            return
                        if child.returncode != 0:
                            raise RuntimeError(f"设置窗口退出码 {child.returncode}")
                        if option == "--configure-hotkey":
                            name = load_config().get("hotkey", {}).get("key", "ctrl_r")
                            parse_hotkey(name)
                            hotkey_changes.put(name)
                        else:
                            words = load_hotwords(HOTWORDS_PATH, TOKENS_PATH)
                            icon.title = "VoxPill · 正在应用热词…"
                            asr.set_hotwords(words)
                            hotwords = words
                            icon.update_menu()
                            message = f"已启用 {len(words)} 个热词" if words else "已恢复默认识别"
                            say(f"[asr] {message}")
                            if icon.HAS_NOTIFICATION:
                                icon.notify(message, "VoxPill")
                except Exception as exc:
                    say(f"[settings] 无法应用设置：{exc}")
                    if icon.HAS_NOTIFICATION:
                        icon.notify(str(exc), "VoxPill · 无法应用设置")
                finally:
                    settings_open.clear()
                    icon.title = tray.TOOLTIP

            launch_worker(run_settings, name="voxpill-settings")

        title = tray.TOOLTIP
        login_items = []
        if sys.platform == "darwin":
            from mac_desktop import login_enabled, set_login_enabled

            def toggle_login(icon, item):
                try:
                    set_login_enabled(not login_enabled())
                    icon.update_menu()
                except Exception as exc:
                    say(f"[startup] {exc}")
                    icon.notify(str(exc), "VoxPill")

            login_items.append(pystray.MenuItem("登录时启动", toggle_login, checked=lambda item: login_enabled()))
        menu = pystray.Menu(
            pystray.MenuItem(title, None, enabled=False),
            pystray.MenuItem(lambda item: f"当前快捷键：{hotkey_label(selection.key)}", None, enabled=False),
            pystray.MenuItem("设置快捷键…", lambda icon, item: open_settings("--configure-hotkey")),
            pystray.MenuItem(
                lambda item: f"设置识别热词（{len(hotwords)}）…" if hotwords else "设置识别热词…",
                lambda icon, item: open_settings("--configure-hotwords"),
            ),
            *login_items,
            pystray.MenuItem("退出", on_quit),
        )
        initial_dark = tray.system_prefers_dark()
        icon = pystray.Icon(
            "voxpill", tray.make_image(False, dark=initial_dark), title, menu
        )
        st["icon"] = icon
        st["icon_dark"] = initial_dark
        try:
            icon.run()          # 阻塞主线程直到 on_quit
        finally:
            cleanup()
    else:
        say("[tray] 托盘不可用（缺 pystray/pillow），Ctrl+C 退出。")
        try:
            consume_loop()      # 主线程跑，可被 Ctrl+C 打断
        except KeyboardInterrupt:
            say("\nstopped.")
        finally:
            cleanup()


if __name__ == "__main__":
    if sys.argv[1:] == ["--smoke-models"]:
        recognizer = OfflineAsr(RESOURCE_DIR, say)
        recognizer.recognize(bytes(SR * 2))
        raise SystemExit(0)
    if sys.argv[1:] == ["--smoke-desktop"]:
        if sys.platform == "darwin":
            import ApplicationServices
            ApplicationServices.AXIsProcessTrusted()
        key_down(0xA3)
        foreground_target()
        raise SystemExit(0)
    if sys.argv[1:] == ["--configure-hotwords"]:
        from hotword_dialog import show_hotword_dialog
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        raise SystemExit(0 if show_hotword_dialog(HOTWORDS_PATH, TOKENS_PATH) else 2)
    if sys.argv[1:] == ["--smoke-hotwords"]:
        import tempfile
        from hotword_dialog import show_hotword_dialog
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "hotwords.txt"
            if not show_hotword_dialog(path, TOKENS_PATH, smoke=True):
                raise SystemExit(1)
            words = load_hotwords(path, TOKENS_PATH)
            if words != ("陈雨馨", "VoxPill"):
                raise SystemExit(1)
            recognizer = OfflineAsr(RESOURCE_DIR, say, hotwords=words)
            recognizer.recognize(bytes(SR * 2))
        raise SystemExit(0)
    if len(sys.argv) == 3 and sys.argv[1] == "--configure-hotkey":
        from app_paths import initialize_config
        initialize_config()
        saved = []

        def save_dialog_key(name):
            save_hotkey(CONFIG_PATH, name)
            saved.append(name)

        show_hotkey_dialog(sys.argv[2], save_dialog_key, threading.Event())
        raise SystemExit(0 if saved else 2)
    if sys.argv[1:] == ["--smoke-hotkey-settings"]:
        saved = []
        initial = "f8" if sys.platform == "win32" else "ctrl_r"
        show_hotkey_dialog(initial, saved.append, threading.Event(), smoke=True)
        raise SystemExit(0 if saved == ["ctrl_r"] else 1)
    if sys.argv[1:] == ["--smoke-acoustic-gate"]:
        raise SystemExit(0 if packaged_activity_smoke() else 1)
    from app_paths import acquire_instance, initialize_config
    initialize_config()
    _instance_lock = acquire_instance()
    try:
        main()
    except Exception as exc:
        say(f"[startup] {type(exc).__name__}: {exc}")
        if sys.platform == "darwin":
            import AppKit
            alert = AppKit.NSAlert.alloc().init()
            alert.setMessageText_("VoxPill could not start")
            alert.setInformativeText_(str(exc))
            alert.runModal()
        raise
