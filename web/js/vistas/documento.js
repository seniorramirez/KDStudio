// Una propuesta o un informe: editar, pedir cambios, aprobar y la vista para imprimir o guardar como PDF.
import { get, post, put, e } from '../api.js';
import { h, cambiar, boton, campo, selector, aviso, confirmar, dialogo, migas, fallo, icono, bloque } from '../ui.js';
import { grupoTrabajos, sinTerminar } from './trabajos-cliente.js';
import { ESTADOS_DOCUMENTO } from './crecimiento.js';
import { tablaCifras, cifra } from './resultados.js';

const NOMBRES = { propuesta: ['Propuestas', 'propuestas'], informe: ['Informes', 'informes'] };
// Lo escrito y no guardado sobrevive a mirar el documento y volver (no a cerrar la página, que avisa).
const borradores = new Map();
addEventListener('beforeunload', (ev) => { if (borradores.size) ev.preventDefault(); });

export async function vista(el, [cid, tipo, did, modo, n]) {
  const base = `/api/clientes/${e(cid)}`;
  const url = `${base}/documentos/${e(tipo)}/${e(did)}`;
  let D = await get(url);
  const [plural, apartado] = NOMBRES[tipo];
  const lista = `#/cliente/${cid}/crecimiento/${apartado}`;
  migas(['Clientes', '#/'], [D.cliente.nombre, lista], [D.contenido.titulo || plural]);
  if (modo === 'ver') return imprimible(el, D, cid, n);
  return editor(el, D, { cid, tipo, did, base, url, lista, plural });
}

