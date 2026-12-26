"""Input-contract validation and data-quality checks.

Reads only the documented contract and the experiment config.
Does not depend on a synthetic generator, seed, row counts, or expected effect.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import pandas as pd

REQUIRED = {
    "users": ["user_id", "registered_at"],
    "experiment_assignments": ["experiment_id", "user_id", "variant", "assigned_at"],
    "events": ["event_id", "user_id", "event_name", "event_ts"],
}
OPTIONAL_EXPOSURES = ["experiment_id", "user_id", "variant_shown", "exposed_at"]
TIME_COLUMNS = {
    "users": ["registered_at"],
    "experiment_assignments": ["assigned_at"],
    "events": ["event_ts"],
    "experiment_exposures": ["exposed_at"],
}


class ContractError(Exception):
    """Input does not match the data contract."""


TRUE_FLAGS = {"true", "1", "yes", "t", "y"}
FALSE_FLAGS = {"false", "0", "no", "f", "n"}


def first_registration_mask(users: pd.DataFrame) -> pd.Series:
    """Eligible first registrations. Same rule for validation and analysis.

    Accepted true values: true, 1, yes, t, y.
    Accepted false values: false, 0, no, f, n.
    A blank value is not a first registration.
    Any other value is a contract error.
    """
    raw = users["is_first_registration"]
    if pd.api.types.is_bool_dtype(raw):
        return raw.fillna(False).astype(bool)
    text = raw.astype(str).str.strip().str.lower()
    blank = raw.isna() | text.eq("") | text.eq("nan") | text.eq("<na>")
    unknown = ~text.isin(TRUE_FLAGS | FALSE_FLAGS) & ~blank
    if unknown.any():
        values = sorted(set(text[unknown]))
        raise ContractError(
            "is_first_registration has values that are not boolean: " + ", ".join(values) + "."
        )
    return text.isin(TRUE_FLAGS)



def _read_csv(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path, dtype=str, keep_default_na=False)
    except Exception as exc:  # noqa: BLE001
        raise ContractError(f"Could not read {path.name}: {exc}") from exc


def _blank(series: pd.Series) -> pd.Series:
    return series.isna() | series.astype(str).str.strip().eq("")


def _parse_time(series: pd.Series, label: str) -> pd.Series:
    raw = series.astype(str).str.strip()
    has_tz = raw.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", regex=True)
    if (~has_tz & raw.ne("")).any():
        raise ContractError(f"{label}: timestamps must include a timezone.")
    parsed = pd.to_datetime(raw.where(raw.ne(""), None), utc=True, errors="coerce")
    bad = raw.ne("") & parsed.isna()
    if bad.any():
        raise ContractError(f"{label}: contains an unparseable timestamp.")
    return parsed


def load_config(path: Path) -> dict:
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:  # noqa: BLE001
        raise ContractError(f"Could not read config {path}: {exc}") from exc
    missing = [
        key
        for key in (
            "experiment_id",
            "variants",
            "planned_allocation",
            "activation_window_hours",
            "data_as_of",
            "activation_events",
        )
        if key not in config or config[key] in (None, "", [])
    ]
    if missing:
        raise ContractError("Config is missing required parameters: " + ", ".join(missing))
    allocation = config["planned_allocation"]
    if set(allocation) != set(config["variants"]):
        raise ContractError("planned_allocation must contain exactly the variants listed in variants.")
    total = sum(float(v) for v in allocation.values())
    if not math.isclose(total, 1.0, abs_tol=1e-6):
        raise ContractError("Planned allocation shares must sum to 1.")
    if float(config["activation_window_hours"]) <= 0:
        raise ContractError("activation_window_hours must be positive.")
    return config


def load_tables(input_dir: Path) -> dict[str, pd.DataFrame]:
    tables: dict[str, pd.DataFrame] = {}
    for name, columns in REQUIRED.items():
        path = input_dir / f"{name}.csv"
        if not path.exists():
            raise ContractError(f"Required table {name}.csv is missing.")
        frame = _read_csv(path)
        absent = [col for col in columns if col not in frame.columns]
        if absent:
            raise ContractError(f"{name}.csv is missing required columns: " + ", ".join(absent))
        tables[name] = frame
    exposure_path = input_dir / "experiment_exposures.csv"
    if exposure_path.exists():
        frame = _read_csv(exposure_path)
        absent = [col for col in OPTIONAL_EXPOSURES if col not in frame.columns]
        if absent:
            raise ContractError(
                "experiment_exposures.csv is missing required columns: " + ", ".join(absent)
            )
        tables["experiment_exposures"] = frame
    return tables


def validate_contract(tables: dict[str, pd.DataFrame], config: dict) -> None:
    users = tables["users"]
    assignments = tables["experiment_assignments"]
    events = tables["events"]

    for name, columns in (
        ("users", ["user_id", "registered_at"]),
        ("experiment_assignments", ["experiment_id", "user_id", "variant", "assigned_at"]),
        ("events", ["event_id", "user_id", "event_name", "event_ts"]),
    ):
        for col in columns:
            if _blank(tables[name][col]).any():
                raise ContractError(f"{name}.{col}: required values are empty.")

    if users["user_id"].duplicated().any():
        raise ContractError("users.user_id must be unique.")
    if events["event_id"].duplicated().any():
        raise ContractError("events.event_id must be unique.")

    for name, columns in TIME_COLUMNS.items():
        if name not in tables:
            continue
        for col in columns:
            tables[name][col] = _parse_time(tables[name][col], f"{name}.{col}")

    allowed = set(config["variants"])
    unknown = sorted(set(assignments["variant"]) - allowed)
    if unknown:
        raise ContractError("Unknown variant values: " + ", ".join(unknown))

    activation = set(config["activation_events"])
    if not events["event_name"].isin(activation).any():
        raise ContractError(
            "None of the activation events from the config appear in events: "
            + ", ".join(config["activation_events"])
        )

    data_as_of = pd.to_datetime(config["data_as_of"], utc=True, errors="coerce")
    if pd.isna(data_as_of):
        raise ContractError("data_as_of must be a timestamp with a timezone.")
    config["_data_as_of"] = data_as_of


def _chi_square_srm(counts: dict[str, int], allocation: dict[str, float]) -> tuple[float, float]:
    total = sum(counts.values())
    if total == 0:
        return 0.0, 1.0
    chi = 0.0
    for variant, share in allocation.items():
        expected = total * float(share)
        if expected <= 0:
            continue
        chi += (counts.get(variant, 0) - expected) ** 2 / expected
    # Survival function of chi-square with 1 degree of freedom.
    p_value = math.erfc(math.sqrt(chi / 2.0)) if chi > 0 else 1.0
    return chi, p_value


def quality_checks(tables: dict[str, pd.DataFrame], config: dict) -> dict:
    users = tables["users"]
    assignments = tables["experiment_assignments"]
    events = tables["events"]
    experiment_id = config["experiment_id"]
    assigned = assignments[assignments["experiment_id"] == experiment_id].copy()

    findings: list[dict] = []
    critical = False

    dup_assign = assigned.duplicated(["experiment_id", "user_id"]).sum()
    if dup_assign:
        critical = True
        findings.append({"check": "duplicate_assignments", "severity": "critical", "count": int(dup_assign)})

    missing_users = ~assigned["user_id"].isin(set(users["user_id"]))
    if missing_users.any():
        critical = True
        findings.append(
            {"check": "assignment_without_user", "severity": "critical", "count": int(missing_users.sum())}
        )

    eligible = assigned.copy()
    eligibility_note = None
    if "is_first_registration" in users.columns:
        flags = pd.Series(
            first_registration_mask(users).to_numpy(),
            index=users["user_id"],
        )
        eligible = eligible[eligible["user_id"].map(flags).fillna(False).astype(bool)]
    else:
        eligibility_note = (
            "Column is_first_registration is absent: each user_id is treated as its own first registration. "
            "Repeat accounts of the same person cannot be removed without a shared identifier."
        )

    counts = {variant: int((eligible["variant"] == variant).sum()) for variant in config["variants"]}
    chi, p_value = _chi_square_srm(counts, config["planned_allocation"])
    srm_alpha = float(config.get("srm_alpha", 0.001))
    srm_flag = p_value < srm_alpha
    if srm_flag:
        critical = True
    findings.append(
        {
            "check": "srm",
            "severity": "critical" if srm_flag else "ok",
            "counts": counts,
            "chi_square": round(chi, 6),
            "p_value": p_value,
            "threshold": srm_alpha,
        }
    )

    merged = events.merge(
        assigned[["user_id", "assigned_at", "variant"]],
        on="user_id",
        how="left",
    )
    before = merged["assigned_at"].notna() & (merged["event_ts"] < merged["assigned_at"])
    if before.any():
        findings.append({"check": "events_before_assignment", "severity": "warning", "count": int(before.sum())})

    orphan_events = ~events["user_id"].isin(set(users["user_id"]))
    if orphan_events.any():
        findings.append(
            {"check": "event_without_user", "severity": "warning", "count": int(orphan_events.sum())}
        )

    after_extract = events["event_ts"] > config["_data_as_of"]
    if after_extract.any():
        findings.append(
            {"check": "events_after_data_as_of", "severity": "warning", "count": int(after_extract.sum())}
        )

    window = pd.to_timedelta(float(config["activation_window_hours"]), unit="h")
    closed = eligible["assigned_at"] + window <= config["_data_as_of"]
    incomplete = int((~closed).sum())
    window_complete = incomplete == 0 and len(eligible) > 0
    findings.append(
        {
            "check": "activation_window_complete",
            "severity": "ok" if window_complete else "incomplete",
            "users_with_open_window": incomplete,
            "eligible_users": int(len(eligible)),
        }
    )

    if "experiment_exposures" in tables:
        exposures = tables["experiment_exposures"]
        exposures = exposures[exposures["experiment_id"] == experiment_id]
        joined = exposures.merge(assigned[["user_id", "variant"]], on="user_id", how="left")
        mismatch = joined["variant"].notna() & (joined["variant_shown"] != joined["variant"])
        findings.append(
            {
                "check": "exposure_mismatch",
                "severity": "warning" if mismatch.any() else "ok",
                "count": int(mismatch.sum()),
            }
        )
    else:
        findings.append(
            {
                "check": "exposure_mismatch",
                "severity": "not_checked",
                "detail": "experiment_exposures is absent: group contamination cannot be checked.",
            }
        )

    status = "invalid" if critical else ("incomplete" if not window_complete else "ok")
    return {
        "status": status,
        "eligible_users": int(len(eligible)),
        "eligibility_note": eligibility_note,
        "findings": findings,
        "data_source_label": config.get("data_source_label"),
    }


def run(input_dir: Path, config_path: Path) -> dict:
    config = load_config(config_path)
    tables = load_tables(input_dir)
    validate_contract(tables, config)
    return quality_checks(tables, config)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Validate the A/B test input contract and data quality.")
    parser.add_argument("--input", required=True, help="Directory with the contract CSV tables.")
    parser.add_argument("--config", required=True, help="Experiment config JSON.")
    parser.add_argument("--report", help="Where to write the data-quality report.")
    args = parser.parse_args(argv)
    try:
        report = run(Path(args.input), Path(args.config))
    except ContractError as exc:
        print(f"Data contract error: {exc}", file=sys.stderr)
        return 2
    text = json.dumps(report, ensure_ascii=False, indent=2, default=str)
    if args.report:
        Path(args.report).write_text(text + "\n", encoding="utf-8")
    print(text)
    return 0 if report["status"] == "ok" else 3


if __name__ == "__main__":
    raise SystemExit(main())
