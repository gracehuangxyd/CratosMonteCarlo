from .helpers import _bool, _ids, _num, _text


class Risk:
    """One row of the 'GasificationRisksNew' tab.

    Cost impact and delay impact are sampled separately: a risk can have
    one, the other, both, or neither (it only sets off other risks)."""

    def __init__(self, risk_id, name, category, probability, affects, critical, triggers,
                 cost_low=0, cost_most_likely=0, cost_high=0,
                 delay_low=0, delay_most_likely=0, delay_high=0,
                 distribution="Triangular"):
        self.risk_id = risk_id                              # A
        self.name = name                                    # B
        self.category = category                            # C
        self.probability = probability                      # E, or D where E is blank (0 to 1)
        self.affects = affects                              # G  WBS IDs this risk hits
        self.critical = critical                            # H  True: delays add up. False: only the longest counts
        self.triggers = triggers                            # I  risk IDs this risk can set off
        self.cost_low = cost_low                            # J  $M
        self.cost_most_likely = cost_most_likely            # K  $M
        self.cost_high = cost_high                          # L  $M
        self.delay_low = delay_low                          # M  months
        self.delay_most_likely = delay_most_likely          # N  months
        self.delay_high = delay_high                        # O  months
        self.distribution = distribution                    # no column for this: Triangular for all
        self.triggered_by = []                              # reverse of 'triggers', filled in by link_risks

    @classmethod
    def from_row(cls, row):
        return cls(
            risk_id=str(row["Risk ID"]).strip(),
            name=_text(row["Risk (what could happen)"]),
            category=_text(row["Category"]),
            probability=_num(row["Probability of Triggering"], default=_num(row["Probability"])),
            affects=_ids(row["Hits WBS"]),
            critical=_bool(row["Critical Path"]),
            triggers=_ids(row["Triggers Risk"]),
            cost_low=_num(row["Cost impact low ($M)"]),
            cost_most_likely=_num(row["Cost impact most likely ($M)"]),
            cost_high=_num(row["Cost impact high ($M)"]),
            delay_low=_num(row["Delay low (months)"]),
            delay_most_likely=_num(row["Delay most likely (months)"]),
            delay_high=_num(row["Delay high (months)"]),
        )

    def sample_delay(self, sim, n):
        """n sampled delays (months), as if the risk happened in every run."""
        return sim.three_point(self.delay_low, self.delay_most_likely,
                               self.delay_high, self.distribution, n)

    def sample_cost(self, sim, n):
        """n sampled cost impacts ($M), as if the risk happened in every run."""
        return sim.three_point(self.cost_low, self.cost_most_likely,
                               self.cost_high, self.distribution, n)

    def __repr__(self):
        return f"Risk({self.risk_id}, {self.name})"
