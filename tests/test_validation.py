import json
import tempfile
import unittest
from pathlib import Path

from src.validation import ContractError, run


def write_case(root: Path, users: str, assignments: str, events: str, exposures: str | None = None) -> None:
    (root / "users.csv").write_text(users, encoding="utf-8")
    (root / "experiment_assignments.csv").write_text(assignments, encoding="utf-8")
    (root / "events.csv").write_text(events, encoding="utf-8")
    if exposures is not None:
        (root / "experiment_exposures.csv").write_text(exposures, encoding="utf-8")


CONFIG = {
    "experiment_id": "bank_onboarding_v1",
    "variants": ["control", "treatment"],
    "planned_allocation": {"control": 0.5, "treatment": 0.5},
    "activation_window_hours": 24,
    "data_as_of": "2026-02-10T00:00:00Z",
    "activation_events": ["card_activation_click", "card_delivery_click"],
    "srm_alpha": 0.001,
    "data_source_label": "synthetic",
}


class ValidationTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.config_path = self.root / "config.json"
        self.config_path.write_text(json.dumps(CONFIG), encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_valid_input_without_exposures(self) -> None:
        write_case(
            self.root,
            "user_id,registered_at\n"
            "u1,2026-02-01T10:00:00Z\n"
            "u2,2026-02-01T11:00:00Z\n",
            "experiment_id,user_id,variant,assigned_at\n"
            "bank_onboarding_v1,u1,control,2026-02-01T10:00:00Z\n"
            "bank_onboarding_v1,u2,treatment,2026-02-01T11:00:00Z\n",
            "event_id,user_id,event_name,event_ts\n"
            "e1,u1,card_activation_click,2026-02-01T12:00:00Z\n",
        )
        report = run(self.root, self.config_path)
        self.assertEqual(report["status"], "ok")
        checks = {item["check"]: item for item in report["findings"]}
        self.assertEqual(checks["exposure_mismatch"]["severity"], "not_checked")

    def test_missing_activation_event_is_contract_error(self) -> None:
        write_case(
            self.root,
            "user_id,registered_at\nu1,2026-02-01T10:00:00Z\n",
            "experiment_id,user_id,variant,assigned_at\nbank_onboarding_v1,u1,control,2026-02-01T10:00:00Z\n",
            "event_id,user_id,event_name,event_ts\ne1,u1,other_event,2026-02-01T12:00:00Z\n",
        )
        with self.assertRaises(ContractError) as ctx:
            run(self.root, self.config_path)
        self.assertIn("activation events", str(ctx.exception))

    def test_timestamp_without_timezone_is_contract_error(self) -> None:
        write_case(
            self.root,
            "user_id,registered_at\nu1,2026-02-01T10:00:00\n",
            "experiment_id,user_id,variant,assigned_at\nbank_onboarding_v1,u1,control,2026-02-01T10:00:00Z\n",
            "event_id,user_id,event_name,event_ts\ne1,u1,card_delivery_click,2026-02-01T12:00:00Z\n",
        )
        with self.assertRaises(ContractError) as ctx:
            run(self.root, self.config_path)
        self.assertIn("timezone", str(ctx.exception))

    def test_open_window_is_incomplete(self) -> None:
        write_case(
            self.root,
            "user_id,registered_at\n"
            "u1,2026-02-09T10:00:00Z\n"
            "u2,2026-02-09T11:00:00Z\n",
            "experiment_id,user_id,variant,assigned_at\n"
            "bank_onboarding_v1,u1,control,2026-02-09T10:00:00Z\n"
            "bank_onboarding_v1,u2,treatment,2026-02-09T11:00:00Z\n",
            "event_id,user_id,event_name,event_ts\n"
            "e1,u1,card_activation_click,2026-02-09T12:00:00Z\n",
        )
        report = run(self.root, self.config_path)
        self.assertEqual(report["status"], "incomplete")

    def test_second_dataset_with_other_event_names_via_config(self) -> None:
        config = dict(CONFIG)
        config["activation_events"] = ["bank_card_order"]
        config["data_source_label"] = "real"
        self.config_path.write_text(json.dumps(config), encoding="utf-8")
        write_case(
            self.root,
            "user_id,registered_at,is_first_registration\n"
            "a,2026-01-01T08:00:00+01:00,true\n"
            "b,2026-01-01T09:00:00+01:00,true\n"
            "c,2026-01-01T10:00:00+01:00,false\n",
            "experiment_id,user_id,variant,assigned_at\n"
            "bank_onboarding_v1,a,control,2026-01-01T08:00:00+01:00\n"
            "bank_onboarding_v1,b,treatment,2026-01-01T09:00:00+01:00\n"
            "bank_onboarding_v1,c,treatment,2026-01-01T10:00:00+01:00\n",
            "event_id,user_id,event_name,event_ts,event_status\n"
            "x1,b,bank_card_order,2026-01-02T09:00:00+01:00,ok\n",
        )
        report = run(self.root, self.config_path)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["eligible_users"], 2)
        self.assertEqual(report["data_source_label"], "real")

    def test_short_true_flags_are_eligible(self) -> None:
        write_case(
            self.root,
            "user_id,registered_at,is_first_registration\n"
            "u1,2026-02-01T10:00:00Z,t\n"
            "u2,2026-02-01T11:00:00Z,y\n"
            "u3,2026-02-01T12:00:00Z,f\n"
            "u4,2026-02-01T13:00:00Z,n\n",
            "experiment_id,user_id,variant,assigned_at\n"
            "bank_onboarding_v1,u1,control,2026-02-01T10:00:00Z\n"
            "bank_onboarding_v1,u2,treatment,2026-02-01T11:00:00Z\n"
            "bank_onboarding_v1,u3,control,2026-02-01T12:00:00Z\n"
            "bank_onboarding_v1,u4,treatment,2026-02-01T13:00:00Z\n",
            "event_id,user_id,event_name,event_ts\n"
            "e1,u1,card_activation_click,2026-02-01T14:00:00Z\n",
        )
        report = run(self.root, self.config_path)
        self.assertEqual(report["status"], "ok")
        self.assertEqual(report["eligible_users"], 2)

    def test_unknown_first_registration_is_contract_error(self) -> None:
        write_case(
            self.root,
            "user_id,registered_at,is_first_registration\n"
            "u1,2026-02-01T10:00:00Z,maybe\n"
            "u2,2026-02-01T11:00:00Z,true\n",
            "experiment_id,user_id,variant,assigned_at\n"
            "bank_onboarding_v1,u1,control,2026-02-01T10:00:00Z\n"
            "bank_onboarding_v1,u2,treatment,2026-02-01T11:00:00Z\n",
            "event_id,user_id,event_name,event_ts\n"
            "e1,u2,card_activation_click,2026-02-01T12:00:00Z\n",
        )
        with self.assertRaises(ContractError) as ctx:
            run(self.root, self.config_path)
        self.assertIn("not boolean", str(ctx.exception))

    def test_orphan_and_late_events_are_warnings(self) -> None:
        write_case(
            self.root,
            "user_id,registered_at\n"
            "u1,2026-02-01T10:00:00Z\n"
            "u2,2026-02-01T11:00:00Z\n",
            "experiment_id,user_id,variant,assigned_at\n"
            "bank_onboarding_v1,u1,control,2026-02-01T10:00:00Z\n"
            "bank_onboarding_v1,u2,treatment,2026-02-01T11:00:00Z\n",
            "event_id,user_id,event_name,event_ts\n"
            "e1,u1,card_activation_click,2026-02-01T12:00:00Z\n"
            "e2,missing,card_delivery_click,2026-02-01T12:00:00Z\n"
            "e3,u2,card_delivery_click,2026-02-11T12:00:00Z\n",
        )
        report = run(self.root, self.config_path)
        self.assertEqual(report["status"], "ok")
        checks = {item["check"]: item for item in report["findings"]}
        self.assertEqual(checks["event_without_user"]["severity"], "warning")
        self.assertEqual(checks["event_without_user"]["count"], 1)
        self.assertEqual(checks["events_after_data_as_of"]["severity"], "warning")
        self.assertEqual(checks["events_after_data_as_of"]["count"], 1)


if __name__ == "__main__":
    unittest.main()
