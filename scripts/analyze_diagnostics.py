"""Reproduce the additional results and validity checks reported in the paper.

Run python scripts/analyze_diagnostics.py --check to verify the saved reports.
Without --check, regenerate only the reports in analysis/outputs/diagnostics/.
"""

import argparse
from collections import Counter, defaultdict
import csv
import io
import json
import math
from pathlib import Path
import re
import statistics

from scipy import stats

from analyze_results import ALPHA
from export_results_xlsx import (
    build_pairs_rows, get_reported_total, iter_results, to_decimal,
    validate_conversion, validate_estimation, validate_metadata,
)
from extract_specifications import DEST_DIR, PROJECT_PREFIX, SOURCE_DIR
from model_paths import model_dir_name


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "analysis" / "outputs"
DEST = OUT / "diagnostics"
RESULTS = ROOT / "experiment" / "results"
ARCHIVE = ROOT / "experiment" / "results_archive"
PARSE_RECOVERY = "pre_parsefix_2026-09-03"
UNITS = ("WH", "WD")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def indexed_rows(name, *keys):
    """Index published rows without silently keeping the last duplicate."""
    index = {}
    with (OUT / name).open(encoding="utf-8-sig", newline="") as stream:
        for row in csv.DictReader(stream):
            key = tuple(row[k] for k in keys) if keys else row["model_id"]
            if key in index:
                raise ValueError(f"Duplicate {key} in {name}")
            index[key] = row
    return index


def specifications():
    """Use the original project headers and compare story text across specifications."""
    projects = {}
    for path in sorted(SOURCE_DIR.glob("*.txt")):
        with path.open(encoding="utf-8-sig") as f:
            match = re.fullmatch(r"Project Name: (.+) Batch Number: (\d+)", f.readline().strip())
        if not match or match[1] not in PROJECT_PREFIX:
            raise ValueError(f"Unrecognized source metadata: {path.name}")
        spec = f"{PROJECT_PREFIX[match[1]]}-{int(match[2]):03d}"
        if spec in projects:
            raise ValueError(f"Duplicate source for {spec}")
        projects[spec] = match[1]

    if not projects or set(projects) != {p.stem for p in DEST_DIR.glob("*.txt")}:
        raise ValueError("Source batches and specifications do not match.")
    locations = defaultdict(list)
    for spec in sorted(projects):
        text = (DEST_DIR / f"{spec}.txt").read_text(encoding="utf-8-sig")
        body = text.partition("The user stories (requirements) are:")[2]
        parts = re.split(r"(?m)^[ \t]*U(\d+):[ \t]*", body)
        if parts[1::2] != list("12345678"):
            raise ValueError(f"Expected U1 through U8 for {spec}")
        for number, story in zip(parts[1::2], parts[2::2]):
            if not story.strip():
                raise ValueError(f"Empty story in {spec}")
            locations[story.strip()].append((spec, f"U{number}"))
    # U1 through U8 are local labels. Repetition within a single specification
    # does not create dependence between two different specifications.
    shared = [[f"{spec} {label}" for spec, label in refs] for refs in locations.values()
              if len({s for s, _ in refs}) > 1]
    return projects, shared


def load_grid(models, projects, valid):
    """Reuse the primary validators. Never promote a recovered pair to the main sample."""
    records = {}
    for record in iter_results():
        key = record["model_id"], record["spec_id"], record["treatment"]
        if key in records or not validate_metadata(record)["valid"]:
            raise ValueError(f"Duplicate or mismatched run: {key}")
        records[key] = record
    expected = {(m, s, u) for m in models for s in projects for u in UNITS}
    if records.keys() != expected:
        raise ValueError("The saved runs do not match the model/specification grid.")

    headers, data = build_pairs_rows(list(records.values()))
    pairs = {}
    for values in data:
        row = dict(zip(headers, values))
        key = row["model_id"], row["spec_id"]
        pairs[key] = row
        if row["pair_complete"] != (key in valid):
            raise ValueError(f"Primary pair membership mismatch: {key}")
        if row["pair_complete"]:
            for field in ("H_im", "D_im", "C_im", "DC_im", "L_im"):
                if not math.isclose(row[field], float(valid[key][field]), rel_tol=1e-10, abs_tol=1e-12):
                    raise ValueError(f"Primary value mismatch for {field}: {key}")
    if not valid.keys() <= pairs.keys():
        raise ValueError("Primary results include an unknown pair.")
    return records, pairs


