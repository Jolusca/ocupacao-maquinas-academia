// Página: consulta a API a cada 5 s e desenha as máquinas e a recomendação.
// Os textos vêm do banco (fichas do professor): só entram na tela por textContent, nunca por innerHTML.

import {
  rotulo, ocupadaHa, atualizadoHa, estadoDaTela, textoRecomendacao, alternarFeito, nomeMaquina, chaveTreino, mudancas,
  resumo, progresso, podeMarcarFeito,
} from "./logica.js";

const INTERVALO_MS = 5000;
const TEMPO_LIMITE_MS = 4000;
const NS = "http://www.w3.org/2000/svg";

const $ = (id) => document.getElementById(id);
const estado = {
  carregando: true, maquinas: null, erro: false, ultimaOkMs: null,
  rotinas: [], exemplo: false, rotinasCarregadas: false,
  rotinaId: null, treino: null, feitos: [],
  recomendacao: null, erroRecomendacao: false,
};
let temporizador = null;
let situacaoAnterior = null; // situação de cada máquina na última desenhada, para destacar a que mudou
let emAndamento = false;

// ---------- armazenamento local (só conveniência; a página funciona sem ele) ----------
const guardar = {
  ler(chave) {
    try { return JSON.parse(localStorage.getItem(chave)); } catch { return null; }
  },
  gravar(chave, valor) {
    try { localStorage.setItem(chave, JSON.stringify(valor)); } catch { /* sem armazenamento: tudo bem */ }
  },
};

// ---------- DOM ----------
function el(tag, { classe, texto, atributos } = {}, ...filhos) {
  const e = document.createElement(tag);
  if (classe) e.className = classe;
  if (texto !== undefined) e.textContent = texto;
  for (const [k, v] of Object.entries(atributos ?? {})) e.setAttribute(k, v);
  e.append(...filhos);
  return e;
}

const ICONES = {
  livre: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-1.5 14.5-4-4 1.4-1.4 2.6 2.6 5.6-5.6 1.4 1.4z",
  ocupada: "M12 2a5 5 0 1 1 0 10 5 5 0 0 1 0-10zm0 12c5.5 0 9 2.7 9 6v2H3v-2c0-3.3 3.5-6 9-6z",
  sem_sinal: "M12 2a10 10 0 1 0 0 20 10 10 0 0 0 0-20zm-1 15v-2h2v2zm0-4V7h2v6z",
};
function icone(tipo) {
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 24 24");
  svg.setAttribute("aria-hidden", "true");
  svg.setAttribute("fill", "currentColor");
  const p = document.createElementNS(NS, "path");
  p.setAttribute("d", ICONES[tipo] ?? ICONES.sem_sinal);
  svg.append(p);
  return svg;
}

// ---------- rede ----------
async function buscarJson(url) {
  const controle = new AbortController();
  const t = setTimeout(() => controle.abort(), TEMPO_LIMITE_MS);
  try {
    const r = await fetch(url, { cache: "no-store", signal: controle.signal, headers: { Accept: "application/json" } });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    return await r.json();
  } finally {
    clearTimeout(t);
  }
}

// ---------- desenho ----------
function desenharAtualizacao() {
  $("atualizacao").textContent = atualizadoHa(estado.ultimaOkMs, Date.now());
}

function desenharMaquinas() {
  const agora = Date.now();
  const tela = estadoDaTela({ ...estado, agoraMs: agora });
  const lista = $("lista-maquinas");
  const vazio = $("estado-vazio");
  const aviso = $("aviso");
  $("resumo").textContent = tela === "ok" || tela === "antigo" ? resumo(estado.maquinas) : "";
  document.body.classList.toggle("antigo", tela === "antigo" || tela === "erro");
  lista.setAttribute("aria-busy", tela === "carregando" ? "true" : "false");
  lista.classList.toggle("antiga", tela === "antigo");
  lista.replaceChildren();
  vazio.hidden = true;
  aviso.hidden = true;

  if (tela === "carregando") {
    vazio.hidden = false;
    vazio.textContent = "Carregando as máquinas…";
    return;
  }
  if (tela === "erro") {
    vazio.hidden = false;
    vazio.textContent = "Não consegui falar com o servidor. Vou tentar de novo em instantes.";
    return;
  }
  if (tela === "vazio") {
    vazio.hidden = false;
    vazio.textContent = "Nenhuma máquina cadastrada ainda.";
    return;
  }
  if (tela === "antigo") {
    aviso.hidden = false;
    aviso.textContent = `Sem conexão com o servidor. Estes dados são ${atualizadoHa(estado.ultimaOkMs, agora).replace("atualizado ", "")} e podem estar desatualizados.`;
  } else if (estado.maquinas.every((m) => m.situacao === "sem_sinal")) {
    aviso.hidden = false;
    aviso.textContent = "Nenhuma máquina está com sinal. O coletor ou a ponte podem estar desligados.";
  }
  for (const m of estado.maquinas) {
    const r = rotulo(m.situacao);
    const tempo = m.situacao === "ocupada" ? ocupadaHa(m.ocupada_desde, agora) : null;
    const mudou = situacaoAnterior !== null && situacaoAnterior.get(m.node) !== undefined && situacaoAnterior.get(m.node) !== m.situacao;
    lista.append(
      el("li", { classe: `maquina ${m.situacao}${mudou ? " mudou" : ""}` },
        el("span", { classe: "numero", texto: String(m.node).padStart(2, "0"), atributos: { "aria-hidden": "true" } }),
        el("div", { classe: "corpo" },
          el("span", { classe: "situacao", texto: r.texto }),
          el("span", { classe: "nome", texto: nomeMaquina(m) }),
          el("span", { classe: "tempo", texto: tempo ?? "" }),
          icone(r.icone),
        ),
      ),
    );
  }
  situacaoAnterior = new Map(estado.maquinas.map((m) => [m.node, m.situacao]));
}

