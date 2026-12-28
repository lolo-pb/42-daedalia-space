#ifndef MAGNETORQUER_TELEMETRY_H
#define MAGNETORQUER_TELEMETRY_H
void MtbObserveTarget(const double target[4], double time);
void MtbObserveStep(void);
void MtbObserveFinish(void);
#endif
