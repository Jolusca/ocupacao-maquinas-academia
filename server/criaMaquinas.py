# Simulador de nós para testar o servidor sem as placas.
#
# Segue o contrato de dados do Mongo (docs/04-decisoes/2026-11-27 - Contrato de dados do Mongo.md).
# Em vez de montar documentos à mão, usa o mesmo rastreador e o mesmo destino da ponte
# (server/bridge.py): o que grava em "nodes" e "telemetry" é exatamente o que a ponte gravaria
# (node, name, state, seq, last_seen, online; e telemetry só nas MUDANÇAS de estado).
#
# Rode da raiz do repositório:
#   python3 -m server.criaMaquinas --dry-run          # só mostra na tela, sem Mongo
#   python3 -m server.criaMaquinas                    # grava no banco de TESTE (gym_occupancy_teste)
#   python3 -m server.criaMaquinas --silencia 4 --duracao 40 --offline-apos 15
#                                                     # o nó 4 para de enviar e fica offline
#
# Segurança: por padrão grava só no banco de teste e usa os nós 3 a 5, para não misturar dados
# falsos com os das placas reais (nós 1 e 2). Gravar no banco oficial exige --oficial.

import argparse
import os
import random
import time
from datetime import datetime, timezone

from server.bridge import MongoSink, TelaSink
from server.bridge_core import OFFLINE_PADRAO_S, RastreadorNos, linha_para_quadro

BANCO_TESTE = "gym_occupancy_teste"
BANCO_OFICIAL = "gym_occupancy"
NOS_PADRAO = (3, 4, 5)


def agora_utc():
    return datetime.now(timezone.utc)


def simular(nos, sink, rastreador, duracao_s=20.0, intervalo_s=2.0, prob_mudanca=0.35,
            silencia_no=None, silencia_apos_s=None,
            agora=agora_utc, dormir=time.sleep, sorteio=random.random):
    # Manda um quadro por nó a cada "intervalo_s", como o sinal de vida do firmware; com
    # probabilidade "prob_mudanca" o estado do nó inverte antes do envio. O nó "silencia_no"
    # para de enviar depois de "silencia_apos_s" segundos (para ver o offline funcionando).
    # "agora", "dormir" e "sorteio" existem para o teste trocar relógio, espera e sorteio.
    # out: quantos quadros foram enviados.
    estado = {n: 0 for n in nos}
    seq = {n: 0 for n in nos}
    passos = int(duracao_s // intervalo_s) + 1  # o primeiro envio é em t = 0
    enviados = 0
    for passo in range(passos):
        t = passo * intervalo_s
        instante = agora()
        for n in nos:
            if n == silencia_no and silencia_apos_s is not None and t >= silencia_apos_s:
                continue
            if sorteio() < prob_mudanca:
                estado[n] ^= 1
            quadro = linha_para_quadro(f"N{n:02d},{estado[n]},{seq[n]}")
            sink.aplicar(rastreador.receber(quadro, instante))
            seq[n] = (seq[n] + 1) % 65536
            enviados += 1
        for atualizacao in rastreador.verificar_offline(instante):
            sink.aplicar(atualizacao)
        if passo < passos - 1:
            dormir(intervalo_s)
    return enviados


def main():
    ap = argparse.ArgumentParser(description="Simula nós e grava no Mongo no formato do contrato.")
    ap.add_argument("--dry-run", action="store_true", help="só mostra na tela, sem gravar no Mongo")
    ap.add_argument("--nos", type=int, nargs="+", default=list(NOS_PADRAO), metavar="N",
                    help=f"números dos nós simulados, de 1 a 99 (padrão {' '.join(map(str, NOS_PADRAO))})")
    ap.add_argument("--duracao", type=float, default=20.0, help="segundos de simulação (padrão 20)")
    ap.add_argument("--intervalo", type=float, default=2.0, help="segundos entre envios (padrão 2)")
    ap.add_argument("--prob", type=float, default=0.35, help="chance de o estado inverter a cada envio (padrão 0,35)")
    ap.add_argument("--silencia", type=int, metavar="N", help="número do nó que para de enviar na metade do tempo")
    ap.add_argument("--offline-apos", type=float, default=OFFLINE_PADRAO_S,
                    help=f"segundos sem quadro para marcar offline (padrão {OFFLINE_PADRAO_S})")
    ap.add_argument("--oficial", action="store_true",
                    help=f"grava em {BANCO_OFICIAL} (o banco da apresentação). Sem isto grava em {BANCO_TESTE}")
    args = ap.parse_args()

    if args.intervalo <= 0 or args.duracao < 0 or not 0 <= args.prob <= 1:
        raise SystemExit("valores inválidos: intervalo > 0, duracao >= 0 e prob entre 0 e 1")
    if not all(1 <= n <= 99 for n in args.nos):
        raise SystemExit("--nos: cada número deve estar entre 1 e 99")
    if args.silencia is not None and args.silencia not in args.nos:
        raise SystemExit(f"--silencia {args.silencia}: esse nó não está em --nos")

    if args.dry_run:
        sink = TelaSink()
        destino = "tela (dry-run)"
    else:
        # O banco é escolhido aqui (não pelo MONGODB_DB do .env) para um engano no .env não
        # mandar dados falsos para o banco oficial.
        os.environ["MONGODB_DB"] = BANCO_OFICIAL if args.oficial else BANCO_TESTE
        sink = MongoSink.do_ambiente()
        destino = os.environ["MONGODB_DB"]

    rastreador = RastreadorNos(args.offline_apos)
    print(f"Simulando os nós {args.nos} por {args.duracao:g}s, um quadro a cada {args.intervalo:g}s, "
          f"destino: {destino}", flush=True)
    enviados = simular(args.nos, sink, rastreador, args.duracao, args.intervalo, args.prob,
                       args.silencia, args.duracao / 2 if args.silencia is not None else None)
    print(f"Fim: {enviados} quadros enviados.", flush=True)


if __name__ == "__main__":
    main()
