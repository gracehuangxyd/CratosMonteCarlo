import numpy as np


class Simulation:
    """Random sampling. Every method returns n samples at once (one per run)."""

    def __init__(self, seed=None):
        self.rng = np.random.default_rng(seed)   # same seed = same results

    def uniform_01(self, n):
        """n random numbers between 0 and 1. A risk happens when its number is below its probability."""
        return self.rng.random(n)

    def triangular_sim(self, low, mode, high, n):
        return self.rng.triangular(low, mode, high, n)

    def pert_sim(self, low, mode, high, n, lamb=4):
        # PERT = a rescaled Beta distribution
        alpha = 1 + lamb * (mode - low) / (high - low)
        beta = 1 + lamb * (high - mode) / (high - low)
        return low + self.rng.beta(alpha, beta, n) * (high - low)

    def uniform_sim(self, low, high, n):
        return self.rng.uniform(low, high, n)

    def lognormal_sim(self, low, mode, high, n):
        if mode <= 0:
            return self.triangular_sim(low, mode, high, n)
        mu = np.log(mode)
        sigma = (np.log(high / low) / (2 * 1.645) if low > 0
                 else np.log(high / mode) / 1.645)
        return self.rng.lognormal(mu, sigma, n)

    def three_point(self, low, mode, high, distribution, n):
        """Sample from a low / most likely / high estimate, as written in the spreadsheet."""
        if not low <= mode <= high:
            raise ValueError(f"Estimate must go low <= most likely <= high, got {low}, {mode}, {high}")
        if high == low:                   # no range (e.g. 0/0/0 cost on a delay-only risk)
            return np.full(n, float(mode))
        d = distribution.strip().lower()
        if d == "triangular":
            return self.triangular_sim(low, mode, high, n)
        if d == "pert":
            return self.pert_sim(low, mode, high, n)
        if d == "uniform":
            return self.uniform_sim(low, high, n)
        if d == "lognormal":
            return self.lognormal_sim(low, mode, high, n)
        raise ValueError(f"Unknown distribution: {distribution}")
