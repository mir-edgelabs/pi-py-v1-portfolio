# Pi-Py V1 evidence index

The small public set consists of the [validation results](v1-results.md), [architecture diagram](../architecture.md), and [illustrative telemetry CSV](../../samples/module7_telemetry.csv). The first two are labeled derivatives of archived records. All original captures and operational archives remain private.

| Candidate | Disposition | Sensitive fields and retained evidence |
|---|---|---|
| Module 6.5 healthy dashboard, `012-12A` | **REDACT** | OCR identified network details. The derivative states the visible runtime state and fault status. It leaves out browser chrome, endpoints, and timestamp context. |
| Module 9B fan ON and OFF, `9B-07B_E01` and `9B-07B_E02` | **REDACT** | The OFF capture contains account-like text. Terminal surroundings and identifiers are omitted from both. The derivative retains transition temperatures and the archived physical observations. |
| Module 6.5 reset rejection and recovery, `012-06` and `012-07B2` | **REDACT** | OCR identified network details. The derivative retains the reset decision and recovery state. Module 8.8I corroborates reset rejection. |
| Module 9B latch and reset recovery, `9B-08_E03` and `9B-08_E04` | **REDACT** | The latch capture exposes network details. Both screen images are omitted. The derivative retains latch persistence and return to IDLE. |
| Module 5 architecture and physical layout, `PPY-001` and `PPY-003` | **REDACT** | The new block diagram retains component roles and interfaces. It omits source document metadata, device identities, and deployment topology. |
| Module 7 handoff and representative excerpts | **PUBLIC** for the sanitized CSV and aggregate counts. **PRIVATE** for original datasets and operational handoff records. | Relative time replaces absolute time. Connectivity, operating mode, network details, and source paths are omitted. |
| Module 8.8H and 8.8I condition response and fault authority | **REDACT** | The derivative retains state counts, the authority-violation count, and reset outcomes. It omits raw time windows, commands, logs, and screen surroundings. |
| Module 9E holdout JSON, `9E_OFF_validation_02.json` and `9E_ON_validation_02.json` | **REDACT** | The derivative retains sample counts and RMSE. It omits source filenames referenced in the artifacts, trial paths, and raw readings. |
| MOD 9G scoped closure report and final baseline record | **REDACT** | The derivative retains scoped acceptance, `SHADOW` restoration, supported results, and limitations. It omits local and archive paths, access details, and raw status. |
| Module 6.5 integrated telemetry, `012-12B` | **SKIP** | The healthy-state summary and compact telemetry sample already cover the public use case. |
| Pi and Windows evidence bundles, final audit bundle, and access records | **PRIVATE** | Keep raw telemetry, status snapshots, operational logs, access records, and embedded identifiers in the archives. |

No screenshot or photo is included in this set. Any later visual derivative needs separate review of visible content and embedded metadata.
