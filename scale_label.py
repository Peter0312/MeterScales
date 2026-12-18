import math
import struct
import zlib
from dataclasses import dataclass, field
from typing import Optional
import cairo
from resources import PAPER_SIZES

MM = 72 / 25.4                 # PDF units are points; this converts mm to points

@dataclass
class Settings:
    # Page
    landscape: bool = True
    paper: str = "A4"          # a name from PAPER_SIZES; anything else = custom
    custom_w: float = 210      # used when the paper is not in the table
    custom_h: float = 297
    h_pos: str = "middle"      # "left", "middle" or "right" on the sheet
    v_pos: str = "middle"      # "top", "middle" or "bottom"
    margin_x: float = 10       # unprintable border at left and right edges, mm
    margin_y: float = 10       # unprintable border at top and bottom edges, mm
    no_cuts: bool = False      # True: draw no cut lines; place the artwork itself
    png_dpi: float = 300       # resolution of PNG output, dots per inch
    bg: str = ""               # background colour "#rrggbb"; "" means no fill
    fg: str = "#000000"        # colour of the scale, ticks and labels
    bleed: float = 1           # the fill extends this far beyond the cut lines, mm
    labels_follow: bool = False   # True: tick labels turn to follow the scale
    labels_upright: bool = False  # True: labels lower than the pivot are turned upright
    reverse: bool = False         # True: the minimum is at the right-hand end
    pivot_above: bool = False     # True: the pivot is above the scale
    # Scale (all lengths in mm, angles in degrees)
    radius: float = 90         # radius of the scale arc
    sweep: float = 90          # total sweep, centred on vertical
    chord: float = 0           # if above 0, sweep is calculated from this
    vmin: float = 0
    vmax: float = 100
    major_step: float = 10     # value spacing of numbered ticks
    minor_step: float = 2      # value spacing of minor ticks
    hidden_numbers: list = field(default_factory=list)  # numbers left off
    labels: list = field(default_factory=list)  # text per major tick; "" hides it
    scale_style: str = "single"    # "single", "double" or "ticks"
    numbers_pos: str = "inside"    # "inside" or "outside"
    font: str = "Sans"             # font family for tick labels and scale label
    # Sizes that are automatic (from the radius) when left as None
    major_len: Optional[float] = None     # radius / 15
    minor_len: Optional[float] = None     # radius / 30
    number_size: Optional[float] = None   # radius / 18
    number_gap: Optional[float] = None    # radius / 22.5
    # inside: end of major tick to centre of number
    # outside: arc to centre of number
    # Line widths (fixed)
    arc_width: float = 0.4
    major_width: float = 0.4
    minor_width: float = 0.2
    # Insert: distances from the pivot to the cut lines
    cut_left: float = 90
    cut_right: float = 90
    cut_above: float = 95
    cut_below: float = 30
    clearance_radius: Optional[float] = None   # 12.5% of the chord
    cut_width: float = 0.2
    # Scale label (the units text)
    units_text: str = "mA"
    units_size: Optional[float] = None    # radius / 15
    units_dist: Optional[float] = None    # radius / 2, from the pivot towards the scale
    # Auto-fit
    auto_fit: bool = False
    fit_margin: Optional[float] = None    # 7 mm per 127.3 mm of chord

def auto(value, default):
    """Use the typed value, or the automatic one if it was left blank."""
    return default if value is None else value

def parse_colour(text, default):
    """'#rrggbb' as (r, g, b) between 0 and 1, or the default if not valid."""
    t = (text or "").lstrip("#")
    try:
        if len(t) == 6:
            return tuple(int(t[i:i + 2], 16) / 255 for i in (0, 2, 4))
    except ValueError:
        pass
    return default

def polys_overlap(p, q):
    """True if two convex four-cornered shapes overlap (touching is not overlap)."""
    for poly in (p, q):
        for i in range(len(poly)):
            ax, ay = poly[i]
            bx, by = poly[(i + 1) % len(poly)]
            nx, ny = ay - by, bx - ax            # an axis to test along
            pa = [nx * x + ny * y for x, y in p]
            qa = [nx * x + ny * y for x, y in q]
            if max(pa) <= min(qa) or max(qa) <= min(pa):
                return False                     # a gap along this axis
    return True

