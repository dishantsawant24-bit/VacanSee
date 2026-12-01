"""VacanSee: research prototype for job-posting risk triage."""
from __future__ import annotations

import html
import ipaddress
import json
import re
import socket
import time
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urljoin, urlparse, urlsplit, urlunsplit

import numpy as np
import pandas as pd
import requests
from bs4 import BeautifulSoup
from scipy.sparse import hstack, csr_matrix
from sklearn.decomposition import TruncatedSVD
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.preprocessing import StandardScaler

API_URL = "https://www.arbeitnow.com/api/job-board-api"
USER_AGENT = "VacanSee-Research-Prototype/0.1 (job-posting risk triage)"
TEXT_COLUMNS = ("title", "description", "skills_desc")
NUMERIC_FEATURES = (
    "title_chars", "description_chars", "url_count", "email_count",
    "exclamation_count", "currency_count", "has_salary", "has_company",
    "description_caps_ratio", "description_word_count", "employee_count",
    "company_size", "num_skills", "num_benefits", "num_specialities", "remote_allowed",
)


def clean_html(value: Any) -> str:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return ""
    text = BeautifulSoup(html.unescape(str(value)), "html.parser").get_text(" ")
    return re.sub(r"\s+", " ", text).strip()


def normalize_job(job: dict[str, Any]) -> dict[str, Any]:
    """Map source-specific fields to a stable shape used by the prototype."""
    return {
        "job_id": str(job.get("job_id") or job.get("slug") or job.get("id") or ""),
        "title": clean_html(job.get("title")),
        "company": clean_html(job.get("company_name") or job.get("company") or ""),
        "description": clean_html(job.get("description")),
        "location": clean_html(job.get("location")),
        "url": str(job.get("url") or job.get("job_posting_url") or ""),
        "source": str(job.get("source") or "Arbeitnow"),
        "tags": ", ".join(map(str, job.get("tags") or [])),
        "remote": bool(job.get("remote", False)),
        "created_at": job.get("created_at"),
        "salary": job.get("salary") or "",
    }


def load_local_postings(data_dir: str = ".") -> pd.DataFrame:
    """Load supplied data with filename variants used in the project folder."""
    from pathlib import Path

    root = Path(data_dir)
    options = [root / "job_postings.csv", root / "job_postings (1).csv"]
    path = next((p for p in options if p.exists()), None)
    if path is None:
        raise FileNotFoundError("Could not find job_postings.csv in the project folder.")
    df = pd.read_csv(path, low_memory=False)
    for column in ("title", "description", "skills_desc"):
        if column not in df:
            df[column] = ""
        df[column] = df[column].fillna("").astype(str)
    if "company_id" in df:
        df["has_company"] = df["company_id"].notna().astype(int)
    else:
        df["has_company"] = 0
    # Add company and related-table context when the corresponding project files exist.
    company_path = next((p for p in (root / "companies.csv", root / "companies (1).csv") if p.exists()), None)
    if company_path is not None and "company_id" in df:
        companies = pd.read_csv(company_path, usecols=lambda c: c in {"company_id", "name", "company_size"})
        if "name" in companies:
            df["company"] = df["company_id"].map(companies.drop_duplicates("company_id").set_index("company_id")["name"]).fillna("")
        if "company_size" in companies:
            df["company_size"] = df["company_id"].map(companies.drop_duplicates("company_id").set_index("company_id")["company_size"])
    if "company" not in df:
        df["company"] = ""
    if "employee_count" not in df and "company_id" in df:
        path_counts = next((p for p in (root / "employee_counts.csv", root / "employee_counts (1).csv") if p.exists()), None)
        if path_counts:
            counts = pd.read_csv(path_counts)
            if {"company_id", "employee_count"}.issubset(counts.columns):
                if "time_recorded" in counts:
                    counts = counts.sort_values("time_recorded")
                counts = counts.drop_duplicates("company_id", keep="last")
                df["employee_count"] = df["company_id"].map(counts.set_index("company_id")["employee_count"])
    for filename, outcol in (("job_skills", "num_skills"), ("benefits", "num_benefits"),
                             ("company_specialities", "num_specialities")):
        path = next((p for p in (root / f"{filename}.csv", root / f"{filename} (1).csv") if p.exists()), None)
        if path and "job_id" in df and filename != "company_specialities":
            related = pd.read_csv(path, usecols=lambda c: c in {"job_id", "skill_abr", "type"})
            df[outcol] = df["job_id"].map(related.groupby("job_id").size())
        elif path and filename == "company_specialities" and "company_id" in df:
            related = pd.read_csv(path, usecols=["company_id", "speciality"])
            df[outcol] = df["company_id"].map(related.groupby("company_id")["speciality"].nunique())
    if "remote_allowed" in df:
        df["remote_allowed"] = pd.to_numeric(df["remote_allowed"], errors="coerce").fillna(0)
    return df


