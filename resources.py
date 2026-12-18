"""Reference data for the meter scale label program: paper sizes,
symbols for the Symbols window, and the tooltip texts.

All lengths are in millimetres."""

APP_NAME = "MeterScales"
VERSION = "0.8.1"


# Paper sizes in mm, width x height in portrait
PAPER_SIZES = {
    "A4": (210, 297),
    "A5": (148, 210),
    "A6": (105, 148),
    "B5": (176, 250),
    "Letter": (215.9, 279.4),
    "Half Letter": (139.7, 215.9),
    "4 x 6 in": (101.6, 152.4),
    "5 x 7 in": (127, 177.8),
    "8 x 10 in": (203.2, 254),
}


# Symbols offered by the Symbols window: (group heading, symbols)
SYMBOLS = [
    ("Units", "Ω µ ° ‰ % ′ ″"),
    ("Maths", "± ∓ × ÷ − ≈ ≠ ≤ ≥ ∞ √ π Δ Σ"),
    ("Greek", "α β γ δ ε θ λ φ ω"),
    ("Fractions", "½ ¼ ¾ ⅓ ⅔ ⅛"),
    ("Superscripts and subscripts",
     "⁰ ¹ ² ³ ⁴ ⁵ ⁶ ⁷ ⁸ ⁹ ⁻  ₀ ₁ ₂ ₃ ₄ ₅ ₆ ₇ ₈ ₉"),
    ("Arrows", "← → ↑ ↓ ↔"),
    ("Electrical", "⏚ ⎓ ∿"),
    ("Line break", "⏎"),
]


