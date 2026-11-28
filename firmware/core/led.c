#include "led.h"

/* Aparência de cada estado com o LED em 100%: cor e padrão de piscar. Período
 * 0 significa aceso sem piscar. */
typedef struct
{
    led_rgb_t color;
    uint32_t period_ms;
    uint32_t on_ms;
} led_look_t;

static const led_look_t LED_LOOKS[LED_STATUS_COUNT] = {
    [LED_STATUS_FREE] = { { 0u, 255u, 0u }, 0u, 0u },
    [LED_STATUS_BUSY] = { { 255u, 0u, 0u }, 2000u, 1500u },
    [LED_STATUS_LINK_LOST] = { { 255u, 120u, 0u }, 500u, 250u },
    [LED_STATUS_NO_ID] = { { 255u, 0u, 255u }, 500u, 250u },
    [LED_STATUS_FAULT] = { { 255u, 0u, 0u }, 200u, 100u },
};

/* Fora da janela de serviço, um problema aparece só em um lampejo curto: o
 * bastante para quem passa olhar, sem virar luz de aviso permanente. */
#define LED_BLIP_PERIOD_MS 3000u
#define LED_BLIP_ON_MS     150u

#define LED_LEVEL_MIN_PCT 1u
#define LED_LEVEL_MAX_PCT 100u

static bool mode_is_valid(led_mode_t mode)
{
    return (mode == LED_MODE_OFF) || (mode == LED_MODE_SERVICE) ||
           (mode == LED_MODE_DEMO);
}

static bool status_is_problem(led_status_t status)
{
    return (status == LED_STATUS_LINK_LOST) || (status == LED_STATUS_NO_ID) ||
           (status == LED_STATUS_FAULT);
}

static bool pattern_is_on(uint32_t period_ms, uint32_t on_ms, uint32_t now_ms)
{
    if (period_ms == 0u)
    {
        return true;
    }
    return (now_ms % period_ms) < on_ms;
}

static uint8_t scale_level(uint8_t value, uint8_t level_pct)
{
    /* Cast: o produto cabe em uint32_t (no máximo 255 * 100) e o quociente por
     * 100 volta a caber em uint8_t. */
    return (uint8_t)(((uint32_t)value * level_pct) / LED_LEVEL_MAX_PCT);
}

void led_init(led_t *led, led_mode_t mode, uint8_t level_pct, uint32_t now_ms)
{
    led->mode = mode_is_valid(mode) ? mode : LED_MODE_SERVICE;
    if ((level_pct < LED_LEVEL_MIN_PCT) || (level_pct > LED_LEVEL_MAX_PCT))
    {
        led->level_pct = LED_LEVEL_DEFAULT_PCT;
    }
    else
    {
        led->level_pct = level_pct;
    }
    led->window_start_ms = now_ms;
}

void led_set_mode(led_t *led, led_mode_t mode, uint32_t now_ms)
{
    if (!mode_is_valid(mode))
    {
        return;
    }
    led->mode = mode;
    if (mode == LED_MODE_SERVICE)
    {
        led->window_start_ms = now_ms;
    }
}

void led_set_level(led_t *led, uint8_t level_pct)
{
    if (level_pct < LED_LEVEL_MIN_PCT)
    {
        level_pct = LED_LEVEL_MIN_PCT;
    }
    if (level_pct > LED_LEVEL_MAX_PCT)
    {
        level_pct = LED_LEVEL_MAX_PCT;
    }
    led->level_pct = level_pct;
}

led_status_t led_pick_status(bool has_id, bool faulty, bool link_ok, bool busy)
{
    if (faulty)
    {
        return LED_STATUS_FAULT;
    }
    if (!has_id)
    {
        return LED_STATUS_NO_ID;
    }
    if (!link_ok)
    {
        return LED_STATUS_LINK_LOST;
    }
    return busy ? LED_STATUS_BUSY : LED_STATUS_FREE;
}

bool led_service_window_open(const led_t *led, uint32_t now_ms)
{
    /* A subtração sem sinal dá o tempo decorrido certo mesmo depois de o
     * contador de 32 bits ter dado a volta. */
    return (now_ms - led->window_start_ms) < LED_SERVICE_WINDOW_MS;
}

led_rgb_t led_color(const led_t *led, led_status_t status, uint32_t now_ms)
{
    const led_rgb_t off = { 0u, 0u, 0u };
    const led_look_t *look;
    led_rgb_t out;
    bool lit;

    if ((led->mode == LED_MODE_OFF) || (status >= LED_STATUS_COUNT))
    {
        return off;
    }
    look = &LED_LOOKS[status];
    if ((led->mode == LED_MODE_DEMO) || led_service_window_open(led, now_ms))
    {
        lit = pattern_is_on(look->period_ms, look->on_ms, now_ms);
    }
    else if (status_is_problem(status))
    {
        lit = pattern_is_on(LED_BLIP_PERIOD_MS, LED_BLIP_ON_MS, now_ms);
    }
    else
    {
        lit = false;
    }
    if (!lit)
    {
        return off;
    }
    out.red = scale_level(look->color.red, led->level_pct);
    out.green = scale_level(look->color.green, led->level_pct);
    out.blue = scale_level(look->color.blue, led->level_pct);
    return out;
}
