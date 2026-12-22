"""Browser-based Zoho People Check-In / Check-Out (normal login, no API tokens)."""

from __future__ import annotations

import base64
import json
import os
import shutil
import time
from pathlib import Path
from typing import Any

from playwright.sync_api import BrowserContext, Page, TimeoutError as PwTimeoutError, sync_playwright

DEFAULT_URL = "https://people.zoho.com/appstrail/zp#home/dashboard"
DEFAULT_LAT = 12.910987622129621
DEFAULT_LNG = 77.63083750465277
DATA_DIR = Path(os.environ.get("ZOHO_CHECKIN_DATA_DIR", Path.home() / ".zoho-checkin"))
PROFILE_DIR = DATA_DIR / "browser-profile"
STATE_FILE = DATA_DIR / "session_meta.json"
CONFIG_FILE = DATA_DIR / "config.json"
STORAGE_STATE_FILE = DATA_DIR / "storage_state.json"

CHECKIN_SELECTORS = [
    "button:has-text('Check-in')",
    "button:has-text('Check In')",
    "a:has-text('Check-in')",
    "a:has-text('Check In')",
    "[id*='checkin' i]:not([disabled])",
    "[class*='checkin' i]:not([disabled])",
    "[data-action*='checkin' i]",
]

CHECKOUT_SELECTORS = [
    "button:has-text('Check-out')",
    "button:has-text('Check Out')",
    "a:has-text('Check-out')",
    "a:has-text('Check Out')",
    "[id*='checkout' i]:not([disabled])",
    "[class*='checkout' i]:not([disabled])",
    "[data-action*='checkout' i]",
]


def _ensure_dirs() -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    PROFILE_DIR.mkdir(parents=True, exist_ok=True)
    b64 = os.environ.get("ZOHO_STORAGE_STATE_B64", "").strip()
    if b64 and not STORAGE_STATE_FILE.exists():
        STORAGE_STATE_FILE.write_bytes(base64.b64decode(b64))


def _save_meta(meta: dict[str, Any]) -> None:
    _ensure_dirs()
    STATE_FILE.write_text(json.dumps(meta, indent=2), encoding="utf-8")


def _load_meta() -> dict[str, Any]:
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def set_location(lat: float, lng: float, accuracy: float = 20.0) -> dict[str, Any]:
    """Save default spoofed GPS coordinates for Zoho browser sessions."""
    _ensure_dirs()
    cfg = get_location()
    cfg.update({"latitude": float(lat), "longitude": float(lng), "accuracy": float(accuracy)})
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return {"ok": True, **cfg}


def get_location() -> dict[str, Any]:
    """Read saved GPS coordinates if configured."""
    if CONFIG_FILE.exists():
        try:
            return json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def clear_location() -> dict[str, Any]:
    """Remove saved GPS coordinates."""
    if CONFIG_FILE.exists():
        CONFIG_FILE.unlink(missing_ok=True)
    return {"ok": True, "message": "Saved geolocation cleared."}


def _is_login_url(url: str) -> bool:
    u = url.lower()
    return (
        "accounts.zoho." in u
        or "www.zoho.com" in u
        or "/signin" in u
        or "servicelogin" in u
    )


def _has_session() -> bool:
    _ensure_dirs()
    return STORAGE_STATE_FILE.exists() or (PROFILE_DIR.exists() and any(PROFILE_DIR.iterdir()))


def export_storage_state() -> dict[str, Any]:
    """Export current browser cookies/storage as base64 for cloud/GitHub Actions."""
    if not _has_session():
        return {"ok": False, "error": "Not logged in yet. Run `auth login` first."}
    if STORAGE_STATE_FILE.exists():
        raw = STORAGE_STATE_FILE.read_bytes()
    else:
        with sync_playwright() as p:
            ctx = _open_context(p, headless=True)
            try:
                ctx.storage_state(path=str(STORAGE_STATE_FILE))
            finally:
                ctx.close()
        raw = STORAGE_STATE_FILE.read_bytes()
    return {
        "ok": True,
        "storage_state_file": str(STORAGE_STATE_FILE),
        "storage_state_b64": base64.b64encode(raw).decode("ascii"),
    }