def page_size(s):
    """Page width and height in mm, for the chosen paper and orientation."""
    w, h = PAPER_SIZES.get(s.paper, (s.custom_w, s.custom_h))
    w, h = min(w, h), max(w, h)        # sizes are held as portrait
    return (h, w) if s.landscape else (w, h)


def layout_dists(s):
    """Insert distances (left, right, above, below) from the pivot, as the
    drawing sees them. With the pivot above the scale the drawing is made the
    usual way up and then turned through 180 degrees, so the pairs swap."""
    if s.pivot_above:
        return s.cut_right, s.cut_left, s.cut_below, s.cut_above
    return s.cut_left, s.cut_right, s.cut_above, s.cut_below


def max_cut(s):
    """Largest insert (width, height) that stays inside the safe margins, mm."""
    page_w, page_h = page_size(s)
    return page_w - 2 * s.margin_x, page_h - 2 * s.margin_y


def artwork_extent(s, radius=None):
    """Bounding box [x0, y0, x1, y1] of the printed artwork, measured with the
    pivot at (0, 0). Used to place the label when there are no cut lines."""
    page_w, page_h = page_size(s)
    surface = cairo.PDFSurface(None, page_w * MM, page_h * MM)   # output discarded
    ctx = cairo.Context(surface)
    ctx.scale(MM, MM)
    bounds = []
    draw_label(ctx, s, radius, pivot=(0, 0), extent=bounds)
    return bounds


def pivot_position(s, radius=None):
    """Pivot position on the page, from the chosen position on the sheet.

    The insert is placed when there are cut lines; otherwise the artwork is."""
    page_w, page_h = page_size(s)
    mx, my = s.margin_x, s.margin_y
    if s.no_cuts:
        ex0, ey0, ex1, ey1 = artwork_extent(s, radius)
        w, h = ex1 - ex0, ey1 - ey0
        off_x, off_y = -ex0, -ey0          # pivot measured from the artwork's corner
    else:
        left, right, above, below = layout_dists(s)
        w = left + right
        h = above + below
        off_x, off_y = left, above
    x0 = {"left": mx, "right": page_w - mx - w}.get(s.h_pos, (page_w - w) / 2)
    y0 = {"top": my, "bottom": page_h - my - h}.get(s.v_pos, (page_h - h) / 2)
    return x0 + off_x, y0 + off_y

def sweep_angle(s):
    """Sweep angle in degrees, plus any warnings.

    A chord, if given, together with s.radius fixes the angle. The angle then
    stays the same whatever radius is actually drawn."""
    if s.chord > 0:
        if s.chord > 2 * s.radius:
            return 180.0, ["The chord is longer than the diameter; "
                           "the sweep has been limited to 180 degrees."]
        return 2 * math.degrees(math.asin(s.chord / 2 / s.radius)), []
    return s.sweep, []


