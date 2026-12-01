# Blueprint técnico da página (Onda, Fase 3)

Entrega: gravação do vídeo na **quinta 03/12/2026**, entrega na **sexta 04/12/2026**.
Prazo da fórmula Onda (`Fase 2 + soma dos pesos + 2 dias`) não se aplica em dias úteis: o semestre impõe a data, então os pesos abaixo
são **horas de trabalho comprimidas** (Pequeno ≈ 1 h, Médio ≈ 2 h) e a ordem segue o risco.

## Arquitetura

```
 ESP-NOW → gateway (notebook) → ponte Python → Atlas (gym_occupancy)
                                                  ↑ leitura (usuário só leitura)
 navegador → Vercel (estático: /)  →  Vercel Functions (/api/*)  ┘
```

- Funções Node 22, módulos ES, driver oficial `mongodb`; o cliente é criado uma vez por instância (cache em módulo).
- Variáveis de ambiente (só na Vercel e num `.env` local ignorado pelo git): `MONGODB_URI` (usuário só leitura), `MONGODB_DB` (padrão `gym_occupancy`).
- Sem build: HTML, CSS e JavaScript simples em `public/`. Sem framework.
- Testes: `node --test` (sem dependência além do driver).
- O Atlas precisa aceitar a Vercel: as funções saem por IPs dinâmicos, então a lista de IPs do Atlas fica `0.0.0.0/0`. A mitigação é o usuário **só leitura em um banco** e a senha só na Vercel.

## Modelo de dados (somente leitura)

| Coleção | Campos usados |
|---|---|
| `nodes` | `node`, `name`, `state` (0/1), `seq`, `last_seen` (UTC), `online` |
| `telemetry` | `node`, `state`, `seq`, `ts` (UTC); uma linha por mudança |
| `routines` | `id`, `nome`, `treinos[].{nome, exercicios[].{ordem, nome, maquina, substitutas, ordem_fixa}}` |

## Contrato da API (igual ao da ponte Python, mais `situacao`)

| Rota | Resposta |
|---|---|
| `GET /api/health` | `{"ok": true, "mongo": {"ok": bool}}` (200 mesmo com banco fora; `mongo.ok` diz o estado) |
| `GET /api/machines` | `[{node, name, state, seq, last_seen, online, situacao, ocupada_desde}]`; `situacao` ∈ `livre` `ocupada` `sem_sinal` |
| `GET /api/routines` | lista de rotinas validadas e normalizadas (ou a de exemplo, com `"exemplo": true`) |
| `GET /api/recommendation?rotina=&treino=&feitos=1,2` | `{motivo, recomendacao, pulados, sem_sinal, estimativa?, rotina, treino, feitos}` |
| Erros | 400 parâmetro inválido · 404 rota/rotina/treino · 405 método · 503 banco fora · 500 interno (sempre JSON `{"erro": "..."}`) |

Todas as respostas: `Cache-Control: no-store`, `Content-Type: application/json; charset=utf-8`.

## Módulos

### M1 · Recomendação (porta de `server/recomendacao.py`) — Médio
**Status:** ✅ Concluído (30/11/2026): 11.200 cenários idênticos aos do Python; 10 mutantes mortos (rodada 1 achou lacunas nos cenários; corrigidas)
Histórias: H2.3, H2.4. Teste: vetores gerados pelo Python (`test/vetores_recomendacao.json`).

### M2 · Rotinas: validar, normalizar, exemplo embutido — Pequeno
**Status:** ✅ Concluído (30/11/2026): 27 documentos com as mesmas mensagens do Python; exemplo embutido igual ao arquivo do servidor
Histórias: H3.2, H4.2. Teste: mesmos erros em português que `validar_rotina` do Python (`test/vetores_rotinas.json`).

