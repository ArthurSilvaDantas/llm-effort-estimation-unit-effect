"""
Exportação dos resultados do experimento para XLSX (scripts/export_results_xlsx.py)

Lê todos os JSONs de experiment/results/ e gera um arquivo XLSX com 4 abas:
  - Resultados  : uma linha por (modelo × especificação × tratamento)
  - Atividades  : uma linha por atividade individual estimada
  - Pares       : uma linha por par (WH, WD) com métricas derivadas (L_im etc.)
  - Sumário     : contagens e métricas agregadas por modelo

Uso:
    python scripts/export_results_xlsx.py
    python scripts/export_results_xlsx.py --out analysis/resultados.xlsx
"""

import sys
import json
import math
import argparse
from pathlib import Path
from jsonschema import Draft202012Validator
from decimal import Decimal, InvalidOperation

from model_paths import model_dir_name

ROOT        = Path(__file__).parent.parent
RESULTS_DIR = ROOT / "experiment" / "results"
DEFAULT_OUT = ROOT / "experiment" / "resultados_experimento.xlsx"
ESTIMATION_SCHEMA_PATH = ROOT / "prompts" / "estimation_schema.json"
CONVERSION_SCHEMA_PATH = ROOT / "prompts" / "conversion_schema.json"


def load_schema(path: Path) -> dict:
    with open(path) as f:
        return json.load(f)


ESTIMATION_SCHEMA = load_schema(ESTIMATION_SCHEMA_PATH)
CONVERSION_SCHEMA = load_schema(CONVERSION_SCHEMA_PATH)

Draft202012Validator.check_schema(ESTIMATION_SCHEMA)
Draft202012Validator.check_schema(CONVERSION_SCHEMA)

ESTIMATION_VALIDATOR = Draft202012Validator(ESTIMATION_SCHEMA)
CONVERSION_VALIDATOR = Draft202012Validator(CONVERSION_SCHEMA)


# ---------------------------------------------------------------------------
# Leitura e validação
# --

def to_decimal(value) -> Decimal | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None

    if isinstance(value, float) and not math.isfinite(value):
        return None

    try:
        decimal_value = Decimal(str(value))
    except (InvalidOperation, ValueError):
        return None

    if not decimal_value.is_finite():
        return None

    return decimal_value


def validate_estimation(data: dict) -> dict:
    result = {
        "schema_valid": False,
        "positive_efforts": False,
        "total_matches_activities": False,
        "valid": False,
    }

    estimation = data.get("estimation")

    if not isinstance(estimation, dict):
        return result

    result["schema_valid"] = ESTIMATION_VALIDATOR.is_valid(estimation)

    activities = estimation.get("activities")
    reported_total = estimation.get("reported_total")

    if not isinstance(activities, list) or not activities:
        return result

    activity_efforts = []

    for activity in activities:
        if not isinstance(activity, dict):
            return result

        effort = to_decimal(activity.get("most_likely_effort"))

        if effort is None or effort <= 0:
            return result

        activity_efforts.append(effort)

    total = None

    if isinstance(reported_total, dict):
        total = to_decimal(
            reported_total.get("most_likely_effort")
        )

    if total is None or total <= 0:
        return result

    result["positive_efforts"] = True

    activity_sum = sum(activity_efforts, Decimal("0"))

    result["total_matches_activities"] = (
        total == activity_sum
    )

    result["valid"] = (
        result["schema_valid"]
        and result["positive_efforts"]
        and result["total_matches_activities"]
    )

    return result


def validate_conversion(data: dict) -> dict:
    result = {
        "schema_valid": False,
        "within_bounds": False,
        "exceptional": False,
        "valid": False,
    }

    conversion = data.get("conversion")

    if not isinstance(conversion, dict):
        return result

    result["schema_valid"] = CONVERSION_VALIDATOR.is_valid(
        conversion
    )

    factor = to_decimal(
        conversion.get("work_hours_per_workday")
    )

    if factor is None:
        return result

    result["within_bounds"] = (
        Decimal("0") < factor <= Decimal("24")
    )

    result["exceptional"] = (
        Decimal("12") < factor <= Decimal("24")
    )

    result["valid"] = (
        result["schema_valid"]
        and result["within_bounds"]
    )

    return result
#-------------------------------------------------------------------------

