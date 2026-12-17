import { api } from '../nucleo/api.js';
import { html, on, plural, render } from '../nucleo/dom.js';
import { icone } from '../nucleo/icones.js';
import { erro, modal, toast } from '../nucleo/ui.js';

export async function montar(el) {
  const hist = await api.historico();

  render(el, html`
    <section class="tela">
      <div class="cabecalho">
        <div>
          <div class="sobretitulo">Transparência</div>
          <h1 class="titulo">Histórico de sorteios</h1>
          <p class="subtitulo">Todo sorteio fica registrado com uma semente criptográfica: dá para provar que o resultado não foi alterado.</p>
        </div>
        <div class="acoes"><button class="btn btn-secundario" data-acao="exportar" ${hist.length ? '' : 'disabled'}>${icone('exportar')} Exportar para Excel</button></div>
      </div>
      ${hist.length ? html`
        <div class="linha-tempo">
          ${hist.map((s) => html`
            <article class="cartao evento">
              <div class="evento-data"><b>${new Date(s.realizado_em).toLocaleDateString('pt-BR')}</b><small>${new Date(s.realizado_em).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}</small></div>
              <div class="evento-corpo">
                <div class="linha">
                  <h3>${s.titulo || 'Sorteio'}</h3>
                  <span class="selo">${s.lista_nome}${s.lista_id ? '' : ' (excluída)'}</span>
                  <span class="selo">${plural(s.total_elegiveis, 'concorrente', 'concorrentes')}</span>
                </div>
                <ol class="ganhadores">
                  ${s.ganhadores.map((g) => html`
                    <li><span class="g-ordem">${g.ordem}º</span><span class="g-num">${g.numero}</span><b>${g.nome}</b>${g.detalhe ? html`<small>${g.detalhe}</small>` : ''}${g.premio && g.premio !== s.titulo ? html`<em class="g-premio">${g.premio}</em>` : ''}</li>`)}
                </ol>
                ${s.anulados.length ? html`
                  <ul class="anulados">${s.anulados.map((a) => html`
                    <li>${icone('atualizar')} <span><s>${a.nome}</s> (nº ${a.numero})${s.ganhadores.length > 1 ? ` era o ${a.ordem}º ganhador` : ''}: não levou, sorteado de novo às ${new Date(a.anulado_em).toLocaleTimeString('pt-BR', { hour: '2-digit', minute: '2-digit' })}.</span></li>`)}</ul>` : ''}
              </div>
              <div class="evento-acoes">
                <button class="btn btn-secundario" data-comprovante="${s.id}" title="PDF com os ganhadores, para enviar aos participantes">${icone('pdf')} Comprovante</button>
                <button class="btn btn-fantasma" data-verificar="${s.id}" title="Refazer o cálculo e conferir">${icone('escudo')} Verificar</button>
              </div>
            </article>`)}
        </div>` : html`
        <div class="cartao"><div class="vazio"><div class="vazio-ic">${icone('historico')}</div><h3>Nada por aqui ainda</h3><p>Assim que o primeiro sorteio acontecer, ele aparece nesta linha do tempo.</p></div></div>`}
    </section>`);

  async function verificar(id) {
    const v = await api.sorteio_verificar(id);
    const s = v.sorteio;
    modal({
      titulo: v.valido ? 'Sorteio íntegro' : 'Atenção: divergência encontrada',
      texto: v.valido
        ? 'Refiz o sorteio com a semente e a lista gravadas: o resultado é exatamente o mesmo.'
        : 'O cálculo refeito não bate com o registro. Guarde este aviso e procure o TI.',
      largo: true,
      corpo: html`
        <div class="verificacao ${v.valido ? 'ok' : 'falha'}">
          ${icone(v.valido ? 'escudo' : 'info')}
          <div>
            <div class="linha"><span class="selo ${v.impressao_ok ? 'ok' : ''}">Lista de ${v.total_elegiveis} concorrentes ${v.impressao_ok ? 'confere' : 'NÃO confere'}</span>
            <span class="selo ${v.resultado_ok ? 'ok' : ''}">Ganhadores ${v.resultado_ok ? 'conferem' : 'NÃO conferem'}</span></div>
          </div>
        </div>
        <label class="campo"><span>Semente (gerada pelo gerador criptográfico do Windows)</span><div class="mono caixa-mono">${s.semente}</div></label>
        <label class="campo"><span>Impressão digital SHA-256 da lista de concorrentes</span><div class="mono caixa-mono">${s.impressao}</div></label>
        ${s.anulados.map((a) => html`
          <label class="campo"><span>Semente do novo sorteio no lugar do nº ${a.numero}</span><div class="mono caixa-mono">${a.semente}</div></label>`)}
        <small class="mudo">Método: Fisher-Yates com índices HMAC-SHA256(semente, posição) e amostragem por rejeição. Detalhes em LEIA-ME.md.</small>`,
      botoes: [{ rotulo: 'Fechar', classe: 'btn-primario', valor: true }],
    });
  }

  async function comprovante(id) {
    const s = hist.find((x) => x.id === id);
    const r = await modal({
      titulo: 'Comprovante do resultado',
      texto: `PDF com a marca da Azevedo: prêmio, ${s.ganhadores.length > 1 ? 'ganhadores' : 'quem ganhou'}, data e os dados para conferir o sorteio.`,
      corpo: html`
        <label class="alternador"><input type="checkbox" name="concorrentes">
          <div><b>Incluir a lista de quem concorreu</b><small>${plural(s.total_elegiveis, 'nome', 'nomes')} com os números, em ordem alfabética.</small></div></label>`,
      botoes: [{ rotulo: 'Cancelar', classe: 'btn-fantasma' }, { rotulo: 'Gerar PDF', classe: 'btn-primario', enviar: true, icone: 'pdf' }],
      aoEnviar: async (d) => (await api.sorteio_comprovante({ sorteio_id: id, incluir_concorrentes: 'concorrentes' in d })) ?? {},
    });
    if (r?.caminho) toast(`PDF gerado: ${r.nome}`, { duracao: 10000, acao: { rotulo: 'Abrir', fn: () => api.abrir_arquivo(r.caminho).catch(erro) } });
  }

  const off = [
    on(el, 'click', '[data-comprovante]', (_, b) => comprovante(+b.dataset.comprovante).catch(erro)),
    on(el, 'click', '[data-verificar]', (_, b) => verificar(+b.dataset.verificar).catch(erro)),
    on(el, 'click', '[data-acao=exportar]', async () => {
      try {
        const r = await api.historico_exportar();
        if (r) toast(`Exportado: ${r.nome}`, { acao: { rotulo: 'Abrir', fn: () => api.abrir_arquivo(r.caminho).catch(erro) } });
      } catch (e) { erro(e); }
    }),
  ];
  return () => off.forEach((f) => f());
}
