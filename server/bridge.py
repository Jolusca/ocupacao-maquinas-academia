# Ponte serial -> Mongo: lê os quadros do gateway (ESP ligada por USB), valida com o parser,
# ignora seq repetido, marca nó offline e grava no banco.
#
# Rode da raiz do repositório:
#   python3 -m server.bridge --dry-run                 # lê a serial e só mostra na tela
#   python3 -m server.bridge --dry-run --simular       # sem placa: gera nós falsos
#   python3 -m server.bridge                           # grava no Mongo (precisa do .env)
#   python3 -m server.bridge --silencio 8              # reinicia a placa se a serial ficar muda 8 s (0 desliga)
#
# Variáveis do .env (nunca vão para o git): MONGODB_URI, opcionalmente MONGODB_USERNAME,
# MONGODB_PASSWORD (preenchem <username>/<password> da URI) e MONGODB_DB (padrão gym_occupancy).

import argparse
import glob
import os
import random
import sys
import threading
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote_plus

from server.api import criar_servidor
from server.bridge_core import (
    OFFLINE_PADRAO_S,
    Atualizacao,
    RastreadorNos,
    linha_para_quadro,
)
from server.frame_parser import FrameFormatError, FrameRangeError

BAUD = 115200
# O firmware imprime uma linha de log por segundo (CFG_LOG_MS). Silêncio total por tanto tempo
# quer dizer serial muda ou placa travada: a ponte reinicia a placa em vez de esperar para sempre.
SILENCIO_PADRAO_S = 8.0
# Depois de reiniciar, espera isto antes de reiniciar de novo (a placa leva uns segundos para voltar).
INTERVALO_ENTRE_REINICIOS_S = 30.0
# Se a placa continua muda depois de reiniciar, o intervalo dobra a cada reinício (30, 60, 120 s...)
# até este teto; reiniciar sem parar não adianta e só polui o log. Volta a 30 s quando ela fala.
INTERVALO_MAXIMO_ENTRE_REINICIOS_S = 300.0
# Uma linha da serial maior que isto é lixo (o firmware imprime linhas de no máximo ~200 bytes).
LINHA_MAXIMA_BYTES = 4096
# Mongo fora do ar: tamanho máximo da fila de gravações pendentes e espera entre tentativas.
PENDENTES_MAXIMO = 5000
ESPERA_MINIMA_S = 2.0
ESPERA_MAXIMA_S = 30.0
# Quantas tentativas de abrir a porta serial entre um aviso e outro no log (evita ~21 mil linhas por noite).
AVISAR_A_CADA_TENTATIVAS = 30


def agora_utc():
    return datetime.now(timezone.utc)


def log(texto):
    # Com a hora no começo (a mesma da linha dos quadros): o log do teste prolongado é analisado
    # por server/analisa_log.py, que procura "HH:MM:SS lendo", "HH:MM:SS erro ao gravar" etc.
    print(f"{agora_utc().astimezone():%H:%M:%S} {texto}", file=sys.stderr, flush=True)


# ---------------------------------------------------------------- conexão com o Mongo

HOST_PADRAO = "ocupacaomaquinas.wsoskab.mongodb.net"  # host do cluster; MONGODB_HOST no .env troca


def montar_uri(env):
    # in: dicionário de variáveis (os.environ). out: URI do Mongo pronta (nunca é impressa).
    # Aceita a URI com os marcadores do Atlas (<db_username>/<db_password>) ou os antigos
    # (<username>/<password>); sem MONGODB_URI, monta com usuário e senha no host do cluster.
    usuario = env.get("MONGODB_USERNAME")
    senha = env.get("MONGODB_PASSWORD")
    uri = env.get("MONGODB_URI")
    if not uri:
        if not (usuario and senha):
            raise SystemExit("Defina MONGODB_URI (ou MONGODB_USERNAME e MONGODB_PASSWORD) no .env, ou use --dry-run.")
        host = env.get("MONGODB_HOST", HOST_PADRAO)
        return f"mongodb+srv://{quote_plus(usuario)}:{quote_plus(senha)}@{host}/"
    for marcador in ("<db_username>", "<username>"):
        if usuario and marcador in uri:
            uri = uri.replace(marcador, quote_plus(usuario))
    for marcador in ("<db_password>", "<password>"):
        if senha and marcador in uri:
            uri = uri.replace(marcador, quote_plus(senha))
    return uri


