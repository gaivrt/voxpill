"""Tray editor for the local X-ASR hotword list."""

from pathlib import Path
import tkinter as tk
from tkinter import font, messagebox, ttk

from hotwords import save_hotwords


def show_hotword_dialog(path: Path, tokens: Path, *, smoke=False) -> bool:
    root = tk.Tk()
    root.withdraw()
    root.title("VoxPill · 设置识别热词")
    frame = ttk.Frame(root, padding=20)
    frame.pack(fill="both", expand=True)
    heading = font.nametofont("TkDefaultFont").copy()
    heading.configure(size=14, weight="bold")
    ttk.Label(frame, text="识别热词", font=heading).pack(anchor="w")
    ttk.Label(frame, text="每行一个词或短语，可粘贴多行。单独写热词可提高识别概率。").pack(anchor="w", pady=(6, 2))
    ttk.Label(frame, text="可选纠错写法    正确词 = 错写一, 错写二").pack(anchor="w", pady=(6, 2))
    ttk.Label(frame, text="例如「陈雨馨 = 陈雨欣」。错写加双引号后，仅在单独说时纠正。").pack(anchor="w", pady=(0, 12))
    box = ttk.Frame(frame)
    box.pack(fill="both", expand=True)
    editor = tk.Text(box, width=46, height=10, font="TkTextFont", wrap="word",
                     padx=10, pady=8, spacing3=3, undo=True)
    scroll = ttk.Scrollbar(box, command=editor.yview)
    editor.configure(yscrollcommand=scroll.set)
    scroll.pack(side="right", fill="y")
    editor.pack(fill="both", expand=True)
    try:
        original = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        original = ""
    except (OSError, UnicodeError) as exc:
        messagebox.showerror("无法读取热词", str(exc), parent=root)
        root.destroy()
        return False
    editor.insert("1.0", original.rstrip("\n"))
    editor.edit_reset()
    ttk.Label(frame, text="启用热词后识别会稍慢。清空并保存可恢复默认速度。").pack(anchor="w", pady=(10, 16))
    buttons = ttk.Frame(frame)
    buttons.pack(fill="x")
    saved = False

    def commit(event=None):
        nonlocal saved
        try:
            save_hotwords(path, editor.get("1.0", "end-1c"), tokens)
        except (OSError, ValueError) as exc:
            if smoke:
                root.destroy()
                return
            messagebox.showerror("无法保存热词", str(exc), parent=root)
            editor.focus_set()
            return "break"
        saved = True
        root.destroy()
        return "break"

    def select_all(event):
        editor.tag_add("sel", "1.0", "end-1c")
        return "break"

    ttk.Button(buttons, text="保存", command=commit, default="active").pack(side="right")
    ttk.Button(buttons, text="取消", command=root.destroy).pack(side="right", padx=8)
    root.bind("<Escape>", lambda event: root.destroy())
    editor.bind("<Control-a>", select_all)
    editor.bind("<Control-Return>", commit)
    root.update_idletasks()
    root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())
    if smoke:
        editor.insert("end", "陈雨馨\nVoxPill")
        root.after(50, commit)
    else:
        root.deiconify()
        root.lift()
        editor.focus_set()
    root.mainloop()
    return saved