def draw_label(ctx, s, radius=None, fitting=False, pivot=None, extent=None):
    """Draw the label on a context already scaled to mm. Returns a list of warnings.

    radius:  radius to draw at; if None, s.radius is used.
    fitting: True during auto-fit trials, when the scale, numbers and units
             label must stay a margin inside the insert."""
    sweep, warnings = sweep_angle(s)
    if radius is None:
        radius = s.radius
    if pivot is None:
        px, py = pivot_position(s, radius)
    else:
        px, py = pivot
    d_left, d_right, d_above, d_below = layout_dists(s)
    rect = (px - d_left, py - d_above,
            px + d_right, py + d_below)           # x0, y0, x1, y1
    chord = 2 * radius * math.sin(math.radians(sweep / 2))

    # Margin kept clear inside the insert (auto-fit trials only)
    margin = 0.0
    if fitting:
        margin = auto(s.fit_margin, chord * 7 / 127.3)

    # Automatic sizes
    major_len = auto(s.major_len, radius / 15)
    minor_len = auto(s.minor_len, radius / 30)
    number_size = auto(s.number_size, radius / 18)
    number_gap = auto(s.number_gap, radius / 22.5)
    units_size = auto(s.units_size, radius / 15)
    units_dist = auto(s.units_dist, radius / 2)
    cr = auto(s.clearance_radius, chord * 0.125)

    def polar(r, theta_deg):
        t = math.radians(theta_deg)
        return px + r * math.sin(t), py - r * math.cos(t)

    def value_to_angle(v):
        angle = -sweep / 2 + (v - s.vmin) / (s.vmax - s.vmin) * sweep
        # Turning the drawing through 180 degrees (pivot above) would put the
        # minimum at the right, so the direction is flipped to compensate.
        return -angle if s.reverse != s.pivot_above else angle

    def inside(x0, y0, x1, y1):
        if s.no_cuts:
            return True                # no insert to fall outside
        return (x0 >= rect[0] + margin and y0 >= rect[1] + margin and
                x1 <= rect[2] - margin and y1 <= rect[3] - margin)

    def in_cutout(x0, y0, x1, y1):
        """True if the box touches the slot or the clearance semicircle."""
        if s.no_cuts:
            return False               # no cutout
        if x1 > px - cr and x0 < px + cr and y1 > py:      # the slot
            return True
        nx = min(max(px, x0), x1)                          # nearest point to pivot
        ny = min(max(py, y0), y1)
        return math.hypot(nx - px, ny - py) < cr           # the semicircle

    bounds = [math.inf, math.inf, -math.inf, -math.inf]   # extent of the artwork

    def grow(x0, y0, x1, y1):
        bounds[0] = min(bounds[0], x0, x1)
        bounds[1] = min(bounds[1], y0, y1)
        bounds[2] = max(bounds[2], x0, x1)
        bounds[3] = max(bounds[3], y0, y1)

    def centred_text(x, y, text, anchor="block", angle=0):
        """Draw text with one centred line per line break. Returns the box.

        anchor "block" centres the whole block on (x, y); "first" or "last"
        centres that line there, so the other lines grow away from it.
        angle turns the text clockwise about (x, y), in degrees. The corners
        of the turned block are left in centred_text.poly."""
        lines = text.split("\n")
        spacing = ctx.font_extents()[2]               # the font's line height
        exts = [ctx.text_extents(t) for t in lines]
        # Extent of the ink above and below the first baseline
        top = min(k * spacing + e.y_bearing for k, e in enumerate(exts))
        bottom = max(k * spacing + e.y_bearing + e.height
                     for k, e in enumerate(exts))
        if anchor == "first":
            base = -(exts[0].y_bearing + exts[0].height / 2)
        elif anchor == "last":
            k = len(lines) - 1
            base = -(k * spacing + exts[k].y_bearing + exts[k].height / 2)
        else:
            base = -(top + bottom) / 2
        ctx.save()
        ctx.translate(x, y)
        ctx.rotate(math.radians(angle))
        for k, (t, e) in enumerate(zip(lines, exts)):
            ctx.move_to(-e.x_bearing - e.width / 2, base + k * spacing)
            ctx.show_text(t)
        ctx.restore()
        half_w = max(e.width for e in exts) / 2
        ca, sa = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        corners = [(-half_w, base + top), (half_w, base + top),
                   (half_w, base + bottom), (-half_w, base + bottom)]
        poly = [(x + lx * ca - ly * sa, y + lx * sa + ly * ca)
                for lx, ly in corners]
        centred_text.poly = poly
        xs = [p[0] for p in poly]
        ys = [p[1] for p in poly]
        box = (min(xs), min(ys), max(xs), max(ys))
        grow(*box)
        return box

    fg = parse_colour(s.fg, (0, 0, 0))
    bg = parse_colour(s.bg, None) if s.bg else None

    # Pivot above the scale: everything is drawn the usual way up, then turned
    # through 180 degrees about the centre of the insert (or of the artwork when
    # there are no cut lines). Not while measuring the artwork, which is
    # unchanged by the turn.
    spin = s.pivot_above and extent is None
    if spin:
        if s.no_cuts:
            ex0, ey0, ex1, ey1 = artwork_extent(s, radius)
            cx, cy = px + (ex0 + ex1) / 2, py + (ey0 + ey1) / 2
        else:
            cx, cy = (rect[0] + rect[2]) / 2, (rect[1] + rect[3]) / 2
        ctx.save()
        ctx.translate(cx, cy)
        ctx.rotate(math.pi)
        ctx.translate(-cx, -cy)

    if bg is not None:                    # the background fill, drawn first
        page_w, page_h = page_size(s)
        ctx.save()
        ctx.set_source_rgb(*bg)
        if s.no_cuts:
            if spin:                      # lands on the whole sheet once turned
                ctx.rectangle(2 * cx - page_w, 2 * cy - page_h, page_w, page_h)
            else:
                ctx.rectangle(0, 0, page_w, page_h)    # the whole sheet
        else:
            b = s.bleed
            x0, y0 = rect[0] - b, rect[1] - b
            x1, y1 = rect[2] + b, rect[3] + b
            ctx.rectangle(x0, y0, x1 - x0, y1 - y0)
            ctx.clip()
            ctx.rectangle(x0, y0, x1 - x0, y1 - y0)
            hole = cr - b                 # the fill runs b into the cutout too
            if hole > 0:                  # leave the rest of the cutout and slot clear
                ctx.new_sub_path()
                ctx.arc(px, py, hole, math.pi, 2 * math.pi)
                ctx.close_path()
                ctx.rectangle(px - hole, py, 2 * hole, max(0, y1 - py))
            ctx.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
        ctx.fill()
        ctx.restore()
    ctx.set_source_rgb(*fg)
    ctx.select_font_face(s.font)

    # Scale arc(s); cairo measures angles from the +x axis
    a0 = math.radians(-sweep / 2 - 90)
    a1 = math.radians(sweep / 2 - 90)
    ctx.set_line_width(s.arc_width)
    if s.scale_style in ("single", "double"):
        ctx.arc(px, py, radius, a0, a1)
        ctx.stroke()
    if s.scale_style == "double":
        ctx.arc(px, py, radius - minor_len, a0, a1)
        ctx.stroke()

    # Check the scale lies inside the rectangle (sampled every degree).
    # Skipped for "none", since no arc is drawn.
    arc_outside = arc_cut = False
    if s.scale_style != "none":
        steps = max(1, int(sweep))
        for i in range(steps + 1):
            x, y = polar(radius, -sweep / 2 + i * sweep / steps)
            grow(x, y, x, y)
            if not inside(x, y, x, y):
                arc_outside = True
            if in_cutout(x, y, x, y):
                arc_cut = True
    if arc_outside:
        warnings.append("The scale extends outside the insert.")
    if arc_cut:
        warnings.append("The scale runs into the pivot cutout.")

    # Ticks and numbers (integer steps avoid floating-point drift)
    ctx.set_font_size(number_size)
    if s.numbers_pos == "outside":
        number_r = radius + number_gap
    else:
        number_r = radius - major_len - number_gap
    n_minor = round((s.vmax - s.vmin) / s.minor_step)
    per_major = round(s.major_step / s.minor_step)
    numbers_outside = numbers_cut = ticks_cut = False
    drawn = []                       # (value, box) of each number drawn
    for i in range(n_minor + 1):
        v = s.vmin + i * s.minor_step
        theta = value_to_angle(v)
        is_major = (i % per_major == 0)
        if s.scale_style != "none":
            length = major_len if is_major else minor_len
            ctx.set_line_width(s.major_width if is_major else s.minor_width)
            x_out, y_out = polar(radius, theta)
            x_in, y_in = polar(radius - length, theta)
            grow(x_out, y_out, x_in, y_in)
            ctx.move_to(x_out, y_out)
            ctx.line_to(x_in, y_in)
            ctx.stroke()
            if in_cutout(x_in, y_in, x_in, y_in):
                ticks_cut = True
        hidden = any(math.isclose(v, h, abs_tol=1e-6) for h in s.hidden_numbers)
        if is_major and not hidden:
            m = i // per_major                    # which major tick this is
            text = s.labels[m] if m < len(s.labels) else f"{v:g}"
            if text.strip():                      # a blank label is left off
                x, y = polar(number_r, theta)
                flip = (s.labels_follow and s.labels_upright
                        and abs(theta) > 90)          # below the pivot's level
                # With the pivot above, every label is drawn upside down so
                # that the turn of the whole drawing brings it upright.
                turned = flip != s.pivot_above
                outside = s.numbers_pos == "outside"
                anchor = "last" if outside != turned else "first"
                angle = (theta if s.labels_follow else 0) + (180 if turned else 0)
                box = centred_text(x, y, text, anchor=anchor, angle=angle)
                drawn.append((text, centred_text.poly))
                if not inside(*box):
                    numbers_outside = True
                if in_cutout(*box):
                    numbers_cut = True
    if ticks_cut:
        warnings.append("One or more ticks run into the pivot cutout.")
    if numbers_outside:
        warnings.append("One or more tick labels extend outside the insert.")
    if numbers_cut:
        warnings.append("One or more tick labels run into the pivot cutout.")

    # Neighbouring labels that touch or overlap
    for (t1, p1), (t2, p2) in zip(drawn, drawn[1:]):
        if polys_overlap(p1, p2):
            n1, n2 = t1.replace("\n", " "), t2.replace("\n", " ")
            warnings.append(f"Tick labels {n1} and {n2} overlap.")

    # Scale label
    ctx.set_font_size(units_size)
    x, y = polar(units_dist, 0)
    box = centred_text(x, y, s.units_text,
                       angle=180 if s.pivot_above else 0)
    if not inside(*box):
        warnings.append("The scale label extends outside the insert.")
    if in_cutout(*box):
        warnings.append("The scale label runs into the pivot cutout.")

    if not s.no_cuts:
        # Cut lines: dashed and thin
        ctx.set_source_rgb(0, 0, 0)
        ctx.set_line_width(s.cut_width)
        ctx.set_dash([2, 1])

        ctx.save()                       # semicircle and slot sides, clipped to rectangle
        ctx.rectangle(rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1])
        ctx.clip()
        ctx.arc(px, py, cr, math.pi, 2 * math.pi)      # upper semicircle only
        ctx.stroke()
        ctx.move_to(px - cr, py)
        ctx.line_to(px - cr, rect[3])
        ctx.move_to(px + cr, py)
        ctx.line_to(px + cr, rect[3])
        ctx.stroke()
        ctx.restore()

        # Rectangle outline. The bottom line is left open where the pivot cutout
        # meets it: the full width of the slot if the bottom edge is at or below
        # the pivot, narrower if the edge cuts through the circle, none if the
        # edge is above the circle.
        dy = rect[3] - py                  # bottom edge below the pivot (+) or above (-)
        if dy >= 0:
            gap = cr
        elif -dy < cr:
            gap = math.sqrt(cr * cr - dy * dy)
        else:
            gap = 0
        if gap > 0:
            xa = max(rect[0], px - gap)
            xb = min(rect[2], px + gap)
            ctx.move_to(xa, rect[3])
            ctx.line_to(rect[0], rect[3])
            ctx.line_to(rect[0], rect[1])
            ctx.line_to(rect[2], rect[1])
            ctx.line_to(rect[2], rect[3])
            ctx.line_to(xb, rect[3])
        else:
            ctx.rectangle(rect[0], rect[1], rect[2] - rect[0], rect[3] - rect[1])
        ctx.stroke()
        ctx.set_dash([])

    # Pivot cross (solid); each arm is 60% of the number size
    ctx.set_source_rgb(*(fg if s.no_cuts else (0, 0, 0)))
    arm = number_size * 0.6
    grow(px - arm, py - arm, px + arm, py + arm)
    ctx.set_line_width(0.2)
    ctx.move_to(px - arm, py)
    ctx.line_to(px + arm, py)
    ctx.move_to(px, py - arm)
    ctx.line_to(px, py + arm)
    ctx.stroke()
    if spin:
        ctx.restore()                     # end of the 180 degree turn

    # Is the rectangle within the size that prints reliably?
    if s.no_cuts:
        page_w, page_h = page_size(s)
        if (bounds[0] < s.margin_x or bounds[1] < s.margin_y or
                bounds[2] > page_w - s.margin_x or
                bounds[3] > page_h - s.margin_y):
            warnings.append("The artwork is larger than the printable area "
                            "of the paper, so its edges may not print.")
    else:
        max_w, max_h = max_cut(s)
        if (s.cut_left + s.cut_right > max_w or
                s.cut_above + s.cut_below > max_h):
            warnings.append(f"The insert is larger than {max_w} x "
                            f"{max_h} mm, so its edges may not print.")
    if extent is not None:
        extent[:] = bounds
    return warnings


