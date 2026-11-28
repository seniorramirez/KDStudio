// El estilo de los carruseles: subir capturas y reels, dar los colores, y aprobar lo que propone Claude.
import { get, post, e, q } from '../api.js';
import { h, cambiar, boton, campo, selector, aviso, bloque, zonaSubida, fallo, confirmar } from '../ui.js';
import { grupoTrabajos } from './trabajos-cliente.js';

const HEX = /^#[0-9a-fA-F]{6}$/;

export function panelEstilo(cid) {
  const base = `/api/clientes/${e(cid)}`;
  const material = h('div', { class: 'col' }), revision = h('div', { class: 'col' }), enUso = h('div', { class: 'col' });
  const trabajos = grupoTrabajos(cid, (j) => j.tipo === 'estilo_carrusel', () => cargar(), { soloVigente: true });
  // lo escrito se conserva aunque la pantalla se repinte mientras se preparan las capturas
  const elegidas = new Set(), vistas = new Set();
  const colores = h('input', { type: 'text', placeholder: '#B4531F, #FFF8EE, #2B1D12', 'aria-label': 'Colores del cliente' });
  const pedido = h('textarea', { rows: 3, placeholder: 'Ej.: «me gustan las portadas de la segunda captura», «más sobrio que eso»' });
  const muestras = h('div', { class: 'fila paleta' });
  const pintaMuestras = () => cambiar(muestras, colores.value.split(/[\s,;]+/).map((x) => (x && !x.startsWith('#') ? `#${x}` : x)).filter((x) => HEX.test(x)).map(cuadro));
  colores.oninput = pintaMuestras;
  const selectorColor = h('input', { type: 'color', value: '#b4531f', 'aria-label': 'Elegir un color' });
  const anadir = boton('Añadir color', () => { colores.value = [colores.value.trim().replace(/[,;]$/, ''), selectorColor.value.toUpperCase()].filter(Boolean).join(', '); pintaMuestras(); }, { class: 'mini' });
  const analizar = boton('Analizar con Claude', async () => {
    if (!elegidas.size) return aviso('Marca al menos una captura o un reel', 'amar');
    await post('/api/trabajos', { tipo: 'estilo_carrusel', cliente: cid, referencias: [...elegidas], colores: colores.value.split(/[\s,;]+/).filter(Boolean), pedido: pedido.value });
    aviso('Pedido enviado a Claude'); await trabajos.cargar();
  }, { class: 'pri' });
  const el = h('div', { class: 'col' },
    h('p', { class: 'mute peq' }, 'Sube capturas de páginas que te gusten, reels y los colores del cliente. De lo ajeno se toma el estilo, no sus textos, fotos ni logos.'),
    h('div', { class: 'bloques' },
      bloque('Capturas y reels', 'Imágenes y videos. Quedan también en «Referencias».',
        zonaSubida('Arrastra capturas o reels', '.png,.jpg,.jpeg,.webp,.mp4,.mov,.m4v,.webm', (f) => `${base}/referencias?${q({ nombre: f.name })}`, () => cargar()), material),
      bloque('Colores del cliente', 'Mandan sobre los de las capturas. Puedes dejarlo vacío.', h('div', { class: 'fila' }, h('div', { class: 'esp col' }, colores), selectorColor, anadir), muestras),
      bloque('Análisis', 'Usa tu plan de Claude. No cambia nada hasta que lo apruebes.', campo('Indicaciones (opcional)', pedido), h('div', { class: 'fila' }, analizar), trabajos.el)),
    revision, enUso);
  let D = null, turno = 0, reloj = null, pintadoBorrador = null, propios = false;

  function cuadro(c) { const x = h('span', { class: 'muestra', title: c }); x.style.background = c; return x; }

  function pintaMaterial() {
    for (const r of D.referencias) if (r.estado === 'lista' && !vistas.has(r.id)) { vistas.add(r.id); elegidas.add(r.id); }
    cambiar(material, D.referencias.length ? h('div', { class: 'rejilla capturas' }, D.referencias.map((r) => h('label', { class: 'tarjeta' },
      r.estado !== 'lista' ? h('div', { class: 'miniatura sin-vista' }, r.estado === 'error' ? 'error' : 'preparando…')
        : h('img', { class: 'miniatura', loading: 'lazy', alt: '', src: r.tipo === 'video' ? `/api/medios/miniatura?m=${e(r.medio)}` : `${base}/referencias/${e(r.id)}/imagen` }),
      h('span', { class: 'opcion' }, h('input', { type: 'checkbox', checked: elegidas.has(r.id), disabled: r.estado !== 'lista', onchange: (ev) => (ev.target.checked ? elegidas.add(r.id) : elegidas.delete(r.id)) }),
        h('span', { class: 'peq' }, r.nombre)),
      r.error ? h('span', { class: 'peq mal-texto' }, r.error) : null))) : h('div', { class: 'vacio' }, 'Todavía no hay capturas ni reels.'));
  }

  function pintaRevision() {
    const b = D.borrador;
    if (!b) { pintadoBorrador = null; cambiar(revision); return; }
    if (pintadoBorrador === b.creado) return;          // no borrar las correcciones que se estén escribiendo
    pintadoBorrador = b.creado;
    const s = structuredClone(b.estilo);
    const disponibles = [...new Set([...D.colores_propios, ...(b.paleta || []).map((x) => x.color)])];
    const filaColor = (rol) => {
      const x = h('input', { type: 'text', value: s.colores[rol.id], placeholder: 'sin cambio', 'aria-label': rol.nombre });
      const actual = h('span', { class: 'muestra' });
      const poner = (v) => { s.colores[rol.id] = v.trim(); x.value = v; actual.style.background = HEX.test(v) ? v : D.marca.colores[rol.id]; };
      x.oninput = () => poner(x.value);
      poner(s.colores[rol.id]);
      return h('div', { class: 'col color-estilo' }, h('div', { class: 'fila' }, actual, h('b', null, rol.nombre), x),
        h('div', { class: 'fila paleta' }, disponibles.map((c) => { const bt = h('button', { type: 'button', class: 'muestra', title: `Usar ${c} como ${rol.nombre}`, 'aria-label': `Usar ${c} como ${rol.nombre}`, onclick: () => poner(c) }); bt.style.background = c; return bt; })));
    };
    const letra = (k, nombre) => {
      const opciones = [['', 'Sin cambio'], ...[...D.letras.cliente, ...D.letras.skill, ...D.letras.sistema].map((n) => [n, n])];
      const sel = selector(opciones, s.letras[k], { onchange: () => { s.letras[k] = sel.value; } });
      return campo(nombre, sel);
    };
    const area = (k, titulo, lista) => {
      const t = h('textarea', { rows: lista ? 4 : 3, value: lista ? s[k].join('\n') : s[k], 'aria-label': titulo });
      t.oninput = () => { s[k] = lista ? t.value.split('\n') : t.value; };
      return bloque(titulo, lista ? 'Una cosa por línea' : '', t);
    };
    const aplicar = h('input', { type: 'checkbox', checked: true });
    cambiar(revision, h('h2', null, 'Borrador por revisar'), b.resumen ? h('div', { class: 'item resumen' }, b.resumen) : null,
      b.contrastes.filter((c) => !c.ok).map((c) => h('div', { class: 'alerta' }, `Con estos colores, «${c.letra}» sobre «${c.fondo}» se lee mal.`)),
      h('div', { class: 'bloques' },
        bloque('Colores', 'Toca un color medido o propio para asignarlo. Vacío: se queda el del kit.', D.roles.map(filaColor)),
        bloque('Letras', 'Las más parecidas entre las disponibles.', h('div', { class: 'dos' }, letra('titulos', 'Títulos'), letra('cuerpo', 'Cuerpo'))),
        Object.entries(D.listas).map(([k, t]) => area(k, t, true)), Object.entries(D.textos).map(([k, t]) => area(k, t, false))),
      h('label', { class: 'opcion' }, aplicar, h('span', null, 'Pasar estos colores y letras al kit de marca (se guarda copia del actual)')),
      h('div', { class: 'fila' }, boton('Aprobar estilo', async () => {
        D = await post(`${base}/estilo-carrusel/aprobar`, { estilo: s, aplicar_kit: aplicar.checked }); aviso('Estilo aprobado: se usará en ideas, carruseles e imágenes'); pintar();
      }, { class: 'pri' }), boton('Descartar', async () => {
        if (await confirmar('Descartar el borrador', 'Se pierde la propuesta.', 'Descartar')) { D = await post(`${base}/estilo-carrusel/descartar`, {}); pintar(); }
      }, { class: 'peligro' })));
  }

  function pintaEnUso() {
    const usar = async (n) => { D = await post(`${base}/estilo-carrusel/usar`, { version: n }); pintar(); };
    const v = D.versiones.find((x) => x.n === D.activo);
    cambiar(enUso, D.versiones.length ? [h('h2', null, 'Estilo en uso'),
      v ? h('div', { class: 'item col' }, h('div', { class: 'fila paleta' }, Object.values(v.estilo.colores).filter(Boolean).map(cuadro)), v.estilo.tono ? h('div', null, v.estilo.tono) : null,
        v.estilo.composicion.length ? h('ul', { class: 'sangrada peq' }, v.estilo.composicion.map((x) => h('li', null, x))) : null,
        v.estilo.estilo_imagen ? h('div', { class: 'peq mute' }, `Imágenes: ${v.estilo.estilo_imagen}`) : null) : h('div', { class: 'vacio' }, 'Ninguna versión en uso.'),
      h('div', { class: 'listado' }, D.versiones.slice().reverse().map((x) => h('div', { class: 'renglon' }, h('div', { class: 'principal' }, h('b', null, `Versión ${x.n}`), h('span', { class: 'mute peq' }, x.fecha.slice(0, 16))),
        x.n === D.activo ? [h('span', { class: 'chip ok' }, 'en uso'), boton('Dejar de usar', () => usar(0), { class: 'mini plano' })] : boton('Usar', () => usar(x.n), { class: 'mini' }))))] : null);
  }

  function pintar() {
    if (!propios) { propios = true; colores.value = D.colores_propios.join(', '); pintaMuestras(); }
    pintaMaterial(); pintaRevision(); pintaEnUso();
  }

  async function cargar() {
    const mio = ++turno;
    clearTimeout(reloj);
    try {
      const [d] = await Promise.all([get(`${base}/estilo-carrusel`), trabajos.cargar()]);
      if (mio !== turno) return;
      D = d; pintar();
      if (D.referencias.some((r) => !['lista', 'error'].includes(r.estado))) reloj = setTimeout(cargar, 2000);
    } catch (err) { fallo(err); }
  }
  return { el, cargar, soltar: () => { turno++; clearTimeout(reloj); trabajos.detener(); } };
}
