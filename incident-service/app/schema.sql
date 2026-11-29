CREATE TABLE IF NOT EXISTS deployments (
  id            INTEGER PRIMARY KEY,
  dedup_key     TEXT NOT NULL UNIQUE,
  source        TEXT NOT NULL CHECK (source IN ('github','simulated')),
  repository    TEXT NOT NULL,
  environment   TEXT NOT NULL,
  service       TEXT NOT NULL,
  commit_sha    TEXT NOT NULL CHECK (length(commit_sha) = 40),
  status        TEXT NOT NULL,
  occurred_at   TEXT NOT NULL,
  received_at   TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS ix_deploy_service_time ON deployments(service, occurred_at);

CREATE TABLE IF NOT EXISTS incidents (
  id               TEXT PRIMARY KEY,
  fingerprint      TEXT NOT NULL,
  alertname        TEXT NOT NULL,
  service          TEXT,
  host             TEXT,
  severity         TEXT,
  labels_json      TEXT NOT NULL,
  annotations_json TEXT NOT NULL,
  status           TEXT NOT NULL CHECK (status IN ('firing','resolved')),
  starts_at        TEXT NOT NULL,
  ends_at          TEXT,
  updated_at       TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_open_incident ON incidents(fingerprint) WHERE status = 'firing';