def build_features(df: pd.DataFrame) -> tuple[list[str], np.ndarray]:
    def series(name: str) -> pd.Series:
        if name in df:
            return df[name].fillna("").astype(str)
        return pd.Series([""] * len(df), index=df.index, dtype=str)

    titles, descriptions = series("title"), series("description")
    text = (titles + " " + descriptions + " " + series("skills_desc")).tolist()
    desc = descriptions.tolist()
    companies = series("company") if "company" in df else series("company_name")
    if "has_company" in df:
        has_company = pd.to_numeric(df["has_company"], errors="coerce").fillna(0).to_numpy()
    else:
        has_company = companies.str.strip().ne("").astype(int).to_numpy()
    salary_cols = [c for c in ("min_salary", "med_salary", "max_salary") if c in df]
    if salary_cols:
        salary = df[salary_cols].apply(pd.to_numeric, errors="coerce").notna().any(axis=1).astype(int).to_numpy()
    else:
        salary = series("salary").str.strip().ne("").astype(int).to_numpy()
    features = []
    for i, (title, description) in enumerate(zip(titles, desc)):
        letters = [ch for ch in description if ch.isalpha()]
        extra = []
        for col in ("employee_count", "company_size", "num_skills", "num_benefits", "num_specialities", "remote_allowed"):
            raw = df[col].iloc[i] if col in df else 0
            try:
                extra.append(float(raw) if pd.notna(raw) else 0.0)
            except (ValueError, TypeError):
                extra.append(0.0)
        features.append([
            len(title), len(description), len(re.findall(r"https?://|www\.", description, re.I)),
            len(re.findall(r"[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}", description)),
            description.count("!"), len(re.findall(r"[$€£]|\b(?:USD|EUR|GBP)\b", description, re.I)),
            int(salary[i]), int(has_company[i]),
            sum(ch.isupper() for ch in letters) / max(len(letters), 1),
            len(re.findall(r"\b\w+\b", description)),
            *extra,
        ])
    return text, np.asarray(features, dtype=np.float32)


@dataclass
class RiskModel:
    vectorizer: TfidfVectorizer
    svd: TruncatedSVD
    scaler: StandardScaler
    detector: IsolationForest
    reference_scores: np.ndarray


def train_risk_model(df: pd.DataFrame, random_state: int = 42) -> RiskModel:
    """Fit an unsupervised novelty model; no CSV fraud labels are assumed."""
    if len(df) < 20:
        raise ValueError("At least 20 postings are needed to fit the reference model.")
    # A deterministic reference sample keeps the first-run model fit practical on a laptop.
    reference = df.sample(n=min(8000, len(df)), random_state=random_state) if len(df) > 8000 else df
    texts, numeric = build_features(reference)
    vectorizer = TfidfVectorizer(max_features=3000, ngram_range=(1, 2), min_df=2,
                                 max_df=0.98, stop_words="english", sublinear_tf=True)
    sparse = vectorizer.fit_transform(texts)
    n_components = min(30, sparse.shape[0] - 1, sparse.shape[1] - 1)
    if n_components < 2:
        raise ValueError("Not enough text variety to build a reference model.")
    svd = TruncatedSVD(n_components=n_components, random_state=random_state)
    text_reduced = svd.fit_transform(sparse)
    scaler = StandardScaler()
    numeric_scaled = scaler.fit_transform(numeric)
    x = np.hstack([text_reduced, numeric_scaled])
    detector = IsolationForest(n_estimators=250, contamination="auto", random_state=random_state,
                               n_jobs=-1, max_samples="auto")
    detector.fit(x)
    reference_scores = detector.score_samples(x)
    return RiskModel(vectorizer, svd, scaler, detector, reference_scores)


RED_FLAGS: list[tuple[str, str, float]] = [
    (r"\b(?:pay|send|wire|transfer|deposit)\b.{0,45}\b(?:fee|money|payment|crypto|bitcoin|gift card)\b|\b(?:fee|payment)\b.{0,35}\b(?:job|training|equipment|application)\b", "Requests money or payment related to the job", 0.38),
    (r"\b(?:guaranteed|instant|easy)\b.{0,35}\b(?:income|money|earnings|pay)\b|\bearn\s+\$\s?\d[\d,.]*\s*(?:per|/)\s*(?:day|week)\b", "Unusually strong guaranteed-earnings claim", 0.28),
    (r"\b(?:whatsapp|telegram|signal)\b.{0,50}\b(?:interview|contact|message|apply)\b|\b(?:interview|contact|apply)\b.{0,50}\b(?:whatsapp|telegram|signal)\b", "Moves recruiting to a private messaging app", 0.22),
    (r"\b(?:western union|moneygram|cash app|zelle|venmo|gift card)\b", "Mentions a payment channel often abused in job scams", 0.30),
]


