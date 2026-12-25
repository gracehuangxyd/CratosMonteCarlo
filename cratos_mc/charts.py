"""Client charts. Each function returns a figure; save_all writes them to a PDF and PNGs."""
import textwrap
from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
from matplotlib.backends.backend_pdf import PdfPages

BLUE, ORANGE = "#257de0", "#f47230"        # blue = main data / delay, orange = cost
INK, MUTED, GRID, AXIS = "#191919", "#666666", "#e7e7e7", "#c2c2c2"

plt.rcParams.update({
    "font.family": "sans-serif", "font.sans-serif": ["Segoe UI", "Arial", "DejaVu Sans"],
    "font.size": 10, "text.color": INK, "axes.labelcolor": MUTED,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": AXIS,
    "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
    "grid.color": GRID, "grid.linewidth": 0.8, "axes.titlesize": 12,
    "axes.titleweight": "bold", "axes.titlelocation": "left",
})

MEASURES = {
    "delay": dict(column="delay (months)", color=BLUE, axis="Delay to project finish (months)",
                  fmt=lambda v: f"{v:.1f} mo"),
    "cost": dict(column="total cost ($M)", color=ORANGE, axis="Total project cost ($M)",
                 fmt=lambda v: f"${v:.1f}M"),
}


def _reference(ax, x, label, height):
    ax.axvline(x, color=MUTED, lw=1.5, ls=(0, (4, 2.7)))
    ax.annotate(label, (x, height), xycoords=("data", "axes fraction"),
                xytext=(5, 0), textcoords="offset points", va="top", fontsize=9,
                bbox=dict(facecolor="white", edgecolor="none", pad=1, alpha=0.85))


def histogram(project, measure):
    m = MEASURES[measure]
    x = project.results[m["column"]]
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.hist(x, bins=40, weights=np.full(len(x), 100 / len(x)),
            color=m["color"], edgecolor="white", linewidth=1)
    if measure == "cost":
        _reference(ax, project.baseline_cost, f"Plan {m['fmt'](project.baseline_cost)}", 0.82)
        title = "Range of possible project costs"
    else:
        title = f"Range of possible delays ({(x == 0).mean():.0%} of runs have none)"
    _reference(ax, x.quantile(.5), f"P50 {m['fmt'](x.quantile(.5))}", 1.0)
    _reference(ax, x.quantile(.8), f"P80 {m['fmt'](x.quantile(.8))}", 0.91)
    ax.set(title=title, xlabel=m["axis"], ylabel="Share of runs (%)")
    ax.grid(axis="y")
    fig.tight_layout()
    return fig


def s_curve(project, measure):
    m = MEASURES[measure]
    x = np.sort(project.results[m["column"]])
    pct = np.arange(1, len(x) + 1) / len(x) * 100
    fig, ax = plt.subplots(figsize=(9, 5))
    ax.plot(np.r_[x[0], x], np.r_[0, pct], color=m["color"], lw=2)
    for p in (50, 80, 90):
        v = np.quantile(x, p / 100)
        ax.plot(v, p, "o", ms=9, color=m["color"], mec="white", mew=2)
        ax.annotate(f"P{p}: {m['fmt'](v)}", (v, p), xytext=(10, -12), textcoords="offset points")
    if measure == "cost":
        _reference(ax, project.baseline_cost, f"Plan {m['fmt'](project.baseline_cost)}", 0.12)
    ax.set(title=f"S-curve: chance that {'cost' if measure == 'cost' else 'delay'} stays at or below a value",
           xlabel=m["axis"], ylabel="Chance (%)", ylim=(0, 102))
    ax.grid(True)
    fig.tight_layout()
    return fig


def _risk_labels(table):
    return [textwrap.fill(f"{rid}  {name}", 48) for rid, name in table["name"].items()]


