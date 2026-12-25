from .helpers import _date, _ids, _num, _text


class Activity:
    """One level-2 row of the 'Gasifcation WBS' tab.

    The duration is fixed (the tab gives one number, not a range). Its cost is
    sampled from the low / most likely / high range. Risks add delay on top."""

    def __init__(self, wbs_id, name, duration, baseline_start=None, forecast_delay_days=0,
                 cost_low=0, cost_most_likely=0, cost_high=0,
                 predecessors=None, distribution="Triangular", time_dependent_cost=0):
        self.wbs_id = wbs_id                              # A
        self.name = name                                  # D
        self.baseline_start = baseline_start              # E  only filled in when there is no predecessor
        self.duration = duration                          # G  months
        self.forecast_delay_days = forecast_delay_days    # H  known delay, separate from risks
        self.cost_low = cost_low                          # L  $M
        self.cost_most_likely = cost_most_likely          # M  $M
        self.cost_high = cost_high                        # N  $M
        self.predecessors = predecessors or []            # O  WBS IDs that must finish first
        self.distribution = distribution                  # Q
        self.time_dependent_cost = time_dependent_cost    # R  $M per month past the planned duration
        self.risks = []                                   # filled in by link_risks

    @classmethod
    def from_row(cls, row, default_distribution="Triangular"):
        # This header is a whole sentence in the workbook, so match on how it starts
        rate_column = next(c for c in row.index if str(c).startswith("Time-dependent cost"))
        return cls(
            wbs_id=str(row["WBS ID"]).strip(),
            name=_text(row["Name"]),
            baseline_start=_date(row["Baseline Start"]),
            duration=_num(row["Duration (months)"]),
            forecast_delay_days=_num(row["Forecast Delay (days)"]),
            cost_low=_num(row["Cost low ($M)"]),
            cost_most_likely=_num(row["Cost most likely ($M)"]),
            cost_high=_num(row["Cost high ($M)"]),
            predecessors=_ids(row["Predecessor"]),
            distribution=_text(row["Distribution"]) or default_distribution,
            time_dependent_cost=_num(row[rate_column]),
        )

    def sample_cost(self, sim, n):
        """n sampled base costs ($M), before any risks."""
        return sim.three_point(self.cost_low, self.cost_most_likely,
                               self.cost_high, self.distribution, n)

    def __repr__(self):
        return f"Activity({self.wbs_id}, {self.name})"
