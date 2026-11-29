/* Programa principal do nó (ESP32-C6). Compile com tools/build.sh, que monta a
 * pasta plana do sketch.
 *
 * Todos os nós rodam este mesmo programa e todos medem uma máquina:
 *   mede -> filtra -> decide -> entrega o quadro
 *
 * O que muda é como o quadro é entregue, e isso depende do papel:
 *   coletor (o nó com o notebook na USB): escreve na serial, uma linha por
 *       quadro, os seus e os que recebe por ESP-NOW; avisa por rádio, a cada
 *       5 s, que é o coletor
 *   sensor (os demais): manda o quadro por ESP-NOW ao coletor que anunciou. Se
 *       o coletor some ou outro nó assume, acompanha sozinho.
 *
 * O papel sai da USB (automático) ou de um comando; o número do nó fica na
 * flash. Veja core/link.h e core/command.h. A lógica de decisão (core/) é C
 * puro; este arquivo só liga as peças. */
#include <Arduino.h>
#include <esp_mac.h>
#include <esp_system.h>
#include <inttypes.h>
#include <string.h>

extern "C"
{
#include "command.h"
#include "frame.h"
#include "led.h"
#include "link.h"
#include "occupancy.h"
#include "scheduler.h"
#include "sensor_health.h"
}
#include "dist_fake.h"
#include "hcsr04.h"
#include "node_config.h"
#include "radio.h"
#include "rgb_led.h"
#include "serial_out.h"
#include "config.h"

/* "N99,1,65535" tem 11 caracteres; 32 dá margem e cabe em um item de fila
 * pequeno. */
static const size_t RX_TEXT_LEN = 32;
/* Itens esperando na fila de recepção: chegam poucos por minuto, então 16 é
 * folga. */
static const int RX_QUEUE_LEN = 16;
/* De quanto em quanto tempo olhar a USB para decidir o papel. */
static const uint32_t ROLE_POLL_MS = 200;
/* Tamanho máximo de uma linha de comando; o que passar disso é descartado. */
/* De quanto em quanto tempo atualizar o LED de estado. O padrão mais rápido
 * pisca a cada 100 ms, então 50 ms basta para ele sair certo. */
static const uint32_t LED_POLL_MS = 50;
/* Ajuda dos comandos da serial, repetida quando algo não é entendido. */
static const char CMD_USAGE[] = "id N | papel auto|coletor|sensor | "
                                "led off|servico|demo | led brilho N | "
                                "info | limpar";

typedef struct
{
    char text[RX_TEXT_LEN];
    uint8_t mac[6];
    int8_t rssi;
} rx_item_t;

static occ_t s_occ;
static filter_t s_filter;
static tx_sched_t s_sched;
static role_state_t s_role;
static sink_link_t s_link;
static bool s_peer_set = false; /* o rádio está mandando ao coletor? */
static bool s_beacon_sent = false;
static uint32_t s_last_beacon_ms = 0;
static uint32_t s_last_role_ms = 0;
static uint32_t s_last_warn_ms = 0;
static uint8_t s_node_id = 0; /* 0 = ainda sem número */
static QueueHandle_t s_rx_queue = nullptr;
static uint32_t s_last_sample_ms = 0;
static uint32_t s_last_log_ms = 0;
static int16_t s_dist_cm = -1;
static int16_t s_filtered_cm = -1;
static cmd_line_t s_cmd_line;
static led_t s_led;
static led_rgb_t s_led_last = { 0, 0, 0 }; /* última cor enviada ao LED */
static uint32_t s_last_led_ms = 0;
static bool s_hw_fault = false; /* o rádio ou o sensor não iniciou */
static const char *s_reset_reason = "?"; /* por que o chip reiniciou da última vez */
static uint32_t s_last_echo_ms = 0;      /* millis() da última leitura com eco */
static bool s_echo_seen = false;         /* já houve alguma leitura com eco? */
static sensor_health_t s_sensor;         /* o sensor sobe o ECHO? (core/sensor_health) */
static bool s_sensor_absent = false;     /* sensor sem pulso por mais de 30 s */
static bool s_pulse_seen = true;         /* a última medida viu o ECHO subir? */

/* Versão gravada: tools/build.sh passa -DFW_GIT_RAW=<commit>[-dirty] (sem aspas, para não
 * depender de como o arduino-cli trata aspas) e aqui vira texto. Sem ela (compilação à mão)
 * o nó diz que a versão é desconhecida em vez de inventar uma. */
