## RefGrader: Automated Grading of Mathematical Competition Proofs using Agentic Workflows

RefGrader grades Olympiad-style proofs by comparing a student (or model) solution to clusters of reference solutions, extracting the main ideas, and applying a problem‑specific rubric. This reference‑based multi‑step workflow (RefGrader) produces more reliable partial credit than single‑turn grading.

### Introduction

Grading proofs is not just pass/fail. It requires finding errors, judging their severity, and awarding partial credit fairly. Recent models such as Gemini 2.5 Pro can solve contest problems, but as graders they tend to over‑score partial work and under‑penalize missing steps. RefGrader addresses this by conditioning the grader on reference solutions and by deriving problem‑specific rubrics that track the key “aha” steps.

We evaluate on two datasets. First, an IMO Shortlist–based corpus of 90 Gemini‑generated solutions with human grades on a 1–4 scale (mapped to 0–7 by \(m(x)=2x-1\)) and error tags. Second, 385 human‑graded solutions from MathArena on a 0–7 scale. In both cases, the reference‑based multi‑step workflows improve partial‑credit calibration compared to single‑pass grading.

![Multi‑stage workflow](Figures/Grader-Workflow-5-stage.png)

### Results summary

The single‑turn grader shows reasonable correlation but tends to be optimistic on low and partially correct solutions. Using clustered reference solutions and problem‑specific rubrics achieves higher agreement with human grades across correlation, absolute error, near‑miss rates (off‑by‑1/2), and agreement metrics (QWK, AC2). Confusion matrices make the difference clear: mass moves toward the diagonal once reference solutions and rubrics are used.

MathArena (0–7):

| Method | r ↑ | ρ ↑ | MAE ↓ | RMSE ↓ | QWK ↑ | Off1 ↑ | Off2 ↑ | AC2 ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Single‑turn | 0.66 | 0.63 | 2.32 | 2.75 | 0.36 | 0.32 | 0.49 | 0.36 |
| 3‑step (No Rubrics) | 0.71 | 0.72 | 2.27 | 2.66 | 0.42 | 0.29 | 0.51 | 0.37 |
| 5‑step (Plain) | 0.73 | 0.75 | 1.49 | 2.09 | 0.67 | 0.63 | 0.77 | 0.63 |
| 5‑step (Approachability) | 0.79 | 0.77 | 1.33 | 1.98 | 0.72 | 0.67 | 0.81 | 0.68 |
| 5‑step (Milestones) | 0.78 | 0.71 | 1.26 | 1.89 | 0.73 | 0.63 | 0.81 | 0.72 |
| 5‑step (Hybrid) | 0.76 | 0.76 | 1.50 | 2.12 | 0.68 | 0.61 | 0.74 | 0.63 |

IMO Shortlist (mapped to 0–7):

| Method | r ↑ | ρ ↑ | MAE ↓ | RMSE ↓ | QWK ↑ | Off1 ↑ | Off2 ↑ | AC2 ↑ |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Single‑turn | 0.60 | 0.60 | 1.76 | 2.21 | 0.43 | 0.50 | 0.69 | 0.48 |
| 3‑step (No Rubrics) | 0.70 | 0.71 | 1.58 | 2.04 | 0.55 | 0.51 | 0.78 | 0.57 |
| 5‑step (Plain) | 0.73 | 0.74 | 1.26 | 1.83 | 0.70 | 0.66 | 0.83 | 0.75 |
| 5‑step (Approachability) | 0.73 | 0.74 | 1.19 | 1.75 | 0.72 | 0.69 | 0.83 | 0.77 |
| 5‑step (Milestones) | 0.73 | 0.72 | 1.20 | 1.80 | 0.71 | 0.68 | 0.86 | 0.77 |
| 5‑step (Hybrid) | 0.66 | 0.65 | 1.36 | 1.97 | 0.64 | 0.63 | 0.80 | 0.71 |

The figures below illustrate the effect:
- MathArena (single‑turn) confusion: ![](Figures/confusion_normalized_gemini_pro_math_arena_absolute_grade_with_tags_math_arena_results.png)
- IMO Shortlist (single‑turn) confusion: ![](Figures/confusion_normalized_gemini_pro_absolute_grade_no_tags_intermediate_results.png)
- Optional dataset snapshots: ![](Figures/error_frequencies.png) ![](Figures/labels_distribution.png) ![](Figures/topic_distribution.png) ![](Figures/grades_hist.png)

