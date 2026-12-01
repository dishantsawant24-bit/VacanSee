# Research paper preparation notes for VacanSee and NewsLens

This document records the current project architecture, data, methods, saved results, and the additional evidence needed to prepare a defensible research paper. It is based on the code and project records currently in `D:\Varyvault`. It is a technical handoff, not a claim that the prototype has been independently validated.

## 1. Project at a glance

The folder contains two local Streamlit applications and three independent analysis paths:

1. **VacanSee**: job-posting risk triage using unsupervised novelty detection plus transparent warning rules.
2. **NewsLens article classifier**: text-pattern classification into dataset-provided `FAKE` and `REAL` classes.
3. **NewsLens claim verifier**: retrieval of candidate Wikipedia evidence followed by a separate evidence-conditioned classifier that returns Supported, Refuted, or Uncertain.

These paths use different data and answer different questions. Their scores must not be combined or described as one universal truth/fraud detector.

```mermaid
flowchart LR
  subgraph V[VacanSee: job risk triage]
    V1[URL / PDF / pasted text / live feed] --> V2[Normalize job fields]
    V2 --> V3[TF-IDF + SVD text features]
    V2 --> V4[Structural and company features]
    V3 --> V5[Isolation Forest novelty percentile]
    V4 --> V5
    V2 --> V6[Transparent warning rules]
    V5 --> V7[60% novelty + 40% rule signal]
    V6 --> V7
    V7 --> V8[Review-priority score and reasons]
  end
  subgraph N[NewsLens: article classification]
    N1[URL / PDF / pasted article] --> N2[Text normalization]
    N2 --> N3[TF-IDF word n-grams + SGD logistic-loss classifier]
    N3 --> N4[FAKE / REAL label and FAKE-class score]
  end
  subgraph C[NewsLens: claim verification]
    C1[Claim text] --> C2[English Wikipedia retrieval]
    C2 --> C3[Rank candidate evidence sentences]
    C1 --> C4[XLM-RoBERTa verifier with claim + evidence]
    C3 --> C4
    C4 --> C5[Supported / Refuted / Uncertain + evidence links]
  end
```

## 2. Folder and file map

| Path, relative to `D:\Varyvault` | Purpose |
|---|---|
| `app.py` | VacanSee Streamlit UI: URL, PDF, and pasted-text entry; result cards; explanations; live-listing view. |
| `verivault.py` | Job normalization, CSV loading/enrichment, feature construction, Isolation Forest fitting/scoring, warning rules, live API client, public URL extraction. |
| `news_app.py` | NewsLens UI: article text/URL/PDF classifier and separate optional claim-verification mode. |
| `train_news_model.py` | Reproducible training and random-holdout evaluation for the article classifier. |
| `news_artifacts/news_text_model.joblib` | Saved fitted article-classification pipeline. |
| `news_artifacts/metrics.json` | Saved holdout metrics, split sizes, label counts, confusion matrix, and caveat. |
| `claim_verifier.py` | Model loader, Wikipedia evidence retrieval/ranking, claim/evidence inference. |
| `requirements.txt` | Main application dependencies. |
| `requirements-verifier.txt` | Optional transformer verifier dependencies. |
| `.streamlit/config.toml` | Streamlit theme and app configuration. |
| `.venv/` | Project-local Python environment; machine-specific and should not be committed or included in a research archive. |
| `news_artifacts/hf_cache/` | Locally cached verifier model files; large, reproducible from the documented model source/revision, and subject to model license. |
| `.gitignore` | Project ignore rules. |
| `README.md` | Run instructions, data inventory, product behavior, and caveats. |
| `RESEARCH_PLAN.md` | VacanSee research question, labeling plan, and job-model evaluation plan. |
| `news_data/RealFakeNews.csv` | Downloaded article corpus used for NewsLens classifier training. |
| `news_data/DATASET_CARD_SOURCE.md` | Dataset attribution, license notes, reported schema and restrictions. |
| `news_data/VERIFIER_MODEL.md` | Claim-verifier attribution, revision, license, and limitations. |
| `job_postings (1).csv` | Supplied job-posting reference corpus. |
| `companies (1).csv`, `employee_counts (1).csv` | Company metadata used for feature enrichment. |
| `company_specialities (1).csv`, `job_skills (1).csv`, `benefits (1).csv` | Supplementary job/company feature tables. |
| `job_industries (1).csv` | Available industry metadata for future analysis. |
| `job_skills (2).csv` | Duplicate of `job_skills (1).csv` per README; should not be counted or loaded twice. |
| `label_candidates_sample (1).csv` | 500 candidate records with undocumented `suspicion_score` values 1–3; not ground truth and not used for training. |
| `verivault.py`, `verivault_final.py` | Current job implementation and older/original implementation. The older file synthesizes proxy targets; its evaluation must not be reported as validated fraud detection. |
| `papers/VacanSee_NewsLens_ISRDO_Manuscript.docx` | ISRDO-formatted manuscript draft created from current project evidence. It still contains author/contribution/conflict fields to complete. |