#ifdef FW_GIT_RAW
#define FW_STR_(x) #x
#define FW_STR(x) FW_STR_(x)
#define FW_GIT FW_STR(FW_GIT_RAW)
#else
#define FW_GIT "desconhecida"
#endif

static const char *reset_reason_name(esp_reset_reason_t reason)
{
    switch (reason)
    {
    case ESP_RST_POWERON:
        return "POWERON";
    case ESP_RST_EXT:
        return "EXT";
    case ESP_RST_SW:
        return "SW";
    case ESP_RST_PANIC:
        return "PANIC";
    case ESP_RST_INT_WDT:
        return "INT_WDT";
    case ESP_RST_TASK_WDT:
        return "TASK_WDT";
    case ESP_RST_WDT:
        return "WDT";
    case ESP_RST_DEEPSLEEP:
        return "DEEPSLEEP";
    case ESP_RST_BROWNOUT:
        return "BROWNOUT";
    case ESP_RST_USB:
        return "USB";
    default:
        return "OUTRO";
    }
}

/* Relógio da lógica e do roteiro; CFG_TIME_SCALE > 1 acelera para
 * demonstrações. */
static uint32_t clock_ms()
{
    return millis() * CFG_TIME_SCALE;
}

static bool is_sink()
{
    return s_role.role == ROLE_SINK;
}

/* Há um computador do outro lado da USB? Um carregador não conta. */
static bool usb_host_present()
{
    return HWCDC::isPlugged();
}

static const char *role_name(role_t role)
{
    return (role == ROLE_SINK) ? "coletor" : "sensor";
}

static const char *mode_name(role_mode_t mode)
{
    if (mode == ROLE_MODE_SINK)
    {
        return "coletor";
    }
    if (mode == ROLE_MODE_SENSOR)
    {
        return "sensor";
    }
    return "auto";
}

static const char *led_mode_name(led_mode_t mode)
{
    if (mode == LED_MODE_OFF)
    {
        return "off";
    }
    if (mode == LED_MODE_DEMO)
    {
        return "demo";
    }
    return "servico";
}

/* Roda na tarefa do Wi-Fi: só copia o que chegou para a fila. A decodificação e
 * a escrita na serial acontecem no laço principal (drain_rx), para a tarefa do
 * Wi-Fi nunca esperar pela USB. */
static void on_rx(const uint8_t *mac, const char *payload, int len, int rssi)
{
    rx_item_t item;
    size_t copy_len;

    if (s_rx_queue == nullptr)
    {
        return;
    }
    /* Cast: len é positivo (o rádio só entrega itens com tamanho > 0). */
    copy_len = ((size_t)len < (sizeof(item.text) - 1))
                   ? (size_t)len
                   : (sizeof(item.text) - 1);
    memcpy(item.text, payload, copy_len);
    item.text[copy_len] = '\0';
    memcpy(item.mac, mac, 6);
    /* Cast: o RSSI do ESP-NOW vai de -128 a 0 dBm, cabe em int8_t. */
    item.rssi = (int8_t)rssi;
    /* Fila cheia: descarta; o sinal de vida repete o estado. */
    xQueueSend(s_rx_queue, &item, 0);
}

/* Aviso de coletor recebido por um sensor: aprende (ou troca) o coletor. */
static void on_beacon(const uint8_t mac[6])
{
    if (sink_on_beacon(&s_link, mac, millis()))
    {
        if (radio_set_peer(mac))
        {
            s_peer_set = true;
        }
        log_line("coletor %02X:%02X:%02X:%02X:%02X:%02X", mac[0], mac[1],
                 mac[2], mac[3], mac[4], mac[5]);
    }
}

/* Trata o que chegou por rádio. Coletor: valida cada quadro e o repassa à
 * serial. Sensor: só os avisos do coletor interessam. */
static void drain_rx()
{
    rx_item_t item;
    frame_t frame;
    int result;

    while (xQueueReceive(s_rx_queue, &item, 0) == pdTRUE)
    {
        if (strcmp(item.text, LINK_BEACON_TEXT) == 0)
        {
            if (!is_sink())
            {
                on_beacon(item.mac);
            }
            continue;
        }
        if (!is_sink())
        {
            continue; /* quadro de outro sensor (broadcast): não é comigo */
        }
        result = frame_decode(item.text, &frame);
        if (result == FRAME_OK)
        {
            serial_emit_frame(&frame);
            log_line("rx N%02u rssi=%d", frame.node, item.rssi);
        }
        else
        {
            log_line("quadro invalido (%d): %s", result, item.text);
        }
    }
}

