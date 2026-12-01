# VacanSee research plan

## Working title

**Human-in-the-Loop Risk Triage for Online Job Postings: An Unsupervised Baseline with Transparent Warning Signals**

## Research question

Can a novelty model over posting text and metadata, combined with explicit warning rules, help prioritize job advertisements for human review under a limited review budget?

This is a screening/prioritization question. It is not a claim that anomaly detection can identify all employment scams or determine intent.

## Current evidence and gap

The supplied `job_postings (1).csv` contains 15,886 records and descriptive job/company fields, but no independently verified fraud labels. The candidate sample has 500 postings and `suspicion_score` values 1–3 without a documented score rubric, adjudication protocol, or demonstrated relationship to scam status. The original notebook constructs a target from missing metadata and salary/description rules and later evaluates against that target. Its metrics therefore do not estimate accuracy against real scam labels. No supervised fraud benchmark or honest supervised evaluation is currently possible from these files alone.

## Prototype method

1. Normalize local and live postings to a shared record shape.
2. Represent title, description, and skills using TF-IDF; reduce text dimensions with Truncated SVD.
3. Combine text with basic structural features (length, links, email addresses, salary availability, company availability, and punctuation/capitalization indicators).
4. Fit an Isolation Forest on the supplied corpus and convert its score to an empirical reference novelty percentile.
5. Add a separate, inspectable set of warning rules. Display the combination as review priority and show the rule reasons.

The corpus is only a background distribution; it is not assumed to be clean. A novelty value is not a probability of fraud. Heuristics are explicit, incomplete, and should be revised using independently labeled evidence.

## Recommended labeling study

Build an annotation set by sampling across sources, time, geography, industry, seniority, remote/on-site status, and model/rule score bands. Capture immutable source URL, retrieval timestamp, and the relevant page text under a documented retention and licensing policy. Remove duplicates and near duplicates before splitting.

Suggested labels:

- `verified_legitimate`: listing is corroborated on an employer-controlled careers domain or by a credible source.
- `verified_scam`: concrete evidence supports impersonation, advance-fee solicitation, credential theft, or another defined scam pattern.
- `uncertain`: evidence is insufficient or sources conflict. Exclude from primary binary metrics; report its share separately.

Use two independent reviewers per listing, a written evidence rubric, and third-reviewer adjudication. Record evidence and confidence separately from the outcome. Report Cohen's kappa (or an appropriate multi-rater statistic), class prevalence, and adjudication rates. The existing suspicion-score values must remain a separate field until their provenance is established.

## Evaluation design

- Reserve a final temporal test set and group splits by employer/domain to limit leakage.
- Compare a rules-only baseline, TF-IDF logistic regression (supervised after labels exist), the unsupervised Isolation Forest, and the combined triage system.
- On verified labels report precision, recall, F1, PR-AUC, confusion matrix, and bootstrap confidence intervals. Also report precision/recall at fixed daily review budgets and top-k yield, since triage capacity is the product objective.
- Choose any operating threshold only on validation data. Calibrate probabilities only for a supervised model with sufficient held-out labels.
- Analyze false positives and false negatives by geography, language, industry, remote status, source, employer size, and time. Track API coverage and temporal drift.
- Ablate text, metadata, and rules to estimate each component's contribution. Compare against a keyword-only baseline.
- Publish collection dates, source terms, exclusions, annotation instructions, code/environment versions, and limits. Do not report benchmark metrics until the verified labels and split exist.

## Minimum annotation record

`listing_id,source,url,retrieved_at,title,company,description_hash,label,confidence,evidence,reviewer_id,adjudicated`

Keep personally identifying information out of the public research artifact unless there is a clear legal basis and research need. Store raw descriptions only as permitted by source terms; a hash and evidence notes can support deduplication without republishing full postings.

## Claims that are supportable today

The software can fetch current public listings from the selected API, normalize them, and prioritize postings that differ from the supplied corpus or match specific text rules. It is a functioning prototype of a review workflow. Current project data does not support a claim of fraud-classification accuracy, production readiness, reduced victimization, or fairness across groups.
