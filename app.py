from __future__ import annotations

from io import BytesIO
import json
import os
from pathlib import Path

import joblib
import streamlit as st
from pypdf import PdfReader

from job_verifier import analyze_job_opening, fetch_public_page
from firecrawl_integration import fetch_with_firecrawl
from verivault import _validate_public_https_url

ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "news_artifacts" / "news_text_model.joblib"
METRICS_PATH = ROOT / "news_artifacts" / "metrics.json"


def firecrawl_api_key() -> str:
    """Read the optional server-side key without ever showing it in the UI."""
    try:
        key = st.secrets.get("FIRECRAWL_API_KEY", "")
    except Exception:
        key = ""
    return str(key or os.environ.get("FIRECRAWL_API_KEY", "")).strip()


def fetch_page_with_fallback(url: str, api_key: str) -> tuple[dict, str]:
    """Try direct HTTPS first, then Firecrawl MCP for blocked/sparse pages."""
    safe_url = _validate_public_https_url(url)
    direct_page = None
    direct_problem = ""
    try:
        direct_page = fetch_public_page(safe_url)
        if len(direct_page.get("text", "").strip()) >= 1_000:
            direct_page["fetch_method"] = "direct HTTPS"
            return direct_page, ""
        direct_problem = "The site returned little page text."
    except Exception as exc:
        direct_problem = str(exc)

    try:
        page = fetch_with_firecrawl(safe_url, api_key)
        return page, f"Direct fetch fallback: {direct_problem} Firecrawl MCP extracted the page."
    except Exception as exc:
        if direct_page:
            direct_page["fetch_method"] = "direct HTTPS (limited page text)"
            return direct_page, f"Direct fetch returned limited text; Firecrawl MCP fallback failed: {exc}"
        raise RuntimeError(f"Direct fetch failed: {direct_problem} Firecrawl MCP fallback failed: {exc}") from exc

st.set_page_config(
    page_title="VacanSee | Job opening check",
    page_icon=":material/shield:",
    layout="wide",
    initial_sidebar_state="collapsed",
)

@st.cache_resource
def load_news_model():
    if not MODEL_PATH.exists():
        raise FileNotFoundError("The trained news model is missing. Run train_news_model.py to create it.")
    return joblib.load(MODEL_PATH)


def score_news_text(text: str) -> dict:
    model = load_news_model()
    probabilities = model.predict_proba([text[:80_000]])[0]
    classes = list(model.classes_)
    fake_probability = float(probabilities[classes.index("FAKE")])
    label = str(classes[int(probabilities.argmax())])
    return {
        "label": label,
        "fake_probability": fake_probability,
        "input_characters": min(len(text), 80_000),
        "model_name": "SGD text classifier trained on RealFakeNews",
    }


