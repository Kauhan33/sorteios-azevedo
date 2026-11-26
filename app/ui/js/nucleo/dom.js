// Templates seguros: tudo que é interpolado é escapado, exceto o que vem de html``/cru().

const ESC = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const escapar = (s) => String(s).replace(/[&<>"']/g, (c) => ESC[c]);

class Cru { constructor(s) { this.s = s; } toString() { return this.s; } }
export const cru = (s) => new Cru(String(s));

function formatar(v) {
  if (v == null || v === false) return '';
  if (v instanceof Cru) return v.s;
  if (Array.isArray(v)) return v.map(formatar).join('');
  return escapar(v);
}

export function html(partes, ...valores) {
  let out = partes[0];
  for (let i = 0; i < valores.length; i++) out += formatar(valores[i]) + partes[i + 1];
  return new Cru(out);
}

export function render(alvo, modelo) {
  alvo.innerHTML = formatar(modelo);
  return alvo;
}

export function elemento(modelo) {
  const t = document.createElement('template');
  t.innerHTML = formatar(modelo).trim();
  return t.content.firstElementChild;
}

export const $ = (sel, raiz = document) => raiz.querySelector(sel);
export const $$ = (sel, raiz = document) => [...raiz.querySelectorAll(sel)];

/** Delegação de eventos: on(raiz, 'click', '[data-acao]', fn) */
export function on(raiz, tipo, seletor, fn) {
  const h = (e) => {
    const alvo = e.target.closest(seletor);
    if (alvo && raiz.contains(alvo)) fn(e, alvo);
  };
  raiz.addEventListener(tipo, h);
  return () => raiz.removeEventListener(tipo, h);
}

export const espera = (ms) => new Promise((r) => setTimeout(r, ms));

export const fmtData = (iso) =>
  new Date(iso).toLocaleString('pt-BR', { day: '2-digit', month: '2-digit', year: 'numeric', hour: '2-digit', minute: '2-digit' });

export const fmtNum = (n, largura = 0) => String(n).padStart(largura, '0');

export const plural = (n, um, varios) => `${n.toLocaleString('pt-BR')} ${n === 1 ? um : varios}`;
