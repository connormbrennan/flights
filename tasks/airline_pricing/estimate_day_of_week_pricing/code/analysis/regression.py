# Purpose: estimate log-fare day-of-week effects with route-carrier-week fixed effects.
# Inputs: the complete demeaned panel built by demeaned_estimator.py.
# Outputs: table2_regression.csv, .txt, and .tex with week-clustered inference.
# Run: called by cli.py --analyze.

from pathlib import Path
from statistics import NormalDist

import numpy as np
import pandas as pd
import statsmodels.formula.api as smf


def fit_panel_regression(panel, aggregation_type, params):
    analysis_params = params["analysis"]
    day_order = analysis_params["departure_day_order"]
    reference_day = analysis_params["reference_departure_day"]
    cluster_variable = analysis_params["cluster_variable"]
    confidence_level = analysis_params["confidence_level"]

    sample = panel.loc[panel["aggregation_type"] == aggregation_type].copy()
    sample["departure_dow"] = pd.Categorical(
        sample["departure_dow"],
        categories=day_order,
        ordered=True,
    )
    if sample[cluster_variable].nunique() < 2:
        raise ValueError(
            f"Regression for {aggregation_type} needs at least two {cluster_variable} clusters"
        )

    formula = (
        f"np.log(fare_usd) ~ C(departure_dow, Treatment(reference='{reference_day}')) "
        "+ lead_days + C(carrier_week_id)"
    )
    fitted = smf.ols(formula, data=sample).fit(
        cov_type="cluster",
        cov_kwds={"groups": sample[cluster_variable]},
    )

    parameter_names = fitted.model.exog_names
    parameters = pd.Series(np.asarray(fitted.params), index=parameter_names)
    standard_errors = pd.Series(np.asarray(fitted.bse), index=parameter_names)
    p_values = pd.Series(np.asarray(fitted.pvalues), index=parameter_names)
    critical_value = NormalDist().inv_cdf(0.5 + confidence_level / 2)

    rows = []
    day_parameter_names = []
    for day in day_order:
        if day == reference_day:
            continue
        parameter_name = next(
            name
            for name in parameter_names
            if "departure_dow" in name and f"[T.{day}]" in name
        )
        day_parameter_names.append(parameter_name)
        coefficient = parameters[parameter_name]
        standard_error = standard_errors[parameter_name]
        rows.append(
            {
                "aggregation_type": aggregation_type,
                "term": day,
                "reference_day": reference_day,
                "coefficient_log": coefficient,
                "standard_error": standard_error,
                "percent_effect": 100 * (np.exp(coefficient) - 1),
                "ci_lower_log": coefficient - critical_value * standard_error,
                "ci_upper_log": coefficient + critical_value * standard_error,
                "p_value": p_values[parameter_name],
            }
        )

    lead_coefficient = parameters["lead_days"]
    lead_standard_error = standard_errors["lead_days"]
    rows.append(
        {
            "aggregation_type": aggregation_type,
            "term": "lead_days",
            "reference_day": reference_day,
            "coefficient_log": lead_coefficient,
            "standard_error": lead_standard_error,
            "percent_effect": 100 * (np.exp(lead_coefficient) - 1),
            "ci_lower_log": lead_coefficient - critical_value * lead_standard_error,
            "ci_upper_log": lead_coefficient + critical_value * lead_standard_error,
            "p_value": p_values["lead_days"],
        }
    )

    restriction = np.zeros((len(day_parameter_names), len(parameter_names)))
    for row_number, parameter_name in enumerate(day_parameter_names):
        restriction[row_number, parameter_names.index(parameter_name)] = 1
    wald_result = fitted.wald_test(restriction, scalar=True)
    fit_statistics = {
        "aggregation_type": aggregation_type,
        "observations": int(fitted.nobs),
        "fixed_effect_groups": sample["carrier_week_id"].nunique(),
        "clusters": sample[cluster_variable].nunique(),
        "r_squared": fitted.rsquared,
        "joint_wald_statistic": float(wald_result.statistic),
        "joint_wald_p_value": float(wald_result.pvalue),
        "cluster_variable": cluster_variable,
    }
    return pd.DataFrame(rows), fit_statistics


def write_regression_tables(results, fit_statistics, output_dir, params):
    output_dir = Path(output_dir)
    results.to_csv(output_dir / "table2_regression.csv", index=False)
    reference_day = params["analysis"]["reference_departure_day"]
    cluster_variable = params["analysis"]["cluster_variable"]

    display = results.copy()
    display["estimate"] = display.apply(
        lambda row: f"{row['coefficient_log']:.4f} ({row['standard_error']:.4f})",
        axis=1,
    )
    display["percent_effect"] = display["percent_effect"].map(lambda value: f"{value:.2f}")
    compact = display[["aggregation_type", "term", "estimate", "percent_effect", "p_value"]]

    lines = [
        "Day-of-week log-fare regressions",
        f"Reference departure day: {reference_day}",
        "Fixed effects: route x carrier x target departure week",
        f"Standard errors: clustered by {cluster_variable}",
        "Coefficient standard errors are in parentheses; percent effects are exp(beta)-1.",
        "",
        compact.to_string(index=False),
        "",
        "Model statistics and joint Wald tests (all departure-day coefficients = 0):",
        pd.DataFrame(fit_statistics).to_string(index=False),
    ]
    (output_dir / "table2_regression.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # Keep LaTeX export dependency-free and transparent rather than invoking pandas Styler.
    latex_lines = [
        r"\begin{tabular}{llllr}",
        r"\toprule",
        r"Aggregation & Term & Estimate (SE) & Percent effect & $p$-value \\",
        r"\midrule",
    ]
    for row in compact.itertuples(index=False):
        aggregation = str(row.aggregation_type).replace("_", r"\_")
        term = str(row.term).replace("_", r"\_")
        latex_lines.append(
            f"{aggregation} & {term} & {row.estimate} & {row.percent_effect} & "
            f"{row.p_value:.4f} " + r"\\"
        )
    latex_lines.extend([r"\bottomrule", r"\end{tabular}"])
    (output_dir / "table2_regression.tex").write_text(
        "\n".join(latex_lines) + "\n",
        encoding="utf-8",
    )


def run_regressions(panel, output_dir, params):
    result_frames = []
    fit_statistics = []
    for aggregation_type in ["daily_minimum", "carrier_average"]:
        model_results, model_statistics = fit_panel_regression(
            panel,
            aggregation_type,
            params,
        )
        result_frames.append(model_results)
        fit_statistics.append(model_statistics)
    results = pd.concat(result_frames, ignore_index=True)
    write_regression_tables(results, fit_statistics, output_dir, params)
    return results, fit_statistics
