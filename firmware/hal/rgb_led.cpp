#include <Arduino.h>
#include "rgb_led.h"

static uint8_t s_pin = 0;

void rgb_led_init(uint8_t pin)
{
    s_pin = pin;
    rgb_led_write(0, 0, 0);
}

void rgb_led_write(uint8_t red, uint8_t green, uint8_t blue)
{
    rgbLedWrite(s_pin, red, green, blue);
}
