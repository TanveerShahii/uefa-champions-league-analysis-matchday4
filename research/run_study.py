"""Walk-forward UCL study. python research/run_study.py regenerates research/outputs."""
from __future__ import annotations

import argparse
import json
from itertools import product
from pathlib import Path
import sqlite3
import numpy as np
import pandas as pd
from scipy.optimize import minimize
from scipy.stats import binomtest, poisson, spearmanr
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

HERE = Path(__file__).resolve().parent
MODELS = ("Base rate", "Score Poisson", "Score + shot form")
OUTCOMES = ("Home win", "Draw", "Away win")
WARMUP = 3
CLUB_PENALTY = 5.0  # fixed before any evaluation; no held-out hyperparameter fitting
SHOT_PENALTY = 10.0


def load_inputs(path: Path):
    matches = pd.read_csv(path / "matches.csv")
    sides = pd.read_csv(path / "team_match.csv")
    edges = pd.read_csv(path / "passing_edges.csv")
    assert matches.id.is_unique
    assert not sides.duplicated(["match_id", "side"]).any()
    assert set(sides.match_id) == set(matches.id)
    assert sides.groupby("match_id").size().eq(2).all()
    assert set(sides.side) == {"home", "away"}
    league = matches[matches.stage.eq("league-phase")].copy().sort_values(["day", "date_utc", "id"])
    assert league.groupby("day").size().to_dict() == {i: 18 for i in range(1, 9)}
    assert sides[sides.match_id.isin(league.id)][["possessionPct","shotsOnTarget","totalShots"]].notna().all().all()
    assert pd.concat([league[["day", "home"]].rename(columns={"home": "club"}),
                      league[["day", "away"]].rename(columns={"away": "club"})]).groupby(["day","club"]).size().eq(1).all()
    return matches, sides, edges, league


def add_lagged(league, matches, sides):
    with sqlite3.connect(":memory:") as db:
        matches.to_sql("matches", db, index=False)
        sides.to_sql("team_match", db, index=False)
        lagged = pd.read_sql_query((HERE / "features.sql").read_text(), db)
    assert len(lagged) == 2 * len(league)
    assert (lagged.last_source_round.fillna(0) < lagged.day).all()
    assert (lagged.prior_matches == lagged.day - 1).all()
    # Shrink a short history toward zero; scale per three differential shots on target.
    lagged["shot_form"] = lagged.prior_net_sot / (lagged.prior_matches + 3) / 3
    wide = lagged.pivot(index="id", columns="side", values="shot_form")
    return league.merge((wide.home - wide.away).rename("shot_gap"), on="id", validate="one_to_one")


def outcome(gf, ga):
    return np.where(gf > ga, 0, np.where(gf == ga, 1, 2))


def design(frame, clubs, with_shots):
    n, k = len(frame), len(clubs)
    h = frame.home.map(clubs).to_numpy()
    a = frame.away.map(clubs).to_numpy()
    i = np.arange(n)
    xh = np.zeros((n, 2 + 2*k + int(with_shots)))
    xa = xh.copy()
    xh[:, 0] = xa[:, 0] = 1
    xh[:, 1] = 1  # home effect, applies to home goals only
    xh[i, 2+h] = xa[i, 2+a] = 1  # attack
    xh[i, 2+k+a] = xa[i, 2+k+h] = 1  # opponent's defensive concession tendency
    if with_shots:
        xh[:, -1] = frame.shot_gap
        xa[:, -1] = -frame.shot_gap
    return xh, xa


def fit_poisson(train, clubs, with_shots):
    x = np.vstack(design(train, clubs, with_shots))
    y = np.r_[train.hg.to_numpy(), train.ag.to_numpy()]
    ridge = np.r_[0, 0.5, np.repeat(CLUB_PENALTY, 2*len(clubs)),
                  [SHOT_PENALTY] if with_shots else []]

    def loss(b):
        xb = x @ b
        mu = np.exp(xb)
        return float((mu-y*xb).sum()+0.5*np.dot(ridge*b,b)), x.T@(mu-y)+ridge*b

    fit = minimize(loss, np.zeros(x.shape[1]), jac=True, method="L-BFGS-B",
                   bounds=[(-3, 3)]*x.shape[1], options={"ftol":1e-12,"gtol":1e-7})
    if not fit.success:
        raise RuntimeError(fit.message)
    return fit.x


def probabilities(lh, la):
    goals = np.arange(31)
    mass = poisson.pmf(goals, lh)[:, None] * poisson.pmf(goals, la)[None, :]
    if not np.isclose(mass.sum(), 1.0, atol=1e-6, rtol=0):
        raise ValueError("Score grid omitted non-negligible probability mass")
    ans = np.array([np.tril(mass, -1).sum(), np.trace(mass), np.triu(mass, 1).sum()])
    return ans/ans.sum()


