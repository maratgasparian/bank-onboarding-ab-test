# Input data contract

The analysis, metric SQL, and reports read only this contract and the experiment config. The synthetic generator is one way to fill the input. A bank export is accepted when it follows the contract. If it does not, the run stops with a clear validation error. The code is not rewritten to fit one file.

The input is a directory of CSV files with the same tables as `database/schema.sql`.

## Required tables

### users

| Column | Type | Required | Meaning |
| --- | --- | --- | --- |
| user_id | text | yes | Pseudonymous key. No name, phone, address, or card number. |
| registered_at | timestamp with timezone | yes | Registration time. |
| is_first_registration | boolean | no | If the column is absent, each user_id is treated as its own first registration. Repeat accounts of the same person cannot be removed without a shared identifier, and the quality report says so. Accepted true values are `true`, `1`, `yes`, `t`, and `y`. Accepted false values are `false`, `0`, `no`, `f`, and `n`. A blank value is not a first registration. Any other value is a contract error. Validation and analysis use this same rule. |

### experiment_assignments

| Column | Type | Required | Meaning |
| --- | --- | --- | --- |
| experiment_id | text | yes | Experiment identifier. |
| user_id | text | yes | Reference to users. |
| variant | text | yes | One of the values in config `variants`. |
| assigned_at | timestamp with timezone | yes | Assignment time. |

One row per (`experiment_id`, `user_id`). A repeated assignment is a critical quality problem.

### events

| Column | Type | Required | Meaning |
| --- | --- | --- | --- |
| event_id | text | yes | Event key. |
| user_id | text | yes | Reference to users. |
| event_name | text | yes | Event name. Which names mean activation, an onboarding error, or retention is set in the config. |
| event_ts | timestamp with timezone | yes | Event time. |
| event_status | text | no | For example success or error, if the source distinguishes them. |

## Optional table

### experiment_exposures

| Column | Type | Meaning |
| --- | --- | --- |
| experiment_id | text | Experiment. |
| user_id | text | User. |
| variant_shown | text | Variant that was shown. |
| exposed_at | timestamp with timezone | Exposure time. |

If this table is absent, the contract still passes, and the quality report says that group contamination cannot be checked. The primary analysis remains intention-to-treat by assignment.

## Experiment config

`config/experiment.example.json` lists the fields. Window lengths and `data_as_of` are empty in that example: they are set before analysis, not taken from the synthetic generator.

- `experiment_id`
- `variants`
- `planned_allocation`: planned group shares
- `activation_window_hours`
- `retention_window_hours`
- `data_as_of`: the moment the data were extracted
- event lists: activation, onboarding errors, early retention, onboarding completion, successful activation
- `srm_alpha`: SRM threshold, default 0.001
- `small_expected_count_threshold`: if any expected cell count of a 2x2 table is below this value, the analysis uses Fisher's exact test and the Newcombe interval; default 5
- `data_source_label`: `synthetic` or `real`
- `planned_n_control` and `planned_n_treatment`: optional planned group sizes, fixed before the analysis. If both are set and a group is short of its planned size, the confirmatory effect is not computed. If both are empty, the report says the planned sample was not registered.
- `baseline_rate` and `mde`: planning inputs for the sample-size calculation. `mde` is a positive absolute difference in proportions. They stay empty until they are set before the experiment. They are not taken from the synthetic demo, and the analysis does not require them.
- `alpha` and `power`: registered starting values 0.05 and 0.80. A change is allowed only if it is recorded before the analysis.
- `control_variant` and `treatment_variant`: which variant names are control and treatment. If omitted, the analysis treats the names `control` and `treatment` as those roles. Set them when a company export uses other names.

## Contract errors

The run stops if:

- a required table or column is missing;
- a key is empty;
- a timestamp has no timezone or cannot be parsed;
- a variant is not in `variants`;
- the config has no `data_as_of`, activation window, or planned allocation;
- none of the activation events from the config appear in the data.

Missing activation for one user is a zero, not an error. Missing onboarding-error events does not stop the run: it can mean that no errors occurred.

## Quality checks

These do not always stop loading, but they are written to the report:

- duplicate assignments and duplicate `event_id`;
- assignments for users who are not in `users`;
- events before assignment;
- events whose user is not in `users`;
- events later than `data_as_of`;
- SRM: a chi-square test against the planned allocation in the config. A signal means the result is invalid until investigated, not that a specific failure is proven;
- completeness of the activation window: the confirmatory analysis runs only if every eligible assigned user has `assigned_at` plus the activation window no later than `data_as_of`. Otherwise the result is incomplete;
- assignment versus exposure mismatch, if `experiment_exposures` is present;
- eligibility: if `is_first_registration` is present, repeat registrations are not eligible.

## Privacy

Real personal data and secrets are not committed. A real bank export may be used at runtime, outside the committed files.
