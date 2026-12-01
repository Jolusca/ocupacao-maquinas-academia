# Página web: ocupação de máquinas de academia (TI0148)

Especificação viva (Onda, Fase 1). Fonte única da verdade da página. Hospedagem: Vercel.
Contrato dos dados: `docs/04-decisoes/2026-11-27 - Contrato de dados do Mongo.md` (repositório de notas).

## Diretiva Primária
Nenhum código existente muda sem teste escrito antes (Red, Green, Refactor). Código novo também nasce de teste.

## Contexto
Dois nós ESP32-C6 medem a ocupação de duas máquinas (HC-SR04). A ponte no notebook grava no Atlas
(`gym_occupancy.nodes` = estado atual, `telemetry` = mudanças, `routines` = fichas do professor).
A página lê esses dados, **só leitura**, por Vercel Functions. Nenhuma credencial vai ao navegador.

## Personas
- **Frequentador** (aluno): no celular, em pé, entre séries. Quer saber rápido o que está livre e o que fazer a seguir.
  Baixa paciência: tela única, botões grandes, zero jargão, no máximo 3 toques por operação.
- **Demonstrador** (grupo, na apresentação e no vídeo): precisa que a mudança de estado apareça sozinha, em segundos.
- **Professor** (cadastra fichas): **fora desta entrega** (fase da bolsa). As fichas entram direto na coleção `routines`.

## Fora do escopo (bolsa)
Login, cadastro de ficha pela página, gráficos de uso, ranking, horários de pico, alerta de manutenção, app nativo.

## Épicos
- **E1 Estado das máquinas**: ver livre, ocupada ou sem sinal, em tempo quase real.
- **E2 Próximo exercício**: escolher a ficha e o treino do dia, marcar o que já fez e receber a próxima máquina.
- **E3 Confiabilidade**: a página explica quando algo falha (sem dados, banco fora, sem ficha) em vez de mostrar tela vazia.
- **E4 Hospedagem segura**: publicada na Vercel, banco só leitura, sem segredo no código nem no navegador.

## Histórias e critérios de aceite (BDD)

### E1 Estado das máquinas
**H1.1** Como frequentador, quero ver todas as máquinas com o estado atual, para saber qual está livre.
- Dado que o nó 1 está online com `state` 0, quando abro a página, então vejo "Livre" na máquina 1 com ícone e texto (não só cor).
- Dado que o nó 2 está online com `state` 1, então vejo "Ocupada" na máquina 2.
- Dado que o estado vem do banco, então a ordem das máquinas é pelo número do nó.

**H1.2** Como frequentador, quero saber quando não dá para confiar no estado, para não ir até uma máquina "livre" que está sem sinal.
- Dado que `last_seen` de um nó tem mais de 60 s, ou `online` é falso, então mostro "Sem sinal" (e nunca "Livre").
- Dado que um nó nunca enviou nada (sem documento), então ele não aparece, e as fichas que o usam tratam-no como sem sinal.

**H1.3** Como demonstrador, quero que a página se atualize sozinha, para mostrar a mudança sem recarregar.
- Dado que a página está aberta, quando o estado de uma máquina muda no banco, então a tela muda em até 6 s.
- Dado que a aba está em segundo plano, então a consulta pausa e retoma ao voltar.
- Dado que mostro a atualização, então exibo "atualizado há N s" e a hora da última consulta.

**H1.4** Como frequentador, quero ver há quanto tempo uma máquina está ocupada, para decidir se espero.
- Dado que a máquina está ocupada, então vejo "ocupada há N min" calculado pela última mudança em `telemetry`.

### E2 Próximo exercício
**H2.1** Como frequentador, quero escolher minha ficha e o treino do dia, para receber recomendações.
- Dado que existem fichas, quando escolho uma ficha e um treino (A, B, C), então vejo os exercícios na ordem da ficha.
- Dado que lembro da última escolha, então ela volta no próximo acesso (só neste aparelho).

**H2.2** Como frequentador, quero marcar o que já fiz, para a recomendação avançar.
- Dado que marco o exercício 1 como feito, então a recomendação ignora o 1 e considera o 2.
- Dado que posso desmarcar, e "recomeçar o treino" limpa as marcas (com um toque).

**H2.3** Como frequentador, quero ver o próximo exercício e a máquina, para ir direto a ela.
- Dado que o primeiro pendente tem máquina livre, então a recomendação é esse exercício (motivo `primeira_livre`).
- Dado que o primeiro pendente é **fixo** e está ocupado, então a página diz para **aguardar** e mostra a estimativa.
- Dado que o primeiro pendente é flexível e está ocupado, então recomendo o próximo flexível livre ("pule e volte") e listo os pulados.
- Dado que o exercício não tem aparelho monitorado (peso livre), então ele conta como disponível.
- Dado que todas as máquinas do exercício estão sem sinal, então a página diz que **não consegue recomendar** e por quê.
- Dado que todos os exercícios foram feitos, então a página mostra "Treino concluído".
- Dado que a recomendação usa substituta, então mostro qual máquina usar.

**H2.4** Como demonstrador, quero que a recomendação siga a mesma regra do servidor Python, para o relatório valer pelos dois.
- Dado um conjunto de cenários gerado pela implementação Python, então a implementação JavaScript devolve o mesmo resultado em todos.

### E3 Confiabilidade
**H3.1** Como frequentador, quero uma mensagem clara quando o banco está fora, para não achar que as máquinas estão livres.
- Dado que a consulta ao banco falha, então a API responde 503 em JSON e a página mantém o último estado **marcado como antigo** com aviso visível.
- Dado que nunca houve dado, então a página mostra o estado de erro, não uma lista vazia.

