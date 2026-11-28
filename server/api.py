# API de leitura da ponte (só GET), para a página web consultar.
#
#   GET /health                           {"ok": true}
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
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from server.recomendacao import recomendar
from server.rotinas import carregar_rotinas

LIMITE_PADRAO = 50
LIMITE_MAXIMO = 500


def _para_json(valor):
    if isinstance(valor, datetime):
        return valor.isoformat()
    raise TypeError(f"não serializável: {type(valor).__name__}")


def _lista_de_inteiros(texto):
    # "1,2,3" -> [1, 2, 3]; vazio -> []; None se algum item não for número inteiro positivo.
    if not texto.strip():
        return []
    itens = [t.strip() for t in texto.split(",")]
    return [int(t) for t in itens] if all(t.isdigit() and int(t) > 0 for t in itens) else None


def criar_servidor(rastreador, host="127.0.0.1", porta=8000, fonte_historico=None, fonte_rotinas=None):
    # fonte_historico(node, limite) -> lista de documentos; padrão: a memória do rastreador.
    # fonte_rotinas() -> lista de documentos de rotina (o Mongo); sem ela, vale o arquivo de exemplo.
    historico = fonte_historico or rastreador.historico

    def rotinas():
        return carregar_rotinas(fonte_rotinas)

    class Handler(BaseHTTPRequestHandler):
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
            url = urlparse(self.path)
            partes = [p for p in url.path.split("/") if p]

            if partes == ["health"]:
                return self._enviar(200, {"ok": True})
            if partes == ["machines"]:
                return self._enviar(200, rastreador.snapshot())

            if len(partes) in (2, 3) and partes[0] == "machines" and partes[1].isdigit():
                node = int(partes[1])
                if len(partes) == 2:
                    for doc in rastreador.snapshot():
                        if doc["node"] == node:
                            return self._enviar(200, doc)
                    return self._enviar(404, {"erro": "nó desconhecido"})
                if partes[2] == "history":
                    pedido = parse_qs(url.query).get("limit", [str(LIMITE_PADRAO)])[0]
                    if not pedido.isdigit() or int(pedido) < 1:
                        return self._enviar(400, {"erro": "limit deve ser um inteiro positivo"})
                    limite = min(int(pedido), LIMITE_MAXIMO)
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
