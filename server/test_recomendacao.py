# Testa a validação das rotinas e a recomendação, sem rede e sem banco.
# Rode na raiz do repositório (pasta ocupacao-maquinas-academia):
# python3 -m unittest server.test_recomendacao -v

import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from server.recomendacao import estimar_liberacao, ocupada_desde, recomendar, usos_concluidos
from server.rotinas import ARQUIVO_EXEMPLO, carregar_rotinas, normalizar, rotinas_validas, validar_rotina

T0 = datetime(2026, 11, 28, 12, 0, 0, tzinfo=timezone.utc)


def em(s):
    return T0 + timedelta(seconds=s)


def ex(ordem, nome, maquina, subs=(), fixa=False):
    return {"ordem": ordem, "nome": nome, "maquina": maquina, "substitutas": list(subs), "ordem_fixa": fixa}


def maq(**estados):
    # maq(n1="livre", n2="ocupada", n3="off") -> dicionário no formato de nodes.
    nome_para_estado = {"livre": (0, True), "ocupada": (1, True), "off": (0, False)}
    saida = {}
    for chave, v in estados.items():
        state, online = nome_para_estado[v]
        no = int(chave[1:])
        saida[no] = {"node": no, "name": f"maquina_{no}", "state": state, "online": online}
    return saida


def sem_historico(no):
    return []


class RotinasTests(unittest.TestCase):
    def base(self):
        return {"id": "r", "nome": "Rotina", "treinos": [
            {"nome": "A", "exercicios": [ex(1, "Supino", 1, [2], True), ex(2, "Rosca", None)]}]}

    def test_rotina_valida(self):
        self.assertEqual(validar_rotina(self.base()), [])

    def test_o_arquivo_de_exemplo_e_valido(self):
        with open(ARQUIVO_EXEMPLO, encoding="utf-8") as f:
            docs = json.load(f)
        for d in docs:
            self.assertEqual(validar_rotina(d), [], d.get("id"))
        self.assertEqual(len(rotinas_validas(docs)), len(docs))

    def test_erros_comuns(self):
        r = self.base()
        r["treinos"][0]["exercicios"].append(ex(1, "Repetido", 2))
        self.assertTrue(any("ordem repetida" in e for e in validar_rotina(r)))
        r = self.base()
        r["treinos"][0]["exercicios"][0]["maquina"] = 100
        self.assertTrue(any("maquina" in e for e in validar_rotina(r)))
        r = self.base()
        r["treinos"][0]["exercicios"][1]["substitutas"] = [2]  # peso livre não tem substituta
        self.assertTrue(any("sem aparelho monitorado" in e for e in validar_rotina(r)))
        r = self.base()
        r["treinos"][0]["exercicios"][0]["substitutas"] = [1]  # principal repetida nas substitutas
        self.assertTrue(any("principal" in e for e in validar_rotina(r)))
        r = self.base()
        r["treinos"][0]["exercicios"][0]["ordem_fixa"] = "sim"
        self.assertTrue(any("ordem_fixa" in e for e in validar_rotina(r)))
        self.assertTrue(validar_rotina({"id": "", "nome": "x", "treinos": []}))
        self.assertTrue(validar_rotina("não é objeto"))

    def test_nao_aceita_bool_como_numero(self):
        r = self.base()
        r["treinos"][0]["exercicios"][0]["ordem"] = True
        self.assertTrue(validar_rotina(r))

    def test_normalizar_preenche_padroes_e_ordena(self):
        r = {"id": "r", "nome": "R", "treinos": [{"nome": "A", "exercicios": [
            {"ordem": 2, "nome": "B", "maquina": 2}, {"ordem": 1, "nome": "A", "maquina": 1}]}]}
        e = normalizar(r)["treinos"][0]["exercicios"]
        self.assertEqual([x["ordem"] for x in e], [1, 2])
        self.assertEqual(e[0]["substitutas"], [])
        self.assertIs(e[0]["ordem_fixa"], False)

    def test_um_documento_ruim_nao_derruba_os_outros(self):
        docs = [self.base(), {"id": "ruim"}]
        self.assertEqual(len(rotinas_validas(docs)), 1)

    def test_carregar_usa_o_mongo_quando_ha_rotina_valida(self):
        r = self.base()
        r["id"] = "do-mongo"
        self.assertEqual([x["id"] for x in carregar_rotinas(lambda: [r])], ["do-mongo"])

    def test_carregar_cai_no_arquivo_se_o_mongo_falha_ou_esta_vazio(self):
        def quebra():
            raise RuntimeError("sem rede")
        for fonte in (quebra, lambda: [], lambda: [{"id": "ruim"}], None):
            ids = [x["id"] for x in carregar_rotinas(fonte)]
            self.assertIn("ficha-iniciante", ids)

    def test_carregar_arquivo_alternativo(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d) / "r.json"
            p.write_text(json.dumps([self.base()]), encoding="utf-8")
            self.assertEqual([x["id"] for x in carregar_rotinas(None, p)], ["r"])


