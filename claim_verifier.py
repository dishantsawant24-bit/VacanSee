"""Evidence-retrieval wrapper for the MIT-licensed FEVER fine-tuned verifier."""
from __future__ import annotations

import os
import re
from functools import lru_cache
from pathlib import Path

import requests
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

ROOT = Path(__file__).resolve().parent
os.environ.setdefault("HF_HOME", str(ROOT / "news_artifacts" / "hf_cache"))
MODEL_ID = "Ashg2099/xlm-roberta-factchecker"
MODEL_REVISION = "1917670608c6447e0b969118754d6f9935e80cc8"
WIKI_API = "https://en.wikipedia.org/w/api.php"
HEADERS = {"User-Agent": "NewsLensResearchPrototype/0.1 (claim verification demo)"}


@lru_cache(maxsize=1)
def load_verifier():
    import torch
    from transformers import AutoModelForSequenceClassification, AutoTokenizer

    tokenizer = AutoTokenizer.from_pretrained(MODEL_ID, revision=MODEL_REVISION,
                                               cache_dir=ROOT / "news_artifacts" / "hf_cache")
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_ID, revision=MODEL_REVISION,
                                                                 cache_dir=ROOT / "news_artifacts" / "hf_cache")
    model.eval()
    return torch, tokenizer, model


def retrieve_wikipedia_evidence(claim: str, max_sentences: int = 5) -> list[dict[str, str]]:
    """Retrieve and rank public Wikipedia evidence; this is not web-wide search."""
    # Prefer likely named entities, then union them with the full claim search.
    named_phrases = re.findall(r"\b[A-Z][\w'-]*(?:\s+[A-Z][\w'-]*)+", claim)
    named_phrases = [re.sub(r"^(The|A|An)\s+", "", phrase).strip() for phrase in named_phrases]
    search_terms = list(dict.fromkeys(named_phrases[:2] + [claim[:400]]))
    pages_by_title: dict[str, dict] = {}
    for term in search_terms:
        query = requests.get(WIKI_API, params={
            "action": "query", "list": "search", "srsearch": f'"{term}"' if term != claim[:400] else term,
            "srlimit": 5, "format": "json", "utf8": 1,
        }, headers=HEADERS, timeout=15)
        query.raise_for_status()
        for item in query.json().get("query", {}).get("search", []):
            pages_by_title.setdefault(item.get("title", ""), item)
    pages = list(pages_by_title.values())
    candidates: list[dict[str, str]] = []
    for item in pages[:5]:
        title = item.get("title", "")
        response = requests.get(WIKI_API, params={
            "action": "query", "prop": "extracts", "explaintext": 1,
            "exsentences": 12, "titles": title, "format": "json", "redirects": 1,
        }, headers=HEADERS, timeout=15)
        response.raise_for_status()
        pages_data = response.json().get("query", {}).get("pages", {})
        extract = next(iter(pages_data.values()), {}).get("extract", "")
        for sentence in re.split(r"(?<=[.!?])\s+", extract):
            sentence = " ".join(sentence.split())
            if len(sentence) >= 40:
                candidates.append({"text": sentence, "title": title,
                                  "url": "https://en.wikipedia.org/wiki/" + title.replace(" ", "_")})
    if not candidates:
        return []
    try:
        matrix = TfidfVectorizer(stop_words="english").fit_transform([claim] + [x["text"] for x in candidates])
        scores = cosine_similarity(matrix[0:1], matrix[1:]).ravel()
    except ValueError:
        return []
    entity_terms = " ".join(named_phrases[:2]).lower().split()
    ranked_candidates = []
    for score, item in zip(scores, candidates):
        title_words = set(re.findall(r"[a-z0-9]+", item["title"].lower()))
        title_match = sum(word in title_words for word in entity_terms) / max(1, len(entity_terms))
        ranked_candidates.append((float(score) + 0.25 * title_match, score, item))
    ranked = sorted(ranked_candidates, key=lambda pair: pair[0], reverse=True)
    return [dict(item, retrieval_score=float(score)) for _, score, item in ranked[:max_sentences] if score > 0]


def verify_claim(claim: str) -> dict:
    if len(claim.strip()) < 20:
        raise ValueError("Enter a specific factual claim with at least 20 characters.")
    evidence = retrieve_wikipedia_evidence(claim)
    if not evidence:
        return {"label": "UNCERTAIN", "scores": {}, "evidence": [],
                "reason": "No sufficiently relevant Wikipedia evidence was retrieved."}

    # Loaded only when this feature is selected; model weights are cached in this project.
    torch, tokenizer, model = load_verifier()
    evidence_text = " ".join(x["text"] for x in evidence)
    encoded = tokenizer(f"{claim.strip()} </s></s> {evidence_text}", return_tensors="pt",
                        truncation=True, max_length=512)
    with torch.inference_mode():
        logits = model(**encoded).logits[0]
        probabilities = torch.softmax(logits, dim=-1).tolist()
    id2label = model.config.id2label
    scores = {str(id2label.get(i, id2label.get(str(i), f"LABEL_{i}"))).upper(): float(p)
              for i, p in enumerate(probabilities)}
    label = max(scores, key=scores.get)
    return {"label": label, "scores": scores, "evidence": evidence,
            "reason": "Verdict is conditioned on the retrieved Wikipedia passages and the verifier model."}
