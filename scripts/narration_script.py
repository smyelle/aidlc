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

"""Synthesize the Chirp3-HD Executive Walkthrough & Pre-Meeting Teaser voiceovers.

Uses Google Cloud Text-to-Speech v1 (`en-US-Chirp3-HD-Charon`, 24 kHz LINEAR16)
to synthesize:
  1. The 8-scene, 26-beat Full Executive Walkthrough (~8.5-9.0 minutes)
  2. The 9-beat Pre-Meeting Executive Teaser (~2.5 minutes, strictly 2-3 minutes)

Both tracks pair plain-English business storytelling in spoken audio and soft
captions (.vtt / .srt) with two-tier executive + architectural proof callout pills
and zero audio/caption drift.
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
from typing import Any, Sequence

import httpx

SAMPLE_RATE_HZ = 24000
SAMPLE_WIDTH_BYTES = 2
NUM_CHANNELS = 1
DEFAULT_VOICE_NAME = "en-US-Chirp3-HD-Charon"

CHAPTER_PILLS: list[str] = [
    "01 · Shared Plan & Zero Retyping",
    "02 · Safety & Risk-Sized Gates",
    "03 · Build & Independent Audit",
    "04 · Earned Autonomy & Release",
    "05 · Live Checkout & Fast Recovery",
]

TEASER_CHAPTER_PILLS: list[str] = [
    "01 · Problem & Command Center",
    "02 · Zero-Retype Product Handoff",
    "03 · Independent Audit & Safety",
    "04 · Live Checkout & 6–8 Wk MVP",
]


@dataclass(frozen=True)
class NarrationBeat:
    """Single timed voiceover beat mapped to a visual scene and two-tier callout pill."""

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
    pause_after_sec: float = 0.90


# ---------------------------------------------------------------------------
# 1. Full 8-Scene, 26-Beat Executive Walkthrough (~8m 35s - 8m 55s)
# ---------------------------------------------------------------------------

NARRATION_BEATS: list[NarrationBeat] = [
    # SCENE 0: Opening Executive Bookend (Beats 01-02)
    NarrationBeat(
        beat_id="b01_intro_hook",
        scene_index=0,
        chapter_completed_count=0,
        active_chapter_index=-1,
        persona_label="Executive Overview · Google Cloud Gemini platform",
        pill_tag="",
        pill_title="",
        pill_subtitle="",
        spoken_text=(
            "Why do so many promising enterprise AI pilots stall before reaching customers? "
            "Because even when developers write code faster, product managers, security leaders, "
            "engineers, and operations teams still copy and paste plans across disconnected tools "
            "and wait weeks in forty-one manual approval queues."
        ),
        caption_text=(
            "Why enterprise AI pilots stall: teams still copy-paste plans across disconnected "
            "tools and wait weeks across 41 manual approval queues."
        ),
        pause_after_sec=0.85,
    ),
    NarrationBeat(
        beat_id="b02_intro_roadmap",
        scene_index=0,
        chapter_completed_count=0,
        active_chapter_index=-1,
        persona_label="Executive Overview · Four Connected Team Surfaces",
        pill_tag="",
        pill_title="",
        pill_subtitle="",
        spoken_text=(
            "Over the next few minutes, you will see how Google Cloud's Gemini platform "
            "connects the entire software lifecycle for SimpleTelecom. Product in Gemini for business, "
            "leadership in Stage Zero Control Tower, engineering in Google Antigravity, and the "
            "live customer checkout all share one trusted project memory—turning weeks into hours."
        ),
        caption_text=(
            "Google Cloud's Gemini platform unites Gemini for business, Stage 00 Control Tower, "
            "Google Antigravity, and SimpleTelecom Buyflow on one trusted project memory."
        ),
        pause_after_sec=1.10,
    ),
    # SCENE 1: Stage 00 Control Tower Fleet & 4-Layer Security (Beats 03-05)
    NarrationBeat(
        beat_id="b03_tower_iap_fleet",
        scene_index=1,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 2 · Governance Leader (Stage 00 Control Tower)",
        pill_tag="BUILT-IN ZERO TRUST",
        pill_title="Google Single Sign-On · Zero Servers or VPNs",
        pill_subtitle="Cloud Run Identity-Aware Proxy · Live Executive Scorecard",
        spoken_text=(
            "We start in Stage Zero Control Tower, a live command center running serverless "
            "on Cloud Run with built-in Google single sign-on—meaning every employee's identity "
            "is verified automatically with no VPNs to manage. Across the top, leaders see "
            "delivery speed, earned AI autonomy, and security health at a glance."
        ),
        caption_text=(
            "Stage 00 Control Tower runs serverless on Cloud Run with built-in Google single "
            "sign-on, giving leaders real-time visibility into speed, autonomy, and security."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b04_tower_table_scale",
        scene_index=1,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 2 · Live Release Portfolio",
        pill_tag="PORTFOLIO VISIBILITY",
        pill_title="Every Release, Hotfix & Experiment in One View",
        pill_subtitle="Persistent Multi-Squad Tracking · Real-Time Cloud Sync",
        spoken_text=(
            "Rather than managing one isolated demo at a time, Control Tower governs an entire "
            "portfolio of business initiatives. Leaders can filter across SimpleTelecom's active "
            "twenty-five dollar bundle, a completed emergency hotfix, a paused high-risk "
            "experiment, and past releases—all updating live without ever refreshing the page."
        ),
        caption_text=(
            "Control Tower governs the full portfolio—active releases, linked emergency hotfixes, "
            "paused high-risk experiments, and prior versions—updating live."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b05_tower_four_layer",
        scene_index=1,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 2 · Four-Layer Enterprise AI Safety",
        pill_tag="FOUR-LAYER SAFETY",
        pill_title="Protected From Developer Laptop to Production",
        pill_subtitle="Repo Checks · Clean-Slate AI Audit · Model Armor · Red Team",
        spoken_text=(
            "Every initiative is protected by four independent safety layers: automated secret "
            "and policy checks on the developer's laptop, an independent second-opinion AI code "
            "review, live Model Armor in Gemini platform screening in the cloud, and automated security "
            "stress-testing before any release can reach SimpleTelecom customers."
        ),
        caption_text=(
            "Four independent safety layers protect every release: workspace guardrails, "
            "clean-slate AI code review, Model Armor in Gemini platform, and pre-release red-teaming."
        ),
        pause_after_sec=1.05,
    ),
    # SCENE 2: 50/50 Split Proof #1 — Gemini for business PM <-> Control Tower (Beats 06-09)
    NarrationBeat(
        beat_id="b06_split1_pm_grounding",
        scene_index=2,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 1 · Product Manager (Gemini ↔ Control Tower)",
        pill_tag="SIDE-BY-SIDE LIVE PROOF",
        pill_title="Product Insight on Left ↔ Live Governance on Right",
        pill_subtitle="Gemini agent Grounded on SimpleTelecom Cloud Storage Briefs",
        spoken_text=(
            "Now watch our first live side-by-side handoff. On the left, Product Manager Maya "
            "Chen works in Gemini, where Gemini agent analyzes three SimpleTelecom "
            "customer reports and spots a thirty-eight percent checkout drop-off and low mobile "
            "attach. On the right, Control Tower is listening in real time."
        ),
        caption_text=(
            "Live Split-Screen #1: PM Maya Chen in Gemini (left) analyzes SimpleTelecom's "
            "38% checkout drop-off while Control Tower listens live (right)."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b07_split1_create_publish",
        scene_index=2,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 1 · Zero-Retype Plan Origination",
        pill_tag="TAMPER-PROOF PLAN",
        pill_title="Business Brief Sealed With a Digital Fingerprint",
        pill_subtitle="Screened by Model Armor · Stored in Cloud Storage",
        spoken_text=(
            "To win back those customers, Maya asks Gemini agent to launch a new thirty-dollar "
            "monthly Fiber and five-G loyalty bundle locked for eighteen months. Gemini agent "
            "drafts the complete product plan, screens it for sensitive data through "
            "Model Armor, and saves it to Cloud Storage with a tamper-proof digital fingerprint."
        ),
        caption_text=(
            "Gemini agent drafts the -$30/mo 18-month loyalty bundle plan, screens it via "
            "Model Armor, and seals it in Cloud Storage with a digital fingerprint."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b08_split1_sse_arrival",
        scene_index=2,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Persona 1 → Persona 2 · Instant Cross-Team Handoff",
        pill_tag="ZERO COPY-PASTE",
        pill_title="New Initiative Appears Live in Under a Second",
        pill_subtitle="Cloud Pub/Sub Event Stream · Commercial Review Queued",
        spoken_text=(
            "At the exact same moment, Gemini agent queues the commercial sign-off. Watch the "
            "right side of your screen: without anyone copying a link, opening a ticket, or "
            "clicking refresh, the new initiative lands at the top of Control Tower and updates "
            "the executive dashboard in under a second."
        ),
        caption_text=(
            "With zero copy-paste or page reload, the new initiative streams straight into "
            "Row #1 of Control Tower and queues commercial sign-off."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b09_split1_expand_prd",
        scene_index=2,
        chapter_completed_count=1,
        active_chapter_index=0,
        persona_label="Persona 2 · End-to-End Lifecycle & Plan Inspection",
        pill_tag="SINGLE SOURCE OF TRUTH",
        pill_title="All 10 Delivery Stages & Exact Pricing Rules",
        pill_subtitle="Verified Digital Fingerprint Matches Gemini agent",
        spoken_text=(
            "Opening that new row reveals all ten stages of the delivery lifecycle in one place. "
            "Inside Stage Two Define, business and security reviewers read the exact product "
            "requirements, thirty-dollar discount rules, and matching digital fingerprint that "
            "Maya just published from Gemini—guaranteeing zero translation drift."
        ),
        caption_text=(
            "Expanding the workflow reveals all 10 delivery stages and the exact -$30/mo "
            "pricing plan with its matching digital fingerprint."
        ),
        pause_after_sec=1.05,
    ),
    # SCENE 3: Tier 2 Gate, Right-Sized Tracks, Model Garden & Model Armor (Beats 10-13)
    NarrationBeat(
        beat_id="b10_gov_p13_approve",
        scene_index=3,
        chapter_completed_count=1,
        active_chapter_index=1,
        persona_label="Persona 2 · Risk-Sized Business Approvals",
        pill_tag="RISK-SIZED GOVERNANCE",
        pill_title="Routine Checks Auto-Pass · 1-Click Approval",
        pill_subtitle="Full Audit Trail Logged Automatically to BigQuery",
        spoken_text=(
            "Instead of forcing every small change through forty-one slow committees, governance "
            "adapts to business risk. Maya approves the commercial scope in one click—recording "
            "a permanent audit trail in BigQuery—while routine low-risk design and accessibility "
            "checks pass automatically in seconds with zero queue wait."
        ),
        caption_text=(
            "Commercial scope approves in one click with a BigQuery audit trail, while "
            "low-risk design checks pass automatically with zero wait time."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b11_gov_tracks_drawer",
        scene_index=3,
        chapter_completed_count=1,
        active_chapter_index=1,
        persona_label="Persona 2 · Fast, Standard & Deep Delivery Tracks",
        pill_tag="41 GATES DOWN TO 1",
        pill_title="Fast (0 Pauses) · Standard (1) · Deep (3)",
        pill_subtitle="Matches Oversight Rigor to Actual Business Impact",
        spoken_text=(
            "In the Fleet Controls panel, leaders match oversight directly to impact. Fast Track "
            "ships simple copy updates with zero manual pauses. Standard Track uses just one "
            "shared release lock for new promotions, and Deep Track adds extra security "
            "testing for core billing or identity changes."
        ),
        caption_text=(
            "Fleet Controls right-size oversight per release: Fast Track (0 pauses), "
            "Standard Track (1 release lock), and Deep Track (3 high-scrutiny checks)."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b12_gov_model_garden",
        scene_index=3,
        chapter_completed_count=1,
        active_chapter_index=1,
        persona_label="Persona 2 · Open Multi-Model Choice (Model Garden)",
        pill_tag="NO VENDOR LOCK-IN",
        pill_title="Right AI Model Per Job · Gemini 4 & Claude 5.5",
        pill_subtitle="Model Garden in Gemini platform With Zero-Downtime Fallback",
        spoken_text=(
            "Because Google Cloud is an open platform, you are never locked into a single model. "
            "Model Garden in Gemini platform assigns the best model to each task—Gemini Four Carbon "
            "for planning, Gemini Four Neon for coding, Gemini Three-Point-Eight Flash for fast "
            "scoring, plus one-click switching to Anthropic's Claude Sonnet Five-Point-Five with automatic fallback."
        ),
        caption_text=(
            "Model Garden in Gemini platform pairs Gemini 4 Carbon, Neon, and 3.8 Flash with "
            "one-click Anthropic's Claude Sonnet 5.5 switching and automatic fallback."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b13_gov_model_armor",
        scene_index=3,
        chapter_completed_count=2,
        active_chapter_index=1,
        persona_label="Persona 2 · Inline Sensitive-Data & Prompt Defense",
        pill_tag="INLINE DATA PROTECTION",
        pill_title="Blocks Customer Data Leaks Before Cloud Storage",
        pill_subtitle="Model Armor Screens Prompts & Specs in Real Time",
        spoken_text=(
            "Every model choice stays under the exact same security umbrella. Watch what happens "
            "when someone tries to sneak customer Social Security numbers, credit cards, and "
            "a prompt attack into a specification: Model Armor blocks it on the spot, "
            "refuses storage, and alerts the security feed immediately."
        ),
        caption_text=(
            "Model Armor intercepts customer SSNs, card data, and prompt attacks "
            "inline—blocking storage and alerting security in real time."
        ),
        pause_after_sec=1.05,
    ),
    # SCENE 4: 50/50 Split Proof #2 — Google Antigravity <-> Control Tower (Beats 14-17)
    NarrationBeat(
        beat_id="b14_split2_pull_spec",
        scene_index=4,
        chapter_completed_count=2,
        active_chapter_index=2,
        persona_label="Persona 3 · Engineer (Google Antigravity ↔ Control Tower)",
        pill_tag="APPROVED PLAN TO CODE",
        pill_title="Developer Pulls Exact Business Rules in 1 Command",
        pill_subtitle="Google Antigravity Verifies the Digital Fingerprint",
        spoken_text=(
            "Now see our second live split-screen as engineering picks up the baton. On the left, "
            "Staff Engineer Devon Patel works in Google Antigravity while Control "
            "Tower watches on the right. With one command, Devon pulls Maya's exact approved "
            "pricing plan—verified by its digital fingerprint—straight into the coding workspace."
        ),
        caption_text=(
            "Live Split-Screen #2: Engineer Devon Patel in Google Antigravity pulls Maya's "
            "exact fingerprinted pricing plan directly into the coding workspace."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b15_split2_nondestructive_sse",
        scene_index=4,
        chapter_completed_count=2,
        active_chapter_index=2,
        persona_label="Persona 3 → Persona 2 · Seamless Parallel Collaboration",
        pill_tag="LIVE COLLABORATION",
        pill_title="Stage 05 Build Turns Green Without Losing Edits",
        pill_subtitle="Surgical Live Updates Keep Active Reviewer Notes Intact",
        spoken_text=(
            "Teams can also work in parallel without stepping on each other. Notice that an "
            "architect is actively typing review notes in Stage Four on the right at the exact "
            "moment Antigravity finishes building Stage Five on the left: Stage Five turns green "
            "instantly while the architect's cursor and unsaved notes stay untouched."
        ),
        caption_text=(
            "As Google Antigravity completes Stage 05 Build on the left, Control Tower updates "
            "live on the right without interrupting active Stage 04 review notes."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b16_split2_goldfish_review",
        scene_index=4,
        chapter_completed_count=2,
        active_chapter_index=2,
        persona_label="Persona 3 · Independent Clean-Slate AI Code Review",
        pill_tag="INDEPENDENT AI AUDIT",
        pill_title="AI Never Grades Its Own Homework",
        pill_subtitle="Fresh Clean-Slate Gemini 4 Neon Reviewer Checks Rules & Safety",
        spoken_text=(
            "Next comes a critical trust safeguard: we never let an AI grade its own homework. "
            "Google Antigravity spins up a brand-new, independent Gemini Four Neon reviewer "
            "with zero memory of the coding conversation, checking only the finished code "
            "changes against Maya's approved pricing rules and strict web security standards."
        ),
        caption_text=(
            "Instead of letting an AI grade its own homework, a fresh clean-slate Gemini 4 "
            "Neon reviewer independently audits the finished code against the approved plan."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b17_split2_vdg_goldens",
        scene_index=4,
        chapter_completed_count=3,
        active_chapter_index=2,
        persona_label="Persona 3 · 15 Locked Pricing Accuracy Checks",
        pill_tag="PENNY-ACCURATE PRICING",
        pill_title="15 / 15 Human-Locked Pricing Scenarios Pass",
        pill_subtitle="Coding AI Cannot Alter Approved Golden Answer Keys",
        spoken_text=(
            "Then we prove the math to the penny. The system runs fifteen real customer bundle "
            "and discount scenarios pre-approved by Product and Architecture. Because the coding "
            "AI is locked out from editing that answer key, it cannot pass by changing the test—"
            "and all fifteen pricing checks pass cleanly."
        ),
        caption_text=(
            "All 15 human-locked pricing scenarios pass to the penny—and the coding AI is "
            "strictly barred from modifying the approved answer key."
        ),
        pause_after_sec=1.05,
    ),
    # SCENE 5: Circuit Breaker, Eval Sentinel & Tier 3 Split Release (Beats 18-21)
    NarrationBeat(
        beat_id="b18_rel_circuit_breaker",
        scene_index=5,
        chapter_completed_count=3,
        active_chapter_index=3,
        persona_label="Persona 2 · Automatic Two-Try Safety Shutoff",
        pill_tag="BOUNDED SELF-HEALING",
        pill_title="Automatic Two-Try Cap Stops Runaway AI Loops",
        pill_subtitle="2 Automated Repair Attempts · 3rd Failure Alerts Leadership",
        spoken_text=(
            "What happens if an automated test does fail? Instead of letting agents burn cloud "
            "budget in an endless repair loop, AI-DLC enforces a strict two-try safety shutoff. "
            "After two automated fix attempts, a third failure halts the pipeline and escalates "
            "cleanly to an engineering vice president for human judgment."
        ),
        caption_text=(
            "A two-try safety shutoff allows two automated repair attempts, then halts "
            "runaway loops on a third failure for VP Engineering review."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b19_rel_eval_sentinel",
        scene_index=5,
        chapter_completed_count=3,
        active_chapter_index=3,
        persona_label="Persona 2 · Eval Sentinel & Earned AI Autonomy",
        pill_tag="EARNED AI AUTONOMY",
        pill_title="Shadow Mode → Assist Mode → Supervised Autonomy",
        pill_subtitle="Gemini 3.8 Flash Quality Scores Tracked in BigQuery",
        spoken_text=(
            "In our Quality Flywheel, AI agents earn trust through data rather than guesswork. "
            "Every agent starts in Shadow mode with full human review. As Gemini Three-Point-Eight "
            "Flash scores real accuracy in BigQuery, proven agents graduate to Assist mode and—with "
            "fifty clean runs plus executive sign-off—earn supervised autonomy."
        ),
        caption_text=(
            "Eval Sentinel tracks accuracy in BigQuery so agents earn trust step by step: "
            "from Shadow mode, to Assist mode, to executive-approved Act mode."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b20_rel_tier3_dual_lock",
        scene_index=5,
        chapter_completed_count=3,
        active_chapter_index=3,
        persona_label="Persona 2 · Two-Key Product & Architecture Release Lock",
        pill_tag="TWO-KEY RELEASE LOCK",
        pill_title="Requires Both Product & Architecture Sign-Off",
        pill_subtitle="1 of 2 Holds Safely Paused · 2 of 2 Unlocks Production",
        spoken_text=(
            "Before a customer-facing promotion goes live, Stage Four enforces a two-key "
            "executive lock. Notice that when Product Lead Maya Chen signs off first, the "
            "release stays safely paused at one of two approvals. Only when Staff Architect "
            "Devon Patel turns the second key does production unlock."
        ),
        caption_text=(
            "A two-key release lock holds the workflow paused at 1 of 2 approvals until "
            "both Product Leadership and Staff Architecture sign off."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b21_rel_stage07_promote",
        scene_index=5,
        chapter_completed_count=4,
        active_chapter_index=3,
        persona_label="Persona 2 · Governed Production Rollout",
        pill_tag="GOVERNED PROMOTION",
        pill_title="Instant Production Switch With Full Audit History",
        pill_subtitle="Verified Change Record Promotes -$30/mo Offer Live",
        spoken_text=(
            "With both leadership keys approved, Stage Seven verifies the enterprise change "
            "record and promotes Maya's thirty-dollar eighteen-month loyalty offer into the "
            "live SimpleTelecom storefront in a single atomic switch—retiring the prior "
            "offer cleanly while preserving a complete audit trail."
        ),
        caption_text=(
            "With both approvals green, Stage 07 verifies the change record and atomically "
            "promotes the new -$30/mo 18-month offer to the live storefront."
        ),
        pause_after_sec=1.05,
    ),
    # SCENE 6: 50/50 Split Proof #3 — Customer Buyflow v2 <-> Stage 09 & P0 Hotfix (Beats 22-24)
    NarrationBeat(
        beat_id="b22_split3_buyflow_quote",
        scene_index=6,
        chapter_completed_count=4,
        active_chapter_index=4,
        persona_label="Persona 4 · Customer Checkout (SimpleTelecom Buyflow ↔ Stage 09)",
        pill_tag="LIVE CUSTOMER IMPACT",
        pill_title="Storefront Applies -$30/mo Offer Immediately",
        pill_subtitle="Fiber 500 + Unlimited 5G + Auto-Pay = $74.99/mo Locked",
        spoken_text=(
            "Now watch our third live split-screen to see the customer payoff. On the left, "
            "a shopper opens the SimpleTelecom checkout, which immediately displays the newly "
            "approved thirty-dollar eighteen-month savings. Choosing Fiber Five-Hundred, "
            "Unlimited five-G Mobile, and Paperless Auto-Pay calculates an exact seventy-four "
            "ninety-nine monthly bill."
        ),
        caption_text=(
            "Live Split-Screen #3: SimpleTelecom Buyflow immediately applies the governed "
            "-$30/mo 18-month bundle offer for an exact $74.99/mo total."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b23_split3_checkout_sse",
        scene_index=6,
        chapter_completed_count=4,
        active_chapter_index=4,
        persona_label="Persona 4 → Persona 2 · Closed-Loop Revenue Attribution",
        pill_tag="CLOSED-LOOP REVENUE",
        pill_title="Customer Order Streams Straight to Leadership View",
        pill_subtitle="Real-Time Conversion & Revenue Attribution in BigQuery",
        spoken_text=(
            "When customer Alex Rivera completes that order on the left, the checkout streams "
            "a live conversion event straight into BigQuery and Control Tower on the right. "
            "Within milliseconds, leaders see real customer revenue tied directly back to the "
            "exact business initiative Maya launched minutes earlier."
        ),
        caption_text=(
            "Completing Alex Rivera's checkout streams live order and revenue attribution "
            "straight into Control Tower Stage 09 and BigQuery."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b24_split3_p0_hotfix",
        scene_index=6,
        chapter_completed_count=5,
        active_chapter_index=4,
        persona_label="Persona 2 · 12-Minute Emergency Hotfix Fast-Track",
        pill_tag="12-MINUTE RECOVERY",
        pill_title="Automated Guardrails Launch Linked Emergency Fix",
        pill_subtitle="Jumps Straight to Verified Build · Mandatory Security Retest",
        spoken_text=(
            "And if live production guardrails ever spot a fifteen percent drop in checkout "
            "conversion, AI-DLC responds immediately. It launches a linked emergency hotfix "
            "that skips upfront planning straight to Stage Five Build—recovering service in "
            "twelve and a half minutes while flagging mandatory follow-up security verification."
        ),
        caption_text=(
            "If checkout conversion drops >15%, automated guardrails launch a linked hotfix "
            "straight to Stage 05 Build for 12.5-minute recovery with security retesting."
        ),
        pause_after_sec=1.10,
    ),
    # SCENE 7: MVP Readout, 4-Column Architecture Cut-In & Closing Bookend (Beats 25-26)
    NarrationBeat(
        beat_id="b25_arch_and_mvp",
        scene_index=7,
        chapter_completed_count=5,
        active_chapter_index=4,
        persona_label="Executive Synthesis · Reference Architecture & 6–8 Week MVP",
        pill_tag="PRAGMATIC 6–8 WEEK MVP",
        pill_title="Start on 1 High-Impact Journey · Scale Across Squads",
        pill_subtitle="4 Connected Surfaces · 4 Safety Layers · 100% Serverless",
        spoken_text=(
            "Best of all, adopting this does not require boiling the ocean. Organizations "
            "stand up a measurable production pilot in six to eight weeks on one high-visibility "
            "customer journey—connecting all four team surfaces, four safety layers, open "
            "Model Garden routing, and BigQuery quality tracking on serverless Google Cloud."
        ),
        caption_text=(
            "Organizations launch a measurable pilot in 6 to 8 weeks on a single customer "
            "journey—uniting 4 team surfaces and 4 safety layers on Google Cloud."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="b26_outro_bookend",
        scene_index=7,
        chapter_completed_count=5,
        active_chapter_index=-1,
        persona_label="Executive Summary · From Weeks of Handoffs to Hours",
        pill_tag="",
        pill_title="",
        pill_subtitle="",
        spoken_text=(
            "Zero copy-paste drift from business idea to customer checkout. Forty-one manual "
            "sign-offs collapsed into smart, risk-sized governance. Independent clean-slate AI "
            "reviews, penny-accurate locked pricing checks, and measurable earned autonomy on "
            "Google Cloud's Gemini platform. Thank you for watching."
        ),
        caption_text=(
            "Zero Copy-Paste Drift · Risk-Sized Governance · Independent AI Audit & Locked "
            "Pricing · Earned Autonomy on Google Cloud's Gemini platform."
        ),
        pause_after_sec=1.20,
    ),
]


# ---------------------------------------------------------------------------
# 2. Pre-Meeting Executive Teaser (~2m 30s across 9 Beats, strictly 2-3 mins)
# ---------------------------------------------------------------------------

TEASER_BEATS: list[NarrationBeat] = [
    NarrationBeat(
        beat_id="t01_teaser_hook",
        scene_index=0,
        chapter_completed_count=0,
        active_chapter_index=-1,
        persona_label="Executive Preview · Google Cloud Gemini platform",
        pill_tag="",
        pill_title="",
        pill_subtitle="",
        spoken_text=(
            "Ahead of our live session, here is a two-minute preview of what happens when "
            "enterprise teams stop copying plans across disconnected tools and forty-one manual "
            "approval gates—and run one unified AI Development Lifecycle on Google Cloud."
        ),
        caption_text=(
            "Two-minute preview: replacing disconnected tools and 41 manual approval gates "
            "with one unified AI Development Lifecycle on Google Cloud."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="t02_tower_command",
        scene_index=1,
        chapter_completed_count=0,
        active_chapter_index=0,
        persona_label="Stage 00 Control Tower · Portfolio Command Center",
        pill_tag="EXECUTIVE COMMAND",
        pill_title="Every Release, Metric & Safety Layer in One View",
        pill_subtitle="Serverless Cloud Run · Built-In Google Single Sign-On",
        spoken_text=(
            "In Stage Zero Control Tower, engineering and business leaders govern their entire "
            "release portfolio behind built-in Google single sign-on, tracking delivery speed, "
            "earned AI autonomy, and four-layer enterprise security in real time."
        ),
        caption_text=(
            "Stage 00 Control Tower gives leaders real-time visibility across every release, "
            "delivery metric, and security layer with built-in Google single sign-on."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="t03_split1_pm_to_tower",
        scene_index=2,
        chapter_completed_count=1,
        active_chapter_index=1,
        persona_label="Live Handoff #1 · Gemini for business ↔ Control Tower",
        pill_tag="ZERO COPY-PASTE",
        pill_title="Product Plan Streams Live to Governance in <1s",
        pill_subtitle="Model Armor Screened · Tamper-Proof Digital Fingerprint",
        spoken_text=(
            "Watch our first live split-screen: in Gemini for business, a product manager turns "
            "a thirty-eight percent checkout drop-off insight into a thirty-dollar loyalty "
            "bundle—screened by Model Armor, sealed with a digital fingerprint, and "
            "streamed straight into Control Tower."
        ),
        caption_text=(
            "In Gemini for business, Product turns a 38% checkout drop-off insight into a "
            "screened, fingerprinted -$30/mo plan that streams live into Control Tower."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="t04_security_and_tracks",
        scene_index=3,
        chapter_completed_count=1,
        active_chapter_index=1,
        persona_label="Risk-Sized Governance & Inline Data Protection",
        pill_tag="41 GATES DOWN TO 1",
        pill_title="Risk-Sized Tracks + Inline PII & Prompt Blocking",
        pill_subtitle="Gemini 4 & Claude 5.5 Under Unified Model Armor Policy",
        spoken_text=(
            "Instead of forty-one rigid committees, oversight scales with business risk across "
            "Fast, Standard, and Deep tracks—while Model Garden in Gemini platform lets teams pair Gemini Four "
            "and Anthropic's Claude Sonnet Five-Point-Five, and Model Armor blocks sensitive data leaks on the spot."
        ),
        caption_text=(
            "Oversight scales by risk across Fast, Standard, and Deep tracks while "
            "Model Armor blocks sensitive customer data leaks before storage."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="t05_split2_agy_cleanroom",
        scene_index=4,
        chapter_completed_count=2,
        active_chapter_index=2,
        persona_label="Live Handoff #2 · Google Antigravity ↔ Control Tower",
        pill_tag="INDEPENDENT AI AUDIT",
        pill_title="Approved Plan to Code · AI Never Grades Itself",
        pill_subtitle="Clean-Slate Gemini 4 Neon Reviewer Audits Every Change",
        spoken_text=(
            "In our second split-screen, engineering pulls that exact fingerprinted plan into "
            "Google Antigravity. Rather than letting an AI grade its own "
            "homework, a separate clean-slate Gemini Four Neon reviewer independently audits "
            "the finished code against the business rules."
        ),
        caption_text=(
            "Engineering pulls the exact fingerprinted plan into Google Antigravity, where "
            "a clean-slate Gemini 4 Neon reviewer independently audits the code."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="t06_split2_locked_pricing",
        scene_index=4,
        chapter_completed_count=2,
        active_chapter_index=2,
        persona_label="Penny-Accurate Pricing & Runaway Loop Protection",
        pill_tag="15 / 15 LOCKED CHECKS",
        pill_title="Human-Locked Pricing Tests + Two-Try Shutoff",
        pill_subtitle="AI Cannot Edit Answer Keys · Caps Runaway Repair Loops",
        spoken_text=(
            "Next, fifteen human-locked pricing test cases verify every customer bundle to "
            "the penny—and the coding AI is strictly barred from editing the answer key, "
            "backed by an automatic two-try safety shutoff that stops runaway AI loops."
        ),
        caption_text=(
            "Fifteen human-locked pricing checks guarantee penny-accurate math, backed by "
            "an automatic two-try safety shutoff against runaway loops."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="t07_dual_lock_release",
        scene_index=5,
        chapter_completed_count=3,
        active_chapter_index=2,
        persona_label="Earned AI Autonomy & Two-Key Release Lock",
        pill_tag="TWO-KEY RELEASE LOCK",
        pill_title="Earned Autonomy + Dual Product & Architect Lock",
        pill_subtitle="BigQuery Accuracy Scores · Atomic Storefront Promotion",
        spoken_text=(
            "As agents prove accuracy in BigQuery, they graduate from Shadow mode to Assist "
            "to supervised autonomy—while customer-facing promotions still require a two-key "
            "Product and Architecture sign-off before going live in a single switch."
        ),
        caption_text=(
            "Agents earn autonomy through BigQuery accuracy scores, while production releases "
            "enforce a two-key Product and Architecture sign-off."
        ),
        pause_after_sec=0.90,
    ),
    NarrationBeat(
        beat_id="t08_split3_live_buyflow",
        scene_index=6,
        chapter_completed_count=3,
        active_chapter_index=3,
        persona_label="Live Handoff #3 · Customer Buyflow ↔ Live Operations",
        pill_tag="CLOSED-LOOP REVENUE",
        pill_title="Live $74.99 Checkout Streams Back to Leadership",
        pill_subtitle="Real-Time Revenue Attribution + 12.5m Emergency Hotfix",
        spoken_text=(
            "In our third split-screen, customers immediately receive the seventy-four "
            "ninety-nine monthly bundle at checkout, live orders stream straight back to "
            "leadership dashboards, and automated guardrails can trigger a twelve-minute "
            "emergency hotfix if conversion ever dips."
        ),
        caption_text=(
            "Customers immediately get the $74.99/mo bundle at checkout, live orders stream "
            "back to leadership, and guardrails enable 12.5-minute hotfix recovery."
        ),
        pause_after_sec=0.95,
    ),
    NarrationBeat(
        beat_id="t09_mvp_live_session_cta",
        scene_index=7,
        chapter_completed_count=4,
        active_chapter_index=-1,
        persona_label="Next Step · 6–8 Week Pilot & Live Walkthrough",
        pill_tag="6–8 WEEK PILOT PATH",
        pill_title="Start on One Customer Journey · Scale With Proof",
        pill_subtitle="See All Four Connected Surfaces Live in Our Session",
        spoken_text=(
            "Best of all, teams launch a measurable production pilot in just six to eight "
            "weeks on a single high-impact customer journey. In our upcoming session, we will "
            "walk through all four surfaces live and map a fast, low-risk pilot tailored to "
            "your priorities."
        ),
        caption_text=(
            "Launch a measurable pilot in 6 to 8 weeks on one high-impact journey. In our "
            "upcoming session, we will walk through all four surfaces live together."
        ),
        pause_after_sec=1.15,
    ),
]


def _gcloud_access_token() -> str:
    env = dict(os.environ)
    existing = env.get("CLOUDSDK_METRICS_ENVIRONMENT", "").strip()
    env["CLOUDSDK_METRICS_ENVIRONMENT"] = (
        f"{existing} datacloud.antigravity".strip()
    )
    proc = subprocess.run(
        ["gcloud", "auth", "print-access-token", "--quiet"],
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
    *,
    beats: Sequence[NarrationBeat] | None = None,
    chapter_pills: Sequence[str] | None = None,
    file_prefix: str = "",
) -> dict[str, Any]:
    """Synthesize Chirp3-HD beats, master WAV/M4A, WebVTT, SRT, and timing JSON."""
    active_beats = list(beats) if beats is not None else NARRATION_BEATS
    active_pills = list(chapter_pills) if chapter_pills is not None else CHAPTER_PILLS
    pfx = f"{file_prefix}_" if file_prefix else ""

    beats_dir = build_dir / "audio_beats"
    beats_dir.mkdir(parents=True, exist_ok=True)

    token: str | None = None
    headers: dict[str, str] = {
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
        for idx, beat in enumerate(active_beats, start=1):
            cache_key = hashlib.sha256(
                f"{voice_name}|{SAMPLE_RATE_HZ}|{beat.spoken_text}".encode("utf-8")
            ).hexdigest()[:16]
            wav_path = beats_dir / f"{pfx}{idx:02d}_{beat.beat_id}_{cache_key}.wav"

            if use_cache and wav_path.is_file() and wav_path.stat().st_size > 1024:
                pcm_bytes, spoken_dur = _read_wav_pcm(wav_path)
            else:
                if token is None:
                    token = _gcloud_access_token()
                    headers["Authorization"] = f"Bearer {token}"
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
    master_wav_path = build_dir / f"{pfx}master_narration_24k.wav"
    total_duration_sec = _write_wav(master_wav_path, bytes(master_pcm), SAMPLE_RATE_HZ)

    # Convert to 48 kHz AAC (.m4a) via Apple-signed /usr/bin/afconvert for crisp MP4 muxing
    master_m4a_path = build_dir / f"{pfx}master_narration_48k.m4a"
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

    vtt_path = build_dir / f"{pfx}captions.vtt"
    srt_path = build_dir / f"{pfx}captions.srt"
    vtt_path.write_text("\n".join(vtt_lines), encoding="utf-8")
    srt_path.write_text("\n".join(srt_lines), encoding="utf-8")

    manifest = {
        "voice_name": voice_name,
        "sample_rate_hz": SAMPLE_RATE_HZ,
        "lead_in_sec": lead_in_sec,
        "total_duration_sec": round(total_duration_sec, 4),
        "total_minutes": round(total_duration_sec / 60.0, 2),
        "chapter_pills": active_pills,
        "master_wav_path": str(master_wav_path),
        "master_m4a_path": str(master_m4a_path),
        "vtt_path": str(vtt_path),
        "srt_path": str(srt_path),
        "beats": timed_beats,
    }
    manifest_path = build_dir / f"{pfx}timeline_audio.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    return manifest


def synthesize_teaser_narration(
    build_dir: Path,
    project_id: str,
    voice_name: str = DEFAULT_VOICE_NAME,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Synthesize the 9-beat (~2m 30s) Pre-Meeting Executive Teaser audio and captions."""
    return synthesize_narration(
        build_dir=build_dir,
        project_id=project_id,
        voice_name=voice_name,
        use_cache=use_cache,
        beats=TEASER_BEATS,
        chapter_pills=TEASER_CHAPTER_PILLS,
        file_prefix="teaser",
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Synthesize Chirp3-HD executive walkthrough and pre-meeting teaser voiceovers."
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
        "--edition",
        choices=("full", "teaser", "both"),
        default="both",
        help="Which narration track(s) to synthesize.",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Force re-synthesis even when cached beat WAVs exist.",
    )
    args = parser.parse_args()
    out: dict[str, Any] = {}
    if args.edition in ("full", "both"):
        m_full = synthesize_narration(
            build_dir=args.build_dir.resolve(),
            project_id=args.project_id,
            voice_name=args.voice_name,
            use_cache=not args.no_cache,
        )
        out["full"] = {
            "beats": len(m_full["beats"]),
            "total_duration_sec": m_full["total_duration_sec"],
            "total_minutes": m_full["total_minutes"],
        }
    if args.edition in ("teaser", "both"):
        m_teaser = synthesize_teaser_narration(
            build_dir=args.build_dir.resolve(),
            project_id=args.project_id,
            voice_name=args.voice_name,
            use_cache=not args.no_cache,
        )
        out["teaser"] = {
            "beats": len(m_teaser["beats"]),
            "total_duration_sec": m_teaser["total_duration_sec"],
            "total_minutes": m_teaser["total_minutes"],
        }
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