def render_result(result: dict | None, error: str | None) -> None:
    if error:
        st.error(error, title="Could not complete this check")
        st.caption("You can still check the pasted text without adding a URL.")
        return

    if not result:
        st.markdown("**A note on the right**")
        st.subheader("What this check looks at")
        st.write("Add what you received from the recruiter or job board. The check compares the details you provide and shows where they line up.")
        st.markdown(
            "- **Source and domain** — whether the posting link appears to belong to the employer.\n"
            "- **Careers page** — whether the role and employer match the official page you provide.\n"
            "- **Common warning signs** — fees, requests for sensitive details, or off-platform messaging."
        )
        st.caption("A result is based on supplied evidence. A missing match is not proof that a job is fake.")
        return

    badge_color = {
        "Suspicious signals found": "red",
        "Source details conflict": "orange",
        "Corroborated on the supplied employer page": "green",
        "Not verified yet": "gray",
    }.get(result["status"], "gray")
    st.badge(result["status"], color=badge_color)
    st.subheader("Review note")
    st.write(result["explanation"])

    source_host = result.get("source", {}).get("host") or "No announcement page read"
    careers_host = result.get("careers", {}).get("host") or "No employer page read"
    st.caption(f"Posting: `{source_host}` · Careers page: `{careers_host}`")
    flags = result.get("warning_signals", [])
    if flags:
        st.markdown(f"**Signals to review** · {len(flags)}")
        for flag in flags[:2]:
            st.caption(f":material/warning: {flag}")
        if len(flags) > 2:
            st.caption(f"And {len(flags) - 2} more signal(s) in the evidence details.")
    else:
        st.markdown("**Common warning phrases** · none found in the supplied text")

    model_signal = result.get("model_signal")
    if model_signal:
        st.caption(
            f"Text model: {model_signal['label']}-like · FAKE-class {model_signal['fake_probability']:.1%} "
            "(wording signal, not job-fraud probability)"
        )
    elif result.get("model_error"):
        st.caption(f"Text-model signal unavailable: {result['model_error']}")

    links = []
    if result.get("source", {}).get("url"):
        links.append(("Open posting source", result["source"]["url"]))
    if result.get("careers", {}).get("url"):
        links.append(("Open careers page", result["careers"]["url"]))
    if links:
        with st.container(horizontal=True, horizontal_alignment="left"):
            for label, url in links:
                st.link_button(label, url, width="content")

    with st.expander("Evidence, page details and model notes"):
        if result.get("page_errors"):
            st.warning("Some pages could not be read automatically. Findings use the text and pages that were available.", title="Page access note")
            for detail in result["page_errors"]:
                st.caption(detail)
        for detail in result.get("page_notes", []):
            st.caption(detail)
        for item in result.get("evidence", []):
            icon = ":material/check_circle:" if item["ok"] else ":material/radio_button_unchecked:"
            st.markdown(f"{icon} **{item['label']}**")
            st.caption(item["detail"])
        st.info(result["manual_caveat"], title="Check the employer site yourself")
        st.markdown(
            "**How to read this result**\n\n"
            "- **Corroborated** means the supplied careers page contains a matching role/employer signal and the announcement is on or linked from that page. Confirm that the careers page belongs to the real employer.\n"
            "- **Suspicious signals** are requests commonly used in job scams, such as upfront fees or requests for credentials.\n"
            "- **Not verified yet** means there was not enough corroborating evidence. Blocked or dynamic pages can also cause a missing match.\n"
            "- Third-party job boards are not automatically suspicious; the check looks for confirmation from the employer page.\n"
            "- The existing SGD model was trained on general RealFakeNews articles, not job-scam examples. Its label and score are supporting wording signals only."
        )
        if METRICS_PATH.exists():
            metrics = json.loads(METRICS_PATH.read_text(encoding="utf-8"))
            st.caption(
                f"Reference news-model holdout: accuracy {metrics['accuracy']:.1%}, "
                f"macro F1 {metrics['macro_f1']:.3f}; {metrics['train_rows']:,} training and "
                f"{metrics['test_rows']:,} held-out articles. This is not job-fraud accuracy."
            )
        st.code(".\\.venv\\Scripts\\python.exe train_news_model.py", language="powershell")


with st.container(horizontal=True, vertical_alignment="center", gap="small"):
    st.markdown("**:material/shield: VacanSee**")
    st.caption(
        "Job opening check · India · Firecrawl fallback ready"
        if firecrawl_api_key()
        else "Job opening check · India · direct page reading"
    )
st.subheader("Before you apply, take a minute.")

