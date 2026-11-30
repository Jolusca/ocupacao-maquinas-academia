# Ocupação de Máquinas de Academia (TI0148)

Projeto da disciplina de Sistemas Embarcados da Universidade Federal do Ceará (UFC), sob orientação do professor Dário Queiroz.

Protótipo de baixo custo que mostra, em tempo quase real, quais máquinas de uma academia estão ocupadas. Um sensor ultrassônico em cada máquina detecta a presença, e a página indica a próxima máquina livre da ficha de treino do aluno (a ficha é montada pelo professor da academia).

```
HC-SR04 + ESP32-C6 (nó sensor) --ESP-NOW--> ESP32-C6 (gateway, USB) --serial--> ponte Python --> MongoDB Atlas
                                                                                      |
                                                                                      +--> API de leitura local (127.0.0.1:8000, ensaio)
MongoDB Atlas (somente leitura) --> Vercel Functions (/api/*) --> página web (celular)
```

## Estrutura

| Pasta | O que tem |
|---|---|
| `firmware/` | Código dos nós (ESP32-C6, Arduino-ESP32): lógica em C puro testável no PC (`core/`), camada de hardware (`hal/`) e o programa (`app/`). Veja `firmware/README.md`. |
| `server/` | Ponte serial → Mongo (`bridge.py`), API de leitura (`api.py`), rotinas e recomendação, simulador (`criaMaquinas.py`) e o analisador de log do teste prolongado (`analisa_log.py`). |
| `web/` | Página para o aluno (estado das máquinas e próximo exercício), hospedada na Vercel: Vercel Functions só de leitura sobre o Atlas, testes e documentação (metodologia Onda: `web/CLAUDE.md` e `web/ROADMAP.md`). Veja `web/README.md`. |
| `docs/` | Documentação do projeto (proposta, planejamento, decisões). |

## Preparar o servidor

Precisa de Python 3.10 ou mais novo.

```
python3 -m venv venv
venv/bin/pip install -r requirements.txt
cp server/.env.example server/.env     # preencha as credenciais do Atlas; chmod 600 server/.env
```

O `server/.env` nunca vai para o git. A variável `MONGODB_DB` define o banco: `gym_occupancy` (oficial) ou `gym_occupancy_teste` (testes). Uma variável definida na linha de comando vence a do `.env`.

## Rodar

Da raiz do repositório:

```
venv/bin/python -m server.bridge --testar-banco                    # confere a conexão com o Atlas
venv/bin/python -m server.bridge --dry-run                         # lê a serial e só mostra na tela
venv/bin/python -m server.bridge --dry-run --simular               # sem placa, com nós falsos
MONGODB_DB=gym_occupancy_teste venv/bin/python -m server.bridge    # grava no banco de teste
venv/bin/python -m server.criaMaquinas --dry-run                   # simulador de máquinas (banco de teste por padrão)
```

Se o Atlas cair, a ponte guarda as gravações numa fila e as refaz quando ele volta. A API fica em `http://127.0.0.1:8000` (`/health`, `/machines`, `/machines/<n>/history`, `/routines`, `/recommendation`); use `--api-host 0.0.0.0` para outro aparelho da mesma rede acessá-la.

## Testes

```
venv/bin/python -m unittest server.test_api server.test_api_entrada server.test_recomendacao \
    server.test_simulador server.test_bridge server.test_ponte_resiliencia server.test_frame_parser \
    server.test_analisa_log server.test_analisa_log_prontidao
cd firmware && make test
```

## Teste prolongado

Roteiro em `docs/` (nós, ponte e alimentação). Depois de cada etapa:

```
venv/bin/python -m server.analisa_log ~/testes/etapa.log --alvo-parado --nos 1,2 --duracao-min 480
```

## Links

Acompanhamento do planejamento e das tarefas: [Quadro do Trello](https://trello.com/b/rjwRxeJL/ocupacao-de-maquinas-de-academia-ti0148).
