#!/usr/bin/env bash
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

set -euo pipefail

# Launch an isolated SimpleTelecom Developer Persona ("Devon Patel, Staff Engineer")
# in Google Antigravity IDE with zero personal repositories or conversation history,
# pre-staged .sdd/source_twins/ and VDG golden files, and live Context Steward MCP.

STAGE_ONLY="false"
for arg in "$@"; do
  case "${arg}" in
    --stage-only)
      STAGE_ONLY="true"
      ;;
    -h|--help)
      echo "Usage: $0 [--stage-only]"
      echo "  --stage-only  Materialize standalone simpletelecom-buyflow workspace without opening IDE."
      exit 0
      ;;
    *)
      echo "Unknown option: ${arg}" >&2
      exit 2
      ;;
  esac
done

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
BUYFLOW_SRC="${REPO_ROOT}/services/simpletelecom-buyflow"

DEV_WORKSPACE="${AIDLC_DEV_WORKSPACE:-${HOME}/workspaces/simpletelecom-buyflow}"
PERSONA_CACHE_ROOT="${AIDLC_PERSONA_CACHE_DIR:-${HOME}/.cache/aidlc-personas/devon-patel}"
USER_DATA_DIR="${PERSONA_CACHE_ROOT}/ide-user-data"
EXT_DIR="${PERSONA_CACHE_ROOT}/ide-extensions"
MCP_SERVER_URL_DEFAULT="https://aidlc-mcp-server-1076501109559.us-central1.run.app/mcp"
MCP_ENDPOINT="${MCP_SERVER_URL:-${MCP_SERVER_URL_DEFAULT}}"
if [[ "${MCP_ENDPOINT}" != */mcp ]]; then
  MCP_ENDPOINT="${MCP_ENDPOINT%/}/mcp"
fi

mkdir -p "${DEV_WORKSPACE}" "${DEV_WORKSPACE}/.sdd" "${DEV_WORKSPACE}/.agents" "${DEV_WORKSPACE}/.vscode"

# Sync strictly the standalone simpletelecom-buyflow microservice files (zero Control Tower / docs / video scripts)
rsync -a --delete \
  --exclude='__pycache__' \
  --exclude='.pytest_cache' \
  --exclude='*.pyc' \
  "${BUYFLOW_SRC}/buyflow/" "${DEV_WORKSPACE}/buyflow/"

rsync -a --delete "${BUYFLOW_SRC}/testdata/" "${DEV_WORKSPACE}/testdata/"

rsync -a --delete \
  --exclude='__pycache__' \
  --exclude='.pytest_cache' \
  --exclude='*.pyc' \
  "${BUYFLOW_SRC}/tests/" "${DEV_WORKSPACE}/tests/"

cp "${BUYFLOW_SRC}/requirements.txt" "${DEV_WORKSPACE}/requirements.txt"
cp "${BUYFLOW_SRC}/Dockerfile" "${DEV_WORKSPACE}/Dockerfile"

rsync -a --delete "${REPO_ROOT}/.sdd/source_twins/" "${DEV_WORKSPACE}/.sdd/source_twins/"
rsync -a --delete \
  --exclude='__pycache__' \
  --exclude='*.pyc' \
  "${REPO_ROOT}/.agents/" "${DEV_WORKSPACE}/.agents/"

chmod +x "${DEV_WORKSPACE}/.agents/plugins/aidlc-context-steward/scripts/mcp_oidc_bridge.py"

# Write portable workspace-relative MCP config (zero hardcoded host or home directory paths)
cat > "${DEV_WORKSPACE}/.agents/plugins/aidlc-context-steward/mcp_config.json" <<EOF
{
  "mcpServers": {
    "aidlc-context-steward": {
      "command": "python3",
      "args": [
        ".agents/plugins/aidlc-context-steward/scripts/mcp_oidc_bridge.py"
      ],
      "env": {
        "MCP_SERVER_URL": "${MCP_ENDPOINT}"
      }
    }
  }
}
EOF

PY_INTERPRETER="python3"
VENV_BIN_DIR=""
if [[ -x "${REPO_ROOT}/.venv/bin/python" ]]; then
  PY_INTERPRETER="${REPO_ROOT}/.venv/bin/python"
  VENV_BIN_DIR="${REPO_ROOT}/.venv/bin:"
fi

cat > "${DEV_WORKSPACE}/.vscode/settings.json" <<'EOF'
{
  "workbench.colorTheme": "Default Dark Modern",
  "workbench.startupEditor": "none",
  "security.workspace.trust.enabled": false,
  "files.exclude": {
    "**/__pycache__": true,
    "**/.pytest_cache": true,
    "**/*.pyc": true
  }
}
EOF

cat > "${DEV_WORKSPACE}/.gitignore" <<'EOF'
__pycache__/
.pytest_cache/
*.pyc
.venv/
.env
EOF

cat > "${DEV_WORKSPACE}/README.md" <<'EOF'
# simpletelecom-buyflow

