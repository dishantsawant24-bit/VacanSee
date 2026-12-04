# Job opening fraud news checker

This college project combines the existing trained fake/real news text classifier with source verification for job-opening announcements. The classifier supplies a machine-learning wording signal; the source checker compares the named employer and role with the supplied careers page; a rule layer flags requests commonly used in job scams.

## Run the dashboard

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Paste the announcement or provide its public HTTPS URL. Enter the employer, job title, and a careers-page URL found from the employer's known corporate site. The app checks the source page and employer page, shows evidence and direct links, runs the existing text classifier on the announcement text, and reports scam-warning phrases.

## Firecrawl MCP page-retrieval fallback

The app first tries its existing bounded direct HTTPS fetch. If a page blocks that request or returns very little text, the app can call the official [Firecrawl MCP server](https://github.com/firecrawl/firecrawl-mcp-server) from the Streamlit backend and use its `firecrawl_scrape` tool. This connection is part of the app runtime; it does not depend on Codex MCP settings. Firecrawl receives the submitted public URL. It can retrieve some pages that need browser rendering, but it cannot guarantee access to every site or override login, CAPTCHA, or site restrictions.

Install the app dependencies, then configure a Firecrawl API key in the project-local `.streamlit/secrets.toml` (this file is ignored by Git):

```toml
FIRECRAWL_API_KEY = "REPLACE_WITH_YOUR_FIRECRAWL_API_KEY"
```

Alternatively, set the `FIRECRAWL_API_KEY` environment variable for the Streamlit process. Never commit the real key. Firecrawl's hosted keyless MCP endpoint may be rate-limited or may reject a scrape, so configure a key for reliable use. If Firecrawl is not configured or its request fails, the app keeps any direct page content it obtained and reports the access limitation; it does not treat a blocked page as proof of fraud.

## How the combined result works

- The **SGD news text classifier** is loaded from `news_artifacts/news_text_model.joblib` and run on each submitted announcement. It shows the predicted FAKE/REAL text label and the FAKE-class score.
- The **source check** compares the entered role and employer with fetched source/careers pages, same-site or direct-link evidence, and structured JobPosting data when available.
- The **warning rules** look for requests such as upfront fees, passwords/OTPs, equipment payments, and personal messaging.
- The combined assessment explains when those signals agree or conflict. A matching employer listing is stronger evidence about whether an opening exists; the text model is an additional signal about wording.

The classifier was trained on general RealFakeNews articles, not a job-scam dataset. Its random article holdout was 95.0% accurate with a 0.949 macro F1, but these dataset-label metrics are **not job-fraud accuracy**. The app labels its output as a text-pattern signal, not a probability that a job is fake or genuine. Source pages can block automated access, and a user-supplied careers URL still needs to be checked against the employer's real corporate website.

## Train or restore the college model

The training script and dataset remain part of the project:

```powershell
.\.venv\Scripts\python.exe train_news_model.py
```

Training reads `news_data/RealFakeNews.csv` and writes the model and holdout metrics to `news_artifacts/`. The dataset is large and is kept local. The trained model file is ignored by Git; a fresh checkout needs the local dataset and must run the training script before the classifier can run.

## Project files

- `app.py` — combined job-opening checker dashboard.
- `job_verifier.py` — page fetching, source matching, and scam-warning checks.
- `train_news_model.py` — original college-model training workflow.
- `news_artifacts/metrics.json` — existing classifier evaluation used in the dashboard's model details.
- `news_artifacts/model_comparison/` — previously generated model-comparison charts and metrics; not used for inference.
- `news_app.py` — compatibility launcher for the combined dashboard.
- Older job-posting novelty-model scripts and datasets remain as legacy research files; they are not used for the dashboard's verdict.
- `PROJECT_DIARY_NOTES.md` — past-tense project summary and explanation of the combined workflow.

Page contents are checked in memory and are not written to project files.
