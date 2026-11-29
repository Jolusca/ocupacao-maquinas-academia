# Analisa o log da ponte de um teste prolongado e confere os critérios C1 a C5 do roteiro
# (docs/02-planejamento/Roteiro de Teste Prolongado). Não precisa de placa nem de banco.
#
# Grave o log da ponte (cada linha já começa com a hora):
#   venv/bin/python -m server.bridge 2>&1 | tee -a ~/testes/etapa2.log
# e depois rode, da raiz do repositório:
#   venv/bin/python -m server.analisa_log ~/testes/etapa2.log
#   venv/bin/python -m server.analisa_log ~/testes/etapa2.log --alvo-parado --nos 1,2 --duracao-min 480
#
# Além de C1 a C5, confere C8 (nenhum erro ao gravar no Mongo) e as pré-condições do teste, para
# um log que não prova nada não passar: P1 (todos os nós de --nos falaram), P2 (o log tem pelo
# menos --duracao-min minutos) e P3 (todo nó foi ouvido até o fim do log).
#
# Sai com 0 se nenhum critério FALHOU e com 1 se algum falhou (ou se não há nenhum quadro).
# Os quadros precisam estar no log: a ponte os imprime tanto com --dry-run quanto gravando
# no Mongo.

import argparse
import re
import sys

LIMITE_PERDA_PADRAO_PCT = 5.0  # proposta do roteiro; referência medida em 20/11: 1,5% a 10 m
SEQ_MAXIMO = 65535  # o contador do quadro dá a volta depois de 65535
DIA_S = 24 * 3600

# "HH:MM:SS N02 nome: livre, seq=17, online [+telemetry]". Com a hora duplicada no começo
# (log de outro script) a busca pega a hora que vem logo antes do "N02".
RE_QUADRO = re.compile(
    r"(\d\d):(\d\d):(\d\d) N(\d\d) .*?: (livre|OCUPADA), seq=(\d+), (online|OFFLINE)")
RE_HORA = re.compile(r"^(\d\d):(\d\d):(\d\d) ")
RE_VIGIA = re.compile(r"serial muda há \d+ s; reiniciando a placa")
SILENCIO_NO_FIM_MAXIMO_S = 90  # um nó vivo fala a cada 15 s; passando disto o log acabou sem ele


def _novo_no():
    return {
        "quadros": 0, "repetidos": 0, "perdidos": 0, "reinicios": 0, "mudancas": 0,
        "offline": 0, "offline_total_s": 0, "maior_intervalo_s": 0, "perda_pct": 0.0,
        "ultimo_seq": None, "ultimo_estado": None, "ultima_hora": None,
        "offline_desde": None, "offline_agora": False,
    }


def _segundos(hh, mm, ss):
    return int(hh) * 3600 + int(mm) * 60 + int(ss)


def _a_frente(seq, anterior):
    # Quantos passos o contador andou de "anterior" até "seq", se for uma volta depois do
    # máximo (o nó ficou sem ser ouvido perto do fim da contagem); None se não for volta.
    if anterior < SEQ_MAXIMO - 100 or seq > 100:
        return None
    return seq + (SEQ_MAXIMO + 1 - anterior)


def _registrar_quadro(no, seq, estado, situacao, hora):
    anterior = no["ultimo_seq"]
    if anterior is not None and seq == anterior:
        if situacao != "OFFLINE":  # a linha OFFLINE repete o último seq: é o aviso, não um reenvio
            no["repetidos"] += 1
    else:
        if anterior is not None:
            if seq > anterior:
                no["perdidos"] += seq - anterior - 1
            else:
                passos = _a_frente(seq, anterior)
                if passos is None:
                    no["reinicios"] += 1
                else:
                    no["perdidos"] += passos - 1
        no["quadros"] += 1
        if no["ultima_hora"] is not None:
            no["maior_intervalo_s"] = max(no["maior_intervalo_s"], hora - no["ultima_hora"])
        no["ultima_hora"] = hora
        no["ultimo_seq"] = seq
    if no["ultimo_estado"] is not None and estado != no["ultimo_estado"]:
        no["mudancas"] += 1
    no["ultimo_estado"] = estado
    if situacao == "OFFLINE" and not no["offline_agora"]:
        no["offline"] += 1
        no["offline_agora"] = True
        no["offline_desde"] = hora
    elif situacao == "online" and no["offline_agora"]:
        no["offline_total_s"] += hora - no["offline_desde"]
        no["offline_agora"] = False
        no["offline_desde"] = None


