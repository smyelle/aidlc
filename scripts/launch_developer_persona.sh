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
# with:
#   1. Pre-registered `simpletelecom-buyflow` Project & seeded `P1-BUYFLOW-001` baseline conversation
#   2. Event-driven `aidlc-context-steward/buyflow_inbox` Sidecar watching for incoming Maya `WF-*` PRDs
#   3. Interactive `Buyflow Spec Inbox` MCP App (`ui://context-steward/inbox.html`) & Auxiliary Pane UI

STAGE_ONLY="false"
LAUNCH_MODE="app"
RESET_CONVERSATIONS="false"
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
    --reset)
      RESET_CONVERSATIONS="true"
      ;;
    -h|--help)
      echo "Usage: $0 [--app | --cli | --stage-only] [--reset]"
      echo "  --app         Launch isolated Google Antigravity desktop App instance (default)."
      echo "  --cli         Launch isolated Google Antigravity CLI (agy) interactive session."
      echo "  --stage-only  Materialize standalone simpletelecom-buyflow workspace without launching UI."
      echo "  --reset       Clear previous persona conversations & watcher state before launching."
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
PROJECT_ID_SLUG="simpletelecom-buyflow-project"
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
chmod +x "${DEV_WORKSPACE}/.agents/plugins/aidlc-context-steward/sidecars/buyflow_inbox/sidecar.py"

