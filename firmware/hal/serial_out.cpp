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

/* Quanto uma resposta de comando espera pela fila da USB (em ms, por linha). */
static const uint32_t REPLY_WAIT_MS = 100u;

/* Escreve a linha inteira de uma vez, ou nada. Com setTxTimeoutMs(0) uma
 * escrita que não cabe sai curta; duas escritas separadas (texto e '\n')
 * deixavam passar o texto sem a quebra de linha, e o quadro seguinte ficava
 * colado nele ("N02,1,17# up=..."), perdendo os dois. Aqui a linha vai num só
 * Serial.write, e só se couber.
 *
 * wait_ms > 0: se não couber, espera até esse tempo a fila da USB esvaziar
 * (delay(1) em laço) antes de desistir. Só para respostas de comando: quem
 * mandou o comando está lendo, então a fila esvazia; sem leitor (nó no power
 * bank) nunca se espera. */
static void write_line(const char *line, size_t len, int reserve,
                       uint32_t wait_ms)
{
    uint32_t waited_ms = 0;

    while ((Serial.availableForWrite() < (int)(len + (size_t)reserve)) &&
           (waited_ms < wait_ms))
    {
        delay(1);
        waited_ms++;
    }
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
        write_line(line, (size_t)len + 1u, 0, 0u);
    }
    else
    {
        log_line("erro ao codificar quadro node=%u state=%u seq=%u",
                 frame->node, frame->state, frame->seq);
    }
}

static void vlog(int reserve, uint32_t wait_ms, const char *fmt, va_list args)
{
    char line[LOG_BUF_LEN + 4];
    int len;

    line[0] = '#';
    line[1] = ' ';
    len = vsnprintf(&line[2], LOG_BUF_LEN, fmt, args);
    if (len < 0)
    {
        return;
    }
    if ((size_t)len >= LOG_BUF_LEN)
    {
        len = (int)LOG_BUF_LEN - 1; /* vsnprintf cortou o texto */
    }
    line[2 + len] = '\n';
    write_line(line, (size_t)len + 3u, reserve, wait_ms);
}

void log_line(const char *fmt, ...)
{
    va_list args;

    va_start(args, fmt);
    vlog(FRAME_RESERVE, 0u, fmt, args);
    va_end(args);
}

void log_reply(const char *fmt, ...)
{
    va_list args;

    va_start(args, fmt);
    vlog(0, REPLY_WAIT_MS, fmt, args);
    va_end(args);
}
