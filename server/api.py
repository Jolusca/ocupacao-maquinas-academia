# API de leitura da ponte (só GET), para a página web consultar.
#
#   GET /health                           {"ok": true, "mongo": {"ok", "pendentes", "falhando_desde"}}
#                                         ("mongo" só aparece quando a ponte grava no banco)
#   GET /machines                         lista com o estado atual de cada nó
#   GET /machines/<n>                     um nó
#   GET /machines/<n>/history?limit=50    últimas mudanças de estado (mais recente primeiro)
#   GET /routines                         rotinas (fichas) que o professor cadastrou
#   GET /routines/<id>                    uma rotina, com os treinos A/B/C e os exercícios
#   GET /recommendation?rotina=<id>&treino=<A>&feitos=1,2
#                                         próximo exercício/máquina; "feitos" são as ordens já feitas
#
# Usa só a biblioteca padrão. Por padrão ouve só em 127.0.0.1 (a página abre no próprio
# notebook); use --api-host 0.0.0.0 para outro aparelho da mesma rede acessar.
# O estado atual vem da memória da ponte; o histórico vem do Mongo quando há (fonte_historico)
# e, senão, da memória.

import json
import re
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, unquote, urlparse

from server.recomendacao import recomendar
from server.rotinas import carregar_rotinas

LIMITE_PADRAO = 50
LIMITE_MAXIMO = 500
LIMITE_FEITOS = 50  # exercícios por treino que a consulta pode listar em "feitos"
TEMPO_LIMITE_CONEXAO_S = 10  # uma conexão que não manda o pedido a tempo é fechada
# Só dígitos ASCII e poucos: str.isdigit() aceita "²" e "١", e int() quebra neles ou em números gigantes.
_INTEIRO = re.compile(r"[0-9]{1,6}")


def _inteiro_positivo(texto):
    # out: o número (> 0) ou None se o texto não for um inteiro ASCII de até 6 dígitos.
    if texto is None or not _INTEIRO.fullmatch(texto):
        return None
    valor = int(texto)
    return valor if valor > 0 else None


def _para_json(valor):
    if isinstance(valor, datetime):
        return valor.isoformat()
    raise TypeError(f"não serializável: {type(valor).__name__}")


def _lista_de_inteiros(texto):
    # "1,2,3" -> [1, 2, 3]; vazio -> []; None se algum item não for número inteiro positivo.
    if not texto.strip():
        return []
    itens = [t.strip() for t in texto.split(",")]
    if len(itens) > LIMITE_FEITOS:
        return None
    numeros = [_inteiro_positivo(t) for t in itens]
    return numeros if all(n is not None for n in numeros) else None


