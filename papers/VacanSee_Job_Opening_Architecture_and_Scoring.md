# VacanSee Job Opening Checker — Architecture and Scoring Handoff

**Prepared:** 3 December 2026
**Purpose:** A project-grounded architecture, scoring, and evidence brief for creating a presentation from the current job-opening checker.

> **Project scope:** The current dashboard checks job-opening announcements for source corroboration and common scam requests. It does not independently prove that arbitrary news is true or false. The inherited FAKE/REAL news classifier is retained as a supporting wording signal.

## Relationship to the printed manuscript

The supplied ISRDO manuscript describes an earlier, broader prototype with three paths: job-posting novelty triage, a general-news article classifier, and a Wikipedia-based claim verifier. The current dashboard has a narrower product flow centered on job openings. It uses the existing general-news classifier as an add-on, plus web-source matching and explicit job-scam warning rules. The prior paper’s 60% novelty plus 40% heuristic formula and its Isolation Forest are **not** the current dashboard’s result formula.

Use this addendum for slides about the current system. Keep the printed manuscript as its own historical snapshot unless the authors intentionally revise and reprint it.

## 1. What the system answers

The system helps a reviewer ask:

1. Does the announcement page show the entered employer and job title?
2. Does a supplied employer careers page show a matching role and employer?
3. Is the announcement on the same or related host, linked from the careers page, or matched through structured JobPosting data?
4. Does the announcement text contain a high-risk request such as payment, credentials, equipment purchase, or early identity data?
5. What FAKE/REAL-like wording signal does the inherited article classifier produce?

The system returns an evidence-based review status. It does **not** calculate a calibrated percentage chance that a job is fraudulent.

## 2. Current architecture

![Current job-opening checker architecture](figures/job_opening_checker_architecture.png)

**Figure 1.** Current dashboard flow. The news classifier contributes a separate text-pattern signal; source evidence and warning rules drive the job-opening review status.

### Processing stages

| Stage | What happens | Main code |
|---|---|---|
| Input | Accept pasted job details, an optional public job URL, an employer careers URL, and optionally a text-searchable PDF. | `app.py` |
| Page retrieval | Validate and try public HTTPS directly. If blocked or under 1,000 extracted characters, try Firecrawl MCP when its server-side key is configured. | `app.py`, `job_verifier.py`, `firecrawl_integration.py` |
| Extraction | Parse title, visible page text, links, canonical URL, and JSON-LD JobPosting title/employer/expiry fields. | `job_verifier.py` |
| Source comparison | Compare entered employer/title against the announcement and careers page; inspect same/subdomain relationship, direct careers link, structured posting, and expiry. | `job_verifier.py` |
| Scam-warning rules | Search announcement text for five categories of risky requests. | `job_verifier.py` |
| Existing model | Run the saved SGD text classifier on up to 80,000 characters; return predicted class and FAKE-class score. | `app.py`, `news_artifacts/news_text_model.joblib` |
| Assessment and evidence | Apply status priority and render status, matching evidence, warnings, retrieval notes, and source links. | `app.py` |

### Architecture diagram source

```mermaid
flowchart LR
  A[Paste text / job URL / searchable PDF] --> B[Public HTTPS validation]
  B --> C[Direct fetch]
  C -->|blocked or under 1000 chars| D[Firecrawl MCP fallback]
  C --> E[Extract text, links, canonical URL, JSON-LD]
  D --> E
  E --> F[Compare employer and job title]
  G[Employer careers URL] --> H[Fetch and extract careers evidence]
  H --> F
  F --> I[Host/link relationship + JobPosting expiry]
  A --> J[Five scam-warning rule groups]
  A --> K[Existing general-news SGD classifier]
  I --> L[Rule-priority assessment]
  J --> L
  K --> M[Separate FAKE/REAL-like text signal]
  L --> N[Status + evidence + source links]
  M --> N
```

## 3. How the current result is determined

The app uses a **priority-based assessment**, not a weighted score:

1. **Any warning rule matches** → `Suspicious signals found`; the top message is “High risk: scam requests found”.
2. **Otherwise, source title or employer conflicts with supplied values** → `Source details conflict`.
3. **Otherwise, the employer page corroborates the opening** → `Corroborated on the supplied employer page`.
4. **Otherwise** → `Not verified yet`.

A FAKE-like classifier label can change the explanatory wording—for example, an unverified posting may be described as having wording flagged by the model. It cannot override a warning rule, resolve a source conflict, or establish that the job is fake. A REAL-like label cannot prove authenticity.

### Rule groups

