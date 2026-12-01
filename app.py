from __future__ import annotations

from io import BytesIO
from pathlib import Path
from urllib.parse import urlparse

import pandas as pd
import streamlit as st
from pypdf import PdfReader

from verivault import fetch_public_job_page, load_local_postings, score_jobs, train_risk_model


st.set_page_config(
    page_title="VacanSee | Check a job offer",
    page_icon="🛡️",
    layout="wide",
    initial_sidebar_state="collapsed",
)
ROOT = Path(__file__).resolve().parent


def switch_input_mode(mode: str) -> None:
    st.session_state["input_mode"] = mode


@st.cache_data(show_spinner="Loading and enriching the supplied job dataset…")
def get_local_data() -> pd.DataFrame:
    return load_local_postings(str(ROOT))


@st.cache_resource(show_spinner="Learning the reference patterns from the supplied postings…")
def get_model():
    return train_risk_model(get_local_data())


def assess(title: str, company: str, description: str, source: str, url: str = "") -> dict:
    if len(description.strip()) < 80:
        raise ValueError("Add more of the job description so there is enough information to review.")
    frame = pd.DataFrame([{
        "title": title,
        "company": company,
        "description": description[:50_000],
        "url": url,
    }])
    scored = score_jobs(get_model(), frame).iloc[0]
    return {
        "title": title or "Job posting",
        "company": company or "Company not provided",
        "description": description[:50_000],
        "source": source,
        "url": url,
        "score": float(scored.review_score),
        "novelty": float(scored.novelty_percentile),
        "signals": str(scored.signals),
        "pages": None,
    }


def extract_pdf(upload) -> tuple[str, int]:
    raw = upload.getvalue()
    if len(raw) > 12 * 1024 * 1024:
        raise ValueError("PDFs must be 12 MB or smaller.")
    reader = PdfReader(BytesIO(raw), strict=False)
    if reader.is_encrypted:
        raise ValueError("This PDF is password-protected. Upload an unlocked copy.")
    if len(reader.pages) > 60:
        raise ValueError("For this prototype, PDFs are limited to 60 pages.")
    text = "\n".join(page.extract_text() or "" for page in reader.pages)
    if len(text.strip()) < 80:
        raise ValueError("No readable text was found. This may be a scanned PDF; paste its text or use a text-searchable PDF.")
    return text[:50_000], len(reader.pages)


def result_palette(score: float) -> tuple[str, str, str, str]:
    if score >= 67:
        return "#C43E45", "#FFF0F0", "Higher-risk signals", "Pause and verify before you apply"
    if score >= 36:
        return "#B87517", "#FFF7E8", "Needs a closer look", "Check the employer and application route"
    return "#16805D", "#EAF7F0", "Fewer warning signals", "Still verify through the employer’s official site"