# ---------------------------------------------------------------- destinos (sinks)

class TelaSink:
    # Só mostra na tela; serve para conferir a ponte sem banco.
    def aplicar(self, a: Atualizacao):
        n = a.no
        estado = "OCUPADA" if n["state"] else "livre"
        situacao = "online" if n["online"] else "OFFLINE"
        marca = " [+telemetry]" if a.telemetria else ""
        print(f"{agora_utc().astimezone():%H:%M:%S} N{n['node']:02d} {n['name']}: {estado}, "
              f"seq={n['seq']}, {situacao}{marca}", flush=True)


class SinkComTela:
    # Grava no destino de verdade (o Mongo) e também imprime a linha de cada quadro, igual ao
    # --dry-run. Assim o log da ponte serve de registro de testes longos (seq, offline, mudanças
    # de estado) mesmo gravando no banco. O resto do destino (histórico, rotinas...) passa direto.
    def __init__(self, destino, tela=None):
        self._destino = destino
        self._tela = tela if tela is not None else TelaSink()

    def aplicar(self, a: Atualizacao):
        self._tela.aplicar(a)
        self._destino.aplicar(a)

    def __getattr__(self, nome):
        return getattr(self._destino, nome)


class MongoSink:
    def __init__(self, db, relogio=time.monotonic, max_pendentes=PENDENTES_MAXIMO, agora=agora_utc):
        self._nos = db["nodes"]
        self._telemetria = db["telemetry"]
        self._db = db  # a coleção "routines" só é aberta quando a API pede as rotinas
        self._relogio = relogio
        # Gravações que o Mongo recusou, em ordem; são regravadas quando ele volta.
        self._fila = deque()
        self._max_pendentes = max_pendentes
        self._falhas_seguidas = 0
        self._proxima_tentativa_s = 0.0
        self._agora = agora
        self._falhando_desde = None  # instante (UTC) da primeira falha da queda atual

    @property
    def pendentes(self):
        return len(self._fila)

    def estado(self):
        # Para o /health da API: a página avisa "banco indisponível" em vez de parecer tudo bem.
        return {
            "ok": self._falhas_seguidas == 0,  # toda falha deixa algo na fila até o banco voltar
            "pendentes": len(self._fila),
            "falhando_desde": self._falhando_desde.isoformat() if self._falhando_desde else None,
        }

    @classmethod
    def do_ambiente(cls):
        try:
            from pymongo import MongoClient  # só aqui, para o resto rodar sem pymongo
        except ImportError:
            raise SystemExit("Falta o pymongo: pip install pymongo python-dotenv pyserial")

        try:
            from dotenv import load_dotenv
            aqui = Path(__file__).resolve().parent
            for pasta in (aqui, aqui.parent):
                if (pasta / ".env").exists():
                    load_dotenv(pasta / ".env")
                    break
        except ImportError:
            pass  # sem python-dotenv, vale o que já estiver no ambiente

        uri = montar_uri(os.environ)
        # Os três tempos limitam quanto uma gravação pode travar a leitura da serial (que é a
        # mesma thread): sem socketTimeoutMS uma conexão meio morta esperaria por minutos.
        cliente = MongoClient(uri, serverSelectionTimeoutMS=5000, connectTimeoutMS=5000,
                              socketTimeoutMS=5000)
        sink = cls(cliente[os.getenv("MONGODB_DB", "gym_occupancy")])
        sink._cliente = cliente
        return sink

    def testar(self):
        # Só diz se conectou; em caso de falha mostra o tipo do erro, nunca a URI nem a senha.
        try:
            self._cliente.admin.command("ping")
            return True, "conectou ao Mongo"
        except Exception as erro:
            return False, f"falhou ({type(erro).__name__})"

    def ler_nos(self):
        # Os documentos de "nodes" (um por nó), para a ponte retomar o estado ao reiniciar.
        return list(self._nos.find({}, {"_id": 0}))

    def ler_rotinas(self):
        # As rotinas (fichas) que o professor cadastrou na coleção "routines" (usado pela API).
        return list(self._db["routines"].find({}, {"_id": 0}))

    def historico(self, node, limite=50):
        # Últimas mudanças de estado do nó, da mais recente para a mais antiga (usado pela API).
        cursor = self._telemetria.find({"node": node}, {"_id": 0}).sort("ts", -1).limit(limite)
        docs = list(cursor)
        for d in docs:
            # O Mongo guarda em UTC, mas o pymongo devolve a data sem fuso; sem isto a API
            # imprimiria "…T14:15:12" e a página leria como hora local (3 h errada no Brasil).
            ts = d.get("ts")
            if isinstance(ts, datetime) and ts.tzinfo is None:
                d["ts"] = ts.replace(tzinfo=timezone.utc)
        return docs

    def aplicar(self, a: Atualizacao):
        # Entra na fila e a fila é gravada em ordem. Se o Mongo recusar, a gravação fica pendente
        # e é refeita depois (reenviar), em vez de ser perdida: a memória da ponte já avançou, e
        # sem isto `nodes` e `telemetry` ficariam errados até o nó mudar de estado de novo.
        if len(self._fila) >= self._max_pendentes:
            self._fila.popleft()
            log(f"fila cheia ({self._max_pendentes}): descartei a gravação pendente mais antiga")
        self._fila.append(a)
        self.reenviar()

    def reenviar(self):
        # Tenta gravar o que está pendente, em ordem. Depois de uma falha espera 2 s, 4 s, 8 s...
        # até 30 s antes de tentar de novo (o laço principal chama isto a cada volta).
        if not self._fila or self._relogio() < self._proxima_tentativa_s:
            return
        gravadas = 0
        while self._fila:
            a = self._fila[0]
            try:
                self._gravar(a)
            except Exception as erro:
                # Sem imprimir a URI nem a mensagem do erro, que pode trazer o endereço do cluster.
                log(f"erro ao gravar N{a.no['node']:02d} no Mongo ({type(erro).__name__})")
                if self._falhas_seguidas == 0:
                    self._falhando_desde = self._agora()
                self._falhas_seguidas += 1
                espera = min(ESPERA_MINIMA_S * 2 ** (self._falhas_seguidas - 1), ESPERA_MAXIMA_S)
                self._proxima_tentativa_s = self._relogio() + espera
                return
            self._fila.popleft()
            gravadas += 1
        if self._falhas_seguidas:
            log(f"Mongo voltou: {gravadas} gravação(ões) pendente(s) regravada(s)")
            self._falhas_seguidas = 0
            self._falhando_desde = None

    def _gravar(self, a):
        self._nos.update_one({"node": a.no["node"]}, {"$set": a.no}, upsert=True)
        if a.telemetria:
            self._telemetria.insert_one(dict(a.telemetria))


