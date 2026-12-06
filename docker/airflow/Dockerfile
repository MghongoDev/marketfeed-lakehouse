FROM apache/airflow:3.3.1

USER airflow

COPY docker/airflow/requirements.txt /tmp/marketfeed-requirements.txt
RUN pip install --no-cache-dir -r /tmp/marketfeed-requirements.txt