def render_score_card(result: dict | None) -> None:
    if result is None:
        st.html("""
        <div class="vv-score-card vv-empty">
          <div class="vv-overline">YOUR CHECK RESULT</div>
          <div class="vv-gauge vv-gauge-empty"><div class="vv-gauge-center"><span class="vv-dash">—</span><small>RISK SCORE</small></div></div>
          <h3>Ready when you are</h3>
          <p>Paste a job link, add a PDF, or paste the job details. Your review summary will appear here.</p>
          <div class="vv-empty-line"><span></span><span></span><span></span></div>
          <div class="vv-score-foot">No document is uploaded until you submit it for analysis.</div>
        </div>
        <style>
        .vv-score-card{font-family:inherit;border:1px solid #e4ece9;border-radius:24px;padding:28px;background:#fff;box-shadow:0 16px 38px rgba(22,58,53,.06);min-height:425px}
        .vv-overline{color:#748783;font-size:11px;font-weight:750;letter-spacing:.13em}
        .vv-gauge{width:204px;height:204px;margin:24px auto 18px;border-radius:50%;display:grid;place-items:center;background:conic-gradient(#e8efed 0 100%);position:relative}
        .vv-gauge:before{content:"";position:absolute;inset:12px;border-radius:50%;background:white}
        .vv-gauge-center{z-index:1;text-align:center;display:flex;flex-direction:column;align-items:center;gap:2px;color:#78908a}
        .vv-dash{font-size:48px;font-weight:700;line-height:1;color:#99aaa6}
        .vv-gauge-center small{font-size:10px;letter-spacing:.14em;font-weight:750}
        .vv-score-card h3{text-align:center;color:#173b37;font-size:20px;margin:10px 0 8px}
        .vv-score-card p{text-align:center;color:#647873;font-size:14px;line-height:1.55;max-width:330px;margin:0 auto}
        .vv-empty-line{display:flex;gap:8px;margin:26px auto 18px;max-width:250px}
        .vv-empty-line span{height:6px;border-radius:8px;background:#eef3f1;flex:1}
        .vv-score-foot{text-align:center;color:#91a09c;font-size:11px;margin-top:20px}
        </style>
        """)
        return

    score = max(0, min(100, int(round(result["score"]))))
    color, pale, label, next_step = result_palette(score)
    circumference = 2 * 3.14159265 * 88
    offset = circumference * (1 - score / 100)
    st.html(f"""
    <div class="vv-score-card" style="--vv-accent:{color};--vv-pale:{pale}">
      <div class="vv-result-top"><span class="vv-overline">YOUR CHECK RESULT</span><span class="vv-status-dot"></span></div>
      <div class="vv-svg-wrap">
        <svg viewBox="0 0 200 200" role="img" aria-label="Risk score {score} out of 100" class="vv-svg">
          <circle cx="100" cy="100" r="88" fill="none" stroke="#edf2f0" stroke-width="12" />
          <circle cx="100" cy="100" r="88" fill="none" stroke="{color}" stroke-width="12" stroke-linecap="round" stroke-dasharray="{circumference:.1f}" stroke-dashoffset="{offset:.1f}" transform="rotate(-90 100 100)" />
          <text x="100" y="96" text-anchor="middle" class="vv-number">{score}</text>
          <text x="100" y="119" text-anchor="middle" class="vv-denom">OUT OF 100</text>
        </svg>
      </div>
      <div class="vv-result-label" style="color:{color}">{label}</div>
      <p class="vv-next">{next_step}</p>
      <div class="vv-score-divider"></div>
      <div class="vv-score-meta"><span>REFERENCE NOVELTY</span><strong>{result['novelty']:.0f}<small>/100</small></strong></div>
      <div class="vv-score-meta"><span>MODEL ACCURACY</span><strong class="vv-na">Not measured</strong></div>
      <div class="vv-accuracy-note">No independently verified labels are available to calculate accuracy.</div>
    </div>
    <style>
    .vv-score-card{{font-family:inherit;border:1px solid #e4ece9;border-radius:24px;padding:26px;background:#fff;box-shadow:0 16px 38px rgba(22,58,53,.06);min-height:425px}}
    .vv-result-top{{display:flex;align-items:center;justify-content:space-between}}
    .vv-overline{{color:#748783;font-size:11px;font-weight:750;letter-spacing:.13em}}
    .vv-status-dot{{width:10px;height:10px;background:{color};border-radius:50%;box-shadow:0 0 0 5px {pale}}}
    .vv-svg-wrap{{display:flex;justify-content:center;margin:14px auto 2px}}
    .vv-svg{{width:210px;height:210px;max-width:100%;overflow:visible}}
    .vv-number{{font:700 55px system-ui,sans-serif;fill:#183a37}}
    .vv-denom{{font:700 10px system-ui,sans-serif;letter-spacing:1.6px;fill:#82938f}}
    .vv-result-label{{text-align:center;font-size:21px;font-weight:750;margin-top:6px}}
    .vv-next{{text-align:center;color:#647873;font-size:13px;line-height:1.5;margin:7px 0 18px}}
    .vv-score-divider{{height:1px;background:#edf1ef;margin:14px 0}}
    .vv-score-meta{{display:flex;justify-content:space-between;align-items:center;padding:7px 1px;color:#657a75;font-size:10px;letter-spacing:.07em;font-weight:700}}
    .vv-score-meta strong{{color:#193d38;font-size:14px;letter-spacing:0}}
    .vv-score-meta strong small{{font-size:10px;color:#8d9c98;font-weight:600}}
    .vv-score-meta .vv-na{{font-size:12px;color:#8b7360}}
    .vv-accuracy-note{{background:#f7f9f8;color:#73837f;padding:9px 11px;border-radius:10px;font-size:11px;line-height:1.4;margin-top:5px}}
    @media(max-width:640px){{.vv-score-card{{padding:20px;min-height:0}}}}
    </style>
    """)


