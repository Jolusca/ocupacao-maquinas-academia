# Testes de resiliência da ponte para teste prolongado (8 a 12 h): Mongo que cai e volta, serial
# que entrega linha cortada, vigia que não reinicia a placa em laço, log com hora e argumentos
# inválidos. Sem serial e sem banco de verdade.
# Rode na raiz do repositório: python3 -m unittest server.test_ponte_resiliencia -v

import argparse
import io
import unittest
from itertools import islice
from unittest.mock import patch

from server.bridge import (
    MongoSink,
    SinkComTela,
    executar,
    iniciar_api,
    linhas_serial,
    log,
    marcar_nos_offline,
    validar_argumentos,
)
from server.bridge_core import Atualizacao, RastreadorNos
from server.frame_parser import Frame
from server.test_bridge import RelogioFalso, SerialFalsa, SerialQueCai, em


class ColecaoQueCai:
    # Coleção que lança erro enquanto "fora" for verdadeiro e conta as tentativas.
    def __init__(self):
        self.fora = False
        self.tentativas = []
        self.upserts = []
        self.insercoes = []

    def update_one(self, filtro, mudanca, upsert=False):
        self.tentativas.append("update")
        if self.fora:
            raise RuntimeError("banco fora do ar")
        self.upserts.append((filtro, mudanca, upsert))

    def insert_one(self, doc):
        self.tentativas.append("insert")
        if self.fora:
            raise RuntimeError("banco fora do ar")
        self.insercoes.append(doc)


