# Testa o simulador de nós (server/criaMaquinas.py) sem serial e sem banco.
# Rode na raiz do repositório (pasta ocupacao-maquinas-academia):
# python3 -m unittest server.test_simulador -v

import unittest
from datetime import datetime, timedelta, timezone

from server.bridge_core import RastreadorNos
from server.criaMaquinas import simular

T0 = datetime(2026, 11, 28, 12, 0, 0, tzinfo=timezone.utc)


class SinkFalso:
    def __init__(self):
        self.nos = []
        self.telemetria = []

    def aplicar(self, a):
        self.nos.append(a.no)
        if a.telemetria:
            self.telemetria.append(a.telemetria)


class Cenario:
    # Relógio falso que anda junto com a "espera" do simulador, e sorteio controlado.
    def __init__(self, sorteios):
        self.t = 0.0
        self._sorteios = iter(sorteios)

    def agora(self):
        return T0 + timedelta(seconds=self.t)

    def dormir(self, s):
        self.t += s

    def sorteio(self):
        return next(self._sorteios, 1.0)  # depois dos sorteios dados, nunca muda de estado


def rodar(nos, sorteios=(), **kw):
    sink, c = SinkFalso(), Cenario(sorteios)
    rastreador = RastreadorNos(kw.pop("offline_apos", 60))
    enviados = simular(nos, sink, rastreador, agora=c.agora, dormir=c.dormir, sorteio=c.sorteio, **kw)
    return sink, rastreador, enviados


class SimuladorTests(unittest.TestCase):
    def test_documentos_seguem_o_contrato(self):
        sink, _, _ = rodar([3], duracao_s=4, intervalo_s=2)
        self.assertEqual(set(sink.nos[0]), {"node", "name", "state", "seq", "last_seen", "online"})
        self.assertEqual(sink.nos[0]["node"], 3)
        self.assertEqual(sink.nos[0]["name"], "maquina_3")
        self.assertIn(sink.nos[0]["state"], (0, 1))
        self.assertTrue(sink.nos[0]["online"])
        self.assertEqual(set(sink.telemetria[0]), {"node", "state", "seq", "ts"})

    def test_nao_usa_o_formato_antigo(self):
        sink, _, _ = rodar([3, 4], duracao_s=4, intervalo_s=2)
        for d in sink.nos + sink.telemetria:
            self.assertNotIn("ocupacao", d)
            self.assertNotIn("timestamp", d)

    def test_quantidade_de_quadros_e_seq_crescente(self):
        sink, _, enviados = rodar([3, 4], duracao_s=6, intervalo_s=2)
        self.assertEqual(enviados, 8)  # 4 passos (t = 0, 2, 4, 6) x 2 nós
        seqs3 = [d["seq"] for d in sink.nos if d["node"] == 3]
        self.assertEqual(seqs3, [0, 1, 2, 3])

    def test_telemetria_so_nas_mudancas(self):
        # Sem mudanças: só o primeiro quadro entra em telemetry.
        sink, _, _ = rodar([3], duracao_s=6, intervalo_s=2)
        self.assertEqual(len(sink.telemetria), 1)
        self.assertEqual(sink.telemetria[0]["state"], 0)

    def test_mudanca_de_estado_gera_uma_linha(self):
        # No 3º passo (índice 2) o sorteio manda mudar: 0 -> 1.
        sink, _, _ = rodar([3], sorteios=[1.0, 1.0, 0.0], duracao_s=6, intervalo_s=2, prob_mudanca=0.35)
        self.assertEqual([t["state"] for t in sink.telemetria], [0, 1])
        self.assertEqual(sink.telemetria[1]["seq"], 2)

    def test_no_silenciado_fica_offline(self):
        sink, rastreador, _ = rodar([3, 4], duracao_s=40, intervalo_s=5, silencia_no=4, silencia_apos_s=10,
                                    offline_apos=12)
        estado = {d["node"]: d for d in rastreador.snapshot()}
        self.assertTrue(estado[3]["online"])
        self.assertFalse(estado[4]["online"])
        ultimos4 = [d for d in sink.nos if d["node"] == 4]
        self.assertFalse(ultimos4[-1]["online"])  # o aviso de offline foi gravado

    def test_seq_comeca_em_zero_e_sobe_de_um_em_um(self):
        sink, _, _ = rodar([3], duracao_s=2, intervalo_s=1)
        self.assertEqual([d["seq"] for d in sink.nos], [0, 1, 2])


if __name__ == "__main__":
    unittest.main()