| Rule group | Example pattern searched by the code | Output explanation |
|---|---|---|
| Upfront fee/payment | Application, registration, processing, training, interview, or security fee/charge/payment; “pay a fee/deposit/charge”; upfront payment/deposit | Announcement asks for an upfront fee or payment |
| Credentials | One-time password, OTP, bank password, online banking password, card PIN, CVV | Announcement asks for a password, OTP, PIN, or card security code |
| Equipment or cash-equivalent purchase | Buy/purchase/pay for equipment, laptop, gift card, crypto/cryptocurrency within the configured text window | Announcement asks for payment for equipment or a cash-equivalent item |
| Personal messaging | WhatsApp or Telegram near job, hiring, recruiting, interview, apply, salary, or offer terms | Announcement directs job communication to a personal messaging account |
| Early sensitive details | Request for passport, national ID, bank account, credit card, or Social Security number before an interview/verified process | Announcement requests sensitive identity or financial details early |

These are phrase-pattern rules, not a trained job-scam model. A rule match is a reason to review carefully; the program does not make a legal or definitive fraud finding.

### Source matching thresholds and parameters

| Parameter | Implemented value | Meaning |
|---|---:|---|
| Page fetch timeout | 5 seconds connect, 18 seconds read | Direct HTTP request timeout |
| Direct-page size cap | 5,000,000 bytes (5 MB) | Rejects larger response bodies |
| Redirect limit | Up to 5 sequential request attempts | Revalidates each redirect target; rejects excess redirects |
| Firecrawl trigger | Fewer than 1,000 characters of direct page text, or direct-fetch exception | Tries Firecrawl fallback if server-side API key is configured |
| Firecrawl output cap | 50,000 characters | Limits returned Markdown text |
| Pasted/PDF article minimum | 40 characters | Requires enough announcement text before analysis |
| PDF limits | 12 MB, 60 pages, 50,000 extracted characters | Text-searchable PDFs only; encrypted or nearly text-empty PDFs are rejected |
| Model input cap | 80,000 characters | Applied before `predict_proba` |
| Employer phrase match | At least 75% of normalized employer tokens | Tokens shorter than 3 characters are omitted |
| Job title match | Exact normalized phrase, or at least 80% of title tokens | Approximate token path requires at least 2 tokens; title must be at least 5 normalized characters |
| Same-site relationship | Exact host or one host a subdomain of the other | Code accepts either parent/subdomain direction |
| Direct careers-link match | Exact hostname and normalized path | Careers page must link to the source URL path |
| Expiration | JSON-LD `validThrough` earlier than current UTC | Used only when structured JobPosting dates are parseable |

**Important implementation detail:** A structured careers-page JobPosting match can satisfy the role, employer, and source relationship checks. The user must still make sure the supplied careers URL really belongs to the employer’s corporate site.

## 4. What the classifier score means

The saved college model is an SGD classifier trained on the general RealFakeNews article corpus. It is run on the submitted announcement text, or fetched announcement-page text when pasted text is too short. It returns:

- **Predicted label:** whichever of FAKE or REAL has the larger model output score; the interface describes this as “FAKE-like wording” or “REAL-like wording”.
- **FAKE-class score:** the model’s `predict_proba` score for the FAKE class, displayed as a percentage.

That score is **not** a calibrated probability that a job opening is fake. The training corpus contains general news articles, not labeled job listings or recruiting fraud cases.

### Training and saved reference evaluation

| Item | Project value |
|---|---:|
| Dataset-card rows | 108,032 |
| Usable unique rows after cleaning/deduplication | 99,926 |
| Train / test split | 79,940 / 19,986 (stratified 80/20) |
| Text cap during training | 6,000 characters per article |
| Duplicate handling | Normalized exact-text SHA-256 deduplication |
| TF-IDF | Word unigrams and bigrams; minimum document frequency 2; maximum 20,000 features; English stop words; Unicode accent stripping; sublinear term frequency |
| Classifier | SGDClassifier with logistic loss, max_iter=3, tol=0.001, balanced class weights, alpha=0.00001, random_state=42 |
| Saved holdout accuracy | 95.01% |
| Saved holdout macro-F1 | 0.949 |
| FAKE precision / recall / F1 | 0.965 / 0.916 / 0.940 |
| REAL precision / recall / F1 | 0.940 / 0.975 / 0.957 |
| Confusion matrix (actual rows, predicted columns; FAKE, REAL) | `[[7820, 715], [282, 11169]]` |

These figures measure agreement with dataset-provided article labels on a random held-out split. They do not measure job-fraud accuracy, real-time truth detection, source verification accuracy, or generalization to new publishers. The dataset lacks publisher IDs for source-held-out evaluation.

