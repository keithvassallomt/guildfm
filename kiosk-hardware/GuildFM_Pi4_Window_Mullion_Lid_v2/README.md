# GuildFM compact Pi 4 enclosure V2 — window-mullion lid; base unchanged

**Fit-test design**: the bare Raspberry Pi 4B mounts into a slim 92 × 60.5 × 31.5 mm open-sided sandwich enclosure.
This matches the monitor's approximately 62 mm rear strip in one dimension, with ~1.5 mm nominal margin. It has **not been test-fitted** against the monitor's curves, ventilation or cables.

## Included
- `3MF/`: base and cover, standard 3MF mesh files, no slicer settings
- `STL/` and `STEP/`: alternate mesh and editable CAD model formats
- `build_guildfm_pi4_lid_v2.py`: editable parametric CadQuery source
- `Reference/`: layout sketch, cross-section and original GuildFM vector logo

## Critical mounting dimensions
- Pi 4 board: 85 × 56 mm, mounting holes at 58 × 49 mm, Ø2.7 mm (official mechanical drawing)
- Bottom printed plate 2.6 mm; board standoffs 6 mm; board thickness assumed 1.6 mm
- 18.7 mm high tubular supports integral with removable cover
- Overall assembled height 31.5 mm, or approximately 56.5 mm from monitor front if attached to 25 mm-thick rear section
- Cover ventilation is a **building silhouette traced from your SVG**, not the Raspberry Pi logo. The ten solid windows are retained, connected to the lid by 1.6 mm wide vertical mullions reaching the roofline. The rest of the silhouette remains an open vent. This V2 update changes only the cover; use the base you already printed.

## Hardware — IMPORTANT
- **4 × M2.5 × 30 mm screws**, with a suitable head to rest securely on the cover's Ø2.8 mm clearance holes.
- The screws pass from outside of the lid through its integrated support tubes, through the Pi's holes and into 2.08 mm blind pilot holes in the printed base.
- You may need to slightly adjust pilot-hole diameter for your PLA and actual screws. Tighten gently; do not crush PCB or strip plastic threads.
- Fasten it while unpowered and inspect the PCB spacing before plugging anything in.

## Print
- Bambu Lab A1 Mini, PLA matte, 0.2 mm layer height, 3 walls, 15–20% infill.
- **Base**: outside/flat bottom on bed, four short standoffs facing up.
- **Cover**: outside flat face on bed, four tall tubes pointing up.
- Neither should require supports if sliced in that orientation. Always inspect Preview.

## Safety & final fit
- The enclosure sides are deliberately open for **micro HDMI, USB-C power, USB/Ethernet and microSD access**.
- **Keep clear of monitor vents, exposed mains and the four VESA mount holes.** Do not mount directly on vents or interfere with monitor connections.
- A 60.5 mm footprint does not guarantee a fit where the monitor's curved rear edges reduce the usable width; check physical fit before applying tape.
- Its 31.5 mm thickness is calculated for a bare Pi 4 with stock connectors. A tall heatsink, HAT, fan or unusual plugs may require a redesign.
- Track Pi temperature after final installation; PLA is not suitable for contact with hot components.
- The Pi case alone is provided. The power-strip mount is deliberately a separate project and is not included.

Official reference: Raspberry Pi 4 Model B datasheet, Section 3, mechanical specifications.
