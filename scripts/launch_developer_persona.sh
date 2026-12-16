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
# in the Google Antigravity desktop App (Antigravity.app) — or Antigravity CLI (`agy`) via --cli —
# with zero personal repositories or conversation history, pre-staged developer README +
# .sdd/source_twins/ + VDG golden files, and live Context Steward OIDC MCP.

STAGE_ONLY="false"
LAUNCH_MODE="app"
for arg in "$@"; do
  case "${arg}" in
    --stage-only)
      STAGE_ONLY="true"
      ;;
    --cli)
      LAUNCH_MODE="cli"
      ;;
    --app)
      LAUNCH_MODE="app"
      ;;
    -h|--help)
      echo "Usage: $0 [--app | --cli | --stage-only]"
      echo "  --app         Launch isolated Google Antigravity desktop App instance (default)."
      echo "  --cli         Launch isolated Google Antigravity CLI (agy) interactive session."
      echo "  --stage-only  Materialize standalone simpletelecom-buyflow workspace without launching UI."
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

HOST_HOME="${HOME}"
DEV_WORKSPACE="${AIDLC_DEV_WORKSPACE:-${HOST_HOME}/workspaces/simpletelecom-buyflow}"
PERSONA_CACHE_ROOT="${AIDLC_PERSONA_CACHE_DIR:-${HOST_HOME}/.cache/aidlc-personas/devon-patel}"
PERSONA_HOME="${PERSONA_CACHE_ROOT}/home"
APP_USER_DATA_DIR="${PERSONA_CACHE_ROOT}/app-user-data"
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
cp "${BUYFLOW_SRC}/README.md" "${DEV_WORKSPACE}/README.md"

rsync -a --delete "${REPO_ROOT}/.sdd/" "${DEV_WORKSPACE}/.sdd/"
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

VENV_BIN_DIR=""
if [[ -x "${REPO_ROOT}/.venv/bin/python" ]]; then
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

# Prepare isolated Antigravity HOME + userData so personal projects/conversations never appear,
# while preserving macOS Keychain OAuth (~/Library) and gcloud OIDC (~/.config) access.
mkdir -p "${PERSONA_HOME}/.gemini/antigravity" "${PERSONA_HOME}/.gemini/config" "${APP_USER_DATA_DIR}"
chmod 700 "${APP_USER_DATA_DIR}"

if [[ ! -e "${PERSONA_HOME}/Library" ]]; then
  ln -s "${HOST_HOME}/Library" "${PERSONA_HOME}/Library"
fi
if [[ -d "${HOST_HOME}/.config" && ! -e "${PERSONA_HOME}/.config" ]]; then
  ln -s "${HOST_HOME}/.config" "${PERSONA_HOME}/.config"
fi
if [[ -d "${HOST_HOME}/.local" && ! -e "${PERSONA_HOME}/.local" ]]; then
  ln -s "${HOST_HOME}/.local" "${PERSONA_HOME}/.local"
fi

# Copy non-secret onboarding completion state so the isolated instance skips first-run NUX wizards
for state_file in antigravity_state.pbtxt installation_id; do
  if [[ -f "${HOST_HOME}/.gemini/antigravity/${state_file}" && ! -f "${PERSONA_HOME}/.gemini/antigravity/${state_file}" ]]; then
    cp "${HOST_HOME}/.gemini/antigravity/${state_file}" "${PERSONA_HOME}/.gemini/antigravity/${state_file}"
  fi
done
if [[ -f "${HOST_HOME}/Library/Application Support/Antigravity/credential-user-scope" && ! -f "${APP_USER_DATA_DIR}/credential-user-scope" ]]; then
  cp "${HOST_HOME}/Library/Application Support/Antigravity/credential-user-scope" "${APP_USER_DATA_DIR}/credential-user-scope"
  chmod 600 "${APP_USER_DATA_DIR}/credential-user-scope"
fi

HOST_HOME_ENV="${HOST_HOME}" APP_USER_DATA_ENV="${APP_USER_DATA_DIR}" DEV_WS_ENV="${DEV_WORKSPACE}" python3 - <<'PY'
import json
import os
from pathlib import Path

host_storage = Path(os.environ["HOST_HOME_ENV"]) / "Library/Application Support/Antigravity/app_storage.json"
target_storage = Path(os.environ["APP_USER_DATA_ENV"]) / "app_storage.json"
dev_ws = os.environ["DEV_WS_ENV"]

seed: dict[str, object] = {
    "ide-install-wizard-shown": "true",
    "didAskForNotificationPermission": "true",
    "autoCheckForUpdates": "false",
    "new-convo-magic-workspace-selected": dev_ws,
}
if host_storage.is_file():
    try:
        src = json.loads(host_storage.read_text(encoding="utf-8"))
        for k, v in src.items():
            if k.startswith("jetski.onboarding.") or k.startswith("jetski-tip-card-dismissed-"):
                seed[k] = v
    except Exception:
        pass

if target_storage.is_file():
    try:
        existing = json.loads(target_storage.read_text(encoding="utf-8"))
        existing.update(seed)
        seed = existing
    except Exception:
        pass

target_storage.write_text(json.dumps(seed, indent=2), encoding="utf-8")
PY

if [[ "${LAUNCH_MODE}" == "cli" ]]; then
  AGY_BIN="${AGY_CLI_BIN:-$(command -v agy || echo "${HOST_HOME}/.local/bin/agy")}"
  if [[ ! -x "${AGY_BIN}" ]]; then
    echo "ERROR: Expected Google Antigravity CLI binary (agy) at ${AGY_BIN}" >&2
    exit 1
  fi
  echo "Launching isolated Google Antigravity CLI (agy) in ${DEV_WORKSPACE} ..."
  cd "${DEV_WORKSPACE}"
  HOME="${PERSONA_HOME}" PATH="${VENV_BIN_DIR}${PATH}" exec "${AGY_BIN}" --new-project
fi

APP_BIN="/Applications/Antigravity.app/Contents/MacOS/Antigravity"
if [[ ! -x "${APP_BIN}" ]]; then
  echo "ERROR: Expected Google Antigravity desktop App at ${APP_BIN}" >&2
  exit 1
fi

(
  cd "${DEV_WORKSPACE}"
  HOME="${PERSONA_HOME}" PATH="${VENV_BIN_DIR}${PATH}" nohup "${APP_BIN}" \
    "--user-data-dir=${APP_USER_DATA_DIR}" \
    >/dev/null 2>&1 &
)

echo "Launched isolated Google Antigravity App Developer Persona at ${DEV_WORKSPACE} (select folder ${DEV_WORKSPACE} on first open; use --cli for agy TUI)"
