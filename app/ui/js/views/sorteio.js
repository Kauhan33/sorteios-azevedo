import { api } from '../nucleo/api.js';
import { $, html, on, plural, render } from '../nucleo/dom.js';
import { definir, estado } from '../nucleo/estado.js';
import { icone } from '../nucleo/icones.js';
import { erro } from '../nucleo/ui.js';
import { abrirPalco } from '../palco/palco.js';

export async function montar(el, { ir, params }) {
  const listas = (await api.listas()).filter((l) => l.total > 0);
  const cfg = {
    lista: params.lista ?? estado.listaSelecionada,
    titulo: '',
    quantidade: 1,
    sem_repetir: true,
    segundos: estado.ajustes.contagem_segundos ?? 10,
    segundosProximos: estado.ajustes.contagem_proximos_segundos ?? 3,
  };
  if (!listas.some((l) => l.id === cfg.lista)) cfg.lista = listas[0]?.id ?? null;

  if (!listas.length) {
    render(el, html`
      <section class="tela"><div class="cartao"><div class="vazio">
        <div class="vazio-ic">${icone('trofeu')}</div>
        <h3>Nenhuma lista com participantes</h3>
        <p>Para sortear, crie uma lista e adicione pelo menos uma pessoa.</p>
        <button class="btn btn-primario" data-ir="listas">${icone('listas')} Ir para Listas</button>
      </div></div></section>`);
    const off = on(el, 'click', '[data-ir]', (_, b) => ir(b.dataset.ir));
    return off;
  }

  const disponiveis = (l) => (cfg.sem_repetir ? l.total - l.ganhadores : l.total);
  let premios = []; // prêmios cadastrados na lista escolhida: { premio, ganhador }
  let marcados = new Set();
  let pedidoPremios = 0;
  const escolhidos = () => premios.filter((_, i) => marcados.has(i)).map((x) => x.premio);

  render(el, html`
    <section class="tela tela-sorteio">
      <div class="cabecalho">
        <div>
          <div class="sobretitulo">Palco</div>
          <h1 class="titulo">Preparar sorteio</h1>
          <p class="subtitulo">Escolha a lista e o prêmio. No palco, a tecla <kbd>Espaço</kbd> conduz o show.</p>
        </div>
      </div>
      <div class="sorteio-grade">
        <div class="grade">
          <div class="cartao">
            <div class="cartao-cab"><h3><span class="passo-n">1</span> Quem concorre?</h3></div>
            <div class="cartao-corpo"><div class="escolha-listas" id="escolha-listas"></div></div>
          </div>
          <div class="cartao">
            <div class="cartao-cab"><h3><span class="passo-n">2</span> O que vamos sortear?</h3></div>
            <div class="cartao-corpo grade">
              <div class="premios-escolha" id="premios-escolha"></div>
              <label class="campo"><span id="rotulo-titulo">Prêmio ou título do sorteio</span>
                <input class="entrada" id="titulo" maxlength="120" placeholder="Ex.: Cesta de Natal, Vale-presente, Brinde especial…"></label>
              <div class="opcoes-sorteio">
                <div class="campo" id="campo-qtd"><span>Quantos ganhadores?</span>
                  <div class="passo"><button type="button" data-passo="-1">−</button><input id="quantidade" type="number" min="1" max="100" value="1"><button type="button" data-passo="1">+</button></div>
                  <small id="info-qtd"></small></div>
                <label class="campo"><span><i id="seg-nome" class="sem-italico">Contagem regressiva</i>: <b id="seg-rotulo">${cfg.segundos}s</b></span>
                  <input type="range" class="faixa" id="segundos" min="3" max="30" value="${cfg.segundos}"></label>
                <label class="campo" id="campo-proximos"><span>Do 2º ganhador em diante: <b id="seg-prox-rotulo">${cfg.segundosProximos}s</b></span>
                  <input type="range" class="faixa" id="segundos-proximos" min="3" max="30" value="${cfg.segundosProximos}"></label>
              </div>
              <label class="alternador"><input type="checkbox" id="sem-repetir" checked>
                <div><b>Não repetir ganhadores</b><small>Quem já ganhou nesta lista fica de fora. Desligue para todos concorrerem de novo.</small></div></label>
            </div>
          </div>
        </div>

        <aside class="previa-palco">
          <div class="previa-tela">
            <img src="assets/logo-branca.png" alt="">
            <div class="previa-premio" id="previa-premio">Sorteio especial</div>
            <div class="previa-num">?</div>
            <div class="previa-info" id="previa-info"></div>
          </div>
          <button class="btn btn-ouro btn-grande btn-palco" id="abrir">${icone('play')} Abrir o palco</button>
          <ul class="dicas">
            <li><kbd>Espaço</kbd> começar / próximo</li>
            <li><kbd>F</kbd> tela cheia</li>
            <li><kbd>M</kbd> liga/desliga o som</li>
            <li><kbd>Esc</kbd> sair do palco</li>
          </ul>
        </aside>
      </div>
    </section>`);

  const listaAtual = () => listas.find((l) => l.id === cfg.lista);

  function renderListas() {
    render($('#escolha-listas', el), listas.map((l) => html`
      <button type="button" class="opcao-lista ${l.id === cfg.lista ? 'ativa' : ''}" data-lista="${l.id}" ${disponiveis(l) ? '' : 'disabled'}>
        <span class="radio"></span>
        <span><b>${l.nome}</b><small>${plural(disponiveis(l), 'pessoa disponível', 'pessoas disponíveis')}${l.ganhadores && cfg.sem_repetir ? ` · ${l.ganhadores} já sorteado${l.ganhadores > 1 ? 's' : ''}` : ''}</small></span>
      </button>`));
  }

  /** Traz os prêmios da lista escolhida; os que ainda não saíram já vêm marcados. */
  async function carregarPremios() {
    const pedido = ++pedidoPremios;
    const completa = cfg.lista ? await api.lista(cfg.lista) : null;
    if (pedido !== pedidoPremios) return; // trocaram de lista nesse meio-tempo
    premios = completa?.premios_situacao ?? [];
    marcados = new Set(premios.flatMap((x, i) => (x.ganhador ? [] : [i])));
    renderPremios();
    atualizar();
  }

  function renderPremios() {
    render($('#premios-escolha', el), premios.length ? html`
      <div class="campo"><span>Prêmios desta lista <small>(um ganhador para cada marcado, na ordem)</small></span>
        <ul class="premios-marcar">${premios.map((x, i) => html`
          <li><label><input type="checkbox" data-premio="${i}" ${marcados.has(i) ? 'checked' : ''}>
            <span><b>${x.premio}</b>${x.ganhador ? html`<small>já saiu para ${x.ganhador}</small>` : ''}</span></label></li>`)}</ul>
        ${premios.every((x) => x.ganhador) ? html`<small>Todos já saíram. Marque para sortear de novo ou informe o prêmio abaixo.</small>` : ''}
      </div>` : '');
  }

  function atualizar() {
    const l = listaAtual();
    const lote = escolhidos();
    const faltam = l ? lote.length - disponiveis(l) : 0;
    const max = l ? Math.max(1, disponiveis(l)) : 1;
    cfg.quantidade = Math.min(Math.max(1, cfg.quantidade | 0), max, 100);
    $('#quantidade', el).value = cfg.quantidade;
    $('#info-qtd', el).textContent = l ? `de ${plural(disponiveis(l), 'disponível', 'disponíveis')}` : '';
    $('#campo-qtd', el).style.display = lote.length ? 'none' : '';
    $('#rotulo-titulo', el).textContent = lote.length ? 'Título do sorteio (opcional)' : 'Prêmio ou título do sorteio';
    const ganhadores = lote.length || cfg.quantidade;
    $('#campo-proximos', el).style.display = ganhadores > 1 ? '' : 'none';
    $('#seg-nome', el).textContent = ganhadores > 1 ? 'Contagem do 1º ganhador' : 'Contagem regressiva';
    $('#previa-premio', el).textContent = cfg.titulo || (lote.length === 1 ? lote[0] : lote.length ? `${lote.length} prêmios` : 'Sorteio especial');
    $('#previa-info', el).textContent = !l ? '' : faltam > 0
      ? `${plural(lote.length, 'prêmio marcado', 'prêmios marcados')} para ${plural(disponiveis(l), 'pessoa', 'pessoas')}: desmarque ${faltam}.`
      : `${l.nome} · ${plural(disponiveis(l), 'concorrente', 'concorrentes')}${ganhadores > 1 ? ` · ${ganhadores} ganhadores` : ''}`;
    $('#abrir', el).disabled = !l || !disponiveis(l) || faltam > 0;
  }

  async function abrir() {
    const l = listaAtual();
    if (!l) return;
    try {
      const completa = await api.lista(l.id);
      const maior = Math.max(...completa.participantes.map((p) => p.numero));
      definir({ listaSelecionada: l.id });
      await abrirPalco({
        lista: completa,
        titulo: cfg.titulo,
        quantidade: escolhidos().length || cfg.quantidade,
        premios: escolhidos(),
        sem_repetir: cfg.sem_repetir,
        segundos: cfg.segundos,
        segundosProximos: cfg.segundosProximos,
        largura: String(maior).length,
        tema: estado.tema,
        som: estado.ajustes.som !== false,
      });
      // Ao voltar do palco, atualiza contagens.
      const novas = (await api.listas()).filter((x) => x.total > 0);
      listas.splice(0, listas.length, ...novas);
      renderListas();
      await carregarPremios();
    } catch (e) { erro(e); }
  }

  const off = [
    on(el, 'click', '[data-lista]', (_, b) => {
      cfg.lista = +b.dataset.lista;
      premios = [];
      marcados = new Set();
      renderListas();
      renderPremios();
      atualizar();
      carregarPremios().catch(erro);
    }),
    on(el, 'change', '[data-premio]', (_, i) => {
      if (i.checked) marcados.add(+i.dataset.premio); else marcados.delete(+i.dataset.premio);
      atualizar();
    }),
    on(el, 'click', '[data-passo]', (_, b) => { cfg.quantidade += +b.dataset.passo; atualizar(); }),
    on(el, 'input', '#quantidade', (_, i) => { cfg.quantidade = +i.value || 1; }),
    on(el, 'change', '#quantidade', () => atualizar()),
    on(el, 'input', '#titulo', (_, i) => { cfg.titulo = i.value; atualizar(); }),
    on(el, 'input', '#segundos', (_, i) => { cfg.segundos = +i.value; $('#seg-rotulo', el).textContent = `${cfg.segundos}s`; }),
    on(el, 'input', '#segundos-proximos', (_, i) => { cfg.segundosProximos = +i.value; $('#seg-prox-rotulo', el).textContent = `${cfg.segundosProximos}s`; }),
    on(el, 'change', '#sem-repetir', (_, i) => { cfg.sem_repetir = i.checked; renderListas(); atualizar(); }),
    on(el, 'click', '#abrir', () => abrir()),
  ];
  renderListas();
  atualizar();
  await carregarPremios();
  $('#titulo', el).focus();
  return () => off.forEach((f) => f());
}
