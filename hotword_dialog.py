"""Tray editor for the local X-ASR hotword list."""

from pathlib import Path
import re
import tkinter as tk
from tkinter import messagebox, ttk

from hotwords import save_hotwords
from settings_ui import FAMILY, FIELD, INK, LINE, MUTED, PAPER, label, save_controls, settings_window


def show_hotword_dialog(path: Path, tokens: Path, *, smoke=False) -> bool:
    root = tk.Tk()
    frame, buttons = settings_window(root, "识别热词", "优先识别你添加的词，遇到指定的误写时自动纠正。")
    try:
        original = path.read_text(encoding="utf-8-sig")
    except FileNotFoundError:
        original = ""
    except (OSError, UnicodeError) as exc:
        messagebox.showerror("无法读取热词", str(exc), parent=root)
        root.destroy()
        return False

    box = ttk.Frame(frame, style="Editor.TFrame", padding=("10p", "7p"))
    box.pack(fill="both", expand=True)
    def columns(parent):
        group = tk.Frame(parent, bg=FIELD)
        group.pack(fill="x")
        group.columnconfigure(0, weight=2, uniform="fields")
        group.columnconfigure(1, weight=3, uniform="fields")
        group.columnconfigure(2, minsize="22p")
        return group

    head = columns(box)
    for col, title in enumerate(("正确写法", "常被识别成（选填）")):
        label(head, title, bold=True).grid(row=0, column=col, sticky="w", padx="5p", pady="7p")
    tk.Frame(box, height=1, bg=LINE).pack(fill="x")
    canvas = tk.Canvas(box, width="342p", height="151p", bg=FIELD, highlightthickness=0)
    canvas.pack(fill="both", expand=True)
    rows = tk.Frame(canvas, bg=FIELD)
    window = canvas.create_window(0, 0, window=rows, anchor="nw")
    canvas.bind("<Configure>", lambda e: canvas.itemconfigure(window, width=e.width))
    rows.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox(window)))
    style = ttk.Style(root)
    style.layout("List.Vertical.TScrollbar", [
        ("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
            ("Vertical.Scrollbar.thumb", {"sticky": "nswe"})]})])
    style.configure("List.Vertical.TScrollbar", width="5p", arrowsize=7, gripcount=0,
                    background=LINE, troughcolor=FIELD, bordercolor=FIELD,
                    lightcolor=LINE, darkcolor=LINE)
    scroll = ttk.Scrollbar(box, style="List.Vertical.TScrollbar", command=canvas.yview)

    def scroll_range(first, last):
        if float(first) <= 0 and float(last) >= 1:
            scroll.pack_forget()
            head.pack_configure(padx=0)
        elif not scroll.winfo_manager():
            scroll.pack(side="right", fill="y", before=canvas)
            head.pack_configure(padx=(0, scroll.winfo_reqwidth()))
        scroll.set(first, last)

    canvas.configure(yscrollcommand=scroll_range)

    def wheel(event):
        canvas.yview_scroll(-1 if event.delta > 0 or event.num == 4 else 1, "units")

    for event in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        root.bind(event, wheel)

    example = "纠错示例    陈雨欣  →  陈雨馨"
    hint = label(frame, example, 10, color=MUTED, wraplength="340p")
    hint.pack(anchor="w", pady=("10p", 0))
    entries = []
    active = None

    def reveal(row):
        rows.update_idletasks()
        height = max(1, rows.winfo_height())
        top = canvas.canvasy(0)
        y = row.winfo_y()
        if y < top:
            canvas.yview_moveto(y / height)
        elif y + row.winfo_height() > top + canvas.winfo_height():
            canvas.yview_moveto((y + row.winfo_height() - canvas.winfo_height()) / height)

    def add(line="", *, focus=True):
        word, _, aliases = line.replace("＝", "=").partition("=")
        row = tk.Frame(rows, bg=FIELD)
        row.pack(fill="x")
        tk.Frame(row, height=1, bg=LINE).pack(side="bottom", fill="x")
        row_fields = columns(row)

        def preview(*args):
            text = target.get().strip()
            wrong = re.split("[,，、]", variants.get(), maxsplit=1)[0].strip()
            if active != row_fields:
                return
            variants.prompt.configure(text="例如 陈雨欣" if not text else "输入常见误写")
            if wrong and text:
                only = wrong.startswith(('"', '“')) and wrong.endswith(('"', '”'))
                source = wrong[1:-1] if only else wrong
                prefix = "单独说出时纠正" if only else "自动纠正"
                hint.configure(text=f"{prefix}    {source}  →  {text}")
            elif wrong:
                hint.configure(text="请在左侧填写希望输入的正确写法。")
            elif variants.focus_get() == variants:
                hint.configure(text="多个误写用逗号隔开。加双引号时，仅在单独说出该词时纠正。")
            elif text:
                hint.configure(text="只填正确写法即可。按回车添加下一个词，也可以粘贴多行。")
            else:
                hint.configure(text=example)

        def highlight(group, color):
            group.configure(bg=color)
            for widget in group.winfo_children():
                widget.configure(bg=color)
                if isinstance(widget, tk.Entry):
                    widget.prompt.configure(bg=color)
                    if color == FIELD and widget.grid_info()["column"] == 1:
                        widget.prompt.configure(text="—")

        def focus_field(event):
            nonlocal active
            if active != row_fields:
                if active is not None:
                    highlight(active, FIELD)
                active = row_fields
                highlight(active, PAPER)
            reveal(row)
            preview()

        def field(value, prompt):
            content = tk.StringVar(root, value.strip())
            entry = tk.Entry(row_fields, width=1, font=(FAMILY, 11), bg=FIELD, fg=INK,
                             relief="flat", bd=0, highlightthickness=0,
                             textvariable=content, selectbackground=INK, selectforeground=FIELD)
            entry.content = content
            placeholder = label(entry, prompt, color="#918e87")
            entry.prompt = placeholder
            placeholder.bind("<Button-1>", lambda e: entry.focus_set())

            def update_prompt(*args):
                if content.get():
                    placeholder.place_forget()
                else:
                    placeholder.place(x=4, rely=0.5, anchor="w")
                if args:
                    preview()

            trace = content.trace_add("write", update_prompt)
            entry.bind("<Destroy>", lambda e: content.trace_remove("write", trace))
            update_prompt()
            entry.bind("<FocusIn>", focus_field)
            entry.bind("<Return>", lambda e: add())
            entry.bind("<Control-Return>", lambda e: commit(e))
            return entry

        target = field(word, "例如 陈雨馨")
        variants = field(aliases, "—")
        entries.append((target, variants))
        for col, entry in enumerate((target, variants)):
            entry.grid(row=0, column=col, sticky="ew", padx="5p", pady="10p")

        def remove(*, replace=True):
            nonlocal active
            if active == row_fields:
                active = None
                hint.configure(text=example)
            entries.remove((target, variants))
            row.destroy()
            # A shrunken canvas window may be entirely above the viewport,
            # so Tk won't emit Configure until the scroll region is reset.
            root.after_idle(lambda: canvas.configure(
                scrollregion=(0, 0, canvas.winfo_width(), rows.winfo_reqheight())))
            if replace and not entries:
                add()

        tk.Button(row_fields, text="×", command=remove, bg=FIELD, fg=MUTED,
                  activebackground=FIELD, activeforeground=INK, relief="flat",
                  font=(FAMILY, 11), bd=0, cursor="hand2").grid(row=0, column=2)

        def paste(event):
            try:
                data = root.clipboard_get()
            except tk.TclError:
                return
            if not any(c in data for c in "\r\n=＝"):
                return
            lines = [part for part in data.splitlines() if part.strip()]
            if not lines:
                return "break"
            if not target.get().strip() and not variants.get().strip():
                remove(replace=False)
            for part in lines:
                add(part, focus=False)
            entries[-1][0].focus_set()
            return "break"

        target.bind("<<Paste>>", paste)
        if focus:
            target.focus_set()
            reveal(row)

    saved = False

    def commit(event=None):
        nonlocal saved
        lines = []
        for target, variants in entries:
            text = target.get().strip()
            aliases = variants.get().strip()
            if aliases:
                text += " = " + aliases
            lines.append(text)
        try:
            save_hotwords(path, "\n".join(lines), tokens)
        except (OSError, ValueError) as exc:
            if smoke:
                root.destroy()
                return
            messagebox.showerror("无法保存热词", str(exc), parent=root)
            return "break"
        saved = True
        root.destroy()
        return "break"

    for line in original.splitlines():
        if line.strip():
            add(line, focus=False)
    if not entries:
        add(focus=False)
    ttk.Button(buttons, text="＋ 添加热词", style="Link.TButton", command=add).pack(side="left")
    save_controls(buttons, commit)
    root.bind("<Escape>", lambda event: root.destroy())
    root.bind("<Control-Return>", commit)
    root.update_idletasks()
    root.minsize(root.winfo_reqwidth(), root.winfo_reqheight())
    if smoke:
        entries[0][0].insert(0, "陈雨馨")
        add("VoxPill", focus=False)
        root.after(50, commit)
    else:
        root.deiconify()
        root.lift()
        entries[0][0].focus_set()
    root.mainloop()
    return saved
