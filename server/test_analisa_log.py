# Testa a análise do log da ponte (teste prolongado) sem arquivo e sem relógio.
# Rode na raiz do repositório (pasta ocupacao-maquinas-academia):
# python3 -m unittest server.test_analisa_log -v

import io
import tempfile
import unittest
from pathlib import Path

from server.analisa_log import analisar, formatar, main


def quadro(hora, no, seq, estado="livre", situacao="online", marca=""):
    return f"{hora} N{no:02d} maquina_{no}: {estado}, seq={seq}, {situacao}{marca}"


class ContagemTests(unittest.TestCase):
    def test_log_vazio_nao_tem_no_nem_duracao(self):
        r = analisar([])
        self.assertEqual(r["nos"], {})
        self.assertEqual(r["duracao_s"], 0)

    def test_quadros_em_sequencia_nao_tem_perda(self):
        r = analisar([quadro("10:00:00", 2, 1), quadro("10:00:15", 2, 2), quadro("10:00:30", 2, 3)])
        no = r["nos"][2]
        self.assertEqual((no["quadros"], no["perdidos"], no["reinicios"]), (3, 0, 0))
        self.assertEqual(r["duracao_s"], 30)

    def test_salto_de_seq_conta_quadros_perdidos(self):
        r = analisar([quadro("10:00:00", 2, 1), quadro("10:00:15", 2, 5)])
        no = r["nos"][2]
        self.assertEqual(no["perdidos"], 3)
        self.assertEqual(no["quadros"], 2)
        self.assertAlmostEqual(no["perda_pct"], 100 * 3 / 5)

    def test_seq_repetido_e_reenvio_e_nao_conta_como_quadro(self):
        r = analisar([quadro("10:00:00", 2, 7), quadro("10:00:01", 2, 7), quadro("10:00:15", 2, 8)])
        no = r["nos"][2]
        self.assertEqual((no["quadros"], no["repetidos"], no["perdidos"]), (2, 1, 0))

    def test_seq_que_volta_para_zero_e_reinicio_da_placa(self):
        r = analisar([quadro("10:00:00", 2, 40), quadro("10:00:15", 2, 0)])
        no = r["nos"][2]
        self.assertEqual(no["reinicios"], 1)
        self.assertEqual(no["perdidos"], 0)

    def test_volta_do_contador_depois_de_65535_nao_e_reinicio(self):
        r = analisar([quadro("10:00:00", 2, 65535), quadro("10:00:15", 2, 0)])
        no = r["nos"][2]
        self.assertEqual((no["reinicios"], no["perdidos"]), (0, 0))

    def test_volta_do_contador_com_quadros_perdidos_no_fim(self):
        r = analisar([quadro("10:00:00", 2, 65534), quadro("10:00:15", 2, 1)])
        no = r["nos"][2]
        self.assertEqual((no["reinicios"], no["perdidos"]), (0, 2))

    def test_mudanca_de_estado_e_contada_mas_nao_o_primeiro_quadro(self):
        r = analisar([
            quadro("10:00:00", 2, 1, "livre", marca=" [+telemetry]"),
            quadro("10:00:15", 2, 2, "livre"),
            quadro("10:00:20", 2, 3, "OCUPADA", marca=" [+telemetry]"),
            quadro("10:01:40", 2, 4, "livre", marca=" [+telemetry]"),
        ])
        self.assertEqual(r["nos"][2]["mudancas"], 2)

    def test_nos_sao_independentes(self):
        r = analisar([quadro("10:00:00", 1, 1), quadro("10:00:01", 2, 9), quadro("10:00:15", 1, 2)])
        self.assertEqual(r["nos"][1]["quadros"], 2)
        self.assertEqual(r["nos"][2]["quadros"], 1)

    def test_episodio_offline_tem_duracao_ate_voltar(self):
        r = analisar([
            quadro("10:00:00", 2, 1),
            quadro("10:01:10", 2, 1, situacao="OFFLINE"),
            quadro("10:03:10", 2, 2),
        ])
        no = r["nos"][2]
        self.assertEqual(no["offline"], 1)
        self.assertEqual(no["offline_total_s"], 120)

    def test_offline_que_nao_voltou_conta_ate_o_fim_do_log(self):
        r = analisar([
            quadro("10:00:00", 2, 1),
            quadro("10:01:10", 2, 1, situacao="OFFLINE"),
            quadro("10:02:10", 1, 5),
        ])
        no = r["nos"][2]
        self.assertEqual((no["offline"], no["offline_total_s"]), (1, 60))

    def test_maior_intervalo_entre_quadros_novos(self):
        r = analisar([quadro("10:00:00", 2, 1), quadro("10:00:15", 2, 2), quadro("10:01:15", 2, 3)])
        self.assertEqual(r["nos"][2]["maior_intervalo_s"], 60)

    def test_virada_da_meia_noite(self):
        r = analisar([quadro("23:59:50", 2, 1), quadro("00:00:05", 2, 2)])
        self.assertEqual(r["duracao_s"], 15)
        self.assertEqual(r["nos"][2]["maior_intervalo_s"], 15)

    def test_hora_dupla_na_linha_e_aceita(self):
        r = analisar(["17:28:03 " + quadro("17:28:03", 2, 0)])
        self.assertEqual(r["nos"][2]["quadros"], 1)


