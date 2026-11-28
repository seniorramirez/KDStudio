// Resultados de un mes, anotados a mano, y la tabla de cifras que calcula la aplicación.
import { get, put, e } from '../api.js';
import { h, cambiar, boton, campo, selector, aviso, fallo, icono } from '../ui.js';

export const nombreMes = (m) => new Date(`${m}-15T12:00`).toLocaleDateString('es', { month: 'long', year: 'numeric' });
/** Los últimos meses, del actual hacia atrás, como opciones de un selector. */
export function mesesRecientes(conDatos = [], cuantos = 24) {
  const hoy = new Date();
  const lista = Array.from({ length: cuantos }, (_, i) => new Date(hoy.getFullYear(), hoy.getMonth() - i, 1).toLocaleDateString('sv').slice(0, 7));
  return [...new Set([...lista, ...conDatos])].sort().reverse().map((m) => [m, nombreMes(m) + (conDatos.includes(m) ? ' · con datos' : '')]);
}
export const mesAnterior = () => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth() - 1, 1).toLocaleDateString('sv').slice(0, 7); };

const formato = new Intl.NumberFormat('es', { maximumFractionDigits: 1, useGrouping: 'always' });
export const cifra = (v) => (v === null || v === undefined ? 'sin dato' : formato.format(v));
const conSigno = (v) => (v > 0 ? '+' : '') + cifra(v);

export function tablaCifras(r, { marcarObjetivo = true } = {}) {
  return h('div', { class: 'tabla-ancha' }, h('table', { class: 'cifras' },
    h('thead', null, h('tr', null, ['Indicador', r.nombre, r.nombre_anterior, 'Cambio'].map((t) => h('th', { scope: 'col' }, t)))),
    h('tbody', null, r.indicadores.map((x) => h('tr', { class: marcarObjetivo && x.objetivo ? 'objetivo' : '' },
      h('th', { scope: 'row' }, x.nombre, marcarObjetivo && x.objetivo ? h('span', { class: 'chip azul' }, 'objetivo') : null, x.nota ? h('small', null, x.nota) : null),
      h('td', null, cifra(x.valor)), h('td', null, cifra(x.anterior)),
      h('td', { class: x.cambio > 0 ? 'ok-texto' : x.cambio < 0 ? 'mal-texto' : '' }, x.cambio === null ? '—' : conSigno(x.cambio), x.cambio_pct === null ? null : h('small', null, `${conSigno(x.cambio_pct)} %`)))))));
}

// Lo escrito y no guardado sobrevive a cambiar de pestaña o de pantalla (no a cerrar la página, que avisa).
const borradores = new Map();
addEventListener('beforeunload', (ev) => { if (borradores.size) ev.preventDefault(); });

/** «1.200» o «1 200» son mil doscientos: se quitan los separadores de millares antes de enviar. */
const limpiar = (t) => (/^\s*\d{1,3}([.,\s]\d{3})+\s*$/.test(t) ? t.replace(/\D/g, '') : t.trim());

