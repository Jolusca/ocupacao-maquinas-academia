# Direção visual: B · Quadra (Onda, Fase 2a)

**Estado:** APROVADA pelo Marcos em 30/11/2026, entre três direções (A · Acolhe, B · Quadra, C · Maré; ver `style-tiles.png`).
Fonte da verdade visual: este arquivo e `public/tokens.css`. Mudar a aparência é mudar só os tokens.

## Briefing (resumo)
- **Adjetivos:** acolhedor e amigável, enérgico e esportivo, direto e rápido.
- **Público:** frequentadores de academia (universitária), no celular, em pé, entre as séries.
- **Gosta:** apps de academia e treino. **Detesta:** academia agressiva (preto com neon), corporativo sem graça, colorido demais, poluído.
- **Domínio:** academia e ensino superior (UFC).

## Conceito
Um **placar**. Cada máquina é uma linha com o número grande e o estado em bloco sólido; o aluno lê em 3 segundos. Esportivo sem agressividade:
giz e tinta como base, cor só para o que importa (livre e ocupada). Acolhimento vem do texto claro, do botão único de ação e do tom das mensagens.

## Paleta (tokens `--cor-*`)
| Papel | Claro | Escuro | Uso |
|---|---|---|---|
| Fundo (giz) | #f1f1ec | #0f1411 | página |
| Superfície | #ffffff | #1a211c | cartões, listas |
| Texto (tinta) | #0f1411 | #f1f1ec | texto, contornos fortes, número da máquina |
| Texto suave | #48504a | #b4bcb5 | apoio |
| Livre (forte) | #07703f, texto branco | #8fe0b0, texto tinta | bloco da máquina livre; selo "Agora" |
| Ocupada (forte) | #b82a14, texto branco | #ffb4a6, texto tinta | bloco da máquina ocupada; selo "Aguarde" |
| Sem sinal | #e2e4de, texto #444c46, borda tracejada | #262d28, texto #c3cbc4 | nó fora do ar |
| Aviso | #fff1cf / #5c3d00 | #3a2c08 / #ffd98a | erro, conexão, dado antigo |
| Foco | #1d4ed8 | #8ab4ff | anel de foco (3 px, afastado 3 px) |

Sem neon, sem degradê. Todo par de texto e fundo tem contraste mínimo de 4,5:1 nos três temas (claro, escuro automático e escuro manual);
`test/contraste.test.js` reprova a mudança que quebrar isso.

## Tipografia (hospedada em `public/fonts/`, licença OFL; nada vem de CDN)
- **Títulos, placar, botões e selos:** Barlow Condensed 800 e 700, em caixa alta, espaçamento de .02em.
- **Texto:** Inter (variável), 16 px, entrelinha 1,5.
- Escala: placar 36 px, título 32 px, subtítulo 24 px, texto 16 px, apoio 14 px.

## Forma e ritmo
Escala de 8 px (`--espaco-1` a `--espaco-4`). Raio de 6 px, contorno de 2 px em tinta, sombra dura de 4 px só no cartão de recomendação.
Alvo de toque mínimo de 48 px; botão de ação de 56 px.

## Componentes-chave
- **Placar da máquina:** bloco escuro com o número (01, 02) e bloco de estado em cor sólida com o texto grande (LIVRE, OCUPADA), nome, "ocupada há N min" e ícone.
  Sem sinal: contorno tracejado, fundo neutro e ícone de alerta (nunca verde, nunca "livre").
- **Resumo do topo:** "1 livre · 1 ocupada · 1 sem sinal", para a decisão de relance.
- **Cartão de recomendação:** selo curto (AGORA, AGUARDE, ATENÇÃO, CONCLUÍDO), título grande, uma linha de detalhe e, quando dá para fazer agora,
  o botão **Fiz este exercício** (um toque marca e avança).
- **Progresso:** "2 de 3 feitos" e barra (`role="progressbar"`).
- **Lista de exercícios:** caixa de seleção de 28 px, situação da máquina de cada exercício em texto colorido; o recomendado tem contorno forte.
- **Movimento:** quando uma máquina muda de situação, o cartão ganha um anel por 1,4 s; sem animação para quem pede menos movimento.

## Faça / Não faça
- Faça: texto + ícone + cor juntos; mostrar carregando, vazio, erro e dado antigo; uma ação principal por tela; frases curtas, sem jargão.
- Não faça: mostrar "Livre" sem sinal; usar só cor para o estado; preto com neon; mais de uma cor de destaque; carregar fonte ou script de terceiros;
  esconder o erro.
