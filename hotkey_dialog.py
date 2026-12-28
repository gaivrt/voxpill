"""Keyboard capture dialog. Its temporary hook prevents captured app shortcuts."""

import ctypes
import sys
from ctypes import wintypes
import queue
import tkinter as tk
from tkinter import ttk, messagebox

from hotkey import HotkeyCapture, encode_hotkey, hotkey_label, parse_hotkey
from settings_ui import MUTED, label, save_controls, settings_window


def show_hotkey_dialog(current, save, stop_flag, *, smoke=False):
    if sys.platform == "darwin":
        from mac_hotkey import show_dialog
        return show_dialog(current, save, stop_flag, smoke=smoke)
    if sys.platform != "win32":
        return show_portable_dialog(current, save, stop_flag, smoke=smoke)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)

    class KeyboardEvent(ctypes.Structure):
        _fields_ = [("vkCode", wintypes.DWORD), ("scanCode", wintypes.DWORD),
                    ("flags", wintypes.DWORD), ("time", wintypes.DWORD),
                    ("extra", ctypes.c_size_t)]

    user32.SetWindowsHookExW.argtypes = (ctypes.c_int, callback_type, wintypes.HINSTANCE, wintypes.DWORD)
    user32.SetWindowsHookExW.restype = wintypes.HANDLE
    user32.CallNextHookEx.argtypes = (wintypes.HANDLE, ctypes.c_int, wintypes.WPARAM, wintypes.LPARAM)
    user32.CallNextHookEx.restype = ctypes.c_ssize_t
    user32.UnhookWindowsHookEx.argtypes = (wintypes.HANDLE,)
    kernel32.GetModuleHandleW.argtypes = (wintypes.LPCWSTR,)
    kernel32.GetModuleHandleW.restype = wintypes.HMODULE

    root = tk.Tk()
    frame, buttons = settings_window(root, "语音快捷键", "按住快捷键说话，松开后将文字输入到光标处。")
    root.resizable(False, False)
    root.attributes("-topmost", True)
    current_label = hotkey_label(current)
    display = ttk.Label(frame, text=current_label, style="Capture.TLabel",
                        wraplength="260p", justify="center")
    display.pack(pady=("10p", "8p"))
    status = label(frame, "", 10, color=MUTED, wraplength="280p")
    status.configure(justify="center")
    status.pack(pady=(0, "8p"))

    events = queue.SimpleQueue()
    capture = HotkeyCapture()
    candidate = None
    armed = False
    hook = None

    @callback_type
    def on_key(code, message, data):
        if code >= 0 and armed and not smoke:
            event = ctypes.cast(data, ctypes.POINTER(KeyboardEvent)).contents
            if not event.flags & 0x10 and message in (0x100, 0x104, 0x101, 0x105):
                vk = event.vkCode
                if vk == 0x10:
                    vk = 0xA1 if event.scanCode == 0x36 else 0xA0
                elif vk in (0x11, 0x12):
                    vk = (0xA2 if vk == 0x11 else 0xA4) + bool(event.flags & 1)
                events.put((vk, message in (0x100, 0x104)))
                return 1
        return user32.CallNextHookEx(None, code, message, data)

    def record():
        nonlocal armed, capture
        capture = HotkeyCapture()
        armed = True
        primary.configure(text="录入中…", state="disabled")
        retry.pack_forget()
        restore.pack_forget()
        display.configure(text="请按下新快捷键")
        status.configure(text="支持单键或组合键，松开后完成录入")

    def select(key):
        nonlocal candidate, armed
        armed = False
        candidate = key if set(parse_hotkey(key)) != set(parse_hotkey(current)) else None
        display.configure(text=hotkey_label(candidate) if candidate else current_label)
        retry.pack_forget()
        restore.pack_forget()
        if candidate:
            status.configure(text=f"保存后    {current_label}  →  {hotkey_label(key)}")
            retry.pack(side="left")
            primary.configure(text="保存", state="normal", command=commit)
        else:
            status.configure(text="当前快捷键（默认）" if current == "ctrl_r" else "当前快捷键")
            if current != "ctrl_r":
                restore.pack(side="left")
            primary.configure(text="更改快捷键", state="normal", command=record)

    def commit():
        if candidate:
            try:
                save(candidate)
            except Exception as exc:
                messagebox.showerror("无法保存快捷键", str(exc), parent=root)
                return
            root.destroy()

    def tick():
        if stop_flag.is_set():
            root.destroy()
            return
        while not events.empty():
            vk, down = events.get()
            if not armed or (down and vk in capture.held):
                continue
            result = capture.feed(vk, down)
            if result:
                select(result)
            elif down:
                display.configure(text=hotkey_label(encode_hotkey(capture.chord)))
                status.configure(text="松开所有按键完成录入")
        root.after(20, tick)

    retry = ttk.Button(buttons, text="重新录入", style="Link.TButton", command=record)
    restore = ttk.Button(buttons, text="恢复右 Ctrl", style="Link.TButton",
                         command=lambda: select("ctrl_r"))
    primary = save_controls(buttons, commit)
    select(current)

    def stop_recording(event):
        if event.widget == root and armed:
            select(candidate or current)

    root.bind("<FocusOut>", stop_recording)
    root.update_idletasks()
    root.minsize(max(root.winfo_pixels("322p"), root.winfo_reqwidth()), root.winfo_reqheight())
    try:
        hook = user32.SetWindowsHookExW(13, on_key, kernel32.GetModuleHandleW(None), 0)
        if not hook:
            raise ctypes.WinError(ctypes.get_last_error())
        if smoke:
            # Exercise Tcl/Tk, native hook installation, controls and save path
            # in frozen builds without intercepting the user's keyboard.
            root.after(50, restore.invoke)
            root.after(100, commit)
        else:
            root.deiconify()
            root.after(20, tick)
        root.mainloop()
    finally:
        if hook:
            user32.UnhookWindowsHookEx(hook)
        try:
            root.destroy()
        except tk.TclError:
            pass


def show_portable_dialog(current, save, stop_flag, *, smoke=False):
    """Edit portable key names without installing a global capture hook."""
    from desktop_unix import validate_hotkey
    root = tk.Tk()
    root.title("VoxPill · 快捷键")
    root.resizable(False, False)
    frame = ttk.Frame(root, padding=24)
    frame.pack()
    ttk.Label(frame, text="输入快捷键，例如 ctrl_r、f8、ctrl_l+shift_l+space").pack()
    value = tk.StringVar(value=current)
    ttk.Entry(frame, textvariable=value, width=40).pack(pady=12)

    def commit():
        try:
            name = value.get().strip().lower()
            validate_hotkey(name)
            save(name)
        except Exception as exc:
            messagebox.showerror("无法保存快捷键", str(exc), parent=root)
            return
        root.destroy()

    def tick():
        if stop_flag.is_set():
            root.destroy()
        else:
            root.after(100, tick)

    ttk.Button(frame, text="保存", command=commit).pack(side="right")
    ttk.Button(frame, text="取消", command=root.destroy).pack(side="left")
    if smoke:
        root.withdraw()
        root.after(100, commit)
    root.after(100, tick)
    root.mainloop()