### Data inventory caveat

`README.md` reports 254,305 rows for the supplied job-posting CSV, while `RESEARCH_PLAN.md` still says 15,886. This discrepancy must be resolved by counting the exact source CSV and updating both project documents before final submission. The README also lists 6,063 company rows; use direct source-file counts rather than copying counts from an older report. The supplied job data lack a dataset card, collection dates, provenance, and a license record in this folder.

### Running locally

From PowerShell, run commands from `D:\Varyvault`. Calling the environment's Python executable directly avoids needing to activate the environment (which can be blocked by PowerShell execution policy):

```powershell
.\.venv\Scripts\python.exe -m streamlit run .\app.py
```

VacanSee opens on Streamlit's default local port. To run NewsLens simultaneously, open a second PowerShell window and use a different port:

```powershell
cd D:\Varyvault
.\.venv\Scripts\python.exe -m streamlit run .\news_app.py --server.port 8502
```

The optional claim verifier requires the extra packages in `requirements-verifier.txt` and downloads roughly 1.1 GB of model weights on first use. The article-text and job-posting paths do not require that large checkpoint. See `README.md` for dependency and local run notes.

## 3. VacanSee: implementation and interpretation

### Inputs and runtime flow

- `app.py` accepts a public HTTPS job URL, a text-searchable PDF, or pasted listing details.
- Job PDFs are limited to 12 MB and 60 pages. Password-protected and scanned image-only PDFs are rejected unless OCR/text is supplied separately.
- URL retrieval in `verivault.py` checks that the URL is public HTTPS, rejects embedded credentials/private destinations, limits response size, parses readable page text, and returns access-denial/readability guidance. Publishers can block automated requests. The program does not bypass those controls.
- An optional public Arbeitnow job-board API feed can fetch current listings. It is an external live source whose availability, terms, geographic coverage, and listing mix can change; it is not the job training corpus.
- Inputs are normalized into a shared job record, scored against a locally fitted reference model, then displayed with signal explanations.

### Job feature/model details

`verivault.py` performs these operations:

1. Loads job postings and enriches them with available company, employee-count, skill, benefit, and specialty fields.
2. Builds concatenated text from title, description, and skills.
3. Applies word-level TF-IDF with `max_features=3000`, `ngram_range=(1, 2)`, `min_df=2`, `max_df=0.98`, and English stop words.
4. Reduces text features with Truncated SVD to at most 30 components.
5. Joins reduced text with numeric/structural features: title and description lengths, URL/email counts, punctuation and capitalization indicators, salary/company availability, company size, counts of skills/benefits/specialties, word count, and remote-work metadata. Numeric features are standardized.
6. Fits an Isolation Forest with 250 estimators and deterministic random state 42 on a deterministic sample of up to 8,000 reference rows.
7. Converts the detector score into a percentile against reference scores. Higher percentile means more unusual relative to this corpus.
8. Applies explicit warning rules for cues such as upfront fees, guaranteed earnings, and off-platform messaging.
9. Combines the empirical novelty percentile and rule signal as `0.6 * novelty + 0.4 * heuristic signal`, then labels the result by review-priority band.

### What the job score does and does not mean

- It is a **review-priority score**, not the model's accuracy and not a calibrated probability that a job is fraudulent.
- The reference postings are not known to be clean or representative. A legitimate but unusual job can score high; a common scam can score low.
- No independently verified fraud outcome labels exist in the supplied data. Therefore there is no defensible job-model accuracy, precision, recall, false-positive rate, or fraud-detection claim today.
- The 500 `suspicion_score` rows have undocumented meaning and annotation. They are excluded from model training and performance evaluation.
- The app currently includes stale display text referring to 15,886 postings (`app.py`, around the methodology copy) even though README reports 254,305. Correct that inconsistency after verifying the CSV row count.
- A past demonstration on a pasted Pune listing returned 28/100 with “fewer warning signals.” This is an illustrative single record, not proof the job was genuine or evidence of performance.
- Indeed URL retrieval produced an access-denial response. Paste-visible-text/PDF fallback is part of the supported workflow; universal URL extraction is neither guaranteed nor appropriate to claim.

