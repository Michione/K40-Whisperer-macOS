"""
K40 Whisperer macOS Extensions
Pure-Python geometry helpers, material/jig preset storage, and ETA formatting.
"""

import datetime
import json
import math
import os

try:
    import pyclipper
    HAS_PYCLIPPER = True
except Exception:
    HAS_PYCLIPPER = False


DEFAULT_MATERIAL_PRESETS = [
    {
        "name": "3mm Birch Plywood - Cut",
        "reng_feed": "150",
        "veng_feed": "40",
        "vcut_feed": "10",
        "reng_passes": "1",
        "veng_passes": "1",
        "vcut_passes": "2",
        "halftone": 0,
        "dial_note": "Dial ~12 mA (35-40%), air assist ON",
    },
    {
        "name": "3mm Acrylic - Cut",
        "reng_feed": "200",
        "veng_feed": "50",
        "vcut_feed": "12",
        "reng_passes": "1",
        "veng_passes": "1",
        "vcut_passes": "1",
        "halftone": 0,
        "dial_note": "Dial ~12-14 mA (40-45%), remove masking if engraving",
    },
    {
        "name": "Wood / Bamboo - Raster Engrave",
        "reng_feed": "200",
        "veng_feed": "50",
        "vcut_feed": "10",
        "reng_passes": "1",
        "veng_passes": "1",
        "vcut_passes": "1",
        "halftone": 1,
        "dial_note": "Dial ~7-9 mA (20-25%)",
    },
    {
        "name": "Slate / Anodized Aluminum - Engrave",
        "reng_feed": "220",
        "veng_feed": "60",
        "vcut_feed": "10",
        "reng_passes": "1",
        "veng_passes": "1",
        "vcut_passes": "1",
        "halftone": 1,
        "dial_note": "Dial ~6-8 mA (18-22%)",
    },
]


class ExtrasStore:
    """JSON persistence for recent files, jig positions, material presets, and preferences."""

    def __init__(self, path=None):
        if path is None:
            path = os.path.join(os.path.expanduser("~"), ".k40_whisperer_extras.json")
        self.path = path
        self.data = {
            "recent_files": [],
            "jig_positions": [],
            "material_presets": list(DEFAULT_MATERIAL_PRESETS),
            "prefire_enabled": False,
            "mcp_bridge_enabled": False,
            "mcp_bridge_port": 8765,
            "job_log": [],
            "tube_seconds": 0.0,
        }
        self.load()

    def load(self):
        if not os.path.isfile(self.path):
            return
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
            if isinstance(loaded, dict):
                for key in (
                    "recent_files",
                    "jig_positions",
                    "material_presets",
                    "prefire_enabled",
                    "mcp_bridge_enabled",
                    "mcp_bridge_port",
                    "job_log",
                    "tube_seconds",
                ):
                    if key in loaded:
                        self.data[key] = loaded[key]
        except Exception:
            pass

    def save(self):
        try:
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
        except Exception:
            pass

    def add_recent_file(self, filepath, max_items=10):
        if not filepath or not os.path.isfile(filepath):
            return
        filepath = os.path.abspath(filepath)
        recents = [p for p in self.data.get("recent_files", []) if p != filepath]
        recents.insert(0, filepath)
        self.data["recent_files"] = recents[:max_items]
        self.save()

    def get_recent_files(self):
        return [p for p in self.data.get("recent_files", []) if os.path.isfile(p)]

    def get_jig_positions(self):
        return list(self.data.get("jig_positions", []))

    def save_jig_position(self, name, x, y, units):
        positions = [p for p in self.data.get("jig_positions", []) if p.get("name") != name]
        positions.append({"name": name, "x": float(x), "y": float(y), "units": units})
        self.data["jig_positions"] = positions
        self.save()

    def delete_jig_position(self, name):
        self.data["jig_positions"] = [
            p for p in self.data.get("jig_positions", []) if p.get("name") != name
        ]
        self.save()

    def get_material_presets(self):
        return list(self.data.get("material_presets", []))

    def save_material_preset(self, preset):
        name = preset.get("name", "").strip()
        if not name:
            return
        presets = [p for p in self.data.get("material_presets", []) if p.get("name") != name]
        presets.append(preset)
        self.data["material_presets"] = presets
        self.save()

    def delete_material_preset(self, name):
        self.data["material_presets"] = [
            p for p in self.data.get("material_presets", []) if p.get("name") != name
        ]
        self.save()

    def get_prefire_enabled(self):
        return bool(self.data.get("prefire_enabled", False))

    def set_prefire_enabled(self, enabled):
        self.data["prefire_enabled"] = bool(enabled)
        self.save()

    def get_mcp_bridge_enabled(self):
        return bool(self.data.get("mcp_bridge_enabled", False))

    def set_mcp_bridge_enabled(self, enabled):
        self.data["mcp_bridge_enabled"] = bool(enabled)
        self.save()

    def get_mcp_bridge_port(self):
        try:
            port = int(self.data.get("mcp_bridge_port", 8765))
            return port if 1024 <= port <= 65535 else 8765
        except Exception:
            return 8765

    def set_mcp_bridge_port(self, port):
        port = int(port)
        if not (1024 <= port <= 65535):
            raise ValueError("Port must be between 1024 and 65535")
        self.data["mcp_bridge_port"] = port
        self.save()

    def record_job(self, filename, operation, duration_sec, speeds_str="", passes_str="", dial_note="", max_entries=200):
        dur = max(0.0, float(duration_sec))
        entry = {
            "timestamp": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "file": os.path.basename(filename) if filename else "(unsaved)",
            "operation": str(operation or "Laser Job"),
            "duration_sec": round(dur, 1),
            "speeds": str(speeds_str),
            "passes": str(passes_str),
            "dial_note": str(dial_note or ""),
        }
        log = list(self.data.get("job_log", []))
        log.insert(0, entry)
        self.data["job_log"] = log[:max_entries]
        self.data["tube_seconds"] = float(self.data.get("tube_seconds", 0.0)) + dur
        self.save()
        return entry

    def get_job_log(self):
        return list(self.data.get("job_log", []))

    def clear_job_log(self):
        self.data["job_log"] = []
        self.save()

    def get_tube_hours(self):
        return float(self.data.get("tube_seconds", 0.0)) / 3600.0

    def set_tube_hours(self, hours):
        self.data["tube_seconds"] = max(0.0, float(hours) * 3600.0)
        self.save()


