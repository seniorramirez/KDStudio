// Un cliente: videos, referencias, estilo y skill.
import { get, post, put, borrar, q, e } from '../api.js';
import { h, cambiar, boton, dialogo, campo, selector, aviso, confirmar, migas, pestanas, zonaSubida, diffEn, fallo, icono, bloque } from '../ui.js';
import { panelTrabajo, activo } from '../trabajos.js';
import { panelPerfil, panelKit } from './perfil.js';
import { ESTADOS_CARRUSEL } from './carrusel.js';

const ESTADO_VIDEO = { sin_editar: ['sin editar', ''], en_revision: ['en revisión', 'azul'], con_notas: ['con notas', 'amar'] };
const ACEPTA_REF = '.mp4,.mov,.m4v,.webm,.mkv,.png,.jpg,.jpeg,.webp,.pdf,.docx,.txt,.md';

export async function vista(el, [cid, inicial = 'videos']) {
  let C = await get(`/api/clientes/${e(cid)}`);
  let reloj = null, vivos = [], parado = false;
  const cuerpo = h('div', { class: 'col' });
  let estiloSel = null;
  const tabs = pestanas([['videos', 'Videos'], ['carruseles', 'Carruseles'], ['perfil', 'Perfil'],['referencias', 'Referencias'], ['estilo', 'Marca'], ['skill', 'Estilos']], inicial,
    (id) => { history.replaceState(null, '', `#/cliente/${cid}/${id}`); actual = id; pintar(); });
  const perfil = panelPerfil(cid), kit = panelKit(cid);
  let actual = inicial;
  migas(['Clientes', '#/'], [C.nombre]);
  const bVideo = boton('Nuevo video', () => nuevoVideo(), { class: 'pri' });
  bVideo.prepend(icono('mas'));
  let formatos = [];
  const bCarrusel = boton('Nuevo carrusel', () => nuevoCarrusel(), { class: 'pri', hidden: true });
  bCarrusel.prepend(icono('mas'));
  const bQuitar = boton('Quitar de la lista', async () => {
    if (await confirmar('Quitar cliente', 'Deja de aparecer en la aplicación. Su carpeta y sus archivos no se tocan.', 'Quitar')) { await borrar(`/api/clientes/${e(cid)}`); location.hash = '#/'; }
  }, { class: 'mini peligro' });
  cambiar(el, h('div', { class: 'pagina' },
    h('div', { class: 'cabeza-pagina' }, h('div', { class: 'esp' }, h('h1', null, C.nombre), h('p', { class: 'mute peq' }, `Motor ${C.motor_nombre} · ${C.ruta}`)),
      C.verificado ? null : h('span', { class: 'chip amar' }, 'motor sin verificar'), bQuitar, bVideo, bCarrusel),
    tabs.el, cuerpo));

  const recargar = async () => { C = await get(`/api/clientes/${e(cid)}`); if (!parado) pintar(); };
  const soltar = () => { clearTimeout(reloj); vivos.forEach((p) => p.detener()); vivos = []; };

  function pintar() {
    soltar();
    tabs.texto('videos', `Videos (${C.lista_videos.length})`);
    tabs.texto('referencias', `Referencias (${C.referencias.length})`);
    tabs.texto('skill', `Estilos (${C.estilos.length})${C.estilos.some((x) => x.borrador) ? ' · borrador por revisar' : ''}`);
    bVideo.hidden = ['carruseles', 'perfil', 'referencias', 'estilo', 'skill'].includes(actual);
    bCarrusel.hidden = actual !== 'carruseles';
    bQuitar.hidden = !bVideo.hidden || !bCarrusel.hidden;
    ({ videos: pVideos, carruseles: pCarruseles, perfil: pPerfil, referencias: pReferencias, estilo: pEstilo, skill: pSkill }[actual] || pVideos)();
  }

  // ---------------------------------------------------------------- carruseles
  async function pCarruseles() {
    cambiar(cuerpo, h('p', { class: 'mute' }, 'Cargando…'));
    try {
      const r = await get(`/api/clientes/${e(cid)}/carruseles`);
      if (actual !== 'carruseles' || parado) return;
      formatos = r.formatos;
      tabs.texto('carruseles', `Carruseles (${r.carruseles.length})`);
      cambiar(cuerpo, r.carruseles.length ? h('div', { class: 'rejilla carruseles' }, r.carruseles.map((k) => {
        const [texto, color] = ESTADOS_CARRUSEL[k.estado];
        return h('a', { class: 'tarjeta', href: `#/carrusel/${e(cid)}/${e(k.id)}` },
          k.portada ? h('img', { class: 'portada-carrusel', loading: 'lazy', alt: '', src: `/api/clientes/${e(cid)}/carruseles/${e(k.id)}/imagen?v=${k.portada}&i=1` })
            : h('div', { class: 'portada-carrusel sin-vista' }, 'sin generar'),
          h('strong', null, k.titulo), h('div', { class: 'peq mute' }, `${k.laminas} láminas · ${k.actualizado.slice(0, 10)}`),
          h('div', { class: 'fila' }, h('span', { class: 'estado ' + color }, texto)));
      })) : h('div', { class: 'hueco' }, 'Este cliente no tiene carruseles. Crea uno: se dibuja con los colores, letras y logo de su pestaña «Marca».'));
    } catch (err) { fallo(err); }
  }

  function nuevoCarrusel() {
    const titulo = h('input', { type: 'text', maxLength: 80, placeholder: 'Tema del carrusel' });
    const formato = selector(formatos.map((f) => [f.id, f.nombre]), '4x5');
    const crear = boton('Crear carrusel', async () => {
      const r = await post(`/api/clientes/${e(cid)}/carruseles`, { titulo: titulo.value, formato: formato.value });
      cerrar(); location.hash = `#/carrusel/${cid}/${r.id}`;
    }, { class: 'pri' });
    const cerrar = dialogo('Nuevo carrusel', h('div', { class: 'col' }, campo('Título', titulo), campo('Formato', formato), h('div', { class: 'fila' }, crear)));
    titulo.focus();
  }

  function pPerfil() {
    cambiar(cuerpo, perfil.el);
    perfil.cargar();
  }

  // ---------------------------------------------------------------- videos
  function pVideos() {
    cambiar(cuerpo,
      C.lista_videos.length ? h('div', { class: 'rejilla videos' }, C.lista_videos.map((v) => {
        const [texto, color] = ESTADO_VIDEO[v.estado];
        return h('a', { class: 'tarjeta', href: `#/video/${e(v.id)}` },
          v.miniatura ? h('img', { class: 'miniatura', loading: 'lazy', alt: '', src: `/api/medios/miniatura?m=${e(v.miniatura)}` }) : h('div', { class: 'miniatura sin-vista' }, 'sin vista previa'),
          h('strong', null, v.titulo), h('div', { class: 'peq mute' }, v.fecha || v.carpeta),
          h('div', { class: 'fila' }, h('span', { class: 'estado ' + color }, texto), v.versiones ? h('span', { class: 'chip' }, `${v.versiones} versión(es)`) : null,
            v.pendientes ? h('span', { class: 'chip amar' }, `${v.pendientes} nota(s)`) : null));
      })) : h('div', { class: 'hueco' }, 'Este cliente no tiene videos todavía. Crea uno subiendo su toma.'));
  }

  function nuevoVideo() {
    const titulo = h('input', { type: 'text', placeholder: 'Tema del video' });
    const fecha = h('input', { type: 'date', value: new Date().toLocaleDateString('sv') });
    const toma = selector([['', '— elegir —'], ...C.tomas], '');
    const cerrar = dialogo('Nuevo video', h('div', { class: 'col' }, campo('Título', titulo), campo('Fecha', fecha), campo('Toma grabada', toma),
      zonaSubida('Arrastra aquí la toma o haz clic para elegirla', 'video/*,.mov,.mkv', (f) => `/api/clientes/${e(cid)}/archivos?${q({ destino: 'toma', nombre: f.name })}`,
        (r) => { toma.append(h('option', { value: r.nombre }, r.nombre)); toma.value = r.nombre; C.tomas.push(r.nombre); }),
      h('div', { class: 'fila' }, boton('Crear video', async () => {
        if (!toma.value) return aviso('Elige o sube la toma', 'amar');
        const r = await post(`/api/clientes/${e(cid)}/videos`, { titulo: titulo.value, fecha: fecha.value, toma: toma.value });
        cerrar(); location.hash = `#/video/${r.id}/pedir`;
      }, { class: 'pri' }))));
    titulo.focus();
  }

  // ---------------------------------------------------------------- referencias
  function pReferencias() {
    const elegidas = new Set(C.referencias.filter((r) => r.estado === 'lista').map((r) => r.id));
    const tarjetas = C.referencias.map((r) => h('div', { class: 'tarjeta' },
      h('div', { class: 'portada' },
        r.medio ? h('img', { class: 'miniatura', loading: 'lazy', alt: '', src: `/api/medios/miniatura?m=${e(r.medio)}` }) : h('div', { class: 'miniatura sin-vista' }, r.tipo),
        h('label', { class: 'opcion', title: 'Usar esta referencia al analizar' }, h('input', { type: 'checkbox', 'aria-label': `Usar ${r.nombre}`, checked: elegidas.has(r.id), disabled: r.estado !== 'lista', onchange: (ev) => (ev.target.checked ? elegidas.add(r.id) : elegidas.delete(r.id)) }))),
      h('strong', null, r.nombre),
      h('div', { class: 'fila' }, h('span', { class: 'chip' }, r.tipo),
        r.estado === 'lista' ? h('span', { class: 'chip ok' }, 'preparada') : r.estado === 'error' ? h('span', { class: 'chip mal' }, 'error') : h('span', { class: 'chip azul' }, h('span', { class: 'girando' }), ' preparando'),
        r.anotaciones ? h('span', { class: 'chip azul' }, `${r.anotaciones} anotación(es)`) : null),
      r.error ? h('div', { class: 'peq mal-texto' }, r.error) : null,
      r.analisis?.se_toma?.length ? h('div', { class: 'peq mute recorte-lineas', title: r.analisis.se_toma.join('\n') }, 'Se toma: ' + r.analisis.se_toma.join('; ')) : null,
      h('div', { class: 'fila' },
        h('a', { class: 'boton mini', href: `#/referencia/${e(cid)}/${e(r.id)}` }, r.tipo === 'video' ? 'Anotar fotogramas' : 'Abrir'),
        r.estado === 'error' ? boton('Reintentar', async () => { await post(`/api/clientes/${e(cid)}/referencias/${e(r.id)}/preparar`); await recargar(); }, { class: 'mini' }) : null,
        boton('Quitar', async () => {
          if (await confirmar('Quitar referencia', 'Se mueve a la papelera del cliente (_editor/papelera).', 'Quitar')) { await borrar(`/api/clientes/${e(cid)}/referencias/${e(r.id)}`); await recargar(); }
        }, { class: 'mini peligro' }))));
    const pedido = h('textarea', { placeholder: 'Escribe qué debe priorizar Claude, p. ej. «quiero el ritmo de la referencia 1 y los textos de la 2».' });
    const nombreNuevo = h('input', { type: 'text', maxLength: 60, placeholder: 'Escribe un nombre para reconocer el estilo, p. ej. «Dinámico de pie»' });
    const campoNombre = campo('Nombre del estilo nuevo', nombreNuevo);
    const destinoEstilo = selector([...C.estilos.map((x) => [x.id, `Actualizar «${x.nombre}»`]), ['__nuevo', 'Crear un estilo nuevo…']],
      C.estilos.length ? (C.estilos.find((x) => x.defecto) || C.estilos[0]).id : '__nuevo',
      { onchange: () => (campoNombre.hidden = destinoEstilo.value !== '__nuevo') });
    campoNombre.hidden = destinoEstilo.value !== '__nuevo';
    const trabajos = h('div', { class: 'col' });
    // en qué paso del recorrido está el cliente: anotar, analizar, aprobar o aplicar
    const paso = C.estilos.some((x) => x.borrador) ? 3 : C.estilos.some((x) => x.activa) ? 4 : elegidas.size ? 2 : 1;
    const material = h('div', { class: 'col' },
      zonaSubida('Arrastra referencias del cliente: videos, imágenes, PDF, Word o texto', ACEPTA_REF, (f) => `/api/clientes/${e(cid)}/referencias?${q({ nombre: f.name })}`, recargar),
      C.referencias_previas.length ? h('div', { class: 'caja' }, h('h3', null, 'Ya estaban en la carpeta del cliente'), C.referencias_previas.map((p) => h('div', { class: 'item fila' }, h('span', { class: 'esp' }, p),
        boton('Incorporar', async () => { await post(`/api/clientes/${e(cid)}/referencias`, { previa: p }); await recargar(); }, { class: 'mini' })))) : null,
      C.referencias.length ? h('div', { class: 'rejilla' }, tarjetas) : h('div', { class: 'hueco' }, 'Sin referencias. Súbelas, anota los videos fotograma a fotograma y pide a Claude que cree la skill.'));
    cambiar(cuerpo, h('div', { class: C.referencias.length ? 'dividida' : 'col' }, material,
      C.referencias.length ? h('aside', { class: 'caja' }, h('h2', null, 'Convertir en estilo'),
        h('p', { class: 'mute peq' }, 'Claude lee las referencias marcadas y tus anotaciones y propone la skill de ese estilo. Un cliente puede tener varios estilos (por ejemplo, uno sentado y otro dinámico). Nada cambia hasta que la apruebes.'),
        campo('Estilo', destinoEstilo, 'Elige un estilo para actualizarlo o crea uno nuevo.'), campoNombre,
        campo('Indicaciones para Claude (opcional)', pedido),
        boton('Analizar con Claude', async () => {
          const nuevo = destinoEstilo.value === '__nuevo';
          if (nuevo && !nombreNuevo.value.trim()) return aviso('Ponle un nombre al estilo nuevo', 'amar');
          const j = await post('/api/trabajos', { tipo: 'analizar', cliente: cid, referencias: [...elegidas], pedido: pedido.value, ...(nuevo ? { nuevo_estilo: nombreNuevo.value } : { skill: destinoEstilo.value }) });
          estiloSel = j.skill; C = await get(`/api/clientes/${e(cid)}`);
          location.hash = `#/cliente/${cid}/skill`; actual = 'skill'; tabs.elegir('skill', false); pintar();
        }, { class: 'pri' }),
        h('ol', { class: 'pasos' }, ['Anota y marca referencias', 'Analiza con Claude', 'Revisa y aprueba el estilo', 'Aplícalo a un video'].map((t, i) => h('li', { class: i < paso ? 'on' : '' }, t)))) : null),
      trabajos);
    if (C.referencias.some((r) => !['lista', 'error'].includes(r.estado))) reloj = setTimeout(() => recargar().catch(fallo), 2000);
  }

  // ---------------------------------------------------------------- estilo
  function pEstilo() {
    const s = C.estilo;
    const reglas = h('textarea', { class: 'codigo', value: s.reglas || '' });
    const marca = s.marca === null ? null : h('textarea', { class: 'codigo', value: s.marca });
    let colores = {};
    try { colores = JSON.parse(s.marca || '{}').colores || {}; } catch { /* JSON a medias */ }
    const subida = (destino, texto, acepta) => zonaSubida(texto, acepta, (f) => `/api/clientes/${e(cid)}/archivos?${q({ destino, nombre: f.name })}`, recargar);
    const archivo = (p) => `/api/clientes/${e(cid)}/archivo?ruta=${e(p)}`;
    kit.cargar();          // vuelve a leer logos y letras; lo que no hayas guardado se conserva
    cambiar(cuerpo, kit.el, h('h2', null, 'Archivos y guía del cliente'), h('div', { class: 'bloques' },
      bloque('Guía de estilo', 'Claude la lee antes de editar cada video.', reglas,
        h('div', { class: 'fila' }, boton('Guardar guía', async () => { await put(`/api/clientes/${e(cid)}/estilo`, { reglas: reglas.value }); aviso('Guía guardada'); await recargar(); }, { class: 'pri' }))),
      marca ? bloque('Marca: colores y medidas', 'Los usan textos y gráficos.',
        h('div', { class: 'colores' }, Object.entries(colores).map(([n, v]) => h('div', { class: 'color-marca' }, h('span', { class: 'muestra', style: { background: v } }), h('div', null, h('div', null, n), h('div', { class: 'mono mute' }, String(v)))))),
        marca, h('div', { class: 'fila' }, boton('Guardar marca', async () => { await put(`/api/clientes/${e(cid)}/estilo`, { marca: marca.value }); aviso('Marca guardada'); await recargar(); }, { class: 'pri' }))) : null,
      bloque('Logos', 'La identidad del cliente.', h('div', { class: 'fila' }, s.logos.length ? s.logos.map((l) => h('img', { class: 'logo', alt: l, title: l, src: archivo(l) })) : h('span', { class: 'vacio' }, 'Ninguno')), subida('logo', 'Subir logo', 'image/*')),
      bloque('Música', 'Se mezcla por debajo de la voz.', s.musica.length ? s.musica.map((m) => h('div', { class: 'item col' }, h('span', null, m), h('audio', { controls: true, preload: 'none', src: archivo(m) }))) : h('span', { class: 'vacio' }, 'Ninguna'), subida('musica', 'Subir música', 'audio/*')),
      bloque('Imágenes', 'Para poner encima del video cuando lo pidas.',
        h('div', { class: 'fila' }, s.imagenes?.length ? s.imagenes.map((i) => h('img', { class: 'logo', alt: i, title: i, src: archivo(i) })) : h('span', { class: 'vacio' }, 'Ninguna')), subida('imagen', 'Subir imágenes', '.png,.jpg,.jpeg,.webp')),
      bloque('Tipografías', 'Para que los textos usen la letra exacta del cliente.',
        s.tipografias?.length ? s.tipografias.map((f) => h('div', { class: 'item' }, f.split('/').pop())) : h('span', { class: 'vacio' }, 'Ninguna propia'), subida('tipografia', 'Subir tipografías', '.ttf,.otf,.ttc')),
      bloque('Efectos propios aprobados', 'Salen del análisis de referencias o de tus pedidos.', s.efectos.length || s.dibujos?.length ? h('div', { class: 'listado' },
        s.efectos.map((x) => h('div', { class: 'renglon' }, h('div', { class: 'principal' }, h('b', null, x.nombre), h('div', { class: 'peq mute' }, x.archivo)), h('span', { class: 'chip' }, (x.tipos || []).join(', ')))),
        (s.dibujos || []).map((n) => h('div', { class: 'renglon' }, h('div', { class: 'principal' }, h('b', null, n)), h('span', { class: 'chip' }, 'animación a medida'))),
      ) : h('span', { class: 'vacio' }, 'Ninguno todavía.'))));
  }

  // ---------------------------------------------------------------- estilos
  async function pSkill() {
    const lista = C.estilos;
    if (!estiloSel || !lista.some((x) => x.id === estiloSel)) estiloSel = (lista.find((x) => x.defecto) || lista[0])?.id || null;
    const base = `/api/clientes/${e(cid)}`;
    const H = estiloSel ? await get(`${base}/habilidad?${q({ skill: estiloSel })}`) : C.habilidad;
    if (actual !== 'skill' || parado) return;
    const sid = estiloSel;
    const accion = (nombre, cuerpoPost = {}) => post(`${base}/estilos/${e(sid)}/${nombre}`, cuerpoPost);
    const trabajos = h('div', { class: 'col' });
    const carril = h('nav', { class: 'carril', 'aria-label': 'Estilos' }, lista.map((x) => h('button', { type: 'button', class: 'tarjeta-estilo' + (x.id === sid ? ' activa' : ''), onclick: () => { estiloSel = x.id; pintar(); } },
      h('strong', null, x.nombre), h('span', { class: 'fila' }, x.defecto ? h('span', { class: 'chip azul' }, 'por defecto') : null,
        x.activa ? h('span', { class: 'chip ok' }, x.activa) : h('span', { class: 'chip' }, 'sin aprobar'), x.borrador ? h('span', { class: 'chip amar' }, 'borrador') : null))),
    boton('+ Nuevo estilo', () => {
      const nombre = h('input', { type: 'text', placeholder: 'Ej.: «Sentado informativo», «Dinámico de pie»' });
      const cerrar = dialogo('Nuevo estilo', h('div', { class: 'col' }, campo('Nombre', nombre),
        h('p', { class: 'mute peq' }, 'Después, en «Referencias», marca las referencias de este estilo y pulsa «Analizar con Claude» eligiéndolo.'),
        h('div', { class: 'fila' }, boton('Crear', async () => { const r = await post(`${base}/estilos`, { nombre: nombre.value }); cerrar(); estiloSel = r.id; await recargar(); }, { class: 'pri' }))));
      nombre.focus();
    }, { class: 'plano' }));
    const partes = [trabajos];
    const mostrar = () => cambiar(cuerpo, h('div', { class: 'con-carril' }, carril, h('div', { class: 'col' }, partes)));
    if (!sid) {
      partes.push(h('div', { class: 'hueco' }, 'Este cliente aún no tiene estilos. Sube referencias y pulsa «Analizar con Claude», o crea un estilo arriba.'));
      mostrar();
      return;
    }
    const est = H.estilo;
    partes.push(h('div', { class: 'caja' }, h('div', { class: 'fila' }, h('h2', null, `Estilo «${est.nombre}»`), h('span', { class: 'esp' }),
      est.defecto ? null : boton('Usar por defecto', async () => { await accion('predeterminar'); aviso('Ahora es el estilo por defecto'); await recargar(); }, { class: 'mini' }),
      boton('Renombrar', () => {
        const nombre = h('input', { type: 'text', value: est.nombre });
        const cerrar = dialogo('Renombrar estilo', h('div', { class: 'col' }, campo('Nombre', nombre),
          h('div', { class: 'fila' }, boton('Guardar', async () => { await accion('renombrar', { nombre: nombre.value }); cerrar(); await recargar(); }, { class: 'pri' }))));
      }, { class: 'mini' }),
      H.activa ? boton('Copiar a otro cliente', async () => {
        const otros = (await get('/api/clientes')).filter((x) => x.id !== cid && x.disponible !== false);
        if (!otros.length) return aviso('No hay otros clientes', 'amar');
        const destino = selector(otros.map((x) => [x.id, x.nombre]), otros[0].id);
        const cerrar = dialogo('Copiar estilo', h('div', { class: 'col' }, campo('Cliente', destino),
          h('p', { class: 'mute peq' }, 'Se copia la versión activa y sus animaciones aprobadas. No se pisa nada de ese cliente.'),
          h('div', { class: 'fila' }, boton('Copiar', async () => {
            const r = await accion('copiar', { destino: destino.value }); cerrar();
            aviso(r.avisos.length ? r.avisos.join(' ') : `Copiado como «${r.estilo.nombre}»`, r.avisos.length ? 'amar' : undefined);
          }, { class: 'pri' }))));
      }, { class: 'mini' }) : null,
      boton('Archivar', async () => {
        if (await confirmar('Archivar estilo', `«${est.nombre}» deja de aparecer. Sus archivos se apartan a _editor/papelera; no se borran.`, 'Archivar')) { await accion('archivar'); estiloSel = null; await recargar(); }
      }, { class: 'mini peligro' }))));
    const analisis = H.analisis || H.analisis_activa;
    if (H.borrador !== null) {
      const texto = h('textarea', { class: 'codigo', value: H.borrador });
      partes.push(h('div', { class: 'caja' }, h('h2', null, 'Borrador por revisar'),
        h('p', { class: 'mute peq' }, 'Esta skill guiará los pedidos de Claude que usen este estilo. Léela antes de aprobar: puedes editarla aquí.'),
        H.activa ? h('details', null, h('summary', null, 'Ver diferencias con la versión activa'), diffEn(H.diff)) : null, texto,
        h('div', { class: 'fila' }, boton('Aprobar', async () => { await post(`${base}/habilidad/aprobar`, { texto: texto.value, skill: sid }); aviso('Estilo aprobado'); await recargar(); }, { class: 'pri' }),
          boton('Descartar borrador', async () => { if (await confirmar('Descartar', 'Se pierde el borrador propuesto.', 'Descartar')) { await post(`${base}/habilidad/descartar`, { skill: sid }); await recargar(); } }, { class: 'peligro' }))));
    }
    if (H.activa) {
      const destino = selector(C.lista_videos.map((v) => [v.id, `${v.titulo} · ${v.fecha || ''}`]), C.lista_videos[0]?.id);
      partes.push(h('div', { class: 'caja' }, h('h2', null, 'Probar o aplicar'),
        C.lista_videos.length ? h('div', { class: 'col' }, h('div', { class: 'fila' }, destino,
          boton('Ver una muestra', () => { location.hash = `#/video/${destino.value}/estilos`; }, { class: 'pri', title: 'Vista previa de este estilo sobre el video, sin tocarlo' }),
          boton('Aplicar todo lo posible', async () => { await post('/api/trabajos', { tipo: 'ajuste', video: destino.value, toda_la_skill: true, skill: sid }); location.hash = `#/video/${destino.value}/pedir`; })),
          h('div', { class: 'mute peq' }, '«Ver una muestra» abre la pestaña «Estilos» del video para comparar estilos antes de elegir. «Aplicar» crea directamente una versión nueva.'))
          : h('div', { class: 'mute peq' }, 'Crea un video (con su toma) para poder probar el estilo.')),
      h('div', { class: 'caja' }, h('h2', null, `Skill activa · ${H.activa}`), h('pre', null, H.texto_activa)));
    } else if (H.borrador === null) partes.push(h('div', { class: 'hueco' }, 'Este estilo aún no tiene skill. Ve a «Referencias», marca las del estilo y pulsa «Analizar con Claude» eligiéndolo.'));
    if (analisis?.efectos?.length) {
      const soporte = { existente: ['ya se puede', 'ok'], nuevo_codigo: ['necesita código', 'amar'], no_soportado: ['no soportado', 'mal'] };
      partes.push(h('div', { class: 'caja' }, h('h2', null, 'Efectos detectados'), analisis.efectos.map((x) => h('div', { class: 'item col' },
        h('div', { class: 'fila' }, h('b', null, x.nombre), h('span', { class: 'chip ' + soporte[x.soporte]?.[1] }, soporte[x.soporte]?.[0] || x.soporte), x.duracion_s ? h('span', { class: 'chip' }, x.duracion_s + ' s') : null, h('span', { class: 'esp' }),
          x.soporte !== 'no_soportado' ? boton(x.soporte === 'existente' ? 'Revisar cómo usarlo' : 'Implementar', async () => { await post('/api/trabajos', { tipo: 'efecto', cliente: cid, efecto: x, skill: sid }); await recargar(); }, { class: 'mini' }) : null),
        h('div', null, x.descripcion), x.parametros ? h('div', { class: 'peq mute' }, x.parametros) : null))));
    }
    if (analisis?.cambios_estilo?.length) partes.push(h('div', { class: 'caja' }, h('h2', null, 'Reglas propuestas para la guía'), analisis.cambios_estilo.map((regla) => h('div', { class: 'item fila' }, h('span', { class: 'esp' }, regla),
      boton('Añadir', async () => { await post(`${base}/reglas`, { regla }); aviso('Añadida a la guía'); }, { class: 'mini' })))));
    if (H.versiones.length) partes.push(h('div', { class: 'caja' }, h('h2', null, 'Historial del estilo'), H.versiones.map((v) => h('div', { class: 'item fila' }, h('b', null, v.version), h('span', { class: 'mute' }, v.creada || ''), h('span', { class: 'esp' }),
      v.version === H.activa ? h('span', { class: 'chip ok' }, 'activa') : boton('Restaurar', async () => { await post(`${base}/habilidad/restaurar`, { version: v.version, skill: sid }); await recargar(); }, { class: 'mini' })))));
    mostrar();
    const listaJ = (await get(`/api/trabajos?cliente=${e(cid)}`)).filter((j) => ['analizar', 'efecto'].includes(j.tipo) && (j.skill || 'principal') === sid);
    if (actual !== 'skill' || parado || !trabajos.isConnected) return;
    const verlos = listaJ.filter((j, i) => i === 0 || activo(j) || ['pregunta', 'aprobacion'].includes(j.estado));
    for (const j of verlos) {
      const p = panelTrabajo(j.id, () => recargar().catch(fallo));
      vivos.push(p); trabajos.append(p.el);
    }
  }

  pintar();
  return () => { parado = true; soltar(); };
}
