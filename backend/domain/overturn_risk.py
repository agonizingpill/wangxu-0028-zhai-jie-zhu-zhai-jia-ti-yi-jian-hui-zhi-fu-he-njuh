"""Beta-Binomial estimate that a current endorsement will later be overturned.

A continuity-corrected share of overturned cases gives the kind-level prior
mean. The kind-level binomial sampling variance is subtracted from the
observed era variance to learn a Beta prior strength. A known submitter's
own cases partially pool toward that prior; a brand-new submitter has no
cases, so only the prior is reported and the caller flags the missing track
record. All sampling uses a fixed seed so a stored basis stays reproducible.
"""
import numpy as np

PRIOR_SAMPLE_SIZE = 12000
SEED = 2802


def _share(rows):
    total = len(rows)
    overturned = sum(1 for row in rows if row["result"] == "overturned")
    # Continuity correction (0.5 prior successes/failures).
    mean = (overturned + 0.5) / (total + 1.0)
    return overturned, total, mean


def _era_rates(rows, eras):
    rates = []
    for era in eras:
        subset = [row for row in rows if row["era_ref"] == era]
        if subset:
            _, _, mean = _share(subset)
            rates.append(mean)
    return rates


def kind_prior(conn, entry_kind):
    """Return (prior_mean, prior_strength) for an entry kind."""
    rows = conn.execute(
        "SELECT era_ref,result FROM review_history_cases WHERE entry_kind=%s ORDER BY id",
        (entry_kind,),
    ).fetchall()
    if not rows:
        # No evidence at all: uninformative Beta(0.5, 0.5) style weak prior.
        return 0.5, 1.0
    _, _, global_mean = _share(rows)
    totals = len(rows)
    noise = global_mean * (1.0 - global_mean) / totals
    eras = sorted({row["era_ref"] for row in rows})
    rates = _era_rates(rows, eras)
    if len(rates) >= 2:
        observed_variance = float(np.var(rates, ddof=1))
        latent_variance = max(observed_variance - noise, 0.002)
        strength = float(np.clip(global_mean * (1.0 - global_mean) / latent_variance - 1.0, 1.0, 40.0))
    else:
        strength = 2.0
    return float(global_mean), strength


def assess(conn, *, entry_kind, submitter_ref):
    """Build the overturn-risk snapshot for a receipt under review."""
    prior_mean, strength = kind_prior(conn, entry_kind)
    alpha0 = max(strength * prior_mean, 0.5)
    beta0 = max(strength * (1.0 - prior_mean), 0.5)

    own_rows = []
    has_track_record = False
    if entry_kind == "proxy" and submitter_ref:
        own_rows = submitter_cases_rows(conn, submitter_ref)
        has_track_record = bool(own_rows)

    overturned_own = sum(1 for row in own_rows if row["result"] == "overturned")
    upheld_own = len(own_rows) - overturned_own
    alpha = alpha0 + overturned_own
    beta = beta0 + upheld_own

    rng = np.random.default_rng(SEED)
    samples = rng.beta(alpha, beta, PRIOR_SAMPLE_SIZE)
    lo, hi = np.quantile(samples, [0.05, 0.95])
    posterior_mean = float(alpha / (alpha + beta))

    # Recent era evidence: proxy overturns have been rising in later batches.
    recent_rows = conn.execute(
        "WITH latest AS (SELECT max(era_ref) AS era_ref FROM review_history_cases WHERE entry_kind=%s) "
        "SELECT c.result FROM review_history_cases c JOIN latest l ON c.era_ref=l.era_ref "
        "WHERE c.entry_kind=%s",
        (entry_kind, entry_kind),
    ).fetchall()
    recent_overturned, recent_total, recent_mean = (
        _share(recent_rows) if recent_rows else (0, 0, None)
    )

    return {
        "entry_kind": entry_kind,
        "submitter_ref": submitter_ref,
        "submitter_track_record": has_track_record,
        "kind_prior_mean": prior_mean,
        "prior_strength": strength,
        "submitter_cases": len(own_rows),
        "submitter_overturned": overturned_own,
        "posterior_overturn_mean": posterior_mean,
        "interval90": [float(lo), float(hi)],
        "recent_era_overturn_mean": recent_mean,
        "recent_era_cases": recent_total,
        "recent_era_overturned": recent_overturned,
        "fixed_seed": SEED,
    }


def submitter_cases_rows(conn, submitter_ref):
    return conn.execute(
        "SELECT result FROM review_history_cases WHERE submitter_ref=%s ORDER BY id",
        (submitter_ref,),
    ).fetchall()
