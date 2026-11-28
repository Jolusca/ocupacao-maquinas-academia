#ifndef RGB_LED_H
#define RGB_LED_H
/* LED RGB endereçável da placa (WS2812, um único fio de dados). Só a placa o
 * aciona; a decisão de cor e de quando acender é do core/led.
 *
 * Observações:
 *  - o pino de dados é um pino de boot do ESP32-C6 (GPIO8); acioná-lo depois
 *    do boot é seguro, e é como a própria placa foi desenhada;
 *  - o chip do LED consome uma corrente pequena mesmo apagado (cerca de 1 mA),
 *    então ele não zera o consumo de um nó a bateria. */
#include <stdint.h>

/* Guarda o pino do LED e o apaga. */
void rgb_led_init(uint8_t pin);

/* Acende com a cor dada (0 a 255 por canal); (0, 0, 0) apaga. */
void rgb_led_write(uint8_t red, uint8_t green, uint8_t blue);

#endif
