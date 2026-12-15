// =====================================================================
//  LoL — демонстрационные сборки для FreeCAD (show.scad)
//
//  Каждая деталь экспортируется УЖЕ ПОСТАВЛЕННОЙ в сборочные координаты
//  (мир: Z вверх, рука стоит; машинка — дека в плоскости XY).
//  Затем show_stl → FreeCAD (см. freecad/import_show.py).
//
//  Рендер: openscad -D 'part="arm_show_base"' -o show/arm_show_base.stl show.scad
// =====================================================================

use <arm.scad>
use <car.scad>

// Рабочая система координат руки (raw: X вверх) -> мир (Z вверх)
module to_world() { rotate([0, -90, 0]) rotate([-90, 0, 0]) children(); }

// Цепочка руки до предплечья: мир = база + диск + рама + балка + предплечье
module arm_chain() {
  to_world()
    translate([68, 5.25, 42.3]) rotate([0, 90, 0])     // рама на диске
      translate([-14.7, 15.5, 28])                     // балка в раме
        translate([166.85, 14.5, 0])                   // предплечье на локте
          children();
}

// ------------------------------- РУКА -------------------------------
module arm_show_base()        { to_world() arm_base_raw(); }
module arm_show_turntable()   { to_world() translate([55, 15.25, 42.3]) rotate([0, 90, 0]) arm_turntable(); }
module arm_show_shoulder()    { to_world() translate([68, 5.25, 42.3]) rotate([0, 90, 0]) arm_shoulder_frame_raw(); }
module arm_show_upper()       { to_world() translate([68, 5.25, 42.3]) rotate([0, 90, 0]) translate([-14.7, 15.5, 28]) arm_upper_link_raw(); }
module arm_show_forearm()     { arm_chain() arm_forearm(); }
module arm_show_wrist()       { arm_chain() translate([0, 0, 4]) arm_wrist_plate(); }
module arm_show_gripper_base()  { arm_chain() translate([0, 0, 4]) translate([195.75, 32.3, 22.2]) arm_gripper_base(); }
module arm_show_gripper_crank() { arm_chain() translate([0, 0, 4]) translate([195.75, 32.3, 22.2]) translate([0, 0, 35.6]) arm_gripper_crank(); }
module arm_show_gripper_jaw()   { arm_chain() translate([0, 0, 4]) translate([195.75, 32.3, 22.2]) translate([30, 0, 6]) arm_gripper_jaw(); }
module arm_show_gripper_link()  { arm_chain() translate([0, 0, 4]) translate([195.75, 32.3, 22.2]) translate([9, 0, 45.6]) rotate([0, 42.97, 0]) arm_gripper_link(); }

// ----------------------------- МАШИНКА -----------------------------
module car_show_deck_front()  { car_deck_front(); }
module car_show_deck_rear()   { translate([160, 0, 0]) car_deck_rear(); }
module car_show_mount_left()  { translate([85, 28, 5]) car_motor_mount(); }
module car_show_mount_right() { translate([85, -78, 5]) mirror([0, 1, 0]) car_motor_mount(); }
module car_show_wheel_left()  { translate([127, 95, 52]) rotate([-90, 0, 0]) car_wheel(); }
module car_show_wheel_right() { translate([127, -95, 52]) rotate([-90, 0, 0]) rotate([0, 0, 180]) car_wheel(); }
module car_show_skid()        { translate([7, -18, -10]) car_skid(); }
module car_show_kinect_front(){ translate([5, -25, 5]) car_kinect_bracket(); }
module car_show_kinect_rear() { translate([225, -25, 5]) mirror([1, 0, 0]) car_kinect_bracket(); }
module car_show_battery()     { translate([75, -26, 5]) car_battery_tray(); }
module car_show_ctrl()        { translate([199, 4, 5]) car_ctrl_tray(); }

// Рука на деке: ширина руки -> ширина деки, глубина -> длина (фронт к носу)
module car_arm_chain() {
  translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_chain() children();
}
module car_show_arm_base()        { translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_show_base(); }
module car_show_arm_turntable()   { translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_show_turntable(); }
module car_show_arm_shoulder()    { translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_show_shoulder(); }
module car_show_arm_upper()       { translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_show_upper(); }
module car_show_arm_forearm()     { car_arm_chain() arm_forearm(); }
module car_show_arm_wrist()       { car_arm_chain() translate([0, 0, 4]) arm_wrist_plate(); }
module car_show_arm_gripper_base()  { car_arm_chain() translate([0, 0, 4]) translate([195.75, 32.3, 22.2]) arm_gripper_base(); }
module car_show_arm_gripper_crank() { car_arm_chain() translate([0, 0, 4]) translate([195.75, 32.3, 22.2]) translate([0, 0, 35.6]) arm_gripper_crank(); }
module car_show_arm_gripper_jaw()   { car_arm_chain() translate([0, 0, 4]) translate([195.75, 32.3, 22.2]) translate([30, 0, 6]) arm_gripper_jaw(); }
module car_show_arm_gripper_link()  { car_arm_chain() translate([0, 0, 4]) translate([195.75, 32.3, 22.2]) translate([9, 0, 45.6]) rotate([0, 42.97, 0]) arm_gripper_link(); }

