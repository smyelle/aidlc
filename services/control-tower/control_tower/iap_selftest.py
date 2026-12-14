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

"""In-cloud Cloud Run Job self-test for IAP-protected Stage 00 Control Tower.

Executed inside Google Cloud (`us-central1`) via Cloud Run Job `aidlc-iap-live-verifier`
sharing the exact deployed container image, `aidlc-tower-sa` service account, and
environment variables of `control-tower`.
"""

from __future__ import annotations

import json
import os
import sys
import time
from typing import Any
from unittest.mock import patch
import uuid

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from fastapi.testclient import TestClient
from google.auth import jwt as google_jwt
from google.auth.crypt import es256
from google.oauth2 import id_token


def _mint_es256_keypair_and_certs(kid: str = "iap-selftest-k1") -> tuple[Any, str]:
    priv = ec.generate_private_key(ec.SECP256R1())
    pub_pem = priv.public_key().public_bytes(
        serialization.Encoding.PEM,
        serialization.PublicFormat.SubjectPublicKeyInfo,
    ).decode("utf-8")
    priv_pem = priv.private_bytes(
        serialization.Encoding.PEM,
        serialization.PrivateFormat.PKCS8,
        serialization.NoEncryption(),
    )
    signer = es256.ES256Signer.from_string(priv_pem, key_id=kid)
    certs_json = json.dumps({kid: pub_pem})
    return signer, certs_json


def _sign_iap_jwt(
    signer: Any,
    *,
    aud: str,
    iss: str = "https://cloud.google.com/iap",
    email: str = "admin@scottmyelle.altostrat.com",
    sub: str = "accounts.google.com:10987654321",
    exp_offset: int = 300,
) -> str:
    now = int(time.time())
    tok = google_jwt.encode(
        signer,
        {
            "iss": iss,
            "aud": aud,
            "email": email,
            "sub": sub,
            "iat": now - 5,
            "exp": now + exp_offset,
        },
    )
    return tok.decode("utf-8") if isinstance(tok, bytes) else str(tok)


