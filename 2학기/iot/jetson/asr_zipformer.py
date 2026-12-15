"""Decode one 16 kHz mono PCM recording using a local Korean Zipformer model."""

import array
from pathlib import Path
import sys
import wave

import sherpa_onnx


def load(model):
    files = {
        "tokens": model / "tokens.txt",
        "encoder": model / "encoder-epoch-99-avg-1.int8.onnx",
        "decoder": model / "decoder-epoch-99-avg-1.onnx",
        "joiner": model / "joiner-epoch-99-avg-1.int8.onnx",
    }
    for path in files.values():
        if not path.is_file():
            raise FileNotFoundError(path)
    return sherpa_onnx.OfflineRecognizer.from_transducer(
        **{name: str(path) for name, path in files.items()},
        provider="cpu", num_threads=4, decoding_method="greedy_search",
    )


def decode(recognizer, source):
    with wave.open(str(source), "rb") as recorded:
        if recorded.getnchannels() != 1 or recorded.getsampwidth() != 2:
            raise ValueError("16-bit mono PCM required")
        data = array.array("h", recorded.readframes(recorded.getnframes()))
        rate = recorded.getframerate()
    stream = recognizer.create_stream()
    stream.accept_waveform(rate, [sample / 32768 for sample in data])
    recognizer.decode_stream(stream)
    return stream.result.text.strip()


if __name__ == "__main__":
    model, audio = map(Path, sys.argv[1:])
    print(decode(load(model), audio))
