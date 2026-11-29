# GuildFM — portrait touchscreen front surround V3

This **replaces all eight V1 frame sections**. It uses the **V2 corner profile that was physically printed and approved on 24 November 2026**, including the 1.2 mm outward-edge lip clearance. The front face and screen cut-out remain unchanged from the successful test.

## What's new in V3

- All eight front-surround segments have the tested V2 lip relief, continued around the whole perimeter.
- Every seam has a **shallow hidden pocket behind the visible 4.2 mm front face**.
- One small printed joining key bridges each pocket from behind, keeping the face alignment repeatable while leaving a narrow, symmetrical, approximately **0.22 mm front seam**.
- No exposed screw heads; no filler, sanding or paint required. Very small seam lines will still be visible in direct light.
- The existing **horizontal GuildFM logo** (building to left of lettering) is included unchanged as separate black/orange 3MF parts, but its fastening method is not finalised.

## What to print

All print files are generic 3MF geometry and are individually compatible with the Bambu A1 Mini's 180 × 180 × 180 mm volume. They are NOT pre-sliced Bambu Studio projects.

**Main black PLA frame (one of each):**

1. `frame_r1_c1.3mf` — upper left
2. `frame_r1_c2.3mf` — upper right
3. `frame_r2_c1.3mf` — left, upper middle
4. `frame_r2_c2.3mf` — right, upper middle
5. `frame_r3_c1.3mf` — left, lower middle
6. `frame_r3_c2.3mf` — right, lower middle
7. `frame_r4_c1.3mf` — bottom left
8. `frame_r4_c2.3mf` — bottom right

**Joining pieces:** `alignment_key_PRINT_8.3mf` — print eight identical keys. This is a **single printable part**, not eight keys arranged on one plate. Rotate it 90° as needed for horizontal seams.

**Optional logo:** `logo_logo_horizontal_backing_black.3mf` (black), `logo_logo_horizontal_orange.3mf` (orange). Original artwork is in `Source/`. The backing plate is 174 × 53 mm and the orange artwork is approximately 157 × 36 mm.

## Printing

- Printer: Bambu Lab A1 Mini with the nozzle actually installed (typically 0.4 mm).
- Material: PLA Matte black for frame and keys; orange PLA for logo artwork.
- Layer height: 0.20 mm. Wall loops: 3. Infill: 15% (start point, slicer may adjust).
- Supports: off, provided the parts lie **front face down (Z = 0)**, with their 23 mm rear skirts facing upwards.
- Check Bambu Studio's slice preview to ensure no isolated or unsupported layers before printing.
- Use the plate and nozzle temperatures suggested by the correct filament preset, not a universal hardcoded temperature.
- Keys should lie flat on the bed. Use a small first-layer brim if a print fails to adhere.

## Assembly sequence — do not attach to glass

1. **Dry-fit all eight frame sections** on the monitor with no keys or glue. Confirm no screen pixels are obscured and the new lip relief slides on as smoothly as the approved corner test.
2. Remove the frame sections from the monitor. Put them face down on a large, **clean padded flat surface**. Keep the display safely out of the work area.
3. Align the sections in a symmetrical 2-column × 4-row arrangement. The joins are between the top halves, between the bottom halves, and at three positions down each side (total eight joins).
4. Locate each shallow rectangular rear pocket, spanning two neighbouring segments. Dry-fit one key into each joint. There should be a little clearance for glue; don't force an overly tight key.
5. Use a *small amount of PLA-compatible epoxy or other suitable adhesive on the **printed pocket/key only***. Clamp or lightly tape the face flush on the flat work surface until cured according to the adhesive instructions. Do NOT glue the frame to the monitor or leave it curing on the display.
6. Keep the front seams uniform. Do not overfill with glue; escaping adhesive can stain the visible matte finish.
7. After curing, dry-fit the entire joined surround on the monitor again. If flexing or a local gap is seen, stop before permanent installation; don't force the frame.

**NB:** The eight insets are nominally 12.8 × 44 mm; the keys are 12.2 × 42.8 × 1.7 mm. Only 2.1 mm of face material is removed from behind, leaving 2.1 mm at the front. End-to-end visible panel seams are nominally 0.22 mm (the join key does not erase those lines).

## Limitations / still to design

- This is a **non-load-bearing decorative surround**, NOT a VESA mount or a finished fixture. The VESA stand supports the monitor.
- There are **no tested rear retaining clips or Pi bracket in this package**. Do not install as a permanent public-use kiosk until those are designed and tested.
- Cable access, ventilation, the monitor's rear casing curvature, and secure logo attachment remain open details.
- The new keys and pockets are CAD-checked but **have not been physically printed**; consider printing one key plus two neighbouring frame sections before committing to all eight, especially if your printer's clearances are unusually tight.

## File formats

- `3MF`: individual geometry files, Bambu Studio compatible.
- `STL`: same meshes.
- `STEP`: editable frame, key, and full eight-piece reference assembly CAD.
- `Source`: user's original GuildFM vector logo and OpenSCAD logo sources.
- `manifest.json`: dimensions, pocket locations, and checks.

Measurements and geometry are in millimetres. Front dimensions and VESA coordinates come from the user's physical measurements. The upper-left corner after V3 modification was boolean-compared with the physically approved V2 corner and found identical to within CAD tolerance.
