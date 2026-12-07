"""Estimate floor-level completeness with partial empirical Bayes pooling."""
import numpy as np


def completeness(history, counts):
    totals = np.array([row["eligible"] for row in history], dtype=float)
    responses = np.array([row["confirmed"] for row in history], dtype=float)
    rates = (responses + .5) / (totals + 1)
    global_mean = float(rates.mean())
    noise = float(np.mean(rates * (1-rates) / totals))
    latent_variance = max(float(rates.var(ddof=1)) - noise, .002)
    strength = float(np.clip(global_mean*(1-global_mean)/latent_variance - 1, 2, 30))
    model = {}
    rng = np.random.default_rng(2801)
    for row in counts:
        subgroup = [rate for rate, item in zip(rates, history, strict=True) if item["floor_band"] == row["band"]]
        band_mean = (sum(subgroup) + 4 * global_mean) / (len(subgroup) + 4)
        alpha = float(strength*band_mean + row["confirmed"])
        beta = float(strength*(1-band_mean) + row["eligible"] - row["confirmed"])
        samples = rng.beta(alpha, beta, 12000)
        lo, hi = np.quantile(samples, [.05, .95])
        model[row["band"]] = {"eligible": row["eligible"], "confirmed": row["confirmed"],
                               "prior_mean": float(band_mean), "alpha": alpha, "beta": beta,
                               "posterior_mean": alpha/(alpha+beta), "interval90": [float(lo), float(hi)]}
    return {"global_prior_mean": global_mean, "prior_strength": strength, "bands": model}
