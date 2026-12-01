from __future__ import annotations

from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin, urlparse

import joblib
import streamlit as st
from pypdf import PdfReader

import requests
from bs4 import BeautifulSoup
from verivault import _validate_public_https_url

ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "news_artifacts" / "news_text_model.joblib"

st.set_page_config(page_title="NewsLens | Research prototype", page_icon="🧭", layout="wide")
st.markdown("""
<style>
.stApp {background:#f7f9fc;color:#15233b}
.block-container {max-width:1180px;padding-top:2.5rem}
[data-testid="stMetric"] {background:white;border:1px solid #e4eaf2;padding:18px;border-radius:16px}
.notice {background:#fff7e6;border:1px solid #f2d69a;padding:14px 16px;border-radius:12px;color:#624b16}
</style>
""", unsafe_allow_html=True)


@st.cache_resource
def get_model():
    if not MODEL_PATH.exists():
        raise FileNotFoundError("Model is not trained yet. Run train_news_model.py first.")
    return joblib.load(MODEL_PATH)


def extract_pdf(upload) -> str:
    raw = upload.getvalue()
    if len(raw) > 12 * 1024 * 1024:
        raise ValueError("PDFs must be 12 MB or smaller.")
    reader = PdfReader(BytesIO(raw), strict=False)
    if reader.is_encrypted:
        raise ValueError("This PDF is password protected.")
    if len(reader.pages) > 60:
        raise ValueError("PDFs are limited to 60 pages.")
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    if len(text.strip()) < 80:
        raise ValueError("No readable text found. This may be a scanned PDF; use OCR or paste the article text.")
    return text[:80_000]


def analyze(text: str):
    cleaned = " ".join(text.split())
    if len(cleaned) < 80:
        raise ValueError("Provide at least 80 characters of article text.")
    model = get_model()
    probabilities = model.predict_proba([cleaned[:80_000]])[0]
    classes = list(model.classes_)
    fake_index = classes.index("FAKE")
    label = classes[int(probabilities.argmax())]
    return label, float(probabilities[fake_index])


def fetch_article(url: str) -> tuple[str, str]:
    """Fetch a bounded public HTML page; respect access denials and redirects."""
    current = _validate_public_https_url(url)
    headers = {"User-Agent": "NewsLens-Research-Prototype/0.1", "Accept": "text/html,application/xhtml+xml"}
    response = None
    session = requests.Session()
    for _ in range(4):
        current = _validate_public_https_url(current)
        response = session.get(current, headers=headers, timeout=(5, 15), allow_redirects=False, stream=True)
        if response.is_redirect or response.is_permanent_redirect:
            target = response.headers.get("Location")
            response.close()
            if not target:
                raise ValueError("The site redirected without a destination.")
            current = urljoin(current, target)
            continue
        break
    else:
        raise ValueError("The page redirected too many times.")
    if response is None:
        raise ValueError("The page could not be fetched.")
    try:
        if response.status_code in (401, 403, 429):
            raise ValueError(f"The site declined automated access (HTTP {response.status_code}). Paste the visible text instead.")
        response.raise_for_status()
        if "html" not in response.headers.get("Content-Type", "").lower():
            raise ValueError("That URL did not return an HTML article page.")
        if int(response.headers.get("Content-Length", "0") or 0) > 5_000_000:
            raise ValueError("The page exceeds the 5 MB limit.")
        chunks, size = [], 0
        for chunk in response.iter_content(64_000):
            size += len(chunk)
            if size > 5_000_000:
                raise ValueError("The page exceeds the 5 MB limit.")
            chunks.append(chunk)
        html_text = b"".join(chunks).decode(response.encoding or "utf-8", errors="replace")
    finally:
        response.close()
    soup = BeautifulSoup(html_text, "html.parser")
    title = soup.title.get_text(" ", strip=True) if soup.title else ""
    for tag in soup(["script", "style", "nav", "footer", "header", "noscript", "svg"]):
        tag.decompose()
    article = soup.find("article") or soup.find("main") or soup.body or soup
    text = " ".join(article.stripped_strings)
    if len(text) < 80:
        raise ValueError("The page has too little readable text. Paste the visible article instead.")
    return title, text[:80_000]