# Write portable workspace-relative MCP config (zero hardcoded host or home directory paths)
cat > "${DEV_WORKSPACE}/.agents/plugins/aidlc-context-steward/mcp_config.json" <<EOF
{
  "mcpServers": {
    "mcp": {
      "command": "python3",
      "args": [
        "\${PLUGIN_ROOT}/scripts/mcp_oidc_bridge.py"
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
GCLOUD_SDK_BIN=""
if [[ -d "${HOST_HOME}/google-cloud-sdk/bin" ]]; then
  GCLOUD_SDK_BIN="${HOST_HOME}/google-cloud-sdk/bin:"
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

if [[ "${RESET_CONVERSATIONS}" == "true" ]]; then
  if [[ -L "${APP_USER_DATA_DIR}/SingletonLock" ]]; then
    LOCK_TARGET="$(readlink "${APP_USER_DATA_DIR}/SingletonLock" || true)"
    LOCK_PID="${LOCK_TARGET##*-}"
    if [[ "${LOCK_PID}" =~ ^[0-9]+$ ]] && kill -0 "${LOCK_PID}" 2>/dev/null; then
      kill "${LOCK_PID}" 2>/dev/null || true
      sleep 1.5
    fi
  fi
  rm -rf "${PERSONA_HOME}/.gemini/antigravity/conversations" \
         "${PERSONA_HOME}/.gemini/antigravity/brain" \
         "${PERSONA_HOME}/.gemini/antigravity/sidecar_data" \
         "${PERSONA_HOME}/.gemini/antigravity/agyhub_summaries_proto.pb" \
         "${PERSONA_HOME}/.gemini/antigravity/conversation_summaries.db"* \
         "${PERSONA_HOME}/.gemini/config/projects"
fi

# Prepare isolated Antigravity HOME + userData so personal projects/conversations never appear,
# while preserving macOS Keychain OAuth (~/Library) and gcloud OIDC (~/.config + ~/google-cloud-sdk).
mkdir -p "${PERSONA_HOME}/.gemini/antigravity" \
         "${PERSONA_HOME}/.gemini/config/plugins" \
         "${PERSONA_HOME}/.gemini/config/projects" \
         "${APP_USER_DATA_DIR}"
chmod 700 "${APP_USER_DATA_DIR}"

for link_name in Library .config .local google-cloud-sdk; do
  if [[ -e "${HOST_HOME}/${link_name}" && ! -e "${PERSONA_HOME}/${link_name}" ]]; then
    ln -s "${HOST_HOME}/${link_name}" "${PERSONA_HOME}/${link_name}"
  fi
done

# Ensure login shells spawned by Antigravity.app disable corporate mTLS/ECP wrappers for gcloud OIDC
cat > "${PERSONA_HOME}/.bash_profile" <<EOF
export CLOUDSDK_CONTEXT_AWARE_USE_CLIENT_CERTIFICATE=false
export CLOUDSDK_CONTEXT_AWARE_USE_ECP_HTTP_PROXY=false
unset CLOUDSDK_CONTEXT_AWARE_CERTIFICATE_CONFIG_FILE_PATH
export GOOGLE_API_CERTIFICATE_CONFIG=""
export AIDLC_DEV_WORKSPACE="${DEV_WORKSPACE}"
export MCP_SERVER_URL="${MCP_ENDPOINT}"
export PATH="${GCLOUD_SDK_BIN}${VENV_BIN_DIR}\$PATH"
EOF
cp "${PERSONA_HOME}/.bash_profile" "${PERSONA_HOME}/.zshrc"

# Pre-register the simpletelecom-buyflow Project manifest before Antigravity boots
DEV_WS_URI="$(DEV_WS_ENV="${DEV_WORKSPACE}" python3 -c 'import os, pathlib; print(pathlib.Path(os.environ["DEV_WS_ENV"]).resolve().as_uri())')"
if [[ ! -f "${PERSONA_HOME}/.gemini/config/projects/${PROJECT_ID_SLUG}.json" ]]; then
  cat > "${PERSONA_HOME}/.gemini/config/projects/${PROJECT_ID_SLUG}.json" <<EOF
{
  "id": "${PROJECT_ID_SLUG}",
  "name": "simpletelecom-buyflow",
  "projectResources": {
    "resources": [
      {
        "folderUri": "${DEV_WS_URI}"
      }
    ]
  }
}
EOF
fi

# Symlink the Context Steward plugin (MCP App + Buyflow Watcher Sidecar) into persona global plugins
rm -rf "${PERSONA_HOME}/.gemini/config/plugins/aidlc-context-steward"
ln -s "${DEV_WORKSPACE}/.agents/plugins/aidlc-context-steward" \
      "${PERSONA_HOME}/.gemini/config/plugins/aidlc-context-steward"

# Enable the event-driven Buyflow Spec Inbox & Watcher sidecar bound to the SimpleTelecom project
cat > "${PERSONA_HOME}/.gemini/config/config.json" <<EOF
{
  "sidecars": {
    "aidlc-context-steward/buyflow_inbox": {
      "enabled": true,
      "projectId": "${PROJECT_ID_SLUG}"
    }
  }
}
EOF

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

HOST_HOME_ENV="${HOST_HOME}" APP_USER_DATA_ENV="${APP_USER_DATA_DIR}" DEV_WS_ENV="${DEV_WORKSPACE}" PROJ_ID_ENV="${PROJECT_ID_SLUG}" python3 - <<'PY'
import json
import os
from pathlib import Path

host_storage = Path(os.environ["HOST_HOME_ENV"]) / "Library/Application Support/Antigravity/app_storage.json"
target_storage = Path(os.environ["APP_USER_DATA_ENV"]) / "app_storage.json"
dev_ws = os.environ["DEV_WS_ENV"]
proj_id = os.environ["PROJ_ID_ENV"]

seed: dict[str, object] = {
    "ide-install-wizard-shown": "true",
    "didAskForNotificationPermission": "true",
    "autoCheckForUpdates": "false",
    "new-convo-magic-workspace-selected": dev_ws,
    "new-convo-last-selected-project": proj_id,
    "projectsOrder": [proj_id],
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

FULL_PATH="${GCLOUD_SDK_BIN}${VENV_BIN_DIR}${PATH}"

if [[ "${LAUNCH_MODE}" == "cli" ]]; then
  AGY_BIN="${AGY_CLI_BIN:-$(command -v agy || echo "${HOST_HOME}/.local/bin/agy")}"
  if [[ ! -x "${AGY_BIN}" ]]; then
    echo "ERROR: Expected Google Antigravity CLI binary (agy) at ${AGY_BIN}" >&2
    exit 1
  fi
  echo "Launching isolated Google Antigravity CLI (agy) in ${DEV_WORKSPACE} ..."
  cd "${DEV_WORKSPACE}"
  HOME="${PERSONA_HOME}" AIDLC_DEV_WORKSPACE="${DEV_WORKSPACE}" MCP_SERVER_URL="${MCP_ENDPOINT}" PATH="${FULL_PATH}" exec "${AGY_BIN}" --new-project
fi

APP_BUNDLE="/Applications/Antigravity.app"
APP_BIN="/Applications/Antigravity.app/Contents/MacOS/Antigravity"
if [[ ! -x "${APP_BIN}" ]]; then
  echo "ERROR: Expected Google Antigravity desktop App at ${APP_BIN}" >&2
  exit 1
fi

# Only spawn a new process if an isolated instance on APP_USER_DATA_DIR is not already running
ALREADY_RUNNING="false"
if [[ -L "${APP_USER_DATA_DIR}/SingletonLock" ]]; then
  LOCK_TARGET="$(readlink "${APP_USER_DATA_DIR}/SingletonLock" || true)"
  LOCK_PID="${LOCK_TARGET##*-}"
  if [[ "${LOCK_PID}" =~ ^[0-9]+$ ]] && kill -0 "${LOCK_PID}" 2>/dev/null; then
    ALREADY_RUNNING="true"
  fi
fi

if [[ "${ALREADY_RUNNING}" == "false" ]]; then
  /usr/bin/open -n -a "${APP_BUNDLE}" \
    --env "HOME=${PERSONA_HOME}" \
    --env "AIDLC_DEV_WORKSPACE=${DEV_WORKSPACE}" \
    --env "MCP_SERVER_URL=${MCP_ENDPOINT}" \
    --env "CLOUDSDK_CONTEXT_AWARE_USE_CLIENT_CERTIFICATE=false" \
    --env "CLOUDSDK_CONTEXT_AWARE_USE_ECP_HTTP_PROXY=false" \
    --env "GOOGLE_API_CERTIFICATE_CONFIG=" \
    --env "PATH=${FULL_PATH}" \
    --args "--user-data-dir=${APP_USER_DATA_DIR}"
fi

# Wait for the isolated Language Server daemon and pre-seed the simpletelecom-buyflow Project +
# baseline P1-BUYFLOW-001 Workspace & Buyflow Spec Inbox conversation so AGY never opens sterile.
PERSONA_HOME_ENV="${PERSONA_HOME}" DEV_WS_ENV="${DEV_WORKSPACE}" PROJ_ID_ENV="${PROJECT_ID_SLUG}" python3 - <<'PY'
import glob
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path

persona_home = Path(os.environ["PERSONA_HOME_ENV"])
dev_ws = Path(os.environ["DEV_WS_ENV"]).resolve()
proj_id = os.environ["PROJ_ID_ENV"]
daemon_dir = persona_home / ".gemini" / "antigravity" / "daemon"

hub_port = 0
hub_csrf = ""
for _ in range(45):
    candidates = sorted(
        glob.glob(str(daemon_dir / "hub_*.json")),
        key=lambda p: os.path.getmtime(p),
        reverse=True,
    )
    for fpath in candidates:
        try:
            info = json.loads(Path(fpath).read_text(encoding="utf-8"))
            pid = int(info.get("pid") or 0)
            port = int(info.get("httpPort") or 0)
            csrf = str(info.get("csrfToken") or "")
            if pid > 0 and port > 0 and csrf:
                os.kill(pid, 0)
                urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=2.0).read()
                hub_port, hub_csrf = port, csrf
                break
        except Exception:
            continue
    if hub_port > 0:
        break
    time.sleep(0.35)

if hub_port == 0:
    print("WARNING: Isolated Antigravity daemon still initializing; project will bind via sidecar.")
    raise SystemExit(0)

headers = {
    "Content-Type": "application/json",
    "Connect-Protocol-Version": "1",
    "x-codeium-csrf-token": hub_csrf,
    "x-antigravity-csrf-token": hub_csrf,
}

def ls_post(path: str, payload: dict) -> dict:
    req = urllib.request.Request(
        f"http://127.0.0.1:{hub_port}{path}",
        data=json.dumps(payload).encode("utf-8"),
        headers=headers,
        method="POST",
    )
    raw = urllib.request.urlopen(req, timeout=10.0).read().decode("utf-8")
    return json.loads(raw) if raw.strip() else {}

# 1. Resolve or register the simpletelecom-buyflow Project
projects_dir = persona_home / ".gemini" / "config" / "projects"
ws_uri = dev_ws.as_uri()
resolved_proj_id = ""
if projects_dir.is_dir():
    for pfile in sorted(projects_dir.glob("*.json")):
        try:
            pdata = json.loads(pfile.read_text(encoding="utf-8"))
            if pdata.get("sidecar"):
                continue
            cand_id = str(pdata.get("id") or pfile.stem)
            if cand_id == proj_id:
                resolved_proj_id = cand_id
                break
            for res in (pdata.get("projectResources") or {}).get("resources") or []:
                furi = res.get("folderUri") or (res.get("gitFolder") or {}).get("folderUri")
                if furi == ws_uri:
                    resolved_proj_id = cand_id
                    break
        except Exception:
            continue

existing_pids = ls_post(
    "/exa.language_server_pb.LanguageServerService/ListProjects", {}
).get("projectIds") or []
target_proj_id = resolved_proj_id or proj_id
if target_proj_id not in existing_pids:
    try:
        ls_post(
            "/exa.language_server_pb.LanguageServerService/CreateProject",
            {
                "project": {
                    "id": target_proj_id,
                    "name": "simpletelecom-buyflow",
                    "projectResources": {
                        "resources": [{"folderUri": ws_uri}]
                    },
                }
            },
        )
    except urllib.error.HTTPError as exc:
        if exc.code != 409:
            raise

# 2. Refresh MCP servers and wait until aidlc-context-steward reaches MCP_SERVER_STATUS_READY
try:
    ls_post("/exa.language_server_pb.LanguageServerService/RefreshMcpServers", {})
except Exception:
    pass

for _ in range(40):
    try:
        states = ls_post(
            "/exa.language_server_pb.LanguageServerService/GetMcpServerStates", {}
        ).get("states") or []
        ready = any(
            "aidlc-context-steward" in str((s.get("spec") or {}).get("serverName") or "")
            and s.get("status") == "MCP_SERVER_STATUS_READY"
            for s in states
        )
        if ready:
            break
    except Exception:
        pass
    time.sleep(0.4)

# 3. Seed baseline P1-BUYFLOW-001 Workspace & Spec Inbox conversation if none exist yet
convs = ls_post(
    "/product.v1.ConversationService/ListConversations",
    {"projectId": target_proj_id, "pageSize": 5, "includeArchived": False},
).get("conversations") or []
if not convs:
    welcome_prompt = (
        "Initialize Staff Engineer Devon Patel's `simpletelecom-buyflow` workspace using local repository files only (do not invoke MCP tools yet so this readiness brief finishes immediately):\n"
        "1. Read `README.md` and `.sdd/source_twins/manifest.json`, then summarize our Developer Scope of Work, our pinned `P1-BUYFLOW-001` Source Twins (`-$25.00/mo` for `24` months), and the 15 human-locked VDG pricing scenarios (`testdata/output_golden.json`) in 3 concise bullets.\n"
        "2. Surface the live Auxiliary Pane pill [Buyflow Spec Inbox](sidecar://aidlc-context-steward/buyflow_inbox/) so I can inspect active and incoming Stage 02 PRDs with one click.\n"
        "3. Confirm that the background `aidlc-context-steward/buyflow_inbox` watcher is armed to automatically open a new `Incoming Spec: WF-...` conversation whenever Product seals a new Stage 02 Buyflow PRD in Gemini for business, and list `/pull-play-spec`, `/maker-checker-review`, and `/p0-hotfix-fasttrack` as ready."
    )
    created = ls_post(
        "/product.v1.ConversationService/CreateConversation",
        {
            "projectId": target_proj_id,
            "title": "P1-BUYFLOW-001 · Buyflow Workspace & Spec Inbox",
            "model": "flash",
            "tags": ["baseline-workspace"],
            "prompt": [{"text": welcome_prompt}],
        },
    )
    cid = (created.get("conversation") or {}).get("id", "")
    print(f"Pre-seeded project '{target_proj_id}' and baseline conversation {cid}")
else:
    print(f"Project '{target_proj_id}' ready with {len(convs)} active conversation(s)")
PY

echo "Launched isolated Google Antigravity App Developer Persona at ${DEV_WORKSPACE} (Project + Spec Inbox + Live Watcher active; use --cli for agy TUI)"
