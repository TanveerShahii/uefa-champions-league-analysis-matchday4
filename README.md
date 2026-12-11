# European Nights | Champions League 2025/26

An interactive football analytics project covering the completed Champions League season. **Python** ingests and validates the data; **SQLite** reconstructs standings and calculates a role-relative on-ball involvement index. The browser renders the pitch, player details and interactive charts.

## New: Python + SQL modeling study

**[Read the findings and tests](research/README.md)** · [Jupyter walkthrough](research/walkthrough.ipynb) · [Forecast ledger](research/outputs/forecast_ledger.csv)

On 90 walk-forward forecasts, adding lagged shot form improved top-pick accuracy from **52.2% to 56.7%**, but slightly worsened log loss. A separate same-match hypothesis test found that winners led in shots on target **73.1%** of the time versus **60.5%** for possession. The report explains what these results can and cannot establish.

![Out-of-sample forecasting performance and winner match-stat counts](research/outputs/model_and_match_stats.svg)


![Passing network for the 2025/26 Champions League final: Vitinha completes 146 of 151 passes](european-nights-passing-preview.svg)

**[Download the interactive dashboard](https://github.com/TanveerShahii/uefa-champions-league-analysis-matchday4/raw/refs/heads/main/european-nights-2025-26.html)** and open it in a browser. **[Download the reproducible project bundle](https://github.com/TanveerShahii/uefa-champions-league-analysis-matchday4/raw/refs/heads/main/european-nights-2025-26.zip)** for Python, SQL, normalized match data, and the full methods and source notes. The HTML works offline and needs no account or installation.

## Explore

- **Match room:** switch between 36 clubs and 189 fixtures. Switch home and away on the pitch to see the starting XI and strongest verified passing links.
- **Player detail:** inspect minutes, completed and attempted passes, pass length splits, shooting and discipline. The custom involvement index is explicitly separate from official statistics.
- **League race:** compare two clubs' rank paths across eight matchdays and scrub through the table.
- **Data quality:** 189 completed matches, 378 team-match summaries, 5,849 player appearances with passing totals, and 44,558 reconciled directional pass links. Qualifiers and shootout kicks are not part of the 655 football goals. Missing length buckets are left blank.

Try **PSG → Final → Vitinha**. The [official passing report](https://www.uefa.com/newsfiles/UCL/2026/2047742_TPD.pdf) has him at **146 completed of 151 attempted**. The lines represent recorded passes between players; the pitch locations are schematic, not tracking coordinates.

## Rebuild

Browse the [Python pipeline](season-2025-26/build.py), [SQLite analysis](season-2025-26/analysis.sql), and [detailed methods](season-2025-26/README.md) directly in the repository.

Extract the bundle, then run `python3 build.py`. It rebuilds the offline dashboard from the bundled CSVs with only the Python standard library. The bundle includes the SQLite queries, data coverage rules, and the optional official report ingestion tools. The score is descriptive of on-ball involvement, not a claim about all-around performance or a prediction.

Sources: [UEFA season results](https://www.uefa.com/uefachampionsleague/news/029c-1e9a2f63fe2d-ebf9ad643892-1000--champions-league-all-the-fixtures-and-results/), UEFA player and passing reports, and ESPN team-match stats. The ESPN and UEFA player snapshots are credited to [Yan Zhuang's open repository](https://github.com/yanz026/champions-league-2025-26-eda/tree/8df2ed874c04532de3b78ab215aec86d9f0d498a), with its MIT notice included in the bundle. This is an independent portfolio project.

The original [Matchday 4 notebook](uefa-champions-league-analysis.ipynb) and its datasets remain in the repository. [Original project notes](https://github.com/TanveerShahii/uefa-champions-league-analysis-matchday4/blob/6c9ba451da2e0e8e1eb5588e95832c220aac8ce5/README.md).