SimpleTelecom Residential Fiber & Unlimited 5G Checkout Microservice (Buyflow Step 3).

## Service Ownership & Governance
- **Team:** SimpleTelecom Digital Commerce Engineering
- **Runtime:** Google Cloud Run (`--iap --no-allow-unauthenticated`, ES256 IAP JWT verification)
- **Spec Provenance:** Pinned Markdown Source Twins in `.sdd/source_twins/` (`intent.md`, `pricing_contract.md`, `manifest.json`) synchronized via `/pull-play-spec`
- **Verification Gate:** 15 human-approved VDG pricing vectors (`testdata/input_golden.json` + `testdata/output_golden.json`) enforced by `tests/test_vdg_golden.py` and clean-room `/maker-checker-review`

## Local Verification
```bash
AIDLC_OFFLINE=true AIDLC_OFFLINE_DIR="$(mktemp -d)" pytest -v tests/
```
EOF

# Remove any disallowed top-level directories if left behind by an older run
for disallowed in services docs product-documentation scripts infra scenarios PLAN.md AGENTS.md; do
  rm -rf "${DEV_WORKSPACE:?}/${disallowed}"
done

# Initialize clean local git repository for git diff / maker-checker-review
if [[ ! -d "${DEV_WORKSPACE}/.git" ]]; then
  (
    cd "${DEV_WORKSPACE}"
    git init -q -b main 2>/dev/null || git init -q
    git config user.name "Devon Patel"
    git config user.email "devon.patel@simpletelecom.com"
    git add -A
    git commit -q -m "feat(buyflow): baseline SimpleTelecom Step 3 governed checkout & VDG goldens"
  )
else
  (
    cd "${DEV_WORKSPACE}"
    git config user.name "Devon Patel"
    git config user.email "devon.patel@simpletelecom.com"
    if [[ -n "$(git status --porcelain)" ]]; then
      git add -A
      git commit -q -m "chore(sdd): sync pinned SimpleTelecom Source Twins and VDG fixtures"
    fi
  )
fi

if [[ "${STAGE_ONLY}" == "true" ]]; then
  echo "Staged standalone developer workspace at ${DEV_WORKSPACE}"
  exit 0
fi

IDE_BIN="/Applications/Antigravity IDE.app/Contents/Resources/app/bin/antigravity-ide"
if [[ ! -x "${IDE_BIN}" ]]; then
  echo "ERROR: Expected Google Antigravity IDE CLI at ${IDE_BIN}" >&2
  exit 1
fi

mkdir -p "${USER_DATA_DIR}/User/globalStorage" "${EXT_DIR}"
sqlite3 "${USER_DATA_DIR}/User/globalStorage/state.vscdb" <<'SQL'
CREATE TABLE IF NOT EXISTS ItemTable (key TEXT UNIQUE ON CONFLICT REPLACE, value BLOB);
INSERT INTO ItemTable (key, value) VALUES ('antigravityOnboarding', 'true');
INSERT INTO ItemTable (key, value) VALUES ('antigravityUnifiedStateSync.seenNuxIds', 'CgYKAjQxEgAKBgoCNDISAA==');
INSERT INTO ItemTable (key, value) VALUES ('antigravityChangelog/lastVersion', '2.10.0');
INSERT INTO ItemTable (key, value) VALUES ('antigravityChangelog/dismissedVersion', '2.10.0');
INSERT INTO ItemTable (key, value) VALUES ('antigravity.notification.didAskUserForPermission', 'true');
INSERT INTO ItemTable (key, value) VALUES ('terminal.integrated.showTerminalConfigPrompt', 'false');
SQL

cat > "${USER_DATA_DIR}/User/settings.json" <<EOF
{
  "workbench.colorTheme": "Default Dark Modern",
  "workbench.startupEditor": "none",
  "security.workspace.trust.enabled": false,
  "security.workspace.trust.startupPrompt": "never",
  "window.restoreWindows": "none",
  "window.newWindowDimensions": "maximized",
  "window.title": "\${folderName} — \${activeEditorShort}",
  "editor.fontSize": 13.5,
  "editor.minimap.enabled": false,
  "terminal.integrated.fontSize": 13,
  "terminal.integrated.env.osx": {
    "PATH": "${VENV_BIN_DIR}\${env:PATH}"
  },
  "python.defaultInterpreterPath": "${PY_INTERPRETER}"
}
EOF

"${IDE_BIN}" \
  --user-data-dir "${USER_DATA_DIR}" \
  --extensions-dir "${EXT_DIR}" \
  --new-window "${DEV_WORKSPACE}" \
  -g "${DEV_WORKSPACE}/testdata/output_golden.json:1" \
  -g "${DEV_WORKSPACE}/.sdd/source_twins/pricing_contract.md:1"

echo "Launched isolated Google Antigravity IDE Developer Persona at ${DEV_WORKSPACE}"
