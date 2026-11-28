#ifndef LED_H
#define LED_H
/* LED de estado do nó: decide a cor e o padrão de piscar. C puro: o tempo
 * entra como argumento (now_ms) e a saída é só uma cor; quem acende o LED de
 * verdade é o hal/rgb_led.
 *
 * Por que três modos: em uma academia um LED aceso lembra uma câmera, ofusca
 * e chama atenção. Por isso o LED fica apagado em operação normal e só se
 * mostra quando alguém precisa dele.
 *
 *  - LED_MODE_OFF: sempre apagado.
 *  - LED_MODE_SERVICE (padrão): nos primeiros 5 minutos depois de ligar (ou de
 *    o comando "led servico") mostra o estado completo, para quem instala o nó
 *    conferir que ele está vivo. Depois disso só aparecem os problemas
 *    (falha, sem número, coletor perdido), em lampejos curtos a cada 3 s.
 *  - LED_MODE_DEMO: mostra o estado o tempo todo (para a apresentação).
 *
 * Cores e padrões (o padrão distingue os estados também para quem não separa
 * verde de vermelho):
 *   livre         verde, fixo
 *   ocupada       vermelho, pulso lento (1,5 s aceso, 0,5 s apagado)
 *   coletor       âmbar, piscando (0,25 s)
 *   perdido
 *   sem número    magenta, piscando (0,25 s)
 *   falha         vermelho, piscando rápido (0,1 s)
 *
 * O brilho é um percentual de 1 a 100 do máximo; o padrão é baixo. */
#include <stdbool.h>
#include <stdint.h>

/* Duração da janela em que o modo de serviço mostra o estado completo. */
#define LED_SERVICE_WINDOW_MS 300000u
/* Brilho padrão, em percentual do máximo. */
#define LED_LEVEL_DEFAULT_PCT 8u

typedef enum
{
    LED_MODE_OFF = 0,
    LED_MODE_SERVICE = 1,
    LED_MODE_DEMO = 2
} led_mode_t;

typedef enum
{
    LED_STATUS_FREE = 0,
    LED_STATUS_BUSY = 1,
    LED_STATUS_LINK_LOST = 2, /* sensor que não ouve o coletor */
    LED_STATUS_NO_ID = 3,     /* nó sem número gravado */
    LED_STATUS_FAULT = 4,     /* rádio ou sensor não iniciou */
    LED_STATUS_COUNT = 5      /* quantidade de estados; não é um estado */
} led_status_t;

typedef struct
{
    uint8_t red;
    uint8_t green;
    uint8_t blue;
} led_rgb_t;

typedef struct
{
    led_mode_t mode;
    uint8_t level_pct;
    uint32_t window_start_ms; /* quando a janela de serviço abriu */
} led_t;

/* Modo e brilho vêm da flash. Modo desconhecido vira serviço; brilho fora de
 * 1..100 (inclusive 0, que é "nada gravado") vira o padrão. A janela de
 * serviço abre agora. */
void led_init(led_t *led, led_mode_t mode, uint8_t level_pct, uint32_t now_ms);

/* Troca o modo. Escolher serviço sempre reabre a janela, inclusive quando já
 * estava em serviço: é o que o comando "led servico" faz. */
void led_set_mode(led_t *led, led_mode_t mode, uint32_t now_ms);

/* Brilho de 1 a 100; valores fora disso são limitados (nunca apaga, nunca
 * passa do máximo). */
void led_set_level(led_t *led, uint8_t level_pct);

/* Escolhe o estado mostrado. Prioridade, da maior para a menor: falha, sem
 * número, coletor perdido, ocupada, livre. */
led_status_t led_pick_status(bool has_id, bool faulty, bool link_ok, bool busy);

/* A janela de serviço ainda está aberta? Funciona mesmo que o contador de
 * milissegundos de 32 bits dê a volta (a cada ~49 dias). */
bool led_service_window_open(const led_t *led, uint32_t now_ms);

/* Cor que o LED deve mostrar agora (preto = apagado), já com o brilho. */
led_rgb_t led_color(const led_t *led, led_status_t status, uint32_t now_ms);

#endif
