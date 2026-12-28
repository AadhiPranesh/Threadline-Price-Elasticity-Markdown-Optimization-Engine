# Why clearance weeks were over-forecast

Stage 14, release `TL-V7.2-FINAL-01`. Same Poisson models as before; only the training rows change. The test season (AW19) was not opened.

## Answer

**The first season, SS17, is not typical, and the model learned its spring/summer clearance pattern partly from it.** In SS17, products had more stock and sold far more during clearance than in any later season. Removing SS17 from training cuts the rolling Poisson bias on validation from +11.4% to +2.0%.

## Evidence

### 1. SS19 is normal; SS17 is the exception

| Season | Units, weeks 18–22 | Units, weeks 23–26 | Opening stock, weeks 23–26 | Rows starting with no stock, weeks 23–26 | Demand not met, weeks 23–26 |
|---|---:|---:|---:|---:|---:|
| **SS17** | **1.43** | **1.41** | **4.35** | **20.8%** | **18.4%** |
| AW17 | 1.07 | 0.87 | 3.06 | 33.2% | 34.7% |
| SS18 | 1.13 | 0.86 | 2.65 | 41.2% | 42.9% |
| AW18 | 1.11 | 0.84 | 2.70 | 40.1% | 42.8% |
| SS19 (validation) | 1.11 | 0.84 | 2.74 | 39.6% | 42.2% |

Units and stock are averages per product–store–week. Demand before the stock limit was also higher in SS17 (1.73 against 1.45 in SS19 for weeks 23–26), but the gap in units sold is wider because SS17 had more stock.

### 2. Removing SS17 fixes it; removing other seasons does not

Official validation, Poisson:

| Training rows | Rolling WAPE | Rolling bias | Bias at 50% off | Static WAPE | Static bias |
|---|---:|---:|---:|---:|---:|
| All seasons | 77.90% | +11.4% | +17.4% | 88.31% | +20.7% |
| **Without SS17** | **75.05%** | **+2.0%** | **+2.2%** | **81.65%** | **+2.4%** |
| Without AW17 | 77.93% | +10.8% | +16.6% | 88.72% | +20.4% |
| Without SS18 | 81.33% | +21.0% | +32.6% | 97.71% | +43.2% |
| Without AW18 | 78.12% | +10.7% | +16.6% | 88.94% | +20.3% |

Baseline B also improves without SS17, from 86.15% to 82.67%. Against that fairer score, the static model is ahead by only about 1 point.

### 3. The same problem appears in SS18

Training only on earlier weeks and forecasting SS18 clearance:

| Training rows | Rolling bias | Static bias |
|---|---:|---:|
| All earlier rows | +16.4% | +38.3% |
| Without SS17 | −6.2% | +6.8% |

This repeats the pattern without using validation data. Removing SS17 over-corrects the rolling model here, but this version had no earlier spring/summer clearance season left to learn from.

## Causes ruled out

| Possible cause | Finding |
|---|---|
| SS19 was a weak season | No. Its clearance sales are within about 2.5% of SS18. |
| Different product mix | No. Giving SS19 rows the SS18 average for the same category, channel and week gives a bias of only +1.6%. Using SS17 averages gives +44.0%. |
| Wrong response to 50% off | Not the main cause. The 50%-off bias falls to +2.2% with the same model once SS17 is removed. |

## A second, smaller problem: stock

The static model cannot see stock. Even without SS17, two errors cancel out:

- products with opening stock are forecast 11.9% too **low**;
- products with no opening stock are forecast about 24,000 units too **high**.

So its +2.4% total bias looks better than the model really is. The rolling model, which sees opening stock, does not show this to the same extent (+0.6% for products with opening stock). A season plan must therefore track stock week by week.

## Why SS17 is different

SS17 is the first simulated season. The generator sets each season's demand and deliveries from history before that season. For SS17 almost none existed: an earlier project report records only 363 prior receipt observations. This is the likely reason, but it was not tested by regenerating the data.

## Recommendation

1. **Leave SS17 out of forecast training**, and report results with and without it. Do not change the dataset. *Done: both versions are in `Elasticity_Modeling_Report.md`.*
2. **Treat the new validation scores as provisional.** The decision came partly from looking at validation, so those scores are slightly favourable. The SS18 check supports the choice independently.
3. **Keep the elasticity conclusions.** Leaving out SS17 changes each group's main estimate by 0.03 or less.
4. **Do not assume the test season will improve as much.** AW19 is autumn/winter, and the main distortion is in the spring/summer pattern.
5. **Next, test a full-season forecast** that updates stock and sales each week.

## Files

- `stage14/diagnose_overforecast.py` — run with `python -B stage14/diagnose_overforecast.py` (about 2.5 minutes)
- `overforecast_season_profile.csv`, `overforecast_refits.csv`, `overforecast_bias_by_season.csv`, `overforecast_mix_test.csv`
