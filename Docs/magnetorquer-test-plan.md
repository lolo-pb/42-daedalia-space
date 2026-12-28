# Magnetorquer comparison implementation handoff

Implement and verify a repeatable five-coil experiment for the 1U CubeSat in this checkout. Start from the working tree. These line references were checked at d42e798. Read the applicable project instructions before editing. The deliverable is a runnable experiment, its tests, usage instructions and a verified baseline run.

## Constraints

- Add new experiment files under `Utilities/magnetorquer_tests/`. Leave every existing file untouched, including source, inputs, Makefile, plotting utilities, object files and the existing executable. Do not stage, commit or push.
- Build and run only in disposable private copies. Keep a reusable instrumentation patch and any new C telemetry files in the experiment folder. Apply the patch only inside the temporary copy. No changes to the control law, estimator, commands, actuator physics, timing or noise.
- Compute all physical values, unit conversions, target transitions and settling results inside the instrumented C simulation. Python may prepare inputs, build, launch, validate files, compare runs for tests, organize results and plot recorded columns. No derived results in Python, interpolation, smoothing, reconstructed targets, estimates or electrical calculations.
- Candidates vary only in maximum dipole moment per coil. Real candidate data is pending. Use the existing configuration as the baseline. Label synthetic fixtures as tests and keep them out of the comparison results.

## 1. Set up isolated runs

1. Create a small Python runner, a plotting module, a patch, tests and a README. Use the standard library plus Matplotlib with a headless backend. Provide a baseline command such as `python3 Utilities/magnetorquer_tests/run.py --output /tmp/mtb-baseline` and an optional `--cases path/to/cases.csv`. Document the actual commands and dependencies.
2. Accept one unique, safe case ID and five positive finite limits in A·m² per row, in +X, −X, +Y, −Y, +Z order. Use headers `case_id,plus_x,minus_x,plus_y,minus_y,plus_z`. Include the example inline in the README because CSV files are ignored. Always include the unchanged baseline. Reject duplicate names, path traversal, malformed rows and accidental overwrites.
3. Copy required build and runtime inputs from the working tree into a temporary directory outside the project. Exclude old binaries, objects, results, VCS data and private tooling directories. Preserve required empty build directories. Avoid writable links back into the checkout. Use fresh copies of the input case without previous output files. Run from the temporary root so 42 finds its data. Check build and runtime paths on this machine.
4. Build a clean unmodified reference and a separate instrumented build with identical flags using `make GUIFLAG= 42` (Makefile lines 27–28, 224, 247–248 and 286–287). Check patch applicability before applying it and fail clearly on source drift. Build once per version. Start a fresh process and clean case directory for each run to reset static state.
5. Validate the spacecraft selection and simulation settings in InOut/Inp_Sim.txt lines 3–14 and the FSW and geometry in InOut/SC_Cubesat1U.txt lines 5–6 and 71–92. Locate the numbered MTB blocks, verify count and axes, and replace only the five numeric limit fields in candidate copies. The current baseline has 0.2 A·m² per coil. Preserve the orbit, initial state, seed, gains, target schedule, 64,000 s duration, 0.1 s simulation step, 0.2 s FSW period and 10 s standard output cadence across cases.
6. Preserve results before temporary cleanup. Record the exact case inputs, source revision and local changes relevant to the build, patch identity, build command, run log and simulation settings. Detect early termination and incomplete output even if 42 exits successfully. Keep failed runs clearly separate and provide diagnostic logs.

## 2. Instrument the temporary build

Use small read-only hooks for spacecraft 0. Keep observation state separate from simulated state. Do not add random draws or modify live quaternions when normalizing them.

- Capture a copy of the actual target after selection in Source/CubeSatFsw.c lines 134–156. Hold it between FSW calls. Check the first call time against Source/42fsw.c lines 2142–2146 and 2179–2180. If needed, initialize the observer from the known initial identity target at time zero and verify it matches the first command. Record actual application times using SimTime. Source/42sensors.c lines 634–641 sets the controller clock.
- Sample once at initialization and once per simulation step after Actuators in Source/42exec.c lines 328–348 and 374–385. Use the same instant for attitude, target and delivered moments. Ignore steps beyond STOPTIME because the stop test uses a strict greater-than comparison at line 197. Finalize exactly once before exit. Check file errors and close all telemetry streams.
- Keep the existing reporting interval unchanged. Check settling every simulation step. For the simplest implementation write the new telemetry at every step with sufficient precision. If file size is a concern, use the existing report cadence for plot rows plus exact transition and candidate entry samples, while retaining full-step settling checks. Document the chosen cadence. Prefer full-step recording for the first version.

### Attitude error

Use the actual body attitude `SC[0].B[0].qn` reported in Source/42report.c lines 446–447. The controller uses a gyro-based estimate in Source/CubeSatFsw.c lines 81–102 and 155–160. Keep that estimate out of the physical pointing error.

Use 42's scalar-last convention and the controller's ordering, `QxQT(actual, target, error)`. Normalize a local copy and choose the shortest rotation by making the scalar nonnegative. For vector part v and scalar w, compute the total error in degrees as `2 * atan2(norm(v), w) * 180 / pi`. The signed rotation vector is `total_deg * v / norm(v)`. Return zero components at zero rotation. Choose a deterministic axis sign at exactly 180° and document the convention. Verify sign and frame with single-axis tests. These are rotation vector components, not Euler angles or PID outputs.