def iter_results():
    """Itera sobre todos os arquivos JSON em experiment/results/."""
    for model_dir in sorted(RESULTS_DIR.iterdir()):
        if not model_dir.is_dir():
            continue

        for json_file in sorted(model_dir.glob("*.json")):
            with open(json_file) as f:
                record = json.load(f)

            stem = json_file.stem

            if stem.endswith("__WH"):
                source_spec_id = stem[:-4]
                source_treatment = "WH"
            elif stem.endswith("__WD"):
                source_spec_id = stem[:-4]
                source_treatment = "WD"
            else:
                source_spec_id = None
                source_treatment = None

            record["_source_model_dir"] = model_dir.name
            record["_source_spec_id"] = source_spec_id
            record["_source_treatment"] = source_treatment

            yield record


def is_valid_estimation(data: dict) -> bool:
    return validate_estimation(data)["valid"]


def is_valid_conversion(data: dict) -> bool:
    return validate_conversion(data)["valid"]

def validate_metadata(data: dict) -> dict:
    model_id = data.get("model_id")
    spec_id = data.get("spec_id")
    treatment = data.get("treatment")

    source_model_dir = data.get("_source_model_dir")
    source_spec_id = data.get("_source_spec_id")
    source_treatment = data.get("_source_treatment")

    source_available = all(
        value is not None
        for value in (
            source_model_dir,
            source_spec_id,
            source_treatment,
        )
    )

    if not source_available:
        return {
            "model_matches": None,
            "spec_matches": None,
            "treatment_matches": None,
            "valid": None,
        }

    model_matches = (
        isinstance(model_id, str)
        and model_dir_name(model_id) == source_model_dir
    )

    spec_matches = (
        isinstance(spec_id, str)
        and spec_id == source_spec_id
    )

    treatment_matches = (
        treatment in {"WH", "WD"}
        and treatment == source_treatment
    )

    return {
        "model_matches": model_matches,
        "spec_matches": spec_matches,
        "treatment_matches": treatment_matches,
        "valid": (
            model_matches
            and spec_matches
            and treatment_matches
        ),
    }


def get_reported_total(data: dict):
    try:
        value = data["estimation"]["reported_total"]["most_likely_effort"]
    except (KeyError, TypeError):
        return None

    decimal_value = to_decimal(value)

    if decimal_value is None:
        return None

    return float(decimal_value)


def get_conversion_factor(data: dict):
    try:
        value = data["conversion"]["work_hours_per_workday"]
    except (KeyError, TypeError):
        return None

    decimal_value = to_decimal(value)

    if decimal_value is None:
        return None

    return float(decimal_value)


# ---------------------------------------------------------------------------
# Construção das linhas por aba
# ---------------------------------------------------------------------------

def build_results_rows(records: list[dict]) -> tuple[list, list]:
    """Retorna (headers, rows) para a aba Resultados."""
    headers = [
        "model_id", "model_used", "spec_id", "treatment",
        "metadata_model_matches",
        "metadata_spec_matches",
        "metadata_treatment_matches",
        "metadata_valid",
        "estimation_schema_valid",
        "estimation_positive_efforts",
        "estimation_total_matches_activities",
        "valid_estimation",
        "conversion_schema_valid",
        "conversion_within_bounds",
        "conversion_exceptional",
        "valid_conversion",
        "reported_total", "num_activities",
        "conversion_factor_Cim",
        "prompt_tokens", "completion_tokens", "total_tokens",
        "estimation_raw", "conversion_raw",
        "assumptions", "technical_decisions",
    ]

    rows = []

    for r in records:
        est = r.get("estimation") or {}
        usage = r.get("usage") or {}
        total = get_reported_total(r)
        c_im = get_conversion_factor(r)
        acts = est.get("activities") or []

        est_validation = validate_estimation(r)
        metadata_validation = validate_metadata(r)

        if r.get("treatment") == "WD":
            conv_validation = validate_conversion(r)
        else:
            conv_validation = None

        rows.append([
            r.get("model_id", ""),
            r.get("model_used", ""),
            r.get("spec_id", ""),
            r.get("treatment", ""),
            metadata_validation["model_matches"],
            metadata_validation["spec_matches"],
            metadata_validation["treatment_matches"],
            metadata_validation["valid"],

            est_validation["schema_valid"],
            est_validation["positive_efforts"],
            est_validation["total_matches_activities"],
            est_validation["valid"],

            conv_validation["schema_valid"] if conv_validation else "N/A",
            conv_validation["within_bounds"] if conv_validation else "N/A",
            conv_validation["exceptional"] if conv_validation else "N/A",
            conv_validation["valid"] if conv_validation else "N/A",

            total,
            len(acts),
            c_im,

            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
            usage.get("total_tokens"),

            r.get("estimation_raw", ""),
            r.get("conversion_raw", ""),

            "; ".join(est.get("assumptions") or []),
            "; ".join(est.get("technical_and_design_decisions") or []),
        ])

    return headers, rows