def _split_loops(ecoords):
    """Split flat ecoords [[x, y, loop_id, ...], ...] into list of point lists per loop."""
    if not ecoords:
        return []
    loops = []
    current = [ecoords[0]]
    last_id = ecoords[0][2]
    for pt in ecoords[1:]:
        if pt[2] != last_id:
            loops.append(current)
            current = [pt]
            last_id = pt[2]
        else:
            current.append(pt)
    loops.append(current)
    return loops


def _is_closed_loop(pts, tol=1e-4):
    if len(pts) < 3:
        return False
    return math.hypot(pts[0][0] - pts[-1][0], pts[0][1] - pts[-1][1]) <= tol


def make_square_frame_coords(xmin, xmax, ymin, ymax, gap=0.0):
    """Build a closed rectangular bounding-box ecoords path (with optional outward gap)."""
    x0 = xmin - gap
    x1 = xmax + gap
    y0 = ymin - gap
    y1 = ymax + gap
    return [
        [x0, y1, 0],
        [x1, y1, 0],
        [x1, y0, 0],
        [x0, y0, 0],
        [x0, y1, 0],
    ]


def apply_kerf_offset(ecoords, kerf_in):
    """Offset closed vector loops outward (+kerf_in) or inward (-kerf_in) using pyclipper."""
    if not ecoords or abs(kerf_in) < 1e-6 or not HAS_PYCLIPPER:
        return ecoords

    scale = 10000.0
    result = []
    loop_id = 0

    for pts in _split_loops(ecoords):
        if not _is_closed_loop(pts):
            for pt in pts:
                new_pt = list(pt)
                new_pt[2] = loop_id
                result.append(new_pt)
            loop_id += 1
            continue

        poly = [(int(round(p[0] * scale)), int(round(p[1] * scale))) for p in pts[:-1]]
        if len(poly) < 3:
            continue

        pco = pyclipper.PyclipperOffset()
        pco.AddPath(poly, pyclipper.JT_ROUND, pyclipper.ET_CLOSEDPOLYGON)
        solution = pco.Execute(kerf_in * scale)

        for sol_path in solution:
            if len(sol_path) < 3:
                continue
            for x_i, y_i in sol_path:
                result.append([x_i / scale, y_i / scale, loop_id])
            result.append([sol_path[0][0] / scale, sol_path[0][1] / scale, loop_id])
            loop_id += 1

    return result


