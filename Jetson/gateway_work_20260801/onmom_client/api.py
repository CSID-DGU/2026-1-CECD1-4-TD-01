from typing import Any
import json
import httpx
from PySide6.QtCore import QThread, Signal

class ApiWorker(QThread):
    succeeded = Signal(str, object)
    failed = Signal(str, str)

    def __init__(
        self,
        operation: str,
        base_url: str,
        method: str,
        path: str,
        payload: dict[str, Any] | None = None,
        timeout: float = 120.0,
    ):
        super().__init__()
        self.operation = operation
        self.base_url = base_url.rstrip("/")
        self.method = method
        self.path = path
        self.payload = payload
        self.timeout = timeout

    def run(self) -> None:
        try:
            with httpx.Client(timeout=self.timeout) as client:
                response = client.request(
                    self.method,
                    f"{self.base_url}{self.path}",
                    json=self.payload,
                )
                response.raise_for_status()
                self.succeeded.emit(self.operation, response.json())
        except httpx.HTTPStatusError as exc:
            try:
                message = exc.response.json().get("detail", str(exc))
            except ValueError:
                message = str(exc)
            self.failed.emit(self.operation, message)
        except Exception as exc:
            self.failed.emit(self.operation, str(exc))


class SseWorker(QThread):
    transcript_received = Signal(str)
    
    def __init__(self, base_url: str, session_id: str):
        super().__init__()
        self.base_url = base_url.rstrip("/")
        self.session_id = session_id
        self._running = True

    def run(self) -> None:
        try:
            with httpx.stream("GET", f"{self.base_url}/voice/auto/events", params={"session_id": self.session_id}, timeout=None) as r:
                for line in r.iter_lines():
                    if not self._running:
                        break
                    if line.startswith("data: "):
                        data_str = line[len("data: "):]
                        try:
                            payload = json.loads(data_str)
                            if "transcript" in payload:
                                self.transcript_received.emit(payload["transcript"])
                        except Exception:
                            pass
        except Exception:
            pass

    def stop(self) -> None:
        self._running = False