left, right = st.columns([1.06, 0.94], gap="small")
with left:
    with st.container(border=True):
        heading_col, helper_col = st.columns([1.2, 1], vertical_alignment="center")
        with heading_col:
            st.markdown("**Listing details**")
        with helper_col:
            st.caption("Paste text, a link, or a PDF.")
        with st.form("job_check_form", border=False):
            job_text = st.text_area(
                "Job text or message",
                height=68,
                placeholder="Paste the job description, recruiter message, or email here…",
                key="job_text_input",
            )
            source_col, careers_col = st.columns(2)
            with source_col:
                source_url = st.text_input(
                    "Posting link (optional)",
                    placeholder="https://jobs.example.com/opening/123",
                    help="The app reads this public page and checks its domain and links.",
                    key="source_url_input",
                )
            with careers_col:
                careers_url = st.text_input(
                    "Official careers page (optional)",
                    placeholder="https://www.example.com/careers",
                    help="Use a careers link found from the employer’s real corporate website.",
                    key="careers_url_input",
                )
            employer_col, role_col = st.columns(2)
            with employer_col:
                employer = st.text_input("Employer (optional)", placeholder="Example: Acme Technologies", key="employer_input")
            with role_col:
                role = st.text_input("Role title (optional)", placeholder="Example: Junior analyst", key="role_input")
            upload_col, submit_col = st.columns([1.25, 0.75], vertical_alignment="bottom")
            with upload_col:
                uploaded_pdf = st.file_uploader(
                    "Offer letter or job-description PDF (optional)",
                    type=["pdf"],
                    max_upload_size=12,
                    key="job_pdf_input",
                )
            with submit_col:
                submitted = st.form_submit_button("Check this job", type="primary", width="stretch", icon=":material/search:")

with right:
    with st.container(border=True):
        if submitted:
            st.session_state.pop("job_check_result", None)
            st.session_state.pop("job_check_error", None)
            pasted = job_text.strip()
            if uploaded_pdf is not None:
                try:
                    raw = uploaded_pdf.getvalue()
                    if len(raw) > 12 * 1024 * 1024:
                        raise ValueError("PDFs must be 12 MB or smaller.")
                    reader = PdfReader(BytesIO(raw), strict=False)
                    if reader.is_encrypted:
                        raise ValueError("This PDF is password-protected.")
                    if len(reader.pages) > 60:
                        raise ValueError("PDFs are limited to 60 pages.")
                    pdf_text = "\n".join(page.extract_text() or "" for page in reader.pages)
                    if len(pdf_text.strip()) < 40:
                        raise ValueError("No readable text was found in the PDF. Paste its text or use a text-searchable PDF.")
                    pasted = f"{pasted}\n{pdf_text[:50_000]}".strip()
                except Exception as exc:
                    st.session_state["job_check_error"] = f"Could not read the PDF: {exc}"

            if not st.session_state.get("job_check_error") and not pasted and not source_url.strip():
                st.session_state["job_check_error"] = "Paste the announcement, add its posting link, or attach a readable PDF to begin."

            if not st.session_state.get("job_check_error"):
                source_page = None
                careers_page = None
                page_errors = []
                page_notes = []
                api_key = firecrawl_api_key()
                with st.spinner("Reading the supplied pages and comparing the details…"):
                    if source_url.strip():
                        try:
                            source_page, source_note = fetch_page_with_fallback(source_url.strip(), api_key)
                            if source_note:
                                page_notes.append(f"Posting page: {source_note}")
                        except Exception as exc:
                            page_errors.append(f"Posting page: {exc}")
                    if careers_url.strip():
                        try:
                            careers_page, careers_note = fetch_page_with_fallback(careers_url.strip(), api_key)
                            if careers_note:
                                page_notes.append(f"Careers page: {careers_note}")
                        except Exception as exc:
                            page_errors.append(f"Careers page: {exc}")
                    try:
                        result = analyze_job_opening(
                            pasted, source_page, careers_page, employer, role,
                            source_url_supplied=source_url.strip(),
                            careers_url_supplied=careers_url.strip(),
                        )
                        result["page_errors"] = page_errors
                        result["page_notes"] = page_notes
                        fetched_source_text = (
                            f"{source_page.get('title', '')}\n{source_page.get('text', '')}" if source_page else ""
                        )
                        model_input = pasted if len(pasted.strip()) >= 40 else fetched_source_text
                        try:
                            if len(model_input.strip()) < 40:
                                raise ValueError("Add more announcement text to run the text classifier.")
                            result["model_signal"] = score_news_text(model_input)
                        except Exception as exc:
                            result["model_error"] = str(exc)
                        st.session_state["job_check_result"] = result
                    except Exception as exc:
                        st.session_state["job_check_error"] = str(exc)
            st.rerun()

        render_result(
            st.session_state.get("job_check_result"),
            st.session_state.get("job_check_error"),
        )