class UsosTests(unittest.TestCase):
    def test_duracao_de_cada_uso(self):
        h = [{"state": 1, "ts": em(0)}, {"state": 0, "ts": em(600)},
             {"state": 1, "ts": em(1000)}, {"state": 0, "ts": em(1300)}]
        self.assertEqual(usos_concluidos(h), [600, 300])

    def test_aceita_historico_fora_de_ordem_e_ts_sem_fuso(self):
        h = [{"state": 0, "ts": datetime(2026, 11, 28, 12, 10)}, {"state": 1, "ts": datetime(2026, 11, 28, 12, 0)}]
        self.assertEqual(usos_concluidos(h), [600])

    def test_uso_em_andamento_nao_conta(self):
        self.assertEqual(usos_concluidos([{"state": 1, "ts": em(0)}]), [])

    def test_ocupada_desde(self):
        self.assertEqual(ocupada_desde([{"state": 0, "ts": em(0)}, {"state": 1, "ts": em(50)}]), em(50))
        self.assertIsNone(ocupada_desde([{"state": 1, "ts": em(0)}, {"state": 0, "ts": em(50)}]))
        self.assertIsNone(ocupada_desde([]))


class EstimativaTests(unittest.TestCase):
    def test_por_media(self):
        h = {1: [{"state": 1, "ts": em(0)}, {"state": 0, "ts": em(600)}, {"state": 1, "ts": em(1000)}]}
        tipo, no, resta = estimar_liberacao([1], lambda n: h[n], em(1400))
        self.assertEqual((tipo, no, resta), ("media", 1, 200))  # média 600 s, ocupada há 400 s

    def test_media_vencida_vira_zero(self):
        h = {1: [{"state": 1, "ts": em(0)}, {"state": 0, "ts": em(100)}, {"state": 1, "ts": em(200)}]}
        self.assertEqual(estimar_liberacao([1], lambda n: h[n], em(5000))[2], 0)

    def test_escolhe_quem_libera_primeiro(self):
        h = {1: [{"state": 1, "ts": em(0)}, {"state": 0, "ts": em(600)}, {"state": 1, "ts": em(700)}],
             2: [{"state": 1, "ts": em(0)}, {"state": 0, "ts": em(600)}, {"state": 1, "ts": em(1000)}]}
        self.assertEqual(estimar_liberacao([1, 2], lambda n: h[n], em(1100))[:2], ("media", 1))

    def test_sem_media_usa_quem_esta_ocupada_ha_mais_tempo(self):
        h = {1: [{"state": 1, "ts": em(300)}], 2: [{"state": 1, "ts": em(100)}]}
        self.assertEqual(estimar_liberacao([1, 2], lambda n: h[n], em(400)),
                         ("ocupada_ha_mais_tempo", 2, 300))

    def test_sem_nenhum_dado(self):
        self.assertEqual(estimar_liberacao([1, 2], sem_historico, em(0)), ("sem_dados", 1, None))

    def test_falha_ao_ler_o_historico_nao_derruba(self):
        def quebra(no):
            raise RuntimeError("sem banco")
        self.assertEqual(estimar_liberacao([1], quebra, em(0))[0], "sem_dados")


