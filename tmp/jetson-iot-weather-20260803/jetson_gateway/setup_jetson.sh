#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$PROJECT_DIR"

if [[ ! -f .env ]]; then
  cp .env.example .env
fi

mkdir -p data /home/iot/models/whisper /home/iot/models/piper /home/iot/models/vad

if [[ ! -f /home/iot/models/whisper/ggml-base.bin ]]; then
  echo "whisper.cpp base model을 다운로드합니다."
  curl -fL --retry 3 \
    -o /home/iot/models/whisper/ggml-base.bin \
    https://huggingface.co/ggerganov/whisper.cpp/resolve/main/ggml-base.bin
fi

if [[ ! -f /home/iot/models/vad/silero_vad.onnx ]]; then
  echo "Silero 실시간 음성 감지 모델을 다운로드합니다."
  curl -fL --retry 3 \
    -o /home/iot/models/vad/silero_vad.onnx \
    https://raw.githubusercontent.com/snakers4/silero-vad/master/src/silero_vad/data/silero_vad.onnx
fi

if [[ ! -f /home/iot/models/piper/ko_KR-kss-medium.onnx ]]; then
  echo "Piper 한국어 음성 모델을 다운로드합니다."
  curl -fL --retry 3 \
    -o /home/iot/models/piper/ko_KR-kss-medium.onnx \
    https://huggingface.co/rhasspy/piper-voices/resolve/main/ko/ko_KR/kss/medium/ko_KR-kss-medium.onnx
  curl -fL --retry 3 \
    -o /home/iot/models/piper/ko_KR-kss-medium.onnx.json \
    https://huggingface.co/rhasspy/piper-voices/resolve/main/ko/ko_KR/kss/medium/ko_KR-kss-medium.onnx.json
fi

echo
echo "감지된 ALSA 녹음 장치:"
arecord -l || true
echo
echo "현재 확인된 USB 마이크 기본값은 plughw:2,0 입니다."
echo "장치 번호가 달라졌다면 .env의 ALSA_DEVICE를 수정하세요."
echo "다음 명령으로 시작하세요:"
echo "sudo docker compose up -d --build"
