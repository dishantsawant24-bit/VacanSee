"""App-side client for the hosted Firecrawl MCP server."""
from __future__ import annotations

import asyncio
import json
import os
import re
import sys
from pathlib import Path
from urllib.parse import urlsplit

import httpx2

# The running Streamlit process can predate an in-place dependency install, so
# its startup .pth processing may not have added this project's pywin32 DLL path.
if os.name == "nt":
    win32_dll_paths = (
        Path(sys.prefix) / "Lib" / "site-packages" / "pywin32_system32",
        Path(__file__).resolve().parent / ".venv" / "Lib" / "site-packages" / "pywin32_system32",
    )
    for win32_dlls in win32_dll_paths:
        if win32_dlls.is_dir() and str(win32_dlls) not in sys.path:
            sys.path.append(str(win32_dlls))

from mcp import Client
from mcp.client.streamable_http import streamable_http_client

FIRECRAWL_MCP_URL = "https://mcp.firecrawl.dev/v2/mcp"
MAX_MARKDOWN_CHARS = 50_000


def _find_value(payload, names: set[str]):
    if isinstance(payload, dict):
        for key, value in payload.items():
            if key.lower() in names and isinstance(value, str) and value.strip():
                return value.strip()
        for value in payload.values():
            found = _find_value(value, names)
            if found:
                return found
    elif isinstance(payload, list):
        for value in payload:
            found = _find_value(value, names)
            if found:
                return found
    return ""


def _payload_text(payload) -> str:
    if isinstance(payload, str):
        try:
            decoded = json.loads(payload)
        except json.JSONDecodeError:
            return payload
        return _payload_text(decoded)
    if isinstance(payload, dict):
        for key in ("markdown", "content", "text", "description"):
            value = payload.get(key)
            if isinstance(value, str) and value.strip():
                return value
        return "\n".join(_payload_text(value) for value in payload.values() if value)
    if isinstance(payload, list):
        return "\n".join(_payload_text(value) for value in payload if value)
    return ""


async def _scrape_with_mcp(url: str, api_key: str):
    request = {"url": url, "formats": ["markdown"], "onlyMainContent": True}
    if api_key:
        async with httpx2.AsyncClient(
            headers={"Authorization": f"Bearer {api_key}"},
            timeout=httpx2.Timeout(30.0, read=120.0),
        ) as http_client:
            transport = streamable_http_client(FIRECRAWL_MCP_URL, http_client=http_client)
            async with Client(transport) as client:
                return await client.call_tool("firecrawl_scrape", request)
    async with Client(FIRECRAWL_MCP_URL) as client:
        return await client.call_tool("firecrawl_scrape", request)


def fetch_with_firecrawl(url: str, api_key: str) -> dict:
    """Scrape a validated public URL through Firecrawl's hosted MCP server."""
    if not api_key.strip():
        raise ValueError(
            "Firecrawl is not configured. Add FIRECRAWL_API_KEY to Streamlit secrets or the app environment."
        )
    # The direct fetcher performs DNS/IP validation before this function is called.
    result = asyncio.run(_scrape_with_mcp(url, api_key.strip()))
    if result.is_error:
        detail = ""
        structured = getattr(result, "structured_content", None)
        if isinstance(structured, dict):
            detail = str(structured.get("message") or structured.get("error") or "")
        if not detail:
            detail = " ".join(
                str(getattr(block, "text", "")) for block in result.content
                if getattr(block, "text", "")
            )
        raise RuntimeError(detail[:600] or "Firecrawl could not read this page.")

    structured = getattr(result, "structured_content", None)
    text = _payload_text(structured) if structured else ""
    if not text:
        text = "\n".join(
            str(getattr(block, "text", "")) for block in result.content
            if getattr(block, "text", "")
        )
    if not text.strip():
        raise RuntimeError("Firecrawl returned no readable page text.")
    text = text[:MAX_MARKDOWN_CHARS]

    title = _find_value(structured, {"title"}) if structured else ""
    final_url = _find_value(structured, {"sourceurl", "url"}) if structured else ""
    final_url = final_url if final_url.startswith("https://") else url
    links = [
        {"text": label.strip()[:300], "url": target}
        for label, target in re.findall(r"\[([^\]]+)\]\((https://[^\s)]+)\)", text)
    ][:1500]
    return {
        "requested_url": url,
        "url": final_url,
        "canonical_url": final_url,
        "host": (urlsplit(final_url).hostname or "").lower(),
        "title": title[:500],
        "text": text,
        "links": links,
        "jobpostings": [],
        "fetch_method": "Firecrawl MCP",
    }
