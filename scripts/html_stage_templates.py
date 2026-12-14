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

"""High-DPI 4K HTML stage renderers for bookends, split-screens, and persona surfaces.

Generates self-contained local HTML documents inside an isolated scratch build
directory so Playwright (`deviceScaleFactor=2` at `1920x1080` -> `3840x2160`)
renders executive bookend cards (for both the Full Walkthrough and the 2-3 minute
Pre-Meeting Teaser), the 4-column Google Cloud AI-DLC architecture swimlane,
synchronized 50/50 split-screen composites, and live-data-grounded Gemini
Enterprise & Google Antigravity 2.0 surfaces.
"""

from __future__ import annotations

import html
from pathlib import Path

CHAPTER_LABELS: tuple[str, ...] = (
    "01 · Shared Plan & Zero Retyping",
    "02 · Safety & Risk-Sized Gates",
    "03 · Build & Independent Audit",
    "04 · Earned Autonomy & Release",
    "05 · Live Checkout & Fast Recovery",
)

TEASER_CHAPTER_LABELS: tuple[str, ...] = (
    "01 · Portfolio Command Center",
    "02 · Zero-Retype Product Handoff",
    "03 · Clean-Slate Audit & Safety",
    "04 · Live Checkout & 6–8 Wk Pilot",
)


def _esc(val: object) -> str:
    return html.escape(str(val), quote=True)


