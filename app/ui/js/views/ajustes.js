import { api } from '../nucleo/api.js';
import { $, html, on, render } from '../nucleo/dom.js';
import { definir, estado } from '../nucleo/estado.js';
import { icone } from '../nucleo/icones.js';
import { aplicarTema, MESES } from '../nucleo/tema.js';
import { erro, toast } from '../nucleo/ui.js';

export async function montar(el) {
  const aj = structuredClone(estado.ajustes);
  const temas = estado.temas;
  const mesAtual = String(new Date().getMonth() + 1);

  render(el, html`
    <section class="tela">
      <div class="cabecalho">
        <div>
          <div class="sobretitulo">Personalização</div>
          <h1 class="titulo">Temas e ajustes</h1>
          <p class="subtitulo">Cada mês pode ter a sua cara. O tema muda cores, palco, partículas e confetes.</p>
        </div>
        <div class="acoes"><button class="btn btn-primario" id="salvar">${icone('ok')} Salvar ajustes</button></div>
      </div>

      <div class="grade">
        <div class="cartao">
          <div class="cartao-cab"><h3>Tema padrão</h3><small class="mudo">Usado nos meses sem tema próprio</small></div>
          <div class="cartao-corpo"><div class="temas-grade">
            ${temas.map((t) => html`
              <button type="button" class="tema-cartao ${aj.tema_ativo === t.id ? 'ativo' : ''}" data-tema="${t.id}">
                <div class="tema-amostra" style="--a:${t.amostra.primaria ?? '#7A1232'};--b:${t.amostra.acento ?? '#C9A24A'};--c:${t.amostra['palco-fundo'] ?? '#0A0406'}">
                  <i></i><i></i><i></i>
                </div>
                <b>${t.nome}</b><small>${t.descricao}</small>
              </button>`)}
            <div class="tema-cartao novo">
              ${icone('paleta')}<b>Novos temas</b>
              <small>Na pasta de temas, copie a pasta <span class="mono">azevedo</span>, renomeie (ex.: <span class="mono">natal</span>) e edite o <span class="mono">tema.json</span>. Ele aparece aqui ao reabrir o app.</small>
              <button type="button" class="btn btn-secundario" id="pasta-temas">${icone('pasta')} Abrir pasta de temas</button>
            </div>
          </div></div>
        </div>

        <div class="cartao">
          <div class="cartao-cab"><h3>Calendário de temas</h3><small class="mudo">Troca automática a cada mês</small></div>
          <div class="cartao-corpo"><div class="meses">
            ${MESES.map((m, i) => {
              const k = String(i + 1);
              return html`
                <label class="mes ${k === mesAtual ? 'atual' : ''}"><span>${m}${k === mesAtual ? html` <em>agora</em>` : ''}</span>
                  <select class="selecao" data-mes="${k}">
                    <option value="">Tema padrão</option>
                    ${temas.map((t) => html`<option value="${t.id}" ${aj.temas_por_mes[k] === t.id ? 'selected' : ''}>${t.nome}</option>`)}
                  </select></label>`;
            })}
          </div></div>
        </div>

        <div class="cartao">
          <div class="cartao-cab"><h3>Palco</h3></div>
          <div class="cartao-corpo grade">
            <label class="campo"><span>Contagem regressiva padrão: <b id="seg">${aj.contagem_segundos}s</b></span>
              <input type="range" class="faixa" id="contagem" min="3" max="30" value="${aj.contagem_segundos}"></label>
            <label class="alternador"><input type="checkbox" id="som" ${aj.som ? 'checked' : ''}>
              <div><b>Efeitos sonoros</b><small>Batidas, rufar e fanfarra gerados pelo próprio app (sem arquivos de áudio).</small></div></label>
          </div>
        </div>

        <div class="cartao">
          <div class="cartao-cab"><h3>Dados</h3></div>
          <div class="cartao-corpo linha">
            <p class="espaco mudo">Listas e sorteios ficam num banco SQLite na pasta de dados do app (separada do programa: atualizar ou desinstalar não apaga nada).</p>
            <button class="btn btn-secundario" id="pasta">${icone('pasta')} Abrir pasta de dados</button>
          </div>
        </div>
      </div>
    </section>`);

  const off = [
    on(el, 'click', '[data-tema]', (_, b) => {
      aj.tema_ativo = b.dataset.tema;
      el.querySelectorAll('[data-tema]').forEach((x) => x.classList.toggle('ativo', x === b));
    }),
    on(el, 'change', '[data-mes]', (_, s) => { aj.temas_por_mes[s.dataset.mes] = s.value; }),
    on(el, 'input', '#contagem', (_, i) => { aj.contagem_segundos = +i.value; $('#seg', el).textContent = `${i.value}s`; }),
    on(el, 'change', '#som', (_, i) => { aj.som = i.checked; }),
    on(el, 'click', '#pasta', () => api.abrir_pasta_dados().catch(erro)),
    on(el, 'click', '#pasta-temas', () => api.abrir_pasta_temas().catch(erro)),
    on(el, 'click', '#salvar', async () => {
      try {
        const r = await api.ajustes_salvar(aj);
        definir({ ajustes: r.ajustes, tema: r.tema });
        aplicarTema(r.tema);
        toast(`Ajustes salvos. Tema em uso: ${r.tema.nome}.`);
      } catch (e) { erro(e); }
    }),
  ];
  return () => off.forEach((f) => f());
}
