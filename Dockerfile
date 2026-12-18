# Generate the build inputs before building:
#   uv export --no-dev --no-hashes --extra cpu -o requirements.txt          (targets runtime and test)
#   uv export --no-dev --no-hashes --extra gpu -o requirements-gpu.txt      (target gpu)
# The OCR programs (Tesseract with Spanish data, Ghostscript for rasterizing pages, veraPDF) live in the image, so the
# service never calls anything over the network to recognize or validate a document (security.md, Personal data 3).
ARG BASE_IMAGE=python:3.13-slim-bookworm
# veraPDF, the reference PDF/A validator (decision 13), from its official image. Only its Java application is copied:
# the image is Alpine, so it runs on the Debian Java runtime installed below.
FROM verapdf/cli:v1.30.3 AS verapdf

FROM ${BASE_IMAGE} AS runtime

ENV TZ=UTC \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    YOLO_OFFLINE=1 \
    CUBLAS_WORKSPACE_CONFIG=:4096:8

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr tesseract-ocr-spa ghostscript openjdk-17-jre-headless \
    && rm -rf /var/lib/apt/lists/*

COPY --from=verapdf /opt/verapdf /opt/verapdf
RUN ln -s /opt/verapdf/verapdf /usr/local/bin/verapdf && verapdf --version

WORKDIR /app
COPY requirements.txt .
# --no-deps: the export is fully pinned; without it pip would add the GUI opencv-python that ultralytics asks for
RUN pip install --no-cache-dir --no-deps --extra-index-url https://download.pytorch.org/whl/cpu -r requirements.txt
COPY ./src ./src
COPY ./migrations ./migrations

# The service runs without privileges. It only writes under APP_OCR_WORK_DIR, a volume mounted at run time
# (an emptyDir with a size limit in the cluster, a tmpfs locally).
USER 10001

EXPOSE 80
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "80", "--no-server-header"]

# Test image: the runtime plus the test tools, to run the `ocr_tools` tests against the real programs.
FROM runtime AS test
USER root
RUN pip install --no-cache-dir "pytest>=8.3" "pytest-asyncio>=0.24" "pytest-mock>=3.14" "pyyaml>=6.0" "jsonref>=1.1" "testcontainers>=4.8"
COPY ./pyproject.toml ./pyproject.toml
COPY ./tests ./tests
COPY ./specs ./specs
COPY ./scripts ./scripts
# training/ holds only a placeholder until vision task 10 adds the tools.
COPY ./training ./training
USER 10001
CMD ["pytest", "-p", "no:cacheprovider", "-m", "ocr_tools", "-q", "tests/integration/repositories/ocr/test_pdf_tools.py"]

# GPU image: the runtime with the CUDA 12.6 build of PyTorch. The nvidia-*-cu12 libraries (libcudart.so.12 among them)
# arrive as dependencies of the CUDA wheels, so this install must not use --no-deps.
FROM runtime AS gpu
USER root
COPY requirements-gpu.txt .
RUN pip install --no-cache-dir --force-reinstall --no-deps --extra-index-url https://download.pytorch.org/whl/cu126 -r requirements-gpu.txt
USER 10001
