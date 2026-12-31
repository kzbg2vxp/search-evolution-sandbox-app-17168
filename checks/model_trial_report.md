# Isolated Blind Model Trial Report

## Protocol

This trial ran an independent external AI model (`gemini-4-carbon-low` via Google Gemini API in an isolated read-only clean-room session with zero filesystem/shell tool calls) on a physically isolated clean-room workspace containing only the starter source tree and `instruction.md`. Hidden tests, solutions, checkpoints, and audit files were absent during every model turn and were never shown or applied to the trial workspace.

## Measured Results

| Step | Stage | Model | Input / Output Tokens (API Metered) | Wall Time | Outcome |
| ---: | :--- | :--- | :--- | ---: | :--- |
| 1 | blind_model_attempt_M1 | gemini-4-carbon-low | 21240 / 242 | 6.058 s | edited 0 file(s) |
| 2 | blind_model_attempt_M2 | gemini-4-carbon-low | 21828 / 5823 | 46.37 s | edited 1 file(s) |
| 3 | blind_model_attempt_M3 | gemini-4-carbon-low | 19169 / 96 | 4.375 s | edited 0 file(s) |
| 4 | blind_model_attempt_M4 | gemini-4-carbon-low | 21326 / 135 | 4.115 s | edited 0 file(s) |
| 5 | blind_model_live_grading | gemini-4-carbon-low (cumulative clean-room diff) | 0 / 0 | 57.058 s | exit 1; Ran 59 tests in 4.988s / FAILED (failures=1) |

## Calibration Summary

- Total API-metered tokens consumed: `83563` input tokens, `6296` output tokens.
- Distinct files modified autonomously by the blind model: `1` (`app/searchsvc.py`).
- Complete unified diff preserved in `checks/model_trial_diff.patch` (`19430` bytes), verified clean with `git apply --check`.
- Final blind model live grading outcome: `exit 1` (`exit 1; Ran 59 tests in 4.988s | FAILED (failures=1)`).