function treinoAtual() {
  const rotina = estado.rotinas.find((r) => r.id === estado.rotinaId);
  return { rotina, treino: rotina?.treinos.find((t) => t.nome === estado.treino) };
}

function desenharFichas() {
  const sel = $("ficha");
  sel.replaceChildren(...estado.rotinas.map((r) => el("option", { texto: r.nome, atributos: { value: r.id } })));
  sel.disabled = estado.rotinas.length === 0;
  if (estado.rotinaId) sel.value = estado.rotinaId;
  $("nota-exemplo").hidden = !estado.exemplo;

  const { rotina } = treinoAtual();
  $("treinos").replaceChildren(...(rotina?.treinos ?? []).map((t) => {
    const b = el("button", { texto: t.nome, atributos: { type: "button", "aria-pressed": String(t.nome === estado.treino) } });
    b.addEventListener("click", () => escolher(estado.rotinaId, t.nome));
    return b;
  }));
}

function desenharProgresso() {
  const { treino } = treinoAtual();
  const p = progresso(treino, estado.feitos);
  $("progresso").textContent = p.texto;
  const barra = $("barra");
  barra.setAttribute("aria-valuenow", String(p.feitos));
  barra.setAttribute("aria-valuemax", String(p.total));
  $("barra-cheia").style.width = p.total ? `${Math.round((p.feitos / p.total) * 100)}%` : "0%";
  $("progresso").closest(".progresso-bloco").hidden = !treino;
}

function desenharExercicios() {
  const { treino } = treinoAtual();
  const ol = $("exercicios");
  ol.replaceChildren();
  $("recomecar").hidden = !treino || estado.feitos.length === 0;
  desenharProgresso();
  if (!treino) return;
  for (const e of treino.exercicios) {
    const marca = el("input", { atributos: { type: "checkbox", "data-ordem": String(e.ordem) } });
    marca.checked = estado.feitos.includes(e.ordem);
    marca.addEventListener("change", () => marcar(e.ordem));
    ol.append(
      el("li", { classe: marca.checked ? "feito" : "", atributos: { "data-ordem": String(e.ordem) } },
        el("label", {}, marca,
          el("span", { classe: "ex-nome", texto: `${e.ordem}. ${e.nome}` }),
          el("span", { classe: "ex-maquina", atributos: { "data-maquina": e.maquina === null ? "" : String(e.maquina) } }),
        ),
      ),
    );
  }
  atualizarChips();
}

// Atualiza, sem recriar a lista (para não tirar o foco), a situação da máquina de cada exercício.
function atualizarChips() {
  const porNo = new Map((estado.maquinas ?? []).map((m) => [m.node, m]));
  for (const span of document.querySelectorAll(".ex-maquina")) {
    const no = span.dataset.maquina;
    span.classList.remove("livre", "ocupada", "sem_sinal");
    if (no === "") {
      span.textContent = "Sem máquina monitorada";
    } else {
      const m = porNo.get(Number(no));
      const sit = m ? m.situacao : "sem_sinal";
      span.classList.add(sit);
      span.textContent = `Máquina ${no}: ${rotulo(sit).texto.toLowerCase()}`;
    }
  }
}

function desenharRecomendacao() {
  const caixa = $("recomendacao");
  const { treino } = treinoAtual();
  for (const li of document.querySelectorAll(".exercicios li")) li.classList.remove("proximo");
  if (!treino) {
    caixa.hidden = true;
    $("fiz-feito").hidden = true;
    return;
  }
  caixa.hidden = false;
  caixa.className = "recomendacao";
  if (estado.erroRecomendacao || !estado.recomendacao) {
    caixa.classList.add("aviso");
    $("rec-selo").textContent = estado.erroRecomendacao ? "Atenção" : "Aguarde";
    $("fiz-feito").hidden = true;
    $("rec-titulo").textContent = estado.erroRecomendacao ? "Recomendação indisponível agora" : "Calculando a recomendação…";
    $("rec-detalhe").textContent = estado.erroRecomendacao ? "Siga a ordem da sua ficha e olhe o estado das máquinas acima." : "";
    return;
  }
  const nomes = Object.fromEntries(treino.exercicios.map((e) => [e.ordem, e.nome]));
  const rec = estado.recomendacao.recomendacao;
  const original = rec ? treino.exercicios.find((e) => e.ordem === rec.ordem) : null;
  const t = textoRecomendacao(estado.recomendacao, nomes, { principal: original?.maquina ?? undefined });
  caixa.classList.add(t.tom);
  $("rec-selo").textContent = t.selo;
  $("rec-titulo").textContent = t.titulo;
  $("rec-detalhe").textContent = t.detalhe;
  $("fiz-feito").hidden = !podeMarcarFeito(estado.recomendacao);
  if (rec) document.querySelector(`.exercicios li[data-ordem="${rec.ordem}"]`)?.classList.add("proximo");
}

