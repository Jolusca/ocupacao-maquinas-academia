# Testa a lógica da ponte sem serial e sem banco.
# Rode na raiz do repositório (pasta ocupacao-maquinas-academia):
# python3 -m unittest server.test_bridge -v

import io
import unittest
from datetime import datetime, timedelta, timezone
from itertools import islice
from unittest.mock import patch

from server.bridge import (
    MongoSink,
    SinkComTela,
    carregar_estado_anterior,
    executar,
    linhas_serial,
    montar_uri,
    reiniciar_placa,
)
from server.bridge_core import RastreadorNos, linha_para_quadro
from server.frame_parser import Frame, FrameFormatError, FrameRangeError

T0 = datetime(2026, 11, 25, 12, 0, 0, tzinfo=timezone.utc)


def em(segundos):
    return T0 + timedelta(seconds=segundos)


class RelogioFalso:
    # Relógio de mentira: só anda quando a serial falsa "espera" (cada readline gasta 0,5 s,
    # o timeout real da ponte), então o teste simula minutos de silêncio sem esperar nada.
    def __init__(self):
        self.agora_s = 0.0

    def __call__(self):
        return self.agora_s


class SerialFalsa:
    # Cada readline() gasta 0,5 s e devolve o próximo item do roteiro (b"" = nada chegou).
    # Acabado o roteiro, devolve silêncio para sempre. Guarda os movimentos de DTR/RTS.
    def __init__(self, relogio, roteiro):
        self.relogio = relogio
        self.roteiro = list(roteiro)
        self.dtr = True
        self._rts = True
        self.eventos = []

    @property
    def rts(self):
        return self._rts

    @rts.setter
    def rts(self, valor):
        self._rts = valor
        self.eventos.append(("rts", valor, self.dtr))

    def readline(self):
        self.relogio.agora_s += 0.5
        return self.roteiro.pop(0) if self.roteiro else b""


class SerialQueCai(SerialFalsa):
    # Fala até acabar o roteiro e então "perde a conexão" (placa desplugada).
    def readline(self):
        self.relogio.agora_s += 0.5
        if not self.roteiro:
            raise OSError("porta sumiu")
        return self.roteiro.pop(0)


