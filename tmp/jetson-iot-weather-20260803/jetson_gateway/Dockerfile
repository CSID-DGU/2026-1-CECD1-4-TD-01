FROM ghcr.io/nvidia-ai-iot/llama_cpp:latest-jetson-orin AS whisper-builder

ARG WHISPER_CPP_REF=v1.7.6
RUN git clone --depth 1 --branch "${WHISPER_CPP_REF}" \
       https://github.com/ggml-org/whisper.cpp.git /src/whisper.cpp \
    && cmake -S /src/whisper.cpp -B /src/whisper.cpp/build \
       -DCMAKE_BUILD_TYPE=Release \
       -DGGML_CUDA=ON \
       -DCMAKE_CUDA_ARCHITECTURES=87 \
       -DWHISPER_BUILD_TESTS=OFF \
    && cmake --build /src/whisper.cpp/build --config Release -j"$(nproc)"

FROM ghcr.io/nvidia-ai-iot/llama_cpp:latest-jetson-orin

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update && apt-get install -y --no-install-recommends \
    alsa-utils libgomp1 libsndfile1 python3-pip \
    && rm -rf /var/lib/apt/lists/*

COPY --from=whisper-builder /src/whisper.cpp/build/bin/whisper-cli /usr/local/bin/whisper-cli
COPY --from=whisper-builder /src/whisper.cpp/build/src/libwhisper.so* /usr/local/lib/
COPY --from=whisper-builder /src/whisper.cpp/build/ggml/src/libggml*.so* /usr/local/lib/
COPY --from=whisper-builder /src/whisper.cpp/build/ggml/src/ggml-cuda/libggml-cuda.so* /usr/local/lib/
RUN ldconfig

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url https://pypi.org/simple \
    -r requirements.txt
COPY app ./app

EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