// =====================================================================
//  Компоненты-заглушки (для наглядности: сервы и электроника)
// =====================================================================
module mg996r_servo() {  // корпус 41.5x20.5x37, вал на +10.3 по X, вверх по Z
  translate([-27.25, -10.25, 0]) cube([54.5, 20.5, 2.6]);
  translate([-20.75, -10.25, 2.6]) cube([41.5, 20.5, 37]);
  translate([10.3, 0, 39.6]) cylinder(d = 12, h = 4.6);
  translate([10.3, 0, 44.2]) cylinder(d = 6, h = 3.4);
}
module sg90_servo() {     // 23.1x12.4x22.8, вал по центру, вверх по Z
  translate([-16.1, -6.2, 0]) cube([32.2, 12.4, 2.2]);
  translate([-11.55, -6.2, 2.2]) cube([23.1, 12.4, 22.8]);
  translate([0, 0, 25]) cylinder(d = 6.5, h = 2.2);
  translate([0, 0, 27.2]) cylinder(d = 5, h = 3.4);
}

module pi_zero() {
  translate([-32.5, -15, 0]) cube([65, 30, 1.6]);
  translate([-32.5, 15, 0]) cube([8, 6, 4]);
  translate([-32.5, -21, 0]) cube([8, 6, 4]);
}
module esp32_board() {
  translate([-26, -14, 0]) cube([52, 28, 1.6]);
  translate([-10, -10, 1.6]) cube([20, 20, 2.6]);
  translate([-22, 14, 0]) cube([10, 6, 4]);
}
module pca9685_board() {
  translate([-31, -12.5, 0]) cube([62, 25, 1.6]);
  translate([-25, 8, 1.6]) cube([50, 6, 3]);
}
module kinect_body() {
  translate([-141, -31.5, 0]) cube([282, 63, 70]);
  translate([-130, 12, 32]) cube([220, 18, 8]);
}
module battery_3s() {
  translate([-67.5, -22, 0]) cube([135, 44, 30]);
  translate([-20, -6, 30]) cube([40, 12, 6]);
}
module dcdc_buck() {
  translate([-34, -24, 0]) cube([68, 48, 22]);
  translate([-6, 0, 22]) cylinder(d = 14, h = 6);
}
module bts7960() {
  translate([-20, -21.5, 0]) cube([40, 43, 3]);
  translate([-16, -8, 3]) cube([32, 16, 25]);
}
module motor_jgb37() {  // ось Y: редуктор 37, банка 33, вал 6
  rotate([90, 0, 0]) {
    translate([0, 0, -24]) cylinder(d = 37, h = 24);
    translate([0, 0, -46.7]) cylinder(d = 33, h = 22.7);
    translate([0, 0, 0]) cylinder(d = 6, h = 21);
    translate([0, 0, -58.5]) cylinder(d = 32, h = 11.8);
  }
}
module mpu6500() {
  translate([-10, -7.5, 0]) cube([20, 15, 1.6]);
  translate([-6, -3.5, 1.6]) cube([12, 7, 1.6]);
}

// ------------------------- СЕРВЫ В РУКЕ -------------------------
module arm_show_servo_base()     { to_world() translate([5, 15.25, 32]) rotate([0, 90, 0]) mg996r_servo(); }
module arm_show_servo_shoulder() { to_world() translate([68, 5.25, 42.3]) rotate([0, 90, 0]) translate([0, -26, 41]) rotate([-90, 0, 0]) mg996r_servo(); }
module arm_show_servo_elbow()    { to_world() translate([68, 5.25, 42.3]) rotate([0, 90, 0]) translate([-14.7, 15.5, 28]) translate([138, 14.5, 13]) rotate([0, 90, 0]) rotate([0, 0, 180]) sg90_servo(); }
module arm_show_servo_pitch()    { arm_chain() translate([120, -11, 13]) rotate([0, 0, 180]) rotate([90, 0, 0]) sg90_servo(); }
module arm_show_servo_roll()     { arm_chain() translate([0, 0, 4]) translate([130, 32.3, 24.2]) rotate([0, -90, 0]) rotate([0, 0, 90]) sg90_servo(); }
module arm_show_servo_gripper()  { arm_chain() translate([0, 0, 4]) translate([195.75, 32.3, 22.2]) translate([0, 0, 6]) rotate([0, 0, -90]) sg90_servo(); }