class RegravacaoTests(unittest.TestCase):
    # Com o Atlas fora, a ponte não pode jogar fora o que não conseguiu gravar: guarda numa fila
    # limitada e regrava em ordem quando o banco volta (senão o histórico ficaria com buraco e
    # `nodes` com o estado errado para sempre).

    def setUp(self):
        self.agora = [0.0]
        self.nos, self.tel = ColecaoQueCai(), ColecaoQueCai()
        self.sink = MongoSink({"nodes": self.nos, "telemetry": self.tel}, relogio=lambda: self.agora[0])
        self.rastreador = RastreadorNos()
        patcher = patch("server.bridge.log")
        self.log = patcher.start()
        self.addCleanup(patcher.stop)

    def fora(self, valor):
        self.nos.fora = self.tel.fora = valor

    def test_banco_no_ar_nao_deixa_pendencia(self):
        self.sink.aplicar(self.rastreador.receber(Frame(2, 1, 4), em(0)))
        self.assertEqual(self.sink.pendentes, 0)
        self.assertEqual(len(self.tel.insercoes), 1)

    def test_o_que_falhou_fica_pendente_e_e_regravado_quando_o_banco_volta(self):
        self.fora(True)
        self.sink.aplicar(self.rastreador.receber(Frame(2, 1, 4), em(0)))
        self.assertEqual(self.sink.pendentes, 1)
        self.assertEqual(self.tel.insercoes, [])
        self.fora(False)
        self.agora[0] = 100.0
        self.sink.reenviar()  # sem nenhum quadro novo: a recuperação não depende de tráfego
        self.assertEqual(self.sink.pendentes, 0)
        self.assertEqual([d["state"] for d in self.tel.insercoes], [1])
        self.assertEqual(self.nos.upserts[-1][1]["$set"]["state"], 1)

    def test_a_ordem_das_mudancas_e_preservada(self):
        self.fora(True)
        self.sink.aplicar(self.rastreador.receber(Frame(2, 1, 4), em(0)))
        self.sink.aplicar(self.rastreador.receber(Frame(2, 0, 5), em(10)))
        self.fora(False)
        self.agora[0] = 100.0
        self.sink.aplicar(self.rastreador.receber(Frame(2, 1, 6), em(20)))
        self.assertEqual([d["state"] for d in self.tel.insercoes], [1, 0, 1])
        self.assertEqual(self.sink.pendentes, 0)

    def test_nao_tenta_de_novo_antes_do_intervalo(self):
        self.fora(True)
        self.sink.aplicar(self.rastreador.receber(Frame(2, 1, 4), em(0)))
        antes = len(self.nos.tentativas)
        self.agora[0] = 1.0
        self.sink.reenviar()
        self.assertEqual(len(self.nos.tentativas), antes)  # ainda dentro dos 2 s de espera
        self.agora[0] = 2.0
        self.sink.reenviar()
        self.assertEqual(len(self.nos.tentativas), antes + 1)

    def test_o_intervalo_cresce_mas_tem_teto(self):
        self.fora(True)
        self.sink.aplicar(self.rastreador.receber(Frame(2, 1, 4), em(0)))
        instantes = []
        for segundo in range(1, 400):
            self.agora[0] = float(segundo)
            antes = len(self.nos.tentativas)
            self.sink.reenviar()
            if len(self.nos.tentativas) > antes:
                instantes.append(segundo)
        intervalos = [b - a for a, b in zip(instantes, instantes[1:])]
        self.assertGreater(max(intervalos), min(intervalos))  # cresce
        self.assertLessEqual(max(intervalos), 30)  # mas nunca passa de 30 s

    def test_fila_cheia_descarta_a_mais_antiga_e_avisa(self):
        sink = MongoSink({"nodes": self.nos, "telemetry": self.tel},
                         relogio=lambda: self.agora[0], max_pendentes=3)
        self.fora(True)
        for i in range(5):
            sink.aplicar(self.rastreador.receber(Frame(2, i % 2, i + 1), em(i)))
        self.assertEqual(sink.pendentes, 3)
        textos = " ".join(str(c.args[0]) for c in self.log.call_args_list)
        self.assertIn("fila cheia", textos)

    def test_o_aviso_de_erro_mantem_o_formato_que_o_analisa_log_procura(self):
        self.fora(True)
        self.sink.aplicar(self.rastreador.receber(Frame(2, 1, 4), em(0)))
        self.log.assert_any_call("erro ao gravar N02 no Mongo (RuntimeError)")

    def test_avisa_quando_o_banco_volta(self):
        self.fora(True)
        self.sink.aplicar(self.rastreador.receber(Frame(2, 1, 4), em(0)))
        self.fora(False)
        self.agora[0] = 100.0
        self.sink.reenviar()
        textos = " ".join(str(c.args[0]) for c in self.log.call_args_list)
        self.assertIn("voltou", textos)

    def test_depois_de_recuperar_o_intervalo_recomeca_em_2_s(self):
        # Duas falhas (espera de 2 s e de 4 s), o banco volta, e uma queda nova: a espera deve
        # recomecar em 2 s, não continuar de onde parou (8 s).
        self.fora(True)
        self.sink.aplicar(self.rastreador.receber(Frame(2, 1, 4), em(0)))
        self.agora[0] = 2.0
        self.sink.reenviar()  # segunda falha: próxima tentativa só aos 6 s
        self.fora(False)
        self.agora[0] = 6.0
        self.sink.reenviar()
        self.assertEqual(self.sink.pendentes, 0)
        self.fora(True)
        self.agora[0] = 10.0
        self.sink.aplicar(self.rastreador.receber(Frame(2, 0, 5), em(10)))  # cai de novo
        antes = len(self.nos.tentativas)
        self.agora[0] = 11.0
        self.sink.reenviar()
        self.assertEqual(len(self.nos.tentativas), antes)  # ainda dentro dos 2 s
        self.agora[0] = 12.0
        self.sink.reenviar()
        self.assertEqual(len(self.nos.tentativas), antes + 1)

    def test_o_aviso_de_que_o_banco_voltou_sai_uma_vez_so(self):
        self.fora(True)
        self.sink.aplicar(self.rastreador.receber(Frame(2, 1, 4), em(0)))
        self.fora(False)
        self.agora[0] = 100.0
        self.sink.reenviar()
        self.sink.aplicar(self.rastreador.receber(Frame(2, 0, 5), em(101)))  # grava direto
        avisos = [c for c in self.log.call_args_list if "voltou" in str(c.args[0])]
        self.assertEqual(len(avisos), 1)

    def test_estado_do_mongo_para_o_health(self):
        # A API mostra isto em /health: a página avisa "banco indisponível" em vez de parecer tudo bem.
        from datetime import datetime, timezone

        instantes = iter([datetime(2026, 11, 28, 20, 0, 0, tzinfo=timezone.utc),
                          datetime(2026, 11, 28, 20, 5, 0, tzinfo=timezone.utc)])
        sink = MongoSink({"nodes": self.nos, "telemetry": self.tel},
                         relogio=lambda: self.agora[0], agora=lambda: next(instantes))
        self.assertEqual(sink.estado(), {"ok": True, "pendentes": 0, "falhando_desde": None})
        self.fora(True)
        sink.aplicar(self.rastreador.receber(Frame(2, 1, 4), em(0)))
        self.agora[0] = 2.0
        sink.reenviar()  # segunda falha: o "desde" continua sendo o da primeira
        estado = sink.estado()
        self.assertFalse(estado["ok"])
        self.assertEqual(estado["pendentes"], 1)
        self.assertEqual(estado["falhando_desde"], "2026-11-28T20:00:00+00:00")
        self.fora(False)
        self.agora[0] = 100.0
        sink.reenviar()
        self.assertEqual(sink.estado(), {"ok": True, "pendentes": 0, "falhando_desde": None})

    def test_o_laco_principal_chama_reenviar_a_cada_volta(self):
        class Destino:
            def __init__(self):
                self.reenvios = 0

            def aplicar(self, a):
                pass

            def reenviar(self):
                self.reenvios += 1

        destino = Destino()
        executar([None, None, "N02,1,1"], RastreadorNos(), SinkComTela(destino, destino), relogio=lambda: em(0))
        self.assertEqual(destino.reenvios, 3)


