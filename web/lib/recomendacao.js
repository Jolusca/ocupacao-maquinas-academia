// Recomendação do próximo exercício (porta de server/recomendacao.py; os testes comparam os dois).
//
// Regras:
//  - segue a ordem da ficha: o primeiro exercício pendente é o candidato natural;
//  - cada exercício pode usar a máquina principal ou uma substituta que o professor definiu;
//  - se o exercício está ocupado e é "ordem_fixa", espera (não pula): estima quem libera primeiro;
//  - se está ocupado mas é flexível, "pula e volta": recomenda o próximo flexível livre;
//  - exercício fixo que está livre mas fora da vez não é recomendado antes da hora;
//  - exercício sem aparelho monitorado (peso livre) conta como disponível;
//  - máquina sem sinal (offline ou nunca ouvida) não é recomendada.
//
// Código puro (sem rede e sem banco): o estado e o histórico entram como argumento.

export const LIVRE = "livre";
export const OCUPADA = "ocupada";
export const SEM_SINAL = "sem_sinal";

const dataValida = (d) => d instanceof Date && !Number.isNaN(d.getTime());

// Arredondamento do Python (metade para o par): round(2.5) = 2, round(3.5) = 4.
export function arredondar(x) {
  const piso = Math.floor(x);
  const dif = x - piso;
  if (dif < 0.5) return piso;
  if (dif > 0.5) return piso + 1;
  return piso % 2 === 0 ? piso : piso + 1;
}

// Linhas de telemetry válidas, da mais antiga para a mais nova (o Mongo devolve em qualquer ordem).
function linhas(historico) {
  return (historico ?? [])
    .filter((d) => d && (d.state === 0 || d.state === 1) && dataValida(d.ts))
    .sort((a, b) => a.ts.getTime() - b.ts.getTime());
}

// Duração, em segundos, de cada uso que já terminou (de uma linha state 1 até a state 0 seguinte).
export function usosConcluidos(historico) {
  const duracoes = [];
  let inicio = null;
  for (const d of linhas(historico)) {
    if (d.state === 1) {
      if (inicio === null) inicio = d.ts;
    } else if (inicio !== null) {
      duracoes.push((d.ts.getTime() - inicio.getTime()) / 1000);
      inicio = null;
    }
  }
  return duracoes;
}

// Quando a máquina ficou ocupada (se a última linha do histórico é um state 1); senão null.
export function ocupadaDesde(historico) {
  const todas = linhas(historico);
  const ultima = todas[todas.length - 1];
  return ultima && ultima.state === 1 ? ultima.ts : null;
}

export function situacao(maquinas, no) {
  const doc = maquinas[no];
  if (!doc || !doc.online) return SEM_SINAL;
  return doc.state === 1 ? OCUPADA : LIVRE;
}

// Menor valor pela chave; no empate fica o primeiro (como min() do Python).
function primeiroMenor(itens, chave) {
  return itens.reduce((melhor, x) => (chave(x) < chave(melhor) ? x : melhor));
}
function primeiroMaior(itens, chave) {
  return itens.reduce((melhor, x) => (chave(x) > chave(melhor) ? x : melhor));
}

// Quem deve liberar primeiro. out: [tipo, nó, segundos]
//   "media": duração média dos usos já registrados menos o tempo que a máquina está ocupada;
//   "ocupada_ha_mais_tempo": sem média, a que está ocupada há mais tempo;
//   "sem_dados": sem nenhum registro (segundos = null).
export function estimarLiberacao(nosOcupados, historicoFn, agora) {
  const itens = nosOcupados.map((no) => {
    let historico;
    try {
      historico = historicoFn(no) ?? [];
    } catch {
      historico = [];
    }
    const usos = usosConcluidos(historico);
    const desde = ocupadaDesde(historico);
    return [
      no,
      usos.length ? usos.reduce((a, b) => a + b, 0) / usos.length : null,
      desde ? (agora.getTime() - desde.getTime()) / 1000 : null,
    ];
  });
  const comMedia = itens
    .filter(([, media, decorrido]) => media !== null && decorrido !== null)
    .map(([no, media, decorrido]) => [no, Math.max(0, media - decorrido)]);
  if (comMedia.length) {
    const [no, resta] = primeiroMenor(comMedia, (x) => x[1]);
    return ["media", no, arredondar(resta)];
  }
  const comTempo = itens.filter(([, , decorrido]) => decorrido !== null).map(([no, , decorrido]) => [no, decorrido]);
  if (comTempo.length) {
    const [no, decorrido] = primeiroMaior(comTempo, (x) => x[1]);
    return ["ocupada_ha_mais_tempo", no, arredondar(decorrido)];
  }
  return ["sem_dados", nosOcupados[0], null];
}

