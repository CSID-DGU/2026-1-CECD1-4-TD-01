"""Jetson의 캐릭터 화면과 Windows 서버 찾기. Python 표준 라이브러리만 사용한다."""

from __future__ import annotations

import argparse
import ctypes
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
import shutil
import socket
import subprocess
from tempfile import TemporaryDirectory
from threading import Event, Thread
import time
from urllib.parse import urlsplit
from urllib.request import ProxyHandler, build_opener
import webbrowser


DISPLAY_PORT = 8765
DISCOVER = b"HEARSAL_DISPLAY_DISCOVER_V1"
AVAILABLE = b"HEARSAL_DISPLAY_AVAILABLE_V1"
STATE_PATH = "/state"
SEARCHING = {"status": "searching"}
ASSETS = {
    "/": ("jetson.html", "text/html"),
    "/style.css": ("style.css", "text/css"),
    "/jetson.css": ("jetson.css", "text/css"),
    "/js/face.js": ("js/face.js", "text/javascript"),
    "/js/jetson.js": ("js/jetson.js", "text/javascript"),
}


def send(handler, body: bytes, content_type: str, *, headers=None) -> None:
    handler.send_response(200)
    handler.send_header("Content-Type", f"{content_type}; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("Content-Length", str(len(body)))
    for key, value in (headers or {}).items():
        handler.send_header(key, value)
    handler.end_headers()
    handler.wfile.write(body)


def broadcast_addresses() -> set[str]:
    addresses = {"255.255.255.255"}
    try:
        interfaces = json.loads(subprocess.check_output(["ip", "-j", "-4", "addr", "show", "up"], timeout=1))
        addresses.update(a["broadcast"] for i in interfaces for a in i["addr_info"] if "broadcast" in a)
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return addresses


def discover(port: int, timeout: float = 0.65) -> list[str]:
    found = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        for address in broadcast_addresses():
            try:
                sock.sendto(DISCOVER, (address, port))
            except OSError:
                continue
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            sock.settimeout(max(0.001, deadline - time.monotonic()))
            try:
                message, sender = sock.recvfrom(128)
            except TimeoutError:
                break
            if sender[1] == port and message == AVAILABLE:
                found.add(sender[0])
    return sorted(found)


class Connection:
    def __init__(self, port: int, server: str | None):
        self.port = port
        self.server = server
        self.frame = SEARCHING
        self.stop = Event()
        self.voice = None

    def run(self) -> None:
        host = self.server
        http = build_opener(ProxyHandler({}))
        while not self.stop.is_set():
            try:
                if host is None:
                    candidates = discover(self.port)
                    if len(candidates) != 1:
                        self.frame = {"status": "multiple"} if candidates else SEARCHING
                        if self.voice:
                            self.voice.disconnect()
                        self.stop.wait(1)
                        continue
                    host = candidates[0]
                root = f"http://{host}:{self.port}"
                with http.open(root + STATE_PATH, timeout=0.8) as response:
                    frame = json.loads(response.read(8192))
                if frame.get("status") not in ("idle", "active"):
                    raise ValueError("unknown display state")
                self.frame = frame
                if self.voice:
                    self.voice.sync(root, frame)
            except (OSError, ValueError, AttributeError):
                self.frame = SEARCHING
                if self.voice:
                    self.voice.disconnect()
                host = self.server
                self.stop.wait(0.8)
            self.stop.wait(0.2)


def listen_for_side_buttons(browser: subprocess.Popen, toggle_face_mode) -> bool:
    # Firefox can handle Back and Forward before the page sees them.
    # Grab the two side buttons on our kiosk window only.
    xprop = shutil.which("xprop")
    if not xprop or not os.environ.get("DISPLAY"):
        return False
    try:
        x11 = ctypes.CDLL("libX11.so.6")
    except OSError:
        return False

    pointer, integer, uint, window_id = ctypes.c_void_p, ctypes.c_int, ctypes.c_uint, ctypes.c_ulong
    x11.XOpenDisplay.argtypes = [ctypes.c_char_p]
    x11.XOpenDisplay.restype = pointer
    x11.XCloseDisplay.argtypes = [pointer]
    x11.XGrabButton.argtypes = [pointer, uint, uint, window_id, integer, uint, integer, integer, window_id, window_id]
    x11.XSetErrorHandler.argtypes = [pointer]
    x11.XSetErrorHandler.restype = pointer
    x11.XSync.argtypes = [pointer, integer]
    x11.XPending.argtypes = [pointer]
    x11.XNextEvent.argtypes = [pointer, pointer]

    class XButtonEvent(ctypes.Structure):
        _fields_ = [
            ("type", integer), ("serial", window_id), ("send_event", integer), ("display", pointer),
            ("window", window_id), ("root", window_id), ("subwindow", window_id), ("time", window_id),
            ("x", integer), ("y", integer), ("x_root", integer), ("y_root", integer),
            ("state", uint), ("button", uint), ("same_screen", integer),
        ]

    class XEvent(ctypes.Union):
        _fields_ = [("button", XButtonEvent), ("pad", ctypes.c_long * 24)]

    display = x11.XOpenDisplay(None)
    if not display:
        return False
    try:
        kiosk_window = None
        while browser.poll() is None and kiosk_window is None:
            clients = subprocess.run([xprop, "-root", "_NET_CLIENT_LIST"], capture_output=True, check=False).stdout
            if not clients:
                return False
            for address in re.findall(rb"0x[0-9a-f]+", clients):
                props = subprocess.run([xprop, "-id", address.decode(), "_NET_WM_PID", "_NET_WM_STATE"],
                                       capture_output=True, check=False).stdout
                if f"_NET_WM_PID(CARDINAL) = {browser.pid}\n".encode() in props and b"_NET_WM_STATE_FULLSCREEN" in props:
                    kiosk_window = int(address, 16)
                    break
            if kiosk_window is None:
                time.sleep(0.15)
        if kiosk_window is None:
            return False

        failed_grabs = 0

        @ctypes.CFUNCTYPE(integer, pointer, pointer)
        def on_grab_error(_display, _event):
            nonlocal failed_grabs
            failed_grabs += 1
            return 0

        back, forward, button_release = 8, 9, 5
        previous_handler = x11.XSetErrorHandler(ctypes.cast(on_grab_error, pointer))
        try:
            any_modifier, button_release_mask, grab_mode_async = 1 << 15, 1 << 3, 1
            for button in (back, forward):
                x11.XGrabButton(display, button, any_modifier, kiosk_window, 0, button_release_mask,
                                grab_mode_async, grab_mode_async, 0, 0)
            x11.XSync(display, 0)
        finally:
            x11.XSetErrorHandler(previous_handler)
        if failed_grabs >= 2:
            return False

        event = XEvent()
        while browser.poll() is None:
            if x11.XPending(display):
                x11.XNextEvent(display, ctypes.byref(event))
                if event.button.type != button_release:
                    continue
                if event.button.button == back:
                    return True
                if event.button.button == forward:
                    toggle_face_mode()
            else:
                time.sleep(0.08)
        return False
    finally:
        x11.XCloseDisplay(display)


def run_browser(command: list[str], toggle_face_mode) -> None:
    with subprocess.Popen(command) as browser:
        try:
            if not listen_for_side_buttons(browser, toggle_face_mode):
                returncode = browser.wait()
                if returncode:
                    raise subprocess.CalledProcessError(returncode, command)
        finally:
            if browser.poll() is None:
                browser.terminate()
                try:
                    browser.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    browser.kill()
                    browser.wait()


def run(args) -> None:
    assets = Path(__file__).resolve().parent / "web"
    if not assets.is_dir():
        assets = Path(__file__).resolve().parents[2] / "web"
    connection = Connection(args.server_port, args.server)
    white_face = False

    def toggle_face_mode():
        nonlocal white_face
        white_face = not white_face

    if args.voice_config and not args.demo:
        if __package__:
            from .voice import Voice
        else:
            from voice import Voice
        connection.voice = Voice(args.voice_config, build_opener(ProxyHandler({})))
    voice = connection.voice
    firefox = None if args.no_browser else shutil.which("firefox")
    chromium = None if args.no_browser or firefox else next(
        (path for binary in ("chromium", "chromium-browser", "google-chrome") if (path := shutil.which(binary))),
        None,
    )
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_args):
            pass

        def json(self, data):
            send(self, json.dumps(data).encode(), "application/json")

        def voice_origin(self):
            host = f"127.0.0.1:{self.server.server_port}"
            return self.headers.get("Host") == host and self.headers.get("Origin", f"http://{host}") == f"http://{host}"

        def do_GET(self):
            path = urlsplit(self.path).path
            if path == STATE_PATH:
                self.json(dict(connection.frame, face_mode="white" if white_face else "fill"))
            elif path == "/voice" and voice and self.voice_origin():
                self.json(voice.snapshot())
            elif path in ASSETS:
                name, content_type = ASSETS[path]
                send(self, (assets / name).read_bytes(), content_type)
            else:
                self.send_error(404)

        def do_POST(self):
            if self.path != "/voice" or not voice or not self.voice_origin():
                self.send_error(404)
                return
            self.connection.settimeout(2)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= 8192 or self.headers.get_content_type() != "application/json":
                    raise ValueError
                action = json.loads(self.rfile.read(size))
                operation, draft = action["action"], action.get("text", "")
                if not isinstance(draft, str):
                    raise ValueError
            except (ValueError, OSError, KeyError, TypeError, AttributeError):
                self.send_error(400)
                return
            if not voice.command(operation, draft):
                self.send_error(409)
                return
            self.json(voice.snapshot())

    with ThreadingHTTPServer(("127.0.0.1", args.port), Handler) as local:
        thread = Thread(target=local.serve_forever, daemon=True)
        thread.start()
        if not args.demo:
            Thread(target=connection.run, daemon=True).start()
        query = "demo&" if args.demo else ""
        url = f"http://127.0.0.1:{local.server_port}/?{query}"
        print(url, flush=True)
        try:
            if args.no_browser:
                thread.join()
                return
            # Firefox Snap의 /tmp는 격리되어 있으므로 홈 아래에 임시 프로필을 만든다.
            with TemporaryDirectory(prefix="hearsal-jetson-", dir=Path.home()) as profile:
                if firefox:
                    run_browser([firefox, "--no-remote", "--profile", profile, "--kiosk", url + "kiosk"], toggle_face_mode)
                elif chromium:
                    run_browser([chromium, f"--user-data-dir={profile}", "--no-first-run", "--kiosk", url + "kiosk"], toggle_face_mode)
                else:
                    webbrowser.open(url)
                    thread.join()
        finally:
            connection.stop.set()
            if voice:
                voice.disconnect()
            local.shutdown()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--demo", action="store_true", help="상담 서버 없이 샘플 표정 재생")
    parser.add_argument("--server", help="윈도우 서버 주소 직접 입력")
    parser.add_argument("--server-port", type=int, default=DISPLAY_PORT)
    parser.add_argument("--port", type=int, default=8766, help="젯슨 내부 브라우저 접속 포트")
    parser.add_argument("--no-browser", action="store_true", help="터미널에 주소만 표시")
    parser.add_argument("--voice-config", help="젯슨 마이크 및 음성 엔진 설정 JSON")
    try:
        run(parser.parse_args())
    except KeyboardInterrupt:
        pass
