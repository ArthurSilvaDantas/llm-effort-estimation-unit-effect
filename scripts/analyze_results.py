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
from contextlib import contextmanager

import matplotlib as mpl
from matplotlib import ticker
from matplotlib.figure import Figure
import seaborn as sns
import yaml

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

# region Scatter plots

SCATTER_STYLE_RC = {
    "figure.facecolor": "white",
    "axes.facecolor": "white",
    "axes.grid": False,
    "axes.edgecolor": "#555555",
    "axes.linewidth": 0.65,
    "axes.labelcolor": "#242424",
    "xtick.color": "#414141",
    "ytick.color": "#414141",
    "xtick.labelcolor": "#414141",
    "ytick.labelcolor": "#414141",
    "xtick.major.size": 3,
    "ytick.major.size": 3,
    "xtick.major.width": 0.65,
    "ytick.major.width": 0.65,
    "xtick.minor.visible": False,
    "ytick.minor.visible": False,
}
SCATTER_FONT_RC = {
    "font.family": "STIXGeneral",
    "mathtext.fontset": "stix",
    "font.size": 10,
    "axes.labelsize": 10,
    "xtick.labelsize": 10,
    "ytick.labelsize": 10,
}
SCATTER_PANEL_SIZE = 4.2      # inches, for each individual figure
SCATTER_GRID_SHAPE = (2, 5)   # rows, columns of the combined figure
# The combined figure is sized to span both columns of a two-column paper
# (about 7 in of text width), so its type and marks are scaled for print.
SCATTER_COMBINED_SIZE = (7.0, 3.2)   # inches
SCATTER_PANEL_STYLES = {
    # None keeps the value set by SCATTER_STYLE_RC and SCATTER_FONT_RC.
    "individual": {
        "title_size": 13, "title_pad": 9, "count_size": None, "tick_label_size": None,
        "tick_length": None, "tick_pad": None, "line_width": None, "marker_size": 22,
        "diagonal_width": 0.9, "diagonal_dashes": (4, 3),
        "axis_labels": True, "max_ticks": 6, "min_tick_gap": None,
    },
    "combined": {
        "title_size": 7, "title_pad": 3.5, "count_size": 6.5, "tick_label_size": 6.5,
        "tick_length": 2, "tick_pad": 2, "line_width": 0.5, "marker_size": 5,
        "diagonal_width": 0.6, "diagonal_dashes": (3, 2),
        "axis_labels": False, "max_ticks": 5, "min_tick_gap": 0.2,
        "shared_label_size": 8,
    },
}
SCATTER_LIMIT_PADDING = 1.1   # multiplicative padding around the observed range
SCATTER_TICK_MANTISSAS = ((1, 2, 4, 6), (1, 2, 5), (1, 3), (1,))


@contextmanager
def scatter_style():
    """Apply the scatter-plot style only while these figures are built and saved."""
    with sns.axes_style("ticks", rc=SCATTER_STYLE_RC), mpl.rc_context(SCATTER_FONT_RC):
        yield


def load_model_names() -> dict[str, str]:
    """Map each model_id to the readable name recorded in config/models.yaml."""
    config = yaml.safe_load((ROOT / "config" / "models.yaml").read_text(encoding="utf-8"))
    return {model["id"]: model.get("name") or model["id"] for model in config["models"]}


def round_to_half_decade_unit(value: float, direction: str) -> float:
    """Round outward to a multiple of half the value's leading decade unit."""
    step = 10 ** np.floor(np.log10(value)) / 2
    rounded = np.floor(value / step) * step if direction == "down" else np.ceil(value / step) * step
    return float(rounded)


def scatter_axis_config(
    model_pairs: pd.DataFrame, max_ticks: int, min_tick_gap: float | None = None,
) -> dict:
    """Choose one set of limits and ticks, shared by both axes, for a model.

    min_tick_gap is the smallest distance between neighboring ticks, as a share
    of the axis length on the log scale; small panels use it to keep tick
    labels from touching.
    """
    values = model_pairs[["DC_im", "H_im"]].to_numpy(dtype=float)
    lower = round_to_half_decade_unit(values.min() / SCATTER_LIMIT_PADDING, "down")
    upper = round_to_half_decade_unit(values.max() * SCATTER_LIMIT_PADDING, "up")

    ticks: list[float] = []
    exponents = range(int(np.floor(np.log10(lower))), int(np.ceil(np.log10(upper))) + 1)
    for mantissas in SCATTER_TICK_MANTISSAS:
        ticks = [
            float(m * 10 ** e) for e in exponents for m in mantissas
            if lower <= m * 10 ** e <= upper
        ]
        gaps = np.diff(np.log10(ticks)) / np.log10(upper / lower)
        spaced = min_tick_gap is None or len(ticks) < 2 or gaps.min() >= min_tick_gap
        if len(ticks) <= max_ticks and spaced:
            break

    if values.min() < lower or values.max() > upper:
        raise ValueError("Scatter limits would cut observed points.")
    return {"limits": (lower, upper), "ticks": ticks}