def tornado(project, measure):
    """Left end = the risk never happens, right end = it always happens, centre = the
    current average. Includes the other risks it sets off."""
    unit = "months" if measure == "delay" else "$M"
    add = f"{measure} with knock-ons ({unit})"
    given = f"{measure} if it happens ({unit})"
    t = project.ranking[project.ranking[given] > 0.005].sort_values(given)
    left, right = -t[add], t[given] - t[add]
    y = np.arange(len(t))
    fig, ax = plt.subplots(figsize=(11, 1.6 + 0.5 * len(t)))
    ax.barh(y, left, height=0.45, color=BLUE, label="If the risk never happens")
    ax.barh(y, right, height=0.45, color="#ec4647", label="If the risk definitely happens")
    for yi, v in zip(y, right):
        ax.annotate(f"+{v:.2f}", (v, yi), xytext=(5, 0), textcoords="offset points",
                    va="center", fontsize=9)
    ax.axvline(0, color=AXIS, lw=1)
    ax.set_yticks(y, _risk_labels(t), color=INK, fontsize=9)
    ax.tick_params(axis="y", length=0)
    what = "project delay (months)" if measure == "delay" else "risk cost ($M, excludes standby cost)"
    ax.set(title=f"Tornado: how much each risk moves {'the finish' if measure == 'delay' else 'cost'}, including risks it sets off",
           xlabel=f"Change in average {what}")
    ax.margins(x=0.08)
    ax.grid(axis="x")
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout()
    return fig


def top5(project, measure):
    m = MEASURES[measure]
    column = "own delay (months)" if measure == "delay" else "own cost ($M)"
    t = project.top_risks(measure).iloc[::-1]
    fig, ax = plt.subplots(figsize=(10, 4.2))
    y = np.arange(len(t))
    ax.barh(y, t[column], height=0.45, color=m["color"])
    for yi, v in zip(y, t[column]):
        ax.annotate(f"{v:.2f} mo" if measure == "delay" else f"${v:.2f}M", (v, yi),
                    xytext=(5, 0), textcoords="offset points", va="center")
    labels = [f"{label}\n({chance:.0%} chance)" for label, chance in zip(_risk_labels(t), t["chance"])]
    ax.set_yticks(y, labels, color=INK, fontsize=9)
    ax.tick_params(axis="y", length=0)
    ax.set(title=f"Top {len(t)} risks by {measure}",
           xlabel="Average delay added across all runs (months)" if measure == "delay"
           else "Average cost added across all runs ($M, excludes standby cost)")
    ax.margins(x=0.12)
    ax.grid(axis="x")
    fig.tight_layout()
    return fig


def cost_vs_finish(project):
    """Every run as a dot, with the chance of meeting both P80 targets at once."""
    df = project.results
    cost, delay = df["total cost ($M)"], df["delay (months)"]
    c80, d80 = cost.quantile(.8), delay.quantile(.8)
    both = ((cost <= c80) & (delay <= d80)).mean()
    fig, ax = plt.subplots(figsize=(9, 5.5))
    ax.scatter(df["finish date"], cost, s=9, color=BLUE, alpha=0.15, linewidths=0,
               rasterized=True)          # 10,000 dots as an image keeps the PDF small
    finish80 = project.date_at(project.duration + d80)
    _reference(ax, finish80, f"P80 finish {finish80:%b %Y}", 1.0)
    ax.axhline(c80, color=MUTED, lw=1.5, ls=(0, (4, 2.7)))
    ax.annotate(f"P80 cost ${c80:.1f}M", (1, c80), xycoords=("axes fraction", "data"),
                xytext=(0, 4), textcoords="offset points", ha="right", fontsize=9)
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax.set(title=f"Cost and finish date together: {both:.0%} chance of meeting both P80 targets",
           xlabel="Project finish", ylabel="Total project cost ($M)")
    ax.grid(True)
    fig.tight_layout()
    return fig


def save_all(project, folder):
    """Save every chart to one PDF (a chart per page) and as separate PNGs. Returns the PDF path."""
    folder = Path(folder)
    folder.mkdir(exist_ok=True)
    figures = {}
    for measure in ("cost", "delay"):
        for chart in (top5, tornado, histogram, s_curve):
            figures[f"{measure}_{chart.__name__}"] = chart(project, measure)
    figures["cost_vs_finish"] = cost_vs_finish(project)

    pdf_path = folder / "charts.pdf"
    try:
        with PdfPages(pdf_path) as pdf:
            for fig in figures.values():
                pdf.savefig(fig, dpi=160)
    except PermissionError:
        raise SystemExit(f"Can't write {pdf_path}. Close it in your PDF viewer and run again.") from None
    for name, fig in figures.items():
        fig.savefig(folder / f"{name}.png", dpi=160)
        plt.close(fig)
    return pdf_path
