# Method control: KO/PEP through the identical pipeline

Same code, same split, same log-price regression, same window (1980-03-17 to 2014-12-31). The only difference is which two tickers went in.

**This is a control on the instrument, not a second study.** INTC/AMD was fixed at 09:30 and remains the result. KO/PEP is here to separate "this pair is not cointegrated" from "this pipeline finds nothing anywhere".

|                  |   beta |   r_squared |   adf_stat |   adf_p |   half_life_days |   mean_crossings |   spread_sd |   n_obs |
|:-----------------|-------:|------------:|-----------:|--------:|-----------------:|-----------------:|------------:|--------:|
| KO/PEP (control) | 1.017  |      0.9724 |    -2.1875 |  0.2108 |          379.915 |              113 |      0.2543 |    8777 |
| INTC/AMD (study) | 0.6939 |      0.0699 |    -0.1435 |  0.9449 |        14276.7   |                5 |      1.6685 |    8777 |

## The gate, declared at 15:30 before running

| Condition | Value | |
|---|---|---|
| ADF p < 0.05 | 0.2108 | FAIL |
| Half-life < 252 days | 380 | FAIL |

**Backtest does not run.** At least one condition fails, so the diagnostic is the result. That was the pre-registered outcome, not a gap in the work.

## Context: KO/PEP on its own full history

KO/PEP has usable data from 1972-06-01, eight years before INTC/AMD. On that longer in-sample window (10743 days): beta 0.9760, R² 0.9796, ADF p 0.1688, half-life 383 days, 161 crossings. Reported as context; the control is the matched window, because changing two things at once measures neither.

## Trial accounting

KO/PEP is a different hypothesis about a different pair, not another attempt at the INTC/AMD hypothesis. The Deflated Sharpe for INTC/AMD therefore still discounts **18** trials and is not recomputed against an inflated total. The test for multiplicity is whether a run could have been selected as the reported result; none of these could, because that result was frozen at 10:17:50 and run out-of-sample at 11:13:12.
