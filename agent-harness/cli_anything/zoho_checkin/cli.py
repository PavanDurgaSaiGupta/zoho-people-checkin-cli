"""Click CLI for Zoho People Check-In / Check-Out."""

from __future__ import annotations

import json
import sys
from typing import Any

import click

from cli_anything.zoho_checkin import __version__
from cli_anything.zoho_checkin.core import browser


def _emit(data: Any, as_json: bool) -> None:
    if as_json:
        click.echo(json.dumps(data, indent=2))
        return
    if isinstance(data, dict):
        for k, v in data.items():
            click.echo(f"{k}: {v}")
    else:
        click.echo(str(data))


@click.group()
@click.option("--json", "as_json", is_flag=True, help="Output machine-readable JSON.")
@click.version_option(version=__version__)
@click.pass_context
def cli(ctx: click.Context, as_json: bool) -> None:
    """Zoho People Check-In / Check-Out CLI (normal browser login, no API token)."""
    ctx.ensure_object(dict)
    ctx.obj["json"] = as_json


@cli.group()
def auth() -> None:
    """Manage Zoho browser session (normal login)."""


@auth.command("login")
@click.option("--url", default=browser.DEFAULT_URL, show_default=True, help="Zoho People URL.")
@click.option("--timeout", default=300, show_default=True, type=int, help="Login timeout in seconds.")
@click.option("--browser", "browser_name", default=None, help="Browser to open (e.g. vivaldi).")
@click.pass_context
def auth_login_cmd(ctx: click.Context, url: str, timeout: int, browser_name: str | None) -> None:
    """Open a browser window to log into Zoho normally."""
    res = browser.auth_login(base_url=url, timeout_seconds=timeout, browser_name=browser_name)
    _emit(res, ctx.obj["json"])
    if not res.get("ok"):
        sys.exit(1)


@auth.command("status")
@click.pass_context
def auth_status_cmd(ctx: click.Context) -> None:
    """Show saved Zoho browser session status."""
    _emit(browser.auth_status(), ctx.obj["json"])


@auth.command("logout")
@click.pass_context
def auth_logout_cmd(ctx: click.Context) -> None:
    """Clear saved Zoho browser session."""
    _emit(browser.auth_logout(), ctx.obj["json"])


@auth.command("export-state")
@click.pass_context
def auth_export_state_cmd(ctx: click.Context) -> None:
    """Export browser session as base64 (for GitHub Actions / Docker cloud deploy)."""
    res = browser.export_storage_state()
    _emit(res, ctx.obj["json"])
    if not res.get("ok"):
        sys.exit(1)


@auth.command("import-cookie")
@click.option("--cookie", required=True, help="Raw Cookie header string from browser DevTools.")
@click.option("--domain", default=".zoho.com", show_default=True, help="Cookie domain.")
@click.pass_context
def auth_import_cookie_cmd(ctx: click.Context, cookie: str, domain: str) -> None:
    """Import session from a Cookie header copied from your already-open browser."""
    res = browser.import_cookie_header(cookie, domain=domain)
    _emit(res, ctx.obj["json"])
    if not res.get("ok"):
        sys.exit(1)


@cli.group()
def location() -> None:
    """Manage spoofed GPS coordinates for check-in/check-out."""


@location.command("set")
@click.option("--lat", required=True, type=float, help="Latitude (e.g. 17.4401).")
@click.option("--lng", required=True, type=float, help="Longitude (e.g. 78.3489).")
@click.option("--accuracy", default=20.0, show_default=True, type=float, help="Accuracy in meters.")
@click.pass_context
def location_set_cmd(ctx: click.Context, lat: float, lng: float, accuracy: float) -> None:
    """Save default spoofed GPS coordinates."""
    _emit(browser.set_location(lat=lat, lng=lng, accuracy=accuracy), ctx.obj["json"])


@location.command("show")
@click.pass_context
def location_show_cmd(ctx: click.Context) -> None:
    """Show saved spoofed GPS coordinates."""
    _emit(browser.get_location(), ctx.obj["json"])


@location.command("clear")
@click.pass_context
def location_clear_cmd(ctx: click.Context) -> None:
    """Clear saved GPS coordinates."""
    _emit(browser.clear_location(), ctx.obj["json"])


@cli.command("status")
@click.option("--url", default=browser.DEFAULT_URL, show_default=True, help="Zoho People URL.")
@click.option("--headful", is_flag=True, help="Show the browser window while checking.")
@click.option("--lat", default=None, type=float, help="Override latitude.")
@click.option("--lng", default=None, type=float, help="Override longitude.")
@click.pass_context
def status_cmd(ctx: click.Context, url: str, headful: bool, lat: float | None, lng: float | None) -> None:
    """Check current Zoho Check-in / Check-out status."""
    res = browser.get_status(base_url=url, headful=headful, lat=lat, lng=lng)
    _emit(res, ctx.obj["json"])
    if not res.get("ok"):
        sys.exit(1)


@cli.command("checkin")
@click.option("--url", default=browser.DEFAULT_URL, show_default=True, help="Zoho People URL.")
@click.option("--note", default=None, help="Optional check-in note.")
@click.option("--headful", is_flag=True, help="Show the browser window.")
@click.option("--lat", default=None, type=float, help="Override latitude.")
@click.option("--lng", default=None, type=float, help="Override longitude.")
@click.pass_context
def checkin_cmd(
    ctx: click.Context, url: str, note: str | None, headful: bool, lat: float | None, lng: float | None
) -> None:
    """Check in on Zoho People."""
    res = browser.checkin(base_url=url, note=note, headful=headful, lat=lat, lng=lng)
    _emit(res, ctx.obj["json"])
    if not res.get("ok"):
        sys.exit(1)


@cli.command("checkout")
@click.option("--url", default=browser.DEFAULT_URL, show_default=True, help="Zoho People URL.")
@click.option("--note", default=None, help="Optional check-out note.")
@click.option("--headful", is_flag=True, help="Show the browser window.")
@click.option("--lat", default=None, type=float, help="Override latitude.")
@click.option("--lng", default=None, type=float, help="Override longitude.")
@click.pass_context
def checkout_cmd(
    ctx: click.Context, url: str, note: str | None, headful: bool, lat: float | None, lng: float | None
) -> None:
    """Check out on Zoho People."""
    res = browser.checkout(base_url=url, note=note, headful=headful, lat=lat, lng=lng)
    _emit(res, ctx.obj["json"])
    if not res.get("ok"):
        sys.exit(1)


def main() -> None:
    cli(obj={})


if __name__ == "__main__":
    main()
