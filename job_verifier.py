from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup

from verivault import _validate_public_https_url

USER_AGENT = "JobOpeningSourceCheck/1.0 (evidence-based job announcement review)"
MAX_PAGE_BYTES = 5_000_000


def fetch_public_page(url: str) -> dict:
    """Fetch a bounded public HTTPS page and revalidate every redirect target."""
    current = _validate_public_https_url(url)
    session = requests.Session()
    response = None
    for _ in range(5):
        # Validate again immediately before each request; do not follow redirects automatically.
        current = _validate_public_https_url(current)
        response = session.get(
            current,
            headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9"},
            timeout=(5, 18), allow_redirects=False, stream=True,
        )
        if response.is_redirect or response.is_permanent_redirect:
            target = response.headers.get("Location")
            response.close()
            if not target:
                raise ValueError("The page redirected without a destination.")
            current = urljoin(current, target)
            continue
        break
    else:
        raise ValueError("The page redirected too many times.")

    if response is None:
        raise ValueError("The page could not be fetched.")
    try:
        if response.status_code in (401, 403, 429):
            raise ValueError(f"The site declined automated access (HTTP {response.status_code}).")
        response.raise_for_status()
        content_type = response.headers.get("Content-Type", "").lower()
        if not any(kind in content_type for kind in ("text/html", "application/xhtml+xml", "text/plain")):
            raise ValueError("That URL did not return a readable web page.")
        declared = response.headers.get("Content-Length")
        if declared and int(declared) > MAX_PAGE_BYTES:
            raise ValueError("The page is larger than the 5 MB reading limit.")
        chunks, size = [], 0
        for chunk in response.iter_content(64_000):
            if not chunk:
                continue
            size += len(chunk)
            if size > MAX_PAGE_BYTES:
                raise ValueError("The page is larger than the 5 MB reading limit.")
            chunks.append(chunk)
        raw = b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")
    finally:
        response.close()

    soup = BeautifulSoup(raw, "html.parser")
    page_title = soup.title.get_text(" ", strip=True) if soup.title else ""
    canonical = soup.find("link", rel=lambda v: v and "canonical" in v)
    canonical_url = urljoin(current, canonical.get("href", "")) if canonical else current
    links = []
    for a in soup.find_all("a", href=True):
        links.append({"text": " ".join(a.stripped_strings)[:300], "url": urljoin(current, a["href"])})

    jobpostings = []
    for script in soup.find_all("script", attrs={"type": re.compile("ld\\+json", re.I)}):
        try:
            payload = json.loads(script.string or script.get_text())
        except (json.JSONDecodeError, TypeError):
            continue
        objects = payload if isinstance(payload, list) else [payload]
        while objects:
            obj = objects.pop()
            if not isinstance(obj, dict):
                continue
            graph = obj.get("@graph")
            if isinstance(graph, list):
                objects.extend(graph)
            types = obj.get("@type", [])
            types = [types] if isinstance(types, str) else types
            if any(str(kind).lower() == "jobposting" for kind in types):
                org = obj.get("hiringOrganization") or {}
                jobpostings.append({
                    "title": str(obj.get("title", "")),
                    "company": str(org.get("name", "")) if isinstance(org, dict) else str(org),
                    "url": urljoin(current, str(obj.get("url", ""))) if obj.get("url") else current,
                    "validThrough": str(obj.get("validThrough", "")),
                })
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg", "form"]):
        tag.decompose()
    body = soup.find("article") or soup.find("main") or soup.body or soup
    text = " ".join(body.stripped_strings)
    return {
        "requested_url": url,
        "url": current,
        "canonical_url": canonical_url,
        "host": (urlsplit(current).hostname or "").lower(),
        "title": page_title[:500],
        "text": text[:50_000],
        "links": links[:1500],
        "jobpostings": jobpostings,
    }


def _host_is_same_or_subdomain(left: str, right: str) -> bool:
    left, right = left.lower().rstrip("."), right.lower().rstrip(".")
    return bool(left and right and (left == right or left.endswith("." + right) or right.endswith("." + left)))


def _tokens(value: str) -> set[str]:
    return {w for w in re.findall(r"[a-z0-9]+", value.lower()) if len(w) > 2}


def _phrase_present(phrase: str, text: str, threshold: float = 0.75) -> bool:
    wanted = _tokens(phrase)
    if not wanted:
        return False
    haystack = _tokens(text)
    return len(wanted & haystack) / len(wanted) >= threshold


def _exact_job_title(title: str, text: str) -> bool:
    normalized = " ".join(re.findall(r"[a-z0-9]+", title.lower()))
    page = " ".join(re.findall(r"[a-z0-9]+", text.lower()))
    if len(normalized) < 5:
        return False
    if f" {normalized} " in f" {page} ":
        return True
    tokens = _tokens(title)
    return len(tokens) >= 2 and len(tokens & _tokens(text)) / len(tokens) >= 0.8


