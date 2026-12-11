# European Nights: Predicting the match vs. explaining the result

**Research question:** Do previous results and shots on target improve three-way forecasts? Separately, in matches that had a winner, did winners usually lead in shots on target or possession?

![Dark-blue two-panel chart: walk-forward log loss by round and winner lead counts for possession, total shots, and shots on target](outputs/model_and_match_stats.svg)

## 1. Forecasts: only information known before the matchday

Train on matchdays 1–3, predict the entire fourth round before seeing its results, then expand the training set and repeat through matchday 8. All three methods are evaluated against the **same 90 matches**. Knockouts are excluded because two-legged ties create different incentives.

| Model | Log loss ↓ | Multiclass Brier ↓ | Top-pick accuracy ↑ |
| --- | ---: | ---: | ---: |
| Expanding historical home/draw/away frequencies | 1.0320 | 0.6270 | 46.7% |
| Regularized attack/defense Poisson | **1.0026** | 0.5946 | 52.2% |
| Poisson + lagged shot-on-target form | 1.0079 | **0.5899** | **56.7%** |

**What changed?** The shot model made four more correct top picks than the score-only model, but its log loss rose by 0.0053. On league matchday 5, for example, it assigned just **3.3%** to Leverkusen beating Manchester City, down from **8.5%** in the score-only model. Leverkusen won **2–0**. The shot model also never made a draw its most likely outcome, despite 14 actual draws. A better top-pick count doesn't necessarily give better probabilities.

**How strong is the evidence?** The score model’s log-loss gain over base rate was 0.0294. A paired matchday bootstrap gives an exploratory interval of **−0.097 to +0.041** for score-model minus baseline log loss. For adding shots, the corresponding interval is **−0.030 to +0.049**. Both span zero, and five evaluation rounds are too few for precise inference. Treat this as a single-season backtest, not a proven gain. Club overlap across rounds is also not accounted for by the bootstrap.

**Model:** Each goal count is modeled with a log-link Poisson likelihood. Its expected count depends on the scoring club’s attack, the opponent’s tendency to concede, and a home effect. Ridge penalties keep team strengths from swinging wildly after only a few games. The second model adds the difference in each team’s shrunk historical shots-on-target margin. Penalties are fixed, not chosen by maximizing held-out results. The joint score grid gives home/draw/away likelihoods, checked for omitted probability mass. Independent goal counts and no domestic-league priors are deliberate simplifications.

## 2. Paired hypothesis test: shots on target vs. possession

Of 144 league matches, **119 had a winner**. The winner led in shots on target in **87/119 (73.1%)** and in possession in **72/119 (60.5%)**. An equal value does not count as a lead.

| Winner led in… | Matches |
| --- | ---: |
| Both measures | 61 |
| Shots on target only | 26 |
| Possession only | 11 |
| Neither | 21 |

- **Exact McNemar test:** The unit is a match, and the null is that the two ways to lead are equally common among discordant pairs. There were **26 vs. 11** discordant matches, giving a two-sided **p = 0.0201**. This conventional version assumes independent match pairs.
- **Matchday sensitivity:** Flipping the sign of the paired differences together within each of the eight matchdays gives **p = 0.03125** under the block symmetry assumption. The estimated gap is **+12.6 percentage points**; a matchday bootstrap gives an exploratory 95% interval of **+5.8 to +20.0 points**. The gap was positive in six rounds and zero in two. Eight blocks and clubs recurring across them limit both procedures.
- **Why not ANOVA?** The observations for the two metrics are matched, and the question is about binary lead indicators, not differences in mean possession or mean shot counts across independent groups. We still cannot infer that changing possession or shooting would cause a win: score state, team strength and tactics affect these full-match stats. None of the current match’s stats enter the pre-match forecast.

## 3. Network analysis: who receives the passes?

Aggregating completed passes by receiver gives a player share vector. **HHI = Σ share²**, and its reciprocal is the effective number of equally used receivers. Across **143** matches with two complete available passing-link sides, the median across team-matches was **11.19** effective receivers. The within-match possession gap had a modest positive Spearman association with the receiver-concentration gap (**ρ = 0.307**). In this sample, more possession was associated with *more* concentrated receivers, not necessarily a more distributed network. This statistic includes substitutions and does not adjust for formation, minutes, score state, or opponent; it is descriptive, not an individual-player rating.

## Reproduce

From the repository root:

```bash
python -m pip install -r research/requirements.txt
python research/extract_inputs.py
python -m unittest discover -s research -v
python research/run_study.py
```

- [Walkthrough notebook](walkthrough.ipynb): reproduce the tables and inspect large misses.
- [Python pipeline](run_study.py) and [SQLite lagged features](features.sql).
- [Match-level forecast ledger](outputs/forecast_ledger.csv), [one-vs-rest calibration bins](outputs/calibration_bins.csv), and [test summaries](outputs/findings.json). Sparse calibration bins are descriptive, not proof of well- or poorly-calibrated probabilities.
- [Tests](test_study.py) perturb future shots and future scores and verify earlier predictions do not change. They also check class orientation, probability sums, and identical test matches across models.
- Input provenance: the existing European Nights bundle, using [official UEFA season results](https://www.uefa.com/uefachampionsleague/news/029c-1e9a2f63fe2d-ebf9ad643892-1000--champions-league-all-the-fixtures-and-results/), official passing reports, and credited ESPN team summaries. The input extractor prints SHA-256 checksums.

**Next validation step:** Hold out a second season and add pre-kickoff domestic results or external strength ratings, followed by a genuine calibration comparison; do not refine the model and call the same 90 games a fresh test.
