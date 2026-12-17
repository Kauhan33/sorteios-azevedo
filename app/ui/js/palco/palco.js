// Palco do sorteio: máquina de estados  pronto → contagem → roleta → revelação.
// O resultado é sorteado e gravado no Python assim que a contagem começa;
// a animação só "encena" um resultado que já está registrado.

import { api } from '../nucleo/api.js';
import { $, cru, elemento, espera, fmtNum, html, render } from '../nucleo/dom.js';
import { icone } from '../nucleo/icones.js';
import { confirmar, toast } from '../nucleo/ui.js';
import { Som } from './audio.js';
import { Ceu } from './ceu.js';
import { Confete } from './confete.js';

const ALTURA_CELULA = 1.12; // em; altura de cada dígito no slot

/**
 * Nomes que passam embaixo do slot: ordem nova a cada ganhador, sem quem já foi revelado.
 * É só efeito visual; o resultado já veio pronto do sorteio.
 */
function nomesDaRoleta({ roleta, ganhadores }, indice, atual) {
  const revelados = new Set(ganhadores.slice(0, indice).map((g) => g.numero));
  const restantes = roleta.filter((p) => !revelados.has(p.numero));
  // com um ou dois nomes a roleta entregaria o resultado: aí passa a amostra inteira
  const nomes = [...(restantes.length > 2 ? restantes : roleta.length ? roleta : [atual])];
  for (let i = nomes.length - 1; i > 0; i--) {
    const j = Math.floor(Math.random() * (i + 1));
    [nomes[i], nomes[j]] = [nomes[j], nomes[i]];
  }
  return nomes;
}

export function abrirPalco(opcoes) {
  return new Promise((resolve) => new Palco(opcoes, resolve).abrir());
}

class Palco {
  constructor(o, aoFechar) {
    this.o = o;
    this.aoFechar = aoFechar;
    this.tema = o.tema;
    this.frases = { preparo: 'Preparem o coração', contagem: ['Quem será?'], roleta: 'Sorteando', vitoria: 'Parabéns!', ...(o.tema.palco?.frases ?? {}) };
    this.som = new Som(o.som);
    this.fase = 'pronto';
    this.ocupado = false;
    this.resultado = null;
    this.indice = 0;
    this.premios = o.premios ?? []; // um por ganhador, na ordem; vazio = sorteio sem prêmios cadastrados
    this.telaCheia = false;
    this.disponiveis = o.lista.participantes.filter((p) => !(o.sem_repetir && p.ja_ganhou)).length;
    this._teclas = this._teclas.bind(this);
  }

  // ------------------------------------------------------------ ciclo
  async abrir() {
    const p = this.tema.palco ?? {};
    this.el = elemento(html`
      <div class="palco fase-pronto" role="dialog" aria-label="Palco do sorteio">
        <canvas class="palco-ceu"></canvas>
        ${p.imagem_fundo ? html`<div class="palco-imagem" style="background-image:url('${p.imagem_fundo}')"></div>` : ''}
        <div class="palco-vinheta"></div>
        <div class="palco-moldura"></div>
        <header class="palco-topo">
          <img src="${p.logo ?? 'assets/logo-branca.png'}" alt="Azevedo Contábil">
          <div class="palco-premio"></div>
        </header>
        <main class="palco-centro" id="palco-centro"></main>
        <div class="palco-chips" id="palco-chips"></div>
        <footer class="palco-rodape">
          <span id="palco-dica"></span>
          <button type="button" class="palco-refazer" title="Outra pessoa no lugar deste ganhador (R)">${icone('atualizar')} Sortear de novo</button>
          <div class="palco-controles">
            <button data-p="som" title="Som (M)">${icone('som')}</button>
            <button data-p="tela" title="Tela cheia (F)">${icone('tela')}</button>
            <button data-p="sair" title="Sair (Esc)">${icone('x')}</button>
          </div>
        </footer>
        <div class="palco-flash"></div>
        <canvas class="palco-confete"></canvas>
      </div>`);
    $('#palco-raiz').append(this.el);
    this._cabecalho();
    this.centro = $('#palco-centro', this.el);
    this.ceu = new Ceu($('.palco-ceu', this.el), this.tema);
    this.ceu.iniciar();
    this.confete = new Confete($('.palco-confete', this.el), p.confete);
    this.el.querySelector('.palco-controles').addEventListener('click', (e) => {
      const b = e.target.closest('[data-p]');
      if (b) this._controle(b.dataset.p);
    });
    this._somIcone();
    $('.palco-refazer', this.el).addEventListener('click', () => this.refazer());
    document.addEventListener('keydown', this._teclas, true);
    requestAnimationFrame(() => this.el.classList.add('aberto'));
    this._alternarTela(true);
    this.mostrarPronto();
  }