### M3 · Estado das máquinas: situação, sem sinal, ocupada desde — Pequeno
**Status:** ✅ Concluído (30/11/2026): achado real: relógio do notebook adiantado derrubava o nó para "sem sinal"; tolerância de 30 s, com teste
Histórias: H1.1, H1.2, H1.4. Teste: limites de 60 s, nó offline, estado inválido.

### M4 · Rotas da API e acesso ao Mongo — Médio
**Status:** ✅ Concluído (30/11/2026): rotas, 400/404/405/503, banco fora sem vazar o erro; fonte só de leitura (find e ping)
Histórias: H3.1, H4.2. Teste: rotas com fonte falsa (200, 400, 404, 405, 503), sem rede.

### M5 · Página (HTML, CSS, JS) com todos os estados — Médio
**Status:** ✅ Concluído (30/11/2026): lógica, contraste AA (3 temas), página inteira em jsdom e conferência visual no Chrome (celular e desktop)
Histórias: H1.1 a H1.4, H2.1 a H2.3, H3.1 a H3.3. Teste: funções de apresentação (`public/logica.js`) sem navegador; conferência visual no navegador.

### M7 · Design B · Quadra e UX (resumo, "Fiz este exercício", progresso) — Médio
**Status:** ✅ Concluído (30/11/2026): direção B aprovada entre 3 style tiles; fontes OFL hospedadas por nós; tokens claro e escuro com contraste AA testado; 76 testes no total
Histórias: H5.1 a H5.5. Teste: lógica (`resumo`, `progresso`, `podeMarcarFeito`, selos), contraste dos blocos sólidos, página inteira em jsdom.

### M8 · Modo análise (`/analise`, apoio à apresentação) — Médio
**Status:** ✅ Concluído (30/11/2026): `/api/raw` e `/api/history` (somente leitura, 400/405/503), página `/analise` sem link na do aluno (saúde da cadeia, documento bruto por nó, ritmo dos quadros por `seq`, histórico com durações, JSON bruto); 98 testes no total. Limite assumido: a distância bruta não é gravada no banco
Histórias: H6.1 a H6.5. Rotas `GET /api/raw` e `GET /api/history`; página `public/analise.html`; lógica pura em `public/analise-logica.js`. Teste: rotas, lógica (seq com volta, intervalo, durações, relógio) e página em jsdom.

### M6 · Deploy na Vercel e homologação — Pequeno
**Status:** ✅ Concluído (30/11/2026): produção em https://ocupacao-maquinas-academia.vercel.app lendo o Atlas com o usuário `pagina` (papel `read@gym_occupancy`, sem permissão de escrita, conferido por `connectionStatus`): /api/health `mongo.ok=true`, 2 máquinas e 2 fichas vindas do banco; sem a ponte rodando as máquinas aparecem como sem sinal (correto). Falta só o ensaio com a ponte gravando ao vivo
Histórias: H4.1, H4.2. Teste: `/api/health` e fumaça das rotas em produção; auditoria de segredos no repositório.

## Rastreabilidade (história → módulo)

| História | Módulo(s) |
|---|---|
| H1.1, H1.2, H1.4 | M3, M5 |
| H1.3 | M5 |
| H2.1, H2.2 | M2, M5 |
| H2.3, H2.4 | M1, M5 |
| H3.1 | M4, M5 |
| H3.2, H3.3 | M2, M5 |
| H4.1, H4.2 | M4, M6 |
| H5.1 a H5.5 | M5, M7 |
| H6.1 a H6.5 | M4, M8 |

## Riscos

| Risco | Mitigação |
|---|---|
| Atlas bloqueia a Vercel | Lista de IPs `0.0.0.0/0` enquanto durar a entrega; usuário só leitura |
| Regra de recomendação diverge do Python | Vetores gerados pelo Python viram teste |
| Cold start da função passa de 1 s | Cliente do Mongo em cache; ensaio antes de gravar |
| Rede do laboratório bloqueia a porta 27017 | A ponte grava de onde houver rede; a página só precisa da Vercel (HTTPS) |