def fit_radius(s):
    """Find the largest radius at which the scale fits inside the insert.

    Returns (radius, warnings). The radius is None if nothing fits."""
    page_w, page_h = page_size(s)
    surface = cairo.PDFSurface(None, page_w * MM, page_h * MM)   # output discarded
    ctx = cairo.Context(surface)
    ctx.scale(MM, MM)

    def fits(r):
        # These two phrases pick out the warnings that mean "does not fit"
        # (outside the insert, or in the pivot cutout). Overlapping
        # numbers and the other warnings are deliberately ignored.
        return not any("outside the insert" in w or "pivot cutout" in w
                       for w in draw_label(ctx, s, r, fitting=True))

    # The arc cannot be longer than the farthest corner from the pivot
    top = math.hypot(max(s.cut_left, s.cut_right),
                     max(s.cut_above, s.cut_below))
    r = math.floor(top)
    while r >= 1 and not fits(r):
        r -= 1
    if r < 1:
        return None, [f"Auto-fit could not find a scale radius that fits; "
                      f"drawn at the entered scale radius of {s.radius:g} mm instead."]

    best = r                                  # refine upward in 0.1 mm steps
    for k in range(1, 10):
        if fits(r + k / 10):
            best = r + k / 10

    message = f"Auto-fit scale radius {best:.1f} mm"
    if s.chord > 0:
        sweep, _ = sweep_angle(s)
        chord = 2 * best * math.sin(math.radians(sweep / 2))
        message += f"; the chord is now {chord:.1f} mm"
    return best, [message + "."]


