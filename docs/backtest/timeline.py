"""Draws the 2026 replay result as a slide-sized timeline (docs/backtest/backtest-2026.png)."""
import datetime as dt
import matplotlib.pyplot as plt
import matplotlib.dates as md

INK, MUTED, GRID, RED, GOLD, GREY = "#1a1a1a", "#6b6b6b", "#d9d9d9", "#b3261e", "#9a7b2f", "#8a8a8a"
d = lambda m, day=1: dt.date(2026, m, day)
fig, ax = plt.subplots(figsize=(13.3, 7.5), dpi=150)
fig.subplots_adjust(left=0.05, right=0.95, top=0.74, bottom=0.25)
ax.set_xlim(d(1, 1) - dt.timedelta(days=8), d(8, 31))
ax.set_ylim(-3.2, 3.4)
ax.axis("off")
ax.plot([d(1), d(8, 31)], [0, 0], color=GRID, lw=2, zorder=1)
for m in range(1, 9):
    ax.plot(d(m), 0, "o", ms=6, color=GRID, zorder=2)
    ax.text(d(m), -0.35, d(m).strftime("%b %Y"), ha="center", va="top", fontsize=10, color=MUTED)

events = [  # (date you could see it, y of label, colour, size, heading, body)
    (d(2, 7), 1.6, RED, 15, "Early Feb 2026: first warning (January data)",
     "Industrial licences and Ajman Industrial 2.\nAjman Industrial 2: expected 38–64, actual 10.\nIt held: both stayed down through June."),
    (d(4, 30), -1.25, GREY, 13, "End Apr 2026: Q1 report",
     "Ajman −14% on Q1 2025.\nIndustrial −36%."),
    (d(5, 7), 1.6, RED, 15, "Early May 2026: Ajman-wide warning (April data)",
     "Expected 458–736, actual 382.\nFired again in May and June."),
    (d(7, 31), -1.25, GREY, 13, "End Jul 2026: Q2 report",
     "Ajman −41% on Q2 2025."),
]
for x, y, c, ms, head, body in events:
    ax.plot([x, x], [0, y * 0.72], ls=(0, (2, 2)), color=c, lw=1.2, zorder=1)
    ax.plot(x, 0, "o", ms=ms, color=c, mec="white", mew=2, zorder=3)
    n = body.count("\n") + 1
    if y > 0:  # heading above the body, both above the line
        ax.annotate(body, (x, y * 0.78), ha="center", va="bottom", fontsize=10, color=INK, linespacing=1.35)
        ax.annotate(head, (x, y * 0.78), xytext=(0, 16 * n + 6), textcoords="offset points", ha="center",
                    va="bottom", fontsize=11, fontweight="bold", color=INK)
    else:  # heading first, body below it
        ax.annotate(head, (x, y * 0.78), ha="center", va="top", fontsize=11, fontweight="bold", color=INK)
        ax.annotate(body, (x, y * 0.78), xytext=(0, -20), textcoords="offset points", ha="center", va="top",
                    fontsize=10, color=INK, linespacing=1.35)

for (a, b), y, lab in [((d(2, 7), d(4, 30)), -2.75, "≈ 3 months before the Q1 report"),
                       ((d(5, 7), d(7, 31)), -2.75, "≈ 3 months before the Q2 report")]:
    ax.annotate("", xy=(b, y), xytext=(a, y), arrowprops=dict(arrowstyle="<->", color=GOLD, lw=2))
    ax.text(a + (b - a) / 2, y - 0.12, lab, ha="center", va="top", fontsize=12, color=GOLD, fontweight="bold")

fig.text(0.05, 0.93, "BACKTEST · MAINLAND (DED) DATA ONLY", fontsize=10, color=GOLD, fontweight="bold")
fig.text(0.05, 0.865, "Replayed on 2026 data, Nabd Ajman warned about 3 months before the quarterly reports",
         fontsize=16, fontweight="bold", color=INK)
fig.text(0.05, 0.79, "Each month the alert engine saw only the data up to that month. Dates assume monthly data is ready a week after "
         "the month ends,\nand a quarterly report about a month after the quarter ends.",
         fontsize=10, color=MUTED)
fig.text(0.05, 0.13, "False alarms (a warning whose direction did not hold over the next 2–3 months):", fontsize=11,
         fontweight="bold", color=INK)
fig.text(0.05, 0.08, "Jan–Apr 2026: 1 of 26 warnings that could be checked (General Trading, April).   "
         "Calm months Jan–Sep 2025: 5 of 19.   21 more could not be checked\n(Oct–Dec 2024 data is missing, "
         "or the group was too small); May–Jun 2026 warnings are too recent to check.",
         fontsize=10, color=INK, linespacing=1.4)
fig.text(0.05, 0.025, "Source: Ajman DED open data, new registrations, Jan 2010 – Jun 2026. Rules unchanged from the live app.",
         fontsize=9, color=MUTED)
fig.savefig("docs/backtest/backtest-2026.png", facecolor="white")
