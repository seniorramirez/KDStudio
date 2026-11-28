// Un carrusel: láminas con vista previa, texto para publicar y versiones para aprobar.
import { get, post, put, e } from '../api.js';
import { h, cambiar, boton, campo, selector, aviso, confirmar, dialogo, migas, pestanas, zonaSubida, fallo, icono } from '../ui.js';
import { grupoTrabajos, sinTerminar } from './trabajos-cliente.js';
import { anadirAlCalendario, descargarPaquete, dia } from './calendario.js';
import { pedirImagen } from './imagen-ia.js';

export const ESTADOS_CARRUSEL = { borrador: ['borrador', ''], por_aprobar: ['por aprobar', 'amar'], aprobado: ['aprobado', 'ok'],
  aprobado_con_cambios: ['aprobado, con cambios después', 'azul'] };
const FONDOS = [['fondo', 'Fondo'], ['secundario', 'Secundario'], ['acento', 'Acento']];

export async function vista(el, [cid, kid]) {
  const url = `/api/clientes/${e(cid)}/carruseles/${e(kid)}`;
  const D = await get(url);
  let C = D.carrusel;                       // lo último que dijo la aplicación (estado, versiones)
  const d = structuredClone({ titulo: C.titulo, formato: C.formato, laminas: C.laminas, descripcion: C.descripcion, etiquetas: C.etiquetas });
  let revision = C.revision, previas = [], actual = 0, parado = false;
  let pendiente = false, reloj = null, turno = 0, cadena = Promise.resolve(), bloqueado = false;
  migas(['Clientes', '#/'], [D.cliente.nombre, `#/cliente/${cid}/carruseles`], [d.titulo]);
  const plantilla = (id) => D.plantillas.find((p) => p.id === id);
  const imagenes = grupoTrabajos(cid, (j) => j.tipo === 'imagen' && j.carrusel === kid && j.estado !== 'cancelado', () => traerImagen().catch(fallo), { soloVigente: true });
  // si se aceptó una imagen, la aplicación ya la puso en la lámina: se vuelve a abrir con ella
  async function traerImagen() {
    const nuevo = (await get(url)).carrusel;
    if (!parado && nuevo.rev !== C.rev) { aviso('Imagen puesta en la lámina'); pendiente = false; clearTimeout(reloj); dispatchEvent(new Event('hashchange')); }
    else await imagenes.cargar();
  }

  // ------------------------------------------------------------ guardar y dibujar
  function tocado(espera = 600) {
    pendiente = true; guardado.textContent = 'Guardando…';
    clearTimeout(reloj);
    reloj = setTimeout(() => { guardar().catch(fallo); previsualizar(); }, espera);
  }
  /** Los guardados van en fila: uno lento nunca pisa a uno posterior. */
  function guardar() {
    const envio = structuredClone(d);
    pendiente = false;
    cadena = cadena.catch(() => {}).then(async () => {
      // «rev»: si el carrusel cambió en otro sitio (Claude, otra pestaña), no se pisa
      try { C = await put(url, { ...envio, rev: C.rev }); } catch (err) { pendiente = true; guardado.textContent = 'No se pudo guardar'; throw err; }
      if (!pendiente) guardado.textContent = 'Guardado';
      pintaEstado();
    });
    return cadena;
  }
  async function ahora() {                  // antes de generar o salir: que no quede nada por guardar
    if (pendiente) { clearTimeout(reloj); await guardar(); previsualizar(); } else await cadena;
  }
  async function previsualizar() {
    const mio = ++turno;
    mesa.classList.add('cargando');
    try {
      const r = await post(`${url}/vista`, d);
      if (mio !== turno || parado) return;
      previas = r.imagenes; revision = r.revision;
      pintaMesa(); pintaProblemas(); pintaEstado();
    } catch (err) { if (mio === turno && !parado) fallo(err); } finally { if (mio === turno) mesa.classList.remove('cargando'); }
  }

  // ------------------------------------------------------------ cabecera y mesa
  const guardado = h('span', { class: 'mute peq', role: 'status' });
  const chip = h('span', { class: 'chip' });
  const bGenerar = boton('Generar versión', generar, { class: 'pri' });
  const titulo = h('h1', null, d.titulo);
  const grande = h('img', { alt: 'Vista de la lámina' });
  const tira = h('div', { class: 'tira-laminas', role: 'group', 'aria-label': 'Láminas' });
  const mesa = h('div', { class: 'mesa cargando' }, h('div', { class: 'mesa-grande' }, grande), tira);

  function pintaEstado() {
    const [texto, color] = ESTADOS_CARRUSEL[C.estado];
    chip.textContent = texto; chip.className = 'chip estado-carrusel ' + color;
    const n = revision.errores.length;
    bGenerar.disabled = n > 0 || bloqueado;
    bGenerar.title = bloqueado ? 'Claude está trabajando en este carrusel' : n ? `Antes corrige ${n} problema(s)` : 'Crea las imágenes finales para aprobarlas';
  }
  const porVerificar = (n) => C.verificar.filter((x) => x.lamina === n).map((x) => h('div', { class: 'alerta verificar' },
    h('b', null, 'Por verificar: '), x.afirmacion, x.motivo ? h('span', { class: 'mute' }, ` (${x.motivo})`) : null));
  function pintaMesa() {
    grande.hidden = !previas[actual];
    if (previas[actual]) grande.src = previas[actual];
    const conError = new Set(revision.errores.map((x) => x.lamina));
    cambiar(tira, d.laminas.map((l, i) => h('button', { type: 'button', class: [i === actual ? 'on' : '', conError.has(i + 1) ? 'mal' : ''].join(' '),
      title: `Lámina ${i + 1}: ${plantilla(l.plantilla).nombre}${conError.has(i + 1) ? ' (tiene problemas)' : ''}`, 'aria-pressed': String(i === actual), onclick: () => elegir(i) },
    previas[i] ? h('img', { alt: `Lámina ${i + 1}`, src: previas[i] }) : h('span', { class: 'sin-lamina' }, String(i + 1)))));
  }
  function elegir(i) { actual = Math.max(0, Math.min(d.laminas.length - 1, i)); pintaMesa(); pintaLamina(); lateral.elegir('lamina'); }

  // ------------------------------------------------------------ panel «Lámina»
  const problemas = h('div', { class: 'col' }), problemasPub = h('div', { class: 'col' });
  const pLamina = h('div', { class: 'panel' });
  function lista(n) {
    const de = (tipo) => revision[tipo].filter((x) => x.lamina === n);
    return [de('errores').map((x) => h('div', { class: 'alerta mal' }, x.texto)), de('avisos').map((x) => h('div', { class: 'alerta' }, x.texto))];
  }
  function pintaProblemas() {
    cambiar(problemas, lista(actual + 1), porVerificar(actual + 1));
    const otras = [...new Set(revision.errores.map((x) => x.lamina).filter((n) => n && n !== actual + 1))];
    cambiar(problemasPub, lista(null), porVerificar(0), otras.length ? h('div', { class: 'peq mal-texto' }, `También hay problemas en las láminas: ${otras.join(', ')}.`) : null);
  }

  function pintaLamina() {
    const l = d.laminas[actual], p = plantilla(l.plantilla);
    const mover = (a) => { const [x] = d.laminas.splice(actual, 1); d.laminas.splice(a, 0, x); const [v] = previas.splice(actual, 1); previas.splice(a, 0, v); actual = a; pintaMesa(); pintaLamina(); tocado(0); };
    const tipo = selector(D.plantillas.map((x) => [x.id, x.nombre]), l.plantilla, { onchange: () => {
      const nueva = plantilla(tipo.value), n = { plantilla: nueva.id, fondo: l.fondo, alt: l.alt };
      for (const c of nueva.campos) n[c.id] = l[c.id] ?? (c.tipo === 'lista' ? [] : '');
      if (nueva.imagen) n.imagen = l.imagen || '';
      d.laminas[actual] = n; pintaMesa(); pintaLamina(); tocado(0);
    } });
    const campos = p.campos.map((c) => {
      if (c.tipo === 'lista') {
        const t = h('textarea', { rows: 5, value: (l[c.id] || []).join('\n'), oninput: () => { l[c.id] = t.value.split('\n'); tocado(); } });
        return campo(c.nombre, t, `Hasta ${c.maximo} caracteres cada uno`);
      }
      const x = c.tipo === 'largo' ? h('textarea', { rows: c.maximo > 100 ? 4 : 2 }) : h('input', { type: 'text' });
      x.value = l[c.id] || '';
      const cuenta = h('span', { class: 'peq' });
      const contar = () => { cuenta.textContent = `${x.value.trim().length} / ${c.maximo}`; cuenta.classList.toggle('mal-texto', x.value.trim().length > c.maximo); };
      x.addEventListener('input', () => { l[c.id] = x.value; contar(); tocado(); });
      contar();
      return h('label', { class: 'campo' }, h('span', null, c.nombre + (c.obligatorio ? '' : ' (opcional)')), x, cuenta);
    });
    const fondos = h('div', { class: 'fila muestras-fondo', role: 'group', 'aria-label': 'Fondo de la lámina' }, FONDOS.map(([id, nombre]) => {
      const muestra = h('i'); muestra.style.background = D.colores[id];
      return h('button', { type: 'button', class: 'mini' + (l.fondo === id ? ' on' : ''), 'aria-pressed': String(l.fondo === id), onclick: () => { l.fondo = id; pintaLamina(); tocado(0); } }, muestra, nombre);
    }));
    let imagen = null;
    if (p.imagen) {
      const s = selector([['', 'Sin imagen'], ...D.imagenes.map((x) => [x, x.split('/').pop()])], l.imagen || '', { onchange: () => { l.imagen = s.value; tocado(0); } });
      imagen = h('div', { class: 'col' }, campo('Imagen del cliente', s),
        h('div', { class: 'fila' }, boton('Crear imagen con IA', async () => {
          await ahora();
          pedirImagen({ destino: 'carrusel', cliente: cid, carrusel: kid, lamina: actual }, { sugerencia: (l.titulo || '').replaceAll('*', ''), imagenes: D.imagenes, alCrear: () => imagenes.cargar() });
        }, { class: 'mini' })),
        zonaSubida('Subir una imagen', '.png,.jpg,.jpeg,.webp', (f) => `/api/clientes/${e(cid)}/archivos?destino=imagen&nombre=${e(f.name)}`,
          async () => { const antes = new Set(D.imagenes); D.imagenes = (await get(url)).imagenes; l.imagen = D.imagenes.find((x) => !antes.has(x)) || l.imagen; pintaLamina(); tocado(0); }));
    }
    const alt = h('textarea', { rows: 2, value: l.alt || '', placeholder: 'Describe la lámina para quien no puede verla', oninput: () => { l.alt = alt.value; tocado(); } });
    const nuevaTipo = selector(D.plantillas.map((x) => [x.id, x.nombre]), 'punto', { 'aria-label': 'Plantilla de la lámina nueva' });
    pintaProblemas();
    cambiar(pLamina,
      h('div', { class: 'fila' }, h('b', null, `Lámina ${actual + 1} de ${d.laminas.length}`), h('span', { class: 'esp' }),
        h('button', { type: 'button', class: 'icono', title: 'Mover antes', 'aria-label': 'Mover antes', disabled: actual === 0, onclick: () => mover(actual - 1) }, icono('izquierda')),
        h('button', { type: 'button', class: 'icono', title: 'Mover después', 'aria-label': 'Mover después', disabled: actual === d.laminas.length - 1, onclick: () => mover(actual + 1) }, icono('derecha')),
        boton('Duplicar', () => { d.laminas.splice(actual + 1, 0, structuredClone(l)); previas.splice(actual + 1, 0, previas[actual]); elegir(actual + 1); tocado(0); }, { class: 'mini', disabled: d.laminas.length >= D.limites.maximo }),
        boton('Quitar', async () => {
          if (!(await confirmar('Quitar lámina', `Se quita la lámina ${actual + 1} del borrador.`, 'Quitar'))) return;
          d.laminas.splice(actual, 1); previas.splice(actual, 1); elegir(actual); tocado(0);
        }, { class: 'mini peligro', disabled: d.laminas.length <= 1 })),
      problemas, imagenes.el, campo('Plantilla', tipo), campos, p.campos.some((c) => c.id === 'titulo') ? h('p', { class: 'mute peq' }, 'Pon una palabra entre *asteriscos* para destacarla con el color de acento.') : null,
      h('div', { class: 'campo' }, h('span', null, 'Fondo'), fondos), imagen, campo('Texto alternativo (opcional)', alt),
      h('div', { class: 'fila' }, nuevaTipo, boton('Añadir lámina', () => {
        const p2 = plantilla(nuevaTipo.value), n = { plantilla: p2.id, fondo: 'fondo', alt: '' };
        for (const c of p2.campos) n[c.id] = c.tipo === 'lista' ? [] : '';
        if (p2.imagen) n.imagen = '';
        d.laminas.splice(actual + 1, 0, n); previas.splice(actual + 1, 0, null); elegir(actual + 1); tocado(0);
      }, { disabled: d.laminas.length >= D.limites.maximo })));
  }

  // ------------------------------------------------------------ panel «Publicación»
  const cuenta = h('span', { class: 'peq' });
  const contar = () => {
    const n = [d.descripcion.trim(), d.etiquetas.map((x) => '#' + x).join(' ')].filter(Boolean).join('\n\n').length;
    cuenta.textContent = `${n} / ${D.limites.descripcion} caracteres con etiquetas · ${d.etiquetas.length} / ${D.limites.etiquetas} etiquetas`;
    cuenta.classList.toggle('mal-texto', n > D.limites.descripcion || d.etiquetas.length > D.limites.etiquetas);
  };
  const fTitulo = h('input', { type: 'text', value: d.titulo, maxLength: 80, oninput: () => { d.titulo = fTitulo.value; titulo.textContent = fTitulo.value || C.titulo; tocado(); } });
  const fFormato = selector(D.formatos.map((f) => [f.id, f.nombre]), d.formato, { onchange: () => { d.formato = fFormato.value; tocado(0); } });
  const fDesc = h('textarea', { rows: 9, value: d.descripcion, placeholder: 'El texto que acompaña la publicación', oninput: () => { d.descripcion = fDesc.value; contar(); tocado(); } });
  const fEtq = h('input', { type: 'text', value: d.etiquetas.map((x) => '#' + x).join(' '), placeholder: '#consejos #tuciudad', oninput: () => { d.etiquetas = fEtq.value.split(/[\s,]+/).map((x) => x.replace(/^#+/, '')).filter(Boolean); contar(); tocado(); } });
  contar();
  const pPublicar = h('div', { class: 'panel', hidden: true }, problemasPub, campo('Título (solo para ti)', fTitulo), campo('Formato', fFormato),
    h('label', { class: 'campo' }, h('span', null, 'Descripción'), fDesc), campo('Etiquetas', fEtq), cuenta);

  // ------------------------------------------------------------ panel «Versiones»
  const pVersiones = h('div', { class: 'panel', hidden: true });
  async function accion(nombre, cuerpo) { C = await post(`${url}/${nombre}`, cuerpo); pintaEstado(); pintaVersiones(); await verCalendario(); }

  // si lo aprobado ya tiene fecha, se dice; si no, se puede añadir desde aquí
  let enCalendario = null;
  const entrega = h('div', { class: 'col' });
  async function verCalendario() {
    const r = await get(`/api/clientes/${e(cid)}/calendario`);
    enCalendario = r.publicaciones.filter((x) => x.carrusel === kid && x.estado !== 'cancelada').at(-1) || null;
    if (!parado) pintaEntrega();
  }
  function pintaEntrega() {
    cambiar(entrega, C.aprobada ? h('div', { class: 'item col' },
      h('div', null, h('b', null, `Para publicar: versión ${C.aprobada.version}`)),
      enCalendario ? h('div', null, `En el calendario: ${dia(enCalendario.fecha)} ${enCalendario.hora}`.trim(), enCalendario.aviso ? h('div', { class: 'amar-texto peq' }, enCalendario.aviso) : null) : null,
      h('div', { class: 'fila' }, boton('Descargar paquete', () => descargarPaquete(cid, kid), { class: 'mini' }),
        enCalendario ? h('a', { class: 'boton mini plano', href: `#/cliente/${cid}/calendario` }, 'Ver calendario')
          : boton('Añadir al calendario', () => anadirAlCalendario(cid, { id: kid, titulo: d.titulo }, verCalendario), { class: 'mini pri' }))) : null);
  }

  function aprobar(v) {
    // cada afirmación señalada por Claude se confirma una por una, además de la revisión general
    const casillas = [];
    const casilla = (texto) => {
      const c = h('input', { type: 'checkbox', onchange: () => (si.disabled = !casillas.every((x) => x.checked)) });
      casillas.push(c);
      return h('label', { class: 'opcion' }, c, h('span', null, texto));
    };
    const general = casilla('Revisé las láminas y la descripción: los datos son ciertos y no hay promesas, resultados, pacientes ni «antes y después» inventados.');
    const afirmaciones = v.verificar.map((x) => casilla([h('b', null, x.lamina ? `Lámina ${x.lamina}: ` : 'Descripción: '), `He comprobado «${x.afirmacion}»`]));
    const si = boton('Aprobar', async () => {
      await accion('aprobar', { version: v.n, revisado: true, confirmadas: v.verificar.map((_, i) => i) }); cerrar(); aviso(`Versión ${v.n} aprobada`);
    }, { class: 'pri', disabled: true });
    const cerrar = dialogo(`Aprobar la versión ${v.n}`, h('div', { class: 'col' }, afirmaciones.length ? h('h3', null, 'Afirmaciones por comprobar') : null, afirmaciones, general, h('div', { class: 'fila' }, si)));
  }

  function pintaVersiones() {
    lateral.texto('versiones', `Versiones${C.versiones.length ? ` (${C.versiones.length})` : ''}`);
    const imagen = (n, i, extra = '') => `${url}/imagen?v=${n}&i=${i}${extra}`;
    pintaEntrega();
    cambiar(pVersiones, entrega,
      C.sin_generar && C.versiones.length ? h('div', { class: 'alerta' }, 'Cambiaste el borrador después de la última versión. Genera otra para que se vea ahí.') : null,
      C.versiones.length ? C.versiones.slice().reverse().map((v) => {
        const aprobada = C.aprobada?.version === v.n;
        return h('section', { class: 'version' + (aprobada ? ' aprobada' : '') },
          h('div', { class: 'fila' }, h('b', null, `Versión ${v.n}`), aprobada ? h('span', { class: 'chip ok' }, 'aprobada') : null, h('span', { class: 'esp' }), h('span', { class: 'mute peq' }, v.creada.slice(0, 16))),
          h('div', { class: 'tira-laminas' }, Array.from({ length: v.laminas }, (_, i) => h('a', { href: imagen(v.n, i + 1, '&descargar=1'), download: '', title: `Descargar la lámina ${i + 1}` },
            h('img', { loading: 'lazy', alt: `Lámina ${i + 1}`, src: imagen(v.n, i + 1) })))),
          v.publicacion ? h('pre', null, v.publicacion) : h('div', { class: 'vacio' }, 'Sin descripción.'),
          h('div', { class: 'fila' },
            aprobada ? boton('Quitar aprobación', () => accion('retirar', {}), { class: 'mini' }) : boton('Aprobar', () => aprobar(v), { class: 'mini pri' }),
            boton('Abrir carpeta', () => post(`${url}/abrir`, { version: v.n }), { class: 'mini plano' }),
            v.publicacion ? boton('Copiar descripción', async () => { await navigator.clipboard.writeText(v.publicacion); aviso('Descripción copiada'); }, { class: 'mini plano' }) : null));
      }) : h('div', { class: 'vacio' }, 'Aún no hay versiones. «Generar versión» crea las imágenes finales, que luego se aprueban. Pulsa una imagen para descargarla.'),
      h('div', { class: 'fila' }, boton('Archivar carrusel', async () => {
        if (!(await confirmar('Archivar carrusel', 'Deja de aparecer. Su carpeta se aparta a _editor/papelera; no se borra.', 'Archivar'))) return;
        clearTimeout(reloj); pendiente = false; await cadena.catch(() => {});
        await post(`${url}/archivar`, {}); location.hash = `#/cliente/${cid}/carruseles`;
      }, { class: 'mini peligro' })));
  }

  async function generar() {
    bGenerar.disabled = true;
    try {
      await ahora();
      await accion('generar', {});
      lateral.elegir('versiones'); aviso('Imágenes generadas: revísalas y aprueba la versión');
    } finally { pintaEstado(); }
  }

  // ------------------------------------------------------------ panel «Claude»
  const recargar = () => dispatchEvent(new Event('hashchange'));
  const trabajos = grupoTrabajos(cid, (j) => j.tipo === 'carrusel' && j.carrusel === kid, () => revisarTrabajos().catch(fallo));
  const fPedido = h('textarea', { rows: 5, maxLength: 8000, placeholder: 'Ej.: «acorta los textos», «cambia el gancho», «añade una lámina sobre cómo guardarlo»' });
  const bPedir = boton('Aplicar con Claude', async () => {
    if (!fPedido.value.trim()) return aviso('Escribe qué quieres cambiar', 'amar');
    await ahora();                                   // Claude parte de lo que ves
    await post('/api/trabajos', { tipo: 'carrusel', cliente: cid, carrusel: kid, pedido: fPedido.value });
    fPedido.value = ''; await revisarTrabajos();
  }, { class: 'pri' });
  const bVolver = boton('Deshacer el último cambio de Claude', async () => {
    if (!(await confirmar('Deshacer el cambio de Claude', 'El borrador vuelve a como estaba antes de ese cambio. Lo que hayas editado después se pierde. Las versiones generadas no cambian.', 'Deshacer'))) return;
    await ahora(); await post(`${url}/volver`, {}); recargar();
  });
  const enMarcha = h('div', { class: 'alerta', hidden: true }, 'Claude está trabajando en este carrusel: la edición queda en pausa hasta que termine.');
  const pClaude = h('div', { class: 'panel', hidden: true },
    h('p', { class: 'mute peq' }, 'Claude reescribe el borrador según tu pedido. Usa tu plan. Las versiones ya generadas no se tocan.'),
    fPedido, h('div', { class: 'fila' }, bPedir, C.puede_volver ? bVolver : null), trabajos.el);

  async function revisarTrabajos() {
    const lista = await trabajos.cargar();
    if (parado) return;
    const antes = bloqueado;
    bloqueado = lista.some(sinTerminar);
    enMarcha.hidden = !bloqueado;
    for (const p of [pLamina, pPublicar]) p.inert = bloqueado;
    bPedir.disabled = fPedido.disabled = bloqueado;
    pintaEstado();
    // si terminó y dejó el carrusel distinto, se vuelve a abrir con lo nuevo
    if (antes && !bloqueado && (await get(url)).carrusel.rev !== C.rev) { aviso('Claude cambió el carrusel: revísalo'); recargar(); }
  }

  // ------------------------------------------------------------ pantalla
  const paneles = { lamina: pLamina, publicar: pPublicar, claude: pClaude, versiones: pVersiones };
  const ver = (id) => Object.entries(paneles).forEach(([k, p]) => (p.hidden = k !== id));
  const lateral = pestanas([['lamina', 'Lámina'], ['publicar', 'Publicación'], ['claude', 'Claude'], ['versiones', 'Versiones']], 'lamina', ver);
  const elegirPanel = lateral.elegir;
  lateral.el.classList.add('segmentada');
  lateral.elegir = (id) => { elegirPanel(id, false); ver(id); };
  cambiar(el,
    h('div', { class: 'cabecera' }, h('div', { class: 'fila' }, h('a', { class: 'boton plano mini', href: `#/cliente/${cid}/carruseles` }, icono('izquierda'), 'Carruseles'),
      titulo, chip, h('span', { class: 'esp' }), guardado, bGenerar)),
    D.kit_guardado ? null : h('div', { class: 'alerta' }, 'Este cliente no tiene guardado su kit de marca. ', h('a', { href: `#/cliente/${cid}/estilo` }, 'Elegir colores y letras')),
    enMarcha,
    h('div', { class: 'carrusel-editor' }, mesa, h('aside', { class: 'mesa-lado' }, lateral.el, Object.values(paneles))));

  const salir = (ev) => { if (pendiente) ev.preventDefault(); };
  addEventListener('beforeunload', salir);
  pintaEstado(); pintaMesa(); pintaLamina(); pintaVersiones(); previsualizar(); revisarTrabajos().catch(fallo); verCalendario().catch(fallo); imagenes.cargar().catch(fallo);

  return () => {
    parado = true; clearTimeout(reloj); removeEventListener('beforeunload', salir); trabajos.detener(); imagenes.detener();
    if (pendiente) guardar().catch(fallo);
  };
}
