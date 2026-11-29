# Testes da validação de entrada da API: números estranhos (dígitos Unicode, números gigantes),
# listas enormes, nomes com percent-encoding e erro inesperado numa rota.
# Rode na raiz do repositório: python3 -m unittest server.test_api_entrada -v

import threading
import unittest
from unittest.mock import patch

from server.api import LIMITE_FEITOS, criar_servidor
from server.bridge_core import RastreadorNos
from server.rotinas import carregar_rotinas
from server.frame_parser import Frame
from server.test_api import em, pedir

FICHA = {
    "id": "ficha iniciante",  # com espaço de propósito: só alcançável por %20
    "nome": "Ficha",
    "treinos": [{"nome": "A", "exercicios": [
        {"ordem": 1, "nome": "Supino", "maquina": 2, "substitutas": [], "ordem_fixa": False}]}],
}


class ApiEntradaTests(unittest.TestCase):
    def setUp(self):
        self.r = RastreadorNos()
        self.r.receber(Frame(2, 0, 1), em(0))
        self.servidor = criar_servidor(self.r, "127.0.0.1", 0, fonte_rotinas=lambda: [FICHA])
        self.base = f"http://127.0.0.1:{self.servidor.server_address[1]}"
        threading.Thread(target=self.servidor.serve_forever, daemon=True).start()

    def tearDown(self):
        self.servidor.shutdown()
        self.servidor.server_close()

    def test_digito_unicode_no_limit_e_400_e_nao_derruba_a_conexao(self):
        codigo, corpo, _ = pedir(f"{self.base}/machines/2/history?limit=%C2%B2")  # "²"
        self.assertEqual(codigo, 400)
        self.assertIn("erro", corpo)

    def test_digito_arabe_no_limit_e_400(self):
        codigo, _, _ = pedir(f"{self.base}/machines/2/history?limit=%D9%A1")  # "١"
        self.assertEqual(codigo, 400)

    def test_numero_gigante_no_limit_e_400(self):
        codigo, _, _ = pedir(f"{self.base}/machines/2/history?limit={'9' * 5000}")
        self.assertEqual(codigo, 400)

    def test_feitos_com_digito_unicode_e_400(self):
        codigo, _, _ = pedir(f"{self.base}/recommendation?rotina=x&treino=A&feitos=%C2%B2")
        self.assertEqual(codigo, 400)

    def test_feitos_com_lista_enorme_e_400(self):
        lista = ",".join(["1"] * (LIMITE_FEITOS + 1))
        codigo, _, _ = pedir(f"{self.base}/recommendation?rotina=x&treino=A&feitos={lista}")
        self.assertEqual(codigo, 400)

    def test_feitos_no_limite_ainda_funciona(self):
        lista = ",".join(["1"] * LIMITE_FEITOS)
        codigo, _, _ = pedir(
            f"{self.base}/recommendation?rotina=ficha%20iniciante&treino=A&feitos={lista}")
        self.assertEqual(codigo, 200)

    def test_numero_do_no_com_digito_unicode_e_404(self):
        codigo, _, _ = pedir(f"{self.base}/machines/%C2%B2")
        self.assertEqual(codigo, 404)

    def test_id_de_rotina_com_percent_encoding_e_alcancavel(self):
        codigo, corpo, _ = pedir(f"{self.base}/routines/ficha%20iniciante")
        self.assertEqual(codigo, 200)
        self.assertEqual(corpo["id"], "ficha iniciante")

    def test_erro_inesperado_numa_rota_vira_500_em_json(self):
        with patch.object(self.r, "snapshot", side_effect=RuntimeError("bug")):
            codigo, corpo, _ = pedir(f"{self.base}/machines")
        self.assertEqual(codigo, 500)
        self.assertEqual(corpo, {"erro": "erro interno"})

    def test_metodo_que_nao_e_get_responde_405_em_json(self):
        import urllib.error
        import urllib.request

        pedido = urllib.request.Request(f"{self.base}/machines", data=b"x", method="POST")
        with self.assertRaises(urllib.error.HTTPError) as erro:
            urllib.request.urlopen(pedido, timeout=5)
        with erro.exception as e:
            self.assertEqual(e.code, 405)
            self.assertIn("application/json", e.headers["Content-Type"])

    def test_servidor_tem_tempo_limite_de_conexao(self):
        # Sem isto uma conexão lenta (ou aberta e calada) prende uma thread para sempre.
        self.assertIsNotNone(self.servidor.RequestHandlerClass.timeout)
        self.assertLessEqual(self.servidor.RequestHandlerClass.timeout, 30)


