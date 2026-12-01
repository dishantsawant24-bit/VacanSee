# Open claim-verifier model record

- Model: `Ashg2099/xlm-roberta-factchecker`
- Model card: <https://huggingface.co/Ashg2099/xlm-roberta-factchecker>
- License declared by model card: MIT
- Model card describes XLM-RoBERTa fine-tuned on FEVER claim/evidence pairs. The verifier expects evidence alongside a claim; this project retrieves candidate evidence from English Wikipedia using its public API and ranks sentences lexically.
- Checkpoint revision used: `1917670608c6447e0b969118754d6f9935e80cc8`.
- Outputs: `TRUE`, `FALSE`, `UNCERTAIN`; NewsLens displays these as Supported, Refuted, and Uncertain.
- This is not a whole-article truth detector. Retrieval may be incomplete or off-topic, Wikipedia may be stale or absent, and model scores are not calibrated confidence. Review the linked evidence and use current primary sources.
- Model card reports its own benchmark results; those are not independently reproduced here. Our local smoke check only confirmed inference on two Eiffel Tower claims and evidence display.

Attribution: Ashg2099, “XLM-RoBERTa Fact Checker (v2 — Retrieval Augmented),” Hugging Face, <https://huggingface.co/Ashg2099/xlm-roberta-factchecker>, MIT License. FEVER dataset and task: <https://fever.ai/dataset/fever.html>.
