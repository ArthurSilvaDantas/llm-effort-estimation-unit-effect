"""
Statistical analysis of the results (scripts/analyze_results.py)

Reads the JSON records in experiment/results/ and reuses the validation and
pairing logic from export_results_xlsx.py. Selects the valid pairs of every
model with results and applies Shapiro-Wilk and the one-tailed (left) paired
t-test per model. Also computes Cohen's d_z, R and the percentage difference,
with pointwise two-sided 95% confidence intervals for R.

Writes to analysis/outputs/:
  - valid_pairs.csv : valid pairs of every model with results
  - normality.csv : normality assessment per model
  - hypothesis_tests.csv : paired t-test per model
  - effects.csv : effect size and percentage difference per model
  - figures/scatter/ : H_im × DC_im comparison (PNG and PDF)
  - figures/distribution/ : distribution of L_im (PNG and PDF)
  - figures/ratio_by_model.png and .pdf : descriptive comparison of R

Usage:
    python scripts/analyze_results.py
"""

from pathlib import Path

import pandas as pd
from scipy import stats
import numpy as np
from matplotlib.figure import Figure

from export_results_xlsx import iter_results, build_pairs_rows
from model_paths import model_dir_name


ROOT        = Path(__file__).resolve().parent.parent
OUTPUT_DIR  = ROOT / "analysis" / "outputs"
FIGURES_DIR = OUTPUT_DIR / "figures"
ALPHA = 0.05
R_CONFIDENCE_LEVEL = 0.95

# ---------------------------------------------------------------------------
# Reading and selecting pairs
# ---------------------------------------------------------------------------

def load_valid_pairs() -> pd.DataFrame:
    """Return valid pairs for all models with results."""
    headers, rows = build_pairs_rows(list(iter_results()))
    pairs = pd.DataFrame(rows, columns=headers)

    valid = pairs["pair_complete"].eq(True)

    return pairs.loc[valid].copy()

# ---------------------------------------------------------------------------
# Normality assessment
# ---------------------------------------------------------------------------

def build_normality_summary(pairs: pd.DataFrame) -> pd.DataFrame:
    """Apply Shapiro-Wilk to the within-pair differences, separately per model."""
    rows = []
    for model_id, model_pairs in pairs.groupby("model_id", sort=True):
        differences = model_pairs["L_im"].to_numpy(dtype=float)

        if len(differences) < 3:
            raise ValueError(f"{model_id}: Shapiro-Wilk requires at least 3 pairs.")
        if model_pairs["L_im"].nunique() < 2:
            raise ValueError(f"{model_id}: constant L_im; normality cannot be assessed.")

        # L_im is already the difference between the log estimates.
        result = stats.shapiro(differences, nan_policy="raise")
        rows.append({
            "model_id": model_id,
            "n_pairs": len(differences),
            "shapiro_W": float(result.statistic),
            "shapiro_p": float(result.pvalue),
            "normality_rejected": bool(result.pvalue < ALPHA),
        })

    return pd.DataFrame(rows)

# ---------------------------------------------------------------------------
# Hypothesis testing
# ---------------------------------------------------------------------------

def build_hypothesis_summary(pairs: pd.DataFrame) -> pd.DataFrame:
    """Apply the one-tailed (left) paired t-test to the log estimates."""
    rows = []
    for model_id, model_pairs in pairs.groupby("model_id", sort=True):
        # Both columns keep the same specification order.
        log_wh = np.log(model_pairs["H_im"].to_numpy(dtype=float))
        log_wdh = np.log(model_pairs["DC_im"].to_numpy(dtype=float))
        differences = log_wh - log_wdh
        n_pairs = len(differences)

        if n_pairs < 2:
            raise ValueError(f"{model_id}: the t-test requires at least 2 pairs.")

        mean_l = float(np.mean(differences))
        sd_l = float(np.std(differences, ddof=1))
        if sd_l == 0:
            raise ValueError(f"{model_id}: differences have no variability.")

        # H0: mean of L >= 0; H1: mean of L < 0.
        result = stats.ttest_rel(
            log_wh, log_wdh, alternative="less", nan_policy="raise"
        )
        rows.append({
            "model_id": model_id,
            "n_pairs": n_pairs,
            "mean_L": mean_l,
            "sd_L": sd_l,
            "t_statistic": float(result.statistic),
            "df": int(result.df),
            "t_p": float(result.pvalue),
            "reject_H0": bool(result.pvalue < ALPHA),
        })

    return pd.DataFrame(rows)

# ---------------------------------------------------------------------------
# Effect size and percentage difference
# ---------------------------------------------------------------------------

def classify_effect_size(dz: float) -> str:
    """Classify |d_z| using the Cohen reference points set in the protocol."""
    magnitude = abs(dz)
    if magnitude < 0.2:
        return "below 0.2"
    if magnitude < 0.5:
        return "small"
    if magnitude < 0.8:
        return "medium"
    return "large"


# region Confidence intervals for the geometric mean ratio

