CREATE TABLE matches(id INTEGER PRIMARY KEY,date TEXT,day INTEGER,stage TEXT,home TEXT,away TEXT,hg INTEGER,ag INTEGER);
CREATE TABLE players(match_id INTEGER,side TEXT,team TEXT,player_id INTEGER,player TEXT,role TEXT,jersey INTEGER,starter INTEGER,seconds INTEGER,goals INTEGER,on_target INTEGER,shots INTEGER,fouls INTEGER,fouls_won INTEGER,offsides INTEGER,yellow INTEGER,red INTEGER,completed INTEGER,attempted INTEGER,long_completed INTEGER,long_attempted INTEGER,medium_completed INTEGER,medium_attempted INTEGER,short_completed INTEGER,short_attempted INTEGER,PRIMARY KEY(match_id,player_id));
-- VIEWS
CREATE VIEW league_rank AS
WITH perspective AS (
 SELECT day,home AS team,hg AS gf,ag AS ga,0 AS away FROM matches WHERE day>0
 UNION ALL SELECT day,away,ag,hg,1 FROM matches WHERE day>0
), daily AS (
 SELECT *,CASE WHEN gf>ga THEN 3 WHEN gf=ga THEN 1 ELSE 0 END AS pts,
        gf-ga AS gd,(gf>ga) AS won,away*gf AS away_goals,away*(gf>ga) AS away_wins
 FROM perspective
), running AS (
 SELECT day,team,SUM(pts) OVER w AS pts,SUM(gd) OVER w AS gd,SUM(gf) OVER w AS gf,
 SUM(ga) OVER w AS ga,SUM(won) OVER w AS won,SUM(away_goals) OVER w AS away_goals,
 SUM(away_wins) OVER w AS away_wins
 FROM daily WINDOW w AS (PARTITION BY team ORDER BY day ROWS BETWEEN UNBOUNDED PRECEDING AND CURRENT ROW)
)
SELECT *,RANK() OVER(PARTITION BY day ORDER BY pts DESC,gd DESC,gf DESC,away_goals DESC,won DESC,away_wins DESC) AS rank
FROM running;

-- Role-adjusted ball involvement index, not a full-quality grade.
-- Bayesian smoothing with a fixed 75% prior and 12 prior passes stabilizes small samples.
CREATE VIEW player_rating AS
WITH eligible AS (
 SELECT *, attempted*5400.0/seconds AS pass90,(completed+9.)/(attempted+12.) AS accuracy,
       (shots+2.0*on_target+4.0*goals)*5400.0/seconds AS attack
 FROM players WHERE seconds>=1800 AND attempted IS NOT NULL AND role IN ('GOALKEEPER','DEFENDER','MIDFIELDER','FORWARD')
), ranks AS (
 SELECT *,
 CUME_DIST() OVER(PARTITION BY role ORDER BY pass90) AS v,
 CUME_DIST() OVER(PARTITION BY role ORDER BY accuracy) AS a,
 CUME_DIST() OVER(PARTITION BY role ORDER BY attack) AS x
 FROM eligible
)
SELECT match_id,player_id,ROUND(10*CASE WHEN role='GOALKEEPER' THEN .55*v+.45*a
 ELSE .40*v+.35*a+.25*x END,1) AS rating FROM ranks;
