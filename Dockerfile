FROM python:3.12-slim AS packages
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

FROM python:3.12-slim
WORKDIR /app
COPY --from=packages /install /usr/local
COPY models/A.onnx models/B.onnx models/quality.csv models/
COPY scripts/smoke.py scripts/quality.py scripts/
COPY app.py .
USER 10001
EXPOSE 8000
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000"]