### Delivered magnetic moment

Read each signed `SC[0].MTB[i].M` after saturation, as in Source/42actuators.c lines 76–85 and Source/42report.c lines 472–474. Record all five values. Sum each moment times its configured body-axis unit vector to get the net body vector. Record its Euclidean magnitude once for both total plots. For the current geometry the components are `M0 - M1`, `M2 - M3` and `M4`. Opposing coils can cancel. Never sum absolute values or take the five-dimensional norm. Preserve the split in Source/CubeSatFsw.c lines 45–58 even for unequal limits.

## 3. Define settling inside 42

Use **5° inclusive** as the proposed default absolute tolerance. Record it in the output and make it easy to change in one place. This is a comparison criterion, not a confirmed mission requirement.

Settling time is elapsed simulation time from the start of a target hold to the first sample of the final uninterrupted stretch with total true attitude error at or below the tolerance through the end of that hold. This is a sampled criterion with no extra dwell time. Report the initial hold separately from commanded slews.

- Start at time zero. On a physically different target, close the old hold before evaluating the new sample. Assign the boundary sample to the new hold. Include the last sample at or before STOPTIME in the final hold.
- Compare normalized targets up to quaternion sign and floating-point roundoff, for example with the smaller of the norms of their sum and difference below 1e-12. Record the command schedule separately from physical changes. Source/CubeSatFsw.c lines 140–153 selects four branches. Kit/Source/dcmkit.c lines 217–227 makes the two middle 123 rotations equivalent at 90° pitch. Expect three physical holds beginning near 0, 17,000 and 45,000 s. Verify using runtime targets. The 30,000 s branch must not restart settling. Preserve the original schedule.
- While in band, save the first in-band timestamp if no candidate exists. Clear it whenever error exceeds tolerance. At hold close, emit both the candidate's absolute timestamp and elapsed seconds since hold start. If no candidate remains, emit `not_settled` and empty time fields. A hold entirely in band has elapsed time zero. A last-sample entry qualifies under this definition. Reject invalid or nonfinite telemetry.
- Write a row at each hold close during execution, including finalization. Never scan the completed time series to obtain settling.

## 4. Output contract per case

Keep raw simulation files, metadata and logs alongside exactly three PNG figures. Suggested C-generated files follow.

- `telemetry.csv` contains time in seconds, hold ID, actual and target quaternions, error X/Y/Z and total in degrees, five signed coil moments, net X/Y/Z and magnitude in A·m².
- `settling.csv` contains hold ID, start, end, tolerance, status, absolute settled time and elapsed settling time in seconds. State the endpoint convention in the README.
- Record target branch activations with time and quaternion in the simulation log or a separate event file, including equivalent commands.

| File | Upper panel | Lower panel |
| --- | --- | --- |
| attitude_error.png | Signed X, Y, Z error | Total angular error |
| magnetic_moment_coils.png | Five signed moments labeled by coil and mounting direction | Net moment magnitude |
| magnetic_moment_axes.png | Signed net X, Y, Z moments | Same net moment magnitude |

Use two stacked panels sharing simulation time in seconds. Use red, green and blue for X, Y and Z, five distinguishable coil colors and black for totals. Label units, case and legends. Draw a subtle horizontal threshold on total error only. In all six panels draw thin dotted dark grey vertical lines at each recorded absolute settled timestamp. Label elapsed seconds once per figure per hold. For an unsettled hold show “Not settled” and omit its marker. Keep labels legible at zero and near boundaries. Do not reuse the identity-relative angle or hardcoded target in Utilities/plot_cubesat.py lines 11–17 and 42–45.

## 5. Verification and completion

1. Test C calculations with identity, equivalent opposite-sign quaternions, known signed single-axis rotations, 180° and combined rotations. Test coil cancellation, reinforcement and unequal saturation. For delivered moments [0.2, −0.2, 0.2, −0.2, 0.2], expect [0.4, 0.4, 0.2] and magnitude 0.6 A·m².
2. Exercise the C settling tracker with exact threshold equality, an excursion between standard reports, re-entry, always in band, never settled, last-sample entry, equivalent commands, real target changes and finalization. Check absolute and elapsed times separately.
3. Run a short smoke test, then the full baseline with both builds. Compare original time, attitude, angular velocity and coil files byte for byte (time.42, qbn.42, wbn.42 and MTB.42). Confirm identical sample counts and nonempty outputs. Investigate discrepancies before claiming unchanged dynamics. Verify new telemetry agrees with standard outputs at common times within printed precision.
4. Exercise the runner with a synthetic low-limit case that actually reaches saturation. Verify only intended input fields changed and that recorded delivered moments obey their limits. Identical dynamics across unsaturated candidates can be valid. Never retune gains to manufacture a difference.
5. Inspect all three rendered figures, verify the shared total series and marker placement against C output, and test the unsettled display. Confirm no existing project file changed by comparing pre-run and post-run status and relevant file hashes.
6. Deliver the commands, paths to the baseline results, test results, assumptions and any remaining limitations. Distinguish verified baseline results from pending hardware comparisons. Do not claim a test passed unless it ran.
