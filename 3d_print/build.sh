#!/bin/bash
# Рендер всех деталей LoL Arm / LoL Car в STL.
# Требуется OpenSCAD 2021.01+ (в PATH или $OPENSCAD).
set -e
cd "$(dirname "$0")"
mkdir -p stl

OS="${OPENSCAD:-openscad}"
if ! command -v "$OS" >/dev/null 2>&1; then
  echo "OpenSCAD не найден: установи или задай OPENSCAD=/путь/к/openscad"
  exit 1
fi

ARM_PARTS="arm_base arm_turntable arm_shoulder_frame arm_upper_link arm_forearm arm_wrist_plate arm_gripper_base arm_gripper_crank arm_gripper_jaw arm_gripper_link"
CAR_PARTS="car_deck_front car_deck_rear car_motor_mount car_wheel car_skid car_kinect_bracket car_battery_tray car_ctrl_tray"

for p in $ARM_PARTS; do
  echo "==> arm: $p"
  "$OS" -D "part=\"$p\"" -o "stl/$p.stl" arm.scad
done

for p in $CAR_PARTS; do
  echo "==> car: $p"
  "$OS" -D "part=\"$p\"" -o "stl/$p.stl" car.scad
done

echo "Готово: $(ls stl | wc -l) файлов в stl/"