def failure_reasons(wh, wd):
    """Count a given reason at most once per pair, even if both replies failed."""
    reasons = set()
    for record in (wh, wd):
        checks = validate_estimation(record)
        if checks["valid"]:
            continue
        estimate = record.get("estimation")
        if not isinstance(estimate, dict):
            state = (record.get("collection") or {}).get("estimation") or {}
            reasons.add("collection_failed" if state.get("status") == "failed" else "processing_failed")
            continue
        if not checks["schema_valid"]:
            reasons.add("schema_invalid")
        if not checks["positive_efforts"]:
            reasons.add("positive_efforts_not_validated")
        elif not checks["total_matches_activities"]:
            reasons.add("total_does_not_match_activities")
    # Only count a failed follow-up when a workday estimate was obtained.
    if validate_estimation(wd)["valid"] and not validate_conversion(wd)["valid"]:
        if not reasons:
            reasons.add("conversion_only")
        state = (wd.get("collection") or {}).get("conversion") or {}
        if state.get("status") == "failed":
            reasons.add("collection_failed")
        elif (wd.get("processing") or {}).get("conversion") == "failed":
            reasons.add("processing_failed")
        else:
            reasons.add("invalid_conversion")
    if not reasons:
        raise ValueError("An excluded pair has no recorded reason.")
    return reasons


def positive(value):
    return type(value) in (int, float) and math.isfinite(value) and value > 0


def activity_sum(record):
    """Use decimal arithmetic and require a positive effort for every activity."""
    estimation = record.get("estimation")
    activities = estimation.get("activities") if isinstance(estimation, dict) else None
    if not isinstance(activities, list) or not activities:
        return None
    values = []
    for activity in activities:
        if not isinstance(activity, dict):
            return None
        value = to_decimal(activity.get("most_likely_effort"))
        if value is None or value <= 0:
            return None
        values.append(value)
    return float(sum(values))


def saved_first(wh_time, wd_time):
    if not positive(wh_time) or not positive(wd_time) or wh_time == wd_time:
        return "unknown"
    return "WH" if wh_time < wd_time else "WD"


def total_without_activity_estimates(record):
    """Check the reply itself, independently of why its pair failed validation."""
    estimation = record.get("estimation")
    if not isinstance(estimation, dict) or not positive(get_reported_total(record)):
        return False
    activities = estimation.get("activities")
    return isinstance(activities, list) and bool(activities) and all(
        isinstance(a, dict) and "most_likely_effort" not in a for a in activities
    )


def recovery_history():
    """Distinguish estimation resets from retries of the workday follow-up."""
    resets, changes = set(), []
    for manifest in sorted(ARCHIVE.glob("*/_manifest.json")):
        for item in read_json(manifest)["manifest"]:
            if "estimation" in item.get("stages_reset", [item.get("stage")]):
                resets.add(item["file"])
            if manifest.parent.name != PARSE_RECOVERY:
                continue
            old = read_json(ROOT / item["backup"])
            new = read_json(RESULTS / item["file"])
            changes.append({
                "model_id": new["model_id"], "spec_id": new["spec_id"], "unit": new["treatment"],
                "raw_text_changed": old["estimation_raw"] != new["estimation_raw"],
                "total_without_activity_estimates": total_without_activity_estimates(new),
            })
    if not changes:
        raise ValueError(f"No parsing recovery records found for {PARSE_RECOVERY}")
    return resets, changes


def pilot_comparison(valid):
    records = []
    for obs in read_json(ROOT / "pilot" / "results" / "pilot_results.json"):
        key = obs["model_id"], obs["spec_id"]
        unit = obs["treatment"]
        column = {"WH": "H_im", "WD": "D_im"}[unit]
        records.append(dict(model_id=key[0], spec_id=key[1], unit=unit,
                            pilot_total=get_reported_total(obs), main_total=float(valid[key][column])))
    return records


def ratio(logs):
    return math.exp(statistics.fmean(logs))