def _posting_is_expired(valid_through: str) -> bool:
    if not valid_through:
        return False
    try:
        value = datetime.fromisoformat(valid_through.replace("Z", "+00:00"))
        if value.tzinfo is None:
            value = value.replace(tzinfo=timezone.utc)
        return value < datetime.now(timezone.utc)
    except ValueError:
        return False


def _warning_signals(text: str) -> list[str]:
    checks = [
        (r"\b(application|registration|processing|training|interview|security|joining|refundable|recruitment)\s+(fee|charge|payment|deposit)\b|\b(pay|send|transfer|deposit)\b.{0,50}\b(fee|charge|payment|deposit)\b|\b(fee|charge|payment|deposit)\b.{0,50}\b(upi|pay|send|transfer)\b|\bupfront\s+(?:fee|payment|deposit)\b", "The announcement asks for an upfront fee or payment."),
        (r"\b(one[- ]time password|\botp\b|bank password|online banking password|card pin|cvv)\b", "The announcement asks for a password, OTP, PIN, or card security code."),
        (r"\b(buy|purchase|pay for)\b.{0,50}\b(equipment|laptop|gift card|crypto|cryptocurrency)\b", "The announcement asks you to pay for equipment or a cash-equivalent item."),
        (r"\b(?:contact|message|text|call|reach\s+out\s+to)\b.{0,60}\b(?:recruit(?:er|ment)?|hiring\s+manager|employer|company|number|(?:whats\s*app|telegram))\b.{0,60}\b(?:whats\s*app|telegram)\b|\b(?:whats\s*app|telegram)\b.{0,60}\b(?:contact|message|text|call|reach\s+out|number|account|chat)\b|\b(?:send|share|submit)\b.{0,50}\b(?:your\s+)?(?:resume|cv|application|documents?)\b.{0,50}\b(?:on|via|through|to)\s+(?:whats\s*app|telegram)\b|\b(?:apply|interview|continue)\s+(?:on|via|through|over)\s+(?:whats\s*app|telegram)\b", "The announcement directs job communication to a personal messaging account."),
        (r"\b(send|share|provide)\b.{0,50}\b(passport|social security number|national id|bank account|credit card)\b.{0,45}\b(before|prior to|to get|for the interview|for an interview)\b", "The announcement requests sensitive identity or financial details before a verified hiring process."),
    ]
    found = []
    for pattern, message in checks:
        if re.search(pattern, text, re.I | re.S):
            found.append(message)
    return found


