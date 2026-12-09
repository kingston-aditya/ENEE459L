# Lab 13 — What the teacher knew, and what it cost to ask

Every number this module works on is arithmetic over logits, epoch losses, FLOP counts, and wall-clock timings—nothing here imports a training framework or loads a model file. What is left is temperature scaling, loss-term accounting, and compute-versus-accuracy reconciliation—and those three are the parts that catch the mistakes.

That sentence is the whole lab. A one-hot label throws away everything the teacher knew about the wrong classes, an unscaled `alpha = 0.5` silently hands 76 per cent of the gradient to a soft term that is three times larger than the hard term, a teacher accidentally left inside the autograd graph triples the step time without changing a single bit of the loss, and a 1.2-point distillation gain disappears completely if the distilled student quantizes 1.2 points worse than the plain one. By measuring temperature tables and top-k truncation (`soft.py`), auditing soft-versus-hard loss shares (`blend.py`), and reconciling FLOP ledgers against wall-clock timings and INT8 survival (`ledger.py`), you will verify whether a distillation run actually did what its author believed it did.

## What this lab is built around

This lab is built around inspecting softened teacher distributions, separating the two terms of the distillation loss, and accounting for training compute against deployment accuracy. Specifically, it centers on:

- **Temperature Scaling and Top-k Truncation (`soft.py`)**: Measuring how much probability mass sits in the largest `k` classes (`top_k_mass`), truncating and renormalising cached target vectors (`truncate_top_k`), and assembling per-temperature rows and tables (`temperature_row`, `temperature_table`).
- **Loss-Term Separation and Alpha Auditing (`blend.py`)**: Computing both distillation loss terms alongside the bare KL divergence and $T^2$ factor (`terms_at`), building per-epoch share tables (`epoch_terms`), tracking whether the soft-to-hard ratio drifts toward the teacher or the labels (`ratio_trend`), and checking whether a declared `alpha` actually splits the gradient evenly (`alpha_matches_split`).
- **Compute Ledgers, Reconciliation, and INT8 Survival (`ledger.py`)**: Reconciling predicted FLOP multipliers against stopwatch timings to catch teachers left in the autograd graph (`reconcile`), pricing accuracy gains per unit of extra training compute (`gain_pts`), testing whether a distillation gain survives INT8 quantization (`survives`), and tabulating breakeven quantization margins (`breakeven_table`).

## What You Will Build

Throughout this lab, you will build **12 functions** across `soft.py` (4), `blend.py` (4), and `ledger.py` (4):

- `top_k_mass` (in `soft.py`): A tail-mass calculator that validates `1 <= k <= len(probs)` (raising `SchemaError` otherwise) and returns the sum of the `k` largest probabilities in `probs`.

- `truncate_top_k` (in `soft.py`): A cache-truncation helper that keeps the `k` largest entries in descending order (breaking ties by original index), renormalises them to sum to one, guards against zero kept mass (`SchemaError`), and returns `{"probs", "kept", "mass_kept", "renormalised"}`.

- `temperature_row` (in `soft.py`): A single-row builder for Stage B's table that computes `softmax_at(logits, T)` and returns `{"temperature", "probs", "wrong_mass", "entropy", "top_k_mass"}`.

- `temperature_table` (in `soft.py`): A table builder that guards against an empty temperature sequence (`SchemaError`) and returns a list of `temperature_row` dicts in the exact order of `temperatures`.

- `terms_at` (in `blend.py`): A single-temperature loss inspector that computes the bare KL divergence, $T^2$ factor, soft term (with optional `tsq`), hard term, and soft-to-hard ratio, returning `{"soft", "hard", "kl", "tsq", "tsq_applied", "ratio", "T"}`.

- `epoch_terms` (in `blend.py`): A Stage C table builder that validates each epoch record (`"epoch"`, `"soft"`, `"hard"`) and derives `{"epoch", "soft", "hard", "ratio", "soft_share", "hard_share", "total", "balancing", "even"}` for every row.

- `ratio_trend` (in `blend.py`): A trajectory analyzer over at least two epochs with positive hard terms that tracks the start, end, change, factor, monotonicity, extrema, and `"direction"` (`"toward the labels"`, `"toward the teacher"`, or `"flat"`).

- `alpha_matches_split` (in `blend.py`): A Stage C verdict function that compares the actual `soft_share` produced by a declared `alpha` against `0.5` within `tol`, returning `{"matches", "declared", "balancing", "gap", "soft_share", "assumed_share", "tol"}`.

- `reconcile` (in `ledger.py`): A ledger-versus-stopwatch diagnostic that compares the measured step-time ratio against both the `no_grad` prediction and the teacher-with-backward prediction (with or without caching), returning `{"measured", "predicted", "predicted_teacher_backward", "gap", "gap_teacher_backward", "agrees", "diagnosis", "tol", "cache_used"}`.

- `gain_pts` (in `ledger.py`): A return-on-compute calculator that computes `gain = acc_kd - acc_plain` and, when `multiplier` is provided, computes `extra = multiplier - 1.0` and `per_unit = gain / extra` (raising `SchemaError` if `multiplier <= 1.0`).

- `survives` (in `ledger.py`): A deployment-survival check that subtracts the differential INT8 drop (`drop_kd_pts - drop_plain_pts`) from `gain`, returning `"unknown"` when either drop is `None`, `"pass"` when `margin > tol`, and `"fail"` otherwise.

- `breakeven_table` (in `ledger.py`): A Stage E sensitivity table that guards against an empty `differentials` sequence (`SchemaError`) and returns one `{"differential", "margin", "survives"}` row per differential drop.

## How to Write code

The instructions for writing the code are provided in slides in `Module` on ELMS. The slide numbers for each of the functions are mentioned below -

1. `top_k_mass (soft.py)`: pages 1-2
2. `truncate_top_k (soft.py)`: pages 3-4
3. `temperature_row (soft.py)`: pages 5-6
4. `temperature_table (soft.py)`: pages 7-8
5. `terms_at (blend.py)`: pages 9-10
6. `epoch_terms (blend.py)`: pages 11-12
7. `ratio_trend (blend.py)`: pages 13-14
8. `alpha_matches_split (blend.py)`: pages 15-16
9. `reconcile (ledger.py)`: pages 17-18
10. `gain_pts (ledger.py)`: pages 19-20
11. `survives (ledger.py)`: pages 21-22
12. `breakeven_table (ledger.py)`: pages 23-24

## How to clone lab13 code

```bash
git remote add upstream https://github.com/YOUR_USERNAME/YOUR_REPO.git
git pull upstream main
git push origin main
```

## How to Run

Run each module from the parent directory of the lab package to generate its JSON output:

```bash
# 1. Run temperature scaling and top-k truncation checks
python3 -m lab13.soft

# 2. Run distillation loss-term and alpha-split analysis
python3 -m lab13.blend

# 3. Run compute ledger reconciliation and INT8 survival checks
python3 -m lab13.ledger
```

## How to Debug your code

There is only one way to debug code -
1. One way is to use breakpoints. For that, we use `pdb` the package and `pdb.set_trace()` to add a breakpoint at any line of code.

## How to save your work

For saving your work, you create a new branch named `solution13` by running the following command.
```bash
git switch -c solution13
```

After this, push your changes with the following set of commands -
```bash
git add .
git commit -m "Implement soft, blend, and ledger distillation functions"
git push -u origin solution13
```

## Before you hand in
Run your code and verify that its output matches the provided sample files. Once you have confirmed that everything is working correctly, push your changes to a new branch. Before submitting the link to your branch on Canvas, please verify that the branch contains the code you wrote and that all of your changes have been successfully pushed.