class EventosDaPonteTests(unittest.TestCase):
    def test_conta_avisos_do_vigia_aberturas_de_porta_e_erros(self):
        r = analisar([
            "10:00:00 lendo /dev/ttyACM0",
            "10:00:09 serial muda há 8 s; reiniciando a placa (reinício nº 1)",
            "10:00:20 lendo /dev/ttyACM0",
            "10:00:30 erro ao gravar N02 no Mongo (ServerSelectionTimeoutError)",
            "10:00:31 quadro ignorado (Esperado N<dois dígitos>): 'ld:Sep 19 2022'",
        ])
        self.assertEqual(r["vigia"], 1)
        self.assertEqual(r["aberturas"], 2)
        self.assertEqual(r["erros_mongo"], 1)
        self.assertEqual(r["ignorados"], 1)

    def test_linhas_estranhas_sao_ignoradas(self):
        r = analisar(["", "lixo qualquer", "# up=3"])
        self.assertEqual(r["nos"], {})


class VereditoTests(unittest.TestCase):
    def limpo(self):
        return analisar([quadro("10:00:00", 2, 1), quadro("10:00:15", 2, 2)])

    def test_log_limpo_passa(self):
        texto, ok = formatar(self.limpo())
        self.assertTrue(ok)
        self.assertNotIn("FALHOU", texto)

    def test_reinicio_reprova_c1(self):
        r = analisar([quadro("10:00:00", 2, 40), quadro("10:00:15", 2, 0)])
        texto, ok = formatar(r)
        self.assertFalse(ok)
        self.assertRegex(texto, r"C1.*FALHOU")

    def test_aviso_do_vigia_reprova_c2(self):
        r = analisar([quadro("10:00:00", 2, 1),
                      "10:00:09 serial muda há 8 s; reiniciando a placa (reinício nº 1)"])
        texto, ok = formatar(r)
        self.assertFalse(ok)
        self.assertRegex(texto, r"C2.*FALHOU")

    def test_offline_reprova_c4(self):
        r = analisar([quadro("10:00:00", 2, 1), quadro("10:01:10", 2, 1, situacao="OFFLINE")])
        texto, ok = formatar(r)
        self.assertFalse(ok)
        self.assertRegex(texto, r"C4.*FALHOU")

    def test_perda_acima_do_limite_reprova_c5(self):
        r = analisar([quadro("10:00:00", 2, 1), quadro("10:00:15", 2, 3)])  # 1 perdido de 3
        texto, ok = formatar(r, limite_perda=5.0)
        self.assertFalse(ok)
        self.assertRegex(texto, r"C5.*FALHOU")

    def test_perda_dentro_do_limite_passa_c5(self):
        r = analisar([quadro("10:00:00", 2, 1), quadro("10:00:15", 2, 3)])
        texto, ok = formatar(r, limite_perda=50.0)
        self.assertTrue(ok)

    def test_perda_exatamente_no_limite_ainda_passa(self):
        r = analisar([quadro("10:00:00", 2, 1), quadro("10:00:15", 2, 4)])  # 2 perdidos de 4
        self.assertEqual(r["nos"][2]["perda_pct"], 50.0)
        texto, ok = formatar(r, limite_perda=50.0)
        self.assertTrue(ok)

    def test_mudanca_de_estado_so_reprova_com_alvo_parado(self):
        r = analisar([quadro("10:00:00", 2, 1), quadro("10:00:15", 2, 2, "OCUPADA")])
        texto, ok = formatar(r)
        self.assertTrue(ok)
        self.assertRegex(texto, r"C3.*CONFERIR")
        texto, ok = formatar(r, alvo_parado=True)
        self.assertFalse(ok)
        self.assertRegex(texto, r"C3.*FALHOU")

    def test_log_sem_nenhum_quadro_nao_aprova(self):
        texto, ok = formatar(analisar(["10:00:00 lendo /dev/ttyACM0"]))
        self.assertFalse(ok)
        self.assertIn("nenhum quadro", texto)


class LinhaDeComandoTests(unittest.TestCase):
    def rodar(self, linhas, *args):
        with tempfile.TemporaryDirectory() as pasta:
            arq = Path(pasta) / "teste.log"
            arq.write_text("\n".join(linhas) + "\n", encoding="utf-8")
            saida = io.StringIO()
            codigo = main([str(arq), *args], saida=saida)
        return codigo, saida.getvalue()

    def test_codigo_zero_quando_tudo_passa(self):
        codigo, texto = self.rodar([quadro("10:00:00", 2, 1), quadro("10:00:15", 2, 2)])
        self.assertEqual(codigo, 0)
        self.assertIn("N02", texto)

    def test_codigo_um_quando_algo_falha(self):
        codigo, _ = self.rodar([quadro("10:00:00", 2, 40), quadro("10:00:15", 2, 0)])
        self.assertEqual(codigo, 1)

    def test_aceita_limite_de_perda_e_alvo_parado(self):
        linhas = [quadro("10:00:00", 2, 1), quadro("10:00:15", 2, 3)]
        self.assertEqual(self.rodar(linhas, "--limite-perda", "50")[0], 0)
        self.assertEqual(self.rodar(linhas, "--limite-perda", "1")[0], 1)

    def test_arquivo_que_nao_existe_da_erro_claro(self):
        with self.assertRaises(SystemExit):
            main(["/nao/existe.log"], saida=io.StringIO())


if __name__ == "__main__":
    unittest.main()
