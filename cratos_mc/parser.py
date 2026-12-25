"""Reads the gasification workbook and links risks to activities and to each other."""
import pandas as pd

from .activity import Activity
from .project import Project
from .risks import Risk

WBS_SHEET = "Gasifcation WBS"            # spelled this way in the workbook
RISK_SHEET = "GasificationRisksNew"
SETTINGS_SHEET = "Settings"              # hidden tab: run count, seed, default distribution


def read_settings(book):
    """Settings tab -> {setting name: value}. Empty if the tab is missing."""
    if SETTINGS_SHEET not in book.sheet_names:
        return {}
    df = book.parse(SETTINGS_SHEET)
    return {str(k).strip(): v for k, v in zip(df["Setting"], df["Value"]) if not pd.isna(k)}


def load_activities(book, default_distribution="Triangular"):
    """Level-2 rows only: phase totals (level 1) and the totals at the bottom are skipped."""
    df = book.parse(WBS_SHEET)
    df = df[pd.to_numeric(df["Level"], errors="coerce") == 2]
    activities = [Activity.from_row(row, default_distribution) for _, row in df.iterrows()]
    by_id = {a.wbs_id: a for a in activities}
    if len(by_id) != len(activities):
        raise ValueError("Duplicate WBS ID. (Excel stores 1.10 as the number 1.1: format IDs as text.)")
    return by_id


def load_risks(book):
    df = book.parse(RISK_SHEET)
    df = df[df["Risk ID"].astype(str).str.startswith("R-")]
    risks = [Risk.from_row(row) for _, row in df.iterrows()]
    by_id = {r.risk_id: r for r in risks}
    if len(by_id) != len(risks):
        raise ValueError("Duplicate Risk ID")
    return by_id


def link_risks(activities, risks):
    """Connect risks to the activities they hit and the risks they set off.
    Returns warnings about links that point at nothing."""
    warnings = []
    for r in risks.values():
        for wbs_id in r.affects:
            if wbs_id not in activities:
                raise ValueError(f"{r.risk_id} hits unknown WBS ID '{wbs_id}'")
            activities[wbs_id].risks.append(r)
        for t in r.triggers:
            if t in risks:
                risks[t].triggered_by.append(r.risk_id)
            else:
                warnings.append(f"{r.risk_id} triggers {t}, but {t} is not in the risk tab, so it is ignored")
    return warnings


def load_project(path, name="Gasification FEL-2", **options):
    """One call: workbook -> Project ready to run. Options are passed on to Project."""
    with pd.ExcelFile(path) as book:
        settings = read_settings(book)
        activities = load_activities(book, str(settings.get("Default distribution", "Triangular")))
        risks = load_risks(book)
    warnings = link_risks(activities, risks)
    options.setdefault("n", int(settings.get("Number of runs", 10_000)))
    options.setdefault("seed", int(settings.get("Random seed", 42)))
    return Project(name, list(activities.values()), list(risks.values()),
                   warnings=warnings, **options)
