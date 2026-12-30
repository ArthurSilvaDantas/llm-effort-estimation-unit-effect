# Unit Effect on LLM-Generated Software Effort Estimates

A controlled experiment investigating whether the effort unit requested in the
prompt (**work-hours** vs. **workdays**) affects the magnitude of software
development effort estimates produced by general-purpose large language models
(LLMs).

This repository is the replication package for the study. It contains the
experimental materials, the collection code, every raw model response, and the
analysis pipeline that regenerates all reported tables and figures.

<!-- TODO: add the pre-registered protocol to docs/protocol.pdf (or replace with an OSF/Zenodo link). -->
The pre-registered study protocol (constructs, prompts, JSON schemas,
validation criteria and analysis plan) is available at
[`docs/protocol.pdf`](docs/protocol.pdf).

## Contents

- [Research question](#research-question)
- [Experimental design](#experimental-design)
- [Models](#models)
- [Main results](#main-results)
- [Reproduce the analysis](#reproduce-the-analysis)
- [Repository layout](#repository-layout)
- [Data dictionary](#data-dictionary)
- [Sample summaries and validity checks](#sample-summaries-and-validity-checks)
- [Replicate the data collection](#replicate-the-data-collection)
- [Data validation](#data-validation)
- [Third-party data](#third-party-data)
- [License](#license)
- [How to cite](#how-to-cite)

## Research question

> **RQ1**: For each model, does requesting effort estimates in work-hours
> produce proportionally lower total estimates than requesting them in
> workdays?

The study is an operational replication (Gómez et al., 2014) of Experiment 1 by
Jørgensen (2016), who found that software professionals gave lower estimates
when asked to use work-hours rather than workdays for the same projects. This
phenomenon is known as the *unit effect*. Here the human participants are
replaced by LLMs.

## Experimental design

- **Factor**: requested effort unit, with two treatments: *T*<sub>WH</sub>,
  which requests estimates in work-hours, and *T*<sub>WD</sub>, which requests
  estimates in workdays.
- **Design**: paired, one factor, two treatments. Each specification receives
  both treatments, each in an independent conversation context. Treatment
  order is counterbalanced per model (44 specifications per sequence, fixed
  seed 42).
- **Experimental objects**: 88 software specifications (a project description
  plus eight user stories each) from the replication package of Çalıklı &
  Alhamed (2025): 72 from Spring XD, 14 from Hyperledger Fabric and 2 from Mule.
- **Estimation procedure**: the model acts as the developer who will implement
  the increment, builds a Work Breakdown Structure, records decisions and
  assumptions, and gives a single most likely estimate per activity and for the
  total.
- **Conversion**: in *T*<sub>WD</sub>, a follow-up question in the same conversation asks
  how many work-hours the model considers equivalent to one workday (`C`).
- **Unit of analysis**: for specification *i* and model *m*, the pair
  (*H*<sub>im</sub>, *D*<sub>im</sub> × *C*<sub>im</sub>), where *H* is the
  work-hours estimate and *D* the workdays estimate.
- **Analysis**: per model, a one-tailed paired *t*-test (α = 0.05) on
  *L*<sub>im</sub> = ln(*H*<sub>im</sub>) − ln(*D*<sub>im</sub>*C*<sub>im</sub>).
  Effects are reported as the geometric mean ratio *R* = exp(mean *L*) with a
  two-sided 95% confidence interval, and as Cohen's *d*<sub>z</sub>. Normality
  of *L* is checked with Shapiro–Wilk.

## Models

Models were selected on 2026-08-22 by purposive sampling from OpenRouter's
monthly usage ranking (top 20), taking the highest-ranked eligible model from
each family. Each model was called through a single fixed inference provider,
with temperature 0, a 16,384-token output limit (including reasoning tokens),
and no external tools or provider fallbacks. Full details are in
[`config/models.yaml`](config/models.yaml).

| Model ID | Family | Provider | Ranking position | Status |
|---|---|---|---|---|
| `tencent/hy3` | Hunyuan | Tencent | 1 | Analyzed |
| `deepseek/deepseek-v4-flash-0731` | DeepSeek V4 | DeepSeek | 2 | Not collected <!-- TODO: reason --> |
| `xiaomi/mimo-v2.5` | MiMo | Xiaomi | 3 | Analyzed |
| `openai/gpt-5.6-luna` | GPT-5.6 | OpenAI | 5 | Analyzed |
| `z-ai/glm-5.2` | GLM | Z.AI | 6 | Analyzed |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | Nemotron | Nvidia | 8 | Analyzed |
| `minimax/minimax-m3` | MiniMax M | Minimax | 9 | Analyzed |
| `anthropic/claude-opus-5` | Claude | Anthropic | 10 | Not collected <!-- TODO: reason --> |
| `google/gemini-3.6-flash` | Gemini | Google | 11 | Analyzed |
| `moonshotai/kimi-k3` | Kimi | Moonshot AI | 12 | Analyzed |
| `stepfun/step-3.7-flash` | Step | StepFun | 14 | Analyzed |
| `deepseek/deepseek-v4-flash` | DeepSeek V4 | Baidu | — (selected 2026-09-12) | Analyzed |

## Main results

With the included data, the main analysis uses **767 valid pairs from 10
models**. In every model, estimates requested in work-hours were lower than
estimates requested in workdays after conversion, and every one-tailed test
rejected *H*<sub>0</sub>.

| Model | Valid pairs | *R* [95% CI] | Reduction in work-hours | *d*<sub>z</sub> | One-tailed *p* |
|---|---|---|---|---|---|
| `stepfun/step-3.7-flash` | 84 | 0.51 [0.47, 0.55] | 49.3% | −1.72 | 5.1e-27 |
| `z-ai/glm-5.2` | 86 | 0.60 [0.57, 0.64] | 39.6% | −1.80 | 6.7e-29 |
| `deepseek/deepseek-v4-flash` | 85 | 0.65 [0.59, 0.70] | 35.4% | −1.11 | 9.3e-17 |
| `tencent/hy3` | 88 | 0.70 [0.65, 0.75] | 29.8% | −1.04 | 5.5e-16 |
| `openai/gpt-5.6-luna` | 83 | 0.72 [0.68, 0.77] | 28.1% | −1.16 | 2.7e-17 |
| `nvidia/nemotron-3-ultra-550b-a55b:free` | 66 | 0.72 [0.65, 0.80] | 27.6% | −0.79 | 8.9e-09 |
| `minimax/minimax-m3` | 43 | 0.75 [0.67, 0.84] | 25.2% | −0.77 | 4.1e-06 |
| `xiaomi/mimo-v2.5` | 71 | 0.75 [0.66, 0.85] | 25.1% | −0.55 | 8.3e-06 |
| `google/gemini-3.6-flash` | 82 | 0.82 [0.78, 0.87] | 17.8% | −0.82 | 5.7e-11 |
| `moonshotai/kimi-k3` | 79 | 0.84 [0.79, 0.90] | 15.8% | −0.57 | 1.2e-06 |

*R* < 1 means lower estimates in work-hours. The full outputs are in
[`analysis/outputs/`](analysis/outputs/).

## Reproduce the analysis

The repository includes all collected responses, so the analysis can be
reproduced **without an OpenRouter account, API key or any model calls**.

**Requirements**: Python 3.11 or newer.

From the repository root, create and activate a virtual environment:

```bash
python3 -m venv .venv
source .venv/bin/activate      # Linux/macOS
# .venv\Scripts\activate      # Windows
```

Then install the dependencies and run the pipeline:

```bash
python -m pip install -r requirements-analysis.txt
python reproduce.py
```

The remaining commands in this README assume the virtual environment is
active.

`reproduce.py` runs two stages in sequence and stops with a nonzero exit code
if either fails:

| Stage | Script | Outputs |
|---|---|---|
| Per-model analysis | `scripts/analyze_results.py` | `analysis/outputs/`: valid pairs, normality, hypothesis tests, effects (with 95% CIs for *R*), and figures |
| Sample summaries and validity checks | `scripts/analyze_diagnostics.py` | [Four CSVs and one JSON file](analysis/outputs/diagnostics/) |

To check the five published reports without rewriting any analysis outputs,
run the following command in the analysis environment before regenerating files.

```bash
python scripts/analyze_diagnostics.py --check
```

To regenerate only those reports, omit `--check`. Both modes use the saved
responses, the primary CSVs, the original randomization, the recovery
archives and the pilot JSON. See [the report descriptions](#sample-summaries-and-validity-checks).

**Expected differences**: the PDF figures change on every run because they
embed a creation timestamp. Floating-point values may differ in the last
digits across library versions. The pipeline was verified on Linux with Python 3.12.3,
numpy 2.5.5, pandas 3.1.2, scipy 1.18.1, matplotlib 3.11.2 and seaborn 0.13.2,
the versions pinned in `requirements-analysis.txt`.

To export all records to a spreadsheet (one sheet each for runs, activities,
pairs and a per-model summary):

```bash
python scripts/export_results_xlsx.py --out analysis/results.xlsx
```

## Repository layout

```
reproduce.py                  Entry point for the complete analysis pipeline
config/models.yaml            Selected models, fixed providers and execution settings
data/
  raw/calikli_alhamed_2025_batches/   Original batches from Çalıklı & Alhamed (2025)
  specifications/             The 88 specifications, one .txt per specification
prompts/
  estimation_template.txt     Estimation prompt (both treatments)
  estimation_schema.json      JSON schema for estimation responses
  conversion_template.txt     Conversion-factor prompt (workdays treatment only)
  conversion_schema.json      JSON schema for conversion responses
pilot/
  run_pilot.py                Pilot study runner
  results/                    Pilot outputs (used only for the supplementary comparison)
experiment/
  randomize.py                Generates the treatment order per model (seed 42)
  randomization.json          The frozen treatment order used in the study
  run_experiment.py           Main collection runner
  results/<model>/            One JSON per (specification, treatment) run
  results_archive/            Backups of records whose collection stage was reset
                              before a new attempt; each subfolder has a
                              _manifest.json with the timestamp, reason and files
scripts/
  openrouter_client.py        OpenRouter HTTP client (provider routing, error classification)
  prompt_builder.py           Builds prompts from the templates
  model_paths.py              Maps model IDs to result directory names
  extract_specifications.py   Extracts the specifications from the raw batches
  analyze_results.py          Per-model tests, effects, confidence intervals and figures
  analyze_diagnostics.py      Sample summaries and supplementary validity checks
  export_results_xlsx.py      Exports all records to a spreadsheet
analysis/outputs/             Generated tables, figures and diagnostics
```

In `experiment/results/`, model IDs are turned into directory names by
replacing `/` and `:` with `__` (for example, `openai/gpt-5.6-luna` →
`openai__gpt-5.6-luna`, and `nvidia/nemotron-3-ultra-550b-a55b:free` →
`nvidia__nemotron-3-ultra-550b-a55b__free`). Files are named
`<spec_id>__WH.json` for the work-hours treatment (*T*<sub>WH</sub>) and
`<spec_id>__WD.json` for the workdays treatment (*T*<sub>WD</sub>).

## Data dictionary

### Run records (`experiment/results/<model>/<spec_id>__<treatment>.json`)

| Field | Description |
|---|---|
| `model_id`, `spec_id`, `treatment` | Identify the run |
| `estimation_raw` | Raw text returned by the model for the estimation prompt |
| `estimation_response` | Full API response for the estimation call |
| `estimation` | Parsed estimation JSON (absent if parsing failed) |
| `conversion_raw`, `conversion_response`, `conversion` | Same as above for the conversion-factor call (*T*<sub>WD</sub> only) |
| `collection` | Collection status per stage |
| `processing` | Parsing status per stage (`pending`, `parsed` or `failed`) |
| `attempt_log` | Collection attempts that ended in a technical failure |
| `processing_log` | Parsing failures, with error type and message |
| `usage`, `model_used` | Token usage and cost, and the model reported by the API |

### Valid pairs (`analysis/outputs/valid_pairs.csv`)

Contains one row per valid pair, for specification *i* and model *m*:

| Protocol notation | Column | Description |
|---|---|---|
| *H*<sub>im</sub> | `H_im` | Total estimate in work-hours (*T*<sub>WH</sub>) |
| *D*<sub>im</sub> | `D_im` | Total estimate in workdays (*T*<sub>WD</sub>) |
| *C*<sub>im</sub> | `C_im` | Work-hours per workday reported by the model |
| *D*<sub>im</sub>*C*<sub>im</sub> | `DC_im` | Workdays estimate converted to work-hours |
| *L*<sub>im</sub> | `L_im` | ln(*H*<sub>im</sub>) − ln(*D*<sub>im</sub>*C*<sub>im</sub>); negative means lower in work-hours |
| — | `wh_valid`, `wd_valid`, `pair_complete` | Validation flags for each run and for the pair |

### Sample summaries and validity checks

These supplementary checks took place after data collection. They do not
change the main sample or the primary tests. The script reuses the original
validation rules and checks the saved pair values, model counts, ratios and
test results before producing the reports. Verification returns a nonzero
exit code for missing, altered or unexpected diagnostic CSV or JSON files.

| Report | Evidence in the paper |
| --- | --- |
| [sample.json](analysis/outputs/diagnostics/sample.json) | Mean estimates in the original units and workday lengths for retained pairs. Exclusions by project, condition and reason. Story texts shared across specifications. |
| [by_model.csv](analysis/outputs/diagnostics/by_model.csv) | Counts of lower, equal and higher estimates in work-hours. Sensitivity to exclusions and response order, Hyperledger Fabric results, Bonferroni and Wilcoxon. |
| [order_exceptions.csv](analysis/outputs/diagnostics/order_exceptions.csv) | Pairs whose saved estimation timestamps disagree with the planned order or cannot establish an order. The follow-up and failed attempts are excluded. |
| [parsing_recovery.csv](analysis/outputs/diagnostics/parsing_recovery.csv) | Which MiniMax M3 replies changed, which reported a total without individual activity estimates, and which samples included each pair. |
| [pilot_comparison.csv](analysis/outputs/diagnostics/pilot_comparison.csv) | Estimates from the pilot JSON and the main study for the same model, specification and unit. |

**Exclusions.** Each reason counts distinct pairs. A pair can have multiple
reasons. A missing activity estimate can also cause a schema failure.
`conversion_only` counts pairs excluded solely because of the follow-up.

**Sensitivity.** Each comparison starts independently from the primary sample.
The sum rule adds pairs with complete, positive activity estimates in both
units. The total rule adds pairs with positive reported totals even when
activity estimates are missing. Both require matching identifiers, finite
effort values and a reported workday length in (0, 24] hours. The aligned
sample retains only primary pairs with timestamps in the planned order.
`change_total_pp` is the change in the estimated reduction in percentage
points, positive for a larger reduction. `abs_change_order_pp` reports the
absolute change. The timestamps cannot recover the order of failed attempts.

**Statistical checks.** We applied Bonferroni to the ten primary one-sided
paired *t*-tests. Where Shapiro–Wilk rejected normality, we also ran a
one-sided asymptotic Wilcoxon signed-rank test on the log ratios. Blank
signed-rank fields indicate that this additional test did not apply.

## Replicate the data collection

Collecting new responses calls the external API and requires an OpenRouter
account with credits. **An exact replication is not possible**: providers
retire model versions, free (`:free`) endpoints change over time, and
responses at temperature 0 are not guaranteed to be deterministic. New data
should be treated as a new replication, not as a re-run of this one.

1. **Configure the API key.**

   ```bash
   python -m pip install -r requirements.txt
   cp .env.example .env   # fill in OPENROUTER_API_KEY
   ```

2. **Specifications.** They are already in `data/specifications/`. To
   regenerate them from the raw batches (this keeps only the project
   description and user stories and drops the original study's instructions):

   ```bash
   python scripts/extract_specifications.py          # skips existing files
   python scripts/extract_specifications.py --force  # overwrites them
   ```

3. **Randomization.** `experiment/randomization.json` is the record of the
   treatment order used in this study; keep it to reuse that order.
   `randomize.py` draws the models' sequences one after another, in the order
   of `config/models.yaml`, so running it again does not recreate the
   versioned file: the configured models changed after the order was frozen,
   and the replacement DeepSeek model received its own sequence from a fresh
   generator with seed 42. `randomize.py` refuses to overwrite an existing
   file; to generate a new order (seed 42), delete the file first:

   ```bash
   python experiment/randomize.py
   ```

4. **Choose the models.** `run_experiment.py` collects **every** model listed
   in `config/models.yaml`, including those that were not collected in this
   study (see [Models](#models)). Use `--model` to restrict
   the run, and make sure each model has an entry in `randomization.json`.

5. **Pilot (optional).** Runs the first model in `config/models.yaml` on three
   specifications, one per source project. Pilot data is not used in the
   analysis.

   ```bash
   python pilot/run_pilot.py
   ```

6. **Collect.**

   ```bash
   # one model (repeat --model to add more, or run one process per model in parallel)
   python experiment/run_experiment.py --model openai/gpt-5.6-luna
   ```

Collection is incremental and resumable: each run is saved as soon as it
completes, and re-running the command continues from where it stopped.

**Retry policy.** A technical failure that returns no model content (timeout,
dropped connection, HTTP 429 or 5xx, or a provider error without generated
content) gets one additional attempt, which is logged. A request blocked by
insufficient OpenRouter balance is made again after funds are added, since no
response was received. The current runner does not repeat requests after
receiving a response, even if the JSON fails to parse.

During collection, a temporary exception allowed a retry for seven MiniMax
M3 parsing failures. Two saved replies changed. Only the supplementary
reported-total analysis included those pairs. See the
[recovery comparison](analysis/outputs/diagnostics/parsing_recovery.csv).

## Data validation

Each run is validated automatically against the following criteria:

1. The response conforms to the corresponding JSON schema.
2. All effort estimates are positive numbers.
3. `reported_total.most_likely_effort` equals the sum of the activities'
   `most_likely_effort` values (decimal arithmetic).
4. In *T*<sub>WD</sub>, the conversion factor satisfies 0 < *C*<sub>im</sub> ≤ 24. Values with
   12 < *C*<sub>im</sub> ≤ 24 are flagged as exceptional but kept.
5. The response matches the expected specification and treatment.

A pair is valid only when both treatment runs and the conversion-factor
response are valid. We exclude invalid pairs from the primary analysis.
The [sample summaries and validity checks](#sample-summaries-and-validity-checks)
describe the exclusions and how they affect the results.

## Third-party data

The specifications in `data/raw/` and `data/specifications/` come from the
replication package of Çalıklı & Alhamed (2025), which built them from user
stories in the TAWOS dataset (Tawosi, Moussa & Sarro, 2022). Please cite both
works when reusing these materials, and check their original licenses.
<!-- TODO: confirm the licenses of the Çalıklı & Alhamed package and of TAWOS. -->

## License

<!-- TODO: add a LICENSE file (e.g., MIT for code, CC BY 4.0 for data and results) and state it here. -->
License to be defined.

## How to cite

<!-- TODO: add the paper reference, the Zenodo DOI of this release, and a CITATION.cff file. -->
Citation information will be added after publication.

## References

- Çalıklı, G., & Alhamed, M. (2025). Impact of request formats on effort
  estimation: Are LLMs different than humans? *Proceedings of the ACM on
  Software Engineering*, 2(FSE), FSE051. https://doi.org/10.1145/3715771
- Gómez, O. S., Juristo, N., & Vegas, S. (2014). Understanding replication of
  experiments in software engineering: A classification. *Information and
  Software Technology*, 56(8), 1033–1048.
  https://doi.org/10.1016/j.infsof.2014.04.004
- Jørgensen, M. (2016). Unit effects in software project effort estimation:
  Work-hours gives lower effort estimates than workdays. *Journal of Systems
  and Software*, 117, 274–281. https://doi.org/10.1016/j.jss.2016.03.048
- Tawosi, V., Moussa, R., & Sarro, F. (2022). A versatile dataset of agile open
  source software projects. In *Proceedings of the 19th International
  Conference on Mining Software Repositories (MSR)*.

## Authors

Reinaldo Andrade Hashioka, Arthur Silva Dantas and Patricia Gomes Fernandes
Matsubara — Faculdade de Computação, Universidade Federal de Mato Grosso do Sul
(UFMS), Campo Grande, MS, Brazil.
