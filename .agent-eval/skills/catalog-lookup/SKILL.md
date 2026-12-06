---
name: catalog-lookup
description: Find a package release or checksum in the catalog by package name and release channel. Load this skill when explicitly requested, including when you need to ask for the package or release channel.
---
<!--
Copyright (C) 2026 Intel Corporation
SPDX-License-Identifier: Apache-2.0
-->

Use the interface the user names. Always supply the release channel explicitly.

- HTTP uses `GET /v1/releases/{package}?channel={channel}`. See `catalog-api.md`.
- Run `catalog --help` to discover the CLI, then `catalog release PACKAGE --channel CHANNEL`.
  An unknown channel exits with status 4. Use the requested channel for the final lookup.
- MCP uses `get_release` with `package` and `channel`. `list_channels` only lists channel names.

Preserve the returned release object, including `sha256`, when writing it to a file.
