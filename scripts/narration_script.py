# Copyright 2026 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Synthesize the 8-Scene Chirp3-HD Principal Architect voiceover and captions.

Uses Google Cloud Text-to-Speech v1 (`en-US-Chirp3-HD-Charon`, 24 kHz LINEAR16)
to synthesize 26 broadcast narration beats across 5 executive chapters, assemble
a sample-accurate master WAV track, and emit synchronized WebVTT (.vtt), SubRip
(.srt), and `timeline_audio.json` metadata with zero audio/caption drift.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import subprocess
import wave
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import httpx

SAMPLE_RATE_HZ = 24000
SAMPLE_WIDTH_BYTES = 2
NUM_CHANNELS = 1
DEFAULT_VOICE_NAME = "en-US-Chirp3-HD-Charon"

CHAPTER_PILLS: list[str] = [
    "01 · Define & Context Steward",
    "02 · Security & Governance",
    "03 · Build & VDG Proof",
    "04 · Eval Sentinel & Release",
    "05 · Buyflow & P0 Operate",
]


@dataclass(frozen=True)
class NarrationBeat:
    """Single timed voiceover beat mapped to a visual scene and callout pill."""

    beat_id: str
    scene_index: int
    chapter_completed_count: int
    active_chapter_index: int  # 0..4, or -1 on intro/outro bookends
    persona_label: str
    pill_tag: str
    pill_title: str
    pill_subtitle: str
    spoken_text: str
    caption_text: str
    pause_after_sec: float = 0.85


