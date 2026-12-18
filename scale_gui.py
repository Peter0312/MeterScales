import base64
import io
import json
import math
import os
import re
from pathlib import Path
import sys
import tkinter as tk
import tkinter.font as tkfont
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

import cairo

from resources import PAPER_SIZES, SYMBOLS, TIPS, APP_NAME, VERSION
from scale_label import (Settings, page_size, draw_scale, resolved_sizes,
                         make_pdf, make_png)

BASE_PPM = 2.0            # preview pixels per mm at the start-up zoom
PINK = "#ffc0c0"
GREY = "#808080"          # text colour for values still at their default
NEWLINE = "\u23ce"        # shown, and saved, for a line break in a label
UNDO_LEVELS = 50          # how many changes Ctrl+Z can step back through
LOCK_BG = "#d9d9d9"       # background of a box locked by Auto-fit
CHECK_PX = 12             # size of a tick-box, pixels (Linux custom style only)
# Tk draws plain checkboxes on Linux, so there we use our own; elsewhere the
# platform's native look is kept.
CHECK_STYLE = "Meter.TCheckbutton" if sys.platform.startswith("linux") else "TCheckbutton"
ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 25, 300, 5    # zoom slider, per cent
ZOOM_MS = 200             # delay after a zoom change before redrawing
FIT_MARGIN_PX = 18        # border left round the page by "Fit to canvas", pixels

# Numeric inputs that are always typed
FLOAT_KEYS = ["vmin", "vmax", "major_step", "minor_step", "radius", "sweep",
              "cut_left", "cut_right", "cut_above", "cut_below",
              "arc_width", "major_width", "minor_width", "cut_width",
              "custom_w", "custom_h", "margin_x", "margin_y", "png_dpi", "bleed"]

# Sizes that can be automatic: key, label
AUTO_KEYS = [("major_len", "Major tick length"),
             ("minor_len", "Minor tick length"),
             ("number_size", "Tick label size"),
             ("number_gap", "Tick label clearance"),
             ("units_size", "Units text size"),
             ("units_dist", "Scale label distance from pivot"),
             ("clearance_radius", "Pivot cutout radius"),
             ("fit_margin", "Auto-fit margin")]
ALLOW_ZERO = {"number_gap", "clearance_radius", "fit_margin"}   # 0 is acceptable

# Saved in a design file
DESIGN_TEXT_KEYS = FLOAT_KEYS + ["units_text"]
PAPER_CHOICES = list(PAPER_SIZES) + ["Custom..."]
DESIGN_CHOICES = {"scale_style": (["single", "double", "ticks", "none"], "single"),
                  "numbers_pos": (["inside", "outside"], "inside"),
                  "paper": (PAPER_CHOICES, "A4")}
DESIGN_BOOLS = {"landscape": True, "auto_fit": False, "no_cuts": False,
                "labels_follow": False, "labels_upright": False,
                "reverse": False, "pivot_above": False}
# Default font: the first of these that is installed ("Sans" is the last resort)
FONT_FALLBACKS = ["DejaVu Sans"]
# Noto families are hidden from the font list, except these
KEEP_NOTO = {"Noto Sans", "Noto Serif", "Noto Mono", "Noto Sans Mono"}

def font_has(family, chars):
    """Which characters the font really has, as {char: True/False}.

    A missing glyph maps to glyph 0. If cairo can't answer, every character
    is reported as present, so nothing is greyed wrongly."""
    try:
        ctx = cairo.Context(cairo.ImageSurface(cairo.FORMAT_A8, 1, 1))
        ctx.select_font_face(family)
        scaled = ctx.get_scaled_font()
        result = {}
        for ch in chars:
            glyphs = scaled.text_to_glyphs(0, 0, ch, False)
            result[ch] = bool(glyphs) and glyphs[0][0] != 0
        return result
    except Exception:
        return {ch: True for ch in chars}

def data_folder():
    """Folder holding designs/ and output/: beside this program if writable,
    otherwise ~/meterscales. Returns (folder, used_fallback)."""
    here = Path(__file__).resolve().parent
    try:
        (here / "designs").mkdir(exist_ok=True)
        (here / "output").mkdir(exist_ok=True)
        return here, False
    except OSError:
        home = Path.home() / "meterscales"
        (home / "designs").mkdir(parents=True, exist_ok=True)
        (home / "output").mkdir(parents=True, exist_ok=True)
        return home, True

def scrolled(parent):
    """A frame that gets a vertical scroll bar when it is taller than the window.

    Returns (outer, inner, canvas): add outer to the parent, put widgets in inner."""
    outer = ttk.Frame(parent)
    bg = ttk.Style().lookup("TFrame", "background") or outer.cget("background")
    canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0, background=bg)
    bar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    inner = ttk.Frame(canvas, padding=6)
    canvas.create_window(0, 0, window=inner, anchor="nw")
    canvas.grid(row=0, column=0, sticky="nsew")
    bar.grid(row=0, column=1, sticky="ns")
    outer.rowconfigure(0, weight=1)
    outer.columnconfigure(0, weight=1)

    def update(event=None):
        inner.update_idletasks()
        canvas.configure(scrollregion=canvas.bbox("all"),
                         width=inner.winfo_reqwidth())
        if inner.winfo_reqheight() > canvas.winfo_height() > 1:
            bar.grid()
        else:
            bar.grid_remove()

    def wheel(event):
        try:
            w = canvas.winfo_containing(event.x_root, event.y_root)
        except KeyError:
            return
        while w is not None and w is not outer:
            w = w.master
        if w is None:                       # pointer is not over this panel
            return
        if event.num == 4:
            canvas.yview_scroll(-1, "units")
        elif event.num == 5:
            canvas.yview_scroll(1, "units")
        else:
            canvas.yview_scroll(-1 if event.delta > 0 else 1, "units")

    outer.bind("<Map>", lambda e: outer.after_idle(update))
    inner.bind("<Configure>", update)
    canvas.bind("<Configure>", update)
    canvas.bind_all("<Button-4>", wheel, add="+")
    canvas.bind_all("<Button-5>", wheel, add="+")
    canvas.bind_all("<MouseWheel>", wheel, add="+")
    return outer, inner, canvas

class Tooltip:
    """A small pop-up hint shown when the pointer rests on a widget."""

    def __init__(self, widget, text, delay=600):
        self.widget = widget
        self.text = text              # a string, or a function returning one
        self.delay = delay            # milliseconds before the tip appears
        self.tip = None
        self.job = None
        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def schedule(self, event=None):
        self.cancel()
        self.job = self.widget.after(self.delay, self.show)

    def cancel(self):
        if self.job is not None:
            self.widget.after_cancel(self.job)
            self.job = None

    def show(self):
        self.job = None
        text = self.text() if callable(self.text) else self.text
        if not text or self.tip is not None:
            return
        x = self.widget.winfo_pointerx() + 12     # offset, so the tip never
        y = self.widget.winfo_pointery() + 16     # sits under the pointer
        self.tip = tk.Toplevel(self.widget)
        self.tip.wm_overrideredirect(True)        # no title bar or border
        self.tip.wm_geometry(f"+{x}+{y}")
        tk.Label(self.tip, text=text, background="#ffffe0", foreground="black",
                 relief="solid", borderwidth=1, justify="left", wraplength=260,
                 padx=4, pady=2).pack()

    def hide(self, event=None):
        self.cancel()
        if self.tip is not None:
            self.tip.destroy()
            self.tip = None

