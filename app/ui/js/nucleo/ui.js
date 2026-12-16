import { $, elemento, html } from './dom.js';
import { icone } from './icones.js';

// ------------------------------------------------------------------ toasts
export function toast(mensagem, { tipo = 'ok', acao = null, duracao = 4200 } = {}) {
  const el = elemento(html`
    <div class="toast ${tipo}">
      ${icone(tipo === 'erro' ? 'info' : 'ok')}
      <span>${mensagem}</span>
      ${acao ? html`<button type="button">${acao.rotulo}</button>` : ''}
    </div>`);
  const fechar = () => { el.classList.add('saindo'); setTimeout(() => el.remove(), 250); };
  if (acao) el.querySelector('button').onclick = () => { acao.fn(); fechar(); };
  $('#toasts').append(el);
  setTimeout(fechar, duracao);
}

export const erro = (e) => toast(e?.message ?? String(e), { tipo: 'erro', duracao: 6000 });

// ------------------------------------------------------------------- modal
let pilha = 0;
export const modalAberto = () => pilha > 0;

/**
 * Abre um modal e resolve com o valor do botão clicado (ou null ao cancelar).
 * Se houver <form>, o submit chama aoEnviar(dados, form); se ele resolver
 * (sem lançar), o modal fecha com o retorno.
 */
export function modal({ titulo, texto = '', corpo = '', botoes = [], largo = false, aoEnviar = null, aoAbrir = null, podeFechar = () => true }) {
  return new Promise((resolve) => {
    pilha++;
    const fundo = elemento(html`
      <div class="modal-fundo" role="dialog" aria-modal="true">
        <form class="modal ${largo ? 'largo' : ''}" novalidate>
          <div class="modal-cab"><h2>${titulo}</h2>${texto ? html`<p>${texto}</p>` : ''}</div>
          ${corpo ? html`<div class="modal-corpo">${corpo}</div>` : ''}
          <div class="modal-rodape">
            ${botoes.map((b, i) => html`<button type="${b.enviar ? 'submit' : 'button'}" class="btn ${b.classe ?? 'btn-secundario'}" data-i="${i}">${b.icone ? icone(b.icone) : ''}${b.rotulo}</button>`)}
          </div>
        </form>
      </div>`);
    const form = fundo.querySelector('form');
    const anterior = document.activeElement;

    const fechar = (valor) => {
      pilha--;
      document.removeEventListener('keydown', teclas, true);
      fundo.classList.add('saindo');
      setTimeout(() => fundo.remove(), 180);
      anterior?.focus?.();
      resolve(valor);
    };
    const teclas = (e) => {
      if (e.key === 'Escape') { e.stopPropagation(); if (podeFechar()) fechar(null); }
    };
    document.addEventListener('keydown', teclas, true);
    fundo.addEventListener('mousedown', (e) => { if (e.target === fundo && podeFechar()) fechar(null); });

    fundo.querySelectorAll('button[data-i]').forEach((btn) => {
      const b = botoes[+btn.dataset.i];
      if (!b.enviar) btn.onclick = () => fechar(b.valor ?? null);
    });

    form.addEventListener('submit', async (e) => {
      e.preventDefault();
      const b = botoes.find((x) => x.enviar);
      if (!aoEnviar) return fechar(b?.valor ?? true);
      const enviar = form.querySelector('button[type=submit]');
      enviar.disabled = true;
      try {
        const r = await aoEnviar(Object.fromEntries(new FormData(form)), form);
        fechar(r ?? true);
      } catch (err) {
        erro(err);
        enviar.disabled = false;
      }
    });

    $('#modais').append(fundo);
    aoAbrir?.(form);
    (form.querySelector('[autofocus]') ?? form.querySelector('input, textarea, select') ?? form.querySelector('.btn-primario, .btn-perigo'))?.focus();
  });
}

export function confirmar({ titulo, texto, rotulo = 'Confirmar', perigo = false }) {
  return modal({
    titulo, texto,
    botoes: [
      { rotulo: 'Cancelar', classe: 'btn-fantasma', valor: false },
      { rotulo, classe: perigo ? 'btn-perigo' : 'btn-primario', valor: true },
    ],
  }).then(Boolean);
}
