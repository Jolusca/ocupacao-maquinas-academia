# Direção visual da página (Onda, Fase 2) — PROVISÓRIA

**Estado:** o projeto não tem identidade visual. A skill pede 3 style tiles e escolha humana; por causa do prazo (vídeo em 03/12)
partimos de um starter neutro e acessível. **Aguarda aprovação do Marcos**; trocar é mudar só `public/tokens.css`.

## Conceito
Informação de relance, no celular, em pé, entre séries. Sem marca, sem enfeite: estado grande, texto sempre junto da cor.

## Paleta (tokens em `public/tokens.css`)
| Papel | Claro | Escuro | Uso |
|---|---|---|---|
| Fundo / superfície | #f4f6f9 / #fff | #0e1217 / #171d25 | página / cartões |
| Texto / suave | #121820 / #465263 | #eef1f5 / #b0bac8 | |
| Primária | #0a56a3 | #7ab8ff | botão do treino, foco |
| Livre | #0a5427 sobre #e2f4e8 | #93e3ae sobre #113222 | máquina livre, recomendação "ok" |
| Ocupada | #861a10 sobre #fce6e3 | #ffb8ac sobre #3d1914 | máquina ocupada, "aguarde" |
| Sem sinal | #38424f sobre #e8ecf1 (borda tracejada) | #c6cfdb sobre #242c36 | nó fora do ar |
| Aviso | #5c3d00 sobre #fff1cf | #ffd98a sobre #3a2c08 | erro e conexão |

Todo par texto/fundo tem contraste de pelo menos 4,5:1; `test/contraste.test.js` reprova a mudança que quebrar isso.

## Tipografia
Pilha do sistema (`system-ui`): sem fonte externa (a CSP só aceita a própria origem), carrega instantâneo. Situação da máquina em 1,6 rem, peso 800.

## Componentes
- **Cartão de máquina:** ícone + nome + situação em texto + "ocupada há N min". Livre = borda cheia, ocupada = borda cheia, sem sinal = borda **tracejada**.
  A situação nunca depende só da cor (daltonismo, sol na tela).
- **Recomendação:** cartão com título grande ("Próximo: Supino") e uma linha de detalhe.
- **Lista de exercícios:** alvo de toque de 48 px; o próximo exercício recomendado tem borda de 3 px.

## Faça / Não faça
- Faça: texto + ícone + cor juntos; estados de carregando, vazio, erro e dado antigo sempre visíveis.
- Não faça: mostrar "Livre" quando não há sinal; esconder erro; usar só cor; carregar fonte ou script externo.
