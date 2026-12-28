"""Shared typography and rounded Tk controls for VoxPill settings."""

from pathlib import Path
import sys
import tkinter as tk
from tkinter import ttk

from PIL import Image, ImageDraw, ImageTk

# Light surface and foreground from overlay.overlay_palette.
PAPER = "#faf9f5"
INK = "#3a3733"
MUTED = "#716e68"
FIELD = "#ffffff"
LINE = "#e1dfd8"
FAMILY = {"win32": "Microsoft YaHei UI", "darwin": "PingFang SC"}.get(sys.platform, "sans-serif")


def label(parent, text, size=10, *, bold=False, color=INK, **options):
    return tk.Label(parent, text=text, bg=parent["bg"], fg=color, bd=0,
                    padx=0, pady=0, justify="left",
                    font=(FAMILY, size, "bold" if bold else "normal"), **options)


def rounded_styles(root):
    # ttk tiles the centre. A 1px tile on the editor causes over 100,000
    # image draws per repaint on Windows. Keep the small controls compact.
    style = ttk.Style(root)
    style.theme_use("clam")
    root.skins = []

    def skin(name, radius, base, *, edge=None, hover=None, pressed=None):
        r = root.winfo_pixels(f"{radius}p")
        size = 2 * r + (32 if name == "Editor.TFrame" else 1)

        def tile(fill, outline):
            image = Image.new("RGB", (size * 4, size * 4), PAPER)
            draw = ImageDraw.Draw(image)
            end = size * 4 - 1
            draw.rounded_rectangle((0, 0, end, end), r * 4,
                                   fill=fill, outline=outline, width=4)
            photo = ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS), master=root)
            root.skins.append(photo)
            return photo

        states = []
        if hover:
            states = [("disabled", tile("#eeede7", None)),
                      ("pressed", tile(pressed, None)),
                      ("focus", tile(hover, MUTED)),
                      ("active", tile(hover, None))]
        elif name == "Editor.TFrame":
            states = [("focus", tile(base, MUTED))]
        kind = name.split(".")[-1][1:]
        element = name + ".surface"
        style.element_create(element, "image", tile(base, edge), *states,
                             border=r, padding=0, sticky="nsew")
        children = [] if kind == "Frame" else [(kind + ".padding", {
            "sticky": "nsew", "children": [(kind + ".label", {"sticky": "nsew"})]})]
        style.layout(name, [(element, {"children": children} if children else {})])
        style.configure(name, background=PAPER)

    skin("Editor.TFrame", 12, FIELD, edge=LINE)
    skin("Capture.TLabel", 18, FIELD, edge=LINE)
    style.configure("Capture.TLabel", foreground=INK, anchor="center",
                    font=(FAMILY, 12), padding=("20p", "9p"))
    skin("Save.TButton", 14, "#272624", hover="#454440", pressed="#181715")
    skin("Link.TButton", 12, PAPER, hover="#eeede7", pressed=LINE)
    for name, color in [("Save.TButton", FIELD), ("Link.TButton", INK)]:
        style.configure(name, font=(FAMILY, 10), foreground=color, anchor="center",
                        width=0, padding=("16p", "7p") if name == "Save.TButton" else ("7p", "5p"))
        style.map(name, background=[("disabled", PAPER), ("!disabled", PAPER)],
                  foreground=[("disabled", "#96938c")])


def settings_window(root, title, hint):
    root.withdraw()
    root.title(f"VoxPill · {title}")
    root.configure(bg=PAPER)
    if sys.platform == "win32":
        icon = Path(__file__).with_name("assets") / "voxpill.ico"
        if icon.exists():
            root.iconbitmap(str(icon))
    rounded_styles(root)
    body = tk.Frame(root, bg=PAPER, padx="21p", pady="18p")
    body.pack(fill="both", expand=True)
    label(body, title, 14, bold=True).pack(anchor="w")
    label(body, hint, color=MUTED, wraplength="300p").pack(anchor="w", pady=("5p", "12p"))
    footer = tk.Frame(body, bg=PAPER)
    footer.pack(side="bottom", fill="x", pady=("16p", 0))
    return body, footer


def save_controls(footer, commit):
    save = ttk.Button(footer, text="保存", style="Save.TButton", command=commit)
    save.pack(side="right")
    ttk.Button(footer, text="取消", style="Link.TButton",
               command=footer.winfo_toplevel().destroy).pack(side="right", padx="7p")
    return save
