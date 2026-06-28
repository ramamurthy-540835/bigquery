-- ============================================================
-- Layer 2 / Vertex AI matching evidence tables
-- ============================================================
-- This file is intentionally separate from costco_db_ddl.sql so the
-- existing 11-table lead management schema remains unchanged.

CREATE TABLE IF NOT EXISTS "$SCHEMA_NAME".match_decision_detail (
    match_run_id          VARCHAR(100)   NOT NULL,
    lead_id               VARCHAR(30)    NOT NULL,
    pos_id                VARCHAR(120)   NOT NULL,
    warehouse_number      INTEGER,
    match_type            VARCHAR(100),
    final_score           DOUBLE PRECISION,
    combined_field_score  DOUBLE PRECISION,
    full_address_score    DOUBLE PRECISION,
    business_name_score   DOUBLE PRECISION,
    weight_formula        VARCHAR(100),
    embedding_model       VARCHAR(100),
    created_date          TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP,
    analyst_decision      VARCHAR(50),
    analyst_comments      TEXT,
    updated_by_analyst    VARCHAR(100),
    updated_at_analyst    TIMESTAMP WITH TIME ZONE,
    match_reasoning       TEXT,
    winning_set           INTEGER,
    winning_set_source    VARCHAR(100),
    name_score            DOUBLE PRECISION,
    address_score         DOUBLE PRECISION,
    email_boost           DOUBLE PRECISION DEFAULT 0,
    phone_boost           DOUBLE PRECISION DEFAULT 0,
    lifecycle_state       VARCHAR(50),
    PRIMARY KEY (match_run_id, lead_id, pos_id),
    FOREIGN KEY (lead_id) REFERENCES "$SCHEMA_NAME".lead(lead_id),
    FOREIGN KEY (pos_id)  REFERENCES "$SCHEMA_NAME".transaction(pos_id)
);

CREATE INDEX IF NOT EXISTS idx_mdd_run
    ON "$SCHEMA_NAME".match_decision_detail (match_run_id);

CREATE INDEX IF NOT EXISTS idx_mdd_lead_id
    ON "$SCHEMA_NAME".match_decision_detail (lead_id);

CREATE INDEX IF NOT EXISTS idx_mdd_run_pos_writeback
    ON "$SCHEMA_NAME".match_decision_detail (match_run_id, pos_id);

CREATE INDEX IF NOT EXISTS idx_mdd_run_lead_writeback
    ON "$SCHEMA_NAME".match_decision_detail (match_run_id, lead_id);

CREATE INDEX IF NOT EXISTS idx_mdd_lead_run_writeback
    ON "$SCHEMA_NAME".match_decision_detail (lead_id, match_run_id);

GRANT ALL PRIVILEGES ON "$SCHEMA_NAME".match_decision_detail TO "$NEW_IAM_USER";
GRANT ALL PRIVILEGES ON "$SCHEMA_NAME".match_decision_detail TO "postgres";
