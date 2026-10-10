# Against the programming guidelines

**Riccardo De Giorgio** · 2026-10-10

The guidelines say they are "strong recommendations, not strict obligations". This is an
honest accounting of which were followed, which were not, and why — written on the same
principle as the rest of the project: a stated gap is worth more than a silent one.

## Followed

| Guideline | Where |
|---|---|
| **NumPy docstrings** with Parameters, Returns, Raises and a Notes section for non-obvious rationale | Every public function in the seven modules written for this study. The `Notes` sections carry the actual reasoning — why log prices, why the z-score window ends at *t-1*, why the bootstrap is a null and not a robustness check. |
| **PEP 8, full type hints, `from __future__ import annotations`** | All study modules. `ruff check .` is clean across the repository. |
| **ruff and mypy** | Both configured in `pyproject.toml` and both run in CI. `mypy` passes clean on the study modules. |
| **No premature abstraction** | The spread pipeline is six plain functions over frames, not a class hierarchy. `spread.py` reads top to bottom in the order the analysis happens. |
| **Custom domain exceptions** | `OutOfSampleLockedError`, `DataFetchError`, `StaleDataError`, `PairsError`, `SpreadError`, `SimulationError`, `ShortInterestError`, `KalmanError`. No bare `Exception` is raised anywhere in the study code. |
| **Invariants as asserts, not comments** | Gross exposure is exactly 1 while in a position and 0 while flat; positions only ever take values in {-1, 0, 1}; prices strictly positive before a log; the in-sample and out-of-sample slices partition the sample exactly; the frozen configuration still reproduces its recorded Sharpe before the out-of-sample run is allowed to proceed. |
| **pytest unit tests** | 69 tests. They check numbers against independently derived values — a beta recovered from data built with a known beta, a half-life recovered from an AR(1) with known decay, a hand-worked position path — rather than against the implementation. |
| **Temporal discipline: explicit `as_of`** | `pairs.load_pair(as_of=...)` filters `index <= as_of` as its first operation, backed by assertions, with a `StaleDataError` if the data ends too far before it. See the gap below for where this stops. |
| **Data checkpointing with pickled frames** | Raw and validated stages are separate pickles, so parsing can be re-run without re-fetching. The short-interest checkpoint is committed deliberately: the endpoint serves a rolling window, so re-fetching would silently change the Phase 4 numbers. |
| **SQLite for inspectable output** | `outputs/experiments.sqlite`, openable with `sqlite3` and no setup. It is the audit trail, not a convenience. |
| **Python 3.12 + uv, pinned with `uv.lock`** | A clean checkout runs with `uv sync` and nothing else. No `.env` is needed: the one external source requires no key. |
| **Conventional commits** | 47 commits, `feat(phase2):`, `docs(prereg):`, `fix:`, `chore(env):`. |
| **CI on every push and pull request** | `.github/workflows/ci.yml` runs `uv sync`, ruff, mypy and pytest. `.pre-commit-config.yaml` runs the same three locally. |
| **`logging.getLogger(__name__)`, no `print`** | Every study module. `rich` provides the handler through `config.setup_logging()`. |
| **Plotly for interactive charting** | All 15 figures, saved as interactive HTML and as PNG. A documented categorical palette, validated for colour-vision deficiency rather than chosen by eye. |

## Not followed, and why

**`as_of` is on the loader but not on the pricing and hedging functions.** The guideline
asks for it on all of them. `fit_hedge_ratio`, `build_spread` and `run_config` take a
frame that has already been sliced, and carry no `as_of` of their own. In practice the
temporal boundary is enforced in two stronger places — the loader's filter and the
out-of-sample lock, which refuses the withheld period outright — and `HedgeRatio` records
the window it was fitted on so applying it elsewhere is visible. But the guideline asks
for defence in depth and this is one layer short. It is the gap I would close first.

**No Jupyter notebook.** The guideline asks for numeric outputs asserted through
end-to-end phase runs in notebooks. There are end-to-end phase runs, and they do assert
their outputs — `scripts/phase1_eda.py` fails if the in-sample row count is not 8,777,
`phase2_oos.py` refuses to unlock unless the frozen beta still reproduces to six decimal
places — but they are scripts, not notebooks. The brief's own deliverable list allows
"a notebook **or** a small tidy folder of scripts", so this is a conflict between the two
documents, and I chose the brief's wording. Scripts also re-run cleanly from a terminal
and diff properly in review, which notebooks do not.

**No PySide6 table views.** A desktop Qt viewer for browsing raw data is a real
convenience on a long-running project. For a one-day study it is a day's work serving
nobody, and the same need is met by the interactive HTML figures and by
`outputs/experiments.sqlite`, which any SQLite browser opens. Deliberately skipped, not
forgotten.

**No `pydantic-settings` / `.env` validation.** The guideline's purpose is to fail fast
when an API key is missing. This project has no API key: Yahoo needs none and the Nasdaq
endpoint is public. Adding a settings layer to validate an empty configuration would be
the premature abstraction a different guideline warns against.

**`print` survives in the pre-existing toolkit.** `backtest.py`, `data.py`, `plots.py`,
`report.py` and `validate.py` were written before this task against a looser standard and
still print. They are excluded from the strict ruff and mypy rules, and `pyproject.toml`
names them individually so the exemption is explicit rather than a blanket ignore.
Retrofitting ~2,700 lines of working, tested code to satisfy a linter is not what the day
was for.

## Two things the guidelines caught

**The CI failed on its first run, and it was right to.** The test suite passes locally
and failed on a clean Ubuntu runner: `python -m pytest` from the repo root happens to put
the working directory on `sys.path`, so `from bsq import ...` resolves without the
package being installed, while `uv run pytest` does not. Any reviewer invoking the suite
a different way would have hit the same wall. Fixed at the source — `pythonpath = ["."]`
in the pytest config — rather than by adjusting the CI command to match the local
accident. Both runs are visible in the repository's Actions history.

That is the guideline paying for itself within minutes of existing, and an argument for
having added it in hour one rather than hour twelve.

## And one more

`mypy` was configured early and then not actually run until the final review. When it
finally ran it found two real latent bugs: `sqlite3.Cursor.lastrowid` is `Optional[int]`,
and the registry passed it straight to `int()` in both logging paths. A failed insert
would have raised a confusing `TypeError` from inside the audit trail. Now asserted.

That is the argument for the guideline, made against me twice over: a type checker in CI
would have caught it in the first hour instead of the twelfth, and so would the CI that
caught the import bug.
