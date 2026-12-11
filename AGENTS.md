# AGENTS.md: Antigravity Build & Governance Rules

## 1. Mission & Architecture
This repository implements a **3-Demo AI-DLC Realization** on Google Cloud (`PROJECT_ID=aidlc-517320`, `REGION=us-central1`) built on **Gemini Enterprise**, **Gemini Agent**, **Google Antigravity 2.0**, and **Gemini Enterprise Agent Platform (GEAP)**:
1. **Demo 1 (`services/control-tower`):** Stage 00 Control Tower web app on Cloud Run.
2. **Demo 2 (Native Gemini Enterprise + Gemini Agent):** Configured against `services/aidlc-mcp-server` on Cloud Run.
3. **Demo 3 (`services/simpletelecom-buyflow`):** Buyflow checkout microservice developed, verified, and deployed via **Google Antigravity** using the same MCP server.

All three surfaces communicate over a real GCP Event Backbone: **Cloud Pub/Sub + Firestore (Native) + Versioned GCS (`Context Steward`) + BigQuery (`aidlc_telemetry`) + Gemini Enterprise Agent Platform (Model Garden, Evaluation SDK, Agent Identity/Policy) + Model Armor**.

## 2. Strict Model & Product Naming Policy (Dec 2026 GA/LTS Only)
- **Never use retired or deprecated models** (such as `gemini-2.5-pro`, `gemini-2.5-flash`, `gemini-3.5-flash`, `gemini-4-argon`, or `claude-sonnet-4-5`).
- **Use Component-Level GA/LTS Model Routing:**
  - Long-horizon orchestration / Stage 00: `gemini-4-carbon` (**Gemini 4 Carbon**)
  - Coding, specs, architectural reasoning: `gemini-4-neon` (**Gemini 4 Neon**)
  - Fast agentic tool execution: `gemini-4-hydrogen` (**Gemini 4 Hydrogen**)
  - Multimodal & batch evaluation: `gemini-3.8-flash` (**Gemini 3.8 Flash**)
  - Ultra-low-latency routing: `gemini-3.5-flash-lite` (**Gemini 3.5 Flash-Lite**)
  - Embeddings: `gemini-embedding-001` (**Gemini Embedding**)
  - 3P Multi-Model Garden toggle: `claude-sonnet-5-5` (**Claude Sonnet 5.5**, `region="global"`)
- **Official Product Names Only (per `Gemini Platform` Nov/Dec 2026 taxonomy):** Use **Gemini Platform**, **Gemini Enterprise** / **Gemini for business** (never "Agentspace"), **Gemini** universal agent / **Gemini Agent**, **Google Antigravity** (App, CLI & SDK; never legacy "Gemini Code Assist" for agentic IDE workflows), **Agent Development Kit (ADK)**, **Agentic Data Cloud**, **Agentic Threat Defense**, **Agent Registry / SPIFFE Agent Identity / Policy Gateway**, **Quality Flywheel**, and **Model Armor**.

## 3. Non-Negotiable Repository & Compliance Guardrails
- **Apache-2.0 License Headers:** Every source file (`.py`, `.sh`, `.sql`, `.js`, `.ts`) MUST begin with the standard `Copyright 2026 Google LLC` Apache-2.0 license header.
- **Zero Customer NDA Data:** Never mention real customer names, internal customer hostnames, or proprietary data anywhere in code, docs, tests, or commit messages. Use strictly `SimpleTelecom` (`simpletelecom.com`) synthetic data.
- **Never Commit Ignored Files:** `PLAN.md` and `.env` are git-ignored by design. Never force-add them (`git add -f`).
- **Pure `gcloud` CLI & Minimal Footprint:** Prefer pure `gcloud` CLI commands and managed serverless services (Cloud Run, Firestore, Pub/Sub, GCS, BigQuery) over heavy Terraform or VM infrastructure.

## 4. Execution, Spec-Driven & 4-Layer Security Discipline
- Read `PLAN.md` (local, git-ignored) for the phased build checklist (Phases 0 through 6).
- Complete one phase at a time and run its **Micro-Validation** (`pytest` + `tests/test_compliance.py`) before advancing.
- **Spec-Driven & Verification-Driven Generation (SDD + VDG):**
  1. Pin upstream requirements as bounded Markdown **Source Twins** under `.sdd/` with SHA-256 provenance.
  2. Enforce **Elephant-Goldfish maker-checker separation**: never rely on the same agent context that wrote code to approve it; run an isolated zero-context review pass against `.sdd/` + diff.
  3. Enforce the **Golden Provenance Rule**: verify Buyflow pricing/promo outputs against committed `testdata/output_golden.json` fixtures rather than trusting ad-hoc self-reported test runs.
- **4-Layer Secured Agentic SDLC:** Treat local hooks as guardrails (not a security sandbox), keep `aidlc-mcp-server` strictly IAM-authenticated, run **Model Armor** on artifact writes, and surface L1-L4 posture (Step 0 Harness, Agentic PR Review, **CodeMender**, **AVDH**) in Control Tower.
- Never hardcode secrets or API keys; use Application Default Credentials (ADC) and environment variables.
