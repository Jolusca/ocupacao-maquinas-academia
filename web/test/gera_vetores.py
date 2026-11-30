# Gera os vetores de referência da página a partir da implementação Python do servidor.
# Uso (na raiz do repositório):  venv/bin/python web/test/gera_vetores.py
# Saída: web/test/vetores_recomendacao.json e web/test/vetores_rotinas.json
# A página (JavaScript) precisa devolver EXATAMENTE o que o Python devolve nestes cenários.

import itertools
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ))

from server.recomendacao import recomendar  # noqa: E402
from server.rotinas import ARQUIVO_EXEMPLO, normalizar, rotinas_validas, validar_rotina  # noqa: E402

AGORA = datetime(2026, 12, 1, 15, 0, 0, tzinfo=timezone.utc)

TREINO_EXTRA = {
    "nome": "X",
    "exercicios": [
        {"ordem": 1, "nome": "Agachamento", "maquina": 1, "substitutas": [], "ordem_fixa": True},
        {"ordem": 2, "nome": "Remada", "maquina": 2, "substitutas": [], "ordem_fixa": False},
        {"ordem": 3, "nome": "Prancha", "maquina": None, "substitutas": [], "ordem_fixa": False},
        {"ordem": 4, "nome": "Panturrilha", "maquina": 3, "substitutas": [1], "ordem_fixa": True},
    ],
}


# Fixo livre fora da vez: o flexível da frente está ocupado e o fixo de trás está livre.
TREINO_EXTRA2 = {
    "nome": "Y",
    "exercicios": [
        {"ordem": 1, "nome": "Flexível A", "maquina": 1, "substitutas": [], "ordem_fixa": False},
        {"ordem": 2, "nome": "Fixo B", "maquina": 2, "substitutas": [], "ordem_fixa": True},
        {"ordem": 3, "nome": "Flexível C", "maquina": 3, "substitutas": [], "ordem_fixa": False},
    ],
}


def iso(d):
    return d.isoformat()


def linha(state, segundos_atras):
    return {"state": state, "ts": AGORA - timedelta(seconds=segundos_atras)}


# Históricos por nó. A chave é o nome do preset (a página recebe o mesmo nome no vetor).
PRESETS = {
    "vazio": [],
    "ocupada_ha_100s": [linha(1, 100)],
    "um_uso_e_ocupada": [linha(1, 2000), linha(0, 1400), linha(1, 200)],
    "dois_usos_e_ocupada": [linha(1, 5000), linha(0, 4700), linha(1, 3000), linha(0, 2100), linha(1, 50)],
    "usos_ímpares": [linha(1, 900), linha(0, 801), linha(1, 500), linha(0, 100), linha(1, 31)],  # média 249,5 - 31 = 218,5
    "passou_da_media": [linha(1, 1000), linha(0, 900), linha(1, 500)],  # média 100 s, ocupada há 500 s (resta < 0)
    "lixo": [{"state": 2, "ts": AGORA}, {"state": 1, "ts": "ontem"}, {"state": None, "ts": AGORA}],
}
SITUACOES = ["ausente", "offline", "livre", "ocupada"]


def doc(no, situacao):
    if situacao == "ausente":
        return None
    return {"node": no, "name": f"maquina_{no}", "state": 1 if situacao == "ocupada" else 0,
            "online": situacao != "offline"}


def treinos():
    saida = {}
    for rotina in rotinas_validas(json.loads(Path(ARQUIVO_EXEMPLO).read_text(encoding="utf-8"))):
        for t in rotina["treinos"]:
            saida[f"{rotina['id']}/{t['nome']}"] = t
    saida["extra/X"] = TREINO_EXTRA
    saida["extra/Y"] = TREINO_EXTRA2
    return saida