class IniciarApiTests(unittest.TestCase):
    # O main liga a API ao destino; sem teste, esquecer de passar o estado do banco passaria batido.
    def servir(self, sink):
        args = argparse.Namespace(api_host="127.0.0.1", api_porta=0)
        with patch("server.bridge.log"):
            servidor = iniciar_api(args, RastreadorNos(), sink)
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        return f"http://127.0.0.1:{servidor.server_address[1]}"

    def test_o_health_mostra_o_estado_do_banco_quando_ha_banco(self):
        from server.test_api import pedir

        class Destino:
            def aplicar(self, a):
                pass

            def estado(self):
                return {"ok": False, "pendentes": 2, "falhando_desde": None}

        base = self.servir(SinkComTela(Destino(), Destino()))
        codigo, corpo, _ = pedir(f"{base}/health")
        self.assertEqual(corpo["mongo"], {"ok": False, "pendentes": 2, "falhando_desde": None})

    def test_sem_banco_o_health_fica_simples(self):
        from server.bridge import TelaSink
        from server.test_api import pedir

        base = self.servir(TelaSink())
        codigo, corpo, _ = pedir(f"{base}/health")
        self.assertEqual(corpo, {"ok": True})


class LogComHoraTests(unittest.TestCase):
    def test_log_comeca_com_a_hora_para_o_analisa_log_achar_os_eventos(self):
        saida = io.StringIO()
        with patch("sys.stderr", saida):
            log("lendo /dev/ttyACM0")
        self.assertRegex(saida.getvalue(), r"^\d\d:\d\d:\d\d lendo /dev/ttyACM0\n$")