## 4. NewsLens article classifier

### Dataset and rights

- Dataset: `fauxNeuz/RealFakeNews`, downloaded to `news_data/RealFakeNews.csv`.
- Dataset card reports 108,032 rows with `text` and `label`, English text, and `REAL`/`FAKE` classes.
- Card-declared license: CC BY-NC-SA 4.0, described as noncommercial research/education use. The card cautions about label quality/currentness and says the dataset is not for automated fact-checking.
- Source and conditions are recorded in `news_data/DATASET_CARD_SOURCE.md`.
- Before distributing raw data or conducting commercial work, review both the license conditions and the underlying article-text rights. A dataset-card license alone may not resolve rights in source articles.
- There are no source/publisher IDs in the downloaded CSV, preventing source-held-out evaluation with this file.

### Training procedure

`train_news_model.py` truncates each article to 6,000 characters, retains recognized REAL/FAKE labels, removes very short records, and removes exact duplicates using a normalized text hash. It performs a seeded stratified random 80/20 split with seed 42. The model pipeline uses:

- `TfidfVectorizer`: word unigrams and bigrams, `min_df=2`, `max_features=20_000`, English stop words.
- `SGDClassifier`: logistic loss, `max_iter=3`, class weights balanced, `alpha=1e-5`, `random_state=42`.
- Saved model: `news_artifacts/news_text_model.joblib`.
- Saved evaluation: `news_artifacts/metrics.json`.

### Saved evaluation results

The actual saved metrics record:

| Item | Saved value |
|---|---:|
| Dataset-card rows | 108,032 |
| Usable unique rows | 99,926 |
| Training rows | 79,940 |
| Test rows | 19,986 |
| Test FAKE support | 8,535 |
| Test REAL support | 11,451 |
| Accuracy | 0.9501151 (95.01%) |
| Macro-F1 | 0.9486739 (0.949) |
| FAKE precision / recall / F1 | 0.9652 / 0.9162 / 0.9401 |
| REAL precision / recall / F1 | 0.9398 / 0.9754 / 0.9573 |
| Confusion matrix (actual rows; predicted columns; order FAKE, REAL) | `[[7820, 715], [282, 11169]]` |

These are reproducible corpus-split metrics against dataset-provided labels. They do **not** establish truth, claim verification, publisher-independent generalization, current-event accuracy, or production performance. Deduplication only removes normalized exact matches; publisher/topic leakage and paraphrased near-duplicates may remain. The metrics JSON explicitly records these caveats.

### Inference and UI

`news_app.py` loads the saved model, accepts pasted text, a public article URL, or a text-searchable PDF, and shows a predicted class and FAKE-class score. URL fetching may be denied by publishers; the user can paste visible article text. The displayed class score is not a calibrated probability that the whole story is false. The optional claim-verifier mode is a distinct output path and is described below.

## 5. NewsLens evidence-assisted claim verifier

- Implementation: `claim_verifier.py`; UI: `news_app.py`.
- Checkpoint: `Ashg2099/xlm-roberta-factchecker`, model card declares MIT license and describes an XLM-RoBERTa model fine-tuned on FEVER evidence pairs.
- The model requires evidence at inference. The application searches English Wikipedia, extracts candidate passages, ranks them lexically using TF-IDF cosine similarity plus a title-token match contribution, and sends up to five passages with the claim.
- Output labels are TRUE/FALSE/UNCERTAIN, presented in the UI as Supported/Refuted/Uncertain, with retrieved source links and model class scores.
- Checkpoint revision and limitations are recorded in `news_data/VERIFIER_MODEL.md`. Model files are cached under `news_artifacts/hf_cache/`.
- Local smoke test: the Eiffel Tower/Paris claim returned Supported and the Eiffel Tower/Berlin claim returned Refuted, each with five evidence passages.
- These two selected checks show that retrieval, inference, and UI evidence display execute. They do not constitute a benchmark, calibration study, retrieval-recall estimate, or general accuracy proof. Wikipedia can be incomplete, stale, or unsuitable as the authoritative source for a claim.

## 6. Current evidence table