def show_analysis_details(result: dict) -> None:
    score = result["score"]
    color, pale, label, _ = result_palette(score)
    reasons = [piece.strip() for piece in result["signals"].split(";") if piece.strip()]
    if reasons == ["No explicit red-flag phrase matched"]:
        reasons = []
    text = result["description"].lower()
    positive = []
    if result["company"] != "Company not provided":
        positive.append("A company name was provided")
    if len(text.split()) >= 180:
        positive.append("The posting includes substantial job details")
    if any(word in text for word in ("responsibilities", "qualifications", "requirements", "experience")):
        positive.append("The text describes role requirements or responsibilities")
    if result["url"]:
        host = urlparse(result["url"]).hostname or ""
        positive.append(f"Readable listing page retrieved from {host}")

    st.markdown(f"<div class='vv-detail-head'><span class='vv-detail-dot' style='background:{color}'></span><span>{label}</span><span class='vv-source-pill'>{result['source']}</span></div>", unsafe_allow_html=True)
    st.markdown(f"#### {result['title']}")
    st.caption(result["company"])
    st.markdown("##### Warning signals")
    if reasons:
        for reason in reasons:
            st.markdown(f"<div class='vv-signal vv-red'><span>!</span>{reason}</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='vv-signal vv-neutral'><span>—</span>No specific warning phrase matched. This does not prove the posting is legitimate.</div>", unsafe_allow_html=True)
    st.markdown("##### Supporting context")
    if positive:
        for item in positive:
            st.markdown(f"<div class='vv-signal vv-green'><span>✓</span>{item}</div>", unsafe_allow_html=True)
    else:
        st.markdown("<div class='vv-signal vv-neutral'><span>—</span>Not enough independent company evidence was available.</div>", unsafe_allow_html=True)
    st.markdown("<div class='vv-caution'><strong>Before you apply</strong><br>Confirm the opening on the employer’s official careers page. Never pay fees or send banking or identity documents early in a hiring process.</div>", unsafe_allow_html=True)