def statistical_checks(logs, effects, test, normality, n_tests):
    """Use only the original paired tests in the Bonferroni family."""
    model = effects["model_id"]
    if any(len(logs) != int(row["n_pairs"]) for row in (effects, test, normality)):
        raise ValueError(f"Primary sample size mismatch for {model}")
    if not math.isclose(ratio(logs), float(effects["R"]), rel_tol=1e-10):
        raise ValueError(f"Primary ratio mismatch for {model}")
    p_sw = float(normality["shapiro_p"])
    p_t = float(test["t_p"])
    if not math.isclose(p_sw, stats.shapiro(logs).pvalue, rel_tol=1e-7):
        raise ValueError(f"Shapiro-Wilk mismatch for {model}")
    if not math.isclose(p_t, stats.ttest_1samp(logs, 0, alternative="less").pvalue, rel_tol=1e-7):
        raise ValueError(f"Paired test mismatch for {model}")
    result = dict(bonferroni_p=min(1.0, n_tests * p_t), signed_rank_W="", signed_rank_p="")
    if p_sw < ALPHA:
        w = stats.wilcoxon(logs, alternative="less", method="asymptotic")
        result.update(signed_rank_W=float(w.statistic), signed_rank_p=float(w.pvalue))
    return result


def assigned_order(plan, projects):
    assignments = [(spec, u) for u in UNITS for spec in plan[f"block_{u}_first"]]
    orders = dict(assignments)
    if (set(orders) != set(projects) or len(orders) != len(assignments)
            or sum(u == "WH" for u in orders.values()) * 2 != len(projects)):
        raise ValueError("Missing, duplicate or unbalanced treatment assignments.")
    return orders


def sample_summary(pairs, valid, projects, reasons, shared):
    by_project = {}
    for name in sorted(set(projects.values())):
        subset = [p for (_, spec), p in pairs.items() if projects[spec] == name]
        retained = sum(p["pair_complete"] for p in subset)
        by_project[name] = dict(planned=len(subset), excluded=len(subset) - retained, retained=retained)
    failures = Counter()
    for key in reasons:
        h, d = pairs[key]["wh_valid"], pairs[key]["wd_valid"]
        failures["only_WD" if h else "only_WH" if d else "both"] += 1
    return {
        "planned_pairs": len(pairs), "valid_pairs": len(valid), "excluded_pairs": len(reasons),
        "mean_work_hours": round(statistics.mean(float(p["H_im"]) for p in valid.values()), 3),
        "mean_workdays": round(statistics.mean(float(p["D_im"]) for p in valid.values()), 3),
        "hours_per_workday": dict(sorted(Counter(f'{float(p["C_im"]):g}' for p in valid.values()).items())),
        "pairs_by_project": by_project,
        "excluded_pairs_by_condition": dict(sorted(failures.items())),
        "excluded_pairs_by_reason": dict(sorted(Counter(r for rs in reasons.values() for r in rs).items())),
        "stories_shared_across_specifications": shared,
    }


def model_results(model, orders, projects, valid, records, pairs, resets):
    logs, aligned, hyperledger, exceptions = [], [], [], []
    extra = {"sum": {}, "total": {}}
    reasons = {}
    lower = equal = 0
    for spec, first in sorted(orders.items()):
        key = model, spec
        wh, wd = (records[model, spec, unit] for unit in UNITS)
        pair = pairs[key]
        h, d, c = pair["H_im"], pair["D_im"], pair["C_im"]
        if key not in valid:
            reasons[key] = failure_reasons(wh, wd)
            # Each rule adds recoverable pairs independently. Neither changes the primary set.
            if positive(c) and c <= 24:
                alternatives = {"sum": (activity_sum(wh), activity_sum(wd)), "total": (h, d)}
                for method, (hours, days) in alternatives.items():
                    if positive(hours) and positive(days):
                        extra[method][key] = math.log(hours / (days * c))
            continue

        value = float(valid[key]["L_im"])
        logs.append(value)
        lower += h < pair["DC_im"]
        equal += h == pair["DC_im"]
        if projects[spec] == "Hyperledger Fabric":
            hyperledger.append(value)

        # Only the two saved estimation replies have comparable timestamps.
        a, b = [(r.get("estimation_response") or {}).get("created") for r in (wh, wd)]
        observed = saved_first(a, b)
        if observed == first:
            aligned.append(value)
        else:
            filename = f"{model_dir_name(model)}/{spec}__{first}.json"
            exceptions.append({
                "model_id": model, "spec_id": spec, "planned_first": first,
                "saved_first": observed, "wh_created": a, "wd_created": b,
                "scheduled_first_in_recovery_manifest": filename in resets,
            })

    n, base = len(logs), ratio(logs)
    row = dict(model_id=model, n_valid=n, n_excluded=len(reasons),
               n_wh_lower=lower, n_equal=equal, n_wh_higher=n - lower - equal,
               pct_wh_lower=100 * lower / n, R=base)
    for method, additions in extra.items():
        values = logs + list(additions.values())
        row.update({f"n_{method}": len(values), f"R_{method}": ratio(values)})
    row["change_total_pp"] = 100 * (base - row["R_total"])
    row["n_reversed"] = sum(r["saved_first"] != "unknown" for r in exceptions)
    row["n_unknown"] = len(exceptions) - row["n_reversed"]
    row["n_aligned"] = len(aligned)
    row["R_aligned"] = ratio(aligned) if aligned else ""
    row["abs_change_order_pp"] = 100 * abs(row["R_aligned"] - base) if aligned else ""
    row["n_hyperledger"] = len(hyperledger)
    row["R_hyperledger"] = ratio(hyperledger) if hyperledger else ""
    return row, logs, exceptions, extra, reasons


