"""Общая конфигурация суставов для сервера на Raspberry Pi.

ВАЖНО: min/max/home должны совпадать с CFG[] и HOME_ANGLES[] в прошивке
esp32/arm_controller/arm_controller.ino. Если меняешь пределы — меняй в двух местах.
"""

JOINTS = [
    {"id": 0, "name": "База",          "min": 15, "max": 165, "home": 90},
    {"id": 1, "name": "Плечо",         "min": 20, "max": 160, "home": 110},
    {"id": 2, "name": "Локоть",        "min": 10, "max": 170, "home": 50},
    {"id": 3, "name": "Кисть",         "min": 20, "max": 160, "home": 90},
    {"id": 4, "name": "Поворот кисти", "min": 0,  "max": 180, "home": 90},
    {"id": 5, "name": "Схват",         "min": 20, "max": 90,  "home": 75},
]

NUM_JOINTS = len(JOINTS)
HOME = [j["home"] for j in JOINTS]
DEFAULT_SPEED = 110  # градусов в секунду, «комфортная» скорость по умолчанию