def heuristic_risk(title: str, description: str, company: str, url: str) -> tuple[float, list[str]]:
    text = f"{title} {description}"
    reasons: list[str] = []
    points = 0.0
    for pattern, reason, weight in RED_FLAGS:
        if re.search(pattern, text, re.I | re.S):
            points += weight
            reasons.append(reason)
    if not company.strip():
        points += 0.08
        reasons.append("Company name is missing")
    email_domains = re.findall(r"[\w.+-]+@([\w.-]+\.[A-Za-z]{2,})", description, re.I)
    generic = {"gmail.com", "yahoo.com", "outlook.com", "hotmail.com", "protonmail.com"}
    if any(domain.lower() in generic for domain in email_domains):
        points += 0.18
        reasons.append("Uses a personal email domain for contact")
    host = urlparse(url).hostname or ""
    if host and company:
        company_token = re.sub(r"[^a-z0-9]", "", company.lower().split()[0])
        host_token = re.sub(r"[^a-z0-9]", "", host.lower().split(".")[0])
        if company_token and host_token and company_token not in host_token and host_token not in company_token:
            # A mismatch is only a weak cue because legitimate ATS pages use third-party domains.
            points += 0.04
    return min(points, 1.0), reasons


def score_jobs(model: RiskModel, jobs: pd.DataFrame) -> pd.DataFrame:
    normalized = jobs.copy()
    for c in ("title", "description", "company", "url", "skills_desc", "salary"):
        if c not in normalized:
            normalized[c] = ""
    texts, numeric = build_features(normalized)
    text_reduced = model.svd.transform(model.vectorizer.transform(texts))
    numeric_scaled = model.scaler.transform(numeric)
    raw = model.detector.score_samples(np.hstack([text_reduced, numeric_scaled]))
    # The empirical reference percentile describes novelty, not fraud probability.
    anomaly = 100.0 * (1.0 - np.searchsorted(np.sort(model.reference_scores), raw, side="right") /
                       max(len(model.reference_scores), 1))
    values, reasons_all = [], []
    for _, row in normalized.iterrows():
        value, reasons = heuristic_risk(str(row.get("title", "")), str(row.get("description", "")),
                                        str(row.get("company", "")), str(row.get("url", "")))
        values.append(value * 100)
        reasons_all.append(reasons)
    normalized["novelty_percentile"] = np.round(anomaly, 1)
    normalized["rule_signal"] = np.round(values, 1)
    normalized["review_score"] = np.round(0.6 * anomaly + 0.4 * np.asarray(values), 1)
    normalized["risk_band"] = pd.cut(normalized["review_score"], [-0.1, 34, 64, 100],
                                     labels=["Lower review priority", "Review", "Higher review priority"])
    normalized["signals"] = ["; ".join(r) if r else "No explicit red-flag phrase matched" for r in reasons_all]
    return normalized


def fetch_live_jobs(pages: int = 2, timeout: int = 20) -> tuple[pd.DataFrame, str]:
    """Fetch a bounded number of current pages from the public Arbeitnow API."""
    jobs = []
    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    for page in range(1, max(1, min(int(pages), 5)) + 1):
        response = session.get(API_URL, params={"page": page}, timeout=timeout)
        response.raise_for_status()
        payload = response.json()
        data = payload.get("data", []) if isinstance(payload, dict) else []
        if not data:
            break
        jobs.extend(normalize_job(item) for item in data if isinstance(item, dict))
        if not (payload.get("links") or {}).get("next"):
            break
    if not jobs:
        return pd.DataFrame(), "The API returned no current postings."
    frame = pd.DataFrame(jobs).drop_duplicates(subset=["job_id", "url"], keep="first")
    return frame, f"Fetched {len(frame):,} current postings from Arbeitnow."


def search_live_jobs(df: pd.DataFrame, query: str = "", location: str = "") -> pd.DataFrame:
    result = df
    if query.strip():
        terms = [re.escape(t) for t in query.lower().split() if t]
        pattern = "|".join(terms)
        searchable = (result["title"].fillna("") + " " + result["description"].fillna("") + " " +
                      result["tags"].fillna("")).str.lower()
        result = result[searchable.str.contains(pattern, regex=True, na=False)]
    if location.strip():
        result = result[result["location"].fillna("").str.contains(re.escape(location.strip()), case=False, na=False)]
    return result.copy()


