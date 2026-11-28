#ifndef NODE_CONFIG_H
#define NODE_CONFIG_H
/* Configuração do nó guardada na flash (NVS), que sobrevive a desligar e a
 * regravar o programa: o número do nó, o modo do papel e o modo e o brilho do
 * LED. Assim uma placa
 * reserva assume o lugar de outra por um comando na serial, sem editar o
 * código. */
#include <stdint.h>

#ifdef __cplusplus
extern "C"
{
#endif
#include "led.h"
#include "link.h"
#ifdef __cplusplus
}
#endif

/* Número do nó gravado, ou 0 se nada foi gravado. */
uint8_t node_cfg_id();
/* Modo do papel gravado (padrão: automático). */
role_mode_t node_cfg_mode();

/* Modo do LED gravado (padrão: serviço). */
led_mode_t node_cfg_led_mode();
/* Brilho do LED gravado em percentual, ou 0 se nada foi gravado (o core usa o
 * padrão). */
uint8_t node_cfg_led_level();

void node_cfg_save_id(uint8_t id);
void node_cfg_save_mode(role_mode_t mode);
void node_cfg_save_led_mode(led_mode_t mode);
void node_cfg_save_led_level(uint8_t level_pct);
/* Apaga tudo o que foi gravado: volta ao padrão. */
void node_cfg_clear();

#endif
