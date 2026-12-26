# Synthetic data generation

The generator in `database/seed_data.py` writes CSV tables that follow the input contract. It is optional. The analysis reads the contract tables and the experiment config, and it does not import the generator.

Default seed: `20261226`.

Scenarios:

- `null`: no simulated difference between variants.
- `positive`: treatment has a higher simulated activation probability.
- `negative`: treatment has a lower simulated activation probability.

These scenarios do not guarantee a statistically significant result. The simulated ground truth is stored in `generation_manifest.json` and is not an input to the analysis.

Demo simulation assumptions, used only by the generator:

- 4000 users;
- registrations spread over 14 days from 2026-01-01 UTC;
- planned allocation 50/50;
- baseline activation probability 0.32;
- treatment effect 0.04 in the positive scenario;
- activation window 72 hours and retention window 168 hours are generator assumptions for the demo extract. The analysis uses the values in the experiment config.

The generated files are synthetic and must be labelled as synthetic. Replacing them with a bank export that follows the contract must not require code changes.
