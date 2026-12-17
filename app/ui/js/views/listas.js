import { api } from '../nucleo/api.js';
import { $, fmtData, html, on, plural, render } from '../nucleo/dom.js';
import { definir, estado } from '../nucleo/estado.js';
import { icone } from '../nucleo/icones.js';
import { confirmar, erro, modal, toast } from '../nucleo/ui.js';

export async function montar(el, { ir }) {
  let listas = await api.listas();
  let atual = null; // lista completa selecionada
  let filtro = '';
  let editando = null; // id do participante em edição
  let ordem = { campo: 'numero', sentido: 1 }; // ordem da tabela na tela (não muda os números)
  const alfabetica = new Intl.Collator('pt-BR', { sensitivity: 'base', numeric: true });

  render(el, html`
    <section class="tela tela-listas">
      <div class="cabecalho">
        <div>
          <div class="sobretitulo">Cadastro</div>
          <h1 class="titulo">Listas de sorteio</h1>
          <p class="subtitulo">Cada pessoa recebe um número. É ele que aparece na roleta do palco.</p>
        </div>
        <div class="acoes">
          <button class="btn btn-secundario" data-acao="importar-arquivo" title="Trazer uma lista exportada em outro computador">${icone('importar')} Importar de outro PC</button>
          <button class="btn btn-primario" data-acao="nova">${icone('mais')} Nova lista</button>
        </div>
      </div>
      <div class="listas-grade">
        <aside class="cartao listas-lado" id="lado"></aside>
        <div id="detalhe"></div>
      </div>
    </section>`);

  const lado = $('#lado', el);
  const detalhe = $('#detalhe', el);

  // ------------------------------------------------------------ renders
  function renderLado() {
    render(lado, listas.length ? html`
      <div class="lado-cab">${plural(listas.length, 'lista', 'listas')}</div>
      <ul class="lado-itens">
        ${listas.map((l) => html`
          <li><button class="lado-item ${atual?.id === l.id ? 'ativo' : ''}" data-lista="${l.id}">
            <b>${l.nome}</b>
            <small>${plural(l.total, 'participante', 'participantes')}${l.ganhadores ? html` · <span class="ouro-txt">${l.ganhadores} sorteado${l.ganhadores > 1 ? 's' : ''}</span>` : ''}</small>
          </button></li>`)}
      </ul>` : html`<div class="vazio pequeno"><p>Nenhuma lista ainda.</p></div>`);
  }

  function linhaParticipante(p) {
    if (editando === p.id) {
      return html`
        <tr class="editando" data-p="${p.id}">
          <td><input class="entrada" name="numero" type="number" min="1" value="${p.numero}"></td>
          <td><input class="entrada" name="nome" value="${p.nome}" maxlength="120"></td>
          <td><input class="entrada" name="detalhe" value="${p.detalhe}" maxlength="120"></td>
          <td></td>
          <td class="acoes-linha">
            <button class="btn-icone" data-acao="salvar-p" title="Salvar (Enter)">${icone('ok')}</button>
            <button class="btn-icone" data-acao="cancelar-p" title="Cancelar (Esc)">${icone('x')}</button>
          </td>
        </tr>`;
    }
    return html`
      <tr data-p="${p.id}">
        <td class="num">${p.numero}</td>
        <td>${p.nome}</td>
        <td class="mudo">${p.detalhe}</td>
        <td>${p.ja_ganhou ? html`<span class="selo ouro">${icone('estrela')} Sorteado</span>` : ''}</td>
        <td class="acoes-linha">
          <button class="btn-icone" data-acao="editar-p" title="Editar">${icone('editar')}</button>
          <button class="btn-icone perigo" data-acao="remover-p" title="Remover">${icone('lixo')}</button>
        </td>
      </tr>`;
  }

  function renderCabecalho() {
    const coluna = (campo, rotulo) => {
      const ativa = ordem.campo === campo;
      const sentido = ativa ? (ordem.sentido > 0 ? 'ascending' : 'descending') : 'none';
      const proximo = ativa && ordem.sentido > 0 ? 'decrescente' : 'crescente';
      return html`<th aria-sort="${sentido}"><button type="button" class="ordenar" data-ordenar="${campo}" title="Ordenar em ordem ${proximo}">${rotulo} <i aria-hidden="true">${ativa ? (ordem.sentido > 0 ? '▲' : '▼') : '↕'}</i></button></th>`;
    };
    const cab = $('#cab-tabela', detalhe);
    if (cab) render(cab, html`<tr>${coluna('numero', 'Nº')}${coluna('nome', 'Nome')}${coluna('detalhe', 'Detalhe')}<th></th><th></th></tr>`);
  }

  function ordenados(pessoas) {
    const { campo, sentido } = ordem;
    return [...pessoas].sort((a, b) => {
      if (campo === 'numero') return sentido * (a.numero - b.numero);
      if (!a[campo] !== !b[campo]) return a[campo] ? -1 : 1; // sem detalhe fica sempre no fim
      return sentido * alfabetica.compare(a[campo], b[campo]) || a.numero - b.numero;
    });
  }

  function renderTabela() {
    const corpo = $('#corpo-tabela', detalhe);
    if (!corpo) return;
    const f = filtro.trim().toLocaleLowerCase('pt-BR');
    const vis = ordenados(f
      ? atual.participantes.filter((p) => String(p.numero) === f || p.nome.toLocaleLowerCase('pt-BR').includes(f) || p.detalhe.toLocaleLowerCase('pt-BR').includes(f))
      : atual.participantes);
    renderCabecalho();
    render(corpo, vis.length ? vis.map(linhaParticipante)
      : html`<tr><td colspan="5"><div class="vazio pequeno"><p>${f ? 'Ninguém encontrado com esse filtro.' : 'Lista vazia. Adicione pessoas acima, cole uma lista ou importe uma planilha.'}</p></div></td></tr>`);
    const linhaEd = corpo.querySelector('tr.editando input[name=nome]');
    linhaEd?.focus();
  }

  function renderDetalhe() {
    if (!atual) {
      render(detalhe, html`
        <div class="cartao"><div class="vazio">
          <div class="vazio-ic">${icone('listas')}</div>
          <h3>${listas.length ? 'Escolha uma lista' : 'Comece criando uma lista'}</h3>
          <p>${listas.length ? 'Selecione uma lista à esquerda para ver e editar os participantes.' : 'Dê um nome (ex.: “Confraternização 2026”) e depois adicione as pessoas.'}</p>
          ${listas.length ? '' : html`<button class="btn btn-primario" data-acao="nova">${icone('mais')} Nova lista</button>`}
        </div></div>`);
      return;
    }
    const a = atual;
    render(detalhe, html`
      <div class="cartao detalhe">
        <div class="detalhe-cab">
          <div class="detalhe-titulo">
            <h2>${a.nome}</h2>
            ${a.descricao ? html`<p>${a.descricao}</p>` : ''}
            <div class="linha selos">
              <span class="selo bordo">${icone('pessoas')} ${plural(a.total, 'participante', 'participantes')}</span>
              ${a.ganhadores ? html`<span class="selo ouro">${icone('estrela')} ${plural(a.ganhadores, 'já sorteado', 'já sorteados')}</span>` : ''}
              <span class="selo">Atualizada em ${fmtData(a.atualizada_em)}</span>
            </div>
          </div>
          <div class="linha">
            <button class="btn-icone" data-acao="editar-lista" title="Renomear">${icone('editar')}</button>
            <button class="btn-icone" data-acao="duplicar" title="Duplicar lista">${icone('copiar')}</button>
            <button class="btn-icone" data-acao="exportar" title="Exportar para Excel">${icone('exportar')}</button>
            <button class="btn-icone" data-acao="levar" title="Levar esta lista para outro computador">${icone('levar')}</button>
            <button class="btn-icone perigo" data-acao="excluir" title="Excluir lista">${icone('lixo')}</button>
            <button class="btn btn-secundario" data-acao="pdf" ${a.total ? '' : 'disabled'} title="PDF com os números em ordem alfabética, para mandar aos participantes">${icone('pdf')} PDF dos números</button>
            <button class="btn btn-ouro" data-acao="sortear" ${a.total ? '' : 'disabled'}>${icone('play')} Sortear desta lista</button>
          </div>
        </div>

        <div class="premios-faixa">
          <div class="premios-texto">
            <b>${icone('presente')} Prêmios</b>
            ${a.premios_situacao.length ? html`
              <ol class="premios-chips">${a.premios_situacao.map((x, i) => html`
                <li class="${x.ganhador ? 'saiu' : ''}" title="${x.ganhador ? `Já saiu para ${x.ganhador}` : 'Ainda não sorteado'}"><i>${i + 1}º</i> ${x.premio}</li>`)}</ol>`
            : html`<small>Opcional. Sem prêmios aqui, você informa na hora do sorteio.</small>`}
          </div>
          <button class="btn btn-secundario" data-acao="premios">${icone(a.premios_situacao.length ? 'editar' : 'mais')} ${a.premios_situacao.length ? 'Editar prêmios' : 'Definir prêmios'}</button>
        </div>

        <form class="adicionar" id="form-add" autocomplete="off">
          <label class="campo num"><span>Nº</span><input class="entrada" name="numero" type="number" min="1" placeholder="Auto"></label>
          <label class="campo"><span>Nome</span><input class="entrada" name="nome" maxlength="120" placeholder="Nome da pessoa" required></label>
          <label class="campo"><span>Detalhe <small>(opcional)</small></span><input class="entrada" name="detalhe" maxlength="120" placeholder="Setor, empresa…"></label>
          <button class="btn btn-primario" type="submit">${icone('mais')} Adicionar</button>
        </form>

        <div class="detalhe-ferramentas">
          <div class="busca">${icone('busca')}<input class="entrada" id="filtro" placeholder="Buscar por nome, número ou detalhe" value="${filtro}"></div>
          <span class="espaco"></span>
          <button class="btn btn-secundario" data-acao="colar">${icone('colar')} Colar vários</button>
          <button class="btn btn-secundario" data-acao="importar">${icone('importar')} Importar planilha</button>
          <button class="btn btn-secundario" data-acao="renumerar" ${a.total ? '' : 'disabled'}>${icone('embaralhar')} Renumerar</button>
        </div>

        <div class="tabela-rolagem">
          <table class="tabela">
            <thead id="cab-tabela"></thead>
            <tbody id="corpo-tabela"></tbody>
          </table>
        </div>
      </div>`);
    renderTabela();
  }

  // ------------------------------------------------------------- dados
  async function recarregar(id = atual?.id) {
    listas = await api.listas();
    atual = id ? await api.lista(id).catch(() => null) : null;
    definir({ listaSelecionada: atual?.id ?? null });
    renderLado();
    renderDetalhe();
  }

  async function selecionar(id) {
    editando = null;
    filtro = '';
    ordem = { campo: 'numero', sentido: 1 };
    atual = await api.lista(id);
    definir({ listaSelecionada: id });
    renderLado();
    renderDetalhe();
    $('#form-add input[name=nome]', detalhe)?.focus();
  }

  function formLista(l = {}) {
    return html`
      <label class="campo"><span>Nome da lista</span><input class="entrada" name="nome" maxlength="80" value="${l.nome ?? ''}" placeholder="Ex.: Confraternização de fim de ano" autofocus></label>
      <label class="campo"><span>Descrição <small>(opcional)</small></span><input class="entrada" name="descricao" maxlength="300" value="${l.descricao ?? ''}" placeholder="Ex.: Colaboradores e convidados"></label>`;
  }

  // ------------------------------------------------------------- ações
  const acoes = {
    async nova() {
      const nova = await modal({
        titulo: 'Nova lista', texto: 'Depois de criar, é só adicionar as pessoas.',
        corpo: formLista(),
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Criar lista', classe: 'btn-primario', enviar: true }],
        aoEnviar: (d) => api.lista_criar(d),
      });
      if (nova) { toast(`Lista “${nova.nome}” criada.`); listas = await api.listas(); await selecionar(nova.id); }
    },
    async premios() {
      const r = await modal({
        titulo: 'Prêmios desta lista', largo: true,
        texto: 'Um por linha, na ordem em que serão sorteados. Na hora do sorteio eles já vêm marcados, com um ganhador para cada um. Deixe em branco para informar só na hora.',
        corpo: html`
          <textarea class="area" name="premios" rows="7" autofocus placeholder="Smart TV 50&quot;
Vale-compras de R$ 200
Cesta de Natal">${atual.premios}</textarea>`,
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Salvar prêmios', classe: 'btn-primario', enviar: true, icone: 'ok' }],
        aoEnviar: (d) => api.lista_premios({ lista_id: atual.id, premios: d.premios }),
      });
      if (r) { toast(r.premios ? 'Prêmios salvos.' : 'Lista sem prêmios: você informa na hora do sorteio.'); await recarregar(); }
    },
    async 'editar-lista'() {
      const r = await modal({
        titulo: 'Editar lista', corpo: formLista(atual),
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Salvar', classe: 'btn-primario', enviar: true }],
        aoEnviar: (d) => api.lista_editar({ ...d, id: atual.id }),
      });
      if (r) { toast('Lista atualizada.'); await recarregar(); }
    },
    async duplicar() {
      const c = await api.lista_duplicar(atual.id);
      toast(`Cópia criada: “${c.nome}”.`);
      listas = await api.listas();
      await selecionar(c.id);
    },
    async excluir() {
      const ok = await confirmar({
        titulo: `Excluir “${atual.nome}”?`,
        texto: `${plural(atual.total, 'participante será removido', 'participantes serão removidos')}. O histórico de sorteios desta lista continua guardado.`,
        rotulo: 'Excluir lista', perigo: true,
      });
      if (!ok) return;
      await api.lista_excluir(atual.id);
      toast('Lista excluída.');
      await recarregar(null);
    },
    async exportar() {
      const r = await api.lista_exportar(atual.id);
      if (r) toast(`Exportado: ${r.nome}`, { acao: { rotulo: 'Abrir', fn: () => api.abrir_arquivo(r.caminho).catch(erro) } });
    },
    async pdf() {
      const o = await api.lista_pdf_opcoes(atual.id);
      const alternar = (nome, marcado, titulo, texto) => html`
        <label class="alternador"><input type="checkbox" name="${nome}" ${marcado ? 'checked' : ''}>
          <div><b>${titulo}</b><small>${texto}</small></div></label>`;
      const r = await modal({
        titulo: 'PDF para os participantes', largo: true,
        texto: `Sai com a marca da Azevedo e as ${plural(atual.total, 'pessoa', 'pessoas')} em ordem alfabética, cada uma com o seu número. Campos em branco não aparecem.`,
        corpo: html`
          <label class="campo"><span>Nome do sorteio</span><input class="entrada" name="titulo" maxlength="120" value="${o.titulo}" required></label>
          <label class="campo"><span>O que será sorteado <small>(um prêmio por linha)</small></span>
            <textarea class="area" name="premios" rows="3" maxlength="1500" autofocus placeholder="Smart TV 50&quot;
Vale-compras de R$ 200">${o.premios}</textarea></label>
          <div class="trio">
            <label class="campo"><span>Data</span><input class="entrada" name="data" type="date" value="${o.data}"></label>
            <label class="campo"><span>Horário</span><input class="entrada" name="horario" type="time" value="${o.horario}"></label>
            <label class="campo"><span>Local</span><input class="entrada" name="local" maxlength="120" value="${o.local}" placeholder="Ex.: Sala de reuniões"></label>
          </div>
          <label class="campo"><span>Recado aos participantes</span><textarea class="area" name="recado" rows="2" maxlength="600">${o.recado}</textarea></label>
          ${alternar('mostrar_detalhe', o.mostrar_detalhe, 'Mostrar setor / detalhe', 'Ajuda a diferenciar pessoas com nomes parecidos.')}
          ${alternar('explicar', o.explicar, 'Explicar como o sorteio funciona', 'Um parágrafo no fim, sobre a chance igual para todos e a verificação.')}
          ${atual.ganhadores ? alternar('sem_ganhadores', o.sem_ganhadores, 'Deixar de fora quem já foi sorteado', `${plural(atual.ganhadores, 'pessoa já ganhou', 'pessoas já ganharam')} nesta lista.`) : ''}`,
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Gerar PDF', classe: 'btn-primario', enviar: true, icone: 'pdf' }],
        aoEnviar: async (d) => (await api.lista_pdf({
          ...d, lista_id: atual.id,
          mostrar_detalhe: 'mostrar_detalhe' in d, explicar: 'explicar' in d, sem_ganhadores: 'sem_ganhadores' in d,
        })) ?? {},
      });
      if (r?.caminho) toast(`PDF gerado: ${r.nome}`, { duracao: 10000, acao: { rotulo: 'Abrir', fn: () => api.abrir_arquivo(r.caminho).catch(erro) } });
    },
    async levar() {
      const r = await modal({
        titulo: 'Levar para outro computador',
        texto: `Gera um arquivo (.slista) só com a lista “${atual.nome}” (${plural(atual.total, 'participante', 'participantes')}). No outro computador, abra a tela Listas e use “Importar de outro PC”.`,
        corpo: html`
          <label class="alternador"><input type="checkbox" name="incluir_sorteios" checked>
            <div><b>Incluir os resultados dos sorteios desta lista</b>
              <small>Ganhadores e semente vão junto e continuam verificáveis. Quem já ganhou continua fora do “não repetir”.</small></div></label>`,
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Gerar arquivo', classe: 'btn-primario', enviar: true, icone: 'exportar' }],
        aoEnviar: async (d) => (await api.lista_exportar_arquivo({ lista_id: atual.id, incluir_sorteios: 'incluir_sorteios' in d })) ?? {},
      });
      if (r?.caminho) toast(`Arquivo salvo: ${r.nome}`, { duracao: 8000, acao: { rotulo: 'Mostrar pasta', fn: () => api.abrir_pasta_de(r.caminho).catch(erro) } });
    },
    async 'importar-arquivo'() {
      const r = await api.lista_importar_arquivo();
      if (!r) return;
      const partes = [plural(r.participantes, 'participante', 'participantes')];
      if (r.sorteios) partes.push(plural(r.sorteios, 'sorteio no histórico', 'sorteios no histórico'));
      toast(`Lista “${r.nome}” importada: ${partes.join(' e ')}.${r.renomeada ? ' Já havia uma lista com esse nome, então esta recebeu “(importada)”.' : ''}`, { duracao: 8000 });
      listas = await api.listas();
      await selecionar(r.id);
    },
    async importar() {
      const r = await api.lista_importar(atual.id);
      if (!r) return;
      relatorio(r, `Importado de ${r.arquivo}`);
      await recarregar();
    },
    async colar() {
      const r = await modal({
        titulo: 'Colar vários nomes', largo: true,
        texto: 'Uma pessoa por linha. Pode colar direto do Excel. O número é opcional; sem ele, o app distribui os números misturados.',
        corpo: html`
          <textarea class="area" name="texto" rows="12" autofocus placeholder="Maria Souza
João Lima; Fiscal
15 - Ana Paula; Departamento Pessoal
16;Carlos Mendes;Contábil"></textarea>
          <small class="mudo" id="previa-colar">0 linhas</small>`,
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Adicionar à lista', classe: 'btn-primario', enviar: true, icone: 'mais' }],
        aoAbrir: (form) => {
          const area = form.querySelector('textarea');
          const previa = form.querySelector('#previa-colar');
          area.addEventListener('input', () => {
            const n = area.value.split(/\r?\n/).filter((l) => l.trim()).length;
            previa.textContent = `${n} ${n === 1 ? 'linha' : 'linhas'} com conteúdo`;
          });
        },
        aoEnviar: (d) => api.participantes_lote({ lista_id: atual.id, texto: d.texto }),
      });
      if (r) { relatorio(r, 'Nomes adicionados'); await recarregar(); }
    },
    async renumerar() {
      const ordem = await modal({
        titulo: 'Renumerar participantes',
        texto: 'Os números passam a ser 1, 2, 3… sem lacunas. Use antes de entregar os números às pessoas. Para sair sem mudar nada, tecle Esc ou clique fora.',
        botoes: [
          { rotulo: 'Ordem aleatória', classe: 'btn-secundario', valor: 'aleatoria', icone: 'embaralhar' },
          { rotulo: 'Ordem alfabética', classe: 'btn-secundario', valor: 'alfabetica' },
          { rotulo: 'Manter ordem atual', classe: 'btn-primario', valor: 'atual' },
        ],
      });
      if (!ordem) return;
      atual = await api.lista_renumerar({ lista_id: atual.id, ordem });
      toast('Números refeitos.');
      renderDetalhe();
    },
    sortear() { ir('sorteio', { lista: atual.id }); },
    'editar-p'(b) { editando = +b.closest('tr').dataset.p; renderTabela(); },
    'cancelar-p'() { editando = null; renderTabela(); },
    async 'salvar-p'(b) {
      const tr = b.closest('tr');
      const v = (n) => tr.querySelector(`[name=${n}]`).value;
      const p = await api.participante_editar({ id: +tr.dataset.p, numero: v('numero'), nome: v('nome'), detalhe: v('detalhe') });
      Object.assign(atual.participantes.find((x) => x.id === p.id), p);
      atual.participantes.sort((x, y) => x.numero - y.numero);
      editando = null;
      renderTabela();
    },
    async 'remover-p'(b) {
      const id = +b.closest('tr').dataset.p;
      const p = atual.participantes.find((x) => x.id === id);
      const ok = await confirmar({ titulo: `Remover ${p.nome}?`, texto: `Número ${p.numero} desta lista.`, rotulo: 'Remover', perigo: true });
      if (!ok) return;
      await api.participante_remover(id);
      toast(`${p.nome} removido(a).`);
      await recarregar();
    },
  };

  function relatorio(r, titulo) {
    const partes = [`${plural(r.adicionados, 'pessoa adicionada', 'pessoas adicionadas')}`];
    if (r.ignorados.length) partes.push(`${r.ignorados.length} ignorada(s)`);
    toast(`${titulo}: ${partes.join(', ')}.`, { duracao: 6000 });
    if (r.ignorados.length || r.nomes_repetidos.length) {
      modal({
        titulo: 'Confira estas linhas', largo: true,
        corpo: html`
          ${r.ignorados.length ? html`<div><b>Não adicionadas</b><ul class="lista-simples">${r.ignorados.slice(0, 50).map((i) => html`<li><span class="mono">${i.linha}</span> — ${i.motivo}</li>`)}</ul></div>` : ''}
          ${r.nomes_repetidos.length ? html`<div><b>Nomes repetidos (foram adicionados, confira se é a mesma pessoa)</b><ul class="lista-simples">${r.nomes_repetidos.slice(0, 50).map((n) => html`<li>${n}</li>`)}</ul></div>` : ''}`,
        botoes: [{ rotulo: 'Entendi', classe: 'btn-primario', valor: true }],
      });
    }
  }

  // ----------------------------------------------------------- eventos
  const executar = async (nome, alvo) => {
    try { await acoes[nome]?.(alvo); } catch (e) { erro(e); }
  };
  const off = [
    on(el, 'click', '[data-acao]', (e, b) => { e.preventDefault(); executar(b.dataset.acao, b); }),
    on(el, 'click', '[data-lista]', (_, b) => selecionar(+b.dataset.lista).catch(erro)),
    on(el, 'dblclick', '#corpo-tabela tr[data-p]:not(.editando) td', (_, td) => { editando = +td.closest('tr').dataset.p; renderTabela(); }),
    on(el, 'input', '#filtro', (_, i) => { filtro = i.value; renderTabela(); }),
    on(el, 'click', '[data-ordenar]', (_, b) => {
      const campo = b.dataset.ordenar;
      ordem = { campo, sentido: ordem.campo === campo ? -ordem.sentido : 1 };
      renderTabela();
      $(`[data-ordenar="${campo}"]`, detalhe)?.focus();
    }),
    on(el, 'keydown', 'tr.editando input', (e, i) => {
      if (e.key === 'Enter') { e.preventDefault(); executar('salvar-p', i); }
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); executar('cancelar-p', i); }
    }),
    on(el, 'submit', '#form-add', async (e, form) => {
      e.preventDefault();
      const d = Object.fromEntries(new FormData(form));
      try {
        const p = await api.participante_adicionar({ lista_id: atual.id, nome: d.nome, detalhe: d.detalhe, numero: d.numero || null });
        atual.participantes.push({ ...p, ja_ganhou: false });
        atual.participantes.sort((x, y) => x.numero - y.numero);
        atual.total++;
        form.reset();
        form.nome.focus();
        renderTabela();
        const li = listas.find((l) => l.id === atual.id);
        if (li) { li.total = atual.total; renderLado(); }
        const tr = $(`tr[data-p="${p.id}"]`, el);
        tr?.classList.add('recem');
        $('.detalhe-titulo .selo.bordo', el).lastChild.textContent = ` ${plural(atual.total, 'participante', 'participantes')}`;
      } catch (err) { erro(err); }
    }),
  ];

  renderLado();
  const inicial = estado.listaSelecionada && listas.some((l) => l.id === estado.listaSelecionada) ? estado.listaSelecionada : listas[0]?.id;
  if (inicial) await selecionar(inicial); else renderDetalhe();

  return () => off.forEach((f) => f());
}
