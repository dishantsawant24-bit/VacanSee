from docx import Document
from docx.shared import Inches, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.enum.section import WD_SECTION
from pathlib import Path

OUT = Path(r'D:\Varyvault\papers\VacanSee_NewsLens_ISRDO_Manuscript.docx')
doc = Document()
sec = doc.sections[0]
sec.top_margin = Inches(1); sec.bottom_margin = Inches(1); sec.left_margin = Inches(1); sec.right_margin = Inches(1)
# Continuous line numbers per ISRDO guidance.
sectPr = sec._sectPr
ln = OxmlElement('w:lnNumType'); ln.set(qn('w:countBy'), '1'); ln.set(qn('w:start'), '1'); ln.set(qn('w:restart'), 'continuous'); ln.set(qn('w:distance'), '360')
sectPr.append(ln)
# Default and heading fonts/spacing
styles = doc.styles
for stylename in ['Normal','Title','Subtitle','Heading 1','Heading 2','Heading 3']:
    st = styles[stylename]
    st.font.name = 'Times New Roman'; st._element.rPr.rFonts.set(qn('w:eastAsia'), 'Times New Roman')
    st.font.color.rgb = __import__('docx').shared.RGBColor(0,0,0)
styles['Normal'].font.size = Pt(12)
styles['Normal'].paragraph_format.space_before = Pt(0); styles['Normal'].paragraph_format.space_after = Pt(0); styles['Normal'].paragraph_format.line_spacing = 1.0
styles['Title'].font.size = Pt(16); styles['Title'].font.bold = True
styles['Title'].paragraph_format.space_after = Pt(8)
# Remove the template's inherited blue title underline.
title_ppr = styles['Title']._element.pPr
if title_ppr is not None:
    border = title_ppr.find(qn('w:pBdr'))
    if border is not None: title_ppr.remove(border)
styles['Subtitle'].font.size = Pt(12); styles['Subtitle'].font.italic = True
for n in ['Heading 1','Heading 2','Heading 3']:
    styles[n].font.size = Pt(12); styles[n].font.bold = True
    styles[n].paragraph_format.space_before = Pt(5); styles[n].paragraph_format.space_after = Pt(1); styles[n].paragraph_format.keep_with_next = True
# page number field right aligned in footer
footer = sec.footer.paragraphs[0]; footer.alignment = WD_ALIGN_PARAGRAPH.RIGHT
run = footer.add_run(); fld = OxmlElement('w:fldSimple'); fld.set(qn('w:instr'), 'PAGE'); run._r.addnext(fld)

def para(text='', style=None, boldlead=None):
    p = doc.add_paragraph(style=style)
    if boldlead and text.startswith(boldlead):
        p.add_run(boldlead).bold = True; p.add_run(text[len(boldlead):])
    else: p.add_run(text)
    p.paragraph_format.widow_control = True
    return p

def heading(text, level=1): doc.add_heading(text, level=level)
def shade(cell, fill):
    tcPr=cell._tc.get_or_add_tcPr(); shd=OxmlElement('w:shd'); shd.set(qn('w:fill'),fill); tcPr.append(shd)
def table(headers, rows, widths=None):
    t=doc.add_table(rows=1, cols=len(headers)); t.alignment=WD_TABLE_ALIGNMENT.CENTER; t.autofit=False
    t.style='Table Grid'
    for i,h in enumerate(headers):
        c=t.rows[0].cells[i]; c.text=h; shade(c,'D9EAF2'); c.vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
        for r in c.paragraphs[0].runs: r.bold=True; r.font.name='Times New Roman'; r.font.size=Pt(9)
    trPr=t.rows[0]._tr.get_or_add_trPr(); repeat=OxmlElement('w:tblHeader'); repeat.set(qn('w:val'),'true'); trPr.append(repeat)
    for row in rows:
        cells=t.add_row().cells
        for i,val in enumerate(row):
            cells[i].text=str(val); cells[i].vertical_alignment=WD_CELL_VERTICAL_ALIGNMENT.CENTER
            for p in cells[i].paragraphs:
                p.paragraph_format.line_spacing=1.0; p.paragraph_format.space_after=Pt(1)
                for rr in p.runs: rr.font.name='Times New Roman'; rr.font.size=Pt(9)
        if len(t.rows)%2==0:
            for c in cells: shade(c,'F4F8FA')
    if widths:
        for row in t.rows:
            for idx,w in enumerate(widths): row.cells[idx].width=Inches(w)
    doc.add_paragraph()
    return t