  async fechar() {
    if (this.fechando) return;
    this.fechando = true;
    document.removeEventListener('keydown', this._teclas, true);
    if (this.fase === 'contagem' || this.fase === 'roleta') {
      toast('O sorteio já estava registrado: o resultado está no Histórico.', { duracao: 7000 });
    }
    this.el.classList.remove('aberto');
    if (this.telaCheia) this._alternarTela(false);
    await espera(450);
    this.ceu.parar();
    this.confete.destruir();
    this.som.fechar();
    this.el.remove();
    this.aoFechar();
  }

  _alternarTela(querCheia) {
    if (querCheia === this.telaCheia) return;
    this.telaCheia = querCheia;
    api.janela_tela_cheia().catch(() => {});
  }

  _controle(acao) {
    if (acao === 'som') { this.som.alternar(); this._somIcone(); }
    if (acao === 'tela') this._alternarTela(!this.telaCheia);
    if (acao === 'sair') this.fechar();
  }

  _somIcone() {
    $('[data-p=som]', this.el).classList.toggle('desligado', !this.som.ativo);
  }

  _teclas(e) {
    if (document.querySelector('.modal-fundo') || e.ctrlKey || e.altKey || e.metaKey) return;
    const k = e.key.toLowerCase();
    if ([' ', 'enter', 'escape', 'f', 'm', 'f11', 'r'].includes(k)) { e.preventDefault(); e.stopPropagation(); }
    if (k === 'escape') this.fechar();
    else if (k === 'm') this._controle('som');
    else if (k === 'f' || k === 'f11') this._controle('tela');
    else if (k === ' ' || k === 'enter') this.avancar();
    else if (k === 'r') this.refazer();
  }

  /** No alto do palco: o prêmio que está valendo ou, sem prêmios cadastrados, o título. */
  _cabecalho() {
    const texto = this.premios[this.indice] ?? (this.o.titulo || 'Sorteio especial');
    render($('.palco-premio', this.el), html`<span></span>${texto}<span></span>`);
  }

  /** Ganhadores já revelados, no pé do palco. Ficam os mais recentes: a faixa não passa de um quinto da tela. */
  _chip(g, largura) {
    const chips = $('#palco-chips', this.el);
    chips.append(elemento(html`<div class="chip" data-ordem="${g.ordem}"><b>${g.ordem}º</b><span>${fmtNum(g.numero, largura)}</span>${g.nome}${g.premio ? html`<em>${g.premio}</em>` : ''}</div>`));
    while (chips.offsetHeight > innerHeight * 0.2 && chips.querySelectorAll('.chip:not(.mais)').length > 1) {
      chips.querySelector('.chip:not(.mais)').remove();
      this.escondidos++;
      let mais = chips.querySelector('.chip.mais');
      if (!mais) {
        mais = elemento(html`<div class="chip mais"></div>`);
        chips.prepend(mais);
      }
      mais.textContent = `+${this.escondidos} antes`;
    }
  }

  _dica(texto) { render($('#palco-dica', this.el), texto); }

  _fase(f) {
    this.el.classList.remove(`fase-${this.fase}`);
    this.fase = f;
    this.el.classList.add(`fase-${f}`);
  }

  avancar() {
    if (this.ocupado) return;
    if (this.fase === 'pronto' && this.disponiveis > 0) this.iniciar();
    else if (this.fase === 'revelacao') {
      if (this.indice < this.resultado.ganhadores.length - 1) this.proximo();
      else if (this.premios.length) this.fechar(); // os prêmios marcados já saíram
      else this.mostrarPronto();
    }
  }

