import { api } from '../nucleo/api.js';
import { $, elemento, espera, fmtData, html, on, plural, render } from '../nucleo/dom.js';
import { icone } from '../nucleo/icones.js';
import { confirmar, erro, modal, toast } from '../nucleo/ui.js';
import { Confete } from '../palco/confete.js';

const SEGUNDOS_VISIVEL = 12; // quanto tempo um resultado fica na tela antes de se esconder sozinho
const PRESETS = {
  gmail: { servidor: 'smtp.gmail.com', porta: 587, seguranca: 'starttls' },
  m365: { servidor: 'smtp.office365.com', porta: 587, seguranca: 'starttls' },
};
const PORTA_PADRAO = { starttls: 587, ssl: 465, nenhuma: 25 };

let ultimoGrupo = null; // lembra o grupo aberto ao voltar para esta tela

export async function montar(el) {
  let grupos = await api.amigo_grupos();
  let atual = null; // grupo completo selecionado
  let filtro = '';
  let editando = null; // id do participante em edição
  let revelado = null; // { id, nome, setor }  → só UM resultado visível por vez
  let timerOculta = null;
  let envio = null; // último estado do envio de e-mails
  let timerEnvio = null;
  let enviandoIds = new Set(); // linhas com e-mail saindo agora (feedback na própria linha)
  let envioUnico = null; // id da pessoa quando o envio é individual (sem faixa lá em cima)
  const destaque = new Map(); // id → 'ok' | 'erro': pisca a linha depois de enviar
  let timerDestaque = null;
  let emailOk = false; // o e-mail está configurado?
  let desmontado = false;

  render(el, html`
    <section class="tela tela-amigo">
      <div class="cabecalho">
        <div>
          <div class="sobretitulo">Confraternização</div>
          <h1 class="titulo">Amigo secreto</h1>
          <p class="subtitulo">Cadastre as pessoas com setor e e-mail, sorteie sem repetir ninguém e envie a cada um quem ele tirou.</p>
        </div>
        <div class="acoes">
          <button class="btn btn-secundario" data-acao="importar-grupo" title="Trazer um grupo exportado em outro computador">${icone('importar')} Importar de outro PC</button>
          <button class="btn btn-secundario" data-acao="config-email">${icone('email')} E-mail</button>
          <button class="btn btn-primario" data-acao="novo">${icone('mais')} Novo grupo</button>
        </div>
      </div>
      <div class="listas-grade">
        <aside class="cartao listas-lado" id="lado"></aside>
        <div id="detalhe"></div>
      </div>
    </section>`);

  const lado = $('#lado', el);
  const detalhe = $('#detalhe', el);
  const sorteado = () => !!atual?.sorteado_em;

  // ------------------------------------------------------------ renders
  function renderLado() {
    render(lado, grupos.length ? html`
      <div class="lado-cab">${plural(grupos.length, 'grupo', 'grupos')}</div>
      <ul class="lado-itens">
        ${grupos.map((g) => html`
          <li><button class="lado-item ${atual?.id === g.id ? 'ativo' : ''}" data-grupo="${g.id}">
            <b>${g.nome}</b>
            <small>${plural(g.total, 'pessoa', 'pessoas')} · ${g.sorteado_em ? html`<span class="ouro-txt">sorteado</span>` : 'em preparo'}</small>
          </button></li>`)}
      </ul>` : html`<div class="vazio pequeno"><p>Nenhum grupo ainda.</p></div>`);
  }

  function resumoEmail(p) {
    if (!p.email) return html`<span class="selo aviso">Sem e-mail</span>`;
    return html`<span title="${p.email}">${p.email}</span>
      ${enviandoIds.has(p.id) ? html`<div class="status-envio enviando"><i class="mini-gira"></i> Enviando…</div>`
        : p.email_enviado_em ? html`<div class="status-envio ok">${icone('ok')} Enviado em ${fmtData(p.email_enviado_em)}</div>`
        : p.email_erro ? html`<div class="status-envio erro">${icone('info')} ${p.email_erro}</div>`
        : html`<div class="status-envio">Ainda não enviado</div>`}`;
  }

  function linhaCadastro(p) {
    if (editando === p.id) return linhaEdicao(p, 5);
    return html`
      <tr data-p="${p.id}">
        <td class="nome-col"><b>${p.nome}</b></td>
        <td class="mudo">${p.setor}</td>
        <td class="email-col">${p.email ? html`<span title="${p.email}">${p.email}</span>` : html`<span class="selo aviso">Sem e-mail</span>`}</td>
        <td class="acoes-linha">
          <button class="btn-icone" data-acao="editar-p" title="Editar">${icone('editar')}</button>
          <button class="btn-icone perigo" data-acao="remover-p" title="Remover">${icone('lixo')}</button>
        </td>
      </tr>`;
  }

  function linhaEdicao(p, colunas) {
    return html`
      <tr class="editando" data-p="${p.id}">
        <td><input class="entrada" name="nome" value="${p.nome}" maxlength="120"></td>
        <td><input class="entrada" name="setor" value="${p.setor}" maxlength="120"></td>
        <td><input class="entrada" name="email" type="email" value="${p.email}" maxlength="254" placeholder="nome@empresa.com.br"></td>
        ${colunas === 5 ? '' : html`<td></td>`}
        <td class="acoes-linha">
          <button class="btn-icone" data-acao="salvar-p" title="Salvar (Enter)">${icone('ok')}</button>
          <button class="btn-icone" data-acao="cancelar-p" title="Cancelar (Esc)">${icone('x')}</button>
        </td>
      </tr>`;
  }

  function linhaResultado(p) {
    if (editando === p.id) return linhaEdicao(p, 6);
    const aberto = revelado?.id === p.id;
    return html`
      <tr data-p="${p.id}" class="${aberto ? 'revelada' : ''} ${enviandoIds.has(p.id) ? 'enviando' : ''} ${destaque.has(p.id) ? `envio-${destaque.get(p.id)}` : ''}">
        <td class="nome-col"><b>${p.nome}</b></td>
        <td class="mudo">${p.setor}</td>
        <td class="email-col">${resumoEmail(p)}</td>
        <td class="col-amigo">
          ${aberto ? html`
            <div class="revelado" role="status">
              <button class="btn-icone" data-acao="ocultar" title="Esconder agora">${icone('olho')}</button>
              <div class="rev-texto"><small>${p.nome.split(' ')[0]} tirou</small><b>${revelado.nome}</b>${revelado.setor ? html`<span>${revelado.setor}</span>` : ''}</div>
              <i class="rev-barra" style="--dur:${SEGUNDOS_VISIVEL}s"></i>
            </div>` : html`
            <button class="olhinho" data-acao="revelar" title="Mostrar quem ${p.nome} tirou (só esta pessoa)" aria-label="Mostrar o amigo secreto de ${p.nome}">
              ${icone('olho-off')}<span>Mostrar</span><span class="pontos" aria-hidden="true">••••••</span>
            </button>`}
        </td>
        <td class="acoes-linha">
          <button class="btn-icone" data-acao="enviar-p" title="${p.email ? (p.email_enviado_em ? 'Reenviar e-mail' : 'Enviar e-mail') : 'Sem e-mail cadastrado'}" ${p.email && !enviandoIds.size ? '' : 'disabled'}>${enviandoIds.has(p.id) ? html`<i class="mini-gira"></i>` : icone('enviar')}</button>
          <button class="btn-icone" data-acao="editar-p" title="Corrigir nome, setor ou e-mail">${icone('editar')}</button>
        </td>
      </tr>`;
  }

  function renderTabela() {
    const corpo = $('#corpo-tabela', detalhe);
    if (!corpo) return;
    const f = filtro.trim().toLocaleLowerCase('pt-BR');
    const vis = f
      ? atual.participantes.filter((p) => [p.nome, p.setor, p.email].some((t) => t.toLocaleLowerCase('pt-BR').includes(f)))
      : atual.participantes;
    const colunas = sorteado() ? 5 : 4;
    render(corpo, vis.length ? vis.map(sorteado() ? linhaResultado : linhaCadastro)
      : html`<tr><td colspan="${colunas}"><div class="vazio pequeno"><p>${f ? 'Ninguém encontrado com esse filtro.' : 'Nenhuma pessoa ainda. Adicione acima, cole uma lista ou importe uma planilha.'}</p></div></td></tr>`);
    corpo.querySelector('tr.editando input[name=nome]')?.focus();
  }

  function pendentes() {
    return atual.participantes.filter((p) => p.email && !p.email_enviado_em).length;
  }

  function renderBanner() {
    const alvo = $('#banner-envio', detalhe);
    if (!alvo) return;
    if (envioUnico) { render(alvo, ''); return; } // envio individual: o aviso fica na própria linha e no toast
    if (envio?.ativo && envio.grupo_id === atual?.id) {
      const pct = envio.total ? Math.round((envio.feitos / envio.total) * 100) : 0;
      render(alvo, html`
        <div class="envio">
          <div class="envio-topo">${icone('enviar')}<b>Enviando e-mails…</b>
            <span class="mudo">${envio.feitos} de ${envio.total}${envio.atual ? html` · ${envio.atual}` : ''}</span></div>
          <div class="envio-trilho"><i style="width:${pct}%"></i></div>
        </div>`);
      return;
    }
    if (envio && !envio.ativo && envio.grupo_id === atual?.id && envio.mostrar) {
      const ruim = envio.erro_geral || envio.falhas;
      render(alvo, html`
        <div class="envio ${ruim ? 'falha' : 'ok'}">
          <div class="envio-topo">${icone(ruim ? 'info' : 'ok')}
            <b>${envio.erro_geral ? 'Não foi possível enviar' : envio.falhas ? `${plural(envio.ok, 'e-mail enviado', 'e-mails enviados')}, ${envio.falhas} com falha` : `${plural(envio.ok, 'e-mail enviado', 'e-mails enviados')}`}</b>
            <span class="espaco"></span>
            <button class="btn-icone" data-acao="fechar-envio" title="Fechar">${icone('x')}</button></div>
          ${envio.erro_geral ? html`<div>${envio.erro_geral}</div>` : ''}
          ${envio.falhas_detalhe?.length ? html`<ul>${envio.falhas_detalhe.map((f) => html`<li><b>${f.nome}</b>: ${f.erro}</li>`)}</ul>` : ''}
        </div>`);
      return;
    }
    render(alvo, '');
  }

  function renderDetalhe() {
    if (!atual) {
      render(detalhe, html`
        <div class="cartao"><div class="vazio">
          <div class="vazio-ic">${icone('presente')}</div>
          <h3>${grupos.length ? 'Escolha um grupo' : 'Comece criando um grupo'}</h3>
          <p>${grupos.length ? 'Selecione um grupo à esquerda para ver as pessoas e o resultado.' : 'Dê um nome (ex.: “Amigo secreto de Natal 2026”), cadastre as pessoas e sorteie.'}</p>
          ${grupos.length ? '' : html`<button class="btn btn-primario" data-acao="novo">${icone('mais')} Novo grupo</button>`}
        </div></div>`);
      return;
    }
    const a = atual;
    const pend = pendentes();
    render(detalhe, html`
      <div class="cartao detalhe">
        <div class="detalhe-cab">
          <div class="detalhe-titulo">
            <h2>${a.nome}</h2>
            ${a.descricao ? html`<p>${a.descricao}</p>` : ''}
            <div class="linha selos">
              <span class="selo bordo">${icone('pessoas')} ${plural(a.total, 'pessoa', 'pessoas')}</span>
              ${a.sem_email ? html`<span class="selo aviso">${icone('info')} ${plural(a.sem_email, 'sem e-mail', 'sem e-mail')}</span>` : ''}
              ${a.sorteado_em ? html`<span class="selo ouro">${icone('presente')} Sorteado em ${fmtData(a.sorteado_em)}</span>
                <span class="selo ${a.enviados === a.total - a.sem_email && a.enviados ? 'ok' : ''}">${icone('email')} ${a.enviados} de ${a.total - a.sem_email} e-mails enviados</span>` : ''}
            </div>
          </div>
          <div class="detalhe-acoes">
            <button class="btn-icone" data-acao="editar-grupo" title="Editar grupo">${icone('editar')}</button>
            <button class="btn-icone" data-acao="levar" title="Levar este grupo para outro computador">${icone('levar')}</button>
            <button class="btn-icone perigo" data-acao="excluir" title="Excluir grupo">${icone('lixo')}</button>
            ${a.sorteado_em ? html`
              <button class="btn-icone" data-acao="verificar" title="Verificar o sorteio">${icone('escudo')}</button>
              <button class="btn btn-secundario" data-acao="desfazer">${icone('desfazer')} Desfazer sorteio</button>
              <button class="btn btn-primario" data-acao="enviar-todos" ${pend ? '' : 'disabled'}>${icone('enviar')} Enviar e-mails${pend ? ` (${pend})` : ''}</button>`
            : html`<button class="btn btn-ouro" data-acao="sortear" ${a.total >= 3 ? '' : 'disabled'} title="${a.total >= 3 ? '' : 'Cadastre pelo menos 3 pessoas'}">${icone('presente')} Sortear amigo secreto</button>`}
          </div>
        </div>

        ${a.sorteado_em ? html`
          <div class="faixa-aviso ouro">${icone('cadeado')}<div><b>Resultado protegido.</b> Ninguém aparece com o amigo ao lado do nome: clique no olhinho para ver o amigo de <b>uma pessoa por vez</b>
            (ele some sozinho em ${SEGUNDOS_VISIVEL} segundos).${emailOk ? '' : html` Para enviar por e-mail, primeiro configure o envio em <b>E-mail</b>.`}</div></div>
          <div id="banner-envio"></div>`
        : html`
          <form class="adicionar amigo" id="form-add" autocomplete="off">
            <label class="campo"><span>Nome</span><input class="entrada" name="nome" maxlength="120" placeholder="Nome da pessoa" required></label>
            <label class="campo"><span>Setor <small>(opcional)</small></span><input class="entrada" name="setor" maxlength="120" placeholder="Fiscal, Contábil…"></label>
            <label class="campo"><span>E-mail <small>(para receber o resultado)</small></span><input class="entrada" name="email" type="email" maxlength="254" placeholder="nome@empresa.com.br"></label>
            <button class="btn btn-primario" type="submit">${icone('mais')} Adicionar</button>
          </form>`}

        <div class="detalhe-ferramentas">
          <div class="busca">${icone('busca')}<input class="entrada" id="filtro" placeholder="Buscar por nome, setor ou e-mail" value="${filtro}"></div>
          <span class="espaco"></span>
          ${a.sorteado_em ? '' : html`
            <button class="btn btn-secundario" data-acao="colar">${icone('colar')} Colar vários</button>
            <button class="btn btn-secundario" data-acao="importar">${icone('importar')} Importar planilha</button>`}
        </div>

        <div class="tabela-rolagem">
          <table class="tabela ${a.sorteado_em ? 'resultado' : ''}">
            <thead><tr>
              <th>Nome</th><th>Setor</th><th>E-mail</th>${a.sorteado_em ? html`<th>Amigo secreto</th>` : ''}<th></th>
            </tr></thead>
            <tbody id="corpo-tabela"></tbody>
          </table>
        </div>
      </div>`);
    renderTabela();
    renderBanner();
  }

  // ------------------------------------------------------------- dados
  function esconder() {
    clearTimeout(timerOculta);
    timerOculta = null;
    if (revelado) { revelado = null; if (atual && !desmontado) renderTabela(); }
  }

  async function recarregar(id = atual?.id) {
    grupos = await api.amigo_grupos();
    atual = id ? await api.amigo_grupo(id).catch(() => null) : null;
    ultimoGrupo = atual?.id ?? null;
    renderLado();
    renderDetalhe();
  }

  async function selecionar(id) {
    esconder();
    editando = null;
    filtro = '';
    atual = await api.amigo_grupo(id);
    ultimoGrupo = id;
    renderLado();
    renderDetalhe();
    $('#form-add input[name=nome]', detalhe)?.focus();
  }

  function atualizarContagens() {
    const g = grupos.find((x) => x.id === atual.id);
    if (g) { g.total = atual.total; renderLado(); }
  }

  // ----------------------------------------------------------- formulários
  function formGrupo(g = {}) {
    return html`
      <label class="campo"><span>Nome do grupo</span><input class="entrada" name="nome" maxlength="80" value="${g.nome ?? ''}" placeholder="Ex.: Amigo secreto de Natal 2026" autofocus></label>
      <label class="campo"><span>Descrição <small>(opcional)</small></span><input class="entrada" name="descricao" maxlength="300" value="${g.descricao ?? ''}" placeholder="Ex.: Equipe do escritório"></label>
      <label class="campo"><span>Mensagem no e-mail <small>(opcional — valor sugerido, data da troca…)</small></span>
        <textarea class="area" name="mensagem" rows="4" maxlength="800" style="min-height:96px" placeholder="Ex.: Valor sugerido: R$ 50,00.&#10;&#10;A troca dos presentes será na confraternização, dia 18/12.">${g.mensagem ?? ''}</textarea></label>
      ${g.sorteado_em ? html`<small class="mudo">A regra de duplas não pode ser mudada depois do sorteio.</small>` : html`
        <label class="alternador"><input type="checkbox" name="evitar_troca_direta" ${g.evitar_troca_direta === false ? '' : 'checked'}>
          <div><b>Evitar troca direta</b><small>Ninguém tira quem o tirou (A tira B e B tira A). Recomendado.</small></div></label>`}`;
  }

  const lerGrupo = (d, g) => ({ nome: d.nome, descricao: d.descricao, mensagem: d.mensagem, evitar_troca_direta: g?.sorteado_em ? g.evitar_troca_direta : 'evitar_troca_direta' in d });

  // ------------------------------------------------------------ animação
  async function animarSorteio(nomes) {
    const estilo = getComputedStyle(document.documentElement);
    const cores = ['--c-primaria', '--c-acento', '--c-acento-claro'].map((v) => estilo.getPropertyValue(v).trim()).filter(Boolean).concat('#FFFFFF');
    const tela = elemento(html`
      <div class="sorteando" role="dialog" aria-modal="true" aria-label="Sorteando">
        <canvas></canvas>
        <img src="assets/logo-branca.png" alt="Azevedo Contábil">
        <div class="sorteando-rotulo">Amigo secreto</div>
        <div class="sorteando-nome cintila" id="sn">…</div>
        <div class="sorteando-texto" id="st">Embaralhando os nomes</div>
      </div>`);
    $('#modais').append(tela);
    const confete = new Confete($('canvas', tela), cores);
    const nm = $('#sn', tela);
    const txt = $('#st', tela);
    const reduzir = matchMedia('(prefers-reduced-motion: reduce)').matches;
    const total = reduzir ? 600 : 2600;
    const inicio = performance.now();
    let i = Math.floor(Math.random() * nomes.length);
    while (performance.now() - inicio < total) {
      i = (i + 1 + Math.floor(Math.random() * Math.max(1, nomes.length - 1))) % nomes.length;
      nm.textContent = nomes[i];
      const t = (performance.now() - inicio) / total;
      await espera(50 + t * t * 230); // vai desacelerando
    }
    nm.classList.remove('cintila');
    nm.replaceChildren(elemento(icone('presente')));
    txt.textContent = 'Sorteio realizado! Cada pessoa já tem o seu amigo secreto.';
    // Dois canhões de confete nos cantos de baixo (não cobrem a logo) e uma chuva fina por cima.
    confete.explosao({ x: innerWidth * 0.08, y: innerHeight * 0.98, angulo: -62, abertura: 40, qtd: 150, forca: 30 });
    confete.explosao({ x: innerWidth * 0.92, y: innerHeight * 0.98, angulo: -118, abertura: 40, qtd: 150, forca: 30 });
    confete.chuva(2600);
    const botao = elemento(html`<button class="btn btn-ouro btn-grande" type="button">Ver o resultado</button>`);
    tela.append(botao);
    botao.focus();
    await new Promise((fim) => {
      const sair = () => { document.removeEventListener('keydown', tecla, true); fim(); };
      const tecla = (e) => { if (e.key === 'Escape' || e.key === 'Enter') { e.preventDefault(); e.stopPropagation(); sair(); } };
      document.addEventListener('keydown', tecla, true);
      botao.onclick = sair;
    });
    tela.classList.add('saindo');
    setTimeout(() => { confete.destruir(); tela.remove(); }, 260);
  }

  // ------------------------------------------------------------- e-mail
  async function carregarEmail() {
    const c = await api.email_config().catch(() => ({ configurado: false }));
    emailOk = !!(c.configurado && (c.tem_senha || !c.usuario));
    return c;
  }

  async function janelaEmail() {
    const c = await carregarEmail();
    const sel = (v) => (c.seguranca ?? 'starttls') === v ? 'selected' : '';
    await modal({
      titulo: 'Envio de e-mails', largo: true,
      texto: 'Dados da conta que vai enviar o resultado às pessoas.',
      corpo: html`
        <div class="predefinicoes"><small>Preencher como:</small>
          <button type="button" class="predef-chip" data-preset="gmail">Gmail</button>
          <button type="button" class="predef-chip" data-preset="m365">Microsoft 365 / Outlook</button></div>
        <div class="tres">
          <label class="campo"><span>Servidor de envio (SMTP)</span><input class="entrada" name="servidor" maxlength="200" value="${c.servidor ?? ''}" placeholder="smtp.suaempresa.com.br" autofocus></label>
          <label class="campo"><span>Porta</span><input class="entrada" name="porta" type="number" min="1" max="65535" value="${c.porta ?? 587}"></label>
          <label class="campo"><span>Segurança</span>
            <select class="selecao" name="seguranca">
              <option value="starttls" ${sel('starttls')}>STARTTLS (587)</option>
              <option value="ssl" ${sel('ssl')}>SSL/TLS (465)</option>
              <option value="nenhuma" ${sel('nenhuma')}>Nenhuma (25)</option>
            </select></label>
        </div>
        <div class="duas">
          <label class="campo"><span>Usuário (login)</span><input class="entrada" name="usuario" maxlength="200" value="${c.usuario ?? ''}" placeholder="geralmente o próprio e-mail" autocomplete="off"></label>
          <label class="campo"><span>Senha</span><input class="entrada" name="senha" type="password" maxlength="500" autocomplete="new-password"
            placeholder="${c.tem_senha ? 'Já guardada — deixe em branco para manter' : 'Senha da conta'}"></label>
        </div>
        <div class="duas">
          <label class="campo"><span>E-mail do remetente</span><input class="entrada" name="remetente_email" type="email" maxlength="254" value="${c.remetente_email ?? ''}" placeholder="sorteios@suaempresa.com.br"></label>
          <label class="campo"><span>Nome do remetente</span><input class="entrada" name="remetente_nome" maxlength="80" value="${c.remetente_nome ?? 'Azevedo Contábil'}"></label>
        </div>
        <div class="nota">
          <span>${icone('cadeado')} <b>A senha fica guardada no Windows</b> (Gerenciador de Credenciais), só para este usuário. Não vai para o banco do app nem para backups.</span>
          <span>${icone('info')} <b>Use uma conta só para isso</b> (ex.: sorteios@…). Os e-mails enviados ficam na pasta <b>Enviados</b> dessa conta e mostrariam todos os resultados a quem abrir.</span>
          <span>Gmail e Microsoft 365 costumam exigir uma <b>senha de aplicativo</b> em vez da senha normal.</span>
        </div>
        <div class="teste-email">
          <label class="campo"><span>Enviar e-mail de teste para</span><input class="entrada" name="teste_para" type="email" maxlength="254" placeholder="seu e-mail"></label>
          <button type="button" class="btn btn-secundario" id="btn-teste">${icone('enviar')} Salvar e testar</button>
        </div>
        <div class="resultado-teste" id="resultado-teste" role="status"></div>`,
      botoes: [{ rotulo: 'Fechar', classe: 'btn-fantasma' }, { rotulo: 'Salvar', classe: 'btn-primario', enviar: true, icone: 'ok' }],
      aoAbrir: (form) => {
        const campo = (n) => form.elements[n];
        const dados = () => Object.fromEntries(['servidor', 'porta', 'seguranca', 'usuario', 'senha', 'remetente_email', 'remetente_nome'].map((n) => [n, campo(n).value]));
        form.addEventListener('click', (e) => {
          const p = PRESETS[e.target.closest('[data-preset]')?.dataset.preset];
          if (!p) return;
          campo('servidor').value = p.servidor;
          campo('porta').value = p.porta;
          campo('seguranca').value = p.seguranca;
        });
        campo('seguranca').addEventListener('change', () => {
          if (Object.values(PORTA_PADRAO).includes(+campo('porta').value)) campo('porta').value = PORTA_PADRAO[campo('seguranca').value];
        });
        const msg = $('#resultado-teste', form);
        $('#btn-teste', form).addEventListener('click', async (ev) => {
          const b = ev.currentTarget;
          b.disabled = true;
          msg.className = 'resultado-teste';
          msg.textContent = 'Conectando ao servidor…';
          try {
            await api.email_salvar(dados());
            await api.email_testar({ destino: campo('teste_para').value });
            msg.className = 'resultado-teste ok';
            msg.textContent = 'Enviado! Confira a caixa de entrada (e o spam) do e-mail de teste.';
            campo('senha').value = '';
            await carregarEmail();
          } catch (err) {
            msg.className = 'resultado-teste erro';
            msg.textContent = err.message;
          } finally { b.disabled = false; }
        });
      },
      aoEnviar: async (d) => { await api.email_salvar(d); toast('Configuração de e-mail salva.'); await carregarEmail(); return true; },
    });
    if (atual) renderDetalhe();
  }

  // ------------------------------------------------------------- envio
  function acompanhar() {
    clearInterval(timerEnvio);
    const passo = async () => {
      if (desmontado) return;
      try {
        envio = { ...(await api.amigo_enviar_estado()), mostrar: true };
      } catch { return; }
      renderBanner();
      if (!envio.ativo) {
        clearInterval(timerEnvio);
        timerEnvio = null;
        const unico = envioUnico;
        if (unico) envio.mostrar = false; // individual: nada de faixa lá em cima
        enviandoIds = new Set();
        envioUnico = null;
        if (envio.grupo_id === atual?.id) {
          await recarregar();
          if (unico) return concluirUnico(unico);
          const msg = envio.erro_geral ? envio.erro_geral
            : envio.falhas ? `${plural(envio.ok, 'e-mail enviado', 'e-mails enviados')}; ${envio.falhas} com falha (veja a lista).`
            : `${plural(envio.ok, 'e-mail enviado', 'e-mails enviados')}.`;
          toast(msg, { tipo: envio.erro_geral || envio.falhas ? 'erro' : 'ok', duracao: 6500 });
        }
      }
    };
    timerEnvio = setInterval(passo, 700);
    passo();
  }

  /** Resultado de um envio individual: pisca a linha e avisa com o nome, bem onde o usuário clicou. */
  function concluirUnico(id) {
    const p = atual?.participantes.find((x) => x.id === id);
    if (!p) return;
    const deu = !!p.email_enviado_em && !envio.erro_geral && !envio.falhas;
    destaque.set(id, deu ? 'ok' : 'erro');
    renderTabela();
    document.querySelector(`tr[data-p="${id}"]`)?.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
    clearTimeout(timerDestaque);
    timerDestaque = setTimeout(() => { destaque.clear(); if (!desmontado && atual) renderTabela(); }, 3200);
    toast(deu ? `E-mail enviado para ${p.nome} (${p.email}).` : `Não foi possível enviar para ${p.nome}: ${p.email_erro || envio.erro_geral || 'erro desconhecido'}`,
      { tipo: deu ? 'ok' : 'erro', duracao: deu ? 5000 : 8000 });
  }

  async function dispararEnvio(pedido, unico = null) {
    enviandoIds = new Set(unico ? [unico] : atual.participantes.filter((p) => p.email && !p.email_enviado_em).map((p) => p.id));
    envioUnico = unico;
    destaque.clear();
    renderTabela();
    try {
      await api.amigo_enviar(pedido);
    } catch (e) {
      enviandoIds = new Set();
      envioUnico = null;
      renderTabela();
      throw e;
    }
    acompanhar();
  }

  // ------------------------------------------------------------- ações
  const acoes = {
    async novo() {
      const novo = await modal({
        titulo: 'Novo grupo de amigo secreto', texto: 'Depois de criar, cadastre as pessoas e faça o sorteio.',
        corpo: formGrupo(),
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Criar grupo', classe: 'btn-primario', enviar: true }],
        aoEnviar: (d) => api.amigo_grupo_criar(lerGrupo(d)),
      });
      if (novo) { toast(`Grupo “${novo.nome}” criado.`); grupos = await api.amigo_grupos(); await selecionar(novo.id); }
    },
    async 'editar-grupo'() {
      const r = await modal({
        titulo: 'Editar grupo', corpo: formGrupo(atual),
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Salvar', classe: 'btn-primario', enviar: true }],
        aoEnviar: (d) => api.amigo_grupo_editar({ ...lerGrupo(d, atual), id: atual.id }),
      });
      if (r) { toast('Grupo atualizado.'); await recarregar(); }
    },
    async levar() {
      const drawn = sorteado();
      const r = await modal({
        titulo: 'Levar para outro computador',
        texto: `Gera um arquivo (.samigo) só com o grupo “${atual.nome}” (${plural(atual.total, 'pessoa', 'pessoas')}). No outro computador, abra o Amigo Secreto e use “Importar de outro PC”.`,
        corpo: html`
          ${drawn ? html`
            <label class="alternador"><input type="checkbox" name="incluir_resultado" checked>
              <div><b>Incluir o resultado do sorteio</b>
                <small>Sem isso o grupo chega só com as pessoas, sem sortear (dá para sortear de novo lá).</small></div></label>
            <div class="faixa-aviso ouro" style="margin:0">${icone('cadeado')}<div><b>Com o resultado, o arquivo mostra quem tirou quem.</b>
              Quem abrir o arquivo consegue ler. Leve num pendrive ou envie só para quem vai usar, e apague depois.</div></div>`
          : html`<small class="mudo">Este grupo ainda não foi sorteado: vão as pessoas, com setor e e-mail.</small>`}`,
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Gerar arquivo', classe: 'btn-primario', enviar: true, icone: 'exportar' }],
        aoEnviar: async (d) => (await api.amigo_exportar_arquivo({ grupo_id: atual.id, incluir_resultado: 'incluir_resultado' in d || !drawn })) ?? {},
      });
      if (r?.caminho) toast(`Arquivo salvo: ${r.nome}`, { duracao: 8000, acao: { rotulo: 'Mostrar pasta', fn: () => api.abrir_pasta_de(r.caminho).catch(erro) } });
    },
    async 'importar-grupo'() {
      const r = await api.amigo_importar_arquivo();
      if (!r) return;
      toast(`Grupo “${r.nome}” importado: ${plural(r.participantes, 'pessoa', 'pessoas')}${r.com_resultado ? ', com o resultado do sorteio' : ', sem sortear'}.${r.renomeado ? ' Já havia um grupo com esse nome, então este recebeu “(importada)”.' : ''}`, { duracao: 8000 });
      grupos = await api.amigo_grupos();
      await selecionar(r.id);
    },
    async excluir() {
      const ok = await confirmar({
        titulo: `Excluir “${atual.nome}”?`,
        texto: `${plural(atual.total, 'pessoa será removida', 'pessoas serão removidas')}${atual.sorteado_em ? ' e o resultado do sorteio será perdido' : ''}. Isso não pode ser desfeito.`,
        rotulo: 'Excluir grupo', perigo: true,
      });
      if (!ok) return;
      await api.amigo_grupo_excluir(atual.id);
      toast('Grupo excluído.');
      await recarregar(null);
    },
    async colar() {
      const r = await modal({
        titulo: 'Colar vários nomes', largo: true,
        texto: 'Uma pessoa por linha, no formato Nome; Setor; e-mail. Pode colar direto do Excel (colunas Nome, Setor e E-mail). Setor e e-mail são opcionais.',
        corpo: html`
          <textarea class="area" name="texto" rows="12" autofocus placeholder="Maria Souza; Fiscal; maria@empresa.com.br
João Lima; Contábil; joao@empresa.com.br
Ana Paula <ana@empresa.com.br>
Carlos Mendes; TI"></textarea>
          <small class="mudo" id="previa-colar">0 linhas</small>`,
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Adicionar ao grupo', classe: 'btn-primario', enviar: true, icone: 'mais' }],
        aoAbrir: (form) => {
          const area = form.querySelector('textarea');
          const previa = form.querySelector('#previa-colar');
          area.addEventListener('input', () => {
            const n = area.value.split(/\r?\n/).filter((l) => l.trim()).length;
            previa.textContent = `${n} ${n === 1 ? 'linha' : 'linhas'} com conteúdo`;
          });
        },
        aoEnviar: (d) => api.amigo_participantes_lote({ grupo_id: atual.id, texto: d.texto }),
      });
      if (r) { relatorio(r, 'Pessoas adicionadas'); await recarregar(); }
    },
    async importar() {
      const r = await api.amigo_importar(atual.id);
      if (!r) return;
      relatorio(r, `Importado de ${r.arquivo}`);
      await recarregar();
    },
    async sortear() {
      const emails = atual.participantes.filter((p) => p.email).map((p) => p.email.toLowerCase());
      const repetidos = emails.length - new Set(emails).size;
      const ok = await modal({
        titulo: 'Sortear o amigo secreto?',
        texto: `${plural(atual.total, 'pessoa participa', 'pessoas participam')}. Cada uma vai tirar exatamente uma outra e ser tirada por exatamente uma: ninguém repete e ninguém sobra.`,
        corpo: html`
          ${atual.sem_email ? html`<div class="faixa-aviso ouro" style="margin:0">${icone('info')}<div><b>${plural(atual.sem_email, 'pessoa está sem e-mail', 'pessoas estão sem e-mail')}.</b> Elas não receberão a mensagem, mas você pode mostrar o resultado pelo olhinho.</div></div>` : ''}
          ${repetidos ? html`<div class="faixa-aviso ouro" style="margin:0">${icone('info')}<div><b>Há e-mails repetidos no grupo.</b> Quem compartilha o endereço receberá várias mensagens na mesma caixa.</div></div>` : ''}
          <label class="alternador"><input type="checkbox" name="evitar_troca_direta" ${atual.evitar_troca_direta ? 'checked' : ''}>
            <div><b>Evitar troca direta</b><small>Ninguém tira quem o tirou (A tira B e B tira A).</small></div></label>
          <small class="mudo">Depois de sortear não dá para incluir ou remover pessoas. Se precisar, é possível desfazer e sortear de novo.</small>`,
        botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Sortear agora', classe: 'btn-ouro', enviar: true, icone: 'presente' }],
        aoEnviar: async (d) => {
          const evitar = 'evitar_troca_direta' in d;
          if (evitar !== atual.evitar_troca_direta) {
            await api.amigo_grupo_editar({ id: atual.id, nome: atual.nome, descricao: atual.descricao, mensagem: atual.mensagem, evitar_troca_direta: evitar });
          }
          return api.amigo_sortear(atual.id);
        },
      });
      if (!ok || ok === true) return;
      await animarSorteio(atual.participantes.map((p) => p.nome));
      await recarregar(ok.id);
    },
    async desfazer() {
      const enviados = atual.enviados;
      const ok = await confirmar({
        titulo: 'Desfazer o sorteio?',
        texto: `O resultado atual será apagado e você poderá incluir ou remover pessoas e sortear de novo.${enviados ? ` Os ${enviados} e-mails já enviados deixarão de valer: quem recebeu terá um resultado antigo.` : ''}`,
        rotulo: 'Desfazer sorteio', perigo: true,
      });
      if (!ok) return;
      esconder();
      await api.amigo_desfazer(atual.id);
      envio = null;
      toast('Sorteio desfeito.');
      await recarregar();
    },
    async verificar() {
      const v = await api.amigo_verificar(atual.id);
      await modal({
        titulo: 'Verificação do sorteio',
        corpo: html`
          <div class="verificacao ${v.integro ? 'ok' : 'falha'}">
            ${icone(v.integro ? 'escudo' : 'info')}
            <div><b>${v.integro ? 'Sorteio íntegro' : 'Atenção: há inconsistências'}</b>
              <div>${v.integro
                ? `${plural(v.pessoas, 'pessoa', 'pessoas')}: ninguém tirou a si mesmo, cada um tirou e foi tirado uma única vez, e os pares conferem com a semente gravada no sorteio.`
                : v.problemas.join('; ') + '.'}</div></div>
          </div>
          <small class="mudo">A verificação não mostra quem tirou quem.</small>`,
        botoes: [{ rotulo: 'Fechar', classe: 'btn-primario', valor: true }],
      });
    },
    async revelar(b) {
      const id = +b.closest('tr').dataset.p;
      const r = await api.amigo_revelar(id);
      clearTimeout(timerOculta);
      revelado = { id, nome: r.amigo.nome, setor: r.amigo.setor };
      renderTabela();
      timerOculta = setTimeout(esconder, SEGUNDOS_VISIVEL * 1000);
    },
    ocultar() { esconder(); },
    'fechar-envio'() { envio = null; renderBanner(); },
    async 'enviar-todos'() {
      const n = pendentes();
      const ok = await confirmar({
        titulo: `Enviar ${plural(n, 'e-mail', 'e-mails')}?`,
        texto: `Cada pessoa recebe uma mensagem só com o amigo secreto dela. ${atual.sem_email ? `${plural(atual.sem_email, 'pessoa sem e-mail fica', 'pessoas sem e-mail ficam')} de fora. ` : ''}Quem já recebeu não recebe de novo.`,
        rotulo: 'Enviar agora',
      });
      if (!ok) return;
      if (!emailOk) { toast('Configure o envio de e-mail primeiro.', { tipo: 'erro' }); await janelaEmail(); return; }
      await dispararEnvio({ grupo_id: atual.id });
    },
    async 'enviar-p'(b) {
      const id = +b.closest('tr').dataset.p;
      const p = atual.participantes.find((x) => x.id === id);
      if (p.email_enviado_em) {
        const ok = await confirmar({ titulo: `Reenviar para ${p.nome}?`, texto: `Ela já recebeu em ${fmtData(p.email_enviado_em)}. A mensagem será enviada de novo para ${p.email}.`, rotulo: 'Reenviar' });
        if (!ok) return;
      }
      if (!emailOk) { toast('Configure o envio de e-mail primeiro.', { tipo: 'erro' }); await janelaEmail(); return; }
      await dispararEnvio({ grupo_id: atual.id, participante_ids: [id], somente_pendentes: false }, id);
    },
    'config-email': janelaEmail,
    'editar-p'(b) { esconder(); editando = +b.closest('tr').dataset.p; renderTabela(); },
    'cancelar-p'() { editando = null; renderTabela(); },
    async 'salvar-p'(b) {
      const tr = b.closest('tr');
      const v = (n) => tr.querySelector(`[name=${n}]`).value;
      const p = await api.amigo_participante_editar({ id: +tr.dataset.p, nome: v('nome'), setor: v('setor'), email: v('email') });
      Object.assign(atual.participantes.find((x) => x.id === p.id), p);
      atual.participantes.sort((x, y) => x.nome.localeCompare(y.nome, 'pt-BR', { sensitivity: 'base' }));
      atual.sem_email = atual.participantes.filter((x) => !x.email).length;
      atual.enviados = atual.participantes.filter((x) => x.email_enviado_em).length;
      editando = null;
      renderDetalhe();
    },
    async 'remover-p'(b) {
      const id = +b.closest('tr').dataset.p;
      const p = atual.participantes.find((x) => x.id === id);
      const ok = await confirmar({ titulo: `Remover ${p.nome}?`, texto: 'Ela sai deste grupo.', rotulo: 'Remover', perigo: true });
      if (!ok) return;
      await api.amigo_participante_remover(id);
      toast(`${p.nome} removido(a).`);
      await recarregar();
    },
  };

  function relatorio(r, titulo) {
    const partes = [plural(r.adicionados, 'pessoa adicionada', 'pessoas adicionadas')];
    if (r.ignorados.length) partes.push(`${r.ignorados.length} ignorada(s)`);
    toast(`${titulo}: ${partes.join(', ')}.`, { duracao: 6000 });
    if (r.ignorados.length || r.nomes_repetidos.length || r.emails_repetidos.length || r.sem_email) {
      modal({
        titulo: 'Confira estas linhas', largo: true,
        corpo: html`
          ${r.ignorados.length ? html`<div><b>Não adicionadas</b><ul class="lista-simples">${r.ignorados.slice(0, 50).map((i) => html`<li><span class="mono">${i.linha}</span> — ${i.motivo}</li>`)}</ul></div>` : ''}
          ${r.sem_email ? html`<div><b>${plural(r.sem_email, 'pessoa adicionada sem e-mail', 'pessoas adicionadas sem e-mail')}</b><p class="mudo">Dá para completar depois (lápis na linha). Sem e-mail, o resultado só aparece pelo olhinho.</p></div>` : ''}
          ${r.nomes_repetidos.length ? html`<div><b>Nomes repetidos (foram adicionados, confira se é a mesma pessoa)</b><ul class="lista-simples">${r.nomes_repetidos.slice(0, 50).map((n) => html`<li>${n}</li>`)}</ul></div>` : ''}
          ${r.emails_repetidos.length ? html`<div><b>E-mails repetidos</b><ul class="lista-simples">${r.emails_repetidos.slice(0, 50).map((n) => html`<li>${n}</li>`)}</ul></div>` : ''}`,
        botoes: [{ rotulo: 'Entendi', classe: 'btn-primario', valor: true }],
      });
    }
  }

  // ----------------------------------------------------------- eventos
  const executar = async (nome, alvo) => {
    try { await acoes[nome]?.(alvo); } catch (e) { erro(e); }
  };
  const off = [
    on(el, 'click', '[data-acao]', (e, b) => { e.preventDefault(); if (!b.disabled) executar(b.dataset.acao, b); }),
    on(el, 'click', '[data-grupo]', (_, b) => selecionar(+b.dataset.grupo).catch(erro)),
    on(el, 'dblclick', '#corpo-tabela tr[data-p]:not(.editando) td.nome-col, #corpo-tabela tr[data-p]:not(.editando) td.mudo', (_, td) => {
      esconder(); editando = +td.closest('tr').dataset.p; renderTabela();
    }),
    on(el, 'input', '#filtro', (_, i) => { filtro = i.value; renderTabela(); }),
    on(el, 'keydown', 'tr.editando input', (e, i) => {
      if (e.key === 'Enter') { e.preventDefault(); executar('salvar-p', i); }
      if (e.key === 'Escape') { e.preventDefault(); e.stopPropagation(); executar('cancelar-p', i); }
    }),
    on(el, 'submit', '#form-add', async (e, form) => {
      e.preventDefault();
      const d = Object.fromEntries(new FormData(form));
      try {
        const p = await api.amigo_participante_adicionar({ grupo_id: atual.id, nome: d.nome, setor: d.setor, email: d.email });
        atual.participantes.push(p);
        atual.participantes.sort((x, y) => x.nome.localeCompare(y.nome, 'pt-BR', { sensitivity: 'base' }));
        atual.total++;
        if (!p.email) atual.sem_email++;
        form.reset();
        form.nome.focus();
        atualizarContagens();
        renderDetalhe();
        $('#form-add input[name=nome]', detalhe)?.focus();
        $(`tr[data-p="${p.id}"]`, el)?.classList.add('recem');
      } catch (err) { erro(err); }
    }),
  ];

  // Resultado escondido ao minimizar/trocar de janela: ninguém espia por cima do ombro.
  const aoPerderFoco = () => { if (document.hidden) esconder(); };
  document.addEventListener('visibilitychange', aoPerderFoco);

  renderLado();
  await carregarEmail();
  const inicial = ultimoGrupo && grupos.some((g) => g.id === ultimoGrupo) ? ultimoGrupo : grupos[0]?.id;
  if (inicial) await selecionar(inicial); else renderDetalhe();

  // Se havia um envio rodando (o usuário saiu da tela e voltou), retoma o acompanhamento.
  api.amigo_enviar_estado().then((s) => { if (s.ativo && !desmontado) { envio = { ...s, mostrar: true }; renderBanner(); acompanhar(); } }).catch(() => {});

  return () => {
    desmontado = true;
    clearTimeout(timerOculta);
    clearInterval(timerEnvio);
    document.removeEventListener('visibilitychange', aoPerderFoco);
    off.forEach((f) => f());
  };
}
