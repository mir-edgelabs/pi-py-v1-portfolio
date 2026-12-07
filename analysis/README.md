# Pi-Py analysis

## Module 7 data engineering

The five archived [scripts](module7/scripts/) run in numeric order. They split commissioning faults from the normal baseline, validate the time base, quantify baseline statistics, derive time-window features, and verify the Module 8 handoff.

They require pandas and the original qualified capture. To reproduce the archived workflow in a private checkout, put that file at `Pipy_Telemetrydata/Pipy_9days_deployed_data_preMOD7/pipy_deployment_hardware_data.csv`, create `analysis/module7/derived/`, and invoke the scripts in order with Python. The first script checks the original file's SHA-256 and the last script checks original dataset counts. Git ignores that input directory and the derived output directory. The [illustrative sample](../samples/README.md) has a different schema and serves as a preview of the telemetry.

## Module 9 digital twin

The [fit tool](module9/9e_fit_twin.py) estimates a first-order thermal model. The [independent validation tool](module9/9e_independent_validate.py) evaluates a frozen model on a separate measured trial. Both use [shared trace helpers](module9/common.py) and require only Python's standard library.

Both tools read approved, post-heating-removal cooling traces with ISO-format `timestamp`, probe temperature `temp1`, and ambient-proxy temperature `temp2` in degrees Celsius. Use each tool's `--help` for input and output arguments. Keep original recordings and generated analysis outputs outside the repository.
