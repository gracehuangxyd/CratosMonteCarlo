"""Run the Monte Carlo simulation:  python run_simulation.py

Prints a summary and saves the results to outputs/ (all charts are in charts.pdf).
Run count and random seed come from the workbook's hidden Settings tab.
"""
from pathlib import Path

from cratos_mc.charts import save_all
from cratos_mc.parser import load_project

HERE = Path(__file__).parent
WORKBOOK = HERE / "gasification mock-wbs-v3.xlsx"

# True:  a risk in another risk's 'Triggers Risk' column can only happen if that other risk happened
# False: every risk rolls on its own probability
REQUIRE_PARENT = True

# True: when a risk delays an activity, also charge its time-dependent cost ($M/month)
INCLUDE_STANDBY_COST = True


def main():
    project = load_project(WORKBOOK, require_parent=REQUIRE_PARENT,
                           include_standby=INCLUDE_STANDBY_COST)
    project.run()
    project.summarize()
    pdf = save_all(project, HERE / "outputs")
    project.ranking.round(3).to_csv(pdf.parent / "risk_ranking.csv")
    print(f"\nAll charts: {pdf}")


if __name__ == "__main__":
    main()
