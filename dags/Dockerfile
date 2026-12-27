FROM python:3.12-slim AS base
WORKDIR /app
ENV DVC_NO_ANALYTICS=1
COPY --from=project requirements*.txt ./
RUN pip install --no-cache-dir torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu && \
    pip install --no-cache-dir -r requirements-train.txt
COPY --from=project .dvc/config .dvc/
COPY --from=project data/ data/
RUN dvc pull data/credit.csv.dvc

FROM base AS training
COPY --from=project scripts/*.py scripts/
CMD ["sh", "-c", "python scripts/train.py && python scripts/validate.py"]

FROM base AS airflow
RUN python -m venv /opt/venv && \
    /opt/venv/bin/pip install --no-cache-dir apache-airflow==3.1.5 apache-airflow-providers-standard==1.10.0 \
    --constraint https://raw.githubusercontent.com/apache/airflow/constraints-3.1.5/constraints-3.12.txt
ENV PATH="/opt/venv/bin:$PATH" AIRFLOW_HOME=/opt/airflow SCORING_PYTHON=/usr/local/bin/python
RUN useradd -u 10001 -m -d /opt/airflow airflow && mkdir reports candidates && chown airflow reports candidates
COPY --from=project models/A.onnx models/B.onnx models/
COPY --from=project scripts/*.py scripts/
COPY retrain.py dags/
USER airflow
CMD ["airflow", "standalone"]
