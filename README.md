# VacanSee

VacanSee is a research prototype for **job-posting risk triage**. It combines an unsupervised machine-learning novelty model trained on the supplied job corpus with transparent text cues, and can analyze current listings from the public Arbeitnow job-board API.

## Run it

From this folder with Python 3.10 or newer:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run D:\Varyvault\app.py
```

The first analysis reads `job_postings (1).csv`, enriches it from the supplied company/skills/benefits tables, and fits the reference model on a deterministic sample of up to 8,000 postings. This can take a minute or two on a laptop. Streamlit caches the fitted model for the session. The main screen accepts a public HTTPS job URL, a text-searchable PDF, or pasted job details. URL fetches are size-limited and reject private-network destinations. PDFs are limited to 12 MB and 60 pages; scanned image-only PDFs need OCR before upload.

The app accepts either the supplied `job_postings (1).csv` filename or a normalized `job_postings.csv`. No supplied files are renamed or overwritten.

## Data files and privacy

The source CSV datasets and the dataset-trained `news_artifacts/news_text_model.joblib` are kept local and are not included in this repository. Several CSVs contain email-like text, and the job-corpus files do not document provenance or a redistribution license. Review their source and remove contact details before sharing them. VacanSee requires a local `job_postings (1).csv` (or `job_postings.csv`) to build its reference model; other job-corpus tables are optional enrichments. NewsLens training requires a local `news_data/RealFakeNews.csv`. The downloaded Hugging Face cache and rendered QA previews are also excluded.

## What the score means

The Isolation Forest models which postings are unusual relative to a deterministic sample from the supplied corpus. TF-IDF text is reduced with Truncated SVD and combined with simple posting and company metadata. A separate, readable rule layer looks for explicit cues such as requests for upfront fees, guaranteed earnings, or off-platform messaging. The combined **review priority** is not a calibrated probability and does not establish that a job is fake. Review the original listing and verify the employer through its official site.

The project data has no verified fraud target. `label_candidates_sample (1).csv` has 500 rows and a `suspicion_score` column with values 1–3, but its meaning and annotation process are undocumented. VacanSee does not use those values as ground truth. The original `verivault_final.py` synthesizes fraud labels from missing metadata, then evaluates against the generated labels. That can measure agreement with its own labeling rules, not real-world fraud detection.

### Supplied data inventory

| File | Rows | Use in prototype |
|---|---:|---|
| `job_postings (1).csv` | 254,305 | Text and posting metadata reference corpus |
| `companies (1).csv` | 6,063 | Company name and size enrichment |
| `employee_counts (1).csv` | 15,907 | Latest available employee-count feature |
| `company_specialities (1).csv` | 128,355 | Company specialty count feature |
| `job_skills (1).csv` | 27,899 | Skill-count feature |
| `job_skills (2).csv` | 27,899 | Byte-identical duplicate of the first skills file; not loaded twice |
| `benefits (1).csv` | 13,761 | Benefit-count feature |
| `job_industries (1).csv` | 21,993 | Available for future stratified analysis |
| `label_candidates_sample (1).csv` | 500 | Unverified suspicion scores; excluded from model training |

The files do not include a dataset card, collection dates, provenance, or license. Establish those before redistributing the data or submitting a paper.

See [RESEARCH_PLAN.md](RESEARCH_PLAN.md) for a defensible paper plan and label collection protocol.

## Separate news research prototype

NewsLens is a separate experimental text classifier; it does not use VacanSee's job data or alter the job-checking model. A public English news dataset is stored in `news_data/` with its source record and license notes. Its card reports 108,032 labeled rows and a CC BY-NC-SA 4.0 license for noncommercial research/education; verify underlying content rights and license obligations before redistribution or other use.

Train the model in this folder (first training can take several minutes):

```powershell
.\.venv\Scripts\python.exe train_news_model.py
.\.venv\Scripts\python.exe -m streamlit run news_app.py
```

NewsLens accepts pasted text, text-searchable PDFs, and public article URLs. URL fetching is optional and respects access denials; paste visible article text when a publisher blocks automated access. The app reports the model's FAKE-class score, not a claim's probability of being false. `news_artifacts/metrics.json` records a random article-level holdout after exact normalized-text deduplication. The dataset has no source IDs, so the metric is not source-held-out evidence and must not be presented as verified real-world accuracy. See `news_data/DATASET_CARD_SOURCE.md` for attribution and licensing notes.

To enable the separate evidence-aware claim checker, install its optional runtime once:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-verifier.txt
```

The first claim check downloads about 1.1 GB of open model weights into `news_artifacts/hf_cache/`. It retrieves candidate passages from Wikipedia and shows the evidence links. This is a claim-level research aid, not a verdict on an entire news article. Its MIT model and FEVER source are documented in `news_data/VERIFIER_MODEL.md`. VacanSee remains available through `app.py` for job-posting risk triage.

## Data source and limitations

The optional live listing expander uses `https://www.arbeitnow.com/api/job-board-api`, a public paginated endpoint; no API key is required. The response says its feed is updated hourly and asks for attribution/linking. The source is Europe-focused, coverage and uptime are outside this prototype's control, and API access/terms can change. This demo fetches one page per refresh and links each result to its original listing.

Live data is analyzed in memory and is not appended to the supplied CSVs. The local corpus also does not represent a verified-clean reference set, so the novelty score is sensitive to its geography, occupations, age, and source composition. Web/API availability is required for the live tab, but not for local or pasted-text analysis.

## Files

- `app.py` — Streamlit interface and PDF extraction.
- `verivault.py` — data normalization, feature extraction, training, scoring, and API client.
- `.streamlit/config.toml` — white VacanSee theme and red/amber/green result palette.
- `requirements.txt` — runtime dependencies.
- `RESEARCH_PLAN.md` — research question, evaluation design, and annotation guidance.