def walk_forward(frame):
    clubs = {c:i for i,c in enumerate(sorted(set(frame.home)|set(frame.away)))}
    ledger = []
    for day in range(WARMUP+1, 9):
        train = frame[frame.day.lt(day)]
        test = frame[frame.day.eq(day)]
        assert pd.to_datetime(train.date_utc, utc=True).max() < pd.to_datetime(test.date_utc, utc=True).min()
        prior = np.bincount(outcome(train.hg, train.ag), minlength=3) + 1
        predictions = [np.tile(prior/prior.sum(), (len(test), 1))]
        for with_shots in (False, True):
            b = fit_poisson(train, clubs, with_shots)
            xh, xa = design(test, clubs, with_shots)
            predictions.append(np.stack([probabilities(h, a) for h,a in zip(np.exp(xh@b), np.exp(xa@b))]))
        y = outcome(test.hg, test.ag)
        for model,probs in zip(MODELS,predictions):
            assert np.allclose(probs.sum(axis=1),1) and np.all(probs>0)
            for match,actual,p in zip(test.itertuples(),y,probs):
                v = np.eye(3)[actual]
                ledger.append(dict(match_id=match.id,round=day,kickoff_utc=match.date_utc,train_matches=len(train),
                                   model=model,home=match.home,away=match.away,actual=OUTCOMES[actual],
                                   p_home=p[0],p_draw=p[1],p_away=p[2],loss=-np.log(p[actual]),
                                   brier=np.square(p-v).sum(),correct=int(np.argmax(p)==actual)))
    return pd.DataFrame(ledger)


def paired_uncertainty(ledger, seed=2026):
    """Resample complete matchdays; preserves within-round shared dependencies."""
    ranks = ledger.pivot(index=["round","match_id"],columns="model",values="loss")
    rng = np.random.default_rng(seed)
    rounds = ranks.index.get_level_values("round").unique()
    samples = rng.integers(0,len(rounds),size=(10000,len(rounds)))
    results = {}
    for model, baseline in (("Score Poisson","Base rate"),("Score + shot form","Score Poisson"),
                            ("Score + shot form","Base rate")):
        by_day = (ranks[model]-ranks[baseline]).groupby(level="round").mean()
        interval = np.quantile(by_day.to_numpy()[samples].mean(axis=1), [0.025,0.975])
        results[f"{model} minus {baseline}"] = {
            "delta": float(by_day.mean()), "round_bootstrap_95": interval.tolist(),
            "round_deltas": {str(i):float(v) for i,v in by_day.items()}}
    return results


def context(league, sides, edges):
    stats = sides.pivot(index="match_id", columns="side",
                        values=["possessionPct","shotsOnTarget","totalShots"])
    decided = league[league.hg.ne(league.ag)].set_index("id")
    winner_home = decided.hg.gt(decided.ag)
    result = {}
    signs = {}
    for var in ["possessionPct","totalShots","shotsOnTarget"]:
        paired = stats.loc[decided.index, var]
        hg, ag = paired.home, paired.away
        signed = (hg-ag)*np.where(winner_home,1,-1)
        signs[var] = signed
        result[var] = {"more":int((signed>0).sum()),"equal":int((signed==0).sum()),
                       "less":int((signed<0).sum()),"decisive_matches":len(decided)}
    # McNemar compares binary indicators within the same match; a tie is not a lead.
    sot_lead = signs["shotsOnTarget"].gt(0)
    possession_lead = signs["possessionPct"].gt(0)
    sot_only = int((sot_lead & ~possession_lead).sum())
    possession_only = int((possession_lead & ~sot_lead).sum())
    pairs = sot_lead.astype(int)-possession_lead.astype(int)
    blocks = pd.DataFrame({"delta":pairs,"round":decided.day}).groupby("round").delta.agg(["sum","size"])
    flips = np.array(list(product((-1,1), repeat=len(blocks))))
    observed = float(pairs.mean())
    permuted = (flips @ blocks["sum"].to_numpy()) / len(decided)
    rng = np.random.default_rng(2026)
    draws = rng.integers(0,len(blocks),size=(10000,len(blocks)))
    boot = blocks["sum"].to_numpy()[draws].sum(axis=1) / blocks["size"].to_numpy()[draws].sum(axis=1)
    result["paired_tests"] = {
       "both_led":int((sot_lead & possession_lead).sum()),
       "neither_led":int((~sot_lead & ~possession_lead).sum()),
       "shots_on_target_only":sot_only,"possession_only":possession_only,
       "lead_rate_difference":observed,
       "mcnemar_exact_two_sided_p":float(binomtest(sot_only,sot_only+possession_only).pvalue) if sot_only+possession_only else 1.0,
       "matchday_sign_flip_two_sided_p":float(np.mean(np.abs(permuted)>=abs(observed)-1e-12)),
       "matchday_bootstrap_95":np.quantile(boot,[.025,.975]).tolist(),
       "round_differences":{str(k):float(row["sum"]/row["size"]) for k,row in blocks.iterrows()}}
    # For each team-match, measure HHI across receivers using official completed passing links.
    rec = edges[edges.match_id.isin(league.id)].groupby(["match_id","side","to_jersey"],as_index=False).num.sum()
    rec["share"] = rec.num / rec.groupby(["match_id","side"]).num.transform("sum")
    hhi = rec.assign(sq=rec.share**2).groupby(["match_id","side"]).sq.sum().rename("hhi")
    combined = sides.set_index(["match_id","side"]).join(hhi,how="inner").reset_index()
    pool = combined.pivot(index="match_id", columns="side",values=["hhi","possessionPct"]).dropna()
    combined = combined[combined.match_id.isin(pool.index)]
    assert len(combined) == 2*len(pool) and len(pool) > 100
    hdiff = pool[("hhi","home")]-pool[("hhi","away")]
    pdiff = pool[("possessionPct","home")]-pool[("possessionPct","away")]
    result["receiver_concentration"] = {"matches":len(pool),
       "spearman_with_possession_gap":float(spearmanr(hdiff,pdiff).statistic),
       "median_effective_receivers":float((1/combined.hhi).median())}
    return result


