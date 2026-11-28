# Analisa o log da ponte de um teste prolongado e confere os critérios C1 a C5 do roteiro
# (docs/02-planejamento/Roteiro de Teste Prolongado). Não precisa de placa nem de banco.
#
# Grave o log da ponte com a hora de cada linha:
#   python3 -m server.bridge 2>&1 | tee ~/teste-prolongado-2.log
# e depois rode, da raiz do repositório:
#   python3 -m server.analisa_log ~/teste-prolongado-2.log
#   python3 -m server.analisa_log ~/teste-prolongado-2.log --alvo-parado --limite-perda 5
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
            no = r["nos"].setdefault(int(achou.group(4)), _novo_no())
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
        if no["offline_agora"]:
            no["offline_total_s"] += ultima - no["offline_desde"]
        total = no["quadros"] + no["perdidos"]
        no["perda_pct"] = (100.0 * no["perdidos"] / total) if total else 0.0
    return r


def _hms(segundos):
    horas, resto = divmod(int(segundos), 3600)
    return f"{horas}:{resto // 60:02d}:{resto % 60:02d}"


def formatar(r, alvo_parado=False, limite_perda=LIMITE_PERDA_PADRAO_PCT):
    # out: (texto do relatório, True se nenhum critério FALHOU).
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
    ]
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
    ap.add_argument("log", help="arquivo gravado com: python3 -m server.bridge 2>&1 | tee ARQUIVO")
    ap.add_argument("--alvo-parado", action="store_true",
                    help="o alvo ficou parado: qualquer mudança de estado reprova o C3")
    ap.add_argument("--limite-perda", type=float, default=LIMITE_PERDA_PADRAO_PCT, metavar="PCT",
                    help=f"perda de quadros aceita, em %% (padrão {LIMITE_PERDA_PADRAO_PCT:g})")
    args = ap.parse_args(argv)
    try:
        with open(args.log, encoding="utf-8", errors="replace") as arquivo:
            linhas = arquivo.readlines()
    except OSError as erro:
        raise SystemExit(f"não consegui ler {args.log}: {erro.strerror}")
    texto, ok = formatar(analisar(linhas), args.alvo_parado, args.limite_perda)
    print(texto, file=saida)
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
