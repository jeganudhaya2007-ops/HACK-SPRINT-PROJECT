# GenoSecure Edge Device CAD & Fabrication (`CAD/`)

## Deliverables Included
- **`source/genosecure_enclosure.scad`** — Editable parametric OpenSCAD model (includes rounded corners, OLED/LED/button cutouts, optional fingerprint cutout toggle).
- **`source/generate_stl.py`** — Reproducible Python (`numpy` + `matplotlib`) mesh & blueprint generator.
- **`STL/genosecure_base.stl`** — Base housing (`130 × 90 × 34 mm`, 2.5 mm wall, USB cutout, 4 corner standoffs).
- **`STL/genosecure_lid.stl`** — Top lid (`130 × 90 × 2.5 mm` with locating lip and raised PN532 tap-zone frame).
- **`renders/enclosure_views.png`** — Top, Front, Left Side, and 3D Isometric preview.

## Tooling Honesty Note
- `openscad`, `freecadcmd`, and `cadquery` are **not installed** in this environment.
- Binary `.stl` files and orthographic PNG drawings were generated programmatically with Python (`numpy` + `matplotlib`).
- **STEP export is not included** (open `source/genosecure_enclosure.scad` in FreeCAD or OpenSCAD if STEP format or boolean cylinder cutouts are required prior to final 3D printing).

## Recommended Fabrication Notes
- **Material:** PLA or PETG (non-metallic — essential so the PN532 NFC RF field passes cleanly through the top lid!).
- **Layer height:** `0.2 mm`, infill `20%`, wall loops `3`.
- **Fasteners:** 4× M3 screws (8–10 mm) into corner bosses.
- **Assembly check:** Verify your physical ESP32, PN532, OLED, and (if added) fingerprint sensor dimensions with calipers before printing.