/* Entrega um quadro: o coletor escreve na serial; o sensor envia por rádio. */
static void send_frame(const frame_t &frame)
{
    char text[FRAME_MAX_LEN];
    bool known;
    bool ok;

    if (is_sink())
    {
        serial_emit_frame(&frame);
        return;
    }
    if (frame_encode(&frame, text, sizeof(text)) <= 0)
    {
        log_line("erro ao codificar quadro");
        return;
    }

    known = sink_known(&s_link, millis());
    if (!known && s_peer_set)
    {
        /* O coletor sumiu: volta ao broadcast até ouvir um aviso. */
        radio_clear_peer();
        s_peer_set = false;
        log_line("coletor perdido: quadros por broadcast");
    }
    ok = radio_send(text);
    if (known)
    {
        sink_on_delivery(&s_link, ok);
        if (!ok)
        {
            /* Sem confirmação: reenvia por broadcast, para o quadro chegar
             * mesmo que o coletor tenha mudado e ainda não tenha se anunciado.
             * Se o envio direto tinha chegado e só o ACK se perdeu, o
             * servidor descarta o repetido pelo seq. */
            radio_broadcast(text);
            log_line("sem confirmacao do coletor (reenviado por broadcast): "
                     "%s",
                     text);
        }
    }
}

/* Passa a ser coletor ou deixa de ser: arruma o que depende do papel. */
static void on_role_changed()
{
    log_line("papel: %s", role_name(s_role.role));
    sink_init(&s_link);
    radio_clear_peer();
    s_peer_set = false;
    s_beacon_sent = false;
}

static void poll_role()
{
    role_t before = s_role.role;

    role_update(&s_role, millis(), usb_host_present());
    if (s_role.role != before)
    {
        on_role_changed();
    }
}

/* Coletor: avisa por rádio, a cada 5 s, que é o coletor. */
static void send_beacon()
{
    uint32_t real = millis();

    if (!is_sink() ||
        !link_beacon_due(s_beacon_sent, s_last_beacon_ms, real))
    {
        return;
    }
    radio_broadcast(LINK_BEACON_TEXT);
    s_beacon_sent = true;
    s_last_beacon_ms = real;
}

/* Número do nó: o gravado na flash; senão o da tabela pelo MAC; senão 0. */
static uint8_t default_id(const uint8_t mac[6])
{
    size_t i;

    for (i = 0; i < (sizeof(CFG_IDS_PADRAO) / sizeof(CFG_IDS_PADRAO[0])); i++)
    {
        if (memcmp(mac, CFG_IDS_PADRAO[i].mac, 6) == 0)
        {
            return CFG_IDS_PADRAO[i].id;
        }
    }
    return 0;
}

static uint8_t load_id(const uint8_t mac[6])
{
    uint8_t id = node_cfg_id();

    return (id != 0) ? id : default_id(mac);
}

/* Estado do sensor para o `info`: simulado (sem HC-SR04), AUSENTE (sem pulso no ECHO por mais de
 * 30 s) ou ok. */
static const char *sensor_text()
{
    if (!CFG_USE_SENSOR)
    {
        return "simulado";
    }
    return s_sensor_absent ? "AUSENTE" : "ok";
}