def reliability(ledger):
    rows=[]
    for name, subset in ledger.groupby("model",sort=False):
        for label,col in zip(OUTCOMES,("p_home","p_draw","p_away")):
            for lo,hi in zip([0,.2,.4,.6,.8],[.2,.4,.6,.8,1]):
                b=subset[subset[col].ge(lo)&subset[col].lt(hi)]
                if len(b):
                    rows.append((name,label,lo,hi,len(b),b[col].mean(),b.actual.eq(label).mean()))
    return pd.DataFrame(rows,columns=["model","outcome","lower","upper","n","mean_probability","observed_fraction"])


def make_chart(scores, ledger, ctxt, out):
    plt.rcParams.update({"font.family":"DejaVu Sans","font.size":10,"text.color":"#e6eeff",
        "axes.labelcolor":"#ccdbf5","xtick.color":"#ccdbf5","ytick.color":"#ccdbf5",
        "axes.facecolor":"#101d36","figure.facecolor":"#0b1529","axes.edgecolor":"#4d6686",
        "svg.hashsalt":"ucl-2025-26-study","svg.fonttype":"none"})
    c=["#90a8c9","#60e0da","#ffc87a"]
    fig,ax=plt.subplots(1,2,figsize=(12,4.4),layout="constrained")
    fig.suptitle("EUROPEAN NIGHTS  /  Before kickoff vs. after the match",fontsize=17,fontweight="bold")
    for m,color in zip(MODELS,c):
        y=ledger[ledger.model.eq(m)].groupby("round").loss.mean()
        ax[0].plot(y.index,y.values,marker="o",color=color,label=f"{m} ({scores.loc[m,'log_loss']:.3f})")
    ax[0].set(title="Out-of-sample performance by round",xlabel="League matchday",ylabel="Log loss (lower is better)",xticks=range(4,9))
    ax[0].legend(frameon=False,labelcolor="#e6eeff",fontsize=9)
    fields=["possessionPct","totalShots","shotsOnTarget"]
    labels=["Possession","Total shots","Shots on target"]
    left=np.zeros(3)
    for k,color in zip(["more","equal","less"],["#60e0da","#7e97b8","#ffc87a"]):
        counts=np.array([ctxt[f][k] for f in fields])
        ax[1].barh(labels,counts,left=left,color=color,label=k.capitalize())
        for i,(x,n) in enumerate(zip(left,counts)):
            if n>=7:
                ax[1].text(x+n/2,i,str(n),ha="center",va="center",color="#0b1529",fontweight="bold")
        left+=counts
    ax[1].set_ylim(3.07,-.55)
    ax[1].set(title="Did the winner lead the match statistic?",xlabel="Decisive league matches")
    ax[1].legend(frameon=False,labelcolor="#e6eeff",fontsize=9,ncol=3,loc="lower right")
    for a in ax:
        a.grid(axis="x" if a is ax[1] else "y",alpha=.16)
        a.set_axisbelow(True)
    fig.savefig(out/"model_and_match_stats.svg",metadata={"Date":None})
    plt.close(fig)


def run(data,output):
    matches,sides,edges,league=load_inputs(data)
    features=add_lagged(league,matches,sides)
    ledger=walk_forward(features)
    assert ledger.groupby("model").size().eq(90).all()
    scores=ledger.groupby("model",sort=False).agg(matches=("loss","size"),log_loss=("loss","mean"),
                    brier=("brier","mean"),accuracy=("correct","mean"))
    ctxt=context(league,sides,edges)
    out={"league_matches":len(league),"evaluation_matches":90,"metrics":scores.to_dict("index"),
         "comparisons":paired_uncertainty(ledger),"descriptive":ctxt,
         "test_class_counts":ledger[ledger.model.eq(MODELS[0])].actual.value_counts().to_dict()}
    output.mkdir(parents=True,exist_ok=True)
    (output/"findings.json").write_text(json.dumps(out,indent=2)+"\n")
    ledger.to_csv(output/"forecast_ledger.csv",index=False,float_format="%.8f")
    reliability(ledger).to_csv(output/"calibration_bins.csv",index=False,float_format="%.8f")
    make_chart(scores,ledger,ctxt,output)
    print(scores.round(4).to_string())
    return out


if __name__ == "__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data",type=Path,default=HERE/"data")
    parser.add_argument("--output",type=Path,default=HERE/"outputs")
    args=parser.parse_args()
    run(args.data,args.output)
