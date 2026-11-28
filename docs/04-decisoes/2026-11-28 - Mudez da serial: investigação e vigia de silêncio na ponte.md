---
Data: "2026-11-28"
Tipo: Decisão
Participantes: Marcos (pediu a solução); investigação e implementação com o Claude
---

# Decisão: vigia de silêncio na ponte para a "mudez" da serial USB

**Status:** **causa encontrada e corrigida no firmware** (atualização das 18:38); o vigia de silêncio na ponte fica como segunda defesa. Ainda **sem commit**.

## Causa e correção (atualização)
A mudez foi reproduzida na placa N02 (plugue → porta aberta na hora → 0 bytes; o LED obedecia aos comandos, então a entrada da USB funcionava e só a saída ficava muda). Teste por eliminação, 3 plugues por variante, com um observador que abre a porta assim que ela aparece:

| Variante gravada | Plugues que falaram |
|---|---|
| Programa mínimo (`Serial.begin` + 1 linha/s) | 3 de 3 |
| Firmware completo (como estava) | 0 de 3 (mudo em todos) |
| G1: sem `setTxTimeoutMs(0)` e sem `while (!Serial)` | 3 de 3 |
| G2: só `setTxTimeoutMs(0)` | 3 de 3 |
| G3: só `while (!Serial)` com espera de 1,5 s | 0 de 3 (mudo em todos) |
| **Correção final: firmware completo sem o `while (!Serial)`** | **3 de 3** |

**Causa:** o laço `while ((!Serial) && (millis() - start_ms) < 1500) delay(10)` do `setup`. Pelo código do núcleo (HWCDC.cpp 3.3.11), cada `!Serial` sem conexão chama `usb_serial_jtag_ll_txfifo_flush()`; a explicação de que isso atrapalha o primeiro contato com o computador é leitura do código, não foi medida. O resultado dos plugues é o que está provado. **Correção:** removido o laço (e a constante `USB_WAIT_MS`) de `app/app.ino`; o que for impresso antes da conexão fica na fila do núcleo.

Observação: o vigia já tinha recuperado a N02 sozinho no primeiro replug (silêncio de 8 s → reinício → quadros).

---
*Texto original da investigação (antes de achar a causa):*

A causa da mudez **não foi reproduzida nem provada**; a solução cobre o efeito, qualquer que seja a causa.

## O problema
Depois de plugar a placa, a serial às vezes não responde (o `info` não teve resposta em 28/11; antes já havia sido observado, com o reset por software como contorno). Para a ponte, isso significa: nenhum quadro chega, todos os nós ficam "offline" depois de 60 s e **ninguém percebe nem recupera**.

## O que foi investigado
Lido o código do núcleo (Arduino-ESP32 3.3.11, `HWCDC.cpp`) e testado na placa N01:

| Hipótese | Resultado |
|---|---|
| A placa só fala quando o computador **lê** a porta; sem leitor, a saída fica numa fila de 256 bytes | **Confirmado como comportamento normal**: ao abrir a porta chega o resto da fila (às vezes com linhas cortadas), sem perder a conexão. |
| DTR/RTS ao abrir a porta seguram a placa em reset ou em modo de gravação | **Descartada para o estado estável**: nas 4 combinações de DTR/RTS a placa falou. |
| `Serial.flush()` com tempo limite zero marca o USB como desconectado e apaga a fila | **Descartada**: o firmware não chama `flush()`. |
| Placa ligada por minutos sem leitor e só depois um comando | **Não reproduziu**: depois de 170 s sem leitor a placa respondeu ao `info` na hora. |
| Replug do cabo (17:16:03 desconectou, 17:16:07 reconectou) | **Não reproduziu**: a placa falou normalmente. |
| ModemManager (ativo neste notebook) abre portas `ttyACM` novas e manda comandos AT | **Não provada** (o journal não mostra nada sobre a placa), mas é uma causa conhecida de interferência. Ver "Reforço opcional". |

A mudez observada em 28/11 antes da gravação também pode ter sido a placa rodando **outro programa** (sem o comando `info`): não há como confirmar depois da gravação.

## A solução: vigia de silêncio (`server/bridge.py`)
O firmware imprime **uma linha por segundo** (`# up=...`). Se a ponte não recebe **nenhum byte** por `--silencio` segundos (padrão **8 s**; `0` desliga), ela **reinicia a placa** pelos sinais da serial (RTS em baixo por 0,1 s, **DTR solto** para não entrar no modo de gravação; é o mesmo reinício que o `esptool` usa depois de gravar) e continua lendo. Regras:
- espera **30 s** entre reinícios, e o cronômetro do silêncio recomeça depois de cada reinício (a placa leva alguns segundos para voltar);
- a porta que some e volta (cabo desplugado) continua sendo reaberta como antes, e o cronômetro recomeça do zero na reabertura;
- uma placa saudável **nunca** é reiniciada (conferido na placa por 20 s com o padrão).

Testes: 10 novos em `server/test_bridge.py` (serial e relógio falsos, então simulam minutos de silêncio sem esperar), conferidos com mutação (esqueci o DTR, sem intervalo, sem recomeçar o cronômetro, vigia que ignora o 0, cronômetro que não zera ao reabrir: todos pegos). Total do servidor: 55 testes. Na placa: com `--silencio 0,4` (forçado) a ponte avisou, reiniciou a placa e seguiu lendo.

## Reforço opcional no notebook Linux (precisa de administrador)
Para o ModemManager não tocar na placa, uma regra de udev (não está provado que ele cause a mudez, mas é inofensivo):

```
sudo tee /etc/udev/rules.d/99-espressif-sem-modemmanager.rules <<'EOF'
ATTRS{idVendor}=="303a", ENV{ID_MM_DEVICE_IGNORE}="1"
EOF
sudo udevadm control --reload-rules && sudo udevadm trigger
```
Depois, desplugar e plugar a placa.

## Em produção
Pela arquitetura de 27/11, os nós a bateria não usam serial e o gateway passa a mandar por HTTPS: a serial vira só alimentação e manutenção, e o risco some. O vigia vale **para a entrega de 10/12**, em que o coletor entrega os dados pela serial.

## Em aberto
- A causa real continua desconhecida. Se a mudez voltar, anotar: hora do plug, se a placa foi ligada pela USB ou já estava ligada, e se o `info` responde depois de um reset.
- Depois de cada reinício a ponte mostra ~10 linhas "quadro ignorado" (mensagem de boot do ROM): é ruído, não erro.
- Uma linha cortada logo depois de abrir a porta também aparece como "quadro ignorado": inofensivo.
