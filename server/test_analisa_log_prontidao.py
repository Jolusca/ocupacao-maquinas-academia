# Testes das verificações que impedem o analisa_log de dar "OK" em um teste que não aconteceu:
# nó que nunca falou, log curto demais, ponte que morreu no meio, erros de gravação no Mongo.
# Rode na raiz do repositório: python3 -m unittest server.test_analisa_log_prontidao -v

import io
import unittest
from unittest.mock import patch

from server.analisa_log import analisar, formatar, main
from server.test_analisa_log import quadro


def log_de_duas_horas(nos=(1, 2), fim="12:00:00", ultimo_do_no2=None):
    # Um quadro por nó a cada 15 minutos (suficiente para a análise), de 10:00 até "fim".
    linhas = []
    for minuto in range(0, 121, 15):
        hora = f"{10 + minuto // 60:02d}:{minuto % 60:02d}:00"
        for no in nos:
            if no == 2 and ultimo_do_no2 and hora > ultimo_do_no2:
                continue
            linhas.append(quadro(hora, no, minuto // 15 + 1))
    linhas.append(f"{fim} # fim")
    return linhas


class VerificacoesDeProntidaoTests(unittest.TestCase):
    def test_log_completo_passa(self):
        texto, ok = formatar(analisar(log_de_duas_horas()), nos_esperados=[1, 2], duracao_min_s=120 * 60)
        self.assertTrue(ok, texto)

    def test_no_esperado_que_nunca_falou_reprova(self):
        r = analisar(log_de_duas_horas(nos=(1,)))
        texto, ok = formatar(r, nos_esperados=[1, 2])
        self.assertFalse(ok)
        self.assertRegex(texto, r"P1: FALHOU.*N02")

    def test_log_curto_demais_reprova(self):
        r = analisar([quadro("10:00:00", 1, 1), quadro("10:10:00", 1, 2)])
        texto, ok = formatar(r, duracao_min_s=8 * 3600)
        self.assertFalse(ok)
        self.assertRegex(texto, r"P2: FALHOU")

    def test_sem_as_opcoes_nao_cobra_duracao_nem_nos(self):
        r = analisar([quadro("10:00:00", 1, 1), quadro("10:00:15", 1, 2)])
        texto, ok = formatar(r)
        self.assertTrue(ok, texto)
        self.assertNotIn("P1", texto)
        self.assertNotIn("P2", texto)

    def test_no_que_ficou_mudo_ate_o_fim_do_log_reprova(self):
        # A ponte seguiu viva (o N01 continua), mas o N02 sumiu 40 min antes do fim sem a linha
        # OFFLINE aparecer no log: não pode passar em silêncio.
        r = analisar(log_de_duas_horas(ultimo_do_no2="11:15:00"))
        texto, ok = formatar(r)
        self.assertFalse(ok)
        self.assertRegex(texto, r"P3: FALHOU.*N02")

    def test_no_ouvido_ate_o_fim_passa_em_p3(self):
        texto, _ = formatar(analisar(log_de_duas_horas()))
        self.assertRegex(texto, r"P3: OK")

    def test_erro_ao_gravar_no_mongo_reprova(self):
        linhas = log_de_duas_horas() + ["12:00:01 erro ao gravar N02 no Mongo (RuntimeError)"]
        texto, ok = formatar(analisar(linhas))
        self.assertFalse(ok)
        self.assertRegex(texto, r"C8: FALHOU")

    def test_sem_erro_de_gravacao_c8_passa(self):
        texto, _ = formatar(analisar(log_de_duas_horas()))
        self.assertRegex(texto, r"C8: OK")

    def test_a_linha_offline_nao_conta_como_quadro_repetido(self):
        r = analisar([
            quadro("10:00:00", 2, 7),
            quadro("10:01:00", 2, 7, situacao="OFFLINE"),
            quadro("10:02:00", 2, 8),
        ])
        self.assertEqual(r["nos"][2]["repetidos"], 0)
        self.assertEqual(r["nos"][2]["offline"], 1)


class PartidaDaPonteTests(unittest.TestCase):
    # Ao iniciar, a ponte grava os nós que estavam no banco como OFFLINE (com o seq antigo). Isso é o
    # estado de partida, não um nó que caiu: não pode reprovar C1 nem C4, nem fazer um nó que nunca
    # falou parecer presente em P1.
    PARTIDA = [
        "22:55:08 N01 maquina_1: livre, seq=66, OFFLINE",
        "22:55:08 N02 maquina_2: livre, seq=77, OFFLINE",
        "22:55:08 N03 maquina_3: OCUPADA, seq=4, OFFLINE",
    ]

    def test_linhas_de_partida_nao_contam_como_nos_nem_como_offline(self):
        r = analisar(self.PARTIDA + [quadro("22:55:13", 2, 3), quadro("22:55:14", 1, 18)])
        self.assertEqual(sorted(r["nos"]), [1, 2])  # o N03 nunca falou
        for no in r["nos"].values():
            self.assertEqual((no["offline"], no["reinicios"], no["quadros"]), (0, 0, 1))

    def test_partida_com_seq_antigo_nao_vira_reinicio(self):
        r = analisar(self.PARTIDA + [quadro("22:55:13", 2, 3), quadro("22:55:28", 2, 4)])
        self.assertEqual(r["nos"][2]["reinicios"], 0)
        self.assertEqual(r["nos"][2]["perdidos"], 0)

    def test_no_que_so_aparece_na_partida_nao_conta_como_presente(self):
        r = analisar(self.PARTIDA + [quadro("22:55:14", 1, 18)])
        texto, ok = formatar(r, nos_esperados=[1, 2])
        self.assertFalse(ok)
        self.assertRegex(texto, r"P1: FALHOU.*N02")

    def test_no_que_falou_e_depois_cai_ainda_conta_offline(self):
        r = analisar(self.PARTIDA + [
            quadro("22:55:13", 2, 3),
            quadro("22:57:00", 2, 3, situacao="OFFLINE"),
        ])
        self.assertEqual(r["nos"][2]["offline"], 1)

    def test_log_so_com_a_partida_nao_tem_nenhum_no(self):
        r = analisar(self.PARTIDA)
        self.assertEqual(r["nos"], {})
        _, ok = formatar(r)
        self.assertFalse(ok)  # nenhum quadro: o teste não aconteceu


class LogRealDaPonteTests(unittest.TestCase):
    def test_eventos_impressos_pelo_log_da_ponte_sao_contados(self):
        # Prova de ponta a ponta: o que server.bridge.log escreve é o que o analisa_log procura.
        from server.bridge import log

        saida = io.StringIO()
        with patch("sys.stderr", saida):
            log("lendo /dev/ttyACM0")
            log("quadro ignorado (lixo): 'x'")
            log("erro ao gravar N02 no Mongo (RuntimeError)")
            log("serial muda há 9 s; reiniciando a placa (reinício nº 1)")
        r = analisar(saida.getvalue().splitlines())
        self.assertEqual(
            (r["aberturas"], r["ignorados"], r["erros_mongo"], r["vigia"]), (1, 1, 1, 1))


class LinhaDeComandoTests(unittest.TestCase):
    def rodar(self, linhas, *opcoes):
        import os
        import tempfile

        with tempfile.TemporaryDirectory() as pasta:
            arquivo = os.path.join(pasta, "teste.log")
            with open(arquivo, "w", encoding="utf-8") as f:
                f.write("\n".join(linhas) + "\n")
            saida = io.StringIO()
            codigo = main([arquivo, *opcoes], saida=saida)
        return codigo, saida.getvalue()

    def test_opcao_nos_reprova_quando_falta_um(self):
        codigo, texto = self.rodar(log_de_duas_horas(nos=(1,)), "--nos", "1,2")
        self.assertEqual(codigo, 1, texto)

    def test_opcao_duracao_min_em_minutos(self):
        codigo, _ = self.rodar(log_de_duas_horas(), "--duracao-min", "120")
        self.assertEqual(codigo, 0)
        codigo, _ = self.rodar(log_de_duas_horas(), "--duracao-min", "600")
        self.assertEqual(codigo, 1)

    def test_nos_invalido_e_recusado(self):
        with self.assertRaises(SystemExit):
            self.rodar(log_de_duas_horas(), "--nos", "um,dois")


if __name__ == "__main__":
    unittest.main()
