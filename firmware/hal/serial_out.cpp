#include <Arduino.h>
#include <stdarg.h>
#include <stdio.h>
#include "serial_out.h"

/* Tamanho do buffer de uma linha de log; o que passar disso é cortado por
 * vsnprintf. */
static const size_t LOG_BUF_LEN = 200;

/* Espaço da fila de envio da USB que o log deixa livre para os quadros: com a
 * fila quase cheia (computador parado ou lento) o log é descartado primeiro e o
 * quadro ainda cabe. */
static const int FRAME_RESERVE = 32;

/* Escreve a linha inteira de uma vez, ou nada. Com setTxTimeoutMs(0) uma
 * escrita que não cabe sai curta; duas escritas separadas (texto e '\n')
 * deixavam passar o texto sem a quebra de linha, e o quadro seguinte ficava
 * colado nele ("N02,1,17# up=..."), perdendo os dois. Aqui a linha vai num só
 * Serial.write, e só se couber. */
static void write_line(const char *line, size_t len, int reserve)
{
    if (Serial.availableForWrite() >= (int)(len + (size_t)reserve))
    {
        Serial.write((const uint8_t *)line, len);
    }
}

void serial_emit_frame(const frame_t *frame)
{
    char line[FRAME_MAX_LEN + 1];
    int len = frame_encode(frame, line, FRAME_MAX_LEN);

    if (len > 0)
    {
        line[len] = '\n';
        write_line(line, (size_t)len + 1u, 0);
    }
    else
    {
        log_line("erro ao codificar quadro node=%u state=%u seq=%u",
                 frame->node, frame->state, frame->seq);
    }
}

void log_line(const char *fmt, ...)
{
    char line[LOG_BUF_LEN + 4];
    va_list args;
    int len;

    line[0] = '#';
    line[1] = ' ';
    va_start(args, fmt);
    len = vsnprintf(&line[2], LOG_BUF_LEN, fmt, args);
    va_end(args);
    if (len < 0)
    {
        return;
    }
    if ((size_t)len >= LOG_BUF_LEN)
    {
        len = (int)LOG_BUF_LEN - 1; /* vsnprintf cortou o texto */
    }
    line[2 + len] = '\n';
    write_line(line, (size_t)len + 3u, FRAME_RESERVE);
}