| Subsystem | What has been verified from artifacts | What has not been established |
|---|---|---|
| VacanSee job workflow | Source code has parsing, feature extraction, novelty scoring, heuristic reasons, URL/PDF/text paths, and a live public-feed path. A pasted listing has been demonstrated. | Fraud-detection performance, calibrated probability, representative coverage, fairness, or safety for automated employment decisions. |
| NewsLens article classifier | Saved model and metrics exist; 99,926 unique records; seeded stratified 80/20 split; accuracy and per-class metrics are stored. | Source/time generalization, truth verification, calibration, robustness to newer stories, or deployment validity. |
| Claim verifier | Model and dependencies were installed; evidence retrieval plus inference returned output on two known examples. | FEVER reproduction, realistic benchmark scores, evidence recall, robustness, or reliable assessment of contested/current claims. |
| Whole product | Local Python/Streamlit prototype with separate apps and input options. | User-study evidence, production readiness, universal job-board access, causal benefit, or performance across protected groups and languages. |

## 7. Recommended research questions and claims

### Defensible current framing

The strongest current paper is a **prototype/system and preliminary evaluation report**, not a validated detection study. A suitable research question is:

> How can a local human-in-the-loop prototype keep job-posting novelty triage, corpus-label article classification, and evidence-assisted claim verification distinct while exposing their evidence and limitations?

The only quantitative model result currently supported by a saved held-out run is the NewsLens article classifier's random-split evaluation. The job system can be reported as an unsupervised workflow with a score definition and one demonstration. The claim verifier can be reported as implemented and smoke-tested, with no performance estimate.

### Claims to avoid until new evaluation exists

- “The system detects fake news with 95% accuracy.”
- “The job checker is X% accurate” or “a score of X% means the job is fake.”
- “The claim verifier is proven accurate” based on two examples or the model card's own metrics.
- “Works with every job site/news website.”
- “Prevents fraud,” “proves truth,” “bias-free,” or “production-ready.”
- Any metric from the older `verivault_final.py` that evaluates synthetic labels derived from its own rules.

## 8. Data and experiments needed for a stronger paper

### Job-fraud study

1. Resolve exact row counts and document the source, collection date range, terms/license, geography, and missingness for every supplied CSV.
2. Do not infer scam truth from missing metadata or the current undocumented suspicion scores.
3. Define an annotation rubric for `verified_legitimate`, `verified_scam`, and `uncertain`. Require evidence notes, evidence confidence, source URL, retrieval time, and a retention policy.
4. Sample across score bands, job boards, dates, geography, industries, seniority, company sizes, and remote/on-site status. Two independent reviewers should label each record; a third reviewer adjudicates disagreements.
5. Report inter-rater agreement and label prevalence. Keep uncertain cases separate and report their share.
6. Create deduplicated employer/domain-grouped splits and a final temporal holdout. Prevent the same employer, repost, or near-duplicate ad from leaking across splits.
7. Compare rules-only, novelty-only, combined triage, and supervised baselines once enough verified labels exist. Evaluate precision, recall, F1, PR-AUC, confusion matrices, bootstrap confidence intervals, and top-k yield at a fixed human-review budget.
8. Report false-positive/false-negative examples, error rates by relevant strata, drift, and source/API coverage. Do not deploy decisions automatically.

Suggested annotation fields: `listing_id, source, url, retrieved_at, title, company, description_hash, label, confidence, evidence, reviewer_id, adjudicated`. Avoid publishing personal information or raw postings unless rights and research need allow it.

### News article-classifier study

1. Preserve the current random split as a baseline but add source-held-out and time-held-out tests using a dataset with publisher/source IDs and timestamps.
2. Audit label provenance, class definitions, class balance, duplicates, publisher distribution, time distribution, language, and rights.
3. Add near-duplicate detection and group story families so syndicated or paraphrased versions do not leak across splits.
4. Compare against majority-class, keyword/rule, and simpler TF-IDF baselines. Report per-class precision/recall/F1, macro-F1, PR-AUC, calibration, confidence intervals, and error categories.
5. Evaluate robustness on newer articles and domains not represented during training. Clearly separate predicting a corpus label from verifying an article's factual claims.
6. Verify license and underlying article rights before distributing data or trained artifacts.

### Claim-verifier study

1. Specify a benchmark such as FEVER and the exact split, retrieval corpus/version, preprocessing, and metrics.
2. Evaluate claim classification and evidence retrieval separately: label metrics plus evidence precision/recall or the benchmark's official evidence-aware score.
3. Include strong baselines, retrieval ablations, no-evidence controls, and errors where evidence is missing, stale, contradictory, or poorly ranked.
4. Test current claims with authoritative primary sources and report Wikipedia-only coverage as a study constraint.
5. Report uncertainty and avoid interpreting raw softmax class scores as calibrated confidence unless calibration is measured.

### User-facing evaluation