## 5. Result labels, evidence, and user interpretation

| Dashboard result | What it means | What it does not mean |
|---|---|---|
| Suspicious signals found | At least one configured scam-warning phrase was detected | A confirmed legal fraud verdict |
| Source details conflict | Entered title/employer did not match the readable announcement source | Proof the employer or site is fraudulent |
| Corroborated on supplied employer page | Role/employer and source relationship met implemented checks on user-supplied pages | Independent proof the supplied careers page is genuine |
| Not verified yet | Available page evidence was insufficient or unavailable | Proof the opening is fake |
| FAKE-like / REAL-like wording | General-news model’s predicted wording class and class score | Truth probability or job-legitimacy score |

The interface presents evidence labels, fetch errors/fallback notes, warning reasons, and source links. A blocked, dynamic, sparse, or recently updated page can prevent corroboration. A failed fetch is an access limitation, not a fraud signal.

## 6. Dashboard screenshot

The current dashboard was opened and visually confirmed at **http://127.0.0.1:8502/**. It shows the “Job opening fraud check” title, combined model/source-check guidance, “Firecrawl MCP: configured”, and the job-announcement input form.

**Screenshot status:** The live dashboard capture is visible in the accompanying chat. The browser session did not permit saving that capture as a project image file, so this Word and Markdown handoff do not embed a persisted screenshot file. For the PPT, capture the visible local dashboard with Windows Snipping Tool while the app is open. Do not use any secret/config screen in the capture.

## 7. Current limitations to show honestly

- There is no labeled job-scam evaluation dataset in the project, so do not report job detector accuracy, precision, recall, or a calibrated scam probability.
- A verified employer career page is stronger evidence of an opening than a REAL-like news label, but a supplied URL still needs manual confirmation against the employer’s real corporate site.
- Text matching can miss aliases, abbreviations, localization, and dynamic page content; it can also match irrelevant text.
- Warning phrase rules can miss new scam language and can flag benign contextual language. Manual review is needed.
- Firecrawl fallback improves extraction on some pages, but cannot guarantee access to every website or page.
- Keep the original general-news model and its saved metrics as college-project context; describe its output as an auxiliary text signal in the job checker.
- The current app code, not older VacanSee Isolation Forest notes, controls how today’s dashboard verdict is formed.

## 8. Suggested presentation flow for another AI

Create a 10-slide technical college-project presentation using the current job-only scope:

1. **Title and objective** — job-opening fraud-risk triage and source corroboration.
2. **Problem** — fake job ads can request money, credentials, or early identity data; third-party listings may be hard to verify.
3. **System boundary** — what the tool checks, and the distinction between “not verified” and “fake”.
4. **Architecture** — redraw Figure 1 as the main system diagram.
5. **Input and retrieval** — pasted text, HTTPS URL, searchable PDF, direct fetch, Firecrawl fallback.
6. **Source checks** — employer/title matching, career-page relationship, structured JobPosting and expiry.
7. **Warning rules** — five categories and example warning phrases.
8. **Inherited ML model** — TF-IDF + SGD, FAKE-class score; explicitly call it a general-news wording signal.
9. **Scoring and evaluation** — show decision priority; show 95.01% and 0.949 as general-news random-holdout metrics only; state there is no measured job-fraud accuracy.
10. **Limitations, demo, and next steps** — capture the live dashboard, show evidence links, propose a labeled job dataset and independent evaluation.

**Slide accuracy rules:** Do not say the system “proves” a job is genuine or fake. Do not call the FAKE-class score a fraud probability. Do not copy the old 60/40 Isolation Forest formula into slides about the current dashboard. Do not claim every website can be read.

## 9. Project sources checked

- `app.py` — dashboard, retrieval fallback, inherited model inference, assessment priority, user-facing caveats.
- `job_verifier.py` — page extraction, source/careers comparison, matching thresholds, structured posting expiry, five warning rules.
- `firecrawl_integration.py` — app-side Firecrawl MCP client and output cap.
- `train_news_model.py` — classifier features, training configuration, stratified split, and saved evaluation.
- `news_artifacts/metrics.json` — recorded holdout metrics and confusion matrix.
- `PROJECT_DIARY_NOTES.md` — prior project diary account.
- `RESEARCH_PAPER_PROJECT_NOTES.md` — research history and distinction between prototype components.
- `papers/VacanSee_NewsLens_ISRDO_Manuscript.docx` — supplied printed-manuscript reference and earlier system description.
