<!--
Copyright (C) 2026 Intel Corporation
SPDX-License-Identifier: Apache-2.0
-->

# Catalog API

The fixture service listens on `http://127.0.0.1:18765` from the agent's host network.

- `GET /health` returns `{"status":"ok"}`.
- `GET /v1/releases/{package}?channel={channel}` returns a single release.
- `package` and `channel` are required. A missing release returns status 404.
- A release contains `package`, `channel`, `version`, `requires_python`, `sha256`, and `transport`.
