#!/usr/bin/env python3
"""Дописывает GuiDocument.xml (цвета деталей) в готовые .FCStd.

FreeCAD в консольном режиме не создаёт view providers, поэтому цвета
вписываем прямо в XML внутри FCStd-архива. Формат: SchemaVersion 4,
PropertyColor = 0xAARRGGBB (десятичное).

Запуск: python3 inject_colors.py
"""

import os
import zipfile

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.dirname(os.path.abspath(__file__))

ARM_PARTS = [
    ("arm_show_base", "База", (0.74, 0.75, 0.80)),
    ("arm_show_turntable", "Диск", (0.68, 0.71, 0.78)),
    ("arm_show_shoulder", "Рама плеча", (0.63, 0.67, 0.76)),
    ("arm_show_upper", "Балка плеча", (0.58, 0.63, 0.73)),
    ("arm_show_forearm", "Предплечье", (0.53, 0.59, 0.71)),
    ("arm_show_wrist", "Кисть", (0.48, 0.55, 0.68)),
    ("arm_show_gripper_base", "База схвата", (0.43, 0.51, 0.65)),
    ("arm_show_gripper_crank", "Кривошип", (0.82, 0.44, 0.32)),
    ("arm_show_gripper_jaw", "Палец схвата", (0.87, 0.50, 0.38)),
    ("arm_show_gripper_link", "Тяга", (0.30, 0.58, 0.85)),
]

CAR_PARTS = [
    ("car_show_deck_front", "Дека передняя", (0.62, 0.66, 0.72)),
    ("car_show_deck_rear", "Дека задняя", (0.58, 0.62, 0.68)),
    ("car_show_mount_left", "Кронштейн мотора левый", (0.75, 0.75, 0.78)),
    ("car_show_mount_right", "Кронштейн мотора правый", (0.75, 0.75, 0.78)),
    ("car_show_wheel_left", "Колесо левое", (0.24, 0.26, 0.29)),
    ("car_show_wheel_right", "Колесо правое", (0.24, 0.26, 0.29)),
    ("car_show_skid", "Лыжа", (0.54, 0.58, 0.65)),
    ("car_show_kinect_front", "Скоба Kinect передняя", (0.44, 0.50, 0.60)),
    ("car_show_kinect_rear", "Скоба Kinect задняя", (0.44, 0.50, 0.60)),
    ("car_show_battery", "Лоток батареи", (0.55, 0.47, 0.36)),
    ("car_show_ctrl", "Этажерка ESP32+PCA9685", (0.34, 0.56, 0.44)),
]

ARM_ON_CAR = [(n.replace("arm_show_", "car_show_arm_"), l, c) for n, l, c in ARM_PARTS]

FILES = {
    "Манипулятор.FCStd": ARM_PARTS,
    "Машинка.FCStd": CAR_PARTS,
    "Всё в сборе.FCStd": CAR_PARTS + ARM_ON_CAR,
}


def packed(r, g, b):
    ir, ig, ib = int(round(r * 255)), int(round(g * 255)), int(round(b * 255))
    return (0xFF << 24) | (ir << 16) | (ig << 8) | ib


def gui_document(parts):
    rows = []
    rows.append("<?xml version='1.0' encoding='utf-8'?>")
    rows.append("<Document SchemaVersion=\"4\" ProgramVersion=\"1.1R\" FileVersion=\"1\">")
    rows.append(f"    <ViewProviderData Count=\"{len(parts)}\">")
    for fname, label, color in parts:
        rows.append(f"        <ViewProvider name=\"{fname}\" expanded=\"1\">")
        rows.append("            <Properties Count=\"2\" TransientCount=\"0\">")
        rows.append("                <Property name=\"DisplayMode\" type=\"App::PropertyEnumeration\" status=\"16777216\">")
        rows.append("                    <Extensions Count=\"1\">")
        rows.append("                        <String value=\"Shaded\"/>")
        rows.append("                    </Extensions>")
        rows.append("                    <Enumeration value=\"Shaded\"/>")
        rows.append("                </Property>")
        rows.append("                <Property name=\"ShapeColor\" type=\"App::PropertyColor\">")
        rows.append(f"                    <PropertyColor value=\"{packed(*color)}\"/>")
        rows.append("                </Property>")
        rows.append("            </Properties>")
        rows.append("        </ViewProvider>")
    rows.append("    </ViewProviderData>")
    rows.append("</Document>")
    return "\n".join(rows) + "\n"


def inject(path, parts):
    tmp = path + ".tmp"
    with zipfile.ZipFile(path, "r") as zin:
        names = zin.namelist()
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
            for name in names:
                data = zin.read(name)
                if name == "GuiDocument.xml":
                    continue
                zout.writestr(name, data)
            zout.writestr("GuiDocument.xml", gui_document(parts))
    os.replace(tmp, path)
    print("Цвета вписаны:", path)


for filename, parts in FILES.items():
    path = os.path.join(OUT, filename)
    inject(path, parts)

print("Готово.")