export function panelResultados(cid) {
  const url = `/api/clientes/${e(cid)}/metricas`;
  let mes = mesAnterior(), D = null, turno = 0;
  const cabeza = h('div', { class: 'fila' }), formulario = h('div', { class: 'col' }), calculado = h('section', { class: 'col' });
  const el = h('div', { class: 'col' }, cabeza,
    h('p', { class: 'mute peq' }, 'Copia las cifras desde Instagram o Meta Business Suite. Deja vacío lo que no sepas: no cuenta como cero.'), formulario, calculado);

  function pintar() {
    const clave = `${cid}/${mes}`;
    const texto = (o) => Object.fromEntries(Object.entries(o || {}).map(([k, v]) => [k, String(v)]));
    const valores = borradores.get(clave) || { cuenta: texto(D.datos.cuenta), nota: D.datos.nota,
      publicaciones: Object.fromEntries(D.publicaciones.filter((p) => p.origen === 'calendario').map((p) => [p.id, texto(p.datos)])),
      otras: D.datos.otras.map((x) => ({ ...x, datos: texto(x.datos) })) };
    const estado = h('span', { class: 'mute peq', role: 'status' }, borradores.has(clave) ? 'Cambios sin guardar' : '');
    const tocado = () => { borradores.set(clave, valores); estado.textContent = 'Cambios sin guardar'; bGuardar.disabled = bDescartar.disabled = false; };
    const casillas = (campos, destino) => h('div', { class: 'casillas' }, campos.map((c) => {
      const x = h('input', { type: 'text', inputMode: 'numeric', value: destino[c.id] ?? '', placeholder: '—', oninput: () => { destino[c.id] = x.value; tocado(); } });
      return campo(c.nombre, x);
    }));
    const numeros = (o) => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, limpiar(v)]));
    const bGuardar = boton('Guardar resultados', async () => {
      D = await put(`${url}/${mes}`, { cuenta: numeros(valores.cuenta), nota: valores.nota,
        publicaciones: Object.fromEntries(Object.entries(valores.publicaciones).map(([k, v]) => [k, numeros(v)])),
        otras: valores.otras.map((x) => ({ ...x, datos: numeros(x.datos) })) });
      borradores.delete(clave); aviso('Resultados guardados'); pintar();
    }, { class: 'pri' });
    const bDescartar = boton('Descartar cambios', async () => { borradores.delete(clave); pintar(); }, { class: 'plano' });
    bGuardar.disabled = bDescartar.disabled = !borradores.has(clave);

    const delCalendario = D.publicaciones.filter((p) => p.origen === 'calendario').map((p) => h('div', { class: 'item col' },
      h('div', { class: 'fila' }, h('b', null, p.titulo), h('span', { class: 'chip' }, 'carrusel'), h('span', { class: 'mute peq' }, p.fecha),
        p.enlace ? h('a', { class: 'peq', href: p.enlace, target: '_blank', rel: 'noopener noreferrer' }, 'Ver en Instagram') : null),
      casillas(D.campos.publicacion, (valores.publicaciones[p.id] ||= {}))));
    const otras = valores.otras.map((x, i) => {
      const entrada = (k, props) => { const c = h('input', { ...props, value: x[k] || '', oninput: () => { x[k] = c.value; tocado(); } }); return c; };
      const tipo = selector(D.campos.tipos.map((t) => [t.id, t.nombre]), x.tipo, { onchange: () => { x.tipo = tipo.value; tocado(); } });
      return h('div', { class: 'item col' },
        h('div', { class: 'dos' }, campo('Nombre', entrada('titulo', { type: 'text', maxLength: 120 })), campo('Tipo', tipo),
          campo('Fecha', entrada('fecha', { type: 'date' })), campo('Enlace (opcional)', entrada('enlace', { type: 'text', placeholder: 'https://www.instagram.com/…' }))),
        casillas(D.campos.publicacion, x.datos),
        h('div', { class: 'fila' }, boton('Quitar publicación', () => { valores.otras.splice(i, 1); tocado(); pintar(); }, { class: 'mini peligro' })));
    });
    const nota = h('textarea', { rows: 3, value: valores.nota, placeholder: 'Ej.: «hubo promoción», «dos semanas sin publicar». Claude la lee al redactar el informe.', oninput: () => { valores.nota = nota.value; tocado(); } });
    const anadir = boton('Añadir publicación', () => {
      const hoy = new Date().toLocaleDateString('sv');
      valores.otras.push({ id: '', titulo: '', tipo: 'reel', fecha: hoy.startsWith(mes) ? hoy : `${mes}-01`, enlace: '', datos: {} });
      tocado(); pintar();
    });
    anadir.prepend(icono('mas'));

    cambiar(formulario,
      h('h2', null, 'La cuenta en el mes'), casillas(D.campos.cuenta, valores.cuenta),
      h('h2', null, 'Publicaciones'),
      delCalendario, otras,
      !delCalendario.length && !otras.length ? h('div', { class: 'vacio' }, 'Ninguna. Aquí salen las del calendario marcadas como publicadas; añade a mano los reels u otras.') : null,
      D.resumen.sin_confirmar ? h('div', { class: 'alerta' }, `Hay ${D.resumen.sin_confirmar} publicación(es) del calendario en este mes sin marcar como publicadas. `, h('a', { href: `#/cliente/${cid}/calendario` }, 'Ver calendario')) : null,
      h('div', { class: 'fila' }, anadir),
      campo('Nota del mes (opcional)', nota),
      h('div', { class: 'barra-guardar' }, estado, h('span', { class: 'esp' }), bDescartar, bGuardar));
    cambiar(calculado, D.resumen.hay_datos ? [h('h2', null, 'Cifras calculadas'), tablaCifras(D.resumen),
      h('p', { class: 'mute peq' }, 'Salen de lo guardado. Con ellas se redacta el informe del mes.')] : null);
  }

  async function cargar() {
    const mio = ++turno;
    try {
      const d = await get(`${url}?mes=${mes}`);
      if (mio !== turno) return;
      D = d;
      const elegir = selector(mesesRecientes(D.con_datos), mes, { 'aria-label': 'Mes', onchange: () => { mes = elegir.value; cargar(); } });
      cambiar(cabeza, h('b', null, 'Mes'), elegir);
      pintar();
    } catch (err) { fallo(err); }
  }
  return { el, cargar };
}
