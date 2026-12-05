"""Live2D desktop shell.

The old renderer was tightly coupled to PMX/OpenGL.  This module keeps the
chat/bridge behaviour in Python and moves the visual layer to a small local
web page.  PixiJS and the Cubism runtime are shipped in ``assets/live2d`` so
the window does not need an internet connection to render the model.
"""
from __future__ import annotations

import ctypes
import json
from ctypes import wintypes
from typing import Any
from urllib.parse import quote, urlsplit

import webview
from bottle import Bottle, HTTPError, static_file

from .config import Config, RES_ROOT
from .net import BridgeClient


MOOD_TO_STATE = {
    "happy": "happy",
    "smile": "happy",
    "sad": "sad",
    "angry": "angry",
    "surprised": "surprised",
    "shy": "shy",
    "thinking": "thinking",
    "sleepy": "sleepy",
    "cute": "cute",
}


class PetApi:
    """Methods exposed to the local page through pywebview's JS bridge."""

    def __init__(self, app: "Live2DApp") -> None:
        self._app = app

    def get_state(self) -> dict[str, Any]:
        self._app.page_ready = True
        return self._app.state()

    def send_message(self, text: str) -> dict[str, Any]:
        return self._app.send_message(text)

    def save_settings(self, values: dict[str, Any]) -> dict[str, Any]:
        return self._app.save_settings(values)

    def get_pointer(self) -> list[float] | None:
        window = self._app.window
        if not window or not window.native:
            return None
        hwnd = wintypes.HWND(window.native.Handle.ToInt64())
        point, client = wintypes.POINT(), wintypes.RECT()
        user32 = ctypes.windll.user32
        if not (user32.GetCursorPos(ctypes.byref(point))
                and user32.ScreenToClient(hwnd, ctypes.byref(point))
                and user32.GetClientRect(hwnd, ctypes.byref(client))):
            return None
        if client.right > 0 and client.bottom > 0:
            return [point.x / client.right, point.y / client.bottom]
        return None

    def close(self) -> bool:
        self._app.close()
        return True

    def minimize(self) -> bool:
        if self._app.window:
            self._app.window.minimize()
        return True