static void print_info()
{
    uint8_t mac[6];
    char sink_text[20];
    const uint8_t *sink;

    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    /* Qual coletor este nó usa: ele mesmo, o que aprendeu pelos avisos, ou
     * nenhum (os quadros vão por broadcast). */
    if (is_sink())
    {
        snprintf(sink_text, sizeof(sink_text), "eu");
    }
    else if (sink_known(&s_link, millis()))
    {
        sink = sink_mac(&s_link);
        snprintf(sink_text, sizeof(sink_text), "%02X:%02X:%02X:%02X:%02X:%02X",
                 sink[0], sink[1], sink[2], sink[3], sink[4], sink[5]);
    }
    else
    {
        snprintf(sink_text, sizeof(sink_text), "nenhum");
    }
    log_reply("config id=%u gravado=%u modo=%s papel=%s usb=%d coletor=%s "
             "mac=%02X:%02X:%02X:%02X:%02X:%02X",
             s_node_id, node_cfg_id(), mode_name(s_role.mode),
             role_name(s_role.role), usb_host_present() ? 1 : 0, sink_text,
             mac[0], mac[1], mac[2], mac[3], mac[4], mac[5]);
    log_reply("led modo=%s brilho=%u%% janela=%s", led_mode_name(s_led.mode),
             s_led.level_pct,
             led_service_window_open(&s_led, millis()) ? "aberta" : "fechada");
    /* up: segundos desde o boot (volta a 0 se o chip reiniciou); reset: por que reiniciou;
     * eco: há quantos segundos o sensor teve a última leitura com eco ("nunca" desde o boot:
     * fio do ECHO solto ou nada na frente). */
    if (s_echo_seen)
    {
        log_reply("fw=%s reset=%s up=%" PRIu32 " eco=ha %" PRIu32 " s sensor=%s",
                  FW_GIT, s_reset_reason, millis() / 1000u,
                  (millis() - s_last_echo_ms) / 1000u, sensor_text());
    }
    else
    {
        log_reply("fw=%s reset=%s up=%" PRIu32 " eco=nunca sensor=%s", FW_GIT,
                  s_reset_reason, millis() / 1000u, sensor_text());
    }
}

static void run_command(const cmd_t &cmd)
{
    uint8_t mac[6];
    role_t before = s_role.role;

    switch (cmd.kind)
    {
    case CMD_ID:
        node_cfg_save_id(cmd.id);
        s_node_id = cmd.id;
        log_reply("ok id=%u gravado", s_node_id);
        break;
    case CMD_ROLE:
        node_cfg_save_mode(cmd.mode);
        role_set_mode(&s_role, cmd.mode, usb_host_present());
        log_reply("ok modo=%s gravado", mode_name(cmd.mode));
        if (s_role.role != before)
        {
            on_role_changed();
        }
        break;
    case CMD_CLEAR:
        node_cfg_clear();
        esp_read_mac(mac, ESP_MAC_WIFI_STA);
        s_node_id = default_id(mac);
        role_set_mode(&s_role, ROLE_MODE_AUTO, usb_host_present());
        led_init(&s_led, node_cfg_led_mode(), node_cfg_led_level(), millis());
        log_reply("ok flash limpa; id=%u modo=auto led=servico", s_node_id);
        break;
    case CMD_LED_MODE:
        node_cfg_save_led_mode(cmd.led_mode);
        led_set_mode(&s_led, cmd.led_mode, millis());
        log_reply("ok led=%s gravado", led_mode_name(cmd.led_mode));
        break;
    case CMD_LED_LEVEL:
        node_cfg_save_led_level(cmd.led_level);
        led_set_level(&s_led, cmd.led_level);
        log_reply("ok led brilho=%u%% gravado", s_led.level_pct);
        break;
    case CMD_INFO:
        print_info();
        break;
    default:
        break;
    }
}

/* Lê a serial e executa um comando por linha. Linhas que não são comando
 * (ou ruído) só geram um aviso. */
static void poll_commands()
{
    cmd_t cmd;
    int result;
    int c;
    cmd_line_status_t status;
    uint8_t budget;

    /* No máximo 255 bytes por volta, para um fluxo sem fim na USB não segurar o laço
     * (o watchdog do laço e o sinal de vida dependem de ele voltar sempre). */
    for (budget = 255u; (budget > 0u) && (Serial.available() > 0); budget--)
    {
        c = Serial.read();
        if (c < 0)
        {
            return;
        }
        status = cmd_line_feed(&s_cmd_line, (char)c); /* cast: c é 0..255 */
        if (status == CMD_LINE_TOO_LONG)
        {
            log_reply("linha de comando longa demais descartada; use: %s", CMD_USAGE);
        }
        else if (status == CMD_LINE_READY)
        {
            result = cmd_parse(s_cmd_line.buf, &cmd);
            if (result == CMD_OK)
            {
                run_command(cmd);
            }
            else if (result == CMD_ERR_ARG)
            {
                log_reply("comando com argumento invalido; use: %s", CMD_USAGE);
            }
            else if (result == CMD_ERR_UNKNOWN)
            {
                log_reply("comando desconhecido; use: %s", CMD_USAGE);
            }
            else
            {
                /* CMD_ERR_EMPTY: linha vazia, ignorada em silêncio */
            }
        }
        else
        {
            /* CMD_LINE_PENDING: ainda faltam caracteres */
        }
    }
}

