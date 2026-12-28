# Magnetorquer comparisons

Place your configurations in a CSV file. Start by copying `configurations.csv.example` to `configurations.csv` in this directory, then replace the example row with one row per candidate. The five numbers are the maximum dipole moments in A·m² for the +X, −X, +Y, −Y and +Z coils respectively. They must be positive finite numbers. Use letters, numbers, underscores or hyphens in unique case names. The baseline is added automatically, so do not name a case `baseline` or `reference`.

From the project root, run:

```bash
cp Utilities/magnetorquer_tests/configurations.csv.example Utilities/magnetorquer_tests/configurations.csv
# Edit Utilities/magnetorquer_tests/configurations.csv with your actual data.
python3 Utilities/magnetorquer_tests/run.py --cases Utilities/magnetorquer_tests/configurations.csv --output /tmp/magnetorquer-results
```

Choose a new output directory outside the project for each run. To run only the baseline, omit `--cases`. Python 3, Matplotlib, a C compiler, make and patch are required. The runner disables LeakSanitizer for the simulation processes because it is incompatible with some sandbox environments. AddressSanitizer remains enabled. The runner builds two isolated copies and runs an uninstrumented baseline before the instrumented cases. A full run uses 64,000 seconds of simulated time with 0.1-second steps and may take time and disk space. Existing simulator files are not modified. The temporary headless build includes a camera guard because the upstream GUI-free build has an unresolved camera symbol. This configuration must have zero cameras.

The result directory has build logs, metadata, a reference run and one folder per case. Each case includes the original 42 outputs, configuration, run log, `telemetry.csv`, `settling.csv`, `target_events.csv` and three PNG plots. The simulation records the error and moment once per simulated second. The plotted total moment is the magnitude of the net body-axis vector after opposing coils are combined.

Settling uses actual attitude and a 5° inclusive tolerance. It is the time from the beginning of a physical target hold to the first sample of the final uninterrupted interval within tolerance. Settling is checked once per simulated second. No extra dwell time is imposed, so entry at the last sample qualifies. A target transition closes the preceding hold immediately before the new sample. The end field for such a hold is the transition time, excluded from the preceding hold. The last hold includes the sample at 64,000 s. Equivalent target orientations do not start a new hold. A hold that remains in band from its first sample has a settling time of zero.

The signed per-axis attitude error is the rotation vector for the shortest actual-to-target quaternion rotation, using the 42 `QxQT(actual,target)` convention. At exactly 180° the sign is chosen so the first nonzero vector component is positive. It is not an Euler angle or a controller output. The simulator computes the error, moment magnitude and settling times. Plotting reads these recorded values directly.

If a run fails, inspect `FAILED`, `build.log` and the relevant `run.log` in the output directory. Results from a failed run are incomplete. Baseline dynamics must match the uninstrumented run byte for byte before candidate graphs are generated.
