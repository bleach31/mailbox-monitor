# Timer Camera F wall holder — Rev A (unverified fit)

Source: official M5Stack U082-F dimensional drawing, https://docs.m5stack.com/ja/unit/TimerCamera-F (48 × 24 × 23.3 mm overall, 20 mm housing depth, 18.1 mm lens housing diameter). Not compatible by assumption with TimerCamera-X or old M5Camera-F.

One-piece, rear adhesive plate, short slide rails below lens, bottom stops, integral in-plane flexible keeper. Release by pushing keeper outward, then sliding device approximately 24 mm toward its top edge and lifting away. Leave at least 30 mm free at withdrawal end and 6 mm beside keeper. Use only after fit and retention verification; do not mount above people, or on the ceiling, until adhesion and latch have been tested. Tape only the rectangular back plate, not the flex arm. No camera modification, screws or external illumination required. Lens, power button area and USB/Grove opening intentionally left accessible; actual connectors and wide-angle vignetting require check.

Nominal holder envelope 32.3 × 53.9 × 26.05 mm, rectangular tape face 29.3 × 49.9 mm, device side clearance 0.45 mm each, front clearance 0.45 mm. Local OpenSCAD export: watertight, one connected component, volume 6667.3 mm³. This proves mesh validity, not mechanical strength or compatibility.

Print on Bambu P1S: PETG suggested for flex keeper, flat tape face on bed, 0.2 mm layers, 4 walls, 20–30% infill, no supports intended (45 degree rail lips). Inspect overhangs in slicer. Use clean compatible double-sided mounting tape, approximately 20 × 40 mm, following tape instructions. Check temperature, humidity, adhesive strength and flap interference. Do not cover the cantilever with tape. If fit too tight, increase side_clearance/front_clearance in OpenSCAD and re-export; do not force the housing. Test repeated insertion/removal, latch wear, orientation, camera framing and Wi-Fi. Prefer vertical wall; if horizontal/overhead use is needed, verify positive retention separately.

Generate STL: `openscad -o timercam_f_wall_holder.stl hardware/timercam_f_wall_holder.scad`. No hardware measurement or print has been performed yet.