function anunciar(frases) {
  if (frases.length) $("anuncio").textContent = frases.join(". ");
}

// ---------- ações ----------
function escolher(rotinaId, treinoNome) {
  const rotina = estado.rotinas.find((r) => r.id === rotinaId) ?? estado.rotinas[0];
  if (!rotina) return;
  const treino = rotina.treinos.find((t) => t.nome === treinoNome) ?? rotina.treinos[0];
  estado.rotinaId = rotina.id;
  estado.treino = treino.nome;
  estado.feitos = (guardar.ler(chaveTreino(rotina.id, treino.nome)) ?? []).filter(Number.isInteger);
  estado.recomendacao = null;
  estado.erroRecomendacao = false;
  guardar.gravar("escolha", { rotinaId: rotina.id, treino: treino.nome });
  desenharFichas();
  desenharExercicios();
  desenharRecomendacao();
  consultar();
}

function marcar(ordem) {
  estado.feitos = alternarFeito(estado.feitos, ordem);
  guardar.gravar(chaveTreino(estado.rotinaId, estado.treino), estado.feitos);
  estado.recomendacao = null;
  desenharExercicios();
  desenharRecomendacao();
  consultar();
}

function recomecar() {
  estado.feitos = [];
  guardar.gravar(chaveTreino(estado.rotinaId, estado.treino), []);
  estado.recomendacao = null;
  desenharExercicios();
  desenharRecomendacao();
  consultar();
}

// ---------- ciclo de consulta ----------
async function consultar() {
  if (emAndamento) return;
  emAndamento = true;
  clearTimeout(temporizador);
  try {
    const antes = estado.maquinas;
    try {
      estado.maquinas = await buscarJson("/api/machines");
      estado.ultimaOkMs = Date.now();
      estado.erro = false;
      anunciar(mudancas(antes, estado.maquinas));
    } catch {
      estado.erro = true;
    }
    estado.carregando = false;

    if (!estado.rotinasCarregadas) {
      try {
        const r = await buscarJson("/api/routines");
        estado.rotinas = r.rotinas;
        estado.exemplo = r.exemplo;
        estado.rotinasCarregadas = true;
        const salvo = guardar.ler("escolha");
        escolherSemConsultar(salvo?.rotinaId, salvo?.treino);
      } catch {
        // tenta de novo no próximo ciclo
      }
    }

    if (estado.rotinaId && estado.treino) {
      try {
        const q = new URLSearchParams({ rotina: estado.rotinaId, treino: estado.treino, feitos: estado.feitos.join(",") });
        estado.recomendacao = await buscarJson(`/api/recommendation?${q}`);
        estado.erroRecomendacao = false;
      } catch {
        estado.erroRecomendacao = true;
      }
    }
    desenharMaquinas();
    desenharAtualizacao();
    atualizarChips();
    desenharRecomendacao();
  } finally {
    emAndamento = false;
    agendar();
  }
}

function escolherSemConsultar(rotinaId, treinoNome) {
  const rotina = estado.rotinas.find((r) => r.id === rotinaId) ?? estado.rotinas[0];
  if (!rotina) return;
  const treino = rotina.treinos.find((t) => t.nome === treinoNome) ?? rotina.treinos[0];
  estado.rotinaId = rotina.id;
  estado.treino = treino.nome;
  estado.feitos = (guardar.ler(chaveTreino(rotina.id, treino.nome)) ?? []).filter(Number.isInteger);
  desenharFichas();
  desenharExercicios();
}

function agendar() {
  clearTimeout(temporizador);
  if (document.hidden) return; // aba em segundo plano: pausa; volta no visibilitychange
  temporizador = setTimeout(consultar, INTERVALO_MS);
}

document.addEventListener("visibilitychange", () => {
  if (!document.hidden) consultar();
  else clearTimeout(temporizador);
});
$("ficha").addEventListener("change", (e) => escolher(e.target.value, null));
$("recomecar").addEventListener("click", recomecar);
$("fiz-feito").addEventListener("click", () => {
  const ordem = estado.recomendacao?.recomendacao?.ordem;
  if (podeMarcarFeito(estado.recomendacao) && Number.isInteger(ordem)) marcar(ordem);
});
setInterval(desenharAtualizacao, 1000); // o "há N s" anda sozinho

desenharMaquinas();
consultar();
