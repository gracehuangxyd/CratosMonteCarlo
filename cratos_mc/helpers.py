"""Small functions that turn spreadsheet cells into Python values."""
import re

import pandas as pd

DAYS_PER_MONTH = 30.4375          # average days in a month (365.25 / 12)


def _date(x):
    """Spreadsheet cell -> pd.Timestamp, or None if blank."""
    return None if pd.isna(x) else pd.Timestamp(x)


def _num(x, default=0.0):
    """Spreadsheet cell -> float, or default if blank / not a number."""
    v = pd.to_numeric(x, errors="coerce")
    return default if pd.isna(v) else float(v)


def _ids(x):
    """'4.4, 4.5' -> ['4.4', '4.5'].  Notes such as 'None in FEL-2 (acts through
    R-001)' are not IDs, so they are dropped."""
    if pd.isna(x):
        return []
    tokens = [t.strip() for t in str(x).replace(";", ",").split(",")]
    return [t for t in tokens if t and t.lower() != "none" and not re.search(r"[\s()]", t)]


def _bool(x):
    """TRUE/FALSE cell -> bool. Blank counts as False."""
    if pd.isna(x):
        return False
    return str(x).strip().lower() in ("true", "yes", "y", "1", "1.0")


def _text(x):
    return "" if pd.isna(x) else str(x).strip()