st.html("""
<style>
.vv-brandbar{display:flex;align-items:center;justify-content:space-between;padding:3px 0 20px;border-bottom:1px solid #edf1ef;margin-bottom:32px;font-family:inherit}
.vv-brand{display:flex;align-items:center;gap:10px;color:#173b37;font-weight:760;font-size:19px;letter-spacing:-.03em}
.vv-brand-icon{width:34px;height:34px;border-radius:11px;background:#e9f5f2;display:grid;place-items:center;color:#147a70}
.vv-brand-note{font-size:11px;font-weight:700;color:#71847f;letter-spacing:.12em}
.vv-hero{max-width:850px;margin:0 auto 30px;text-align:center;font-family:inherit}
.vv-kicker{display:inline-flex;align-items:center;gap:7px;background:#eef7f4;color:#147a70;border-radius:999px;padding:7px 12px;font-size:11px;font-weight:750;letter-spacing:.08em;text-transform:uppercase}
.vv-hero h1{font-size:clamp(34px,5vw,51px);line-height:1.08;letter-spacing:-.055em;color:#173b37;margin:18px 0 12px;font-weight:760}
.vv-hero p{max-width:650px;margin:0 auto;color:#617772;font-size:16px;line-height:1.65}
.vv-inline-trust{display:flex;justify-content:center;gap:21px;flex-wrap:wrap;margin-top:18px;color:#71827e;font-size:11px;font-weight:600}
.vv-inline-trust span{display:inline-flex;align-items:center;gap:6px}
.vv-inline-trust b{color:#16805d}
.vv-input-title{font-size:21px;font-weight:740;letter-spacing:-.025em;color:#173b37;margin:2px 0 3px}
.vv-muted{font-size:13px;color:#71827e;line-height:1.5;margin-bottom:18px}
.vv-upload-note{background:#f6f9f8;border:1px dashed #cfdbd7;border-radius:13px;padding:12px 14px;color:#627671;font-size:12px;line-height:1.55;margin-top:6px}
.vv-detail-head{display:flex;align-items:center;gap:8px;font-size:13px;font-weight:750;color:#25423d;margin:4px 0 14px}
.vv-detail-dot{width:9px;height:9px;border-radius:50%;display:inline-block}
.vv-source-pill{margin-left:auto;background:#eff4f2;border-radius:999px;padding:5px 9px;font-size:10px;color:#71817d;font-weight:650}
.vv-signal{display:flex;gap:10px;align-items:flex-start;border-radius:11px;padding:10px 12px;margin:7px 0;font-size:13px;line-height:1.45}
.vv-signal span{font-weight:800;min-width:15px;text-align:center}
.vv-red{color:#8e3337;background:#fff1f0;border:1px solid #f8dedc}
.vv-green{color:#24634d;background:#eff8f2;border:1px solid #dceddf}
.vv-neutral{color:#657671;background:#f6f8f7;border:1px solid #e9eeec}
.vv-caution{margin-top:18px;padding:14px 15px;background:#f7f9f8;border-radius:12px;color:#5e716c;font-size:12px;line-height:1.55}
.vv-caution strong{color:#27443e}
.vv-privacy{font-size:11px!important;color:#85948f!important;line-height:1.5!important;margin-top:9px!important}
.st-key-input_panel{border:1px solid #e4ece9;border-radius:24px;background:#fff;padding:24px 26px;box-shadow:0 16px 38px rgba(22,58,53,.05)}
.st-key-result_panel{padding-top:1px}
@media(max-width:640px){.vv-brand-note{display:none}.st-key-input_panel{padding:18px}}
</style>
<header class="vv-brandbar">
  <div class="vv-brand"><span class="vv-brand-icon">🛡</span>VacanSee</div>
  <div class="vv-brand-note">JOB OFFER CHECK</div>
</header>
<section class="vv-hero">
  <span class="vv-kicker">A smarter pause before you apply</span>
  <h1>Is this job offer<br>worth trusting?</h1>
  <p>Check a job link or document for warning signs, then see what the analysis found and what you should verify next.</p>
  <div class="vv-inline-trust"><span><b>✓</b> URL, PDF or pasted text</span><span><b>✓</b> Clear signals, not a black box</span><span><b>✓</b> Human review always matters</span></div>
</section>
""")

left, right = st.columns([1.12, 0.88], gap="large", vertical_alignment="top")
with left:
    with st.container(border=True, key="input_panel"):
        st.markdown("<div class='vv-input-title'>Check a job posting</div><div class='vv-muted'>Choose how you want to share the listing.</div>", unsafe_allow_html=True)
        input_mode = st.segmented_control(
            "Choose an input type",
            ["Job URL", "Upload PDF", "Paste text"],
            default="Job URL",
            key="input_mode",
        )
        with st.form("analysis_form", border=False):
            title = ""
            company = ""
            url = ""
            upload = None
            if input_mode == "Job URL":
                url = st.text_input("Job listing URL", placeholder="https://company.com/careers/role", help="Use the public HTTPS link to the specific job posting.")
                st.markdown("<div class='vv-upload-note'>We’ll try to read the public page. If the job board blocks access, paste the visible job details instead.</div>", unsafe_allow_html=True)
            elif input_mode == "Upload PDF":
                upload = st.file_uploader("Upload a job advertisement", type=["pdf"], help="Text-searchable PDF, up to 12 MB and 60 pages.", key="job_pdf")
                st.markdown("<div class='vv-upload-note'>PDFs are analyzed in this local app session. Scanned image-only PDFs need OCR before they can be read.</div>", unsafe_allow_html=True)
            else:
                title = st.text_input("Job title", placeholder="e.g. Customer support associate")
                company = st.text_input("Company name", placeholder="Optional; helps interpret the listing")
                st.text_area("Job advertisement", height=190, placeholder="Paste the full job description, recruiter message, or offer details here…", key="job_description")
            submitted = st.form_submit_button("Analyze this job", type="primary", icon=":material/search:", width="stretch")
        st.markdown("<p class='vv-privacy'>Your submission is analyzed by this local prototype. URL analysis makes a request to the public page you provide.</p>", unsafe_allow_html=True)

