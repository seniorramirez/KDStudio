// Editor manual de lo que va encima del video: añadir, mover, cambiar y borrar sin llamar a Claude.
import { get, post, e } from '../api.js';
import { h, cambiar, boton, campo, selector, aviso, confirmar, fallo } from '../ui.js';

const NOMBRES = { texto: 'Texto', imagen: 'Imagen', video: 'Video encima', zoom: 'Zoom', color: 'Color', blanco_y_negro: 'Blanco y negro',
  desenfoque: 'Desenfoque', brillo: 'Brillo', destello: 'Destello', sonido: 'Sonido', propia: 'Animación', corte: 'Corte' };
const MOVIBLES = ['texto', 'imagen', 'video', 'zoom'];
const ENTRADAS = [['fundido', 'Aparece suave'], ['subir', 'Sube'], ['pop', 'Salta (pop)'], ['palabras', 'Palabra por palabra'], ['ninguna', 'De golpe']];
const corto = (s) => String(s || '').split('/').pop();
const r2 = (x) => Math.round(x * 100) / 100;

/** Una lista de cosas editables: capas sueltas, tandas de zoom pegadas (que son una animación) y cortes. */
function agrupar(capas, cortes) {
  const out = [];
  capas.forEach((c, i) => {
    const u = out[out.length - 1];
    if (c.tipo === 'zoom' && u?.tipo === 'zoom' && c.t0 - u.t1 < 0.15 && c.t0 >= u.t0) { u.indices.push(i); u.t1 = Math.max(u.t1, c.t1); } else out.push({ tipo: c.tipo, indices: [i], t0: c.t0, t1: c.t1 ?? c.t0 + 0.4 });
  });
  cortes.forEach(([a, b], i) => out.push({ tipo: 'corte', corte: i, indices: [], t0: a, t1: b }));
  return out;
}

