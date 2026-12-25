"""Lightweight Vercel Serverless MCP Server for Zoho People Check-In / Check-Out.

Uses pure Python stdlib (no Chromium/Playwright) so it fits well within Vercel's
Free Plan serverless limits, runs in Mumbai (bom1), and responds in < 1 second.
"""

from __future__ import annotations

import base64
import http.cookiejar
import json
import os
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler
from typing import Any

IST = timezone(timedelta(hours=5, minutes=30))

DEFAULT_ZOHO_URL = os.environ.get("ZOHO_URL", "https://people.zoho.com/appstrail").rstrip("/")
if DEFAULT_ZOHO_URL.endswith("/zp"):
    DEFAULT_ZOHO_URL = DEFAULT_ZOHO_URL[:-3]
DEFAULT_LAT = os.environ.get("ZOHO_LAT", "12.910987622129621")
DEFAULT_LNG = os.environ.get("ZOHO_LNG", "77.63083750465277")
PROTOCOL_VERSION = "2025-03-26"

TOOLS = [
    {
        "name": "zoho_auth_status",
        "description": "Check whether Zoho browser cookies (ZOHO_STORAGE_STATE_B64) and GPS coordinates are configured.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "zoho_status",
        "description": "Check live Zoho People session and attendance status using saved browser cookies.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "zoho_holidays",
        "description": "Fetch official Zoho People holidays for the current year and check if today (IST) is a holiday.",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "zoho_checkin",
        "description": "Perform Zoho People Check-In using saved browser cookies and spoofed GPS coordinates (skips automatically on official Zoho holidays unless force=true).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "latitude": {"type": "number", "description": "Optional latitude override"},
                "longitude": {"type": "number", "description": "Optional longitude override"},
                "note": {"type": "string", "description": "Optional check-in note"},
                "force": {"type": "boolean", "description": "Bypass holiday check"},
            },
        },
    },
    {
        "name": "zoho_checkout",
        "description": "Perform Zoho People Check-Out using saved browser cookies and spoofed GPS coordinates (skips automatically on official Zoho holidays unless force=true).",
        "inputSchema": {
            "type": "object",
            "properties": {
                "latitude": {"type": "number", "description": "Optional latitude override"},
                "longitude": {"type": "number", "description": "Optional longitude override"},
                "note": {"type": "string", "description": "Optional check-out note"},
                "force": {"type": "boolean", "description": "Bypass holiday check"},
            },
        },
    },
]


def _load_cookies() -> tuple[list[dict[str, Any]], str | None]:
    b64 = os.environ.get("ZOHO_STORAGE_STATE_B64", "").strip()
    if not b64:
        return [], "ZOHO_STORAGE_STATE_B64 environment variable is not set."
    try:
        raw = base64.b64decode(b64).decode("utf-8")
        data = json.loads(raw)
        return data.get("cookies", []), None
    except Exception as exc:
        return [], f"Invalid ZOHO_STORAGE_STATE_B64: {exc}"


def _build_opener(cookies: list[dict[str, Any]]) -> tuple[urllib.request.OpenerDirector, http.cookiejar.CookieJar]:
    cj = http.cookiejar.CookieJar()
    for c in cookies:
        domain = str(c.get("domain", ""))
        if "zoho" not in domain:
            continue
        cj.set_cookie(
            http.cookiejar.Cookie(
                version=0,
                name=str(c.get("name", "")),
                value=str(c.get("value", "")),
                port=None,
                port_specified=False,
                domain=domain,
                domain_specified=True,
                domain_initial_dot=domain.startswith("."),
                path=str(c.get("path", "/")),
                path_specified=True,
                secure=bool(c.get("secure", True)),
                expires=None,
                discard=True,
                comment=None,
                comment_url=None,
                rest={},
            )
        )
    opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(cj))
    opener.addheaders = [
        (
            "User-Agent",
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
        )
    ]
    return opener, cj


