import { api } from '../nucleo/api.js';
import { $, html, on, plural, render } from '../nucleo/dom.js';
import { definir, estado } from '../nucleo/estado.js';
import { icone } from '../nucleo/icones.js';
import { aplicarTema, MESES } from '../nucleo/tema.js';
import { erro, modal, toast } from '../nucleo/ui.js';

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
              <small>Na pasta de temas, copie a pasta <span class="mono">azevedo</span>, renomeie (ex.: <span class="mono">pascoa</span>) e edite o <span class="mono">tema.json</span>. Ele aparece aqui ao reabrir o app.</small>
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
            <label class="campo"><span>Contagem do 2º ganhador em diante: <b id="seg-prox">${aj.contagem_proximos_segundos}s</b></span>
              <input type="range" class="faixa" id="contagem-proximos" min="3" max="30" value="${aj.contagem_proximos_segundos}"></label>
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

        <div class="cartao">
          <div class="cartao-cab"><h3>Levar para outro computador</h3><small class="mudo">Em massa: vários itens num só arquivo</small></div>
          <div class="cartao-corpo linha">
            <p class="espaco mudo">Escolha quais listas e grupos de amigo secreto exportar e leve o arquivo (<span class="mono">.spacote</span>) para o outro computador. A importação cria itens novos e nunca sobrescreve os que já existem lá. Para um item só, use o ícone de arquivo na própria lista ou grupo.</p>
            <button class="btn btn-secundario" id="exportar-massa">${icone('exportar')} Exportar em massa</button>
            <button class="btn btn-secundario" id="importar-massa">${icone('importar')} Importar em massa</button>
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
    on(el, 'input', '#contagem-proximos', (_, i) => { aj.contagem_proximos_segundos = +i.value; $('#seg-prox', el).textContent = `${i.value}s`; }),
    on(el, 'change', '#som', (_, i) => { aj.som = i.checked; }),
    on(el, 'click', '#pasta', () => api.abrir_pasta_dados().catch(erro)),
    on(el, 'click', '#exportar-massa', () => exportarEmMassa().catch(erro)),
    on(el, 'click', '#importar-massa', () => importarEmMassa().catch(erro)),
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

async function exportarEmMassa() {
  const { listas, grupos } = await api.pacote_resumo();
  if (!listas.length && !grupos.length) { toast('Não há listas nem grupos para exportar.'); return; }
  const linha = (tipo, id, nome, info, marcado = true) => html`
    <label class="linha-escolha"><input type="checkbox" data-tipo="${tipo}" value="${id}" ${marcado ? 'checked' : ''}>
      <span><b>${nome}</b><small>${info}</small></span></label>`;
  const bloco = (titulo, tipo, itens) => itens.length ? html`
    <div class="bloco-escolha">
      <div class="bloco-escolha-cab"><b>${titulo}</b>
        <span><button type="button" class="btn-link" data-marcar="${tipo}:1">Marcar todas</button> ·
        <button type="button" class="btn-link" data-marcar="${tipo}:0">Desmarcar</button></span></div>
      ${itens}
    </div>` : '';
  const temResultado = grupos.some((g) => g.sorteado);
  const r = await modal({
    titulo: 'Exportar em massa', largo: true,
    texto: 'Marque o que vai para o outro computador. Tudo sai num único arquivo.',
    corpo: html`
      <div class="escolha-lista">
        ${bloco('Listas de sorteio', 'lista', listas.map((l) => linha('lista', l.id, l.nome, `${plural(l.participantes, 'participante', 'participantes')} · ${plural(l.sorteios, 'sorteio', 'sorteios')}`)))}
        ${bloco('Amigo Secreto', 'grupo', grupos.map((g) => linha('grupo', g.id, g.nome, `${plural(g.pessoas, 'pessoa', 'pessoas')} · ${g.sorteado ? 'sorteado' : 'não sorteado'}`)))}
      </div>
      <label class="alternador"><input type="checkbox" name="incluir_sorteios" checked>
        <div><b>Incluir o histórico de sorteios das listas</b><small>Ganhadores e semente, para continuar verificável.</small></div></label>
      ${temResultado ? html`
        <label class="alternador"><input type="checkbox" name="incluir_resultado" checked>
          <div><b>Incluir o resultado do amigo secreto</b><small>Sem isso, os grupos chegam só com as pessoas, sem sortear.</small></div></label>
        <div class="faixa-aviso ouro" style="margin:0">${icone('cadeado')}<div><b>Com o resultado, o arquivo mostra quem tirou quem.</b>
          Leve num pendrive ou envie só para quem vai usar, e apague depois.</div></div>` : ''}`,
    botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Gerar arquivo', classe: 'btn-primario', enviar: true, icone: 'exportar' }],
    aoAbrir: (form) => {
      form.addEventListener('click', (e) => {
        const b = e.target.closest('[data-marcar]');
        if (!b) return;
        const [tipo, v] = b.dataset.marcar.split(':');
        form.querySelectorAll(`input[data-tipo="${tipo}"]`).forEach((c) => { c.checked = v === '1'; });
      });
    },
    aoEnviar: async (d, form) => {
      const ids = (tipo) => [...form.querySelectorAll(`input[data-tipo="${tipo}"]:checked`)].map((c) => +c.value);
      const pedido = {
        lista_ids: ids('lista'), grupo_ids: ids('grupo'),
        incluir_sorteios: 'incluir_sorteios' in d, incluir_resultado: 'incluir_resultado' in d || !temResultado,
      };
      if (!pedido.lista_ids.length && !pedido.grupo_ids.length) throw new Error('Marque pelo menos um item.');
      return (await api.pacote_exportar(pedido)) ?? {};
    },
  });
  if (r?.caminho) {
    toast(`Arquivo salvo: ${r.nome} (${plural(r.listas, 'lista', 'listas')} e ${plural(r.grupos, 'grupo', 'grupos')})`,
      { duracao: 9000, acao: { rotulo: 'Mostrar pasta', fn: () => api.abrir_pasta_de(r.caminho).catch(erro) } });
  }
}

async function importarEmMassa() {
  const r = await api.pacote_importar();
  if (!r) return;
  const itens = [...r.listas.map((x) => x.nome), ...r.grupos.map((x) => x.nome)];
  await modal({
    titulo: 'Importação concluída',
    texto: `${plural(r.listas.length, 'lista importada', 'listas importadas')} e ${plural(r.grupos.length, 'grupo importado', 'grupos importados')}.${r.renomeados ? ` ${plural(r.renomeados, 'item já existia e recebeu', 'itens já existiam e receberam')} “(importada)” no nome.` : ''}`,
    corpo: html`<ul class="lista-simples">${itens.map((n) => html`<li>${n}</li>`)}</ul>`,
    botoes: [{ rotulo: 'Fechar', classe: 'btn-primario' }],
  });
}