Conduct a small usability study to check whether people understand the difference between a risk-priority score, a dataset-label classifier score, and an evidence-conditioned claim verdict. Measure task completion and whether participants mistakenly interpret a low score or high class score as proof. Revise wording and visuals before any user study or public demo.

## 9. Reproducibility and provenance checklist

Before paper submission, archive or record:

- Python version, OS, package versions, exact commands, Git commit, and configuration.
- CSV file hashes, exact row counts, schemas, duplicate handling, source and date metadata, and license/terms.
- Random seeds, training and test record identifiers or reproducible split hashes, and all model parameters.
- Model artifact hashes and checkpoint revision identifiers.
- Raw evaluation JSON, confusion matrices, data exclusions, and scripts that regenerate the metrics.
- API endpoint, retrieval date, request limits, access-denial handling, and dataset version for live-source demonstrations.
- Ethics/privacy/retention decisions for job ads and article text.
- Public source repository and persistent archive/DOI only after rights and secrets have been checked. Do not publish private datasets, credentials, or restricted text.

## 10. ISRDO manuscript readiness

The current Word draft is `papers/VacanSee_NewsLens_ISRDO_Manuscript.docx`. ISRDO's official formatting page specifies DOC/DOCX, Times New Roman 12 pt, single spacing, one column, one-inch margins, line numbers, and page numbers. The draft follows that layout and contains abstract, keywords, introduction, related work, methods, results, discussion, conclusions, references, acknowledgments, code/data availability, sample availability, author contributions, and conflicts of interest.

It is **not ready to submit** until the following are completed:

- Replace author, affiliation, and corresponding-author placeholders.
- Complete each author's contributions and confirm conflicts-of-interest text.
- Resolve the job CSV row-count discrepancy and stale UI copy.
- Confirm project job-data provenance, licenses, and permissions; review the news corpus and underlying text rights.
- Deposit source code and eligible artifacts in a persistent public repository, then add a DOI if required by the journal.
- Confirm citations, formatting, journal scope, and submission instructions immediately before submission.
- Have all authors review the claims and take responsibility for the final manuscript. The current evidence supports a prototype report, not universal model accuracy.

## 11. Primary project and research references

- ISRDO, [Manuscript Template and Formatting](https://isrdo.org/more-information/for-author/manuscript-template-and-formatting).
- ISRDO, [Manuscript Preparation Guidelines](https://isrdo.org/more-information/for-author/manuscript-preparation-guidelines).
- fauxNeuz, [RealFakeNews dataset card](https://huggingface.co/datasets/fauxNeuz/RealFakeNews); local provenance note: `news_data/DATASET_CARD_SOURCE.md`.
- Ashg2099, [XLM-RoBERTa fact-checker model card](https://huggingface.co/Ashg2099/xlm-roberta-factchecker); local provenance note: `news_data/VERIFIER_MODEL.md`.
- Pérez-Rosas, Verónica, Bennett Kleinberg, Alexandra Lefevre, and Rada Mihalcea. 2018. “Automatic Detection of Fake News.” *Proceedings of COLING 2018*, 3391–3401. https://aclanthology.org/C18-1287/.
- Thorne, James, Andreas Vlachos, Oana Cocarascu, Christos Christodoulopoulos, and Arpit Mittal. 2018. “The Fact Extraction and VERification (FEVER) Shared Task.” *Proceedings of the First Workshop on Fact Extraction and VERification*, 1–9. https://doi.org/10.18653/v1/W18-5501.
- Vidros, Sokratis, Constantinos Kolias, Georgios Kambourakis, and Leman Akoglu. 2017. “Automatic Detection of Online Recruitment Frauds: Characteristics, Methods, and a Public Dataset.” *Future Internet* 9 (1): 6. https://doi.org/10.3390/fi9010006.
- Arbeitnow, [Public Job Board API](https://www.arbeitnow.com/api/job-board-api); see README for current project usage and coverage limits.

## 12. Key files to open first

1. `README.md` — application run instructions and current data/provenance notes.
2. `RESEARCH_PLAN.md` — job-posting study question and proposed labeling/evaluation protocol. Note its outdated job row count.
3. `news_artifacts/metrics.json` — authoritative saved NewsLens article-classifier metrics for the current model artifact.
4. `train_news_model.py` — how the news model and saved split were produced.
5. `verivault.py` — current VacanSee feature extraction, scoring, rules, live feed, and URL policy.
6. `claim_verifier.py` and `news_data/VERIFIER_MODEL.md` — retrieval/inference and model limitations.
7. `papers/VacanSee_NewsLens_ISRDO_Manuscript.docx` — current formatted manuscript draft.
