FROM python:3.11-slim

WORKDIR /app
COPY pyproject.toml README.md ./
COPY src ./src
COPY demo ./demo
COPY evals ./evals

RUN pip install --no-cache-dir .
ENV DEMO_MOCK_MODE=true
CMD ["python", "demo/run_demo.py"]