class VigiaDeSilencioTests(unittest.TestCase):
    # O firmware imprime uma linha de log por segundo. Silêncio total por vários segundos
    # significa serial muda (ou placa travada): a ponte reinicia a placa em vez de ficar
    # esperando para sempre, com todos os nós aparecendo offline.

    def setUp(self):
        patcher = patch("server.bridge.log")
        patcher.start()
        self.addCleanup(patcher.stop)

    def montar(self, roteiro, silencio_s=8.0, abrir=None):
        relogio = RelogioFalso()
        serial_falsa = SerialFalsa(relogio, roteiro)
        gerador = linhas_serial(
            "/dev/falsa",
            silencio_s=silencio_s,
            abrir=abrir or (lambda porta: serial_falsa),
            relogio=relogio,
            dormir=lambda segundos: None,
        )
        return serial_falsa, gerador

    def test_reiniciar_placa_solta_dtr_e_pulsa_rts(self):
        relogio = RelogioFalso()
        placa = SerialFalsa(relogio, [])
        esperas = []
        reiniciar_placa(placa, dormir=esperas.append)
        # DTR solto (senão a placa entraria no modo de gravação) e RTS em baixo por 0,1 s.
        self.assertEqual(placa.eventos, [("rts", True, False), ("rts", False, False)])
        self.assertEqual(esperas, [0.1])

    def test_silencio_longo_reinicia_a_placa(self):
        placa, gerador = self.montar([])
        list(islice(gerador, 15))  # 7,5 s sem nada: ainda dentro do limite de 8 s
        self.assertEqual(placa.eventos, [])
        list(islice(gerador, 2))  # passou de 8 s
        self.assertEqual(placa.eventos, [("rts", True, False), ("rts", False, False)])

    def test_placa_que_fala_nunca_e_reiniciada(self):
        # uma linha de log por segundo (e uma leitura vazia entre elas): sem silêncio de 8 s
        roteiro = [b"# up=1 dist=190 filt=190 estado=0\n", b""] * 60
        placa, gerador = self.montar(roteiro)
        list(islice(gerador, 120))
        self.assertEqual(placa.eventos, [])

    def test_silencio_zero_desliga_o_vigia(self):
        placa, gerador = self.montar([], silencio_s=0)
        list(islice(gerador, 400))
        self.assertEqual(placa.eventos, [])

    def test_nao_reinicia_em_sequencia(self):
        # Reiniciar de novo logo depois só atrapalha: espera 30 s entre reinícios.
        placa, gerador = self.montar([])
        list(islice(gerador, 70))  # 35 s de silêncio contínuo
        self.assertEqual(len(placa.eventos), 2)  # um reinício (dois movimentos de RTS)
        list(islice(gerador, 20))  # chega a 45 s: já passaram 30 s do primeiro
        self.assertEqual(len(placa.eventos), 4)  # o segundo reinício

    def test_depois_de_reiniciar_da_tempo_para_a_placa_voltar(self):
        # Silêncio, reinício, e a placa volta a falar: não pode haver um segundo reinício.
        roteiro = [b""] * 19 + [b"# boot papel=coletor\n"] + [b"# up=1\n", b""] * 40
        placa, gerador = self.montar(roteiro)
        list(islice(gerador, 100))  # exatamente o roteiro: depois dele o silêncio seria de verdade
        self.assertEqual(len(placa.eventos), 2)

    def test_o_cronometro_do_silencio_recomeca_depois_do_reinicio(self):
        # Com limite de 60 s: reinicia aos 60 s e só pode reiniciar de novo depois de MAIS 60 s
        # de silêncio (aos 120 s). Aos 100 s ainda não: a placa estava voltando.
        placa, gerador = self.montar([], silencio_s=60.0)
        list(islice(gerador, 200))  # 100 s de silêncio contínuo
        self.assertEqual(len(placa.eventos), 2)  # só o primeiro reinício

    def test_porta_reaberta_comeca_o_cronometro_do_zero(self):
        relogio = RelogioFalso()
        primeira = SerialQueCai(relogio, [b"# up=1\n", b""] * 20)  # fala por 20 s e cai
        segunda = SerialFalsa(relogio, [])  # reaberta, mas muda
        portas = iter([primeira, segunda])
        gerador = linhas_serial(
            "/dev/falsa",
            silencio_s=8.0,
            abrir=lambda porta: next(portas),
            relogio=relogio,
            dormir=lambda segundos: None,
        )
        list(islice(gerador, 41 + 10))  # 40 leituras, a queda e 5 s da porta nova
        self.assertEqual(segunda.eventos, [])  # a conta é desde a reabertura, não desde o início
        list(islice(gerador, 10))  # passam de 8 s de silêncio da porta nova
        self.assertEqual(len(segunda.eventos), 2)

    def test_as_linhas_que_chegam_sao_entregues(self):
        placa, gerador = self.montar([b"N02,1,17\n", b"# up=5\n"])
        itens = list(islice(gerador, 2))
        self.assertEqual(itens, ["N02,1,17\n", "# up=5\n"])

    def test_porta_que_some_e_volta_reabre_e_zera_o_cronometro(self):
        relogio = RelogioFalso()
        segunda = SerialFalsa(relogio, [b"# up=1\n", b""] * 20)
        tentativas = []

        def abrir(porta):
            tentativas.append(porta)
            if len(tentativas) == 1:
                raise OSError("porta sumiu")
            return segunda

        gerador = linhas_serial(
            "/dev/falsa", silencio_s=8.0, abrir=abrir, relogio=relogio, dormir=lambda s: None
        )
        itens = list(islice(gerador, 6))
        self.assertIsNone(itens[0])  # o erro vira uma volta sem linha, não derruba a ponte
        self.assertEqual(len(tentativas), 2)
        self.assertEqual(itens[1], "# up=1\n")
        self.assertEqual(segunda.eventos, [])


class LinhaParaQuadroTests(unittest.TestCase):
    def test_quadro_valido(self):
        self.assertEqual(linha_para_quadro("N02,1,17\r\n"), Frame(node=2, state=1, seq=17))

    def test_log_e_linha_vazia_sao_ignorados(self):
        self.assertIsNone(linha_para_quadro("# up=1234 rssi=-72"))
        self.assertIsNone(linha_para_quadro("   \n"))

    def test_lixo_levanta_erro_do_parser(self):
        with self.assertRaises(FrameFormatError):
            linha_para_quadro("ola mundo")
        with self.assertRaises(FrameRangeError):
            linha_para_quadro("N02,2,1")


