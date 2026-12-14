# AI-DLC Product Documentation & Executive Demo Video Package

> **Engagement & Applicability Notice**: This directory contains non-production Google Cloud Customer Engineering reference documentation, video walkthroughs, and Apache-2.0 sample artifacts provided "AS IS" without warranty or SLA (`NOT OFFICIALLY SUPPORTED GOOGLE PRODUCTS`). References to Preview capabilities are governed by the Google Cloud Pre-GA Offerings Terms, and all FinOps / TCO figures represent illustrative, non-binding budgetary estimates.

## Contents

| Artifact | Format | Description |
| :--- | :--- | :--- |
| [`01_AI_DLC_Detailed_Architecture_Specification.pdf`](01_AI_DLC_Detailed_Architecture_Specification.pdf) | PDF | 10-stage multi-agent SDLC topology, Direct Cloud Run IAP + ES256 JWT security, outbound `PubSubPullBridge` SSE bus, 9-tool FastMCP contract, 4-Layer Secured Agentic SDLC, and SDD/VDG schemas. |
| [`02_AI_DLC_Web_UI_and_Persona_Users_Guide.pdf`](02_AI_DLC_Web_UI_and_Persona_Users_Guide.pdf) | PDF | Interactive operator manual across Business Originators (`Gemini Enterprise`), Governance Stewards (`Stage 00 Control Tower`), Developers (`Google Antigravity 2.0`), and Customers (`SimpleTelecom Buyflow v2`). |
| [`03_AI_DLC_Deployment_and_Operations_Guide.pdf`](03_AI_DLC_Deployment_and_Operations_Guide.pdf) | PDF | Serverless `gcloud` provisioning (`infra/00..04`), Direct Cloud Run `--iap` setup, Gemini Enterprise (`PROVISION_INTENT_SOBI`) + Agent Registry configuration, and operational runbooks. |
| [`04_AI_DLC_Platform_Value_and_SDLC_Comparison.pdf`](04_AI_DLC_Platform_Value_and_SDLC_Comparison.pdf) | PDF | 10-stage comparison vs. stitched 3rd-party SDLC toolchains, Right-Sized Track gate collapse (`1/4/7` vs. `41` legacy gates), L1–L4 security differentiators, FinOps TCO, and 6-to-8 week Q1 MVP roadmap. |
| [`05_AI_DLC_4_Persona_Executive_Demo_1080p.mp4`](05_AI_DLC_4_Persona_Executive_Demo_1080p.mp4) | MP4 (`1080p`, `<50 MB`) | **8m 17s End-to-End 4-Persona Executive Walkthrough Video** narrated in plain-English executive language with Google Cloud `Chirp3-HD` (`en-US-Chirp3-HD-Charon`), featuring two-tier value + architectural proof overlays, 50/50 live cross-surface split-screens, and the 4-column AI-DLC architecture swimlane. |
| [`05_AI_DLC_4_Persona_Executive_Demo_1080p.vtt`](05_AI_DLC_4_Persona_Executive_Demo_1080p.vtt) / [`.srt`](05_AI_DLC_4_Persona_Executive_Demo_1080p.srt) | WebVTT / SubRip | Sample-accurate toggleable soft-caption tracks synchronized to all 26 full walkthrough beats so subtitles never cover bottom UI controls. |
| [`06_AI_DLC_Executive_Teaser_1080p.mp4`](06_AI_DLC_Executive_Teaser_1080p.mp4) | MP4 (`1080p`, `<15 MB`) | **2m 19s Pre-Meeting Executive Teaser Trailer** across 9 high-impact beats (problem hook, 3 live split-screen persona handoffs, independent clean-slate AI review + 15/15 locked pricing checks, and 6-to-8 week pilot path) ideal for sharing ahead of onsite executive sessions. |
| [`06_AI_DLC_Executive_Teaser_1080p.vtt`](06_AI_DLC_Executive_Teaser_1080p.vtt) / [`.srt`](06_AI_DLC_Executive_Teaser_1080p.srt) | WebVTT / SubRip | Sample-accurate toggleable soft-caption tracks synchronized to all 9 pre-meeting teaser beats. |

## Reproducing the 4K UHD & 1080p Full Walkthrough and Pre-Meeting Teaser Videos

To regenerate both the **4K UHD (`3840x2160` @ `30 fps`)** masters and the **`<50 MB` / `<15 MB` `1080p` (`1920x1080` @ `30 fps`)** repository editions against a live sandbox project:

```bash
# Copyright 2026 Google LLC
# SPDX-License-Identifier: Apache-2.0

BUILD_DIR="$(mktemp -d)"
.venv/bin/python scripts/generate_demo_video.py \
  --build-dir "${BUILD_DIR}" \
  --output-4k "${BUILD_DIR}/AI_DLC_4_Persona_Executive_Demo_4K_UHD.mp4" \
  --output-1080p product-documentation/05_AI_DLC_4_Persona_Executive_Demo_1080p.mp4 \
  --output-teaser-4k "${BUILD_DIR}/AI_DLC_Executive_Teaser_4K_UHD.mp4" \
  --output-teaser-1080p product-documentation/06_AI_DLC_Executive_Teaser_1080p.mp4 \
  --project-id "${PROJECT_ID}"
```