  // ------------------------------------------------------------ fases
  mostrarPronto() {
    this._fase('pronto');
    this.ceu.intensidade = 0.25;
    render($('#palco-chips', this.el), '');
    this.escondidos = 0;
    const qtd = Math.min(this.o.quantidade, this.disponiveis);
    const premios = this.premios;
    const titulo = this.o.titulo || (premios.length === 1 ? premios[0] : 'Sorteio especial');
    if (!this.disponiveis) {
      render(this.centro, html`
        <div class="pronto">
          <div class="pronto-sobre">${this.o.lista.nome}</div>
          <h1 class="pronto-titulo">Todos já foram sorteados</h1>
          <p class="pronto-info">Não há mais ninguém disponível nesta lista.</p>
        </div>`);
      this._dica(html`<kbd>Esc</kbd> voltar ao app`);
      return;
    }
    render(this.centro, html`
      <div class="pronto">
        <div class="pronto-sobre">${this.frases.preparo}</div>
        <h1 class="pronto-titulo">${titulo}</h1>
        <p class="pronto-info"><b>${this.disponiveis.toLocaleString('pt-BR')}</b> ${this.disponiveis === 1 ? 'concorrente' : 'concorrentes'}
          · ${this.o.lista.nome}${qtd > 1 ? html` · <b>${qtd}</b> ganhadores` : ''}</p>
        ${premios.length > 1 ? html`
          <ol class="pronto-premios">${premios.slice(0, 6).map((x, i) => html`<li><i>${i + 1}º</i> ${x}</li>`)}
            ${premios.length > 6 ? html`<li>e mais ${premios.length - 6}</li>` : ''}</ol>` : ''}
        <button class="pronto-botao" id="comecar" aria-label="Começar o sorteio">${icone('play')}</button>
      </div>`);
    $('#comecar', this.el).addEventListener('click', () => this.avancar());
    this._dica(html`<kbd>Espaço</kbd> começar a contagem · <kbd>F</kbd> tela cheia · <kbd>Esc</kbd> sair`);
  }

  async iniciar() {
    this.ocupado = true;
    this.indice = 0;
    this.som.c; // destrava o áudio no gesto do usuário
    const qtd = Math.min(this.o.quantidade, this.disponiveis);
    const pedido = api.sortear({ lista_id: this.o.lista.id, titulo: this.o.titulo, quantidade: qtd, sem_repetir: this.o.sem_repetir, premios: this.premios });
    pedido.catch(() => {}); // tratado abaixo
    try {
      await this.contagem(this.o.segundos, true);
      this.resultado = await pedido;
    } catch (e) {
      this.ocupado = false;
      if (this.fechando) return;
      this.mostrarPronto();
      toast(e.message ?? String(e), { tipo: 'erro', duracao: 7000 });
      return;
    }
    if (this.o.sem_repetir) this.disponiveis -= this.resultado.ganhadores.length;
    await this._encenar(this.resultado.ganhadores[0]);
  }

  /** Roleta + revelação; ignora silenciosamente se o palco for fechado no meio. */
  async _encenar(g) {
    try {
      await this.roleta(g);
      this.revelar(g);
    } catch (e) {
      if (!this.fechando) throw e;
    } finally {
      this.ocupado = false;
    }
  }

  async proximo() {
    this.ocupado = true;
    this.indice++;
    try {
      await this.contagem(this.o.segundosProximos ?? 3, false);
    } catch {
      this.ocupado = false;
      return;
    }
    await this._encenar(this.resultado.ganhadores[this.indice]);
  }

  /**
   * Sorteia outra pessoa no lugar de quem está na tela (não pode levar). Só esta rodada muda;
   * o Python registra quem saiu antes de a animação começar.
   */
  async refazer() {
    if (this.ocupado || this.fase !== 'revelacao') return;
    this.ocupado = true;
    const g = this.resultado.ganhadores[this.indice];
    const varios = this.resultado.ganhadores.length > 1;
    const sim = await confirmar({
      titulo: 'Sortear de novo?',
      texto: `${g.nome} (nº ${fmtNum(g.numero, this.o.largura)}) sai deste sorteio e outra pessoa é sorteada no lugar${g.premio ? ` para ganhar: ${g.premio}` : ''}.${varios ? ' Os outros ganhadores não mudam.' : ''} A troca fica registrada no Histórico.`,
      rotulo: 'Sortear de novo',
    });
    if (!sim || this.fechando) { this.ocupado = false; return; }
    try {
      const novo = await api.sorteio_refazer({ sorteio_id: this.resultado.id, ordem: g.ordem, numero: g.numero });
      this.resultado = { ...novo, roleta: this.resultado.roleta.filter((p) => p.numero !== g.numero) };
      $(`#palco-chips [data-ordem="${g.ordem}"]`, this.el)?.remove();
      await this.contagem(varios ? this.o.segundosProximos ?? 3 : this.o.segundos, false, varios ? `Novo sorteio · ${g.ordem}º ganhador` : 'Novo sorteio');
    } catch (e) {
      this.ocupado = false;
      if (!this.fechando) toast(e.message ?? String(e), { tipo: 'erro', duracao: 7000 });
      return;
    }
    await this._encenar(this.resultado.ganhadores[this.indice]);
  }