def _bootstrap_csrf(opener: urllib.request.OpenerDirector, cj: http.cookiejar.CookieJar) -> tuple[bool, str, str]:
    """Visit /zp to obtain fresh CSRF_TOKEN / CT_CSRF_TOKEN and confirm session."""
    resp = opener.open(f"{DEFAULT_ZOHO_URL}/zp", timeout=20)
    final_url = resp.geturl()
    if "accounts.zoho." in final_url.lower():
        return False, "", final_url
    csrf = ""
    for c in cj:
        if c.name in ("CT_CSRF_TOKEN", "CSRF_TOKEN", "zccpn"):
            csrf = c.value
            break
    return True, csrf, final_url


def _post_attendance(
    opener: urllib.request.OpenerDirector,
    form_data: dict[str, Any],
    query_mode: str | None = None,
) -> tuple[int, str, str]:
    encoded = urllib.parse.urlencode(form_data).encode("utf-8")
    url = f"{DEFAULT_ZOHO_URL}/AttendanceAction.zp"
    if query_mode:
        url = f"{url}?mode={urllib.parse.quote(query_mode)}"
    req = urllib.request.Request(
        url,
        data=encoded,
        headers={
            "Referer": f"{DEFAULT_ZOHO_URL}/zp",
            "Origin": "https://people.zoho.com",
            "X-Requested-With": "XMLHttpRequest",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        },
        method="POST",
    )
    try:
        resp = opener.open(req, timeout=20)
        return resp.status, resp.geturl(), resp.read().decode("utf-8", errors="ignore")
    except urllib.error.HTTPError as err:
        return err.code, str(err.geturl()), err.read().decode("utf-8", errors="ignore")


def _fetch_holidays(opener: urllib.request.OpenerDirector, csrf: str, year: int) -> list[dict[str, Any]]:
    """Fetch official Zoho People holidays for the given year via listHolidays.zp."""
    params: dict[str, Any] = {
        "from": f"01-Jan-{year}",
        "to": f"31-Dec-{year}",
        "method": "view",
        "reqFor": "list_view",
    }
    if csrf:
        params["conreqcsr"] = csrf
        params["zccpn"] = csrf
    req = urllib.request.Request(
        f"{DEFAULT_ZOHO_URL}/listHolidays.zp",
        data=urllib.parse.urlencode(params).encode("utf-8"),
        headers={
            "Referer": f"{DEFAULT_ZOHO_URL}/zp",
            "Origin": "https://people.zoho.com",
            "X-Requested-With": "XMLHttpRequest",
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
        },
        method="POST",
    )
    resp = opener.open(req, timeout=20)
    raw = resp.read().decode("utf-8", errors="ignore").strip()
    if not raw:
        return []
    data = json.loads(raw)
    return data if isinstance(data, list) else []


def _check_today_holiday(opener: urllib.request.OpenerDirector, csrf: str) -> dict[str, Any]:
    """Check whether today (IST) is an official Zoho People holiday."""
    now_ist = datetime.now(IST)
    today_str = now_ist.strftime("%Y-%m-%d")
    holidays = _fetch_holidays(opener, csrf, now_ist.year)
    for h in holidays:
        if h.get("isoptional", 0) == 1:
            continue
        for day in h.get("daydetails", []):
            if day.get("date") == today_str and not day.get("ishalfday", False):
                return {
                    "is_holiday": True,
                    "date": today_str,
                    "holiday_name": h.get("name"),
                    "holiday": h,
                    "total_holidays": len(holidays),
                }
    return {"is_holiday": False, "date": today_str, "total_holidays": len(holidays), "holidays": holidays}


def _tool_holidays() -> dict[str, Any]:
    cookies, err = _load_cookies()
    if err:
        return {"ok": False, "authenticated": False, "error": err}
    opener, cj = _build_opener(cookies)
    authed, csrf, url = _bootstrap_csrf(opener, cj)
    if not authed:
        return {"ok": False, "authenticated": False, "state": "logged_out", "url": url}
    try:
        info = _check_today_holiday(opener, csrf)
        simplified = [
            {
                "name": h.get("name"),
                "from_date": h.get("from_date"),
                "to_date": h.get("to_date"),
                "optional": bool(h.get("isoptional", 0)),
            }
            for h in (info.get("holidays") or [_ for _ in []])
        ]
        if info["is_holiday"]:
            now_ist = datetime.now(IST)
            simplified = [
                {
                    "name": h.get("name"),
                    "from_date": h.get("from_date"),
                    "to_date": h.get("to_date"),
                    "optional": bool(h.get("isoptional", 0)),
                }
                for h in _fetch_holidays(opener, csrf, now_ist.year)
            ]
        return {
            "ok": True,
            "authenticated": True,
            "today_ist": info["date"],
            "is_holiday": info["is_holiday"],
            "holiday_name": info.get("holiday_name"),
            "holidays": simplified,
        }
    except Exception as exc:
        return {"ok": False, "authenticated": True, "error": f"Failed to fetch holidays: {exc}"}


