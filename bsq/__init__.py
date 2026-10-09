"""bsq - quant research toolkit for the BlackSwanQuants hackathon.

Typical session::

    from bsq import *

    prices = load_prices(["SPY", "QQQ", "TLT"], start="2010-01-01")
    w = equal_weight(prices)
    res = run_backtest(w, prices=prices, cost_bps=5)
    print_report(res, "Equal weight", benchmark=buy_and_hold(prices[["SPY"]]))
    tearsheet(res, title="Equal weight", save="equal_weight")

Run ``python scripts/smoke_test.py`` to check the install.
"""
from __future__ import annotations

from .config import (
    DEFAULT_COST_BPS,
    DEFAULT_START,
    EXTERNAL_DIR,
    FIG_DIR,
    RAW_DIR,
    ROOT,
    TABLE_DIR,
    TRADING_DAYS,
    periods_per_year,
)
from .data import (
    align,
    available_tickers,
    cache_status,
    export_parquet,
    load_macro,
    load_prices,
    load_returns,
    to_returns,
    universe,
    update_cache,
)
from .metrics import (
    ann_return,
    ann_vol,
    calmar,
    cvar,
    deflated_sharpe,
    drawdown_series,
    equity_curve,
    expectancy,
    expected_max_sharpe,
    hit_rate,
    kurtosis_excess,
    max_drawdown,
    max_drawdown_duration,
    profit_factor,
    psr,
    sharpe,
    skewness,
    sortino,
    summary,
    summary_table,
    tail_ratio,
    total_return,
    var,
)
from .backtest import (
    BacktestResult,
    buy_and_hold,
    cross_sectional_weights,
    equal_weight,
    rebalance_weights,
    run_backtest,
    run_signal_backtest,
    zscore_weights,
)
from .validate import (
    block_bootstrap_sharpe,
    param_sweep,
    purged_kfold_splits,
    returns_to_oos_result,
    sharpe_pvalue,
    sweep_sharpe_std,
    walk_forward_optimize,
    walk_forward_splits,
)
from .plots import (
    plot_drawdown,
    plot_equity,
    plot_exposure,
    plot_monthly_heatmap,
    plot_param_sensitivity,
    plot_return_dist,
    plot_rolling_sharpe,
    save_fig,
    set_style,
    tearsheet,
)
from .report import (
    compare,
    format_summary,
    format_table,
    markdown_table,
    print_report,
    save_table,
    validation_report,
)

__version__ = "0.1.0"
__all__ = [n for n in dir() if not n.startswith("_")]
