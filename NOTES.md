# MeterScales: project notes

# MeterScales: project notes

Version: 0.8.1 (keep in step with VERSION in resources.py)
Licence: GPL-3.0 (LICENSE.txt). Repository: https://github.com/Peter0312/MeterScales

## What it is, and who it is for
A Linux desktop program that draws true-size replacement scale labels for
analogue pointer meters, written as PDF or PNG. Used by the author and
possibly other hobbyists and meter restorers. Linux only; a free Windows
program (Tonne Meter) already covers that audience.

## Must always be true
- The preview, the PDF and the PNG come from one drawing routine, so they match.
- Problems produce a warning and still draw. Nothing fails silently.
- Output is at true size. Printing is the user's job; there is no print button.
- Only standard Python, Tkinter and pycairo. No other dependencies.
- Single font for all text. A missing glyph prints as the font's box.

## Files
- scale_label.py: drawing, auto-fit, warnings, PDF and PNG writers. No window code.
- scale_gui.py: the window, boxes, preview, dialogs, undo, save and load.
- resources.py: paper sizes, symbols, tooltip texts, version.
- help.txt: shown by Help (F1). Lines starting "# " are headings.
- designs/ (own designs; examples/ is uploaded), output/ (not uploaded).

## Design decisions (the reasons matter)
- Settings are a dataclass. The GUI builds one from its boxes for every redraw.
- Sizes marked auto are None in Settings and calculated from the scale radius.
- Boxes commit on losing focus, not per keystroke. Grey text means default.
- Line breaks in labels are stored as the marker character (U+23CE) and
  converted to real newlines only when building Settings.
- Undo works by snapshotting the dictionary used for saving designs.
- Cut lines are always black. The pivot cross is black unless cut lines are off.
- The insert is centred on the sheet by position grid and margins; with cut lines
  off the artwork itself is placed.
- Auto-fit tests warning text for "outside the insert" and "pivot cutout".
  FRAGILE: if those warning wordings change, update fit_radius too.
- Pivot above the scale: the drawing is made the usual way up and turned 180
  degrees about the insert's centre (the artwork's centre if cut lines are off).
  layout_dists() swaps left/right and above/below so the boxes keep their
  meaning on the finished label. The minimum stays at the left, because the
  direction flips when pivot_above is set. Labels are drawn upside down first.
  Version 0.8.0. Tested by geometry only, with a recording stand-in for cairo.

## Known quirks of Tk on this system
- Tk variable traces fire even when the same value is set.
- A disabled Entry swallows clicks, so tooltips on locked boxes need care.
- Entry boxes have built-in key meanings; Ctrl+Z, Ctrl+Y and Ctrl+Shift+Z are
  overridden at class level so they don't insert text.
- The notebook's white border came from the root window's colour, not the notebook.
- Hand edits that selected too much have deleted whole methods twice.

## Parked ideas
- Split scale_gui.py into modules (font chooser, calculator, symbols, undo).
- Automated tests for auto-fit, PNG resolution, save and load.

## Version history
- 0.1.0 first release; 0.2.0 PNG and output folder; 0.3.0 multi-line labels;
  0.4.0 colours and bleed; 0.5.0 labels follow the scale; 0.6.0 upright
  option and reversed direction; 0.7.0 undo and redo; 0.8.0 pivot above the scale;
  0.8.1 tooltips for all controls.