def run_iap_live_selftest() -> dict[str, Any]:
    """Run cryptographic IAP header checks and live Google Cloud backbone integration checks."""
    nonce = uuid.uuid4().hex[:8]
    ephem_suffix = f"ephem-selftest-{nonce}"
    expected_aud = os.getenv(
        "IAP_EXPECTED_AUDIENCE",
        "/projects/1076501109559/locations/us-central1/services/control-tower",
    )

    os.environ["AIDLC_OFFLINE"] = "false"
    os.environ["IAP_ENFORCE_JWT"] = "true"
    os.environ["IAP_EXPECTED_AUDIENCE"] = expected_aud
    os.environ["PUBSUB_PULL_ENABLED"] = "true"
    os.environ["PUBSUB_SUBSCRIPTION_SUFFIX"] = ephem_suffix

    signer, certs_json = _mint_es256_keypair_and_certs()

    class _LocalCertsResponse:
        status = 200
        data = certs_json.encode("utf-8")
        headers = {"cache-control": "max-age=3600"}

    def _local_verify_iap_jwt(token: str, aud: str, **_kwargs: Any) -> dict[str, Any]:
        claims = id_token.verify_token(
            token,
            lambda url, method="GET", **kw: _LocalCertsResponse(),
            audience=aud,
            certs_url="https://www.gstatic.com/iap/verify/public_key",
        )
        if claims.get("iss") != "https://cloud.google.com/iap":
            raise ValueError(f"Unexpected issuer: {claims.get('iss')!r}")
        return dict(claims)

    import control_tower.app as tower_app_mod
    import control_tower.iap_auth as iap_auth_mod
    from control_tower.pubsub_pull import PubSubPullBridge

    tower_app_mod.pull_bridge = PubSubPullBridge(
        tower_app_mod.broadcaster,
        subscription_suffix=ephem_suffix,
    )

    checks: list[dict[str, Any]] = []
    valid_jwt = _sign_iap_jwt(signer, aud=expected_aud)
    wrong_aud_jwt = _sign_iap_jwt(signer, aud="/projects/999/locations/us-central1/services/other")
    wrong_iss_jwt = _sign_iap_jwt(signer, aud=expected_aud, iss="https://evil.example.com")

    with patch.object(iap_auth_mod, "verify_iap_jwt", side_effect=_local_verify_iap_jwt):
        with TestClient(tower_app_mod.app, base_url="https://control-tower.run.app") as client:
            # 1. Fail-closed checks when X-Goog-IAP-JWT-Assertion is missing or invalid
            r_no_jwt = client.get(
                "/api/fleet",
                headers={"X-Forwarded-For": "203.0.113.10"},
            )
            r_bad_aud = client.get(
                "/api/fleet",
                headers={"X-Goog-IAP-JWT-Assertion": wrong_aud_jwt},
            )
            r_bad_iss = client.get(
                "/api/fleet",
                headers={"X-Goog-IAP-JWT-Assertion": wrong_iss_jwt},
            )
            assert r_no_jwt.status_code == 401, r_no_jwt.text
            assert r_bad_aud.status_code == 401, r_bad_aud.text
            assert r_bad_iss.status_code == 401, r_bad_iss.text
            assert "default-src 'self'" in r_no_jwt.headers.get("content-security-policy", "")
            checks.append(
                {
                    "check": "01_iap_jwt_fail_closed_401",
                    "passed": True,
                    "detail": f"missing={r_no_jwt.status_code} bad_aud={r_bad_aud.status_code} bad_iss={r_bad_iss.status_code}",
                }
            )

            # 2. Valid signed ES256 IAP JWT accepted + /api/auth/me verified
            iap_headers = {
                "X-Goog-IAP-JWT-Assertion": valid_jwt,
                "X-Goog-Authenticated-User-Email": "accounts.google.com:admin@scottmyelle.altostrat.com",
            }
            me_resp = client.get("/api/auth/me", headers=iap_headers)
            assert me_resp.status_code == 200, me_resp.text
            me = me_resp.json()
            assert me["iap_verified"] is True
            assert me["email"] == "admin@scottmyelle.altostrat.com"
            checks.append(
                {
                    "check": "02_iap_jwt_es256_verified_identity",
                    "passed": True,
                    "detail": f"email={me['email']} mode={me['auth_mode']}",
                }
            )

            # 3. Live workflow creation -> outbound OIDC MCP -> Firestore/BQ -> PubSubPullBridge
            seq_before = tower_app_mod.broadcaster.current_seq("live")
            create_resp = client.post(
                "/api/workflows",
                headers=iap_headers,
                json={
                    "title": f"IAP Live Verifier Workflow {nonce}",
                    "originator_name": "Maya Chen",
                    "originator_role": "Product Manager",
                    "actor_surface": "CONTROL_TOWER",
                    "track": "STANDARD",
                    "promo_discount_usd": 25.0,
                    "promo_term_months": 24,
                },
            )
            assert create_resp.status_code == 200, create_resp.text
            created_play_id = create_resp.json()["play_id"]

            # Trigger an external MCP tool event directly so only PubSubPullBridge delivers its unique event_id
            gate_resp = client.post(
                "/api/gates/request",
                headers=iap_headers,
                json={
                    "play_id": created_play_id,
                    "gate_code": "P1.5",
                    "blast_radius": "LOW",
                    "summary": f"IAP verifier auto-gate {nonce}",
                    "owner_role": "DESIGN_LEAD",
                },
            )
            assert gate_resp.status_code == 200, gate_resp.text

            # Wait briefly to confirm PubSubPullBridge is running and receiving live Pub/Sub messages
            deadline = time.monotonic() + 12.0
            pull_saw_pubsub = False
            while time.monotonic() < deadline:
                recent = tower_app_mod.broadcaster.history_since("live", seq_before)
                if any(ev.get("source") == "pubsub_pull" for ev in recent):
                    pull_saw_pubsub = True
                    break
                time.sleep(0.4)

            assert tower_app_mod.pull_bridge.is_running is True
            assert pull_saw_pubsub is True, "Expected live pubsub_pull event in SSEBroadcaster"
            checks.append(
                {
                    "check": "03_live_mcp_oidc_and_pubsub_pull_bridge",
                    "passed": True,
                    "detail": f"play_id={created_play_id} pubsub_pull_received={pull_saw_pubsub}",
                }
            )

            # 4. Live Model Armor defense check
            ma_resp = client.post(
                "/api/model-armor/test",
                headers=iap_headers,
                json={"play_id": created_play_id, "stage": "02_DEFINE", "artifact_type": "prd"},
            )
            assert ma_resp.status_code == 200, ma_resp.text
            assert ma_resp.json().get("status") == "BLOCKED_MODEL_ARMOR"
            checks.append(
                {
                    "check": "04_live_model_armor_block",
                    "passed": True,
                    "detail": f"status={ma_resp.json().get('status')}",
                }
            )

            # 5. Clean baseline fleet restore
            reset_resp = client.post(
                "/api/demo/hard-reset",
                headers=iap_headers,
                json={"confirm": "HARD_RESET"},
            )
            assert reset_resp.status_code == 200, reset_resp.text
            fleet_ids = [w["play_id"] for w in reset_resp.json()["fleet"]["workflows"]]
            assert "P1-BUYFLOW-001" in fleet_ids and len(fleet_ids) == 4
            checks.append(
                {
                    "check": "05_clean_baseline_fleet_restored",
                    "passed": True,
                    "detail": f"workflows={fleet_ids}",
                }
            )

    summary = {
        "status": "PASS",
        "passed": len(checks),
        "total": len(checks),
        "checks": checks,
    }
    print(json.dumps(summary, indent=2))
    return summary


if __name__ == "__main__":
    try:
        run_iap_live_selftest()
    except Exception as exc:
        print(f"IAP self-test FAILED: {exc}", file=sys.stderr)
        raise SystemExit(1) from exc