def analisar(linhas):
    # in: linhas do log da ponte (texto).
    # out: dicionário com os totais por nó e os eventos da ponte.
    r = {"nos": {}, "duracao_s": 0, "vigia": 0, "aberturas": 0, "erros_mongo": 0, "ignorados": 0}
    primeira = None
    ultima = None
    dias = 0
    anterior_do_dia = None
    for linha in linhas:
        linha = linha.rstrip("\n")
        achou = RE_QUADRO.search(linha)
        marca = RE_HORA.match(linha)
        origem = achou or marca
        if origem is not None:
            do_dia = _segundos(*origem.group(1, 2, 3))
            if anterior_do_dia is not None and do_dia < anterior_do_dia - 12 * 3600:
                dias += 1  # passou da meia-noite
            anterior_do_dia = do_dia
            hora = do_dia + dias * DIA_S
            if primeira is None:
                primeira = hora
            ultima = hora
        if achou is not None:
            numero = int(achou.group(4))
            if achou.group(7) == "OFFLINE" and numero not in r["nos"]:
                # Estado de partida: ao iniciar, a ponte grava como OFFLINE os nós que estavam no
                # banco (com o seq antigo). Um nó que ainda não falou neste log não "caiu", e essa
                # linha não prova que ele esteja presente: ignora.
                continue
            no = r["nos"].setdefault(numero, _novo_no())
            _registrar_quadro(no, int(achou.group(6)), achou.group(5), achou.group(7), hora)
        elif RE_VIGIA.search(linha):
            r["vigia"] += 1
        elif " lendo " in linha:
            r["aberturas"] += 1
        elif " erro ao gravar " in linha:
            r["erros_mongo"] += 1
        elif " quadro ignorado " in linha:
            r["ignorados"] += 1
    if primeira is not None:
        r["duracao_s"] = ultima - primeira
    for no in r["nos"].values():
        no["mudo_no_fim_s"] = ultima - no["ultima_hora"] if ultima is not None else 0
        if no["offline_agora"]:
            no["offline_total_s"] += ultima - no["offline_desde"]
        total = no["quadros"] + no["perdidos"]
        no["perda_pct"] = (100.0 * no["perdidos"] / total) if total else 0.0
    return r


def _hms(segundos):
    horas, resto = divmod(int(segundos), 3600)
    return f"{horas}:{resto // 60:02d}:{resto % 60:02d}"


