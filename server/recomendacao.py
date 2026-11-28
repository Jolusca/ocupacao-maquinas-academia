# Recomendação do próximo exercício, dado o treino do dia (da rotina que o professor montou),
# o estado atual das máquinas e o que o aluno já fez.
#
# Regras (pesquisa em docs/03-pesquisas/; o que não é da ficha vem das regras abaixo):
#  - segue a ordem da ficha: o primeiro exercício pendente é o candidato natural;
#  - cada exercício pode usar a máquina principal ou uma substituta que o professor definiu;
#  - se o exercício está ocupado e é "ordem_fixa", espera (não pula): estima quem libera primeiro;
#  - se está ocupado mas é flexível, "pula e volta": recomenda o próximo exercício flexível livre;
#  - exercício fixo que está livre mas fora da vez não é recomendado antes da hora;
#  - exercício sem aparelho monitorado (peso livre) conta como disponível;
#  - máquina sem sinal (offline) ou nunca ouvida não é recomendada.
#
# Código sem rede e sem banco: o estado e o histórico entram como argumento (testável no PC).

from datetime import datetime, timezone

LIVRE, OCUPADA, SEM_SINAL = "livre", "ocupada", "sem_sinal"


def _utc(instante):
    return instante.replace(tzinfo=timezone.utc) if instante.tzinfo is None else instante


def _linhas(historico):
    # Linhas de telemetry válidas, da mais antiga para a mais nova (vem do Mongo em qualquer ordem).
    validas = [d for d in historico or [] if d.get("state") in (0, 1) and isinstance(d.get("ts"), datetime)]
    return sorted(validas, key=lambda d: _utc(d["ts"]))


def usos_concluidos(historico):
    # out: duração, em segundos, de cada uso que já terminou (de uma linha state 1 até a state 0 seguinte).
    duracoes, inicio = [], None
    for d in _linhas(historico):
        if d["state"] == 1:
            if inicio is None:
                inicio = _utc(d["ts"])
        elif inicio is not None:
            duracoes.append((_utc(d["ts"]) - inicio).total_seconds())
            inicio = None
    return duracoes


def ocupada_desde(historico):
    # out: quando a máquina ficou ocupada (se a última linha do histórico é um state 1); senão None.
    linhas = _linhas(historico)
    if linhas and linhas[-1]["state"] == 1:
        return _utc(linhas[-1]["ts"])
    return None


def situacao(maquinas, no):
    doc = maquinas.get(no)
    if doc is None or not doc.get("online"):
        return SEM_SINAL
    return OCUPADA if doc.get("state") == 1 else LIVRE


def estimar_liberacao(nos_ocupados, historico_fn, agora):
    # in: nós ocupados que servem ao exercício. out: (tipo, nó, segundos) de quem deve liberar primeiro.
    #   "media": duração média dos usos já registrados menos o tempo que a máquina está ocupada;
    #   "ocupada_ha_mais_tempo": sem média, chuta a que está ocupada há mais tempo;
    #   "sem_dados": sem nenhum registro (segundos = None).
    itens = []
    for no in nos_ocupados:
        try:
            historico = historico_fn(no) or []
        except Exception:
            historico = []
        usos = usos_concluidos(historico)
        desde = ocupada_desde(historico)
        itens.append((
            no,
            sum(usos) / len(usos) if usos else None,
            (agora - desde).total_seconds() if desde else None,
        ))
    com_media = [(no, max(0.0, media - decorrido)) for no, media, decorrido in itens
                 if media is not None and decorrido is not None]
    if com_media:
        no, resta = min(com_media, key=lambda x: x[1])
        return "media", no, round(resta)
    com_tempo = [(no, decorrido) for no, _, decorrido in itens if decorrido is not None]
    if com_tempo:
        no, decorrido = max(com_tempo, key=lambda x: x[1])
        return "ocupada_ha_mais_tempo", no, round(decorrido)
    return "sem_dados", nos_ocupados[0], None


def _nome_maquina(maquinas, no):
    doc = maquinas.get(no)
    return doc.get("name") if doc else None


def _item(e, no, maquinas):
    return {
        "ordem": e["ordem"],
        "exercicio": e["nome"],
        "maquina": no,
        "nome_maquina": _nome_maquina(maquinas, no) if no is not None else None,
        "aparelho_monitorado": no is not None,
    }


def recomendar(treino, maquinas, historico_fn, feitos=(), agora=None):
    # in:
    #   treino: {"nome", "exercicios": [...]} já normalizado (veja server/rotinas.py);
    #   maquinas: {nó: documento de nodes (state, online, name)};
    #   historico_fn(nó) -> linhas de telemetry do nó, só usada para estimar quem libera primeiro;
    #   feitos: números de "ordem" dos exercícios que o aluno já fez neste treino.
    # out: {"motivo", "recomendacao" (ou None), "pulados", "estimativa" (só em "aguardar"), "sem_sinal"}.
    #   motivo: primeira_livre | pular_e_voltar | sem_aparelho_monitorado | aguardar | sem_sinal |
    #           treino_concluido
    agora = _utc(agora or datetime.now(timezone.utc))
    feitos = set(feitos)
    pendentes = sorted((e for e in treino["exercicios"] if e["ordem"] not in feitos), key=lambda e: e["ordem"])
    todos_nos = {n for e in treino["exercicios"] for n in ([e["maquina"]] if e["maquina"] else []) + e["substitutas"]}
    sem_sinal = sorted(n for n in todos_nos if situacao(maquinas, n) == SEM_SINAL)

    def resposta(motivo, recomendacao=None, pulados=(), estimativa=None):
        saida = {"motivo": motivo, "recomendacao": recomendacao, "pulados": list(pulados), "sem_sinal": sem_sinal}
        if estimativa is not None:
            saida["estimativa"] = estimativa
        return saida

    if not pendentes:
        return resposta("treino_concluido")

    def disponivel(e):
        # out: (True, nó ou None) se dá para fazer agora; None sem aparelho monitorado.
        if e["maquina"] is None:
            return True, None
        for no in [e["maquina"]] + e["substitutas"]:
            if situacao(maquinas, no) == LIVRE:
                return True, no
        return False, None

    pulados = []
    for i, e in enumerate(pendentes):
        ok, no = disponivel(e)
        if ok and (i == 0 or not e["ordem_fixa"]):
            if e["maquina"] is None:
                motivo = "sem_aparelho_monitorado" if i == 0 else "pular_e_voltar"
            else:
                motivo = "primeira_livre" if i == 0 else "pular_e_voltar"
            return resposta(motivo, _item(e, no, maquinas), pulados)
        if not ok and e["ordem_fixa"] and i == 0:
            break  # o primeiro é fixo e está ocupado: não pula, espera
        pulados.append(e["ordem"])

    # Nada disponível na vez: o primeiro pendente é o que se espera.
    primeiro = pendentes[0]
    candidatos = [primeiro["maquina"]] + primeiro["substitutas"] if primeiro["maquina"] is not None else []
    ocupados = [n for n in candidatos if situacao(maquinas, n) == OCUPADA]
    if not ocupados:
        return resposta("sem_sinal")  # as máquinas do exercício estão sem sinal: não dá para recomendar
    tipo, no, segundos = estimar_liberacao(ocupados, historico_fn, agora)
    return resposta("aguardar", _item(primeiro, no, maquinas), (),
                    {"tipo": tipo, "segundos": segundos})