static void init_radio()
{
    s_rx_queue = xQueueCreate(RX_QUEUE_LEN, sizeof(rx_item_t));
    /* Registra antes de iniciar o rádio, para não perder o 1o item. */
    radio_set_rx_cb(on_rx);
    /* TODO: decidir se uma falha aqui deve parar o nó; hoje só avisa e o nó
     * segue sem rádio. */
    if (!radio_init(CFG_CHANNEL))
    {
        s_hw_fault = true;
        log_line("falha ao iniciar o ESP-NOW");
    }
}

static void init_sensor()
{
#if CFG_USE_SENSOR
    if (!hcsr04_init(CFG_PIN_TRIG, CFG_PIN_ECHO))
    {
        s_hw_fault = true;
        log_line("falha ao iniciar o HC-SR04");
    }
#endif
}

static void log_boot(const uint8_t mac[6])
{
    log_line("boot fw=%s reset=%s papel=%s modo=%s no=N%02u "
             "mac=%02X:%02X:%02X:%02X:%02X:%02X canal=%d fonte=%s escala=%u "
             "led=%s brilho=%u%%",
             FW_GIT, s_reset_reason, role_name(s_role.role),
             mode_name(s_role.mode), s_node_id, mac[0], mac[1], mac[2], mac[3],
             mac[4], mac[5], CFG_CHANNEL, CFG_USE_SENSOR ? "hcsr04" : "simulada",
             CFG_TIME_SCALE, led_mode_name(s_led.mode), s_led.level_pct);
}

/* Este nó mede uma máquina agora? Precisa de número; o coletor só mede se
 * CFG_SINK_MEASURES. */
static bool measures()
{
    if (s_node_id == 0)
    {
        return false;
    }
    return is_sink() ? (CFG_SINK_MEASURES != 0) : true;
}

/* Sensor desconectado: sem nenhum pulso no ECHO por mais de 30 s. Só vale enquanto este nó
 * mede; quando deixa de medir (sem número, coletor sem CFG_SINK_MEASURES) a contagem
 * recomeça, para um nó que volta a medir não acusar ausência por ter ficado parado. O aviso
 * sai no log nas duas mudanças e o LED mostra falha (vermelho piscando). */
static void update_sensor_health(uint32_t real)
{
    bool absent;

    if (!measures())
    {
        sensor_health_init(&s_sensor, real);
        absent = false;
    }
    else
    {
        absent = sensor_health_absent(&s_sensor, real);
    }
    if (absent != s_sensor_absent)
    {
        s_sensor_absent = absent;
        if (absent)
        {
            log_line("sensor AUSENTE: o ECHO nao sobe ha mais de %u s (fio solto?)",
                     SENSOR_ABSENT_MS / 1000u);
        }
        else
        {
            log_line("sensor voltou: o ECHO subiu de novo");
        }
    }
}

/* Atualiza o LED de estado: escolhe o estado, pede a cor ao core/led e só
 * escreve no LED quando a cor muda (cada escrita ocupa o periférico RMT). */
static void update_led()
{
    uint32_t real = millis();
    bool link_ok;
    led_status_t status;
    led_rgb_t color;

    if ((real - s_last_led_ms) < LED_POLL_MS)
    {
        return;
    }
    s_last_led_ms = real;
    /* O coletor está ligado ao computador, então não depende de aviso de
     * rádio; o sensor precisa ouvir o coletor. */
    link_ok = is_sink() || sink_known(&s_link, real);
    status = led_pick_status((s_node_id != 0), (s_hw_fault || s_sensor_absent), link_ok,
                             (occ_state(&s_occ) == OCC_BUSY));
    color = led_color(&s_led, status, real);
    if ((color.red != s_led_last.red) || (color.green != s_led_last.green) ||
        (color.blue != s_led_last.blue))
    {
        rgb_led_write(color.red, color.green, color.blue);
        s_led_last = color;
    }
}

