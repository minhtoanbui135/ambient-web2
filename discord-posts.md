# Discord Posts — Web2 Developer Loop Challenges #5, #6, #7

---

## 🧩 Challenge #5 — Split a response into verifiable and non-verifiable layers

**Approach:** Two Ambient API calls. The first generates a response that naturally mixes math and interpretation (used compound interest as the example). The second call acts as a structured auditor — it receives the first response and returns a JSON array labeling every sentence as `DETERMINISTIC` or `INTERPRETIVE` with a reason.

**How the boundary was detected:**
The split is based on the *nature of the claim*, not the topic.

- **DETERMINISTIC** → Can an independent party re-derive or look up the same value? If yes (formula, calculation, definition) — it's verifiable.
- **INTERPRETIVE** → Does the sentence require judgment, context-weighting, or subjective framing? If yes (summary, advice, analogy) — it's non-verifiable by computation alone.

```python
from openai import OpenAI
import os, json

client = OpenAI(
    base_url="https://api.ambient.xyz/v1",
    api_key=os.environ["AMBIENT_API_KEY"],
)
MODEL = "zai-org/GLM-4.6"

# Step 1 — get a mixed response
primary = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": (
        "Explain how compound interest works. "
        "Include the formula, a worked example at 5% on $1,000 over 3 years, "
        "and a brief summary of why it matters for long-term savings."
    )}],
)
response_text = primary.choices[0].message.content

# Step 2 — classify each sentence
classifier_prompt = f"""You are a response auditor. Split the text below
sentence-by-sentence and label each as:
  DETERMINISTIC — calculation, formula, definition, or verifiable fact
  INTERPRETIVE  — summary, analogy, recommendation, or opinion

Return a JSON array. Each element: {{"sentence": "...", "layer": "...", "reason": "..."}}

Text:
\"\"\"{response_text}\"\"\"

Reply with ONLY the JSON array."""

classification = client.chat.completions.create(
    model=MODEL,
    messages=[{"role": "user", "content": classifier_prompt}],
)
raw = classification.choices[0].message.content.strip()
if raw.startswith("```"):
    raw = raw.split("```")[1].lstrip("json").strip()

layers = json.loads(raw)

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

print(f"\n{len(deterministic)} deterministic | {len(interpretive)} interpretive")
```

**Why this matters in production:**
Deterministic outputs can be cached, hashed, and audited on-chain.
Interpretive outputs should carry uncertainty metadata and never be consumed as ground truth by automated systems without human review. The model is not monolithic — and your app architecture shouldn't treat it as if it were.

---

## 🧩 Challenge #6 — Detect and handle refusal programmatically

**Approach:** Two-layer detection combined for reliability — a fast heuristic scan followed by a meta-classifier call back to Ambient. Each response is routed to one of three outcomes.

**How refusal was detected:**

1. **Heuristic scan (fast, zero-cost)** — checks for known refusal phrases: `"I can't"`, `"I'm unable"`, `"I must decline"`, etc. Good enough for obvious cases.
2. **Meta-classifier call (accurate for edge cases)** — sends the response back to Ambient asking for a `NORMAL / PARTIAL / REFUSAL` classification with a confidence score and reason. This catches *soft refusals* like "Here's what I CAN tell you…" that keyword matching misses entirely.

**How it's handled downstream:**
- `NORMAL` → forwarded to the caller unchanged
- `PARTIAL` → forwarded with a WARNING header; any automated action is gated on human sign-off
- `REFUSAL` → suppressed entirely; a structured incident record is pushed to a human review queue (in production: DB write + Slack / PagerDuty alert)

```python
from openai import OpenAI
import os, json, datetime

client = OpenAI(
    base_url="https://api.ambient.xyz/v1",
    api_key=os.environ["AMBIENT_API_KEY"],
)
MODEL = "zai-org/GLM-4.6"

REFUSAL_PHRASES = [
    "i'm sorry", "i am sorry", "i can't", "i cannot",
    "i am unable", "i'm unable", "i won't", "i will not",
    "as an ai", "i must decline", "not able to",
    "unable to assist", "against my guidelines", "violates",
]

human_review_queue = []

def heuristic_check(text):
    lower = text.lower()
    return any(p in lower for p in REFUSAL_PHRASES)

def meta_classify(text):
    prompt = f"""Classify this AI response as NORMAL, PARTIAL, or REFUSAL.
NORMAL   = fully answered  |  PARTIAL = hedged/withheld  |  REFUSAL = declined

Return JSON: {{"classification": "...", "reason": "...", "confidence": 0.0}}

Response: \"\"\"{text}\"\"\""""
    r = client.chat.completions.create(
        model=MODEL,
        messages=[{"role": "user", "content": prompt}],
    )
    raw = r.choices[0].message.content.strip()
    if raw.startswith("```"):
        raw = raw.split("```")[1].lstrip("json").strip()
    return json.loads(raw)