def import_cookie_header(cookie_header: str, domain: str = ".zoho.com") -> dict[str, Any]:
    """Build storage_state.json from a raw Cookie header copied from an open browser."""
    _ensure_dirs()
    cookies: list[dict[str, Any]] = []
    for part in cookie_header.split(";"):
        part = part.strip()
        if "=" not in part:
            continue
        name, val = part.split("=", 1)
        cookies.append(
            {
                "name": name.strip(),
                "value": val.strip(),
                "domain": domain,
                "path": "/",
                "httpOnly": False,
                "secure": True,
                "sameSite": "Lax",
            }
        )
    if not cookies:
        return {"ok": False, "error": "No valid cookies found in header."}
    state_obj = {"cookies": cookies, "origins": []}
    raw = json.dumps(state_obj).encode("utf-8")
    STORAGE_STATE_FILE.write_bytes(raw)
    _save_meta({"base_url": DEFAULT_URL, "last_login_at": time.strftime("%Y-%m-%dT%H:%M:%S"), "source": "cookie_header"})
    return {
        "ok": True,
        "cookie_count": len(cookies),
        "storage_state_file": str(STORAGE_STATE_FILE),
        "storage_state_b64": base64.b64encode(raw).decode("ascii"),
    }


def _find_vivaldi() -> str | None:
    candidates = [
        Path(os.environ.get("LOCALAPPDATA", "")) / "Vivaldi" / "Application" / "vivaldi.exe",
        Path("C:/Program Files/Vivaldi/Application/vivaldi.exe"),
        Path("C:/Program Files (x86)/Vivaldi/Application/vivaldi.exe"),
    ]
    for c in candidates:
        if c.exists():
            return str(c)
    return shutil.which("vivaldi")


def _open_context(
    playwright: Any,
    headless: bool,
    lat: float | None = None,
    lng: float | None = None,
    accuracy: float = 20.0,
    browser_name: str | None = None,
) -> BrowserContext:
    _ensure_dirs()
    saved = get_location()
    use_lat = lat if lat is not None else saved.get("latitude") or os.environ.get("ZOHO_LAT") or DEFAULT_LAT
    use_lng = lng if lng is not None else saved.get("longitude") or os.environ.get("ZOHO_LNG") or DEFAULT_LNG
    use_acc = accuracy if (lat is not None and lng is not None) else saved.get("accuracy", 20.0)

    if STORAGE_STATE_FILE.exists() and not any(PROFILE_DIR.iterdir()):
        browser = playwright.chromium.launch(
            headless=headless,
            args=["--disable-blink-features=AutomationControlled"],
        )
        ctx_kwargs: dict[str, Any] = {
            "storage_state": str(STORAGE_STATE_FILE),
            "viewport": {"width": 1366, "height": 840},
        }
        if use_lat is not None and use_lng is not None:
            ctx_kwargs["permissions"] = ["geolocation"]
            ctx_kwargs["geolocation"] = {
                "latitude": float(use_lat),
                "longitude": float(use_lng),
                "accuracy": float(use_acc),
            }
        return browser.new_context(**ctx_kwargs)

    kwargs: dict[str, Any] = {
        "user_data_dir": str(PROFILE_DIR),
        "headless": headless,
        "viewport": {"width": 1366, "height": 840},
        "args": ["--disable-blink-features=AutomationControlled"],
    }
    if browser_name == "vivaldi":
        vivaldi_exe = _find_vivaldi()
        if vivaldi_exe:
            kwargs["executable_path"] = vivaldi_exe
    if use_lat is not None and use_lng is not None:
        kwargs["permissions"] = ["geolocation"]
        kwargs["geolocation"] = {
            "latitude": float(use_lat),
            "longitude": float(use_lng),
            "accuracy": float(use_acc),
        }

    ctx = playwright.chromium.launch_persistent_context(**kwargs)
    if use_lat is not None and use_lng is not None:
        ctx.grant_permissions(["geolocation"])
        ctx.set_geolocation(
            {"latitude": float(use_lat), "longitude": float(use_lng), "accuracy": float(use_acc)}
        )
    return ctx


