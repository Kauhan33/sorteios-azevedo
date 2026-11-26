import { api } from '../nucleo/api.js';
import { fmtData, html, on, plural, render } from '../nucleo/dom.js';
import { definir } from '../nucleo/estado.js';
import { icone } from '../nucleo/icones.js';

function saudacao() {
  const h = new Date().getHours();
  return h < 12 ? 'Bom dia' : h < 18 ? 'Boa tarde' : 'Boa noite';
}

export async function montar(el, { ir }) {
  const [resumo, listas, hist] = await Promise.all([api.resumo(), api.listas(), api.historico()]);
  definir({ resumo });
  const mes = new Date().toLocaleDateString('pt-BR', { month: 'long' });

  const stats = [
    { n: resumo.listas, r: 'Listas', i: 'listas' },
    { n: resumo.participantes, r: 'Participantes', i: 'pessoas' },
    { n: resumo.sorteios, r: 'Sorteios feitos', i: 'trofeu' },
    { n: resumo.premiados, r: 'Premiados', i: 'presente' },
  ];

  render(el, html`
    <section class="tela inicio">
      <div class="heroi">
        <div class="heroi-texto">
          <div class="sobretitulo ouro">${saudacao()}, equipe Azevedo · ${mes}</div>
          <h1>Pronto para o próximo<br><em>grande momento?</em></h1>
          <p>Monte a lista, escolha o prêmio e leve todo mundo para o palco: contagem regressiva, roleta e a revelação do ganhador.</p>
          <div class="acoes">
            <button class="btn btn-ouro btn-grande" data-ir="sorteio">${icone('play')} Sortear agora</button>
            <button class="btn btn-grande btn-vidro" data-ir="listas">${icone('mais')} Nova lista</button>
          </div>
        </div>
        <div class="heroi-medalha" aria-hidden="true">
          <div class="raios"></div>
          <div class="medalha"><img src="assets/simbolo-branco.png" alt=""></div>
          ${Array.from({ length: 14 }, (_, i) => html`<i class="brilho" style="--i:${i}"></i>`)}
        </div>
      </div>

      <div class="estatisticas">
        ${stats.map((s, k) => html`
          <div class="cartao estatistica" style="--k:${k}">
            <div class="estat-ic">${icone(s.i)}</div>
            <div><b>${s.n.toLocaleString('pt-BR')}</b><span>${s.r}</span></div>
          </div>`)}
      </div>

      <div class="duas-colunas">
        <div class="cartao">
          <div class="cartao-cab"><h3>Últimos ganhadores</h3><button class="btn btn-fantasma" data-ir="historico">Ver histórico ${icone('seta')}</button></div>
          ${hist.length ? html`
            <ul class="feed">
              ${hist.slice(0, 6).flatMap((s) => s.ganhadores.map((g) => html`
                <li>
                  <span class="feed-num">${g.numero}</span>
                  <div><b>${g.nome}</b><small>${s.titulo || 'Sorteio'} · ${s.lista_nome}</small></div>
                  <time>${fmtData(s.realizado_em)}</time>
                </li>`)).slice(0, 6)}
            </ul>` : html`
            <div class="vazio"><div class="vazio-ic">${icone('trofeu')}</div><h3>Nenhum sorteio ainda</h3><p>Os ganhadores aparecem aqui assim que o primeiro sorteio acontecer.</p></div>`}
        </div>
        <div class="cartao">
          <div class="cartao-cab"><h3>Listas recentes</h3><button class="btn btn-fantasma" data-ir="listas">Gerenciar ${icone('seta')}</button></div>
          ${listas.length ? html`
            <ul class="feed">
              ${listas.slice(0, 6).map((l) => html`
                <li class="clicavel" data-lista="${l.id}">
                  <span class="feed-ic">${icone('listas')}</span>
                  <div><b>${l.nome}</b><small>${plural(l.total, 'participante', 'participantes')}${l.ganhadores ? ` · ${plural(l.ganhadores, 'já sorteado', 'já sorteados')}` : ''}</small></div>
                  ${icone('seta')}
                </li>`)}
            </ul>` : html`
            <div class="vazio"><div class="vazio-ic">${icone('listas')}</div><h3>Crie sua primeira lista</h3><p>Digite ou cole os nomes, ou importe de uma planilha do Excel.</p>
              <button class="btn btn-primario" data-ir="listas">${icone('mais')} Criar lista</button></div>`}
        </div>
      </div>
    </section>`);

  const off = [
    on(el, 'click', '[data-ir]', (_, b) => ir(b.dataset.ir)),
    on(el, 'click', '[data-lista]', (_, b) => { definir({ listaSelecionada: +b.dataset.lista }); ir('listas'); }),
  ];
  return () => off.forEach((f) => f());
}
