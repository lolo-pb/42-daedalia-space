# PID tests

Edit `configurations.csv` in this folder. Each row is one simulation, with a name and the proportional, integral and derivative gains for X, Y and Z in that order.

```csv
case_id,x_kp,x_ki,x_kd,y_kp,y_ki,y_kd,z_kp,z_ki,z_kd
current,9.55e-10,0,1.91e-6,9.55e-10,0,1.91e-6,8.35e-10,0,1.67e-6
```

The provided `current` row matches the gains in `Source/CubeSatFsw.c`. Add or replace rows with your own configurations. Each case name must be unique and contain only letters, numbers, underscores or hyphens. Gains must be finite numbers. The CSV is ignored by Git, so keep a copy if you need to share it.

From the project root run:

```bash
python3 Utilities/pid_tests/run.py
```

The command creates `Utilities/pid_tests/results/`. It refuses to overwrite an existing results directory. To keep multiple sets, provide another destination, for example `python3 Utilities/pid_tests/run.py --output Utilities/pid_tests/another-run`. Use `--cases path/to/file.csv` to select a different configuration file.

Each case folder contains two images: `attitude_error.png` shows per-axis and total attitude error, and `magnetic_moment.png` shows the five magnetorquers and the total resulting moment. Dotted lines show settling times. It also contains `telemetry.csv`, `settling.csv`, `target_events.csv`, the exact gains in `gains.json`, and `run.log`. Build output is in `results/build.log`. If the batch fails, `results/FAILED` is created and the logs contain details.

Error, delivered moments and settling are sampled every 10 seconds of simulated time. The underlying simulator and controller time steps remain 0.1 s and 0.2 s respectively. Settling uses the same 5° threshold and final uninterrupted in-band definition as the magnetorquer tests, evaluated only at 10-second samples. Target-change events are recorded when they happen. No smoothing or estimates are applied.

The runner uses the spacecraft and magnetorquer settings currently in `InOut`, the existing seed and target schedule, and changes only the PID gains. It builds a temporary copy of the simulator and leaves the original source and inputs unchanged. It reuses the instrumentation from `Utilities/magnetorquer_tests`, which must remain present. Python 3, Matplotlib, a C compiler, make and patch are required. The temporary headless build supports the current zero-camera spacecraft configuration.