def cenarios_recomendacao():
    ts = treinos()
    lista = []
    for chave, treino in ts.items():
        ordens = [e["ordem"] for e in treino["exercicios"]]
        feitos_opcoes = [[], ordens[:1], ordens[1:2], ordens[:-1], ordens]
        for sit in itertools.product(SITUACOES, repeat=3):
            for feitos in feitos_opcoes:
                for preset in ("vazio", "um_uso_e_ocupada", "dois_usos_e_ocupada", "ocupada_ha_100s",
                               "usos_ímpares", "passou_da_media", "lixo"):
                    maquinas = {n: d for n, s in zip((1, 2, 3), sit) if (d := doc(n, s)) is not None}
                    historico = {n: PRESETS[preset] for n in (1, 2, 3)}
                    # Um preset diferente por nó em parte dos casos: o 1º nó com o preset, os outros vazios.
                    if preset == "dois_usos_e_ocupada":
                        historico = {1: PRESETS[preset], 2: PRESETS["ocupada_ha_100s"], 3: PRESETS["vazio"]}
                    saida = recomendar(treino, maquinas, lambda n, h=historico: h[n], feitos, AGORA)
                    lista.append({
                        "treino": chave, "situacoes": list(sit), "feitos": feitos, "preset": preset,
                        "preset_por_no": ({"1": preset, "2": "ocupada_ha_100s", "3": "vazio"}
                                          if preset == "dois_usos_e_ocupada" else None),
                        "esperado": saida,
                    })
    return lista


def presets_json():
    saida = {}
    for nome, linhas in PRESETS.items():
        saida[nome] = [{"state": d["state"], "ts": iso(d["ts"]) if isinstance(d["ts"], datetime) else d["ts"]}
                       for d in linhas]
    return saida


def rotinas_cenarios():
    ok = json.loads(Path(ARQUIVO_EXEMPLO).read_text(encoding="utf-8"))[0]
    base = json.loads(json.dumps(ok))

    def com(mut):
        d = json.loads(json.dumps(base))
        mut(d)
        return d

    docs = [
        base,
        None, 5, "x", [],
        {},
        com(lambda d: d.update(id=" ")),
        com(lambda d: d.update(nome=3)),
        com(lambda d: d.update(treinos=[])),
        com(lambda d: d.update(treinos="a")),
        com(lambda d: d["treinos"].append(dict(d["treinos"][0]))),
        com(lambda d: d["treinos"][0].update(nome="")),
        com(lambda d: d["treinos"][0].update(exercicios=[])),
        com(lambda d: d["treinos"][0]["exercicios"][0].update(ordem=0)),
        com(lambda d: d["treinos"][0]["exercicios"][0].update(ordem=True)),
        com(lambda d: d["treinos"][0]["exercicios"][1].update(ordem=1)),
        com(lambda d: d["treinos"][0]["exercicios"][0].update(nome="")),
        com(lambda d: d["treinos"][0]["exercicios"][0].update(maquina=100)),
        com(lambda d: d["treinos"][0]["exercicios"][0].update(maquina="1")),
        com(lambda d: d["treinos"][0]["exercicios"][0].update(substitutas=[1])),
        com(lambda d: d["treinos"][0]["exercicios"][0].update(substitutas="2")),
        com(lambda d: d["treinos"][0]["exercicios"][0].update(substitutas=[0])),
        com(lambda d: d["treinos"][0]["exercicios"][2].update(substitutas=[1])),
        com(lambda d: d["treinos"][0]["exercicios"][0].update(ordem_fixa="sim")),
        com(lambda d: d["treinos"][0].update(exercicios=[5])),
        com(lambda d: d["treinos"][0]["exercicios"].reverse()),
        com(lambda d: [e.pop("substitutas", None) or e.pop("ordem_fixa", None)
                       for e in d["treinos"][0]["exercicios"]]),
    ]
    return [{"doc": d, "erros": validar_rotina(d),
             "normalizada": normalizar(d) if not validar_rotina(d) else None} for d in docs]


def main():
    destino = Path(__file__).resolve().parent
    rec = {"agora": iso(AGORA), "presets": presets_json(),
           "treinos": treinos(), "cenarios": cenarios_recomendacao()}
    (destino / "vetores_recomendacao.json").write_text(
        json.dumps(rec, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    (destino / "vetores_rotinas.json").write_text(
        json.dumps(rotinas_cenarios(), ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{len(rec['cenarios'])} cenários de recomendação; {len(rotinas_cenarios())} de rotinas")


if __name__ == "__main__":
    main()
