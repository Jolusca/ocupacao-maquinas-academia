#include "../core/command.h"
#include "minitest.h"
#include <string.h>

int main(void)
{
    cmd_t c;

    TEST("id: define o numero do no");
    CHECK_INT(cmd_parse("id 3", &c), CMD_OK);
    CHECK_INT(c.kind, CMD_ID);
    CHECK_INT(c.id, 3);

    TEST("id: aceita 1 a 99 e recusa o resto");
    CHECK_INT(cmd_parse("id 1", &c), CMD_OK);
    CHECK_INT(cmd_parse("id 99", &c), CMD_OK);
    CHECK_INT(c.id, 99);
    CHECK_INT(cmd_parse("id 0", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("id 100", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("id -1", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("id abc", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("id", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("id 2 3", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("id 99999999999999999999", &c), CMD_ERR_ARG);

    TEST("papel: auto, coletor e sensor");
    CHECK_INT(cmd_parse("papel auto", &c), CMD_OK);
    CHECK_INT(c.kind, CMD_ROLE);
    CHECK_INT(c.mode, ROLE_MODE_AUTO);
    CHECK_INT(cmd_parse("papel coletor", &c), CMD_OK);
    CHECK_INT(c.mode, ROLE_MODE_SINK);
    CHECK_INT(cmd_parse("papel sensor", &c), CMD_OK);
    CHECK_INT(c.mode, ROLE_MODE_SENSOR);
    CHECK_INT(cmd_parse("papel gateway", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("papel", &c), CMD_ERR_ARG);

    TEST("led: off, servico e demo");
    CHECK_INT(cmd_parse("led off", &c), CMD_OK);
    CHECK_INT(c.kind, CMD_LED_MODE);
    CHECK_INT(c.led_mode, LED_MODE_OFF);
    CHECK_INT(cmd_parse("led servico", &c), CMD_OK);
    CHECK_INT(c.led_mode, LED_MODE_SERVICE);
    CHECK_INT(cmd_parse("led demo", &c), CMD_OK);
    CHECK_INT(c.led_mode, LED_MODE_DEMO);
    CHECK_INT(cmd_parse("led ligado", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("led", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("led off agora", &c), CMD_ERR_ARG);

    TEST("led brilho: de 1 a 100");
    CHECK_INT(cmd_parse("led brilho 20", &c), CMD_OK);
    CHECK_INT(c.kind, CMD_LED_LEVEL);
    CHECK_INT(c.led_level, 20);
    CHECK_INT(cmd_parse("led brilho 1", &c), CMD_OK);
    CHECK_INT(cmd_parse("led brilho 100", &c), CMD_OK);
    CHECK_INT(c.led_level, 100);
    CHECK_INT(cmd_parse("led brilho 0", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("led brilho 101", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("led brilho -5", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("led brilho abc", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("led brilho", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("led brilho 1000", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("led brilho 99999999999999999999", &c), CMD_ERR_ARG);
    CHECK_INT(cmd_parse("led intensidade 20", &c), CMD_ERR_ARG);

    TEST("led: so minusculas e comando que falha nao altera a estrutura");
    CHECK_INT(cmd_parse("LED off", &c), CMD_ERR_UNKNOWN);
    c.kind = CMD_INFO;
    c.led_level = 42;
    CHECK_INT(cmd_parse("led brilho 0", &c), CMD_ERR_ARG);
    CHECK_INT(c.kind, CMD_INFO);
    CHECK_INT(c.led_level, 42);

    TEST("info e limpar");
    CHECK_INT(cmd_parse("info", &c), CMD_OK);
    CHECK_INT(c.kind, CMD_INFO);
    CHECK_INT(cmd_parse("limpar", &c), CMD_OK);
    CHECK_INT(c.kind, CMD_CLEAR);
    CHECK_INT(cmd_parse("info agora", &c), CMD_ERR_ARG);

    TEST("espacos e fim de linha (\\r\\n) nao atrapalham");
    CHECK_INT(cmd_parse("  id   7  \r\n", &c), CMD_OK);
    CHECK_INT(c.id, 7);
    CHECK_INT(cmd_parse("papel   sensor\n", &c), CMD_OK);

    TEST("linha vazia e comando desconhecido");
    CHECK_INT(cmd_parse("", &c), CMD_ERR_EMPTY);
    CHECK_INT(cmd_parse("   \r\n", &c), CMD_ERR_EMPTY);
    CHECK_INT(cmd_parse("reiniciar", &c), CMD_ERR_UNKNOWN);
    CHECK_INT(cmd_parse("ID 3", &c), CMD_ERR_UNKNOWN); /* so minusculas: um jeito so */

    TEST("quadro do servidor nao e comando (linhas de quadro e log passam batido)");
    CHECK_INT(cmd_parse("N02,1,17", &c), CMD_ERR_UNKNOWN);
    CHECK_INT(cmd_parse("# log", &c), CMD_ERR_UNKNOWN);

    TEST("comando que falha nao altera a estrutura");
    c.kind = CMD_INFO; c.id = 42;
    CHECK_INT(cmd_parse("id 0", &c), CMD_ERR_ARG);
    CHECK_INT(c.kind, CMD_INFO);
    CHECK_INT(c.id, 42);

    TEST("montador de linha: devolve a linha quando chega o fim de linha");
    {
        cmd_line_t l;
        const char *text = "id 3\n";
        cmd_line_status_t st = CMD_LINE_PENDING;
        size_t i;

        cmd_line_init(&l);
        for (i = 0; text[i] != '\0'; i++)
        {
            st = cmd_line_feed(&l, text[i]);
            CHECK_INT(st, (text[i] == '\n') ? CMD_LINE_READY : CMD_LINE_PENDING);
        }
        CHECK(strcmp(l.buf, "id 3") == 0);
    }

    TEST("montador de linha: \r\n termina a linha e o \r nao entra no texto");
    {
        cmd_line_t l;
        const char *text = "papel sensor\r\n";
        cmd_line_status_t st = CMD_LINE_PENDING;
        size_t i;

        cmd_line_init(&l);
        for (i = 0; text[i] != '\0'; i++)
        {
            st = cmd_line_feed(&l, text[i]);
        }
        CHECK_INT(st, CMD_LINE_READY);
        CHECK(strcmp(l.buf, "papel sensor") == 0);
    }

    TEST("montador de linha: duas linhas seguidas sao independentes");
    {
        cmd_line_t l;

        cmd_line_init(&l);
        CHECK_INT(cmd_line_feed(&l, 'a'), CMD_LINE_PENDING);
        CHECK_INT(cmd_line_feed(&l, '\n'), CMD_LINE_READY);
        CHECK(strcmp(l.buf, "a") == 0);
        CHECK_INT(cmd_line_feed(&l, 'b'), CMD_LINE_PENDING);
        CHECK_INT(cmd_line_feed(&l, 'c'), CMD_LINE_PENDING);
        CHECK_INT(cmd_line_feed(&l, '\n'), CMD_LINE_READY);
        CHECK(strcmp(l.buf, "bc") == 0);
    }

    TEST("montador de linha: o maior tamanho que cabe (CMD_LINE_LEN - 1) ainda e aceito");
    {
        cmd_line_t l;
        size_t i;

        cmd_line_init(&l);
        for (i = 0; i < (CMD_LINE_LEN - 1); i++)
        {
            CHECK_INT(cmd_line_feed(&l, 'x'), CMD_LINE_PENDING);
        }
        CHECK_INT(cmd_line_feed(&l, '\n'), CMD_LINE_READY);
        CHECK_INT(strlen(l.buf), CMD_LINE_LEN - 1);
    }

    TEST("montador de linha: linha longa demais e descartada, nunca truncada e aceita");
    {
        cmd_line_t l;
        const char *text = "id 5";
        size_t i;

        cmd_line_init(&l);
        for (i = 0; text[i] != '\0'; i++)
        {
            (void)cmd_line_feed(&l, text[i]);
        }
        for (i = 0; i < CMD_LINE_LEN; i++)
        {
            CHECK_INT(cmd_line_feed(&l, ' '), CMD_LINE_PENDING);
        }
        CHECK_INT(cmd_line_feed(&l, 'x'), CMD_LINE_PENDING);
        CHECK_INT(cmd_line_feed(&l, '\n'), CMD_LINE_TOO_LONG);
        /* e a proxima linha nao herda nada do lixo */
        (void)cmd_line_feed(&l, 'i');
        (void)cmd_line_feed(&l, 'n');
        CHECK_INT(cmd_line_feed(&l, '\n'), CMD_LINE_READY);
        CHECK(strcmp(l.buf, "in") == 0);
    }

    TEST("montador de linha: um caractere a mais que o limite (CMD_LINE_LEN) ja descarta a linha");
    {
        cmd_line_t l;
        size_t i;

        cmd_line_init(&l);
        for (i = 0; i < CMD_LINE_LEN; i++)
        {
            (void)cmd_line_feed(&l, 'x');
        }
        CHECK_INT(cmd_line_feed(&l, '\n'), CMD_LINE_TOO_LONG);
    }

    TEST("montador de linha: linha vazia vira linha pronta e vazia");
    {
        cmd_line_t l;

        cmd_line_init(&l);
        CHECK_INT(cmd_line_feed(&l, '\n'), CMD_LINE_READY);
        CHECK(strcmp(l.buf, "") == 0);
    }

    TEST_RESULT();
}
