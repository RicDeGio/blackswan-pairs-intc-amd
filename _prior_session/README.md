# Material that predates this take-home

Nothing in this folder is part of the study. It is kept rather than deleted because the
brief asks that supporting files the AI assistant produced be left in the folder as-is,
and all of this was produced with the assistant in an earlier session, **before the task
was known**.

It is separated out so that `scripts/` contains only the phases of this project and a
reader is never left guessing which file belongs to what.

| File | What it is |
|---|---|
| `PLAYBOOK.md`, `CHEATSHEET.md` | My own preparation notes for the day: a time plan, common quant-research mistakes, and API reminders for the toolkit. Written before the brief arrived, in Italian. Of no interest to a reviewer, and actively confusing next to the deliverable. |
| `00_template.ipynb` | A starter notebook for the generic toolkit, on an unrelated universe (SPY/QQQ/TLT/GLD). Never used for this study. |
| `smoke_test.py` | End-to-end check of the generic toolkit: ~90 assertions including a deliberate look-ahead leak that must produce an absurd Sharpe, so the leak detector itself is tested. Still runnable; unrelated to the phases. |
| `download_data.py` | Fills the generic 597-ticker cache. This study uses `scripts/fetch_pair.py` instead, which fetches the pair's full history into its own checkpoint. The shared cache is used once, as an independent cross-check in the data-quality audit. |
| `01_full.png`, `02_oos.png`, `smoke_tearsheet.png`, `metriche_finali.*`, `smoke_metrics.*` | Output of the smoke test and template notebook. Not results of this study. |

The `bsq/` package also predates the task in part. `backtest.py`, `metrics.py`,
`validate.py`, `data.py`, `plots.py`, `report.py` and `config.py` are the generic
toolkit; `pairs.py`, `spread.py`, `simulate.py`, `shortinterest.py`, `kalman.py`,
`registry.py` and `figures.py` were written for this study. The split is stated in the
main `README.md` and enforced in `pyproject.toml`, which holds the pre-existing modules
to a looser lint standard than the new ones.
