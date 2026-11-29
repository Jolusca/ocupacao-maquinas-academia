#ifndef SENSOR_HEALTH_H
#define SENSOR_HEALTH_H
/* Detecta sensor desconectado (fio do ECHO ou do TRIG solto, sem alimentacao).
 * Codigo C puro: o tempo entra como argumento (now_ms).
 *
 * Por que nao basta olhar a distancia: sem nenhum alvo no alcance o HC-SR04 devolve "sem eco"
 * (-1), exatamente como um sensor desligado, e a maquina parece "livre" nos dois casos. A
 * diferenca esta no pino ECHO: um sensor vivo SEMPRE sobe o ECHO depois do disparo, mesmo sem
 * alvo (o pulso fica alto por ~38 ms); um sensor ausente nunca o sobe. O driver diz, a cada
 * medida, se viu essa subida (pulse_seen); aqui so se conta ha quanto tempo ela nao aparece.
 *
 *  - ausente: nenhum pulso visto por MAIS de SENSOR_ABSENT_MS (30 s), contados desde a ultima
 *    vez que houve pulso ou desde o init;
 *  - volta sozinho: um pulso depois de ausente (fio religado) zera a contagem. */
#include <stdbool.h>
#include <stdint.h>

#define SENSOR_ABSENT_MS 30000u

typedef struct
{
    uint32_t last_pulse_ms; /* ultimo pulso visto, ou o instante do init */
} sensor_health_t;

/* Comeca a contar a partir de now_ms (boot, ou quando o no volta a medir). */
void sensor_health_init(sensor_health_t *h, uint32_t now_ms);
/* Registra o resultado de uma medida: pulse_seen = o ECHO subiu depois do disparo. */
void sensor_health_note(sensor_health_t *h, uint32_t now_ms, bool pulse_seen);
bool sensor_health_absent(const sensor_health_t *h, uint32_t now_ms);

#endif
