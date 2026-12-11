-- Within the league phase, a club plays once per round.
-- League matchdays are prediction batches, so every feature is known before the round.
WITH observations AS (
  SELECT m.id, m.day, m.date_utc, m.home AS team, m.away AS opponent,
         'home' AS side, h.shotsOnTarget AS shots_for, a.shotsOnTarget AS shots_against
  FROM matches AS m
  JOIN team_match AS h ON h.match_id=m.id AND h.side='home'
  JOIN team_match AS a ON a.match_id=m.id AND a.side='away'
  WHERE m.stage='league-phase'
  UNION ALL
  SELECT m.id, m.day, m.date_utc, m.away, m.home,
         'away', a.shotsOnTarget, h.shotsOnTarget
  FROM matches AS m
  JOIN team_match AS h ON h.match_id=m.id AND h.side='home'
  JOIN team_match AS a ON a.match_id=m.id AND a.side='away'
  WHERE m.stage='league-phase'
)
SELECT id, day, team, opponent, side,
       COUNT(*) OVER prior_rounds AS prior_matches,
       COALESCE(SUM(shots_for-shots_against) OVER prior_rounds,0) AS prior_net_sot,
       MAX(day) OVER prior_rounds AS last_source_round
FROM observations
WINDOW prior_rounds AS (PARTITION BY team ORDER BY day ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
ORDER BY day,id,side;
