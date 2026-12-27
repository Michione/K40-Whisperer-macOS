# K40 Whisperer for macOS (Enhanced Fork)

> [!WARNING]
> **Work in Progress — Not Tested Yet:** This fork is under active development and has not been tested on a K40 laser cutter yet. Use with caution and supervise the machine at all times.

An actively modernized macOS fork of [Scorchworks K40 Whisperer](https://www.scorchworks.com/K40whisperer/k40whisperer.html) (based on [rsre/K40-Whisperer-macOS](https://github.com/rsre/K40-Whisperer-macOS)), adding alignment, batching, and cut-quality tools alongside Apple Silicon & modern macOS packaging fixes.

> K40 Whisperer is an alternative to the Laser Draw (LaserDRW) program that comes with Chinese K40 laser cutters. It reads SVG, DXF, and G-Code files and sends commands directly to the K40 controller without requiring a USB dongle.

![K40 Whisperer running on macOS](./K40-Whisperer-running-on-macOS.png "K40 Whisperer on macOS")

---

## What's New in This Fork

### Alignment & Framing
* **Continuous Contour Trace Loop** (`Tools → Loop Trace Design Boundary`, `⌘⇧T`, or checkbox in `⌘T`): Repeatedly traces the design contour pass-by-pass so you can align your workpiece under the red dot until you press **Pause / Stop** or `Esc`.

* **Square (Bounding-Box) Frame & Contour (Hull) Frame**: Switch between rectangular bounding-box framing and convex-hull contour framing inside `Tools → Trace Design Boundary` (`⌘T`).
* **Click-to-Move on Canvas** (`Tools → Click-to-Move on Canvas`): Click anywhere on the bed preview to rapid-move the laser head directly to that point.
* **Keyboard Jogging**: Use `↑ ↓ ← →` to jog by `jog_step`, `Shift + Arrow` for `10×` coarse moves, and `Option + Arrow` for `0.1×` fine nudges.
* **Saved Jig Positions** (`Tools → Saved Jig Positions...`): Save repeatable named `(X, Y)` bed coordinates for one-click `Home → GoTo` alignment.
* **Reference Photo Overlay** (`Tools → Reference Photo Overlay...` / `View → Show Reference Photo`): Load a real photo of your workpiece or bed as a visual-only sublayer behind your design with **2-Point Scale Calibration**, **Center Design on Photo**, bed X/Y positioning, rotation, and opacity control (never sent to the laser).

### Cut Quality (Vector Cut)
* **Kerf Offset, Closed-Loop Overcut & Tabs / Bridges** (`Settings → Cut Quality (Kerf / Overcut / Tabs)...`):
  * **Kerf Offset**: Expand or shrink closed vector cut loops using `pyclipper` for tight press-fit joints.
  * **Closed-Loop Overcut**: Extend closed cut paths past the start point for clean seams.
  * **Tabs / Bridges**: Leave uncut bridges of configurable width and spacing so small parts stay held in place.
* **Duplicate Line Remover** (`Tools → Remove Duplicate Lines`): Strips identical or reversed stacked vector paths to prevent double-cuts and charred edges.
* **Visual Cut-Order Preview** (`Tools → Preview Cut Order...`, `⌘P`): Animated path simulator with a scrubber showing rapid moves, vector engrave, vector cut, and G-Code order before firing.
* **Built-In Test Pattern Generator** (`Tools → Generate Test Pattern...`): Generates Kerf Gauge combs, 100×100 mm Scale Calibration Squares, Variable-Speed G-Code Test Strips, and Greyscale / Halftone Raster Test Cards directly inside the app.

### Workflow & Batching
* **Grid Array** (`Tools → Grid Array (Repeat Design)...`): Duplicate vector and raster designs into a `Rows × Columns` grid with configurable X/Y gaps.
* **Quick Resize** (`Tools → Resize Design...`): Scale loaded vector + raster designs to an exact width or height with optional aspect-ratio lock.
* **Auto-Reload on File Change** (`File → Auto-Reload on File Change`): Automatically reloads the current design whenever you save it in Inkscape.
* **Open Recent** (`File → Open Recent`): Quick access to your last 10 opened designs.

### K40 Safety & Quality of Life
* **Material Presets with Manual Dial / mA Reminders** (`Tools → Material Presets (Dial Notes)...`): Save speeds, passes, halftone mode, and a reminder note for your K40's manual power dial / mA setting.
* **Pre-Fire Safety Prompt** (`Settings → Pre-Fire Safety Prompt`): Optional pre-job checklist (water pump, exhaust/air assist, lid & glasses, plus active dial/mA reminder) before firing.
* **Live Remaining Time (ETA)**: Displays elapsed and estimated remaining time in the status bar while sending laser data.
* **Job Log & CO₂ Tube Hour Counter** (`Tools → Job Log & Tube Hours...`): Automatically logs completed laser jobs (time, file, operation, speeds, dial note) and tracks cumulative CO₂ tube firing hours.
* **MCP Server + Toggleable GUI Bridge** (`Settings → Enable MCP GUI Bridge` / `Settings → MCP Bridge Settings...`):
  * Standalone stdio MCP server (`src/k40_mcp_server.py`) for AI assistants: preflight SVG/DXF inspection (`inspect_design`), material preset & jig management, live GUI job setup (load design, apply presets, kerf/overcut/tabs, grid array, resize, reference photo overlay), and strictly **laser-off** alignment (`home`, `goto_jig`, `rapid_move`, `trace_boundary`, `stop`).
  * Opt-in localhost bridge (`127.0.0.1:8765`, off by default) toggleable in **Settings**; laser firing is never exposed over MCP.

### macOS & Packaging Modernization
* **Apple Silicon & Modern Tk Fixes**: Fixed Tcl/Tk 9.x negative canvas width crash on startup, added `/opt/homebrew/bin/inkscape` and case-sensitive APFS Inkscape path detection, and added `libusb-1.0` backend discovery + `.app` bundling.
* **macOS Sleep Prevention**: Uses `caffeinate` during active laser jobs so macOS doesn't sleep mid-engrave.
* **Rebuilt Packaging & CI**: Fixed `build_macOS.sh` DMG staging (`UDZO` compressed DMG with `/Applications` symlink), modernized `src/k40_whisperer.spec` (dynamic version, `NSPrincipalClass`, `upx=False`), pinned `src/requirements.txt`, removed unused assets, and added a GitHub Actions `macos-latest` build workflow.

---

## Running from Source (macOS)

Install [Homebrew](https://brew.sh/) (if needed), then install Inkscape, `libusb`, and Python Tk:
```sh
brew install --cask inkscape
brew install libusb python@3.12 python-tk@3.12
```

Create a virtual environment and run:
```sh
/opt/homebrew/bin/python3.12 -m venv .venv
.venv/bin/pip install -r src/requirements.txt
.venv/bin/python src/k40_whisperer.py
```

## Building the macOS `.app` Bundle & `.dmg`

Run `./build_macOS.sh` from the repository root to create `K40 Whisperer.app` in `./dist`.

Options:
* `-s` — Setup build environment (Homebrew, `Brewfile`, `pyenv`)
* `-d` — Also build a compressed `.dmg` disk image in `./dist`
* `-e` — Keep the temporary Python virtual environment after building
* `-v` — Verbose PyInstaller output
* `-h` — Show usage help

Example:
```sh
./build_macOS.sh -d
```