export function crearEditor({ vid, alMontar }) {
  const base = `/api/videos/${e(vid)}`;
  let D = null, datos = null, version = null, t = 0, sel = null, sucio = false, parado = false, pendiente = null, turno = 0;

  const imagen = h('img', { alt: 'Vista de cómo quedaría este momento', draggable: false });
  const mira = h('div', { class: 'mira', hidden: true });
  const marco = h('div', { class: 'marco-vista' }, imagen, mira);
  const reloj = h('div', { class: 'reloj' });
  const barra = h('input', { type: 'range', min: '0', step: '0.01', value: '0', 'aria-label': 'Momento del video', oninput: () => irA(+barra.value) });
  const paso = (d, texto) => h('button', { type: 'button', onclick: () => irA(t + d) }, texto);
  const izquierda = h('div', { class: 'editor-vista' }, h('div', { class: 'lienzo-vista' }, marco), barra,
    h('div', { class: 'controles' }, paso(-1, '−1 s'), paso(-0.1, '−0,1'), reloj, paso(0.1, '+0,1'), paso(1, '+1 s')),
    h('div', { class: 'peq mute' }, 'Vista aproximada: no muestra las animaciones de entrada. Arrastra sobre la imagen para mover lo seleccionado.'));

  const lista = h('div', { class: 'capas-lista' });
  const formulario = h('div', { class: 'col' });
  const anadir = h('div', { class: 'fila' });
  const titulo = h('div', { class: 'peq mute' });
  const panel = h('div', { class: 'panel' }, titulo, anadir, lista, formulario);
  const estado = h('span', { class: 'peq mute' });
  const pie = h('div', { class: 'editor-pie' }, boton('Montar versión', () => montar(false), { class: 'pri' }), boton('Ver vista previa', () => montar(true)),
    boton('Deshacer lo editado', async () => { if (!sucio || await confirmar('Deshacer lo editado', 'Se pierden los cambios que no has montado.', 'Deshacer')) { sucio = false; await abrir({ nombre: version }, t, true); } }), estado);
  const vacio = h('div', { class: 'pagina', hidden: true }, h('div', { class: 'hueco' }, 'Primero necesitas un video que revisar.'));
  const cuerpo = h('div', { class: 'editor' }, izquierda, h('aside', { class: 'editor-lado' }, panel, pie));
  const el = h('div', null, cuerpo, vacio);

  // ---------------------------------------------------------------- vista
  function irA(nuevo) {
    if (!D) return;
    t = r2(Math.max(0, Math.min(D.video.dur - 0.04, nuevo)));
    barra.value = t;
    reloj.textContent = `${t.toFixed(2)} s de ${D.video.dur.toFixed(2)}`;
    marcarLista();
    pedirVista();
  }

  function pedirVista(espera = 180) {
    clearTimeout(pendiente);
    pendiente = setTimeout(async () => {
      const mio = ++turno;
      marco.classList.add('cargando');
      try {
        const r = await post(`${base}/vista`, { version, capas: datos, t });
        if (mio === turno && !parado) { imagen.src = r.imagen; estado.textContent = sucio ? 'Cambios sin montar' : ''; }
      } catch (err) { if (mio === turno) estado.textContent = err.message.split('\n')[0]; } finally { if (mio === turno) marco.classList.remove('cargando'); }
    }, espera);
  }

  const seleccion = () => (sel && sel.tipo !== 'corte' ? datos.capas[sel.indices[0]] : null);

  function ponerMira() {
    const c = seleccion();
    mira.hidden = !(c && MOVIBLES.includes(c.tipo) && !c.ancla);
    marco.classList.toggle('movible', !mira.hidden);
    if (!mira.hidden) { mira.style.left = (c.x ?? 0.5) * 100 + '%'; mira.style.top = (c.y ?? (c.tipo === 'zoom' ? 0.4 : 0.5)) * 100 + '%'; }
  }

  let arrastrando = false;
  function mover(ev) {
    const r = marco.getBoundingClientRect();
    const x = Math.round(Math.max(0, Math.min(1, (ev.clientX - r.left) / r.width)) * 1000) / 1000;
    const y = Math.round(Math.max(0, Math.min(1, (ev.clientY - r.top) / r.height)) * 1000) / 1000;
    for (const i of sel.indices) Object.assign(datos.capas[i], { x, y });
    ponerMira();
  }
  marco.addEventListener('pointerdown', (ev) => { if (mira.hidden) return; arrastrando = true; marco.setPointerCapture(ev.pointerId); mover(ev); });
  marco.addEventListener('pointermove', (ev) => { if (arrastrando) mover(ev); });
  marco.addEventListener('pointerup', () => { if (!arrastrando) return; arrastrando = false; tocado(); pintarFormulario(); });

  function tocado() { sucio = true; estado.textContent = 'Cambios sin montar'; pintarLista(); ponerMira(); pedirVista(); }

  // ---------------------------------------------------------------- lista
  function etiqueta(g) {
    if (g.tipo === 'corte') return 'se quita este tramo';
    const c = datos.capas[g.indices[0]];
    if (g.indices.length > 1) return `animado, ${g.indices.length} pasos`;
    if (c.ancla) return `${c.texto?.replace(/\n/g, ' ') || corto(c.archivo) || 'zoom'} · ${D.anclas?.[c.ancla] || c.ancla}`;
    return c.texto?.replace(/\n/g, ' ') || corto(c.archivo) || c.codigo || (c.escala ? `×${c.escala}` : '');
  }

  function pintarLista() {
    const grupos = agrupar(datos.capas, datos.cortes).sort((a, b) => a.t0 - b.t0);
    if (sel) sel = grupos.find((g) => (sel.tipo === 'corte' ? g.corte === sel.corte && g.tipo === 'corte' : g.indices[0] === sel.indices[0] && g.tipo !== 'corte')) || null;
    cambiar(lista, grupos.length ? grupos.map((g) => h('button', {
      type: 'button', class: 'fila-capa', 'data-t0': g.t0, 'data-t1': g.t1, 'data-tipo': g.tipo,
      onclick: () => { sel = g; if (t < g.t0 || t >= g.t1) irA(Math.min(g.t0 + Math.min(0.6, (g.t1 - g.t0) / 2), g.t1 - 0.02)); pintarLista(); pintarFormulario(); ponerMira(); },
    }, h('b', null, NOMBRES[g.tipo] || g.tipo), h('span', null, etiqueta(g)), h('span', { class: 'mute' }, `${g.t0.toFixed(1)}–${g.t1.toFixed(1)} s`)))
      : h('div', { class: 'vacio' }, 'Este video no tiene nada encima. Usa los botones de arriba para añadir.'));
    [...lista.children].forEach((b, i) => b.classList.toggle('activa', !!sel && grupos[i] === sel));
    marcarLista();
  }
  const marcarLista = () => lista.querySelectorAll('.fila-capa').forEach((b) => b.classList.toggle('fuera', t < +b.dataset.t0 || t >= +b.dataset.t1));

  // ---------------------------------------------------------------- formulario
  const numero = (valor, alCambiar, props = {}) => h('input', { type: 'number', step: '0.05', ...props, value: valor, onchange: (ev) => { if (ev.target.value !== '') alCambiar(+ev.target.value); } });
  function deslizador(nombre, c, k, min, max, porDefecto, paso_ = 0.01) {
    const n = numero(c[k] ?? porDefecto, (v) => { c[k] = v; r.value = v; tocado(); }, { min, max, step: paso_ });
    const r = h('input', { type: 'range', min, max, step: paso_, value: c[k] ?? porDefecto, oninput: () => { c[k] = +r.value; n.value = r.value; tocado(); } });
    return campo(nombre, h('div', { class: 'deslizador' }, r, n));
  }
  const color = (nombre, obj, k, porDefecto) => campo(nombre, h('input', { type: 'color', value: (obj[k] || porDefecto).toLowerCase(), oninput: (ev) => { obj[k] = ev.target.value.toUpperCase(); tocado(); } }));
  const eleccion = (nombre, c, k, opciones, porDefecto) => campo(nombre, selector(opciones, c[k] ?? porDefecto, { onchange: (ev) => { if (ev.target.value) c[k] = ev.target.value; else delete c[k]; tocado(); } }));

  function tiempos(g) {
    const ponInicio = (v) => {
      if (g.tipo === 'corte') datos.cortes[g.corte][0] = v;
      else if (g.indices.length > 1) { const d = v - g.t0; for (const i of g.indices) { const c = datos.capas[i]; c.t0 = r2(c.t0 + d); c.t1 = r2(c.t1 + d); } } else {
        const c = datos.capas[g.indices[0]]; if (c.tiempos) delete c.tiempos; c.t0 = v;
      }
    };
    const ponFin = (v) => { if (g.tipo === 'corte') datos.cortes[g.corte][1] = v; else datos.capas[g.indices[0]].t1 = v; };
    const aplicar = (f) => (v) => { f(r2(v)); tocado(); sel = null; pintarLista(); sel = agrupar(datos.capas, datos.cortes).find((x) => (g.tipo === 'corte' ? x.corte === g.corte : x.indices[0] === g.indices[0])) || null; pintarLista(); pintarFormulario(); };
    return h('div', { class: 'dos' },
      campo('Empieza (s)', h('div', { class: 'fila' }, numero(r2(g.t0), aplicar(ponInicio), { min: 0 }), boton('= ahora', () => aplicar(ponInicio)(t), { class: 'mini' }))),
      g.indices.length > 1 ? null : campo('Termina (s)', h('div', { class: 'fila' }, numero(r2(g.t1), aplicar(ponFin), { min: 0 }), boton('= ahora', () => aplicar(ponFin)(t), { class: 'mini' }))));
  }

  function pintarFormulario() {
    if (!sel) { cambiar(formulario); return; }
    const g = sel, c = seleccion();
    const partes = [h('h3', null, NOMBRES[g.tipo] || g.tipo), tiempos(g)];
    if (c && g.indices.length === 1 && MOVIBLES.includes(c.tipo) && D.deteccion) {
      const lugares = Object.entries(D.anclas).filter(([k]) => c.tipo !== 'zoom' || k === 'cabeza' || k === 'pecho');
      partes.push(campo('Posición', selector([['', 'Libre (arrastrar sobre la imagen)'], ...lugares.map(([k, v]) => [k, v[0].toUpperCase() + v.slice(1)])], c.ancla || '', {
        onchange: (ev) => { if (ev.target.value) c.ancla = ev.target.value; else { delete c.ancla; delete c.dx; delete c.dy; delete c.seguir; } tocado(); pintarFormulario(); },
      })));
      if (c.ancla && c.tipo !== 'zoom') {
        partes.push(h('label', { class: 'opcion' }, h('input', { type: 'checkbox', checked: !!c.seguir, onchange: (ev) => { c.seguir = ev.target.checked; tocado(); } }), 'Que se mueva con la persona'),
          deslizador('Ajuste horizontal', c, 'dx', -0.5, 0.5, 0, 0.01), deslizador('Ajuste vertical', c, 'dy', -0.5, 0.5, 0, 0.01));
      }
    }
    if (c && g.indices.length === 1 && D.recorte && ['texto', 'imagen', 'video', 'propia'].includes(c.tipo)) {
      partes.push(h('label', { class: 'opcion' }, h('input', { type: 'checkbox', checked: !!c.detras, onchange: (ev) => { if (ev.target.checked) c.detras = true; else delete c.detras; tocado(); } }), 'Detrás de la persona'));
    }
    if (c && g.indices.length === 1) {
      if (c.tipo === 'texto') {
        const caja = h('textarea', { value: c.texto, oninput: () => { if (caja.value.trim()) { c.texto = caja.value; delete c.tiempos; tocado(); } } });
        const marcaCon = (k, porDefecto, nombre) => h('label', { class: 'opcion' }, h('input', { type: 'checkbox', checked: !!c[k], onchange: (ev) => { if (ev.target.checked) c[k] = { ...porDefecto }; else delete c[k]; tocado(); pintarFormulario(); } }), nombre);
        partes.push(campo('Texto', caja), deslizador('Tamaño', c, 'tamano', 20, 260, 72, 1),
          h('div', { class: 'dos' }, color('Color', c, 'color', '#FFFFFF'), eleccion('Letra', c, 'fuente', [['', 'La de siempre'], ...D.fuentes.map((f) => [f, f.replace(/\.(ttf|otf|ttc)$/i, '')])], '')),
          eleccion('Cómo entra', c, 'entrada', ENTRADAS, 'fundido'),
          h('label', { class: 'opcion' }, h('input', { type: 'checkbox', checked: !!c.color2, onchange: (ev) => { if (ev.target.checked) c.color2 = '#FF2020'; else delete c.color2; tocado(); pintarFormulario(); } }), 'Degradado'),
          c.color2 ? color('Segundo color', c, 'color2', '#FF2020') : null,
          marcaCon('contorno', { color: '#000000', grosor: 4 }, 'Borde'), c.contorno ? h('div', { class: 'dos' }, color('Color del borde', c.contorno, 'color', '#000000'), deslizador('Grosor', c.contorno, 'grosor', 0, 20, 4, 1)) : null,
          marcaCon('fondo', { color: '#000000', opacidad: 0.6, margen: 24, radio: 20 }, 'Caja de fondo'), c.fondo ? h('div', { class: 'dos' }, color('Color de la caja', c.fondo, 'color', '#000000'), deslizador('Opacidad', c.fondo, 'opacidad', 0, 1, 0.6, 0.05)) : null,
          h('label', { class: 'opcion' }, h('input', { type: 'checkbox', checked: c.sombra !== false, onchange: (ev) => { c.sombra = ev.target.checked; tocado(); } }), 'Sombra'),
          deslizador('Giro (grados)', c, 'rotacion', -45, 45, 0, 1));
      }
      if (c.tipo === 'imagen' || c.tipo === 'video') {
        const opciones = c.tipo === 'imagen' ? D.imagenes : D.videos;
        partes.push(eleccion('Archivo', c, 'archivo', [...new Set([c.archivo, ...opciones])].map((a) => [a, corto(a)]), c.archivo),
          deslizador('Ancho', c, 'ancho', 0.05, 1.5, c.tipo === 'video' ? 1 : 0.5), deslizador('Opacidad', c, 'opacidad', 0, 1, 1, 0.05), deslizador('Giro (grados)', c, 'rotacion', -180, 180, 0, 1),
          eleccion('Cómo entra', c, 'entrada', ENTRADAS.filter(([v]) => v !== 'palabras'), 'fundido'));
      }
      if (c.tipo === 'zoom') partes.push(deslizador('Acercamiento', c, 'escala', 1, 3, 1.3, 0.05));
      if (c.tipo === 'color') partes.push(deslizador('Calidez', c, 'calidez', -1, 1, 0, 0.05), deslizador('Saturación', c, 'saturacion', 0, 2, 1, 0.05), deslizador('Contraste', c, 'contraste', 0.5, 1.6, 1, 0.05), deslizador('Luz', c, 'luz', -0.5, 0.5, 0, 0.02));
      if (c.tipo === 'brillo') partes.push(deslizador('Brillo', c, 'valor', -1, 1, -0.2, 0.05));
      if (c.tipo === 'desenfoque') partes.push(deslizador('Fuerza', c, 'fuerza', 1, 60, 14, 1));
      if (c.tipo === 'destello') partes.push(color('Color', c, 'color', '#FFFFFF'), deslizador('Intensidad', c, 'opacidad', 0, 1, 0.9, 0.05));
      if (c.tipo === 'sonido') partes.push(eleccion('Sonido', c, 'archivo', [...new Set([c.archivo, ...D.sonidos])].map((a) => [a, corto(a)]), c.archivo), deslizador('Volumen (dB)', c, 'db', -40, 6, -18, 1), h('div', { class: 'peq mute' }, 'El sonido solo se oye en la vista previa o en el montaje.'));
      if (c.tipo === 'propia') {
        const caja = h('textarea', { class: 'codigo', value: JSON.stringify(c.datos || {}, null, 1), onchange: () => { try { c.datos = JSON.parse(caja.value); tocado(); } catch { aviso('Los datos no son un JSON válido', 'amar'); } } });
        partes.push(h('div', { class: 'peq mute' }, `Animación «${c.codigo}». Puedes cambiar sus segundos y sus datos; el dibujo se pide a Claude.`), campo('Datos', caja));
      }
    } else if (c) partes.push(h('div', { class: 'peq mute' }, 'Es un acercamiento animado: puedes moverlo en el tiempo, cambiar el punto al que acerca (arrastrando) o borrarlo.'));
    partes.push(h('div', { class: 'fila' },
      g.tipo !== 'corte' && g.indices.length === 1 ? boton('Duplicar', () => { const copia = structuredClone(c); datos.capas.splice(g.indices[0] + 1, 0, copia); sel = { tipo: copia.tipo, indices: [g.indices[0] + 1] }; tocado(); pintarFormulario(); }) : null,
      boton('Borrar', () => { if (g.tipo === 'corte') datos.cortes.splice(g.corte, 1); else for (const i of [...g.indices].reverse()) datos.capas.splice(i, 1); sel = null; tocado(); pintarFormulario(); }, { class: 'peligro' })));
    cambiar(formulario, partes);
  }

  function nueva(tipo) {
    const t0 = r2(t), t1 = r2(Math.min(D.video.dur, t + 3));
    if (t1 - t0 < 0.1) return aviso('Elige un momento antes del final', 'amar');
    if (tipo === 'corte') { datos.cortes.push([t0, r2(Math.min(D.video.dur, t + 1))]); sel = { tipo: 'corte', corte: datos.cortes.length - 1, indices: [] }; tocado(); return pintarFormulario(); }
    const plantillas = {
      texto: { texto: 'Escribe aquí', x: 0.5, y: 0.2, tamano: 80, color: '#FFFFFF', contorno: { color: '#000000', grosor: 4 } },
      imagen: { archivo: D.imagenes[0], x: 0.5, y: 0.3, ancho: 0.4 }, video: { archivo: D.videos[0], x: 0.5, y: 0.5, ancho: 0.6 },
      zoom: { escala: 1.3, x: 0.5, y: 0.4 }, color: { calidez: 0.35, saturacion: 1.1, contraste: 1.05 }, blanco_y_negro: {}, desenfoque: { fuerza: 14 },
      sonido: { archivo: D.sonidos[0], db: -18 },
    };
    const p = plantillas[tipo];
    if ('archivo' in p && !p.archivo) return aviso(tipo === 'imagen' ? 'Sube primero una imagen en Cliente → Estilo' : 'No hay archivos disponibles para esto', 'amar');
    const capa = { tipo, t0, ...(tipo === 'sonido' ? {} : { t1 }), ...p };
    // los cambios de color y de encuadre van debajo de textos e imágenes
    const donde = ['color', 'zoom', 'blanco_y_negro', 'desenfoque'].includes(tipo) ? 0 : datos.capas.length;
    datos.capas.splice(donde, 0, capa);
    sel = { tipo, indices: [donde] };
    tocado(); pintarFormulario();
  }

  async function montar(previa) {
    if (!sucio && !previa) return aviso('No has cambiado nada', 'amar');
    await post('/api/trabajos', { tipo: 'capas', video: vid, version, capas: datos, previa });
    sucio = false; estado.textContent = '';
    D = null;                       // al volver se lee de nuevo lo que haya
    alMontar();
  }

  async function abrir(v, momento = 0, forzar = false) {
    const nombre = v?.nombre;
    cuerpo.hidden = !nombre; vacio.hidden = !!nombre;
    if (!nombre) return;
    if (D && !forzar && (nombre === version || sucio)) {
      if (nombre !== version) aviso(`Sigues editando «${corto(version)}». Monta o deshaz esos cambios para pasar a otra versión.`, 'amar');
      return;
    }
    estado.textContent = 'Cargando…';
    const r = await get(`${base}/editor?version=${e(nombre)}`);
    if (parado) return;
    D = r; version = nombre; datos = structuredClone(r.capas); sel = null; sucio = false;
    barra.max = r.video.dur;
    marco.style.width = `min(100cqw, calc(100cqh * ${r.video.ancho / r.video.alto}))`;
    marco.style.height = `min(100cqh, calc(100cqw / ${r.video.ancho / r.video.alto}))`;
    titulo.textContent = `Editando sobre «${corto(nombre)}». Montar crea una versión nueva; esta no se toca.`;
    cambiar(anadir, h('span', { class: 'peq mute' }, 'Añadir en este momento:'),
      ['texto', 'imagen', 'video', 'zoom', 'color', 'blanco_y_negro', 'desenfoque', 'sonido', 'corte'].map((k) => boton(NOMBRES[k], () => nueva(k), { class: 'mini' })));
    pintarLista(); pintarFormulario(); ponerMira(); irA(momento);
    estado.textContent = '';
  }

  const salir = (ev) => { if (sucio) { ev.preventDefault(); ev.returnValue = ''; } };
  addEventListener('beforeunload', salir);

  return { el, abrir: (v, momento) => abrir(v, momento).catch(fallo), detener: () => { parado = true; clearTimeout(pendiente); removeEventListener('beforeunload', salir); } };
}
