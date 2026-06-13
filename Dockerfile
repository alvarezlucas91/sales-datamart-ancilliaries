ARG ACCOUNT_ID
FROM python:3.11-slim
WORKDIR /vy-data

# Dependencies
RUN pip3 install --upgrade pip
COPY requirements.txt ./requirements.txt
RUN pip3 install -r requirements.txt --user

# Project
COPY config/ config/
COPY query/ query/
COPY python/ python/

WORKDIR /vy-data/python
ENV PYTHONPATH "${PYTHONPATH}:python"

ENTRYPOINT ["python3"]