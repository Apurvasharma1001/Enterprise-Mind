FROM ghcr.io/astral-sh/uv:0.13.13-python3.12-trixie-slim

# The models come first, so changing a package or the code does not download them again. Each
# revision names one exact version, because vectors made by different versions cannot be compared.
RUN uvx --from huggingface-hub==2.8.0 hf download BAAI/bge-base-en-v1.5 \
      --revision a5beb1e3e68b9ab74eb54cfd186867f64f240e1a \
      --exclude "*.bin" --exclude "onnx/*" --local-dir /models/bge-base-en-v1.5
RUN uvx --from huggingface-hub==2.8.0 hf download BAAI/bge-reranker-base \
      --revision 2cfc18c9415c912f9d8155881c133215df768a70 \
      --exclude "*.bin" --exclude "onnx/*" --local-dir /models/bge-reranker-base

WORKDIR /service
COPY pyproject.toml uv.lock ./
# Compiling while building saves doing it at every start, as the service cannot write to its folder.
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy
# Docker keeps this cache for two days, so building again soon does not download PyTorch's 3 GB.
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev --group models
COPY app app

# The models are in the image, so nothing is looked up on the internet.
ENV PATH="/service/.venv/bin:$PATH" HF_HUB_OFFLINE=1
# Returns the memory that loading the models needs for a moment; glibc would keep 200 MB of it.
ENV MALLOC_MMAP_THRESHOLD_=131072
# CUDA compiles some code for the GPU at the first start and keeps it in the home folder.
RUN useradd --create-home service
USER service
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