// --------------------- ЭЛЕКТРОНИКА НА ДЕКЕ ---------------------
module car_show_pi()        { translate([217.5, -55, 9]) pi_zero(); }
module car_show_esp32()     { translate([204, 16, 9]) esp32_board(); }
module car_show_pca9685()   { translate([199, 17.5, 23]) pca9685_board(); }
module car_show_kinect()    { translate([-10, -31.5, 5]) kinect_body(); }
module car_show_battery_3s(){ translate([82.5, -22, 8]) battery_3s(); }
module car_show_dcdc()      { translate([161, -84, 5]) dcdc_buck(); }
module car_show_driver_l()  { translate([155, 30.5, 5]) bts7960(); }
module car_show_driver_r()  { translate([155, -73.5, 5]) bts7960(); }
module car_show_motor_l()   { translate([120, 74, 52]) motor_jgb37(); }
module car_show_motor_r()   { translate([120, -74, 52]) motor_jgb37(); }
module car_show_mpu()       { translate([248, 14.5, 5]) mpu6500(); }

// ------------------------------ Селектор ------------------------------
if (part == "arm_show_base") arm_show_base();
else if (part == "arm_show_turntable") arm_show_turntable();
else if (part == "arm_show_shoulder") arm_show_shoulder();
else if (part == "arm_show_upper") arm_show_upper();
else if (part == "arm_show_forearm") arm_show_forearm();
else if (part == "arm_show_wrist") arm_show_wrist();
else if (part == "arm_show_gripper_base") arm_show_gripper_base();
else if (part == "arm_show_gripper_crank") arm_show_gripper_crank();
else if (part == "arm_show_gripper_jaw") arm_show_gripper_jaw();
else if (part == "arm_show_gripper_link") arm_show_gripper_link();
else if (part == "car_show_deck_front") car_show_deck_front();
else if (part == "car_show_deck_rear") car_show_deck_rear();
else if (part == "car_show_mount_left") car_show_mount_left();
else if (part == "car_show_mount_right") car_show_mount_right();
else if (part == "car_show_wheel_left") car_show_wheel_left();
else if (part == "car_show_wheel_right") car_show_wheel_right();
else if (part == "car_show_skid") car_show_skid();
else if (part == "car_show_kinect_front") car_show_kinect_front();
else if (part == "car_show_kinect_rear") car_show_kinect_rear();
else if (part == "car_show_battery") car_show_battery();
else if (part == "car_show_ctrl") car_show_ctrl();
else if (part == "car_show_arm_base") car_show_arm_base();
else if (part == "car_show_arm_turntable") car_show_arm_turntable();
else if (part == "car_show_arm_shoulder") car_show_arm_shoulder();
else if (part == "car_show_arm_upper") car_show_arm_upper();
else if (part == "car_show_arm_forearm") car_show_arm_forearm();
else if (part == "car_show_arm_wrist") car_show_arm_wrist();
else if (part == "car_show_arm_gripper_base") car_show_arm_gripper_base();
else if (part == "car_show_arm_gripper_crank") car_show_arm_gripper_crank();
else if (part == "car_show_arm_gripper_jaw") car_show_arm_gripper_jaw();
else if (part == "car_show_arm_gripper_link") car_show_arm_gripper_link();
else if (part == "arm_show_servo_base") arm_show_servo_base();
else if (part == "arm_show_servo_shoulder") arm_show_servo_shoulder();
else if (part == "arm_show_servo_elbow") arm_show_servo_elbow();
else if (part == "arm_show_servo_pitch") arm_show_servo_pitch();
else if (part == "arm_show_servo_roll") arm_show_servo_roll();
else if (part == "arm_show_servo_gripper") arm_show_servo_gripper();
else if (part == "car_show_servo_base") translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_show_servo_base();
else if (part == "car_show_servo_shoulder") translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_show_servo_shoulder();
else if (part == "car_show_servo_elbow") translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_show_servo_elbow();
else if (part == "car_show_servo_pitch") translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_show_servo_pitch();
else if (part == "car_show_servo_roll") translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_show_servo_roll();
else if (part == "car_show_servo_gripper") translate([276, 15.25, 5]) rotate([0, 0, -90]) arm_show_servo_gripper();
else if (part == "car_show_pi") car_show_pi();
else if (part == "car_show_esp32") car_show_esp32();
else if (part == "car_show_pca9685") car_show_pca9685();
else if (part == "car_show_kinect") car_show_kinect();
else if (part == "car_show_battery_3s") car_show_battery_3s();
else if (part == "car_show_dcdc") car_show_dcdc();
else if (part == "car_show_driver_l") car_show_driver_l();
else if (part == "car_show_driver_r") car_show_driver_r();
else if (part == "car_show_motor_l") car_show_motor_l();
else if (part == "car_show_motor_r") car_show_motor_r();
else if (part == "car_show_mpu") car_show_mpu();
