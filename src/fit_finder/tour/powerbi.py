"""Power BI REST client.

A free license cannot publish the report. When the service principal secrets
are set, this module calls the real token and report endpoints. Otherwise it
returns the public extracts page and the refresh guide. It never invents an embed.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Protocol

TIMEOUT = 15.0
EXTRACTS_URL = "https://neelsrejan.github.io/fit-finder/extracts/"
NOTE_URL = "https://neelsrejan.github.io/fit-finder/powerbi/"
REFRESH_DOC = "analytics/powerbi/BUILD.md"

FREE_MESSAGE = (
    "A free Power BI license cannot publish this report to the web. "
    f"The CSV extracts are at {EXTRACTS_URL}. "
    f"The limitation is written at {NOTE_URL}. "
    f"Refresh steps for a private report are in {REFRESH_DOC}."
)


class HttpxTransport:
    """Real HTTP client. Tests pass a fake transport and never call this."""

    def request(
        self,
        method: str,
        url: str,
        *,
        json: dict | None = None,
        data: dict | None = None,
        headers: dict | None = None,
        timeout: float = TIMEOUT,
    ) -> Any:
        import httpx

        with httpx.Client(timeout=timeout) as client:
            return client.request(method, url, json=json, data=data, headers=headers)


class Transport(Protocol):
    def request(
        self,
        method: str,
        url: str,
        *,
        json: dict | None = None,
        data: dict | None = None,
        headers: dict | None = None,
        timeout: float = TIMEOUT,
    ) -> Any: ...


@dataclass(frozen=True)
class PowerBiSettings:
    tenant_id: str = ""
    client_id: str = ""
    client_secret: str = ""
    workspace_id: str = ""
    publish_url: str = ""

    @property
    def service_principal(self) -> bool:
        return bool(self.tenant_id and self.client_id and self.client_secret and self.workspace_id)


def load_powerbi_settings() -> PowerBiSettings:
    def env(name: str) -> str:
        return os.environ.get(name, "").strip()

    return PowerBiSettings(
        tenant_id=env("POWER_BI_TENANT_ID"),
        client_id=env("POWER_BI_CLIENT_ID"),
        client_secret=env("POWER_BI_CLIENT_SECRET"),
        workspace_id=env("POWER_BI_WORKSPACE_ID"),
        publish_url=env("POWER_BI_PUBLISH_URL"),
    )


def _plain_http_error(status: int) -> str:
    return f"Power BI returned HTTP {status}. Nothing was invented in its place."


def missing_secret_names(settings: PowerBiSettings) -> list[str]:
    fields = (
        ("tenant_id", "POWER_BI_TENANT_ID"),
        ("client_id", "POWER_BI_CLIENT_ID"),
        ("client_secret", "POWER_BI_CLIENT_SECRET"),
        ("workspace_id", "POWER_BI_WORKSPACE_ID"),
    )
    return [name for attr, name in fields if not getattr(settings, attr)]


def _https(url: str) -> str:
    text = str(url or "").strip()
    if text.startswith("https://"):
        return text
    return ""


def describe(settings: PowerBiSettings, transport: Transport | None = None) -> dict[str, Any]:
    """What a visitor can open. Missing secrets stay a sentence, not a traceback."""
    links = [{"label": "Extracts", "url": EXTRACTS_URL}, {"label": "Power BI note", "url": NOTE_URL}]
    publish = _https(settings.publish_url)
    if publish:
        links.insert(0, {"label": "Published report", "url": publish})
    missing = missing_secret_names(settings)
    if not settings.service_principal:
        message = FREE_MESSAGE
        if missing and len(missing) < 4:
            message = "Power BI is missing " + ", ".join(missing) + ". " + FREE_MESSAGE
        return {
            "ok": True,
            "configured": False,
            "message": message,
            "links": links,
            "reports": [],
        }
    if transport is None:
        return {
            "ok": False,
            "configured": True,
            "message": "Power BI secrets are set, but this process has no HTTP client.",
            "links": links,
            "reports": [],
        }
    try:
        token_response = transport.request(
            "POST",
            f"https://login.microsoftonline.com/{settings.tenant_id}/oauth2/v2.0/token",
            data={
                "grant_type": "client_credentials",
                "client_id": settings.client_id,
                "client_secret": settings.client_secret,
                "scope": "https://analysis.windows.net/powerbi/api/.default",
            },
            timeout=TIMEOUT,
        )
    except Exception:
        return {"ok": False, "configured": True, "message": "Power BI did not answer.", "links": links, "reports": []}
    status = int(getattr(token_response, "status_code", 200) or 200)
    body = token_response.json() if hasattr(token_response, "json") else token_response
    if status >= 400 or not isinstance(body, dict) or not body.get("access_token"):
        return {"ok": False, "configured": True, "message": _plain_http_error(status), "links": links, "reports": []}
    try:
        report_response = transport.request(
            "GET",
            f"https://api.powerbi.com/v1.0/myorg/groups/{settings.workspace_id}/reports",
            headers={"Authorization": "Bearer " + str(body["access_token"])},
            timeout=TIMEOUT,
        )
    except Exception:
        return {"ok": False, "configured": True, "message": "Power BI did not answer.", "links": links, "reports": []}
    report_status = int(getattr(report_response, "status_code", 200) or 200)
    report_body = report_response.json() if hasattr(report_response, "json") else report_response
    if report_status >= 400 or not isinstance(report_body, dict):
        return {
            "ok": False,
            "configured": True,
            "message": _plain_http_error(report_status),
            "links": links,
            "reports": [],
        }
    reports = []
    for item in report_body.get("value") or []:
        if not isinstance(item, dict):
            continue
        web = _https(str(item.get("webUrl") or ""))
        reports.append({"name": str(item.get("name") or "Report"), "url": web, "id": str(item.get("id") or "")})
        if web:
            links.append({"label": str(item.get("name") or "Report"), "url": web})
    return {
        "ok": True,
        "configured": True,
        "message": "These links come from the Power BI REST API.",
        "links": links,
        "reports": reports,
    }