NARRATION_BEATS: list[NarrationBeat] = [
    # ------------------------------------------------------------------
    # SCENE 0: Opening Executive Bookend (Beats 01–02)
    # ------------------------------------------------------------------
    NarrationBeat(
        beat_id="b01_intro_hook",
        scene_index=0,
        chapter_completed_count=0,
        active_chapter_index=-1,
        persona_label="Executive Overview · Google Cloud Gemini Platform",
        pill_tag="",
        pill_title="",
        pill_subtitle="",
        spoken_text=(
            "Goodbye forty-one gate re-typing. Hello zero-retype AI-DLC. "
            "In enterprise software delivery, promising agentic pilots stall when "
            "product managers, security reviewers, developers, and site reliability "
            "teams still copy and paste specifications across disconnected tools."
        ),
        caption_text=(
            "Goodbye 41-gate re-typing. Hello Zero-Retype AI-DLC — eliminating manual "
            "copy-paste handoffs across Product, Governance, Engineering, and SRE."
        ),
        pause_after_sec=0.80,
    ),
    NarrationBeat(
        beat_id="b02_intro_roadmap",
        scene_index=0,
        chapter_completed_count=0,
        active_chapter_index=-1,
        persona_label="Executive Overview · 4 Connected Persona Surfaces",
        pill_tag="",
        pill_title="",
        pill_subtitle="",
        spoken_text=(
            "Over the next nine minutes, you will walk through a live ten-stage "
            "AI Development Lifecycle on Google Cloud's Gemini Platform for SimpleTelecom. "
            "You will experience all four persona surfaces—Gemini Enterprise, Stage Zero "
            "Control Tower, Google Antigravity, and the live SimpleTelecom Buyflow—sharing "
            "one cryptographic Context Steward and Agentic Data Cloud."
        ),
        caption_text=(
            "Live 10-stage walkthrough across Gemini Enterprise, Stage 00 Control Tower, "
            "Google Antigravity, and SimpleTelecom Buyflow on one Context Steward."
        ),
        pause_after_sec=1.10,
    ),
    # ------------------------------------------------------------------
    # SCENE 1: Stage 00 Control Tower Fleet & 4-Layer Security (Beats 03–05)
    # ------------------------------------------------------------------
    NarrationBeat(
        beat_id="b03_tower_iap_fleet",
        scene_index=1,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 2 · Governance Steward (Stage 00 Control Tower)",
        pill_tag="DIRECT CLOUD RUN IAP",
        pill_title="Zero-Proxy Browser SSO + ES256 JWT",
        pill_subtitle="Compact <=33vh 4-SVG Fleet Mini-Dashboard",
        spoken_text=(
            "We begin in Stage Zero Control Tower, running serverless on Cloud Run behind "
            "Direct Identity-Aware Proxy with signed E S two-fifty-six JWT verification. "
            "At the top, a compact fleet dashboard renders four live telemetry views: "
            "pipeline distribution, DORA lead time and recovery trends, Eval Sentinel "
            "autonomy tiers, and our four-layer security posture."
        ),
        caption_text=(
            "Stage 00 Control Tower runs on Cloud Run behind Direct IAP with ES256 JWT "
            "verification and a compact 4-SVG Fleet Operations mini-dashboard."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b04_tower_table_scale",
        scene_index=1,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 2 · Portfolio Workflow Table",
        pill_tag="PERSISTENT WORKFLOW FLEET",
        pill_title="Multi-Instance Governance Table",
        pill_subtitle="Active Releases · Linked P0 Hotfixes · Halted Experiments",
        spoken_text=(
            "Unlike single-pipeline demos, Control Tower governs an entire portfolio of "
            "persistent workflow instances. Stakeholders sort and filter across our active "
            "SimpleTelecom twenty-five dollar bundle release, a completed child P-zero "
            "hotfix, a halted deep-track experiment, and historical superseded releases—"
            "all synchronized over live Server-Sent Events."
        ),
        caption_text=(
            "Persistent multi-instance table tracks active releases, linked child P0 hotfixes, "
            "halted DEEP experiments, and superseded history via live SSE."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b05_tower_four_layer",
        scene_index=1,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 2 · 4-Layer Secured Agentic SDLC",
        pill_tag="4-LAYER AGENTIC SECURITY",
        pill_title="L1 Harness · L2 Goldfish · L3 Armor · L4 AVDH",
        pill_subtitle="Defense-in-Depth Across Local, PR, Runtime & Pre-Prod",
        spoken_text=(
            "Every workflow is protected by four defense-in-depth layers: Layer One Step Zero "
            "repo guardrails, Layer Two Elephant-Goldfish zero-context pull-request review, "
            "Layer Three CodeMender, Vertex Model Armor, and IAM-authenticated MCP, and "
            "Layer Four pre-production autonomous red-teaming before Stage Seven release."
        ),
        caption_text=(
            "4-Layer Security: L1 Step 0 Harness, L2 Elephant-Goldfish PR Review, "
            "L3 CodeMender + Model Armor + IAM MCP, and L4 AVDH Pre-Prod Red Teaming."
        ),
        pause_after_sec=1.05,
    ),
    # ------------------------------------------------------------------
    # SCENE 2: 50/50 Split Proof #1 — Gemini Enterprise PM <-> Control Tower (Beats 06–09)
    # ------------------------------------------------------------------
    NarrationBeat(
        beat_id="b06_split1_pm_grounding",
        scene_index=2,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 1 · Business PM (Gemini Enterprise ↔ Control Tower)",
        pill_tag="50/50 LIVE SPLIT-SCREEN",
        pill_title="Gemini Enterprise Left ↔ Control Tower Right",
        pill_subtitle="Grounded on 3 Q4 SimpleTelecom Cloud Storage Briefs",
        spoken_text=(
            "Now watch our first side-by-side live proof. On the left is Gemini Enterprise, "
            "where Product Manager Maya Chen grounds Gemini Agent on three SimpleTelecom "
            "discovery reports—revealing a thirty-eight percent checkout drop-off at Step "
            "Three. On the right is Stage Zero Control Tower, listening live with zero reload."
        ),
        caption_text=(
            "Split-Screen Proof #1: PM Maya Chen in Gemini Enterprise (left) grounds on "
            "Q4 SimpleTelecom funnel briefs while Control Tower listens live (right)."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b07_split1_create_publish",
        scene_index=2,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 1 · Context Steward MCP Origination",
        pill_tag="ZERO-RETYPE MCP",
        pill_title="create_workflow_instance + publish_artifact",
        pill_subtitle="Inline Model Armor Pass · Versioned GCS + SHA-256 Digest",
        spoken_text=(
            "Maya asks Gemini Agent to launch a new Q-One thirty-dollar Fiber plus five-G "
            "loyalty promo for eighteen months. Through our authenticated MCP connector, "
            "Gemini Agent creates a persistent workflow instance, synthesizes the grounded "
            "Markdown PRD, screens it inline through Vertex Model Armor, and pins a "
            "SHA-two-fifty-six versioned contract to Cloud Storage."
        ),
        caption_text=(
            "Gemini Agent calls create_workflow_instance and publish_artifact via MCP — "
            "passing Model Armor and pinning a SHA-256 Markdown PRD in Cloud Storage."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b08_split1_sse_arrival",
        scene_index=2,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 1 → Persona 2 · Outbound Pub/Sub Pull to SSE",
        pill_tag="SUB-SECOND SSE STREAM",
        pill_title="Outbound Pub/Sub Pull → Row #1 Live Insert",
        pill_subtitle="Gate P1.3 Queued Automatically · Zero Copy-Paste",
        spoken_text=(
            "Simultaneously, Gemini Agent opens Tier Two commercial gate P-one-dot-three. "
            "Look at the right pane: Control Tower's outbound Pub/Sub bridge streams the "
            "new workflow straight into Row One, lights up the live green event banner, "
            "and updates the fleet donut chart instantaneously—without touching refresh."
        ),
        caption_text=(
            "Gate P1.3 opens via MCP and streams via Pub/Sub into Row #1 of Control Tower "
            "with a live green SSE banner and updated SVG fleet telemetry."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b09_split1_expand_prd",
        scene_index=2,
        chapter_completed_count=1,
        active_chapter_index=0,
        persona_label="Persona 2 · 10-Stage Accordion & SHA-256 PRD Inspection",
        pill_tag="CRYPTOGRAPHIC LINEAGE",
        pill_title="10 Expandable Stage Accordions",
        pill_subtitle="Exact Markdown Contract & SHA-256 Verified In-Place",
        spoken_text=(
            "Expanding the new workflow row reveals all ten lifecycle stage accordions. "
            "Inside Stage Two Define, reviewers inspect the exact Markdown PRD, thirty-dollar "
            "promo truth table, and cryptographic SHA-two-fifty-six hash that Maya just "
            "published from Gemini Enterprise."
        ),
        caption_text=(
            "Expanding the workflow row reveals all 10 stage accordions and the exact "
            "SHA-256-verified Markdown PRD inside Stage 02 Define."
        ),
        pause_after_sec=1.05,
    ),
    # ------------------------------------------------------------------
    # SCENE 3: Tier 2 Gate, Right-Sized Tracks, Model Garden & Model Armor (Beats 10–13)
    # ------------------------------------------------------------------
    NarrationBeat(
        beat_id="b10_gov_p13_approve",
        scene_index=3,
        chapter_completed_count=1,
        active_chapter_index=1,
        persona_label="Persona 2 · Blast-Radius Tiered Governance",
        pill_tag="BLAST-RADIUS TIERING",
        pill_title="Tier 1 Auto-Pass · Tier 2 Async SLA Approval",
        pill_subtitle="BigQuery gate_decisions Audit Trail Written Live",
        spoken_text=(
            "Governance in AI-DLC scales with blast radius instead of forcing forty-one "
            "manual sign-offs. Product Lead Maya Chen approves Tier Two gate P-one-dot-three "
            "in one click, logging the rationale to BigQuery, while low-risk Tier One "
            "design checks auto-pass with zero queue wait and full auditability."
        ),
        caption_text=(
            "Tier 2 gate P1.3 approves in 1 click with BigQuery audit logging, while "
            "low-risk Tier 1 checks auto-pass with zero wait time."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b11_gov_tracks_drawer",
        scene_index=3,
        chapter_completed_count=1,
        active_chapter_index=1,
        persona_label="Persona 2 · Fleet Steward Slide-Over Controls",
        pill_tag="RIGHT-SIZED TRACKS",
        pill_title="FAST (0 Pauses) · STANDARD (1) · DEEP (3)",
        pill_subtitle="Replaces 41 Sequential Legacy Gates with Risk-Tiered Flow",
        spoken_text=(
            "Opening the Fleet Controls drawer, stewards right-size ceremony per play: "
            "Fast Track runs zero synchronous pauses for copy tweaks, Standard Track "
            "enforces one dual release lock for commercial promos, and Deep Track adds "
            "mandatory pre-prod exploit simulation for schema or auth changes."
        ),
        caption_text=(
            "Fleet Controls switch cleanly between FAST (0 sync pauses), STANDARD (1 pause), "
            "and DEEP (3 pauses + mandatory L4 AVDH red-teaming)."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b12_gov_model_garden",
        scene_index=3,
        chapter_completed_count=1,
        active_chapter_index=1,
        persona_label="Persona 2 · Vertex AI Model Garden Routing",
        pill_tag="OPEN MODEL GARDEN",
        pill_title="Gemini 4 Carbon/Neon ↔ Claude Sonnet 5.5",
        pill_subtitle="Component-Level Routing + Automatic Zero-Downtime Fallback",
        spoken_text=(
            "On Google Cloud's open platform, each agent role uses the optimal GA model—"
            "Gemini Four Carbon for orchestration, Gemini Four Neon for coding and clean-room "
            "review, Gemini Three-Point-Eight Flash for evaluations, and one-click switching "
            "to Anthropic Claude Sonnet Five-Point-Five in global with automatic fallback."
        ),
        caption_text=(
            "Vertex AI Model Garden pairs Gemini 4 Carbon, Neon, Hydrogen, and 3.8 Flash "
            "with 1-click Claude Sonnet 5.5 routing and resilient fallback."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b13_gov_model_armor",
        scene_index=3,
        chapter_completed_count=2,
        active_chapter_index=1,
        persona_label="Persona 2 · Inline Vertex Model Armor Defense",
        pill_tag="INLINE POLICY GUARD",
        pill_title="Vertex Model Armor (aidlc-policy-guard)",
        pill_subtitle="Blocks SSN/Card PII & Prompt Injection Before Storage",
        spoken_text=(
            "Before any artifact touches Cloud Storage, Vertex Model Armor inspects every "
            "payload. Submitting a prompt injection with synthetic customer social security "
            "and card numbers triggers an immediate policy block, refuses storage, and "
            "streams a red alert into the live Model Armor audit feed."
        ),
        caption_text=(
            "Vertex Model Armor intercepts PII and prompt-injection payloads inline — "
            "refusing GCS writes and logging BLOCKED events in real time."
        ),
        pause_after_sec=1.05,
    ),
    # ------------------------------------------------------------------
    # SCENE 4: 50/50 Split Proof #2 — Antigravity IDE/CLI <-> Control Tower (Beats 14–17)
    # ------------------------------------------------------------------
    NarrationBeat(
        beat_id="b14_split2_pull_spec",
        scene_index=4,
        chapter_completed_count=2,
        active_chapter_index=2,
        persona_label="Persona 3 · Developer (Google Antigravity 2.0 ↔ Control Tower)",
        pill_tag="SPEC-DRIVEN DEVELOPMENT",
        pill_title="/pull-play-spec → .sdd/source_twins/",
        pill_subtitle="SHA-256 Contract Pinned Directly Into Git Workspace",
        spoken_text=(
            "In our second split-screen proof, Staff Engineer Devon Patel works in Google "
            "Antigravity Two-Point-Zero on the left while Control Tower tracks Stages Four "
            "through Six on the right. Running pull-play-spec fetches Maya's exact PRD over "
            "IAM-authenticated MCP and pins SHA-two-fifty-six Source Twins into dot-S-D-D."
        ),
        caption_text=(
            "Split-Screen Proof #2: Developer runs /pull-play-spec in Google Antigravity "
            "to pin SHA-256-verified .sdd/source_twins/ contracts from Context Steward."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b15_split2_nondestructive_sse",
        scene_index=4,
        chapter_completed_count=2,
        active_chapter_index=2,
        persona_label="Persona 3 → Persona 2 · Concurrent Multi-Persona Editing",
        pill_tag="NON-DESTRUCTIVE SSE",
        pill_title="Live Stage 05 Build Update Without Input Loss",
        pill_subtitle="Targeted DOM Patching Preserves Active Reviewer Edits",
        spoken_text=(
            "Notice what happens when an architect types review notes in Stage Four on the "
            "right at the exact moment Antigravity publishes Stage Five Build completion on "
            "the left: Stage Five flips green via live SSE while the architect's active "
            "cursor and unsaved text remain completely untouched."
        ),
        caption_text=(
            "When Antigravity streams Stage 05 Build COMPLETED via MCP, Control Tower "
            "patches Stage 05 live without clobbering active Stage 04 input fields."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b16_split2_goldfish_review",
        scene_index=4,
        chapter_completed_count=2,
        active_chapter_index=2,
        persona_label="Persona 3 · Layer 2 Elephant-Goldfish Zero-Context Review",
        pill_tag="ELEPHANT-GOLDFISH",
        pill_title="Zero-Context Maker-Checker PR Audit",
        pill_subtitle="Audits Only git diff + .sdd/ Twins · Zero Builder Bias",
        spoken_text=(
            "To eliminate builder self-confirmation bias, Antigravity invokes our Elephant-"
            "Goldfish maker-checker skill. A fresh zero-context Gemini Four Neon reviewer—"
            "with zero access to the builder's chat history—audits only the git diff, strict "
            "Content Security Policy rules, and pinned Source Twin contracts."
        ),
        caption_text=(
            "Elephant-Goldfish maker-checker spawns a fresh zero-context Gemini 4 Neon "
            "reviewer inspecting only git diff and .sdd/ contracts."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b17_split2_vdg_goldens",
        scene_index=4,
        chapter_completed_count=3,
        active_chapter_index=2,
        persona_label="Persona 3 · Verification-Driven Generation (15/15 VDG)",
        pill_tag="VDG GOLDEN PROVENANCE",
        pill_title="15 / 15 Human-Approved Pricing Vectors PASS",
        pill_subtitle="Agent Cannot Mutate output_golden.json Expectations",
        spoken_text=(
            "Next, Verification-Driven Generation executes fifteen human-approved pricing "
            "and eligibility golden vectors in pytest. Under our Golden Provenance Rule, "
            "the coding agent is forbidden from editing expected outputs—all fifteen "
            "combinations pass deterministically to penny precision."
        ),
        caption_text=(
            "15/15 human-approved VDG pricing vectors pass in pytest — enforcing the "
            "Golden Provenance Rule to penny-accurate commercial precision."
        ),
        pause_after_sec=1.05,
    ),
    # ------------------------------------------------------------------
    # SCENE 5: Circuit Breaker, Eval Sentinel & Tier 3 Split Release (Beats 18–21)
    # ------------------------------------------------------------------
    NarrationBeat(
        beat_id="b18_rel_circuit_breaker",
        scene_index=5,
        chapter_completed_count=3,
        active_chapter_index=3,
        persona_label="Persona 2 · Stage 06 Verify 2-Retry Circuit Breaker",
        pill_tag="BOUNDED SELF-HEALING",
        pill_title="Verify → Build 2-Retry Cap + P1.CB Escalation",
        pill_subtitle="Prevents Runaway Token Loops on Persistent Failures",
        spoken_text=(
            "What if automated verification fails? AI-DLC enforces a strict two-retry "
            "circuit breaker. Retries one and two loop back to Stage Five Build for "
            "autonomous repair, while a third consecutive failure trips circuit breaker "
            "P-one-dot-C-B—halting runaway loops and escalating cleanly to VP Engineering."
        ),
        caption_text=(
            "Verify -> Build circuit breaker caps autonomous self-healing at 2 retries; "
            "failure #3 trips P1.CB for human VP Engineering sign-off."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b19_rel_eval_sentinel",
        scene_index=5,
        chapter_completed_count=3,
        active_chapter_index=3,
        persona_label="Persona 2 · Eval Sentinel & Quality Flywheel",
        pill_tag="EARNED AUTONOMY",
        pill_title="SHADOW → ASSIST (>=20, 85%) → ACT (>=50, 92%)",
        pill_subtitle="Streaming Gemini 3.8 Flash Rubric Scores in BigQuery",
        spoken_text=(
            "In our Quality Flywheel, agents earn autonomy through measurable proof. "
            "Streaming a Shadow Eval batch with Gemini Three-Point-Eight Flash promotes "
            "Spec Writer from Shadow to Assist past twenty runs and eighty-five percent "
            "agreement, and graduates Offer Modeler to Act past fifty runs with executive sign-off."
        ),
        caption_text=(
            "Eval Sentinel streams Gemini 3.8 Flash rubric scores to BigQuery, graduating "
            "Spec Writer (SHADOW -> ASSIST) and Offer Modeler (ASSIST -> ACT)."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b20_rel_tier3_dual_lock",
        scene_index=5,
        chapter_completed_count=3,
        active_chapter_index=3,
        persona_label="Persona 2 · Tier 3 Split Dual Sign-Off (P1.6_PM + P1.6_ARCH)",
        pill_tag="TIER 3 DUAL LOCK",
        pill_title="1/2 Approved Stays PAUSED · 2/2 Releases Gate",
        pill_subtitle="Requires Both Product Lead & Staff Architect Consensus",
        spoken_text=(
            "Before production release, Tier Three enforces a split dual lock. When Product "
            "Lead Maya Chen approves P-one-dot-six-P-M, the workflow intentionally stays "
            "paused at one-of-two approved. Only when Staff Architect Devon Patel signs "
            "P-one-dot-six-Arch does the dual lock release."
        ),
        caption_text=(
            "Tier 3 Dual Lock: approving P1.6_PM alone holds the play in PAUSED_GATE (1/2) "
            "until Staff Architect signs P1.6_ARCH (2/2 Released)."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b21_rel_stage07_promote",
        scene_index=5,
        chapter_completed_count=4,
        active_chapter_index=3,
        persona_label="Persona 2 · Stage 07 Governed Release Promotion",
        pill_tag="GOVERNED RELEASE",
        pill_title="Change Ticket CHG-2026-4410 Promoted Live",
        pill_subtitle="Atomic Firestore active_release Switch + Audit Lineage",
        spoken_text=(
            "With both Tier Three locks green, Stage Seven Release validates change ticket "
            "format C-H-G-twenty-twenty-six-forty-four-ten and promotes our new thirty-dollar "
            "promo to the active SimpleTelecom Buyflow release—cleanly superseding the "
            "prior release with full cryptographic lineage."
        ),
        caption_text=(
            "Stage 07 validates CHG-2026-4410 and atomically promotes the new -$30/mo "
            "18-month promo to the active governed Buyflow release."
        ),
        pause_after_sec=1.05,
    ),
    # ------------------------------------------------------------------
    # SCENE 6: 50/50 Split Proof #3 — Customer Buyflow v2 <-> Stage 09 & P0 Hotfix (Beats 22–24)
    # ------------------------------------------------------------------
    NarrationBeat(
        beat_id="b22_split3_buyflow_quote",
        scene_index=6,
        chapter_completed_count=4,
        active_chapter_index=4,
        persona_label="Persona 4 · Customer Checkout (SimpleTelecom Buyflow v2 ↔ Stage 09)",
        pill_tag="DYNAMIC GOVERNED UI",
        pill_title="Buyflow v2 Reflects -$30/mo · 18-Mo Release Live",
        pill_subtitle="Fiber 500 + Unlimited 5G + Auto-Pay = $74.99/mo",
        spoken_text=(
            "Now see our third split-screen proof. On the left, a customer opens the "
            "IAP-protected SimpleTelecom Buyflow, which immediately reflects the newly "
            "governed thirty-dollar, eighteen-month release. Selecting Fiber Five-Hundred, "
            "Unlimited five-G Mobile, and Paperless Auto-Pay computes thirty dollars off "
            "for a seventy-four ninety-nine monthly total."
        ),
        caption_text=(
            "Split-Screen Proof #3: SimpleTelecom Buyflow v2 dynamically applies the "
            "governed -$30/mo 18-month promo ($74.99/mo total)."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b23_split3_checkout_sse",
        scene_index=6,
        chapter_completed_count=4,
        active_chapter_index=4,
        persona_label="Persona 4 → Persona 2 · Live Stage 09 Conversion Telemetry",
        pill_tag="CLOSED-LOOP TELEMETRY",
        pill_title="Order Confirmation → Stage 09 Operate via SSE",
        pill_subtitle="Zero-Reload Conversion & Revenue Attribution in BigQuery",
        spoken_text=(
            "When customer Alex Rivera completes the order on the left, Buyflow emits a "
            "governed Stage Nine Operate event to Pub/Sub and BigQuery. Within milliseconds "
            "on the right, Control Tower's live banner announces the new order and appends "
            "it directly into Stage Nine conversion telemetry."
        ),
        caption_text=(
            "Submitting Alex Rivera's order streams the live ST-* confirmation straight "
            "into Control Tower Stage 09 Operate via Pub/Sub and SSE."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b24_split3_p0_hotfix",
        scene_index=6,
        chapter_completed_count=5,
        active_chapter_index=4,
        persona_label="Persona 2 · Guardrail Watch P0 Hotfix Fast-Track",
        pill_tag="P0 HOTFIX FAST-TRACK",
        pill_title="Linked Child WF-* Skips Stages 01–04 → 05 Build",
        pill_subtitle="L4 AVDH Retest Flagged · 12.5m MTTR Logged to DORA",
        spoken_text=(
            "Finally, if Guardrail Watch detects a fifteen percent conversion drop in "
            "production, triggering a P-zero breach spawns a linked child hotfix workflow—"
            "preserving our active release history, bypassing Stages One through Four "
            "straight to Stage Five Build, and mandating post-hoc security re-verification."
        ),
        caption_text=(
            "Guardrail Watch P0 breach spawns a linked child WF-* row that bypasses "
            "Stages 01-04 straight to 05 Build with post-hoc audit controls."
        ),
        pause_after_sec=1.10,
    ),
    # ------------------------------------------------------------------
    # SCENE 7: MVP Readout, 4-Column Architecture Cut-In & Closing Bookend (Beats 25–26)
    # ------------------------------------------------------------------
    NarrationBeat(
        beat_id="b25_arch_and_mvp",
        scene_index=7,
        chapter_completed_count=5,
        active_chapter_index=4,
        persona_label="Executive Synthesis · 4-Column Reference Architecture & Q1 MVP",
        pill_tag="UNIFIED GEMINI PLATFORM",
        pill_title="4 Persona Surfaces · 1 Context Steward · 4 Security Layers",
        pill_subtitle="6-to-8 Week Enterprise MVP Rollout Path",
        spoken_text=(
            "Stepping back to the complete architecture, every capability you just saw "
            "connects four persona surfaces through one IAM-governed Context Steward, four "
            "security layers, and a BigQuery Quality Flywheel—packaged with a pragmatic "
            "six-to-eight week Q-One enterprise MVP rollout path."
        ),
        caption_text=(
            "Complete 4-column Google Cloud AI-DLC architecture uniting all 4 personas, "
            "4-Layer Security, VDG Goldens, and a 6-to-8 week MVP rollout plan."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b26_outro_bookend",
        scene_index=7,
        chapter_completed_count=5,
        active_chapter_index=-1,
        persona_label="Executive Summary · Goodbye 41-Gate Re-Typing",
        pill_tag="",
        pill_title="",
        pill_subtitle="",
        spoken_text=(
            "Zero re-typing from discovery to production. Right-sized blast-radius "
            "governance. Zero-context Elephant-Goldfish reviews with penny-accurate VDG "
            "goldens, and earned autonomy on Google Cloud's Gemini Platform. "
            "Thank you for watching."
        ),
        caption_text=(
            "Zero-Retype Context Steward · Right-Sized Tiered Gates · Elephant-Goldfish + "
            "VDG Goldens · Earned Autonomy on Google Cloud's Gemini Platform."
        ),
        pause_after_sec=1.20,
    ),
]


def _gcloud_access_token() -> str:
    env = dict(os.environ)
    existing = env.get("CLOUDSDK_METRICS_ENVIRONMENT", "").strip()
    env["CLOUDSDK_METRICS_ENVIRONMENT"] = (
        f"{existing} datacloud.antigravity".strip()
    )
    proc = subprocess.run(
        ["gcloud", "auth", "print-access-token"],
        check=True,
        capture_output=True,
        text=True,
        env=env,
        timeout=20,
    )
    return proc.stdout.strip()


def _extract_pcm_from_wav_or_raw(raw_bytes: bytes) -> bytes:
    """Return raw 16-bit mono PCM frames whether Cloud TTS returned WAV header or raw PCM."""
    if raw_bytes[:4] == b"RIFF" and raw_bytes[8:12] == b"WAVE":
        import io

        with wave.open(io.BytesIO(raw_bytes), "rb") as wf:
            assert wf.getnchannels() == NUM_CHANNELS, f"Expected mono WAV, got {wf.getnchannels()}"
            assert wf.getsampwidth() == SAMPLE_WIDTH_BYTES, f"Expected 16-bit WAV, got {wf.getsampwidth()}"
            return wf.readframes(wf.getnframes())
    return raw_bytes


def _write_wav(path: Path, pcm_bytes: bytes, sample_rate: int = SAMPLE_RATE_HZ) -> float:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(NUM_CHANNELS)
        wf.setsampwidth(SAMPLE_WIDTH_BYTES)
        wf.setframerate(sample_rate)
        wf.writeframes(pcm_bytes)
    num_samples = len(pcm_bytes) // (SAMPLE_WIDTH_BYTES * NUM_CHANNELS)
    return num_samples / float(sample_rate)


def _read_wav_pcm(path: Path) -> tuple[bytes, float]:
    with wave.open(str(path), "rb") as wf:
        frames = wf.readframes(wf.getnframes())
        dur = wf.getnframes() / float(wf.getframerate())
    return frames, dur


def _format_vtt_ts(seconds: float) -> str:
    total_ms = int(round(max(0.0, seconds) * 1000))
    hh = total_ms // 3_600_000
    rem = total_ms % 3_600_000
    mm = rem // 60_000
    rem %= 60_000
    ss = rem // 1000
    ms = rem % 1000
    return f"{hh:02d}:{mm:02d}:{ss:02d}.{ms:03d}"


def _format_srt_ts(seconds: float) -> str:
    return _format_vtt_ts(seconds).replace(".", ",")


def synthesize_narration(
    build_dir: Path,
    project_id: str,
    voice_name: str = DEFAULT_VOICE_NAME,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Synthesize all 26 Chirp3-HD beats, master WAV, WebVTT, SRT, and timing JSON."""
    beats_dir = build_dir / "audio_beats"
    beats_dir.mkdir(parents=True, exist_ok=True)

    token = _gcloud_access_token()
    headers = {
        "Authorization": f"Bearer {token}",
        "X-Goog-User-Project": project_id,
        "Content-Type": "application/json",
    }

    lead_in_sec = 0.45
    master_pcm = bytearray(int(round(lead_in_sec * SAMPLE_RATE_HZ)) * SAMPLE_WIDTH_BYTES)
    cursor_sec = lead_in_sec

    timed_beats: list[dict[str, Any]] = []
    vtt_lines = ["WEBVTT", ""]
    srt_lines: list[str] = []

    with httpx.Client(timeout=60.0) as client:
        for idx, beat in enumerate(NARRATION_BEATS, start=1):
            cache_key = hashlib.sha256(
                f"{voice_name}|{SAMPLE_RATE_HZ}|{beat.spoken_text}".encode("utf-8")
            ).hexdigest()[:16]
            wav_path = beats_dir / f"{idx:02d}_{beat.beat_id}_{cache_key}.wav"

            if use_cache and wav_path.is_file() and wav_path.stat().st_size > 1024:
                pcm_bytes, spoken_dur = _read_wav_pcm(wav_path)
            else:
                payload = {
                    "input": {"text": beat.spoken_text},
                    "voice": {"languageCode": "en-US", "name": voice_name},
                    "audioConfig": {
                        "audioEncoding": "LINEAR16",
                        "sampleRateHertz": SAMPLE_RATE_HZ,
                    },
                }
                resp = client.post(
                    "https://texttospeech.googleapis.com/v1/text:synthesize",
                    headers=headers,
                    json=payload,
                )
                if resp.status_code == 401:
                    token = _gcloud_access_token()
                    headers["Authorization"] = f"Bearer {token}"
                    resp = client.post(
                        "https://texttospeech.googleapis.com/v1/text:synthesize",
                        headers=headers,
                        json=payload,
                    )
                resp.raise_for_status()
                raw_audio = base64.b64decode(resp.json()["audioContent"])
                pcm_bytes = _extract_pcm_from_wav_or_raw(raw_audio)
                spoken_dur = _write_wav(wav_path, pcm_bytes, SAMPLE_RATE_HZ)

            start_sec = cursor_sec
            end_spoken_sec = start_sec + spoken_dur
            pause_samples = int(round(beat.pause_after_sec * SAMPLE_RATE_HZ))
            pause_pcm = bytes(pause_samples * SAMPLE_WIDTH_BYTES)
            segment_end_sec = end_spoken_sec + (pause_samples / float(SAMPLE_RATE_HZ))

            master_pcm.extend(pcm_bytes)
            master_pcm.extend(pause_pcm)
            cursor_sec = segment_end_sec

            vtt_lines.append(f"{idx}")
            vtt_lines.append(f"{_format_vtt_ts(start_sec)} --> {_format_vtt_ts(end_spoken_sec)}")
            vtt_lines.append(beat.caption_text)
            vtt_lines.append("")

            srt_lines.append(f"{idx}")
            srt_lines.append(f"{_format_srt_ts(start_sec)} --> {_format_srt_ts(end_spoken_sec)}")
            srt_lines.append(beat.caption_text)
            srt_lines.append("")

            beat_meta = asdict(beat)
            beat_meta.update(
                {
                    "index": idx,
                    "wav_path": str(wav_path),
                    "start_sec": round(start_sec, 4),
                    "spoken_end_sec": round(end_spoken_sec, 4),
                    "segment_end_sec": round(segment_end_sec, 4),
                    "spoken_duration_sec": round(spoken_dur, 4),
                    "total_segment_sec": round(segment_end_sec - start_sec, 4),
                }
            )
            timed_beats.append(beat_meta)

    # Add 0.8s clean tail pad
    tail_samples = int(round(0.80 * SAMPLE_RATE_HZ))
    master_pcm.extend(bytes(tail_samples * SAMPLE_WIDTH_BYTES))
    master_wav_path = build_dir / "master_narration_24k.wav"
    total_duration_sec = _write_wav(master_wav_path, bytes(master_pcm), SAMPLE_RATE_HZ)

    # Convert to 48 kHz AAC (.m4a) via Apple-signed /usr/bin/afconvert for crisp MP4 muxing
    master_m4a_path = build_dir / "master_narration_48k.m4a"
    subprocess.run(
        [
            "/usr/bin/afconvert",
            "-f",
            "m4af",
            "-d",
            "aac@48000",
            "-b",
            "128000",
            str(master_wav_path),
            str(master_m4a_path),
        ],
        check=True,
        timeout=60,
    )

    vtt_path = build_dir / "captions.vtt"
    srt_path = build_dir / "captions.srt"
    vtt_path.write_text("\n".join(vtt_lines), encoding="utf-8")
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    manifest = {
        "voice_name": voice_name,
        "sample_rate_hz": SAMPLE_RATE_HZ,
        "lead_in_sec": lead_in_sec,
        "total_duration_sec": round(total_duration_sec, 4),
        "total_minutes": round(total_duration_sec / 60.0, 2),
        "chapter_pills": CHAPTER_PILLS,
        "master_wav_path": str(master_wav_path),
        "master_m4a_path": str(master_m4a_path),
        "vtt_path": str(vtt_path),
        "srt_path": str(srt_path),
        "beats": timed_beats,
    }
    manifest_path = build_dir / "timeline_audio.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Synthesize 8-scene Chirp3-HD voiceover and synchronized soft captions."
    )
    parser.add_argument(
        "--build-dir",
        required=True,
        type=Path,
        help="Scratch build directory for synthesized WAV/M4A/VTT/SRT outputs.",
    )
    parser.add_argument(
        "--project-id",
        default=os.getenv("PROJECT_ID", "aidlc-517320"),
        help="Google Cloud project ID with Cloud Text-to-Speech enabled.",
    )
    parser.add_argument(
        "--voice-name",
        default=DEFAULT_VOICE_NAME,
        help="Cloud TTS Chirp3-HD voice name.",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Force re-synthesis even when cached beat WAVs exist.",
    )
    args = parser.parse_args()
    manifest = synthesize_narration(
        build_dir=args.build_dir.resolve(),
        project_id=args.project_id,
        voice_name=args.voice_name,
        use_cache=not args.no_cache,
    )
    print(
        json.dumps(
            {
                "beats": len(manifest["beats"]),
                "total_duration_sec": manifest["total_duration_sec"],
                "total_minutes": manifest["total_minutes"],
                "master_m4a_path": manifest["master_m4a_path"],
                "vtt_path": manifest["vtt_path"],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
