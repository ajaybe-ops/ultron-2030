/*
 * fast_fusion.c — the sensorium's hot loop, shared by ctypes and WebAssembly.
 *
 * The operation mirrors sensorium/fusion.py exactly:
 *   - clamp each value to [0, 1] and each variance to [0, 0.25]
 *   - weight each channel by 1 / (variance + 1e-9)
 *   - merge values by the weighted mean and masks by bitwise OR
 *
 * The loop is written in the same order as the Python reference. Build with
 * -ffp-contract=off (or /fp:precise on MSVC) so the compiler does not fuse a
 * multiply and an add into an FMA, which would change the last bit and break
 * byte-identical replay.
 *
 * ABI:
 *   int u2030_fuse(const double *values,
 *                  const double *variances,
 *                  const uint32_t *masks,
 *                  int32_t count,
 *                  double *out_value,
 *                  double *out_variance,
 *                  uint32_t *out_mask);
 *
 * Returns 0 on success, a negative code on invalid input. There are no
 * allocations, no globals, no I/O, and no libc calls, so the same object is
 * safe to load with ctypes or compile to a standalone WASM module.
 */

#include <stdint.h>

#if defined(_WIN32)
#define U2030_EXPORT __declspec(dllexport)
#else
#define U2030_EXPORT __attribute__((visibility("default")))
#endif

#define U2030_VAR_EPS 1e-9
#define U2030_VAR_CEILING 0.25

static double u2030_clamp(double value, double low, double high) {
    if (value < low) {
        return low;
    }
    if (value > high) {
        return high;
    }
    return value;
}

U2030_EXPORT int u2030_fuse(const double *values,
                            const double *variances,
                            const uint32_t *masks,
                            int32_t count,
                            double *out_value,
                            double *out_variance,
                            uint32_t *out_mask) {
    int32_t index;
    double total_weight = 0.0;
    double weighted = 0.0;
    uint32_t mask = 0;

    if (count < 0) {
        return -1;
    }
    if (count > 0 && (values == 0 || variances == 0 || masks == 0)) {
        return -2;
    }
    if (out_value == 0 || out_variance == 0 || out_mask == 0) {
        return -3;
    }

    if (count == 0) {
        *out_value = 0.5;
        *out_variance = U2030_VAR_CEILING;
        *out_mask = 0;
        return 0;
    }

    for (index = 0; index < count; ++index) {
        double value = u2030_clamp(values[index], 0.0, 1.0);
        double variance = u2030_clamp(variances[index], 0.0, U2030_VAR_CEILING);
        double weight = 1.0 / (variance + U2030_VAR_EPS);

        total_weight += weight;
        weighted += value * weight;
        mask |= masks[index];
    }

    *out_value = u2030_clamp(weighted / total_weight, 0.0, 1.0);
    *out_variance = u2030_clamp(1.0 / total_weight, 0.0, U2030_VAR_CEILING);
    *out_mask = mask;
    return 0;
}