# Tooltip texts. A tip can be plain text, or a function that returns text.
TIPS = {
    "vmin": "Reading at the start of the scale, usually zero. Use a negative "
            "number for a zero-centre meter.",
    "vmax": "Reading at the end of the scale (full scale).",
    "major_step": "Interval between the numbered ticks. It must be a "
                  "multiple of the minor step.",
    "sweep": "Total angle the pointer sweeps from the minimum mark to the "
             "maximum mark. If you only have the "
             "chord length, use Calculate...",
    "cut_left": "Distance from the pivot to the left edge of the insert."
                " The right setting defaults to this unless you specify a "
                "different value.",
    "cut_right": "Distance from the pivot to the right edge of the insert. "
                 "It should differ from Left only if the pivot is off centre.",
    "cut_above": "Distance up from the pivot to the top edge of the insert.",
    "cut_below": "Distance down from the pivot to the bottom edge of the "
                 "insert. A negative value puts the edge above the pivot.",
    "arc_width": "Thickness of the scale arc.",
    "major_width": "Thickness of the major ()labelled) tick marks.",
    "minor_width": "Thickness of the minor (subsidiary) tick marks.",
    "cut_width": "Thickness of the cut lines which mark the edges of the insert.",
    "scale_style": "single: one arc, with the ticks hanging inward. double: "
                   "a second arc at the inner ends of the minor ticks. "
                   "ticks: ticks only, with no arc. none: tick labels and "
                   "scale label only.",
    "numbers_pos": "Whether the tick labels sit inside the scale, towards "
                   "the pivot, or outside it.",
    "orientation": "Landscape or portrait sheet. The preview refits to the "
                   "new orientation.",
    "zoom": "Zooms the preview only. The output is not affected.",
    "fit": "Fits the whole page to the preview window. That size is then set "
           "as 100% zoom.",
    "save": "Saves all the settings as a .meter file in the designs folder. "
            "Shortcut: Ctrl+S.",
    "load": "Loads a saved design. Shortcut: Ctrl+O. Examples are in the "
            "designs/examples folder.",
    "write_pdf": "Writes the label as a true-size PDF to the output folder.",
    "write_png": "Writes the whole sheet as a true-size PNG to the output "
                 "folder. You are asked to confirm the resolution.",
    "restore": "Puts every setting back to its starting value. Ctrl+Z "
               "undoes it.",
    "exit": "Closes the program. It asks whether to save the design first.",
    "pivot_above": "For meters with the scale below the pivot (i.e. inverted). "
                   "The pivot cutout and its slot open towards the top edge.",
    "reverse": "Puts the minimum reading at the right-hand end of the scale "
               "and the maximum at the left. ",
    "labels_follow": "Turns each tick label to follow the curve of the "
                     "scale, with its top pointing away from the pivot. The "
                     "scale label stays horizontal. On sweeps wider than 180 "
                     "degrees, labels below the pivot will be upside down "
                     "unless 'Keep lower labels upright' is ticked.",
    "labels_upright": "Only has an effect with 'Labels follow the scale'. "
                      "Turns labels that lie below the level of the pivot "
                      "through 180 degrees, so they are not inverted. ",
    "bg": "Background colour of the label. It fills the insert, running a "
          "little beyond the cut lines and the pivot cutout(the Background bleed). "
          "With cut lines disabled it fills the whole sheet. Reset removes "
          "the fill.",
    "fg": "Colour of the scale, ticks, tick labels and scale label. Cut lines "
          "are always black.",
    "bleed": "How far the background fill extends beyond the cut lines, "
             "including into the pivot cutout, so that a cut which wanders "
             "slightly still lands on colour. Set 0 for none.",
    "units_text": "Text printed above the pivot, for example mA. Double-click "
                  "the box to enter more than one line.",
    "png_dpi": "Resolution used when the output is written as a PNG. The "
               "PNG is the whole sheet at true size, so a print service "
               "should print it at the sheet size. 300 is standard; use 600 "
               "for finer detail.",
    "no_cuts": "Disables all cut lines, so the label can be cut to fit any "
               "shape of meter plate. The pivot cross stays.",
    "help": "Open the help window: what the program does, and a "
            "walkthrough for copying an existing meter. Shortcut: F1.",
    "paper": "Size of the sheet you intend to print on. The output pdf or png is set to this "
             "size, so set your printer to 100% or 'Actual size'.",
    "custom": "Width and height of the sheet. Used only when the paper size "
              "is set to Custom.",
    "position": "Where the insert sits on the sheet. You can use this to print "
                "several labels on one sheet to save paper.",
    "margin_x": "Border at the left and right edges where your printer "
                "cannot print.",
    "margin_y": "Border at the top and bottom edges where your printer "
                "cannot print.",
    "symbols": "Opens a window of symbols that are not on a standard "
               "keyboard, to copy and paste into a label.",
    "font": "Typeface for the tick labels and the scale label. The PDF "
            "embeds it, so it prints correctly on any computer. A font that "
            "lacks a character may show a blank or square in its place.",
    "major_len": "Length of the longer, labelled tick marks, drawn inward "
                 "from the scale arc.\nAutomatic: scale radius / 15.",
    "minor_len": "Length of the shorter tick marks between the labelled ones. "
                 "In 'double' style the inner arc sits at this depth.\n"
                 "Automatic: scale radius / 30.",
    "number_size": "Height of the tick label text. It also sets the size of "
                   "the pivot cross.\nAutomatic: scale radius / 18.",
    "number_gap": "Distance between the scale and its tick labels.\n"
                  "Inside: from the end of the major tick to the centre of "
                  "the tick label. Outside: from the arc to the centre of "
                  "the tick label.\nAutomatic: scale radius / 22.5.",
    "units_size": "Height of the scale label text (for example mA).\n"
                  "Automatic: scale radius / 15.",
    "units_dist": "Distance of the scale label from the pivot towards the "
                  "scale, on the vertical centre line.\nAutomatic: half the "
                  "scale radius.",
    "clearance_radius": "Radius of the semicircular cutout around the pivot, "
                        "leaving room for the meter movement. A slot of the "
                        "same width runs away from the scale to the edge "
                        "of the insert, so the insert can slide past the "
                        "movement.\n"
                        "Automatic: 12.5% of the scale's end-to-end width.",
    "fit_margin": "Clear space left between the scale and the cut lines when "
                  "Auto-fit is on.\n"
                  "Automatic: 5.5% of the scale's end-to-end width.",
    "minor_step": "Numerical interval between the small tick marks. The major "
                  "step must be a whole multiple of it.",
    "auto_fit": "Chooses the largest scale radius that fits inside the insert, "
                "with a margin, keeping the sweep angle. The Scale radius box "
                "is locked while this is activated. Not available while cut "
                "lines are disabled, because there is then no insert to fit.",
    "tick_label_box": "Overtype to change this tick label, for example E or F "
                      "on a fuel gauge. Leave it blank to hide the label; the "
                      "tick mark stays. Double-click to enter more than one "
                      "line.",
    "calculate": "Work out the sweep angle from a chord measured on an "
                 "existing scale.",
}
