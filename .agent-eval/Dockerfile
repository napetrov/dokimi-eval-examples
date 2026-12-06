# Copyright (C) 2026 Intel Corporation
# SPDX-License-Identifier: Apache-2.0
FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl git \
    && rm -rf /var/lib/apt/lists/*
COPY fixture/ /opt/catalog/
RUN pip install --no-cache-dir -r /opt/catalog/requirements.txt \
    && ln -s /opt/catalog/catalog.py /usr/local/bin/catalog
