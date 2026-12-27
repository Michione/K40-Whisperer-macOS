#!/usr/bin/env python3
"""
K40 Whisperer MCP Server (Tier 1 Headless + Tier 2 Live GUI Bridge).

Implements the Model Context Protocol (JSON-RPC 2.0 over stdio) with zero
external MCP SDK dependencies. Laser-firing operations are intentionally NOT
exposed — only design inspection, preset/jig management, job preparation, and
laser-off alignment/framing actions are supported.
"""

import json
import os
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET

# Ensure sibling modules in src/ are importable regardless of cwd
_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
if _SRC_DIR not in sys.path:
    sys.path.insert(0, _SRC_DIR)

import k40_extensions


SERVER_INFO = {
    "name": "k40-whisperer-mcp",
    "version": "1.0.0",
}
PROTOCOL_VERSION = "2024-11-05"


def _get_bridge_base_url():
    env_url = os.environ.get("K40_MCP_BRIDGE_URL")
    if env_url:
        return env_url.rstrip("/")
    store = k40_extensions.ExtrasStore()
    return "http://127.0.0.1:%d" % store.get_mcp_bridge_port()


def _call_bridge(endpoint, params=None, method="POST"):
    url = "%s/%s" % (_get_bridge_base_url(), endpoint.lstrip("/"))
    data = None
    headers = {}
    if method == "POST":
        data = json.dumps(params or {}).encode("utf-8")
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            payload = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            err_body = json.loads(exc.read().decode("utf-8"))
            raise RuntimeError(err_body.get("error", str(exc)))
        except Exception:
            raise RuntimeError("Bridge HTTP error %s: %s" % (exc.code, exc.reason))
    except urllib.error.URLError:
        raise RuntimeError(
            "K40 Whisperer MCP GUI Bridge is not running at %s. "
            "Enable it in K40 Whisperer via Settings -> Enable MCP GUI Bridge."
            % _get_bridge_base_url()
        )

    if not payload.get("ok"):
        raise RuntimeError(payload.get("error", "Unknown bridge error"))
    return payload.get("result")


def _parse_svg_length_mm(val):
    if not val:
        return None
    m = re.match(r"^\s*([+-]?\d*\.?\d+)\s*([a-zA-Z%]*)\s*$", str(val))
    if not m:
        return None
    num = float(m.group(1))
    unit = m.group(2).lower()
    if unit == "mm":
        return num
    if unit == "cm":
        return num * 10.0
    if unit == "in":
        return num * 25.4
    if unit in ("px", ""):
        return num * 25.4 / 96.0
    if unit == "pt":
        return num * 25.4 / 72.0
    return None


def inspect_design_file(filepath, bed_width_mm=320.0, bed_height_mm=220.0):
    """Preflight check an SVG or DXF file for K40 Whisperer compatibility."""
    if not filepath or not os.path.isfile(filepath):
        raise FileNotFoundError("File not found: %s" % filepath)

    ext = os.path.splitext(filepath)[1].lower()
    report = {
        "file": os.path.abspath(filepath),
        "type": ext.lstrip(".").upper(),
        "bed_mm": [bed_width_mm, bed_height_mm],
        "warnings": [],
    }

    if ext == ".svg":
        tree = ET.parse(filepath)
        root = tree.getroot()
        w_mm = _parse_svg_length_mm(root.attrib.get("width"))
        h_mm = _parse_svg_length_mm(root.attrib.get("height"))
        report["width_mm"] = round(w_mm, 2) if w_mm is not None else None
        report["height_mm"] = round(h_mm, 2) if h_mm is not None else None

        if w_mm is not None and h_mm is not None:
            fits = (w_mm <= bed_width_mm) and (h_mm <= bed_height_mm)
            report["fits_bed"] = fits
            if not fits:
                report["warnings"].append(
                    "Design (%.1f x %.1f mm) exceeds bed size (%.1f x %.1f mm)."
                    % (w_mm, h_mm, bed_width_mm, bed_height_mm)
                )
        else:
            report["fits_bed"] = None
            report["warnings"].append("SVG width/height attributes missing or non-standard units.")

        text_count = 0
        cut_red_count = 0
        engrave_blue_count = 0
        other_shapes = 0
        image_count = 0

        for elem in root.iter():
            tag = elem.tag.split("}")[-1].lower()
            if tag == "text":
                text_count += 1
            elif tag == "image":
                image_count += 1
            elif tag in ("path", "rect", "circle", "ellipse", "line", "polyline", "polygon"):
                style = (elem.attrib.get("style", "") + " " + elem.attrib.get("stroke", "")).lower()
                if "#ff0000" in style or "rgb(255,0,0)" in style or "stroke:red" in style or style.strip() == "red":
                    cut_red_count += 1
                elif "#0000ff" in style or "rgb(0,0,255)" in style or "stroke:blue" in style or style.strip() == "blue":
                    engrave_blue_count += 1
                else:
                    other_shapes += 1

        report["elements"] = {
            "vector_cut_red": cut_red_count,
            "vector_engrave_blue": engrave_blue_count,
            "other_vector_or_raster_shapes": other_shapes,
            "embedded_images": image_count,
            "unconverted_text": text_count,
        }
        if text_count > 0:
            report["warnings"].append(
                "Found %d <text> element(s). Convert text to paths in Inkscape if you want vector cut/engrave."
                % text_count
            )
    elif ext == ".dxf":
        from dxf import DXF_CLASS

        dxf_reader = DXF_CLASS()
        dxf_reader.Read_DXF(filepath)
        w_in = abs(dxf_reader.xmax - dxf_reader.xmin) if hasattr(dxf_reader, "xmax") else 0.0
        h_in = abs(dxf_reader.ymax - dxf_reader.ymin) if hasattr(dxf_reader, "ymax") else 0.0
        w_mm = w_in * 25.4
        h_mm = h_in * 25.4
        report["width_mm"] = round(w_mm, 2)
        report["height_mm"] = round(h_mm, 2)
        report["fits_bed"] = (w_mm <= bed_width_mm) and (h_mm <= bed_height_mm)
        if not report["fits_bed"]:
            report["warnings"].append(
                "DXF (%.1f x %.1f mm) exceeds bed size (%.1f x %.1f mm)."
                % (w_mm, h_mm, bed_width_mm, bed_height_mm)
            )
    else:
        report["warnings"].append("Detailed preflight currently supports .svg and .dxf files.")

    return report