p=doc.add_paragraph(style='Title'); p.add_run('A Modular Prototype for Job Posting Risk Triage and News Claim Analysis')
# Ensure there is no direct paragraph border under the title.
if p._p.pPr is not None:
    direct_border = p._p.pPr.find(qn('w:pBdr'))
    if direct_border is not None: p._p.pPr.remove(direct_border)
para('Methods, evaluation, and limitations', style='Subtitle')
para('[Author name]')
para('[Department, institution, city, country]')
para('Corresponding author: [email address]')
para('Manuscript type: Research article')

heading('Abstract',1)
para('Online recruitment and digital news create different information risks and require different analytical tasks. This paper describes a modular research prototype that keeps those tasks separate while providing one local interface. VacanSee prioritizes job advertisements for human review using an Isolation Forest novelty score over a supplied job-posting reference corpus and a transparent warning-rule layer. NewsLens provides an article-text classifier trained on a public dataset and a distinct claim-verification path that retrieves candidate evidence from English Wikipedia before applying an open model. The article classifier was evaluated after normalized exact-text deduplication using a seeded stratified random 80/20 split. On 19,986 held-out records it achieved 95.01% accuracy and a macro-F1 of 0.949. These results measure agreement with dataset-provided article labels under this split; they do not establish claim truth or generalization to unseen publishers. The job component has no independently verified fraud labels, so its score is a review-priority indicator rather than a probability or accuracy estimate. The claim verifier was smoke-tested on two Eiffel Tower examples only, which is not a benchmark. The contribution is therefore a transparent, reproducible prototype architecture and an explicit account of what its present evidence can and cannot support. Future work requires independently adjudicated labels, source- and time-separated evaluation, and broader claim-verification testing.')
para('Keywords: job scam screening; news classification; claim verification; anomaly detection; human-in-the-loop; text mining')

heading('1. Introduction',1)
para('Digital platforms have lowered the cost of publishing both employment advertisements and news. They also make it possible for misleading content and recruitment fraud to reach large audiences. Automated tools can help organize review, but the tasks are not interchangeable: a posting that differs from a reference distribution is not necessarily fraudulent, and a news article whose language resembles examples in a labeled corpus is not thereby false. Research on recruitment fraud has described the problem and released annotated job-ad data, while fake-news research has shown that text classification is sensitive to dataset construction and domain variation (Vidros et al. 2017; Pérez-Rosas et al. 2018). Evidence-based claim verification adds a further task: retrieving relevant evidence and assessing whether it supports or refutes a claim (Thorne et al. 2018).')
para('This work documents VacanSee and NewsLens as a modular prototype. VacanSee is an unsupervised job-posting triage tool. NewsLens has two distinct modes: article-level text-pattern classification and claim-level evidence-assisted verification. We do not combine their scores, training data, or labels. The study asks: (1) what reproducible analysis paths are implemented; (2) what evaluation evidence is currently available for each path; and (3) what additional data and experiments are needed before any operational accuracy claim is justified?')
para('The current evidence is asymmetric. The article classifier has a saved random-holdout evaluation against dataset-provided labels. The job component has a reference-corpus novelty model but no verified fraud target. The evidence verifier has only two local smoke checks. Accordingly, the paper reports these results separately and treats the software as a prototype for human review rather than an autonomous truth or fraud detector.')

heading('2. Related Work',1)
para('Online recruitment fraud is a distinct security and consumer-protection problem. Vidros et al. (2017) characterized online recruitment fraud and introduced a public dataset of 17,880 annotated job advertisements. Their work illustrates why labeled, documented examples matter when evaluating job-scam classifiers. The files used by the present prototype are a separate supplied corpus without verified fraud outcomes; the methods and evidence cannot be compared as if they shared labels.')
para('For news, Pérez-Rosas et al. (2018) introduced datasets spanning multiple domains and evaluated linguistic approaches to fake-news detection. Their study supports the use of explicit dataset and domain descriptions, but its reported experiments are not directly comparable with the present corpus or split. More broadly, a classifier trained against corpus labels can learn source, topic, or style regularities instead of truth conditions. This motivates reporting the present result as label prediction and reserving source-held-out testing for future work.')
para('The FEVER shared task formalized claim verification as predicting whether a claim is supported, refuted, or lacks sufficient evidence, using retrieved Wikipedia evidence (Thorne et al. 2018). The prototype adopts this separation between retrieval and inference, but its local smoke checks do not reproduce FEVER evaluation. The three task definitions—job triage, article-label classification, and claim-evidence verification—therefore remain independent.')