def build_activities_rows(records: list[dict]) -> tuple[list, list]:
    """Retorna (headers, rows) para a aba Atividades."""
    headers = [
        "model_id", "spec_id", "treatment",
        "activity_id", "activity_name", "activity_description",
        "most_likely_effort",
    ]
    rows = []
    for r in records:
        est   = r.get("estimation") or {}
        acts  = est.get("activities") or []
        for act in acts:
            rows.append([
                r.get("model_id", ""),
                r.get("spec_id", ""),
                r.get("treatment", ""),
                act.get("activity_id", ""),
                act.get("activity_name", ""),
                act.get("activity_description", ""),
                act.get("most_likely_effort"),
            ])
    return headers, rows


def build_pairs_rows(records: list[dict]) -> tuple[list, list]:
    """
    Retorna (headers, rows) para a aba Pares.

    Cada linha representa um par (WH, WD) para o mesmo (modelo × especificação).
    Calcula DC_im = D_im × C_im e L_im = ln(H_im) - ln(DC_im).
    """
    # Indexa por (model_id, spec_id, treatment)
    index: dict[tuple, dict] = {}
    for r in records:
        key = (r.get("model_id", ""), r.get("spec_id", ""), r.get("treatment", ""))
        index[key] = r

    # Coleta pares
    seen_pairs: set[tuple] = set()
    pairs = []
    for (model_id, spec_id, treatment), r in index.items():
        pair_key = (model_id, spec_id)
        if pair_key in seen_pairs:
            continue
        seen_pairs.add(pair_key)

        wh_data = index.get((model_id, spec_id, "WH"))
        wd_data = index.get((model_id, spec_id, "WD"))
        pairs.append((model_id, spec_id, wh_data, wd_data))

    headers = [
        "model_id", "spec_id",
        "wh_valid", "wd_valid",
        "H_im", "D_im", "C_im",
        "DC_im",      # D_im × C_im  (WD convertido para work-hours)
        "L_im",       # ln(H_im) - ln(DC_im)
        "pair_complete",
    ]
    rows = []
    for model_id, spec_id, wh, wd in sorted(pairs):
        wh_valid = (
            wh is not None
            and validate_metadata(wh)["valid"] is True
            and is_valid_estimation(wh)
        )

        wd_valid = (
            wd is not None
            and validate_metadata(wd)["valid"] is True
            and is_valid_estimation(wd)
            and is_valid_conversion(wd)
        )

        y_wh  = get_reported_total(wh) if wh else None
        y_wd  = get_reported_total(wd) if wd else None
        c_im  = get_conversion_factor(wd) if wd else None

        y_wdh = None
        l_im  = None
        if y_wd is not None and c_im is not None:
            y_wdh = y_wd * c_im
        if y_wh and y_wdh and y_wh > 0 and y_wdh > 0:
            l_im = math.log(y_wh) - math.log(y_wdh)

        pair_complete = wh_valid and wd_valid and l_im is not None
        rows.append([
            model_id, spec_id,
            wh_valid, wd_valid,
            y_wh, y_wd, c_im,
            y_wdh, l_im,
            pair_complete,
        ])
    return headers, rows


