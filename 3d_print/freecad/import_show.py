#!/usr/bin/env python3
"""Сборка трёх демонстрационных файлов FreeCAD из show/*.stl.

Запуск (FreeCAD с GUI-модулем в консольном режиме):
    freecad --console import_show.py
(если цвет не важен, сработает и freecadcmd import_show.py)

Результат:
    freecad/Манипулятор.FCStd    — только рука в сборе
    freecad/Машинка.FCStd        — только машинка в сборе
    freecad/Всё в сборе.FCStd    — машинка + рука на деке
"""

import os
import sys

import FreeCAD as App
import Mesh

BASE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))  # 3d_print
SHOW = os.path.join(BASE, "show")
OUT = os.path.join(BASE, "freecad")
os.makedirs(OUT, exist_ok=True)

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

_COLOR_BY_FNAME = {}


def add_part(doc, group, fname, label, color):
    path = os.path.join(SHOW, fname + ".stl")
    if not os.path.exists(path):
        print("ПРОПУСК (нет файла):", path)
        return None
    mesh = Mesh.Mesh(path)
    obj = doc.addObject("Mesh::Feature", fname)
    obj.Label = label
    obj.Mesh = mesh
    if group is not None:
        group.addObject(obj)
    return obj


def colorize(doc, gui_doc):
    for obj in doc.Objects:
        try:
            vo = gui_doc.getViewProvider(obj)
        except Exception:
            vo = None
        if vo is None:
            try:
                vo = obj.ViewObject
            except Exception:
                vo = None
        if vo is None:
            print("нет ViewObject:", obj.Label)
            continue
        color = _COLOR_BY_FNAME.get(obj.Name, (0.7, 0.7, 0.72))
        try:
            vo.ShapeColor = color
            vo.DisplayMode = "Flat Lines"
        except Exception as exc:
            print("цвет не применён:", obj.Label, exc)


def build(filename, parts, group_name=None):
    doc = App.newDocument(os.path.splitext(filename)[0])
    _COLOR_BY_FNAME.clear()
    group = None
    if group_name:
        group = doc.addObject("App::DocumentObjectGroup", group_name)
    for fname, label, color in parts:
        add_part(doc, group, fname, label, color)
        _COLOR_BY_FNAME[fname] = color
    # поднимаем view providers (для цветов)
    gui_doc = None
    try:
        import FreeCADGui as Gui
        gui_doc = Gui.getDocument(doc)
    except Exception as exc:
        print("GUI недоступен:", exc)
    if gui_doc is not None:
        colorize(doc, gui_doc)
    path = os.path.join(OUT, filename)
    doc.saveAs(path)
    print("Сохранено:", path)
    App.closeDocument(doc.Name)


build("Манипулятор.FCStd", ARM_PARTS, "Рука")
build("Машинка.FCStd", CAR_PARTS, "Машинка")
build("Всё в сборе.FCStd", CAR_PARTS + ARM_ON_CAR, "Робот")

print("Готово.")