def draw_scatter_panel(
    ax,
    model_pairs: pd.DataFrame,
    model_name: str,
    axis_config: dict,
    panel_style: dict = SCATTER_PANEL_STYLES["individual"],
) -> None:
    """Draw one model's H_im versus DC_im scatter plot on the given Axes.

    panel_style only scales type and marks; data, limits and colors are fixed.
    """
    lower, upper = axis_config["limits"]
    ticks = axis_config["ticks"]

    # Each point is one valid pair, plotted at its exact coordinates.
    ax.plot(
        [lower, upper], [lower, upper],
        color="#777777", linewidth=panel_style["diagonal_width"],
        linestyle=(0, panel_style["diagonal_dashes"]), zorder=1,
    )
    ax.scatter(
        model_pairs["DC_im"].to_numpy(dtype=float),
        model_pairs["H_im"].to_numpy(dtype=float),
        marker="o", s=panel_style["marker_size"], color="#203854", alpha=0.83,
        linewidths=0, zorder=2,
    )

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(lower, upper)
    ax.set_ylim(lower, upper)
    ax.set_box_aspect(1)
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_locator(ticker.FixedLocator(ticks))
        axis.set_major_formatter(ticker.FuncFormatter(lambda value, _: f"{value:g}"))
        axis.set_minor_locator(ticker.NullLocator())
    if panel_style["tick_length"] is not None:
        # Rescale the rc-defined ticks and spines for smaller panels.
        ax.tick_params(
            which="major", length=panel_style["tick_length"], pad=panel_style["tick_pad"],
            width=panel_style["line_width"], labelsize=panel_style["tick_label_size"],
        )
        for spine in ax.spines.values():
            spine.set_linewidth(panel_style["line_width"])
    sns.despine(ax=ax)

    count_font = {}
    if panel_style["count_size"] is not None:
        count_font["fontsize"] = panel_style["count_size"]
    ax.text(
        0.025, 0.95, f"{len(model_pairs)} valid pairs", transform=ax.transAxes,
        ha="left", va="top", color="#555555", **count_font,
    )
    ax.set_title(
        model_name, loc="left", fontsize=panel_style["title_size"],
        fontweight="bold", pad=panel_style["title_pad"],
    )
    if panel_style["axis_labels"]:
        ax.set_xlabel("Workdays converted to work-hours")
        ax.set_ylabel("Work-hours")