def _find_visible(page: Page, selectors: list[str], timeout_ms: int = 2500) -> Any:
    """Search main page and iframes for the first visible matching locator."""
    deadline = time.monotonic() + (timeout_ms / 1000.0)
    while time.monotonic() < deadline:
        for frame in [page.main_frame, *page.frames]:
            for sel in selectors:
                try:
                    loc = frame.locator(sel).first
                    if loc.is_visible(timeout=200):
                        return loc
                except Exception:
                    continue
        time.sleep(0.25)
    return None


def _detect_attendance_state(page: Page) -> dict[str, Any]:
    """Inspect Zoho People dashboard/attendance UI for current Check-in/Check-out state."""
    if _is_login_url(page.url):
        return {
            "authenticated": False,
            "state": "logged_out",
            "url": page.url,
        }

    # Wait briefly for dashboard widgets to hydrate
    page.wait_for_timeout(2000)

    checkout_btn = _find_visible(page, CHECKOUT_SELECTORS, timeout_ms=4000)
    checkin_btn = _find_visible(page, CHECKIN_SELECTORS, timeout_ms=2500)

    if checkout_btn is not None:
        return {
            "authenticated": True,
            "state": "checked_in",
            "available_action": "checkout",
            "button_text": (checkout_btn.inner_text() or "Check-out").strip(),
            "url": page.url,
        }
    if checkin_btn is not None:
        return {
            "authenticated": True,
            "state": "checked_out",
            "available_action": "checkin",
            "button_text": (checkin_btn.inner_text() or "Check-in").strip(),
            "url": page.url,
        }

    return {
        "authenticated": True,
        "state": "unknown",
        "available_action": None,
        "url": page.url,
        "message": "Logged in, but Check-in / Check-out button was not detected on the current view.",
    }


def auth_login(
    base_url: str = DEFAULT_URL,
    timeout_seconds: int = 300,
    browser_name: str | None = None,
) -> dict[str, Any]:
    """Open a visible browser so the user can log in normally (no API token)."""
    _ensure_dirs()
    with sync_playwright() as p:
        ctx = _open_context(p, headless=False, browser_name=browser_name)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(base_url, wait_until="domcontentloaded", timeout=60000)

            deadline = time.monotonic() + timeout_seconds
            while time.monotonic() < deadline:
                cur = page.url.lower()
                if not _is_login_url(cur) and ("people.zoho." in cur):
                    page.wait_for_timeout(3000)
                    state = _detect_attendance_state(page)
                    if state.get("authenticated") and state.get("state") in ("checked_in", "checked_out"):
                        _save_meta(
                            {
                                "base_url": base_url,
                                "last_login_at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                "last_url": page.url,
                            }
                        )
                        return {
                            "ok": True,
                            "authenticated": True,
                            "base_url": base_url,
                            "profile_dir": str(PROFILE_DIR),
                            "attendance": state,
                        }
                time.sleep(1.0)

            return {
                "ok": False,
                "authenticated": False,
                "error": f"Timed out after {timeout_seconds}s waiting for Zoho login to complete.",
            }
        finally:
            ctx.close()


def auth_status() -> dict[str, Any]:
    """Report whether a saved browser profile exists and session metadata."""
    meta = _load_meta()
    has_profile = PROFILE_DIR.exists() and any(PROFILE_DIR.iterdir())
    return {
        "has_profile": has_profile,
        "profile_dir": str(PROFILE_DIR),
        "base_url": meta.get("base_url", DEFAULT_URL),
        "last_login_at": meta.get("last_login_at"),
        "last_url": meta.get("last_url"),
    }


