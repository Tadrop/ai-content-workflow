# Northstar Content Workflow

> Per-client brand-voice content drafter — submit a brief, get a strong AI first-draft saved to a Google Doc for a human writer to refine.

## What it does

Northstar Marketing produces content for twelve clients across very different industries — fintech, wellness, B2B SaaS, e-commerce. Each client has a unique brand voice, audience, and topic library.

This system takes a brief (topic, format, target keyword, length, audience, CTA), retrieves the right client's voice samples and knowledge-base facts, drafts the piece with Claude using strict source-citation and AI-detection-avoidance rules, runs a plagiarism check, and saves the result to a Google Doc clearly labelled **AI FIRST-DRAFT — INTERNAL REVIEW ONLY**. Nothing is ever published or sent automatically. Writers and editors refine from there.

## Workflow diagram

```mermaid
flowchart LR
    classDef brief    fill:#FF6D5A,stroke:#222,color:#fff,stroke-width:2px
    classDef voice    fill:#FFB454,stroke:#222,color:#222,stroke-width:2px
    classDef kb       fill:#A78BFA,stroke:#222,color:#fff,stroke-width:2px
    classDef ai       fill:#22C55E,stroke:#222,color:#fff,stroke-width:2px
    classDef validate fill:#EF4444,stroke:#222,color:#fff,stroke-width:2px
    classDef plag     fill:#0EA5E9,stroke:#222,color:#fff,stroke-width:2px
    classDef output   fill:#FACC15,stroke:#222,color:#222,stroke-width:2px

    B[Brief Form: topic, format, keyword, length]:::brief --> V[Voice Profile: per-client Pinecone]:::voice
    B --> K[Knowledge Base Retriever — facts + sources]:::kb
    V --> CL[Claude Drafter: blog / email / landing]:::ai
    K --> CL
    CL --> VAL[Validators: source, AI-detection, cadence]:::validate
    VAL -->|fail| CL
    VAL -->|pass| P[Copyscape Plagiarism Check]:::plag
    P -->|clean| G[Google Doc with AI-first-draft banner]:::output
    P -->|match| FL[Flag for human review]:::output
```

## Voice profile methodology

Each client is profiled from 10–20 examples of past approved content. Samples are stored in a **per-client Pinecone namespace** (no shared retrieval — strict isolation enforced at both the config layer and the retriever) and embedded with Voyage AI. For each brief, the top-5 nearest samples to the brief's topic + keyword are retrieved.

From those samples we extract a **style fingerprint**:

- Mean / median / stdev of sentence length in words
- Short-sentence ratio (≤ 8 words) and long-sentence ratio (≥ 25 words)
- Type-token ratio (vocabulary richness)
- Most common 2-word paragraph openings

Both the raw samples and the fingerprint are passed into the drafter prompt. The validator then verifies the produced draft's sentence-length distribution matches the samples within a KL-divergence threshold (per-client configurable).

**Cold start:** when fewer than 5 samples are available the system flags the draft `low_confidence`, the assembler prepends a second banner, and the voice-match validator fails open (we trust the editor to spot voice drift on a small profile).

## Anti-fabrication design

A draft is rejected if any numeric statistic, percentage, dollar amount, or quoted line in the body cannot be traced to a retrieved knowledge-base chunk. Specifically:

- Every entry in `facts_used[]` must reference a `source_id` present in the supplied KB.
- Every detected stat in the body (regex on `%`, `$`, large integers, `Nx` multipliers, `N percent`) must appear in either `facts_used[]` or the KB text.
- Every quoted line (`"..."` with at least 5 chars) must match KB text verbatim.

On rejection the drafter is re-prompted with explicit feedback — *"the following stats appear in the body but are not in the KB; remove them or rewrite the sentences without numbers"* — and the system blocks (voice samples + KB) remain cached, so the re-prompt is cheap.

This is the P0 invariant. The validator is never relaxed — that's enforced in [CLAUDE.md](CLAUDE.md) and verified by `tests/test_source_validator.py`.

## AI-detection avoidance

[`config/ai_phrases.yaml`](config/ai_phrases.yaml) is the single source of truth — a list of phrases that pattern-match generic LLM output ("delve into", "navigate the complexities", "in today's fast-paced world", "underscores the importance", and ~35 more). The validator counts occurrences case-insensitively with word boundaries. The per-client `ai_phrase_threshold` (default 2) determines when the draft is rejected. On rejection the drafter receives the list of offending phrases and rewrites.

The validator also checks **client-specific taboo phrases** from the client config (`fintech_demo` rejects "guaranteed returns" / "risk-free" / "get rich quick"; `wellness_demo` rejects "cure" / "miracle"; etc.). Taboo hits are blocking regardless of the AI-phrase threshold.

## Labeling — the "AI first-draft" banner promise

Every assembled Google Doc — every format, every client — begins with the heading:

> **AI FIRST-DRAFT — INTERNAL REVIEW ONLY**

