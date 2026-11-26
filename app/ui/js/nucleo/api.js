// Cliente da ponte Python. Aguarda o pywebview e transforma {ok:false} em exceção.

export class ErroApi extends Error {}

const pronto = new Promise((resolve) => {
  if (window.pywebview?.api) return resolve();
  window.addEventListener('pywebviewready', () => resolve(), { once: true });
});

/** Chama um método da API Python. Lança ErroApi com a mensagem pronta para o usuário. */
export async function chamar(metodo, ...args) {
  await pronto;
  const fn = window.pywebview.api[metodo];
  if (!fn) throw new ErroApi(`Função "${metodo}" indisponível.`);
  const r = await fn(...args);
  if (!r?.ok) throw new ErroApi(r?.erro ?? 'Falha de comunicação com o app.');
  return r.dados;
}

/** Proxy açucarado: api.lista_criar({...}) === chamar('lista_criar', {...}) */
export const api = new Proxy({}, { get: (_, nome) => (...args) => chamar(nome, ...args) });