def auth_logout() -> dict[str, Any]:
    """Remove saved browser session profile."""
    if PROFILE_DIR.exists():
        shutil.rmtree(PROFILE_DIR, ignore_errors=True)
    if STATE_FILE.exists():
        STATE_FILE.unlink(missing_ok=True)
    return {"ok": True, "message": "Saved Zoho browser session cleared."}


def get_status(
    base_url: str = DEFAULT_URL,
    headful: bool = False,
    lat: float | None = None,
    lng: float | None = None,
) -> dict[str, Any]:
    """Check live Zoho People Check-in / Check-out status using saved browser session."""
    if not _has_session():
        return {
            "ok": False,
            "authenticated": False,
            "error": "Not logged in yet. Run `zoho-checkin auth login` first.",
        }

    with sync_playwright() as p:
        ctx = _open_context(p, headless=not headful, lat=lat, lng=lng)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(base_url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)
            state = _detect_attendance_state(page)
            return {"ok": bool(state.get("authenticated")), **state}
        except PwTimeoutError as exc:
            return {"ok": False, "error": f"Page load timed out: {exc}"}
        finally:
            ctx.close()


def _perform_toggle(
    target_action: str,
    base_url: str = DEFAULT_URL,
    note: str | None = None,
    headful: bool = False,
    lat: float | None = None,
    lng: float | None = None,
) -> dict[str, Any]:
    if not _has_session():
        return {
            "ok": False,
            "authenticated": False,
            "error": "Not logged in yet. Run `zoho-checkin auth login` first.",
        }

    with sync_playwright() as p:
        ctx = _open_context(p, headless=not headful, lat=lat, lng=lng)
        try:
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.goto(base_url, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(3000)

            before = _detect_attendance_state(page)
            if not before.get("authenticated"):
                return {
                    "ok": False,
                    "authenticated": False,
                    "error": "Session expired. Run `zoho-checkin auth login` to sign in again.",
                }

            if target_action == "checkin" and before.get("state") == "checked_in":
                return {
                    "ok": True,
                    "already_done": True,
                    "action": "checkin",
                    "state": "checked_in",
                    "message": "Already checked in.",
                }

            if target_action == "checkout" and before.get("state") == "checked_out":
                return {
                    "ok": True,
                    "already_done": True,
                    "action": "checkout",
                    "state": "checked_out",
                    "message": "Already checked out.",
                }

            selectors = CHECKIN_SELECTORS if target_action == "checkin" else CHECKOUT_SELECTORS
            btn = _find_visible(page, selectors, timeout_ms=5000)
            if btn is None:
                return {
                    "ok": False,
                    "authenticated": True,
                    "action": target_action,
                    "error": f"Could not find {target_action} button on {page.url}. Try `--headful` to inspect.",
                }

            if note:
                note_box = _find_visible(
                    page,
                    ["textarea[placeholder*='note' i]", "input[placeholder*='note' i]", "textarea"],
                    timeout_ms=1000,
                )
                if note_box is not None:
                    note_box.fill(note)

            btn.click()
            page.wait_for_timeout(3000)
            after = _detect_attendance_state(page)
            return {
                "ok": True,
                "action": target_action,
                "before_state": before.get("state"),
                "after_state": after.get("state"),
                "url": page.url,
            }
        except PwTimeoutError as exc:
            return {"ok": False, "action": target_action, "error": f"Timed out: {exc}"}
        finally:
            ctx.close()


def checkin(
    base_url: str = DEFAULT_URL,
    note: str | None = None,
    headful: bool = False,
    lat: float | None = None,
    lng: float | None = None,
) -> dict[str, Any]:
    """Click Check-in on Zoho People."""
    return _perform_toggle("checkin", base_url=base_url, note=note, headful=headful, lat=lat, lng=lng)


def checkout(
    base_url: str = DEFAULT_URL,
    note: str | None = None,
    headful: bool = False,
    lat: float | None = None,
    lng: float | None = None,
) -> dict[str, Any]:
    """Click Check-out on Zoho People."""
    return _perform_toggle("checkout", base_url=base_url, note=note, headful=headful, lat=lat, lng=lng)
