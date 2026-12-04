# Indian Job Website URL Audit

**Audit date:** 3 December 2026
**Project checked:** Job Opening Fraud Check (`job_verifier.fetch_public_page`)
**Scope:** Representative Indian job portals and employment services. This is not an exhaustive list of every Indian website.

## What was checked

For each URL, the project performed its normal public HTTPS fetch: URL validation, public-host resolution, bounded redirects, a page-size limit, and HTML text extraction. The result below describes whether this project's server could fetch and extract the page during this run. It does not rate the website's honesty or prove that a particular job is genuine.

**Meaning of the result labels**

- **Readable:** The server returned a page and the project's HTML extractor found text. A readable search-results page is not proof of a specific vacancy.
- **Fetched, little/no text:** A page responded, but the extractor found little or no body text. This commonly happens with client-rendered pages and needs a specific posting, pasted page text, or an authorized integration to investigate further.
- **Blocked:** The site returned HTTP 403 or 429 to the automated request. The project cannot treat that response as evidence about the job.
- **Timed out:** The request did not complete within the project's 18-second read timeout during this run. It may work from another network or at another time.

## Results

| Website | URL checked | Result from this project | Extracted text | Notes |
|---|---|---:|---:|---|
| Naukri | <https://www.naukri.com/jobs-in-india> | Blocked (HTTP 403) | — | Site declined the automated request. |
| Internshala | <https://internshala.com/jobs/> | Readable | 41,178 chars | Search page was fetched. It is an aggregate page, not one employer's vacancy. |
| LinkedIn Jobs | <https://www.linkedin.com/jobs/> | Blocked (HTTP 429) | — | Rate limited the automated request. |
| Indeed India | <https://in.indeed.com/> | Blocked (HTTP 403) | — | Site declined the automated request. |
| Foundit | <https://www.foundit.in/> | Blocked (HTTP 403) | — | Site declined the automated request. |
| TimesJobs | <https://www.timesjobs.com/> | Fetched, no body text | 0 chars | Page title returned, but no extractable body text was found. |
| Shine | <https://www.shine.com/job-search/> | Readable, limited text | 1,370 chars | Page was fetched; this may not include the full dynamic listing content. |
| Apna | <https://apna.co/jobs> | Readable | 7,832 chars | Page was fetched and text was extracted. |
| Freshersworld | <https://www.freshersworld.com/jobs> | Readable | 47,960 chars | Page was fetched and text was extracted. |
| National Career Service (NCS) | <https://www.ncs.gov.in/> | Readable | 7,495 chars | Government portal homepage was fetched; use a specific listing URL to check a vacancy. |
| Cutshort | <https://cutshort.io/jobs> | Readable | 37,752 chars | Page was fetched and text was extracted. |
| Jobskar (possible meaning of “Jobseekar”) | <https://www.jobskar.com/> | Timed out | — | No conclusion about the site's availability can be drawn from this one request. |
| Jobseeker.com (another possible meaning) | <https://www.jobseeker.com/> | Fetched, little text | 282 chars | Homepage fetch worked, but it did not provide an individual job listing for verification. |

The text counts are the extracted characters from this run, not job counts. Structured `JobPosting` metadata was not found by the checker on the tested pages; that does not mean the sites have no vacancies. Many job boards render listings dynamically or use page formats that do not expose that metadata in the initial HTML.

## What the results mean for the product

1. **The checker is not restricted to a list of approved job-board domains.** It accepts public HTTPS URLs and then attempts to fetch them. The blocked and timeout results above occurred after URL validation.
2. **A successful fetch is only page access.** To corroborate a job, submit one specific vacancy URL, its announcement text, the employer name and role, and a careers-page URL from the employer's corporate site.
3. **A blocked or sparse page must remain “not verified.”** A 403, 429, timeout, or empty body is not evidence that a job is fake or genuine.
4. **Coverage cannot be guaranteed for every link.** Websites can change their pages, require login, render content in the browser, rate-limit requests, or disallow automated access. CAPTCHA, login, and anti-bot restrictions should not be bypassed.
5. **Ways to expand coverage:** use the site's official API/feed or authorized partner access; support an approved search provider; accept copied announcement text or a text-searchable PDF; and keep employer-careers corroboration as a separate check.

## Reproduction

The audit used the project's normal bounded fetcher from the local project environment on the audit date. Results are time- and network-dependent. Re-run the same form with the exact job-posting URL when checking an individual vacancy.
