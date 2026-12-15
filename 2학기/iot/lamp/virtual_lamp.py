"""저항 전등 노드(파이썬). ESP32 전등(iot/esp32/state_lamp) 대신 쓰거나, 장치 없이 확인할 때 쓴다.

- 기본: 터미널에 색 막대로 보여 준다(장치 없이 확인).
- --neopixel: 라즈베리파이 GPIO18에 붙인 WS2812 링을 켠다(카메라 노드와 같은 파이에 달 수 있다).
  필요: pip install adafruit-circuitpython-neopixel (라즈베리파이 OS, sudo로 실행)
- --demo: 서버 없이 단계 색을 차례로 보여 준다(배선 점검).

서버와는 MQTT 브로커로 이어진다(config/desk.yaml broker.host). 브로커가 없으면 같은 프로세스 안에서만 통하므로
서버와 따로 실행하는 이 노드는 아무것도 받지 못한다. 그때는 화면의 전등 표시를 쓰면 된다.

실행: python -m iot.lamp.virtual_lamp [--desk d01] [--neopixel] [--demo]
"""
from __future__ import annotations

import argparse
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import yaml  # noqa: E402

from lab.bus import LocalBus, make_bus, topic  # noqa: E402
from lab.rules import lamp  # noqa: E402

FW = "0.1.0"


class TerminalOut:
    def show(self, st: dict | None) -> None:
        if not st:
            line = "  (꺼짐)"
        else:
            r, g, b = st["rgb"]
            on = f"\x1b[38;2;{r};{g};{b}m" + "●" * st["lit"] + "\x1b[0m"
            off = "○" * (st["ring"] - st["lit"])
            line = f"  {on}{off}  {st['label']}{'  (깜빡임)' if st.get('blink') else ''}"
        print("\r" + line.ljust(60), end="", flush=True)


class NeoPixelOut:
    """라즈베리파이 GPIO18(PWM) WS2812. 밝기는 ESP32 전등과 같게 낮춘다."""

    def __init__(self, n: int = lamp.RING, brightness: float = 0.12) -> None:
        import board
        import neopixel
        self.px = neopixel.NeoPixel(board.D18, n, brightness=brightness, auto_write=False)
        self.n = n
        self.st: dict | None = None
        threading.Thread(target=self._blink_loop, daemon=True).start()

    def _paint(self, dark: bool = False) -> None:
        st = self.st
        for i in range(self.n):
            on = st is not None and not dark and i < round(st["lit"] * self.n / st["ring"])
            self.px[i] = tuple(st["rgb"]) if on else (0, 0, 0)
        self.px.show()

    def _blink_loop(self) -> None:
        while True:
            if self.st and self.st.get("blink"):
                self._paint(dark=int(time.time()) % 2 == 1)
            time.sleep(0.2)

    def show(self, st: dict | None) -> None:
        self.st = st
        self._paint()


def run(desk: str, bus, out, demo: bool = False) -> None:
    if demo:
        for g in (10, 40, 55, 75, 90, 20):
            out.show(lamp.state(g))
            time.sleep(1.2)
        out.show(lamp.state(5, "closed"))
        time.sleep(3)
        out.show(None)
        print()
        return
    state = {"session": "idle"}

    def on_session(t: str, p: dict) -> None:
        state["session"] = p.get("state", "idle")
        if state["session"] == "check":
            run(desk, bus, out, demo=True)
        elif state["session"] in ("idle", "ended"):
            out.show(None)

    def on_state(t: str, p: dict) -> None:
        if state["session"] == "running" and p.get("rgb"):
            out.show(p)

    bus.subscribe(topic(desk, "session"), on_session)    # session 먼저(회기 밖 retained 상태를 거른다)
    bus.subscribe(topic(desk, "state"), on_state)
    while True:
        time.sleep(1)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--desk")
    ap.add_argument("--neopixel", action="store_true", help="라즈베리파이 GPIO18 WS2812 링을 켠다")
    ap.add_argument("--demo", action="store_true", help="서버 없이 단계 색을 차례로 보여 준다")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    desk_cfg = yaml.safe_load(open(ROOT / "config/desk.yaml", encoding="utf-8"))
    desk = args.desk or desk_cfg["desk"]
    out = NeoPixelOut() if args.neopixel else TerminalOut()
    if args.demo:
        run(desk, None, out, demo=True)
        return
    status = topic(desk, "status/lamp")
    bus = make_bus(desk_cfg.get("broker"), client_id=f"lamp-{desk}", will=(status, {"online": False, "fw": FW}))
    if isinstance(bus, LocalBus):
        print("MQTT 브로커가 없어 서버 상태를 받을 수 없습니다. config/desk.yaml의 broker.host를 채우거나 화면의 전등 표시를 쓰세요.")
        print("배선 점검만 하려면 --demo 로 실행하세요.")
        return
    bus.publish(status, {"online": True, "fw": FW}, qos=1, retain=True)
    print(f"저항 전등 대기 중(책상 {desk}). 끝내려면 Ctrl+C")
    try:
        run(desk, bus, out)
    except KeyboardInterrupt:
        pass
    finally:
        out.show(None)
        bus.publish(status, {"online": False, "fw": FW}, qos=1, retain=True)


if __name__ == "__main__":
    main()