class RastreadorTests(unittest.TestCase):
    def setUp(self):
        self.r = RastreadorNos(offline_apos_s=60)

    # --- estado anterior (carregado do Mongo quando a ponte reinicia) ---

    def anterior(self, node=2, state=1, seq=40, last_seen=None, **extra):
        # Um documento de "nodes" como a ponte o grava; o pymongo devolve a data sem fuso.
        doc = {"node": node, "name": f"maquina_{node}", "state": state, "seq": seq,
               "last_seen": last_seen or datetime(2026, 11, 25, 11, 59, 0), "online": True}
        doc.update(extra)
        return doc

    def test_carregar_mesmo_estado_nao_gera_telemetria_no_primeiro_quadro(self):
        self.assertEqual(self.r.carregar([self.anterior(state=1)]), 1)
        a = self.r.receber(Frame(2, 1, 41), em(0))
        self.assertIsNone(a.telemetria)  # reiniciar a ponte não é uma mudança de estado
        self.assertTrue(a.no["online"])
        self.assertEqual(a.no["seq"], 41)

    def test_carregar_estado_diferente_gera_telemetria(self):
        self.r.carregar([self.anterior(state=1)])
        a = self.r.receber(Frame(2, 0, 41), em(0))  # mudou enquanto a ponte estava parada
        self.assertEqual(a.telemetria, {"node": 2, "state": 0, "seq": 41, "ts": em(0)})

    def test_carregar_deixa_o_no_offline_ate_chegar_um_quadro(self):
        self.r.carregar([self.anterior(state=1)])
        doc = self.r.snapshot()[0]
        self.assertFalse(doc["online"])  # ainda não ouvimos o nó desde que a ponte iniciou
        self.assertEqual(doc["state"], 1)
        self.assertEqual(doc["seq"], 40)
        self.assertEqual(doc["last_seen"], datetime(2026, 11, 25, 11, 59, 0, tzinfo=timezone.utc))
        self.assertEqual(self.r.verificar_offline(em(1000)), [])  # e não avisa offline de novo

    def test_carregar_ignora_documentos_fora_do_formato(self):
        velhos = [
            {"name": "maquina_1", "ocupacao": True, "timestamp": datetime(2026, 11, 25)},  # simulador
            self.anterior(node=3, state=7),             # estado inválido
            self.anterior(node=4, seq="x"),             # seq inválido
            self.anterior(node=True, state=1),          # bool não é número de nó
            self.anterior(node=5, state=0, seq=9),      # este é válido
        ]
        self.assertEqual(self.r.carregar(velhos), 1)
        self.assertEqual([d["node"] for d in self.r.snapshot()], [5])

    def test_carregar_usa_a_data_atual_se_last_seen_faltar(self):
        doc = self.anterior(state=0)
        del doc["last_seen"]
        self.r.carregar([doc], agora=em(5))
        self.assertEqual(self.r.snapshot()[0]["last_seen"], em(5))

    def test_primeiro_quadro_cria_no_e_telemetria(self):
        a = self.r.receber(Frame(2, 0, 0), em(0))
        self.assertEqual(a.no["node"], 2)
        self.assertEqual(a.no["name"], "maquina_2")
        self.assertTrue(a.no["online"])
        self.assertEqual(a.telemetria, {"node": 2, "state": 0, "seq": 0, "ts": em(0)})

    def test_sinal_de_vida_so_atualiza_last_seen(self):
        self.r.receber(Frame(2, 1, 5), em(0))
        a = self.r.receber(Frame(2, 1, 6), em(15))
        self.assertIsNone(a.telemetria)
        self.assertEqual(a.no["last_seen"], em(15))
        self.assertEqual(a.no["seq"], 6)

    def test_mudanca_de_estado_gera_telemetria(self):
        self.r.receber(Frame(2, 0, 1), em(0))
        a = self.r.receber(Frame(2, 1, 2), em(3))
        self.assertEqual(a.telemetria["state"], 1)
        self.assertEqual(a.no["state"], 1)

    def test_seq_repetido_nao_gera_telemetria_nem_muda_estado(self):
        self.r.receber(Frame(2, 0, 1), em(0))
        self.r.receber(Frame(2, 1, 2), em(3))
        a = self.r.receber(Frame(2, 1, 2), em(4))  # retry do rádio
        self.assertIsNone(a.telemetria)
        self.assertEqual(a.no["last_seen"], em(4))

    def test_seq_que_da_a_volta_conta_como_novo(self):
        self.r.receber(Frame(2, 0, 65535), em(0))
        a = self.r.receber(Frame(2, 1, 0), em(1))
        self.assertIsNotNone(a.telemetria)

    def test_nos_sao_independentes(self):
        self.r.receber(Frame(2, 1, 7), em(0))
        a = self.r.receber(Frame(3, 1, 7), em(1))  # mesmo seq, outro nó: não é repetido
        self.assertIsNotNone(a.telemetria)

    def test_offline_depois_do_limite_e_uma_vez_so(self):
        self.r.receber(Frame(2, 1, 1), em(0))
        self.assertEqual(self.r.verificar_offline(em(60)), [])  # no limite ainda vale
        saidas = self.r.verificar_offline(em(61))
        self.assertEqual(len(saidas), 1)
        self.assertFalse(saidas[0].no["online"])
        self.assertEqual(saidas[0].no["state"], 1)  # guarda o último estado conhecido
        self.assertEqual(self.r.verificar_offline(em(120)), [])  # não repete o aviso

    def test_volta_a_ficar_online(self):
        self.r.receber(Frame(2, 1, 1), em(0))
        self.r.verificar_offline(em(100))
        a = self.r.receber(Frame(2, 1, 2), em(110))
        self.assertTrue(a.no["online"])

    def test_snapshot_ordenado_e_copia(self):
        self.r.receber(Frame(3, 1, 1), em(0))
        self.r.receber(Frame(2, 0, 1), em(0))
        lista = self.r.snapshot()
        self.assertEqual([d["node"] for d in lista], [2, 3])
        lista[0]["state"] = 99  # mexer na cópia não altera o rastreador
        self.assertEqual(self.r.snapshot()[0]["state"], 0)

    def test_historico_em_memoria_mais_recente_primeiro(self):
        self.r.receber(Frame(2, 0, 1), em(0))
        self.r.receber(Frame(2, 0, 2), em(15))  # sinal de vida: não entra no histórico
        self.r.receber(Frame(2, 1, 3), em(20))
        h = self.r.historico(2)
        self.assertEqual([d["state"] for d in h], [1, 0])
        self.assertEqual(len(self.r.historico(2, limite=1)), 1)
        self.assertEqual(self.r.historico(9), [])

    def test_nomes_personalizados(self):
        r = RastreadorNos(nomes={2: "supino"})
        self.assertEqual(r.receber(Frame(2, 0, 0), em(0)).no["name"], "supino")
        self.assertEqual(r.receber(Frame(3, 0, 0), em(0)).no["name"], "maquina_3")