def formatar(r, alvo_parado=False, limite_perda=LIMITE_PERDA_PADRAO_PCT,
             nos_esperados=None, duracao_min_s=None):
    # nos_esperados: números dos nós que precisam aparecer (P1); duracao_min_s: duração mínima do
    # log em segundos (P2). out: (texto do relatório, True se nenhum critério FALHOU).
    linhas = [f"Duração do log: {_hms(r['duracao_s'])}",
              f"Aberturas da porta serial: {r['aberturas']}; quadros ignorados: {r['ignorados']}; "
              f"erros ao gravar no Mongo: {r['erros_mongo']}", ""]
    if not r["nos"]:
        linhas.append("Resultado: FALHOU, nenhum quadro de nó no log (a ponte imprimiu as linhas "
                      "dos quadros? use a versão com SinkComTela ou --dry-run).")
        return "\n".join(linhas), False
    cabecalho = (f"{'nó':>4} {'quadros':>8} {'repet.':>7} {'perdidos':>9} {'perda%':>7} "
                 f"{'reinícios':>9} {'mudanças':>9} {'offline':>8} {'off total':>10} {'maior pausa':>12}")
    linhas.append(cabecalho)
    for numero in sorted(r["nos"]):
        n = r["nos"][numero]
        linhas.append(f"{'N%02d' % numero:>4} {n['quadros']:>8} {n['repetidos']:>7} {n['perdidos']:>9} "
                      f"{n['perda_pct']:>6.1f}% {n['reinicios']:>9} {n['mudancas']:>9} "
                      f"{n['offline']:>8} {_hms(n['offline_total_s']):>10} "
                      f"{_hms(n['maior_intervalo_s']):>12}")
    nos = r["nos"].values()
    reinicios = sum(n["reinicios"] for n in nos)
    mudancas = sum(n["mudancas"] for n in nos)
    offlines = sum(n["offline"] for n in nos)
    pior = max(n["perda_pct"] for n in nos)
    mudos = sorted(numero for numero, n in r["nos"].items() if n["mudo_no_fim_s"] > SILENCIO_NO_FIM_MAXIMO_S)
    criterios = [
        ("C1", f"reinícios inesperados dos nós: {reinicios} (esperado 0)",
         "OK" if reinicios == 0 else "FALHOU"),
        ("C2", f"avisos de serial muda: {r['vigia']} (esperado 0)",
         "OK" if r["vigia"] == 0 else "FALHOU"),
        ("C3", f"mudanças de estado: {mudancas} (esperado 0 com o alvo parado)",
         ("OK" if mudancas == 0 else "FALHOU") if alvo_parado else "CONFERIR"),
        ("C4", f"nó ficou offline: {offlines} vez(es) (esperado 0)",
         "OK" if offlines == 0 else "FALHOU"),
        ("C5", f"pior perda de quadros: {pior:.1f}% (limite {limite_perda:g}%)",
         "OK" if pior <= limite_perda else "FALHOU"),
        ("C8", f"erros ao gravar no Mongo: {r['erros_mongo']} (esperado 0)",
         "OK" if r["erros_mongo"] == 0 else "FALHOU"),
    ]
    if nos_esperados:
        faltam = sorted(set(nos_esperados) - set(r["nos"]))
        criterios.append(("P1", "nós esperados presentes no log" if not faltam else
                          "nó(s) que nunca falaram: " + ", ".join(f"N{n:02d}" for n in faltam),
                          "OK" if not faltam else "FALHOU"))
    if duracao_min_s is not None:
        criterios.append(("P2", f"duração do log: {_hms(r['duracao_s'])} (mínimo {_hms(duracao_min_s)})",
                          "OK" if r["duracao_s"] >= duracao_min_s else "FALHOU"))
    criterios.append(("P3", "todos os nós ouvidos até o fim do log" if not mudos else
                      "nó(s) mudos no fim do log: " + ", ".join(f"N{n:02d}" for n in mudos),
                      "OK" if not mudos else "FALHOU"))
    linhas.append("")
    for codigo, texto, veredito in criterios:
        linhas.append(f"{codigo}: {veredito:<8} {texto}")
    if not alvo_parado:
        linhas.append("(C3 só reprova com --alvo-parado; sem ele, confira se as mudanças foram "
                      "provocadas por você.)")
    ok = all(veredito != "FALHOU" for _, _, veredito in criterios)
    linhas.append("")
    linhas.append("Resultado: " + ("nenhum critério falhou." if ok else "ALGUM CRITÉRIO FALHOU."))
    return "\n".join(linhas), ok


def main(argv=None, saida=sys.stdout):
    ap = argparse.ArgumentParser(description="Analisa o log da ponte de um teste prolongado.")
    ap.add_argument("log", help="arquivo gravado com: venv/bin/python -m server.bridge 2>&1 | tee -a ARQUIVO")
    ap.add_argument("--alvo-parado", action="store_true",
                    help="o alvo ficou parado: qualquer mudança de estado reprova o C3")
    ap.add_argument("--nos", metavar="N,N", help="nós que precisam aparecer no log, ex.: 1,2 (P1)")
    ap.add_argument("--duracao-min", type=float, metavar="MIN",
                    help="duração mínima do log em minutos, ex.: 480 para 8 h (P2)")
    ap.add_argument("--limite-perda", type=float, default=LIMITE_PERDA_PADRAO_PCT, metavar="PCT",
                    help=f"perda de quadros aceita, em %% (padrão {LIMITE_PERDA_PADRAO_PCT:g})")
    args = ap.parse_args(argv)
    try:
        with open(args.log, encoding="utf-8", errors="replace") as arquivo:
            linhas = arquivo.readlines()
    except OSError as erro:
        raise SystemExit(f"não consegui ler {args.log}: {erro.strerror}")
    nos_esperados = None
    if args.nos:
        try:
            nos_esperados = [int(n) for n in args.nos.split(",")]
        except ValueError:
            raise SystemExit("--nos precisa ser uma lista de números, ex.: 1,2")
    duracao_min_s = args.duracao_min * 60 if args.duracao_min is not None else None
    texto, ok = formatar(analisar(linhas), args.alvo_parado, args.limite_perda, nos_esperados, duracao_min_s)
    print(texto, file=saida)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
