#!/bin/bash
# Открыть три демонстрационные модели в FreeCAD:
#   Манипулятор.FCStd — только рука
#   Машинка.FCStd — только машинка
#   Всё в сборе.FCStd — машинка + рука на деке
cd "$(dirname "$0")"
nohup freecad \
  "freecad/Манипулятор.FCStd" \
  "freecad/Машинка.FCStd" \
  "freecad/Всё в сборе.FCStd" > /dev/null 2>&1 &
echo "FreeCAD запущен с тремя моделями."
