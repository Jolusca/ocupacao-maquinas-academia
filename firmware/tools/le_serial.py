#!/usr/bin/env python3
"""Le a serial do gateway e confere o que chega.

- mostra os quadros N<id>,<estado>,<seq>; linhas que comecam com "# " sao log (use -v para ver);
- por no: conta quadros e procura lacunas no seq (quadros perdidos);
- abre a porta sem desligar DTR/RTS (isso reiniciaria a placa) e avisa se mesmo assim ela reiniciou
  ao abrir (o uptime do log "# up=" volta a zero ou aparece "# boot").

- se a porta cair (placa desplugada ou reiniciada) tenta abrir de novo a cada 2 s em vez de morrer;
- um seq que volta para tras (reinicio do no) e contado como reinicio, nao como dezenas de milhares
  de quadros perdidos;
- -o ARQUIVO grava tambem tudo o que e mostrado, com a hora de cada linha.

Uso: python3 tools/le_serial.py [PORTA] [-t SEGUNDOS] [-v] [-o ARQUIVO]
"""
import argparse
import glob
import re
import sys
import time

import serial

FRAME = re.compile(r"^N(\d{2}),([01]),(\d{1,5})$")
UP = re.compile(r"\bup=(\d+)")


def porta_padrao():
    candidatas = sorted(glob.glob("/dev/serial/by-id/*")) + sorted(glob.glob("/dev/ttyACM*"))
    return candidatas[0] if candidatas else None


def abrir(porta):
    s = serial.Serial()
    s.port = porta
    s.baudrate = 115200
    s.timeout = 0.5
    s.dsrdtr = False
    s.rtscts = False
    # NAO mexer em DTR/RTS. O Linux ja abre a porta com os dois acionados, que e o estado neutro no
    # USB-Serial/JTAG. Desligar um e depois o outro passa pelo estado "reset" e reinicia a placa.
    s.open()
    s.reset_input_buffer()   # descarta o que ficou no buffer (pode vir uma linha cortada)
    return s


def contar_seq(d, seq):
    """Atualiza os contadores do no `d` com o novo `seq`. Devolve "reinicio" se o contador voltou para
    tras (o no reiniciou), senao None.

    O seq tem 16 bits e da a volta em 65535. Um salto "para frente" maior que a metade do intervalo e,
    na verdade, um passo para tras: o no reiniciou e recomecou perto de 0."""
    reinicio = None
    if d["ultimo"] is not None:
        salto = (seq - d["ultimo"]) % 65536
        if salto == 0:
            d["dup"] += 1
        elif salto > 32768:
            d["reinicios"] += 1
            reinicio = "reinicio"
        elif salto > 1:
            d["lacunas"] += salto - 1
    d["ultimo"] = seq
    d["n"] += 1
    return reinicio


def ler_linha(estado, porta, mostrar):
    """Le uma linha, reabrindo a porta se ela cair. Devolve o texto ("" se nada chegou no tempo)."""
    while True:
        if estado["serial"] is None:
            try:
                estado["serial"] = abrir(porta)
                if estado["quedas"]:
                    mostrar(f"   (porta {porta} reaberta; queda n. {estado['quedas']})")
            except (serial.SerialException, OSError):
                time.sleep(2)
                return ""
        try:
            return estado["serial"].readline().decode("utf-8", "replace").strip()
        except (serial.SerialException, OSError):
            estado["quedas"] += 1
            mostrar(f"   (a porta caiu; queda n. {estado['quedas']}; tentando de novo em 2 s)")
            try:
                estado["serial"].close()
            except (serial.SerialException, OSError):
                pass
            estado["serial"] = None
            time.sleep(2)
            return ""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("porta", nargs="?", help="ex.: /dev/ttyACM0 (padrao: a primeira encontrada)")
    ap.add_argument("-t", "--tempo", type=float, default=30, help="segundos de leitura (padrao 30)")
    ap.add_argument("-v", "--logs", action="store_true", help="mostrar tambem as linhas de log '# '")
    ap.add_argument("-o", "--saida", metavar="ARQUIVO", help="grava tambem o que e mostrado, com a hora")
    args = ap.parse_args()

    porta = args.porta or porta_padrao()
    if not porta:
        sys.exit("nenhuma porta serial encontrada (/dev/ttyACM*)")
    arquivo = open(args.saida, "a", encoding="utf-8") if args.saida else None

    def mostrar(texto):
        print(texto)
        if arquivo:
            arquivo.write(f"{time.strftime('%H:%M:%S')} {texto}\n")
            arquivo.flush()

    estado = {"serial": abrir(porta), "quedas": 0}
    mostrar(f"lendo {porta} por {args.tempo:.0f} s ...")

    inicio = time.time()
    ultimo_up = None
    reinicio = False
    por_no = {}   # no -> {"n": quadros, "ultimo": seq, "lacunas": perdidos, "dup": repetidos}
    invalidas = 0

    while time.time() - inicio < args.tempo:
        linha = ler_linha(estado, porta, mostrar)
        if not linha:
            continue
        if linha.startswith("#"):
            if "boot" in linha:
                if time.time() - inicio > 3:   # nos primeiros segundos pode ser so uma linha antiga do buffer da placa
                    reinicio = True
                    mostrar("   (a placa reiniciou: apareceu '# boot')")
                else:
                    mostrar("   (linha de boot antiga, do buffer da placa; nao conta como reinicio)")
            m = UP.search(linha)
            if m:
                up = int(m.group(1))
                if ultimo_up is not None and up < ultimo_up:
                    reinicio = True
                    mostrar("   (a placa reiniciou: o uptime voltou a zero)")
                ultimo_up = up
            if args.logs:
                mostrar(f"{time.time() - inicio:6.1f}s  {linha}")
            continue
        m = FRAME.match(linha)
        if not m:
            invalidas += 1
            mostrar(f"{time.time() - inicio:6.1f}s  linha fora do contrato: {linha!r}")
            continue
        no, ocupada, seq = int(m.group(1)), int(m.group(2)), int(m.group(3))   # nao chamar de 'estado': e o dict da porta
        d = por_no.setdefault(no, {"n": 0, "ultimo": None, "lacunas": 0, "dup": 0, "reinicios": 0})
        if contar_seq(d, seq):
            mostrar(f"{time.time() - inicio:6.1f}s  N{no:02d}  (o seq voltou para tras: o no reiniciou)")
        mostrar(f"{time.time() - inicio:6.1f}s  N{no:02d}  {'OCUPADA' if ocupada else 'livre  '}  seq={seq}")

    print("\n--- resumo ---")
    for no, d in sorted(por_no.items()):
        print(f"N{no:02d}: {d['n']} quadros, {d['lacunas']} perdidos por lacuna de seq, {d['dup']} repetidos, "
              f"{d['reinicios']} reinicio(s) do no")
    if not por_no:
        print("nenhum quadro recebido")
    print(f"linhas fora do contrato: {invalidas}; quedas da porta: {estado['quedas']}")
    print("reinicio ao abrir a porta: " + ("SIM (ajustar DTR/RTS)" if reinicio else "nao"))


if __name__ == "__main__":
    main()