class RecomendarTests(unittest.TestCase):
    def treino(self, *exercicios):
        return {"nome": "A", "exercicios": list(exercicios)}

    def rec(self, treino, maquinas, feitos=(), historico=sem_historico):
        return recomendar(treino, maquinas, historico, feitos, T0)

    def test_primeira_livre(self):
        r = self.rec(self.treino(ex(1, "Supino", 1), ex(2, "Remada", 2)), maq(n1="livre", n2="livre"))
        self.assertEqual(r["motivo"], "primeira_livre")
        self.assertEqual((r["recomendacao"]["ordem"], r["recomendacao"]["maquina"]), (1, 1))
        self.assertEqual(r["pulados"], [])

    def test_usa_a_substituta_quando_a_principal_esta_ocupada(self):
        r = self.rec(self.treino(ex(1, "Supino", 1, [2], True)), maq(n1="ocupada", n2="livre"))
        self.assertEqual(r["motivo"], "primeira_livre")
        self.assertEqual(r["recomendacao"]["maquina"], 2)

    def test_flexivel_ocupado_pula_e_volta(self):
        r = self.rec(self.treino(ex(1, "Supino", 1), ex(2, "Remada", 2)), maq(n1="ocupada", n2="livre"))
        self.assertEqual(r["motivo"], "pular_e_voltar")
        self.assertEqual(r["recomendacao"]["ordem"], 2)
        self.assertEqual(r["pulados"], [1])

    def test_fixo_ocupado_espera_e_nao_pula(self):
        r = self.rec(self.treino(ex(1, "Supino", 1, fixa=True), ex(2, "Remada", 2)), maq(n1="ocupada", n2="livre"))
        self.assertEqual(r["motivo"], "aguardar")
        self.assertEqual(r["recomendacao"]["ordem"], 1)
        self.assertEqual(r["estimativa"]["tipo"], "sem_dados")

    def test_fixo_livre_fora_da_vez_nao_e_adiantado(self):
        t = self.treino(ex(1, "A", 1), ex(2, "B", 2, fixa=True), ex(3, "C", 3))
        r = self.rec(t, maq(n1="ocupada", n2="livre", n3="livre"))
        self.assertEqual(r["recomendacao"]["ordem"], 3)  # o fixo (2) espera a vez; o flexível (3) pode
        self.assertEqual(r["pulados"], [1, 2])

    def test_todas_ocupadas_indica_quem_libera_primeiro(self):
        h = {1: [{"state": 1, "ts": em(-300)}], 2: [{"state": 1, "ts": em(-100)}]}
        r = self.rec(self.treino(ex(1, "Supino", 1, [2])), maq(n1="ocupada", n2="ocupada"), historico=lambda n: h[n])
        self.assertEqual(r["motivo"], "aguardar")
        self.assertEqual(r["recomendacao"]["maquina"], 1)  # ocupada há mais tempo
        self.assertEqual(r["estimativa"], {"tipo": "ocupada_ha_mais_tempo", "segundos": 300})

    def test_maquina_sem_sinal_nao_e_recomendada(self):
        r = self.rec(self.treino(ex(1, "Supino", 1, [2])), maq(n1="off", n2="livre"))
        self.assertEqual(r["recomendacao"]["maquina"], 2)
        self.assertEqual(r["sem_sinal"], [1])

    def test_tudo_sem_sinal(self):
        r = self.rec(self.treino(ex(1, "Supino", 1, fixa=True)), maq(n1="off"))
        self.assertEqual(r["motivo"], "sem_sinal")
        self.assertIsNone(r["recomendacao"])

    def test_no_nunca_ouvido_conta_como_sem_sinal(self):
        r = self.rec(self.treino(ex(1, "Supino", 7, fixa=True)), maq(n1="livre"))
        self.assertEqual(r["motivo"], "sem_sinal")
        self.assertEqual(r["sem_sinal"], [7])

    def test_peso_livre_e_disponivel(self):
        r = self.rec(self.treino(ex(1, "Rosca", None)), {})
        self.assertEqual(r["motivo"], "sem_aparelho_monitorado")
        self.assertIs(r["recomendacao"]["aparelho_monitorado"], False)
        self.assertIsNone(r["recomendacao"]["maquina"])

    def test_peso_livre_pode_ser_feito_enquanto_espera_a_maquina(self):
        t = self.treino(ex(1, "Supino", 1), ex(2, "Rosca", None))
        r = self.rec(t, maq(n1="ocupada"))
        self.assertEqual((r["motivo"], r["recomendacao"]["ordem"]), ("pular_e_voltar", 2))

    def test_feitos_sao_ignorados_e_a_ordem_continua(self):
        t = self.treino(ex(1, "A", 1), ex(2, "B", 2), ex(3, "C", 3))
        r = self.rec(t, maq(n1="livre", n2="livre", n3="livre"), feitos=[1])
        self.assertEqual(r["recomendacao"]["ordem"], 2)
        self.assertEqual(r["motivo"], "primeira_livre")  # o 2 é o primeiro pendente

    def test_treino_concluido(self):
        r = self.rec(self.treino(ex(1, "A", 1)), maq(n1="livre"), feitos=[1])
        self.assertEqual(r["motivo"], "treino_concluido")
        self.assertIsNone(r["recomendacao"])

    def test_nome_da_maquina_vem_do_estado(self):
        r = self.rec(self.treino(ex(1, "Supino", 1)), {1: {"node": 1, "name": "supino", "state": 0, "online": True}})
        self.assertEqual(r["recomendacao"]["nome_maquina"], "supino")


if __name__ == "__main__":
    unittest.main()
