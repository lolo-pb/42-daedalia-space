/* Included by 42exec.c in the temporary instrumented build. */
#include "magnetorquer_telemetry.h"
#include <math.h>

static double mtb_target[4] = {0, 0, 0, 1};
static double mtb_hold_target[4] = {0, 0, 0, 1};
static double mtb_start, mtb_candidate = -1, mtb_last = -1;
static int mtb_hold, mtb_started;
static FILE *mtb_data, *mtb_settling, *mtb_events;
static const double mtb_tolerance = 5.0;

static void mtb_fail(const char *message)
{
   fprintf(stderr, "magnetorquer telemetry: %s\n", message);
   exit(EXIT_FAILURE);
}

static FILE *mtb_open(const char *name)
{
   char path[1024];
   if (snprintf(path, sizeof(path), "%s%s", InOutPath, name) >= (int)sizeof(path))
      mtb_fail("output path too long");
   FILE *f = fopen(path, "w");
   if (!f) mtb_fail("cannot open output file");
   return f;
}

static void mtb_init(void)
{
   if (mtb_started) return;
   mtb_started = 1;
   mtb_data = mtb_open("telemetry.csv");
   mtb_settling = mtb_open("settling.csv");
   mtb_events = mtb_open("target_events.csv");
   fprintf(mtb_data, "time,hold,qx,qy,qz,qw,tx,ty,tz,tw,error_x_deg,error_y_deg,error_z_deg,error_total_deg,mtb0,mtb1,mtb2,mtb3,mtb4,moment_x,moment_y,moment_z,moment_total\n");
   fprintf(mtb_settling, "hold,start,end,tolerance_deg,status,settled_time,elapsed_seconds\n");
   fprintf(mtb_events, "time,tx,ty,tz,tw\n");
}

static void mtb_close_hold(double end)
{
   if (mtb_candidate < 0)
      fprintf(mtb_settling, "%d,%.17g,%.17g,%.17g,not_settled,,\n", mtb_hold, mtb_start, end, mtb_tolerance);
   else
      fprintf(mtb_settling, "%d,%.17g,%.17g,%.17g,settled,%.17g,%.17g\n", mtb_hold, mtb_start, end, mtb_tolerance, mtb_candidate, mtb_candidate - mtb_start);
}

void MtbObserveTarget(const double target[4], double time)
{
   double norm = 0;
   mtb_init();
   for (int i = 0; i < 4; i++) norm += target[i]*target[i];
   if (!isfinite(norm) || norm <= 0) mtb_fail("invalid target");
   norm = sqrt(norm);
   for (int i = 0; i < 4; i++) mtb_target[i] = target[i]/norm;
   /* Record changes in the selected target, including the equivalent middle branch. */
   static int branch = -1;
   int next = time >= 45000 ? 3 : time >= 30000 ? 2 : time >= 17000 ? 1 : 0;
   if (next != branch) {
      branch = next;
      fprintf(mtb_events, "%.17g,%.17g,%.17g,%.17g,%.17g\n", time, mtb_target[0], mtb_target[1], mtb_target[2], mtb_target[3]);
   }
}

void MtbObserveStep(void)
{
   double q[4], e[4], n = 0, v, angle, xyz[3], net[3] = {0,0,0}, norm = 0;
   mtb_init();
   if (SC[0].Nmtb != 5) mtb_fail("expected five magnetorquers");
   if (SimTime > STOPTIME + 1e-9) return;
   /* Record and evaluate settling at whole simulation seconds. */
   if (fabs(SimTime - nearbyint(SimTime)) > 1.0e-7) return;
   double same = 0, opposite = 0;
   for (int i = 0; i < 4; i++) {
      same += pow(mtb_target[i] - mtb_hold_target[i], 2);
      opposite += pow(mtb_target[i] + mtb_hold_target[i], 2);
      q[i] = SC[0].B[0].qn[i];
      n += q[i]*q[i];
   }
   if (sqrt(fmin(same, opposite)) > 1e-12) {
      mtb_close_hold(SimTime);
      mtb_hold++;
      mtb_start = SimTime;
      mtb_candidate = -1;
      for (int i = 0; i < 4; i++) mtb_hold_target[i] = mtb_target[i];
   }
   if (!isfinite(n) || n <= 0) mtb_fail("invalid attitude");
   n = sqrt(n);
   for (int i = 0; i < 4; i++) q[i] /= n;
   QxQT(q, mtb_target, e);
   if (e[3] < 0 || (e[3] == 0 && (e[0] < 0 || (e[0] == 0 && (e[1] < 0 || (e[1] == 0 && e[2] < 0))))))
      for (int i = 0; i < 4; i++) e[i] = -e[i];
   v = sqrt(e[0]*e[0] + e[1]*e[1] + e[2]*e[2]);
   angle = 2 * atan2(v, e[3]) * 180.0 / acos(-1.0);
   for (int i = 0; i < 3; i++) xyz[i] = v > 0 ? angle * e[i] / v : 0;
   if (!isfinite(angle)) mtb_fail("invalid error");
   if (angle <= mtb_tolerance) { if (mtb_candidate < 0) mtb_candidate = SimTime; }
   else mtb_candidate = -1;
   mtb_last = SimTime;
   for (int i = 0; i < 5; i++) {
      if (!isfinite(SC[0].MTB[i].M)) mtb_fail("invalid moment");
      for (int j = 0; j < 3; j++) net[j] += SC[0].MTB[i].M * SC[0].MTB[i].A[j];
   }
   for (int i = 0; i < 3; i++) norm += net[i]*net[i];
   fprintf(mtb_data, "%.17g,%d", SimTime, mtb_hold);
   for (int i = 0; i < 4; i++) fprintf(mtb_data, ",%.17g", q[i]);
   for (int i = 0; i < 4; i++) fprintf(mtb_data, ",%.17g", mtb_target[i]);
   for (int i = 0; i < 3; i++) fprintf(mtb_data, ",%.17g", xyz[i]);
   fprintf(mtb_data, ",%.17g", angle);
   for (int i = 0; i < 5; i++) fprintf(mtb_data, ",%.17g", SC[0].MTB[i].M);
   for (int i = 0; i < 3; i++) fprintf(mtb_data, ",%.17g", net[i]);
   fprintf(mtb_data, ",%.17g\n", sqrt(norm));
   if (ferror(mtb_data)) mtb_fail("telemetry write failed");
}

void MtbObserveFinish(void)
{
   if (!mtb_started || mtb_last < 0) mtb_fail("no samples recorded");
   mtb_close_hold(mtb_last);
   int failed = fclose(mtb_data);
   failed |= fclose(mtb_settling);
   failed |= fclose(mtb_events);
   if (failed) mtb_fail("output close failed");
}