**H3.2** Como frequentador, quero ver estado de carregamento, vazio e erro, para saber o que está acontecendo.
- Dado que a primeira consulta está em andamento, então vejo "Carregando", sem piscar.
- Dado que o banco responde sem nenhuma máquina, então vejo "Nenhuma máquina cadastrada ainda".
- Dado que não há ficha no banco, então vale a ficha de exemplo embutida e a página avisa que é exemplo.

**H3.3** Como frequentador com tecnologia assistiva, quero usar a página por teclado e leitor de tela.
- Dado que mudou o estado de uma máquina, então a mudança é anunciada (região `aria-live` educada).
- Dado que o contraste mínimo é AA, então texto e ícones o cumprem nos temas claro e escuro.

### E4 Hospedagem segura
**H4.1** Como grupo, queremos a página publicada na Vercel, para mostrar por link.
- Dado que o deploy de produção terminou, então `GET /api/health` responde `{"ok": true}` e a página abre sem erro no console.

**H4.2** Como dono do banco, quero que a página só leia, para um defeito ou ataque não alterar dados.
- Dado o usuário do Atlas da página, então ele tem o papel `read` só em `gym_occupancy`.
- Dado qualquer método diferente de GET, então a API responde 405.
- Dado qualquer parâmetro de consulta fora do formato (inteiros ASCII, até 6 dígitos; `feitos` até 50 itens), então 400.
- Dado o repositório público, então não há URI, senha nem `.env` versionados.

### E5 Experiência de uso (acrescentado em 30/11/2026, com a direção visual B · Quadra)
**H5.1** Como frequentador, quero um resumo no topo, para decidir sem ler os cartões.
- Dado que há máquinas, então vejo "1 livre · 1 ocupada" (com "sem sinal" quando houver), e "Nenhuma máquina com sinal" se todas estiverem fora do ar.

**H5.2** Como frequentador, quero marcar o exercício que acabei de fazer com um toque, para não rolar a lista com a mão suada.
- Dado que a recomendação é fazer agora (`primeira_livre`, `pular_e_voltar` ou `sem_aparelho_monitorado`), então vejo o botão "Fiz este exercício" no próprio cartão.
- Dado que o motivo é `aguardar`, `sem_sinal` ou `treino_concluido`, então o botão não aparece.
- Quando toco, o exercício fica feito e a recomendação avança.

**H5.3** Como frequentador, quero ver o progresso do treino, para saber quanto falta.
- Dado que marquei 2 de 3 exercícios, então vejo "2 de 3 feitos" e uma barra com `role="progressbar"`.

**H5.4** Como frequentador, quero notar qual máquina mudou de estado, sem depender de ler tudo de novo.
- Quando uma máquina muda de situação, então o cartão dela é destacado por cerca de 1,4 s (sem animação para quem prefere menos movimento) e o leitor de tela anuncia a mudança.

**H5.5** Como frequentador, quero a página legível no escuro e no claro, seguindo o aparelho.
- Dado `prefers-color-scheme: dark`, então os blocos de livre e ocupada usam tons claros sobre fundo escuro, com contraste mínimo de 4,5:1.

### E6 Modo análise (apoio à apresentação, NÃO é produto) — acrescentado em 30/11/2026
Página separada em `/analise`, sem link na página do aluno, para o grupo mostrar os dados por trás do placar durante a apresentação.
Só mostra o que existe no banco: a **distância bruta não é gravada** (o quadro leva só `N<id>,<estado>,<seq>`); o `dist=` fica no log serial do N01.

**H6.1** Como apresentador, quero ver o documento bruto de cada nó, para mostrar o que a ponte gravou.
- Dado que o banco tem os nós 1 e 2, então vejo `node`, `name`, `state`, `seq`, `last_seen` (e "há N s") e `online`, junto da situação que a página deriva.

**H6.2** Como apresentador, quero ver o ritmo dos quadros, para provar o sinal de vida de 15 s.
- Dado consultas sucessivas, então vejo quantos quadros chegaram desde a última consulta (diferença de `seq`, com a volta em 65535) e o intervalo médio entre quadros.

**H6.3** Como apresentador, quero o histórico de mudanças de estado com a duração de cada uma, para contar a história da demonstração.
- Dado `telemetry` com linhas de um nó, então vejo as últimas mudanças, da mais recente à mais antiga, com hora local, estado, `seq` e quanto tempo durou (a mais recente dura até agora).

**H6.4** Como apresentador, quero ver a saúde da cadeia, para explicar um atraso ao vivo.
- Dado a página aberta, então vejo se o Atlas responde, a latência da consulta e a diferença entre o relógio do navegador e o do servidor.

**H6.5** Como dono do banco, quero que o modo análise só leia.
- Dado `GET /api/raw` e `GET /api/history?node=&limite=`, então valem as mesmas regras de entrada (inteiros ASCII, limite entre 1 e 200, 400 se inválido), 405 para outros métodos e 503 sem vazar o erro do banco.

## Regras de domínio (iguais às do servidor Python)
Ver `server/recomendacao.py` no mesmo repositório: ordem da ficha, `ordem_fixa`, substitutas, peso livre sempre disponível,
estimativa de liberação (média dos usos menos o tempo decorrido; senão a mais antiga; senão sem dados).
Sem sinal: `online` falso **ou** `last_seen` com mais de 60 s.

## Tempo de resposta
Consulta de estado em menos de 1 s (uma consulta ao banco); intervalo de atualização da página: 5 s.