class ColetorSink:
    def __init__(self):
        self.recebidas = []

    def aplicar(self, a):
        self.recebidas.append(a)


class ExecutarTests(unittest.TestCase):
    def test_fluxo_completo_com_lixo_no_meio(self):
        horas = iter([em(0), em(1), em(2), em(3), em(4), em(100)])
        sink = ColetorSink()
        linhas = ["# boot", "N02,0,0", "lixo", "N02,0,0", "N02,1,1", None]
        executar(iter(linhas), RastreadorNos(60), sink, relogio=lambda: next(horas))
        # 1) quadro novo, 2) repetido (só vida), 3) mudança, 4) offline ao passar de 60 s
        resumo = [(a.no["state"], a.no["online"], a.telemetria is not None) for a in sink.recebidas]
        self.assertEqual(resumo, [(0, True, True), (0, True, False), (1, True, True), (1, False, False)])


class ColecaoFalsa:
    def __init__(self):
        self.upserts = []
        self.insercoes = []

    def update_one(self, filtro, mudanca, upsert=False):
        self.upserts.append((filtro, mudanca, upsert))

    def insert_one(self, doc):
        self.insercoes.append(doc)


class CursorFalso:
    # Imita find().sort().limit() do pymongo, que devolve datas SEM fuso (naive, em UTC).
    def __init__(self, docs):
        self._docs = docs

    def sort(self, *a, **k):
        return self

    def limit(self, n):
        self._docs = self._docs[:n]
        return self

    def __iter__(self):
        return iter(self._docs)