// ================================================================ edición
function editor(el, inicial, { cid, tipo, did, base, url, lista, plural }) {
  let D = inicial, parado = false, bloqueado = false;
  const clave = `${cid}/${tipo}/${did}`;
  const guardado = borradores.get(clave);
  if (guardado && guardado.rev !== D.rev) { borradores.delete(clave); aviso('El documento cambió en otro sitio: se descartó lo que tenías sin guardar', 'amar'); }
  let d = structuredClone(borradores.get(clave)?.contenido || D.contenido);

  const estado = h('span', { class: 'mute peq', role: 'status' });
  const chips = h('span', { class: 'fila' });
  const revision = h('div', { class: 'col' });
  const formulario = h('div', { class: 'bloques' });
  const versiones = h('div', { class: 'col' });
  const titulo = h('h1');
  const bGuardar = boton('Guardar', () => guardar().then(() => aviso('Guardado')), { class: 'pri' });
  const bDescartar = boton('Descartar cambios', async () => { borradores.delete(clave); d = structuredClone(D.contenido); pintar(); }, { class: 'plano' });

  function tocado() {
    borradores.set(clave, { rev: D.rev, contenido: d });
    estado.textContent = 'Cambios sin guardar'; bGuardar.disabled = bDescartar.disabled = bloqueado;
  }
  async function guardar() {
    D = await put(url, { rev: D.rev, contenido: d });
    borradores.delete(clave); d = structuredClone(D.contenido); pintar();
  }
  const ahora = async () => { if (borradores.has(clave)) await guardar(); };

  // ---------------------------------------------------------------- campos
  const lineas = (t) => t.split('\n');
  function control(c) {
    if (c.tipo === 'tabla') return tabla(c);
    if (c.tipo === 'fecha') { const x = h('input', { type: 'date', value: d[c.id], oninput: () => { d[c.id] = x.value; tocado(); } }); return x; }
    const largo = c.tipo === 'texto' || c.tipo === 'lista';
    const x = largo ? h('textarea', { rows: c.tipo === 'texto' ? 6 : 4 }) : h('input', { type: 'text', maxLength: 400 });
    x.value = c.tipo === 'lista' ? d[c.id].join('\n') : d[c.id];
    x.setAttribute('aria-label', c.titulo);
    x.addEventListener('input', () => { d[c.id] = c.tipo === 'lista' ? lineas(x.value) : x.value; tocado(); });
    return x;
  }

  function tabla(c) {
    const zona = h('div', { class: 'col tabla-editable' });
    const columnas = c.columnas.map((k) => (k.tipo === 'numero' ? '76px' : k.tipo === 'opcion' ? '132px' : 'minmax(0, 1fr)')).join(' ') + ' 62px';
    const renglon = (hijos, clase = '') => { const r = h('div', { class: 'fila-tabla ' + clase }, hijos); r.style.gridTemplateColumns = columnas; return r; };
    function repintar() {
      cambiar(zona,
        d[c.id].length ? renglon(c.columnas.map((k) => h('span', null, k.nombre)), 'cabeza') : null,
        d[c.id].map((fila, i) => renglon([
          c.columnas.map((k) => {
            const poner = (v) => { fila[k.id] = v; tocado(); };
            const nombrada = (x) => h('label', { class: 'dato' }, h('span', null, k.nombre), x);   // el nombre solo se ve en pantallas estrechas
            if (k.tipo === 'opcion') { const s = selector([['', '—'], ...k.opciones.map((o) => [o.id, o.nombre])], fila[k.id] || '', { 'aria-label': k.nombre, onchange: () => poner(s.value) }); return nombrada(s); }
            const x = k.tipo === 'numero' ? h('input', { type: 'number', min: 1, max: 99 }) : h('textarea', { rows: 2 });
            x.value = fila[k.id] ?? ''; x.placeholder = k.nombre; x.setAttribute('aria-label', k.nombre);
            x.addEventListener('input', () => poner(x.value));
            return nombrada(x);
          }),
          h('button', { type: 'button', class: 'mini plano', title: 'Quitar fila', onclick: () => { d[c.id].splice(i, 1); tocado(); repintar(); } }, 'Quitar'),
        ])),
        h('div', { class: 'fila' }, boton('Añadir fila', () => {
          const anterior = d[c.id].at(-1);
          d[c.id].push(Object.fromEntries(c.columnas.map((k) => [k.id, k.tipo === 'numero' ? anterior?.[k.id] ?? 1 : ''])));
          tocado(); repintar(); [...zona.querySelectorAll('.fila-tabla')].at(-1)?.querySelector('textarea')?.focus();
        }, { class: 'mini' })));
    }
    repintar();
    return zona;
  }

  function muestras() {
    const elegidas = new Set(d.muestras);
    if (!D.carruseles.length) return h('div', { class: 'vacio' }, 'No hay carruseles con imágenes generadas. ', h('a', { href: `#/cliente/${cid}/carruseles` }, 'Crear uno'));
    const casillas = D.carruseles.map((k) => h('label', { class: 'opcion' }, h('input', { type: 'checkbox', checked: elegidas.has(k.id), onchange: (ev) => {
      if (ev.target.checked && elegidas.size >= 2) { ev.target.checked = false; return aviso('Como mucho 2 muestras', 'amar'); }
      if (ev.target.checked) elegidas.add(k.id); else elegidas.delete(k.id);
      d.muestras = [...elegidas]; tocado();
    } }), h('span', null, k.titulo)));
    return h('div', { class: 'col' }, casillas);
  }

  function pintaFormulario() {
    const secciones = D.campos.map((c) => bloque(c.titulo, c.ayuda, control(c)));
    if (tipo === 'propuesta') {
      // las muestras van junto al calendario, antes de lo que escribe la persona al final
      const i = D.campos.findIndex((c) => c.id === 'calendario');
      secciones.splice(i + 1, 0, bloque('Carruseles de muestra', 'Hasta 2, con los colores y letras del cliente.', muestras()));
    } else {
      const r = D.cifras;
      const i = D.campos.findIndex((c) => c.id === 'lectura');
      secciones.splice(i + 1, 0, bloque('Cifras del mes', 'Las calcula la aplicación; al aprobar quedan fijas en esa versión.',
        r.hay_datos ? tablaCifras(r) : h('div', { class: 'vacio' }, 'Sin resultados anotados.'),
        h('div', { class: 'fila' }, h('a', { class: 'boton mini', href: `#/cliente/${cid}/crecimiento/resultados` }, 'Anotar resultados'))));
    }
    cambiar(formulario, secciones);
  }

  // ---------------------------------------------------------------- revisión, aprobación y versiones
  function pintaRevision() {
    const r = D.revision;
    cambiar(revision,
      r.errores.map((t) => h('div', { class: 'alerta mal' }, t)),
      r.avisos.map((t) => h('div', { class: 'alerta' }, t)),
      r.verificar.length ? h('div', { class: 'alerta verificar' }, h('b', null, `Cifras que no salen de los datos (${r.verificar.length}). Compruébalas o quítalas:`),
        h('ul', { class: 'sangrada' }, r.verificar.map((x) => h('li', null, h('b', null, x.cifra), ` en «${x.apartado}»: ${x.texto}`)))) : null);
  }

  async function aprobar() {
    await ahora();
    const r = D.revision;
    if (r.errores.length) return aviso(r.errores.join('\n'), 'mal');
    const casillas = [];
    const casilla = (texto) => {
      const c = h('input', { type: 'checkbox', onchange: () => (si.disabled = !casillas.every((x) => x.checked)) });
      casillas.push(c);
      return h('label', { class: 'opcion' }, c, h('span', null, texto));
    };
    const cifras = r.verificar.map((x) => casilla([`He comprobado `, h('b', null, x.cifra), ` en «${x.apartado}»: ${x.texto}`]));
    const general = casilla('Leí el documento entero: los datos son ciertos y no hay promesas ni resultados inventados.');
    const si = boton('Aprobar', async () => {
      D = await post(`${url}/aprobar`, { revisado: true, confirmadas: r.verificar.map((x) => x.clave), rev: D.rev });
      cerrar(); aviso(`Versión ${D.versiones.length} aprobada`); pintar();
    }, { class: 'pri', disabled: true });
    const cerrar = dialogo('Aprobar el documento', h('div', { class: 'col' },
      r.avisos.map((t) => h('div', { class: 'alerta' }, t)), cifras.length ? h('h3', null, 'Cifras por comprobar') : null, cifras, general, h('div', { class: 'fila' }, si)));
  }

  function pintaVersiones() {
    const ultima = D.versiones.at(-1)?.n;
    cambiar(versiones, h('h2', null, 'Versiones aprobadas'),
      D.versiones.length ? h('div', { class: 'listado' }, D.versiones.slice().reverse().map((v) => h('div', { class: 'renglon' },
        h('div', { class: 'principal' }, h('b', null, `Versión ${v.n}`), h('span', { class: 'mute peq' }, `Aprobada el ${v.fecha.slice(0, 16)}`)),
        D.enviada?.version === v.n ? h('span', { class: 'chip ok' }, `enviada el ${D.enviada.fecha.slice(0, 10)}`) : null,
        h('a', { class: 'boton mini', href: `#/documento/${cid}/${tipo}/${did}/ver/${v.n}` }, 'Ver y guardar como PDF'),
        v.n === ultima && D.enviada?.version !== v.n ? boton('Marcar como enviada', async () => {
          if (!(await confirmar('Marcar como enviada', 'Solo lo apunta en el seguimiento del cliente: la aplicación no envía nada.', 'Marcar'))) return;
          D = await post(`${url}/enviada`, {}); aviso('Apuntado'); pintar();
        }, { class: 'mini plano' }) : null)))
        : h('div', { class: 'vacio' }, 'Ninguna todavía. Al aprobar se guarda una copia que ya no cambia.'),
      h('div', { class: 'fila' }, boton('Archivar documento', async () => {
        if (!(await confirmar('Archivar documento', 'Deja de aparecer. Se aparta a _editor/papelera; no se borra.', 'Archivar'))) return;
        borradores.delete(clave); await post(`${url}/archivar`, {}); location.hash = lista;
      }, { class: 'mini peligro' })));
  }

  // ---------------------------------------------------------------- Claude
  const trabajos = grupoTrabajos(cid, (j) => j.tipo === tipo && (j.documento === did || j.objetivo === `documento:${cid}:${did}`), () => revisarTrabajos().catch(fallo), { soloVigente: true });
  const fPedido = h('textarea', { rows: 3, maxLength: 8000, 'aria-label': 'Pedido a Claude', placeholder: 'Ej.: «hazlo más corto», «explica el calendario con palabras sencillas»' });
  const bPedir = boton('Pedir a Claude', async () => {
    if (tipo === 'propuesta' && !fPedido.value.trim()) return aviso('Escribe qué quieres', 'amar');
    await ahora();                                   // Claude parte de lo que ves
    await post('/api/trabajos', { tipo, cliente: cid, documento: did, ...(tipo === 'informe' ? { mes: did } : {}), pedido: fPedido.value });
    fPedido.value = ''; await revisarTrabajos();
  });
  const bVolver = boton('Deshacer el último cambio de Claude', async () => {
    if (!(await confirmar('Deshacer el cambio de Claude', 'El borrador vuelve a como estaba antes. Lo que hayas editado después se pierde. Las versiones aprobadas no cambian.', 'Deshacer'))) return;
    borradores.delete(clave); D = await post(`${url}/volver`, {}); d = structuredClone(D.contenido); pintar();
  });
  const enMarcha = h('div', { class: 'alerta', hidden: true }, 'Claude está trabajando en este documento: la edición queda en pausa hasta que termine.');

  async function revisarTrabajos() {
    const lista_ = await trabajos.cargar();
    if (parado) return;
    const antes = bloqueado;
    bloqueado = lista_.some(sinTerminar);
    enMarcha.hidden = !bloqueado;
    formulario.inert = bloqueado;
    bPedir.disabled = fPedido.disabled = bAprobar.disabled = bloqueado;
    bGuardar.disabled = bDescartar.disabled = bloqueado || !borradores.has(clave);
    if (antes && !bloqueado) {                      // terminó: se trae lo nuevo
      const nuevo = await get(url);
      if (parado) return;
      if (nuevo.rev !== D.rev) { D = nuevo; borradores.delete(clave); d = structuredClone(D.contenido); aviso('Claude cambió el documento: revísalo'); pintar(); }
    }
  }

  const bAprobar = boton('Aprobar', aprobar, { class: 'pri' });
  const bVer = boton('Vista del documento', async () => { await ahora(); location.hash = `#/documento/${cid}/${tipo}/${did}/ver/borrador`; });

  function pintar() {
    const [texto, color] = ESTADOS_DOCUMENTO[D.estado];
    titulo.textContent = D.contenido.titulo || 'Sin título';
    cambiar(chips, h('span', { class: 'chip ' + color }, texto), D.enviada ? h('span', { class: 'chip ok' }, `enviada la versión ${D.enviada.version}`) : null);
    estado.textContent = borradores.has(clave) ? 'Cambios sin guardar' : '';
    bGuardar.disabled = bDescartar.disabled = bloqueado || !borradores.has(clave);
    bVolver.hidden = !D.puede_volver;
    pintaRevision(); pintaFormulario(); pintaVersiones();
  }

  cambiar(el, h('div', { class: 'pagina' },
    h('div', { class: 'col' }, h('div', null, h('a', { class: 'boton plano mini', href: lista }, icono('izquierda'), plural)),
      h('div', { class: 'cabeza-pagina' }, h('div', { class: 'esp' }, titulo, chips), bVer, bAprobar)),
    revision,
    h('section', { class: 'caja' }, h('h2', null, 'Claude'),
      h('p', { class: 'mute peq' }, tipo === 'informe' ? 'Redacta o cambia los textos a partir de las cifras. Usa tu plan. No aprueba ni envía.' : 'Redacta o cambia los apartados. No toca precios, condiciones ni firma. Usa tu plan.'),
      fPedido, h('div', { class: 'fila' }, bPedir, bVolver), trabajos.el),
    enMarcha, formulario,
    h('div', { class: 'barra-guardar' }, estado, h('span', { class: 'esp' }), bDescartar, bGuardar),
    versiones));
  pintar(); revisarTrabajos().catch(fallo);
  return () => { parado = true; trabajos.detener(); };
}