TOOLS = [
    {
        "name": "inspect_design",
        "description": "Preflight-check an SVG or DXF file for K40 Whisperer (dimensions, bed fit, red/blue color coding, unconverted text).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string", "description": "Absolute path to SVG or DXF file"},
                "bed_width_mm": {"type": "number", "default": 320},
                "bed_height_mm": {"type": "number", "default": 220},
            },
            "required": ["path"],
        },
    },
    {
        "name": "list_material_presets",
        "description": "List saved K40 material presets (speeds, passes, halftone, and manual power dial / mA notes).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "save_material_preset",
        "description": "Create or update a K40 material preset with speed, passes, halftone, and manual dial/mA reminder note.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "reng_feed": {"type": "string", "default": "150"},
                "veng_feed": {"type": "string", "default": "40"},
                "vcut_feed": {"type": "string", "default": "10"},
                "reng_passes": {"type": "string", "default": "1"},
                "veng_passes": {"type": "string", "default": "1"},
                "vcut_passes": {"type": "string", "default": "1"},
                "halftone": {"type": "integer", "default": 0},
                "dial_note": {"type": "string", "default": ""},
            },
            "required": ["name"],
        },
    },
    {
        "name": "list_jig_positions",
        "description": "List saved K40 jig (X, Y) bed positions.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "save_jig_position",
        "description": "Save a named K40 jig (X, Y) bed position.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "x": {"type": "number"},
                "y": {"type": "number"},
                "units": {"type": "string", "enum": ["mm", "in"], "default": "mm"},
            },
            "required": ["name", "x", "y"],
        },
    },
    {
        "name": "gui_get_status",
        "description": "[Tier 2 GUI] Get live status of the running K40 Whisperer window (loaded file, bounds, head position, active preset/dial note, cut quality).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "gui_load_design",
        "description": "[Tier 2 GUI] Load an SVG, DXF, or G-Code design file into the running K40 Whisperer window.",
        "inputSchema": {
            "type": "object",
            "properties": {"path": {"type": "string"}},
            "required": ["path"],
        },
    },
    {
        "name": "gui_apply_material_preset",
        "description": "[Tier 2 GUI] Apply a saved material preset in K40 Whisperer and return its manual dial/mA reminder.",
        "inputSchema": {
            "type": "object",
            "properties": {"name": {"type": "string"}},
            "required": ["name"],
        },
    },
    {
        "name": "gui_set_cut_quality",
        "description": "[Tier 2 GUI] Set Vector Cut quality parameters (kerf_offset, cut_overcut, tab_width, tab_spacing) in current units.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "kerf_offset": {"type": "number"},
                "cut_overcut": {"type": "number"},
                "tab_width": {"type": "number"},
                "tab_spacing": {"type": "number"},
            },
        },
    },
    {
        "name": "gui_apply_grid_array",
        "description": "[Tier 2 GUI] Tile the currently loaded design into a rows x cols grid with x_gap and y_gap in current units.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "rows": {"type": "integer", "minimum": 1},
                "cols": {"type": "integer", "minimum": 1},
                "x_gap": {"type": "number", "default": 5.0},
                "y_gap": {"type": "number", "default": 5.0},
            },
            "required": ["rows", "cols"],
        },
    },
    {
        "name": "gui_resize_design",
        "description": "[Tier 2 GUI] Resize the currently loaded design to width and/or height in current units (preserves aspect ratio if only one is given).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "width": {"type": "number"},
                "height": {"type": "number"},
            },
        },
    },
    {
        "name": "gui_load_reference_photo",
        "description": "[Tier 2 GUI] Load a real workpiece/bed photo as a visual-only reference sublayer behind the design.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "path": {"type": "string"},
                "width": {"type": "number"},
                "height": {"type": "number"},
                "x": {"type": "number", "default": 0.0},
                "y": {"type": "number", "default": 0.0},
                "opacity": {"type": "number", "default": 0.5},
                "rotation": {"type": "integer", "enum": [0, 90, 180, 270], "default": 0},
            },
            "required": ["path"],
        },
    },
    {
        "name": "gui_align_action",
        "description": "[Tier 2 GUI] Perform a strictly LASER-OFF alignment action: home, goto_jig, rapid_move, trace_boundary, or stop.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "string",
                    "enum": ["home", "goto_jig", "rapid_move", "trace_boundary", "stop"],
                },
                "jig_name": {"type": "string", "description": "Required for goto_jig"},
                "dx": {"type": "number", "description": "Relative X move in current units (for rapid_move)"},
                "dy": {"type": "number", "description": "Relative Y move in current units (for rapid_move)"},
                "shape": {"type": "string", "enum": ["hull", "box"], "default": "hull"},
                "loop": {"type": "boolean", "default": True},
            },
            "required": ["action"],
        },
    },
]