class ColecaoComHistorico(ColecaoFalsa):
    def __init__(self, docs):
        super().__init__()
        self._docs = docs

    def find(self, *a, **k):
        return CursorFalso([dict(d) for d in self._docs])


class MongoSinkTests(unittest.TestCase):
    def setUp(self):
        self.nos, self.tel = ColecaoFalsa(), ColecaoFalsa()
        self.sink = MongoSink({"nodes": self.nos, "telemetry": self.tel})

    def test_historico_devolve_ts_em_utc_com_fuso(self):
        # O Mongo guarda em UTC mas o pymongo devolve a data sem fuso; a página leria como hora local.
        naive = datetime(2026, 11, 27, 14, 15, 12, 779000)
        sink = MongoSink({"nodes": self.nos, "telemetry": ColecaoComHistorico([
            {"node": 2, "state": 1, "seq": 3, "ts": naive}])})
        ts = sink.historico(2)[0]["ts"]
        self.assertEqual(ts.tzinfo, timezone.utc)
        self.assertEqual(ts.isoformat(), "2026-11-27T14:15:12.779000+00:00")

    def test_ler_nos_devolve_os_documentos_de_nodes(self):
        docs = [{"node": 2, "state": 1, "seq": 3}]
        sink = MongoSink({"nodes": ColecaoComHistorico(docs), "telemetry": self.tel})
        self.assertEqual(sink.ler_nos(), docs)

    def test_ler_rotinas_devolve_os_documentos_de_routines(self):
        docs = [{"id": "ficha", "nome": "Ficha", "treinos": []}]
        sink = MongoSink({"nodes": self.nos, "telemetry": self.tel, "routines": ColecaoComHistorico(docs)})
        self.assertEqual(sink.ler_rotinas(), docs)

    def test_carregar_estado_anterior_usa_o_que_esta_no_banco(self):
        docs = [{"node": 2, "name": "maquina_2", "state": 1, "seq": 3,
                 "last_seen": datetime(2026, 11, 27, 14, 0, 0), "online": True}]
        sink = MongoSink({"nodes": ColecaoComHistorico(docs), "telemetry": self.tel})
        r = RastreadorNos()
        self.assertEqual(carregar_estado_anterior(sink, r, lambda texto: None), 1)
        self.assertEqual(r.snapshot()[0]["state"], 1)

    def test_carregar_estado_anterior_sem_ler_nos_nao_faz_nada(self):
        r = RastreadorNos()
        self.assertEqual(carregar_estado_anterior(ColetorSink(), r, lambda texto: None), 0)
        self.assertEqual(r.snapshot(), [])

    def test_banco_fora_do_ar_nao_derruba_a_partida(self):
        class Quebrada(ColecaoFalsa):
            def find(self, *a, **k):
                raise RuntimeError("banco fora do ar")

        avisos = []
        sink = MongoSink({"nodes": Quebrada(), "telemetry": self.tel})
        r = RastreadorNos()
        self.assertEqual(carregar_estado_anterior(sink, r, avisos.append), 0)  # não levanta
        self.assertEqual(len(avisos), 1)
        self.assertIn("RuntimeError", avisos[0])
        self.assertNotIn("fora do ar", avisos[0])  # a mensagem do erro pode ter endereço do cluster

    def test_historico_mantem_ts_que_ja_tem_fuso(self):
        com_fuso = datetime(2026, 11, 27, 14, 0, 0, tzinfo=timezone.utc)
        sink = MongoSink({"nodes": self.nos, "telemetry": ColecaoComHistorico([
            {"node": 2, "state": 0, "seq": 1, "ts": com_fuso}])})
        self.assertEqual(sink.historico(2)[0]["ts"], com_fuso)

    def test_grava_no_por_upsert_e_telemetria(self):
        a = RastreadorNos().receber(Frame(2, 1, 4), em(0))
        self.sink.aplicar(a)
        self.assertEqual(self.nos.upserts[0][0], {"node": 2})
        self.assertTrue(self.nos.upserts[0][2])
        self.assertEqual(self.tel.insercoes[0]["state"], 1)

    def test_sem_mudanca_nao_insere_telemetria(self):
        r = RastreadorNos()
        r.receber(Frame(2, 1, 4), em(0))
        self.sink.aplicar(r.receber(Frame(2, 1, 5), em(15)))
        self.assertEqual(self.tel.insercoes, [])

    def test_erro_do_banco_nao_derruba_a_ponte(self):
        class Quebrada(ColecaoFalsa):
            def update_one(self, *a, **k):
                raise RuntimeError("banco fora do ar")

        sink = MongoSink({"nodes": Quebrada(), "telemetry": self.tel})
        sink.aplicar(RastreadorNos().receber(Frame(2, 1, 4), em(0)))  # não levanta


