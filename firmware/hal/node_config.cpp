#include <Arduino.h>
#include <Preferences.h>
#include "node_config.h"

static const char *NAMESPACE = "no";
static const char *KEY_ID = "id";
static const char *KEY_MODE = "modo";
static const char *KEY_LED_MODE = "led_modo";
static const char *KEY_LED_LEVEL = "led_brilho";

uint8_t node_cfg_id()
{
    Preferences prefs;
    uint8_t id;

    prefs.begin(NAMESPACE, true);
    id = prefs.getUChar(KEY_ID, 0);
    prefs.end();
    return id;
}

role_mode_t node_cfg_mode()
{
    Preferences prefs;
    uint8_t mode;

    prefs.begin(NAMESPACE, true);
    mode = prefs.getUChar(KEY_MODE, (uint8_t)ROLE_MODE_AUTO);
    prefs.end();
    /* Valor estranho na flash: volta ao automático em vez de adivinhar. */
    if (mode > (uint8_t)ROLE_MODE_SENSOR)
    {
        return ROLE_MODE_AUTO;
    }
    return (role_mode_t)mode;
}

led_mode_t node_cfg_led_mode()
{
    Preferences prefs;
    uint8_t mode;

    prefs.begin(NAMESPACE, true);
    mode = prefs.getUChar(KEY_LED_MODE, (uint8_t)LED_MODE_SERVICE);
    prefs.end();
    /* Valor estranho na flash: volta ao modo de serviço em vez de adivinhar. */
    if (mode > (uint8_t)LED_MODE_DEMO)
    {
        return LED_MODE_SERVICE;
    }
    return (led_mode_t)mode;
}

uint8_t node_cfg_led_level()
{
    Preferences prefs;
    uint8_t level;

    prefs.begin(NAMESPACE, true);
    level = prefs.getUChar(KEY_LED_LEVEL, 0);
    prefs.end();
    return level;
}

void node_cfg_save_id(uint8_t id)
{
    Preferences prefs;

    prefs.begin(NAMESPACE, false);
    prefs.putUChar(KEY_ID, id);
    prefs.end();
}

void node_cfg_save_mode(role_mode_t mode)
{
    Preferences prefs;

    prefs.begin(NAMESPACE, false);
    prefs.putUChar(KEY_MODE, (uint8_t)mode);
    prefs.end();
}

void node_cfg_save_led_mode(led_mode_t mode)
{
    Preferences prefs;

    prefs.begin(NAMESPACE, false);
    /* Cast: led_mode_t tem só três valores (0 a 2), que cabem em uint8_t. */
    prefs.putUChar(KEY_LED_MODE, (uint8_t)mode);
    prefs.end();
}

void node_cfg_save_led_level(uint8_t level_pct)
{
    Preferences prefs;

    prefs.begin(NAMESPACE, false);
    prefs.putUChar(KEY_LED_LEVEL, level_pct);
    prefs.end();
}

void node_cfg_clear()
{
    Preferences prefs;

    prefs.begin(NAMESPACE, false);
    prefs.clear();
    prefs.end();
}