function item(e, no, maquinas) {
  const doc = no !== null ? maquinas[no] : null;
  return {
    ordem: e.ordem,
    exercicio: e.nome,
    maquina: no,
    nome_maquina: no !== null && doc ? (doc.name ?? null) : null,
    aparelho_monitorado: no !== null,
  };
}

// in:
//   treino: {nome, exercicios: [...]} já normalizado (lib/rotinas.js);
//   maquinas: {nó: documento de nodes (state, online, name)};
//   historicoFn(nó) -> linhas de telemetry do nó, só usada para estimar quem libera primeiro;
//   feitos: números de "ordem" dos exercícios que o aluno já fez neste treino.
// out: {motivo, recomendacao (ou null), pulados, sem_sinal, estimativa (só em "aguardar")}.
//   motivo: primeira_livre | pular_e_voltar | sem_aparelho_monitorado | aguardar | sem_sinal | treino_concluido
export function recomendar(treino, maquinas, historicoFn, feitos = [], agora = new Date()) {
  const feitosSet = new Set(feitos);
  const pendentes = treino.exercicios.filter((e) => !feitosSet.has(e.ordem)).sort((a, b) => a.ordem - b.ordem);
  const todosNos = new Set();
  for (const e of treino.exercicios) {
    if (e.maquina) todosNos.add(e.maquina);
    for (const s of e.substitutas) todosNos.add(s);
  }
  const semSinal = [...todosNos].filter((n) => situacao(maquinas, n) === SEM_SINAL).sort((a, b) => a - b);

  const resposta = (motivo, recomendacao = null, pulados = [], estimativa = null) => {
    const saida = { motivo, recomendacao, pulados: [...pulados], sem_sinal: semSinal };
    if (estimativa !== null) saida.estimativa = estimativa;
    return saida;
  };

  if (pendentes.length === 0) return resposta("treino_concluido");

  // [true, nó ou null] se dá para fazer agora; sem aparelho monitorado também conta.
  const disponivel = (e) => {
    if (!e.maquina) return [true, null];
    for (const no of [e.maquina, ...e.substitutas]) {
      if (situacao(maquinas, no) === LIVRE) return [true, no];
    }
    return [false, null];
  };

  const pulados = [];
  for (let i = 0; i < pendentes.length; i += 1) {
    const e = pendentes[i];
    const [ok, no] = disponivel(e);
    if (ok && (i === 0 || !e.ordem_fixa)) {
      let motivo;
      if (!e.maquina) motivo = i === 0 ? "sem_aparelho_monitorado" : "pular_e_voltar";
      else motivo = i === 0 ? "primeira_livre" : "pular_e_voltar";
      return resposta(motivo, item(e, no, maquinas), pulados);
    }
    if (!ok && e.ordem_fixa && i === 0) break; // o primeiro é fixo e está ocupado: não pula, espera
    pulados.push(e.ordem);
  }

  // Nada disponível na vez: o primeiro pendente é o que se espera.
  const primeiro = pendentes[0];
  const candidatos = primeiro.maquina !== null ? [primeiro.maquina, ...primeiro.substitutas] : [];
  const ocupados = candidatos.filter((n) => situacao(maquinas, n) === OCUPADA);
  if (ocupados.length === 0) return resposta("sem_sinal"); // as máquinas do exercício estão sem sinal
  const [tipo, no, segundos] = estimarLiberacao(ocupados, historicoFn, agora);
  return resposta("aguardar", item(primeiro, no, maquinas), [], { tipo, segundos });
}