class HealthTests(unittest.TestCase):
    def servir(self, **kwargs):
        servidor = criar_servidor(RastreadorNos(), "127.0.0.1", 0, **kwargs)
        self.addCleanup(servidor.server_close)
        self.addCleanup(servidor.shutdown)
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        return f"http://127.0.0.1:{servidor.server_address[1]}"

    def test_sem_fonte_de_status_o_health_continua_igual(self):
        codigo, corpo, _ = pedir(f"{self.servir()}/health")
        self.assertEqual((codigo, corpo), (200, {"ok": True}))

    def test_health_mostra_o_estado_do_mongo(self):
        estado = {"ok": False, "pendentes": 3, "falhando_desde": "2026-11-28T20:00:00+00:00"}
        codigo, corpo, _ = pedir(f"{self.servir(fonte_status=lambda: estado)}/health")
        self.assertEqual(codigo, 200)
        self.assertTrue(corpo["ok"])  # a API em si está de pé
        self.assertEqual(corpo["mongo"], estado)

    def test_health_nao_cai_se_a_fonte_de_status_falhar(self):
        def quebrada():
            raise RuntimeError("x")

        codigo, corpo, _ = pedir(f"{self.servir(fonte_status=quebrada)}/health")
        self.assertEqual(codigo, 200)
        self.assertTrue(corpo["ok"])
        self.assertIsNone(corpo["mongo"])


class AvisosDeRotinasTests(unittest.TestCase):
    # Cair no arquivo de exemplo sem dizer nada faz a página mostrar fichas de demonstração como
    # se fossem as do professor; agora a causa vai para o log da ponte.

    def test_fonte_que_falha_avisa_o_tipo_do_erro_e_usa_o_exemplo(self):
        avisos = []

        def quebrada():
            raise RuntimeError("banco fora do ar")

        rotinas = carregar_rotinas(quebrada, avisar=avisos.append)
        self.assertTrue(rotinas)
        self.assertEqual(len(avisos), 1)
        self.assertIn("RuntimeError", avisos[0])
        self.assertNotIn("banco fora do ar", avisos[0])  # a mensagem pode ter o endereço do cluster

    def test_colecao_vazia_avisa(self):
        avisos = []
        carregar_rotinas(lambda: [], avisar=avisos.append)
        self.assertEqual(len(avisos), 1)
        self.assertIn("nenhuma rotina", avisos[0])

    def test_documento_invalido_descartado_e_avisado(self):
        avisos = []
        rotinas = carregar_rotinas(lambda: [FICHA, {"id": "quebrada"}], avisar=avisos.append)
        self.assertEqual([r["id"] for r in rotinas], ["ficha iniciante"])
        self.assertEqual(len(avisos), 1)
        self.assertIn("1 documento", avisos[0])

    def test_tudo_certo_nao_avisa(self):
        avisos = []
        carregar_rotinas(lambda: [FICHA], avisar=avisos.append)
        self.assertEqual(avisos, [])

    def test_api_nao_repete_o_mesmo_aviso_a_cada_requisicao(self):
        avisos = []

        def quebrada():
            raise RuntimeError("x")

        servidor = criar_servidor(RastreadorNos(), "127.0.0.1", 0, fonte_rotinas=quebrada, avisar=avisos.append)
        base = f"http://127.0.0.1:{servidor.server_address[1]}"
        threading.Thread(target=servidor.serve_forever, daemon=True).start()
        try:
            for _ in range(3):
                pedir(f"{base}/routines")
        finally:
            servidor.shutdown()
            servidor.server_close()
        self.assertEqual(len(avisos), 1)


if __name__ == "__main__":
    unittest.main()