def _tool_auth_status() -> dict[str, Any]:
    cookies, err = _load_cookies()
    return {
        "ok": err is None and len(cookies) > 0,
        "zoho_url": DEFAULT_ZOHO_URL,
        "cookie_count": len(cookies),
        "latitude": DEFAULT_LAT,
        "longitude": DEFAULT_LNG,
        "error": err,
    }


def _tool_status() -> dict[str, Any]:
    cookies, err = _load_cookies()
    if err:
        return {"ok": False, "authenticated": False, "error": err}
    opener, cj = _build_opener(cookies)
    authed, csrf, url = _bootstrap_csrf(opener, cj)
    if not authed:
        return {"ok": False, "authenticated": False, "state": "logged_out", "url": url}

    if not args.get("force"):
        try:
            hol = _check_today_holiday(opener, csrf)
            if hol.get("is_holiday"):
                return {
                    "ok": True,
                    "skipped": True,
                    "reason": "official_zoho_holiday",
                    "action": action,
                    "date": hol.get("date"),
                    "holiday_name": hol.get("holiday_name"),
                    "message": f"Skipped {action}: today ({hol.get('date')}) is an official Zoho People holiday ({hol.get('holiday_name')}).",
                }
        except Exception:
            pass

    # Guard against double-punching if already in target state
    status_payload: dict[str, Any] = {"mode": "getStatus"}
    if csrf:
        status_payload["conreqcsr"] = csrf
        status_payload["zccpn"] = csrf
    s_code, _, s_body = _post_attendance(opener, status_payload)
    if s_code < 400:
        try:
            s_json = json.loads(s_body)
            allowed_in = s_json.get("allowedToCheckIn")
            if action == "checkin" and allowed_in is False:
                return {"ok": True, "already_done": True, "action": "checkin", "state": s_json.get("leaveAttStatUnEncoded")}
            if action == "checkout" and allowed_in is True:
                return {"ok": True, "already_done": True, "action": "checkout", "state": s_json.get("leaveAttStatUnEncoded")}
        except Exception:
            pass

    payload: dict[str, Any] = {"mode": "getStatus"}
    if csrf:
        payload["conreqcsr"] = csrf
        payload["zccpn"] = csrf

    code, final_url, body = _post_attendance(opener, payload)
    try:
        parsed = json.loads(body)
        return {
            "ok": code < 400,
            "authenticated": True,
            "state": parsed.get("leaveAttStatUnEncoded") or parsed.get("leaveAttStat"),
            "allowed_to_checkin": parsed.get("allowedToCheckIn"),
            "shift": parsed.get("shiftName"),
            "gps_required": parsed.get("isWebCoOrdMandatory"),
            "raw": parsed,
        }
    except Exception:
        return {"ok": code < 400, "authenticated": True, "http_status": code, "url": final_url, "preview": body[:400]}