st.title("NewsLens")
st.caption("Open research tools for news text and factual claims")
st.markdown('<div class="notice"><b>Research prototype.</b> The article classifier detects learned corpus patterns. The separate claim verifier retrieves Wikipedia passages and compares one claim with that evidence. Neither one proves a whole article true or false. Check consequential claims against current primary sources.</div>', unsafe_allow_html=True)

left, right = st.columns([1.25, .75], gap="large")
with left:
    st.subheader("Choose an analysis")
    analysis_mode = st.radio("Model", ["Article pattern classifier", "Evidence-aware claim verifier"], horizontal=True)
    if analysis_mode == "Evidence-aware claim verifier":
        st.caption("Open model: XLM-RoBERTa fine-tuned on FEVER, with live Wikipedia evidence retrieval. First run downloads model weights into this project.")
        claim = st.text_area("One factual claim", height=150, placeholder="Example: The Eiffel Tower is in Berlin.")
        if st.button("Retrieve evidence and verify", type="primary", use_container_width=True):
            try:
                from claim_verifier import verify_claim
                with st.spinner("Searching Wikipedia and checking retrieved evidence…"):
                    claim_result = verify_claim(claim)
                st.session_state["claim_result"] = {**claim_result, "claim": claim}
                st.session_state.pop("news_result", None)
            except Exception as exc:
                st.error(f"Claim verification could not complete: {exc}")
    else:
        st.caption("This classifier estimates whether wording resembles examples labeled FAKE or REAL in its training corpus.")
        input_mode = st.radio("Input type", ["Paste text", "Article URL", "PDF"], horizontal=True)
        article_text = ""
        source_note = ""
        if input_mode == "Paste text":
            article_text = st.text_area("Article text", height=240, placeholder="Paste the article headline and body…")
        elif input_mode == "Article URL":
            url = st.text_input("Public article URL", placeholder="https://example.com/news/article")
            st.caption("Some sites block automated requests. This prototype respects access controls; paste visible text if a page cannot be fetched.")
            if url and st.button("Fetch article"):
                try:
                    parsed = urlparse(url)
                    if parsed.scheme != "https" or not parsed.hostname:
                        raise ValueError("Enter a complete public HTTPS article URL.")
                    title, body = fetch_article(url)
                    article_text = f"{title}\n{body}"
                    st.session_state["news_fetched_text"] = article_text
                    st.session_state["news_fetched_url"] = url
                    st.success("Page text fetched. Press Analyze below to review it.")
                except Exception as exc:
                    st.error(str(exc))
            article_text = st.session_state.get("news_fetched_text", "")
            source_note = st.session_state.get("news_fetched_url", "")
            if article_text:
                with st.expander("Fetched text preview"):
                    st.write(article_text[:1800])
        else:
            upload = st.file_uploader("Upload a text-searchable PDF", type=["pdf"])
            if upload:
                try:
                    article_text = extract_pdf(upload)
                    st.caption(f"Extracted {len(article_text):,} characters from the document.")
                except Exception as exc:
                    st.error(str(exc))
        if st.button("Analyze text", type="primary", use_container_width=True):
            try:
                label, fake_score = analyze(article_text)
                st.session_state["news_result"] = {"label": label, "fake_score": fake_score, "chars": len(article_text), "source": source_note}
                st.session_state.pop("claim_result", None)
            except Exception as exc:
                st.error(str(exc))

