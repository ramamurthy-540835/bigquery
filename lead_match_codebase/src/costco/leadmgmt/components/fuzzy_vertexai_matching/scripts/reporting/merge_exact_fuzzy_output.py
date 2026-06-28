#!/usr/bin/env python3
"""Merge exact-match CSV and fuzzy pipeline CSV into a single clean output.

Rules applied in order after merging:
  1. highest_score_wins per (lead_id, pos_id)
  2. POS one-to-one: each pos_id claimed by at most one lead (highest score wins; tie → lowest lead_id)
  3. NMI flagging: exactly one primary_transaction=True per lead (earliest qualifying row by fiscal period)
  4. Derived columns: lifecycle_state, is_processed added from match_result

Usage:
    python3 lead_match_codebase/src/costco/leadmgmt/components/fuzzy_vertexai_matching/scripts/reporting/merge_exact_fuzzy_output.py \
        --exact-csv reports/exact_matching/exact_matching.csv \
        --fuzzy-csv reports/lead_match/ctoteam/115/<run_id>/matches.csv \
        --warehouse 115 \
        --output-csv reports/final/exact_fuzzy_combined_matches.csv
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from lead_match_runtime.business_rules import load_business_rules


def load_merge_config(rules_path=None):
    rules = load_business_rules(rules_path)
    merge_rule = rules.get("override_policy", {}).get("merge_rule", {})
    return {
        "strategy": merge_rule.get("strategy", "highest_score_wins"),
        "comment_carry_forward": merge_rule.get("comment_carry_forward", True),
    }

EXPECTED_COLUMNS = [
    "lead_id", "pos_id", "match_result", "similarity_score", "winning_set",
    "match_type", "primary_transaction", "matched_by", "matching_comments",
    "closed_existing_flag", "account_number", "transaction_count",
    "business_name_transaction", "membership_number", "warehouse_number",
    "sales_reference_id", "fiscal_year_transaction", "fiscal_period_transaction",
    "week", "shop_type", "bd_industry", "order_amount", "industry_description",
    "first_name", "last_name", "address_line_one", "address_line_two",
    "city", "state", "zip_code", "email", "phone",
    "u_matched_lead_number", "u_order_amount", "u_order_amount_rounded",
    "updated_date", "lifecycle_state", "is_processed",
]


def safe_float(val, default=0.0):
    try:
        s = str(val or "").strip()
        if not s or s.lower() in ("nan", "none", ""):
            return default
        return float(s)
    except (ValueError, TypeError):
        return default


def safe_int(val, default=0):
    try:
        s = str(val or "").strip()
        if not s or s.lower() in ("nan", "none", ""):
            return default
        return int(float(s))
    except (ValueError, TypeError):
        return default


def load_csv(path):
    with open(path, encoding="utf-8") as f:
        return list(csv.DictReader(f))


REQUIRED_MERGE_COLUMNS = {"lead_id", "pos_id", "similarity_score"}


def validate_csv(rows, label):
    if not rows:
        print(f"  WARNING: {label} is empty (0 rows)")
        return
    missing = REQUIRED_MERGE_COLUMNS - set(rows[0].keys())
    if missing:
        raise ValueError(f"{label} missing required columns: {sorted(missing)}")


def merge(exact_rows, fuzzy_rows, warehouse=None, merge_config=None):
    cfg = merge_config or load_merge_config()
    carry_forward = cfg.get("comment_carry_forward", True)

    if warehouse:
        exact_rows = [r for r in exact_rows if str(r.get("warehouse_number", "")).strip() == str(warehouse)]

    best = {}
    source_tag = {}
    exact_comments = {}

    for r in exact_rows:
        lead = r.get("lead_id", "").strip()
        pos = r.get("pos_id", "").strip()
        if not lead:
            continue
        key = (lead, pos) if pos else (lead, f"__ce__{lead}")
        score = safe_float(r.get("similarity_score"))
        comment = r.get("matching_comments", "").strip()
        if comment:
            exact_comments[key] = comment
        if key not in best or score > safe_float(best[key].get("similarity_score")):
            best[key] = dict(r)
            source_tag[key] = "exact"

    for r in fuzzy_rows:
        lead = r.get("lead_id", "").strip()
        pos = r.get("pos_id", "").strip()
        if not lead:
            continue
        key = (lead, pos) if pos else (lead, f"__ce__{lead}")
        score = safe_float(r.get("similarity_score"))
        if key not in best or score > safe_float(best[key].get("similarity_score")):
            best[key] = dict(r)
            source_tag[key] = "fuzzy"

    carried = 0
    discarded = 0
    if carry_forward:
        for key, row in best.items():
            if key in exact_comments:
                if not row.get("matching_comments", "").strip():
                    row["matching_comments"] = exact_comments[key]
                    carried += 1
                elif source_tag[key] == "fuzzy":
                    discarded += 1

    if carried:
        print(f"  Carried forward {carried} comments (comment_carry_forward={carry_forward} from rules JSON)")
    if discarded:
        print(f"  Discarded {discarded} exact comments (fuzzy row won with its own comment)")

    rows = list(best.values())
    rows.sort(key=lambda r: (-safe_float(r.get("similarity_score")), r.get("lead_id", ""), r.get("pos_id", "")))

    sources = Counter(source_tag.values())
    return rows, sources


def _is_match_or_potential(row):
    return row.get("match_result", "").strip() in ("Match", "Potential")


def enforce_pos_one_to_one(rows):
    """Each pos_id may be claimed by at most one lead.

    For any pos_id contested across multiple Match/Potential leads:
    - keep the lead with the highest similarity_score
    - tie-break: lexicographically smallest lead_id (deterministic)
    - CE rows (empty match_result) are never evicted

    If a lead loses ALL its Match/Potential rows to other leads, one stub row
    is retained with match_result=Contested so the lead is never silently dropped.
    """
    # Build pos_id → winning lead_id mapping across all Match/Potential rows
    pos_to_winner = {}  # pos_id → (score, lead_id)
    for row in rows:
        if not _is_match_or_potential(row):
            continue
        pos = row.get("pos_id", "").strip()
        if not pos:
            continue
        score = safe_float(row.get("similarity_score"))
        lead = row.get("lead_id", "").strip()
        if pos not in pos_to_winner:
            pos_to_winner[pos] = (score, lead)
        else:
            prev_score, prev_lead = pos_to_winner[pos]
            if score > prev_score or (score == prev_score and lead < prev_lead):
                pos_to_winner[pos] = (score, lead)

    # Track leads that win at least one POS
    winning_leads = {
        pos_to_winner[pos][1]
        for pos in pos_to_winner
    }

    evicted_count = 0
    evicted_by_lead = defaultdict(list)
    kept = []
    for row in rows:
        if not _is_match_or_potential(row):
            kept.append(row)
            continue
        pos = row.get("pos_id", "").strip()
        if not pos:
            kept.append(row)
            continue
        lead = row.get("lead_id", "").strip()
        if lead == pos_to_winner[pos][1]:
            kept.append(row)
        else:
            evicted_count += 1
            evicted_by_lead[lead].append(row)

    # Emit one stub per lead that lost every single Match/Potential row
    stubs_added = 0
    for lead, evicted_rows in evicted_by_lead.items():
        if lead in winning_leads:
            continue  # lead still has at least one surviving row
        best = max(evicted_rows, key=lambda r: safe_float(r.get("similarity_score")))
        stub = dict(best)
        stub["match_result"] = "Contested"
        stub["primary_transaction"] = "False"
        stub["matching_comments"] = (
            f"Contested: all POS transactions for this lead were claimed by higher-scoring "
            f"leads. Best: {best.get('pos_id', '')} original={best.get('match_result', '')} "
            f"score={best.get('similarity_score', '')}."
        )
        kept.append(stub)
        stubs_added += 1

    if evicted_count:
        print(f"  POS one-to-one: evicted {evicted_count} rows (contested POS, lower-scoring lead removed)")
    if stubs_added:
        print(f"  POS one-to-one: {stubs_added} contested-lead stub(s) added (leads that lost all POS rows)")
    return kept


def flag_primary_transactions(rows):
    """Set exactly one primary_transaction=True per lead — the NMI row.

    NMI = earliest qualifying (score >= 70) row for that lead by
    (fiscal_year_transaction ASC, fiscal_period_transaction ASC, week ASC).
    All other rows for that lead get primary_transaction=False.
    CE rows are not touched.
    """
    # Group Match/Potential rows by lead_id
    lead_rows = defaultdict(list)
    for i, row in enumerate(rows):
        if _is_match_or_potential(row):
            lead = row.get("lead_id", "").strip()
            if lead:
                lead_rows[lead].append(i)

    nmi_set = set()
    for lead, indices in lead_rows.items():
        qualifying = [
            i for i in indices
            if safe_float(rows[i].get("similarity_score")) >= 70
        ]
        if not qualifying:
            continue
        # Sort by fiscal period ascending to find NMI
        qualifying.sort(key=lambda i: (
            safe_int(rows[i].get("fiscal_year_transaction")),
            safe_int(rows[i].get("fiscal_period_transaction")),
            safe_int(rows[i].get("week")),
        ))
        nmi_set.add(qualifying[0])

    flagged = 0
    cleared = 0
    for i, row in enumerate(rows):
        if not _is_match_or_potential(row):
            continue
        if i in nmi_set:
            row["primary_transaction"] = "True"
            flagged += 1
        else:
            row["primary_transaction"] = "False"
            cleared += 1

    print(f"  NMI flagging: {flagged} leads got primary_transaction=True, {cleared} rows set to False")
    return rows


def add_derived_columns(rows):
    """Add lifecycle_state and is_processed from match_result."""
    for row in rows:
        mr = row.get("match_result", "").strip()
        if mr in ("Match", "Potential"):
            row["lifecycle_state"] = mr
            row["is_processed"] = "True"
        elif mr == "Contested":
            row["lifecycle_state"] = "Contested"
            row["is_processed"] = "False"
        else:
            row["lifecycle_state"] = "Closed - Existing"
            row["is_processed"] = "False"
    return rows


def print_summary(exact_rows, fuzzy_rows, merged_rows, sources, warehouse):
    exact_wh = [r for r in exact_rows if str(r.get("warehouse_number", "")).strip() == str(warehouse)] if warehouse else exact_rows
    print(f"\n{'='*60}")
    print(f"MERGE SUMMARY — warehouse {warehouse or 'all'}")
    print(f"{'='*60}")
    print(f"  Exact CSV input:     {len(exact_wh):,} rows")
    print(f"  Fuzzy CSV input:     {len(fuzzy_rows):,} rows")
    print(f"  Merged output:       {len(merged_rows):,} rows")
    print(f"  Winner source:       exact={sources.get('exact',0):,}  fuzzy={sources.get('fuzzy',0):,}")
    print()

    mt = Counter(r.get("match_type", "") for r in merged_rows)
    mr = Counter(r.get("match_result", "") for r in merged_rows)
    leads = len(set(r.get("lead_id", "") for r in merged_rows if r.get("lead_id", "").strip()))
    pos = len(set(r.get("pos_id", "") for r in merged_rows if r.get("pos_id", "").strip()))
    print(f"  Unique leads:  {leads:,}")
    print(f"  Unique POS:    {pos:,}")
    print(f"  match_type:    {dict(mt)}")
    print(f"  match_result:  {dict(mr)}")

    scores = [safe_float(r.get("similarity_score")) for r in merged_rows if safe_float(r.get("similarity_score")) > 0]
    if scores:
        exact_scores = [s for s in scores if s >= 100]
        fuzzy_scores = [s for s in scores if 0 < s < 100]
        if exact_scores:
            print(f"  Exact scores:  [{min(exact_scores):.1f}, {max(exact_scores):.1f}]  count={len(exact_scores)}")
        if fuzzy_scores:
            print(f"  Fuzzy scores:  [{min(fuzzy_scores):.1f}, {max(fuzzy_scores):.1f}]  count={len(fuzzy_scores)}")

    pt = sum(1 for r in merged_rows if str(r.get("primary_transaction", "")).strip().lower() in ("true", "1"))
    leads_with_primary = len(set(r.get("lead_id", "") for r in merged_rows if str(r.get("primary_transaction", "")).strip().lower() in ("true", "1")))
    print(f"  Primary txns:  {pt}  (across {leads_with_primary} leads)")

    contested = [r for r in merged_rows if r.get("match_result", "").strip() == "Contested"]
    if contested:
        print(f"  Contested:     {len(contested)} stub row(s) — leads that lost all POS to higher-scoring leads (audit only, not written to DB)")
    print(f"{'='*60}\n")


def main():
    parser = argparse.ArgumentParser(description="Merge exact and fuzzy match CSVs")
    parser.add_argument("--exact-csv", required=True, help="Path to exact-match output CSV")
    parser.add_argument("--fuzzy-csv", required=True, help="Path to fuzzy pipeline matches.csv or matches_enriched.csv")
    parser.add_argument("--warehouse", type=str, help="Filter to warehouse number")
    parser.add_argument("--output-csv", required=True, help="Output merged CSV path")
    parser.add_argument("--rules-json", default=os.getenv("LEAD_POS_RULES_PATH"), help="Path to business rules JSON (empty = default from business_rules.py)")
    args = parser.parse_args()

    cfg = load_merge_config(args.rules_json)
    print(f"Merge config from rules JSON: strategy={cfg['strategy']}, comment_carry_forward={cfg['comment_carry_forward']}")

    exact_rows = load_csv(args.exact_csv)
    fuzzy_rows = load_csv(args.fuzzy_csv)
    validate_csv(exact_rows, "exact CSV")
    validate_csv(fuzzy_rows, "fuzzy CSV")

    merged_rows, sources = merge(exact_rows, fuzzy_rows, args.warehouse, merge_config=cfg)

    # Post-processing: POS one-to-one, NMI flagging, derived columns
    merged_rows = enforce_pos_one_to_one(merged_rows)
    merged_rows = flag_primary_transactions(merged_rows)
    merged_rows = add_derived_columns(merged_rows)

    print_summary(exact_rows, fuzzy_rows, merged_rows, sources, args.warehouse)

    out = Path(args.output_csv)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=EXPECTED_COLUMNS, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(merged_rows)

    print(f"Written: {out}  ({len(merged_rows):,} rows)")


if __name__ == "__main__":
    main()