def csv_text(rows):
    if not rows:
        return ""
    buf = io.StringIO()
    writer = csv.DictWriter(buf, fieldnames=list(rows[0]), lineterminator="\n")
    writer.writeheader()
    for row in rows:
        writer.writerow({k: format(v, ".9g") if isinstance(v, float) else v for k, v in row.items()})
    return buf.getvalue()


def reports():
    valid = indexed_rows("valid_pairs.csv", "model_id", "spec_id")
    models = {model for model, spec in valid}
    effects = indexed_rows("effects.csv")
    tests = indexed_rows("hypothesis_tests.csv")
    normality = indexed_rows("normality.csv")
    if not models or any(table.keys() != models for table in (effects, tests, normality)):
        raise ValueError("Primary files must cover the same models.")

    projects, shared = specifications()
    records, pairs = load_grid(models, projects, valid)
    designs = read_json(ROOT / "experiment" / "randomization.json")["models"]
    resets, changes = recovery_history()
    by_model, exceptions, excluded = [], [], {}
    for model in sorted(models):
        orders = assigned_order(designs[model], projects)
        row, logs, issues, extra, reasons = model_results(
            model, orders, projects, valid, records, pairs, resets
        )
        row.update(statistical_checks(logs, effects[model], tests[model], normality[model], len(models)))
        by_model.append(row)
        exceptions.extend(issues)
        excluded.update(reasons)
        for record in changes:
            if record["model_id"] == model:
                key = model, record["spec_id"]
                record["pair_in_main"] = key in valid
                for method, added in extra.items():
                    record[f"pair_in_{method}"] = key in valid or key in added

    summary = sample_summary(pairs, valid, projects, excluded, shared)
    return {
        "sample.json": json.dumps(summary, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
        "by_model.csv": csv_text(by_model),
        "order_exceptions.csv": csv_text(exceptions),
        "parsing_recovery.csv": csv_text(changes),
        "pilot_comparison.csv": csv_text(pilot_comparison(valid)),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="Verify existing reports without writing")
    check = parser.parse_args().check
    outputs = reports()
    if check:
        if not DEST.is_dir():
            raise SystemExit(f"Missing directory: {DEST.relative_to(ROOT)}")
        unexpected = {p.name for p in DEST.iterdir() if p.suffix in {".csv", ".json"}} - outputs.keys()
        if unexpected:
            raise SystemExit(f"Unexpected diagnostic files: {', '.join(sorted(unexpected))}")
    else:
        DEST.mkdir(parents=True, exist_ok=True)
    for name, content in outputs.items():
        path = DEST / name
        if check:
            if not path.is_file() or path.read_text(encoding="utf-8") != content:
                raise SystemExit(f"Missing or different report: {path.relative_to(ROOT)}")
        else:
            path.write_text(content, encoding="utf-8", newline="")
        print(f"{'Verified' if check else 'Wrote'} {name}")


if __name__ == "__main__":
    main()
