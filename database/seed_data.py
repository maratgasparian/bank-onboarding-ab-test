"""Synthetic demo generator.

This module only writes tables that follow docs/data_contract.md.
The analysis does not import it and does not depend on its seed, size,
allocation, event names, or simulated effect.

The demo parameters below are simulation assumptions, not analysis inputs.
They are not evidence about a real bank.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

DEMO = {
    "seed": 20261226,
    "n_users": 4000,
    "experiment_id": "bank_onboarding_v1",
    "variants": ["control", "treatment"],
    "planned_allocation": {"control": 0.5, "treatment": 0.5},
    "start": "2026-01-01T00:00:00Z",
    "registration_days": 14,
    "activation_window_hours": 72,
    "retention_window_hours": 168,
    "baseline_activation": 0.32,
    "treatment_effect": 0.04,
    "onboarding_error_rate": 0.08,
    "retention_rate": 0.22,
    "exposure_mismatch_rate": 0.01,
}


def _iso(ts: pd.Timestamp) -> str:
    return ts.tz_convert("UTC").strftime("%Y-%m-%dT%H:%M:%SZ")


def generate(output_dir: Path, scenario: str, seed: int) -> dict:
    rng = np.random.default_rng(seed)
    n = int(DEMO["n_users"])
    start = pd.Timestamp(DEMO["start"])
    span_hours = int(DEMO["registration_days"]) * 24

    user_ids = [f"u{i:05d}" for i in range(1, n + 1)]
    offsets = rng.uniform(0, span_hours, size=n)
    registered = [start + pd.Timedelta(hours=float(h)) for h in offsets]

    variants = list(DEMO["variants"])
    shares = [float(DEMO["planned_allocation"][v]) for v in variants]
    assigned_variant = rng.choice(variants, size=n, p=shares)

    effect = 0.0 if scenario == "null" else float(DEMO["treatment_effect"])
    if scenario == "negative":
        effect = -abs(float(DEMO["treatment_effect"]))

    users = pd.DataFrame(
        {
            "user_id": user_ids,
            "registered_at": [_iso(ts) for ts in registered],
            "is_first_registration": True,
        }
    )
    assignments = pd.DataFrame(
        {
            "experiment_id": DEMO["experiment_id"],
            "user_id": user_ids,
            "variant": assigned_variant,
            "assigned_at": [_iso(ts) for ts in registered],
        }
    )

    events = []
    exposures = []
    event_no = 1
    activation_names = ["card_activation_click", "card_delivery_click"]
    window_h = float(DEMO["activation_window_hours"])
    retention_h = float(DEMO["retention_window_hours"])

    for i, user_id in enumerate(user_ids):
        assigned_at = registered[i]
        variant = assigned_variant[i]
        shown = variant
        if rng.random() < float(DEMO["exposure_mismatch_rate"]):
            shown = variants[1] if variant == variants[0] else variants[0]
        exposures.append(
            {
                "experiment_id": DEMO["experiment_id"],
                "user_id": user_id,
                "variant_shown": shown,
                "exposed_at": _iso(assigned_at + pd.Timedelta(minutes=1)),
            }
        )

        p = float(DEMO["baseline_activation"]) + (effect if variant == "treatment" else 0.0)
        p = min(max(p, 0.01), 0.99)
        if rng.random() < p:
            delay = rng.uniform(0.2, window_h * 0.9)
            events.append(
                {
                    "event_id": f"e{event_no:07d}",
                    "user_id": user_id,
                    "event_name": activation_names[int(rng.integers(0, 2))],
                    "event_ts": _iso(assigned_at + pd.Timedelta(hours=float(delay))),
                    "event_status": "",
                }
            )
            event_no += 1
        if rng.random() < float(DEMO["onboarding_error_rate"]):
            events.append(
                {
                    "event_id": f"e{event_no:07d}",
                    "user_id": user_id,
                    "event_name": "onboarding_error",
                    "event_ts": _iso(assigned_at + pd.Timedelta(hours=float(rng.uniform(0.1, 6)))),
                    "event_status": "error",
                }
            )
            event_no += 1
        if rng.random() < 0.55:
            events.append(
                {
                    "event_id": f"e{event_no:07d}",
                    "user_id": user_id,
                    "event_name": "onboarding_complete",
                    "event_ts": _iso(assigned_at + pd.Timedelta(hours=float(rng.uniform(0.2, 12)))),
                    "event_status": "",
                }
            )
            event_no += 1
        if rng.random() < float(DEMO["retention_rate"]):
            delay = window_h + rng.uniform(1, retention_h * 0.9)
            events.append(
                {
                    "event_id": f"e{event_no:07d}",
                    "user_id": user_id,
                    "event_name": "return_meaningful_action",
                    "event_ts": _iso(assigned_at + pd.Timedelta(hours=float(delay))),
                    "event_status": "",
                }
            )
            event_no += 1

    output_dir.mkdir(parents=True, exist_ok=True)
    users.to_csv(output_dir / "users.csv", index=False)
    assignments.to_csv(output_dir / "experiment_assignments.csv", index=False)
    pd.DataFrame(events).to_csv(output_dir / "events.csv", index=False)
    pd.DataFrame(exposures).to_csv(output_dir / "experiment_exposures.csv", index=False)

    last_registration = max(registered)
    data_as_of = last_registration + pd.Timedelta(hours=window_h + retention_h + 1)
    manifest = {
        "synthetic": True,
        "scenario": scenario,
        "seed": seed,
        "parameters": DEMO,
        "data_as_of": _iso(data_as_of),
        "note": "Synthetic demo data. Not evidence about a real bank.",
    }
    (output_dir / "generation_manifest.json").write_text(
        json.dumps(manifest, indent=2) + "\n", encoding="utf-8"
    )
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate synthetic contract tables for the demo.")
    parser.add_argument("--output", default="data/synthetic")
    parser.add_argument("--scenario", choices=["null", "positive", "negative"], default="positive")
    parser.add_argument("--seed", type=int, default=int(DEMO["seed"]))
    args = parser.parse_args()
    manifest = generate(Path(args.output), args.scenario, args.seed)
    print(json.dumps({"output": args.output, "scenario": manifest["scenario"], "seed": manifest["seed"]}))


if __name__ == "__main__":
    main()
