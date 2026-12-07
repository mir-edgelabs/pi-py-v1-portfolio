# Pi-Py V1 source provenance

The November 27, 2026 MOD 9G scoped closure records the completed personal engineering demonstrator. The final recorded configuration used SHADOW mode after the supervised ACTIVE pilot. The closure covers physical fan actuation, condition-informed control, exercised fault recovery, and a probe-only empirical twin. The exploratory trials do not establish a cooling-performance advantage.

## Source selection

- The four application modules and matching regression tests come from the ShutdownGuard source snapshot in `PiPy_MOD9_Phase1_Finalization_v3.zip`. The same application bytes occur in `PiPy_MOD9C_ShutdownGuard_v2.tar.gz`. The runtime also matches the downloaded live snapshot in `PiPy_MOD9_Phase1_Source.zip`.
- The three twin tools come from the same finalization archive. The Module 7 scripts and Module 8.8B calibration come from the corresponding module archives. The calibration is the archived input referenced by the runtime. Its closure-time installed bytes were not independently verified.
- All 51 entries in the finalization archive’s outer SHA-256 manifest matched. The nested manifest matched the application and test source. Its test-report hash differed from the archived report. The imported suite is verified directly using the test source.
- The hashes for the Pi evidence, Windows analysis, and final audit archives match their receipts in `PiPy_MOD9G_V1_Scoped_Closure_2026-11-27.zip`. That closure records acceptance and operating state. It does not contain a closure-time source and service hash manifest.
- The existing dashboard and both baseline systemd units match the September Pi export. The closure-time installed dashboard and effective service bytes were not independently hashed. No service or dashboard changes were made during this import.

## Import manifest

Hashes below are full SHA-256 digests of the archived source bytes before any worktree edits. Archive member paths for the finalization package are relative to its top-level directory. Archive-local files were read in place.

| Worktree file | Archive member or module source | Original SHA-256 |
|---|---|---|
| `analysis/module7/scripts/01_split_baseline_fault.py` | `MOD7_Data_Engineering/scripts/01_split_baseline_fault.py` | `2adea00c92e8f745e3d939008995ee3a8a130ecae42007fd2b86f52ee2d142e9` |
| `analysis/module7/scripts/02_validate_timebase.py` | `MOD7_Data_Engineering/scripts/02_validate_timebase.py` | `a5f11194931c5fccf31cff15cd38b193ba944f57f38a6981ff9c22305b4dd08f` |
| `analysis/module7/scripts/03_baseline_analytics.py` | `MOD7_Data_Engineering/scripts/03_baseline_analytics.py` | `2ae36b4f3cb0cb4f68a5ca154de8599df8c682ae231eac6bec4fab2caa24a678` |
| `analysis/module7/scripts/04_feature_engineering.py` | `MOD7_Data_Engineering/scripts/04_feature_engineering.py` | `7b826cf260e7f3b1445498f98df8bb2f4423c5f8e2ee06a507e5df45353f716f` |
| `analysis/module7/scripts/05_mod8_handoff.py` | `MOD7_Data_Engineering/scripts/05_mod8_handoff.py` | `e20091b8276491503fa2eddb007404c0540ab919d850b3982e2a07c7647e8058` |
| `analysis/module9/9e_fit_twin.py` | `tools/9e_fit_twin.py` | `2a6c63c3e334eacc5a642552a1779eb37117d95b272120ef7f96029b9fa5566c` |
| `analysis/module9/9e_independent_validate.py` | `tools/9e_independent_validate.py` | `7986668b079c68e508b5d24ee746afe297c152f31fe3422eca4d2f08a544592f` |
| `analysis/module9/common.py` | `tools/common.py` | `bb034bd0b0e567c17dbc05aad146659fa1c32cb7b40a04a050a08755d5f01736` |
| `app/8.8B_Edge_Condition_Calibration.json` | `MOD8_ML_Condition_intel/MOD 8.8 — Edge Integration & Systems Evaluation/8.8B_Edge_Calibration/8.8B_Edge_Condition_Calibration.json` | `657c39cf9105edee722838e425e18baf79b209ca9de54f801e24809f81221151` |
| `app/pipy_actuator.py` | `source_snapshot/PiPy_MOD9C_Candidate_Package/app/pipy_actuator.py` | `cd00c83bbbe71c73f3d6893988fe4a3e0a0b15601d17f04bbb0eb9855f6ae32a` |
| `app/pipy_condition.py` | `source_snapshot/PiPy_MOD9C_Candidate_Package/app/pipy_condition.py` | `0243405898230271c04295ce2c1a7a20b57a264b7d9fd50aecf663d1f29bc39c` |
| `app/pipy_cooling_policy.py` | `source_snapshot/PiPy_MOD9C_Candidate_Package/app/pipy_cooling_policy.py` | `5b1e6e5bb13388d42c9b85e9c91881e35dc5bcd066ddd31b3c811bdd74bc1a91` |
| `app/pipy_runtime.py` | `source_snapshot/PiPy_MOD9C_Candidate_Package/app/pipy_runtime.py` | `478122a1f708cbad9a69ffdef3731d844dd2bd2c30f10472a36ee85abadad122` |
| `tests/test_mod9c.py` | `source_snapshot/PiPy_MOD9C_Candidate_Package/tests/test_mod9c.py` | `c46465caacb9947f74b71c8633a4f7cf1cc4f0ef8664b13f75423aef987d04b0` |

## Publication-safe edits

- The runtime archive member was hash-verified in memory before sanitization. The private endpoint was never written to the worktree. The worktree reads the optional central server from `PIPY_CENTRAL_SERVER_HOST` and skips TCP connections when it is unset. The local control and default SHADOW paths are unchanged. Worktree runtime SHA-256 is `8be3033c15cd17d891989302405f477f207f430bd1fea6515fe79938c7e69131`.
- The tracked historical `app/pipy_client.py` now reads the same environment variable and exits with a configuration message when unset. It is superseded by the unified runtime and remains outside the systemd services. Previous Git versions still contain deployment-specific configuration. Review Git history and remote visibility before any public release.
- All other imported files match their archived bytes in the worktree. The local test invocation uses unittest discovery with bytecode writing disabled. The archived runner is omitted because it creates a cache and report.
- The illustrative Module 7 CSV is a derived excerpt. See [sample notes](../samples/README.md) for its selection and transformations.