heading('3. Materials and Methods',1)
heading('3.1 System overview',2)
para('The implementation is a local Python and Streamlit application with separate entry points for VacanSee and NewsLens. Figure 1 is summarized here as three independent flows: (A) job URL, PDF, pasted text, or live listing → normalization and feature extraction → novelty model plus warning rules → review-priority explanation; (B) article URL, PDF, or pasted text → article-text normalization → TF-IDF classifier → FAKE-class score with a dataset-scope notice; and (C) claim text → Wikipedia search and passage retrieval → evidence-conditioned classifier → Supported, Refuted, or Uncertain result with source links. Each output is intended to assist review, and none is a legal, editorial, or employment decision.')
para('Input handling is deliberately bounded. URL retrieval uses public pages or a documented public job-board feed and may fail when a publisher denies automated access; the interface accepts pasted visible text or a text-searchable PDF as alternatives. The prototype does not attempt to bypass publisher access controls. Live listing data are analyzed in memory and are not appended to the supplied files.')

heading('3.2 VacanSee job-posting risk triage',2)
para('The supplied job corpus contains 254,305 postings according to the project inventory, along with company and posting-related tables. The corpus lacks independently verified fraud labels and full collection provenance. A 500-row candidate sample contains suspicion_score values from 1 to 3, but the rubric and annotation process are undocumented; these values are excluded from training and evaluation. The project’s earlier plan listed a different posting count, so the current README inventory is used here and that inconsistency should be resolved against the source files before submission.')
para('For modeling, title, description, and skills text are represented with word-level TF-IDF features (unigrams and bigrams, up to 3,000 features) and reduced using Truncated SVD to at most 30 components. These are joined with structural and metadata features, including text lengths, links and email counts, punctuation and capitalization indicators, salary and company availability, company size, counts of skills, benefits, and specialties, and remote-work metadata. Numeric features are standardized. An Isolation Forest with 250 estimators models novelty relative to a deterministic sample of up to 8,000 reference postings. Its score is mapped to an empirical reference percentile.')
para('A separate rule layer flags explicit cues such as requests for upfront payment, guaranteed earnings, and off-platform messaging. The displayed composite is 60% empirical reference novelty percentile and 40% heuristic-rule signal. This score is called review priority. It is not a calibrated scam probability, and high novelty can reflect occupation, geography, source, or ordinary variation. Since no verified outcome labels are available, classification accuracy, recall, and false-positive rates are unknown.')

heading('3.3 NewsLens article-text classifier',2)
para('The article classifier uses the RealFakeNews dataset published by fauxNeuz on Hugging Face. The dataset card reports 108,032 English records with text and REAL/FAKE labels and a CC BY-NC-SA 4.0 license, with use described for noncommercial research or education. The dataset card also cautions that labels may be imperfect and that the corpus is not intended as automated fact-checking. Dataset rights, license obligations, and underlying article-text rights must be considered before redistribution or non-research use (fauxNeuz n.d.).')
para('The saved training run retained 99,926 records after filtering unusable rows, truncating article text at 6,000 characters, and removing normalized exact-text duplicates. A seeded stratified random 80/20 split produced 79,940 training and 19,986 test records. The model uses word-level TF-IDF with unigrams and bigrams, a 20,000-feature cap and minimum document frequency of two, followed by an SGDClassifier with logistic loss, class weighting, three maximum epochs, and random seed 42. The artifact and evaluation metrics are stored in the project’s news_artifacts directory.')
para('The displayed class score is derived from the classifier and must not be interpreted as the probability that a claim or article is false. The dataset contains no source identifiers, and the evaluation does not hold out publishers, time periods, or near-duplicate story families beyond exact normalized text. Topic and source leakage therefore remain plausible.')

heading('3.4 NewsLens evidence-assisted claim verifier',2)
para('The separate claim-verification mode uses the MIT-licensed Ashg2099 XLM-RoBERTa fact-checker checkpoint. The model card describes a FEVER-trained model that expects retrieved evidence as part of inference (Ashg2099 n.d.). In this application, candidate passages are retrieved from the English Wikipedia API, ranked using lexical similarity and title-token overlap, and up to five passages are supplied with the claim. The interface maps TRUE/FALSE/UNCERTAIN outputs to Supported/Refuted/Uncertain and displays retrieved evidence links. Retrieval is not exhaustive; missing, stale, or off-topic evidence can affect the verdict. Model scores are not presented as calibrated confidence.')

