"""Live2D desktop shell.

The old renderer was tightly coupled to PMX/OpenGL.  This module keeps the
chat/bridge behaviour in Python and moves the visual layer to a small local
web page.  PixiJS and the Cubism runtime are shipped in ``assets/live2d`` so
the window does not need an internet connection to render the model.
"""
from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import TYPE_CHECKING, Any

from .config import Config, ROOT
if TYPE_CHECKING:
    from .net import BridgeClient

try:
    import webview
except ImportError:  # pragma: no cover - surfaced as a friendly startup error
    webview = None  # type: ignore[assignment]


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
        self.app = app

    def get_state(self) -> dict[str, Any]:
        return self.app.state()

    def send_message(self, text: str) -> dict[str, Any]:
        return self.app.send_message(text)

    def save_settings(self, values: dict[str, Any]) -> dict[str, Any]:
        return self.app.save_settings(values)

    def trigger_motion(self, name: str) -> bool:
        self.app.emit({"type": "motion", "name": name})
        return True

    def close(self) -> bool:
        self.app.close()
        return True

    def minimize(self) -> bool:
        if self.app.window:
            self.app.window.minimize()
        return True


class Live2DApp:
    def __init__(self, cfg: Config) -> None:
        self.cfg = cfg
        self.window = None
        self.api = PetApi(self)
        self.bridge: Any = None
        self.bridge_connected = False
        self._loaded = False
        self._closed = threading.Event()

    # ------------------------------------------------------------ lifecycle
    def run(self) -> None:
        if webview is None:
            raise RuntimeError(
                "Live2D 桌宠需要 pywebview。请运行 `python -m pip install -r requirements.txt`。"
            )

        self._start_bridge()
        page = ROOT / "index.html"
        if not page.exists():
            raise FileNotFoundError(page)

        self.window = webview.create_window(
            "洛天依 · Live2D 桌宠",
            # Pass a Windows filesystem path so pywebview's built-in local
            # HTTP server can infer the project root and serve model assets.
            url=str(page),
            js_api=self.api,
            width=int(self.cfg.window_width),
            height=int(self.cfg.window_height),
            min_size=(360, 520),
            resizable=True,
            frameless=True,
            transparent=True,
            easy_drag=True,
            on_top=bool(self.cfg.always_on_top),
            confirm_close=False,
        )
        self.window.events.closed += self._on_closed
        webview.start(http_server=True, debug=False)

    def _start_bridge(self) -> None:
        if not self.cfg.ws_url.strip():
            return
        from .net import BridgeClient

        self.bridge = BridgeClient(
            self.cfg.ws_url.strip(),
            self.cfg.ws_token,
            on_message=self._on_bridge_message,
            on_status=self._on_bridge_status,
        )
        self.bridge.start()

    def _on_closed(self) -> None:
        self._closed.set()
        self.cfg.save()

    # -------------------------------------------------------------- state/api
    def state(self) -> dict[str, Any]:
        model = self.cfg.resolve_model()
        return {
            "title": "洛天依",
            "modelUrl": "assets/live2d/LuoTianyi-B-v11/LuoTianyi-B.model3.json",
            "modelReady": model.exists(),
            "bridgeConfigured": bool(self.cfg.ws_url.strip()),
            "bridgeConnected": self.bridge_connected,
            "status": self._status_text(),
            "alwaysOnTop": bool(self.cfg.always_on_top),
            "browserTts": bool(self.cfg.browser_tts),
            "greetText": self.cfg.greet_text,
        }

    def _status_text(self) -> str:
        if self.bridge_connected:
            return "云端已连接"
        if self.cfg.ws_url.strip():
            return "正在连接云端"
        return "本地模式 · 可直接聊天"

    def save_settings(self, values: dict[str, Any]) -> dict[str, Any]:
        if "alwaysOnTop" in values:
            self.cfg.always_on_top = bool(values["alwaysOnTop"])
            if self.window:
                self.window.on_top = self.cfg.always_on_top
        if "browserTts" in values:
            self.cfg.browser_tts = bool(values["browserTts"])
        if "wsUrl" in values:
            self.cfg.ws_url = str(values["wsUrl"] or "").strip()
        if "wsToken" in values:
            self.cfg.ws_token = str(values["wsToken"] or "").strip()
        self.cfg.save()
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
            return "诶嘿，我在这里！云端还没配置好，不过本地聊天已经可以用啦。"
        if any(word in text for word in ("谢谢", "感谢")):
            return "不用客气呀，能陪着你我就很开心！"
        if "你是谁" in text:
            return "我是洛天依，你的 Live2D 桌面伙伴。"
        if any(word in text for word in ("再见", "拜拜")):
            return "下次见，记得回来找我玩哦。"
        return f"我收到啦：{text}\n连接 AstrBot 后，我就能继续和你聊天。"

    # --------------------------------------------------------------- events
    def _on_bridge_status(self, ok: bool, info: str) -> None:
        self.bridge_connected = bool(ok)
        self.emit({"type": "status", "text": self._status_text(), "detail": info})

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
        if not self.window or not self._loaded:
            return
        script = f"window.petReceive({json.dumps(payload, ensure_ascii=False)});"
        try:
            self.window.evaluate_js(script)
        except Exception:
            pass

    def close(self) -> None:
        if self.window:
            self.window.destroy()


def main() -> None:
    Live2DApp(Config.load()).run()
