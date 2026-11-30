// Lógica de apresentação da página: funções puras (testadas sem navegador).

export const LIMITE_ANTIGO_S = 20; // dado com mais de 20 s sem consulta bem-sucedida é marcado como antigo

const ROTULOS = {
  livre: { texto: "Livre", icone: "livre" },
  ocupada: { texto: "Ocupada", icone: "ocupada" },
  sem_sinal: { texto: "Sem sinal", icone: "sem_sinal" },
};

export function rotulo(situacao) {
  return { ...(ROTULOS[situacao] ?? ROTULOS.sem_sinal) };
}

// 4 -> "agora", 45 -> "45 s", 420 -> "7 min", 3900 -> "1 h 05 min"
export function duracao(segundos) {
  if (typeof segundos !== "number" || Number.isNaN(segundos)) return "—";
  const s = Math.floor(segundos);
  if (s < 5) return "agora";
  if (s < 60) return `${s} s`;
  if (s < 3600) return `${Math.floor(s / 60)} min`;
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  return m === 0 ? `${h} h` : `${h} h ${String(m).padStart(2, "0")} min`;
}

export function ocupadaHa(desdeIso, agoraMs) {
  const t = typeof desdeIso === "string" ? Date.parse(desdeIso) : NaN;
  if (Number.isNaN(t)) return null;
  const d = duracao((agoraMs - t) / 1000);
  return d === "agora" ? "ocupada agora" : `ocupada há ${d}`;
}

export function atualizadoHa(ultimaOkMs, agoraMs) {
  if (ultimaOkMs === null || ultimaOkMs === undefined) return "ainda sem dados";
  const d = duracao((agoraMs - ultimaOkMs) / 1000);
  return d === "agora" ? "atualizado agora" : `atualizado há ${d}`;
}

// "carregando" | "erro" | "vazio" | "ok" | "antigo"
export function estadoDaTela({ carregando, maquinas, erro, ultimaOkMs, agoraMs }) {
  if (maquinas === null || maquinas === undefined) return erro ? "erro" : carregando ? "carregando" : "erro";
  if (maquinas.length === 0 && !erro) return "vazio";
  const velho = ultimaOkMs !== null && (agoraMs - ultimaOkMs) / 1000 > LIMITE_ANTIGO_S;
  if (erro || velho) return "antigo";
  return "ok";
}

export function nomeMaquina(m) {
  const nome = typeof m.name === "string" ? m.name.trim() : "";
  if (!nome || /^maquina_\d+$/.test(nome)) return `Máquina ${m.node}`;
  return nome;
}

const nomeDoNo = (no) => `Máquina ${no}`;

function estimativa(est) {
  if (!est) return "";
  if (est.tipo === "media") {
    return est.segundos > 0 ? `Deve liberar em cerca de ${duracao(est.segundos)}.` : "Deve liberar a qualquer momento.";
  }
  if (est.tipo === "ocupada_ha_mais_tempo") return `Está ocupada há ${duracao(est.segundos)}; ainda sem média de uso para estimar.`;
  return "Ainda sem histórico para estimar quando libera.";
}

// resposta: corpo de /api/recommendation. nomesPorOrdem: {ordem: nome do exercício}. extra.principal: nó principal
// do exercício (para dizer que a máquina é uma substituta).
const SELOS = { ok: "Agora", espera: "Aguarde", aviso: "Atenção", fim: "Concluído" };

export function textoRecomendacao(resposta, nomesPorOrdem = {}, extra = {}) {
  const t = textoBase(resposta, nomesPorOrdem, extra);
  return { ...t, selo: SELOS[t.tom] };
}

