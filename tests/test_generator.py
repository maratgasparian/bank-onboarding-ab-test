import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]


class GeneratorTests(unittest.TestCase):
    def _generate(self, output: Path, seed: int = 20261226) -> None:
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "database" / "seed_data.py"),
                "--output",
                str(output),
                "--scenario",
                "positive",
                "--seed",
                str(seed),
            ],
            check=True,
            cwd=ROOT,
        )

    def test_same_seed_reproduces_tables(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            first = Path(tmp) / "a"
            second = Path(tmp) / "b"
            self._generate(first)
            self._generate(second)
            for name in ("users.csv", "experiment_assignments.csv", "events.csv"):
                self.assertEqual((first / name).read_bytes(), (second / name).read_bytes())

    def test_generated_tables_follow_the_contract(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "synthetic"
            self._generate(output)
            users = pd.read_csv(output / "users.csv")
            assignments = pd.read_csv(output / "experiment_assignments.csv")
            events = pd.read_csv(output / "events.csv")
            self.assertEqual(list(users.columns), ["user_id", "registered_at", "is_first_registration"])
            self.assertEqual(
                list(assignments.columns),
                ["experiment_id", "user_id", "variant", "assigned_at"],
            )
            self.assertTrue({"event_id", "user_id", "event_name", "event_ts"}.issubset(events.columns))
            self.assertTrue(users["user_id"].is_unique)
            manifest = json.loads((output / "generation_manifest.json").read_text())
            self.assertTrue(manifest["synthetic"])

            config = json.loads((ROOT / "config" / "experiment.demo.json").read_text())
            config["data_as_of"] = manifest["data_as_of"]
            config_path = Path(tmp) / "config.json"
            config_path.write_text(json.dumps(config))
            report = Path(tmp) / "quality.json"
            completed = subprocess.run(
                [
                    sys.executable,
                    "-m",
                    "src.validation",
                    "--input",
                    str(output),
                    "--config",
                    str(config_path),
                    "--report",
                    str(report),
                ],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            self.assertEqual(json.loads(report.read_text())["status"], "ok")


if __name__ == "__main__":
    unittest.main()
