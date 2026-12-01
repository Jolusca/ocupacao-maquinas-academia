# Testes da ferramenta tools/le_serial.py (contagem de seq e reabertura da porta), sem placa.
# Rode: python3 -m unittest firmware.test.test_le_serial -v   (da raiz do repositorio)
#   ou: python3 -m unittest discover -s firmware/test -p "test_le_serial.py" -v

import importlib.util
import sys
import types
import unittest
from pathlib import Path

# O modulo faz "import serial" no topo; os testes nao precisam do pyserial de verdade.
if "serial" not in sys.modules:
    falso = types.ModuleType("serial")

    class SerialException(Exception):
        pass

    falso.SerialException = SerialException
    falso.Serial = object
    sys.modules["serial"] = falso

_caminho = Path(__file__).resolve().parent.parent / "tools" / "le_serial.py"
_spec = importlib.util.spec_from_file_location("le_serial", _caminho)
le_serial = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(le_serial)


def no_novo():
    return {"n": 0, "ultimo": None, "lacunas": 0, "dup": 0, "reinicios": 0}


class ContarSeqTests(unittest.TestCase):
    def alimentar(self, seqs):
        d = no_novo()
        avisos = [le_serial.contar_seq(d, s) for s in seqs]
        return d, avisos

    def test_sequencia_normal_nao_tem_lacuna(self):
        d, _ = self.alimentar([1, 2, 3])
        self.assertEqual((d["n"], d["lacunas"], d["reinicios"], d["dup"]), (3, 0, 0, 0))

    def test_salto_conta_as_lacunas(self):
        d, _ = self.alimentar([1, 5])
        self.assertEqual(d["lacunas"], 3)

    def test_repetido_conta_como_reenvio(self):
        d, _ = self.alimentar([7, 7, 8])
        self.assertEqual((d["dup"], d["n"]), (1, 3))

    def test_volta_do_contador_em_65535_nao_e_reinicio_nem_lacuna(self):
        d, _ = self.alimentar([65535, 0])
        self.assertEqual((d["lacunas"], d["reinicios"]), (0, 0))

    def test_seq_que_volta_para_zero_e_reinicio_e_nao_65_mil_perdidos(self):
        d, avisos = self.alimentar([40, 41, 0, 1])
        self.assertEqual((d["reinicios"], d["lacunas"]), (1, 0))
        self.assertEqual(avisos, [None, None, "reinicio", None])


class ReaberturaTests(unittest.TestCase):
    def test_porta_que_cai_e_reaberta_e_a_leitura_continua(self):
        serial_mod = sys.modules["serial"]
        mostradas = []

        class Porta:
            def __init__(self, linhas):
                self.linhas = list(linhas)

            def readline(self):
                item = self.linhas.pop(0)
                if isinstance(item, Exception):
                    raise item
                return item

            def close(self):
                pass

        portas = [Porta([b"N02,1,5\n", serial_mod.SerialException("caiu")]), Porta([b"N02,1,6\n"])]
        abertas = []
        original_abrir, original_sleep = le_serial.abrir, le_serial.time.sleep
        le_serial.abrir = lambda p: (abertas.append(p), portas.pop(0))[1]
        le_serial.time.sleep = lambda s: None
        try:
            estado = {"serial": le_serial.abrir("/dev/x"), "quedas": 0}
            lidas = [le_serial.ler_linha(estado, "/dev/x", mostradas.append) for _ in range(3)]
        finally:
            le_serial.abrir, le_serial.time.sleep = original_abrir, original_sleep
        self.assertEqual(lidas, ["N02,1,5", "", "N02,1,6"])  # a queda vira uma volta vazia, depois reabre
        self.assertEqual(estado["quedas"], 1)
        self.assertEqual(len(abertas), 2)


if __name__ == "__main__":
    unittest.main()


class MainComVariosQuadrosTests(unittest.TestCase):
    """Regressão: o main() sobrescrevia a variável do estado da porta com o estado do quadro (0/1),
    e a leitura seguinte quebrava com TypeError assim que chegava o segundo quadro válido."""

    def rodar(self, linhas):
        import contextlib
        import io
        from unittest import mock

        fila = [l.encode() for l in linhas]

        class SerialFalsa:
            def readline(self_inner):
                return fila.pop(0) if fila else b""

            def close(self_inner):
                pass

        saida = io.StringIO()
        with mock.patch.object(le_serial, "abrir", return_value=SerialFalsa()), \
             mock.patch.object(sys, "argv", ["le_serial.py", "/dev/falsa", "-t", "0.3"]), \
             contextlib.redirect_stdout(saida):
            le_serial.main()
        return saida.getvalue()

    def test_dois_quadros_validos_seguidos_nao_quebram_e_aparecem_no_resumo(self):
        texto = self.rodar(["N01,1,5\n", "N01,0,6\n", "N02,1,9\n"])
        self.assertIn("N01  OCUPADA  seq=5", texto)
        self.assertIn("N01  livre    seq=6", texto)
        self.assertIn("N02: 1 quadros", texto)
        self.assertIn("N01: 2 quadros, 0 perdidos", texto)

    def test_o_resumo_final_mostra_as_quedas_da_porta_como_numero(self):
        texto = self.rodar(["N01,1,1\n", "N01,0,2\n"])
        self.assertIn("quedas da porta: 0", texto)