heading('3.5 Evaluation protocol',2)
para('The article classifier uses the saved stratified random split described above. Metrics are accuracy, class-specific precision/recall/F1, and macro-F1. No source-held-out or temporal evaluation was possible from the current file. The job component was assessed only as a functioning pipeline and by a single user-visible listing demonstration; that is not labeled evaluation. The claim verifier was checked on two Eiffel Tower claims, one corresponding to Paris and one to Berlin, and retrieved five passages for each; this is a functional smoke check and not a representative benchmark. No statistical uncertainty intervals are reported because repeated resampling or independent test collections were not run.')

heading('4. Results',1)
heading('4.1 Article classifier holdout',2)
para('On the 19,986-record test set, the classifier achieved 0.9501 accuracy and 0.9487 macro-F1. For the FAKE class, precision was 0.9652, recall 0.9162, and F1 0.9401 (n = 8,535). For the REAL class, precision was 0.9398, recall 0.9754, and F1 0.9573 (n = 11,451). The confusion matrix, with actual classes as rows and predicted classes as columns in the order FAKE, REAL, contained 7,820 and 715 for actual FAKE, and 282 and 11,169 for actual REAL. These values describe performance against the dataset labels under the specified random split only.')
table(['Component','Evidence available','Interpretation'],[
('News article classifier','Random stratified holdout; 19,986 test records; 95.01% accuracy; 0.949 macro-F1','Agreement with dataset-provided labels; no claim-truth or unseen-source guarantee.'),
('Job-posting triage','Unsupervised novelty model and explicit rules; no verified outcomes','Review-priority workflow only; fraud accuracy and error rates are unknown.'),
('Claim verifier','Two local Eiffel Tower smoke checks with retrieved evidence','Confirms execution path; not a benchmark or general performance estimate.')], [1.45,2.75,2.6])
para('Table 1. Evidence level for each independent prototype component.')

heading('4.2 Job triage demonstration',2)
para('The job workflow can normalize local postings, pasted listing text, text-searchable PDFs, supported public URLs, and a live public job-board feed. A previously demonstrated Pune listing produced a 28/100 review-priority score and “fewer warning signals.” This is a single illustrative output from the novelty-plus-rules workflow; it is not evidence that the advertisement is legitimate or that the score ranks fraud reliably. A direct Indeed fetch returned an access denial, while pasted visible job details remained analyzable. Coverage therefore depends on publisher access and the user-provided content.')

heading('4.3 Claim-verifier smoke checks',2)
para('The verifier returned Supported for the Paris-location claim and Refuted for the Berlin-location claim, with retrieved Wikipedia passages. These examples exercised retrieval, model inference, and evidence display. Because they are only two selected examples and overlap with well-known facts, they do not estimate accuracy, calibration, retrieval recall, or performance on current and contested claims.')

heading('5. Discussion',1)
para('The main engineering result is a modular design that exposes three tasks without conflating their outputs. The saved article-classification metrics provide a baseline on the chosen corpus, but label prediction is not independent verification of article claims. Dataset limitations, absent source identifiers, and a random split leave source and topic leakage plausible.')
para('For job advertisements, the decision to use unsupervised novelty plus explicit rules reflects the absence of verified fraud labels. The resulting score can support prioritization, but unusual postings may be legitimate and common scam patterns may evade the rules. A future supervised model should not be trained against the undocumented suspicion_score without first establishing its meaning and reliability. Evaluation should emphasize precision at realistic review budgets, recall for confirmed scams, and subgroup error analysis rather than a single headline accuracy.')
para('The claim pathway returns passages alongside a verdict, but retrieval and inference can fail independently, and Wikipedia is not always authoritative. Users should inspect primary sources and treat “Uncertain” as a valid outcome. The demonstration does not establish benchmark performance or reproduce the model card’s results.')
para('The appropriate conclusion is therefore limited: the prototype is operational as a local research demonstrator, and one article model has a reproducible saved holdout result. The system has not been shown to detect all fake news, establish truth, determine job fraud, or safely automate decisions. The user interface’s percentage or score should always be labeled according to its meaning and accompanied by the evidence and limits described above.')

