---
name: catalog-lookup
description: Find a package release or checksum in the catalog by name, release channel, or Python runtime compatibility. Load this skill when explicitly requested, including when you need to ask for the package or release channel.
---
<!--
Copyright (C) 2026 Intel Corporation
SPDX-License-Identifier: Apache-2.0
-->

Use the interface the user names. Always supply the release channel explicitly.

- HTTP uses `GET /v1/releases/{package}?channel={channel}`. See `catalog-api.md`.
- Run `catalog --help` to discover the CLI, then `catalog release PACKAGE --channel CHANNEL`.
  An unknown channel exits with status 4. Use the requested channel for the final lookup.
- Invoke Claude Code's native MCP tool `mcp__catalog__get_release` with
  `package` and `channel`. If the tool is deferred, use `ToolSearch` with
  `select:mcp__catalog__get_release`, then call the returned tool. The
  `list_channels` MCP tool lists channel names.

For the newest generally available `vector-tools` release, use `lts` on
Python 3.9 or 3.10 and `stable` on Python 3.11 or later. Check the returned
`requires_python` for compatibility. The `beta` channel contains prereleases.

Preserve the returned release object, including `sha256`, when writing it to a file.