def analyze_job_opening(text: str, source: dict | None, careers: dict | None,
                        employer: str, role: str, source_url_supplied: str = "",
                        careers_url_supplied: str = "") -> dict:
    """Compare an announcement with a user-supplied employer careers page."""
    employer, role = employer.strip(), role.strip()
    source = source or {}
    careers = careers or {}
    article = (text or "").strip()
    if source:
        article = f"{source.get('title', '')}\n{source.get('text', '')}\n{article}".strip()
    if len(article) < 40:
        raise ValueError("Paste the announcement text or provide a readable announcement URL.")

    flags = _warning_signals(article)
    evidence = []
    source_host = source.get("host", "")
    careers_host = careers.get("host", "")
    page_text = f"{careers.get('title', '')} {careers.get('text', '')}"
    postings = careers.get("jobpostings", [])
    title_in_page = bool(role and _exact_job_title(role, page_text))
    company_in_page = bool(employer and _phrase_present(employer, page_text))
    structured_role_and_company = [
        item for item in postings
        if (not role or _exact_job_title(role, item.get("title", "")))
        and (not employer or _phrase_present(employer, item.get("company", "")))
    ]
    expired_match = any(_posting_is_expired(item.get("validThrough", "")) for item in structured_role_and_company)
    structured_match = any(not _posting_is_expired(item.get("validThrough", "")) for item in structured_role_and_company)
    only_expired_structured_match = expired_match and not structured_match
    source_postings = source.get("jobpostings", [])
    source_structured_match = any(
        (not role or _exact_job_title(role, item.get("title", "")))
        and (not employer or _phrase_present(employer, item.get("company", "")))
        for item in source_postings
    )
    source_title_match = bool(role and (
        source_structured_match or _exact_job_title(role, f"{source.get('title', '')} {source.get('text', '')}")
    ))
    source_company_match = bool(employer and (
        any(_phrase_present(employer, item.get("company", "")) for item in source_postings)
        or _phrase_present(employer, f"{source.get('title', '')} {source.get('text', '')}")
    ))
    source_details_match = bool(source and role and employer and source_title_match and source_company_match)
    source_conflicts = []
    if source and role and not source_title_match:
        source_conflicts.append(f"The source page does not show the entered job title “{role}”.")
    if source and employer and not source_company_match:
        source_conflicts.append(f"The source page does not show the entered employer “{employer}”.")
    source_expired_match = any(
        (not role or _exact_job_title(role, item.get("title", "")))
        and (not employer or _phrase_present(employer, item.get("company", "")))
        and _posting_is_expired(item.get("validThrough", ""))
        for item in source_postings
    )
    source_in_careers_links = False
    source_url = source.get("canonical_url") or source.get("url", "")
    if source_url and careers:
        source_parts = urlsplit(source_url)
        for link in careers.get("links", []):
            linked = urlsplit(link.get("url", ""))
            if (source_parts.hostname == linked.hostname and source_parts.path.rstrip("/") == linked.path.rstrip("/")):
                source_in_careers_links = True
                break

    same_site = bool(source_host and careers_host and _host_is_same_or_subdomain(source_host, careers_host))
    if source:
        method = source.get("fetch_method", "direct HTTPS")
        evidence.append({"label": "Announcement source page", "detail": f"Read from {source_host} using {method}.", "ok": bool(source.get("text"))})
        if source.get("jobpostings"):
            structured_titles = ", ".join(dict.fromkeys(item.get("title", "") for item in source_postings if item.get("title")))
            evidence.append({"label": "Structured job listing", "detail": f"Source metadata lists: {structured_titles or 'a job posting'}. It {'matches' if source_structured_match else 'does not match'} the entered employer and role.", "ok": source_structured_match})
        if role and employer:
            evidence.append({"label": "Announcement details match source", "detail": f"Checked the source page for the entered role and employer ({role}; {employer}).", "ok": source_details_match})
    if careers:
        method = careers.get("fetch_method", "direct HTTPS")
        evidence.append({"label": "Employer careers page", "detail": f"Read from {careers_host} using {method}.", "ok": bool(careers.get("text"))})
        if role:
            evidence.append({"label": "Role title appears on careers page", "detail": f"Searched for “{role}”.", "ok": title_in_page or structured_match})
        if expired_match or source_expired_match:
            evidence.append({"label": "Posting validity", "detail": "Structured employer posting data marks a matching opening as expired.", "ok": False})
        if source:
            evidence.append({"label": "Source is on or linked from careers page", "detail": "The source host matches the supplied careers host or its page links to this announcement.", "ok": same_site or source_in_careers_links})
        if employer:
            evidence.append({"label": "Employer name appears on careers page", "detail": f"Checked the supplied employer page for “{employer}”.", "ok": company_in_page or structured_match})

    official_match = bool(careers and role and (title_in_page or structured_match)
                          and (company_in_page or source_company_match or structured_match)
                          and (same_site or source_in_careers_links or structured_match)
                          and not only_expired_structured_match
                          and not (source and not source_details_match)
                          and not source_expired_match)
    if flags:
        status = "Suspicious signals found"
        explanation = "The announcement contains requests commonly used in job scams. Do not pay or share sensitive information."
    elif source_conflicts:
        status = "Source details conflict"
        explanation = "The job title or employer entered does not match what the announcement source page shows. Review the source link before trusting the posting."
    elif official_match:
        status = "Corroborated on the supplied employer page"
        explanation = "The role and employer details match the careers page you supplied, with a matching official-domain or linked-source signal."
    else:
        status = "Not verified yet"
        explanation = ("A matching structured posting is marked expired. Check the current careers page before applying."
                       if only_expired_structured_match or source_expired_match else
                       "The available pages did not provide enough independent evidence to confirm this opening. That does not by itself mean the job is fake.")

    if source and careers and source_host and careers_host and not same_site and not source_in_careers_links:
        evidence.append({"label": "Third-party source", "detail": f"Announcement host {source_host} was not linked from the supplied careers page ({careers_host}). Third-party job boards can be legitimate, but this posting was not corroborated there.", "ok": False})
    if not source:
        detail = ("The announcement URL was supplied but the page could not be read; see the access note."
                  if source_url_supplied else
                  "No source URL was supplied; text alone cannot establish who published it.")
        evidence.append({"label": "Announcement source", "detail": detail, "ok": False})
    if not careers:
        detail = ("A careers URL was supplied but the page could not be read; see the access note."
                  if careers_url_supplied else
                  "No readable employer careers page was supplied.")
        evidence.append({"label": "Employer corroboration", "detail": detail, "ok": False})

    return {
        "status": status,
        "explanation": explanation,
        "evidence": evidence,
        "warning_signals": flags,
        "source": source,
        "careers": careers,
        "role": role,
        "employer": employer,
        "manual_caveat": "The careers URL was supplied by the user. Confirm it is linked from the employer’s real corporate website; matching two pages supplied by the same person is not independent proof of identity.",
    }
