#include "sensor_health.h"

void sensor_health_init(sensor_health_t *h, uint32_t now_ms)
{
    h->last_pulse_ms = now_ms;
}

void sensor_health_note(sensor_health_t *h, uint32_t now_ms, bool pulse_seen)
{
    if (pulse_seen) {
        h->last_pulse_ms = now_ms;
    }
}

bool sensor_health_absent(const sensor_health_t *h, uint32_t now_ms)
{
    // Subtracao sem sinal -> volta do relogio de 32 bits
    return (uint32_t)(now_ms - h->last_pulse_ms) > SENSOR_ABSENT_MS;
}