def carregar_estado_anterior(sink, rastreador, avisar=log):
    # Ao iniciar, retoma o último estado de cada nó gravado no banco, para o primeiro quadro
    # depois de um reinício não virar uma "mudança" falsa no histórico. Sem banco (--dry-run) não
    # há o que carregar. Falha ao ler não derruba a ponte (e a mensagem do erro não é mostrada:
    # pode trazer o endereço do cluster).
    # out: quantos nós foram carregados.
    ler = getattr(sink, "ler_nos", None)
    if ler is None:
        return 0
    try:
        return rastreador.carregar(ler())
    except Exception as erro:
        avisar(f"não consegui carregar o estado anterior do banco ({type(erro).__name__}); "
               "o primeiro quadro de cada nó será gravado como mudança")
        return 0


# ---------------------------------------------------------------- fontes de linhas
# Cada fonte devolve linhas de texto; devolve None quando passou um tempo sem linha, para a
# ponte ainda poder checar quem ficou offline.

def porta_padrao():
    candidatas = sorted(glob.glob("/dev/serial/by-id/*")) + sorted(glob.glob("/dev/ttyACM*"))
    return candidatas[0] if candidatas else None


def abrir_serial(porta):
    import serial  # só aqui, para os testes rodarem sem pyserial

    s = serial.Serial()
    s.port = porta
    s.baudrate = BAUD
    s.timeout = 0.5
    s.dsrdtr = False
    s.rtscts = False
    # NÃO mexer em DTR/RTS: desligar reinicia a placa (ver firmware/tools/le_serial.py).
    s.open()
    s.reset_input_buffer()  # descarta o que ficou no buffer (pode vir uma linha cortada)
    return s


