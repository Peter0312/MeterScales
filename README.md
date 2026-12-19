# MeterScales: meter scale label designer
Version 0.8.1

A desktop program for designing replacement scale labels for analogue meters with pointers. You enter the dimensions of the meter and the range of the scale. The program draws a curved scale with tick marks and numbers, with optional cut lines, at true size, and writes it to a PDF or PNG ready to print.

![Screenshot](docs/screenshot.png)

A step-by-step [worked example (PDF)](WorkedExample.pdf) shows the program being used to make a new scale for a 50 µA panel meter.

## Features

- Live preview that always matches the PDF, with zoom and fit-to-canvas
- Scale range, major and minor steps, and editable tick labels (for example E and F on a fuel gauge)
- Multi-line scale and tick labels
- Tick labels that follow the scale, with an option to keep lower labels upright
- Sweep angle entered directly, or calculated from a measured chord
- Scales that read clockwise or anticlockwise
- Scale can be inverted, with the pivot above the scale
- Cut lines for the card, with a pivot cutout and slot so the card slides in past the movement, or cut lines switched off for plates of any shape
- Automatic sizing from the scale radius, with an option to fit the radius to the card
- Background and foreground colours, with a print bleed
- Undo and redo (Ctrl+Z, Ctrl+Y)
- Choice of paper size (A4, A5, A6, B5, Letter, Half Letter, 4 x 6, 5 x 7 and 8 x 10 in, or custom) and a 3 x 3 position grid, so one sheet can carry several labels
- Output as a true-size PDF, or as a PNG of the whole sheet at a chosen resolution (default 300 dpi)
- Font chooser, symbols window, tooltips and a built-in help window (F1)
- Save and load designs as `.meter` files

## Requirements

- Linux with Python 3 (developed on Python 3.12)
- Tkinter
- pycairo

On Debian, Ubuntu and Linux Mint:

```bash
sudo apt install python3-tk python3-cairo
```

## Running it

From the program folder:

```bash
python3 scale_gui.py
```

Press F1, or the Help button, for a walkthrough of designing a label from an existing meter.

## Files and folders

| Item | Purpose |
|---|---|
| `scale_gui.py` | The window |
| `scale_label.py` | The drawing and PDF code |
| `resources.py` | Paper sizes, symbols and tooltip texts |
| `help.txt` | Text shown by the Help button |
| `WorkedExample.pdf` | A worked example of using the program |
| `NOTES.md` | Design notes for anyone working on the code |
| `docs/` | The screenshot used in this README |
| `designs/` | Saved designs, created by the program |
| `designs/examples/` | Example designs to try using 'Load design' |
| `output/` | PDF and PNG files written by Write PDF and Write PNG |

If the program folder is not writable, designs and output files are saved in `~/meterscales` instead, and a note appears in the Warnings box.

## Printing

Print the PDF at 100% or "Actual size", on the paper size chosen in the program. Do not use "fit to page" or "shrink to fit". Some PDF viewers remember a paper size from an earlier job, so check it in the print dialog. After printing, measure one dimension with a ruler before cutting.

For a PNG, print or order it at the sheet size you chose in the program. The resolution (300 dpi by default) is recorded in the PNG file. Check the printed size with a ruler, as for a PDF.

You can also print from the command line, which states the paper size and scaling explicitly. Replace the printer name and file name with your own (`lpstat -p` lists printers). The media option should match your paper:

```bash
lp -d PRINTERNAME -o media=A4 -o print-scaling=none file.pdf
```

Many printers cannot print to the edge of the sheet. The program keeps the label 10 mm clear of each edge by default. You can change this under 'Unprintable margins' on the Advanced options tab.

## Known limits

- Developed and tested on Linux Mint with a Brother HL-1240 laser printer. Other systems and printers are untested.
- The tick-box appearance is drawn by the program on Linux only.
- Ctrl+Z and Ctrl+Y undo and redo up to 50 changes to the design. There is no warning about unsaved changes except when you press Exit.
- A character missing from the chosen font prints as a box in the pdf. The Symbols window greys any symbols which are missing in the selected font.
- Noto font families other than Noto Sans, Noto Serif and Noto Mono are hidden in the font list.

## Licence

Copyright (C) 2026 Peter0312.

This program is free software: you can redistribute it and modify it under the terms of the GNU General Public License, version 3, as published by the Free Software Foundation. It is distributed in the hope that it will be useful, but without any warranty. All files in this project, including the documentation and example designs, are covered by the same licence. See the `LICENSE.txt` file for the full text.