def ratio_confidence_interval(
    mean_l: float,
    sd_l: float,
    n_pairs: int,
    confidence_level: float = R_CONFIDENCE_LEVEL,
) -> tuple[float, float]:
    """Exponentiate a two-sided Student t interval for the mean log difference.

    R estimates exp(mu_L), not the arithmetic mean of individual ratios.
    Use each model's valid-pair count and sample SD (ddof=1). Compute this
    interval separately from the existing one-sided hypothesis test.
    """
    if not np.isfinite(n_pairs) or n_pairs < 2 or n_pairs != int(n_pairs):
        raise ValueError("R confidence intervals require at least two paired observations.")
    if not np.isfinite([mean_l, sd_l]).all() or sd_l <= 0:
        raise ValueError("The mean must be finite and the sample SD finite and positive.")
    if not np.isfinite(confidence_level) or not 0 < confidence_level < 1:
        raise ValueError("The confidence level must be strictly between zero and one.")

    standard_error = sd_l / np.sqrt(n_pairs)
    critical_value = stats.t.ppf((1 + confidence_level) / 2, df=n_pairs - 1)
    half_width = critical_value * standard_error
    lower, upper = np.exp([mean_l - half_width, mean_l + half_width])
    if not np.isfinite([lower, upper]).all() or lower <= 0:
        raise ValueError("R confidence limits must be finite and strictly positive.")
    return float(lower), float(upper)

# endregion


def build_effect_summary(hypotheses: pd.DataFrame) -> pd.DataFrame:
    """Retain existing effect estimates and append a two-sided interval for R."""
    rows = []
    for row in hypotheses.itertuples(index=False):
        dz = row.mean_L / row.sd_L
        ratio = float(np.exp(row.mean_L))
        lower, upper = ratio_confidence_interval(row.mean_L, row.sd_L, row.n_pairs)

        # R is the antilog of the mean of L, as defined in the protocol.
        if ratio < 1:
            direction = "lower"
            percent_difference = (1 - ratio) * 100
        elif ratio > 1:
            direction = "higher"
            percent_difference = (ratio - 1) * 100
        else:
            direction = "no difference"
            percent_difference = 0.0

        rows.append({
            "model_id": row.model_id,
            "n_pairs": row.n_pairs,
            "cohen_dz": dz,
            "effect_magnitude": classify_effect_size(dz),
            "R": ratio,
            "percent_difference": percent_difference,
            "wh_direction": direction,
            "R_confidence_level": R_CONFIDENCE_LEVEL,
            "R_ci_lower": lower,
            "R_ci_upper": upper,
        })

    return pd.DataFrame(rows)

# ---------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------

def write_scatter_plots(pairs: pd.DataFrame, out_dir: Path) -> None:
    """Plot H_im × DC_im on logarithmic scales, per model."""
    out_dir.mkdir(parents=True, exist_ok=True)

    # Same limits on both axes and across all models.
    values = pairs[["H_im", "DC_im"]].to_numpy(dtype=float)
    lower = float(values.min()) / 1.2
    upper = float(values.max()) * 1.2

    for model_id, model_pairs in pairs.groupby("model_id", sort=True):
        fig = Figure(figsize=(6.4, 6.4), layout="constrained")
        ax = fig.subplots()
        ax.scatter(
            model_pairs["DC_im"], model_pairs["H_im"],
            s=30, alpha=0.7, color="#2864A6", edgecolors="none",
        )
        ax.plot(
            [lower, upper], [lower, upper],
            color="#555555", linestyle="--", linewidth=1.2,
            label="Equal estimates",
        )

        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(lower, upper)
        ax.set_ylim(lower, upper)
        ax.set_aspect("equal", adjustable="box")
        ax.set_xlabel(r"Workdays converted to work-hours ($D_{im}C_{im}$)")
        ax.set_ylabel(r"Work-hours ($H_{im}$)")
        ax.set_title(f"{model_id}\n{len(model_pairs)} valid pairs", fontsize=11)
        ax.set_axisbelow(True)
        ax.grid(True, which="major", alpha=0.2)
        ax.legend(loc="upper left", frameon=False)

        # Figure file names that are portable across operating systems.
        filename = model_dir_name(model_id)
        fig.savefig(out_dir / f"{filename}.png", dpi=300)
        fig.savefig(out_dir / f"{filename}.pdf")