def reiniciar_placa(s, dormir=time.sleep):
    # Reinicia a ESP32-C6 pela USB, como o esptool faz depois de gravar: RTS ligado ao EN do chip.
    # O DTR fica solto, senão a placa entraria no modo de gravação (e ficaria muda do mesmo jeito).
    s.dtr = False
    s.rts = True
    dormir(0.1)
    s.rts = False


def linhas_serial(porta=None, silencio_s=SILENCIO_PADRAO_S, abrir=abrir_serial,
                  relogio=time.monotonic, dormir=time.sleep, achar_porta=porta_padrao):
    # silencio_s: segundos sem NENHUM byte para reiniciar a placa (0 desliga o vigia). Os demais
    # parâmetros existem para o teste trocar a serial, o relógio e as esperas por versões falsas.
    try:
        import serial

        erros = (serial.SerialException, OSError)
    except ImportError:  # sem pyserial só dá para usar uma serial injetada
        erros = (OSError,)

    falhas_de_abertura = 0
    while True:
        escolhida = porta or achar_porta()
        if not escolhida:
            log("nenhuma porta serial encontrada; tentando de novo em 2 s")
            dormir(2)
            yield None
            continue
        s = None
        try:
            s = abrir(escolhida)
            falhas_de_abertura = 0
            log(f"lendo {escolhida}")
            ultimo_byte = relogio()
            ultimo_reinicio = None
            reinicios = 0
            seguidos = 0  # reinícios sem a placa ter falado entre eles
            espera_s = INTERVALO_ENTRE_REINICIOS_S  # intervalo exigido depois do último reinício
            resto = b""  # começo de uma linha que o timeout do readline cortou
            descartando = False  # dentro de uma linha enorme (lixo) até a próxima quebra
            while True:
                bruto = s.readline()
                agora = relogio()
                if bruto:
                    ultimo_byte = agora
                    seguidos = 0
                    if not bruto.endswith(b"\n"):
                        # Linha cortada: guarda o pedaço e espera o resto, em vez de entregar
                        # "N02,1,1" como se fosse o quadro inteiro (o "7" ainda vem).
                        resto += bruto
                        if len(resto) > LINHA_MAXIMA_BYTES:
                            resto, descartando = b"", True
                        continue
                    linha, resto = resto + bruto, b""
                    if descartando:
                        descartando = False  # era o fim do lixo
                        log("linha enorme descartada")
                        continue
                    yield linha.decode("utf-8", "replace")
                    continue
                yield None
                calado = silencio_s and (agora - ultimo_byte) >= silencio_s
                if calado and (ultimo_reinicio is None or (agora - ultimo_reinicio) >= espera_s):
                    reinicios += 1
                    seguidos += 1
                    log(f"serial muda há {agora - ultimo_byte:.0f} s; reiniciando a placa "
                        f"(reinício nº {reinicios})")
                    reiniciar_placa(s, dormir)
                    ultimo_reinicio = agora
                    ultimo_byte = agora  # dá tempo para ela voltar antes de contar de novo
                    espera_s = min(INTERVALO_ENTRE_REINICIOS_S * 2 ** (seguidos - 1),
                                   INTERVALO_MAXIMO_ENTRE_REINICIOS_S)
        except erros as erro:
            # Placa desplugada ou reiniciada: a porta some e pode voltar com outro nome.
            falhas_de_abertura += 1
            if falhas_de_abertura % AVISAR_A_CADA_TENTATIVAS == 1:
                log(f"serial indisponível ({type(erro).__name__}); tentando de novo em 2 s"
                    + (f" ({falhas_de_abertura}ª tentativa)" if falhas_de_abertura > 1 else ""))
            dormir(2)
            yield None
        finally:
            fechar = getattr(s, "close", None)
            if fechar is not None:
                try:
                    fechar()
                except Exception:
                    pass  # a porta já sumiu; não há o que fechar