// ================================================================ vista para imprimir
function imprimible(el, D, cid, n) {
  const version = n && n !== 'borrador' ? D.versiones.find((v) => String(v.n) === n) : null;
  if (n && n !== 'borrador' && !version) throw new Error('Esa versión no existe');
  const c = version ? version.contenido : D.contenido;
  const marca = version ? version.marca : D.marca;
  const r = version ? version.cifras : D.cifras;
  const muestras = (version ? version.muestras : D.muestras) || [];
  const base = `/api/clientes/${e(cid)}`;

  const parrafos = (t) => t.split(/\n\s*\n/).filter((x) => x.trim()).map((x) => h('p', null, x));
  const seccion = (titulo, ...hijos) => h('section', null, h('h2', null, titulo), hijos);
  function apartado(k) {
    const v = c[k.id];
    if (!v || !v.length) return null;
    if (k.tipo === 'lista') return seccion(k.titulo, h('ul', null, v.map((x) => h('li', null, x))));
    if (k.tipo !== 'tabla') return seccion(k.titulo, parrafos(v));
    // las columnas que nadie rellenó no se enseñan
    const columnas = k.columnas.filter((col) => v.some((f) => f[col.id] !== ''));
    const ver = (col, x) => (col.tipo === 'opcion' ? col.opciones.find((o) => o.id === x)?.nombre || '' : String(x));
    return seccion(k.titulo, h('div', { class: 'tabla-ancha' }, h('table', null, h('thead', null, h('tr', null, columnas.map((col) => h('th', { scope: 'col' }, col.nombre)))),
      h('tbody', null, v.map((f) => h('tr', null, columnas.map((col) => h('td', null, ver(col, f[col.id])))))))));
  }

  const cuerpo = [];
  for (const k of D.campos.filter((x) => !['titulo', 'de_parte', 'fecha'].includes(x.id))) {
    cuerpo.push(apartado(k));
    if (D.tipo === 'informe' && k.id === 'lectura' && r?.hay_datos) {
      cuerpo.push(seccion('Cifras del mes', tablaCifras(r, { marcarObjetivo: false })));
      if (r.publicaciones.length) {
        const dato = (p, x) => (x === 'interacciones' ? p.interacciones ?? null : p.datos[x] ?? null);
        const columnas = [['alcance', 'Alcance'], ['interacciones', 'Interacciones'], ['guardados', 'Guardados'], ['compartidos', 'Compartidos']].filter(([x]) => r.publicaciones.some((p) => dato(p, x) !== null));
        cuerpo.push(seccion('Publicaciones del mes', h('div', { class: 'tabla-ancha' }, h('table', { class: 'cifras' },
          h('thead', null, h('tr', null, h('th', { scope: 'col' }, 'Publicación'), columnas.map(([, t]) => h('th', { scope: 'col' }, t)))),
          h('tbody', null, r.publicaciones.map((p) => h('tr', null, h('th', { scope: 'row' }, p.titulo, h('small', null, `${D.tipos_publicacion[p.tipo]} · ${p.fecha}`)), columnas.map(([x]) => h('td', null, cifra(dato(p, x)))))))))));
      }
    }
    if (k.id === 'calendario' && muestras.some((m) => m.version)) {
      cuerpo.push(seccion('Carruseles de muestra', muestras.filter((m) => m.version).map((m) => h('figure', null, h('figcaption', null, m.titulo),
        h('div', { class: 'laminas-muestra' }, Array.from({ length: m.laminas }, (_, i) => h('img', { alt: `${m.titulo}, lámina ${i + 1}`, src: `${base}/carruseles/${e(m.carrusel)}/imagen?v=${m.version}&i=${i + 1}` })))))));
    }
  }

  const fecha = c.fecha ? new Date(`${c.fecha}T12:00`).toLocaleDateString('es', { day: 'numeric', month: 'long', year: 'numeric' }) : '';
  const papel = h('article', { class: 'papel' },
    version ? null : h('div', { class: 'sello' }, 'Borrador sin aprobar'),
    h('header', null, marca.logo ? h('img', { class: 'logo-doc', alt: '', src: `${base}/archivo?ruta=${e(marca.logo)}` }) : null,
      h('p', { class: 'para' }, D.cliente.nombre), h('h1', null, c.titulo),
      h('p', { class: 'firma' }, [c.de_parte, fecha].filter(Boolean).join(' · '))),
    cuerpo);
  papel.style.setProperty('--marca-cliente', marca.colores.acento);

  const volver = `#/documento/${cid}/${D.tipo}/${D.id}`;
  cambiar(el, h('div', { class: 'pagina estrecha' },
    h('div', { class: 'fila no-imprimir' }, h('a', { class: 'boton plano mini', href: volver }, icono('izquierda'), 'Volver a la edición'),
      h('span', { class: 'esp' }), h('span', { class: 'mute peq' }, 'En la ventana de impresión elige «Guardar como PDF».'),
      boton('Imprimir o guardar como PDF', async () => {
        await Promise.all([...papel.querySelectorAll('img')].map((img) => img.decode().catch(() => {})));
        const antes = document.title;
        document.title = c.titulo;                   // nombre que propone el navegador para el PDF
        print();
        document.title = antes;
      }, { class: 'pri' })),
    papel));
}
