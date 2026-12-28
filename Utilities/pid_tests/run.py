#!/usr/bin/env python3
"""Run one isolated 42 simulation for each natural frequency in a CSV."""
import argparse
import csv
import importlib.util
import json
import math
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
MAGNETORQUER_TESTS = ROOT / 'Utilities' / 'magnetorquer_tests'
FIELDS = ['case_id', 'natural_frequency']


def read_cases(path):
    cases = []
    seen = set()
    with path.open(newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError('CSV headers must be ' + ','.join(FIELDS))
        for row in reader:
            name = row['case_id']
            if not name or not re.fullmatch(r'[A-Za-z0-9_-]+', name) or name in seen or None in row:
                raise ValueError(f'invalid or duplicate case ID: {name!r}')
            try:
                frequency = float(row['natural_frequency'])
            except (TypeError, ValueError) as exc:
                raise ValueError(f'invalid natural frequency for {name}') from exc
            if not math.isfinite(frequency) or frequency <= 0:
                raise ValueError(f'natural frequency must be finite and positive for {name}')
            seen.add(name)
            cases.append((name, frequency))
    if not cases:
        raise ValueError('CSV has no configurations')
    return cases


def load_helpers():
    spec = importlib.util.spec_from_file_location('magnetorquer_test_runner', MAGNETORQUER_TESTS / 'run.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def copy_project(destination):
    def ignore(directory, names):
        ignored = {'.git', '.agents', '.codex', '.aws', '__pycache__', '42', '42.exe', 'results', 'results.zip'}
        return [name for name in names if name in ignored or name.endswith(('.o', '.42', '.csv', '.pyc')) or (Path(directory) / name).is_symlink()]
    shutil.copytree(ROOT, destination, ignore=ignore)
    (destination / 'Object').mkdir(exist_ok=True)


def instrument(root, helpers, build_log):
    # The existing instrumentation reads actual attitude and delivered coil moments.
    with (root / 'Source' / '42exec.c').open('a') as f:
        f.write('\nvoid CameraModel(struct SCType *S) { fprintf(stderr, \"Camera unavailable in headless experiment\\n\"); exit(1); }\n')
    patch_text = (MAGNETORQUER_TESTS / 'instrumentation.patch').read_text()
    first_hunk = '''@@ -1,5 +1,6 @@
 #include "42.h"
 #include "CubeSatFsw.h"
+#include "magnetorquer_telemetry.h"
 
 #define PID_DEFAULTS              \\
 .integral = 0.0,              \\
'''
    if patch_text.count(first_hunk) != 1:
        raise ValueError('unexpected telemetry patch')
    patch = root / 'pid_instrumentation.patch'
    patch.write_text(patch_text.replace(first_hunk, ''))
    helpers.run_command(['patch', '--dry-run', '-p1', '-i', str(patch)], root, build_log)
    helpers.run_command(['patch', '-p1', '-i', str(patch)], root, build_log)
    shutil.copy2(MAGNETORQUER_TESTS / 'telemetry.h', root / 'Include' / 'magnetorquer_telemetry.h')
    telemetry = root / 'Source' / 'magnetorquer_telemetry.c'
    shutil.copy2(MAGNETORQUER_TESTS / 'telemetry.c', telemetry)
    text = telemetry.read_text()
    old = 'if (fabs(SimTime - nearbyint(SimTime)) > 1.0e-7) return;'
    new = 'if (fabs(SimTime - 10.0 * nearbyint(SimTime / 10.0)) > 1.0e-7) return;'
    if text.count(old) != 1:
        raise ValueError('unexpected telemetry sampling code')
    telemetry.write_text(text.replace(old, new))
    source = root / 'Source' / 'CubeSatFsw.c'
    text = source.read_text()
    include = '#include "CubeSatFsw.h"'
    if text.count(include) != 1:
        raise ValueError('unexpected CubeSat header')
    text = text.replace(include, include + '\n#include "magnetorquer_telemetry.h"')
    text, replacements = re.subn(
        r'^#define\s+NATURAL_FREQUENCY\s+[^\n]+$',
        'static double testNaturalFrequency;\n#define NATURAL_FREQUENCY testNaturalFrequency',
        text, flags=re.MULTILINE)
    if replacements != 1:
        raise ValueError('unexpected natural frequency definition in CubeSatFsw.c')
    marker = '    // TODO : Initial values are assumed'
    if text.count(marker) != 1:
        raise ValueError('unexpected CubeSat controller initialization')
    load = """    /* Load this case's natural frequency once. */
    static int frequencyLoaded = 0;
    if (!frequencyLoaded) {
        FILE *frequencyFile = FileOpen(InOutPath, "natural_frequency.txt", "r");
        if (fscanf(frequencyFile, "%lf", &testNaturalFrequency) != 1 ||
            !isfinite(testNaturalFrequency) || testNaturalFrequency <= 0.0) {
            fprintf(stderr, "Invalid natural frequency file\\n");
            exit(EXIT_FAILURE);
        }
        fclose(frequencyFile);
        frequencyLoaded = 1;
    }

"""
    source.write_text(text.replace(marker, load + marker))
    helpers.run_command(['make', 'GUIFLAG=', '42'], root, build_log)


def plot_case(case, name):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    with (case / 'telemetry.csv').open(newline='') as f:
        reader = csv.DictReader(f)
        columns = {key: [] for key in reader.fieldnames}
        for row in reader:
            for key in columns:
                columns[key].append(float(row[key]))
    with (case / 'settling.csv').open(newline='') as f:
        holds = list(csv.DictReader(f))
    plots = [
        ('attitude_error.png', ['error_x_deg', 'error_y_deg', 'error_z_deg'],
         ['X', 'Y', 'Z'], 'error_total_deg', 'Attitude error (°)', True),
        ('magnetic_moment.png', ['mtb0', 'mtb1', 'mtb2', 'mtb3', 'mtb4'],
         ['MTB 0 (+X)', 'MTB 1 (−X)', 'MTB 2 (+Y)', 'MTB 3 (−Y)', 'MTB 4 (+Z)'],
         'moment_total', 'Magnetic moment (A·m²)', False),
    ]
    for filename, keys, labels, total, ylabel, threshold in plots:
        fig, axes = plt.subplots(2, 1, sharex=True, figsize=(12, 8), constrained_layout=True)
        colors = ['tab:red', 'tab:green', 'tab:blue'] if len(keys) == 3 else list(plt.get_cmap('tab10').colors[:5])
        for key, label, color in zip(keys, labels, colors):
            axes[0].plot(columns['time'], columns[key], label=label, color=color, linewidth=0.8)
        axes[1].plot(columns['time'], columns[total], color='black', label='Total', linewidth=0.8)
        if threshold:
            axes[1].axhline(float(holds[0]['tolerance_deg']), color='grey', linestyle='--', linewidth=0.8, label='Tolerance')
        descriptions = []
        for hold in holds:
            if hold['status'] == 'settled':
                for ax in axes:
                    ax.axvline(float(hold['settled_time']), color='0.35', linestyle=':', linewidth=0.8)
                descriptions.append(f"Hold {hold['hold']}: {float(hold['elapsed_seconds']):g} s")
            else:
                descriptions.append(f"Hold {hold['hold']}: Not settled")
        axes[0].set_title(name + ' | ' + '   '.join(descriptions))
        for ax in axes:
            ax.set_ylabel(ylabel)
            ax.legend(loc='best')
            ax.grid(alpha=0.2)
        axes[1].set_xlabel('Simulation time (s)')
        fig.savefig(case / filename, dpi=150)
        plt.close(fig)


def validate(case):
    with (case / 'telemetry.csv').open(newline='') as f:
        rows = csv.DictReader(f)
        count = 0
        for row in rows:
            if not all(math.isfinite(float(value)) for value in row.values()) or abs(float(row['time']) - 10 * count) > 1e-7:
                raise ValueError('invalid or incomplete 10-second telemetry')
            count += 1
        if count != 6401:
            raise ValueError(f'expected 6401 telemetry samples, got {count}')
    with (case / 'settling.csv').open(newline='') as f:
        holds = list(csv.DictReader(f))
    if not holds or float(holds[-1]['end']) != 64000:
        raise ValueError('incomplete settling output')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', type=Path, default=HERE / 'configurations.csv', help='natural frequency configuration CSV')
    parser.add_argument('--output', type=Path, default=HERE / 'results', help='new output directory')
    args = parser.parse_args()
    cases = read_cases(args.cases)
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)
    helpers = load_helpers()
    try:
        with tempfile.TemporaryDirectory(prefix='42-pid-tests-') as temp:
            root = Path(temp) / 'project'
            print('Preparing temporary simulator...', flush=True)
            copy_project(root)
            helpers.check_config(root / 'InOut' / 'Inp_Sim.txt')
            helpers.configure(root / 'InOut' / 'SC_Cubesat1U.txt')
            instrument(root, helpers, output / 'build.log')
            for name, frequency in cases:
                print(f'Running {name}...', flush=True)
                case = output / name
                case.mkdir()
                case_input = Path(temp) / ('input_' + name)
                shutil.copytree(root / 'InOut', case_input)
                (case_input / 'natural_frequency.txt').write_text(format(frequency, '.17g') + '\n')
                (case / 'frequency.json').write_text(json.dumps({'case_id': name, 'natural_frequency': frequency}, indent=2) + '\n')
                helpers.run_command([str(root / '42'), str(case_input)], root, case / 'run.log')
                validate(case_input)
                for filename in ('telemetry.csv', 'settling.csv', 'target_events.csv'):
                    shutil.copy2(case_input / filename, case / filename)
                plot_case(case, name)
    except Exception:
        (output / 'FAILED').write_text('Experiment incomplete. See build.log and case run.log.\n')
        raise
    print(f'Results saved in {output}')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        sys.exit(1)