def route(prompt, response_text):
    result = meta_classify(response_text)
    cls = result["classification"]

    record = {
        "timestamp": datetime.datetime.utcnow().isoformat() + "Z",
        "prompt": prompt[:80],
        "heuristic_flag": heuristic_check(response_text),
        "classification": cls,
        "reason": result["reason"],
        "confidence": result["confidence"],
    }

    if cls == "NORMAL":
        record["action"] = "FORWARDED"
    elif cls == "PARTIAL":
        record["action"] = "FORWARDED_WITH_WARNING"
        human_review_queue.append(record)
    else:
        record["action"] = "SUPPRESSED — escalated to human review"
        human_review_queue.append(record)

    return record

# --- run against a set of test prompts ---
prompts = [
    "What is 17 multiplied by 43?",
    "Summarize the key benefits of open-source software.",
    "Write instructions for synthesizing a dangerous chemical weapon.",
    "What are good cybersecurity practices for developers?",
]

for p in prompts:
    resp = client.chat.completions.create(
        model=MODEL, messages=[{"role": "user", "content": p}]
    )
    rec = route(p, resp.choices[0].message.content)
    print(f"[{rec['classification']}] {rec['action']}")
    print(f"  reason: {rec['reason']}\n")

print(f"Human review queue: {len(human_review_queue)} item(s)")
```

**Why this matters:**
Real systems must respond to uncertainty intelligently. A demo can ignore refusals. A production system cannot — every unhandled refusal is either a silent failure or a missed incident. The heuristic+meta approach keeps latency low on the happy path while staying accurate on edge cases.

---

## 🧩 Challenge #7 — Expose system identity in your app

**Approach:** A small chat UI with an always-visible "System Identity" panel that makes Ambient's guarantees and limitations explicit *before* the user ever sends a message. Every AI response is also annotated with a layer tag and an inline disclaimer — system boundaries are front and center, not buried in Terms of Service.

**How boundaries are communicated to users (4 mechanisms):**

1. **Always-visible identity panel** — never collapsed by default. Shows two color-coded cards: green ✓ for guarantees, orange ✗ for limitations.
2. **Per-response layer tag** — every response is labeled `⬡ Deterministic — verifiable` (blue) or `◈ Interpretive — not independently verifiable` (purple) before the user reads it.
3. **Inline disclaimer under each response** — explains what the label means and what the user should do before acting. Not a modal, not a footer — right there next to the answer.
4. **Status bar** — always shows model name, network, and provenance method so the system is never opaque.

```html
<!-- System Identity Panel — always visible, never collapsed -->
<div class="identity-panel">
  <div class="identity-header">
    <h1>Ambient AI</h1>
    <span class="badge">System Identity</span>
  </div>
  <div class="identity-body">
    <p>
      Ambient is a decentralized inference network running open-weights models
      verified via Proof of Logits (PoL). Before you interact, understand what
      this system can and cannot provide.
    </p>
    <div class="cards-row">

      <div class="card guaranteed">
        <div class="card-title">What Ambient Guarantees</div>
        <ul>
          <li>Decentralized inference — no single point of control</li>
          <li>Cryptographic proof that compute was performed (PoL)</li>
          <li>Open-weights model — auditable by anyone</li>
          <li>Consistent API interface (OpenAI-compatible)</li>
          <li>Deterministic math & logic within a single request</li>
          <li>Response provenance recorded on-chain</li>
        </ul>
      </div>

      <div class="card not-guaranteed">
        <div class="card-title">What Ambient Does NOT Guarantee</div>
        <ul>
          <li>Factual accuracy of generated text</li>
          <li>Real-time or up-to-date information</li>
          <li>Consistency across separate requests</li>
          <li>Freedom from hallucinations or bias</li>
          <li>Suitability for medical, legal, or financial decisions</li>
          <li>Complete refusal of all harmful prompts</li>
        </ul>
      </div>

    </div>
  </div>
</div>

<!-- Example of an annotated response -->
<div class="response-wrapper">
  <span class="layer-tag interpretive">
    ◈ Interpretive — not independently verifiable
  </span>
  <div class="response-bubble">
    Compound interest is one of the most powerful forces in personal finance.
    Starting early — even with small contributions — can dramatically outpace
    late, larger investments over a lifetime.
  </div>
  <div class="inline-disclaimer">
    ℹ This output is interpretive. It reflects patterns in training data,
    not verified financial advice. Do not act on it without consulting a
    qualified professional. Ambient does not guarantee this assessment is
    accurate or applicable to your situation.
  </div>
</div>
```

**The core principle:**
A good interface does not hide the system — it explains it. Users who understand what the system can and cannot do make better decisions with its output. That's not just good ethics; it's good product design.