def handle_tool_call(name, args):
    args = args or {}
    store = k40_extensions.ExtrasStore()

    if name == "inspect_design":
        return inspect_design_file(
            args["path"],
            bed_width_mm=float(args.get("bed_width_mm", 320.0)),
            bed_height_mm=float(args.get("bed_height_mm", 220.0)),
        )
    if name == "list_material_presets":
        return {"presets": store.get_material_presets()}
    if name == "save_material_preset":
        preset = {
            "name": args["name"],
            "reng_feed": str(args.get("reng_feed", "150")),
            "veng_feed": str(args.get("veng_feed", "40")),
            "vcut_feed": str(args.get("vcut_feed", "10")),
            "reng_passes": str(args.get("reng_passes", "1")),
            "veng_passes": str(args.get("veng_passes", "1")),
            "vcut_passes": str(args.get("vcut_passes", "1")),
            "halftone": int(args.get("halftone", 0)),
            "dial_note": str(args.get("dial_note", "")),
        }
        store.save_material_preset(preset)
        return {"saved": preset}
    if name == "list_jig_positions":
        return {"jig_positions": store.get_jig_positions()}
    if name == "save_jig_position":
        store.save_jig_position(
            args["name"],
            float(args["x"]),
            float(args["y"]),
            str(args.get("units", "mm")),
        )
        return {"saved": args["name"]}

    # Tier 2 Live GUI Bridge tools
    if name == "gui_get_status":
        return _call_bridge("status", method="GET")
    if name == "gui_load_design":
        return _call_bridge("load_design", {"path": args["path"]})
    if name == "gui_apply_material_preset":
        return _call_bridge("apply_preset", {"name": args["name"]})
    if name == "gui_set_cut_quality":
        return _call_bridge("set_cut_quality", args)
    if name == "gui_apply_grid_array":
        return _call_bridge("apply_grid_array", args)
    if name == "gui_resize_design":
        return _call_bridge("resize_design", args)
    if name == "gui_load_reference_photo":
        return _call_bridge("load_reference_photo", args)
    if name == "gui_align_action":
        action = args["action"]
        if action == "home":
            return _call_bridge("home", {})
        if action == "goto_jig":
            return _call_bridge("goto_jig", {"name": args.get("jig_name", "")})
        if action == "rapid_move":
            return _call_bridge("rapid_move", {"dx": args.get("dx", 0.0), "dy": args.get("dy", 0.0)})
        if action == "trace_boundary":
            return _call_bridge(
                "trace_boundary",
                {"shape": args.get("shape", "hull"), "loop": bool(args.get("loop", True))},
            )
        if action == "stop":
            return _call_bridge("stop", {})
        raise ValueError("Unknown align action: %s" % action)

    raise ValueError("Unknown tool: %s" % name)


def _write_msg(msg):
    sys.stdout.write(json.dumps(msg) + "\n")
    sys.stdout.flush()


def main():
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except Exception:
            continue

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        # Notifications have no id and expect no response
        if req_id is None:
            continue

        try:
            if method == "initialize":
                result = {
                    "protocolVersion": PROTOCOL_VERSION,
                    "capabilities": {"tools": {}},
                    "serverInfo": SERVER_INFO,
                }
            elif method == "ping":
                result = {}
            elif method == "tools/list":
                result = {"tools": TOOLS}
            elif method == "tools/call":
                tool_name = params.get("name", "")
                tool_args = params.get("arguments") or {}
                try:
                    output = handle_tool_call(tool_name, tool_args)
                    result = {
                        "content": [{"type": "text", "text": json.dumps(output, indent=2)}],
                        "isError": False,
                    }
                except Exception as tool_exc:
                    result = {
                        "content": [{"type": "text", "text": "Error: %s" % tool_exc}],
                        "isError": True,
                    }
            else:
                _write_msg({
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "error": {"code": -32601, "message": "Method not found: %s" % method},
                })
                continue

            _write_msg({"jsonrpc": "2.0", "id": req_id, "result": result})
        except Exception as exc:
            _write_msg({
                "jsonrpc": "2.0",
                "id": req_id,
                "error": {"code": -32603, "message": str(exc)},
            })


if __name__ == "__main__":
    main()
