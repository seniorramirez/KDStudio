// Comunicación con la aplicación local. Todo cambio lleva la cabecera que el servidor exige.
async function pedir(metodo, url, cuerpo) {
  const op = { method: metodo, headers: {} };
  if (metodo !== 'GET') { op.headers['X-Editor'] = '1'; op.headers['Content-Type'] = 'application/json'; op.body = JSON.stringify(cuerpo ?? {}); }
  let r;
  try { r = await fetch(url, op); } catch (e) { throw new Error('No hay conexión con la aplicación. ¿Sigue abierta?'); }
  const d = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(d.error || `Error ${r.status}`);
  return d;
}

export const get = (u) => pedir('GET', u);
export const post = (u, c) => pedir('POST', u, c);
export const put = (u, c) => pedir('PUT', u, c);
export const patch = (u, c) => pedir('PATCH', u, c);
export const borrar = (u) => pedir('DELETE', u);
export const q = (o) => new URLSearchParams(o).toString();
export const e = encodeURIComponent;

export function subir(url, archivo, alAvanzar) {
  return new Promise((ok, mal) => {
    const x = new XMLHttpRequest();
    x.open('PUT', url);
    x.setRequestHeader('X-Editor', '1');
    x.upload.onprogress = (ev) => { if (ev.lengthComputable && alAvanzar) alAvanzar(ev.loaded / ev.total); };
    x.onload = () => {
      let d = {}; try { d = JSON.parse(x.responseText); } catch { /* sin cuerpo */ }
      x.status < 300 ? ok(d) : mal(new Error(d.error || `Error ${x.status}`));
    };
    x.onerror = () => mal(new Error('La subida se interrumpió'));
    x.send(archivo);
  });
}
