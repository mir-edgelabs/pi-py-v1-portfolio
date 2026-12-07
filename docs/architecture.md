# Pi-Py V1 architecture

```mermaid
flowchart LR
    Probe["DS18B20 · 1-Wire"]
    Environment["BME280 · I²C"]
    subgraph Pi["Raspberry Pi"]
        Control["Runtime · deterministic control and persistent fault latch"]
        Condition["Module 8 · condition scoring"]
        Policy["Module 9 · early-cooling policy (SHADOW)"]
        Status["Status JSON and dashboard CSV"]
        History["Hardware telemetry CSV"]
        Requests["Command request and result files"]
        Dashboard["Streamlit operator dashboard"]
    end
    Fan["GPIO + MOSFET → DC fan"]
    Mod7["Module 7 · baseline, faults, time base, and features"]
    Mod9["Module 9 · offline probe model and holdout validation"]
    Probe --> Control
    Environment --> Control
    Control --> Fan
    Control --> Condition
    Condition --> Policy
    Control --> Status
    Policy --> Status
    Status --> Dashboard
    Dashboard <-->|"requests and results"| Requests
    Requests <-->|"validation and acknowledgement"| Control
    Control --> History
    History --> Mod7
    Status -->|"recorded trial traces"| Mod9
```

The runtime evaluates current sensor health and drives the fan before scoring the same sample. Deterministic cooling turns on above 28°C and turns off below 24°C. A current fault forces cooling off. Healthy readings alone leave the fault latched until the runtime accepts a reset.

Module 8 combines normalized sensor disagreement, temperature rate, and rolling variability into the Stable3 condition score. It uses frozen calibration parameters and learns the session's disagreement baseline from healthy readings. The condition states are `CALIBRATING`, `NORMAL`, `WARNING`, and `ANOMALOUS` when the engine has sufficient input. These are separate from the controller state.

The Module 9 policy records early-cooling advice in `SHADOW`. The supervised `ACTIVE` pilot allowed eligible recommendations to request cooling through the same actuator and deterministic fault checks. The approved final configuration returned to `SHADOW`. See the [recorded results](evidence/v1-results.md).
