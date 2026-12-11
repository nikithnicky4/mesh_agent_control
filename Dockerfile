# Reproducibility image for the seminar experiment.
#
# What it is for: a reviewer with Docker and no Python setup can clone the repository,
# build this, and reproduce the simulator, the three non-LLM controllers, the control
# runs, the statistics and every figure -- byte-identical, because every dependency is
# pinned and every run is seeded.
#
# What it deliberately does NOT contain: the language model. A 1.9 GB model inside the
# image would make it unbuildable on a slow connection and would pin a model that the
# preregistration already pins by name. The LLM arms talk to an Ollama server on the
# host instead, which is also how the real runs were produced -- see "LLM arms" below.
#
#   docker build -t mesh-agent-control .
#   docker run --rm mesh-agent-control                        # the test suite
#   docker run --rm -v "${PWD}/results:/app/results" mesh-agent-control \
#       python -m experiments.run --controllers fixed,rules,best_static --all
#
# LLM arms, with Ollama running on the host:
#
#   docker run --rm --add-host=host.docker.internal:host-gateway \
#       -e LLM_BACKEND=openai \
#       -e LLM_BASE_URL=http://host.docker.internal:11434/v1 \
#       -e LLM_API_KEY=ollama \
#       -e LLM_MODEL=mesh-qwen3b:v1 \
#       -v "${PWD}/results:/app/results" -v "${PWD}/logs:/app/logs" \
#       mesh-agent-control python -m experiments.run --all
#
# The frozen model itself is built on the host, not here, and is part of the record:
#   ollama create mesh-qwen3b:v1 -f Modelfile      (FROM qwen2.5:3b, num_ctx 8192,
#                                                   temperature 0, seed 42)

FROM python:3.14-slim

# Matplotlib needs a writable cache and no display; Python should not buffer output,
# so a long run streams its progress instead of hiding it until the end.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib \
    LLM_BACKEND=mock

WORKDIR /app

# Dependencies first, so editing source does not re-resolve them on every build.
COPY requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

COPY pyproject.toml ./
COPY src/ ./src/
COPY experiments/ ./experiments/
COPY tests/ ./tests/
COPY docs/ ./docs/
# BASE.md is deliberately untracked preparation material (see .gitignore), so it is
# not in a clone and must not be a build input -- naming it here made the image
# unbuildable for anyone but the author.
COPY README.md ./

RUN pip install --no-cache-dir -e . \
    && mkdir -p results/raw results/figures results/analysis logs/llm

# The default command proves the image works: the suite runs entirely on the mock
# backend, so it needs no model, no network and no API key.
CMD ["python", "-m", "pytest", "-q"]
