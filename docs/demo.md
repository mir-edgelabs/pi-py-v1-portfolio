# Five-minute Pi-Py walkthrough

1. **Show the system.** Use the [architecture diagram](architecture.md) to trace the sensors through the local controller to the fan and dashboard. Explain that dashboard requests are accepted or rejected by the runtime.
2. **Show normal operation and an interlock.** Use the [recorded validation results](evidence/v1-results.md) to describe ordinary telemetry, verified fan transitions, a rejected reset during an active fault, and recovery after healthy readings and operator reset.
3. **Explain the Module 7–8 handoff.** Open the [small telemetry sample](../samples/README.md) alongside the [pipeline](../analysis/README.md#module-7-data-engineering). Explain how time-base checks and rolling features feed the condition score. Show the recorded thermal disturbance and return toward normal without changing deterministic control authority.
4. **Close with the engineering boundary.** The supervised `ACTIVE` pilot verified early fan actuation. The final configuration uses `SHADOW` for recommendations. Show the independent holdout error for the probe-only twin and explain why the exploratory fan-on/off comparison did not establish a cooling benefit.

For an interview, use the fault latch as the reliability example, the supervisor mode change as the deployment decision, and the held-out probe trial as the measurement example. The walkthrough uses retained evidence and does not require rerunning the physical experiments.