def _tool_attendance(action: str, args: dict[str, Any]) -> dict[str, Any]:
    cookies, err = _load_cookies()
    if err:
        return {"ok": False, "authenticated": False, "error": err}
    opener, cj = _build_opener(cookies)
    authed, csrf, url = _bootstrap_csrf(opener, cj)
    if not authed:
        return {"ok": False, "authenticated": False, "state": "logged_out", "url": url}

    if not args.get("force"):
        try:
            hol = _check_today_holiday(opener, csrf)
            if hol.get("is_holiday"):
                return {
                    "ok": True,
                    "skipped": True,
                    "reason": "official_zoho_holiday",
                    "action": action,
                    "date": hol.get("date"),
                    "holiday_name": hol.get("holiday_name"),
                    "message": f"Skipped {action}: today ({hol.get('date')}) is an official Zoho People holiday ({hol.get('holiday_name')}).",
                }
        except Exception:
            pass

    # Guard against double-punching if already in target state
    status_payload: dict[str, Any] = {"mode": "getStatus"}
    if csrf:
        status_payload["conreqcsr"] = csrf
        status_payload["zccpn"] = csrf
    s_code, _, s_body = _post_attendance(opener, status_payload)
    if s_code < 400:
        try:
            s_json = json.loads(s_body)
            allowed_in = s_json.get("allowedToCheckIn")
            if action == "checkin" and allowed_in is False:
                return {"ok": True, "already_done": True, "action": "checkin", "state": s_json.get("leaveAttStatUnEncoded")}
            if action == "checkout" and allowed_in is True:
                return {"ok": True, "already_done": True, "action": "checkout", "state": s_json.get("leaveAttStatUnEncoded")}
        except Exception:
            pass

    lat = args.get("latitude") or DEFAULT_LAT
    lng = args.get("longitude") or DEFAULT_LNG
    mode = "punchIn" if action == "checkin" else "punchOut"
    payload: dict[str, Any] = {
        "latitude": str(lat),
        "longitude": str(lng),
        "accuracy": "20",
    }
    if csrf:
        payload["conreqcsr"] = csrf
        payload["zccpn"] = csrf
    if args.get("note"):
        note_key = "desc_in" if action == "checkin" else "desc_out"
        payload[note_key] = str(args["note"])

    code, final_url, body = _post_attendance(opener, payload, query_mode=mode)
    logged_out = "accounts.zoho." in final_url.lower() or code in (401, 403)
    return {
        "ok": not logged_out and code < 400,
        "action": action,
        "authenticated": not logged_out,
        "http_status": code,
        "latitude": lat,
        "longitude": lng,
        "response_preview": body[:500],
    }


def _dispatch_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "zoho_auth_status":
        return _tool_auth_status()
    if name == "zoho_status":
        return _tool_status()
    if name == "zoho_holidays":
        return _tool_holidays()
    if name == "zoho_checkin":
        return _tool_attendance("checkin", args)
    if name == "zoho_checkout":
        return _tool_attendance("checkout", args)
    return {"ok": False, "error": f"Unknown tool: {name}"}


class handler(BaseHTTPRequestHandler):
    def _send_json(self, code: int, payload: Any) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Authorization, Mcp-Session-Id")
        self.end_headers()
        self.wfile.write(body)

    def do_OPTIONS(self) -> None:
        self._send_json(204, {})

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        qs = urllib.parse.parse_qs(parsed.query)
        cron_action = (qs.get("cron") or [""])[0]
        if cron_action in ("checkin", "checkout"):
            res = _tool_attendance(cron_action, {})
            self._send_json(200 if res.get("ok") else 500, res)
            return

        self._send_json(
            200,
            {
                "name": "zoho-checkin-mcp",
                "status": "ok",
                "region": os.environ.get("VERCEL_REGION", "local"),
                "protocolVersion": PROTOCOL_VERSION,
                "auth": _tool_auth_status(),
            },
        )

    def do_POST(self) -> None:
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length).decode("utf-8") if length > 0 else "{}"
        try:
            req = json.loads(raw)
        except Exception:
            self._send_json(400, {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}})
            return

        req_id = req.get("id")
        method = req.get("method", "")
        params = req.get("params") or {}

        if method == "initialize":
            self._send_json(
                200,
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "protocolVersion": PROTOCOL_VERSION,
                        "capabilities": {"tools": {}},
                        "serverInfo": {"name": "zoho-checkin", "version": "0.1.0"},
                    },
                },
            )
            return

        if method == "notifications/initialized":
            self.send_response(202)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            return

        if method == "tools/list":
            self._send_json(200, {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS}})
            return

        if method == "tools/call":
            tool_name = params.get("name", "")
            tool_args = params.get("arguments") or {}
            res = _dispatch_tool(tool_name, tool_args)
            self._send_json(
                200,
                {
                    "jsonrpc": "2.0",
                    "id": req_id,
                    "result": {
                        "content": [{"type": "text", "text": json.dumps(res, indent=2)}],
                        "isError": not bool(res.get("ok", False)),
                    },
                },
            )
            return

        self._send_json(
            200,
            {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Method not found: {method}"}},
        )
