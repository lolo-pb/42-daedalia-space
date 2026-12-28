#!/usr/bin/env python3
"""Run isolated 42 magnetorquer experiments."""
import argparse
import csv
import hashlib
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
FIELDS = ['case_id', 'plus_x', 'minus_x', 'plus_y', 'minus_y', 'plus_z']
AXES = [(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1)]


def read_cases(path):
    cases = []
    names = {'baseline', 'reference'}
    if path is None:
        return cases
    with path.open(newline='') as f:
        reader = csv.DictReader(f)
        if reader.fieldnames != FIELDS:
            raise ValueError('CSV headers must be ' + ','.join(FIELDS))
        for row in reader:
            name = row['case_id']
            if not name or not re.fullmatch(r'[A-Za-z0-9_-]+', name) or name in names or None in row:
                raise ValueError(f'invalid or duplicate case ID: {name!r}')
            try:
                values = [float(row[key]) for key in FIELDS[1:]]
            except (ValueError, TypeError) as exc:
                raise ValueError(f'invalid limits for {name}') from exc
            if not all(math.isfinite(v) and v > 0 for v in values):
                raise ValueError(f'limits must be positive and finite for {name}')
            names.add(name)
            cases.append((name, values))
    return cases


def configure(path, values=None):
    lines = path.read_text().splitlines(keepends=True)
    if lines[4].split()[0] != 'CUBESAT_FSW':
        raise ValueError('expected CUBESAT_FSW')
    camera = next(i for i, line in enumerate(lines) if '*** Camera ***' in line)
    if int(lines[camera + 1].split()[0]) != 0:
        raise ValueError('headless experiment requires zero cameras')
    header = next(i for i, line in enumerate(lines) if 'MTB Parameters' in line)
    if int(lines[header + 1].split()[0]) != 5:
        raise ValueError('expected five magnetorquers')
    found = []
    for i in range(5):
        matches = [j for j, line in enumerate(lines) if re.search(rf'\bMTB {i}\b', line) and '=' in line]
        if len(matches) != 1:
            raise ValueError(f'expected one MTB {i} block')
        j = matches[0]
        axis = tuple(float(x) for x in lines[j + 2].split('!')[0].split())
        if axis != AXES[i]:
            raise ValueError(f'unexpected MTB {i} axis: {axis}')
        found.append(float(lines[j + 1].split()[0]))
        if values is not None:
            lines[j + 1] = re.sub(r'^\s*\S+', str(values[i]), lines[j + 1], count=1)
    if values is not None:
        path.write_text(''.join(lines))
    return found


def run_command(command, cwd, log):
    with log.open('a') as f:
        f.write('\n$ ' + ' '.join(map(str, command)) + '\n')
        f.flush()
        env = os.environ.copy()
        if Path(command[0]).name == '42':
            env['ASAN_OPTIONS'] = 'detect_leaks=0'
        subprocess.run(command, cwd=cwd, stdout=f, stderr=subprocess.STDOUT, check=True, env=env)


def copy_root(destination):
    ignored = {'.git', '.agents', '.codex', '.aws', '__pycache__', '42', '42.exe'}
    def ignore(directory, names):
        result = []
        for name in names:
            p = Path(directory) / name
            if name in ignored or name.endswith(('.o', '.42', '.csv', '.pyc')) or (p.is_symlink()):
                result.append(name)
            elif p in (ROOT / 'InOut' / 'graphs', HERE / 'results'):
                result.append(name)
        return result
    shutil.copytree(ROOT, destination, ignore=ignore)
    (destination / 'Object').mkdir(exist_ok=True)


def build(root, instrument, log):
    # Headless upstream builds omit the GUI implementation of CameraModel.
    # This case has no cameras, so fail if that assumption changes.
    with (root / 'Source' / '42exec.c').open('a') as f:
        f.write('\nvoid CameraModel(struct SCType *S) { fprintf(stderr, \"Camera unavailable in headless experiment\\n\"); exit(1); }\n')
    if instrument:
        run_command(['patch', '--dry-run', '-p1', '-i', str(HERE / 'instrumentation.patch')], root, log)
        run_command(['patch', '-p1', '-i', str(HERE / 'instrumentation.patch')], root, log)
        shutil.copy2(HERE / 'telemetry.h', root / 'Include' / 'magnetorquer_telemetry.h')
        shutil.copy2(HERE / 'telemetry.c', root / 'Source' / 'magnetorquer_telemetry.c')
    run_command(['make', 'GUIFLAG=', '42'], root, log)


