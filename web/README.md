# web: página da ocupação de máquinas (Vercel)

Página para o aluno ver, no celular, quais máquinas estão **livres, ocupadas ou sem sinal** e qual exercício da ficha fazer a seguir.
Estática (`public/`) mais quatro Vercel Functions (`api/`) que **só leem** o Atlas. Nenhuma credencial vai ao navegador.

```
ponte (notebook) → Atlas (gym_occupancy) ← Vercel Functions (/api/*) ← página (public/)
```

| Rota | O que devolve |
|---|---|
| `GET /api/health` | `{"ok": true, "mongo": {"ok": true}}` |
| `GET /api/machines` | estado de cada máquina: `situacao` (`livre`, `ocupada`, `sem_sinal`), `ocupada_desde` |
| `GET /api/routines` | fichas de treino (as do banco; senão a de exemplo, com `"exemplo": true`) |
| `GET /api/recommendation?rotina=&treino=&feitos=1,2` | próximo exercício e máquina |
| `GET /api/raw` | (análise) documentos brutos de `nodes` e a hora do servidor |
| `GET /api/history?node=&limite=` | (análise) últimas mudanças de estado de um nó (limite até 200) |

**Modo análise (`/analise`)**: página sem link na do aluno, só para a apresentação (saúde da cadeia, documento bruto de cada nó, ritmo dos quadros, histórico com durações). Mostra só o que o banco guarda: a distância bruta não é gravada.

Erros: 400 parâmetro inválido, 404, 405 (só GET), 503 banco fora. Sempre JSON, sem detalhe do banco.

**Sem sinal** = `online` falso **ou** `last_seen` com mais de 60 s (tolera 30 s de diferença entre relógios).

## Rodar e testar

```
cd web
npm install
npm test                 # 98 testes, sem rede
node dev.js              # http://127.0.0.1:3000 com dados de demonstração (2 máquinas simuladas)
SEM_SINAL=1 node dev.js  # acrescenta uma 3ª máquina sem sinal
MONGODB_URI='...' node dev.js   # o mesmo, lendo o Atlas de verdade
```

A recomendação em JavaScript (`lib/recomendacao.js`) é conferida contra a do Python (`server/recomendacao.py`): `npm run vetores`
regenera os cenários a partir do Python (`test/gera_vetores.py`) e `npm test` exige o mesmo resultado nos 11.200 cenários.

## Publicar na Vercel

Variáveis de ambiente do projeto (Production):

| Variável | Valor |
|---|---|
| `MONGODB_URI` | URI de um usuário do Atlas com o papel **read** só em `gym_occupancy` (nunca o usuário da ponte) |
| `MONGODB_DB` | `gym_occupancy` (padrão) |

O Atlas precisa aceitar a Vercel: as funções saem por IPs variáveis, então a lista de IPs fica com `0.0.0.0/0` enquanto a página estiver no ar
(o risco é limitado pelo usuário só de leitura). Decisão de 30/11/2026: manter até as notas saírem, porque fechar derruba a página durante a correção.

```
vercel deploy --prod
curl https://<endereço>/api/health
```

## Organização

| Pasta | Conteúdo |
|---|---|
| `CLAUDE.md`, `ROADMAP.md` | especificação viva e blueprint (metodologia Onda) |
| `design/DESIGN.md`, `design/style-tiles.png`, `public/tokens.css` | direção visual B · Quadra (aprovada), as 3 opções comparadas e os tokens |
| `lib/` | regras puras: recomendação, rotinas, estado, rotas, acesso ao Mongo |
| `api/` | adaptadores finos das Vercel Functions |
| `public/` | página (HTML, CSS, JS sem build; CSP estrita) |
| `test/` | testes (`node --test`), vetores gerados pelo Python |