class Live2DApp:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.window = None
        self.api = PetApi(self)
        self.bridge: BridgeClient | None = None
        self.bridge_connected = False
        self.page_ready = False
        self.bridge_status = ""
        self.model = cfg.resolve_model().resolve()

    def assets(self) -> Bottle:
        server = Bottle()

        @server.get("/")
        def index():
            return static_file("index.html", root=str(RES_ROOT))

        @server.get("/<name:re:ui\\.(css|js)>")
        def ui(name):
            return static_file(name, root=str(RES_ROOT))

        @server.get("/runtime/<name:re:(pixi|live2dcubismcore|pixi-live2d-display-cubism4)\\.min\\.js>")
        def runtime(name):
            return static_file(name, root=str(RES_ROOT / "assets" / "live2d"))

        @server.get("/model/<name:path>")
        def model(name):
            allowed = (".moc3", ".model3.json", ".motion3.json", ".exp3.json",
                       ".physics3.json", ".pose3.json", ".cdi3.json", ".png", ".webp", ".jpg")
            if not name.lower().endswith(allowed):
                return HTTPError(404)
            return static_file(name, root=str(self.model.parent))

        return server

    def run(self) -> None:
        self.window = webview.create_window(
            "洛天依 · Live2D 桌宠",
            url=self.assets(),
            js_api=self.api,
            width=int(self.cfg.window_width),
            height=int(self.cfg.window_height),
            x=self.cfg.window_x if self.cfg.window_x != -1 else None,
            y=self.cfg.window_y if self.cfg.window_y != -1 else None,
            min_size=(360, 520),
            resizable=True,
            frameless=True,
            transparent=True,
            easy_drag=False,
            on_top=bool(self.cfg.always_on_top),
            confirm_close=False,
        )
        self.window.events.moved += self._on_moved
        self.window.events.resized += self._on_resized
        self._start_bridge()
        try:
            webview.start(gui="edgechromium")
        finally:
            if self.bridge:
                self.bridge.stop()
            self.cfg.save()

    def _start_bridge(self) -> None:
        if self.bridge:
            previous, self.bridge = self.bridge, None
            previous.stop()
        self.bridge_connected = False
        self.bridge_status = ""
        if not self.cfg.ws_url.strip():
            return

        bridge = BridgeClient(
            self.cfg.ws_url.strip(),
            self.cfg.ws_token,
            on_message=lambda msg: self._on_bridge_message(msg) if self.bridge is bridge else None,
            on_status=lambda ok, info: self._on_bridge_status(ok, info) if self.bridge is bridge else None,
        )
        self.bridge = bridge
        bridge.start()

    def _on_moved(self, x: int, y: int) -> None:
        self.cfg.window_x, self.cfg.window_y = x, y

    def _on_resized(self, width: int, height: int) -> None:
        self.cfg.window_width, self.cfg.window_height = width, height

    def _set_always_on_top(self, enabled: bool) -> None:
        if self.window and enabled != self.cfg.always_on_top:
            # Schedule the change on the window's thread from a JS API callback.
            hwnd = wintypes.HWND(self.window.native.Handle.ToInt64())
            order = wintypes.HWND(-1 if enabled else -2)
            keep_geometry = 0x0001 | 0x0002
            no_activate = 0x0010
            async_position = 0x4000
            if not ctypes.windll.user32.SetWindowPos(
                hwnd, order, 0, 0, 0, 0, keep_geometry | no_activate | async_position
            ):
                raise ctypes.WinError()
        self.cfg.always_on_top = enabled

    # -------------------------------------------------------------- state/api
    def state(self) -> dict[str, Any]:
        return {
            "modelUrl": f"/model/{quote(self.model.name)}",
            "wsUrl": self.cfg.ws_url,
            "hasToken": bool(self.cfg.ws_token),
            "status": self._status_text(),
            "alwaysOnTop": bool(self.cfg.always_on_top),
            "browserTts": bool(self.cfg.browser_tts and self.cfg.tts_enabled),
            "greetText": self.cfg.greet_text if self.cfg.greet_on_start else "",
        }

    def _status_text(self) -> str:
        if self.bridge_connected:
            return "云端已连接"
        if self.cfg.ws_url.strip():
            return self.bridge_status or "正在连接 AstrBot…"
        return "本地陪伴"

    def save_settings(self, values: dict[str, Any]) -> dict[str, Any]:
        url = str(values.get("wsUrl", self.cfg.ws_url)).strip()
        try:
            parsed = urlsplit(url)
            if url and (parsed.scheme not in ("ws", "wss") or not parsed.hostname):
                raise ValueError()
        except ValueError:
            return {"error": "请输入有效的 ws:// 或 wss:// 地址"}
        if "alwaysOnTop" in values:
            self._set_always_on_top(bool(values["alwaysOnTop"]))
        previous = (self.cfg.ws_url, self.cfg.ws_token)
        self.cfg.ws_url = url
        if "wsToken" in values:
            self.cfg.ws_token = str(values["wsToken"]).strip()
        if "browserTts" in values:
            self.cfg.browser_tts = bool(values["browserTts"])
            self.cfg.tts_enabled = self.cfg.browser_tts
        self.cfg.save()
        if previous != (self.cfg.ws_url, self.cfg.ws_token):
            self._start_bridge()
        return self.state()

    def send_message(self, text: str) -> dict[str, Any]:
        text = str(text or "").strip()
        if not text:
            return {"ok": False, "reason": "empty"}
        if self.bridge and self.bridge_connected and self.bridge.chat(text):
            self.emit({"type": "user", "text": text})
            self.emit({"type": "state", "state": "thinking"})
            return {"ok": True, "via": "cloud"}

        self.emit({"type": "user", "text": text})
        self.emit({"type": "reply", "text": self._local_reply(text), "state": self._local_mood(text)})
        return {"ok": True, "via": "local"}

    @staticmethod
    def _local_mood(text: str) -> str:
        if any(word in text for word in ("谢谢", "喜欢", "开心", "好耶")):
            return "happy"
        if any(word in text for word in ("难过", "伤心", "哭")):
            return "sad"
        if any(word in text for word in ("你好", "嗨", "在吗")):
            return "cute"
        if "？" in text or "?" in text:
            return "thinking"
        return "idle"

    @staticmethod
    def _local_reply(text: str) -> str:
        if any(word in text for word in ("你好", "嗨", "在吗")):
            return "诶嘿，我在这里！今天过得怎么样？"
        if any(word in text for word in ("谢谢", "感谢")):
            return "不用客气呀，能陪着你我就很开心！"
        if "你是谁" in text:
            return "我是洛天依，你的 Live2D 桌面伙伴。"
        if any(word in text for word in ("再见", "拜拜")):
            return "下次见，记得回来找我玩哦。"
        return "我在这儿陪你。想聊更多的话，可以在设置里连接 AstrBot。"

    # --------------------------------------------------------------- events
    def _on_bridge_status(self, ok: bool, info: str) -> None:
        self.bridge_connected = bool(ok)
        self.bridge_status = "" if ok else "AstrBot 已断开 · 正在重连"
        self.emit({"type": "status", "text": self._status_text()})

    def _on_bridge_message(self, msg: dict[str, Any]) -> None:
        if msg.get("type") != "reply":
            return
        data = msg.get("data") or {}
        text = str(data.get("text") or "").strip()
        if not text:
            return
        mood = str(data.get("mood") or "").lower()
        self.emit({"type": "reply", "text": text, "state": MOOD_TO_STATE.get(mood, "idle")})

    def emit(self, payload: dict[str, Any]) -> None:
        if not self.window or not self.page_ready:
            return
        script = f"window.petReceive({json.dumps(payload, ensure_ascii=False)});"
        try:
            self.window.run_js(script)
        except webview.errors.WebViewException:
            self.page_ready = False

    def close(self) -> None:
        if self.window:
            self.window.destroy()


def main() -> None:
    Live2DApp(Config.load()).run()