class App:
    def __init__(self, root):
        self.root = root
        root.title(f"{APP_NAME} {VERSION}")
        root.configure(background=ttk.Style().lookup("TFrame", "background"))
        tkfont.nametofont("TkCaptionFont").configure(weight="normal")
        if sys.platform.startswith("linux"):
            self.setup_checkboxes()
        self.vars = {}           # the text shown in each box
        self.entries = {}
        self.labels = {}
        self.defaults = {}       # starting text of the ordinary boxes
        self.committed = {}      # the text the drawing actually uses
        self.is_auto = {}        # True while a size is automatic
        self.auto_flags = {}     # the visible "auto" tick-boxes
        self.calc = {}           # latest calculated value of each size, as text
        self.label_widgets = {}        # the text labels beside the boxes
        self.choice_boxes = {}         # the drop-down lists
        self.orientation_buttons = []  # Landscape and Portrait
        self.check_widgets = {}        # the tick-boxes
        self.font_list = None          # installed fonts, built when first needed
        self.installed = set(tkfont.families(root))     # fonts Tk can see
        self.default_font = next((f for f in FONT_FALLBACKS if f in self.installed),
                                 "Sans")
        self.load_notes = []           # notes from loading, shown at the next redraw
        self.undo_stack = []           # snapshots of the design, oldest first
        self.undo_pos = -1             # which snapshot the boxes currently match
        self.restoring = False         # True while a snapshot is being put back
        self.current_file = None
        self.base_dir, fell_back = data_folder()
        (self.base_dir / "designs" / "examples").mkdir(exist_ok=True)
        if fell_back:
            self.load_notes = [f"The program folder is not writable; designs "
                               f"and output files are kept in {self.base_dir}."]
        self.calc_chord = ""           # last values typed in the calculator window
        self.calc_radius = ""
        self.label_vars = []           # tick label boxes, one per major tick
        self.label_entries = []
        self.label_defaults = []       # the numbers they start with
        self.label_committed = []      # the text the drawing uses
        self.label_cols = 0
        self.pending = None
        self.image = None
        self.recentre = False          # set when the zoom changes
        self.base_ppm = BASE_PPM       # preview pixels per mm that counts as 100%
        self.page_mm = (297, 210)      # page size at the last redraw
        self.normal_bg = "white"
        self.prev_left = "90"

        tabs = ttk.Notebook(root)
        tabs.pack(side="left", fill="y", padx=6, pady=6)
        main_outer, left, main_canvas = scrolled(tabs)       # the Main tab
        adv_outer, advanced, adv_canvas = scrolled(tabs)
        tabs.add(main_outer, text="Main")
        tabs.add(adv_outer, text="Advanced options")
        tabs.bind("<<NotebookTabChanged>>",
                  lambda e: self.root.after(50, self.tab_changed))
        right = ttk.Frame(root, padding=6)
        right.pack(side="left", fill="both", expand=True)

        # ---- Main tab ----
        g = self.group(left, "Paper")
        row = g.grid_size()[1]
        self.vars["paper"] = tk.StringVar(value="A4")
        self.paper_label = ttk.Label(g, text="Paper size")
        self.paper_label.grid(row=row, column=0, sticky="w")
        self.paper_box = ttk.Combobox(g, textvariable=self.vars["paper"],
                                      values=PAPER_CHOICES, state="readonly",
                                      width=12)
        self.paper_box.grid(row=row, column=1, columnspan=3, sticky="w",
                            padx=4, pady=1)
        self.vars["paper"].trace_add("write", lambda *a: self.paper_changed())
        self.add_entry(g, "custom_w", "Custom width", "")
        self.add_entry(g, "custom_h", "Custom height", "")
        self.add_orientation(g)
        row = g.grid_size()[1]
        self.position_label = ttk.Label(g, text="Position on sheet")
        self.position_label.grid(row=row, column=0, sticky="w", pady=(6, 0))
        grid = ttk.Frame(g)
        grid.grid(row=row, column=1, columnspan=3, sticky="w", pady=(6, 0))
        pos = tk.StringVar(value="middle,middle")
        self.vars["position"] = pos
        self.position_buttons = []
        for r, v in enumerate(("top", "middle", "bottom")):
            for c, h in enumerate(("left", "middle", "right")):
                b = ttk.Radiobutton(grid, variable=pos, value=f"{h},{v}")
                b.grid(row=r, column=c, padx=2, pady=1)
                self.position_buttons.append(b)
        pos.trace_add("write", lambda *a: self.schedule(50))

        g = self.group(left, "Scale range")
        self.add_entry(g, "vmin", "Minimum reading", "0", "")
        self.add_entry(g, "vmax", "Maximum reading", "100", "")
        self.add_entry(g, "major_step", "Major step (numbered)", "10", "")
        self.add_entry(g, "minor_step", "Minor step", "2", "")
        self.add_entry(g, "units_text", "Scale label", "mA", "")
        self.entries["units_text"].bind(
            "<Double-Button-1>", lambda e: self.edit_units())
        self.symbols_button = ttk.Button(g, text="Symbols...",
                                         command=self.open_symbols)
        self.symbols_button.grid(row=g.grid_size()[1] - 1, column=3,
                                 columnspan=2, sticky="w", padx=(16, 0))

        g = self.group(left, "Angle")
        self.add_entry(g, "radius", "Scale radius", "90")
        self.add_entry(g, "sweep", "Sweep angle", "90", "deg")
        self.calc_button = ttk.Button(g, text="Calculate...",
                                      command=self.open_calculator)
        self.calc_button.grid(row=g.grid_size()[1] - 1, column=3, columnspan=2,
                              sticky="w", padx=(16, 0))

        g = self.group(left, "Meter insert dimensions (distances from pivot)")
        self.add_check(g, "no_cuts", "Disable cut lines", False)
        self.add_check(g, "pivot_above", "Pivot above the scale", False)
        self.add_entry(g, "cut_left", "Left", "90")
        self.add_entry(g, "cut_right", "Right", "90")
        self.add_entry(g, "cut_above", "Above", "95")
        self.add_entry(g, "cut_below", "Below", "30")
        self.add_entry(g, "clearance_radius", "Pivot cutout radius", auto=True)

        g = self.group(left, "Style")
        self.add_choice(g, "scale_style", "Scale style",
                        ["single", "double", "ticks", "none"], "single")
        self.add_choice(g, "numbers_pos", "Tick labels",
                        ["inside", "outside"], "inside")
        row = g.grid_size()[1]
        self.vars["font"] = tk.StringVar(value=self.default_font)
        self.font_label = ttk.Label(g, text="Font")
        self.font_label.grid(row=row, column=0, sticky="w")
        self.font_button = ttk.Button(g, textvariable=self.vars["font"],
                                      width=14, command=self.open_font_chooser)
        self.font_button.grid(row=row, column=1, columnspan=2, sticky="w",
                              padx=4, pady=1)
        self.vars["font"].trace_add("write", lambda *a: self.schedule(50))
        self.add_check(g, "labels_follow", "Labels follow the scale", False)
        self.add_check(g, "labels_upright", "Keep lower labels upright", False)
        self.add_check(g, "reverse", "Minimum at right-hand end", False)

        g = self.group(left, "Colours")
        self.colour_vars = {}
        self.colour_buttons = {}
        self.colour_labels = {}
        for key, label, default in (("bg", "Background", ""),
                                    ("fg", "Foreground", "#000000")):
            row = g.grid_size()[1]
            var = tk.StringVar(value=default)
            lab = ttk.Label(g, text=label)
            lab.grid(row=row, column=0, sticky="w", pady=1)
            btn = tk.Button(g, width=9, relief="solid", borderwidth=1,
                            command=lambda k=key: self.choose_colour(k))
            btn.grid(row=row, column=1, padx=4, pady=1)
            ttk.Button(g, text="Reset", width=6,
                       command=lambda k=key, d=default: self.colour_vars[k].set(d)
                       ).grid(row=row, column=2, columnspan=2, sticky="w")
            self.colour_vars[key] = var
            self.colour_buttons[key] = btn
            self.colour_labels[key] = lab
            var.trace_add("write", lambda *a, k=key: self.colour_changed(k))
            self.update_swatch(key)

        g = self.group(left, "Auto-fit")
        self.add_check(g, "auto_fit", "Fit the scale radius to the insert size", False)
        self.vars["auto_fit"].trace_add("write", lambda *a: self.apply_lock())
        self.vars["no_cuts"].trace_add("write", lambda *a: self.apply_cuts_lock())

        # ---- Advanced tab ----
        g = self.group(advanced, "Sizes (click a box to type your own)")
        for key, label in AUTO_KEYS:
            if key != "clearance_radius":      # that one is on the Main tab
                self.add_entry(g, key, label, auto=True)

        g = self.group(advanced, "Line widths")
        self.add_entry(g, "arc_width", "Scale arc width", "0.4")
        self.add_entry(g, "major_width", "Major tick width", "0.4")
        self.add_entry(g, "minor_width", "Minor tick width", "0.2")
        self.add_entry(g, "cut_width", "Cut line width", "0.2")

        g = self.group(advanced, "Unprintable margins")
        self.add_entry(g, "margin_x", "Left and right margin", "10")
        self.add_entry(g, "margin_y", "Top and bottom margin", "10")

        g = self.group(advanced, "Output")
        self.add_entry(g, "png_dpi", "PNG resolution", "300", "dpi")

        g = self.group(advanced, "Fill")
        self.add_entry(g, "bleed", "Background bleed", "1")

        # ---- Preview ----
        top = ttk.Frame(right)
        top.pack(fill="x")
        ttk.Label(top, text="Zoom").pack(side="left")
        self.zoom = tk.DoubleVar(value=100)
        self.zoom_text = tk.StringVar(value="100%")
        tk.Scale(top, from_=ZOOM_MIN, to=ZOOM_MAX, resolution=ZOOM_STEP,
                 orient="horizontal", variable=self.zoom, showvalue=False,
                 length=220).pack(side="left", padx=4)
        ttk.Label(top, textvariable=self.zoom_text, width=5).pack(side="left")
        ttk.Button(top, text="Fit to canvas", width=12,
                   command=self.fit_zoom).pack(side="left", padx=4)
        self.zoom.trace_add("write", self.zoom_changed)
        self.help_button = ttk.Button(top, text="Help", command=self.open_help)
        self.help_button.pack(side="right")

        view = ttk.Frame(right)
        view.pack(fill="both", expand=True, pady=4)
        self.canvas = tk.Canvas(view, width=600, height=430, bg="#c8c8c8",
                                highlightthickness=0)
        self.canvas.bind("<Configure>", lambda e: self.schedule(50))
        self.canvas.bind("<Button-1>", lambda e: self.canvas.focus_set())
        xs = ttk.Scrollbar(view, orient="horizontal", command=self.canvas.xview)
        ys = ttk.Scrollbar(view, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=xs.set, yscrollcommand=ys.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        ys.grid(row=0, column=1, sticky="ns")
        xs.grid(row=1, column=0, sticky="ew")
        view.rowconfigure(0, weight=1)
        view.columnconfigure(0, weight=1)
        self.label_frame = ttk.LabelFrame(
            right, text="Tick labels (overtype to change; blank hides the label)",
            padding=4)
        self.label_frame.pack(fill="x", pady=(0, 4))
        self.label_frame.bind("<Configure>", lambda e: self.layout_labels())

        buttons = ttk.Frame(right)
        buttons.pack(fill="x", pady=(0, 4))
        ttk.Button(buttons, text="Save design",
                   command=self.save_design).pack(side="left")
        ttk.Button(buttons, text="Load design",
                   command=self.load_design).pack(side="left", padx=4)
        ttk.Button(buttons, text="Write PDF",
                   command=self.write_pdf).pack(side="left", padx=(16, 0))
        ttk.Button(buttons, text="Write PNG",
                   command=self.write_png).pack(side="left", padx=4)
        ttk.Button(buttons, text="Exit",
                   command=self.exit_app).pack(side="right")
        ttk.Button(buttons, text="Restore Defaults",
                   command=self.restore_defaults).pack(side="right", padx=4)
        root.bind("<Control-s>", lambda e: self.save_design())
        root.bind("<Control-o>", lambda e: self.load_design())
        root.bind("<F1>", lambda e: self.open_help())
        root.bind("<Control-z>", self.undo)
        root.bind("<Control-y>", self.redo)
        root.bind("<Control-Z>", self.redo)        # Ctrl+Shift+Z
        for seq, action in (("<Control-z>", self.undo), ("<Control-y>", self.redo),
                            ("<Control-Z>", self.redo)):
            root.bind_class("Entry", seq, action)   # replaces Tk's own meaning
        root.protocol("WM_DELETE_WINDOW", self.exit_app)

        ttk.Label(right, text="Warnings").pack(anchor="w")
        msg_frame = ttk.Frame(right)
        msg_frame.pack(fill="x")
        self.messages = tk.Text(msg_frame, height=4, wrap="word", state="disabled",
                                selectbackground="#3399ff",
                                selectforeground="white", inactiveselectbackground="#3399ff")
        msg_scroll = ttk.Scrollbar(msg_frame, orient="vertical",
                                   command=self.messages.yview)
        self.messages.configure(yscrollcommand=msg_scroll.set)
        self.messages.pack(side="left", fill="x", expand=True)
        msg_scroll.pack(side="right", fill="y")

        for key in ("major_len", "minor_len", "number_size", "number_gap",
                    "units_size", "units_dist", "clearance_radius",
                    "fit_margin", "minor_step"):
            Tooltip(self.label_widgets[key], TIPS[key])
        Tooltip(self.check_widgets["auto_fit"], TIPS["auto_fit"])
        Tooltip(self.calc_button, TIPS["calculate"])
        Tooltip(self.entries["radius"], self.radius_tip)
        Tooltip(self.label_widgets["radius"], self.radius_tip)
        Tooltip(self.font_button, TIPS["font"])
        Tooltip(self.symbols_button, TIPS["symbols"])
        Tooltip(self.help_button, TIPS["help"])
        Tooltip(self.check_widgets["no_cuts"], TIPS["no_cuts"])
        Tooltip(self.check_widgets["labels_follow"], TIPS["labels_follow"])
        Tooltip(self.check_widgets["labels_upright"], TIPS["labels_upright"])
        Tooltip(self.check_widgets["reverse"], TIPS["reverse"])
        Tooltip(self.check_widgets["pivot_above"], TIPS["pivot_above"])
        # Boxes: the tip shows on both the label and the box
        for key in ("vmin", "vmax", "major_step", "sweep", "cut_left",
                    "cut_right", "cut_above", "cut_below", "arc_width",
                    "major_width", "minor_width", "cut_width"):
            Tooltip(self.label_widgets[key], TIPS[key])
            Tooltip(self.entries[key], TIPS[key])
        for key in ("scale_style", "numbers_pos"):
            Tooltip(self.label_widgets[key], TIPS[key])
            Tooltip(self.choice_boxes[key], TIPS[key])
        for b in self.orientation_buttons:
            Tooltip(b, TIPS["orientation"])
        # The zoom row and the button row
        for w in top.winfo_children():
            if isinstance(w, tk.Scale):
                Tooltip(w, TIPS["zoom"])
            elif str(w.cget("text")) == "Zoom":
                Tooltip(w, TIPS["zoom"])
            elif str(w.cget("text")) == "Fit to canvas":
                Tooltip(w, TIPS["fit"])
        button_tips = {"Save design": "save", "Load design": "load",
                       "Write PDF": "write_pdf", "Write PNG": "write_png",
                       "Restore Defaults": "restore", "Exit": "exit"}
        for w in buttons.winfo_children():
            Tooltip(w, TIPS[button_tips[str(w.cget("text"))]])
        Tooltip(self.paper_label, TIPS["paper"])
        Tooltip(self.label_widgets["custom_w"], TIPS["custom"])
        Tooltip(self.label_widgets["custom_h"], TIPS["custom"])
        Tooltip(self.position_label, TIPS["position"])
        Tooltip(self.label_widgets["margin_x"], TIPS["margin_x"])
        Tooltip(self.label_widgets["margin_y"], TIPS["margin_y"])
        Tooltip(self.label_widgets["png_dpi"], TIPS["png_dpi"])
        Tooltip(self.label_widgets["units_text"], TIPS["units_text"])
        # Every tip shows on both the label and its box
        for key in ("major_len", "minor_len", "number_size", "number_gap",
                    "units_size", "units_dist", "clearance_radius",
                    "fit_margin", "minor_step", "margin_x", "margin_y",
                    "png_dpi", "units_text"):
            Tooltip(self.entries[key], TIPS[key])
        for key in ("custom_w", "custom_h"):
            Tooltip(self.entries[key], TIPS["custom"])
        Tooltip(self.paper_box, TIPS["paper"])
        for b in self.position_buttons:
            Tooltip(b, TIPS["position"])
        Tooltip(self.font_label, TIPS["font"])
        for key in ("bg", "fg"):
            Tooltip(self.colour_labels[key], TIPS[key])
            Tooltip(self.colour_buttons[key], TIPS[key])
        Tooltip(self.label_widgets["bleed"], TIPS["bleed"])
        Tooltip(self.entries["bleed"], TIPS["bleed"])
        self.update_custom()
        root.update_idletasks()
        cap = max(300, root.winfo_screenheight() - 150)
        for canvas, inner in ((main_canvas, left), (adv_canvas, advanced)):
            canvas.configure(height=min(inner.winfo_reqheight(), cap))

        self.rebuild_labels()
        self.schedule(50)

    def setup_checkboxes(self):
        """Black tick on a white box, drawn with cairo and used as a ttk style."""
        def make(ticked):
            n = CHECK_PX
            surface = cairo.ImageSurface(cairo.FORMAT_RGB24, n, n)
            ctx = cairo.Context(surface)
            ctx.set_source_rgb(1, 1, 1)
            ctx.paint()
            ctx.set_source_rgb(0, 0, 0)
            ctx.set_line_width(1)
            ctx.rectangle(0.5, 0.5, n - 1, n - 1)
            ctx.stroke()
            if ticked:
                ctx.set_line_width(n * 0.14)
                ctx.set_line_cap(cairo.LINE_CAP_ROUND)
                ctx.set_line_join(cairo.LINE_JOIN_ROUND)
                ctx.move_to(n * 0.22, n * 0.54)
                ctx.line_to(n * 0.42, n * 0.74)
                ctx.line_to(n * 0.80, n * 0.26)
                ctx.stroke()
            buf = io.BytesIO()
            surface.write_to_png(buf)
            return tk.PhotoImage(data=base64.b64encode(buf.getvalue()))

        self.check_off = make(False)       # keep references, or Tk drops them
        self.check_on = make(True)
        style = ttk.Style()
        style.element_create("Meter.indicator", "image", self.check_off,
                             ("selected", self.check_on), sticky="w")
        style.layout("Meter.TCheckbutton", [
            ("Checkbutton.padding", {"sticky": "nswe", "children": [
                ("Meter.indicator", {"side": "left", "sticky": ""}),
                ("Checkbutton.focus", {"side": "left", "sticky": "w", "children": [
                    ("Checkbutton.label", {"sticky": "nswe"})]})]})])

    # ---- Building the input boxes ----
    def group(self, parent, title):
        f = ttk.LabelFrame(parent, text=title, padding=6)
        f.pack(fill="x", pady=3)
        return f

    def add_entry(self, frame, key, label, default="", unit="mm", auto=False):
        row = frame.grid_size()[1]
        var = tk.StringVar(value=default)
        lab = ttk.Label(frame, text=label)
        lab.grid(row=row, column=0, sticky="w")
        self.label_widgets[key] = lab
        e = tk.Entry(frame, textvariable=var, width=8,
                     selectbackground="#3399ff", selectforeground="white")
        e.grid(row=row, column=1, padx=4, pady=1)
        ttk.Label(frame, text=unit).grid(row=row, column=2, sticky="w")
        self.normal_bg = e.cget("bg")
        self.vars[key] = var
        self.entries[key] = e
        self.labels[key] = label
        self.defaults[key] = default
        self.committed[key] = default
        e.bind("<FocusIn>", lambda ev, k=key: self.focus_in(k))
        e.bind("<FocusOut>", lambda ev, k=key: self.commit(k))
        e.bind("<Return>", lambda ev: self.canvas.focus_set())   # focus out = commit
        e.bind("<KP_Enter>", lambda ev: self.canvas.focus_set())
        if auto:
            flag = tk.BooleanVar(value=True)
            ttk.Label(frame, text="\u2003auto").grid(
                row=row, column=3, sticky="w")
            # ttk.Checkbutton(frame, variable=flag,
            #                command=lambda k=key: self.auto_clicked(k)
            #                ).grid(row=row, column=4, sticky="w")
            ttk.Checkbutton(frame, variable=flag, style=CHECK_STYLE,
                            command=lambda k=key: self.auto_clicked(k)
                            ).grid(row=row, column=4, sticky="w", pady=(4, 0))
            self.auto_flags[key] = flag
            self.is_auto[key] = True
        self.show_grey(key)

    def add_choice(self, frame, key, label, values, default):
        row = frame.grid_size()[1]
        var = tk.StringVar(value=default)
        lab = ttk.Label(frame, text=label)
        lab.grid(row=row, column=0, sticky="w")
        cb = ttk.Combobox(frame, textvariable=var, values=values,
                          state="readonly", width=8)
        cb.grid(row=row, column=1, columnspan=2, sticky="w", padx=4, pady=1)
        var.trace_add("write", lambda *a: self.schedule(50))
        self.vars[key] = var
        self.label_widgets[key] = lab
        self.choice_boxes[key] = cb

    def add_check(self, frame, key, label, default):
        row = frame.grid_size()[1]
        var = tk.BooleanVar(value=default)
        cb = ttk.Checkbutton(frame, text="\u2002" + label, variable=var,
                             style=CHECK_STYLE)
        cb.grid(row=row, column=0, columnspan=3, sticky="w", pady=(4, 0))
        self.check_widgets[key] = cb
        var.trace_add("write", lambda *a: self.schedule(50))
        self.vars[key] = var

    def add_orientation(self, frame):
        """Landscape / Portrait radio buttons, stored as the boolean 'landscape'."""
        row = frame.grid_size()[1]
        var = tk.BooleanVar(value=True)
        holder = ttk.Frame(frame)
        holder.grid(row=row, column=0, columnspan=4, sticky="w", pady=(4, 0))
        landscape = ttk.Radiobutton(holder, text="\u2002Landscape", variable=var,
                                    value=True)
        landscape.pack(side="left")
        portrait = ttk.Radiobutton(holder, text="\u2002Portrait", variable=var,
                                   value=False)
        portrait.pack(side="left", padx=(16, 0))
        self.orientation_buttons = [landscape, portrait]
        var.trace_add("write", lambda *a: self.orientation_changed())
        self.vars["landscape"] = var

    def update_custom(self):
        """The Custom size boxes are live only when 'Custom...' is selected."""
        custom = self.vars["paper"].get() == "Custom..."
        for k in ("custom_w", "custom_h"):
            self.entries[k].config(state="normal" if custom else "disabled",
                                   disabledbackground=LOCK_BG,
                                   disabledforeground=GREY)

    def paper_changed(self):
        self.update_custom()
        self.orientation_changed()

    def orientation_changed(self):
        """The page shape changed, so refit it to the canvas once it is redrawn."""
        if self.restoring:
            return                  # an undo refits once, after it has finished
        s, errors = self.read_settings()
        if s is not None:
            self.page_mm = page_size(s)    # fit_zoom uses the new page shape
        self.fit_zoom()

    # ---- How the text boxes behave ----
    def show_grey(self, key):
        """Grey text for an automatic size, or a value still at its default."""
        if key in self.is_auto:
            grey = self.is_auto[key]
        else:
            grey = self.committed[key] == self.defaults[key]
        self.entries[key].config(fg=GREY if grey else "black")

    def focus_in(self, key):
        """Editing starts: black text, and the 'auto' tick clears."""
        self.entries[key].config(fg="black")
        if key in self.auto_flags:
            self.auto_flags[key].set(False)

    def same_as_calc(self, key, text):
        try:
            return abs(float(text) - float(self.calc.get(key, ""))) < 0.005
        except ValueError:
            return False

    def commit(self, key):
        """Editing ends: take the text, or go back to automatic/default."""
        self.entries[key].selection_clear()
        text = self.vars[key].get()
        before = (self.is_auto.get(key), self.committed[key])
        if key in self.auto_flags:
            if self.same_as_calc(key, text):
                self.is_auto[key] = True
                self.auto_flags[key].set(True)
                if self.calc.get(key):
                    self.vars[key].set(self.calc[key])
            else:
                self.is_auto[key] = False
                self.auto_flags[key].set(False)
                self.committed[key] = text
        else:
            self.committed[key] = text
        self.show_grey(key)
        if key == "cut_left":
            self.follow_left()
        if key in ("vmin", "vmax", "major_step", "minor_step"):
            self.rebuild_labels()
        if key in ("custom_w", "custom_h") and self.vars["paper"].get() == "Custom...":
            self.orientation_changed()
        if before != (self.is_auto.get(key), self.committed[key]):
            self.schedule(50)

    def auto_clicked(self, key):
        """The 'auto' tick-box itself was clicked."""
        if self.auto_flags[key].get():
            self.is_auto[key] = True
            if self.calc.get(key):
                self.vars[key].set(self.calc[key])
        else:
            self.is_auto[key] = False
            self.committed[key] = self.vars[key].get()
        self.show_grey(key)
        self.schedule(50)

    def follow_left(self):
        """The right distance follows the left until it is given its own value."""
        new = self.committed["cut_left"]
        if self.committed["cut_right"] == self.prev_left:
            self.vars["cut_right"].set(new)
            self.committed["cut_right"] = new
            self.show_grey("cut_right")
        self.prev_left = new

    def rebuild_labels(self):
        """Make one box per major tick; reset them if the range or steps changed."""
        try:
            vmin = float(self.committed["vmin"])
            vmax = float(self.committed["vmax"])
            major = float(self.committed["major_step"])
            minor = float(self.committed["minor_step"])
            if major <= 0 or minor <= 0 or vmax <= vmin:
                return
            ratio = major / minor
            if abs(ratio - round(ratio)) > 1e-6:
                return
            per_major = round(ratio)
            count = round((vmax - vmin) / minor) // per_major + 1
        except ValueError:
            return
        if count > 200:
            return
        defaults = [f"{vmin + k * per_major * minor:g}" for k in range(count)]
        if defaults == self.label_defaults:
            return
        for e in self.label_entries:
            e.destroy()
        self.label_defaults = defaults
        self.label_committed = list(defaults)
        self.label_vars = []
        self.label_entries = []
        for i, text in enumerate(defaults):
            var = tk.StringVar(value=text)
            e = tk.Entry(self.label_frame, textvariable=var, width=5,
                         justify="center", fg=GREY,
                         selectbackground="#3399ff", selectforeground="white")
            e.bind("<FocusIn>", lambda ev, i=i: self.label_entries[i].config(fg="black"))
            e.bind("<FocusOut>", lambda ev, i=i: self.label_commit(i))
            e.bind("<Return>", lambda ev: self.canvas.focus_set())
            e.bind("<KP_Enter>", lambda ev: self.canvas.focus_set())
            e.bind("<Double-Button-1>", lambda ev, i=i: self.edit_tick(i))
            self.label_vars.append(var)
            self.label_entries.append(e)
            Tooltip(e, TIPS["tick_label_box"])
        self.label_cols = 0
        self.layout_labels()

    def layout_labels(self):
        """Arrange the label boxes in as many columns as fit, wrapping onto rows."""
        cols = max(1, (self.label_frame.winfo_width() - 10) // 58)
        if cols == self.label_cols:
            return
        self.label_cols = cols
        for n, e in enumerate(self.label_entries):
            e.grid(row=n // cols, column=n % cols, padx=2, pady=2)

    def label_commit(self, i):
        e = self.label_entries[i]
        e.selection_clear()
        text = self.label_vars[i].get()
        if text != self.label_committed[i]:
            self.label_committed[i] = text
            self.schedule(50)
        e.config(fg=GREY if text == self.label_defaults[i] else "black")

    def has_focus(self, key):
        try:
            return self.root.focus_get() is self.entries[key]
        except KeyError:
            return False

    def apply_lock(self):
        """Auto-fit ignores the radius box, so grey it out and lock it."""
        e = self.entries["radius"]
        if self.vars["auto_fit"].get():
            e.config(state="disabled", disabledbackground=LOCK_BG,
                     disabledforeground=GREY)
        else:
            e.config(state="normal")

    def radius_tip(self):
        if self.vars["auto_fit"].get():
            return ("Locked while Auto-fit is on: the radius is chosen "
                    "automatically. Untick Auto-fit to type your own.")
        return "Radius of the scale arc, measured from the pivot."

    def apply_cuts_lock(self):
        """With cut lines disabled, lock the boxes that only they use."""
        off = bool(self.vars["no_cuts"].get())
        for k in ("cut_left", "cut_right", "cut_above", "cut_below",
                  "clearance_radius", "cut_width"):
            self.entries[k].config(state="disabled" if off else "normal",
                                   disabledbackground=LOCK_BG,
                                   disabledforeground=GREY)
        box = self.check_widgets["auto_fit"]
        if off:
            self.vars["auto_fit"].set(False)       # Auto-fit needs an insert
            box.state(["disabled"])
        else:
            box.state(["!disabled"])

    def open_calculator(self):
        """A small window that works out a sweep angle from a measured chord."""
        self.settle()
        win = tk.Toplevel(self.root)
        win.title("Calculate sweep angle")
        win.transient(self.root)
        win.resizable(False, False)
        frm = ttk.Frame(win, padding=10)
        frm.pack()
        ttk.Label(frm, text="Calculate the sweep angle using measured values"
                  ).grid(row=0, column=0, columnspan=3, sticky="w", pady=(0, 8))

        chord_var = tk.StringVar(value=self.calc_chord)
        rad_var = tk.StringVar(value=self.calc_radius)
        boxes = {}
        for row, (name, label, var) in enumerate(
                [("chord", "Chord (scale end-to-end)", chord_var),
                 ("radius", "Radius (pivot to scale)", rad_var)], start=1):
            ttk.Label(frm, text=label).grid(row=row, column=0, sticky="w")
            e = tk.Entry(frm, textvariable=var, width=8,
                         selectbackground="#3399ff", selectforeground="white")
            e.grid(row=row, column=1, padx=4, pady=1)
            ttk.Label(frm, text="mm").grid(row=row, column=2, sticky="w")
            boxes[name] = e

        result = tk.StringVar()
        ttk.Label(frm, textvariable=result, width=40).grid(
            row=3, column=0, columnspan=3, sticky="w", pady=(8, 8))
        found = {"sweep": None}

        def update(*args):
            self.calc_chord = chord_var.get()
            self.calc_radius = rad_var.get()
            found["sweep"] = None
            for e in boxes.values():
                e.config(bg=self.normal_bg)
            vals = {}
            for name, var in (("chord", chord_var), ("radius", rad_var)):
                text = var.get().strip()
                if not text:
                    result.set("Enter both values.")
                    return
                try:
                    x = float(text)
                    if not math.isfinite(x) or x <= 0:
                        raise ValueError
                    vals[name] = x
                except ValueError:
                    boxes[name].config(bg=PINK)
                    result.set("Each value must be a number above zero.")
                    return
            if vals["chord"] > 2 * vals["radius"]:
                boxes["chord"].config(bg=PINK)
                result.set("The chord cannot exceed twice the radius.")
                return
            found["sweep"] = 2 * math.degrees(
                math.asin(vals["chord"] / 2 / vals["radius"]))
            result.set(f"Sweep angle: {found['sweep']:.2f} degrees")
            use_btn.config(state="normal")

        def use(*args):
            if found["sweep"] is None:
                return
            text = f"{found['sweep']:.2f}"
            self.vars["sweep"].set(text)
            self.committed["sweep"] = text
            self.show_grey("sweep")
            self.schedule(50)
            win.destroy()

        buttons = ttk.Frame(frm)
        buttons.grid(row=4, column=0, columnspan=3, sticky="e")
        use_btn = ttk.Button(buttons, text="Use this sweep", command=use,
                             state="disabled")
        use_btn.pack(side="left")
        ttk.Button(buttons, text="Cancel", command=win.destroy).pack(
            side="left", padx=(6, 0))

        chord_var.trace_add("write", update)
        rad_var.trace_add("write", update)
        win.bind("<Return>", use)
        win.bind("<Escape>", lambda e: win.destroy())
        update()
        use_btn.config(state="normal" if found["sweep"] is not None else "disabled")
        boxes["chord"].focus_set()
        win.wait_visibility()          # a grab fails if the window isn't showing yet
        win.grab_set()                 # block the main window until this closes
        self.root.wait_window(win)

    def tab_changed(self):
        """Take focus off the boxes when a tab opens, and tidy any that were
        marked as edited without being touched."""
        self.canvas.focus_set()
        for key in self.auto_flags:
            if self.calc.get(key) and not self.has_focus(key):
                self.commit(key)       # unchanged values return to auto and grey

    def show_auto_values(self, sizes):
        """Show the calculated value in each automatic box (not one being edited)."""
        for key, _ in AUTO_KEYS:
            if key in sizes:
                self.calc[key] = f"{sizes[key]:.2f}"
                if self.is_auto[key] and not self.has_focus(key):
                    self.vars[key].set(self.calc[key])

    def open_help(self):
        """Show help.txt in a resizable window. Lines starting '# ' are headings."""
        old = getattr(self, "help_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return
        path = Path(__file__).resolve().parent / "help.txt"
        try:
            content = path.read_text(encoding="utf-8")
        except OSError:
            content = f"# Help file not found\nLooked for it here:\n{path}"
        win = tk.Toplevel(self.root)
        self.help_win = win
        win.title("Help")
        frm = ttk.Frame(win, padding=8)
        frm.pack(fill="both", expand=True)
        ttk.Button(frm, text="Close", command=win.destroy).pack(
            side="bottom", anchor="e", pady=(8, 0))
        text = tk.Text(frm, width=70, height=30, wrap="word", padx=8, pady=6,
                       font="TkDefaultFont", spacing3=3,
                       selectbackground="#3399ff", selectforeground="white",
                       inactiveselectbackground="#3399ff")
        sb = ttk.Scrollbar(frm, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.tag_configure("head", font=("TkDefaultFont", 12, "bold"),
                           spacing1=10, spacing3=4)
        for line in content.splitlines():
            if line.startswith("# "):
                text.insert("end", line[2:] + "\n", "head")
            else:
                text.insert("end", line + "\n")
        text.configure(state="disabled")
        text.bind("<Button-1>", lambda e: text.focus_set())
        win.bind("<Escape>", lambda e: win.destroy())
        win.bind("<F1>", lambda e: self.open_help())

    def update_swatch(self, key):
        """Show the chosen colour on its button."""
        value = self.colour_vars[key].get()
        btn = self.colour_buttons[key]
        if value:
            r, g, b = (int(value[i:i + 2], 16) for i in (1, 3, 5))
            light = 0.299 * r + 0.587 * g + 0.114 * b > 140
            btn.config(bg=value, activebackground=value, text=value,
                       fg="black" if light else "white",
                       activeforeground="black" if light else "white")
        else:
            btn.config(bg="white", activebackground="white", text="none", fg=GREY,
                       activeforeground=GREY)

    def colour_changed(self, key):
        self.update_swatch(key)
        self.schedule(50)

    def choose_colour(self, key):
        title = "Background colour" if key == "bg" else "Foreground colour"
        current = self.colour_vars[key].get() or None
        picked = colorchooser.askcolor(color=current, parent=self.root,
                                       title=title)[1]
        if picked:                           # None if cancelled
            self.colour_vars[key].set(picked.lower())

    def edit_text(self, title, current):
        """A small multi-line editor. Returns the new text (line breaks shown as
        the marker), or None if cancelled."""
        win = tk.Toplevel(self.root)
        win.title(title)
        win.transient(self.root)
        win.resizable(False, False)
        frm = ttk.Frame(win, padding=10)
        frm.pack()
        ttk.Label(frm, text="One row per line. Press Enter for a new line."
                  ).pack(anchor="w", pady=(0, 6))
        text = tk.Text(frm, width=28, height=4, wrap="none",
                       selectbackground="#3399ff", selectforeground="white")
        text.pack()
        text.insert("1.0", current.replace(NEWLINE, "\n"))
        text.tag_add("sel", "1.0", "end-1c")
        result = {"value": None}

        def ok(*args):
            value = text.get("1.0", "end-1c").rstrip("\n")
            result["value"] = value.replace("\n", NEWLINE)
            win.destroy()

        buttons = ttk.Frame(frm)
        buttons.pack(anchor="e", pady=(8, 0))
        ttk.Button(buttons, text="OK", command=ok).pack(side="left")
        ttk.Button(buttons, text="Cancel", command=win.destroy).pack(
            side="left", padx=(6, 0))
        win.bind("<Escape>", lambda e: win.destroy())
        text.focus_set()
        win.wait_visibility()
        win.grab_set()
        self.root.wait_window(win)
        return result["value"]

    def edit_units(self):
        new = self.edit_text("Scale label", self.vars["units_text"].get())
        if new is None:
            return
        self.vars["units_text"].set(new)
        self.commit("units_text")

    def edit_tick(self, i):
        new = self.edit_text("Tick label", self.label_vars[i].get())
        if new is None:
            return
        self.label_vars[i].set(new)
        self.label_commit(i)

    def open_symbols(self):
        """A window of symbols; a click copies one. Greyed ones lack a glyph."""
        old = getattr(self, "symbols_win", None)
        if old is not None and old.winfo_exists():
            old.lift()
            return
        win = tk.Toplevel(self.root)
        self.symbols_win = win
        win.title("Symbols")
        frm = ttk.Frame(win, padding=8)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, justify="left", wraplength=360,
                  text="Click on a symbol to copy it to the clipboard. "
                       "Symbols which are greyed are not available in the "
                       "selected font."
                  ).pack(anchor="w", pady=(0, 6))

        text = tk.Text(frm, width=44, height=17, wrap="word", cursor="arrow",
                       exportselection=False, spacing1=2, spacing3=2,
                       selectbackground="#3399ff", selectforeground="white",
                       inactiveselectbackground="#3399ff")
        ttk.Button(frm, text="Close", command=win.destroy).pack(
            side="bottom", anchor="e", pady=(8, 0))
        sb = ttk.Scrollbar(frm, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        text.pack(side="left", fill="both", expand=True)
        text.tag_configure("head", font=("TkDefaultFont", 9, "bold"),
                           spacing1=8)
        text.tag_configure("syms", font=("TkDefaultFont", 15))
        text.tag_configure("missing", foreground="#b0b0b0")
        symbols = []                       # (character, its tag)
        for heading, row in SYMBOLS:
            text.insert("end", heading + "\n", "head")
            for sym in row.split():
                tag = f"sym_{len(symbols)}"
                text.insert("end", sym, ("syms", tag))
                text.insert("end", "  ", "syms")
                symbols.append((sym, tag))
            text.insert("end", "\n", "syms")
        text.configure(state="disabled")

        def shade(*args):
            """Grey the symbols that the selected font lacks."""
            has = font_has(self.vars["font"].get(), [c for c, _ in symbols])
            text.tag_remove("missing", "1.0", "end")
            for c, tag in symbols:
                if not has[c]:
                    r = text.tag_ranges(tag)
                    text.tag_add("missing", r[0], r[1])

        def to_clipboard(chosen):
            win.clipboard_clear()
            win.clipboard_append(chosen)

        def pick(event):
            """Select and copy the symbol under the pointer, if it is available."""
            text.focus_set()
            shade()
            text.tag_remove("sel", "1.0", "end")
            idx = text.index(f"@{event.x},{event.y}")
            box = text.bbox(idx)
            if box and box[0] <= event.x <= box[0] + box[2]:
                names = text.tag_names(idx)
                if "missing" not in names:
                    for t in names:
                        if t.startswith("sym_"):
                            r = text.tag_ranges(t)
                            text.tag_add("sel", r[0], r[1])
                            to_clipboard(text.get(r[0], r[1]))
                            break
            return "break"

        def copy(event=None):
            try:
                to_clipboard(text.get("sel.first", "sel.last"))
            except tk.TclError:                  # nothing selected
                pass
            return "break"

        for seq in ("<Button-1>", "<Double-Button-1>", "<Triple-Button-1>"):
            text.bind(seq, pick)
        text.bind("<B1-Motion>", lambda e: "break")     # no drag-selecting
        text.bind("<Control-c>", copy)
        text.bind("<Control-C>", copy)
        win.bind("<FocusIn>", shade)       # follow a font change made meanwhile
        win.bind("<Escape>", lambda e: win.destroy())
        shade()

    def open_font_chooser(self):
        """A list of installed fonts: names in the default font, samples in each."""
        self.settle()
        current = self.vars["font"].get()
        if self.font_list is None:
            self.font_list = sorted(
                {f for f in self.installed if not f.startswith("@")},
                key=str.lower)
        # Hide Noto families except the ones we keep (and the current font)
        fonts = [f for f in self.font_list
                 if not f.startswith("Noto") or f in KEEP_NOTO or f == current]
        chosen = {"name": current}
        shown = []                         # the font on each line of the list

        win = tk.Toplevel(self.root)
        win.title("Choose font")
        win.transient(self.root)
        frm = ttk.Frame(win, padding=8)
        frm.pack(fill="both", expand=True)

        top = ttk.Frame(frm)
        top.pack(fill="x", pady=(0, 4))
        ttk.Label(top, text="Search").pack(side="left")
        search = tk.StringVar()
        entry = tk.Entry(top, textvariable=search, width=24,
                         selectbackground="#3399ff", selectforeground="white")
        entry.pack(side="left", padx=4)
        ttk.Label(frm, text="Click a font, then press Use this font"
                  ).pack(anchor="w", pady=(0, 4))

        box = ttk.Frame(frm)
        box.pack(fill="both", expand=True)
        text = tk.Text(box, width=62, height=18, wrap="none", cursor="arrow",
                       spacing1=3, spacing3=3, exportselection=False,
                       tabs=("210",))
        sb = ttk.Scrollbar(box, orient="vertical", command=text.yview)
        text.configure(yscrollcommand=sb.set)
        text.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        text.tag_configure("name", font="TkDefaultFont")   # names stay readable
        for i, family in enumerate(fonts):
            text.tag_configure(f"f{i}", font=(family, 12))
        index = {f: i for i, f in enumerate(fonts)}
        text.tag_configure("chosen", background="#3399ff", foreground="white")

        def mark():
            """Highlight the chosen font if it is in the list; return its line."""
            text.tag_remove("chosen", "1.0", "end")
            if chosen["name"] in shown:
                line = shown.index(chosen["name"]) + 1
                text.tag_add("chosen", f"{line}.0", f"{line}.end+1c")
                return line
            return None

        def fill():
            """Rebuild the list from the search text."""
            term = search.get().strip().lower()
            shown.clear()
            shown.extend(f for f in fonts if not term or term in f.lower())
            text.configure(state="normal")
            text.delete("1.0", "end")
            for f in shown:
                text.insert("end", f, "name")
                text.insert("end", "\t0 10 20 \u00bd E F mA\n", f"f{index[f]}")
            text.configure(state="disabled")
            mark()

        def pick(event):
            line = int(text.index(f"@{event.x},{event.y}").split(".")[0])
            if 1 <= line <= len(shown):
                chosen["name"] = shown[line - 1]
                mark()

        def use(*args):
            self.vars["font"].set(chosen["name"])
            win.destroy()

        text.bind("<Button-1>", pick)
        text.bind("<Double-Button-1>", lambda e: (pick(e), use()))
        search.trace_add("write", lambda *a: fill())

        buttons = ttk.Frame(frm)
        buttons.pack(fill="x", pady=(8, 0))
        ttk.Button(buttons, text="Cancel", command=win.destroy).pack(side="right")
        ttk.Button(buttons, text="Use this font", command=use).pack(
            side="right", padx=(0, 6))
        win.bind("<Return>", use)
        win.bind("<Escape>", lambda e: win.destroy())

        fill()
        line = mark()
        if line:
            text.see(f"{line}.0")
        entry.focus_set()
        win.wait_visibility()
        win.grab_set()
        self.root.wait_window(win)

    # ---- Reading the inputs ----
    def read_settings(self):
        """Return (Settings, errors). Settings is None if there are errors."""
        errors = []
        values = {}

        def bad(key, msg):
            self.entries[key].config(bg=PINK)
            errors.append(msg)

        for e in self.entries.values():
            e.config(bg=self.normal_bg)

        for key in FLOAT_KEYS:
            if key in ("custom_w", "custom_h") and self.vars["paper"].get() != "Custom...":
                continue                    # not used for a standard paper size
            text = self.committed[key]
            try:
                x = float(text)
                if not math.isfinite(x):
                    raise ValueError
                values[key] = x
            except ValueError:
                bad(key, f"{self.labels[key]}: '{text}' is not a number.")

        if not errors:
            v = values
            if v["vmax"] <= v["vmin"]:
                bad("vmax", "The maximum reading must be greater than the minimum.")
            if v["minor_step"] <= 0:
                bad("minor_step", "The minor step must be greater than zero.")
            elif v["major_step"] < v["minor_step"]:
                bad("major_step", "The major step must be at least the minor step.")
            else:
                ratio = v["major_step"] / v["minor_step"]
                if abs(ratio - round(ratio)) > 1e-6:
                    bad("major_step", "The major step must be a whole multiple "
                                      "of the minor step.")
            if v["radius"] <= 0:
                bad("radius", "The scale radius must be greater than zero.")
            if not 0 < v["sweep"] <= 360:
                bad("sweep", "The sweep must be above 0 and no more than 360 degrees.")
            if v["cut_left"] + v["cut_right"] <= 0 and not self.vars["no_cuts"].get():
                bad("cut_left", "The insert has no width.")
            if v["cut_above"] + v["cut_below"] <= 0 and not self.vars["no_cuts"].get():
                bad("cut_above", "The insert has no height.")
            for k in ("arc_width", "major_width", "minor_width", "cut_width"):
                if v[k] <= 0:
                    bad(k, f"{self.labels[k]} must be greater than zero.")
            for k in ("custom_w", "custom_h"):
                if k in v and v[k] <= 0:
                    bad(k, f"{self.labels[k]} must be greater than zero.")
            for k in ("margin_x", "margin_y"):
                if v[k] < 0:
                    bad(k, f"{self.labels[k]} cannot be negative.")
            if not 50 <= v["png_dpi"] <= 2400:
                bad("png_dpi", "The PNG resolution must be between 50 and 2400 dpi.")
            if v["bleed"] < 0:
                bad("bleed", f"{self.labels['bleed']} cannot be negative.")

        for key, label in AUTO_KEYS:
            if self.is_auto[key]:
                values[key] = None                  # automatic
                continue
            text = self.committed[key]
            try:
                x = float(text)
                if (not math.isfinite(x) or x < 0
                        or (x == 0 and key not in ALLOW_ZERO)):
                    raise ValueError
                values[key] = x
            except ValueError:
                bad(key, f"{label}: '{text}' is not a valid size.")

        if errors:
            return None, errors
        s = Settings(landscape=self.vars["landscape"].get(),
                     units_text=self.committed["units_text"].replace(NEWLINE, "\n"),
                     scale_style=self.vars["scale_style"].get(),
                     numbers_pos=self.vars["numbers_pos"].get(),
                     auto_fit=self.vars["auto_fit"].get(),
                     labels=[t.replace(NEWLINE, "\n") for t in self.label_committed],
                     font=self.vars["font"].get(),
                     bg=self.colour_vars["bg"].get(),
                     fg=self.colour_vars["fg"].get(),
                     no_cuts=bool(self.vars["no_cuts"].get()),
                     labels_follow=bool(self.vars["labels_follow"].get()),
                     labels_upright=bool(self.vars["labels_upright"].get()),
                     reverse=bool(self.vars["reverse"].get()),
                     pivot_above=bool(self.vars["pivot_above"].get()),
                     paper=self.vars["paper"].get(),
                     h_pos=self.vars["position"].get().split(",")[0],
                     v_pos=self.vars["position"].get().split(",")[1],
                     **values)
        return s, []

    # ---- Saving and loading designs ----
    def design_dir(self):
        return str(self.base_dir / "designs")

    def set_title(self):
        name = f" - {os.path.basename(self.current_file)}" if self.current_file else ""
        self.root.title(f"{APP_NAME} {VERSION}" + name)

    def settle(self):
        """Commit any box that is still being edited."""
        for key in self.entries:
            if self.has_focus(key):
                self.commit(key)
        for i, e in enumerate(self.label_entries):
            if self.root.focus_get() is e:
                self.label_commit(i)

    def record(self):
        """Remember the design as it is now, if it differs from the last step."""
        if self.restoring:
            return
        data = self.state()
        if self.undo_pos >= 0 and self.undo_stack[self.undo_pos] == data:
            return
        del self.undo_stack[self.undo_pos + 1:]     # a new change ends any redo
        self.undo_stack.append(data)
        if len(self.undo_stack) > UNDO_LEVELS + 1:
            self.undo_stack.pop(0)
        self.undo_pos = len(self.undo_stack) - 1

    def restore(self, data):
        """Put a snapshot back into the boxes."""
        def page():
            return (self.vars["landscape"].get(), self.vars["paper"].get(),
                    self.committed["custom_w"], self.committed["custom_h"])
        before = page()
        self.restoring = True
        try:
            self.apply_design(data, [])
        finally:
            self.restoring = False
        self.undo_stack[self.undo_pos] = self.state()   # match the boxes exactly
        self.canvas.focus_set()
        self.schedule(50)
        if page() != before:
            self.orientation_changed()                  # the sheet changed shape

    def undo(self, event=None):
        self.settle()
        s, errors = self.read_settings()
        if errors:                       # put back the last valid design
            self.restore(self.undo_stack[self.undo_pos])
            self.load_notes = ["Undone."]
            return "break"
        self.record()                    # keep the change just made, so it can be undone
        if self.undo_pos <= 0:
            self.show_messages(["Nothing to undo."])
            return "break"
        self.undo_pos -= 1
        self.restore(self.undo_stack[self.undo_pos])
        self.load_notes = ["Undone."]
        return "break"

    def redo(self, event=None):
        self.settle()
        if self.undo_pos < 0 or self.undo_pos >= len(self.undo_stack) - 1:
            self.show_messages(["Nothing to redo."])
            return "break"
        self.undo_pos += 1
        self.restore(self.undo_stack[self.undo_pos])
        self.load_notes = ["Redone."]
        return "break"

    def design_data(self):
        self.settle()
        return self.state()

    def state(self):
        """The design as a dictionary, without finishing any box being edited."""
        data = {"version": 1}
        for key in DESIGN_TEXT_KEYS:
            data[key] = self.committed[key]
        for key, _ in AUTO_KEYS:
            data[key] = None if self.is_auto[key] else self.committed[key]
        for key in DESIGN_CHOICES:
            data[key] = self.vars[key].get()
        for key in DESIGN_BOOLS:
            data[key] = bool(self.vars[key].get())
        data["labels"] = list(self.label_committed)
        data["font"] = self.vars["font"].get()
        data["bg"] = self.colour_vars["bg"].get()
        data["fg"] = self.colour_vars["fg"].get()
        data["h_pos"], data["v_pos"] = self.vars["position"].get().split(",")
        return data

    def save_design(self):
        """Save the design. Returns True if a file was written."""
        data = self.design_data()
        initial = os.path.basename(self.current_file) if self.current_file else ""
        path = filedialog.asksaveasfilename(
            initialdir=self.design_dir(), initialfile=initial,
            defaultextension=".meter",
            filetypes=[("Meter designs", "*.meter"), ("All files", "*")])
        if not path:
            return False
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
        except OSError as exc:
            self.show_messages([f"Could not save the design: {exc}"])
            return False
        self.current_file = path
        self.set_title()
        self.show_messages([f"Saved {os.path.basename(path)}."])
        return True

    def load_design(self):
        path = filedialog.askopenfilename(
            initialdir=self.design_dir(),
            filetypes=[("Meter designs", "*.meter"), ("All files", "*")])
        if not path:
            return
        name = os.path.basename(path)
        try:
            with open(path, encoding="utf-8") as f:
                raw = f.read()
        except (OSError, ValueError) as exc:
            self.show_messages([f"Could not read {name}: {exc}",
                                "The current design is unchanged."])
            return
        lines = raw.splitlines()
        try:
            data = json.loads(raw)
        except json.JSONDecodeError as exc:
            msgs = [f"Could not read {name}: {exc.msg} at line {exc.lineno}."]
            for n in (exc.lineno - 1, exc.lineno):
                if 1 <= n <= len(lines):
                    msgs.append(f"  line {n}: {lines[n - 1].strip()}")
            msgs.append("The current design is unchanged.")
            self.show_messages(msgs)
            return
        if not isinstance(data, dict):
            self.show_messages([f"{name} is not a meter design file.",
                                "The current design is unchanged."])
            return
        notes = self.apply_design(data, lines)
        self.current_file = path
        self.set_title()
        self.load_notes = [f"Loaded {name}."] + notes
        self.schedule(50)

    def apply_design(self, data, lines):
        """Put a design's settings into the boxes. Returns notes about anything
        that was missing or unreadable and so took its default.

        lines: the file's text, one string per line, used to quote the
        offending line in the notes."""
        notes = []

        def where(key):
            for n, t in enumerate(lines, 1):
                if t.strip().startswith(f'"{key}"'):
                    return f"line {n}: {t.strip()}"
            return "missing line"

        # Ordinary text boxes
        for key in DESIGN_TEXT_KEYS:
            value = data.get(key)
            if isinstance(value, (str, int, float)) and not isinstance(value, bool):
                text = str(value)
            else:
                text = self.defaults[key]
                notes.append(f"{self.labels[key]}: {where(key)}; default used.")
            self.vars[key].set(text)
            self.committed[key] = text
            self.show_grey(key)
        self.prev_left = self.committed["cut_left"]

        # Sizes that can be automatic
        for key, label in AUTO_KEYS:
            value = data.get(key)
            manual = (isinstance(value, (str, int, float))
                      and not isinstance(value, bool))
            if key not in data:
                notes.append(f"{label}: missing line; set to auto.")
            elif value is not None and not manual:
                notes.append(f"{label}: {where(key)}; set to auto.")
            if manual:
                text = str(value)
                self.is_auto[key] = False
                self.auto_flags[key].set(False)
                self.vars[key].set(text)
                self.committed[key] = text
            else:
                self.is_auto[key] = True
                self.auto_flags[key].set(True)
                if self.calc.get(key):
                    self.vars[key].set(self.calc[key])
            self.show_grey(key)

        # Drop-downs and tick-boxes
        for key, (allowed, default) in DESIGN_CHOICES.items():
            value = data.get(key)
            if value not in allowed:
                value = default
                notes.append(f"{key}: {where(key)}; '{default}' used.")
            self.vars[key].set(value)
        for key, default in DESIGN_BOOLS.items():
            value = data.get(key)
            if not isinstance(value, bool):
                value = default
                notes.append(f"{key}: {where(key)}; default used.")
            self.vars[key].set(value)

        # Colours
        for key, default in (("bg", ""), ("fg", "#000000")):
            value = data.get(key)
            if isinstance(value, str) and (re.fullmatch(r"#[0-9a-fA-F]{6}", value)
                                           or (key == "bg" and value == "")):
                self.colour_vars[key].set(value.lower())
            else:
                self.colour_vars[key].set(default)
                notes.append(f"Colour {key}: {where(key)}; default used.")

        # Position on the sheet
        h, v = data.get("h_pos"), data.get("v_pos")
        if h in ("left", "middle", "right") and v in ("top", "middle", "bottom"):
            self.vars["position"].set(f"{h},{v}")
        else:
            self.vars["position"].set("middle,middle")
            notes.append(f"Position: {where('h_pos')}; middle used.")

        # Font
        value = data.get("font")
        if not isinstance(value, str) or not value:
            value = self.default_font
            notes.append(f"Font: {where('font')}; {value} used.")
        elif value != "Sans" and value not in self.installed:
            notes.append(f"Font '{value}' is not installed here; "
                         f"{self.default_font} used.")
            value = self.default_font
        self.vars["font"].set(value)

        # Tick labels
        self.rebuild_labels()
        defaults = self.label_defaults
        labels = data.get("labels")
        if (isinstance(labels, list) and len(labels) == len(defaults)
                and all(isinstance(t, str) for t in labels)):
            chosen = labels
        else:
            chosen = list(defaults)
            notes.append(f"Tick labels: {where('labels')} (missing, or not "
                         "matching the range); default numbers used.")
        for i, text in enumerate(chosen):
            self.label_vars[i].set(text)
            self.label_committed[i] = text
            self.label_entries[i].config(fg=GREY if text == defaults[i] else "black")
        return notes

    def output_settings(self):
        """Settle the boxes and read them. Returns (settings, stem), or
        (None, None) after showing the problems."""
        self.settle()
        s, errors = self.read_settings()
        if errors:
            self.show_messages(["Output not written until these are corrected:"]
                               + errors)
            return None, None
        if self.current_file:
            stem = os.path.splitext(os.path.basename(self.current_file))[0]
        else:
            stem = "scale_label"
        return s, stem

    def write_pdf(self):
        """Write the current design to a true-size PDF."""
        s, stem = self.output_settings()
        if s is None:
            return
        path = filedialog.asksaveasfilename(
            initialdir=str(self.base_dir / "output"), initialfile=stem + ".pdf",
            defaultextension=".pdf", filetypes=[("PDF files", "*.pdf")])
        if not path:
            return
        try:
            warnings = make_pdf(s, path)
        except Exception as exc:
            self.show_messages([f"Could not write the PDF: {exc}"])
            return
        self.show_messages([f"Written {os.path.basename(path)}."] + warnings)

    def write_png(self):
        """Write the whole sheet as a PNG, at a resolution asked for here."""
        s, stem = self.output_settings()
        if s is None:
            return
        path = filedialog.asksaveasfilename(
            initialdir=str(self.base_dir / "output"), initialfile=stem + ".png",
            defaultextension=".png", filetypes=[("PNG images", "*.png")])
        if not path:
            return
        dpi = simpledialog.askfloat(
            "PNG resolution", "Resolution (dots per inch):",
            parent=self.root, initialvalue=s.png_dpi,
            minvalue=50, maxvalue=2400)
        if dpi is None:                        # cancelled
            return
        text = f"{dpi:g}"
        self.vars["png_dpi"].set(text)         # remembered, and saved with the design
        self.committed["png_dpi"] = text
        self.show_grey("png_dpi")
        s.png_dpi = dpi
        try:
            warnings = make_png(s, path)
        except Exception as exc:
            self.show_messages([f"Could not write the PNG: {exc}"])
            return
        self.show_messages([f"Written {os.path.basename(path)}."] + warnings)

    def restore_defaults(self):
        """Back to the start-up state, including zoom and view."""
        if not messagebox.askyesno("Restore defaults",
                                   "Restore all settings to their defaults?"):
            return
        self.canvas.focus_set()
        self.apply_design({}, [])          # an empty design gives every default
        self.calc_chord = ""
        self.calc_radius = ""
        self.base_ppm = BASE_PPM
        self.zoom.set(100)
        self.recentre = True               # re-centre even if the zoom was 100
        self.current_file = None
        self.set_title()
        self.load_notes = ["Defaults restored."]
        self.schedule(50)

    def exit_app(self):
        """Ask whether to save, then close."""
        self.settle()
        answer = messagebox.askyesnocancel("Exit", "Save the design before exiting?")
        if answer is None:                 # Cancel
            return
        if answer and not self.save_design():
            return                         # the save dialog was cancelled
        if self.pending is not None:
            self.root.after_cancel(self.pending)
        self.root.destroy()

    # ---- Zoom ----
    def zoom_percent(self):
        return int(round(self.zoom.get()))

    def zoom_changed(self, *args):
        self.zoom_text.set(f"{self.zoom_percent()}%")
        self.recentre = True
        self.schedule(ZOOM_MS)

    def fit_zoom(self):
        """Fit the page to the canvas with a border, and call that 100%."""
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        page_w, page_h = self.page_mm
        m = 2 * FIT_MARGIN_PX
        if cw <= m or ch <= m:
            return                      # canvas too small to fit anything into
        self.base_ppm = min((cw - m) / page_w, (ch - m) / page_h)
        self.zoom.set(100)
        self.recentre = True            # re-centre even if the zoom was already 100
        self.schedule(ZOOM_MS)

    # ---- Drawing the preview ----
    def schedule(self, delay):
        if self.pending is not None:
            self.root.after_cancel(self.pending)
        self.pending = self.root.after(delay, self.redraw)

    def show_messages(self, lines):
        t = self.messages
        t.config(state="normal")
        t.delete("1.0", "end")
        t.insert("end", "\n".join(lines))
        t.config(state="disabled")

    def redraw(self):
        self.pending = None
        s, errors = self.read_settings()
        if errors:
            self.show_messages(["Preview not updated until these are corrected:"]
                               + errors)
            return
        self.record()
        ppm = self.base_ppm * self.zoom_percent() / 100
        page_w, page_h = page_size(s)
        self.page_mm = (page_w, page_h)
        w, h = round(page_w * ppm), round(page_h * ppm)
        surface = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
        ctx = cairo.Context(surface)
        ctx.set_source_rgb(1, 1, 1)
        ctx.paint()
        ctx.scale(ppm, ppm)
        try:
            warnings = draw_scale(ctx, s)
        except Exception as exc:          # warn but carry on
            warnings = [f"Drawing error: {exc}"]
        try:
            self.show_auto_values(resolved_sizes(s))
        except Exception as exc:
            warnings.append(f"Could not work out the automatic sizes: {exc}")
        buf = io.BytesIO()
        surface.write_to_png(buf)
        self.image = tk.PhotoImage(data=base64.b64encode(buf.getvalue()))
        cw = self.canvas.winfo_width()
        ch = self.canvas.winfo_height()
        ox = max(0, (cw - w) // 2)          # centre when smaller than the view
        oy = max(0, (ch - h) // 2)
        self.canvas.delete("all")
        self.canvas.create_image(ox, oy, anchor="nw", image=self.image)
        self.canvas.config(scrollregion=(0, 0, max(w, cw), max(h, ch)))
        if self.recentre:                   # only a zoom change re-centres
            self.recentre = False
            self.canvas.update_idletasks()
            self.canvas.xview_moveto(max(0, (w - cw) / 2) / max(w, cw))
            self.canvas.yview_moveto(max(0, (h - ch) / 2) / max(h, ch))
        lines = self.load_notes + (warnings or ["No warnings."])
        self.load_notes = []
        self.show_messages(lines)


if __name__ == "__main__":
    root = tk.Tk()
    App(root)
    root.mainloop()
