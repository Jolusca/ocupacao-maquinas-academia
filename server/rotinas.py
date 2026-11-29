# Rotinas (fichas de treino) que o professor da academia monta e o aluno segue.
#
# Uma rotina tem treinos (A, B, C...), e cada treino tem exercícios em ordem. Cada exercício aponta
# para a máquina monitorada (número do nó) e pode ter máquinas substitutas, que o professor define.
# Exercício sem aparelho monitorado (peso livre, funcional) leva "maquina": null.
#
# {
#   "id": "ficha-iniciante",
#   "nome": "Ficha iniciante (ABC)",
#   "treinos": [
#     {"nome": "A", "exercicios": [
#       {"ordem": 1, "nome": "Supino", "maquina": 1, "substitutas": [2], "ordem_fixa": true},
#       {"ordem": 2, "nome": "Rosca direta", "maquina": null, "substitutas": [], "ordem_fixa": false}
#     ]}
#   ]
# }
#
# "ordem_fixa": true para exercícios que pedem a sequência da ficha (compostos pesados, que vêm
# antes dos isoladores); false quando dá para pular e voltar depois se o aparelho estiver ocupado.
#
# Onde ficam: na coleção "routines" do Mongo (o professor cadastra ali). Sem Mongo, ou com a coleção
# vazia, vale o arquivo server/rotinas_exemplo.json, para a demonstração funcionar sempre.

import json
from pathlib import Path

ARQUIVO_EXEMPLO = Path(__file__).resolve().parent / "rotinas_exemplo.json"


def _inteiro(v):
    return isinstance(v, int) and not isinstance(v, bool)


def validar_rotina(doc):
    # in: um documento de rotina. out: lista de erros em português (vazia = válido).
    erros = []
    if not isinstance(doc, dict):
        return ["a rotina deve ser um objeto"]
    if not isinstance(doc.get("id"), str) or not doc["id"].strip():
        erros.append("falta o id (texto)")
    if not isinstance(doc.get("nome"), str) or not doc["nome"].strip():
        erros.append("falta o nome (texto)")
    treinos = doc.get("treinos")
    if not isinstance(treinos, list) or not treinos:
        return erros + ["treinos deve ser uma lista com pelo menos um treino"]
    nomes = set()
    for t in treinos:
        if not isinstance(t, dict) or not isinstance(t.get("nome"), str) or not t["nome"].strip():
            erros.append("todo treino precisa de um nome (texto)")
            continue
        if t["nome"] in nomes:
            erros.append(f"treino {t['nome']!r} repetido")
        nomes.add(t["nome"])
        exercicios = t.get("exercicios")
        if not isinstance(exercicios, list) or not exercicios:
            erros.append(f"treino {t['nome']!r} precisa de exercícios")
            continue
        ordens = set()
        for e in exercicios:
            if not isinstance(e, dict):
                erros.append(f"treino {t['nome']!r}: exercício inválido")
                continue
            rotulo = f"treino {t['nome']!r}, exercício {e.get('ordem')!r}"
            if not _inteiro(e.get("ordem")) or e["ordem"] < 1:
                erros.append(f"{rotulo}: ordem deve ser um inteiro a partir de 1")
            elif e["ordem"] in ordens:
                erros.append(f"{rotulo}: ordem repetida")
            else:
                ordens.add(e["ordem"])
            if not isinstance(e.get("nome"), str) or not e["nome"].strip():
                erros.append(f"{rotulo}: falta o nome")
            maq = e.get("maquina")
            if maq is not None and not (_inteiro(maq) and 1 <= maq <= 99):
                erros.append(f"{rotulo}: maquina deve ser um nó de 1 a 99 ou null")
            subs = e.get("substitutas", [])
            if not isinstance(subs, list) or not all(_inteiro(s) and 1 <= s <= 99 for s in subs):
                erros.append(f"{rotulo}: substitutas deve ser uma lista de nós de 1 a 99")
            elif maq is None and subs:
                erros.append(f"{rotulo}: exercício sem aparelho monitorado não tem substitutas")
            elif maq in subs:
                erros.append(f"{rotulo}: a máquina principal não pode estar nas substitutas")
            if not isinstance(e.get("ordem_fixa", False), bool):
                erros.append(f"{rotulo}: ordem_fixa deve ser true ou false")
    return erros


def normalizar(doc):
    # Preenche os padrões (substitutas = [], ordem_fixa = false) e ordena os exercícios.
    # Só chamar com rotina já validada.
    saida = {"id": doc["id"], "nome": doc["nome"], "treinos": []}
    for t in doc["treinos"]:
        exercicios = []
        for e in sorted(t["exercicios"], key=lambda x: x["ordem"]):
            exercicios.append({
                "ordem": e["ordem"],
                "nome": e["nome"],
                "maquina": e.get("maquina"),
                "substitutas": list(e.get("substitutas", [])),
                "ordem_fixa": bool(e.get("ordem_fixa", False)),
            })
        saida["treinos"].append({"nome": t["nome"], "exercicios": exercicios})
    return saida


def rotinas_validas(docs):
    # Ignora o que estiver fora do formato (um documento mal cadastrado não derruba as demais).
    return [normalizar(d) for d in docs if not validar_rotina(d)]


def carregar_rotinas(fonte=None, arquivo=ARQUIVO_EXEMPLO, avisar=None):
    # in: fonte() -> lista de documentos (o Mongo), ou None; avisar(texto) recebe o motivo quando
    # algo é descartado ou quando cai no arquivo (sem a mensagem do erro, que pode ter o endereço
    # do cluster). out: lista de rotinas válidas.
    # Se a fonte falhar ou não tiver nenhuma rotina válida, usa o arquivo de exemplo.
    avisar = avisar or (lambda texto: None)
    if fonte is not None:
        try:
            docs = list(fonte())
        except Exception as erro:
            avisar(f"rotinas do Mongo indisponíveis ({type(erro).__name__}); usando o arquivo de exemplo")
        else:
            validas = rotinas_validas(docs)
            descartados = len(docs) - len(validas)
            if descartados:
                avisar(f"{descartados} documento(s) de rotina inválido(s) descartado(s) do Mongo")
            if validas:
                return validas
            avisar("nenhuma rotina válida no Mongo; usando o arquivo de exemplo")
    with open(arquivo, encoding="utf-8") as f:
        return rotinas_validas(json.load(f))
