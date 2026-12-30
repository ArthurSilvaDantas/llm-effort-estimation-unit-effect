# Investigating the Unit Effect in LLM-Based Software Effort Estimation

Reinaldo Andrade Hashioka, Arthur Silva Dantas, and Patricia Gomes Fernandes Matsubara<br>
Faculty of Computing, Federal University of Mato Grosso do Sul (UFMS), Campo Grande, Brazil

This replication package contains the [software specifications](data/specifications/), [prompts and response schemas](prompts/), [model responses](experiment/results/), and [analysis scripts](#reproduce-the-analysis) used in the study.

## Research question

> **RQ1** For each model, does requesting effort estimates in work-hours produce proportionally lower total estimates than requesting them in workdays?

We tested whether the unit effect observed among software professionals in [Jørgensen’s first experiment](https://doi.org/10.1016/j.jss.2016.03.048) extends to large language models (LLMs). Following [Gómez et al. (2014)](https://doi.org/10.1016/j.infsof.2014.04.004), we classify our controlled experiment as an operational replication.

## Reproduce the analysis

The analysis uses the saved responses and requires no API key or new model calls. From the repository root, install the analysis dependencies in a Python environment.

```bash
python -m pip install -r requirements-analysis.txt
```

Before regenerating the outputs, you can verify the [five reports](#sample-summaries-and-validity-checks) against the saved data without rewriting them.

```bash
python scripts/analyze_diagnostics.py --check
```

Run [`reproduce.py`](reproduce.py) to reproduce the full analysis. This **overwrites the generated results and figures** in [`analysis/outputs/`](analysis/outputs/).

```bash
python reproduce.py
```

1. [`analyze_results.py`](scripts/analyze_results.py) identifies the [valid pairs](analysis/outputs/valid_pairs.csv), runs the [normality tests](analysis/outputs/normality.csv) and [paired tests](analysis/outputs/hypothesis_tests.csv), and produces the [effect estimates](analysis/outputs/effects.csv) and figures.
2. [`analyze_diagnostics.py`](scripts/analyze_diagnostics.py) generates the sample summaries and validity checks.

## Experimental design

We used all 88 specifications from the replication package of [Çalıklı and Alhamed (2025)](https://doi.org/10.1145/3715771). Each contains a project description and eight user stories from the [TAWOS dataset](https://doi.org/10.1145/3524842.3528029). Spring XD contributed 72 specifications, Hyperledger Fabric 14, and Mule two.

For each specification, we asked the same model for two estimates in separate conversations. The prompts differed only in the requested unit. We [randomized the order](experiment/randomization.json) separately for each model, assigning work-hours first for 44 specifications and workdays first for the other 44.

The [estimation prompt](prompts/estimation_template.txt) asked the model to act as the sole developer and use a Work Breakdown Structure (WBS) to estimate the effort for each activity and the total for all eight stories. After the workday estimate, we asked [how many work-hours the model counted per workday](prompts/conversion_template.txt) in the same conversation.

### Models

We consulted OpenRouter’s monthly usage ranking on August 22, 2026, to identify widely used models. We selected one general-purpose, instruction-following model per family. During collection, we used a fixed inference provider for each model, disabled external tools, and requested a temperature of zero.

| Model | Family | Inference provider |
|---|---|---|
| DeepSeek V4 Flash 0423 | DeepSeek V4 | Baidu |
| Gemini 3.6 Flash | Gemini | Google |
| GLM 5.2 | GLM | Z.AI |
| GPT-5.6 Luna | GPT-5.6 | OpenAI |
| Hy3 | Hunyuan | Tencent |
| Kimi K3 | Kimi | Moonshot AI |
| MiMo-V2.5 | MiMo | Xiaomi |
| MiniMax M3 | MiniMax M | MiniMax |
| Nemotron 3 Ultra (free) | Nemotron | NVIDIA |
| Step 3.7 Flash | Step | StepFun |

### Data preparation and statistical analysis

We paired estimates by model and specification. We retained a pair only if both estimates and the follow-up response passed all applicable checks.

- The model, specification, and requested unit in each record matched its file path.
- Each reply matched its JSON schema for [estimation](prompts/estimation_schema.json) or [conversion](prompts/conversion_schema.json) after the script removed any surrounding Markdown code fences.
- Each estimate listed at least one activity. All effort values were positive and finite, and the activity estimates summed exactly to the reported total in decimal arithmetic.
- The reported workday length was positive and at most 24 hours. We flagged and retained values above 12 hours within this range.

For each pair, we compared the work-hour estimate *H* with the workday estimate *D* multiplied by the reported hours per workday *C*. The log ratio was *L* = ln(*H* / (*D* × *C*)).

For each model, we assessed the normality of the log ratios with the Shapiro–Wilk test. We used a one-sided paired *t*-test on the log-transformed estimates to determine whether the mean log ratio was below zero (α = 0.05).

## Main results

We retained **767 of 880 planned pairs**. For all ten models, the geometric mean was lower when we requested work-hours. The reduction ranged from **15.8% to 49.3%**.

The ratio of geometric means (*R*) and the percentage reduction both use converted workday estimates as the reference. We report two-sided 95% confidence intervals for *R*, Cohen’s *d*<sub>z</sub>, and one-sided *p*-values.

| Model | Valid pairs | *R* [95% CI] | Reduction | *d*<sub>z</sub> | *p* |
|---|---:|---:|---:|---:|---:|
| Step 3.7 Flash | 84 | 0.507 [0.466, 0.553] | 49.3% | −1.72 | 5.07 × 10<sup>−27</sup> |
| GLM 5.2 | 86 | 0.604 [0.568, 0.641] | 39.6% | −1.80 | 6.71 × 10<sup>−29</sup> |
| DeepSeek V4 Flash 0423 | 85 | 0.646 [0.593, 0.703] | 35.4% | −1.11 | 9.25 × 10<sup>−17</sup> |
| Hy3 | 88 | 0.702 [0.653, 0.754] | 29.8% | −1.04 | 5.55 × 10<sup>−16</sup> |
| GPT-5.6 Luna | 83 | 0.719 [0.676, 0.765] | 28.1% | −1.16 | 2.65 × 10<sup>−17</sup> |
| Nemotron 3 Ultra (free) | 66 | 0.724 [0.654, 0.800] | 27.6% | −0.79 | 8.93 × 10<sup>−9</sup> |
| MiniMax M3 | 43 | 0.748 [0.666, 0.839] | 25.2% | −0.77 | 4.10 × 10<sup>−6</sup> |
| MiMo-V2.5 | 71 | 0.749 [0.662, 0.849] | 25.1% | −0.55 | 8.31 × 10<sup>−6</sup> |
| Gemini 3.6 Flash | 82 | 0.822 [0.780, 0.867] | 17.8% | −0.82 | 5.69 × 10<sup>−11</sup> |
| Kimi K3 | 79 | 0.842 [0.787, 0.901] | 15.8% | −0.57 | 1.22 × 10<sup>−6</sup> |

[Paired estimates by model](analysis/outputs/figures/scatter_by_model.pdf) · [Geometric mean ratios and 95% confidence intervals](analysis/outputs/figures/ratio_by_model.pdf)

## Sample summaries and validity checks

The reports below support the *Results* and *Threats to Validity* sections. We conducted the additional checks after data collection and kept the primary sample unchanged.

| Report | What it documents |
|---|---|
| [sample.json](analysis/outputs/diagnostics/sample.json) | Mean effort in each unit, reported workday lengths, exclusions by project, condition and reason, and the user story shared by two specifications. |
| [by_model.csv](analysis/outputs/diagnostics/by_model.csv) | Counts of lower, equal, and higher work-hour estimates, sensitivity to exclusions and treatment order, results for Hyperledger Fabric, Bonferroni-adjusted *p*-values, and the Wilcoxon signed-rank test for Step 3.7 Flash. |
| [order_exceptions.csv](analysis/outputs/diagnostics/order_exceptions.csv) | The 19 pairs whose saved reply timestamps indicated the reverse of the planned order. |
| [parsing_recovery.csv](analysis/outputs/diagnostics/parsing_recovery.csv) | Seven MiniMax M3 parsing failures and the two replacement replies included only in the analysis based on reported totals. |
| [pilot_comparison.csv](analysis/outputs/diagnostics/pilot_comparison.csv) | Hy3’s [pilot estimates](pilot/results/pilot_results.json) and main experiment estimates for the same three specifications in both units. |

To assess how exclusions affected our findings, we repeated the comparison using the sum of the activity estimates when both breakdowns were complete. In a separate check, we used the reported totals even when individual activity estimates were missing. Both checks required positive effort values and a valid conversion factor. Under both rules, the geometric mean remained lower in work-hours for all ten models.
