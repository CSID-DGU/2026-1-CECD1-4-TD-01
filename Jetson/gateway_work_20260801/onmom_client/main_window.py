import re
from PySide6.QtCore import Qt
from PySide6.QtGui import QCloseEvent
from PySide6.QtTextToSpeech import QTextToSpeech
from PySide6.QtWidgets import (
    QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow,
    QMessageBox, QPushButton, QScrollArea, QSizePolicy, QSpacerItem, QVBoxLayout, QWidget
)

from .api import ApiWorker, SseWorker

WAKE_WORD = re.compile(r'마\s*음\s*아|마\s*으\s*마|맘\s*아|마\s*마|바\s*다')

class MessageBubble(QFrame):
    def __init__(self, role: str, text: str):
        super().__init__()
        self.setObjectName("userBubble" if role == "user" else "assistantBubble")
        layout = QVBoxLayout(self)
        name = QLabel("나" if role == "user" else "온마음")
        name.setObjectName("bubbleName")
        body = QLabel(text)
        body.setWordWrap(True)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse)
        layout.addWidget(name)
        layout.addWidget(body)
        self.setMaximumWidth(680)

class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("온마음 홈")
        self.resize(1100, 760)
        self.session_id: str | None = None
        self.recording = False
        self.workers: set[ApiWorker] = set()
        self.sse_worker: SseWorker | None = None
        self.tts = QTextToSpeech(self)
        self._build_ui()
        self._apply_style()
        self.check_connection()

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        outer = QVBoxLayout(central)
        outer.setContentsMargins(40, 40, 40, 40)
        outer.setSpacing(24)

        header = QHBoxLayout()
        title_box = QVBoxLayout()
        title = QLabel("온마음 홈")
        title.setObjectName("title")
        subtitle = QLabel("언제든 말씀하시면 대화가 시작됩니다.")
        subtitle.setObjectName("subtitle")
        title_box.addWidget(title)
        title_box.addWidget(subtitle)
        header.addLayout(title_box)
        header.addStretch(1)

        conn_panel = QFrame()
        conn_panel.setObjectName("connectionPanel")
        conn_layout = QHBoxLayout(conn_panel)
        conn_layout.setContentsMargins(20, 16, 20, 16)
        conn_layout.addWidget(QLabel("서버:"))
        self.url = QLineEdit("http://192.168.137.70:8000")
        self.url.setMaximumWidth(220)
        conn_layout.addWidget(self.url)
        self.status = QLabel("연결 확인 중...")
        self.status.setObjectName("statusPending")
        conn_layout.addWidget(self.status)
        self.auto_tts = QCheckBox("음성 답변")
        self.auto_tts.setChecked(True)
        conn_layout.addWidget(self.auto_tts)
        header.addWidget(conn_panel)
        outer.addLayout(header)

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setFrameShape(QFrame.NoFrame)
        self.message_host = QWidget()
        self.messages = QVBoxLayout(self.message_host)
        self.messages.addStretch(1)
        self.messages.addWidget(
            MessageBubble("assistant", "안녕하세요. 말씀하시면 바로 대화가 시작됩니다."),
            alignment=Qt.AlignLeft,
        )
        self.scroll.setWidget(self.message_host)
        outer.addWidget(self.scroll, 1)

        controls = QFrame()
        controls.setObjectName("controls")
        control_layout = QVBoxLayout(controls)
        voice_row = QHBoxLayout()
        self.voice_button = QPushButton("음성 인식 중...")
        self.voice_button.setObjectName("voiceButton")
        self.voice_button.setMinimumHeight(58)
        self.voice_button.setEnabled(False)
        voice_row.addWidget(self.voice_button, 2)
        self.stop_tts_button = QPushButton("음성 멈춤")
        self.stop_tts_button.clicked.connect(self.tts.stop)
        self.stop_tts_button.setMinimumHeight(58)
        voice_row.addWidget(self.stop_tts_button, 1)
        control_layout.addLayout(voice_row)

        text_row = QHBoxLayout()
        self.input = QLineEdit()
        self.input.setPlaceholderText("직접 입력할 수도 있습니다.")
        self.input.returnPressed.connect(self.send_text)
        self.input.setMinimumHeight(48)
        text_row.addWidget(self.input, 1)
        self.send_button = QPushButton("보내기")
        self.send_button.clicked.connect(self.send_text)
        self.send_button.setMinimumHeight(48)
        self.send_button.setEnabled(False)
        text_row.addWidget(self.send_button)
        control_layout.addLayout(text_row)
        outer.addWidget(controls)

    def _apply_style(self) -> None:
        self.setStyleSheet(
            '''
            QMainWindow, QWidget { background: #F5F3EE; color: #26312D;
                font-family: "Malgun Gothic"; font-size: 17px; }
            QLabel#title { font-size: 30px; font-weight: 700; color: #183C34; }
            QLabel#subtitle { color: #66736E; font-size: 15px; }
            QLabel#statusPending { color: #A66A00; font-weight: 700; }
            QLabel#statusOnline { color: #177245; font-weight: 700; }
            QLabel#statusOffline { color: #B13A32; font-weight: 700; }
            QFrame#connectionPanel, QFrame#controls { background: white;
                border: 1px solid #DDD9D0; border-radius: 14px; }
            QFrame#userBubble { background: #D9EEE6; border-radius: 15px; }
            QFrame#assistantBubble { background: white; border: 1px solid #E2DED5;
                border-radius: 15px; }
            QLabel#bubbleName { color: #27735E; font-size: 14px; font-weight: 700; }
            QLineEdit { background: white; border: 1px solid #CBC7BE;
                border-radius: 10px; padding: 9px 12px; }
            QPushButton { background: #E9E6DF; border: none; border-radius: 10px;
                padding: 10px 18px; font-weight: 700; }
            QPushButton:hover { background: #DEDAD1; }
            QPushButton:disabled { color: #9B9B9B; background: #ECEAE6; }
            QPushButton#voiceButton { background: #1F6B57; color: white;
                font-size: 20px; }
            QPushButton#voiceButton:hover { background: #195947; }
            '''
        )

    def check_connection(self) -> None:
        self._request("health", "GET", "/health", timeout=8)

    def create_session(self) -> None:
        self._request("session", "POST", "/sessions", {})

    def send_text(self) -> None:
        text = self.input.text().strip()
        if not text or not self.session_id:
            return
        self.tts.stop()
        self.input.clear()
        self._add_message("user", text)
        self._set_busy(True)
        self._request("chat", "POST", "/chat", {"session_id": self.session_id, "text": text}, timeout=120)

    def _request(self, operation: str, method: str, path: str, payload: dict | None = None, timeout: float = 120) -> None:
        worker = ApiWorker(operation, self.url.text(), method, path, payload, timeout)
        self.workers.add(worker)
        worker.succeeded.connect(self._on_success)
        worker.failed.connect(self._on_failure)
        worker.finished.connect(lambda: self._release_worker(worker))
        worker.start()

    def _release_worker(self, worker: ApiWorker) -> None:
        self.workers.discard(worker)
        worker.deleteLater()

    def _on_success(self, operation: str, data: object) -> None:
        payload = dict(data)
        if operation == "health":
            healthy = payload.get("llm") and payload.get("whisper_model")
            self.status.setText("🟢 Jetson 연결됨" if healthy else "🔴 일부 기능 점검 필요")
            self.status.setObjectName("statusOnline" if healthy else "statusPending")
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
            if not self.session_id:
                self.create_session()
        elif operation == "session":
            self.session_id = payload["session_id"]
            self.send_button.setEnabled(True)
            self.sse_worker = SseWorker(self.url.text(), self.session_id)
            self.sse_worker.transcript_received.connect(self._on_transcript)
            self.sse_worker.start()
        elif operation == "wake":
            pass
        elif operation == "chat":
            self._set_busy(False)
            self._show_answer(payload.get("assistant", ""))

    def _on_transcript(self, transcript: str) -> None:
        transcript = transcript.strip()
        if not transcript:
            return
        if WAKE_WORD.search(transcript):
            self._request("wake", "POST", "/llm/wake", {})

    def _on_failure(self, operation: str, message: str) -> None:
        self._set_busy(False)
        self.send_button.setEnabled(self.session_id is not None)
        if operation == "health":
            self.status.setText("🔴 Jetson 연결 실패")
            self.status.setObjectName("statusOffline")
            self.status.style().unpolish(self.status)
            self.status.style().polish(self.status)
        QMessageBox.warning(self, "오류", message)

    def _show_answer(self, answer: str) -> None:
        self._add_message("assistant", answer)
        if self.auto_tts.isChecked():
            self.tts.say(answer)

    def _add_message(self, role: str, text: str) -> None:
        bubble = MessageBubble(role, text)
        self.messages.addWidget(bubble, alignment=Qt.AlignRight if role == "user" else Qt.AlignLeft)
        self.scroll.verticalScrollBar().setValue(self.scroll.verticalScrollBar().maximum())

    def _set_busy(self, busy: bool) -> None:
        self.input.setEnabled(not busy)
        self.send_button.setEnabled(not busy and self.session_id is not None)

    def closeEvent(self, event: QCloseEvent) -> None:
        self.tts.stop()
        if self.sse_worker:
            self.sse_worker.stop()
            self.sse_worker.wait()
        event.accept()