class SerialRobustaTests(unittest.TestCase):
    def setUp(self):
        patcher = patch("server.bridge.log")
        self.log = patcher.start()
        self.addCleanup(patcher.stop)

    def montar(self, roteiro, silencio_s=8.0, abrir=None, porta="/dev/falsa"):
        relogio = RelogioFalso()
        serial_falsa = SerialFalsa(relogio, roteiro)
        gerador = linhas_serial(
            porta, silencio_s=silencio_s, abrir=abrir or (lambda p: serial_falsa),
            relogio=relogio, dormir=lambda s: None,
        )
        return serial_falsa, gerador

    def test_linha_cortada_pelo_timeout_e_remontada(self):
        # readline() pode devolver "N02,1,1" e, na volta seguinte, "7\n": vira UM quadro N02,1,17.
        _, gerador = self.montar([b"N02,1,1", b"7\n", b"N02,0,18\n"])
        self.assertEqual(list(islice(gerador, 2)), ["N02,1,17\n", "N02,0,18\n"])

    def test_pedaco_sem_fim_de_linha_nao_e_entregue_como_quadro(self):
        _, gerador = self.montar([b"N02,1,1", b""])
        itens = list(islice(gerador, 3))
        self.assertNotIn("N02,1,1", itens)

    def test_lixo_sem_quebra_de_linha_e_descartado_sem_estourar_a_memoria(self):
        roteiro = [b"x" * 1000] * 5 + [b"resto\n", b"N02,0,5\n"]
        _, gerador = self.montar(roteiro)
        self.assertEqual(list(islice(gerador, 1)), ["N02,0,5\n"])

    def test_a_serial_e_fechada_quando_a_porta_cai(self):
        relogio = RelogioFalso()

        class Fechavel(SerialQueCai):
            fechada = False

            def close(self):
                self.fechada = True

        primeira = Fechavel(relogio, [b"# up=1\n"])
        portas = iter([primeira, SerialFalsa(relogio, [])])
        gerador = linhas_serial("/dev/falsa", silencio_s=0, abrir=lambda p: next(portas),
                                relogio=relogio, dormir=lambda s: None)
        list(islice(gerador, 4))
        self.assertTrue(primeira.fechada)

    def test_porta_que_nao_abre_nao_enche_o_log(self):
        def abrir(porta):
            raise OSError("porta sumiu")

        _, gerador = self.montar([], abrir=abrir)
        list(islice(gerador, 70))
        avisos = [c for c in self.log.call_args_list if "serial indisponível" in str(c.args[0])]
        self.assertEqual(len(avisos), 3)  # na 1ª, na 31ª e na 61ª tentativa

    def test_placa_morta_nao_e_reiniciada_em_laco(self):
        # Reinícios a cada 30 s para sempre (120 por hora) não ajudam: o intervalo dobra até 5 min.
        placa, gerador = self.montar([])
        list(islice(gerador, 1200))  # 600 s de silêncio contínuo
        reinicios = len(placa.eventos) // 2
        self.assertEqual(reinicios, 5)  # aos 8, 38, 98, 218 e 458 s

    def test_o_intervalo_volta_ao_normal_quando_a_placa_fala(self):
        # Silêncio -> reinício -> a placa fala -> silêncio de novo: o intervalo recomeça em 30 s.
        # Em 150 s: reinícios aos 8, 38, 68 e 128 s. Sem a volta ao normal depois que a placa
        # falou (8,5 s) seriam só 3 (aos 8, 38 e 98 s), porque o intervalo já teria dobrado.
        roteiro = [b""] * 16 + [b"# boot\n"] + [b"# up=1\n", b""] * 5
        placa, gerador = self.montar(roteiro)
        list(islice(gerador, 300))  # 150 s no total
        self.assertEqual(len(placa.eventos) // 2, 4)


class ValidarArgumentosTests(unittest.TestCase):
    def args(self, **mudancas):
        base = dict(simular=False, dry_run=False, silencio=8.0, offline_apos=60.0, api_porta=8000)
        base.update(mudancas)
        return argparse.Namespace(**base)

    def test_argumentos_normais_passam(self):
        validar_argumentos(self.args())
        validar_argumentos(self.args(simular=True, dry_run=True))

    def test_simular_sem_dry_run_e_recusado_para_nao_sujar_o_banco(self):
        with self.assertRaises(SystemExit) as erro:
            validar_argumentos(self.args(simular=True))
        self.assertIn("--dry-run", str(erro.exception))

    def test_silencio_negativo_e_recusado(self):
        with self.assertRaises(SystemExit):
            validar_argumentos(self.args(silencio=-1))

    def test_offline_apos_precisa_ser_positivo(self):
        with self.assertRaises(SystemExit):
            validar_argumentos(self.args(offline_apos=0))

    def test_porta_da_api_fora_da_faixa(self):
        for porta in (0, 70000):
            with self.assertRaises(SystemExit):
                validar_argumentos(self.args(api_porta=porta))


class PartidaTests(unittest.TestCase):
    def test_nome_da_maquina_gravado_no_banco_e_mantido_ao_reiniciar(self):
        doc = {"node": 2, "name": "supino", "state": 1, "seq": 9, "online": True}
        sem_nome = RastreadorNos()
        sem_nome.carregar([doc])
        self.assertEqual(sem_nome.snapshot()[0]["name"], "supino")
        com_nome = RastreadorNos(nomes={2: "leg press"})
        com_nome.carregar([doc])
        self.assertEqual(com_nome.snapshot()[0]["name"], "leg press")  # o --nome vence o banco

    def test_nos_carregados_do_banco_sao_gravados_como_offline_ao_iniciar(self):
        class Destino:
            def __init__(self):
                self.recebidas = []

            def aplicar(self, a):
                self.recebidas.append(a)

        rastreador = RastreadorNos()
        rastreador.carregar([
            {"node": 1, "name": "a", "state": 0, "seq": 1, "online": True},
            {"node": 2, "name": "b", "state": 1, "seq": 2, "online": True},
        ], agora=em(0))
        destino = Destino()
        self.assertEqual(marcar_nos_offline(destino, rastreador), 2)
        self.assertTrue(all(isinstance(a, Atualizacao) for a in destino.recebidas))
        self.assertEqual([a.no["online"] for a in destino.recebidas], [False, False])
        self.assertTrue(all(a.telemetria is None for a in destino.recebidas))

    def test_sem_nada_carregado_nao_grava_nada(self):
        class Destino:
            def aplicar(self, a):
                raise AssertionError("não devia gravar")

        self.assertEqual(marcar_nos_offline(Destino(), RastreadorNos()), 0)


if __name__ == "__main__":
    unittest.main()
