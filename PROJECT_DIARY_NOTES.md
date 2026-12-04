# Project diary notes

## Past-tense summary

Integrated the college project's existing SGD fake/real news classifier into the job-opening source checker. The dashboard now runs the trained classifier on each submitted announcement and displays its predicted text label and FAKE-class score as a supporting machine-learning signal.

Combined the model output with checks of the announcement source and the employer's supplied careers page. The source checker compares the entered job title and employer with page content and structured job-posting data, checks whether the source is on or linked from the careers site, and flags common job-scam requests such as upfront fees, password or OTP requests, and equipment payments. The combined assessment explains when the model, source evidence, and warning rules agree or conflict.

Preserved the original model training workflow, dataset, and evaluation metrics for the college project. Added the existing model's reference holdout accuracy and macro F1 to the model details in the dashboard, with a note that these results came from general news articles and are not job-fraud accuracy.

Updated the project README and made this diary note available for project documentation. Checked the app with a live Microsoft careers listing: the job page and employer page matched the entered role and company, the source link appeared on the careers listing, and the model returned a REAL-like wording label with a 25.4% FAKE-class score. Also checked corroborated, source-conflict, suspicious-request, and expired-posting result paths.

## How the combined check worked

1. The user pasted a job announcement or supplied a public announcement URL, then entered the employer, job title, and employer careers-page URL.
2. The existing trained SGD text classifier processed the announcement and returned a FAKE/REAL label and FAKE-class score.
3. The source checker fetched the supplied announcement and careers pages, checked the role and employer details, looked for a same-site or direct-link relationship, and read structured JobPosting data when available.
4. A transparent warning-rule layer searched the announcement for risky requests.
5. The dashboard presented one combined assessment, the separate model and source results, evidence checked, and links to the pages used.

## Model and evaluation note

The classifier was trained on general RealFakeNews articles, not on a job-scam dataset. Its previously recorded random article-level holdout showed 95.0% accuracy and a 0.949 macro F1 after exact-text deduplication. Those figures describe agreement with that dataset's labels; they do not show the accuracy of detecting fraudulent job announcements. The model score was therefore presented as a text-pattern signal rather than a probability that a job was fake or genuine.

The careers-page URL was supplied by the user. A matching page supports the claim that the opening exists on that page, but the user still needs to confirm that the page belongs to the employer's real corporate site.

## Main files

- app.py — combined Streamlit dashboard, model inference, and combined assessment.
- job_verifier.py — public-page fetching, source matching, and warning rules.
- train_news_model.py — preserved training script for the college classifier.
- news_artifacts/metrics.json — existing reference evaluation loaded by the dashboard.
- news_data/RealFakeNews.csv — local training data used by the original model.
