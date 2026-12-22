"""MCP server for Zoho People Check-In / Check-Out (Gemini, Antigravity, ChatGPT)."""

from __future__ import annotations

import argparse
from typing import Any

from mcp.server.mcpserver import MCPServer

from cli_anything.zoho_checkin.core import browser

mcp = MCPServer("zoho-checkin")


@mcp.tool()
def zoho_auth_status() -> dict[str, Any]:
    """Check whether a saved Zoho browser login session exists."""
    return browser.auth_status()


@mcp.tool()
def zoho_auth_login(url: str = browser.DEFAULT_URL, timeout_seconds: int = 300) -> dict[str, Any]:
    """Open a visible browser window so the user can log into Zoho normally (no API token)."""
    return browser.auth_login(base_url=url, timeout_seconds=timeout_seconds)


@mcp.tool()
def zoho_set_location(latitude: float, longitude: float, accuracy: float = 20.0) -> dict[str, Any]:
    """Save default spoofed GPS coordinates for Zoho People check-in/check-out."""
    return browser.set_location(lat=latitude, lng=longitude, accuracy=accuracy)


@mcp.tool()
def zoho_get_location() -> dict[str, Any]:
    """Get currently saved spoofed GPS coordinates."""
    return browser.get_location()


@mcp.tool()
def zoho_status(
    url: str = browser.DEFAULT_URL,
    headful: bool = False,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict[str, Any]:
    """Check live Zoho People Check-in / Check-out status."""
    return browser.get_status(base_url=url, headful=headful, lat=latitude, lng=longitude)


@mcp.tool()
def zoho_checkin(
    url: str = browser.DEFAULT_URL,
    note: str | None = None,
    headful: bool = False,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict[str, Any]:
    """Click Check-in on Zoho People using the saved browser session."""
    return browser.checkin(base_url=url, note=note, headful=headful, lat=latitude, lng=longitude)


@mcp.tool()
def zoho_checkout(
    url: str = browser.DEFAULT_URL,
    note: str | None = None,
    headful: bool = False,
    latitude: float | None = None,
    longitude: float | None = None,
) -> dict[str, Any]:
    """Click Check-out on Zoho People using the saved browser session."""
    return browser.checkout(base_url=url, note=note, headful=headful, lat=latitude, lng=longitude)


def main() -> None:
    parser = argparse.ArgumentParser(description="Zoho Check-In MCP Server")
    parser.add_argument(
        "--transport",
        choices=["stdio", "streamable-http", "sse"],
        default="stdio",
        help="MCP transport (stdio for Gemini/Antigravity/Claude; streamable-http for ChatGPT)",
    )
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()

    if args.transport == "stdio":
        mcp.run(transport="stdio")
    else:
        mcp.run(transport=args.transport)


if __name__ == "__main__":
    main()
