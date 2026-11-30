#!/usr/bin/env python3
"""Plot a CubeSat run using the target schedule in CubeSatFsw.c."""

import argparse
import csv
import math
from pathlib import Path

import matplotlib.pyplot as plt


def target_attitude(time):
    # 42's 123 sequence makes the two 90-degree targets identical.
    if 17000 <= time < 45000:
        return (0.5, 0.5, 0.5, 0.5)
    if time >= 45000:
        return (1.0, 0.0, 0.0, 0.0)
    return (0.0, 0.0, 0.0, 1.0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", nargs="?", default="InOut", type=Path,
                        help="case folder containing Sc.csv (default: InOut)")
    args = parser.parse_args()

    with (args.case / "Sc.csv").open(newline="") as file:
        reader = csv.DictReader(file)
        rows = []
        for row in reader:
            if None in row.values():  # An incomplete final line is not a sample.
                continue
            try:
                time = float(row["Sc_Time"])
                quaternion = [float(row[f"Sc_qn_{i}"]) for i in range(1, 5)]
                rates = [float(row[f"Sc_wn_{i}"]) for i in range(1, 4)]
            except (ValueError, KeyError):
                continue
            length = math.sqrt(sum(value * value for value in quaternion))
            if length == 0:
                continue
            angle = math.degrees(2 * math.acos(min(1.0, abs(quaternion[3]) / length)))
            target = target_attitude(time)
            target_angle = math.degrees(2 * math.acos(min(1.0, abs(target[3]))))
            rows.append((time, angle, target_angle, *[math.degrees(rate) for rate in rates]))

    if not rows:
        raise SystemExit("No complete spacecraft samples found in Sc.csv.")

    times = [row[0] for row in rows]
    fig, axes = plt.subplots(2, 1, figsize=(10, 7), sharex=True, constrained_layout=True)
    axes[0].plot(times, [row[1] for row in rows], color="#2367aa", label="Actual")
    axes[0].step(times, [row[2] for row in rows], where="post",
                 color="#c04b3b", linestyle="--", label="Target")
    axes[0].set(title="CubeSat rotation angle relative to inertial identity",
                ylabel="Rotation angle (°)", ylim=(0, 185))
    axes[0].legend()
    for i, label in enumerate(("X", "Y", "Z")):
        axes[1].plot(times, [row[i + 3] for row in rows], label=label)
    axes[1].set(xlabel="Simulation time (s)", ylabel="Angular rate (°/s)")
    axes[1].legend(title="Body axis", ncol=3)
    for ax in axes:
        for time in (17000, 30000, 45000):
            if times[0] <= time <= times[-1]:
                ax.axvline(time, color="#c04b3b", linestyle="--", linewidth=0.8)
        ax.grid(alpha=0.25)

    output_dir = args.case / "graphs"
    output_dir.mkdir(exist_ok=True)
    index = 1
    while (output_dir / f"test-{index}.png").exists():
        index += 1
    output = output_dir / f"test-{index}.png"
    fig.savefig(output, dpi=150)
    print(f"Saved {output} ({len(rows)} samples through {times[-1]:g} s).")
    print("Note: the 17,000 s and 30,000 s targets are the same orientation.")


if __name__ == "__main__":
    main()