  /** Contagem regressiva com anel, batidas de coração e clímax nos 3 últimos segundos. */
  async contagem(segundos, completa, sobre = '') {
    this._fase('contagem');
    this._cabecalho();
    this._dica(completa ? html`Sorteio em andamento… <kbd>Esc</kbd> interrompe a animação (o resultado fica registrado)` : html`${sobre || 'Próximo ganhador'}…`);
    const C = 2 * Math.PI * 46;
    const frases = this.frases.contagem;
    render(this.centro, html`
      <div class="contagem">
        ${completa ? '' : html`<div class="contagem-sobre">${sobre || `${this.indice + 1}º ganhador`}</div>`}
        <div class="anel">
          <svg viewBox="0 0 100 100" aria-hidden="true">
            <defs><linearGradient id="grad-anel" x1="0" y1="0" x2="1" y2="1">
              <stop offset="0" stop-color="var(--c-acento-claro)"/><stop offset="1" stop-color="var(--c-acento)"/></linearGradient></defs>
            <circle class="anel-fundo" cx="50" cy="50" r="46"/>
            <circle class="anel-progresso" cx="50" cy="50" r="46" stroke-dasharray="${C}" stroke-dashoffset="0"/>
            ${Array.from({ length: 60 }, (_, i) => html`<line class="anel-marca ${i % 5 ? '' : 'forte'}" x1="50" y1="1.5" x2="50" y2="${i % 5 ? 4 : 6}" transform="rotate(${i * 6} 50 50)"/>`)}
          </svg>
          <div class="contagem-num" id="contagem-num"></div>
        </div>
        <div class="contagem-frase" id="contagem-frase">${frases[0] ?? ''}</div>
      </div>`);
    const anel = $('.anel-progresso', this.el);
    const caixa = $('#contagem-num', this.el);
    const frase = $('#contagem-frase', this.el);
    const anelEl = $('.anel', this.el);
    anel.animate([{ strokeDashoffset: 0 }, { strokeDashoffset: C }], { duration: segundos * 1000, easing: 'linear', fill: 'forwards' });

    const inicio = performance.now();
    let subiu = false;
    for (let n = segundos; n >= 1; n--) {
      const climax = n <= 3;
      const prog = 1 - n / segundos;
      this.el.classList.toggle('climax', climax);
      this.ceu.intensidade = 0.3 + prog * 0.7;

      const antigo = caixa.firstElementChild;
      if (antigo) { antigo.classList.add('sai'); setTimeout(() => antigo.remove(), 600); }
      caixa.append(elemento(html`<span class="digito ${climax ? 'quente' : ''}">${n}</span>`));

      if (!climax && frases.length > 1) {
        const i = Math.min(frases.length - 2, Math.floor(prog * (frases.length - 1)));
        if (frase.textContent !== frases[i]) this._trocarFrase(frase, frases[i]);
      }
      if (climax && frase.textContent !== frases.at(-1)) this._trocarFrase(frase, frases.at(-1));

      this.som.tique(n, segundos, climax);
      this.som.coracao(climax ? 1.2 : 0.7);
      this.ceu.pulso(climax ? 1 : 0.45);
      anelEl.classList.remove('bate'); void anelEl.offsetWidth; anelEl.classList.add('bate');
      if (climax) { this.el.classList.remove('tremor'); void this.el.offsetWidth; this.el.classList.add('tremor'); }
      if (climax && !subiu) { subiu = true; this.som.subida(Math.min(3, segundos)); }
      if (climax) setTimeout(() => !this.fechando && this.som.coracao(0.9), 500);

      const alvo = inicio + (segundos - n + 1) * 1000;
      await espera(Math.max(0, alvo - performance.now()));
      if (this.fechando) throw new Error('Palco fechado');
    }
    this.el.classList.remove('climax', 'tremor');
    this._flash();
    this.som.impacto();
    this.ceu.pulso(1.5);
  }

  _trocarFrase(el, texto) {
    el.classList.remove('troca'); void el.offsetWidth;
    el.textContent = texto;
    el.classList.add('troca');
  }

  _flash(forte = false) {
    const f = $('.palco-flash', this.el);
    f.classList.remove('ativo', 'forte'); void f.offsetWidth;
    f.classList.add('ativo');
    if (forte) f.classList.add('forte');
  }

