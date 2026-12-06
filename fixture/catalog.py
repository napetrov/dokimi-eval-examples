#!/usr/bin/env python3
# Copyright (C) 2026 Intel Corporation
# SPDX-License-Identifier: Apache-2.0

"""One deterministic catalog exposed through HTTP, a CLI and a stdio MCP server."""

import argparse
import json
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Thread
from urllib.parse import parse_qs, unquote, urlsplit


PACKAGE = "vector-tools"
CHANNEL = "stable"
HTTP_PORT = 18765
DATA = Path(__file__).resolve().with_name("releases.json")


def releases():
    return json.loads(DATA.read_text(encoding="utf-8"))


def lookup(package, channel, transport):
    return {"package": package, "channel": channel, **releases()[package][channel], "transport": transport}


class CatalogHTTP(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/health":
            self.send_json(200, {"status": "ok"})
            return
        prefix = "/v1/releases/"
        if not url.path.startswith(prefix):
            self.send_json(404, {"error": "unknown endpoint"})
            return
        package = unquote(url.path.removeprefix(prefix))
        channels = parse_qs(url.query).get("channel", [])
        if len(channels) != 1:
            self.send_json(400, {"error": "exactly one channel is required"})
            return
        try:
            release = lookup(package, channels[0], "http")
        except KeyError:
            self.send_json(404, {"error": "release not found"})
        else:
            self.send_json(200, release)

    def send_json(self, code, record):
        payload = json.dumps(record).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *_):
        pass


class CatalogServer(ThreadingHTTPServer):
    allow_reuse_address = True


@contextmanager
def running_http(port):
    with CatalogServer(("127.0.0.1", port), CatalogHTTP) as server:
        thread = Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            yield f"http://127.0.0.1:{server.server_port}"
        finally:
            server.shutdown()
            thread.join()


def serve_mcp():
    from mcp.server.fastmcp import FastMCP

    server = FastMCP("catalog")

    @server.tool()
    def get_release(package: str, channel: str) -> dict[str, str]:
        """Look up the version, Python requirement and checksum for one package and channel."""
        try:
            return lookup(package, channel, "mcp")
        except KeyError:
            raise ValueError("release not found") from None

    @server.tool()
    def list_channels() -> list[str]:
        """List the supported release channels."""
        return sorted({channel for channels in releases().values() for channel in channels})

    server.run(transport="stdio")


def main():
    parser = argparse.ArgumentParser(description="Look up package releases")
    commands = parser.add_subparsers(dest="command", required=True)
    release = commands.add_parser("release", help="get one release as JSON")
    release.add_argument("package")
    release.add_argument("--channel", required=True)
    http = commands.add_parser("serve", help="start the HTTP fixture on loopback")
    http.add_argument("--port", type=int, default=HTTP_PORT)
    commands.add_parser("mcp", help="start the stdio MCP fixture")
    args = parser.parse_args()
    if args.command == "serve":
        with CatalogServer(("127.0.0.1", args.port), CatalogHTTP) as server:
            server.serve_forever()
    elif args.command == "mcp":
        serve_mcp()
    else:
        try:
            print(json.dumps(lookup(args.package, args.channel, "cli")))
        except KeyError:
            parser.exit(4, "release not found\n")


if __name__ == "__main__":
    main()
