"""장치 연결 버스. MQTT 브로커(Mosquitto)가 있으면 paho-mqtt를 쓰고, 없으면 같은 프로세스 안 버스를 쓴다.

토픽(설계서 5장): lab/{desk}/hr, lux, mark, ref, nudge, session(retained), status/{device}(retained, LWT)
"""
from __future__ import annotations

import fnmatch
import json
import os
import threading
import time
from collections import defaultdict
from typing import Callable

Handler = Callable[[str, dict], None]


def now_ms() -> int:
    return int(time.time() * 1000)


def topic(desk: str, name: str) -> str:
    return f"lab/{desk}/{name}"


def _match(pattern: str, t: str) -> bool:
    # MQTT 와일드카드(+, #)를 fnmatch로 바꾼다
    pat = pattern.replace("+", "[!/]*").replace("#", "*")
    return fnmatch.fnmatchcase(t, pat)


class LocalBus:
    """브로커 없이 개발·시연할 때. retained 메시지를 흉내 낸다."""

    def __init__(self) -> None:
        self._subs: dict[str, list[Handler]] = defaultdict(list)
        self._retained: dict[str, dict] = {}
        self._lock = threading.Lock()
        self.connected = True

    def publish(self, t: str, payload: dict, qos: int = 0, retain: bool = False) -> None:
        with self._lock:
            if retain:
                self._retained[t] = payload
            handlers = [h for p, hs in self._subs.items() if _match(p, t) for h in hs]
        for h in handlers:
            h(t, payload)

    def subscribe(self, pattern: str, handler: Handler) -> None:
        with self._lock:
            self._subs[pattern].append(handler)
            retained = [(t, p) for t, p in self._retained.items() if _match(pattern, t)]
        for t, p in retained:
            handler(t, p)

    def close(self) -> None:
        pass


class MqttBus:
    def __init__(self, host: str, port: int = 1883, username: str | None = None,
                 password: str | None = None, client_id: str = "lab-server",
                 will: tuple[str, dict] | None = None) -> None:
        import paho.mqtt.client as mqtt

        self._subs: dict[str, list[Handler]] = defaultdict(list)
        self._c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=client_id)
        if username:
            self._c.username_pw_set(username, password)
        if will:
            self._c.will_set(will[0], json.dumps(will[1]), qos=1, retain=True)
        self._c.on_message = self._on_message
        self._c.on_connect = self._on_connect
        self.connected = False
        self._c.connect(host, port, keepalive=15)
        self._c.loop_start()

    def _on_connect(self, client, userdata, flags, rc, props=None):
        self.connected = True
        for p in self._subs:
            client.subscribe(p, qos=1)

    def _on_message(self, client, userdata, msg):
        try:
            payload = json.loads(msg.payload.decode("utf-8")) if msg.payload else {}
        except (UnicodeDecodeError, json.JSONDecodeError):
            return
        for p, hs in list(self._subs.items()):
            if _match(p, msg.topic):
                for h in hs:
                    h(msg.topic, payload)

    def publish(self, t: str, payload: dict, qos: int = 0, retain: bool = False) -> None:
        self._c.publish(t, json.dumps(payload, ensure_ascii=False), qos=qos, retain=retain)

    def subscribe(self, pattern: str, handler: Handler) -> None:
        self._subs[pattern].append(handler)
        if self.connected:
            self._c.subscribe(pattern, qos=1)

    def close(self) -> None:
        self._c.loop_stop()
        self._c.disconnect()


def make_bus(cfg: dict | None, client_id: str = "lab-server", will: tuple[str, dict] | None = None):
    """cfg: config/desk.yaml의 broker 절. 연결 실패하면 LocalBus.

    will: 장치가 끊기면 브로커가 대신 발행할 (토픽, 페이로드). status/{device}에 {"online": false}를 쓴다.
    """
    if not cfg or not cfg.get("host"):
        return LocalBus()
    password = os.environ.get("LAB_MQTT_PASSWORD") or cfg.get("password")
    try:
        return MqttBus(cfg["host"], int(cfg.get("port", 1883)), cfg.get("username"), password,
                       client_id=client_id, will=will)
    except Exception:  # 브로커가 없으면 로컬 버스로 진행
        return LocalBus()