def _validate_public_https_url(url: str) -> str:
    parsed = urlsplit(url.strip())
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Enter a full public HTTPS job-listing URL.")
    if parsed.username or parsed.password:
        raise ValueError("URLs containing embedded credentials are not accepted.")
    host = parsed.hostname.rstrip(".").lower()
    if host in {"localhost", "localhost.localdomain"} or host.endswith(".localhost") or host.endswith(".local"):
        raise ValueError("Local and private-network addresses are not accepted.")
    try:
        addresses = {ipaddress.ip_address(item[4][0].split("%", 1)[0])
                     for item in socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)}
    except (OSError, ValueError) as exc:
        raise ValueError("The hostname could not be resolved.") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Only public websites can be fetched.")
    return urlunsplit(("https", parsed.netloc, parsed.path or "/", parsed.query, ""))


def _is_job_search_results_url(url: str) -> bool:
    """Avoid scoring an aggregated/search page as if it were one job ad."""
    parsed = urlsplit(url)
    host = (parsed.hostname or "").lower()
    path = parsed.path.lower().rstrip("/")
    query_keys = set(parse_qs(parsed.query))
    if host.endswith("jobrapido.com"):
        return bool(query_keys.intersection({"w", "l"})) or "-jobs-in-" in path
    if host.endswith("naukri.com"):
        return "-jobs-in-" in path or path.startswith("/jobs-in-")
    if host.endswith("indeed.com"):
        return path.startswith("/q-") and path.endswith("-jobs.html")
    return False


def fetch_public_job_page(url: str, timeout: int = 20, max_bytes: int = 5_000_000) -> dict[str, str]:
    """Fetch a public HTTPS job page with bounded redirects and response size."""
    import requests

    current = _validate_public_https_url(url)
    session = requests.Session()
    headers = {"User-Agent": "VacanSee-Research-Prototype/0.2 (public job posting analysis)",
               "Accept": "text/html,application/xhtml+xml,text/plain;q=0.9"}
    response = None
    for _ in range(4):
        current = _validate_public_https_url(current)
        response = session.get(current, headers=headers, timeout=(5, timeout), allow_redirects=False, stream=True)
        if response.is_redirect or response.is_permanent_redirect:
            target = response.headers.get("Location")
            response.close()
            if not target:
                raise ValueError("The listing redirected without a destination.")
            current = urljoin(current, target)
            continue
        break
    else:
        raise ValueError("The page redirected too many times.")

    if response is None:
        raise ValueError("The page could not be fetched.")
    try:
        if response.status_code in (401, 403, 429):
            status = response.status_code
            raise ValueError(
                f"This site declined automated access (HTTP {status}). VacanSee won't bypass that restriction. "
                "Paste the visible job details or upload a PDF instead."
            )
        response.raise_for_status()
        if _is_job_search_results_url(current):
            raise ValueError(
                "This link is a job search/results page, not one individual posting. "
                "Open a specific job from the results and paste that job's link. "
                "If the individual page is not readable, paste its visible details or upload a PDF."
            )
        content_type = response.headers.get("Content-Type", "").lower()
        if not any(kind in content_type for kind in ("text/html", "application/xhtml+xml", "text/plain")):
            raise ValueError("That URL did not return a readable web page.")
        declared = response.headers.get("Content-Length")
        if declared and int(declared) > max_bytes:
            raise ValueError("The page is larger than the 5 MB analysis limit.")
        chunks, size = [], 0
        for chunk in response.iter_content(chunk_size=64_000):
            if not chunk:
                continue
            size += len(chunk)
            if size > max_bytes:
                raise ValueError("The page is larger than the 5 MB analysis limit.")
            chunks.append(chunk)
        body = b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")
    finally:
        response.close()

    soup = BeautifulSoup(body, "html.parser")
    page_title = soup.title.get_text(" ", strip=True) if soup.title else ""
    structured: list[dict[str, Any]] = []

    def find_job_postings(obj: Any) -> None:
        if isinstance(obj, dict):
            kind = obj.get("@type", [])
            kinds = [kind] if isinstance(kind, str) else kind
            if any(str(value).lower() == "jobposting" for value in kinds):
                structured.append(obj)
            for value in obj.values():
                find_job_postings(value)
        elif isinstance(obj, list):
            for value in obj:
                find_job_postings(value)

    for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
        try:
            find_job_postings(json.loads(script.string or script.get_text()))
        except (json.JSONDecodeError, TypeError):
            continue

    job = structured[0] if structured else {}
    title = clean_html(job.get("title")) or (soup.find("h1").get_text(" ", strip=True) if soup.find("h1") else page_title)
    org = job.get("hiringOrganization", {})
    company = clean_html(org.get("name") if isinstance(org, dict) else org)
    description = clean_html(job.get("description"))
    if not description:
        for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
            tag.decompose()
        description = " ".join(soup.stripped_strings)
    if len(description.strip()) < 80:
        raise ValueError("The page did not contain enough readable job details. Try pasting the description or uploading its PDF.")
    return {"title": title[:300], "company": company[:300], "description": description[:50000], "url": current}