with right:
    st.subheader("Model output")
    claim_result = st.session_state.get("claim_result")
    result = st.session_state.get("news_result")
    if claim_result:
        label = claim_result["label"]
        accent = "#20966c" if label == "TRUE" else "#dc4c55" if label == "FALSE" else "#c18721"
        display = {"TRUE": "SUPPORTED", "FALSE": "REFUTED", "UNCERTAIN": "UNCERTAIN"}.get(label, label)
        st.markdown(f"<div style='background:white;border:1px solid #e4eaf2;border-radius:20px;padding:28px;text-align:center'><div style='font-size:12px;letter-spacing:.12em;color:#64748b'>EVIDENCE-BASED MODEL OUTPUT</div><div style='font-size:28px;font-weight:750;color:{accent};margin:12px'>{display}</div><div style='font-size:12px;color:#64748b'>Verdict depends on retrieved evidence; this is not a universal truth score.</div></div>", unsafe_allow_html=True)
        st.write(claim_result["reason"])
        if claim_result["scores"]:
            st.write({{"TRUE": "Supported", "FALSE": "Refuted", "UNCERTAIN": "Uncertain"}.get(k, k): f"{v:.1%}" for k, v in claim_result["scores"].items()})
        st.markdown("**Retrieved Wikipedia evidence**")
        if claim_result["evidence"]:
            for item in claim_result["evidence"]:
                st.markdown(f"- {item['text']} ([{item['title']}]({item['url']}))")
        else:
            st.info("No relevant evidence was retrieved; this is not evidence that the claim is false.")
    elif result:
        fake_score = result["fake_score"]
        label = result["label"]
        accent = "#dc4c55" if label == "FAKE" else "#20966c"
        st.markdown(f"<div style='background:white;border:1px solid #e4eaf2;border-radius:20px;padding:28px;text-align:center'><div style='font-size:12px;letter-spacing:.12em;color:#64748b'>MODEL LABEL</div><div style='font-size:32px;font-weight:750;color:{accent};margin:12px'>{label}</div><div style='font-size:15px;color:#334155'>FAKE class score: <b>{fake_score:.1%}</b></div><div style='font-size:12px;color:#64748b;margin-top:10px'>This is a model score, not verified accuracy.</div></div>", unsafe_allow_html=True)
        st.metric("Evaluated text", f"{result['chars']:,} characters")
        st.info("Interpret the output as a learned text-pattern match. Dataset bias, duplicated sources, and changing events can affect results.")
        if result["source"]:
            st.link_button("Open original article", result["source"])
    else:
        st.info("Your result will appear here after analysis.")
    metrics_path = ROOT / "news_artifacts" / "metrics.json"
    if metrics_path.exists() and analysis_mode == "Article pattern classifier":
        import json
        metrics = json.loads(metrics_path.read_text(encoding="utf-8"))
        st.caption(f"Article classifier reference holdout: accuracy {metrics['accuracy']:.1%}; macro F1 {metrics['macro_f1']:.3f}. Random article split; not the claim verifier's performance.")

with st.expander("Dataset, evaluation, and limitations"):
    st.markdown("""
    - Training corpus: **RealFakeNews**, English, dataset card reports 108,032 entries, licensed **CC BY-NC-SA 4.0** and marked for noncommercial research and education.
    - This project keeps the source file locally and provides attribution in `news_data/DATASET_CARD_SOURCE.md`. Do not redistribute or use commercially without checking the license and source rights.
    - The labels are inherited from the dataset, not independently checked claim by claim. This classifier learns corpus-specific wording and source patterns.
    - The held-out split is random after exact normalized-text deduplication. The corpus has no source IDs, so source-held-out evaluation is unavailable and reported metrics may overstate generalization.
    - News can be true, false, mixed, outdated, or missing context. This binary model cannot represent that nuance and is not suitable for moderation, reputation, or high-impact decisions.
    - The separate open claim verifier uses the MIT-licensed `Ashg2099/xlm-roberta-factchecker` checkpoint and retrieves evidence only from Wikipedia. Its model card says it requires evidence; Wikipedia coverage and retrieval errors limit its conclusions. The FEVER training task is Wikipedia-based, not a fresh-news fact-check benchmark. Its displayed class scores are not calibrated probabilities.
    """)