def linhas_simuladas(nos=(2, 3, 4), intervalo_s=1.0, vida_s=15.0, silencia_no=4, silencia_apos_s=30.0):
    # Gera o que o gateway imprimiria. O nó "silencia_no" para de enviar depois de
    # "silencia_apos_s" segundos, para ver o offline funcionando.
    estado = {n: 0 for n in nos}
    seq = {n: 0 for n in nos}
    ultimo = {n: None for n in nos}
    inicio = time.monotonic()
    while True:
        t = time.monotonic() - inicio
        for n in nos:
            if n == silencia_no and t > silencia_apos_s:
                continue
            mudou = random.random() < 0.15
            vencido = ultimo[n] is None or t - ultimo[n] >= vida_s
            if mudou or vencido:
                if mudou:
                    estado[n] ^= 1
                yield f"N{n:02d},{estado[n]},{seq[n]}"
                seq[n] = (seq[n] + 1) % 65536
                ultimo[n] = t
        time.sleep(intervalo_s)
        yield None


# ---------------------------------------------------------------- laço principal

def executar(linhas, rastreador, sink, relogio=agora_utc):
    for linha in linhas:
        agora = relogio()
        if linha is not None:
            try:
                quadro = linha_para_quadro(linha)
            except (FrameFormatError, FrameRangeError) as erro:
                log(f"quadro ignorado ({erro}): {linha.strip()[:40]!r}")
                quadro = None
            if quadro is not None:
                sink.aplicar(rastreador.receber(quadro, agora))
        for atualizacao in rastreador.verificar_offline(agora):
            sink.aplicar(atualizacao)
        reenviar = getattr(sink, "reenviar", None)
        if reenviar is not None:  # Mongo que voltou: regrava o pendente mesmo sem quadro novo
            reenviar()


def ler_nomes(pares):
    nomes = {}
    for par in pares or []:
        numero, _, nome = par.partition("=")
        if not numero.isdigit() or not nome:
            raise SystemExit(f"--nome inválido: {par!r} (use N=NOME, ex.: 2=supino)")
        nomes[int(numero)] = nome
    return nomes


def validar_argumentos(args):
    # Recusa combinações que dão problema só depois de horas de teste.
    if args.simular and not args.dry_run:
        raise SystemExit("--simular grava nós falsos no banco (o nó 2 colide com o N02 real): "
                         "use junto com --dry-run, ou use server/criaMaquinas.py (banco de teste).")
    if args.silencio < 0:
        raise SystemExit("--silencio não pode ser negativo (0 desliga o vigia).")
    if args.offline_apos <= 0:
        raise SystemExit("--offline-apos precisa ser maior que zero.")
    if not 1 <= args.api_porta <= 65535:
        raise SystemExit("--api-porta precisa estar entre 1 e 65535.")


