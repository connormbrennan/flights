# Purpose: create the three publication-ready day-of-week pricing figures.
# Inputs: demeaned fare panel plus overall and carrier-category summaries.
# Outputs: fig1, fig2, fig3 PDFs and companion plain-text descriptions.
# Run: called by cli.py --analyze.

from pathlib import Path

import matplotlib

matplotlib.use("Agg")

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns


AGGREGATION_LABELS = {
    "daily_minimum": "Daily minimum fare",
    "carrier_average": "Carrier flight-level average",
}


def save_description(path, title, axes, source, takeaway):
    lines = [
        title,
        "",
        f"Axes/units: {axes}",
        f"Data source: {source}",
        f"Key takeaway: {takeaway}",
    ]
    Path(path).write_text("\n".join(lines) + "\n", encoding="utf-8")


def plot_weekly_profile(summary, output_dir, day_order, dpi):
    figure, axis = plt.subplots(figsize=(8.2, 5.1))
    colors = {"daily_minimum": "#1f4e79", "carrier_average": "#c55a11"}
    positions = range(len(day_order))
    for aggregation_type in ["daily_minimum", "carrier_average"]:
        series = summary.loc[summary["aggregation_type"] == aggregation_type].copy()
        series["departure_dow"] = pd.Categorical(
            series["departure_dow"], categories=day_order, ordered=True
        )
        series = series.sort_values("departure_dow")
        axis.errorbar(
            positions,
            series["mean_percent"],
            yerr=[
                series["mean_percent"] - series["ci_lower_percent"],
                series["ci_upper_percent"] - series["mean_percent"],
            ],
            marker="o",
            linewidth=2,
            capsize=4,
            label=AGGREGATION_LABELS[aggregation_type],
            color=colors[aggregation_type],
        )
    axis.axhline(0, color="#555555", linestyle="--", linewidth=1)
    axis.set_xticks(list(positions), day_order)
    axis.set_xlabel("Departure day of week")
    axis.set_ylabel("Demeaned fare spread (%)")
    axis.set_title("Weekly fare profile by departure day")
    axis.legend(frameon=False)
    figure.tight_layout()
    figure.savefig(output_dir / "fig1_weekly_fare_profile.pdf", dpi=dpi, bbox_inches="tight")
    plt.close(figure)


def plot_carrier_decomposition(carrier_summary, output_dir, day_order, category_labels, dpi):
    figure, axes = plt.subplots(1, 2, figsize=(12.2, 4.9), sharey=True)
    colors = sns.color_palette("colorblind", n_colors=len(category_labels))
    palette = dict(zip(category_labels, colors))
    positions = range(len(day_order))
    if carrier_summary.empty:
        for axis in axes:
            axis.text(0.5, 0.5, "No classified carriers in sample", ha="center", va="center")
            axis.set_axis_off()
        figure.suptitle("Weekly fare profile by carrier category", y=1.02)
        figure.savefig(output_dir / "fig2_carrier_decomposition.pdf", dpi=dpi, bbox_inches="tight")
        plt.close(figure)
        return

    for axis, aggregation_type in zip(axes, ["daily_minimum", "carrier_average"]):
        data = carrier_summary.loc[carrier_summary["aggregation_type"] == aggregation_type].copy()
        for carrier_category in category_labels:
            series = data.loc[data["carrier_category"] == carrier_category].copy()
            series["departure_dow"] = pd.Categorical(
                series["departure_dow"], categories=day_order, ordered=True
            )
            series = series.sort_values("departure_dow")
            if series.empty:
                continue
            axis.errorbar(
                positions,
                series["mean_percent"],
                yerr=[
                    series["mean_percent"] - series["ci_lower_percent"],
                    series["ci_upper_percent"] - series["mean_percent"],
                ],
                marker="o",
                linewidth=2,
                capsize=3,
                color=palette[carrier_category],
                label=carrier_category,
            )
        axis.axhline(0, color="#555555", linestyle="--", linewidth=1)
        axis.set_xticks(list(positions), day_order)
        axis.set_xlabel("Departure day of week")
        axis.set_title(AGGREGATION_LABELS[aggregation_type])
    axes[0].set_ylabel("Demeaned fare spread (%)")
    axes[-1].legend(frameon=False)
    figure.suptitle("Weekly fare profile by carrier category", y=1.02)
    figure.tight_layout()
    figure.savefig(output_dir / "fig2_carrier_decomposition.pdf", dpi=dpi, bbox_inches="tight")
    plt.close(figure)


