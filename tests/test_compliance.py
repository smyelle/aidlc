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

"""Automated repository compliance, security-hygiene, and git-hygiene checks.

Enforces SPEC.md Section 6.4 and AGENTS.md non-negotiable guardrails:
  1. 100% Apache-2.0 (`Copyright 2026 Google LLC`) headers on source files.
  2. Zero deprecated/retired model IDs and zero banned legacy product names.
  3. Strict secure web controls in static HTML/JS/CSS assets (zero unsafe DOM
     APIs, zero inline scripts/styles/event handlers, zero external CDN/fonts).
  4. Zero hardcoded API keys, private keys, or non-synthetic customer NDA terms.
  5. Git hygiene: `PLAN.md`, `.env`, and temporary screenshots/artifacts are
     never tracked or staged.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent

EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    "node_modules",
    "dist",
    "build",
    ".next",
}

IGNORED_LOCAL_FILES = {
    "PLAN.md",
    "AGENTS.md",
    ".env",
    ".env.local",
}

SOURCE_HEADER_EXTENSIONS = {".py", ".sh", ".sql", ".js", ".ts", ".swift"}
TEXT_SCAN_EXTENSIONS = {
    ".py",
    ".sh",
    ".sql",
    ".js",
    ".ts",
    ".swift",
    ".html",
    ".css",
    ".md",
    ".dendrite",
    ".mmd",
    ".yaml",
    ".yml",
    ".json",
    ".toml",
    ".txt",
    ".vtt",
    ".srt",
    ".dockerfile",
}

POLICY_EXEMPTION_PATHS = {
    "AGENTS.md",
    ".agents/rules/buyflow_rules.md",
    "tests/test_compliance.py",
}

POLICY_EXEMPTION_LINE_RE = re.compile(
    r"(never|retired|deprecated|banned|prohibited|legacy|forbidden|must not|do not use)",
    re.IGNORECASE,
)


def _iter_repo_files(*, extensions: set[str] | None = None) -> list[Path]:
    """Return sorted repository files excluding virtualenvs, git metadata, and ignored locals."""
    results: list[Path] = []
    for path in sorted(REPO_ROOT.rglob("*")):
        if not path.is_file():
            continue
        rel = path.relative_to(REPO_ROOT)
        if rel.parts and rel.parts[0] == "docs":
            continue
        if any(part in EXCLUDED_DIRS for part in rel.parts):
            continue
        if rel.as_posix() in IGNORED_LOCAL_FILES or path.name in IGNORED_LOCAL_FILES:
            continue
        if extensions is not None:
            if path.suffix.lower() not in extensions and path.name != "Dockerfile":
                continue
        results.append(path)
    return results


# ---------------------------------------------------------------------------
# 1. Apache-2.0 License Headers (100% of .py, .sh, .sql, .js, .ts)
# ---------------------------------------------------------------------------


def test_apache_2_license_headers() -> None:
    """Every .py, .sh, .sql, .js, and .ts file MUST begin with the Google LLC Apache-2.0 header."""
    source_files = _iter_repo_files(extensions=SOURCE_HEADER_EXTENSIONS)
    assert len(source_files) >= 10, f"Expected >= 10 source files, found {len(source_files)}"

    missing: list[str] = []
    for path in source_files:
        head = "\n".join(path.read_text(encoding="utf-8").splitlines()[:25])
        if (
            "Copyright 2026 Google LLC" not in head
            or "Apache License, Version 2.0" not in head
        ):
            missing.append(path.relative_to(REPO_ROOT).as_posix())

    assert not missing, (
        "Source files missing 'Copyright 2026 Google LLC' / 'Apache License, Version 2.0' header:\n"
        + "\n".join(f"  - {item}" for item in missing)
    )


# ---------------------------------------------------------------------------
# 2. Zero Deprecated Models & Zero Banned Product Terms
# ---------------------------------------------------------------------------


def test_no_deprecated_models_or_banned_product_terms() -> None:
    """Enforce post-Oct 2026 Gemini Brand Unification, GA/LTS models, and zero codename leaks."""
    # Construct patterns dynamically so this compliance test file never embeds raw banned literals.
    deprecated_patterns: list[tuple[str, re.Pattern[str]]] = [
        ("deprecated_25_pro", re.compile(r"\bgemini-" + r"2\.5-pro\b", re.IGNORECASE)),
        ("deprecated_25_flash", re.compile(r"\bgemini-" + r"2\.5-flash\b", re.IGNORECASE)),
        (
            "deprecated_35_flash_non_lite",
            re.compile(r"\bgemini-" + r"3\.5-flash(?!-lite\b)\b", re.IGNORECASE),
        ),
        ("deprecated_4_argon", re.compile(r"\bgemini-" + r"4-argon\b", re.IGNORECASE)),
        ("deprecated_claude_45", re.compile(r"\bclaude-" + r"sonnet-4-5\b", re.IGNORECASE)),
        ("deprecated_15", re.compile(r"\bgemini-" + r"1\.5(?:\b|-)", re.IGNORECASE)),
        ("deprecated_20", re.compile(r"\bgemini-" + r"2\.0(?:\b|-)", re.IGNORECASE)),
        ("banned_legacy_enterprise", re.compile(r"\bAgent" + r"space\b", re.IGNORECASE)),
        ("banned_legacy_ide", re.compile(r"\bGemini Code " + r"Assist\b", re.IGNORECASE)),
        (
            "banned_gemini_enterprise_non_sku",
            re.compile(
                r"\bGemini\s+" + r"Enterprise(?!\s+(?:Standard|Plus|Business|Frontline)\b)\b",
                re.IGNORECASE,
            ),
        ),
        ("banned_geap", re.compile(r"\bGE" + r"AP\b")),
        (
            "banned_agent_platform",
            re.compile(
                r"\bGemini\s+Enterprise\s+Agent\s+" + r"Platform\b|\bAgent\s+" + r"Platform\b",
                re.IGNORECASE,
            ),
        ),
        ("banned_agent_builder", re.compile(r"\bAgent\s+" + r"Builder\b", re.IGNORECASE)),
        ("banned_casing_gemini_platform", re.compile(r"\bGemini\s+" + r"Platform\b")),
        ("banned_casing_gemini_agent", re.compile(r"\bGemini\s+" + r"Agent\b")),
        (
            "banned_antigravity_version",
            re.compile(
                r"\bAntigravity\s+(?:Version\s+)?(?:2(?:\.0)?|v2(?:\.0)?|Two(?:-Point-(?:Zero|Oh))?)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "banned_dark_gemini",
            re.compile(
                r"\bdark[- ]*(?:theme\s*)?(?:universal\s*)?(?:Home\s*-\s*)?(?:Google\s+)?Gemini\b",
                re.IGNORECASE,
            ),
        ),
        (
            "banned_google_gemini_product",
            re.compile(r"\bGoogle\s+" + r"Gemini\b", re.IGNORECASE),
        ),
    ]

    customer_facing_patterns: list[tuple[str, re.Pattern[str]]] = [
        ("banned_vertex_ai", re.compile(r"\bVertex\s+" + r"AI\b", re.IGNORECASE)),
        (
            "banned_vertex_model_armor",
            re.compile(r"\bVertex\s+Model\s+" + r"Armor\b", re.IGNORECASE),
        ),
        (
            "codename_sobi",
            re.compile(
                r"\bso" + r"bi\b|PROVISION_INTENT_" + r"SOBI|aidlc-mcp-" + r"sobi|aidlc-" + r"sobi",
                re.IGNORECASE,
            ),
        ),
        (
            "codename_argolis",
            re.compile(r"\bargo" + r"lis\b|bootstrap_" + r"argolis", re.IGNORECASE),
        ),
    ]

    customer_facing_prefixes = (
        "docs/",
        "product-documentation/",
        "scenarios/docs/",
    )
    customer_facing_exact = {
        "README.md",
        "scripts/narration_script.py",
        "scripts/html_stage_templates.py",
    }

    violations: list[str] = []
    for path in _iter_repo_files(extensions=TEXT_SCAN_EXTENSIONS):
        rel = path.relative_to(REPO_ROOT).as_posix()
        if rel == "tests/test_compliance.py":
            continue
        is_policy_doc = rel in POLICY_EXEMPTION_PATHS
        is_unit_test = "/tests/" in rel and path.suffix == ".py"
        is_customer_facing = rel in customer_facing_exact or rel.startswith(
            customer_facing_prefixes
        )

        active_patterns = (
            deprecated_patterns + customer_facing_patterns
            if is_customer_facing
            else deprecated_patterns
        )

        text = path.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, pattern in active_patterns:
                if not pattern.search(line):
                    continue
                if is_policy_doc and POLICY_EXEMPTION_LINE_RE.search(line):
                    continue
                if is_unit_test and any(
                    tok in line.lower()
                    for tok in ("assert", "deprecated", "banned", "reject", "invalid", "not in")
                ):
                    continue
                violations.append(f"{rel}:{lineno} [{label}]: {line.strip()[:120]}")

    assert not violations, (
        "Deprecated model IDs, legacy branding, or codename leaks detected:\n"
        + "\n".join(f"  - {v}" for v in violations)
    )


# ---------------------------------------------------------------------------
# 3. Secure Web Coding Controls in Frontend Static Assets
# ---------------------------------------------------------------------------


def test_secure_web_controls_in_static_assets() -> None:
    """Enforce zero unsafe DOM APIs, zero inline scripts/styles/handlers, zero external CDN/fonts."""
    static_html = sorted(REPO_ROOT.glob("services/**/static/**/*.html")) + sorted(
        REPO_ROOT.glob(".agents/plugins/**/sidecars/**/*.html")
    )
    static_js = sorted(REPO_ROOT.glob("services/**/static/**/*.js")) + sorted(
        REPO_ROOT.glob(".agents/plugins/**/sidecars/**/*.js")
    )
    static_css = sorted(REPO_ROOT.glob("services/**/static/**/*.css")) + sorted(
        REPO_ROOT.glob(".agents/plugins/**/sidecars/**/*.css")
    )

    assert len(static_html) >= 2, f"Expected >= 2 static HTML files, found {len(static_html)}"
    assert len(static_js) >= 2, f"Expected >= 2 static JS files, found {len(static_js)}"

    unsafe_dom_re = re.compile(
        r"\b(innerHTML|outerHTML|insertAdjacentHTML|document\.write)\b"
    )
    inline_script_re = re.compile(r"<script\b(?![^>]*\bsrc=)[^>]*>", re.IGNORECASE)
    inline_style_tag_re = re.compile(r"<style\b", re.IGNORECASE)
    inline_style_attr_re = re.compile(r"\sstyle\s*=", re.IGNORECASE)
    inline_event_attr_re = re.compile(r"\son[a-z]+\s*=", re.IGNORECASE)
    external_asset_re = re.compile(
        r"https?://(?:fonts\.googleapis\.com|fonts\.gstatic\.com|cdn\.jsdelivr\.net|unpkg\.com|cdnjs\.cloudflare\.com)",
        re.IGNORECASE,
    )

    violations: list[str] = []

    for html_path in static_html:
        rel = html_path.relative_to(REPO_ROOT).as_posix()
        content = html_path.read_text(encoding="utf-8")
        for label, rx in (
            ("unsafe_dom_api", unsafe_dom_re),
            ("inline_script_tag", inline_script_re),
            ("inline_style_tag", inline_style_tag_re),
            ("inline_style_attr", inline_style_attr_re),
            ("inline_event_handler", inline_event_attr_re),
            ("external_cdn_or_font", external_asset_re),
        ):
            for m in rx.finditer(content):
                violations.append(f"{rel} [{label}]: {m.group(0)!r}")

    for js_path in static_js:
        rel = js_path.relative_to(REPO_ROOT).as_posix()
        content = js_path.read_text(encoding="utf-8")
        for m in unsafe_dom_re.finditer(content):
            violations.append(f"{rel} [unsafe_dom_api]: {m.group(0)!r}")

    for css_path in static_css:
        rel = css_path.relative_to(REPO_ROOT).as_posix()
        content = css_path.read_text(encoding="utf-8")
        for m in external_asset_re.finditer(content):
            violations.append(f"{rel} [external_cdn_or_font]: {m.group(0)!r}")

    assert not violations, (
        "Secure web coding violations found in static assets:\n"
        + "\n".join(f"  - {v}" for v in violations)
    )


# ---------------------------------------------------------------------------
# 4. Zero Hardcoded Secrets & Zero Customer NDA Terms
# ---------------------------------------------------------------------------


def test_no_hardcoded_secrets_or_customer_nda_terms() -> None:
    """Scan repository text files for hardcoded API keys, private keys, or customer NDA terms."""
    secret_patterns: list[tuple[str, re.Pattern[str]]] = [
        ("google_api_key", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
        ("sk_api_key", re.compile(r"\bsk-[A-Za-z0-9]{20,}\b")),
        (
            "private_key_pem",
            re.compile(r"-----BEGIN [A-Z ]+" + r"PRIVATE KEY-----"),
        ),
    ]

    # Synthetic-only guard: verify no non-synthetic carrier/customer NDA names appear.
    nda_patterns: list[tuple[str, re.Pattern[str]]] = [
        ("nda_carrier_1", re.compile(r"\bChar" + r"ter Communications\b", re.IGNORECASE)),
        ("nda_carrier_2", re.compile(r"\bSpec" + r"trum Mobile\b", re.IGNORECASE)),
        ("nda_carrier_3", re.compile(r"\bCom" + r"cast\b", re.IGNORECASE)),
        ("nda_carrier_4", re.compile(r"\bXfin" + r"ity\b", re.IGNORECASE)),
        ("nda_carrier_5", re.compile(r"\bVeri" + r"zon\b", re.IGNORECASE)),
        ("nda_carrier_6", re.compile(r"\bT-Mo" + r"bile\b", re.IGNORECASE)),
    ]

    violations: list[str] = []
    for path in _iter_repo_files(extensions=TEXT_SCAN_EXTENSIONS):
        rel = path.relative_to(REPO_ROOT).as_posix()
        if rel == "tests/test_compliance.py":
            continue
        text = path.read_text(encoding="utf-8", errors="ignore")
        for lineno, line in enumerate(text.splitlines(), start=1):
            for label, rx in secret_patterns + nda_patterns:
                if rx.search(line):
                    violations.append(f"{rel}:{lineno} [{label}]")

    assert not violations, (
        "Hardcoded secrets or customer NDA terms detected:\n"
        + "\n".join(f"  - {v}" for v in violations)
    )


# ---------------------------------------------------------------------------
# 5. Git Hygiene (PLAN.md, .env, Temporary Screenshots/Artifacts Never Tracked)
# ---------------------------------------------------------------------------


def test_git_hygiene_ignored_files_not_tracked_or_staged() -> None:
    """Confirm PLAN.md, .env, and temporary screenshots/artifacts are not tracked or staged."""
    tracked_proc = subprocess.run(
        ["git", "ls-files"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    tracked_files = {line.strip() for line in tracked_proc.stdout.splitlines() if line.strip()}

    status_proc = subprocess.run(
        ["git", "status", "--short"],
        cwd=REPO_ROOT,
        check=True,
        capture_output=True,
        text=True,
    )
    status_lines = [line for line in status_proc.stdout.splitlines() if line.strip()]

    forbidden_exact = {"PLAN.md", "AGENTS.md", ".env", ".env.local"}
    forbidden_prefixes = ("docs/",)
    forbidden_suffixes = (".png", ".jpg", ".jpeg", ".webp", ".har", ".pem")

    bad_tracked = [
        f
        for f in sorted(tracked_files)
        if Path(f).name in forbidden_exact
        or f.startswith(forbidden_prefixes)
        or f.lower().endswith(forbidden_suffixes)
        or f.endswith(".json.key")
    ]
    assert not bad_tracked, f"Forbidden files tracked in git: {bad_tracked}"

    bad_status: list[str] = []
    for line in status_lines:
        index_code = line[0]
        path_str = line[3:].strip().split(" -> ")[-1]
        name = Path(path_str).name
        if index_code == "D":
            continue
        if name in forbidden_exact or path_str.startswith(forbidden_prefixes):
            bad_status.append(line)
        elif index_code not in (" ", "?") and path_str.lower().endswith(forbidden_suffixes):
            bad_status.append(line)
        elif path_str.lower().endswith((".png", ".jpg", ".jpeg", ".webp", ".har")):
            bad_status.append(line)

    assert not bad_status, (
        "Forbidden ignored or temporary artifact files present in git status:\n"
        + "\n".join(f"  - {item}" for item in bad_status)
    )


# ---------------------------------------------------------------------------
# 6. Product Documentation Suite (PDFs, LICENSE, README Links & Zero-Leak Scan)
# ---------------------------------------------------------------------------

EXPECTED_PRODUCT_PDFS = (
    "01_AI_DLC_Detailed_Architecture_Specification.pdf",
    "02_AI_DLC_Web_UI_and_Persona_Users_Guide.pdf",
    "03_AI_DLC_Deployment_and_Operations_Guide.pdf",
    "04_AI_DLC_Platform_Value_and_SDLC_Comparison.pdf",
)


def _extract_pdf_text(path: Path) -> str:
    """Extract searchable Unicode text from a PDF via PyMuPDF, pypdf, pdftotext, PDFKit, or zlib."""
    import shutil

    raw = path.read_bytes()
    if not raw.startswith(b"%PDF-"):
        raise ValueError(f"{path.name} does not begin with a valid %PDF- header")
    try:
        import pymupdf  # type: ignore[import-not-found]

        with pymupdf.open(path) as doc:
            return "\n".join(page.get_text("text") for page in doc)
    except ImportError:
        pass
    try:
        from pypdf import PdfReader  # type: ignore[import-not-found]

        reader = PdfReader(str(path))
        return "\n".join((page.extract_text() or "") for page in reader.pages)
    except ImportError:
        pass

    pdftotext_bin = shutil.which("pdftotext")
    if pdftotext_bin:
        proc = subprocess.run(
            [pdftotext_bin, str(path), "-"],
            check=True,
            capture_output=True,
            text=True,
        )
        if proc.stdout.strip():
            return proc.stdout

    swift_bin = shutil.which("swift")
    if swift_bin:
        proc = subprocess.run(
            [
                swift_bin,
                "-e",
                "import Foundation; import PDFKit; "
                "let u = URL(fileURLWithPath: CommandLine.arguments[1]); "
                "if let d = PDFDocument(url: u), let s = d.string { print(s) }",
                str(path),
            ],
            check=False,
            capture_output=True,
            text=True,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return re.sub(r"-\r?\n(?=[A-Za-z0-9])", "-", proc.stdout)

    import zlib

    chunks: list[str] = []
    for match in re.finditer(rb"<<(.*?)>>\s*stream\r?\n(.*?)\r?\nendstream", raw, re.DOTALL):
        dict_bytes = match.group(1)
        if b"/Subtype /Image" in dict_bytes or b"/Subtype/Image" in dict_bytes:
            continue
        stream_data = match.group(2)
        try:
            decoded = zlib.decompress(stream_data).decode("latin-1", errors="ignore")
        except Exception:
            decoded = stream_data.decode("latin-1", errors="ignore")
        chunks.append(decoded)
    return "\n".join(chunks)


def test_product_documentation_pdfs_and_readme_links() -> None:
    """Verify root LICENSE, README Product Documentation links, and zero-leak PDF contents."""
    license_path = REPO_ROOT / "LICENSE"
    assert license_path.is_file(), "Root Apache-2.0 LICENSE file is missing"
    license_text = license_path.read_text(encoding="utf-8")
    assert "Apache License" in license_text and "Version 2.0" in license_text

    readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    for required_phrase in (
        "### Product Documentation (PDFs)",
        "NOT OFFICIALLY SUPPORTED GOOGLE PRODUCTS",
        "Apache License, Version 2.0",
        "Pre-GA Offerings Terms",
        "non-binding budgetary estimates",
    ):
        assert required_phrase in readme_text, (
            f"README.md missing required Product Documentation / disclaimer text: {required_phrase!r}"
        )

    pdf_dir = REPO_ROOT / "product-documentation"
    assert pdf_dir.is_dir(), "product-documentation/ directory is missing"

    pdf_forbidden_patterns: list[tuple[str, re.Pattern[str]]] = [
        ("sandbox_altostrat_domain", re.compile(r"altostrat" + r"\.com", re.IGNORECASE)),
        ("google_corp_domain", re.compile(r"corp\.google" + r"\.com", re.IGNORECASE)),
        (
            "google_internal_shortlink",
            re.compile(
                r"(?<![A-Za-z0-9_./-])(?:go/[a-z0-9][a-z0-9_-]{2,}|(?:b|cl)/\d{5,})\b"
            ),
        ),
        (
            "google_internal_terms",
            re.compile(r"\b(?:google3|g3doc|citc|stubby)\b|//depot/", re.IGNORECASE),
        ),
        ("sandbox_project_number", re.compile(r"\b107650" + r"1109559\b")),
        ("deprecated_25_pro", re.compile(r"\bgemini-" + r"2\.5-pro\b", re.IGNORECASE)),
        ("deprecated_25_flash", re.compile(r"\bgemini-" + r"2\.5-flash\b", re.IGNORECASE)),
        (
            "deprecated_35_flash_non_lite",
            re.compile(r"\bgemini-" + r"3\.5-flash(?!-lite\b)\b", re.IGNORECASE),
        ),
        ("deprecated_4_argon", re.compile(r"\bgemini-" + r"4-argon\b", re.IGNORECASE)),
        ("deprecated_claude_45", re.compile(r"\bclaude-" + r"sonnet-4-5\b", re.IGNORECASE)),
        ("banned_legacy_enterprise", re.compile(r"\bAgent" + r"space\b", re.IGNORECASE)),
        ("banned_legacy_ide", re.compile(r"\bGemini Code " + r"Assist\b", re.IGNORECASE)),
        ("banned_vertex_ai", re.compile(r"\bVertex\s+" + r"AI\b", re.IGNORECASE)),
        (
            "banned_vertex_model_armor",
            re.compile(r"\bVertex\s+Model\s+" + r"Armor\b", re.IGNORECASE),
        ),
        (
            "banned_gemini_enterprise_non_sku",
            re.compile(
                r"\bGemini\s+" + r"Enterprise(?!\s+(?:Standard|Plus|Business|Frontline)\b)\b",
                re.IGNORECASE,
            ),
        ),
        ("banned_geap", re.compile(r"\bGE" + r"AP\b")),
        (
            "banned_agent_platform",
            re.compile(
                r"\bGemini\s+Enterprise\s+Agent\s+" + r"Platform\b|\bAgent\s+" + r"Platform\b",
                re.IGNORECASE,
            ),
        ),
        ("banned_agent_builder", re.compile(r"\bAgent\s+" + r"Builder\b", re.IGNORECASE)),
        ("banned_casing_gemini_platform", re.compile(r"\bGemini\s+" + r"Platform\b")),
        ("banned_casing_gemini_agent", re.compile(r"\bGemini\s+" + r"Agent\b")),
        (
            "banned_antigravity_version",
            re.compile(
                r"\bAntigravity\s+(?:Version\s+)?(?:2(?:\.0)?|v2(?:\.0)?|Two(?:-Point-(?:Zero|Oh))?)\b",
                re.IGNORECASE,
            ),
        ),
        (
            "banned_dark_gemini",
            re.compile(
                r"\bdark[- ]*(?:theme\s*)?(?:universal\s*)?(?:Home\s*-\s*)?(?:Google\s+)?Gemini\b",
                re.IGNORECASE,
            ),
        ),
        (
            "banned_google_gemini_product",
            re.compile(r"\bGoogle\s+" + r"Gemini\b", re.IGNORECASE),
        ),
        (
            "codename_sobi",
            re.compile(
                r"\bso" + r"bi\b|PROVISION_INTENT_" + r"SOBI|aidlc-mcp-" + r"sobi|aidlc-" + r"sobi",
                re.IGNORECASE,
            ),
        ),
        (
            "codename_argolis",
            re.compile(r"\bargo" + r"lis\b|bootstrap_" + r"argolis", re.IGNORECASE),
        ),
        ("nda_carrier_1", re.compile(r"\bChar" + r"ter Communications\b", re.IGNORECASE)),
        ("nda_carrier_2", re.compile(r"\bSpec" + r"trum Mobile\b", re.IGNORECASE)),
        ("nda_carrier_3", re.compile(r"\bCom" + r"cast\b", re.IGNORECASE)),
        ("nda_carrier_4", re.compile(r"\bXfin" + r"ity\b", re.IGNORECASE)),
        ("nda_carrier_5", re.compile(r"\bVeri" + r"zon\b", re.IGNORECASE)),
        ("nda_carrier_6", re.compile(r"\bT-Mo" + r"bile\b", re.IGNORECASE)),
        ("google_api_key", re.compile(r"AIza[0-9A-Za-z_-]{35}")),
        ("private_key_pem", re.compile(r"-----BEGIN [A-Z ]+" + r"PRIVATE KEY-----")),
    ]

    pdf_violations: list[str] = []
    for pdf_name in EXPECTED_PRODUCT_PDFS:
        assert f"product-documentation/{pdf_name}" in readme_text, (
            f"README.md missing link to product-documentation/{pdf_name}"
        )
        pdf_path = pdf_dir / pdf_name
        assert pdf_path.is_file(), f"Missing expected PDF: product-documentation/{pdf_name}"
        assert pdf_path.stat().st_size >= 500_000, (
            f"PDF unexpectedly small ({pdf_path.stat().st_size} bytes): {pdf_name}"
        )
        raw_bytes = pdf_path.read_bytes()
        assert b"Google Docs Renderer" in raw_bytes, (
            f"Expected Google Docs Skia renderer metadata in {pdf_name}"
        )
        pdf_text = _extract_pdf_text(pdf_path)
        for label, rx in pdf_forbidden_patterns:
            m = rx.search(pdf_text)
            if m:
                pdf_violations.append(f"product-documentation/{pdf_name} [{label}]: {m.group(0)!r}")

    assert not pdf_violations, (
        "Compliance violations detected inside product-documentation PDFs:\n"
        + "\n".join(f"  - {item}" for item in pdf_violations)
    )


def test_executive_narration_and_overlay_jargon_guardrails() -> None:
    """Enforce plain-English executive voiceover rules across Full (26) & Teaser (9) beats."""
    import sys

    scripts_dir = str(REPO_ROOT / "scripts")
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    import narration_script  # type: ignore[import-not-found]

    full_beats = list(narration_script.NARRATION_BEATS)
    teaser_beats = list(narration_script.TEASER_BEATS)
    assert len(full_beats) == 26, f"Expected 26 full walkthrough beats, got {len(full_beats)}"
    assert len(teaser_beats) == 9, f"Expected 9 pre-meeting teaser beats, got {len(teaser_beats)}"

    forbidden_spoken_rx = re.compile(
        r"(?:\bES256\b|two-fifty-six|\bJWT\b|SHA-256|dot-S-D-D|\.sdd|\bSSE\b|"
        r"Server-Sent Events|\bpytest\b|output_golden|\bDOM\b|\bCSP\b|"
        r"Content Security Policy|P1\.[0-9A-Z]+|P-one-dot|CHG-|C-H-G-|"
        r"create_workflow_instance|publish_artifact|pull-play-spec|<=33vh|"
        r"\bAVDH\b|\bOIDC\b|JSON-RPC|\bFastMCP\b|\bTCO\b|42%|44%|45%|"
        r"Two-Point-Zero|Two-Point-Oh|"
        r"\$10,300|\$51,500|\$207,000)",
        re.IGNORECASE,
    )

    violations: list[str] = []
    for track_name, beats in (("full", full_beats), ("teaser", teaser_beats)):
        for beat in beats:
            m = forbidden_spoken_rx.search(beat.spoken_text)
            if m:
                violations.append(
                    f"{track_name}:{beat.beat_id} spoken_text jargon/TCO leak: {m.group(0)!r}"
                )
            if len(beat.pill_tag) > 26:
                violations.append(f"{track_name}:{beat.beat_id} pill_tag too long ({len(beat.pill_tag)})")
            if len(beat.pill_title) > 52:
                violations.append(
                    f"{track_name}:{beat.beat_id} pill_title too long ({len(beat.pill_title)})"
                )
            if len(beat.pill_subtitle) > 64:
                violations.append(
                    f"{track_name}:{beat.beat_id} pill_subtitle too long ({len(beat.pill_subtitle)})"
                )

    tmpl_text = (REPO_ROOT / "scripts" / "html_stage_templates.py").read_text(encoding="utf-8")
    for raw_jargon in ("<=33vh", "&le;33vh", "DOM patching"):
        if raw_jargon.lower() in tmpl_text.lower():
            violations.append(f"scripts/html_stage_templates.py contains raw UI jargon: {raw_jargon!r}")

    assert not violations, (
        "Executive narration / overlay jargon guardrail violations:\n"
        + "\n".join(f"  - {v}" for v in violations)
    )


def test_executive_demo_video_and_captions_bundle() -> None:
    """Verify <50 MB 1080p full walkthrough, <15 MB 1080p teaser, .vtt/.srt captions, and README links."""
    readme_text = (REPO_ROOT / "README.md").read_text(encoding="utf-8")
    doc_readme_text = (REPO_ROOT / "product-documentation" / "README.md").read_text(encoding="utf-8")

    expected_videos = (
        ("product-documentation/05_AI_DLC_4_Persona_Executive_Demo_1080p.mp4", 5, 50),
        ("product-documentation/06_AI_DLC_Executive_Teaser_1080p.mp4", 2, 15),
    )
    for mp4_rel, min_mb, max_mb in expected_videos:
        mp4_path = REPO_ROOT / mp4_rel
        vtt_path = mp4_path.with_suffix(".vtt")
        srt_path = mp4_path.with_suffix(".srt")

        assert mp4_path.is_file(), f"Missing bundled demo video: {mp4_rel}"
        size_bytes = mp4_path.stat().st_size
        assert size_bytes >= min_mb * 1024 * 1024, (
            f"Demo video unexpectedly small ({mp4_rel}): {size_bytes} bytes"
        )
        assert size_bytes < max_mb * 1024 * 1024, (
            f"Demo video {mp4_rel} exceeds {max_mb} MB budget: {size_bytes / (1024 * 1024):.2f} MB"
        )
        with mp4_path.open("rb") as fh:
            header = fh.read(16)
        assert header[4:8] == b"ftyp", f"Expected valid ISO BMFF ftyp header in {mp4_rel}, got {header[:12]!r}"

        assert vtt_path.is_file(), f"Missing synchronized .vtt caption file for {mp4_rel}"
        assert srt_path.is_file(), f"Missing synchronized .srt caption file for {mp4_rel}"
        vtt_text = vtt_path.read_text(encoding="utf-8")
        srt_text = srt_path.read_text(encoding="utf-8")
        assert vtt_text.startswith("WEBVTT"), f"Invalid WebVTT header in {vtt_path.name}"
        assert "-->" in vtt_text and "-->" in srt_text

        assert mp4_rel in readme_text, f"README.md missing link to {mp4_rel}"
        assert mp4_path.name in doc_readme_text, (
            f"product-documentation/README.md missing link to {mp4_path.name}"
        )