def marcar_nos_offline(sink, rastreador):
    # Ao iniciar, os nós carregados do banco ainda não foram ouvidos por esta ponte: grava-os como
    # offline. Senão, se a ponte tiver morrido, o banco ficaria com online=true para sempre.
    # out: quantos nós foram gravados.
    docs = rastreador.snapshot()
    for doc in docs:
        sink.aplicar(Atualizacao(doc, None))
    return len(docs)


def iniciar_api(args, rastreador, sink):
    # Sobe a API de leitura numa thread. O que o destino sabe oferecer (histórico, rotinas e estado do
    # banco para o /health) é ligado à API; o que ele não tem (--dry-run) fica de fora.
    # out: o servidor (já ouvindo).
    servidor = criar_servidor(rastreador, args.api_host, args.api_porta,
                              getattr(sink, "historico", None), getattr(sink, "ler_rotinas", None),
                              avisar=log, fonte_status=getattr(sink, "estado", None))
    threading.Thread(target=servidor.serve_forever, daemon=True).start()
    log(f"API em http://{args.api_host}:{servidor.server_address[1]}/machines")
    return servidor


def main():
    ap = argparse.ArgumentParser(description="Ponte serial -> Mongo do gateway.")
    ap.add_argument("--porta", help="ex.: /dev/ttyACM0 (padrão: a primeira encontrada)")
    ap.add_argument("--dry-run", action="store_true", help="só mostra na tela, sem gravar no Mongo")
    ap.add_argument("--simular", action="store_true", help="sem placa: gera nós falsos")
    ap.add_argument("--offline-apos", type=float, default=OFFLINE_PADRAO_S,
                    help=f"segundos sem quadro para marcar offline (padrão {OFFLINE_PADRAO_S})")
    ap.add_argument("--silencio", type=float, default=SILENCIO_PADRAO_S, metavar="S",
                    help=f"segundos de serial muda para reiniciar a placa (padrão {SILENCIO_PADRAO_S:g}; "
                         "0 desliga)")
    ap.add_argument("--nome", action="append", metavar="N=NOME",
                    help="nome da máquina de um nó, ex.: --nome 2=supino (padrão maquina_<n>)")
    ap.add_argument("--testar-banco", action="store_true", help="só testa a conexão com o Mongo e sai")
    ap.add_argument("--sem-api", action="store_true", help="não abrir a API de leitura")
    ap.add_argument("--api-host", default="127.0.0.1",
                    help="onde a API ouve (padrão 127.0.0.1: só o próprio notebook; 0.0.0.0: a rede)")
    ap.add_argument("--api-porta", type=int, default=8000, help="porta da API (padrão 8000)")
    args = ap.parse_args()
    validar_argumentos(args)

    if args.testar_banco:
        ok, msg = MongoSink.do_ambiente().testar()
        print(msg)
        raise SystemExit(0 if ok else 1)
    sink = TelaSink() if args.dry_run else SinkComTela(MongoSink.do_ambiente())
    if not args.dry_run:
        log(f"gravando no banco {os.getenv('MONGODB_DB', 'gym_occupancy')}")
    rastreador = RastreadorNos(args.offline_apos, ler_nomes(args.nome))
    if not args.simular:  # a simulação sempre começa do zero
        n = carregar_estado_anterior(sink, rastreador)
        if n:
            log(f"estado anterior carregado do banco: {n} nó(s)")
            marcar_nos_offline(sink, rastreador)
    if not args.sem_api:
        iniciar_api(args, rastreador, sink)
    linhas = linhas_simuladas() if args.simular else linhas_serial(args.porta, args.silencio)
    try:
        executar(linhas, rastreador, sink)
    except KeyboardInterrupt:
        log("encerrado")


if __name__ == "__main__":
    main()