function textoBase(resposta, nomesPorOrdem, extra) {
  const r = resposta?.recomendacao;
  const maq = r && r.maquina !== null && r.maquina !== undefined ? nomeDoNo(r.maquina) : null;
  switch (resposta?.motivo) {
    case "primeira_livre": {
      const subst = extra.principal && r && extra.principal !== r.maquina ? ` (no lugar da ${nomeDoNo(extra.principal)}, que está ocupada)` : "";
      return { titulo: `Próximo: ${r.exercicio}`, detalhe: `${maq} está livre${subst}.`, tom: "ok" };
    }
    case "pular_e_voltar": {
      const lista = resposta.pulados.map((o) => nomesPorOrdem[o] ?? `exercício ${o}`).join(", ");
      const onde = maq ? `${maq} está livre. ` : "Não usa máquina monitorada. ";
      return { titulo: `Próximo: ${r.exercicio}`, detalhe: `${onde}Pule e volte depois em: ${lista}.`, tom: "ok" };
    }
    case "sem_aparelho_monitorado":
      return { titulo: `Próximo: ${r.exercicio}`, detalhe: "Esse exercício é sem máquina monitorada: pode fazer agora.", tom: "ok" };
    case "aguardar":
      return { titulo: `Aguarde: ${r.exercicio}`, detalhe: `${maq} está ocupada. ${estimativa(resposta.estimativa)}`.trim(), tom: "espera" };
    case "sem_sinal": {
      const quais = (resposta.sem_sinal ?? []).map(nomeDoNo).join(", ");
      return { titulo: "Não dá para recomendar agora", detalhe: quais ? `Sem sinal de: ${quais}. Pergunte ao instrutor.` : "Sem sinal das máquinas.", tom: "aviso" };
    }
    case "treino_concluido":
      return { titulo: "Treino concluído", detalhe: "Todos os exercícios foram feitos. Bom descanso!", tom: "fim" };
    default:
      return { titulo: "Sem recomendação", detalhe: "Não foi possível calcular agora.", tom: "aviso" };
  }
}

export function alternarFeito(feitos, ordem) {
  const s = new Set(feitos);
  if (s.has(ordem)) s.delete(ordem);
  else s.add(ordem);
  return [...s].sort((a, b) => a - b);
}

export const chaveTreino = (rotinaId, treino) => `treino:${rotinaId}:${treino}`;

// Frases para o leitor de tela: só o que mudou de situação entre duas consultas (a primeira carga não anuncia).
export function mudancas(antes, depois) {
  if (!antes) return [];
  const anterior = new Map(antes.map((m) => [m.node, m.situacao]));
  return depois
    .filter((m) => anterior.get(m.node) !== m.situacao)
    .map((m) => `${nomeMaquina(m)}: ${rotulo(m.situacao).texto.toLowerCase()}`);
}

// "1 livre · 1 ocupada", "2 livres", "Nenhuma máquina com sinal" (vazio se não há máquinas)
export function resumo(maquinas) {
  if (!maquinas || maquinas.length === 0) return "";
  const n = (sit) => maquinas.filter((m) => m.situacao === sit).length;
  const livres = n("livre");
  const ocupadas = n("ocupada");
  const sem = maquinas.length - livres - ocupadas;
  if (livres + ocupadas === 0) return "Nenhuma máquina com sinal";
  const partes = [];
  if (livres) partes.push(`${livres} ${livres === 1 ? "livre" : "livres"}`);
  if (ocupadas) partes.push(`${ocupadas} ${ocupadas === 1 ? "ocupada" : "ocupadas"}`);
  if (sem) partes.push(`${sem} sem sinal`);
  return partes.join(" · ");
}

// Progresso do treino: só conta os feitos que existem no treino.
export function progresso(treino, feitos) {
  if (!treino) return { feitos: 0, total: 0, texto: "", completo: false };
  const ordens = new Set(treino.exercicios.map((e) => e.ordem));
  const feitosValidos = new Set(feitos.filter((o) => ordens.has(o))).size;
  const total = ordens.size;
  return { feitos: feitosValidos, total, texto: `${feitosValidos} de ${total} feitos`, completo: total > 0 && feitosValidos === total };
}

const MOTIVOS_FAZER_AGORA = new Set(["primeira_livre", "pular_e_voltar", "sem_aparelho_monitorado"]);

// O botão "Fiz este exercício" só aparece quando o aluno pode fazê-lo agora.
export function podeMarcarFeito(resposta) {
  return Boolean(resposta && MOTIVOS_FAZER_AGORA.has(resposta.motivo) && resposta.recomendacao);
}
