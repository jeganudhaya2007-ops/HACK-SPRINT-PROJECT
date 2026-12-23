// GenoSecure Edge Device Enclosure — Parametric OpenSCAD Source
// Outer dimensions: 130 x 90 x 44 mm (wall thickness: 2.5 mm)
// Note: Fingerprint sensor opening is OPTIONAL/TBD until confirmed in BoM.

W = 130;
D = 90;
H_BASE = 34;
H_LID = 10;
T = 2.5;
R = 3.0;
SHOW_FINGERPRINT_CUTOUT = false; // Set true once physical sensor dimensions are confirmed

module rounded_box(w, d, h, r) {
    hull() {
        for (x = [r, w - r])
            for (y = [r, d - r])
                translate([x, y, 0]) cylinder(h = h, r = r, $fn = 24);
    }
}

module base() {
    difference() {
        rounded_box(W, D, H_BASE, R);
        // Inner cavity
        translate([T, T, T]) rounded_box(W - 2*T, D - 2*T, H_BASE, R - 1);
        // USB power cutout (left wall for ESP32 USB)
        translate([-1, D/2 - 8, 8]) cube([T + 2, 16, 10]);
        // Buzzer sound vents (right wall)
        for (i = [0:2])
            translate([W - T - 1, 25 + i*8, 16]) cube([T + 2, 3, 12]);
    }
    // 4 M3 mounting standoffs in corners
    for (x = [8, W - 8])
        for (y = [8, D - 8])
            translate([x, y, T])
                difference() {
                    cylinder(h = H_BASE - T - 2, d = 7, $fn = 20);
                    cylinder(h = H_BASE, d = 2.6, $fn = 16);
                }
}

module lid() {
    difference() {
        union() {
            rounded_box(W, D, T, R);
            // Inner locating lip
            translate([T + 0.3, T + 0.3, -4])
                difference() {
                    cube([W - 2*T - 0.6, D - 2*T - 0.6, 4]);
                    translate([2, 2, -1]) cube([W - 2*T - 4.6, D - 2*T - 4.6, 6]);
                }
        }
        // SSD1306 OLED cutout (28 x 16 mm active area)
        translate([16, 54, -1]) cube([28, 16, T + 2]);
        // Green LED (5 mm) + Red LED (5 mm)
        translate([22, 34, -1]) cylinder(h = T + 2, d = 5.4, $fn = 20);
        translate([38, 34, -1]) cylinder(h = T + 2, d = 5.4, $fn = 20);
        // Blue push button hole (evidenced in Wokwi, 7 mm panel cap clearance)
        translate([30, 18, -1]) cylinder(h = T + 2, d = 7.2, $fn = 20);
        // Optional fingerprint sensor cutout (disabled until BoM confirms dimensions)
        if (SHOW_FINGERPRINT_CUTOUT) {
            translate([72, 16, -1]) cube([22, 28, T + 2]);
        }
        // M3 lid screw holes
        for (x = [8, W - 8])
            for (y = [8, D - 8])
                translate([x, y, -5]) cylinder(h = T + 7, d = 3.2, $fn = 16);
    }
    // Raised NFC tap-zone border outline (top right, PN532 antenna beneath)
    translate([60, 48, T])
        difference() {
            cube([56, 32, 0.8]);
            translate([2, 2, -0.5]) cube([52, 28, 2]);
        }
}

// Render separated for viewing/export
base();
translate([0, D + 18, 4]) lid();
