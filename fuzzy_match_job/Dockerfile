FROM python:3.10.16-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Wheel is built fresh by the CI workflow and copied here before docker build
COPY costco_lead_managment-*.whl .
RUN pip install costco_lead_managment-*.whl --force-reinstall

RUN apt-get clean && rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*
