// Acessibilidade AA: todo par de texto e fundo dos tokens tem contraste mínimo de 4,5:1 (3:1 para o foco).
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const css = readFileSync(new URL("../public/tokens.css", import.meta.url), "utf-8");

function variaveis(bloco) {
  return Object.fromEntries([...bloco.matchAll(/--([\w-]+):\s*(#[0-9a-fA-F]{6})\s*;/g)].map((m) => [m[1], m[2]]));
}
function bloco(inicio) {
  const i = css.indexOf(inicio);
  assert.ok(i >= 0, `faltou ${inicio}`);
  let prof = 0, j = css.indexOf("{", i);
  const ini = j;
  for (; j < css.length; j += 1) {
    if (css[j] === "{") prof += 1;
    if (css[j] === "}") { prof -= 1; if (prof === 0) break; }
  }
  return css.slice(ini, j + 1);
}
const luz = (hex) => {
  const [r, g, b] = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((c) => (c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4));
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
};
const razao = (a, b) => {
  const [x, y] = [luz(a), luz(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
};

const PARES = [
  ["cor-texto", "cor-fundo"], ["cor-texto", "cor-superficie"], ["cor-texto-suave", "cor-fundo"], ["cor-texto-suave", "cor-superficie"],
  ["cor-primaria-texto", "cor-primaria"], ["cor-primaria", "cor-superficie"],
  ["cor-livre-texto", "cor-livre-fundo"], ["cor-ocupada-texto", "cor-ocupada-fundo"],
  ["cor-semsinal-texto", "cor-semsinal-fundo"],
  ["cor-livre-texto", "cor-superficie"], ["cor-ocupada-texto", "cor-superficie"],
  ["cor-sobre-forte", "cor-livre-forte"], ["cor-sobre-forte", "cor-ocupada-forte"],
  ["cor-texto", "cor-semsinal-fundo"], ["cor-tinta", "cor-superficie"], ["cor-tinta", "cor-fundo"], ["cor-aviso-texto", "cor-aviso-fundo"],
];

const temas = {
  claro: variaveis(bloco(":root {")),
  "escuro (automático)": variaveis(bloco("@media (prefers-color-scheme: dark)")),
  "escuro (manual)": variaveis(bloco(':root[data-tema="escuro"]')),
};

for (const [nome, v] of Object.entries(temas)) {
  test(`tema ${nome}: contraste mínimo AA`, () => {
    for (const [fg, bg] of PARES) {
      assert.ok(v[fg] && v[bg], `${nome}: faltou ${fg} ou ${bg}`);
      const r = razao(v[fg], v[bg]);
      assert.ok(r >= 4.5, `${nome}: ${fg} sobre ${bg} = ${r.toFixed(2)}:1 (mínimo 4,5)`);
    }
    assert.ok(razao(v["cor-foco"], v["cor-fundo"]) >= 3, `${nome}: foco sobre o fundo abaixo de 3:1`);
  });
}

test("o tema escuro manual e o automático têm os mesmos valores", () => {
  for (const k of Object.keys(temas["escuro (manual)"])) assert.equal(temas["escuro (automático)"][k], temas["escuro (manual)"][k], k);
});
