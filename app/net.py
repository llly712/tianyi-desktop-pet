"""Background WebSocket client for the AstrBot pet_bridge plugin.

Protocol (see astrbot_plugin_pet_bridge/main.py):
  out: {"type": "chat", "data": {"text": ...}}
       {"type": "agent_result", "data": {"request_id": ..., "result": ...}}
       {"type": "ready"}
  in:  {"type": "reply", "data": {"text": ..., "mood": ...}}
       {"type": "pong"}
       {"type": "ready_ack"}
"""
from __future__ import annotations

import asyncio
import json
import threading
from typing import Any, Callable

from websockets.asyncio.client import connect as ws_connect


class BridgeClient:
    def __init__(
        self,
        url: str,
        token: str = "",
        on_message: Callable[[dict], None] | None = None,
        on_status: Callable[[bool, str], None] | None = None,
    ) -> None:
        self.url = url
        self.token = token
        self.on_message = on_message or (lambda msg: None)
        self.on_status = on_status or (lambda ok, info: None)
        self._loop: asyncio.AbstractEventLoop | None = None
        self._task: asyncio.Task | None = None
        self._stopped = threading.Event()
        self._ws = None
        self._thread: threading.Thread | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, name="bridge", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        asyncio.run(self._main())

    def stop(self) -> None:
        self._stopped.set()
        loop, task = self._loop, self._task
        if loop and task:
            try:
                loop.call_soon_threadsafe(task.cancel)
            except RuntimeError:
                pass

    async def _main(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._task = asyncio.current_task()
        headers = {"Authorization": f"Bearer {self.token}"} if self.token else None
        while not self._stopped.is_set():
            try:
                async with ws_connect(
                    self.url, additional_headers=headers, ping_interval=20,
                    ping_timeout=20, max_size=2 ** 20, close_timeout=1,
                ) as ws:
                    self._ws = ws
                    await ws.send(json.dumps({"type": "ready"}))
                    self.on_status(True, "")
                    async for raw in ws:
                        if isinstance(raw, (bytes, bytearray)):
                            raw = raw.decode("utf-8", "replace")
                        try:
                            msg = json.loads(raw)
                        except json.JSONDecodeError:
                            continue
                        if isinstance(msg, dict):
                            self.on_message(msg)
                self.on_status(False, "Connection closed")
            except asyncio.CancelledError:
                return
            except Exception as exc:  # noqa: BLE001
                self.on_status(False, f"{type(exc).__name__}: {exc}")
            finally:
                self._ws = None
            try:
                await asyncio.sleep(3.0)
            except asyncio.CancelledError:
                return

    def send(self, payload: dict) -> bool:
        loop, ws = self._loop, self._ws
        if loop is None or ws is None or self._stopped.is_set():
            return False
        delivery = ws.send(json.dumps(payload, ensure_ascii=False))
        try:
            asyncio.run_coroutine_threadsafe(delivery, loop)
            return True
        except Exception:  # noqa: BLE001
            delivery.close()
            return False

    def chat(self, text: str) -> bool:
        return self.send({"type": "chat", "data": {"text": text}})

    def agent_result(self, request_id: str, result: Any) -> bool:
        return self.send(
            {"type": "agent_result", "data": {"request_id": request_id, "result": result}}
        )
