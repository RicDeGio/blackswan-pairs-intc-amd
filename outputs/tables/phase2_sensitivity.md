# Parameter sensitivity: how much does the result depend on the exact choice?

609 configurations on each period, entry 1.0-3.0 in steps of 0.1 crossed with the z-score window 20-300 in steps of 10, exit held at 0.5. Post-freeze: the configuration was selected at 10:17:50 and run out-of-sample at 11:13:12, so nothing here revises anything.

|                     |    value |
|:--------------------|---------:|
| frozen_is_sharpe    |   0.1402 |
| frozen_oos_sharpe   |  -0.0175 |
| cells               | 609      |
| pct_opposite_sign   |  21.5107 |
| grid_steps_to_halve |   1      |
| rank_in_fine_grid   |  82      |
| percentile          |  86.6995 |
| is_oos_surface_corr |  -0.2204 |
| is_surface_min      |  -0.1555 |
| is_surface_max      |   0.2741 |
| oos_surface_min     |  -0.4988 |
| oos_surface_max     |   0.4779 |

## Reading

- **22% of neighbouring configurations carry the opposite sign.** The chosen point sits in a landscape where the sign of the answer flips from cell to cell.
- **The in-sample Sharpe halves within 1 grid step**, i.e. 0.1 of entry or 10 days of window. That is the "tiny change collapses the result" the brief asks about, with a number on it.
- **The chosen point ranks 82 of 609** among its own neighbours. It won the coarse eighteen-point grid by construction; it is not special.
- **The two surfaces correlate -0.220.** Parameter settings that worked in-sample carried essentially no information about what would work out-of-sample. This is the clearest statement in the project that the in-sample landscape was noise: not that the chosen point failed, but that no point on that surface could have been chosen well.