if submitted:
    try:
        with st.spinner("Reviewing the posting and checking for warning signals…"):
            if input_mode == "Job URL":
                if not url.strip():
                    raise ValueError("Paste the job listing URL first.")
                page = fetch_public_job_page(url)
                result = assess(page["title"], page["company"], page["description"], "Public URL", page["url"])
            elif input_mode == "Upload PDF":
                if upload is None:
                    raise ValueError("Choose a PDF file first.")
                text, page_count = extract_pdf(upload)
                result = assess("Job advertisement from PDF", "", text, f"PDF · {page_count} pages")
                result["pages"] = page_count
            else:
                text = st.session_state.get("job_description", "")
                if not text.strip():
                    raise ValueError("Paste the job details first.")
                result = assess(title.strip(), company.strip(), text.strip(), "Pasted text")
            st.session_state["analysis_result"] = result
            st.session_state.pop("analysis_error", None)
    except Exception as exc:
        st.session_state["analysis_error"] = str(exc)

with right:
    result = st.session_state.get("analysis_result")
    with st.container(key="result_panel"):
        render_score_card(result)

if st.session_state.get("analysis_error"):
    error_message = st.session_state.pop("analysis_error")
    if error_message.startswith((
        "This site declined automated access",
        "This link is a job search/results page",
    )):
        st.warning(error_message, icon=":material/block:")
        paste_col, pdf_col = st.columns(2)
        with paste_col:
            st.button(
                "Paste job details instead",
                type="primary",
                width="stretch",
                on_click=switch_input_mode,
                args=("Paste text",),
            )
        with pdf_col:
            st.button(
                "Upload a PDF instead",
                width="stretch",
                on_click=switch_input_mode,
                args=("Upload PDF",),
            )
    else:
        st.error(error_message, icon=":material/error:")

if result:
    st.space("large")
    detail_left, detail_right = st.columns([1.12, 0.88], gap="large", vertical_alignment="top")
    with detail_left:
        with st.container(border=True):
            st.markdown("### What we found")
            show_analysis_details(result)
    with detail_right:
        with st.container(border=True):
            st.markdown("### How to read this result")
            st.write("The number is a **review-priority score**, not the model’s accuracy and not a calibrated chance that the job is fake. It combines how unusual the posting looks against the supplied reference data with a small set of transparent warning rules.")
            st.write("A low score means fewer warning patterns were detected. It does **not** verify the employer or prove the offer is genuine.")
            st.info("Model accuracy has not been measured because the supplied project data contains no independently verified fake/legitimate labels.", icon=":material/info:")
            if result.get("url"):
                st.link_button("Open original listing", result["url"], icon=":material/open_in_new:")

with st.expander("Browse current job listings"):
    st.caption("Current roles from Arbeitnow. Listings may be Europe-focused; each opens at its source.")
    if st.button("Fetch current listings", icon=":material/refresh:", key="fetch_live"):
        st.session_state["show_live_jobs"] = True
    if st.session_state.get("show_live_jobs"):
        try:
            from verivault import fetch_live_jobs
            live, status = fetch_live_jobs(pages=1)
            st.caption(status)
            st.dataframe(
                live[["title", "company", "location", "url"]].head(100),
                width="stretch",
                hide_index=True,
                column_config={"url": st.column_config.LinkColumn("Original listing", display_text="Open")},
            )
        except Exception as exc:
            st.warning(f"Live listings are unavailable right now: {exc}")

with st.expander("How VacanSee works and what it can verify"):
    st.write("VacanSee uses an unsupervised Isolation Forest as a novelty screen, plus simple text rules for explicit warning cues. The supplied 15,886 postings have no verified fraud labels; the separate 500-row suspicion-score sample has no documented rubric. The earlier notebook created proxy labels from metadata, which cannot establish real-world accuracy.")
    st.markdown("**Use this as a second look, not a verdict.** Check the role on the employer’s own careers website, avoid upfront fees, and delay sharing bank or identity documents until you have independently verified the employer.")
    st.markdown("Safety guidance: [FTC job scam advice](https://consumer.ftc.gov/consumer-alerts/2023/05/scammers-are-hijacking-job-ads-heres-how-spot-fakes) · [BBB employment scam guidance](https://www.bbb.org/scams/employment)")
    st.caption("Live job feed attribution: [Arbeitnow](https://www.arbeitnow.com/). Its public feed asks users to link back and is refreshed by the source periodically.")

st.divider()
st.caption("VacanSee research prototype · Human review required · Never use this score for hiring decisions")
