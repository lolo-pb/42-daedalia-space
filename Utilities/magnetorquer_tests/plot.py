"""Draw figures from values recorded by the instrumented simulation."""
import csv
from pathlib import Path
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt


def plot_case(case: Path, name: str):
    with (case / 'telemetry.csv').open(newline='') as f:
        reader = csv.DictReader(f)
        columns = {key: [] for key in reader.fieldnames}
        for row in reader:
            for key in columns:
                columns[key].append(float(row[key]))
    with (case / 'settling.csv').open(newline='') as f:
        holds = list(csv.DictReader(f))
    specifications = [
        ('attitude_error.png', ['error_x_deg', 'error_y_deg', 'error_z_deg'],
         ['X', 'Y', 'Z'], 'error_total_deg', 'Attitude error (°)', True),
        ('magnetic_moment_coils.png', ['mtb0', 'mtb1', 'mtb2', 'mtb3', 'mtb4'],
         ['MTB 0 (+X)', 'MTB 1 (−X)', 'MTB 2 (+Y)', 'MTB 3 (−Y)', 'MTB 4 (+Z)'],
         'moment_total', 'Magnetic moment (A·m²)', False),
        ('magnetic_moment_axes.png', ['moment_x', 'moment_y', 'moment_z'],
         ['X', 'Y', 'Z'], 'moment_total', 'Magnetic moment (A·m²)', False),
    ]
    for filename, keys, labels, total, ylabel, threshold in specifications:
        fig, axes = plt.subplots(2, 1, sharex=True, figsize=(12, 8), constrained_layout=True)
        colors = ['tab:red', 'tab:green', 'tab:blue'] if len(keys) == 3 else list(plt.get_cmap('tab10').colors[:5])
        for key, label, color in zip(keys, labels, colors):
            axes[0].plot(columns['time'], columns[key], label=label, color=color, linewidth=0.8)
        axes[1].plot(columns['time'], columns[total], color='black', label='Total', linewidth=0.8)
        if threshold:
            axes[1].axhline(float(holds[0]['tolerance_deg']), color='grey', linestyle='--', linewidth=0.8, label='Tolerance')
        labels_text = []
        for hold in holds:
            if hold['status'] == 'settled':
                for ax in axes:
                    ax.axvline(float(hold['settled_time']), color='0.35', linestyle=':', linewidth=0.8)
                labels_text.append(f"Hold {hold['hold']}: {float(hold['elapsed_seconds']):g} s")
            else:
                labels_text.append(f"Hold {hold['hold']}: Not settled")
        axes[0].set_title(f"{name} | " + '   '.join(labels_text))
        for ax in axes:
            ax.set_ylabel(ylabel)
            ax.legend(loc='best')
            ax.grid(alpha=0.2)
        axes[1].set_xlabel('Simulation time (s)')
        fig.savefig(case / filename, dpi=150)
        plt.close(fig)