def criar_servidor(rastreador, host="127.0.0.1", porta=8000, fonte_historico=None, fonte_rotinas=None,
                   avisar=None, fonte_status=None):
    # fonte_historico(node, limite) -> lista de documentos; padrão: a memória do rastreador.
    # fonte_rotinas() -> lista de documentos de rotina (o Mongo); sem ela, vale o arquivo de exemplo.
    # avisar(texto): para onde vão os avisos sobre as rotinas (cada aviso novo uma vez só).
    # fonte_status() -> dict com o estado do banco ({"ok", "pendentes", "falhando_desde"}); aparece em
    # /health como "mongo". Sem ela, /health devolve só {"ok": true}.
    historico = fonte_historico or rastreador.historico

    ultimo_aviso = [None]

    def avisar_uma_vez(texto):
        if avisar is not None and texto != ultimo_aviso[0]:
            ultimo_aviso[0] = texto
            avisar(texto)

    def rotinas():
        return carregar_rotinas(fonte_rotinas, avisar=avisar_uma_vez)

    class Handler(BaseHTTPRequestHandler):
        timeout = TEMPO_LIMITE_CONEXAO_S

        def _enviar(self, codigo, corpo):
            dados = json.dumps(corpo, default=_para_json, ensure_ascii=False).encode("utf-8")
            self.send_response(codigo)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(dados)))
            self.send_header("Access-Control-Allow-Origin", "*")  # a página pode vir de outra porta
            self.end_headers()
            self.wfile.write(dados)

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Methods", "GET, OPTIONS")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            try:
                self._rotear()
            except (BrokenPipeError, ConnectionResetError):
                pass  # o cliente foi embora antes da resposta
            except Exception:
                # Uma rota com defeito não pode deixar o cliente sem resposta (nem encher o log da
                # ponte com traceback): responde 500 em JSON.
                try:
                    self._enviar(500, {"erro": "erro interno"})
                except OSError:
                    pass

        def _metodo_nao_permitido(self):
            dados = json.dumps({"erro": "só GET"}).encode("utf-8")
            self.send_response(405)
            self.send_header("Allow", "GET, OPTIONS")
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(dados)))
            self.end_headers()
            self.wfile.write(dados)

        do_POST = do_PUT = do_PATCH = do_DELETE = _metodo_nao_permitido

        def _rotear(self):
            url = urlparse(self.path)
            partes = [unquote(p) for p in url.path.split("/") if p]

            if partes == ["health"]:
                if fonte_status is None:
                    return self._enviar(200, {"ok": True})
                try:
                    mongo = fonte_status()
                except Exception:
                    mongo = None  # a API está de pé mesmo que não dê para dizer como está o banco
                return self._enviar(200, {"ok": True, "mongo": mongo})
            if partes == ["machines"]:
                return self._enviar(200, rastreador.snapshot())

            if len(partes) in (2, 3) and partes[0] == "machines" and _inteiro_positivo(partes[1]):
                node = _inteiro_positivo(partes[1])
                if len(partes) == 2:
                    for doc in rastreador.snapshot():
                        if doc["node"] == node:
                            return self._enviar(200, doc)
                    return self._enviar(404, {"erro": "nó desconhecido"})
                if partes[2] == "history":
                    pedido = _inteiro_positivo(parse_qs(url.query).get("limit", [str(LIMITE_PADRAO)])[0])
                    if pedido is None:
                        return self._enviar(400, {"erro": "limit deve ser um inteiro positivo"})
                    limite = min(pedido, LIMITE_MAXIMO)
                    try:
                        return self._enviar(200, historico(node, limite))
                    except Exception:
                        return self._enviar(503, {"erro": "histórico indisponível"})

            if partes and partes[0] in ("routines", "recommendation"):
                try:
                    todas = rotinas()
                except Exception:
                    return self._enviar(503, {"erro": "rotinas indisponíveis"})
                if partes == ["routines"]:
                    return self._enviar(200, todas)
                if len(partes) == 2 and partes[0] == "routines":
                    for r in todas:
                        if r["id"] == partes[1]:
                            return self._enviar(200, r)
                    return self._enviar(404, {"erro": "rotina desconhecida"})
                if partes == ["recommendation"]:
                    return self._recomendar(todas, parse_qs(url.query))

            return self._enviar(404, {"erro": "rota não encontrada"})

        def _recomendar(self, todas, consulta):
            rotina_id = consulta.get("rotina", [""])[0]
            treino_nome = consulta.get("treino", [""])[0]
            if not rotina_id or not treino_nome:
                return self._enviar(400, {"erro": "informe rotina e treino"})
            feitos = _lista_de_inteiros(consulta.get("feitos", [""])[0])
            if feitos is None:
                return self._enviar(400, {"erro": "feitos deve ser uma lista de números, ex.: 1,2"})
            rotina = next((r for r in todas if r["id"] == rotina_id), None)
            if rotina is None:
                return self._enviar(404, {"erro": "rotina desconhecida"})
            treino = next((t for t in rotina["treinos"] if t["nome"] == treino_nome), None)
            if treino is None:
                return self._enviar(404, {"erro": "treino desconhecido"})
            maquinas = {d["node"]: d for d in rastreador.snapshot()}

            def historico_do_no(node):
                return historico(node, LIMITE_MAXIMO)

            resposta = recomendar(treino, maquinas, historico_do_no, feitos, datetime.now(timezone.utc))
            resposta.update({"rotina": rotina["id"], "treino": treino["nome"], "feitos": feitos})
            return self._enviar(200, resposta)

        def log_message(self, formato, *args):
            pass  # sem uma linha de log por requisição (a página consulta toda hora)

    return ThreadingHTTPServer((host, porta), Handler)
