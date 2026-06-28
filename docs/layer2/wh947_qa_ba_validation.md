# Layer 2 WH 947 QA / BA Validation

## Scope

This validation covers Layer 2 Vertex AI matching and Layer 2 merge/evidence for warehouse 947 in `ctoteam`.

It does not validate or modify the existing exact matching production flow.

## Evidence Artifacts

Local evidence folder:

```text
/home/appadmin/projects/gcp-vertexai/vertexai/reports/lead_match/ctoteam/947/github-28316169998-1-947/
```

GCS evidence folder:

```text
gs://lead-match-ctoteam/reports/lead_match/ctoteam/947/github-28316169998-1-947/
```

Key files:

```text
matches.csv
matches_internal.csv
matches_enriched.csv
exact_fuzzy_combined_matches.csv
summary.json
fuzzy_match_business_report.md
comparative_analysis.md
```

## Source Data

Exact CSV:

```text
gs://lead-match-ctoteam/match/final_match_result/primary_match_output_7dd06042-602b-488b-9c82-9f171899afac.csv
```

Counts:

```text
Total exact CSV rows: 72,105
Warehouse 947 exact CSV rows: 341
Warehouse 947 exact match_type: Exact = 341
```

## Layer 2 Matching Output

Run id:

```text
github-28316169998-1-947
```

Summary:

```text
dry_run: false
lead_rows: 47
pos_rows: 341
lead_embedding_rows: 47
pos_embedding_rows: 341
match_rows: 544
```

Match type counts:

```text
Fuzzy: 290
Manual Review: 6
Closed - Existing: 248
```

## Layer 2 Merge / Evidence Output

Workflow run:

```text
28320154313
```

Status:

```text
completed / success
```

Combined output:

```text
exact_fuzzy_combined_matches.csv
Rows: 584
Columns: 38
Warehouse: all rows = 947
```

Combined match type counts:

```text
Exact: 218
Fuzzy: 122
Manual Review: 1
Closed - Existing: 243
```

Combined match result counts:

```text
Match: 193
Potential: 148
Blank / CE: 243
```

Lifecycle state counts:

```text
Match: 193
Potential: 148
Closed - Existing: 243
```

## Rule Checks

```text
Duplicate (lead_id, pos_id): 0
Contested active POS across leads: 0
Missing matching_comments: 0
Fuzzy score range: 86.36 to 99.999
Fuzzy scores >= 100: 0
Primary transaction rows: 48
Primary transaction leads: 48
Primary transaction problems: 0
Closed Existing primary_transaction=True rows: 0
```

## NMI / Business Impact

```text
Total NMI / primary transactions: 48
Exact NMI leads: 32
Fuzzy NMI leads: 16
Manual Review NMI leads: 0
Fuzzy/manual Potential leads: 18
Fuzzy-only Potential leads: 15
Fuzzy primary order amount: $16,060.40
Exact primary order amount: $17,453.29
```

Business summary:

```text
Layer 2 added 16 fuzzy NMIs for WH 947 that exact matching alone would not have identified, with $16,060.40 in primary transaction value. It also produced 18 fuzzy/manual Potential leads for review while keeping fuzzy scores below 100 and avoiding duplicate POS attribution.
```

## Cloud SQL Writeback Evidence

Layer 2 merge/evidence workflow executed Cloud SQL writeback.

Log evidence from run `28320154313`:

```text
Loaded 584 rows from /tmp/exact_fuzzy_combined_matches.csv
Warehouse filter 947: 584/584 rows retained
Connected to Cloud SQL (schema=leadmgmt, warehouse=947)
Lead upsert: 12
Transaction upsert: 0
CE lead status: 35
Mark processed: 341
WRITEBACK COMPLETE — warehouse 947
```

Interpretation:

```text
Lead upsert: 12 lead rows were newly upgraded/updated by priority logic.
Transaction upsert: 0 transaction rows were overwritten because existing rows already had equal/higher scores.
CE lead status: 35 leads were set to Closed - Existing.
Mark processed: 341 WH 947 transaction POS rows were marked is_processed=true.
```

## Replay Finding and Fix

A later replay run produced empty `matches.csv` because WH 947 POS rows had already been marked `is_processed=true` by the full writeback.

Fix added:

```text
DRY_RUN=true now ignores the is_processed filter for validation replay.
Production/non-dry-run still enforces is_processed=false, preserving one-time POS consumption.
```

Additional guardrails added:

```text
Layer 2 workflow sends dryRun as a JSON boolean.
Layer 2 runtime honors DRY_RUN environment override.
Layer 2 workflow fails if matches.csv is missing or empty.
Summary.json is optional supporting evidence, not a required primary artifact.
Validation switches are controlled in lead_manager.json.
```

## Reviewer Note

The combined output has fewer `Exact` rows than the raw WH 947 exact CSV because the Layer 2 merge applies post-merge business rules including POS one-to-one ownership and highest-score retention. This should be reviewed as intended merge behavior, not as source exact CSV loss.
