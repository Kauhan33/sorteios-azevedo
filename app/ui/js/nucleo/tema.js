import { $, html, render } from './dom.js';

/** Aplica as cores do tema como variáveis CSS (--c-*) em todo o app. */
export function aplicarTema(tema) {
  const raiz = document.documentElement.style;
  for (const [nome, valor] of Object.entries(tema.cores ?? {})) raiz.setProperty(`--c-${nome}`, valor);
  const c = tema.cores ?? {};
  render($('#tema-chip'), html`
    <span class="bolinhas">${[c.primaria, c.acento, c['acento-claro']].filter(Boolean).map((cor) => html`<i style="background:${cor}"></i>`)}</span>
    <span>Tema do mês<b>${tema.nome}</b></span>`);
}

export const MESES = ['Janeiro', 'Fevereiro', 'Março', 'Abril', 'Maio', 'Junho', 'Julho', 'Agosto', 'Setembro', 'Outubro', 'Novembro', 'Dezembro'];
