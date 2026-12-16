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
synchronized 50/50 split-screen composites, and live-data-grounded Gemini for
business & Google Antigravity surfaces.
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
            ("1. Gemini for business &rarr; Control Tower", "#1A73E8"),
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
            ("Gemini for business &amp; Antigravity", "#9334E6"),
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
    """Render Gemini for business / Gemini agent surface (1280x1392 @1.5x -> 1920x2088)."""
    short_sha = sha256_hex[:16] if sha256_hex else "pending..."
    gem_star_svg = (
        '<svg width="22" height="22" viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">'
        '<defs><linearGradient id="gstar" x1="2" y1="2" x2="22" y2="22" gradientUnits="userSpaceOnUse">'
        '<stop offset="0%" stop-color="#4285F4"/><stop offset="42%" stop-color="#9B72CB"/>'
        '<stop offset="76%" stop-color="#D96570"/><stop offset="100%" stop-color="#34A853"/>'
        '</linearGradient></defs>'
        '<path d="M12 2C12.3 7.4 16.6 11.7 22 12C16.6 12.3 12.3 16.6 12 22C11.7 16.6 7.4 12.3 2 12C7.4 11.7 11.7 7.4 12 2Z" fill="url(#gstar)"/>'
        "</svg>"
    )
    shield_svg = (
        '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#9AA0A6" stroke-width="1.9" '
        'style="vertical-align:-3px;margin-right:8px;">'
        '<path d="M12 3l7 3v6c0 4.8-3 8.4-7 9.8C8 20.4 5 16.8 5 12V6l7-3z"/>'
        '<path d="M9.5 12.2l1.8 1.8 3.5-3.6"/></svg>'
    )

    is_home = phase == "prompt_staged"
    nav_new_cls = "nav-item active" if is_home else "nav-item"
    nav_tasks_cls = "nav-item" if is_home else "nav-item active"
    recents_html = (
        '<div class="recent-empty">No recent tasks</div>'
        if is_home
        else '<div class="recent-pill current">SimpleTelecom Q1 $30 Promo Plan</div>'
    )

    if is_home:
        main_html = f"""
        <div class="top-right-new">&#9998;</div>
        <div class="home-center">
          <div class="persona-pill">SimpleTelecom Digital Commerce &middot; Gemini for business</div>
          <h1 class="hero-title">Big or small, bring it</h1>
          <div class="composer-card" id="ge-staged-box">
            <div class="comp-header">{shield_svg}<span>Work with Gemini &middot; Shared Context Steward Connected (9 Tools)</span></div>
            <div class="comp-prompt">
              Based on our three Q4 SimpleTelecom customer research reports in Cloud Storage, launch a Standard-track initiative for the <strong>SimpleTelecom Q1 -$30/mo Fiber + 5G Loyalty Bundle (18 months)</strong>, screen and publish the Stage 02 product plan with a digital fingerprint, and queue commercial sign-off in Control Tower.
            </div>
            <div class="comp-toolbar">
              <span class="plus-btn">+</span>
              <div class="right-controls">
                <span class="auto-pill">Auto &nbsp;&#8964;</span>
                <span class="up-btn up-ready" id="ge-send-btn">&#8593;</span>
              </div>
            </div>
          </div>
          <div class="suggestions">
            <div class="sug-head">Grounded SimpleTelecom Knowledge Sources (Cloud Storage)</div>
            <div class="sug-item"><strong>01_q4_funnel_dropoff_report.md</strong><span>38.0% Step 3 checkout drop-off &middot; 11.5% 5G mobile attach baseline</span></div>
            <div class="sug-item"><strong>02_autopay_commercial_brief.md</strong><span>-$30.00/mo 18-month loyalty offer (-$10 Auto-Pay + -$20 5G Bundle bonus)</span></div>
            <div class="sug-item"><strong>03_buyflow_cro_a11y_audit.md</strong><span>WCAG 2.1 AA customer accessibility &amp; sub-400ms quote breakdown</span></div>
          </div>
        </div>"""
    else:
        gate_row = (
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
        summary_block = (
            f"""
            <div class="prd-summary" id="ge-prd-summary">
              <h3>Approved Stage 02 Product Plan Published &amp; Streamed Live</h3>
              <table>
                <tr><th>Business Dimension</th><th>Shared Project Memory Value</th></tr>
                <tr><td>Initiative ID</td><td class="mono"><strong style="color:#8AB4F8;">{_esc(wf_id)}</strong> (Live in Stage 00 Control Tower)</td></tr>
                <tr><td>Customer Offer</td><td><strong>-$30.00/mo for 18 months</strong> ($10 Auto-Pay + $20 5G Bundle Bonus)</td></tr>
                <tr><td>Customer Opportunity</td><td>Fixes 38.0% Step 3 Checkout Drop-Off &middot; Lifts 11.5% Mobile Attach</td></tr>
                <tr><td>Tamper-Proof Record</td><td class="mono">{_esc(artifact_uri)}<br>Digital Fingerprint: <strong style="color:#81C995;">{_esc(short_sha)}...</strong> (Model Armor: PASSED)</td></tr>
                <tr><td>Next Governance Step</td><td><strong>Commercial Scope Sign-Off</strong> &rarr; Ready for Maya Chen (Product Lead)</td></tr>
              </table>
            </div>"""
            if phase == "gate_opened"
            else ""
        )
        main_html = f"""
        <div class="task-wrap">
          <div class="task-topbar">
            <span class="task-title">Task &middot; SimpleTelecom Q1 $30 Fiber + 5G Loyalty Bundle</span>
            <span class="task-sub">Maya Chen &middot; Shared Context Steward Connected</span>
          </div>
          <div class="user-bubble">
            <div class="user-meta">Maya Chen &middot; SimpleTelecom Product Manager &middot; Stage 01 &rarr; 02 Define</div>
            Based on our three Q4 SimpleTelecom research briefs, launch a Standard-track initiative for the <strong>SimpleTelecom Q1 $30 Fiber + 5G Loyalty Bundle (18 months)</strong>, publish the approved Stage 02 product and pricing plan to our shared project memory, and queue commercial sign-off in Control Tower.
          </div>
          <div class="gem-head">{gem_star_svg}<span>Gemini</span></div>
          <div class="agent-card" id="ge-mcp-trace">
            <div class="agent-header">
              <span>&#10003; Used Shared Context Steward &middot; Grounded Business Plan Execution</span>
              <span class="pill-green">Model Armor: PASSED</span>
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
                  <div class="mono">uri={_esc(artifact_uri)}<br>fingerprint={_esc(sha256_hex[:36])}...</div>
                </div>
              </div>
              {gate_row}
            </div>
          </div>
          {summary_block}
          <div class="bottom-composer">
            <div class="bc-left"><span style="font-size:20px;color:#C4C7C5;">+</span> &nbsp;{shield_svg}<span>Work with Gemini</span></div>
            <div class="bc-right"><span>Auto &nbsp;&#8964;</span><span class="up-btn up-ready" id="ge-send-btn">&#8593;</span></div>
          </div>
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
    background: #08090C; color: #E3E3E3;
    display: flex; flex-direction: row;
  }}
  .sidebar {{
    width: 242px; flex-shrink: 0; background: #16171A; border-right: 1px solid #24262B;
    display: flex; flex-direction: column; padding: 18px 12px 14px 12px;
  }}
  .sb-top {{
    display: flex; align-items: center; justify-content: space-between;
    padding: 4px 8px 20px 8px;
  }}
  .sb-brand {{ display: flex; align-items: center; gap: 10px; font-size: 19px; font-weight: 600; color: #E8EAED; }}
  .sb-collapse {{ color: #9AA0A6; font-size: 15px; }}
  .nav-list {{ display: flex; flex-direction: column; gap: 4px; }}
  .nav-item {{
    display: flex; align-items: center; gap: 12px; padding: 10px 12px;
    border-radius: 999px; font-size: 14.5px; color: #C4C7C5;
  }}
  .nav-item.active {{ background: #282A2F; color: #F1F3F4; font-weight: 600; }}
  .nav-ico {{ width: 18px; text-align: center; color: #9AA0A6; }}
  .sb-sec {{
    display: flex; align-items: center; justify-content: space-between;
    padding: 22px 10px 8px 10px; font-size: 13px; color: #9AA0A6; font-weight: 600;
  }}
  .recent-empty {{ padding: 4px 10px; font-size: 13px; color: #75797E; }}
  .recent-pill {{
    padding: 9px 12px; border-radius: 10px; font-size: 13px; color: #E8EAED;
    background: #22252B; font-weight: 500;
  }}
  .sb-footer {{
    margin-top: auto; padding: 12px 8px 4px 8px; display: flex; align-items: center; gap: 10px;
    border-top: 1px solid #23252B;
  }}
  .avatar {{
    width: 32px; height: 32px; border-radius: 999px; background: #1B6EF3;
    color: #FFFFFF; font-size: 14px; font-weight: 700; display: flex; align-items: center; justify-content: center; flex-shrink: 0;
  }}
  .acct-lines {{ flex: 1; min-width: 0; line-height: 1.3; }}
  .acct-email {{ font-size: 12.5px; color: #E3E3E3; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }}
  .acct-dom {{ font-size: 11.5px; color: #8E918F; }}
  .canvas {{
    flex: 1; position: relative; display: flex; flex-direction: column;
    background:
      radial-gradient(ellipse 720px 440px at 50% 44%, rgba(35, 68, 175, 0.44), rgba(18, 30, 82, 0.18) 54%, rgba(8, 9, 12, 0) 78%),
      #08090C;
  }}
  .top-right-new {{ position: absolute; top: 18px; right: 24px; color: #9AA0A6; font-size: 18px; }}
  .home-center {{
    margin: auto; width: 860px; display: flex; flex-direction: column; align-items: center;
    padding: 0 24px;
  }}
  .persona-pill {{
    margin-bottom: 18px; padding: 6px 16px; border-radius: 999px;
    background: rgba(138, 180, 248, 0.14); border: 1px solid rgba(138, 180, 248, 0.35);
    color: #A8C7FA; font-size: 13px; font-weight: 600;
  }}
  .hero-title {{ font-size: 42px; font-weight: 400; color: #ECEFF1; margin-bottom: 30px; letter-spacing: -0.01em; }}
  .composer-card {{
    width: 820px; background: #1E1F23; border: 1.5px solid #353841;
    border-radius: 24px; padding: 22px 24px 18px 24px;
    display: flex; flex-direction: column; gap: 18px;
    box-shadow: 0 20px 52px rgba(0, 0, 0, 0.56);
  }}
  .comp-header {{ font-size: 14px; color: #9AA0A6; font-weight: 500; }}
  .comp-prompt {{ font-size: 16.5px; line-height: 1.55; color: #F1F3F4; }}
  .comp-toolbar {{ display: flex; align-items: center; justify-content: space-between; margin-top: 8px; }}
  .plus-btn {{ font-size: 24px; color: #C4C7C5; padding: 0 6px; }}
  .right-controls {{ display: flex; align-items: center; gap: 14px; }}
  .auto-pill {{ font-size: 14.5px; color: #C4C7C5; font-weight: 500; }}
  .up-btn {{
    width: 38px; height: 38px; border-radius: 999px; background: #8AB4F8; color: #08090C;
    display: flex; align-items: center; justify-content: center; font-size: 18px; font-weight: 800;
  }}
  .suggestions {{ width: 800px; margin-top: 34px; display: flex; flex-direction: column; gap: 16px; }}
  .sug-head {{ font-size: 13.5px; font-weight: 600; color: #E3E3E3; }}
  .sug-item {{
    padding: 12px 16px; border-radius: 12px; background: rgba(30, 31, 35, 0.72);
    border: 1px solid #262932; line-height: 1.42;
  }}
  .sug-item strong {{ display: block; font-size: 14px; color: #D2E3FC; margin-bottom: 2px; }}
  .sug-item span {{ font-size: 13px; color: #9AA0A6; }}
  .task-wrap {{
    flex: 1; display: flex; flex-direction: column; padding: 26px 30px 22px 30px; gap: 18px;
  }}
  .task-topbar {{
    display: flex; align-items: center; justify-content: space-between;
    padding-bottom: 12px; border-bottom: 1px solid #1F2229;
  }}
  .task-title {{ font-size: 16px; font-weight: 600; color: #E8EAED; }}
  .task-sub {{ font-size: 12.5px; color: #8AB4F8; font-weight: 600; }}
  .user-bubble {{
    align-self: flex-end; max-width: 880px; background: #26282E; color: #F1F3F4;
    border: 1px solid #353842; border-radius: 20px 20px 6px 20px;
    padding: 16px 20px; font-size: 15px; line-height: 1.5;
  }}
  .user-meta {{ font-size: 11.5px; color: #8AB4F8; font-weight: 700; margin-bottom: 6px; text-transform: uppercase; letter-spacing: 0.05em; }}
  .gem-head {{ display: flex; align-items: center; gap: 10px; font-size: 15.5px; font-weight: 600; color: #E8EAED; }}
  .agent-card {{
    background: #14161B; border: 1.5px solid #2A2E39; border-radius: 16px; padding: 16px 18px;
  }}
  .agent-header {{
    display: flex; align-items: center; gap: 10px; font-size: 14.5px; font-weight: 600;
    color: #A8C7FA; margin-bottom: 12px; padding-bottom: 10px; border-bottom: 1px solid #232730;
  }}
  .pill-green {{
    margin-left: auto; background: rgba(30, 142, 62, 0.22); color: #81C995;
    border: 1px solid rgba(129, 201, 149, 0.35); padding: 4px 11px; border-radius: 999px; font-size: 12px; font-weight: 700;
  }}
  .tool-list {{ display: flex; flex-direction: column; gap: 9px; }}
  .tool-step {{
    display: flex; align-items: flex-start; gap: 12px; padding: 10px 13px;
    border-radius: 10px; background: #1B1E25; border: 1px solid #282C36; font-size: 13.5px; color: #E8EAED;
  }}
  .tool-ok {{ border-left: 4px solid #34A853; }}
  .tool-run {{ border-left: 4px solid #60A5FA; background: #172033; }}
  .tool-badge {{
    background: rgba(52, 168, 83, 0.18); color: #81C995; font-weight: 800; font-size: 11px;
    padding: 4px 9px; border-radius: 6px; white-space: nowrap; margin-top: 2px;
  }}
  .badge-blue {{ background: rgba(96, 165, 250, 0.2); color: #93C5FD; }}
  .mono {{ font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 12px; color: #9AA0A6; margin-top: 4px; word-break: break-all; }}
  .prd-summary {{
    background: #14161B; border: 1.5px solid #2A2E39; border-radius: 16px; padding: 16px 20px;
  }}
  .prd-summary h3 {{ font-size: 16.5px; color: #E8EAED; margin-bottom: 10px; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 13.5px; }}
  th, td {{ text-align: left; padding: 8px 11px; border-bottom: 1px solid #232730; color: #D2D5D9; vertical-align: top; }}
  th {{ background: #191C23; color: #9AA0A6; font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.04em; width: 215px; }}
  .bottom-composer {{
    margin-top: auto; background: #1E1F23; border: 1px solid #303238; border-radius: 22px;
    padding: 12px 18px; display: flex; align-items: center; justify-content: space-between;
  }}
  .bc-left {{ display: flex; align-items: center; gap: 10px; color: #9AA0A6; font-size: 14.5px; }}
  .bc-right {{ display: flex; align-items: center; gap: 12px; color: #C4C7C5; font-size: 13.5px; }}
</style>
</head>
<body>
  <aside class="sidebar">
    <div class="sb-top">
      <div class="sb-brand">{gem_star_svg}<span>Gemini</span></div>
      <div class="sb-collapse">&#9707;</div>
    </div>
    <div class="nav-list">
      <div class="{nav_new_cls}"><span class="nav-ico">&#9998;</span><span>New</span></div>
      <div class="{nav_tasks_cls}"><span class="nav-ico">&#9745;</span><span>Tasks</span></div>
      <div class="nav-item"><span class="nav-ico">&#9719;</span><span>Scheduled</span></div>
      <div class="nav-item"><span class="nav-ico">&#9881;</span><span>Customize</span></div>
      <div class="nav-item"><span class="nav-ico">&bull;&bull;&bull;</span><span>1 more</span></div>
    </div>
    <div class="sb-sec"><span>Projects &nbsp;&rsaquo;</span><span style="font-size:16px;">+</span></div>
    <div class="sb-sec"><span>Recents</span><span>&#9096;</span></div>
    {recents_html}
    <div class="sb-footer">
      <div class="avatar">M</div>
      <div class="acct-lines">
        <div class="acct-email">maya.chen@simpletelec...</div>
        <div class="acct-dom">simpletelecom.com</div>
      </div>
    </div>
  </aside>
  <main class="canvas">
    {main_html}
  </main>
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
    """Render Google Antigravity desktop App (Chat Canvas + Auxiliary Pane, 1280x1392 @1.5x)."""
    short_sha = prd_sha256[:20] if prd_sha256 else "verified"
    sha_40 = prd_sha256[:40] if prd_sha256 else "verified"

    tab_art_cls = "aux-tab"
    tab_diff_cls = "aux-tab"
    tab_sub_cls = "aux-tab"
    tab_term_cls = "aux-tab"

    if mode == "pull_spec":
        tab_art_cls = "aux-tab aux-active"
        user_prompt = (
            f"<code>/pull-play-spec</code> Sync the approved Stage 02 business plan for "
            f"<strong>{_esc(wf_id)}</strong> into <code>.sdd/source_twins/</code> and verify its SHA-256 fingerprint."
        )
        chat_card_title = "Skill /pull-play-spec · Context Steward OIDC MCP"
        chat_card_badge = "SHA-256 MATCH"
        chat_steps_html = f"""
          <div class="mcp-step mcp-ok">
            <span class="mcp-tag">MCP</span>
            <div>
              <strong>aidlc-context-steward &rarr; get_latest_artifact("{_esc(wf_id)}", "prd")</strong>
              <div class="mcp-mono">Cloud Storage SHA-256: {_esc(sha_40)}... == Local .sdd/ [EXACT MATCH]</div>
            </div>
          </div>
          <div class="mcp-step mcp-ok">
            <span class="mcp-tag">PINNED</span>
            <div>
              <strong>Updated .sdd/source_twins/{{intent.md, pricing_contract.md, manifest.json}}</strong>
              <div class="mcp-mono">Scope: README.md &middot; Answer key testdata/output_golden.json remains human-locked</div>
            </div>
          </div>"""
        aux_header_right = ".sdd/source_twins/pricing_contract.md · TAMPER-PROOF CONTRACT"
        aux_body = (
            f"# Approved Business Plan: {wf_id} (Synced From Gemini for business)\n"
            f"# Digital Fingerprint (SHA-256): {prd_sha256}\n"
            "# Status: VERIFIED AGAINST OBJECT-VERSIONED CLOUD STORAGE\n\n"
            "| Plan / Add-On            | Base Rate | Governed Offer Rule (18-Month Lock) |\n"
            "| ------------------------ | --------- | ----------------------------------- |\n"
            "| fiber-300 (300 Mbps)     | $49.99/mo | -$10.00 Auto-Pay | -$20.00 5G Bonus |\n"
            "| fiber-500 (500 Mbps)     | $69.99/mo | $69.99 + $35.00 - $30.00 = $74.99   |\n"
            "| fiber-1000 (1 Gig Symm)  | $89.99/mo | $89.99 + $35.00 - $30.00 = $94.99   |\n"
            "| Unlimited 5G Mobile Line | $35.00/mo | Unlocks -$20.00 Monthly Bonus       |\n\n"
            "Guardrail: Coding agent is strictly barred from editing testdata/output_golden.json."
        )
        aux_is_terminal = False

    elif mode == "build_sse":
        tab_diff_cls = "aux-tab aux-active"
        user_prompt = (
            f"Implement the governed <strong>-$30/mo · 18-month</strong> bundle calculation in "
            f"<code>buyflow/pricing.py</code> per <code>@pricing_contract.md</code> and publish Stage 05 Build completion."
        )
        chat_card_title = "Stage 05 Build · Code Edit & Live Control Tower Sync"
        chat_card_badge = "05_BUILD COMPLETED"
        chat_steps_html = f"""
          <div class="mcp-step mcp-ok">
            <span class="mcp-tag">EDIT</span>
            <div>
              <strong>Updated buyflow/pricing.py (+24 -4) &middot; Zero changes to testdata/output_golden.json</strong>
              <div class="mcp-mono">Deterministic quote breakdown wired to governed promo_discount_usd &amp; promo_term_months</div>
            </div>
          </div>
          <div class="mcp-step mcp-ok">
            <span class="mcp-tag">MCP</span>
            <div>
              <strong>aidlc-context-steward &rarr; update_stage_config("{_esc(wf_id)}", "05_BUILD", "COMPLETED")</strong>
              <div class="mcp-mono">Streamed live over Pub/Sub &rarr; SSE to Control Tower (0 disruption to Stage 04 notes)</div>
            </div>
          </div>"""
        aux_header_right = "buyflow/pricing.py · Working Tree Diff (+24 -4)"
        aux_body = (
            "def calculate_bundle_quote(\n"
            "    plan_id: str,\n"
            "    include_mobile: bool,\n"
            "    autopay_enrolled: bool,\n"
            "    promo_discount_usd: float = 30.0,\n"
            "    promo_term_months: int = 18,\n"
            ") -> QuoteBreakdown:\n"
            '    """Compute penny-accurate SimpleTelecom Step 3 quote from pinned contract."""\n'
            "    base_price = PLAN_CATALOG_USD[plan_id]\n"
            "    mobile_fee = 35.00 if include_mobile else 0.00\n"
            "    autopay_discount = 10.00 if autopay_enrolled else 0.00\n"
            "    bundle_bonus = (\n"
            "        max(0.0, round(promo_discount_usd - 10.00, 2))\n"
            "        if (include_mobile and autopay_enrolled)\n"
            "        else 0.00\n"
            "    )\n"
            "    total_discount = round(autopay_discount + bundle_bonus, 2)\n"
            "    monthly_total = round(base_price + mobile_fee - total_discount, 2)\n"
            f'    return QuoteBreakdown(workflow_id="{wf_id}", monthly_total_usd=monthly_total)'
        )
        aux_is_terminal = False

    elif mode == "goldfish_review":
        tab_sub_cls = "aux-tab aux-active"
        user_prompt = (
            f"<code>/maker-checker-review</code> Run an isolated clean-slate Gemini 4 Neon audit of "
            f"<code>git diff</code> against <code>.sdd/source_twins/</code> and <code>testdata/output_golden.json</code>."
        )
        chat_card_title = "Independent Clean-Slate AI Review · AI Never Grades Its Own Homework"
        chat_card_badge = "4 / 4 CHECKS PASSED"
        chat_steps_html = f"""
          <div class="mcp-step mcp-ok">
            <span class="mcp-tag">PASS</span>
            <div>
              <strong>1. Business Plan Alignment &amp; 2. Locked Answer Key Integrity</strong>
              <div class="mcp-mono">Exact -$30/mo · 18m math matches Maya's plan &middot; 0 bytes modified in output_golden.json</div>
            </div>
          </div>
          <div class="mcp-step mcp-ok">
            <span class="mcp-tag">PASS</span>
            <div>
              <strong>3. Strict Web Security (CSP / Zero innerHTML) &amp; 4. Secret / License Hygiene</strong>
              <div class="mcp-mono">Clean synthetic SimpleTelecom config &middot; Verdict: APPROVED_FOR_PRICING_VERIFICATION</div>
            </div>
          </div>"""
        aux_header_right = "Subagent: research (Gemini 4 Neon · 0 Bytes of Builder Chat History)"
        aux_body = (
            f"[Subagent Spawned] Role: Independent PR Reviewer · Model: gemini-4-neon\n"
            f"[Context Boundary] Builder conversation excluded (0 shared turns · clean-room session)\n"
            f"[Inputs Mounted]   1. git diff (buyflow/pricing.py)\n"
            f"                   2. .sdd/source_twins/pricing_contract.md (sha256:{short_sha}...)\n"
            f"                   3. testdata/output_golden.json (human_approved=true, agent_mutable=false)\n"
            f"                   4. .agents/rules/buyflow_rules.md\n\n"
            f"[PASS] Offer Math      : Fiber 500 ($69.99) + 5G ($35.00) - $30.00 = $74.99/mo (18m)\n"
            f"[PASS] Golden Tamper   : git diff testdata/output_golden.json -> 0 lines changed\n"
            f"[PASS] Security & A11y : Strict CSP headers, WCAG 2.1 AA labels & Apache-2.0 header\n"
            f"[BigQuery Telemetry]   Logged independent L2 review verdict to aidlc_telemetry"
        )
        aux_is_terminal = True

    else:  # vdg_pytest
        tab_term_cls = "aux-tab aux-active"
        user_prompt = (
            "Execute the 15 human-locked Verification-Driven Generation (VDG) pricing scenarios in "
            "<code>tests/test_vdg_golden.py</code> and publish Stage 06 Verify status."
        )
        chat_card_title = "Stage 06 Verify · 15 Human-Locked Golden Pricing Vectors"
        chat_card_badge = "15 / 15 PASSED"
        chat_steps_html = f"""
          <div class="mcp-step mcp-ok">
            <span class="mcp-tag">LOCKED</span>
            <div>
              <strong>testdata/output_golden.json &middot; Approved by Maya Chen &amp; Devon Patel</strong>
              <div class="mcp-mono">human_approved=true &middot; agent_mutable=false &middot; SHA-256 provenance verified pre-test</div>
            </div>
          </div>
          <div class="mcp-step mcp-ok">
            <span class="mcp-tag">MCP</span>
            <div>
              <strong>aidlc-context-steward &rarr; update_stage_config("{_esc(wf_id)}", "06_VERIFY", "COMPLETED")</strong>
              <div class="mcp-mono">vdg_golden_cases_passed="15/15" &middot; goldfish_review_status="PASSED"</div>
            </div>
          </div>"""
        raw_pytest = pytest_output.strip() or (
            "$ pytest -v tests/test_vdg_golden.py\n"
            "======================== 15 passed in 0.42s ========================"
        )
        aux_header_right = f"Terminal · simpletelecom-buyflow ({wf_id})"
        aux_body = (
            "# Provenance Guard: testdata/output_golden.json (human_approved=true, agent_mutable=false)\n"
            f"{raw_pytest}"
        )
        aux_is_terminal = True

    aux_pre_cls = "aux-pre aux-term-green" if aux_is_terminal else "aux-pre"

    doc = f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<style>
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    width: 1280px; height: 1392px; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
    background: #0B0F19; color: #E2E8F0;
    display: flex; flex-direction: column;
  }}
  .app-topbar {{
    height: 56px; background: #0F172A; border-bottom: 1px solid #1E293B;
    display: flex; align-items: center; justify-content: space-between; padding: 0 20px;
  }}
  .win-left {{ display: flex; align-items: center; gap: 12px; }}
  .win-dots {{ display: flex; gap: 7px; margin-right: 4px; }}
  .wdot {{ width: 11px; height: 11px; border-radius: 50%; background: #334155; }}
  .wdot-r {{ background: #EF4444; }}
  .wdot-y {{ background: #F59E0B; }}
  .wdot-g {{ background: #10B981; }}
  .agy-logo {{
    width: 28px; height: 28px; border-radius: 8px;
    background: linear-gradient(135deg, #3B82F6, #10B981);
    display: flex; align-items: center; justify-content: center;
    font-weight: 900; font-size: 14px; color: #FFFFFF;
  }}
  .app-title {{ font-size: 17px; font-weight: 700; color: #F8FAFC; }}
  .proj-chip {{
    padding: 4px 11px; border-radius: 7px; background: #1E293B; border: 1px solid #334155;
    font-family: "SF Mono", Menlo, monospace; font-size: 12px; color: #93C5FD; font-weight: 600;
  }}
  .top-pills {{ display: flex; gap: 8px; align-items: center; }}
  .tpill {{
    padding: 5px 12px; border-radius: 999px; font-size: 12px; font-weight: 700;
    background: #1E293B; color: #CBD5E1; border: 1px solid #334155;
  }}
  .tpill-neon {{ color: #93C5FD; border-color: rgba(96, 165, 250, 0.45); background: rgba(30, 64, 175, 0.25); }}
  .tpill-ok {{ color: #6EE7B7; border-color: rgba(16, 185, 129, 0.45); background: rgba(16, 185, 129, 0.14); }}
  .app-shell {{ display: flex; flex: 1; overflow: hidden; }}
  .agy-sidebar {{
    width: 228px; background: #0D1322; border-right: 1px solid #1E293B;
    padding: 16px 12px; display: flex; flex-direction: column; gap: 6px;
  }}
  .sb-btn-new {{
    padding: 9px 12px; border-radius: 10px; background: #1E293B; border: 1px solid #334155;
    color: #F8FAFC; font-size: 13px; font-weight: 700; margin-bottom: 8px;
  }}
  .sb-nav {{
    padding: 8px 10px; border-radius: 8px; font-size: 13px; color: #94A3B8; font-weight: 500;
    display: flex; align-items: center; justify-content: space-between;
  }}
  .sb-nav-active {{ background: rgba(59, 130, 246, 0.16); color: #BFDBFE; font-weight: 700; }}
  .sb-badge {{
    font-size: 10.5px; padding: 2px 7px; border-radius: 999px;
    background: rgba(16, 185, 129, 0.16); color: #6EE7B7; font-weight: 700;
  }}
  .sb-section {{
    margin-top: 14px; padding: 0 6px; font-size: 10.5px; font-weight: 800;
    color: #64748B; letter-spacing: 0.08em; text-transform: uppercase;
  }}
  .ws-card {{
    margin-top: 6px; padding: 10px; border-radius: 10px;
    background: #111827; border: 1px solid #1F2937;
    display: flex; flex-direction: column; gap: 6px;
  }}
  .ws-name {{ font-size: 12.5px; font-weight: 700; color: #E2E8F0; }}
  .ws-file {{ font-family: "SF Mono", Menlo, monospace; font-size: 11px; color: #93C5FD; }}
  .ws-file-dim {{ font-family: "SF Mono", Menlo, monospace; font-size: 11px; color: #94A3B8; }}
  .sb-user {{
    margin-top: auto; padding-top: 12px; border-top: 1px solid #1E293B;
    display: flex; align-items: center; gap: 9px;
  }}
  .u-av {{
    width: 30px; height: 30px; border-radius: 999px; background: #2563EB;
    color: #FFF; font-size: 13px; font-weight: 800; display: flex; align-items: center; justify-content: center;
  }}
  .u-meta {{ font-size: 11.5px; color: #CBD5E1; line-height: 1.3; }}
  .u-sub {{ font-size: 10.5px; color: #64748B; }}
  .main-col {{ flex: 1; display: flex; flex-direction: column; overflow: hidden; }}
  .chat-canvas {{
    height: 610px; background: #0B0F19; border-bottom: 2px solid #1E293B;
    padding: 18px 24px 14px 24px; display: flex; flex-direction: column; gap: 14px;
  }}
  .canvas-head {{
    display: flex; align-items: center; justify-content: space-between;
    padding-bottom: 10px; border-bottom: 1px solid #1E293B;
  }}
  .ch-left {{ font-size: 14.5px; font-weight: 700; color: #F1F5F9; }}
  .ch-right {{ font-size: 12px; font-weight: 700; color: #60A5FA; }}
  .prompt-bubble {{
    align-self: flex-end; max-width: 920px; background: #1E293B; color: #F8FAFC;
    border: 1px solid #334155; border-radius: 18px 18px 4px 18px;
    padding: 13px 18px; font-size: 14.5px; line-height: 1.48;
  }}
  .prompt-bubble code {{
    background: rgba(59, 130, 246, 0.22); color: #93C5FD; padding: 2px 7px;
    border-radius: 5px; font-family: "SF Mono", Menlo, monospace; font-size: 13px; font-weight: 700;
  }}
  .prompt-who {{
    font-size: 11px; font-weight: 800; color: #93C5FD; text-transform: uppercase;
    letter-spacing: 0.05em; margin-bottom: 4px;
  }}
  .agent-turn {{
    background: #111827; border: 1.5px solid #263248; border-radius: 14px;
    padding: 14px 18px; display: flex; flex-direction: column; gap: 10px;
  }}
  .at-head {{
    display: flex; align-items: center; justify-content: space-between;
    padding-bottom: 9px; border-bottom: 1px solid #1E293B;
    font-size: 14px; font-weight: 700; color: #BFDBFE;
  }}
  .at-badge {{
    padding: 4px 11px; border-radius: 999px; font-size: 11.5px; font-weight: 800;
    background: rgba(16, 185, 129, 0.18); color: #6EE7B7; border: 1px solid rgba(16, 185, 129, 0.4);
  }}
  .mcp-step {{
    display: flex; align-items: flex-start; gap: 11px; padding: 9px 12px;
    border-radius: 9px; background: #0F172A; border: 1px solid #1E293B;
    border-left: 4px solid #10B981; font-size: 13.5px; color: #E2E8F0;
  }}
  .mcp-tag {{
    padding: 3px 8px; border-radius: 5px; background: rgba(59, 130, 246, 0.2);
    color: #93C5FD; font-size: 11px; font-weight: 800; margin-top: 2px; white-space: nowrap;
  }}
  .mcp-mono {{
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 12px;
    color: #94A3B8; margin-top: 3px;
  }}
  .composer-bar {{
    margin-top: auto; background: #111827; border: 1px solid #293548; border-radius: 14px;
    padding: 9px 15px; display: flex; align-items: center; justify-content: space-between;
    font-size: 12.5px; color: #94A3B8;
  }}
  .aux-pane {{
    flex: 1; background: #070B14; display: flex; flex-direction: column; overflow: hidden;
  }}
  .aux-bar {{
    height: 44px; background: #0F172A; border-bottom: 1px solid #1E293B;
    display: flex; align-items: center; justify-content: space-between; padding: 0 18px;
  }}
  .aux-tabs {{ display: flex; gap: 6px; align-items: center; }}
  .aux-label {{
    font-size: 11px; font-weight: 800; color: #64748B; text-transform: uppercase;
    letter-spacing: 0.07em; margin-right: 8px; white-space: nowrap;
  }}
  .aux-tab {{
    padding: 5px 11px; border-radius: 7px; font-size: 12px; font-weight: 600; color: #94A3B8; white-space: nowrap;
  }}
  .aux-active {{
    background: rgba(59, 130, 246, 0.2); color: #93C5FD; border: 1px solid rgba(59, 130, 246, 0.4); font-weight: 700;
  }}
  .aux-path {{
    font-family: "SF Mono", Menlo, monospace; font-size: 11.5px; color: #38BDF8; font-weight: 600; white-space: nowrap;
  }}
  .aux-pre {{
    flex: 1; padding: 18px 24px; overflow: hidden;
    font-family: "SF Mono", Menlo, Consolas, monospace; font-size: 13.5px; line-height: 1.56;
    color: #E2E8F0; white-space: pre-wrap;
  }}
  .aux-term-green {{ color: #6EE7B7; }}
</style>
</head>
<body>
  <header class="app-topbar">
    <div class="win-left">
      <div class="win-dots"><span class="wdot wdot-r"></span><span class="wdot wdot-y"></span><span class="wdot wdot-g"></span></div>
      <div class="agy-logo">A</div>
      <span class="app-title">Google Antigravity</span>
      <span class="proj-chip">~/workspaces/simpletelecom-buyflow</span>
    </div>
    <div class="top-pills">
      <span class="tpill tpill-neon">Gemini 4 Neon</span>
      <span class="tpill tpill-ok">MCP: aidlc-context-steward (OIDC)</span>
    </div>
  </header>
  <div class="app-shell">
    <aside class="agy-sidebar">
      <div class="sb-btn-new">+ New Conversation</div>
      <div class="sb-nav sb-nav-active"><span>Conversations</span><span class="sb-badge">1</span></div>
      <div class="sb-nav"><span>Projects</span><span>1</span></div>
      <div class="sb-nav"><span>Scheduled Tasks</span></div>
      <div class="sb-nav"><span>Plugins</span><span class="sb-badge">OIDC</span></div>
      <div class="sb-nav"><span>Settings</span></div>
      <div class="sb-section">Isolated Workspace</div>
      <div class="ws-card">
        <div class="ws-name">simpletelecom-buyflow</div>
        <div class="ws-file">README.md (Scope)</div>
        <div class="ws-file">.sdd/source_twins/</div>
        <div class="ws-file-dim">/pull-play-spec</div>
        <div class="ws-file-dim">/maker-checker-review</div>
        <div class="ws-file-dim">/p0-hotfix-fasttrack</div>
        <div class="ws-file">testdata/output_golden.json</div>
      </div>
      <div class="sb-user">
        <div class="u-av">D</div>
        <div>
          <div class="u-meta">Devon Patel</div>
          <div class="u-sub">Staff Engineer &middot; Isolated Profile</div>
        </div>
      </div>
    </aside>
    <section class="main-col">
      <div class="chat-canvas" id="agy-editor">
        <div class="canvas-head">
          <span class="ch-left">Chat Canvas &middot; Governed Buyflow Delivery ({_esc(wf_id)})</span>
          <span class="ch-right">Answer Key Locked &middot; Zero Personal Repo Leakage</span>
        </div>
        <div class="prompt-bubble">
          <div class="prompt-who">Devon Patel &middot; Staff Engineer</div>
          {user_prompt}
        </div>
        <div class="agent-turn">
          <div class="at-head">
            <span>Google Antigravity Agent &middot; Gemini 4 Neon</span>
            <span class="at-badge">{_esc(chat_card_badge)}</span>
          </div>
          {chat_steps_html}
        </div>
        <div class="composer-bar">
          <span>Ask anything, <strong>/</strong> for workspace skills, <strong>@</strong> to mention files or MCP tools...</span>
          <span style="color:#93C5FD;font-weight:700;">Gemini 4 Neon (High) &nbsp;&#8593;</span>
        </div>
      </div>
      <div class="aux-pane" id="agy-terminal">
        <div class="aux-bar">
          <div class="aux-tabs">
            <span class="aux-label">Auxiliary Pane</span>
            <span class="{tab_art_cls}">Artifacts</span>
            <span class="{tab_diff_cls}">Files Changed</span>
            <span class="{tab_sub_cls}">Subagents</span>
            <span class="{tab_term_cls}">Terminals</span>
          </div>
          <span class="aux-path">{_esc(aux_header_right)}</span>
        </div>
        <pre class="{aux_pre_cls}">{_esc(aux_body)}</pre>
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
      <h1>Google Cloud Gemini platform &mdash; Unified Enterprise AI-DLC Architecture</h1>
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
        <h3>Gemini for business (Product Teams)</h3>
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
        <h3>Google Antigravity &amp; Storefront</h3>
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
          <li>Connects Gemini for business, Control Tower &amp; IDE</li>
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
        <h3>Model Armor &amp; Pre-Prod Test</h3>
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
        <h3>Model Garden in Gemini platform</h3>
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
