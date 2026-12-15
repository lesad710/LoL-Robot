#!/usr/bin/env python3
"""Веб-сервер управления рукой-манипулятором.

Raspberry Pi отдаёт страницу с ползунками, хранит позы и гоняет JSON-команды
на ESP32 по UART. Без железа запускается с --sim.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import math
import threading
from contextlib import asynccontextmanager
from pathlib import Path

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from robot_config import DEFAULT_SPEED, HOME, JOINTS, NUM_JOINTS
from robot_link import RobotLink

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
POSES_FILE = BASE_DIR / "poses.json"
SITE_DIR = BASE_DIR.parent / "site"   # сайт-презентация с 3D-моделью

CONFIG = {"port": "auto", "baud": 115200, "sim": False}

DEFAULT_POSES: dict[str, list[float]] = {
    "Домой": [float(a) for a in HOME],
    "Сложить": [90.0, 30.0, 165.0, 160.0, 90.0, 80.0],
    "Взять": [90.0, 120.0, 65.0, 55.0, 90.0, 30.0],
    "Поднять": [90.0, 85.0, 45.0, 85.0, 90.0, 30.0],
}

clients: set[WebSocket] = set()
outbox: asyncio.Queue = asyncio.Queue()
main_loop: asyncio.AbstractEventLoop | None = None
link: RobotLink | None = None

last_state: dict = {
    "type": "state",
    "angles": [float(a) for a in HOME],
    "drv": [0.0, 0.0],
    "up": 0,
    "connected": False,
    "mode": "serial",
}
last_status: dict = {"type": "status", "connected": False, "mode": "serial"}

poses_lock = threading.RLock()


# --------------------------------------------------------------------- позы
def _write_poses_unlocked(poses: dict[str, list[float]]) -> None:
    tmp = POSES_FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(poses, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(POSES_FILE)


def load_poses() -> dict[str, list[float]]:
    with poses_lock:
        try:
            data = json.loads(POSES_FILE.read_text(encoding="utf-8"))
        except FileNotFoundError:
            data = dict(DEFAULT_POSES)
            _write_poses_unlocked(data)
            return data
        except (ValueError, OSError):
            return dict(DEFAULT_POSES)
        if not isinstance(data, dict):
            return dict(DEFAULT_POSES)
        return data


def save_poses(poses: dict[str, list[float]]) -> None:
    with poses_lock:
        _write_poses_unlocked(poses)


# --------------------------------------------------------------- связь с ESP
def _on_link_event(event: dict) -> None:
    global last_state, last_status
    kind = event.get("type")
    if kind == "state":
        last_state = event
    elif kind == "status":
        last_status = event
    if main_loop is not None:
        try:
            main_loop.call_soon_threadsafe(outbox.put_nowait, (event, None))
        except RuntimeError:
            pass


async def _pump() -> None:
    """Единственное место, откуда уходят сообщения в веб-сокеты."""
    while True:
        event, target = await outbox.get()
        targets = [target] if target is not None else list(clients)
        for ws in targets:
            try:
                await asyncio.wait_for(ws.send_json(event), timeout=3)
            except Exception:
                clients.discard(ws)


def _toast(text: str, target: WebSocket | None = None) -> None:
    event = {"type": "log", "text": text}
    if main_loop is None:
        return
    try:
        main_loop.call_soon_threadsafe(outbox.put_nowait, (event, target))
    except RuntimeError:
        pass


# ------------------------------------------------------------------ команды
def _number(value) -> float | None:
    try:
        result = float(value)
    except (TypeError, ValueError):
        return None
    return result if math.isfinite(result) else None


def _clamp_joint(index: int, value: float) -> float:
    joint = JOINTS[index]
    return max(float(joint["min"]), min(float(joint["max"]), value))


def _duration(value, default: int) -> int:
    number = _number(value)
    if number is None:
        return default
    return int(max(0, min(10000, number)))


def _handle_ui_command(ws: WebSocket, message: dict) -> None:
    if link is None:
        _toast("Нет соединения с контроллером", ws)
        return

    kind = message.get("t")

    if kind == "pose":
        angles = message.get("a")
        if not isinstance(angles, list) or len(angles) != NUM_JOINTS:
            _toast(f"Поза должна содержать {NUM_JOINTS} углов", ws)
            return
        cleaned: list[float] = []
        for i, value in enumerate(angles):
            number = _number(value)
            if number is None:
                _toast("Некорректный угол в позе", ws)
                return
            cleaned.append(round(_clamp_joint(i, number), 1))
        link.send({"t": "pose", "a": cleaned, "ms": _duration(message.get("ms"), 800)})

    elif kind == "move":
        channel = message.get("ch")
        if not isinstance(channel, int) or not 0 <= channel < NUM_JOINTS:
            _toast("Некорректный номер сустава", ws)
            return
        number = _number(message.get("a"))
        if number is None:
            _toast("Некорректный угол", ws)
            return
        angle = round(_clamp_joint(channel, number), 1)
        link.send({"t": "move", "ch": channel, "a": angle, "ms": _duration(message.get("ms"), 150)})

    elif kind in ("stop", "estop"):
        link.send({"t": "stop"})

    elif kind == "relax":
        channel = message.get("ch")
        if isinstance(channel, int) and 0 <= channel < NUM_JOINTS:
            link.send({"t": "relax", "ch": channel})
        else:
            link.send({"t": "relax", "all": True})

    elif kind == "home":
        link.send({"t": "home"})

    elif kind == "drive":
        left = _number(message.get("l"))
        right = _number(message.get("r"))
        if left is None or right is None:
            _toast("Некорректная команда привода", ws)
            return
        link.send({
            "t": "drive",
            "l": round(max(-1.0, min(1.0, left)), 2),
            "r": round(max(-1.0, min(1.0, right)), 2),
        })

    elif kind == "ping":
        link.send({"t": "ping"})

    else:
        _toast(f"Неизвестная команда: {kind}", ws)


# ---------------------------------------------------------------- приложение
@asynccontextmanager
async def lifespan(_app: FastAPI):
    global main_loop, link, last_state, last_status

    main_loop = asyncio.get_running_loop()
    link = RobotLink(port=CONFIG["port"], baud=CONFIG["baud"], simulate=CONFIG["sim"])
    link.add_listener(_on_link_event)
    link.start()
    last_state = link.last_state
    last_status = link.status

    pump = asyncio.create_task(_pump())
    mode = "СИМУЛЯЦИЯ" if CONFIG["sim"] else f"порт {CONFIG['port']}"
    print(f"[arm] запущено, режим: {mode}")
    try:
        yield
    finally:
        pump.cancel()
        link.stop()
        try:
            await pump
        except asyncio.CancelledError:
            pass


app = FastAPI(title="LoL Arm", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")
if SITE_DIR.exists():
    app.mount("/robot", StaticFiles(directory=SITE_DIR, html=True), name="robot")


class PoseIn(BaseModel):
    name: str
    angles: list[float]


@app.get("/")
async def index():
    return FileResponse(STATIC_DIR / "index.html")


@app.get("/api/config")
async def api_config():
    return {
        "joints": JOINTS,
        "home": HOME,
        "num": NUM_JOINTS,
        "speed": DEFAULT_SPEED,
        "sim": CONFIG["sim"],
    }


@app.get("/api/poses")
async def api_poses():
    return load_poses()


@app.post("/api/poses")
async def api_save_pose(pose: PoseIn):
    name = pose.name.strip()
    if not name or len(name) > 32:
        _toast("Имя позы: от 1 до 32 символов")
        return {"ok": False, "error": "bad name"}
    if len(pose.angles) != NUM_JOINTS:
        return {"ok": False, "error": "need 6 angles"}
    if any(not math.isfinite(value) for value in pose.angles):
        return {"ok": False, "error": "bad angles"}
    angles = [round(_clamp_joint(i, float(v)), 1) for i, v in enumerate(pose.angles)]
    poses = load_poses()
    poses[name] = angles
    save_poses(poses)
    _toast(f"Поза «{name}» сохранена")
    return {"ok": True, "poses": poses}


@app.delete("/api/poses/{name}")
async def api_delete_pose(name: str):
    poses = load_poses()
    if name not in poses:
        return {"ok": False, "error": "not found"}
    del poses[name]
    save_poses(poses)
    _toast(f"Поза «{name}» удалена")
    return {"ok": True, "poses": poses}


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    try:
        await ws.send_json(last_status)
        await ws.send_json(last_state)
    except Exception:
        return

    clients.add(ws)
    try:
        while True:
            message = await ws.receive_json()
            if isinstance(message, dict):
                _handle_ui_command(ws, message)
    except (WebSocketDisconnect, RuntimeError, ValueError):
        pass
    finally:
        clients.discard(ws)


# ---------------------------------------------------------------------- CLI
def main() -> None:
    parser = argparse.ArgumentParser(description="Веб-управление рукой-манипулятором")
    parser.add_argument("--port", default="auto",
                        help="/dev/serial0, /dev/ttyUSB0 или auto (искать автоматически)")
    parser.add_argument("--baud", type=int, default=115200)
    parser.add_argument("--sim", action="store_true", help="работать без ESP32 (симулятор)")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--http-port", type=int, default=8000)
    args = parser.parse_args()

    CONFIG.update(port=args.port, baud=args.baud, sim=args.sim)
    uvicorn.run(app, host=args.host, port=args.http_port, log_level="info")


if __name__ == "__main__":
    main()
