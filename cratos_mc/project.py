import numpy as np
import pandas as pd

from .helpers import DAYS_PER_MONTH
from .simulation import Simulation


class Project:
    """Runs the Monte Carlo simulation.

    Each run:
      1. Decide which risks happen. A risk listed in another risk's 'Triggers Risk'
         column can only happen if one of the risks that trigger it happened.
      2. Project delay = sum of the critical risks' delays
                         + the longest single non-critical delay.
      3. Project cost  = sampled activity costs
                         + cost impact of the risks that happened
                         + standby cost (months each activity overruns x its $M/month rate).

    require_parent=False: triggered risks roll on their own probability instead.
    include_standby=False: leave the time-dependent cost out.
    """

    def __init__(self, name, activities, risks, n=10_000, seed=42,
                 require_parent=True, include_standby=True, warnings=None):
        self.name = name
        self.n = n
        self.sim = Simulation(seed)
        self.require_parent = require_parent
        self.include_standby = include_standby
        self.activities = self._order(activities, lambda a: a.wbs_id, lambda a: a.predecessors)
        self.risks = self._order(risks, lambda r: r.risk_id, lambda r: r.triggered_by)
        self._schedule()
        self.baseline_cost = sum(a.cost_most_likely for a in self.activities)
        self.warnings = list(warnings or []) + self._check_critical_flags()

    # ---- setup --------------------------------------------------------------
    @staticmethod
    def _order(items, get_id, get_parents):
        """Sort so everything comes after what it depends on; catch loops and typos."""
        by_id = {get_id(x): x for x in items}
        ordered, done, visiting = [], set(), set()

        def visit(key):
            if key in done:
                return
            if key in visiting:
                raise ValueError(f"Loop involving {key}")
            visiting.add(key)
            for parent in get_parents(by_id[key]):
                if parent not in by_id:
                    raise ValueError(f"{key} depends on unknown ID '{parent}'")
                visit(parent)
            done.add(key)
            ordered.append(by_id[key])

        for key in by_id:
            visit(key)
        return ordered

    def _schedule(self):
        """Baseline dates from durations and predecessors (an activity starts when its
        last predecessor finishes), and each activity's float: the months it could
        slip without moving the project finish."""
        dated = [a.baseline_start for a in self.activities if a.baseline_start is not None]
        if not dated:
            raise ValueError("No activity has a Baseline Start")
        self.start = min(dated)
        start, finish = {}, {}
        for a in self.activities:
            if a.baseline_start is None and not a.predecessors:
                raise ValueError(f"{a.wbs_id} needs a Baseline Start or a predecessor")
            earliest = [finish[p] for p in a.predecessors]
            if a.baseline_start is not None:
                earliest.append((a.baseline_start - self.start).days / DAYS_PER_MONTH)
            start[a.wbs_id] = max(earliest)
            finish[a.wbs_id] = (start[a.wbs_id] + a.duration
                                + a.forecast_delay_days / DAYS_PER_MONTH)
        self.duration = max(finish.values())

        latest = {a.wbs_id: self.duration for a in self.activities}
        for a in reversed(self.activities):
            length = finish[a.wbs_id] - start[a.wbs_id]
            for p in a.predecessors:
                latest[p] = min(latest[p], latest[a.wbs_id] - length)
        self.float_months = {k: latest[k] - finish[k] for k in latest}
        self.activity_dates = {k: (self.date_at(start[k]), self.date_at(finish[k])) for k in latest}

    def date_at(self, months):
        """Months after project start -> calendar date."""
        return self.start + pd.Timedelta(days=float(months) * DAYS_PER_MONTH)

    def _check_critical_flags(self):
        """Compare the Critical Path column with the schedule. The column always wins;
        this only points out rows worth a second look."""
        out = []
        for r in self.risks:
            zero_float = [w for w in r.affects if self.float_months[w] < 0.01]
            if zero_float and not r.critical:
                out.append(f"{r.risk_id} is marked not critical, but it hits {', '.join(zero_float)}, "
                           f"on the critical path (zero float)")
            elif r.critical and not zero_float:
                out.append(f"{r.risk_id} is marked critical, but nothing it hits is on the critical path")
        return out

    # ---- simulation ---------------------------------------------------------
    def _sample(self):
        """All random numbers, drawn once. Reusing them for every what-if means
        differences come from the risk being tested, not from luck."""
        n = self.n
        self._roll = {r.risk_id: self.sim.uniform_01(n) for r in self.risks}
        self._delay = {r.risk_id: r.sample_delay(self.sim, n) for r in self.risks}
        self._cost = {r.risk_id: r.sample_cost(self.sim, n) for r in self.risks}
        self.base_cost = sum(a.sample_cost(self.sim, n) for a in self.activities)

    def _which_happen(self, forced=None):
        """{risk_id: True/False for each run}. forced = {risk_id: True or False} overrides."""
        forced = forced or {}
        happened = {}
        for r in self.risks:                              # parents come before children
            if r.risk_id in forced:
                happened[r.risk_id] = np.full(self.n, forced[r.risk_id])
                continue
            hit = self._roll[r.risk_id] < r.probability
            if self.require_parent and r.triggered_by:
                hit &= np.any([happened[p] for p in r.triggered_by], axis=0)
            happened[r.risk_id] = hit
        return happened

    def _combine_delays(self, risks, happened):
        """Critical delays add up; of the non-critical ones only the longest counts."""
        critical, longest_other = np.zeros(self.n), np.zeros(self.n)
        for r in risks:
            d = self._delay[r.risk_id] * happened[r.risk_id]
            if r.critical:
                critical += d
            else:
                longest_other = np.maximum(longest_other, d)
        return critical + longest_other

    def _outcome(self, forced=None, without_impact_of=None):
        """(happened, project delay in months, risk cost $M, standby cost $M) for every run.
        without_impact_of: a risk ID whose own delay and cost are ignored, though it
        still sets off other risks."""
        happened = self._which_happen(forced)
        counted = [r for r in self.risks if r.risk_id != without_impact_of]
        delay = self._combine_delays(counted, happened)
        risk_cost = sum(self._cost[r.risk_id] * happened[r.risk_id] for r in counted)
        standby = np.zeros(self.n)
        if self.include_standby:
            for a in self.activities:
                standby += a.time_dependent_cost * self._combine_delays(a.risks, happened)
        return happened, delay, risk_cost, standby

    def run(self):
        """Run everything. Returns one row per run."""
        self._sample()
        happened, delay, risk_cost, standby = self._outcome()
        self.results = pd.DataFrame({
            "delay (months)": delay,
            "finish date": self.start + pd.to_timedelta((self.duration + delay) * DAYS_PER_MONTH, unit="D"),
            "base cost ($M)": self.base_cost,
            "risk cost ($M)": risk_cost,
            "standby cost ($M)": standby,
            "total cost ($M)": self.base_cost + risk_cost + standby,
            **{f"{r.risk_id} happened": happened[r.risk_id] for r in self.risks},
        }, index=pd.RangeIndex(1, self.n + 1, name="run"))
        self.ranking = self._rank_risks(happened, delay, risk_cost)
        return self.results

    def _rank_risks(self, happened, delay, risk_cost):
        """Replay the same runs with one risk changed at a time.
          own ...:           average drop if only this risk's own impact is removed (top 5 charts)
          with knock-ons:    average drop if the risk never happens, so nothing it sets off does either
          if it happens:     average rise if it goes from never to always, knock-ons included (tornado)
        'cost' here is the cost impact columns only, not standby cost."""
        rows = []
        for r in self.risks:
            _, delay_own, cost_own, _ = self._outcome(without_impact_of=r.risk_id)
            _, delay_off, cost_off, _ = self._outcome({r.risk_id: False})
            _, delay_on, cost_on, _ = self._outcome({r.risk_id: True})
            rows.append({
                "risk": r.risk_id, "name": r.name, "category": r.category,
                "critical path": r.critical,
                "chance": happened[r.risk_id].mean(),
                "own delay (months)": delay.mean() - delay_own.mean(),
                "own cost ($M)": risk_cost.mean() - cost_own.mean(),
                "delay with knock-ons (months)": delay.mean() - delay_off.mean(),
                "cost with knock-ons ($M)": risk_cost.mean() - cost_off.mean(),
                "delay if it happens (months)": delay_on.mean() - delay_off.mean(),
                "cost if it happens ($M)": cost_on.mean() - cost_off.mean(),
            })
        return pd.DataFrame(rows).set_index("risk")

    def top_risks(self, by, count=5):
        """Biggest risks by their own average 'delay' or 'cost', ignoring any with none."""
        column = {"delay": "own delay (months)", "cost": "own cost ($M)"}[by]
        ranked = self.ranking.sort_values(column, ascending=False)
        return ranked[ranked[column] > 0].head(count)

    # ---- printing -----------------------------------------------------------
    def summarize(self):
        df = self.results
        delay, cost = df["delay (months)"], df["total cost ($M)"]
        line = "=" * 78
        print(f"{line}\n{self.name}: {len(self.activities)} activities, "
              f"{len(self.risks)} risks, {self.n:,} runs\n{line}")
        for w in self.warnings:
            print(f"CHECK: {w}")

        print(f"\nPlan: {self.start.date()} to {self.date_at(self.duration).date()} "
              f"({self.duration:.1f} months), ${self.baseline_cost:.2f}M most likely cost")
        print(f"Runs with no delay at all: {(delay == 0).mean():.0%}")
        print(f"\n{'':<9}{'Delay (months)':>15}{'Finish date':>14}{'Total cost':>13}{'vs plan':>10}")
        for p in (10, 50, 80, 90):
            d, c = delay.quantile(p / 100), cost.quantile(p / 100)
            print(f"P{p:<8}{d:>15.1f}{str(self.date_at(self.duration + d).date()):>14}"
                  f"{f'${c:.2f}M':>13}{c - self.baseline_cost:>+10.2f}")
        print(f"{'Average':<9}{delay.mean():>15.1f}"
              f"{str(self.date_at(self.duration + delay.mean()).date()):>14}"
              f"{f'${cost.mean():.2f}M':>13}{cost.mean() - self.baseline_cost:>+10.2f}")
        print(f"\nAverage cost = activities ${df['base cost ($M)'].mean():.2f}M"
              f" + risks ${df['risk cost ($M)'].mean():.2f}M"
              f" + standby ${df['standby cost ($M)'].mean():.2f}M")

        for by, unit, add, given in (
                ("delay", "months", "own delay (months)", "delay if it happens (months)"),
                ("cost", "$M", "own cost ($M)", "cost if it happens ($M)")):
            print(f"\nTop 5 risks by {by} ({unit}; 'if happens' includes risks it sets off)")
            print(f"  {'':<6}{'chance':>7}{'average':>9}{'if happens':>12}  ")
            for rid, row in self.top_risks(by).iterrows():
                print(f"  {rid:<6}{row['chance']:>7.1%}{row[add]:>9.2f}{row[given]:>12.2f}  {row['name']}")
