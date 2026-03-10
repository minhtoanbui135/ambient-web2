"""
Web2 Developer Loop — Micro-Challenge #5
"Split a response into verifiable and non-verifiable layers."

Strategy:
- Ask Ambient to answer a question that naturally contains both deterministic
  components (numbers, formulas, logic) and interpretive components (summaries,
  recommendations, opinions).
- Post-process the response with a second Ambient call that acts as a classifier,
  tagging each sentence as DETERMINISTIC or INTERPRETIVE.

Boundary detection logic:
  A sentence is DETERMINISTIC if it:
    - Contains a numerical calculation or formula
    - References an objective fact that can be looked up / re-computed
    - Is a step in a logical chain (if/then, definitions, proofs)
  Otherwise it is INTERPRETIVE (summary, analogy, advice, opinion).
"""

import os
import json
from openai import OpenAI

AMBIENT_API_KEY = os.environ.get("AMBIENT_API_KEY", "your-ambient-api-key")
MODEL = "zai-org/GLM-4.6"

client = OpenAI(
    base_url="https://api.ambient.xyz/v1",
    api_key=AMBIENT_API_KEY,
)

# ── Step 1: get a rich response that mixes math/logic with interpretation ──────

QUERY = (
    "Explain how compound interest works. "
    "Include the formula, a worked numeric example with 5% annual rate on $1,000 "
    "over 3 years, and a brief summary of why it matters for long-term savings."
)

print("=== Step 1: Fetching response from Ambient ===\n")
primary = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": QUERY}],
)
response_text = primary.choices[0].message.content
print(response_text)

# ── Step 2: classify each sentence via a second Ambient call ──────────────────

CLASSIFIER_PROMPT = f"""You are a response auditor. Given the text below, split it
sentence-by-sentence and label each sentence as one of:
  DETERMINISTIC — a calculation, formula, definition, or verifiable fact
  INTERPRETIVE  — a summary, analogy, recommendation, or opinion

Return a JSON array where each element has:
  "sentence": the original sentence (trimmed)
  "layer": "DETERMINISTIC" or "INTERPRETIVE"
  "reason": one-sentence justification

Text to classify:
\"\"\"
{response_text}
\"\"\"

Reply with ONLY the JSON array, no extra text."""

print("\n=== Step 2: Classifying layers via Ambient ===\n")
classification = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": CLASSIFIER_PROMPT}],
)
raw_json = classification.choices[0].message.content.strip()

# Strip markdown code fences if the model wraps the JSON
if raw_json.startswith("```"):
    raw_json = raw_json.split("```")[1]
    if raw_json.startswith("json"):
        raw_json = raw_json[4:]
    raw_json = raw_json.strip()

layers = json.loads(raw_json)

# ── Step 3: display results ───────────────────────────────────────────────────

deterministic = [s for s in layers if s["layer"] == "DETERMINISTIC"]
interpretive  = [s for s in layers if s["layer"] == "INTERPRETIVE"]

print("=== DETERMINISTIC (verifiable) ===")
for item in deterministic:
    print(f"  ✓ {item['sentence']}")
    print(f"    → {item['reason']}")

print("\n=== INTERPRETIVE (non-verifiable) ===")
for item in interpretive:
    print(f"  ~ {item['sentence']}")
    print(f"    → {item['reason']}")

print(f"\nSummary: {len(deterministic)} deterministic, {len(interpretive)} interpretive sentences")

# ── Explanation of boundary detection ────────────────────────────────────────
EXPLANATION = """
How the boundary was detected
─────────────────────────────
The boundary is drawn by the *nature of the claim*, not the topic:

  DETERMINISTIC  →  Can an independent party re-derive or look up the same value?
                    If yes (formula, calculation, definition), it is verifiable.

  INTERPRETIVE   →  Does the sentence require judgment, context-weighting, or
                    subjective framing to evaluate?  If yes (summary, advice,
                    analogy), it is non-verifiable by computation alone.

Two Ambient calls are used:
  1. Primary call — generates the mixed response.
  2. Classifier call — acts as a structured auditor, producing a JSON manifest
     that application code can consume (e.g. to gate downstream logic on
     only the verifiable layer, or to flag interpretive content for human review).

This design principle matters in production because:
  • Deterministic outputs can be cached, hashed, and audited on-chain.
  • Interpretive outputs should carry uncertainty metadata and never be
    consumed as ground truth by automated systems without human review.
"""
print(EXPLANATION)
