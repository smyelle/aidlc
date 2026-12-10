-- Copyright 2026 Google LLC
--
-- Licensed under the Apache License, Version 2.0 (the "License");
-- you may not use this file except in compliance with the License.
-- You may obtain a copy of the License at
--
--     http://www.apache.org/licenses/LICENSE-2.0
--
-- Unless required by applicable law or agreed to in writing, software
-- distributed under the License is distributed on an "AS IS" BASIS,
-- WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
-- See the License for the specific language governing permissions and
-- limitations under the License.

-- Stage 00 Telemetry & Eval Sentinel Schema

CREATE TABLE IF NOT EXISTS `${PROJECT_ID}.${BQ_DATASET}.stage_events` (
  event_id STRING NOT NULL,
  event_ts TIMESTAMP NOT NULL,
  play_id STRING NOT NULL,
  stage STRING NOT NULL,
  agent_name STRING,
  actor_surface STRING,       -- GEMINI_ENTERPRISE | ANTIGRAVITY | CONTROL_TOWER
  model_id STRING,            -- gemini-4-carbon | gemini-4-neon | gemini-4-hydrogen | gemini-3.8-flash | claude-sonnet-5-5
  artifact_uri STRING,
  artifact_sha256 STRING,
  policy_status STRING,       -- PASS | BLOCKED_MODEL_ARMOR
  latency_ms INT64,
  details_json STRING
);

CREATE TABLE IF NOT EXISTS `${PROJECT_ID}.${BQ_DATASET}.gate_decisions` (
  decision_id STRING NOT NULL,
  event_ts TIMESTAMP NOT NULL,
  play_id STRING NOT NULL,
  gate_code STRING NOT NULL,  -- P1.3, P1.5, P1.6_PM, P1.6_ARCH, P1.8, P1.9, P1.10, P1.11
  blast_radius STRING NOT NULL, -- LOW | MEDIUM | HIGH
  gate_tier INT64 NOT NULL,   -- 1 (Auto) | 2 (Async SLA) | 3 (Sync Hard Pause)
  owner_role STRING NOT NULL,
  decision STRING NOT NULL,   -- AUTO_PASSED | APPROVED | REJECTED | PENDING
  decided_by STRING,
  wait_seconds INT64,
  notes STRING
);

CREATE TABLE IF NOT EXISTS `${PROJECT_ID}.${BQ_DATASET}.eval_scores` (
  eval_id STRING NOT NULL,
  event_ts TIMESTAMP NOT NULL,
  agent_name STRING NOT NULL,
  stage STRING NOT NULL,
  current_tier STRING NOT NULL, -- SHADOW | ASSIST | ACT
  human_agreement_pct FLOAT64,
  rework_required BOOL,
  policy_violation BOOL,
  promoted_to STRING,
  promoted_by STRING
);

CREATE TABLE IF NOT EXISTS `${PROJECT_ID}.${BQ_DATASET}.dora_metrics` (
  metric_id STRING NOT NULL,
  event_ts TIMESTAMP NOT NULL,
  play_id STRING NOT NULL,
  deploy_version STRING,
  idea_to_live_minutes FLOAT64,
  change_failure BOOL,
  rollback_triggered BOOL,
  mttr_minutes FLOAT64,
  p0_fasttrack BOOL
);
