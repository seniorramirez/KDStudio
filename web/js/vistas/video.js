// Un video: revisar fotograma a fotograma, pedir cambios, opciones de montaje e historial.
import { pedirImagen } from './imagen-ia.js';
import { get, post, put, patch, q, e } from '../api.js';
import { h, cambiar, boton, campo, selector, aviso, confirmar, migas, pestanas, zonaSubida, fallo, bloque } from '../ui.js';
import { crearReproductor } from '../reproductor/player.js';
import { crearLinea } from '../reproductor/linea-tiempo.js';
import { panelTrabajo, chipEstado, activo } from '../trabajos.js';
import { crearEditor } from './capas.js';
import { crearMuestras } from './muestras.js';

const corto = (n) => n.replace(/^.*\//, '').replace(/^FINAL - /, '').replace(/\.(mp4|mov|m4v|mkv|webm)$/i, '');
const enT = (lista, t) => (lista || []).filter((x) => x.t0 != null && t >= x.t0 && t < x.t1);

// En qué fila de la línea de tiempo va cada cosa que hay en pantalla.
const FILA = { texto: 'texto', tarjeta: 'texto', gancho: 'texto', imagen: 'imagen', video: 'imagen', propia: 'animacion', zoom: 'zoom', color: 'efecto',
  brillo: 'efecto', desenfoque: 'efecto', destello: 'efecto', barrido: 'efecto', blanco_y_negro: 'efecto', 'blanco y negro': 'efecto', sonido: 'sonido', efecto: 'sonido' };

function repartir(graficos) {
  const grupos = { texto: [], imagen: [], animacion: [], graf: [], zoom: [], efecto: [], sonido: [] };
  for (const g of graficos) {
    const fila = FILA[g.tipo] || 'graf';
    const nombre = String(g.texto || g.tipo || g.id).replace(/\s+/g, ' ').replace(/^.*\//, '');
    grupos[fila].push({ t0: g.t0, t1: g.t1, clase: 'b-' + fila, texto: fila === 'efecto' ? g.tipo.replace(/_/g, ' ') : nombre, titulo: `${g.tipo}: ${nombre}` });
  }
  // un acercamiento animado llega como decenas de tramos pegados: se enseña como un solo bloque
  const unidos = [];
  for (const z of grupos.zoom.sort((a, b) => a.t0 - b.t0)) {
    const ultimo = unidos[unidos.length - 1];
    if (ultimo && z.t0 - ultimo.t1 < 0.15) { ultimo.t1 = Math.max(ultimo.t1, z.t1); ultimo.pasos += 1; } else unidos.push({ ...z, pasos: 1 });
  }
  grupos.zoom = unidos.map((z) => ({ ...z, texto: 'zoom', titulo: z.pasos > 1 ? `zoom animado (${z.pasos} pasos)` : 'zoom' }));
  return grupos;
}

const recordado = (k) => { try { return localStorage.getItem(k); } catch { return null; } };
const recordar = (k, v) => { try { localStorage.setItem(k, v); } catch { /* sin almacenamiento */ } };
const megas = (b) => `${(b / 1048576).toFixed(0)} MB`;

export async function vista(el, [vid, tabInicial = 'revisar', versionInicial]) {
  let I = await get(`/api/videos/${e(vid)}`);
  let version = null, rango = null, panel = null, parado = false, verHechas = false;
  const base = `/api/videos/${e(vid)}`;
  migas(['Clientes', '#/'], [I.cliente.nombre, `#/cliente/${I.cliente.id}`], [I.titulo]);

  const vivas = () => I.versiones.filter((v) => !v.error);
  const dato = (nombre) => I.versiones.find((v) => v.nombre === nombre);
  const ctxDe = (v) => I.contextos[v?.nombre] || { subtitulos: [], palabras: [], graficos: [], escenas: [], ocultar_subs: [], cara: null };
  function contexto(t) {
    const c = ctxDe(version), oculto = (c.ocultar_subs || []).some(([a, b]) => t >= a && t < b);
    const sub = enT(c.subtitulos, t)[0], pal = enT(c.palabras, t)[0];
    return { subtitulo: sub ? sub.texto : null, subtitulo_oculto: !!(sub && oculto), clave: !!sub?.clave, palabra: pal ? pal.w : null,
      graficos: enT(c.graficos, t), escenas: enT(c.escenas, t), cara: c.cara };
  }

  // ------------------------------------------------------------ revisar
  const guias = h('input', { type: 'checkbox', onchange: () => R.dibujar() });
  const R = crearReproductor({
    alCambiar: (t) => { L.cabeza(t); pintaContexto(t); },
    guias: (t) => (guias.checked && version ? { cara: ctxDe(version).cara, graficos: contexto(t).graficos } : null),
    alDibujar: () => lateral.elegir('nota'),
  });
  const L = crearLinea({
    pistas: [['sub', 'Subtítulos'], ['texto', 'Textos'], ['imagen', 'Imágenes'], ['animacion', 'Animaciones'], ['graf', 'Gráficos'],
      ['zoom', 'Zoom'], ['efecto', 'Efectos'], ['sonido', 'Sonidos'], ['esc', 'Escenas'], ['notas', 'Notas']],
    alIr: (t) => R.ir(R.fDe(t)),
    alRango: (r) => { ponRango(r); alcance('tramo'); },
  });
  const selVersion = h('select', { onchange: (ev) => ponVersion(ev.target.value) });
  const selB = h('select', { onchange: (ev) => { const v = dato(ev.target.value); R.comparar(v?.medio, v, v ? 'B · ' + corto(v.nombre) : ''); } });

  const pContexto = h('div', { class: 'panel' });
  const radios = Object.fromEntries([['fotograma', 'Solo este fotograma'], ['tramo', 'Un tramo'], ['todo', 'Todo el video']].map(([id, t]) =>
    [id, { input: h('input', { type: 'radio', name: 'alcance', value: id, checked: id === 'fotograma' }), texto: t }]));
  const alcance = (a) => (radios[a].input.checked = true);
  const txtRango = h('span', { class: 'mute peq' }, 'sin tramo');
  function ponRango(r) { rango = r; L.rango(r); txtRango.textContent = r ? `${r[0].toFixed(2)} – ${r[1].toFixed(2)} s` : 'sin tramo'; }
  const inicio = () => { const t = R.tDe(R.S.f); ponRango([t, rango ? Math.max(t, rango[1]) : t]); alcance('tramo'); };
  const fin = () => { const t = R.tDe(R.S.f); ponRango([rango ? Math.min(t, rango[0]) : t, t]); alcance('tramo'); };
  const txtNota = h('textarea', { placeholder: '¿Qué hay que cambiar? Ej.: «sube este texto 40 px», «cambia esta foto», «aquí corta 0,2 s antes»…' });
  const bGuardar = boton('Guardar nota (Ctrl+Enter)', guardarNota, { class: 'pri' });
  const pNota = h('div', { class: 'panel', hidden: true }, R.barraDibujo(), h('div', { class: 'mute peq' }, 'Dibuja sobre el fotograma. Las marcas se guardan con la nota.'),
    h('h3', null, '¿Hasta dónde llega el cambio?'), h('div', { class: 'fila' }, Object.values(radios).map((r) => h('label', { class: 'opcion' }, r.input, r.texto))),
    h('div', { class: 'fila' }, boton('Inicio = ahora (I)', inicio), boton('Fin = ahora (O)', fin), txtRango), txtNota, h('div', { class: 'fila' }, bGuardar));
  const listaNotas = h('div', { class: 'lista' });
  const pNotas = h('div', { class: 'panel', hidden: true },
    h('label', { class: 'opcion' }, h('input', { type: 'checkbox', onchange: (ev) => { verHechas = ev.target.checked; pintaNotas(); } }), 'ver también las hechas'), listaNotas,
    boton('Pedir a Claude que las aplique →', () => elegirTab('pedir'), { class: 'pri' }));
  const pComparar = h('div', { class: 'panel', hidden: true }, campo('Versión B (se muestra en el mismo segundo)', selB), h('p', { class: 'mute peq' }, 'Útil para ver qué cambió entre dos versiones.'));
  const panelesLat = { contexto: pContexto, nota: pNota, notas: pNotas, comparar: pComparar };
  const lateral = pestanas([['contexto', 'Contexto'], ['nota', 'Nueva nota'], ['notas', 'Notas'], ['comparar', 'Comparar']], 'contexto',
    (id) => Object.entries(panelesLat).forEach(([k, p]) => (p.hidden = k !== id)));
  lateral.el.classList.add('segmentada');
  const elegirLateral = lateral.elegir;
  lateral.elegir = (id) => { elegirLateral(id, false); Object.entries(panelesLat).forEach(([k, p]) => (p.hidden = k !== id)); };
  const revisor = h('div', { class: 'revisor' }, R.el,
    h('aside', { class: 'lateral' }, lateral.el, Object.values(panelesLat),
      h('div', { class: 'atajos' }, '← → fotograma · Mayús ±10 · Espacio reproducir · I/O tramo · B caja · F flecha · P punto · Esc soltar')),
    L.el);
  const sinVideo = h('div', { class: 'pagina', hidden: true }, h('div', { class: 'hueco' }, 'Este video todavía no tiene nada que revisar. Elige su toma en «Montaje» y pide la primera edición en «Pedir cambios».'));

  function pintaContexto(t) {
    if (!version) return;
    const c = contexto(t), f = R.S.f;
    const notas = I.notas.filter((n) => n.estado !== 'borrada' && n.version === version.nombre && (n.alcance === 'todo' || (n.alcance === 'fotograma' ? n.fotograma === f : t >= n.rango[0] && t <= n.rango[1])));
    const nada = (t2) => h('div', { class: 'vacio' }, t2);
    cambiar(pContexto,
      h('div', null, h('h3', null, 'Ahora'), h('div', { class: 'item' }, h('b', null, t.toFixed(3) + ' s'), ` · fotograma ${f}`, h('div', { class: 'mute peq' }, `${corto(version.nombre)} · ${version.ancho}×${version.alto}${version.modo ? ' · ' + version.modo : ''}`))),
      version.modo ? null : h('div', { class: 'peq mute' }, 'No sé a qué línea de tiempo corresponde esta versión, así que no muestro subtítulos ni gráficos.'),
      h('div', null, h('h3', null, 'Se dice'), c.palabra ? h('p', { class: 'cita' }, `«${c.palabra}»`) : nada('silencio')),
      h('div', null, h('h3', null, 'Subtítulo'), c.subtitulo ? h('div', { class: 'item' }, c.clave ? h('b', null, c.subtitulo) : c.subtitulo, c.clave ? h('span', { class: 'chip' }, 'clave') : null, c.subtitulo_oculto ? h('span', { class: 'chip' }, 'oculto por un gráfico') : null) : nada('ninguno')),
      h('div', null, h('h3', null, 'En pantalla'), [...c.graficos, ...c.escenas.map((x) => ({ ...x, id: x.escena }))].map((g) => h('div', { class: 'item' }, h('span', { class: 'chip azul' }, g.tipo || 'escena'), ' ', h('b', null, g.id), h('div', null, g.texto || ''), h('div', { class: 'mute peq' }, `${(+g.t0).toFixed(2)}–${(+g.t1).toFixed(2)} s`))), c.graficos.length + c.escenas.length ? null : nada('nada')),
      h('div', null, h('h3', null, 'Notas que afectan a este fotograma'), notas.length ? notas.map((n) => h('div', { class: 'item' }, h('b', null, `#${n.id} `), h('span', { class: 'estado-nota ' + n.estado }, n.estado), h('div', null, n.texto))) : nada('ninguna')));
  }

  function pintaPistas() {
    if (!version) return;
    const c = ctxDe(version);
    const grupos = repartir(c.graficos);
    L.pintar('sub', c.subtitulos.map((s) => ({ ...s, clase: 'b-sub' + (s.clave ? ' clave' : '') })));
    L.mostrar('sub', c.subtitulos.length > 0);
    for (const [id, lista] of Object.entries(grupos)) { L.pintar(id, lista); L.mostrar(id, lista.length > 0); }
    L.pintar('esc', c.escenas.map((x) => ({ t0: x.t0, t1: x.t1, clase: 'b-esc', texto: `${x.escena} · ${x.texto || x.tipo}` })));
    L.mostrar('esc', c.escenas.length > 0);
    L.pintar('notas', I.notas.filter((n) => n.estado !== 'borrada' && n.version === version.nombre).map((n) => {
      const x = n.alcance === 'todo' ? [0, version.dur] : n.alcance === 'tramo' ? n.rango : [n.t, n.t + 1 / version.fps];
      return { t0: x[0], t1: x[1], clase: 'b-nota' + (n.estado === 'hecha' ? ' hecha' : ''), texto: '#' + n.id, titulo: `#${n.id} · ${n.texto}` };
    }));
    const pend = I.notas.filter((n) => n.estado === 'pendiente').length;
    lateral.texto('notas', `Notas${pend ? ` (${pend})` : ''}`);
  }

  function pintaNotas() {
    const ns = I.notas.filter((n) => n.estado !== 'borrada' && (verHechas || n.estado === 'pendiente')).slice().reverse();
    const irA = async (n) => { if (dato(n.version) && n.version !== version?.nombre) await ponVersion(n.version); R.ir(n.fotograma); };
    const estado = async (n, nuevo) => { Object.assign(n, await patch(`${base}/notas/${n.id}`, { estado: nuevo })); pintaNotas(); pintaPistas(); pintaContexto(R.tDe(R.S.f)); };
    cambiar(listaNotas, ns.length ? ns.map((n) => h('div', { class: 'nota ' + n.estado },
      n.captura ? h('img', { alt: 'Captura de la nota', src: `${base}/captura?n=${e(n.captura)}`, onclick: () => irA(n).catch(fallo) }) : h('span'),
      h('div', null, h('div', null, h('b', null, `#${n.id} `), h('span', { class: 'estado-nota ' + n.estado }, n.estado)),
        h('div', { class: 'mute peq' }, `${corto(n.version)} · f${n.fotograma} · ${n.t.toFixed(2)} s · ${n.alcance === 'tramo' ? n.rango[0].toFixed(2) + '–' + n.rango[1].toFixed(2) + ' s' : n.alcance}`),
        h('div', null, n.texto),
        h('div', { class: 'fila' }, boton('Ir', () => irA(n), { class: 'mini' }), boton(n.estado === 'hecha' ? 'Pendiente' : 'Hecha', () => estado(n, n.estado === 'hecha' ? 'pendiente' : 'hecha'), { class: 'mini' }),
          boton('Borrar', async () => { if (await confirmar('Borrar nota', `¿Borrar la nota #${n.id}?`, 'Borrar')) await estado(n, 'borrada'); }, { class: 'mini peligro' })))))
      : h('div', { class: 'vacio' }, 'No hay notas pendientes. Ve al fotograma, dibuja y escribe en «Nueva nota».'));
  }

  async function guardarNota() {
    if (!version) return;
    const texto = txtNota.value.trim();
    if (!texto) { aviso('Escribe qué hay que cambiar', 'amar'); txtNota.focus(); return; }
    const a = Object.values(radios).find((r) => r.input.checked).input.value;
    R.pausa();
    const t = R.tDe(R.S.f);
    if (a === 'tramo' && !rango) return aviso('Marca el tramo con Inicio/Fin (I y O)', 'amar');
    const n = await post(`${base}/notas`, { version: version.nombre, fotograma: R.S.f, alcance: a, rango: a === 'tramo' ? rango : a === 'todo' ? [0, version.dur] : [t, t],
      texto, formas: R.S.formas, contexto: contexto(t), captura: await R.captura() });
    I.notas.push(n); txtNota.value = ''; R.limpiar(); R.quitarHerramienta(); ponRango(null); alcance('fotograma');
    pintaNotas(); pintaPistas(); pintaContexto(t); aviso(`Nota #${n.id} guardada`);
  }

  async function ponVersion(nombre) {
    const v = dato(nombre);
    if (!v || v.error) return;
    version = v; selVersion.value = nombre;
    L.cargar(v.medio, v);
    pintaPistas(); ponRango(null);
    await R.cargar(v.medio, v, 'A · ' + corto(nombre));
    pintaPistas(); pintaNotas();
  }

  function llenarVersiones() {
    const opciones = () => vivas().map((v) => [v.nombre, `${corto(v.nombre)}${v.descartada ? ' (descartada)' : ''} · ${v.modificado}`]);
    cambiar(selVersion, opciones().map(([v, t]) => h('option', { value: v }, t)));
    cambiar(selB, h('option', { value: '' }, '— ninguna —'), opciones().map(([v, t]) => h('option', { value: v }, t)));
    if (version) selVersion.value = version.nombre;
  }
  const preferida = () => vivas().filter((v) => !v.descartada).pop() || vivas().pop();

  // ------------------------------------------------------------ pedir cambios
  const pPedir = h('div', { class: 'pagina estrecha' });
  let panelImagen = null;
  let marcadas = null;
  async function pintaPedir() {
    panel?.detener(); panel = null;
    const pendientes = I.notas.filter((n) => n.estado === 'pendiente');
    marcadas = new Set(pendientes.map((n) => n.id));
    const primera = !vivas().some((v) => v.modo !== 'toma');
    const zonaPanel = h('div', { class: 'col' });
    const todos = (await get(`/api/trabajos?video=${e(vid)}`)).filter((j) => j.tipo !== 'muestra');   // las muestras van en «Estilos»
    if (parado) return;
    // las imágenes van aparte: pedirlas no impide pedir cambios al video
    const lista = todos.filter((j) => j.tipo !== 'imagen');
    const imagen = todos.find((j) => j.tipo === 'imagen' && j.estado !== 'cancelado');
    panelImagen?.detener(); panelImagen = imagen ? panelTrabajo(imagen.id, () => refrescar().catch(fallo)) : null;
    const ocupado = lista.find((j) => activo(j) || ['pregunta', 'aprobacion'].includes(j.estado));
    const mostrar = (id) => { panel?.detener(); panel = panelTrabajo(id, () => refrescar().catch(fallo)); cambiar(zonaPanel, panel.el); };
    // al volver a pintar, el trabajo recién creado es el que está activo y se muestra solo
    const enviar = async (cuerpo) => { await post('/api/trabajos', { video: vid, previa: cuerpo.tipo === 'ajuste' && quierePrevia.checked, ...cuerpo }); pintaPedirTexto.value = ''; await pintaPedir(); };
    const texto = pintaPedirTexto;
    const estilos = I.cliente.estilos || [];
    const estilo = selector(estilos.map((x) => [x.id, x.nombre + (x.defecto ? ' (por defecto)' : '')]), recordado(`estilo:${vid}`) && estilos.some((x) => x.id === recordado(`estilo:${vid}`)) ? recordado(`estilo:${vid}`) : (estilos.find((x) => x.defecto) || estilos[0])?.id,
      { onchange: () => recordar(`estilo:${vid}`, estilo.value) });
    const campoEstilo = estilos.length > 1 ? campo('Estilo', estilo, 'La skill que seguirá Claude. Para compararlos antes, usa la pestaña «Estilos».') : null;
    const conEstilo = (cuerpo) => (estilos.length ? { ...cuerpo, skill: estilo.value } : cuerpo);
    let formulario;
    if (ocupado) formulario = h('div', { class: 'alerta' }, 'Hay un trabajo en marcha o esperando tu respuesta para este video. Míralo abajo.');
    else if (primera) {
      const modo = selector([['completo', 'Toma cruda: cortar, subtitular y montar'], ['ajuste', 'Toma ya editada: sonido, color y lo que pidas encima']], 'completo');
      formulario = h('div', { class: 'caja' }, h('h2', null, 'Primera edición'),
        I.cliente.motor !== 'descargandolo' ? h('div', { class: 'alerta' }, 'La primera edición automática solo está disponible en el motor Descargándolo. Con Codex, pide ajustes sobre un video ya montado.') : null,
        I.toma_ok ? h('div', { class: 'mute' }, 'Toma: ' + I.toma) : h('div', { class: 'alerta' }, 'Falta la toma: elígela en «Montaje».'),
        campo('Tipo de edición', modo), campoEstilo, campo('Indicaciones (opcional)', texto), h('div', { class: 'fila' }, boton('Editar con Claude', () => enviar(conEstilo({ tipo: 'primera_edicion', modo: modo.value, pedido: texto.value })), { class: 'pri' }),
          estilos.length ? boton('Comparar estilos antes', () => elegirTab('estilos')) : null));
    } else {
      formulario = h('div', { class: 'caja' }, h('h2', null, 'Pedir cambios'),
        h('div', { class: 'mute peq' }, `Sobre la versión: ${version ? corto(version.nombre) : '—'} (cámbiala en «Revisar»).`),
        campoEstilo, texto,
        zonaSubida('Adjuntar una imagen o una fuente para este pedido (opcional)', '.png,.jpg,.jpeg,.webp,.ttf,.otf,.ttc',
          (f) => `/api/clientes/${e(I.cliente.id)}/archivos?${q({ destino: /\.(ttf|otf|ttc)$/i.test(f.name) ? 'tipografia' : 'imagen', nombre: f.name })}`,
          (r) => {
            const tipo = /\.(ttf|otf|ttc)$/i.test(r.nombre) ? 'la fuente' : 'la imagen';
            texto.value = `${texto.value.trimEnd()}${texto.value.trim() ? '\n' : ''}Usa ${tipo} «${r.nombre}».`;
          }),
        pendientes.length ? h('div', null, h('h3', null, 'Notas pendientes a aplicar'), pendientes.map((n) => h('label', { class: 'opcion item' }, h('input', { type: 'checkbox', checked: true, onchange: (ev) => (ev.target.checked ? marcadas.add(n.id) : marcadas.delete(n.id)) }),
          h('span', null, h('b', null, `#${n.id} `), n.texto, h('span', { class: 'mute peq' }, ` · ${corto(n.version)} · ${n.t.toFixed(2)} s`))))) : h('div', { class: 'vacio' }, 'No hay notas pendientes: escribe el cambio arriba o marca notas en «Revisar».'),
        h('label', { class: 'opcion' }, quierePrevia, 'Ver antes una vista previa rápida (cuando solo cambian textos, imágenes o efectos encima)'),
        h('div', { class: 'fila' }, boton('Aplicar con Claude', () => enviar(conEstilo({ tipo: 'ajuste', version: version?.nombre, pedido: texto.value, notas: [...marcadas] })), { class: 'pri' }),
          estilos.length ? boton('Implementar todo lo posible del estilo', () => enviar(conEstilo({ tipo: 'ajuste', toda_la_skill: true, version: version?.nombre, pedido: texto.value, notas: [...marcadas] })),
            { title: 'Claude aplica todos los efectos del estilo elegido que pueda, sin preguntar' }) : null,
          h('span', { class: 'mute peq' }, 'Claude edita una copia, la aplicación valida y monta una versión nueva. Los videos anteriores no se pisan.')));
    }
    const zonaImagen = h('div', { class: 'caja' }, h('h2', null, 'Imagen con IA'),
      h('p', { class: 'mute peq' }, 'Codex la genera para este video. Cuando la aceptes, pídele a Claude que la ponga o añádela en «Editar capas».'),
      h('div', { class: 'fila' }, boton('Crear imagen con IA', () => pedirImagen({ destino: 'video', video: vid }, { alCrear: pintaPedir }))), panelImagen?.el);
    cambiar(pPedir, formulario, zonaPanel, zonaImagen);
    const ver = ocupado || lista[0];
    if (ver) mostrar(ver.id);
  }
  const quierePrevia = h('input', { type: 'checkbox', checked: recordado('previa') === '1', onchange: (ev) => recordar('previa', ev.target.checked ? '1' : '0') });
  const pintaPedirTexto = h('textarea', { placeholder: 'Ej.: «pon el texto “Oferta” arriba del segundo 6 al 9», «acerca la cámara cuando dice el precio», «quita del segundo 20 al 22», «la música más baja»…' });

  // ------------------------------------------------------------ montaje
  const pMontaje = h('div', { class: 'pagina' });
  function pintaMontaje() {
    const r = structuredClone(I.receta);
    const motor = I.cliente.motor;
    const partes = [];
    const toma = selector([['', '— sin toma —'], ...I.tomas], I.toma_ok ? I.toma : '');
    let acciones = null;
    partes.push(bloque('Toma original', 'El video grabado del que se parte.',
      I.toma_ok ? null : h('div', { class: 'alerta' }, I.toma ? `La toma «${I.toma}» no está dentro de la carpeta del cliente. Elige o sube una.` : 'Este video no tiene toma asignada.'),
      h('div', { class: 'fila' }, toma, boton('Usar esta toma', async () => { await post(`${base}/toma`, { nombre: toma.value }); aviso('Toma actualizada'); await refrescar(); pintaMontaje(); })),
      zonaSubida('Subir otra toma', 'video/*,.mov,.mkv', (f) => `/api/clientes/${e(I.cliente.id)}/archivos?${q({ destino: 'toma', nombre: f.name })}`, async (x) => { await post(`${base}/toma`, { nombre: x.nombre }); await refrescar(); pintaMontaje(); })));
    if (motor === 'descargandolo') {
      const controles = [];
      const texto = (obj, k, nombre, ayuda) => { const c = h('input', { type: 'text', value: obj[k] ?? '' }); controles.push(() => (obj[k] = c.value.trim())); return campo(nombre, c, ayuda); };
      const numero = (obj, k, nombre) => { const c = h('input', { type: 'number', step: '0.1', min: '0', value: obj[k] ?? 0 }); controles.push(() => (obj[k] = Number(c.value) || 0)); return campo(nombre, c); };
      const casilla = (obj, k, nombre) => { const c = h('input', { type: 'checkbox', checked: !!obj[k] }); controles.push(() => (obj[k] = c.checked)); return h('label', { class: 'opcion' }, c, nombre); };
      const musica = (obj) => { const s = selector([['', 'Sin música'], ['auto:lofi', 'Automática · lofi'], ['auto:synthwave', 'Automática · synthwave'], ...I.musica.map((m) => [m, m])], obj.musica); controles.push(() => (obj.musica = s.value)); return campo('Música', s); };
      const modo = selector([['completo', 'Completo: cortes, subtítulos y gráficos'], ['ajuste', 'Ajuste: toma ya editada']], r.modo, { onchange: () => ver() });
      const a = r.ajuste, c = r.completo;
      const bAjuste = h('div', { class: 'col' }, h('div', { class: 'dos' }, musica(a), numero(a, 'desde', 'Segundo de la canción'), texto(a, 'bn', 'Blanco y negro (segundos)', 'Ej.: 2.25-4.42'),
        (() => { const s = selector([['auto', 'Automáticos'], ['archivo', 'Mi lista'], ['no', 'Sin efectos']], a.efectos); controles.push(() => (a.efectos = s.value)); return campo('Efectos de sonido', s); })()), casilla(a, 'limpiar_voz', 'Limpiar la voz (Demucs; más lento)'));
      const bCompleto = h('div', { class: 'col' }, h('div', { class: 'dos' }, musica(c), texto(c, 'quitar', 'Frases que se quitan', 'Números de frases.txt: 2,5,7-9'), texto(c, 'quitar_tiempos', 'Tramos de la toma que se quitan', 'Ej.: 31.2-33'),
        texto(c, 'claves', 'Palabras clave', 'Separadas por comas'), texto(c, 'corregir', 'Correcciones', 'mal=bien'), texto(c, 'ocultar', 'Sin subtítulo en', 'Ej.: 0-2.2'), texto(c, 'telefono', 'Voz de teléfono en', 'Ej.: 44.4-48.6'), texto(c, 'lut', 'LUT .cube (ruta en la carpeta del cliente)')));
      const bPortada = bloque('Miniatura', 'La portada del reel.', casilla(c.portada, 'usar', 'Ponerla en el primer fotograma'), h('div', { class: 'dos' }, texto(c.portada, 'lineas', 'Título (líneas separadas con |)', 'Si lo cambias se genera una nueva'), texto(c.portada, 'etiqueta', 'Etiqueta'), texto(c.portada, 'sub', 'Subtítulo'), numero(c.portada, 'fotograma', 'Segundo para recortarte')), casilla(c.portada, 'recortar', 'Recortarme automáticamente (necesita rembg)'));
      function ver() { bAjuste.hidden = modo.value !== 'ajuste'; bCompleto.hidden = bPortada.hidden = modo.value !== 'completo'; }
      ver();
      const guardar = async () => { controles.forEach((f) => f()); r.modo = modo.value; await put(`${base}/receta`, r); I.receta = r; };
      partes.push(bloque('Opciones de montaje', 'Cómo se corta y se mezcla.',
        I.receta.confirmada ? null : h('div', { class: 'alerta' }, 'Estas opciones se dedujeron de los archivos del video. Revísalas (sobre todo la música) antes del primer montaje: la skill no las guardaba.'),
        campo('Modo', modo), bAjuste, bCompleto), bPortada);
      acciones = h('div', { class: 'fila derecha' }, boton('Guardar', async () => { await guardar(); aviso('Opciones guardadas'); pintaMontaje(); }),
        boton('Guardar y montar versión nueva', async () => { await guardar(); await post('/api/trabajos', { tipo: 'render', video: vid }); elegirTab('pedir'); }, { class: 'pri' }));
    } else {
      partes.push(bloque('Montaje (Codex)', null, h('div', { class: 'alerta' }, 'El montaje Codex no se ha podido verificar: las órdenes salen de la guía técnica. Pruébalo sobre una copia.'),
        h('div', { class: 'fila' }, boton('Montar versión nueva', async () => { await post('/api/trabajos', { tipo: 'render', video: vid }); elegirTab('pedir'); }, { class: 'pri' }))));
    }
    cambiar(pMontaje, h('div', { class: 'bloques' }, partes), acciones);
  }

  // ------------------------------------------------------------ historial
  const pHistorial = h('div', { class: 'pagina estrecha' });
  let panelHist = null;
  async function pintaHistorial() {
    panelHist?.detener(); panelHist = null;
    const lista = await get(`/api/trabajos?video=${e(vid)}`);
    if (parado) return;
    const detalle = h('div');
    cambiar(pHistorial,
      h('section', { class: 'col' }, h('div', { class: 'fila' }, h('h2', null, 'Versiones'), h('span', { class: 'esp' }),
        boton('Abrir carpeta', () => post(`${base}/abrir`, {}), { class: 'mini plano' }), boton('Liberar espacio', liberar, { class: 'mini plano' })),
      vivas().filter((v) => v.modo !== 'toma').length ? h('div', { class: 'listado' }, vivas().filter((v) => v.modo !== 'toma').slice().reverse().map((v) => h('div', { class: 'renglon' },
        h('div', { class: 'principal' }, h('b', null, corto(v.nombre)), h('div', { class: 'mute peq' }, `${v.modificado} · ${v.dur.toFixed(2)} s ${v.modo ? '· ' + v.modo : ''}`)),
        v.capas ? h('span', { class: 'chip' }, `${v.capas} capa(s)`) : null, v.descartada ? h('span', { class: 'chip mal' }, 'descartada') : null,
        boton('Ver', async () => { elegirTab('revisar'); await ponVersion(v.nombre); }, { class: 'mini' }),
        h('a', { class: 'boton mini plano', href: `${base}/descargar?n=${e(v.nombre)}`, download: '' }, 'Descargar'),
        boton('Mostrar', () => post(`${base}/abrir`, { nombre: v.nombre }), { class: 'mini plano', title: 'Abrir la carpeta con este video seleccionado' }),
        boton(v.descartada ? 'Recuperar' : 'Descartar', async () => { await post(`${base}/versiones`, { nombre: v.nombre, descartada: !v.descartada }); await refrescar(); await pintaHistorial(); }, { class: 'mini plano' })))) : h('div', { class: 'vacio' }, 'Sin versiones todavía.')),
      h('section', { class: 'col' }, h('h2', null, 'Trabajos'), lista.length ? h('div', { class: 'listado' }, lista.map((j) => h('div', { class: 'renglon' },
        h('div', { class: 'principal' }, h('b', null, j.titulo), h('div', { class: 'mute peq' }, j.creado.slice(0, 16))), chipEstado(j.estado),
        boton('Detalle', () => { panelHist?.detener(); panelHist = panelTrabajo(j.id, () => refrescar().then(pintaHistorial).catch(fallo)); cambiar(detalle, panelHist.el); }, { class: 'mini plano' })))) : h('div', { class: 'vacio' }, 'Aún no se ha pedido nada.')),
      detalle);
  }

  async function liberar() {
    const { archivos } = await get(`${base}/limpieza`);
    if (!archivos.length) return aviso('No hay nada que liberar. Descarta primero las versiones que no quieras.', 'amar');
    const total = archivos.reduce((s, a) => s + a.bytes, 0);
    const texto = h('span', null, `Se mandan a la papelera ${archivos.length} archivo(s), ${megas(total)}. Podrás recuperarlos; el disco se libera al vaciar la papelera.`,
      h('ul', null, archivos.map((a) => h('li', { class: 'peq' }, `${corto(a.nombre)} — ${a.motivo}, ${megas(a.bytes)}`))));
    if (!(await confirmar('Liberar espacio', texto, 'Mandar a la papelera'))) return;
    const r = await post(`${base}/limpieza`, { nombres: archivos.map((a) => a.nombre) });
    aviso(`En la papelera: ${r.quitados} archivo(s), ${megas(r.bytes)}`);
    if (version && archivos.some((a) => a.nombre === version.nombre)) version = null;
    await refrescar(); await pintaHistorial();
  }

  // ------------------------------------------------------------ editor de capas
  const editor = crearEditor({
    vid,
    alMontar: () => elegirTab('pedir'),
  });

  // ------------------------------------------------------------ muestras de estilos
  const muestras = crearMuestras({ vid, datos: () => I, alUsar: () => elegirTab('pedir') });

  // ------------------------------------------------------------ pestañas
  const barraVersion = h('div', { class: 'fila' }, h('label', { class: 'mute' }, 'Versión ', selVersion), h('label', { class: 'opcion mute' }, guias, 'guías'));
  const vistas = { revisar: revisor, capas: editor.el, pedir: pPedir, estilos: muestras.el, montaje: pMontaje, historial: pHistorial };
  let actual = vistas[tabInicial] ? tabInicial : 'revisar';
  const arriba = pestanas([['revisar', 'Revisar'], ['capas', 'Editar capas'], ['pedir', 'Pedir cambios'], ['estilos', 'Estilos'], ['montaje', 'Montaje'], ['historial', 'Historial']], actual, mostrarTab);
  arriba.el.classList.add('segmentada');
  function elegirTab(id) { arriba.elegir(id, false); mostrarTab(id); }
  function mostrarTab(id) {
    actual = id;
    history.replaceState(null, '', `#/video/${vid}/${id}`);
    Object.entries(vistas).forEach(([k, v]) => (v.hidden = k !== id));
    barraVersion.hidden = id !== 'revisar';
    sinVideo.hidden = !(id === 'revisar' && !vivas().length);
    if (id === 'revisar') { revisor.hidden = !vivas().length; if (version) { pintaPistas(); R.ir(R.S.f); } }
    else R.pausa();
    if (id !== 'pedir') { panel?.detener(); panel = null; panelImagen?.detener(); panelImagen = null; }
    if (id !== 'historial') { panelHist?.detener(); panelHist = null; }
    if (id === 'pedir') pintaPedir().catch(fallo);
    if (id === 'montaje') pintaMontaje();
    if (id === 'capas') editor.abrir(version || preferida(), version ? R.tDe(R.S.f) : 0).catch(fallo);
    if (id === 'historial') pintaHistorial().catch(fallo);
    if (id === 'estilos') muestras.abrir(); else muestras.pausar();
  }

  /** Tras un trabajo: vuelve a leer el video y enseña la versión nueva comparada con la anterior. */
  async function refrescar() {
    const antes = new Set(I.versiones.map((v) => v.nombre));
    I = await get(`/api/videos/${e(vid)}`);
    if (parado) return;
    llenarVersiones();
    const nueva = vivas().filter((v) => !antes.has(v.nombre) && !v.descartada).pop();
    const objetivo = nueva || (version && dato(version.nombre) && !dato(version.nombre).descartada ? dato(version.nombre) : preferida());
    if (objetivo) {
      if (!version || objetivo.nombre !== version.nombre) {
        const anterior = version && dato(version.nombre);
        revisor.hidden = actual !== 'revisar';
        await ponVersion(objetivo.nombre);
        if (nueva && anterior) { selB.value = anterior.nombre; R.comparar(anterior.medio, anterior, 'antes · ' + corto(anterior.nombre)); }
      } else { version = objetivo; pintaPistas(); pintaNotas(); }
    }
    if (actual === 'pedir') {
      if (nueva) aviso('Versión nueva lista: ábrela en «Revisar» para compararla con la anterior.');
      await pintaPedir();          // el formulario vuelve cuando el trabajo termina
    }
  }

  cambiar(el, h('div', { class: 'cabecera' },
    h('div', { class: 'fila' }, h('h1', { title: I.cliente.motor_nombre }, I.titulo), arriba.el, h('span', { class: 'esp' }), h('span', { class: 'chip' }, I.cliente.motor_nombre), barraVersion)),
    revisor, sinVideo, editor.el, pPedir, muestras.el, pMontaje, pHistorial);

  const teclado = (ev) => {
    if (actual !== 'revisar' || document.querySelector('.velo')) return;
    if ((ev.metaKey || ev.ctrlKey) && ev.key === 'Enter') { ev.preventDefault(); guardarNota().catch(fallo); return; }
    if (['TEXTAREA', 'INPUT', 'SELECT'].includes(document.activeElement?.tagName)) return;
    if (!ev.ctrlKey && !ev.metaKey && ev.key.toLowerCase() === 'i') inicio();
    else if (!ev.ctrlKey && !ev.metaKey && ev.key.toLowerCase() === 'o') fin();
    else R.tecla(ev);
  };
  addEventListener('keydown', teclado);
  const medir = () => { if (actual === 'revisar' && version) L.cabeza(R.tDe(R.S.f)); };
  addEventListener('resize', medir);

  llenarVersiones();
  const primera = dato(versionInicial) || preferida();
  mostrarTab(actual === 'capas' ? 'revisar' : actual);
  if (primera) await ponVersion(primera.nombre);
  if (tabInicial === 'capas') elegirTab('capas');
  pintaNotas();

  return () => { parado = true; removeEventListener('keydown', teclado); removeEventListener('resize', medir); panel?.detener(); panelImagen?.detener(); panelHist?.detener(); editor.detener(); muestras.detener(); R.destruir(); };
}
