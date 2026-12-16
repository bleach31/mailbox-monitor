/* M5Stack Timer Camera F (U082-F) · Rev N · one printed part · mm
   Official M5 Hardware TimerCamera-F.stl: wide body x=[48,72], y=[46,94].
   Here +Y = up in service, +Z = outward, camera back z=0 before base lift.
   Put the flat tape face on the bed as supplied. Do not tape the spring.
   Fit LED and insulated cable through REAR before applying tape. No cross-pins.
   Lower the camera from above, Grove downward. Pull the left tab gently left
   until clear (about 3.2 mm); do the same to remove camera vertically.
*/
$fn=96;
flat_depth=20; front_play=.40; side_play=.40;
lamp_diameter=5; flange_diameter=6; flange_thickness=1;
preview=false;
test_release=0;          // CAD check only; always print at zero.
test_component="dock";  // CAD check only: dock / fixed / latch.
base=2.4; w=24; h=48; wall=2.50;
C=w+11.12; lens_y=34; led_y=lens_y; low=led_y-28.50; top=led_y+8;
barrel_r=lamp_diameter/2+.13;
snug_r=barrel_r-.08;              // Rev L nominal Ø5.10 x 0.95 unchanged
flange_r=flange_diameter/2+.18;
post=9.80+2.40;                   // move seat towards the light by 2.4
front=post+flange_thickness+.18;
throat=front+flange_r-barrel_r;
face=throat+1.40;                 // cut back 1.62 relative to Rev L lens
assert(flat_depth>=19 && flat_depth<=22 && side_play>=.22 && front_play>=0);
assert(flange_diameter/2>barrel_r+.15 && flange_r<3.65);
assert(flange_thickness>=.65 && flange_thickness<=1.70);

module slab(a,b,c,d,z,t) { translate([a,c,z]) cube([b-a,d-c,t]); }
module plate(a,b,c,d,z,t,r) {
    hull() for(x=[a+r,b-r]) for(y=[c+r,d-r]) translate([x,y,z]) cylinder(h=t,r=r);
}
module profile(pts,y0,y1) {
    translate([0,y1,0])rotate([90,0,0])
        linear_extrude(height=y1-y0,convexity=6) polygon(pts);
}
module side(right=false) {
    translate([right ? w+side_play : -side_play,0,0])
           scale([right ? -1:1,1,1]) children();
}
module cradle() {
    f=flat_depth+front_play;
    // Keep the side key at y=7..12 accessible. Front lips only at the tail.
    plate(-2.97,C-8.14,.00,h-.35,-base,base,1.15);
    for(right=[false,true]) side(right) {
        profile([[-wall,-.2],[0,-.2],[0,f-1.3],[2.7,f+1.4],
                 [2.7,f+2.62],[-wall+.8,f+2.62],[-wall,f+1.82]],13.5,23.5);
        // Keep only the LED-side entrance guide. Latch-side guide removed.
        if(right) plate(-2.30,0,30,43.5,-.15,9.15,.7);
    }
    // Split end stops: no crossbar at the port. The official shell rests at Y=0.
    for(a=[-.55,w-4.25]){
        plate(a,a+4.80,-2.8,1.95,-base,base,.72);
        plate(a,a+4.80,-2.8,0,-.25,13.75,.52);
    }
    // A stout root outside the camera. Free leaf not backed by the tape pad.
    plate(-5.75,-1.0,13.5,20.54,-base,base+5.73,.95);
}
function bend(p,d) = [p.x-d*pow(min(1,max(0,(p.y-20.6)/28.5)),1.55),p.y];
module latch(d=0){
    // Constant thickness free span, bends to left parallel to bed. Rounded root.
    leaf=[[-5.65,15.2],[-1.7,15.2],[-1.7,19.0],[-3.15,20.6],
          [-3.70,22.4],[-3.70,51.2],[-5.25,51.2],[-5.25,22.4],[-5.65,20.6]];
    tooth=[[-5.05,47.5],[-3.75,47.5],[-3.35,48.38],[2.35,48.38],
           [2.35,49.20],[-1.35,54.25],[-5.05,54.25]];
    pad=[[-7.65,45.85],[-4.55,45.85],[-4.25,47.9],[-3.90,54.25],
         [-7.65,54.25]];
    translate([0,0,-base]){
        linear_extrude(height=base+5.65)
            offset(r=.52)offset(delta=-.52) polygon([for(p=leaf) bend(p,d)]);
        linear_extrude(height=base+8.75)
            offset(r=.25)offset(delta=-.25) polygon([for(p=tooth) bend(p,d)]);
        linear_extrude(height=base+10.05)
            offset(r=.75)offset(delta=-.75) polygon([for(p=pad) bend(p,d)]);
    }
}
module lamp_dock(){
    difference(){
        union(){
            plate(-10.45,7.70,low,top,-base,base,1.65);
            profile([[-7.50,-base+.06],[7.50,-base+.06],[7.50,8.65],
                     [0,15.05],[-7.50,8.65]],low+.35,led_y-3.90);
            plate(-5.50,5.50,led_y-6.45,led_y+3,-.18,5.65,1.20);
            translate([0,led_y,-.2]) cylinder(r=5.65,h=face-1.8);
            translate([0,led_y,face-2.04])cylinder(r1=5.65,r2=3.80,h=2.04);
        }
        // Entire rear open. Full 10.4 x 9.65 minimum under a 45-degree gable.
        profile([[-5.2,-base-.3],[5.2,-base-.3],[5.2,7.25],[0,12.45],[-5.2,7.25]],
              low-.25,led_y-5.10);
        profile([[-3.25,-base-.3],[3.25,-base-.3],[3.25,1.2],[0,4.45],[-3.25,1.2]],
              led_y-5.30,led_y+.70);
        translate([0,led_y,-base-.01])cylinder(h=.7,r1=flange_r+.52,r2=flange_r);
        translate([0,led_y,-base+.65])cylinder(h=front+base-.61,r=flange_r);
        translate([0,led_y,front])cylinder(h=throat-front+.02,r1=flange_r,r2=barrel_r);
        translate([0,led_y,throat-.02])cylinder(h=.31,r1=barrel_r,r2=snug_r);
        translate([0,led_y,throat+.27])cylinder(h=.95,r=snug_r);
        translate([0,led_y,throat+1.20])cylinder(h=.25,r1=snug_r,r2=snug_r+.17);
        // Two belt slots only, for strain relief on the INSULATED cable bundle.
        for(x=[-3.90,3.90])slab(x-.73,x+.73,low+4.15,low+7.65,-base-.3,21);
    }
}
translate([0,0,base]){
    if(test_component!="latch"){
        cradle();
        translate([C,0,0])lamp_dock();
    }
    if(test_component!="fixed")latch(test_release);
    if(preview){
        %color("#526581")plate(0,w,0,h,0,flat_depth,3);
        %color("#122030")translate([12,lens_y,flat_depth])cylinder(d=18,h=2.4);
        %color("#e38a28")translate([C,led_y,front+.15-flange_thickness]){
            cylinder(d=flange_diameter,h=flange_thickness);
            cylinder(d=lamp_diameter,h=6.4);
            translate([0,0,6.4])sphere(d=lamp_diameter);
        }
    }
}