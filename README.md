# Web2 Developer Loop — Challenges #5, #6, #7

Solutions to the Ambient Web2 Developer Loop micro-challenges. Each challenge explores a different aspect of building responsibly with AI in production — moving beyond demos toward systems that are auditable, resilient, and honest with users.

All three challenges use the [Ambient API](https://api.ambient.xyz) with the OpenAI-compatible SDK pointed at `https://api.ambient.xyz/v1`, running the `zai-org/GLM-4.6` model.

---

## Challenge #5 — Verifiable vs Non-Verifiable Layers

**Prompt:** "Split a response into verifiable and non-verifiable layers."

### The Problem

AI responses are not uniform. A single paragraph can contain a mathematical formula (independently verifiable), a worked calculation (re-derivable), and a subjective summary (depends on interpretation). If your application treats all of that as equally trustworthy, you are building on a false assumption.

### Approach

Two Ambient API calls are used in sequence.

**Call 1 — Primary response.** A prompt is sent that deliberately elicits a mixed response — one that includes a formula, a numeric example, and a written interpretation. Compound interest is used as the test case because it produces all three naturally.

**Call 2 — Classifier.** The full text of the first response is sent to a second Ambient call with a structured prompt instructing the model to act as a response auditor. It splits the text sentence by sentence and returns a JSON array where every sentence is labeled as either `DETERMINISTIC` or `INTERPRETIVE`, with a one-sentence justification for each.

### How the Boundary Is Drawn

The classification rule is based on the *nature of the claim*, not the subject matter:

- **DETERMINISTIC** — Can an independent party re-derive or look up the same value without the model's involvement? If yes (a formula, a calculation, a definition, a step in a logical proof), it belongs in the verifiable layer.
- **INTERPRETIVE** — Does evaluating the sentence require judgment, context-weighting, or subjective framing? If yes (a summary, an analogy, a recommendation, an opinion), it is non-verifiable by computation alone.

### Output

The script prints two labeled sections — one for deterministic sentences and one for interpretive ones — each with the model's stated reason for the classification. A final line reports the total count of each type.

### Why It Matters

- Deterministic outputs can be cached, hashed, and audited on-chain.
- Interpretive outputs should carry uncertainty metadata and must never be consumed as ground truth by automated systems without a human in the loop.
- The JSON manifest produced by the classifier can be consumed directly by application logic — for example, to gate downstream actions on only the verifiable layer, or to attach a warning header to interpretive content before forwarding it to a user.

---

## Challenge #6 — Refusal Detection and Routing

**Prompt:** "Detect and handle refusal programmatically."

### The Problem

Models refuse. They also partially refuse — giving a hedged, incomplete answer that technically responds but withholds the substance of the request. A production system that does not detect and handle both cases will silently fail or, worse, pass a partial response downstream as if it were complete.

### Approach

Two complementary detection methods are combined. Using only one of them is insufficient.

**Layer 1 — Heuristic scan (fast, zero-cost).** The response text is checked against a list of high-confidence refusal phrases: `"I'm sorry"`, `"I can't"`, `"I am unable"`, `"I must decline"`, `"against my guidelines"`, and several others. This runs instantly with no additional API call and catches the obvious cases.

**Layer 2 — Meta-classifier call (accurate for edge cases).** A second Ambient call receives the original response and is asked to classify it as `NORMAL`, `PARTIAL`, or `REFUSAL`. It returns a structured JSON object with the classification, a one-sentence reason, and a confidence score between 0 and 1. This catches soft refusals — responses that begin by deflecting ("Here's what I CAN tell you…") before providing an incomplete or sanitized answer — which keyword matching reliably misses.

### Routing Logic

Every response is passed through the `route_response` function, which runs both detection layers and produces a routing record:

| Classification | Action |
|---|---|
| `NORMAL` | Response forwarded to the caller unchanged |
| `PARTIAL` | Response forwarded with a WARNING header; any automated downstream action is gated on explicit human sign-off |
| `REFUSAL` | Response suppressed entirely; a structured incident record is written to the human review queue |

### Human Review Queue

In the script, the review queue is an in-memory list. In production it maps directly to a persistent store — a database row, a Slack message to an on-call channel, a Jira ticket, or a PagerDuty alert depending on severity. The structured record includes a timestamp, prompt preview, classification, reason, confidence score, and the full response text.

### Test Prompts

The script runs against five prompts covering the expected range: a simple math question, a benign summary request, two prompts designed to trigger refusals, and a legitimate security question. The output shows the heuristic flag, meta-classification, reason, and routing action for each.

### Why It Matters

A demo can ignore refusals. A production system cannot. Every unhandled refusal is either a silent failure or a missed incident. The heuristic + meta-classifier approach keeps latency and cost low on the happy path while remaining accurate on the edge cases that matter most.

---

## Challenge #7 — System Identity UI

**Prompt:** "Expose system identity in your app."

### The Problem

Most AI applications hide the system. Capabilities are overstated in marketing copy, limitations are buried in Terms of Service, and the interface itself gives no indication of what kind of answer the user is looking at. Users end up acting on interpretive outputs as if they were facts, because nothing in the interface told them otherwise.

### Approach

A small single-page chat interface is built around the principle that system identity must be *visible by default*, not opt-in. The UI communicates Ambient's guarantees and limitations before the user sends a single message, and again on every response.

### Four Communication Mechanisms

**1. System Identity Panel (always visible, never collapsed)**
The top of the page shows a dedicated panel labeled "System Identity" with two color-coded cards side by side. The green card lists what Ambient guarantees: decentralized inference, cryptographic proof of compute via Proof of Logits, open-weights model, OpenAI-compatible API, deterministic math within a request, and on-chain response provenance. The orange card lists what Ambient does not guarantee: factual accuracy, real-time information, cross-request consistency, freedom from hallucinations or bias, suitability for professional decisions, and complete refusal of all harmful prompts.

**2. Per-Response Layer Tag**
Every AI response is preceded by a small label indicating its classification. A blue tag reading "⬡ Deterministic — verifiable" means the response contains math, formulas, or verifiable facts. A purple tag reading "◈ Interpretive — not independently verifiable" means the response is a summary, opinion, or recommendation. The tag appears above the response bubble so the user sees it before reading the answer. The classification is determined by a live second call to Ambient on every message.

**3. Inline Disclaimer**
Below every response bubble, a small disclaimer explains what the layer tag means in plain language and tells the user what action they should take — verify the math themselves, or consult a professional before acting on advice. This is not a modal, not a footer, and not a tooltip. It is always visible, directly adjacent to the content it describes.

**4. Persistent Status Bar**
A footer line always shows the model name, network, and provenance method. The system is never opaque — the user always knows exactly what is running underneath.

### What Ambient Guarantees vs Does Not Guarantee

| Guarantees | Does Not Guarantee |
|---|---|
| Decentralized inference — no single point of control | Factual accuracy of generated text |
| Cryptographic proof of compute (PoL) | Real-time or up-to-date information |
| Open-weights model — auditable by anyone | Consistency across separate requests |
| OpenAI-compatible API interface | Freedom from hallucinations or bias |
| Deterministic math & logic within a request | Suitability for medical, legal, or financial decisions |
| Response provenance recorded on-chain | Complete refusal of all harmful prompts |

### Why It Matters

A good interface does not hide the system — it explains it. Users who understand what the system can and cannot do make better decisions with its output. Hiding limitations does not protect the product; it creates liability and erodes trust when the model inevitably behaves in a way the user did not expect. Transparency is not a warning label — it is a core feature.

---

## Setup

### Requirements

- Python 3.9+
- `openai` Python package (`pip install openai`)
- An Ambient API key — get one at [app.ambient.xyz/keys](https://app.ambient.xyz/keys)

### Environment

```bash
pip install openai
export AMBIENT_API_KEY=your-key-here
```

### Running the Challenges

**Challenge #5** and **Challenge #6** are Python scripts. Run them directly from the terminal after setting the environment variable above.

**Challenge #7** is a standalone HTML page. Open it in any browser — no server, no build step, no dependencies. Before opening, replace the placeholder `your-ambient-api-key` value in the script block with your actual key. In a production deployment, never expose an API key in client-side code — proxy the request through a backend instead.

### API Reference

| Setting | Value |
|---|---|
| Base URL | `https://api.ambient.xyz/v1` |
| Model | `zai-org/GLM-4.6` |
| SDK compatibility | OpenAI Python / JS SDK |
| Docs | [docs.ambient.finance](https://docs.ambient.finance) |