  /** Slot machine: cada dígito gira e trava em sequência, nomes passam embaixo. */
  async roleta(g) {
    this._fase('roleta');
    this.ceu.intensidade = 0.9;
    const largura = Math.max(this.o.largura, String(g.numero).length);
    const alvo = fmtNum(g.numero, largura).split('').map(Number);
    const amostra = nomesDaRoleta(this.resultado, this.indice, g);
    const duracoes = alvo.map((_, i) => 2100 + i * 750);
    const total = duracoes.at(-1);

    const faixas = alvo.map((d, i) => {
      const voltas = 24 + i * 9;
      const seq = Array.from({ length: voltas }, () => (Math.random() * 10) | 0);
      seq.push(d);
      return seq;
    });
    render(this.centro, html`
      <div class="roleta">
        <div class="roleta-sobre">${this.frases.roleta}${this.resultado.ganhadores.length > 1 ? ` · ${this.indice + 1}º ganhador` : ''}</div>
        <div class="slot" style="--celula:${ALTURA_CELULA}em">
          ${faixas.map((seq, i) => html`
            <div class="slot-col" data-col="${i}"><div class="slot-faixa">${seq.map((n) => html`<span>${n}</span>`)}</div></div>`)}
        </div>
        <div class="roleta-nome" id="roleta-nome">&nbsp;</div>
      </div>`);
    this._dica(html`Sorteando…`);
    this.som.rufar(total / 1000);

    const cols = [...this.centro.querySelectorAll('.slot-col')];
    const anims = cols.map((col, i) => {
      const faixa = col.firstElementChild;
      const passos = faixas[i].length - 1;
      return faixa.animate(
        [{ transform: 'translateY(0)' }, { transform: `translateY(calc(${-passos} * var(--celula)))` }],
        { duration: duracoes[i], easing: 'cubic-bezier(.12,.72,.24,1.02)', fill: 'forwards' },
      );
    });
    anims.forEach((a, i) => a.finished.then(() => {
      if (this.fechando) return;
      cols[i].classList.add('travou');
      this.som.trava();
      this.ceu.pulso(0.7);
    }));

    // nomes passando e cliques, desacelerando junto com o slot
    const nome = $('#roleta-nome', this.el);
    const t0 = performance.now();
    let k = 0;
    while (performance.now() - t0 < total - 120) {
      const prog = (performance.now() - t0) / total;
      nome.textContent = amostra[k++ % amostra.length].nome;
      this.som.giro(0.6 + prog * 0.6);
      await espera(45 + prog ** 2 * 260);
      if (this.fechando) throw new Error('Palco fechado');
    }
    await Promise.all(anims.map((a) => a.finished));
    nome.textContent = '';
    await espera(380);
  }

  revelar(g) {
    this._fase('revelacao');
    this._flash(true);
    this.som.fanfarra();
    this.ceu.intensidade = 0.6;
    this.ceu.festa();
    const W = innerWidth, H = innerHeight;
    this.confete.explosao({ x: 0, y: H * 0.85, angulo: -60, abertura: 40, qtd: 170, forca: 26 });
    this.confete.explosao({ x: W, y: H * 0.85, angulo: -120, abertura: 40, qtd: 170, forca: 26 });
    setTimeout(() => this.confete.explosao({ x: W / 2, y: H * 0.42, angulo: -90, abertura: 360, qtd: 140, forca: 16 }), 250);
    setTimeout(() => this.confete.chuva(4500), 700);

    const total = this.resultado.ganhadores.length;
    const largura = Math.max(this.o.largura, String(g.numero).length);
    const letras = [...g.nome].map((c, i) => (c === ' ' ? cru('<span class="espaco-letra"> </span>') : html`<span style="--i:${i}">${c}</span>`));
    render(this.centro, html`
      <div class="revela ${g.premio ? 'com-premio' : ''}">
        <div class="revela-rotulo">${total > 1 ? `${g.ordem}º ganhador · ` : ''}${this.frases.vitoria}</div>
        <div class="revela-medalha">
          <div class="revela-raios"></div>
          <div class="revela-disco"><span class="revela-num" style="--dig:${largura}">${fmtNum(g.numero, largura)}</span></div>
        </div>
        <h1 class="revela-nome ${g.nome.length > 26 ? 'longo' : ''}">${letras}</h1>
        <div class="revela-linha">
          ${g.detalhe ? html`<div class="revela-detalhe">${g.detalhe}</div>` : ''}
          ${g.premio ? html`<div class="revela-premio">${icone('presente')} ${g.premio}</div>` : ''}
        </div>
      </div>`);

    this._chip(g, largura);

    const resta = this.indice < total - 1;
    this._dica(resta
      ? html`<kbd>Espaço</kbd> revelar o ${this.indice + 2}º ganhador`
      : this.premios.length ? html`<kbd>Espaço</kbd> voltar ao app`
      : html`<kbd>Espaço</kbd> ${this.disponiveis > 0 ? 'novo sorteio' : 'encerrar'} · <kbd>Esc</kbd> voltar ao app`);
  }
}
