import { api } from './nucleo/api.js';
import { $, html, on, render } from './nucleo/dom.js';
import { definir, estado } from './nucleo/estado.js';
import { icone } from './nucleo/icones.js';
import { aplicarTema } from './nucleo/tema.js';
import { erro } from './nucleo/ui.js';
import * as inicio from './views/inicio.js';
import * as listas from './views/listas.js';
import * as amigo from './views/amigo.js';
import * as sorteio from './views/sorteio.js';
import * as historico from './views/historico.js';
import * as ajustes from './views/ajustes.js';

const ROTAS = { inicio, listas, amigo, sorteio, historico, ajustes };
const MENU = [
  { rota: 'inicio', rotulo: 'Início', icone: 'inicio' },
  { rota: 'listas', rotulo: 'Listas', icone: 'listas' },
  { rota: 'amigo', rotulo: 'Amigo Secreto', icone: 'presente' },
  { rota: 'historico', rotulo: 'Histórico', icone: 'historico' },
  { rota: 'ajustes', rotulo: 'Temas e ajustes', icone: 'ajustes' },
  { rota: 'sorteio', rotulo: 'Sortear agora', icone: 'trofeu', destaque: true },
];

let atual = { rota: null, desmontar: null };

export async function ir(rota, params = {}) {
  const view = ROTAS[rota] ?? ROTAS.inicio;
  atual.desmontar?.();
  atual = { rota, desmontar: null };
  document.querySelectorAll('.menu-item').forEach((b) => b.classList.toggle('ativo', b.dataset.rota === rota));
  const el = $('#conteudo');
  el.scrollTop = 0;
  render(el, html`<div class="carregando"></div>`);
  try {
    atual.desmontar = (await view.montar(el, { ir, params })) ?? null;
  } catch (e) {
    erro(e);
    render(el, html`<div class="vazio"><h3>Não foi possível abrir esta tela</h3><p>${e.message}</p></div>`);
  }
}

function montarMenu() {
  render($('#menu-itens'), MENU.map((m) => html`
    <button class="menu-item ${m.destaque ? 'destaque' : ''}" data-rota="${m.rota}">${icone(m.icone)}<span>${m.rotulo}</span></button>`));
  on($('#menu-itens'), 'click', '[data-rota]', (_, b) => ir(b.dataset.rota));
}

function controlesJanela() {
  const acoes = { minimizar: 'janela_minimizar', maximizar: 'janela_maximizar', fechar: 'janela_fechar' };
  on(document.body, 'click', '[data-janela]', (_, b) => api[acoes[b.dataset.janela]]().catch(erro));
  // Duplo clique na barra = maximizar/restaurar (como no Windows)
  on(document.body, 'dblclick', '.barra-titulo .pywebview-drag-region', () => api.janela_maximizar().catch(erro));
}

function atalhos() {
  document.addEventListener('keydown', (e) => {
    if (!e.ctrlKey || e.altKey || document.querySelector('.palco, .modal-fundo, .sorteando')) return;
    const i = Number(e.key) - 1;
    const ordem = ['inicio', 'listas', 'sorteio', 'historico', 'ajustes', 'amigo'];
    if (ordem[i]) { e.preventDefault(); ir(ordem[i]); }
  });
  // Sem menu de contexto do navegador nem zoom acidental: isto é um app.
  document.addEventListener('contextmenu', (e) => { if (!e.target.closest('input, textarea')) e.preventDefault(); });
  window.addEventListener('wheel', (e) => { if (e.ctrlKey) e.preventDefault(); }, { passive: false });
}

async function iniciar() {
  montarMenu();
  controlesJanela();
  atalhos();
  try {
    const dados = await api.iniciar();
    definir({ versao: dados.versao, tema: dados.tema, temas: dados.temas, ajustes: dados.ajustes, resumo: dados.resumo });
    aplicarTema(dados.tema);
    $('#versao').textContent = `Versão ${dados.versao} · Azevedo Contábil`;
    await ir('inicio');
  } catch (e) {
    erro(e);
  } finally {
    setTimeout(() => $('#abertura').classList.add('saiu'), 650);
  }
}

iniciar();
export { estado };
