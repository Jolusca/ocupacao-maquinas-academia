#include "../core/sensor_health.h"
#include "minitest.h"

int main(void)
{
    sensor_health_t h;
    uint32_t t;

    TEST("recem ligado: nao esta ausente (ainda nao deu tempo de ouvir o sensor)");
    sensor_health_init(&h, 1000u);
    CHECK_INT(sensor_health_absent(&h, 1000u), 0);
    CHECK_INT(sensor_health_absent(&h, 1000u + 10000u), 0);

    TEST("sem nenhum pulso: ausente so depois de MAIS de 30 s");
    sensor_health_init(&h, 1000u);
    CHECK_INT(sensor_health_absent(&h, 1000u + SENSOR_ABSENT_MS), 0);
    CHECK_INT(sensor_health_absent(&h, 1000u + SENSOR_ABSENT_MS + 1u), 1);

    TEST("ler sem pulso (note false) nao adia a ausencia");
    sensor_health_init(&h, 0u);
    for (t = 100u; t <= 40000u; t += 100u)
    {
        sensor_health_note(&h, t, false);
    }
    CHECK_INT(sensor_health_absent(&h, 40000u), 1);

    TEST("um pulso (mesmo sem distancia valida) mostra que o sensor esta vivo e zera a contagem");
    sensor_health_init(&h, 0u);
    sensor_health_note(&h, 20000u, true);
    CHECK_INT(sensor_health_absent(&h, 20000u + SENSOR_ABSENT_MS), 0);
    CHECK_INT(sensor_health_absent(&h, 20000u + SENSOR_ABSENT_MS + 1u), 1);

    TEST("pulsos de tempos em tempos mantem o sensor presente");
    sensor_health_init(&h, 0u);
    for (t = 10000u; t <= 300000u; t += 10000u)
    {
        sensor_health_note(&h, t, true);
        CHECK_INT(sensor_health_absent(&h, t + 5000u), 0);
    }

    TEST("volta sozinho quando o fio e religado (um pulso depois de ausente)");
    sensor_health_init(&h, 0u);
    CHECK_INT(sensor_health_absent(&h, 60000u), 1);
    sensor_health_note(&h, 60100u, true);
    CHECK_INT(sensor_health_absent(&h, 60100u), 0);
    CHECK_INT(sensor_health_absent(&h, 60100u + 10000u), 0);

    TEST("relogio de 32 bits que da a volta");
    sensor_health_init(&h, 0xFFFFFF00u);
    CHECK_INT(sensor_health_absent(&h, 0xFFFFFF00u + 29000u), 0); /* passou de 0xFFFFFFFF */
    CHECK_INT(sensor_health_absent(&h, 0xFFFFFF00u + 31000u), 1);
    sensor_health_note(&h, 0xFFFFFF00u + 31000u, true);
    CHECK_INT(sensor_health_absent(&h, 0xFFFFFF00u + 31000u + 29000u), 0);

    TEST("relogio de 32 bits: o limite de 30 s passa da volta mas o agora ainda nao");
    sensor_health_init(&h, 0xFFFFB000u); /* 0xFFFFB000 + 30000 passa de 2^32 */
    CHECK_INT(sensor_health_absent(&h, 0xFFFFB000u + 5000u), 0);  /* ainda antes da volta */
    CHECK_INT(sensor_health_absent(&h, 0xFFFFB000u + 25000u), 0); /* ainda antes da volta */
    CHECK_INT(sensor_health_absent(&h, 0xFFFFB000u + 30001u), 1); /* depois da volta */

    TEST("reiniciar a contagem (volta a medir depois de um tempo parado) da outra chance");
    sensor_health_init(&h, 0u);
    CHECK_INT(sensor_health_absent(&h, 100000u), 1);
    sensor_health_init(&h, 100000u);
    CHECK_INT(sensor_health_absent(&h, 100000u + 1000u), 0);

    TEST_RESULT();
}
