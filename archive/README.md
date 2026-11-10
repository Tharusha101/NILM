# Archive

Earlier stages of the project, kept for reference and reproducibility. None of this is
needed to build or use the current monitor (`firmware/nilm_monitor`, model v4).

| Path | What it is |
| --- | --- |
| `NILM_ESP32_Codex_Starter/` | Original project brief and the first 100-event kettle dataset |
| `currentespcode/code` | The original acquisition sketch, byte-for-byte (its SHA-256 is checked by audit scripts) |
| `firmware/c3_validated`, `firmware/c3_model_test` | Acquisition sketch and the PLAID public-model test |
| `firmware/whited_tinyml`, `firmware/whited_logger_test` | First WHITED model and logger |
| `firmware/whited_logger_v3` | v3 logger used for the first hardware test (kettle 8/8) |
| `firmware/nilm_monitor_model_v3_backup/` | v3 model headers formerly kept beside the monitor firmware for rollback (moved 2026-11-10) |
| `outputs/` | Packaged WHITED model v1/v2 test bundles |
| `scripts/` | Packaging and export helpers for the experiments above |
| `NILM_C3_Model_Test_v0_1.zip`, `NILM_C3_Validated_v2.zip` | Upload packages for the early C3 tests |

Files were moved here on 2026-10-01 without changing their content; paths in scripts and
documents were updated to point here.
