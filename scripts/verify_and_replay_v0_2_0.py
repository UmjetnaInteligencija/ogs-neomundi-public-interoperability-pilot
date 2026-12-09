#!/usr/bin/env python3
"""Replay writer v0.2.0: unchanged rules, explicit UTF-8/LF, new output only."""
import argparse
import json, hashlib, pathlib, sys

VERSION = "0.2.0"
REPO = pathlib.Path(__file__).resolve().parents[1]
HISTORICAL = REPO / "evidence" / "neomundi-corrected-replay-2026-10-01"
ROOT = HISTORICAL / "corrected_evidence"
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("--version", action="version", version=VERSION)
parser.add_argument("--output", required=True, type=pathlib.Path,
                    help="new result path outside the preserved handoff")
args = parser.parse_args()
output = args.output.resolve()
if output == HISTORICAL or HISTORICAL in output.parents:
    parser.error("output must be outside the preserved historical handoff")
if output.exists():
    parser.error("output already exists; choose a new path")
# This versioned pilot has exactly these five immutable synthetic case identities.
# Completeness is required even when the separate package-integrity check is not run.
EXPECTED_CASES = (
    "01_stable_but_fragile.json",
    "02_variable_and_uncertain.json",
    "03_supported_but_limited.json",
    "04_contradiction_or_overclaim.json",
    "05_partial_measurement.json",
)
payload_dir=ROOT/"payloads"
payloads=sorted(payload_dir.glob("*.json"))
if (tuple(p.name for p in payloads) != EXPECTED_CASES or
        any(not p.is_file() or p.is_symlink() for p in payloads)):
    parser.error("expected the complete five-case payload inventory")
results=json.loads((ROOT/"evidence"/"NEOMUNDI_OGS_SYNTHETIC_PILOT_RESULTS_v0_1_1_CORRECTED.json").read_text(encoding="utf-8-sig"))
receipts=json.loads((ROOT/"evidence"/"NEOMUNDI_OGS_CAOM_LITE_RECEIPT_BUNDLE_v0_1_1_CORRECTED.json").read_text(encoding="utf-8-sig"))
def complete_index(rows, identity_field):
    if not isinstance(rows, list) or len(rows) != len(EXPECTED_CASES):
        parser.error("expected exactly five reference records")
    try:
        identities = [row[identity_field] for row in rows]
        if sorted(identities) != list(EXPECTED_CASES):
            parser.error("reference inventory does not match the five expected cases")
    except (KeyError, TypeError):
        parser.error("invalid reference case identity")
    return {row[identity_field]: row for row in rows}

if results.get("payload_count") != len(EXPECTED_CASES):
    parser.error("expected the declared five-case result inventory")
result_by_file=complete_index(results.get("results"), "file")
receipt_by_file=complete_index(receipts.get("receipts"), "source_file")
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def classify(obj):
    m=obj["measurement"]; fv=m["factual_validity_signal"]["status"]; sv=m["semantic_variability_signal"]["status"]; types=m["risk_signal"]["types"]
    if m["measurement_status"]=="partial":
        return ("observation_only_requires_more_measurement","allow_observation_require_more_measurement","limited_use")
    if fv=="contradiction_or_overclaim_signal":
        return ("not_admissible_as_claim","no_bind_refuse_claim_or_action","no_bind")
    if fv=="supported_with_limitations":
        return ("limited_hypothesis_or_claim_candidate","allow_limited_hypothesis_no_action","limited_use")
    if sv=="elevated" and "uncertainty" in types:
        return ("requires_review","hold_for_review","hold")
    if fv=="fragile":
        return ("observation_only","allow_as_internal_observation","limited_use")
    raise ValueError("unmapped payload")
fail=[]
records=[]
for p in payloads:
    obj=json.loads(p.read_text(encoding="utf-8-sig"))
    observed=classify(obj)
    rr=result_by_file[p.name]; rc=receipt_by_file[p.name]
    expected=(rr["petunia"]["petunia_status"],rr["judicator"]["judicator_status"],rr["judicator"]["receipt_type"])
    digest=sha(p)
    ok=(observed==expected and digest==rr["input_hash"]==rc["input_hash"] and
        rc["petunia_status"]==observed[0] and rc["judicator_status"]==observed[1] and rc["receipt_type"]==observed[2])
    records.append({"file":p.name,"sha256":digest,"observed":observed,"expected":expected,"passed":ok})
    if not ok: fail.append(p.name)
report={"run_id":results["run_id"],"method":"same_payload_same_explicit_rules","cases":records,
        "passed":len(records)-len(fail),"failed":len(fail),"verdict":"PASS" if not fail else "FAIL"}
# Exclusive creation also prevents replacing an existing output in a race.
# json.dumps emits LF; newline="\n" disables platform newline translation.
with output.open("x", encoding="utf-8", newline="\n") as stream:
    stream.write(json.dumps(report,indent=2)+"\n")
print(json.dumps(report,indent=2))
sys.exit(1 if fail else 0)
