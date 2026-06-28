# Costco Reviewer Note - Layer 2 Vertex AI Matching

## Purpose

This change introduces isolated Layer 2 Vertex AI matching, merge/evidence, and fuzzy schema support without modifying the existing exact matching production flow.

## Existing Exact Flow Boundary

The following existing production/exact areas are intentionally not part of the Layer 2 change scope:

```text
Existing exact matching workflow
Existing exact matching image flow
Existing base schema workflow
Existing released exact matching runtime
```

Layer 2 additions are isolated from the exact flow.

## Layer 2 Files

GitHub workflows:

```text
.github/workflows/layer2_vertexai_lead_matching.yml
.github/workflows/layer2_merge_analysis_evidence.yml
.github/workflows/layer2_provision_fuzzy_schema.yml
```

Layer 2 runtime:

```text
lead_match_codebase/src/costco/leadmgmt/components/fuzzy_vertexai_matching/
```

Layer 2 schema:

```text
postgres_resources/fuzzy_matching_ddl.sql
```

## Schema Design

The base Costco DDL remains the existing/base 11-table schema.

The new Layer 2 table is separated into:

```text
postgres_resources/fuzzy_matching_ddl.sql
```

Table:

```text
match_decision_detail
```

DDL safety:

```sql
CREATE TABLE IF NOT EXISTS
CREATE INDEX IF NOT EXISTS
```

This lets Costco provision the Layer 2 evidence table separately from the exact/base schema.

## Layer 2 Workflow Design

Layer 2 is split into two operational stages:

```text
Layer 2 - Vertex AI Lead Matching
Layer 2 - Merge Analysis & Evidence
```

The schema provisioning workflow is separate:

```text
Layer 2 - Provision Fuzzy Schema
```

It supports:

```text
adt
spt
qat
pd
```

`pd` requires explicit `confirm_pd=APPLY`.

## Business Rules Preserved

```text
Exact remains authoritative.
Fuzzy never creates score 100.
Fuzzy scores are capped below 100.
Potential/manual-review records do not auto-close as exact matches.
POS one-to-one ownership is enforced in the combined output.
Each active lead has exactly one primary_transaction=True NMI.
Closed Existing rows do not get primary_transaction=True.
```

## WH 947 Evidence Summary

Evidence run:

```text
github-28316169998-1-947
```

Merge/evidence workflow:

```text
28320154313
```

Key results:

```text
Combined rows: 584
Duplicate (lead_id, pos_id): 0
Contested active POS: 0
Missing comments: 0
Fuzzy score range: 86.36 to 99.999
Fuzzy >= 100: 0
Primary/NMI leads: 48
Fuzzy NMI leads: 16
Fuzzy primary order amount: $16,060.40
Cloud SQL writeback: completed
```

Writeback counts:

```text
Lead upsert: 12
Transaction upsert: 0
CE lead status: 35
Mark processed: 341
```

## Operational Note

After a full non-dry-run writeback, warehouse POS rows may be marked `is_processed=true`. For replay validation, run Layer 2 matching with `dry_run=true`. Layer 2 dry-run now ignores the processed filter for replay only; production/non-dry-run still enforces one-time transaction consumption.

## Rollout Recommendation

```text
1. Provision Layer 2 fuzzy schema in ADT.
2. Run Layer 2 matching in ADT with dry_run=true.
3. Run Layer 2 merge/evidence in ADT.
4. Review output and writeback counts.
5. Repeat for SPT, then QAT.
6. PD only after explicit approval.
```
