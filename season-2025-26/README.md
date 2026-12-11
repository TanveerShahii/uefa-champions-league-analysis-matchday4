# European Nights · Champions League 2025/26

An interactive match and season atlas backed by **Python and SQLite**. Pick any of the 36 clubs, switch between both teams in a fixture, or compare league rank trajectories across eight matchdays. The pitch is a positional schematic. It is not optical tracking or a claim about an exact formation.

## Coverage

- **189 completed matches**, league phase through the final, and **655 football goals**. Qualifiers are excluded; shootout kicks are stored separately.
- **378 team-match rows**: possession, shots, shots on target, passes, corners, fouls, saves, cards, tackles, interceptions and offsides, as reported by ESPN. Source metrics may have different definitions from UEFA.
- **5,849 player appearances** and **5,849 paired pass attempt/completion totals** parsed from 189 official UEFA passing reports. Seven appearances have length buckets that do not reconcile, so the split is left blank rather than forced.
- **44,558 verified nonzero player-to-player pass links**. Links are published only when the relevant matrix row reconciles to the reported completed-pass total; the screen shows the strongest links between starters.
- Includes player minutes, goals, shots, shots on target and discipline. It does not claim licensed third-party ratings, xG, or tracking positions.

## Reproduce

Unzip the source and data bundle. With Python 3 installed, run:

```bash
python3 build.py
```

Open `dist/index.html` in a browser. It is self-contained: no package install, server, Internet connection, or account is required to use the dashboard. `analysis.sql` contains the schema, team-perspective CTE, running totals, rank by matchday, and role-relative player involvement index. The build checks fixture coverage, one row per appearance, matchday counts, league points reconciliation, and the final's score and shootout.

To regenerate the normalized CSVs, use `fetch_passing.py` with the pinned player snapshot and a cache directory. Then run `python3 build.py --sources SOURCE_DIR --uefa-html UEFA_RESULTS_HTML --passing-cache PDF_CACHE`. This optional acquisition step requires curl, Poppler (`pdftotext`), the three linked upstream CSVs and the UEFA results HTML. Raw report PDFs are not redistributed.

## Player index and standings

This is an **involvement index**, not a universal measure of performance. Python normalizes match logs, passing data and player minutes; SQL computes role-specific percentile ranks for passes per 90, accuracy with a fixed 75% prior worth 12 passes, and shot/goal output per 90. The outfield blend is 40% volume, 35% accuracy, 25% shooting contribution; the goalkeeper blend is 55% volume and 45% accuracy. Only appearances of at least 30 minutes with a supported role and passing data are scored. It favors on-ball activity and cannot grade pressing, defending, saves, creativity or tactical impact. It uses the full-season cohort and is descriptive, not a prediction available before kickoff.

League positions use score-derived tie-breaks through away wins. The chart retains shared ranks if those tie-breaks do not separate clubs; it does not apply later official criteria such as opponents' collective results, discipline, or club coefficient.

## Sources and attribution

- [UEFA season results](https://www.uefa.com/uefachampionsleague/news/029c-1e9a2f63fe2d-ebf9ad643892-1000--champions-league-all-the-fixtures-and-results/) and per-match player summary and passing distribution reports. Example: [the final passing matrix](https://www.uefa.com/newsfiles/UCL/2026/2047742_TPD.pdf).
- [ESPN scoreboard](https://site.api.espn.com/apis/site/v2/sports/soccer/uefa.champions/scoreboard?dates=20250901-20260531&limit=1000) and ESPN match-summary team statistics.
- The acquisition snapshots for ESPN matches/team stats and UEFA player match stats were obtained from [Yan Zhuang's reproducible 2025/26 dataset](https://github.com/yanz026/champions-league-2025-26-eda/tree/8df2ed874c04532de3b78ab215aec86d9f0d498a/data/processed), pinned at the linked commit. Its MIT notice is included in the archive. This project adds its own UEFA passing parser, SQL transformations and visualizations on top of the attributed data.
