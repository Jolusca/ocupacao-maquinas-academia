#include "command.h"
#include <stddef.h>
#include <string.h>

#define CMD_MAX_WORDS 3

/* Separa a linha em palavras (copia em `buf`). Devolve quantas achou, ou -1 se
 * tem palavras demais ou a linha e longa demais. */
static int split_words(const char *line, char *buf, size_t buf_size,
                       const char **words)
{
    size_t n = 0;
    int count = 0;
    int in_word = 0;
    size_t i;

    for (i = 0; line[i] != '\0'; i++)
    {
        char c = line[i];
        if (c == ' ' || c == '\t' || c == '\r' || c == '\n')
        {
            if (in_word)
            {
                if (n + 1 >= buf_size)
                {
                    return -1;
                }
                buf[n++] = '\0';
                in_word = 0;
            }
            continue;
        }
        if (!in_word)
        {
            if (count >= CMD_MAX_WORDS + 1)
            {
                return -1;
            }
            words[count++] = &buf[n];
            in_word = 1;
        }
        if (n + 1 >= buf_size)
        {
            return -1;
        }
        buf[n++] = c;
    }
    if (in_word)
    {
        buf[n] = '\0';
    }
    return count;
}

/* Inteiro sem sinal de ate `max_len` digitos, entre `lo` e `hi`. true e
 * preenche *out, ou false. */
static int parse_range(const char *s, size_t max_len, unsigned lo, unsigned hi,
                       uint8_t *out)
{
    unsigned v = 0;
    size_t i;

    if (s[0] == '\0' || strlen(s) > max_len)
    {
        return 0;
    }
    for (i = 0; s[i] != '\0'; i++)
    {
        if (s[i] < '0' || s[i] > '9')
        {
            return 0;
        }
        v = v * 10u + (unsigned)(s[i] - '0');
    }
    if (v < lo || v > hi)
    {
        return 0;
    }
    *out = (uint8_t)v;
    return 1;
}

/* Inteiro de 1 a 99. true e preenche *out, ou false. */
static int parse_id(const char *s, uint8_t *out)
{
    return parse_range(s, 2, 1u, 99u, out);
}

/* Percentual de 1 a 100. true e preenche *out, ou false. */
static int parse_percent(const char *s, uint8_t *out)
{
    return parse_range(s, 3, 1u, 100u, out);
}

int cmd_parse(const char *line, cmd_t *out)
{
    char buf[64];
    const char *w[CMD_MAX_WORDS + 1];
    int n = split_words(line, buf, sizeof(buf), w);
    cmd_t c = { CMD_NONE, 0, ROLE_MODE_AUTO, LED_MODE_SERVICE, 0 };

    if (n < 0)
    {
        return CMD_ERR_UNKNOWN;
    }
    if (n == 0)
    {
        return CMD_ERR_EMPTY;
    }

    if (strcmp(w[0], "id") == 0)
    {
        if (n != 2 || !parse_id(w[1], &c.id))
        {
            return CMD_ERR_ARG;
        }
        c.kind = CMD_ID;
    }
    else if (strcmp(w[0], "papel") == 0)
    {
        if (n != 2)
        {
            return CMD_ERR_ARG;
        }
        if (strcmp(w[1], "auto") == 0)
        {
            c.mode = ROLE_MODE_AUTO;
        }
        else if (strcmp(w[1], "coletor") == 0)
        {
            c.mode = ROLE_MODE_SINK;
        }
        else if (strcmp(w[1], "sensor") == 0)
        {
            c.mode = ROLE_MODE_SENSOR;
        }
        else
        {
            return CMD_ERR_ARG;
        }
        c.kind = CMD_ROLE;
    }
    else if (strcmp(w[0], "led") == 0)
    {
        if (n == 2 && strcmp(w[1], "off") == 0)
        {
            c.led_mode = LED_MODE_OFF;
            c.kind = CMD_LED_MODE;
        }
        else if (n == 2 && strcmp(w[1], "servico") == 0)
        {
            c.led_mode = LED_MODE_SERVICE;
            c.kind = CMD_LED_MODE;
        }
        else if (n == 2 && strcmp(w[1], "demo") == 0)
        {
            c.led_mode = LED_MODE_DEMO;
            c.kind = CMD_LED_MODE;
        }
        else if (n == 3 && strcmp(w[1], "brilho") == 0 &&
                 parse_percent(w[2], &c.led_level))
        {
            c.kind = CMD_LED_LEVEL;
        }
        else
        {
            return CMD_ERR_ARG;
        }
    }
    else if (strcmp(w[0], "info") == 0)
    {
        if (n != 1)
        {
            return CMD_ERR_ARG;
        }
        c.kind = CMD_INFO;
    }
    else if (strcmp(w[0], "limpar") == 0)
    {
        if (n != 1)
        {
            return CMD_ERR_ARG;
        }
        c.kind = CMD_CLEAR;
    }
    else
    {
        return CMD_ERR_UNKNOWN;
    }
    *out = c;
    return CMD_OK;
}

void cmd_line_init(cmd_line_t *l)
{
    *l = (cmd_line_t){0};
}

cmd_line_status_t cmd_line_feed(cmd_line_t *l, char c)
{
    if (l->done) {
        // A chamada anterior fechou uma linha: esta comeca outra
        l->len = 0u;
        l->overflow = false;
        l->done = false;
    }
    if (c == '\r') {
        return CMD_LINE_PENDING;
    }
    if (c == '\n') {
        l->done = true;
        if (l->overflow) {
            return CMD_LINE_TOO_LONG;
        }
        l->buf[l->len] = '\0';
        return CMD_LINE_READY;
    }
    if (l->len < (CMD_LINE_LEN - 1u)) {
        l->buf[l->len] = c;
        ++l->len;
    } else {
        l->overflow = true;
    }
    return CMD_LINE_PENDING;
}
