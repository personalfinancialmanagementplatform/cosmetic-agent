# syntax=docker/dockerfile:1.7

# Official AMD ROCm 6.4 / Ubuntu 22.04 / Python 3.10 / PyTorch 2.6 image.
# The digest is pinned so a future tag update cannot silently change the runtime.
ARG ROCM_BASE=rocm/pytorch@sha256:5184389f1b4c97baee9c72890590a50ad3737e5ef556b84d01bc50690aab7aa1
ARG ROCM_PLATFORM=linux/amd64
FROM --platform=${ROCM_PLATFORM} ${ROCM_BASE} AS blink-runtime

LABEL org.opencontainers.image.title="BLINK AI MI300X runtime"
LABEL org.opencontainers.image.description="Clean rebuild; application only, no models, user data, or secrets"
LABEL org.opencontainers.image.source="https://github.com/personalfinancialmanagementplatform/cosmetic-agent/tree/1115"
LABEL tw.blinkai.rocm="6.4"
LABEL tw.blinkai.gpu-arch="gfx942"

ARG DEBIAN_FRONTEND=noninteractive
ARG VLLM_REF=v0.8.5
ARG VLLM_BUILD_JOBS=4
ENV ROOT=/var/lib/jenkins/tomod \
    PERSIST_ROOT=/data/blink \
    BACKEND_ENV=/opt/venv-backend \
    EMBED_ENV=/opt/venv-embedding \
    VLLM_ENV=/opt/venv-llm \
    VLLM_TARGET_DEVICE=rocm \
    PYTORCH_ROCM_ARCH=gfx942 \
    GPU_ARCHS=gfx942 \
    AMDGPU_TARGET=gfx942 \
    ROCM_PATH=/opt/rocm \
    PIP_NO_CACHE_DIR=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

RUN apt-get update \
 && apt-get install -y --no-install-recommends \
      build-essential ca-certificates curl git iproute2 jq libpq-dev \
      postgresql postgresql-contrib redis-server supervisor tmux \
 && rm -rf /var/lib/apt/lists/*

WORKDIR ${ROOT}

# Install the non-GPU backend into an isolated environment.
COPY cosmetic-agent/requirements-full.txt /tmp/blink-requirements-full.txt
RUN python3 -m venv /opt/venv-backend \
 && /opt/venv-backend/bin/pip install --upgrade pip wheel \
 && /opt/venv-backend/bin/pip install -r /tmp/blink-requirements-full.txt \
 && /opt/venv-backend/bin/pip check

# Reuse the ROCm PyTorch already supplied by the clean AMD base image.
RUN python3 -m venv --system-site-packages /opt/venv-embedding \
 && python3 -m pip list --format=freeze | grep -iE '^(torch|torchvision|pytorch-triton-rocm|triton)==' > /tmp/torch-constraints.txt \
 && /opt/venv-embedding/bin/pip install --upgrade pip wheel \
 && /opt/venv-embedding/bin/pip install -c /tmp/torch-constraints.txt \
      'sentence-transformers>=3.0,<5' 'fastapi>=0.115,<0.116' 'uvicorn>=0.30,<0.36' requests

# Build the exact ROCm vLLM release used by the existing production scripts.
# No model weights are downloaded into the image.
RUN python3 -m venv --system-site-packages /opt/venv-llm \
 && /opt/venv-llm/bin/pip install --upgrade \
      pip wheel setuptools 'setuptools-scm>=8' ninja 'cmake>=3.26' packaging 'jinja2>=3.1.6' \
 && git clone --depth 1 --branch "${VLLM_REF}" https://github.com/vllm-project/vllm.git /opt/src/vllm \
 && /opt/venv-llm/bin/pip install 'transformers>=4.51.1,<5' 'huggingface_hub>=0.30,<1'

# Keep compilation concurrency bounded. ROCm extension builds are memory-heavy,
# and high parallelism can terminate an otherwise healthy image build.
RUN cd /opt/src/vllm \
 && MAX_JOBS="${VLLM_BUILD_JOBS}" /opt/venv-llm/bin/pip install --no-build-isolation -e . \
 && /opt/venv-llm/bin/pip install 'httpx>=0.27' 'huggingface_hub>=0.24'

COPY . ${ROOT}
RUN chmod +x \
      ${ROOT}/ops/runtime/*.sh \
      ${ROOT}/ops/runtime/install/*.sh \
      ${ROOT}/ops/container-rebuild/*.sh \
 && mkdir -p ${ROOT}/ops/runtime/logs ${ROOT}/ops/runtime/pids /run/blink \
 && rm -rf ${ROOT}/.git ${ROOT}/frontend/node_modules ${ROOT}/frontend/.next*

# This image deliberately contains no VOLUME instruction: the platform must mount
# the existing PVC/NFS explicitly at /data/blink. The entrypoint refuses autostart
# when that path still belongs to the container root filesystem.
ENTRYPOINT ["/var/lib/jenkins/tomod/ops/container-rebuild/entrypoint.sh"]
CMD ["bash"]
