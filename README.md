# AI-DLC Reference Architecture: Play 1 Three-Demo Realization on Google Cloud

Reference implementation demonstrating an end-to-end **10-Stage, Multi-Agent AI Development Lifecycle (AI-DLC)** on **Google Cloud's Gemini Platform** (*One universal agent, every surface, open platform*) across three connected live surfaces backed by a single real-time **Agentic Data Cloud** and **Modular Platform** backbone:

1. **Demo 1 (Stage 00 Control Tower on Cloud Run):** Real-time visual control plane mirroring a 10-stage SDLC Agent Graph with Tier 1/2/3 blast-radius human gates, `SHADOW > ASSIST > ACT` Eval Sentinel graduation (Trajectory Evals, Quality Flywheel, and BigQuery), **Unified Governance & Security** (SPIFFE Agent Identity, Agent Registry, Policy Gateway / **Model Armor**), multi-model **Model Garden** smart routing (**Gemini 4 Carbon / Neon / Hydrogen**, **Gemini 3.8 Flash**, and **Anthropic Claude Sonnet 5.5**), back-loop retry circuit breakers, and P0 hotfix fast-tracking.
2. **Demo 2 (Business Stakeholder Surface via Native Gemini Enterprise / Gemini for business):** Upstream Product, Design, and Commercialize workflows using the universal **Gemini** agent (with governed Skills and Workflow Builder) connected via **Shared Enterprise Context** (`aidlc-mcp-server`) publishing versioned Markdown contracts into Cloud Storage (`Context Steward`) and firing live Pub/Sub events.
3. **Demo 3 (Developer Stakeholder Surface via Google Antigravity):** Inner-loop Architect, Build, Verify, and Release execution on the `simpletelecom-buyflow` microservice using **Google Antigravity** (App, CLI & SDK, bundled with Gemini Enterprise and governed via Cloud Console admin controls and the Developer Tools Metrics Dashboard), connected to the exact same MCP server with repo-native rules/skills and maker-checker subagents.

## Component-Level Model Selection (GA/LTS)

| Component / Agent Role | GA/LTS Model | Vertex AI Model ID | Rationale |
| :--- | :--- | :--- | :--- |
| Stage 00 Orchestrator (`Play Conductor`, `Architecture Review`) | **Gemini 4 Carbon** | `gemini-4-carbon` | Long-horizon multi-step agentic orchestration and complex verification |
| Coding & Spec Synthesis (`Implementation`, `Spec Writer`, `PR Review`) | **Gemini 4 Neon** | `gemini-4-neon` | High-performance coding and analytical reasoning with 1M unified context |
| Fast Agentic Tool Execution (`Offer Modeler`, `Test Automation`) | **Gemini 4 Hydrogen** | `gemini-4-hydrogen` | Rapid everyday tool-use execution and strong instruction following |
| Multimodal & Batch Evaluation (`Eval Sentinel`, `CRO / A11y Audit`) | **Gemini 3.8 Flash** | `gemini-3.8-flash` | High-speed multimodal review and cost-efficient batch evaluation |
| Low-Latency Routing (`Gate Router`, Triage) | **Gemini 3.5 Flash-Lite** | `gemini-3.5-flash-lite` | Ultra-low-latency classification and high-QPS routing |
| Semantic Context Indexing (`Context Steward`) | **Gemini Embedding** | `gemini-embedding-001` | High-accuracy semantic indexing for RAG and artifact retrieval |
| Multi-Model Secondary Toggle (Model Garden) | **Claude Sonnet 5.5** | `claude-sonnet-5-5` | Enterprise multi-model choice under unified GCP governance and Model Armor |

## Quick Start (Argolis / GCP)

```bash
cp .env.example .env
chmod +x infra/01_bootstrap_argolis.sh
./infra/01_bootstrap_argolis.sh
```

## Disclaimers

* **Not an Officially Supported Google Product (T1):** This repository contains reference sample code and architectural demonstrations created for evaluation and educational purposes. It is not an officially supported Google product and is provided "as is" without warranties or SLAs.
* **Reference / Sample Code Only (T5):** Configurations, IAM bindings, and Cloud Run services are simplified for rapid demonstration. Before any production deployment, apply organization-specific security hardening, VPC Service Controls, least-privilege IAM, and compliance reviews.
* **Synthetic Data Only (T6):** All scenarios, customer personas (`SimpleTelecom` / `simpletelecom.com`), funnel metrics, and Buyflow offers in this repository are 100% synthetic. Do not commit proprietary, confidential, or personally identifiable information (PII).

## License

Copyright 2026 Google LLC. Licensed under the Apache License, Version 2.0. See [http://www.apache.org/licenses/LICENSE-2.0](http://www.apache.org/licenses/LICENSE-2.0).
