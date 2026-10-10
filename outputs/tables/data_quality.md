# Data quality audit: INTC / AMD

11737 daily observations, 1980-03-17 to 2026-10-09.
Mechanical integrity checks only; no performance statistic was computed on the out-of-sample period.

| check                                          | result   | detail                                                                                                     |
|:-----------------------------------------------|:---------|:-----------------------------------------------------------------------------------------------------------|
| index is sorted                                | PASS     | 1980-03-17 to 2026-10-09                                                                                   |
| no duplicate dates                             | PASS     | 0 duplicated index entries                                                                                 |
| no missing values                              | PASS     | 0 NaNs across 23474 cells                                                                                  |
| no rows lost to a one-sided quote              | PASS     | 0 rows in the raw download had one leg missing                                                             |
| no weekend timestamps                          | PASS     | 0 rows fall on a Saturday or Sunday                                                                        |
| all prices strictly positive                   | PASS     | min INTC 0.1205, min AMD 1.6200                                                                            |
| business-day coverage is normal                | PASS     | 11737 of 12150 weekdays present (96.6%), 413 absent                                                        |
| no unexplained multi-week gap                  | PASS     | 1 gaps beyond 5 calendar days. longest 7 calendar days at 2001-09-10 -> 2001-09-17                         |
| INTC not stale                                 | PASS     | longest run of identical closes: 5 sessions                                                                |
| AMD not stale                                  | PASS     | longest run of identical closes: 5 sessions                                                                |
| INTC extreme moves are plausible               | PASS     | 2 days beyond +/-25%, worst 26.4%                                                                          |
| AMD extreme moves are plausible                | PASS     | 8 days beyond +/-25%, worst 52.3%                                                                          |
| INTC no unadjusted-split footprint             | PASS     | no day lands within 0.3% of a split ratio                                                                  |
| AMD no unadjusted-split footprint              | PASS     | no day lands within 0.3% of a split ratio                                                                  |
| unchanged-close days are pre-decimalisation    | PASS     | 45 days with both legs flat: 1980s 34, 1990s 8, 2010s 3. 3 after 2000                                      |
| INTC 1980s tick is small against daily vol     | PASS     | smallest price step 0.209% of the mean price vs 2.86% daily sd, a ratio of 1:14                            |
| AMD 1980s tick is small against daily vol      | PASS     | smallest price step 0.121% of the mean price vs 3.24% daily sd, a ratio of 1:27                            |
| INTC annualised vol is plausible               | PASS     | 41.8% over the full sample                                                                                 |
| AMD annualised vol is plausible                | PASS     | 59.3% over the full sample                                                                                 |
| legs are related but not identical             | PASS     | full-sample daily return correlation 0.459                                                                 |
| agrees with the independently downloaded cache | PASS     | 5477 overlapping days; relative difference INTC max 0.000%, median 0.0000%; AMD max 0.000%, median 0.0000% |
