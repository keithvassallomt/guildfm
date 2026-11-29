// GuildFM original SVG artwork, rearranged into a compact horizontal logo.
// No redrawing: both elements are clipped from the original SVG geometry.
// Physical size: backing 174 × 53 mm, no AMS required.

module svg_base() { scale([0.8291823323,0.8291823323]) import("guildfm-logo-orange.svg", center=false); }
module original_wordmark() { intersection() { svg_base(); translate([-5,-5]) square([100,35]); } }
module original_building() { intersection() { svg_base(); translate([-5,30.5]) square([100,60]); } }
module horizontal_art() {
  translate([2.73286126,-16.54900363]) scale([0.80210553,0.80210553]) original_building();
  translate([79.50000000,12.32911111]) scale([0.95555556,0.95555556]) original_wordmark();
}

// 4.4mm black PLA backing with 0.7mm locator recesses for orange SVG parts.
// Plate bottom is z=0, pockets open upwards.
$fn=72;
difference() {
  linear_extrude(height=4.4) translate([87.0,26.5]) offset(r=8) square([158,37], center=true);
  translate([0,0,3.7]) linear_extrude(height=0.85,convexity=10) offset(r=0.22) horizontal_art();
}