def write_distribution_plots(pairs: pd.DataFrame, out_dir: Path) -> None:
    """Plot histograms of L_im per model, with zero as the reference."""
    out_dir.mkdir(parents=True, exist_ok=True)

    # Shared bins from the Freedman-Diaconis rule.
    values = pairs["L_im"].to_numpy(dtype=float)
    bin_edges = np.histogram_bin_edges(values, bins="fd")
    lower = min(float(bin_edges[0]), 0.0)
    upper = max(float(bin_edges[-1]), 0.0)
    margin = (upper - lower) * 0.05

    groups = list(pairs.groupby("model_id", sort=True))
    max_density = max(
        float(np.histogram(group["L_im"], bins=bin_edges, density=True)[0].max())
        for _, group in groups
    )

    for model_id, model_pairs in groups:
        fig = Figure(figsize=(7, 4.8), layout="constrained")
        ax = fig.subplots()
        ax.hist(
            model_pairs["L_im"], bins=bin_edges, density=True,
            color="#2864A6", alpha=0.75, edgecolor="white", linewidth=0.8,
        )
        ax.axvline(
            0, color="#555555", linestyle="--", linewidth=1.2,
            label=r"$L_{im} = 0$ (equal estimates)",
        )

        # Same scales across all models; L_im is already on the log scale.
        ax.set_xlim(lower - margin, upper + margin)
        ax.set_ylim(0, max_density * 1.2)
        ax.set_xlabel(r"$L_{im} = \ln(H_{im}) - \ln(D_{im}C_{im})$")
        ax.set_ylabel("Density")
        ax.set_title(f"{model_id}\n{len(model_pairs)} valid pairs", fontsize=11)
        ax.set_axisbelow(True)
        ax.grid(True, axis="y", alpha=0.2)
        ax.legend(loc="upper right", frameon=False, fontsize=9)

        filename = model_dir_name(model_id)
        fig.savefig(out_dir / f"{filename}.png", dpi=300)
        fig.savefig(out_dir / f"{filename}.pdf")


def write_ratio_plot(effects: pd.DataFrame, out_dir: Path) -> None:
    """Plot geometric mean ratios with pointwise two-sided confidence intervals."""
    out_dir.mkdir(parents=True, exist_ok=True)

    # Sorting affects display only; preserve the effect table's original order.
    ordered = effects.sort_values(["R", "model_id"])
    positions = np.arange(len(ordered))
    labels = [
        f"{row.model_id} (n={row.n_pairs})"
        for row in ordered.itertuples(index=False)
    ]

    fig = Figure(figsize=(11, 6), layout="constrained")
    ax = fig.subplots()
    errors = np.vstack([
        ordered["R"] - ordered["R_ci_lower"],
        ordered["R_ci_upper"] - ordered["R"],
    ])
    ax.errorbar(
        ordered["R"], positions, xerr=errors, fmt="o", markersize=6,
        color="#2864A6", ecolor="#2864A6", capsize=3, linewidth=1.2,
        label=f"{R_CONFIDENCE_LEVEL:.0%} CI", zorder=3,
    )
    ax.axvline(
        1, color="#555555", linestyle="--", linewidth=1.2, label=r"$R_m = 1$",
    )

    for position, row in zip(positions, ordered.itertuples(index=False)):
        ax.annotate(
            f"{row.R:.3f}", (row.R_ci_upper, position), xytext=(7, 0),
            textcoords="offset points", va="center", fontsize=9,
        )

    ax.set_yticks(positions, labels=labels, fontsize=9)
    ax.invert_yaxis()
    ax.set_xlim(0, max(1.0, float(ordered["R_ci_upper"].max())) * 1.15)
    ax.set_xlabel(r"$R_m = \exp(\bar{L}_m)$")
    ax.set_title("Geometric mean ratio by model", fontsize=12)
    ax.set_axisbelow(True)
    ax.grid(True, axis="x", alpha=0.2)
    ax.legend(loc="upper right", frameon=False)

    fig.savefig(out_dir / "ratio_by_model.png", dpi=300)
    fig.savefig(out_dir / "ratio_by_model.pdf")

# ---------------------------------------------------------------------------
# CSV writing
# ---------------------------------------------------------------------------

def write_valid_pairs(pairs: pd.DataFrame, out_path: Path) -> None:
    """Save the selected pairs to CSV, without explicit rounding."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    pairs.to_csv(out_path, index=False)


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main() -> None:
    pairs = load_valid_pairs()
    normality = build_normality_summary(pairs)
    hypotheses = build_hypothesis_summary(pairs)
    effects = build_effect_summary(hypotheses)

    out_path = OUTPUT_DIR / "valid_pairs.csv"
    write_valid_pairs(pairs, out_path)

    normality_path = OUTPUT_DIR / "normality.csv"
    normality.to_csv(normality_path, index=False)

    hypotheses_path = OUTPUT_DIR / "hypothesis_tests.csv"
    hypotheses.to_csv(hypotheses_path, index=False)

    effects_path = OUTPUT_DIR / "effects.csv"
    effects.to_csv(effects_path, index=False)

    write_scatter_plots(pairs, FIGURES_DIR / "scatter")
    print(f"Scatter plots saved to: {FIGURES_DIR / 'scatter'}")
    write_distribution_plots(pairs, FIGURES_DIR / "distribution")
    print(f"Distributions saved to: {FIGURES_DIR / 'distribution'}")
    write_ratio_plot(effects, FIGURES_DIR)
    print(f"R comparison saved to: {FIGURES_DIR / 'ratio_by_model.png'}")

    print(effects.to_string(index=False, float_format=lambda value: f"{value:.6g}"))
    print(f"\nTotal: {len(pairs)} valid pairs.")
    print(f"CSV saved to: {out_path}")
    print(f"Normality saved to: {normality_path}")
    print(f"t-test saved to: {hypotheses_path}")
    print(f"Effects saved to: {effects_path}")


if __name__ == "__main__":
    main()