def check_config(path):
    lines = path.read_text().splitlines()
    if not any(re.match(r'^\s*TRUE\s+0\s+SC_Cubesat1U\.txt\b', line) for line in lines):
        raise ValueError('Inp_Sim.txt must select SC_Cubesat1U.txt as spacecraft 0')
    if not lines[1].startswith('***') or lines[2].split()[0] != 'FAST':
        raise ValueError('expected FAST simulation mode')
    duration, step = map(float, lines[3].split('!')[0].split())
    if (duration, step) != (64000.0, 0.1):
        raise ValueError('expected duration 64000 and step 0.1 seconds')
    if lines[6].split()[0] != 'FALSE':
        raise ValueError('graphics must be disabled')


def validate_output(case, limits):
    with (case / 'telemetry.csv').open(newline='') as f:
        rows = csv.DictReader(f)
        last = None
        count = 0
        for row in rows:
            if abs(float(row['time']) - count) > 1e-7:
                raise ValueError('telemetry must contain one sample per second')
            count += 1
            if not all(math.isfinite(float(v)) for v in row.values()):
                raise ValueError('nonfinite telemetry')
            for i, limit in enumerate(limits):
                if abs(float(row[f'mtb{i}'])) > limit + 1e-12:
                    raise ValueError(f'MTB {i} exceeds configured limit')
            last = row
        if count != 64001 or last is None or abs(float(last['time']) - 64000) > 1e-8:
            raise ValueError('simulation telemetry is incomplete')
    with (case / 'settling.csv').open(newline='') as f:
        holds = list(csv.DictReader(f))
    if not holds or abs(float(holds[-1]['end']) - 64000) > 1e-8:
        raise ValueError('settling output is incomplete')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cases', type=Path, help='CSV with five per-coil limits')
    parser.add_argument('--output', type=Path, required=True, help='new results directory')
    args = parser.parse_args()
    cases = read_cases(args.cases)
    output = args.output.resolve()
    if output == ROOT or ROOT in output.parents:
        raise ValueError('choose an output directory outside the project')
    output.mkdir(parents=True, exist_ok=False)
    log = output / 'build.log'
    try:
        with tempfile.TemporaryDirectory(prefix='42-magnetorquer-') as temp:
            ref, inst = Path(temp) / 'reference', Path(temp) / 'instrumented'
            print('Preparing clean builds...', flush=True)
            copy_root(ref)
            copy_root(inst)
            check_config(inst / 'InOut' / 'Inp_Sim.txt')
            baseline = configure(inst / 'InOut' / 'SC_Cubesat1U.txt')
            build(ref, False, log)
            build(inst, True, log)
            cases = [('baseline', baseline)] + cases
            metadata = {'baseline_limits': baseline, 'cases': dict(cases),
                        'patch_sha256': hashlib.sha256((HERE / 'instrumentation.patch').read_bytes()).hexdigest(),
                        'build_command': 'make GUIFLAG= 42'}
            for key, cmd in [('revision', ['git','rev-parse','HEAD']), ('working_tree', ['git','status','--short']), ('diff', ['git','diff'])]:
                metadata[key] = subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, check=True).stdout
            (output / 'metadata.json').write_text(json.dumps(metadata, indent=2) + '\n')
            reference = output / 'reference'
            shutil.copytree(ref / 'InOut', reference)
            print('Running baseline reference...', flush=True)
            run_command([str(ref / '42'), str(reference)], ref, reference / 'run.log')
            from plot import plot_case
            for name, values in cases:
                print(f'Running {name}...', flush=True)
                case = output / name
                shutil.copytree(inst / 'InOut', case)
                configure(case / 'SC_Cubesat1U.txt', values)
                run_command([str(inst / '42'), str(case)], inst, case / 'run.log')
                validate_output(case, values)
                if name == 'baseline':
                    for filename in ('time.42', 'qbn.42', 'wbn.42', 'MTB.42'):
                        if (reference / filename).read_bytes() != (case / filename).read_bytes():
                            raise ValueError(f'baseline differs from uninstrumented run in {filename}')
                plot_case(case, name)
    except Exception:
        (output / 'FAILED').write_text('Experiment did not complete. Inspect build.log and run logs.\n')
        raise
    print(f'Results saved in {output}')


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        print(f'Error: {exc}', file=sys.stderr)
        sys.exit(1)