def build_summary_rows(pairs_headers: list, pairs_rows: list) -> tuple[list, list]:
    """Retorna (headers, rows) para a aba Sumário, agrupado por modelo."""
    idx = {h: i for i, h in enumerate(pairs_headers)}

    from collections import defaultdict
    groups: dict[str, list] = defaultdict(list)
    for row in pairs_rows:
        groups[row[idx["model_id"]]].append(row)

    headers = [
        "model_id",
        "total_pairs",
        "complete_pairs",
        "wh_valid",
        "wd_valid",
        "mean_H_im",
        "mean_D_im",
        "mean_C_im",
        "mean_DC_im",
        "mean_L_im",
        "median_L_im",
        "std_L_im",
    ]

    def safe_mean(vals):
        vals = [v for v in vals if v is not None]
        return sum(vals) / len(vals) if vals else None

    def safe_median(vals):
        vals = sorted(v for v in vals if v is not None)
        n = len(vals)
        if n == 0:
            return None
        mid = n // 2
        return vals[mid] if n % 2 else (vals[mid - 1] + vals[mid]) / 2

    def safe_std(vals):
        vals = [v for v in vals if v is not None]
        n = len(vals)
        if n < 2:
            return None
        mu = sum(vals) / n
        return math.sqrt(sum((v - mu) ** 2 for v in vals) / (n - 1))

    rows = []

    for model_id, model_rows in sorted(groups.items()):
        complete_rows = [
            r for r in model_rows
            if r[idx["pair_complete"]]
        ]

        rows.append([
            model_id,
            len(model_rows),
            len(complete_rows),
            sum(1 for r in model_rows if r[idx["wh_valid"]]),
            sum(1 for r in model_rows if r[idx["wd_valid"]]),

            safe_mean([r[idx["H_im"]] for r in complete_rows]),
            safe_mean([r[idx["D_im"]] for r in complete_rows]),
            safe_mean([r[idx["C_im"]] for r in complete_rows]),
            safe_mean([r[idx["DC_im"]] for r in complete_rows]),
            safe_mean([r[idx["L_im"]] for r in complete_rows]),
            safe_median([r[idx["L_im"]] for r in complete_rows]),
            safe_std([r[idx["L_im"]] for r in complete_rows]),
        ])

    return headers, rows


# ---------------------------------------------------------------------------
# Escrita XLSX
# ---------------------------------------------------------------------------

def write_xlsx(out_path: Path):
    try:
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill, Alignment
        from openpyxl.utils import get_column_letter
    except ImportError:
        print("openpyxl não encontrado. Instale com: pip install openpyxl")
        sys.exit(1)

    records = list(iter_results())
    if not records:
        print(f"Nenhum resultado encontrado em {RESULTS_DIR}")
        sys.exit(0)

    print(f"{len(records)} registros encontrados.")

    res_headers,  res_rows  = build_results_rows(records)
    act_headers,  act_rows  = build_activities_rows(records)
    pair_headers, pair_rows = build_pairs_rows(records)
    sum_headers,  sum_rows  = build_summary_rows(pair_headers, pair_rows)

    wb = Workbook()
    wb.remove(wb.active)  # remove aba padrão vazia

    HEADER_FILL = PatternFill("solid", fgColor="2E4057")
    HEADER_FONT = Font(color="FFFFFF", bold=True)
    ALT_FILL    = PatternFill("solid", fgColor="F0F4F8")

    def write_sheet(title: str, headers: list, rows: list):
        ws = wb.create_sheet(title=title)

        # Cabeçalho
        for col, h in enumerate(headers, start=1):
            cell = ws.cell(row=1, column=col, value=h)
            cell.fill = HEADER_FILL
            cell.font = HEADER_FONT
            cell.alignment = Alignment(horizontal="center", wrap_text=True)

        # Dados
        for row_i, row in enumerate(rows, start=2):
            fill = ALT_FILL if row_i % 2 == 0 else None
            for col, val in enumerate(row, start=1):
                cell = ws.cell(row=row_i, column=col, value=val)
                if fill:
                    cell.fill = fill
                # Textos longos: wrap
                if isinstance(val, str) and len(val) > 80:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")

        # Largura automática
        for col in range(1, len(headers) + 1):
            letter = get_column_letter(col)
            max_len = len(str(headers[col - 1]))
            for row_i in range(2, min(len(rows) + 2, 100)):
                val = ws.cell(row=row_i, column=col).value
                max_len = max(max_len, len(str(val)) if val is not None else 0)
            ws.column_dimensions[letter].width = min(max_len + 2, 60)

        ws.freeze_panes = "A2"
        return ws

    write_sheet("Resultados",  res_headers,  res_rows)
    write_sheet("Atividades",  act_headers,  act_rows)
    write_sheet("Pares",       pair_headers, pair_rows)
    write_sheet("Sumário",     sum_headers,  sum_rows)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out_path)
    print(f"XLSX salvo em: {out_path}")


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(description="Exporta resultados do experimento para XLSX")
    parser.add_argument(
        "--out", type=Path, default=DEFAULT_OUT,
        help=f"Caminho de saída (padrão: {DEFAULT_OUT.relative_to(ROOT)})"
    )
    args = parser.parse_args()
    write_xlsx(args.out)


if __name__ == "__main__":
    main()
