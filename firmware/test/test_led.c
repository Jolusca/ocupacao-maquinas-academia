#include "../core/led.h"
#include "minitest.h"

/* Cor completa (100%) de cada estado, como definida em core/led.c. */
#define FULL_PCT 100u

static bool is_black(led_rgb_t color)
{
    return (color.red == 0u) && (color.green == 0u) && (color.blue == 0u);
}

static led_rgb_t color_at(led_mode_t mode, led_status_t status, uint32_t now_ms)
{
    led_t led;

    led_init(&led, mode, FULL_PCT, 0u);
    return led_color(&led, status, now_ms);
}

int main(void)
{
    led_t led;
    led_rgb_t color;
    uint32_t idx;

    TEST("estado: falha vence tudo, depois sem numero, coletor perdido, "
         "ocupada");
    CHECK_INT(led_pick_status(true, false, true, false), LED_STATUS_FREE);
    CHECK_INT(led_pick_status(true, false, true, true), LED_STATUS_BUSY);
    CHECK_INT(led_pick_status(true, false, false, true), LED_STATUS_LINK_LOST);
    CHECK_INT(led_pick_status(false, false, false, true), LED_STATUS_NO_ID);
    CHECK_INT(led_pick_status(false, true, false, true), LED_STATUS_FAULT);
    CHECK_INT(led_pick_status(true, true, true, false), LED_STATUS_FAULT);

    TEST("desligado: preto em qualquer estado e a qualquer hora");
    for (idx = 0u; idx < (uint32_t)LED_STATUS_COUNT; idx++)
    {
        /* Cast: idx vai de 0 a LED_STATUS_COUNT - 1, valores do enum. */
        CHECK(is_black(color_at(LED_MODE_OFF, (led_status_t)idx, 0u)));
        CHECK(is_black(color_at(LED_MODE_OFF, (led_status_t)idx, 123456u)));
    }

    TEST("demonstracao: livre fica verde fixo");
    color = color_at(LED_MODE_DEMO, LED_STATUS_FREE, 0u);
    CHECK_INT(color.red, 0);
    CHECK_INT(color.green, 255);
    CHECK_INT(color.blue, 0);
    color = color_at(LED_MODE_DEMO, LED_STATUS_FREE, 987654u);
    CHECK_INT(color.green, 255);

    TEST("demonstracao: ocupada fica vermelha e pulsa devagar (3 s aceso, 1 s "
         "apagado)");
    color = color_at(LED_MODE_DEMO, LED_STATUS_BUSY, 0u);
    CHECK_INT(color.red, 255);
    CHECK_INT(color.green, 0);
    CHECK(!is_black(color_at(LED_MODE_DEMO, LED_STATUS_BUSY, 2999u)));
    CHECK(is_black(color_at(LED_MODE_DEMO, LED_STATUS_BUSY, 3000u)));
    CHECK(is_black(color_at(LED_MODE_DEMO, LED_STATUS_BUSY, 3999u)));
    CHECK(!is_black(color_at(LED_MODE_DEMO, LED_STATUS_BUSY, 4000u)));

    TEST("demonstracao: coletor perdido e ambar piscando; sem numero e "
         "magenta piscando");
    color = color_at(LED_MODE_DEMO, LED_STATUS_LINK_LOST, 0u);
    CHECK_INT(color.red, 255);
    CHECK_INT(color.green, 120);
    CHECK_INT(color.blue, 0);
    CHECK(is_black(color_at(LED_MODE_DEMO, LED_STATUS_LINK_LOST, 250u)));
    CHECK(!is_black(color_at(LED_MODE_DEMO, LED_STATUS_LINK_LOST, 500u)));
    color = color_at(LED_MODE_DEMO, LED_STATUS_NO_ID, 0u);
    CHECK_INT(color.red, 255);
    CHECK_INT(color.green, 0);
    CHECK_INT(color.blue, 255);
    CHECK(is_black(color_at(LED_MODE_DEMO, LED_STATUS_NO_ID, 250u)));

    TEST("demonstracao: falha pisca vermelho rapido (0,1 s) e se distingue "
         "de ocupada");
    CHECK(!is_black(color_at(LED_MODE_DEMO, LED_STATUS_FAULT, 99u)));
    CHECK(is_black(color_at(LED_MODE_DEMO, LED_STATUS_FAULT, 100u)));
    CHECK(!is_black(color_at(LED_MODE_DEMO, LED_STATUS_FAULT, 200u)));
    /* Em 1 s a ocupada ainda esta acesa; a falha ja piscou 5 vezes. */
    CHECK(!is_black(color_at(LED_MODE_DEMO, LED_STATUS_BUSY, 1000u)));
    CHECK(is_black(color_at(LED_MODE_DEMO, LED_STATUS_FAULT, 1000u + 100u)));

    TEST("brilho: escala a cor pelo nivel (255 * nivel / 100)");
    led_init(&led, LED_MODE_DEMO, 50u, 0u);
    color = led_color(&led, LED_STATUS_FREE, 0u);
    CHECK_INT(color.green, 127);
    led_init(&led, LED_MODE_DEMO, 8u, 0u);
    color = led_color(&led, LED_STATUS_FREE, 0u);
    CHECK_INT(color.green, 20);
    led_set_level(&led, 1u);
    color = led_color(&led, LED_STATUS_FREE, 0u);
    CHECK_INT(color.green, 2);
    CHECK(!is_black(color));

    TEST("brilho: nivel fora de 1..100 e limitado, nunca apaga nem passa de "
         "100");
    led_set_level(&led, 0u);
    CHECK_INT(led.level_pct, 1);
    led_set_level(&led, 200u);
    CHECK_INT(led.level_pct, 100);
    led_init(&led, LED_MODE_DEMO, 0u, 0u);
    CHECK_INT(led.level_pct, LED_LEVEL_DEFAULT_PCT);
    led_init(&led, LED_MODE_DEMO, 250u, 0u);
    CHECK_INT(led.level_pct, LED_LEVEL_DEFAULT_PCT);

    TEST("servico: janela aberta mostra o estado normalmente");
    led_init(&led, LED_MODE_SERVICE, FULL_PCT, 1000u);
    CHECK(led_service_window_open(&led, 1000u));
    CHECK_INT(led_color(&led, LED_STATUS_FREE, 1000u).green, 255);
    CHECK_INT(led_color(&led, LED_STATUS_FREE, 1000u + 299999u).green, 255);
    CHECK(!led_service_window_open(&led, 1000u + LED_SERVICE_WINDOW_MS));

    TEST("servico: fechada, livre e ocupada ficam apagadas");
    CHECK(is_black(
        led_color(&led, LED_STATUS_FREE, 1000u + LED_SERVICE_WINDOW_MS)));
    CHECK(is_black(
        led_color(&led, LED_STATUS_BUSY, 1000u + LED_SERVICE_WINDOW_MS)));

    TEST("servico: fechada, so os problemas aparecem, em lampejos curtos");
    led_init(&led, LED_MODE_SERVICE, FULL_PCT, 0u);
    /* 300000 e multiplo de 3000: o lampejo (150 ms) comeca na hora. */
    CHECK(!is_black(led_color(&led, LED_STATUS_LINK_LOST, 300000u)));
    CHECK(!is_black(led_color(&led, LED_STATUS_LINK_LOST, 300149u)));
    CHECK(is_black(led_color(&led, LED_STATUS_LINK_LOST, 300150u)));
    CHECK(is_black(led_color(&led, LED_STATUS_LINK_LOST, 302999u)));
    CHECK(!is_black(led_color(&led, LED_STATUS_LINK_LOST, 303000u)));
    CHECK(!is_black(led_color(&led, LED_STATUS_NO_ID, 300000u)));
    CHECK(!is_black(led_color(&led, LED_STATUS_FAULT, 300000u)));
    /* O lampejo mantem a cor do problema. */
    color = led_color(&led, LED_STATUS_FAULT, 300000u);
    CHECK_INT(color.red, 255);
    CHECK_INT(color.green, 0);

    TEST("servico: reabrir a janela (comando) volta a mostrar tudo");
    led_init(&led, LED_MODE_SERVICE, FULL_PCT, 0u);
    CHECK(is_black(led_color(&led, LED_STATUS_FREE, 600000u)));
    led_set_mode(&led, LED_MODE_SERVICE, 600000u);
    CHECK_INT(led_color(&led, LED_STATUS_FREE, 600000u).green, 255);
    CHECK_INT(led_color(&led, LED_STATUS_FREE, 600000u + 299999u).green, 255);
    CHECK(is_black(
        led_color(&led, LED_STATUS_FREE, 600000u + LED_SERVICE_WINDOW_MS)));

    TEST("servico: sair da demonstracao para o servico tambem reabre a "
         "janela");
    led_init(&led, LED_MODE_DEMO, FULL_PCT, 0u);
    led_set_mode(&led, LED_MODE_SERVICE, 900000u);
    CHECK(led_service_window_open(&led, 900001u));

    TEST("demonstracao e desligado ignoram a janela de servico");
    led_init(&led, LED_MODE_DEMO, FULL_PCT, 0u);
    CHECK_INT(led_color(&led, LED_STATUS_FREE, 5000000u).green, 255);
    led_set_mode(&led, LED_MODE_OFF, 0u);
    CHECK(is_black(led_color(&led, LED_STATUS_FAULT, 0u)));

    TEST("o relogio de 32 bits pode dar a volta sem fechar a janela antes da "
         "hora");
    /* A janela abre perto do fim da contagem: o inicio mais 5 minutos passa de
     * 2^32, mas o contador ainda nao passou. */
    led_init(&led, LED_MODE_SERVICE, FULL_PCT, 0xFFFFF000u);
    CHECK(led_service_window_open(&led, 0xFFFFF3E8u));
    /* Depois que o contador volta a zero, passaram 0x1000 + 0x100 ms. */
    CHECK(led_service_window_open(&led, 0x00000100u));
    CHECK(!led_service_window_open(&led, 0xFFFFF000u + LED_SERVICE_WINDOW_MS));
    CHECK(!led_service_window_open(&led, 0x00100000u));

    TEST("modo invalido vira servico (valor estranho vindo da flash)");
    led_init(&led, (led_mode_t)77, FULL_PCT, 0u);
    CHECK_INT(led.mode, LED_MODE_SERVICE);

    TEST("estado invalido nao acende nada");
    CHECK(is_black(color_at(LED_MODE_DEMO, LED_STATUS_COUNT, 0u)));

    TEST_RESULT();
}
