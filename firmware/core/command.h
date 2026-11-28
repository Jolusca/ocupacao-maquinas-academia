#ifndef COMMAND_H
#define COMMAND_H
/* Comandos de configuracao que o no aceita pela serial (uma linha por comando):
 *   id <1..99>                         numero do no (N01, N02, ...); fica gravado na flash
 *   papel auto | coletor | sensor      papel do no; fica gravado na flash
 *   led off | servico | demo           LED de estado: apagado, so em servico (padrao) ou sempre;
 *                                      "led servico" reabre a janela de 5 minutos; fica gravado
 *   led brilho <1..100>                brilho do LED em percentual; fica gravado
 *   info                               mostra a configuracao atual
 *   limpar                             apaga o que foi gravado (volta ao padrao)
 * So minusculas, para haver um jeito so de escrever. C puro. */
#include "led.h"
#include "link.h"
#include <stdint.h>

#define CMD_OK          0
#define CMD_ERR_EMPTY  -1 /* linha vazia: ignorar em silencio */
#define CMD_ERR_UNKNOWN -2 /* nao e um comando conhecido */
#define CMD_ERR_ARG    -3 /* comando conhecido, argumento faltando ou invalido */

typedef enum { CMD_NONE = 0, CMD_ID, CMD_ROLE, CMD_INFO, CMD_CLEAR, CMD_LED_MODE, CMD_LED_LEVEL } cmd_kind_t;

typedef struct {
    cmd_kind_t  kind;
    uint8_t     id;   /* CMD_ID */
    role_mode_t mode; /* CMD_ROLE */
    led_mode_t  led_mode;  /* CMD_LED_MODE */
    uint8_t     led_level; /* CMD_LED_LEVEL: 1..100 */
} cmd_t;

/* Le uma linha (aceita '\n' ou "\r\n" no fim e espacos sobrando). Devolve CMD_OK e preenche
 * `out`, ou um CMD_ERR_* e nao altera `out`. */
int cmd_parse(const char *line, cmd_t *out);

#endif