def render_bookend_html(
    out_path: Path,
    *,
    mode: str,
    highlight_capabilities: bool = False,
    completed_chapters: int = 0,
    active_chapter: int = -1,
) -> Path:
    """Render Opening or Closing Google-branded Executive Bookend Card (1920x1080 @2x)."""
    is_teaser = mode in ("teaser_intro", "teaser_outro")
    is_outro = mode in ("outro", "teaser_outro")

    if mode == "teaser_intro":
        eyebrow = "GOOGLE CLOUD GEMINI PLATFORM · EXECUTIVE PRE-SESSION PREVIEW"
        line1 = "Turn Weeks of AI Handoffs"
        line2 = "Into Hours of Governed Delivery."
        subtitle = (
            "Preview Ahead of Our Live Session — Product, Governance, Engineering &amp; Storefront on One Platform"
        )
        cap_items = (
            ("Zero Copy-Paste Across Teams", "#1A73E8"),
            ("41 Manual Gates &rarr; Risk-Sized Flow", "#1E8E3E"),
            ("Independent AI Audit &amp; Locked Math", "#E37400"),
            ("6-to-8 Week Production Pilot", "#9334E6"),
        )
    elif mode == "teaser_outro":
        eyebrow = "NEXT STEP · OUR UPCOMING LIVE WALKTHROUGH"
        line1 = "See All Four Surfaces Live &rarr;"
        line2 = "Map Your 6-to-8 Week Pilot"
        subtitle = (
            "In Our Upcoming Session: Interactive End-to-End Walkthrough &amp; Scoped Pilot on One Customer Journey"
        )
        cap_items = (
            ("1. Gemini Enterprise &rarr; Control Tower", "#1A73E8"),
            ("2. Google Antigravity Clean-Slate Audit", "#1E8E3E"),
            ("3. Live Storefront &amp; 12.5m Recovery", "#E37400"),
            ("4. Pragmatic 6-to-8 Week Pilot Plan", "#9334E6"),
        )
    elif mode == "outro":
        eyebrow = "EXECUTIVE SUMMARY · ONE UNIFIED AGENTIC LIFECYCLE"
        line1 = "One Trusted Project Memory &rarr;"
        line2 = "Four Connected Team Surfaces"
        subtitle = (
            "Zero Copy-Paste Drift · Risk-Sized Governance · Penny-Accurate Locked Pricing · 6-to-8 Week Pilot Path"
        )
        cap_items = (
            ("1. Zero-Retype Cross-Team Handoffs", "#1A73E8"),
            ("2. Four-Layer AI Safety &amp; Google SSO", "#1E8E3E"),
            ("3. Clean-Slate Review + 15/15 Checks", "#E37400"),
            ("4. Earned Autonomy (Shadow &rarr; Act)", "#9334E6"),
        )
    else:
        eyebrow = "GOOGLE CLOUD GEMINI PLATFORM · EXECUTIVE AI-DLC WALKTHROUGH"
        line1 = "From 41 Manual Approval Queues"
        line2 = "to One Connected AI Lifecycle."
        subtitle = (
            "SimpleTelecom Walkthrough — Product, Governance, Engineering &amp; Customer Checkout Connected Live"
        )
        cap_items = (
            ("One Trusted Project Memory", "#1A73E8"),
            ("Four-Layer Safety &amp; Model Armor", "#1E8E3E"),
            ("Clean-Slate Review &amp; Locked Pricing", "#E37400"),
            ("Gemini Enterprise &amp; Antigravity 2.0", "#9334E6"),
        )

    cap_html_parts: list[str] = []
    for label_html, dot_color in cap_items:
        active_cls = " cap-pill-lit" if (highlight_capabilities or is_outro or is_teaser) else ""
        cap_html_parts.append(
            f'<div class="cap-pill{active_cls}">'
            f'<span class="cap-dot" style="background:{dot_color};"></span>'
            f"<span>{label_html}</span></div>"
        )

    labels_seq = TEASER_CHAPTER_LABELS if is_teaser else CHAPTER_LABELS
    chap_html_parts: list[str] = []
    for idx, ch in enumerate(labels_seq):
        if idx < completed_chapters or is_outro:
            cls = "chap-pill chap-done"
        elif idx == active_chapter:
            cls = "chap-pill chap-active"
        else:
            cls = "chap-pill"
        chap_html_parts.append(f'<div class="{cls}">{_esc(ch)}</div>')

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1920px; height: 1080px; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background-color: #F4F7FB;
    background-image:
      linear-gradient(to right, rgba(203, 213, 225, 0.42) 1px, transparent 1px),
      linear-gradient(to bottom, rgba(203, 213, 225, 0.42) 1px, transparent 1px);
    background-size: 40px 40px;
    display: flex; align-items: center; justify-content: center;
  }}
  .card {{
    width: 1680px; height: 900px;
    background: #FFFFFF;
    border-radius: 28px;
    border: 1px solid #E2E8F0;
    box-shadow: 0 28px 70px rgba(15, 23, 42, 0.08), 0 6px 20px rgba(15, 23, 42, 0.04);
    display: flex; flex-direction: column; align-items: center; justify-content: space-between;
    padding: 68px 90px 48px 90px;
  }}
  .top-group {{ display: flex; flex-direction: column; align-items: center; gap: 28px; }}
  .google-bar {{
    display: flex; width: 268px; height: 6px; border-radius: 99px; overflow: hidden;
  }}
  .gb-1 {{ flex: 1; background: #4285F4; }}
  .gb-2 {{ flex: 1; background: #EA4335; }}
  .gb-3 {{ flex: 1; background: #FBBC05; }}
  .gb-4 {{ flex: 1; background: #34A853; }}
  .eyebrow {{
    background: #EBF3FE; color: #174EA6;
    border: 1px solid #C6DAFC;
    border-radius: 999px;
    padding: 9px 26px;
    font-size: 14.5px; font-weight: 700; letter-spacing: 0.09em;
  }}
  .center-group {{
    display: flex; flex-direction: column; align-items: center; text-align: center;
    margin-top: -12px;
  }}
  h1 {{
    color: #0F172A; font-size: 64px; font-weight: 800; line-height: 1.17;
    letter-spacing: -0.025em;
  }}
  .subtitle {{
    margin-top: 24px; color: #334155; font-size: 23.5px; font-weight: 500;
  }}
  .divider {{
    width: 780px; height: 1px; background: #E2E8F0; margin: 38px 0 32px 0;
  }}
  .cap-row {{ display: flex; gap: 16px; flex-wrap: wrap; justify-content: center; }}
  .cap-pill {{
    display: flex; align-items: center; gap: 10px;
    padding: 11px 22px; border-radius: 999px;
    background: #FFFFFF; border: 1.5px solid #CBD5E1;
    color: #1E293B; font-size: 16.5px; font-weight: 600;
    box-shadow: 0 2px 6px rgba(15, 23, 42, 0.04);
  }}
  .cap-pill-lit {{
    border-color: #93C5FD; background: #F8FBFF;
    box-shadow: 0 4px 14px rgba(26, 115, 232, 0.12);
  }}
  .cap-dot {{ width: 10px; height: 10px; border-radius: 50%; display: inline-block; }}
  .chap-row {{
    display: flex; gap: 14px; align-items: center; justify-content: center;
  }}
  .chap-pill {{
    padding: 9px 20px; border-radius: 999px;
    background: #F1F5F9; color: #475569;
    font-size: 14px; font-weight: 700; border: 1.5px solid #E2E8F0;
  }}
  .chap-active {{
    background: #E0ECFF; color: #174EA6; border-color: #60A5FA;
  }}
  .chap-done {{
    background: #1A73E8; color: #FFFFFF; border-color: #1557B0;
    box-shadow: 0 4px 12px rgba(26, 115, 232, 0.25);
  }}
</style>
</head>
<body>
  <main class="card">
    <div class="top-group">
      <div class="google-bar"><div class="gb-1"></div><div class="gb-2"></div><div class="gb-3"></div><div class="gb-4"></div></div>
      <div class="eyebrow">{eyebrow}</div>
    </div>
    <div class="center-group">
      <h1>{line1}<br>{line2}</h1>
      <p class="subtitle">{subtitle}</p>
      <div class="divider"></div>
      <div class="cap-row" id="cap-row">{''.join(cap_html_parts)}</div>
    </div>
    <div class="chap-row" id="chapter-bar">{''.join(chap_html_parts)}</div>
  </main>
</body>
</html>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return out_path


def render_gemini_enterprise_html(
    out_path: Path,
    *,
    phase: str,
    wf_id: str,
    artifact_uri: str,
    sha256_hex: str,
) -> Path:
    """Render Gemini Enterprise Business PM surface (1280x1392 @1.5x -> 1920x2088)."""
    short_sha = sha256_hex[:16] if sha256_hex else "pending..."

    trace_html = ""
    response_html = ""

    if phase in ("mcp_publish", "gate_opened"):
        gate_line = (
            f"""<div class="tool-step tool-ok">
              <span class="tool-badge">QUEUED</span>
              <div>
                <strong>Queue Commercial Scope Approval &middot; Product Leadership</strong>
                <div class="mono">workflow="{_esc(wf_id)}" &middot; risk_tier="MEDIUM" &rarr; STREAMED TO CONTROL TOWER</div>
              </div>
            </div>"""
            if phase == "gate_opened"
            else """<div class="tool-step tool-run">
              <span class="tool-badge badge-blue">NEXT</span>
              <div>
                <strong>Queue Commercial Scope Approval</strong>
                <div class="mono">Routing commercial &amp; offer scope review live to Stage 00 Control Tower...</div>
              </div>
            </div>"""
        )
        trace_html = f"""
        <div class="agent-card" id="ge-mcp-trace">
          <div class="agent-header">
            <span class="sparkle">&#10024;</span>
            <strong>Gemini Agent &middot; Grounded Business Plan Execution</strong>
            <span class="pill-green">Vertex Model Armor: PASSED</span>
          </div>
          <div class="tool-list">
            <div class="tool-step tool-ok">
              <span class="tool-badge">ANALYZED 3</span>
              <div>
                <strong>SimpleTelecom Customer &amp; Funnel Research (Cloud Storage)</strong>
                <div class="mono">01_q4_funnel_dropoff_report.md &middot; 02_autopay_commercial_brief.md &middot; 03_buyflow_cro_a11y_audit.md</div>
              </div>
            </div>
            <div class="tool-step tool-ok">
              <span class="tool-badge">CREATED</span>
              <div>
                <strong>Launch Governed Release Initiative (Standard Track)</strong>
                <div class="mono">workflow="{_esc(wf_id)}" &middot; offer=-$30.00/mo locked for 18 months</div>
              </div>
            </div>
            <div class="tool-step tool-ok">
              <span class="tool-badge">SEALED</span>
              <div>
                <strong>Publish Approved Product Plan &amp; Digital Fingerprint</strong>
                <div class="mono">uri={_esc(artifact_uri)}<br>fingerprint (SHA-256)={_esc(sha256_hex[:36])}...</div>
              </div>
            </div>
            {gate_line}
          </div>
        </div>"""

    if phase == "gate_opened":
        response_html = f"""
        <div class="prd-summary" id="ge-prd-summary">
          <h3>Approved Stage 02 Product Plan Published &amp; Streamed Live</h3>
          <table>
            <tr><th>Business Dimension</th><th>Shared Project Memory Value</th></tr>
            <tr><td>Initiative ID</td><td class="mono"><strong>{_esc(wf_id)}</strong> (Live in Stage 00 Control Tower)</td></tr>
            <tr><td>Customer Offer</td><td><strong>-$30.00/mo for 18 months</strong> ($10 Auto-Pay + $20 5G Bundle Bonus)</td></tr>
            <tr><td>Customer Opportunity</td><td>Fixes 38.0% Step 3 Checkout Drop-Off &middot; Lifts 11.5% Mobile Attach</td></tr>
            <tr><td>Tamper-Proof Record</td><td class="mono">{_esc(artifact_uri)}<br>Digital Fingerprint: <strong>{_esc(short_sha)}...</strong> (Model Armor: PASSED)</td></tr>
            <tr><td>Next Governance Step</td><td><strong>Commercial Scope Sign-Off</strong> &rarr; Ready for Maya Chen (Product Lead)</td></tr>
          </table>
        </div>"""
    elif phase == "prompt_staged":
        response_html = """
        <div class="staged-notice" id="ge-staged-box">
          <strong>One-Step Handoff From Customer Insight to Governed Plan:</strong>
          <p>Gemini Agent will analyze the three SimpleTelecom customer research reports, draft the complete <strong>-$30/mo 18-month loyalty bundle</strong> plan, screen it through Vertex Model Armor, seal it in Cloud Storage with a tamper-proof digital fingerprint, and stream it live into Stage 00 Control Tower with zero copy-paste.</p>
        </div>"""

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1280px; height: 1392px; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #F8FAFC; color: #0F172A;
    display: flex; flex-direction: column;
  }}
  .ge-topbar {{
    height: 64px; background: #FFFFFF; border-bottom: 1px solid #E2E8F0;
    display: flex; align-items: center; justify-content: space-between; padding: 0 24px;
  }}
  .ge-brand {{ display: flex; align-items: center; gap: 12px; font-size: 20px; font-weight: 700; color: #0F172A; }}
  .ge-diamond {{
    width: 30px; height: 30px; border-radius: 8px;
    background: linear-gradient(135deg, #4285F4, #9334E6);
    color: #FFF; display: flex; align-items: center; justify-content: center; font-size: 16px;
  }}
  .ge-badges {{ display: flex; gap: 10px; align-items: center; }}
  .badge {{
    padding: 6px 13px; border-radius: 999px; font-size: 12.5px; font-weight: 700;
    background: #EFF6FF; color: #1D4ED8; border: 1px solid #BFDBFE;
  }}
  .badge-mcp {{ background: #ECFDF5; color: #047857; border-color: #A7F3D0; }}
  .ge-body {{ display: flex; flex: 1; overflow: hidden; }}
  .ge-sidebar {{
    width: 300px; background: #FFFFFF; border-right: 1px solid #E2E8F0;
    padding: 20px 16px; display: flex; flex-direction: column; gap: 16px;
  }}
  .side-title {{ font-size: 11.5px; font-weight: 800; letter-spacing: 0.08em; color: #64748B; text-transform: uppercase; }}
  .doc-chip {{
    padding: 11px 12px; border-radius: 10px; background: #F8FAFC; border: 1px solid #E2E8F0;
    font-size: 13px; line-height: 1.4;
  }}
  .doc-chip strong {{ display: block; color: #0F172A; font-size: 13.5px; margin-bottom: 3px; }}
  .doc-chip span {{ color: #475569; font-size: 12px; }}
  .mcp-box {{
    padding: 12px; border-radius: 10px; background: #F0FDF4; border: 1px solid #BBF7D0;
    font-size: 12.5px; color: #166534; line-height: 1.45;
  }}
  .ge-chat {{
    flex: 1; padding: 24px 28px; display: flex; flex-direction: column; gap: 18px;
  }}
  .user-bubble {{
    align-self: flex-end; max-width: 880px;
    background: #0F172A; color: #F8FAFC;
    border-radius: 18px 18px 4px 18px; padding: 18px 22px;
    font-size: 15px; line-height: 1.52;
    box-shadow: 0 8px 24px rgba(15, 23, 42, 0.10);
  }}
  .user-meta {{ font-size: 12px; color: #93C5FD; font-weight: 700; margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.05em; }}
  .agent-card {{
    background: #FFFFFF; border: 1.5px solid #CBD5E1; border-radius: 16px;
    padding: 18px 20px; box-shadow: 0 6px 20px rgba(15, 23, 42, 0.05);
  }}
  .agent-header {{
    display: flex; align-items: center; gap: 10px; font-size: 15.5px; margin-bottom: 14px;
    padding-bottom: 11px; border-bottom: 1px solid #E2E8F0;
  }}
  .pill-green {{
    margin-left: auto; background: #DCFCE7; color: #166534;
    padding: 4px 11px; border-radius: 999px; font-size: 12px; font-weight: 700;
  }}
  .tool-list {{ display: flex; flex-direction: column; gap: 10px; }}
  .tool-step {{
    display: flex; align-items: flex-start; gap: 12px; padding: 11px 14px;
    border-radius: 10px; background: #F8FAFC; border: 1px solid #E2E8F0; font-size: 13.5px;
  }}
  .tool-ok {{ border-left: 4px solid #16A34A; }}
  .tool-run {{ border-left: 4px solid #2563EB; background: #EFF6FF; }}
  .tool-badge {{
    background: #DCFCE7; color: #15803D; font-weight: 800; font-size: 11px;
    padding: 4px 9px; border-radius: 6px; white-space: nowrap; margin-top: 2px;
  }}
  .badge-blue {{ background: #DBEAFE; color: #1D4ED8; }}
  .mono {{ font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 12px; color: #334155; margin-top: 4px; word-break: break-all; }}
  .prd-summary {{
    background: #FFFFFF; border: 1.5px solid #BFDBFE; border-radius: 16px; padding: 18px 22px;
  }}
  .prd-summary h3 {{ font-size: 17px; color: #1E3A8A; margin-bottom: 12px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th, td {{ text-align: left; padding: 9px 11px; border-bottom: 1px solid #E2E8F0; vertical-align: top; }}
  th {{ background: #F1F5F9; color: #334155; font-size: 12px; text-transform: uppercase; letter-spacing: 0.04em; width: 220px; }}
  .staged-notice {{
    background: #EFF6FF; border: 1.5px dashed #60A5FA; border-radius: 14px; padding: 20px 22px;
    color: #1E3A8A; font-size: 15px; line-height: 1.55;
  }}
  .staged-notice p {{ margin-top: 8px; color: #1E40AF; }}
  .composer {{
    margin-top: auto; background: #FFFFFF; border: 1.5px solid #CBD5E1; border-radius: 999px;
    padding: 13px 20px; display: flex; align-items: center; justify-content: space-between;
    color: #64748B; font-size: 14px;
  }}
  .send-btn {{
    background: #1A73E8; color: #FFFFFF; font-weight: 700; font-size: 13px;
    padding: 8px 18px; border-radius: 999px;
  }}
</style>
</head>
<body>
  <header class="ge-topbar">
    <div class="ge-brand">
      <div class="ge-diamond">&#10022;</div>
      <span>Gemini Enterprise</span>
      <span style="color:#64748B;font-weight:500;font-size:15px;">&middot; SimpleTelecom Product Studio</span>
    </div>
    <div class="ge-badges">
      <span class="badge">Persona 1: Maya Chen (Product Manager)</span>
      <span class="badge badge-mcp">Shared Project Memory: Connected</span>
    </div>
  </header>
  <div class="ge-body">
    <aside class="ge-sidebar">
      <div class="side-title">Customer Research Briefs</div>
      <div class="doc-chip">
        <strong>01_q4_funnel_dropoff_report.md</strong>
        <span>Step 3 Checkout Drop-Off: 38.0% &middot; Mobile Attach: 11.5%</span>
      </div>
      <div class="doc-chip">
        <strong>02_autopay_commercial_brief.md</strong>
        <span>Q1 Loyalty Offer: -$30/mo ($10 Auto-Pay + $20 5G Bonus, 18m)</span>
      </div>
      <div class="doc-chip">
        <strong>03_buyflow_cro_a11y_audit.md</strong>
        <span>WCAG 2.1 AA Accessibility &middot; Quote Response &lt;400ms</span>
      </div>
      <div class="side-title" style="margin-top:8px;">Connected Lifecycle Actions</div>
      <div class="mcp-box">
        <strong>Shared Context Steward</strong><br>
        &bull; Launch Release Initiative<br>
        &bull; Seal Plan + Digital Fingerprint<br>
        &bull; Queue Commercial Sign-Off<br>
        &bull; Sync Live to Control Tower
      </div>
    </aside>
    <main class="ge-chat">
      <div class="user-bubble">
        <div class="user-meta">Maya Chen &middot; SimpleTelecom Product Manager &middot; Stage 01 &rarr; 02 Define</div>
        Based on our three Q4 SimpleTelecom research briefs, launch a Standard-track initiative for the <strong>SimpleTelecom Q1 $30 Fiber + 5G Loyalty Bundle (18 months)</strong>, publish the approved Stage 02 product and pricing plan to our shared project memory, and queue commercial sign-off in Control Tower.
      </div>
      {trace_html}
      {response_html}
      <div class="composer" id="ge-composer">
        <span>Ask Gemini Agent to analyze customer data or publish governed plans...</span>
        <span class="send-btn" id="ge-send-btn">Publish Governed Plan &#8599;</span>
      </div>
    </main>
  </div>
</body>
</html>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return out_path


def render_antigravity_ide_html(
    out_path: Path,
    *,
    mode: str,
    wf_id: str,
    prd_sha256: str,
    pytest_output: str = "",
) -> Path:
    """Render Google Antigravity 2.0 dark IDE + integrated terminal (1280x1392 @1.5x)."""
    short_sha = prd_sha256[:20] if prd_sha256 else "verified"

    if mode == "pull_spec":
        tab_title = ".sdd/source_twins/pricing_contract.md — Approved Business Rules (Fingerprinted)"
        editor_body = f"""# Approved Business Plan: {_esc(wf_id)} (Synced From Gemini Enterprise)
# Digital Fingerprint (SHA-256): {_esc(prd_sha256)}
# Status: TAMPER-PROOF CONTRACT (Verified Against Cloud Storage)

## 1. Customer Bundle & Promotional Pricing Rules
| Plan / Add-On                | Monthly Rate | Approved Offer Rule (18-Month Lock) |
| ---------------------------- | ------------ | ----------------------------------- |
| fiber-300 (300 Mbps)         | $49.99/mo    | -$10.00 Auto-Pay | -$20.00 5G Bonus |
| fiber-500 (500 Mbps)         | $69.99/mo    | $69.99 + $35.00 - $30.00 = $74.99   |
| fiber-1000 (1 Gig Symm)      | $89.99/mo    | $89.99 + $35.00 - $30.00 = $94.99   |
| Unlimited 5G Mobile Line     | $35.00/mo    | Unlocks -$20.00 Monthly Bonus       |

## 2. Enterprise Safety & Pricing Guardrails
- Strict web security & WCAG 2.1 AA customer accessibility standards.
- Coding AI is strictly locked out from modifying `testdata/output_golden.json`."""
        term_body = f"""$ agy skill run pull-play-spec --play-id {_esc(wf_id)}
[Shared Project Memory] Fetching approved Stage 02 Product Plan for {_esc(wf_id)}...
[Digital Fingerprint]   Cloud Storage : {_esc(prd_sha256[:44])}...
[Digital Fingerprint]   Local Workspace: {_esc(prd_sha256[:44])}...  [EXACT MATCH]
[Synced Rules]          .sdd/source_twins/intent.md & .sdd/source_twins/pricing_contract.md
[Ready]                 Workspace aligned with Product — ready for Build & Independent Audit."""

    elif mode == "build_sse":
        tab_title = "services/simpletelecom-buyflow/buyflow/pricing.py — Governed Storefront Pricing"
        editor_body = f"""def calculate_bundle_quote(
    plan_id: str,
    include_mobile: bool,
    autopay_enrolled: bool,
    promo_discount_usd: float = 30.0,
    promo_term_months: int = 18,
) -> QuoteBreakdown:
    \"\"\"Compute deterministic penny-accurate SimpleTelecom Step 3 quote.\"\"\"
    base_price = PLAN_CATALOG_USD[plan_id]
    mobile_fee = 35.00 if include_mobile else 0.00
    autopay_discount = 10.00 if autopay_enrolled else 0.00
    bundle_bonus = (
        max(0.0, round(promo_discount_usd - 10.00, 2))
        if (include_mobile and autopay_enrolled)
        else 0.00
    )
    total_discount = round(autopay_discount + bundle_bonus, 2)
    monthly_total = round(base_price + mobile_fee - total_discount, 2)
    return QuoteBreakdown(
        workflow_id="{_esc(wf_id)}",
        monthly_total_usd=monthly_total,
        total_discount_usd=total_discount,
        promo_term_months=promo_term_months,
    )"""
        term_body = f"""$ agy mcp call update_stage_config --play-id {_esc(wf_id)} --stage 05_BUILD --status COMPLETED
[Google Cloud Auth] Verified developer identity -> Shared Context Steward
[Stage 05 Build]    Updated {_esc(wf_id)}:
  target_service = "simpletelecom-buyflow" (v2)
  plan_fingerprint = "{_esc(short_sha)}..."
  status = "COMPLETED"
[Live Team Sync]    Streamed Stage 05 completion to Control Tower (0 disruption to active reviewers)."""

    elif mode == "goldfish_review":
        tab_title = ".agents/skills/maker-checker-review/SKILL.md — Independent Clean-Slate AI Audit"
        editor_body = f"""# Independent Second-Opinion AI Review Scorecard ("AI Never Grades Its Own Homework")
# Initiative  : {_esc(wf_id)}
# Reviewer AI : Gemini 4 Neon — FRESH CLEAN-SLATE SESSION
# Coding Chat : EXCLUDED (Eliminates Self-Confirmation Bias)

[PASS] 1. Business Plan Alignment (.sdd/source_twins/pricing_contract.md)
       - Exact -$30/mo 18-month Fiber + 5G bundle math verified against Maya's plan.
[PASS] 2. Locked Pricing Answer Key (testdata/output_golden.json)
       - 0 lines modified by coding agent (human_approved=true remains intact).
[PASS] 3. Enterprise Web Security & Accessibility
       - Strict browser security headers & safe rendering rules verified.
[PASS] 4. Zero Secrets & Zero Sensitive Data Leaks
       - Clean synthetic SimpleTelecom configuration; Apache-2.0 headers verified.

INDEPENDENT AUDIT VERDICT: APPROVED_FOR_PRICING_VERIFICATION"""
        term_body = f"""$ agy skill run maker-checker-review --isolated-context --model gemini-4-neon
[Clean-Slate Audit] Launched fresh Gemini 4 Neon reviewer (0 bytes of builder chat history)
[Inputs Checked]    Code changes + Fingerprinted Business Plan + Locked Pricing Answer Key
[Audit Result]      4 / 4 Business & Security Checks PASSED (0 blocking issues)
[BigQuery Audit]    Logged independent review scorecard to aidlc_telemetry"""

    else:  # vdg_pytest
        tab_title = "services/simpletelecom-buyflow/testdata/output_golden.json — Human-Locked Pricing Answer Key"
        editor_body = """{
  "schema_version": "vdg-1.0",
  "provenance": {
    "human_approved": true,
    "approved_by": "Maya Chen (Product Lead) & Devon Patel (Staff Architect)",
    "agent_mutable": false,
    "rule": "LOCKED_BY_LEADERSHIP_ANSWER_KEY"
  },
  "scenarios_verified": 15,
  "sample_scenario_fiber_1000_bundle_autopay": {
    "plan_id": "fiber-1000",
    "include_mobile": true,
    "autopay_enrolled": true,
    "expected_base_usd": 89.99,
    "expected_mobile_usd": 35.00,
    "expected_discount_usd": 25.00,
    "expected_monthly_total_usd": 99.99
  }
}"""
        term_body = pytest_output.strip() or (
            "$ .venv/bin/pytest -v services/simpletelecom-buyflow/tests/test_vdg_golden.py\n"
            "======================== 15 passed in 0.42s ========================"
        )

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1280px; height: 1392px; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #0B1120; color: #E2E8F0;
    display: flex; flex-direction: column;
  }}
  .ide-topbar {{
    height: 58px; background: #0F172A; border-bottom: 1px solid #1E293B;
    display: flex; align-items: center; justify-content: space-between; padding: 0 22px;
  }}
  .ide-brand {{ display: flex; align-items: center; gap: 11px; font-size: 18px; font-weight: 700; color: #F8FAFC; }}
  .agy-logo {{
    width: 28px; height: 28px; border-radius: 7px;
    background: linear-gradient(135deg, #3B82F6, #10B981);
    display: flex; align-items: center; justify-content: center; font-weight: 900; font-size: 14px; color: #FFF;
  }}
  .ide-pills {{ display: flex; gap: 9px; }}
  .ipill {{
    padding: 5px 12px; border-radius: 999px; font-size: 12px; font-weight: 700;
    background: #1E293B; color: #93C5FD; border: 1px solid #334155;
  }}
  .ipill-green {{ background: rgba(16, 185, 129, 0.16); color: #6EE7B7; border-color: rgba(16, 185, 129, 0.4); }}
  .ide-main {{ display: flex; flex: 1; overflow: hidden; }}
  .explorer {{
    width: 265px; background: #0F172A; border-right: 1px solid #1E293B;
    padding: 18px 14px; display: flex; flex-direction: column; gap: 7px;
    font-size: 13px; color: #94A3B8;
  }}
  .exp-head {{ font-size: 11px; font-weight: 800; color: #64748B; letter-spacing: 0.08em; text-transform: uppercase; margin-bottom: 6px; }}
  .f-item {{ padding: 7px 10px; border-radius: 7px; font-family: "SF Mono", Menlo, monospace; font-size: 12px; }}
  .f-active {{ background: rgba(59, 130, 246, 0.18); color: #93C5FD; border: 1px solid rgba(59, 130, 246, 0.35); font-weight: 600; }}
  .workbench {{ flex: 1; display: flex; flex-direction: column; overflow: hidden; }}
  .editor-pane {{
    height: 690px; border-bottom: 2px solid #1E293B; display: flex; flex-direction: column;
    background: #0B1120;
  }}
  .tab-bar {{
    height: 42px; background: #111827; border-bottom: 1px solid #1E293B;
    display: flex; align-items: center; padding: 0 18px;
    font-family: "SF Mono", Menlo, monospace; font-size: 12.5px; color: #93C5FD; font-weight: 600;
  }}
  pre.code-box {{
    flex: 1; padding: 22px 26px; overflow: hidden;
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 14px; line-height: 1.62;
    color: #E2E8F0; white-space: pre-wrap;
  }}
  .term-pane {{
    flex: 1; background: #060B14; display: flex; flex-direction: column;
  }}
  .term-bar {{
    height: 40px; background: #0F172A; border-bottom: 1px solid #1E293B;
    display: flex; align-items: center; justify-content: space-between; padding: 0 18px;
    font-size: 12px; font-weight: 700; color: #94A3B8; letter-spacing: 0.05em; text-transform: uppercase;
  }}
  pre.term-box {{
    flex: 1; padding: 20px 24px; overflow: hidden;
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 13.5px; line-height: 1.58;
    color: #6EE7B7; white-space: pre-wrap;
  }}
</style>
</head>
<body>
  <header class="ide-topbar">
    <div class="ide-brand">
      <div class="agy-logo">A</div>
      <span>Google Antigravity 2.0</span>
      <span style="color:#64748B;font-size:14px;font-weight:500;">&middot; simpletelecom-buyflow</span>
    </div>
    <div class="ide-pills">
      <span class="ipill">Persona 3: Devon Patel (Staff Engineer)</span>
      <span class="ipill">Gemini 4 Neon</span>
      <span class="ipill ipill-green">Safety &amp; Pricing Answer Key Locked</span>
    </div>
  </header>
  <div class="ide-main">
    <aside class="explorer">
      <div class="exp-head">Workspace Explorer</div>
      <div class="f-item f-active">.sdd/source_twins/intent.md</div>
      <div class="f-item f-active">.sdd/source_twins/pricing_contract.md</div>
      <div class="f-item">.agents/skills/pull-play-spec/</div>
      <div class="f-item">.agents/skills/maker-checker-review/</div>
      <div class="f-item">.agents/skills/p0-hotfix-fasttrack/</div>
      <div class="f-item">services/simpletelecom-buyflow/</div>
      <div class="f-item">&nbsp;&nbsp;buyflow/app.py</div>
      <div class="f-item">&nbsp;&nbsp;buyflow/pricing.py</div>
      <div class="f-item f-active">&nbsp;&nbsp;testdata/input_golden.json</div>
      <div class="f-item f-active">&nbsp;&nbsp;testdata/output_golden.json</div>
      <div class="f-item">&nbsp;&nbsp;tests/test_vdg_golden.py</div>
    </aside>
    <section class="workbench">
      <div class="editor-pane" id="agy-editor">
        <div class="tab-bar">{_esc(tab_title)}</div>
        <pre class="code-box">{_esc(editor_body)}</pre>
      </div>
      <div class="term-pane" id="agy-terminal">
        <div class="term-bar">
          <span>Google Antigravity Verification Terminal</span>
          <span style="color:#38BDF8;">Active Initiative: {_esc(wf_id)}</span>
        </div>
        <pre class="term-box">{_esc(term_body)}</pre>
      </div>
    </section>
  </div>
</body>
</html>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return out_path


def render_split_screen_html(
    out_path: Path,
    *,
    left_png: Path,
    right_png: Path,
    left_label: str,
    right_label: str,
    sync_badge: str,
) -> Path:
    """Compose two 1920x2088 PNG panes into one 3840x2160 (1920x1080 @2x) split-screen frame."""
    left_uri = left_png.resolve().as_uri()
    right_uri = right_png.resolve().as_uri()
    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1920px; height: 1080px; overflow: hidden;
    background: #0B1120;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    display: flex; flex-direction: column;
  }}
  .split-bar {{
    height: 36px; background: #0F172A; border-bottom: 1px solid #334155;
    display: grid; grid-template-columns: 1fr auto 1fr; align-items: center;
    padding: 0 20px; color: #E2E8F0; font-size: 12px; font-weight: 700; letter-spacing: 0.05em;
  }}
  .lbl-left {{ color: #93C5FD; display: flex; align-items: center; gap: 8px; }}
  .lbl-right {{ color: #6EE7B7; justify-self: end; display: flex; align-items: center; gap: 8px; }}
  .dot {{ width: 8px; height: 8px; border-radius: 50%; display: inline-block; }}
  .sync-pill {{
    background: #1D4ED8; color: #FFFFFF; padding: 4px 14px; border-radius: 999px;
    font-size: 11px; font-weight: 800; letter-spacing: 0.06em;
    border: 1px solid #60A5FA;
  }}
  .panes {{
    flex: 1; display: flex; width: 1920px; height: 1044px; overflow: hidden;
  }}
  .pane {{ width: 959px; height: 1044px; overflow: hidden; }}
  .divider {{ width: 2px; height: 1044px; background: #3B82F6; }}
  .pane img {{ width: 959px; height: 1044px; display: block; object-fit: fill; }}
</style>
</head>
<body>
  <header class="split-bar">
    <div class="lbl-left"><span class="dot" style="background:#60A5FA;"></span><span>{_esc(left_label)}</span></div>
    <div class="sync-pill">{_esc(sync_badge)}</div>
    <div class="lbl-right"><span>{_esc(right_label)}</span><span class="dot" style="background:#34D399;"></span></div>
  </header>
  <div class="panes">
    <div class="pane"><img src="{left_uri}" alt="Left Persona Surface"></div>
    <div class="divider"></div>
    <div class="pane"><img src="{right_uri}" alt="Right Persona Surface"></div>
  </div>
</body>
</html>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return out_path


def render_architecture_swimlane_html(out_path: Path) -> Path:
    """Render crisp 4-Column Google Cloud AI-DLC Reference Architecture Swimlane (1920x1080 @2x)."""
    doc = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  * { box-sizing: border-box; margin: 0; padding: 0; }
  body {
    width: 1920px; height: 1080px; overflow: hidden;
    background: #F8FAFC;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    padding: 26px 34px; display: flex; flex-direction: column; gap: 18px;
  }
  .arch-head {
    display: flex; align-items: center; justify-content: space-between;
    background: #FFFFFF; border: 1.5px solid #CBD5E1; border-radius: 16px;
    padding: 14px 26px; box-shadow: 0 4px 14px rgba(15, 23, 42, 0.04);
  }
  .arch-head h1 { font-size: 24px; font-weight: 800; color: #0F172A; }
  .arch-sub { font-size: 14px; color: #475569; font-weight: 600; }
  .arch-pill {
    background: #1A73E8; color: #FFF; font-size: 12.5px; font-weight: 800;
    padding: 7px 16px; border-radius: 999px; letter-spacing: 0.05em;
  }
  .grid {
    flex: 1; display: grid; grid-template-columns: repeat(4, 1fr); gap: 20px;
  }
  .lane {
    border-radius: 20px; padding: 20px 18px; display: flex; flex-direction: column; gap: 14px;
    border: 2px solid;
  }
  .lane-1 { background: #F0F7FF; border-color: #93C5FD; }
  .lane-2 { background: #FFFBEB; border-color: #FCD34D; }
  .lane-3 { background: #F5F3FF; border-color: #C4B5FD; }
  .lane-4 { background: #ECFDF5; border-color: #6EE7B7; }
  .lane-title { font-size: 18px; font-weight: 800; color: #0F172A; }
  .lane-meta { font-size: 12.5px; color: #475569; font-weight: 600; margin-top: 2px; }
  .box {
    background: #FFFFFF; border-radius: 14px; padding: 15px 16px;
    border: 1.5px solid #CBD5E1; box-shadow: 0 3px 10px rgba(15, 23, 42, 0.04);
    display: flex; flex-direction: column; gap: 6px; flex: 1;
  }
  .box-b { border-color: #2563EB; }
  .box-a { border-color: #D97706; }
  .box-p { border-color: #7C3AED; }
  .box-g { border-color: #059669; }
  .box h3 { font-size: 15.5px; font-weight: 800; color: #0F172A; }
  .box ul { padding-left: 17px; font-size: 13px; color: #334155; line-height: 1.52; }
  .tag {
    margin-top: auto; display: inline-block; align-self: flex-start;
    padding: 4px 10px; border-radius: 6px; font-size: 11.5px; font-weight: 800;
  }
  .t-b { background: #DBEAFE; color: #1E40AF; }
  .t-a { background: #FEF3C7; color: #92400E; }
  .t-p { background: #EDE9FE; color: #5B21B6; }
  .t-g { background: #D1FAE5; color: #065F46; }
</style>
</head>
<body>
  <header class="arch-head">
    <div>
      <h1>Google Cloud Gemini Platform &mdash; Unified Enterprise AI-DLC Architecture</h1>
      <div class="arch-sub">Four Connected Team Surfaces &middot; One Trusted Project Memory &middot; 6-to-8 Week Production Pilot Path</div>
    </div>
    <div class="arch-pill">100% SERVERLESS CLOUD RUN + BUILT-IN GOOGLE SSO</div>
  </header>
  <main class="grid" id="arch-swimlanes">
    <section class="lane lane-1">
      <div>
        <div class="lane-title">1. Four Connected Team Surfaces</div>
        <div class="lane-meta">Product &middot; Leadership &middot; Engineering &middot; Customer</div>
      </div>
      <div class="box box-b">
        <h3>Gemini Enterprise (Product Teams)</h3>
        <ul>
          <li>Turns customer research into approved business plans</li>
          <li>Grounded on Cloud Storage funnel &amp; pricing briefs</li>
          <li>Enterprise Agent Registry &amp; governed access</li>
        </ul>
        <span class="tag t-b">Zero Copy-Paste Origination</span>
      </div>
      <div class="box box-b">
        <h3>Stage 00 Control Tower (Leadership)</h3>
        <ul>
          <li>Built-in Google single sign-on (Cloud Run IAP)</li>
          <li>Executive scorecard: speed, autonomy &amp; safety</li>
          <li>Multi-release portfolio &amp; 10 lifecycle stages</li>
        </ul>
        <span class="tag t-b">Real-Time Portfolio Command</span>
      </div>
      <div class="box box-b">
        <h3>Google Antigravity 2.0 &amp; Storefront</h3>
        <ul>
          <li>One-command sync of fingerprinted business plans</li>
          <li>Clean-slate AI code review &amp; locked pricing tests</li>
          <li>Live SimpleTelecom checkout protected by Google SSO</li>
        </ul>
        <span class="tag t-b">Spec-Driven Engineering</span>
      </div>
    </section>

    <section class="lane lane-2">
      <div>
        <div class="lane-title">2. Trusted Project Memory &amp; Sync</div>
        <div class="lane-meta">Context Steward &middot; Cloud Storage &middot; Pub/Sub</div>
      </div>
      <div class="box box-a">
        <h3>Shared Context Steward (Cloud Run)</h3>
        <ul>
          <li>Connects Gemini Enterprise, Control Tower &amp; IDE</li>
          <li>IAM-authenticated service-to-service security</li>
          <li>Manages plans, approvals, evaluations &amp; releases</li>
        </ul>
        <span class="tag t-a">One Shared Backbone</span>
      </div>
      <div class="box box-a">
        <h3>Versioned Cloud Storage &amp; Firestore</h3>
        <ul>
          <li>Tamper-proof digital fingerprints on every plan</li>
          <li>Atomic active-release switch for customer checkout</li>
          <li>Full parent-child audit trail on emergency fixes</li>
        </ul>
        <span class="tag t-a">Tamper-Proof Lineage</span>
      </div>
      <div class="box box-a">
        <h3>Cloud Pub/Sub Live Event Stream</h3>
        <ul>
          <li>Streams stage, approval, quality &amp; order events</li>
          <li>Secure outbound pull with zero public webhooks</li>
          <li>Updates screens live without losing active edits</li>
        </ul>
        <span class="tag t-a">Sub-Second Team Sync</span>
      </div>
    </section>

    <section class="lane lane-3">
      <div>
        <div class="lane-title">3. Four-Layer Safety &amp; Smart Gates</div>
        <div class="lane-meta">Defense-in-Depth &middot; Risk-Sized Tracks</div>
      </div>
      <div class="box box-p">
        <h3>Clean-Slate Review &amp; Locked Math</h3>
        <ul>
          <li>Laptop checks block secrets &amp; policy drift early</li>
          <li>Independent AI reviewer never grades its own work</li>
          <li>15/15 human-locked pricing scenarios verify math</li>
        </ul>
        <span class="tag t-p">Penny-Accurate Confidence</span>
      </div>
      <div class="box box-p">
        <h3>Vertex Model Armor &amp; Pre-Prod Test</h3>
        <ul>
          <li>Blocks SSNs, card numbers &amp; prompt attacks inline</li>
          <li>Automated vulnerability patching (CodeMender)</li>
          <li>Pre-release security stress-testing before rollout</li>
        </ul>
        <span class="tag t-p">Inline Data Protection</span>
      </div>
      <div class="box box-p">
        <h3>Risk-Sized Tracks &amp; Two-Key Lock</h3>
        <ul>
          <li>Fast (0 pauses) &middot; Standard (1) &middot; Deep (3)</li>
          <li>Routine checks auto-pass with BigQuery audit logs</li>
          <li>Two-key Product + Architecture production lock</li>
        </ul>
        <span class="tag t-p">41 Legacy Gates Collapsed</span>
      </div>
    </section>

    <section class="lane lane-4">
      <div>
        <div class="lane-title">4. Open Models &amp; Earned Autonomy</div>
        <div class="lane-meta">Model Garden &middot; BigQuery &middot; Fast Recovery</div>
      </div>
      <div class="box box-g">
        <h3>Vertex AI Model Garden (No Lock-In)</h3>
        <ul>
          <li>Gemini 4 Carbon (Planning) &amp; Neon (Code/Audit)</li>
          <li>Gemini 4 Hydrogen, 3.8 Flash &amp; 3.5 Flash-Lite</li>
          <li>One-click Claude Sonnet 5.5 with auto-fallback</li>
        </ul>
        <span class="tag t-g">Best Model Per Role</span>
      </div>
      <div class="box box-g">
        <h3>Quality Flywheel &amp; Earned Autonomy</h3>
        <ul>
          <li>BigQuery tracks cycle time, approvals &amp; quality</li>
          <li>Shadow Mode &rarr; Assist Mode (&ge;20 proven runs)</li>
          <li>Assist &rarr; Supervised Autonomy (&ge;50 + Exec sign-off)</li>
        </ul>
        <span class="tag t-g">Data-Backed AI Trust</span>
      </div>
      <div class="box box-g">
        <h3>Closed-Loop Revenue &amp; 12m Hotfix</h3>
        <ul>
          <li>Two-try safety shutoff caps runaway repair loops</li>
          <li>Live customer orders stream straight to leadership</li>
          <li>&gt;15% conversion drop triggers 12.5m fast recovery</li>
        </ul>
        <span class="tag t-g">Production Resilience</span>
      </div>
    </section>
  </main>
</body>
</html>"""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(doc, encoding="utf-8")
    return out_path