def write_scatter_plots(pairs: pd.DataFrame, out_dir: Path, combined_stem: Path) -> dict:
    """Save one scatter plot per model and a combined two-row figure of all models.

    Both outputs draw each model with draw_scatter_panel on the same data and
    limits. The combined figure is scaled for the two-column width of a paper:
    smaller type, fewer ticks and one shared pair of axis labels.
    Returns the Axes drawn for each model so the two outputs can be compared.
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    names = load_model_names()
    models = [(model_id, group) for model_id, group in pairs.groupby("model_id", sort=True)]
    styles = SCATTER_PANEL_STYLES
    configs = {
        kind: {
            model_id: scatter_axis_config(
                group, styles[kind]["max_ticks"], styles[kind]["min_tick_gap"],
            )
            for model_id, group in models
        }
        for kind in styles
    }

    rows, columns = SCATTER_GRID_SHAPE
    if len(models) > rows * columns:
        raise ValueError("More models than panels in the combined scatter figure.")

    drawn = {}
    with scatter_style():
        for model_id, group in models:
            fig = Figure(figsize=(SCATTER_PANEL_SIZE, SCATTER_PANEL_SIZE), layout="constrained")
            ax = fig.subplots()
            draw_scatter_panel(
                ax, group, names.get(model_id, model_id), configs["individual"][model_id],
                styles["individual"],
            )
            # Figure file names that are portable across operating systems.
            filename = model_dir_name(model_id)
            fig.savefig(out_dir / f"{filename}.png", dpi=300)
            fig.savefig(out_dir / f"{filename}.pdf")
            drawn[model_id] = {"individual": ax}

        combined = styles["combined"]
        fig = Figure(figsize=SCATTER_COMBINED_SIZE, layout="constrained")
        # The right margin leaves room for left-aligned titles wider than their panel.
        fig.get_layout_engine().set(
            w_pad=0.02, h_pad=0.03, wspace=0.05, hspace=0.06, rect=(0, 0, 0.985, 1),
        )
        axes = fig.subplots(rows, columns, squeeze=False).ravel()
        for ax, (model_id, group) in zip(axes, models):
            draw_scatter_panel(
                ax, group, names.get(model_id, model_id), configs["combined"][model_id],
                combined,
            )
            drawn[model_id]["combined"] = ax
        for ax in axes[len(models):]:
            ax.set_visible(False)
        fig.supxlabel(
            "Workdays converted to work-hours",
            fontsize=combined["shared_label_size"], color="#242424",
        )
        fig.supylabel("Work-hours", fontsize=combined["shared_label_size"], color="#242424")
        fig.savefig(combined_stem.with_suffix(".png"), dpi=300)
        fig.savefig(combined_stem.with_suffix(".pdf"))

    return drawn

# endregion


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


RATIO_FIGURE_SIZE = (3.33, 2.9)  # inches; one ACM column (241 pt), printed at 1:1
RATIO_X_LIMITS = (0.3, 1.05)
RATIO_X_TICKS = (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0)


def write_ratio_plot(effects: pd.DataFrame, out_dir: Path) -> None:
    """Plot each model's geometric mean ratio R with its two-sided confidence interval.

    Uses the same visual style as the scatter plots. Models are sorted by R, each
    interval is labeled with the percentage difference it represents, and a dashed
    line marks R = 1 (no difference).
    """
    out_dir.mkdir(parents=True, exist_ok=True)
    names = load_model_names()

    # Sorting affects display only; preserve the effect table's original order.
    ordered = effects.sort_values(["R", "model_id"])
    if ordered["R_ci_lower"].min() <= RATIO_X_LIMITS[0] or ordered["R_ci_upper"].max() >= RATIO_X_LIMITS[1]:
        raise ValueError("Ratio plot limits would cut a confidence interval.")
    positions = np.arange(len(ordered))
    labels = [
        f"{names.get(row.model_id, row.model_id)} (n = {row.n_pairs})"
        for row in ordered.itertuples(index=False)
    ]

    with scatter_style():
        fig = Figure(figsize=RATIO_FIGURE_SIZE, layout="constrained")
        ax = fig.subplots()

        ax.axvline(1, color="#777777", linewidth=0.8, linestyle=(0, (4, 3)), zorder=1)
        ax.hlines(
            positions, ordered["R_ci_lower"], ordered["R_ci_upper"],
            color="#203854", linewidth=1.0, alpha=0.83, zorder=2,
        )
        ax.scatter(
            ordered["R"], positions, marker="o", s=16, color="#203854",
            linewidths=0, zorder=3,
        )

        # Readers see the percentage directly, to the left of each interval.
        for position, row in zip(positions, ordered.itertuples(index=False)):
            sign = "\u2212" if row.R < 1 else "+"
            ax.annotate(
                f"{sign}{row.percent_difference:.0f}%", (row.R_ci_lower, position),
                xytext=(-4, 0), textcoords="offset points",
                ha="right", va="center", fontsize=6.5, color="#555555",
            )

        ax.set_yticks(positions, labels=labels)
        ax.invert_yaxis()
        ax.set_ylim(len(ordered) - 0.4, -0.6)
        ax.set_xlim(*RATIO_X_LIMITS)
        ax.xaxis.set_major_locator(ticker.FixedLocator(RATIO_X_TICKS))
        ax.xaxis.set_major_formatter(ticker.FuncFormatter(lambda value, _: f"{value:.1f}"))
        ax.tick_params(axis="both", which="major", labelsize=7, width=0.5, pad=2)
        ax.tick_params(axis="x", length=2)
        ax.tick_params(axis="y", length=0)
        for spine in ax.spines.values():
            spine.set_linewidth(0.5)
        sns.despine(ax=ax)
        # The caption explains the ratio's terms, the reference line and the intervals.
        ax.set_xlabel("Geometric mean ratio ($R$)", fontsize=7.5)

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

    write_scatter_plots(pairs, FIGURES_DIR / "scatter", FIGURES_DIR / "scatter_by_model")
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
