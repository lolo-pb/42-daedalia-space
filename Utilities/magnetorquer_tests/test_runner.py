import csv
import tempfile
import unittest
from pathlib import Path

import run


class InputTests(unittest.TestCase):
    def test_template_and_validation(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'cases.csv'
            path.write_text('case_id,plus_x,minus_x,plus_y,minus_y,plus_z\ncoil,0.1,0.2,0.3,0.4,0.5\n')
            self.assertEqual(run.read_cases(path), [('coil', [0.1, 0.2, 0.3, 0.4, 0.5])])
            for invalid in ('coil,0,1,1,1,1', 'coil,nan,1,1,1,1', '../bad,1,1,1,1,1', 'baseline,1,1,1,1,1'):
                path.write_text('case_id,plus_x,minus_x,plus_y,minus_y,plus_z\n' + invalid + '\n')
                with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                    run.read_cases(path)

    def test_configuration_updates_only_limits(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'spacecraft.txt'
            original = (run.ROOT / 'InOut' / 'SC_Cubesat1U.txt').read_text()
            path.write_text(original)
            limits = [0.1, 0.11, 0.3, 0.4, 0.5]
            self.assertEqual(run.configure(path, limits), [0.2] * 5)
            self.assertEqual(run.configure(path), limits)
            changed_lines = sum(a != b for a, b in zip(original.splitlines(), path.read_text().splitlines()))
            self.assertEqual(changed_lines, 5)

    def test_plotting_recorded_values(self):
        from plot import plot_case
        with tempfile.TemporaryDirectory() as tmp:
            case = Path(tmp)
            fields = ['time', 'hold', 'error_x_deg', 'error_y_deg', 'error_z_deg', 'error_total_deg', 'mtb0', 'mtb1', 'mtb2', 'mtb3', 'mtb4', 'moment_x', 'moment_y', 'moment_z', 'moment_total']
            with (case / 'telemetry.csv').open('w', newline='') as f:
                writer = csv.DictWriter(f, fieldnames=fields)
                writer.writeheader()
                writer.writerow({key: 0 for key in fields})
                writer.writerow({key: 1 for key in fields})
            (case / 'settling.csv').write_text('hold,tolerance_deg,status,settled_time,elapsed_seconds\n0,5,settled,0,0\n1,5,not_settled,,\n')
            plot_case(case, 'test')
            for name in ('attitude_error.png', 'magnetic_moment_coils.png', 'magnetic_moment_axes.png'):
                self.assertGreater((case / name).stat().st_size, 0)

    def test_simulation_config(self):
        run.check_config(run.ROOT / 'InOut' / 'Inp_Sim.txt')


if __name__ == '__main__':
    unittest.main()