void setup()
{
    uint8_t mac[6];
    occ_cfg_t cfg = OCC_CFG_DEFAULT;

    Serial.begin(115200);
    /* Nunca bloquear se ninguém estiver lendo a USB (nó sem computador, ou
     * servidor parado): descarta o log em vez de atrasar o laço. Sem isso o
     * sinal de vida do N02 saiu a cada 18 s em vez de 15 s. */
    Serial.setTxTimeoutMs(0);
    /* Não esperar a USB com "while (!Serial)": cada teste de !Serial sem
     * conexão esvazia o FIFO de envio da USB, e repetido durante o primeiro
     * contato com o computador deixou a serial muda depois de plugar o cabo
     * (3 de 3 plugues mudos em 28/11/2026; sem o laço, 3 de 3 falaram). O que
     * for impresso antes da conexão fica na fila do núcleo e sai ao abrir. */

    esp_read_mac(mac, ESP_MAC_WIFI_STA);
    s_reset_reason = reset_reason_name(esp_reset_reason());
    cmd_line_init(&s_cmd_line);
    s_node_id = load_id(mac);
    role_init(&s_role, node_cfg_mode(), usb_host_present());
    sink_init(&s_link);
    rgb_led_init(CFG_PIN_RGB_LED);
    led_init(&s_led, node_cfg_led_mode(), node_cfg_led_level(), millis());

    occ_init(&s_occ, &cfg);
    filter_init(&s_filter);
    sched_init(&s_sched);

    init_radio();
    init_sensor();
    sensor_health_init(&s_sensor, millis());
    log_boot(mac);
    if (s_node_id == 0)
    {
        log_line("sem numero de no: envie o comando 'id N'");
    }
    /* Watchdog do laço: o núcleo realimenta a cada volta do loop(). Um travamento do rádio,
     * do sensor ou da USB que impeça o laço de voltar por 5 s reinicia o chip (e o `info`
     * mostra reset=TASK_WDT), em vez de o nó ficar mudo até alguém mexer nele. O pior
     * bloqueio normal de uma volta é de cerca de 0,2 s. */
    enableLoopWDT();
}

void loop()
{
    /* Relógio da lógica (pode estar acelerado) e relógio real, que dita o
     * ritmo de leitura e de log. */
    uint32_t now = clock_ms();
    uint32_t real = millis();
    bool changed;
    frame_t frame;

    poll_commands();
    if ((real - s_last_role_ms) >= ROLE_POLL_MS)
    {
        s_last_role_ms = real;
        poll_role();
    }
    drain_rx();
    send_beacon();
    update_led();

    if (measures() && ((real - s_last_sample_ms) >= CFG_SAMPLE_MS))
    {
        s_last_sample_ms = real;
#if CFG_USE_SENSOR
        s_dist_cm = dist_hcsr04_read(now);
        s_pulse_seen = hcsr04_pulse_seen();
        sensor_health_note(&s_sensor, real, s_pulse_seen);
#else
        s_dist_cm = dist_fake_read(now);
        sensor_health_note(&s_sensor, real, true);
#endif
        if (s_dist_cm >= 0)
        {
            s_echo_seen = true;
            s_last_echo_ms = real;
        }
        s_filtered_cm = filter_median3(&s_filter, s_dist_cm);
        changed = occ_update(&s_occ, now, s_filtered_cm);
        if (changed)
        {
            log_line("estado mudou -> %s (dist=%d cm)",
                     (occ_state(&s_occ) == OCC_BUSY) ? "OCUPADA" : "LIVRE",
                     s_filtered_cm);
        }
        /* Envia quando o estado muda e a cada 15 s (sinal de vida). */
        if (sched_due(&s_sched, now, changed))
        {
            frame.node = s_node_id;
            /* Cast: occ_state_t só vale 0 ou 1, cabe em uint8_t. */
            frame.state = (uint8_t)occ_state(&s_occ);
            frame.seq = sched_next_seq(&s_sched, now);
            send_frame(frame);
        }
    }
    else if ((s_node_id == 0) && ((real - s_last_warn_ms) >= 2000u))
    {
        s_last_warn_ms = real;
        log_line("sem numero de no: envie o comando 'id N'");
    }

    update_sensor_health(real);

    if ((real - s_last_log_ms) >= CFG_LOG_MS)
    {
        s_last_log_ms = real;
        /* Cast: occ_state_t (0 ou 1) para o %d do log. */
        log_line("up=%" PRIu32 " dist=%d filt=%d estado=%d pulso=%d", real / 1000u,
                 s_dist_cm, s_filtered_cm, (int)occ_state(&s_occ),
                 s_pulse_seen ? 1 : 0);
    }
    delay(1);
}