class MontarUriTests(unittest.TestCase):
    def test_marcadores_do_atlas(self):
        env = {"MONGODB_URI": "mongodb+srv://<db_username>:<db_password>@cluster.exemplo.net/?x=1",
               "MONGODB_USERNAME": "ponte", "MONGODB_PASSWORD": "p@ss/w:rd"}
        self.assertEqual(montar_uri(env), "mongodb+srv://ponte:p%40ss%2Fw%3Ard@cluster.exemplo.net/?x=1")

    def test_marcadores_antigos(self):
        env = {"MONGODB_URI": "mongodb+srv://<username>:<password>@c.net/",
               "MONGODB_USERNAME": "u", "MONGODB_PASSWORD": "s"}
        self.assertEqual(montar_uri(env), "mongodb+srv://u:s@c.net/")

    def test_uri_completa_nao_e_alterada(self):
        env = {"MONGODB_URI": "mongodb+srv://u:s@c.net/"}
        self.assertEqual(montar_uri(env), "mongodb+srv://u:s@c.net/")

    def test_monta_com_usuario_e_senha_no_host_padrao(self):
        uri = montar_uri({"MONGODB_USERNAME": "u", "MONGODB_PASSWORD": "s"})
        self.assertEqual(uri, "mongodb+srv://u:s@ocupacaomaquinas.wsoskab.mongodb.net/")

    def test_sem_credenciais_pede_o_env(self):
        with self.assertRaises(SystemExit):
            montar_uri({})


class SinkComTelaTests(unittest.TestCase):
    # Gravando no Mongo, a ponte também imprime a linha de cada quadro: é o registro que o
    # roteiro do teste prolongado analisa depois.
    class Destino:
        def __init__(self):
            self.recebidas = []
            self.historico = "histórico do banco"

        def aplicar(self, atualizacao):
            self.recebidas.append(atualizacao)

    class Tela:
        def __init__(self):
            self.recebidas = []

        def aplicar(self, atualizacao):
            self.recebidas.append(atualizacao)

    def setUp(self):
        self.destino = self.Destino()
        self.tela = self.Tela()
        self.sink = SinkComTela(self.destino, self.tela)

    def test_a_atualizacao_vai_para_o_destino_e_para_a_tela(self):
        atualizacao = object()
        self.sink.aplicar(atualizacao)
        self.assertEqual(self.destino.recebidas, [atualizacao])
        self.assertEqual(self.tela.recebidas, [atualizacao])

    def test_o_resto_do_destino_continua_acessivel(self):
        self.assertEqual(self.sink.historico, "histórico do banco")

    def test_o_que_o_destino_nao_tem_continua_ausente(self):
        self.assertIsNone(getattr(self.sink, "ler_rotinas", None))

    def test_imprime_a_linha_do_quadro_no_formato_do_dry_run(self):
        rastreador = RastreadorNos()
        sink = SinkComTela(self.Destino())
        saida = io.StringIO()
        with patch("sys.stdout", saida):
            executar(["N02,1,17"], rastreador, sink, relogio=lambda: T0)
        self.assertRegex(saida.getvalue(), r"\d\d:\d\d:\d\d N02 .*: OCUPADA, seq=17, online")


if __name__ == "__main__":
    unittest.main()
