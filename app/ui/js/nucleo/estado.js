// Estado global mínimo com assinaturas (padrão observer).

const assinantes = new Set();

export const estado = {
  app: 'Sorteios Azevedo',
  versao: '',
  tema: null,
  temas: [],
  ajustes: { tema_ativo: 'azevedo', temas_por_mes: {}, contagem_segundos: 10, som: true },
  resumo: { listas: 0, participantes: 0, sorteios: 0, premiados: 0 },
  listaSelecionada: null,
};

export function definir(parcial) {
  Object.assign(estado, parcial);
  assinantes.forEach((fn) => fn(estado, parcial));
}

export function assinar(fn) {
  assinantes.add(fn);
  return () => assinantes.delete(fn);
}