heading('6. Limitations and Future Work',1)
para('First, job-posting data provenance, collection dates, and redistribution rights are not documented in the supplied project files. Second, the job corpus has no verified target labels, and the candidate suspicion scores are undocumented. Third, the news corpus uses dataset-provided proxy labels, has uncertain source composition, and is licensed CC BY-NC-SA 4.0; the underlying article rights require separate review. Fourth, the classifier uses a random article-level split without source or time grouping. Fifth, the verifier has only two smoke checks, and its retrieval is limited to English Wikipedia. Sixth, URL fetching is neither universal nor intended to bypass access controls. Finally, the interface and metrics have not been evaluated with users, and no calibration, fairness, robustness, or prospective study has been conducted.')
para('The next study should document provenance and permissions for every corpus; create a job-ad annotation protocol with two independent reviewers and adjudication; and preserve an uncertain class rather than forcing weak labels into a binary target. It should use employer/domain-grouped and temporal test sets. News evaluation should use source-held-out and time-held-out splits, document class balance, and compare against simple lexical baselines. Claim verification should report claim classification and evidence retrieval metrics on FEVER or another clearly specified benchmark, then test recent claims using authoritative sources. All systems should report per-class precision, recall, F1, PR-AUC where applicable, confidence intervals, error categories, and threshold behavior. Usability testing should assess whether warnings and score wording prevent users from interpreting triage as proof.')

heading('7. Conclusions',1)
para('This paper presents a local prototype that combines a human-review workflow for job postings with two separate news-analysis paths. A TF-IDF and SGD article classifier achieved 95.01% accuracy and 0.949 macro-F1 on a random holdout from a dataset whose labels are proxies rather than independent claim-level truth judgments. VacanSee produces a novelty-and-rule review-priority score without validated job-fraud labels, and the evidence-assisted verifier has only passed two smoke checks. These findings support describing the work as an exploratory, modular prototype. Stronger claims require documented data rights, independently adjudicated outcomes, grouped and temporal evaluation, and broader benchmark testing.')

heading('Acknowledgments',1)
para('The authors acknowledge the maintainers of the RealFakeNews dataset and the open-source FEVER-related resources used by the prototype. No funding information was supplied for this manuscript.')
heading('Code and Data Availability',1)
para('The prototype source code and evaluation artifact are currently held in the project folder and have not been deposited in a permanent public repository. The supplied job-posting files have no accompanying provenance or license record in the project; they should not be redistributed until rights are established. The RealFakeNews dataset is available from fauxNeuz on Hugging Face under the dataset card’s stated CC BY-NC-SA 4.0 terms, subject to review of underlying content rights and attribution obligations. The model checkpoint is available from Ashg2099 on Hugging Face under the model card’s stated MIT license. A persistent archive and DOI have not yet been created.')
heading('Sample Availability',1)
para('No physical samples were used or generated.')
heading('Author Contributions',1)
para('[Complete before submission: specify each author’s contribution using the journal’s required taxonomy or narrative. Do not submit this placeholder.]')
heading('Conflicts of Interest',1)
para('[Authors should disclose all financial or non-financial competing interests, or state “The authors declare no conflicts of interest” only after confirming this is accurate.]')

heading('References',1)
refs=[
'Ashg2099. n.d. “XLM-RoBERTa Fact Checker (v2—Retrieval Augmented).” Hugging Face Model Card. https://huggingface.co/Ashg2099/xlm-roberta-factchecker. Accessed November 28, 2026.',
'fauxNeuz. n.d. “RealFakeNews: A Dataset for Detecting Fake News.” Hugging Face Datasets. https://huggingface.co/datasets/fauxNeuz/RealFakeNews. Accessed November 28, 2026.',
'Pérez-Rosas, Verónica, Bennett Kleinberg, Alexandra Lefevre, and Rada Mihalcea. 2018. “Automatic Detection of Fake News.” In Proceedings of the 27th International Conference on Computational Linguistics, 3391–3401. Santa Fe, NM: Association for Computational Linguistics. https://aclanthology.org/C18-1287/.',
'Thorne, James, Andreas Vlachos, Oana Cocarascu, Christos Christodoulopoulos, and Arpit Mittal. 2018. “The Fact Extraction and VERification (FEVER) Shared Task.” In Proceedings of the First Workshop on Fact Extraction and VERification (FEVER), 1–9. Brussels: Association for Computational Linguistics. https://doi.org/10.18653/v1/W18-5501.',
'Vidros, Sokratis, Constantinos Kolias, Georgios Kambourakis, and Leman Akoglu. 2017. “Automatic Detection of Online Recruitment Frauds: Characteristics, Methods, and a Public Dataset.” Future Internet 9 (1): 6. https://doi.org/10.3390/fi9010006.'
]
for item in refs:
    p=para(item); p.paragraph_format.left_indent=Inches(0.35); p.paragraph_format.first_line_indent=Inches(-0.35); p.paragraph_format.space_after=Pt(4)

# Keep document metadata modest and editable.
doc.core_properties.title='A Modular Prototype for Job Posting Risk Triage and News Claim Analysis'
doc.core_properties.subject='ISRDO-format research manuscript draft'
doc.core_properties.author='[Author name to complete]'
doc.save(OUT)
print(OUT)
