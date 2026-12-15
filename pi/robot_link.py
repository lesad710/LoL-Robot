"""Транспорт до ESP32: реальный UART или симулятор для работы без железа.

События, которые раздаются слушателям:
    {"type": "state",  "angles": [...], "drv": [l, r], "up": сек, ...}
    {"type": "status", "connected": bool, "mode": "serial"|"sim"}
    {"type": "log",    "text": "..."}
"""

from __future__ import annotations

import json
import threading
import time
from typing import Callable

from robot_config import HOME, JOINTS, NUM_JOINTS

try:
    import serial
    from serial.tools import list_ports
except ImportError:  # pragma: no cover - pyserial просто не установлен
    serial = None
    list_ports = None

Event = dict


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


class RobotLink:
    def __init__(self, port: str = "auto", baud: int = 115200, simulate: bool = False) -> None:
        self.port = port
        self.baud = baud
        self.simulate = simulate
        self.mode = "sim" if simulate else "serial"
        self.connected = False

        self._listeners: list[Callable[[Event], None]] = []
        self._lock = threading.Lock()
        self._ser = None
        self._alive = False
        self._thread: threading.Thread | None = None
        self._last_log: str | None = None

        self._last_state: Event = {
            "type": "state",
            "angles": [float(a) for a in HOME],
            "drv": [0.0, 0.0],
            "up": 0,
            "connected": False,
            "mode": self.mode,
        }

        # --- симулятор ---
        self._sim_start = time.monotonic()
        now = self._sim_start
        self._sim = [
            {"start": float(a), "target": float(a), "t0": now, "dur": 0.0}
            for a in HOME
        ]
        self._sim_drv = [0.0, 0.0]
        self._sim_next_emit = 0.0

    # ------------------------------------------------------------------ API
    def add_listener(self, callback: Callable[[Event], None]) -> None:
        self._listeners.append(callback)

    def start(self) -> None:
        if self._alive:
            return
        self._alive = True
        target = self._sim_loop if self.simulate else self._serial_loop
        self._thread = threading.Thread(target=target, name="robot-link", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._alive = False
        with self._lock:
            if self._ser is not None:
                try:
                    self._ser.close()
                except Exception:
                    pass
                self._ser = None
        if self._thread is not None:
            self._thread.join(timeout=2)

    def send(self, command: Event) -> bool:
        if self.simulate:
            try:
                self._sim_command(command)
            except (TypeError, ValueError):
                return False
            return True

        data = (json.dumps(command, ensure_ascii=False, separators=(",", ":")) + "\n").encode("utf-8")
        with self._lock:
            ser = self._ser
            if ser is None:
                return False
            try:
                ser.write(data)
                return True
            except Exception as exc:
                self._log(f"Ошибка отправки: {exc}")
                return False

    @property
    def status(self) -> Event:
        return {"type": "status", "connected": self.connected, "mode": self.mode}

    @property
    def last_state(self) -> Event:
        if self.simulate:
            return self._sim_event()
        return dict(self._last_state)

    # ------------------------------------------------------------- служебное
    def _emit(self, event: Event) -> None:
        for callback in list(self._listeners):
            try:
                callback(event)
            except Exception:
                pass

    def _set_connected(self, connected: bool) -> None:
        if connected == self.connected:
            return
        self.connected = connected
        self._emit(self.status)

    def _log(self, text: str) -> None:
        if text == self._last_log:
            return
        self._last_log = text
        self._emit({"type": "log", "text": text})

    # ------------------------------------------------------- реальный UART
    def _pick_port(self) -> str | None:
        if self.port and self.port != "auto":
            return self.port
        if list_ports is None:
            return None
        ports = list(list_ports.comports())
        for p in ports:
            dev = p.device or ""
            if any(key in dev for key in ("ttyUSB", "ttyACM", "serial0")):
                return dev
        return ports[0].device if ports else None

    def _serial_loop(self) -> None:
        if serial is None:
            self._log("pyserial не установлен — выполни: pip install pyserial")
            return

        while self._alive:
            port = self._pick_port()
            if not port:
                self._log("Последовательный порт не найден, жду…")
                time.sleep(3)
                continue
            try:
                ser = serial.Serial(port, self.baud, timeout=0.5)
            except Exception as exc:
                self._log(f"{port}: {exc}")
                time.sleep(3)
                continue

            with self._lock:
                self._ser = ser
            self._last_log = None
            self._set_connected(True)
            self._log(f"ESP подключён: {port}")

            try:
                while self._alive:
                    raw = ser.readline()
                    if not raw:
                        continue
                    try:
                        message = json.loads(raw.decode("utf-8", "replace").strip())
                    except (ValueError, UnicodeError):
                        continue
                    self._handle_esp_message(message)
            except Exception as exc:
                if self._alive:
                    self._log(f"Связь потеряна: {exc}")
            finally:
                with self._lock:
                    self._ser = None
                    try:
                        ser.close()
                    except Exception:
                        pass
                self._set_connected(False)
            time.sleep(2)

    def _handle_esp_message(self, message: Event) -> None:
        kind = message.get("t")
        if kind == "state":
            angles = message.get("a") or []
            if len(angles) != NUM_JOINTS:
                return
            drv = message.get("drv") or [0.0, 0.0]
            event: Event = {
                "type": "state",
                "angles": [float(a) for a in angles],
                "drv": [float(v) for v in drv],
                "up": int(message.get("up", 0)),
                "connected": True,
                "mode": "serial",
            }
            self._last_state = event
            self._emit(event)
        elif kind == "err":
            self._log("ESP: " + str(message.get("msg", "ошибка")))
        elif kind == "ready":
            self._log("ESP готов: " + str(message.get("fw", "")))

    # ---------------------------------------------------------- симулятор
    def _sim_loop(self) -> None:
        self._set_connected(True)
        self._log("Симуляция: железо не нужно, команды виртуальные")
        while self._alive:
            now = time.monotonic()
            if now >= self._sim_next_emit:
                self._sim_next_emit = now + 0.2
                self._emit(self._sim_event())
            time.sleep(0.02)

    def _sim_current(self, now: float) -> list[float]:
        angles: list[float] = []
        for joint in self._sim:
            if joint["dur"] > 0:
                progress = (now - joint["t0"]) / joint["dur"]
                if progress >= 1.0:
                    joint["start"] = joint["target"]
                    joint["dur"] = 0.0
                    angles.append(joint["target"])
                else:
                    smooth = progress * progress * (3.0 - 2.0 * progress)
                    angles.append(joint["start"] + (joint["target"] - joint["start"]) * smooth)
            else:
                angles.append(joint["target"])
        return angles

    def _sim_event(self) -> Event:
        now = time.monotonic()
        angles = self._sim_current(now)
        return {
            "type": "state",
            "angles": [round(a, 1) for a in angles],
            "drv": [round(v, 2) for v in self._sim_drv],
            "up": int(now - self._sim_start),
            "connected": True,
            "mode": "sim",
        }

    def _sim_pose(self, targets: list[float], ms: float) -> None:
        now = time.monotonic()
        current = self._sim_current(now)
        for i, value in enumerate(targets):
            angle = _clamp(float(value), JOINTS[i]["min"], JOINTS[i]["max"])
            self._sim[i].update(start=current[i], target=angle, t0=now, dur=ms)

    def _sim_command(self, command: Event) -> None:
        kind = command.get("t")
        now = time.monotonic()

        if kind == "pose":
            targets = command.get("a")
            if not isinstance(targets, list) or len(targets) != NUM_JOINTS:
                return
            self._sim_pose(targets, max(0.0, float(command.get("ms", 800))) / 1000.0)

        elif kind == "move":
            channel = command.get("ch")
            if not isinstance(channel, int) or not 0 <= channel < NUM_JOINTS:
                return
            current = self._sim_current(now)
            angle = _clamp(float(command.get("a", current[channel])), JOINTS[channel]["min"], JOINTS[channel]["max"])
            self._sim[channel].update(
                start=current[channel],
                target=angle,
                t0=now,
                dur=max(0.0, float(command.get("ms", 150))) / 1000.0,
            )

        elif kind == "home":
            self._sim_pose([float(a) for a in HOME], max(0.0, float(command.get("ms", 1200))) / 1000.0)

        elif kind == "stop":
            current = self._sim_current(now)
            for i, value in enumerate(current):
                self._sim[i].update(start=value, target=value, dur=0.0)
            self._sim_drv = [0.0, 0.0]

        elif kind == "relax":
            current = self._sim_current(now)
            for i, value in enumerate(current):
                self._sim[i].update(start=value, target=value, dur=0.0)
            self._log("Сервы расслаблены (симуляция)")

        elif kind == "drive":
            left = _clamp(float(command.get("l", 0.0)), -1.0, 1.0)
            right = _clamp(float(command.get("r", 0.0)), -1.0, 1.0)
            self._sim_drv = [left, right]

        elif kind == "state":
            self._emit(self._sim_event())