def apply_overcut(ecoords, overcut_in):
    """Extend each closed loop past its start point by overcut_in distance."""
    if not ecoords or overcut_in <= 1e-6:
        return ecoords

    result = []
    for pts in _split_loops(ecoords):
        loop_out = [list(p) for p in pts]
        if _is_closed_loop(pts):
            remaining = overcut_in
            loop_id = pts[0][2]
            for i in range(len(pts) - 1):
                if remaining <= 1e-6:
                    break
                x0, y0 = pts[i][0], pts[i][1]
                x1, y1 = pts[i + 1][0], pts[i + 1][1]
                seg_len = math.hypot(x1 - x0, y1 - y0)
                if seg_len < 1e-9:
                    continue
                if seg_len <= remaining:
                    extra = list(pts[i + 1])
                    extra[2] = loop_id
                    loop_out.append(extra)
                    remaining -= seg_len
                else:
                    t = remaining / seg_len
                    nx = x0 + t * (x1 - x0)
                    ny = y0 + t * (y1 - y0)
                    extra = list(pts[i + 1])
                    extra[0] = nx
                    extra[1] = ny
                    extra[2] = loop_id
                    loop_out.append(extra)
                    remaining = 0.0
                    break
        result.extend(loop_out)
    return result


def apply_tabs(ecoords, tab_width_in, tab_spacing_in):
    """Insert uncut bridges (tabs) of width tab_width_in every tab_spacing_in on closed loops."""
    if not ecoords or tab_width_in <= 1e-6 or tab_spacing_in <= tab_width_in:
        return ecoords

    result = []
    next_loop_id = 0

    for pts in _split_loops(ecoords):
        if not _is_closed_loop(pts):
            for p in pts:
                np = list(p)
                np[2] = next_loop_id
                result.append(np)
            next_loop_id += 1
            continue

        # Compute cumulative arc lengths along the closed loop
        cum = [0.0]
        for i in range(len(pts) - 1):
            d = math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
            cum.append(cum[-1] + d)
        perimeter = cum[-1]

        if perimeter <= tab_spacing_in:
            for p in pts:
                np = list(p)
                np[2] = next_loop_id
                result.append(np)
            next_loop_id += 1
            continue

        # Determine tab intervals [start, end] centered at k * tab_spacing_in
        num_tabs = max(1, int(perimeter // tab_spacing_in))
        actual_spacing = perimeter / num_tabs
        half_w = tab_width_in / 2.0
        gaps = []
        for k in range(num_tabs):
            center = (k + 0.5) * actual_spacing
            gaps.append((max(0.0, center - half_w), min(perimeter, center + half_w)))

        # Build keep intervals complementary to gaps
        keeps = []
        cursor = 0.0
        for g0, g1 in gaps:
            if g0 > cursor + 1e-6:
                keeps.append((cursor, g0))
            cursor = max(cursor, g1)
        if perimeter > cursor + 1e-6:
            keeps.append((cursor, perimeter))

        def _interp(dist):
            for i in range(len(cum) - 1):
                if cum[i] <= dist <= cum[i + 1]:
                    seg = cum[i + 1] - cum[i]
                    t = 0.0 if seg < 1e-9 else (dist - cum[i]) / seg
                    x = pts[i][0] + t * (pts[i + 1][0] - pts[i][0])
                    y = pts[i][1] + t * (pts[i + 1][1] - pts[i][1])
                    return x, y
            return pts[-1][0], pts[-1][1]

        for k0, k1 in keeps:
            sx, sy = _interp(k0)
            seg_pts = [[sx, sy, next_loop_id]]
            for i in range(1, len(pts) - 1):
                if k0 < cum[i] < k1:
                    seg_pts.append([pts[i][0], pts[i][1], next_loop_id])
            ex, ey = _interp(k1)
            seg_pts.append([ex, ey, next_loop_id])
            if len(seg_pts) >= 2:
                result.extend(seg_pts)
                next_loop_id += 1

    return result


def apply_grid_array(ecoords, rows, cols, dx_in, dy_in):
    """Duplicate vector ecoords into a rows x cols grid with pitch (dx_in, dy_in)."""
    if not ecoords or (rows <= 1 and cols <= 1):
        return ecoords

    loops = _split_loops(ecoords)
    result = []
    loop_id = 0
    for r in range(rows):
        for c in range(cols):
            ox = c * dx_in
            oy = -r * dy_in  # Y grows downward in K40 Whisperer bed coordinates
            for pts in loops:
                for p in pts:
                    np = list(p)
                    np[0] = p[0] + ox
                    np[1] = p[1] + oy
                    np[2] = loop_id
                    result.append(np)
                loop_id += 1
    return result


def apply_grid_array_image(pil_img, rows, cols, gap_x_px, gap_y_px):
    """Tile a PIL raster image into a rows x cols grid with pixel gaps."""
    if pil_img is None or (rows <= 1 and cols <= 1):
        return pil_img
    from PIL import Image

    w, h = pil_img.size
    gx = max(0, int(round(gap_x_px)))
    gy = max(0, int(round(gap_y_px)))
    total_w = cols * w + (cols - 1) * gx
    total_h = rows * h + (rows - 1) * gy

    bg = 255 if pil_img.mode in ("L", "1") else (255, 255, 255)
    tiled = Image.new(pil_img.mode, (total_w, total_h), bg)
    for r in range(rows):
        for c in range(cols):
            tiled.paste(pil_img, (c * (w + gx), r * (h + gy)))
    return tiled


def scale_ecoords(ecoords, scale_x, scale_y, origin_x, origin_y):
    """Scale vector ecoords around (origin_x, origin_y)."""
    if not ecoords:
        return ecoords
    out = []
    for p in ecoords:
        np = list(p)
        np[0] = origin_x + (p[0] - origin_x) * scale_x
        np[1] = origin_y + (p[1] - origin_y) * scale_y
        out.append(np)
    return out


def format_eta(elapsed_sec, fraction_done):
    """Return formatted elapsed & ETA string, or elapsed-only if too early to estimate."""
    el_m, el_s = divmod(max(0, int(elapsed_sec)), 60)
    if fraction_done <= 0.01 or elapsed_sec < 1.5:
        return "Elapsed %02d:%02d" % (el_m, el_s)
    total_est = elapsed_sec / min(1.0, fraction_done)
    rem = max(0, int(total_est - elapsed_sec))
    rem_m, rem_s = divmod(rem, 60)
    return "Elapsed %02d:%02d | ETA ~%02d:%02d" % (el_m, el_s, rem_m, rem_s)


def load_reference_photo(filepath):
    """Load a reference photo with EXIF orientation applied and converted to RGB."""
    from PIL import Image, ImageOps

    img = Image.open(filepath)
    img = ImageOps.exif_transpose(img)
    return img.convert("RGB")


def render_reference_photo(pil_img, width_px, height_px, opacity=0.5, rotation_deg=0, bg_rgb=(204, 204, 204)):
    """Resize, rotate, and blend a reference photo onto the bed background color."""
    from PIL import Image

    img = pil_img
    rot = int(rotation_deg) % 360
    if rot != 0:
        img = img.rotate(-rot, expand=True)

    w = max(1, int(round(width_px)))
    h = max(1, int(round(height_px)))
    resized = img.resize((w, h), Image.LANCZOS)

    alpha = max(0.0, min(1.0, float(opacity)))
    if alpha < 0.999:
        bg = Image.new("RGB", (w, h), bg_rgb)
        resized = Image.blend(bg, resized, alpha)
    return resized


def remove_duplicate_paths(ecoords, tol=1e-3):
    """Remove identical or reversed duplicate paths/loops from ecoords.

    Returns (deduped_ecoords, removed_count).
    """
    if not ecoords:
        return [], 0

    def _quant(pt):
        return (int(round(pt[0] / tol)), int(round(pt[1] / tol)))

    def _canonical_key(pts):
        q = [_quant(p) for p in pts]
        if _is_closed_loop(pts) and len(q) >= 4:
            ring = q[:-1]
            min_idx = min(range(len(ring)), key=lambda i: ring[i])
            fwd = tuple(ring[min_idx:] + ring[:min_idx])
            rev_ring = list(reversed(ring))
            min_idx_r = min(range(len(rev_ring)), key=lambda i: rev_ring[i])
            rev = tuple(rev_ring[min_idx_r:] + rev_ring[:min_idx_r])
            return ("closed", min(fwd, rev))
        fwd = tuple(q)
        rev = tuple(reversed(q))
        return ("open", min(fwd, rev))

    seen = set()
    kept = []
    removed = 0
    loop_id = 0

    for pts in _split_loops(ecoords):
        key = _canonical_key(pts)
        if key in seen:
            removed += 1
            continue
        seen.add(key)
        for p in pts:
            np = list(p)
            np[2] = loop_id
            kept.append(np)
        loop_id += 1

    return kept, removed


def generate_scale_square(size_mm=100.0):
    """Generate a calibration square (vcut outer square + veng crosshair & 50% inner square)."""
    s = float(size_mm) / 25.4
    half = s / 2.0
    q1 = s * 0.25
    q3 = s * 0.75

    vcut = [
        [0.0, 0.0, 0],
        [s, 0.0, 0],
        [s, -s, 0],
        [0.0, -s, 0],
        [0.0, 0.0, 0],
    ]
    veng = [
        # Center crosshairs
        [half, -q1, 0],
        [half, -q3, 0],
        [q1, -half, 1],
        [q3, -half, 1],
        # Inner 50% square
        [q1, -q1, 2],
        [q3, -q1, 2],
        [q3, -q3, 2],
        [q1, -q3, 2],
        [q1, -q1, 2],
    ]
    return vcut, veng


def generate_kerf_gauge(nominal_mm=3.0, step_mm=0.05, num_slots=7):
    """Generate a slotted kerf gauge comb (vcut outline + veng slot index ticks)."""
    num_slots = max(3, int(num_slots))
    half_n = num_slots // 2
    slot_widths_mm = [max(0.5, nominal_mm + (i - half_n) * step_mm) for i in range(num_slots)]

    tooth_mm = 6.0
    slot_depth_mm = 12.0
    body_height_mm = 26.0
    mm2in = 1.0 / 25.4

    # Build continuous comb perimeter clockwise starting at top-left (0, 0)
    pts_mm = [(0.0, 0.0)]
    x = tooth_mm
    veng = []
    veng_loop = 0

    for idx, sw in enumerate(slot_widths_mm):
        # Go to left edge of slot, down into slot, across, back up
        pts_mm.append((x, 0.0))
        pts_mm.append((x, -slot_depth_mm))
        pts_mm.append((x + sw, -slot_depth_mm))
        pts_mm.append((x + sw, 0.0))

        # Engrave center tick mark below each slot (longer tick for nominal middle slot)
        cx = (x + sw / 2.0) * mm2in
        tick_len = 6.0 if idx == half_n else 3.0
        veng.append([cx, -(slot_depth_mm + 2.0) * mm2in, veng_loop])
        veng.append([cx, -(slot_depth_mm + 2.0 + tick_len) * mm2in, veng_loop])
        veng_loop += 1

        x += sw + tooth_mm

    total_w_mm = x
    pts_mm.append((total_w_mm, 0.0))
    pts_mm.append((total_w_mm, -body_height_mm))
    pts_mm.append((0.0, -body_height_mm))
    pts_mm.append((0.0, 0.0))

    vcut = [[px * mm2in, py * mm2in, 0] for px, py in pts_mm]
    return vcut, veng, slot_widths_mm


def generate_speed_test_gcode(speeds_mm_s=(5, 8, 10, 12, 15, 20), box_mm=12.0, gap_mm=4.0):
    """Generate variable-speed G-Code ecoords (each box cut at its own feed rate)."""
    mm2in = 1.0 / 25.4
    b = float(box_mm) * mm2in
    g = float(gap_mm) * mm2in
    gcode = []
    for idx, spd in enumerate(speeds_mm_s):
        feed_ipm = float(spd) * 60.0 / 25.4
        x0 = idx * (b + g)
        x1 = x0 + b
        gcode.extend([
            [x0, 0.0, idx, feed_ipm],
            [x1, 0.0, idx, feed_ipm],
            [x1, -b, idx, feed_ipm],
            [x0, -b, idx, feed_ipm],
            [x0, 0.0, idx, feed_ipm],
        ])
    return gcode


def generate_greyscale_test_image(width_mm=100.0, height_mm=35.0, steps=10, dpi=1000):
    """Generate a greyscale/halftone raster test card (stepped swatches + smooth gradient).

    Uses K40 Whisperer's native 1000 DPI so halftone calculation works at all DPI settings.
    Returns (pil_image_L, vcut_border_ecoords, dpi).
    """
    from PIL import Image, ImageDraw, ImageFont

    steps = max(2, min(20, int(steps)))
    dpi = int(dpi)
    w_in = float(width_mm) / 25.4
    h_in = float(height_mm) / 25.4
    w_px = max(100, int(round(w_in * dpi)))
    h_px = max(60, int(round(h_in * dpi)))

    img = Image.new("L", (w_px, h_px), 255)
    draw = ImageDraw.Draw(img)

    margin_x = max(8, int(w_px * 0.03))
    margin_y = max(8, int(h_px * 0.07))
    inner_w = w_px - 2 * margin_x
    label_h = max(18, int(h_px * 0.16))
    swatch_top = margin_y + label_h
    swatch_bot = int(h_px * 0.62)
    grad_top = int(h_px * 0.70)
    grad_bot = h_px - margin_y
    border_w = max(1, int(round(dpi / 250.0)))

    font_size = max(12, int(label_h * 0.68))
    try:
        font = ImageFont.load_default(size=font_size)
    except TypeError:
        font = ImageFont.load_default()

    # Stepped greyscale swatches (from 1/steps up to 100% black)
    gap_px = max(2, int(inner_w * 0.008))
    cell_w = (inner_w - gap_px * (steps - 1)) / float(steps)
    for i in range(steps):
        pct = int(round((i + 1) * 100.0 / steps))
        shade = int(round(255 * (1.0 - pct / 100.0)))
        x0 = int(round(margin_x + i * (cell_w + gap_px)))
        x1 = int(round(x0 + cell_w))
        draw.rectangle([x0, swatch_top, x1, swatch_bot], fill=shade, outline=0, width=border_w)
        lbl = "%d%%" % pct
        draw.text((x0 + 4, margin_y), lbl, fill=0, font=font)

    # Smooth 0% -> 100% continuous gradient bar underneath
    for dx in range(inner_w):
        shade = int(round(255 * (1.0 - dx / float(max(1, inner_w - 1)))))
        x = margin_x + dx
        draw.line([(x, grad_top), (x, grad_bot)], fill=shade)
    draw.rectangle([margin_x, grad_top, margin_x + inner_w - 1, grad_bot], outline=0, width=border_w)

    vcut_border = [
        [0.0, 0.0, 0],
        [w_in, 0.0, 0],
        [w_in, -h_in, 0],
        [0.0, -h_in, 0],
        [0.0, 0.0, 0],
    ]
    return img, vcut_border, dpi


def build_cut_preview_segments(veng_ecoords, vcut_ecoords, gcode_ecoords, start_x=0.0, start_y=0.0):
    """Build ordered (x0, y0, x1, y1, kind) segments and distance statistics for cut-order simulation."""
    segments = []
    stats = {"engrave_in": 0.0, "cut_in": 0.0, "gcode_in": 0.0, "rapid_in": 0.0}
    cur_x, cur_y = float(start_x), float(start_y)

    def _add_layer(ecoords, kind, stat_key):
        nonlocal cur_x, cur_y
        for pts in _split_loops(ecoords):
            if not pts:
                continue
            sx, sy = pts[0][0], pts[0][1]
            rdist = math.hypot(sx - cur_x, sy - cur_y)
            if rdist > 1e-6:
                segments.append((cur_x, cur_y, sx, sy, "rapid"))
                stats["rapid_in"] += rdist
            cur_x, cur_y = sx, sy
            for pt in pts[1:]:
                nx, ny = pt[0], pt[1]
                d = math.hypot(nx - cur_x, ny - cur_y)
                if d > 1e-7:
                    segments.append((cur_x, cur_y, nx, ny, kind))
                    stats[stat_key] += d
                cur_x, cur_y = nx, ny

    _add_layer(veng_ecoords, "veng", "engrave_in")
    _add_layer(vcut_ecoords, "vcut", "cut_in")
    _add_layer(gcode_ecoords, "gcode", "gcode_in")

    # Final rapid return to start
    ret_d = math.hypot(start_x - cur_x, start_y - cur_y)
    if segments and ret_d > 1e-6:
        segments.append((cur_x, cur_y, start_x, start_y, "rapid"))
        stats["rapid_in"] += ret_d

    return segments, stats


