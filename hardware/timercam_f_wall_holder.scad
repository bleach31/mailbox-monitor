// Timer Camera F U082-F wall holder, rev C. Units mm.
// Print with tape face on the build plate (as modelled). PETG preferred.
// Source: https://docs.m5stack.com/ja/unit/TimerCamera-F
// Nominal body 24 x 48 x 20 mm; lens projects a further 3.3 mm.
body_w = 24;
body_h = 48;
body_d = 20;
side_clearance = 0.20; // each side
front_clearance = 0.20;
base = 3;
rail_wall = 2.2;
lip = 1.8;
rail_top = 23.5; // below the lens; center is 34 mm from the bottom
bottom_gap = 0; // bottom edge seats directly against the stop
port_opening = 15.6;
arm_t = 1.8;
arm_gap = 1.2;
arm_height = 8;
arm_root = 18;
arm_root_end = 22;
keeper_gap = 0.25;
keeper_width = 8.2; // hook inner x-coordinate, engages the flat top edge
keeper_length = 2.5;
plate_end = body_h - 0.5;
inside = body_w/2 + side_clearance;
outside = inside + rail_wall;
front = base + body_d + front_clearance;
arm_x = outside + arm_gap;
keeper_y = bottom_gap + body_h + keeper_gap;
// LED faces the same direction as the camera (+Z). Flange seats underneath the collar.
led_hole = 5.1;
led_od = 9;
led_x = -outside - 3.5;
led_y = 19.5;
led_top = front - 2;
led_ring = 3;
led_window = 6.5;
led_window_top = led_top-led_ring;
// A pair of 45 degree self-supporting lips. Device slides along Y.
module right_rail(y0,y1) {
    translate([0,y1,0]) rotate([90,0,0]) linear_extrude(height=y1-y0)
        polygon([[inside,base-0.25],[outside,base-0.25],
                 [outside,front+lip+0.8],[inside-lip,front+lip+0.8],
                 [inside-lip,front+lip],[inside,front]]);
}
module rails(y0,y1) {
    right_rail(y0,y1);
    mirror([1,0,0]) right_rail(y0,y1);
}
module bottom_stop() {
    // Central cutout leaves USB-C and HY2.0-4P access. Remove to charge if plug is large.
    translate([port_opening/2,-2.4,base-0.25])
        cube([outside-port_opening/2,2.4,8.25]);
}
module holder() {
    union() {
        // Flat uninterrupted adhesive surface; don't extend tape under flexible arm.
        translate([-outside,-2.4,0]) cube([2*outside,plate_end+2.4,base]);
        bottom_stop(); mirror([1,0,0]) bottom_stop();
        // Side button area y=5..15.5 remains open; upper half and lens unobstructed.
        rails(0,4.5);
        rails(15.5,rail_top);
        // In-plane PETG cantilever, free of plate beyond root.
        translate([outside-0.5,arm_root,0])
            cube([arm_gap+arm_t+0.5,arm_root_end-arm_root,arm_height]);
        translate([arm_x,arm_root,0])
            cube([arm_t,keeper_y+keeper_length-arm_root,arm_height]);
        // Hook crosses top edge but is not bonded to plate (plate ends at y=47.5).
        translate([keeper_width,keeper_y,0])
            cube([arm_x+arm_t-keeper_width,keeper_length,arm_height]);
    }
}
module led_holder() {
    difference() {
        translate([led_x,led_y,0]) cylinder(d=led_od,h=led_top,$fn=96);
        // Insert the dome upward from the side window. The flange is retained
        // below the collar; the lower cavity clears the flange and solder joints.
        translate([led_x,led_y,led_window_top-0.1]) cylinder(d=led_hole,h=led_ring+0.2,$fn=96);
        translate([led_x,led_y,-0.1]) cylinder(d=led_window,h=led_window_top+0.1,$fn=96);
        translate([led_x-led_od/2-0.1,led_y-led_window/2,-0.1])
            cube([led_od/2+0.1,led_window,led_window_top+0.1]);
        // Lead-in chamfer at the underside of the collar.
        translate([led_x,led_y,led_window_top-0.01]) cylinder(d1=led_hole+0.6,d2=led_hole,h=0.31,$fn=96);
    }
}
assert(side_clearance>0 && front_clearance>0 && lip>0);
assert(rail_top < body_h-14-18.1/2+bottom_gap);
assert(plate_end < keeper_y);
assert(led_x+led_hole/2 < -outside);
assert(led_x+led_od/2 > -outside);
union(){holder();led_holder();}