def draw_scale(ctx, s):
    """Fit the radius if auto-fit is on, then draw. Returns all warnings."""
    radius, warnings = None, []
    if s.auto_fit and not s.no_cuts:
        radius, warnings = fit_radius(s)
    return warnings + draw_label(ctx, s, radius)

def resolved_sizes(s):
    """What the automatic settings work out to, at the radius actually drawn."""
    radius = s.radius
    if s.auto_fit and not s.no_cuts:
        r, _ = fit_radius(s)
        if r is not None:
            radius = r
    sweep, _ = sweep_angle(s)
    chord = 2 * radius * math.sin(math.radians(sweep / 2))
    return {
        "major_len": radius / 15,
        "minor_len": radius / 30,
        "number_size": radius / 18,
        "number_gap": radius / 22.5,
        "units_size": radius / 15,
        "units_dist": radius / 2,
        "clearance_radius": chord * 0.125,
        "fit_margin": chord * 7 / 127.3,
    }


def make_pdf(s, filename):
    page_w, page_h = page_size(s)
    surface = cairo.PDFSurface(filename, page_w * MM, page_h * MM)
    ctx = cairo.Context(surface)
    ctx.scale(MM, MM)          # from here on, 1 unit = 1 mm
    warnings = draw_scale(ctx, s)
    surface.finish()
    return warnings

