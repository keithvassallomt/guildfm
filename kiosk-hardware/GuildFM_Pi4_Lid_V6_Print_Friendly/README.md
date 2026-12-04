# GuildFM Pi 4 lid V6 — print-friendlier building texture

## Why V5 triggered Bambu Studio's floating-region warning
The V5 building was recessed 0.48 mm from the bottom-facing surface and had an additional 0.28 mm of grooves. Slicing with the decorative side against the build plate starts substantial areas of building **above the build plate without underlying filament**. Watertight geometry alone did not make the model printable.

## V6 design
- Same lid perimeter **92 × 60.5 mm** and same mounting boss pattern and overall height (21.3 mm), from original V4 geometry.
- **Building background still recessed 0.48 mm** below the surrounding exterior face.
- The textured diagonal lines are now narrow **raised ribs** inside that recess; they run from the build-plate surface into the solid lid, supporting the recessed areas and leaving about **0.63 mm-wide grooves between ribs**. Pitch **1.35 mm**, rib width **0.72 mm**.
- **10 windows/door openings remain through-holes**. Radio mast remains recessed.
- No separate floating window islands or added mullions.
- Original base remains unchanged.

## Printing
- Place **outside decorative face DOWN**, screw standoffs upwards.
- PLA Matte, 0.20 mm layers, 3 walls, 15% infill. No supports if Bambu Studio preview clears the warning.
- **Important:** The slicer still needs to check this model. A watertight and self-connected mesh does not guarantee that Bambu Studio's specific floating-region detector will pass. If it warns again, do not print; inspect the highlighted layer/position.
- Print a small test or inspect all early layers before printing the complete lid.

## Original source
Built from the original approved V4 STEP and logo image. The v5 unsupported grooved underside was replaced with supportive raised hatch ribs inside the same 0.48 mm recess.
