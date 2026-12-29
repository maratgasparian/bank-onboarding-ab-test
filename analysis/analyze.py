"""A/B analysis on the documented input contract.

Reads users, experiment_assignments, events and the experiment config.
Does not depend on a synthetic generator, seed, row counts, or expected effect.
All reported numbers are computed here.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


class AnalysisInputError(ValueError):
    """Input does not match the contract or the experiment config."""


REQUIRED_COLUMNS = {
    "users": ("user_id", "registered_at"),
    "experiment_assignments": ("experiment_id", "user_id", "variant", "assigned_at"),
    "events": ("user_id", "event_name", "event_ts"),
}

REQUIRED_CONFIG = (
    "experiment_id",
    "variants",
    "planned_allocation",
    "activation_window_hours",
    "data_as_of",
    "activation_events",
)


def _require_columns(frame: pd.DataFrame, table: str) -> None:
    missing = [col for col in REQUIRED_COLUMNS[table] if col not in frame.columns]
    if missing:
        raise AnalysisInputError(
            f"Table {table} is missing required columns: {', '.join(missing)}."
        )


def _as_utc(series: pd.Series, column: str) -> pd.Series:
    if pd.api.types.is_datetime64_any_dtype(series):
        if getattr(series.dt, "tz", None) is None:
            raise AnalysisInputError(f"Column {column} has timestamps without a timezone.")
        parsed = series.dt.tz_convert("UTC")
        if parsed.isna().any():
            raise AnalysisInputError(f"Column {column} has an empty or unreadable timestamp.")
        return parsed
    raw = series.astype(str).str.strip()
    if raw.eq("").any() or series.isna().any():
        raise AnalysisInputError(f"Column {column} has an empty or unreadable timestamp.")
    has_tz = raw.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", regex=True)
    if (~has_tz).any():
        raise AnalysisInputError(f"Column {column} has timestamps without a timezone.")
    parsed = pd.to_datetime(raw, utc=True, errors="coerce")
    if parsed.isna().any():
        raise AnalysisInputError(f"Column {column} has an empty or unreadable timestamp.")
    return parsed


def _normal_sf_two_sided(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2.0))


def _normal_ppf(p: float) -> float:
    # Acklam approximation, sufficient for confidence-interval quantiles.
    if not 0.0 < p < 1.0:
        raise AnalysisInputError("Normal quantile requested outside (0, 1).")
    a = [
        -3.969683028665376e01,
        2.209460984245205e02,
        -2.759285104469687e02,
        1.383577518672690e02,
        -3.066479806614716e01,
        2.506628277459239e00,
    ]
    b = [
        -5.447609879822406e01,
        1.615858368580409e02,
        -1.556989798598866e02,
        6.680131188771972e01,
        -1.328068155288572e01,
    ]
    c = [
        -7.784894002430293e-03,
        -3.223964580411365e-01,
        -2.400758277161838e00,
        -2.549732539343734e00,
        4.374664141464968e00,
        2.938163982698783e00,
    ]
    d = [
        7.784695709041462e-03,
        3.224671290700398e-01,
        2.445134137142996e00,
        3.754408661907416e00,
    ]
    plow = 0.02425
    phigh = 1 - plow
    if p < plow:
        q = math.sqrt(-2 * math.log(p))
        return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / (
            (((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1
        )
    if p > phigh:
        q = math.sqrt(-2 * math.log(1 - p))
        return -(
            (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5])
            / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1)
        )
    q = p - 0.5
    r = q * q
    return (
        (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q
        / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1)
    )


def _chi_square_sf_df1(stat: float) -> float:
    if stat < 0:
        raise AnalysisInputError("Chi-square statistic is negative.")
    return math.erfc(math.sqrt(stat / 2.0))


def _finite(value: float | None) -> float | None:
    if value is None:
        return None
    if not math.isfinite(value):
        return None
    return float(value)


SMALL_EXPECTED_COUNT = 5.0


def _log_comb(n: int, k: int) -> float:
    return math.lgamma(n + 1) - math.lgamma(k + 1) - math.lgamma(n - k + 1)


def _fisher_exact_two_sided(success_t: int, n_t: int, success_c: int, n_c: int) -> float:
    """Two-sided Fisher exact p-value for a 2x2 table.

    Sums the probabilities of every table with the same margins whose probability
    is not larger than the observed one.
    """
    total_success = success_t + success_c
    total = n_t + n_c
    low = max(0, total_success - n_c)
    high = min(total_success, n_t)
    log_denominator = _log_comb(total, total_success)

    def prob(k: int) -> float:
        return math.exp(
            _log_comb(n_t, k) + _log_comb(n_c, total_success - k) - log_denominator
        )

    observed = prob(success_t)
    p_value = sum(
        value
        for value in (prob(k) for k in range(low, high + 1))
        if value <= observed * (1 + 1e-7)
    )
    return min(1.0, p_value)


def _wilson_interval(success: int, n: int, z: float) -> tuple[float, float]:
    rate = success / n
    denominator = 1 + z * z / n
    centre = (rate + z * z / (2 * n)) / denominator
    half = z * math.sqrt(rate * (1 - rate) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, centre - half), min(1.0, centre + half)


def _newcombe_interval(
    success_t: int, n_t: int, success_c: int, n_c: int, z: float
) -> tuple[float, float]:
    """Newcombe hybrid score interval for p_treatment - p_control."""
    p_t = success_t / n_t
    p_c = success_c / n_c
    low_t, high_t = _wilson_interval(success_t, n_t, z)
    low_c, high_c = _wilson_interval(success_c, n_c, z)
    diff = p_t - p_c
    ci_low = diff - math.sqrt((p_t - low_t) ** 2 + (high_c - p_c) ** 2)
    ci_high = diff + math.sqrt((high_t - p_t) ** 2 + (p_c - low_c) ** 2)
    return ci_low, ci_high


def _small_expected_counts(
    success_t: int, n_t: int, success_c: int, n_c: int, threshold: float = SMALL_EXPECTED_COUNT
) -> bool:
    pooled = (success_t + success_c) / (n_t + n_c)
    expected = (
        n_t * pooled,
        n_t * (1 - pooled),
        n_c * pooled,
        n_c * (1 - pooled),
    )
    return min(expected) < threshold


def _proportion_difference(
    success_t,
    n_t,
    success_c,
    n_c,
    alpha: float,
    small_count_threshold: float = SMALL_EXPECTED_COUNT,
) -> dict:
    """Difference of two proportions, treatment minus control.

    Default: two-sided z-test with the pooled proportion (equivalent to the
    2x2 chi-square test) for the p-value, and a Wald interval with the
    unpooled standard error.
    If any expected cell count is below small_count_threshold, or a standard
    error is zero, the p-value is Fisher's exact test and the interval is the
    Newcombe hybrid score interval.
    The p-value and the interval use different standard errors, so they can
    disagree near the boundary. Significance always follows the p-value.
    """
    if n_t <= 0 or n_c <= 0:
        raise AnalysisInputError("One of the groups has no users for a proportion.")
    success_t = int(success_t)
    success_c = int(success_c)
    n_t = int(n_t)
    n_c = int(n_c)
    p_t = success_t / n_t
    p_c = success_c / n_c
    diff = p_t - p_c
    se = math.sqrt(p_t * (1 - p_t) / n_t + p_c * (1 - p_c) / n_c)
    z_crit = _normal_ppf(1 - alpha / 2)
    pooled = (success_t + success_c) / (n_t + n_c)
    se_pooled = math.sqrt(pooled * (1 - pooled) * (1 / n_t + 1 / n_c))
    if (
        se == 0
        or se_pooled == 0
        or _small_expected_counts(success_t, n_t, success_c, n_c, small_count_threshold)
    ):
        method = "fisher_exact_newcombe"
        z = None
        p_value = _fisher_exact_two_sided(success_t, n_t, success_c, n_c)
        ci_low, ci_high = _newcombe_interval(success_t, n_t, success_c, n_c, z_crit)
    else:
        method = "pooled_z_wald"
        z = diff / se_pooled
        p_value = _normal_sf_two_sided(z)
        ci_low = diff - z_crit * se
        ci_high = diff + z_crit * se
    relative = None if p_c == 0 else diff / p_c
    return {
        "n_treatment": n_t,
        "n_control": n_c,
        "success_treatment": success_t,
        "success_control": success_c,
        "rate_treatment": p_t,
        "rate_control": p_c,
        "absolute_effect": diff,
        "relative_effect": relative,
        "standard_error": se,
        "standard_error_pooled": se_pooled,
        "ci_low": ci_low,
        "ci_high": ci_high,
        "z": _finite(z),
        "p_value": p_value,
        "alpha": alpha,
        "significant": bool(p_value < alpha),
        "method": method,
        "small_count_threshold": small_count_threshold,
    }


def _user_flag(
    events: pd.DataFrame,
    users: pd.DataFrame,
    names: list[str],
    window: pd.Timedelta,
    start_offset: pd.Timedelta | None = None,
    start_exclusive: bool = False,
) -> pd.Series:
    if not names:
        return pd.Series(False, index=users.index)
    if start_offset is None:
        start_offset = pd.Timedelta(0)
    selected = events[events["event_name"].isin(names)].copy()
    merged = users[["user_id", "assigned_at"]].merge(selected, on="user_id", how="left")
    start = merged["assigned_at"] + start_offset
    after_start = merged["event_ts"] > start if start_exclusive else merged["event_ts"] >= start
    in_window = merged["event_ts"].notna() & after_start & (merged["event_ts"] <= start + window)
    flagged = set(merged.loc[in_window, "user_id"])
    return users["user_id"].isin(flagged)


def _first_registration_mask(users: pd.DataFrame) -> pd.Series:
    from src.validation import ContractError, first_registration_mask

    try:
        return first_registration_mask(users)
    except ContractError as exc:
        raise AnalysisInputError(str(exc)) from exc


def _variant_roles(config: dict) -> tuple[str, str]:
    variants = list(config["variants"])
    if len(variants) != 2 or len(set(variants)) != 2:
        raise AnalysisInputError("The config must list exactly two distinct variants.")
    control = config.get("control_variant")
    treatment = config.get("treatment_variant")
    if control is None and treatment is None:
        if "control" in variants and "treatment" in variants:
            return "control", "treatment"
        raise AnalysisInputError(
            "Could not tell which variant is control. "
            "Set control_variant and treatment_variant when the labels are not control and treatment."
        )
    if control is None or treatment is None:
        raise AnalysisInputError("Set both control_variant and treatment_variant, or neither.")
    if control not in variants or treatment not in variants or control == treatment:
        raise AnalysisInputError("control_variant and treatment_variant must be the two configured variants.")
    return str(control), str(treatment)



def _validate_loaded_tables(
    users: pd.DataFrame,
    assignments: pd.DataFrame,
    events: pd.DataFrame,
    config: dict,
) -> None:
    """Apply the same contract checks for directory input and separate files."""
    try:
        from src.validation import ContractError, validate_contract
    except ImportError as exc:
        raise AnalysisInputError("src.validation is required to check the input contract.") from exc
    tables = {
        "users": users.copy(),
        "experiment_assignments": assignments.copy(),
        "events": events.copy(),
    }
    try:
        validate_contract(tables, config)
    except ContractError as exc:
        raise AnalysisInputError(str(exc)) from exc
    except KeyError as exc:
        raise AnalysisInputError(f"The input is missing a required contract field: {exc}.") from exc



def _planned_group_sizes(config: dict) -> tuple[int | None, int | None]:
    """Optional planned sizes fixed before the analysis.

    Both absent or both null means the planned sample was not registered.
    One without the other is a config error.
    """
    control = config.get("planned_n_control")
    treatment = config.get("planned_n_treatment")
    control_missing = control in (None, "")
    treatment_missing = treatment in (None, "")
    if control_missing and treatment_missing:
        return None, None
    if control_missing or treatment_missing:
        raise AnalysisInputError(
            "Set both planned_n_control and planned_n_treatment, or neither."
        )
    sizes = []
    for key, value in (("planned_n_control", control), ("planned_n_treatment", treatment)):
        if isinstance(value, bool) or not isinstance(value, (int, float)) or float(value) != int(value) or int(value) <= 0:
            raise AnalysisInputError(f"{key} must be a positive whole number.")
        sizes.append(int(value))
    return sizes[0], sizes[1]


def analyze(
    users: pd.DataFrame,
    assignments: pd.DataFrame,
    events: pd.DataFrame,
    config: dict,
) -> dict:
    missing_cfg = [
        key
        for key in REQUIRED_CONFIG
        if key not in config or config[key] in (None, "", [])
    ]
    if missing_cfg:
        raise AnalysisInputError(
            "The config is missing required parameters: " + ", ".join(missing_cfg) + "."
        )

    _require_columns(users, "users")
    _require_columns(assignments, "experiment_assignments")
    _require_columns(events, "events")
    _validate_loaded_tables(users, assignments, events, config)

    alpha = float(config["alpha"]) if config.get("alpha") is not None else 0.05
    srm_alpha = float(config["srm_alpha"]) if config.get("srm_alpha") is not None else 0.001
    small_count_threshold = (
        float(config["small_expected_count_threshold"])
        if config.get("small_expected_count_threshold") not in (None, "")
        else SMALL_EXPECTED_COUNT
    )
    if not small_count_threshold > 0:
        raise AnalysisInputError("small_expected_count_threshold must be positive.")
    if not 0 < alpha < 1 or not 0 < srm_alpha < 1:
        raise AnalysisInputError("alpha and srm_alpha must be between 0 and 1.")

    control, treatment = _variant_roles(config)
    allocation = config["planned_allocation"]
    if not isinstance(allocation, dict) or control not in allocation or treatment not in allocation:
        raise AnalysisInputError("planned_allocation must contain both configured variants.")
    planned_control = float(allocation[control])
    planned_treatment = float(allocation[treatment])
    if not 0 < planned_control < 1 or not 0 < planned_treatment < 1:
        raise AnalysisInputError("Each planned allocation share must be between 0 and 1.")
    if not math.isclose(planned_control + planned_treatment, 1.0, abs_tol=1e-6):
        raise AnalysisInputError("Planned allocation shares must sum to 1.")

    window_hours = float(config["activation_window_hours"])
    if window_hours <= 0:
        raise AnalysisInputError("activation_window_hours must be positive.")
    window = pd.Timedelta(hours=window_hours)

    if isinstance(config["data_as_of"], pd.Timestamp):
        if config["data_as_of"].tzinfo is None:
            raise AnalysisInputError("data_as_of must include a timezone.")
    else:
        raw_as_of = str(config["data_as_of"]).strip()
        if not __import__("re").search(r"(?:Z|[+-]\d{2}:?\d{2})$", raw_as_of):
            raise AnalysisInputError("data_as_of must include a timezone.")
    data_as_of = pd.to_datetime(config["data_as_of"], utc=True, errors="coerce")
    if pd.isna(data_as_of):
        raise AnalysisInputError("data_as_of is unreadable or has no timezone.")

    activation_events = list(config["activation_events"])
    if not activation_events:
        raise AnalysisInputError("activation_events is empty.")

    users = users.copy()
    assignments = assignments.copy()
    events = events.copy()
    users["registered_at"] = _as_utc(users["registered_at"], "registered_at")
    assignments["assigned_at"] = _as_utc(assignments["assigned_at"], "assigned_at")
    events["event_ts"] = _as_utc(events["event_ts"], "event_ts")

    experiment_id = config["experiment_id"]
    assigned = assignments[assignments["experiment_id"].astype(str) == str(experiment_id)].copy()
    if assigned.empty:
        raise AnalysisInputError(f"No assignments for experiment_id={experiment_id}.")
    if assigned["user_id"].isna().any() or assigned["variant"].isna().any():
        raise AnalysisInputError("Assignments contain an empty user_id or variant.")
    if assigned.duplicated(["experiment_id", "user_id"]).any():
        raise AnalysisInputError("A user is assigned more than once in this experiment.")

    unknown = sorted(set(assigned["variant"].astype(str)) - {control, treatment})
    if unknown:
        raise AnalysisInputError(
            "Assignments contain variants outside the config: " + ", ".join(map(str, unknown)) + "."
        )

    notes: list[str] = []
    if "is_first_registration" in users.columns:
        eligible_ids = set(users.loc[_first_registration_mask(users), "user_id"])
    else:
        first = users.sort_values("registered_at").drop_duplicates("user_id", keep="first")
        eligible_ids = set(first["user_id"])
        notes.append(
            "is_first_registration is absent: the earliest registration of each user_id is treated as the first. "
            "Repeat accounts of the same person without a shared identifier are not removed."
        )

    assigned = assigned[assigned["user_id"].isin(eligible_ids)].copy()
    if assigned.empty:
        raise AnalysisInputError("No assigned users remain after the eligibility rule.")

    missing_users = sorted(set(assigned["user_id"]) - set(users["user_id"]))
    if missing_users:
        raise AnalysisInputError("Some assigned users are missing from the users table.")

    if not events["event_name"].isin(activation_events).any():
        raise AnalysisInputError(
            "None of the configured activation events appears in the data: "
            + ", ".join(map(str, activation_events))
            + "."
        )

    experiment_events = events[events["user_id"].isin(set(assigned["user_id"]))]

    n_control = int((assigned["variant"] == control).sum())
    n_treatment = int((assigned["variant"] == treatment).sum())
    if n_control == 0 or n_treatment == 0:
        raise AnalysisInputError("One of the variants has no eligible assigned users.")
    n_total = n_control + n_treatment
    expected_control = n_total * planned_control
    expected_treatment = n_total * planned_treatment
    srm_stat = (n_control - expected_control) ** 2 / expected_control + (
        n_treatment - expected_treatment
    ) ** 2 / expected_treatment
    srm_p = _chi_square_sf_df1(srm_stat)
    srm_flag = srm_p < srm_alpha

    window_closed = assigned["assigned_at"] + window <= data_as_of
    open_windows = int((~window_closed).sum())

    result = {
        "status": "ok",
        "experiment_id": experiment_id,
        "control_variant": control,
        "treatment_variant": treatment,
        "n_control": n_control,
        "n_treatment": n_treatment,
        "open_windows": open_windows,
        "srm_statistic": srm_stat,
        "srm_p_value": srm_p,
        "srm_alpha": srm_alpha,
        "srm_flag": bool(srm_flag),
        "alpha": alpha,
        "data_source_label": config.get("data_source_label"),
        "primary": None,
        "guardrails": {},
        "diagnostics": {},
        "decision": None,
        "notes": notes,
    }

    if srm_flag:
        result["status"] = "invalid"
        result["notes"].append(
            "The SRM p-value is below the configured threshold. "
            "The effect is not interpreted until assignment or the pipeline is investigated. "
            "An SRM signal is not proof of a specific failure."
        )
        result["decision"] = {
            "outcome": "invalid",
            "recommendation": "Do not interpret the effect.",
        }
        return result

    planned_n_control, planned_n_treatment = _planned_group_sizes(config)
    result["planned_n_control"] = planned_n_control
    result["planned_n_treatment"] = planned_n_treatment
    if planned_n_control is None:
        result["planned_sample_registered"] = False
        result["notes"].append(
            "The planned sample size was not registered in the config. "
            "The fixed horizon cannot be checked against a planned sample."
        )
    else:
        result["planned_sample_registered"] = True
        result["planned_sample_reached"] = (
            n_control >= planned_n_control and n_treatment >= planned_n_treatment
        )

    if open_windows:
        result["status"] = "incomplete"
        result["notes"].append(
            "The activation window is not closed for every eligible assigned user. "
            "The confirmatory effect is not computed. "
            "Users with an open window are not dropped, because that would shift the population toward earlier cohorts."
        )
        result["decision"] = {
            "outcome": "incomplete",
            "recommendation": "Do not interpret the effect.",
        }
        return result

    if planned_n_control is not None and not result["planned_sample_reached"]:
        result["status"] = "incomplete"
        result["notes"].append(
            "The planned sample size has not been reached. "
            "The confirmatory effect is not computed, because the fixed horizon is not complete."
        )
        result["decision"] = {
            "outcome": "incomplete",
            "recommendation": "Do not interpret the effect.",
        }
        return result

    assigned["activated"] = _user_flag(experiment_events, assigned, activation_events, window)
    result["primary"] = _proportion_difference(
        int(assigned.loc[assigned["variant"] == treatment, "activated"].sum()),
        n_treatment,
        int(assigned.loc[assigned["variant"] == control, "activated"].sum()),
        n_control,
        alpha,
        small_count_threshold,
    )
    if planned_n_control is None:
        result["primary"]["role"] = "exploratory"
        result["primary"]["role_note"] = (
            "The result is exploratory, because the planned sample size was not registered "
            "before the analysis. A confirmatory result needs planned_n_control and "
            "planned_n_treatment fixed in the config and reached by both groups."
        )
    else:
        result["primary"]["role"] = "confirmatory"
        result["primary"]["role_note"] = (
            "The result is confirmatory: the activation window is closed for every eligible "
            "user and both groups reached the planned sample size registered in the config."
        )
    result["primary"]["metric"] = "ordered_or_clicked_to_activate_card"

    guardrail_specs = {
        "onboarding_error": ("onboarding_error_events", "increase"),
        "early_retention": ("retention_events", "decrease"),
    }
    for name, (key, harm) in guardrail_specs.items():
        names = list(config.get(key) or [])
        if not names:
            result["guardrails"][name] = {
                "status": "not_computed",
                "note": f"{key} is empty, so this guardrail is not calculated.",
            }
            continue
        metric_window = window
        start_offset = None
        start_exclusive = False
        if name == "early_retention":
            if config.get("retention_window_hours") in (None, ""):
                raise AnalysisInputError(
                    "retention_window_hours must be set before early retention is calculated."
                )
            retention_hours = float(config["retention_window_hours"])
            if retention_hours <= 0:
                raise AnalysisInputError("retention_window_hours must be positive.")
            metric_window = pd.Timedelta(hours=retention_hours)
            start_offset = window
            start_exclusive = True
            if (assigned["assigned_at"] + window + metric_window > data_as_of).any():
                result["guardrails"][name] = {
                    "status": "incomplete",
                    "note": "The early-retention window is not closed for every eligible assigned user.",
                }
                continue
        if name == "onboarding_error" and not events["event_name"].isin(names).any():
            result["notes"].append(
                "No configured onboarding-error event appears in the data. "
                "This is treated as no onboarding errors, not as a contract error."
            )
        flag = _user_flag(
            experiment_events,
            assigned,
            names,
            metric_window,
            start_offset,
            start_exclusive,
        )
        stats = _proportion_difference(
            int(flag[assigned["variant"] == treatment].sum()),
            n_treatment,
            int(flag[assigned["variant"] == control].sum()),
            n_control,
            alpha,
            small_count_threshold,
        )
        harmful = stats["absolute_effect"] > 0 if harm == "increase" else stats["absolute_effect"] < 0
        excludes_zero = stats["ci_low"] > 0 or stats["ci_high"] < 0
        stats["status"] = "ok"
        stats["role"] = "guardrail"
        stats["harm_direction"] = harm
        stats["worsened"] = bool(harmful and excludes_zero)
        stats["multiplicity_note"] = (
            "A guardrail is not a confirmatory hypothesis. Its interval is not adjusted for multiplicity."
        )
        stats["safety_note"] = (
            "If deterioration is not detected, that is not proof that the guardrail did not deteriorate."
        )
        result["guardrails"][name] = stats

    for name, key in (
        ("onboarding_completion", "onboarding_complete_events"),
        ("successful_card_activation", "successful_activation_events"),
    ):
        names = list(config.get(key) or [])
        if not names:
            continue
        if name == "successful_card_activation" and not events["event_name"].isin(names).any():
            result["diagnostics"][name] = {
                "status": "not_computed",
                "note": (
                    "No configured successful-activation event appears in the data. "
                    "Success is not inferred from the activation click."
                ),
            }
            continue
        flag = _user_flag(experiment_events, assigned, names, window)
        stats = _proportion_difference(
            int(flag[assigned["variant"] == treatment].sum()),
            n_treatment,
            int(flag[assigned["variant"] == control].sum()),
            n_control,
            alpha,
            small_count_threshold,
        )
        stats["status"] = "ok"
        stats["role"] = "diagnostic"
        stats["multiplicity_note"] = (
            "A diagnostic is not a confirmatory hypothesis. Its interval is not adjusted for multiplicity."
        )
        result["diagnostics"][name] = stats

    result["decision"] = _decision(result, config)
    result["notes"].append(
        "A non-significant primary result does not prove that there is no effect."
    )
    result["notes"].append(
        "Guardrail and diagnostic intervals are not adjusted for multiplicity."
    )
    if config.get("data_source_label") == "synthetic":
        result["notes"].append(
            "The data source is labeled synthetic. These results are not a real bank outcome."
        )
    return result


def _decision(result: dict, config: dict) -> dict:
    primary = result["primary"]
    worsened = [
        name
        for name, stats in result["guardrails"].items()
        if isinstance(stats, dict) and stats.get("worsened")
    ]
    incomplete_guardrails = [
        name
        for name, stats in result["guardrails"].items()
        if isinstance(stats, dict) and stats.get("status") == "incomplete"
    ]
    threshold = config.get("practical_significance_threshold")
    caveat = (
        "Absence of detected guardrail deterioration is not proof that the guardrails did not deteriorate."
    )
    base = {
        "guardrails_worsened": worsened,
        "guardrails_incomplete": incomplete_guardrails,
        "practical_significance_threshold": None if threshold in (None, "") else float(threshold),
        "caveat": caveat,
    }
    if worsened:
        base["outcome"] = "negative"
        base["recommendation"] = "Do not roll out. A guardrail deterioration was detected."
        return base
    if primary["absolute_effect"] < 0 and primary["significant"]:
        base["outcome"] = "negative"
        base["recommendation"] = "Do not roll out. A decrease in the primary metric was detected."
        return base
    if threshold in (None, ""):
        base["outcome"] = "threshold_not_set"
        base["recommendation"] = (
            "No rollout recommendation is made, because practical_significance_threshold "
            "was not fixed in the config before analysis."
        )
        return base
    if primary.get("role") != "confirmatory":
        base["outcome"] = "exploratory_only"
        base["recommendation"] = (
            "No rollout recommendation is made, because the primary result is exploratory: "
            "the planned sample size was not registered before analysis."
        )
        return base
    threshold = float(threshold)
    if primary["significant"] and primary["absolute_effect"] > 0:
        if primary["absolute_effect"] >= threshold:
            if incomplete_guardrails:
                base["outcome"] = "guardrail_incomplete"
                base["recommendation"] = (
                    "Do not roll out yet. The primary effect meets the practical threshold, "
                    "but a guardrail window is incomplete."
                )
                return base
            base["outcome"] = "positive_and_practically_meaningful"
            base["recommendation"] = (
                "Rollout can be considered. The metric is a click, not proven access to the card. "
                + caveat
            )
            return base
        base["outcome"] = "significant_but_practically_small"
        base["recommendation"] = "Do not roll out because of statistical significance alone."
        return base
    base["outcome"] = "effect_not_detected"
    base["recommendation"] = (
        "Keep the current onboarding unless there is another reason to change it. "
        "A non-significant result is not proof of no effect and not proof of equivalence."
    )
    return base


def load_table(path: Path) -> pd.DataFrame:
    if path.suffix.lower() == ".csv":
        return pd.read_csv(path)
    if path.suffix.lower() == ".parquet":
        return pd.read_parquet(path)
    raise AnalysisInputError(f"Unsupported table format: {path.name}.")


def analyze_directory(input_dir: Path, config: dict) -> dict:
    """Validate a contract directory, then run the analysis."""
    try:
        from src.validation import ContractError, load_tables, validate_contract
    except ImportError as exc:
        raise AnalysisInputError("src.validation is required to read a contract directory.") from exc

    try:
        tables = load_tables(input_dir)
        validate_contract(tables, config)
    except ContractError as exc:
        raise AnalysisInputError(str(exc)) from exc

    result = analyze(
        tables["users"],
        tables["experiment_assignments"],
        tables["events"],
        config,
    )
    return result



def _fmt(value: object, digits: int = 4) -> str:
    if value is None:
        return "not available"
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def _ci_label(metric: dict) -> str:
    alpha = metric.get("alpha")
    if not isinstance(alpha, (int, float)):
        return "The"
    level = (1 - float(alpha)) * 100
    return f"{level:g}%"


def _metric_lines(name: str, metric: dict | None) -> list[str]:
    if not metric:
        return [f"### {name}", "", "Not computed.", ""]
    if metric.get("status") == "not_computed" or "absolute_effect" not in metric:
        note = metric.get("note") or metric.get("status") or "Not computed."
        return [f"### {name}", "", str(note), ""]
    lines = [
        f"### {name}",
        "",
        f"- Control: {_fmt(metric.get('success_control'))} of {_fmt(metric.get('n_control'))}, rate {_fmt(metric.get('rate_control'))}.",
        f"- Treatment: {_fmt(metric.get('success_treatment'))} of {_fmt(metric.get('n_treatment'))}, rate {_fmt(metric.get('rate_treatment'))}.",
        f"- Absolute effect, treatment minus control: {_fmt(metric.get('absolute_effect'))}.",
        f"- {_ci_label(metric)} confidence interval: {_fmt(metric.get('ci_low'))} to {_fmt(metric.get('ci_high'))}.",
        f"- p-value: {_fmt(metric.get('p_value'))}.",
    ]
    if metric.get("method") == "fisher_exact_newcombe":
        lines.append(
            "- Method: Fisher exact p-value and Newcombe score interval, because expected cell counts are small."
        )
    elif metric.get("method") == "pooled_z_wald":
        lines.append(
            "- Method: two-sided z-test with the pooled proportion; Wald interval with the unpooled standard error."
        )
    ci_low, ci_high = metric.get("ci_low"), metric.get("ci_high")
    if isinstance(ci_low, float) and isinstance(ci_high, float) and "significant" in metric:
        excludes_zero = ci_low > 0 or ci_high < 0
        if excludes_zero != bool(metric["significant"]):
            lines.append(
                "- The interval and the test disagree here. They use different methods, which can happen "
                "in small groups or near the boundary. Significance follows the p-value; "
                "for a guardrail, deterioration is decided by the interval."
            )
    if metric.get("role_note"):
        lines.append(f"- Role: `{metric.get('role')}`. {metric['role_note']}")
    if "worsened" in metric:
        lines.append(f"- Deterioration detected: {_fmt(metric.get('worsened'))}.")
    if metric.get("safety_note"):
        lines.append(f"- {metric['safety_note']}")
    lines.append("")
    return lines


def render_markdown(result: dict) -> str:
    """Render the computed analysis result. Does not recompute any number."""
    lines = [
        "# Analysis result",
        "",
        f"- Status: `{result.get('status')}`.",
        f"- Experiment: `{result.get('experiment_id')}`.",
        f"- Data source label: `{result.get('data_source_label')}`.",
        f"- Eligible users: control {_fmt(result.get('n_control'))}, treatment {_fmt(result.get('n_treatment'))}.",
        f"- Open activation windows: {_fmt(result.get('open_windows'))}.",
        f"- SRM p-value: {_fmt(result.get('srm_p_value'))}, threshold {_fmt(result.get('srm_alpha'))}, flag {_fmt(result.get('srm_flag'))}.",
    ]
    if result.get("planned_sample_registered") is False:
        lines.append("- Planned sample size: not registered in the config.")
    elif result.get("planned_sample_registered") is True:
        lines.append(
            "- Planned sample size: control "
            + _fmt(result.get("planned_n_control"))
            + ", treatment "
            + _fmt(result.get("planned_n_treatment"))
            + ", reached "
            + _fmt(result.get("planned_sample_reached"))
            + "."
        )
    lines.append("")
    if result.get("data_source_label") == "synthetic":
        lines.extend(
            [
                "The data source is labeled synthetic. These results are not a real bank outcome.",
                "",
            ]
        )
    lines.extend(["## Primary metric", ""])
    lines.extend(_metric_lines("Ordered or clicked to activate a card", result.get("primary")))
    lines.extend(["## Guardrails", ""])
    guardrails = result.get("guardrails") or {}
    lines.extend(_metric_lines("Onboarding error rate", guardrails.get("onboarding_error")))
    lines.extend(_metric_lines("Early retention", guardrails.get("early_retention")))
    lines.extend(["## Diagnostics", ""])
    diagnostics = result.get("diagnostics") or {}
    lines.extend(_metric_lines("Onboarding completion", diagnostics.get("onboarding_completion")))
    lines.extend(_metric_lines("Successful card activation", diagnostics.get("successful_card_activation")))
    decision = result.get("decision") or {}
    lines.extend(
        [
            "## Decision",
            "",
            f"- Outcome: `{decision.get('outcome')}`.",
            f"- {decision.get('recommendation') or 'No recommendation.'}",
        ]
    )
    if decision.get("caveat"):
        lines.append(f"- {decision['caveat']}")
    lines.append("")
    notes = result.get("notes") or []
    if notes:
        lines.extend(["## Notes", ""])
        lines.extend(f"- {note}" for note in notes)
        lines.append("")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="A/B analysis on the documented input contract")
    parser.add_argument("--input", help="Directory with contract CSV tables.")
    parser.add_argument("--users")
    parser.add_argument("--assignments")
    parser.add_argument("--events")
    parser.add_argument("--config", required=True)
    parser.add_argument("--output", required=True)
    parser.add_argument("--markdown", help="Optional English report written from the computed result.")
    args = parser.parse_args(argv)

    try:
        config = json.loads(Path(args.config).read_text(encoding="utf-8"))
        if args.input:
            result = analyze_directory(Path(args.input), config)
        else:
            if not (args.users and args.assignments and args.events):
                raise AnalysisInputError(
                    "Pass --input with a contract directory, or --users, --assignments and --events."
                )
            result = analyze(
                load_table(Path(args.users)),
                load_table(Path(args.assignments)),
                load_table(Path(args.events)),
                config,
            )
    except AnalysisInputError as exc:
        print(f"Analysis input error: {exc}", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError) as exc:
        print(f"Analysis input error: {exc}", file=sys.stderr)
        return 2

    Path(args.output).write_text(
        json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False) + "\n",
        encoding="utf-8",
    )
    if args.markdown:
        Path(args.markdown).write_text(render_markdown(result), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