### How it works

RefGrader grades a candidate solution by aligning it with a suitable cluster of reference solutions, extracting the main “aha” steps, designing a rubric tailored to those steps, and then scoring the candidate by matching correct and flawed parts against the rubric. The system supports multiple workflows:

- Single‑turn grader (baseline): one call that reads the problem and solution and returns a score and rationale.
- 3‑step “No Rubrics”: cluster reference solutions, match the closest cluster to the candidate, then grade with the chosen reference in context (no explicit rubric).
- 5‑step variants (Plain, Approachability, Milestones, Hybrid): cluster references; match to the candidate; analyze the reference into main steps; design a rubric (plain allocation, approachability‑weighted, or milestone‑based); and grade by the rubric, with both direct error detection and contradiction checks against the reference.

Steps 1, 3, and 4 can be cached offline. Only matching (2) and grading (5) need to run per candidate solution. Outputs are stored in a structured format: the predicted grade, identified errors (and tags if present), and concise feedback.

### Install and set up (Linux)

Create a fresh environment named `ref-grader` and install dependencies from `requirements.txt`.

```bash
conda create -n ref-grader python=3.11 -y
conda activate ref-grader
pip install -r requirements.txt
```

Set your API keys (restart the shell if needed so the variables are available):

```bash
export GOOGLE_API_KEY="your-google-api-key"
# Optional, if you also use OpenAI
export OPENAI_API_KEY="your-openai-api-key"
```

On Windows (brief): use CMD equivalents (`setx GOOGLE_API_KEY "..."`, then reopen the terminal) and backslashes in paths.

### Quick start

Run from the repository root (the folder that contains `src`).

```bash
python -m src.main
```

Use a provided model preset:

```bash
python -m src.main --config-name=gemini_pro
```

Override specific parameters at the command line:

```bash
python -m src.main model.name=gemini-2.5-flash model.api_config.thinking_budget=5000 model.api_config.temperature=0.1
```

Configure input, output, and caching. For example:

```bash
python -m src.main input.path=data/problems.json output.pysondb_path=results.json cache_enabled=true
```

If your solutions contain HTML error tags and you want to strip them before grading:

```bash
python -m src.main remove_tags=true
```

On Windows (brief): replace `export` with `setx`, use backslashes in paths (e.g., `data\problems.json`), and reopen the terminal after `setx`.

### Reproducing the paper experiments

For the IMO Shortlist, the 1–4 labels are mapped to 0–7 using \(m(x)=2x-1\). MathArena already uses 0–7. The main comparisons are:

- Single‑turn baseline (absolute grader).
- 3‑step reference‑aided (no rubric).
- 5‑step reference‑aided with different rubric designs (Plain, Approachability, Milestones, Hybrid).

Example runs (adjust config names as needed):

```bash
# Single-turn baseline
python -m src.main --config-name=gemini_pro workflows.absolute_grader.enabled=true

# 3-step reference-aided (No Rubrics)
python -m src.main --config-name=gemini_pro workflows.three_stage.enabled=true

# 5-step RefGrader (Plain / Approachability / Milestones)
python -m src.main --config-name=gemini_pro workflows.main_5_stage.enabled=true
```

Logs are saved alongside the configured `output.pysondb_path`. We include ready‑made figures under `Figures/`; you can regenerate them from your runs if desired. Because most steps are cacheable, repeated grading is fast and cost‑efficient.


### Citation

If you use this work, please cite:

```bibtex
@misc{mahdavi2025refgraderautomatedgradingmathematical,
      title={RefGrader: Automated Grading of Mathematical Competition Proofs using Agentic Workflows}, 
      author={Hamed Mahdavi and Pouria Mahdavinia and Samira Malek and Pegah Mohammadipour and Alireza Hashemi and Majid Daliri and Alireza Farhadi and Amir Khasahmadi and Niloofar Mireshghallah and Vasant Honavar},
      year={2025},
      eprint={2510.09021},
      archivePrefix={arXiv},
      primaryClass={cs.AI},
      url={https://arxiv.org/abs/2510.09021}, 
}
```

### License and contributing

This project is released under the MIT License. Issues and pull requests are welcome.