The banner text lives in [`src/constants.py`](src/constants.py) as `AI_FIRSTDRAFT_BANNER`. It is **never inlined into the drafter prompt** (so Claude can't be tricked into dropping it). The assembler is the single owner. A test (`tests/test_banner_present.py`) verifies the banner is present for every format on every assembly path.

When `low_confidence=True`, a second sub-banner is prepended noting that fewer than 5 voice samples were available.

## Tech stack

| Layer          | Tool                                                         |
| -------------- | ------------------------------------------------------------ |
| Language       | Python 3.10+                                                 |
| LLM            | Claude API — `claude-opus-4-7` with adaptive thinking        |
| Structured out | `client.messages.parse()` → Pydantic                         |
| Caching        | Prompt caching on voice samples + KB (4 breakpoints)         |
| Embeddings     | Voyage AI (`voyage-3-large`)                                 |
| Vector store   | Pinecone (per-client namespaces)                             |
| Plagiarism     | Copyscape API                                                |
| Output         | Google Docs API                                              |
| Web layer      | FastAPI                                                      |
| Tests          | pytest, pytest-cov                                           |
| Lint           | ruff                                                         |
| CI             | GitHub Actions (matrix: Python 3.10 / 3.11 / 3.12)            |

## Folder structure

```
/src
  /api             # FastAPI brief form + JSON endpoint
  /voice           # per-client voice profile + retriever
  /kb              # per-client knowledge-base retriever
  /drafter         # Claude wrapper, Pydantic schemas, format scaffolds
  /validators      # source-citation, AI-detection, voice-match
  /plagiarism      # Copyscape client + stub
  /assembler       # Google Docs assembler + local-file fallback
  /pipeline        # End-to-end orchestrator (the self-annealing loop)
  /config          # AppSettings + ClientConfig loader
  constants.py     # AI_FIRSTDRAFT_BANNER + named magic strings
  logging_util.py  # JSON logging with client_id + brief_hash on every event
/tests
  /fixtures        # synthetic briefs, voice samples, KB facts, fake Anthropic
  test_source_validator.py
  test_ai_detection_validator.py
  test_voice_isolation.py        # P0 voice-bleed guard
  test_voice_match.py
  test_banner_present.py         # P0 labeling invariant
  test_plagiarism_flag.py
  test_drafter.py                # caching, model id, prompt assembly
  test_pipeline.py               # self-annealing loop end-to-end
  test_api.py
/config
  /clients         # one yaml per client (voice namespace, KB namespace, thresholds)
  ai_phrases.yaml  # single source of truth for AI-tell phrases
/.github/workflows
  ci.yml
.env.example
requirements.txt
pyproject.toml
Makefile
README.md
CLAUDE.md
```

## Setup

```bash
git clone <repo>
cd 15-content-generation-workflow

python -m venv .venv
. .venv/bin/activate          # Windows: .venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env          # then fill in keys
```

### Per-client Pinecone setup

For each new client:

1. Create two indexes (or use shared indexes with isolated namespaces — recommended):
   - `northstar-voice` (one namespace per client_id)
   - `northstar-kb` (one namespace per client_id)
2. Index voice samples via `VoiceRetriever.index_samples(client, samples)`.
3. Index KB facts via `KnowledgeBaseRetriever.index_facts(client, facts)`. Each fact requires `source_id`, `text`, and `citation`.

### Copyscape

Sign up at copyscape.com, set `COPYSCAPE_USERNAME` and `COPYSCAPE_API_KEY` in `.env`. The `COPYSCAPE_MATCH_THRESHOLD` (default 10) controls the percent-matched cutoff at which a draft gets flagged for human review instead of saved.

### Google Docs

Create a Google Cloud service account, enable the Docs + Drive APIs, download the JSON keyfile, and point `GOOGLE_APPLICATION_CREDENTIALS` at it. Share the destination Drive folder with the service account's email, then set `GOOGLE_DOCS_PARENT_FOLDER_ID` to that folder's ID.

## Environment variables

| Variable                          | Purpose                                                        |
| --------------------------------- | -------------------------------------------------------------- |
| `ANTHROPIC_API_KEY`               | Claude API key                                                 |
| `ANTHROPIC_MODEL`                 | Claude model id (default `claude-opus-4-7`)                    |
| `VOYAGE_API_KEY`                  | Voyage embeddings                                              |
| `VOYAGE_MODEL`                    | Embedding model id (default `voyage-3-large`)                  |
| `PINECONE_API_KEY`                | Pinecone access                                                |
| `PINECONE_INDEX_VOICE`            | Pinecone index name for voice samples                          |
| `PINECONE_INDEX_KB`               | Pinecone index name for knowledge-base chunks                  |
| `COPYSCAPE_USERNAME`              | Copyscape account                                              |
| `COPYSCAPE_API_KEY`               | Copyscape API key                                              |
| `COPYSCAPE_MATCH_THRESHOLD`       | % matched cutoff for flagging (default 10)                     |
| `GOOGLE_APPLICATION_CREDENTIALS`  | Path to service-account JSON                                   |
| `GOOGLE_DOCS_PARENT_FOLDER_ID`    | Drive folder for assembled docs                                |
| `APP_LOG_LEVEL`                   | `DEBUG` / `INFO` / `WARNING`                                   |
| `APP_OFFLINE_MODE`                | `true` uses in-memory stubs (no Pinecone / Copyscape / Google) |
| `APP_CONFIG_DIR`                  | Path to the `/config` directory                                |
| `APP_OUTPUT_DIR`                  | Where local-file assembler writes (offline / test mode)        |

## Adding a new client

1. Create `config/clients/<client_id>.yaml`:
   ```yaml
   client_id: acme_co
   display_name: "Acme Co."
   industry: ecommerce
   voice_namespace: "acme_co__voice"
   kb_namespace: "acme_co__kb"
   google_docs_template_id: ""
   ai_phrase_threshold: 2
   kl_divergence_threshold: 0.5
   plagiarism_match_threshold: 10
   cta_default: "Start your free trial"
   taboo_phrases:
     - "best-in-class"
     - "world-class"
   ```
2. Seed 10–20 voice samples into the per-client Pinecone namespace (`VoiceRetriever.index_samples`). Without samples the system runs at low-confidence.
3. Seed KB facts into the per-client KB namespace (`KnowledgeBaseRetriever.index_facts`). Each fact needs `source_id`, `text`, `citation`. The drafter is **only** allowed to cite these — anything outside is rejected.
4. (Optional) Set `google_docs_template_id` if the client has a brand-styled template.

A test (`test_voice_retrieval_is_namespace_scoped`) verifies that client A's brief cannot retrieve from client B's namespace — voice bleed is a P0 invariant.

## Running locally

```bash
make install                     # create venv, install deps
make run                         # uvicorn on http://localhost:8000
```

Open `http://localhost:8000/` for the brief submission form, or POST JSON to `http://localhost:8000/api/briefs`:

```bash
curl -X POST http://localhost:8000/api/briefs \
  -H 'Content-Type: application/json' \
  -d '{
    "client_id": "fintech_demo",
    "topic": "How small businesses can prepare for an audit",
    "format": "blog",
    "keyword": "audit preparation",
    "length": "1500 words",
    "audience": "Small business owners with 5-50 employees",
    "cta": "Book a free 30-minute consultation",
    "brief_notes": "Conversational tone. Reference our 2024 SMB tax report."
  }'
```

Response shape:

```json
{
  "ok": true,
  "iterations": 1,
  "validator_history": [{"iteration": 0, "source_ok": true, "ai_ok": true, "voice_ok": true, ...}],
  "low_confidence": false,
  "flagged_reason": null,
  "assembled_location": "<google doc id OR local file path>",
  "banner": "AI FIRST-DRAFT — INTERNAL REVIEW ONLY"
}
```

`ok: false` with a non-null `flagged_reason` means the draft was either rejected by validators after `max_iterations` attempts or flagged by plagiarism — in either case the system does **not** assemble a Google Doc and the writer/editor should pick up manually.

### Testing

```bash
make test           # full suite (35 tests, ~2s)
make test-cov       # with coverage report
make lint
```

Tests run fully offline. The fake Anthropic client (`tests/fixtures/fakes.py`) drives the pipeline end-to-end without making any API calls. Pinecone, Copyscape, and Google Docs are stubbed via in-memory implementations.

## Troubleshooting

### Drafter returns `ok=False` with `Validators rejected the draft after N attempts`

The self-annealing validator loop hit the iteration cap. Inspect `validator_history` in the response — each entry tells you which validator failed. Common patterns:

- **`source_ok: False` repeating:** Claude is inventing stats. Either the KB is sparse for this brief, or the brief asks for numbers the KB doesn't contain. Either add KB facts or rewrite the brief to omit the stat.
- **`ai_ok: False` repeating:** the client's voice samples themselves use AI-tell phrases (the validator is configured to reject them anyway). Either prune the offending phrases from `ai_phrases.yaml` if they're false positives for this client, or accept a re-prompt cost.
- **`voice_ok: False` repeating:** KL divergence is consistently above threshold. Either raise the client's `kl_divergence_threshold` slightly or check whether the voice samples themselves are stylistically heterogeneous (no consistent fingerprint).

### `Plagiarism check flagged N matches`

Routine — Copyscape matched common phrasing. The draft was NOT saved to Google Docs. Review the flagged matches in the response; if they're idiom-level ("for the most part", "at the end of the day") raise `COPYSCAPE_MATCH_THRESHOLD`. If they're substantive, the writer should rewrite from scratch.

### `Voice samples for client A do not leak into client B draft` — verify this yourself

This is a P0 invariant and is asserted by `tests/test_voice_isolation.py`. If you ever suspect bleed: `client.assert_isolation(other_client_id)` raises a `PermissionError` on cross-client access, and both retrievers filter results by `client_id` defensively even if the namespace query somehow returns wrong data.

See [CLAUDE.md §7 Error Log](CLAUDE.md#7-error-log) for prior incidents and how they were resolved (currently one entry: voice-match validator calibration, 2026-05-17).
