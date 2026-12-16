import { api } from './nucleo/api.js';
import { $, html, on, plural, render } from './nucleo/dom.js';
import { definir, estado } from './nucleo/estado.js';
import { icone } from './nucleo/icones.js';
import { aplicarTema } from './nucleo/tema.js';
import { erro, modal, toast } from './nucleo/ui.js';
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

// ------------------------------------------------------------ atualização
/** Verifica no GitHub; havendo versão nova, mostra qual é e só baixa se a pessoa confirmar. */
function atualizarApp() {
  if (document.querySelector('.palco, .sorteando, .modal-fundo')) {
    toast('Termine o que está fazendo (palco, sorteio ou janela aberta) antes de atualizar.', { tipo: 'erro' });
    return;
  }
  let baixando = false; // durante o download a janela não fecha: não há como cancelar no meio
  let versao = null;
  let janela = null;
  const mostrar = (conteudo, tipo = '') => render($('#atz', janela), html`<div class="atz-linha ${tipo}">${conteudo}</div>`);
  const botao = (tipo) => janela.querySelector(`.modal-rodape button[type=${tipo}]`);
  const exibir = (b, sim) => { b.style.display = sim ? '' : 'none'; b.disabled = !sim; };

  modal({
    titulo: 'Atualizações',
    corpo: html`<div id="atz" class="atz" role="status" aria-live="polite"></div>`,
    botoes: [
      { rotulo: 'Cancelar', classe: 'btn-fantasma' },
      { rotulo: 'Atualizar', classe: 'btn-primario', enviar: true, icone: 'atualizar' },
    ],
    podeFechar: () => !baixando,
    aoAbrir: async (form) => {
      janela = form;
      const fechar = botao('button');
      exibir(botao('submit'), false);
      fechar.textContent = 'Fechar';
      mostrar(html`<i class="mini-gira"></i><span>Verificando atualizações no GitHub…</span>`);
      try {
        const v = await api.atualizacao_verificar();
        if (!v.suportado) return mostrar(html`${icone('info')}<span>${v.motivo}</span>`, 'aviso');
        if (!v.atrasado) {
          return mostrar(html`${icone('ok')}<span><b>Você já está na versão mais recente.</b><small>Versão ${estado.versao}</small></span>`, 'ok');
        }
        const instalador = v.modo === 'instalador';
        const nova = instalador ? v.mais_recente : (v.versao_nova !== estado.versao ? v.versao_nova : '');
        versao = [
          nova ? `Versão ${nova}` : plural(v.atrasado, 'alteração nova', 'alterações novas'),
          instalador ? `${String(v.tamanho_mb).replace('.', ',')} MB` : '',
        ].filter(Boolean).join(' · ');
        form.querySelector('.modal-cab h2').textContent = 'Nova atualização disponível';
        mostrar(html`${icone('atualizar')}<span><b>${versao}</b><small>Você está na versão ${estado.versao}.</small>
          <ul>${v.novidades.slice(0, 6).map((n) => html`<li>${n}</li>`)}</ul>
          <small>Ao atualizar, o app fecha e abre de novo sozinho. Listas e sorteios continuam.</small></span>`);
        fechar.textContent = 'Cancelar';
        exibir(botao('submit'), true);
        botao('submit').focus();
      } catch (e) {
        mostrar(html`${icone('info')}<span><b>Não foi possível verificar.</b><small>${e.message}</small></span>`, 'erro');
      }
    },
    // Só chega aqui quem clicou em "Atualizar". A promessa fica pendente para a janela continuar mostrando o andamento.
    aoEnviar: async () => {
      baixando = true;
      exibir(botao('button'), false);
      exibir(botao('submit'), false);
      mostrar(html`<i class="mini-gira"></i><span><b>Baixando…</b><small>${versao}</small></span>`);
      try {
        const r = await api.atualizacao_aplicar();
        mostrar(r.atualizou
          ? html`${icone('ok')}<span><b>Atualizado!</b><small>Versão ${r.para}. O app vai fechar e abrir sozinho em instantes.</small></span>`
          : html`${icone('ok')}<span><b>Você já está na versão mais recente.</b></span>`, 'ok');
      } catch (e) {
        mostrar(html`${icone('info')}<span><b>Não foi possível atualizar.</b><small>${e.message}</small></span>`, 'erro');
      }
      baixando = false;
      botao('button').textContent = 'Fechar';
      exibir(botao('button'), true);
      return new Promise(() => {});
    },
  });
}

/** Uma vez, na primeira abertura depois de atualizar. */
async function mostrarNovidades({ versao, itens }) {
  await modal({
    titulo: `Atualizado para a versão ${versao}`,
    texto: 'O que mudou:',
    corpo: html`<ul class="novidades">${itens.map((n) => html`<li>${n}</li>`)}</ul>`,
    botoes: [{ rotulo: 'Entendi', classe: 'btn-primario', valor: true }],
  });
  await api.novidades_vistas();
}

async function iniciar() {
  montarMenu();
  controlesJanela();
  atalhos();
  render($('#btn-atualizar'), html`${icone('atualizar')}<span>Verificar atualizações</span>`);
  $('#btn-atualizar').addEventListener('click', atualizarApp);
  try {
    const dados = await api.iniciar();
    definir({ versao: dados.versao, tema: dados.tema, temas: dados.temas, ajustes: dados.ajustes, resumo: dados.resumo });
    aplicarTema(dados.tema);
    $('#versao').textContent = `Versão ${dados.versao} · Azevedo Contábil`;
    await ir('inicio');
    if (dados.novidades) mostrarNovidades(dados.novidades).catch(erro);
  } catch (e) {
    erro(e);
  } finally {
    setTimeout(() => $('#abertura').classList.add('saiu'), 650);
  }
}

iniciar();
export { estado };