def plot_purchase_departure_heatmap(panel, output_dir, day_order, dpi):
    figure, axes = plt.subplots(1, 2, figsize=(12.8, 5.2), sharey=True)
    for axis, aggregation_type in zip(axes, ["daily_minimum", "carrier_average"]):
        data = panel.loc[panel["aggregation_type"] == aggregation_type]
        heatmap_data = data.pivot_table(
            index="scrape_dow",
            columns="departure_dow",
            values="demeaned_percent",
            aggfunc="mean",
            observed=False,
        ).reindex(index=day_order, columns=day_order)
        maximum = heatmap_data.abs().max().max()
        if pd.notna(maximum) and maximum == 0:
            maximum = 1e-9
        sns.heatmap(
            heatmap_data,
            ax=axis,
            cmap="vlag",
            center=0,
            vmin=-maximum if pd.notna(maximum) else None,
            vmax=maximum if pd.notna(maximum) else None,
            annot=True,
            fmt=".1f",
            linewidths=0.5,
            cbar_kws={"label": "Demeaned fare spread (%)"},
        )
        axis.set_xlabel("Departure day of week")
        axis.set_ylabel("Purchase day of week")
        axis.set_title(AGGREGATION_LABELS[aggregation_type])
    figure.suptitle("Purchase-day versus departure-day fare spreads", y=1.02)
    figure.tight_layout()
    figure.savefig(
        output_dir / "fig3_booking_vs_departure_heatmap.pdf",
        dpi=dpi,
        bbox_inches="tight",
    )
    plt.close(figure)


def generate_plots(panel, summary, carrier_summary, output_dir, params):
    output_dir = Path(output_dir)
    analysis_params = params["analysis"]
    day_order = analysis_params["departure_day_order"]
    dpi = analysis_params["figure_dpi"]
    category_labels = [
        category["label"] for category in params["carrier_categories"].values()
    ]
    sns.set_theme(style=analysis_params["figure_style"], context="paper", font_scale=1.15)

    plot_weekly_profile(summary, output_dir, day_order, dpi)
    plot_carrier_decomposition(carrier_summary, output_dir, day_order, category_labels, dpi)
    plot_purchase_departure_heatmap(panel, output_dir, day_order, dpi)

    source = "Google Flights itineraries fetched with fast-flights 3.x; complete matched seven-day panels."
    save_description(
        output_dir / "fig1_weekly_fare_profile.pdf_description.txt",
        "Figure 1: Weekly fare profile",
        "x = Mon--Sun departure day; y = percent deviation from the route-carrier-week-purchase-date geometric mean; bars = 95% CI clustered by target week.",
        source,
        "Days above zero are priced above the matched weekly geometric mean.",
    )
    save_description(
        output_dir / "fig2_carrier_decomposition.pdf_description.txt",
        "Figure 2: Carrier-category decomposition",
        "x = Mon--Sun departure day; y = demeaned percent; lines = legacy versus budget/LCC; panels = aggregation method.",
        source,
        "The two lines reveal whether departure-day profiles differ by carrier business model.",
    )
    save_description(
        output_dir / "fig3_booking_vs_departure_heatmap.pdf_description.txt",
        "Figure 3: Purchase-day versus departure-day heatmap",
        "rows = purchase day; columns = departure day; cells = mean demeaned percent; panels = aggregation method.",
        source,
        "Row comparisons separate purchase-day patterns from departure-day patterns.",
    )