def set_png_dpi(filename, dpi):
    """Record the print resolution in a PNG (a pHYs chunk after the header)."""
    with open(filename, "rb") as f:
        data = f.read()
    if data[:8] != b"\x89PNG\r\n\x1a\n" or b"pHYs" in data[:200]:
        return
    per_metre = round(dpi / 0.0254)
    body = b"pHYs" + struct.pack(">IIB", per_metre, per_metre, 1)
    chunk = struct.pack(">I", 9) + body + struct.pack(">I", zlib.crc32(body))
    pos = 8 + 4 + 4 + 13 + 4              # signature + the whole IHDR chunk
    with open(filename, "wb") as f:
        f.write(data[:pos] + chunk + data[pos:])


def make_png(s, filename):
    """Write the whole sheet as a PNG on white, at s.png_dpi."""
    page_w, page_h = page_size(s)
    ppm = s.png_dpi / 25.4                # pixels per mm
    w, h = round(page_w * ppm), round(page_h * ppm)
    if w * h > 200_000_000:
        raise ValueError(f"{w} x {h} pixels is too large; lower the resolution "
                         "or the sheet size.")
    surface = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    ctx = cairo.Context(surface)
    ctx.set_source_rgb(1, 1, 1)
    ctx.paint()
    ctx.scale(ppm, ppm)                   # 1 unit = 1 mm, as for the PDF
    warnings = draw_scale(ctx, s)
    surface.write_to_png(filename)
    set_png_dpi(filename, s.png_dpi)
    return warnings

if __name__ == "__main__":
    settings = Settings()
    #settings = Settings(bg="#ffe9a8", fg="#202080")
    #settings = Settings(paper="A4", h_pos="left", v_pos="top")
    for w in make_pdf(settings, "scale_label.pdf"):
        print("WARNING:", w)
    print("Written scale_label.pdf")
