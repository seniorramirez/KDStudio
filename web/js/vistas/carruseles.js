// Pestaña «Carruseles» de un cliente: crear a mano o con Claude, ideas y lista.
import { get, post, e } from '../api.js';
import { h, cambiar, boton, dialogo, campo, selector, aviso, fallo, icono, pestanas } from '../ui.js';
import { ESTADOS_CARRUSEL } from './carrusel.js';
import { grupoTrabajos } from './trabajos-cliente.js';
import { panelEstilo } from './estilo-carrusel.js';

const OBJETIVOS = { alcance: 'alcance', guardados: 'guardados', mensajes: 'mensajes', ventas: 'ventas' };
const dia = (f) => new Date(`${f}T12:00`).toLocaleDateString('es', { weekday: 'short', day: 'numeric', month: 'short' });

/** «cliente()» devuelve los datos actuales del cliente (videos y referencias para elegir el origen). */
export function panelCarruseles(cid, cliente, alContar, apartado) {
  const base = `/api/clientes/${e(cid)}`;
  let formatos = [], parado = false;
  // los cambios sobre un carrusel («carrusel:…») se ven dentro de su editor
  const trabajos = grupoTrabajos(cid, (j) => j.tipo === 'ideas' || (j.tipo === 'carrusel' && j.objetivo && !j.objetivo.startsWith('carrusel:')), () => cargar(), { soloVigente: true });
  const ideasEl = h('section', { class: 'col' }), listaEl = h('section', { class: 'col' });
  const bCrear = boton('Crear con Claude', () => crearConClaude(), { class: 'pri' });
  const contenido = h('div', { class: 'col' },
    h('div', { class: 'fila' }, bCrear, boton('Proponer ideas', () => pedirIdeas()), h('span', { class: 'mute peq' }, 'Usan tu plan de Claude. Nada se publica ni se aprueba solo.')),
    trabajos.el, ideasEl, listaEl);
  const estilo = panelEstilo(cid);
  let actual = apartado === 'estilo' ? 'estilo' : 'piezas';
  const cuerpo = h('div', { class: 'col' });
  const sub = pestanas([['piezas', 'Piezas'], ['estilo', 'Estilo']], actual, (id) => {
    actual = id; history.replaceState(null, '', `#/cliente/${cid}/carruseles${id === 'estilo' ? '/estilo' : ''}`); cargar();
  });
  sub.el.classList.add('segmentada', 'apartados');
  const el = h('div', { class: 'col carruseles-tab' }, sub.el, cuerpo);

  async function pedir(cuerpo) {
    const j = await post('/api/trabajos', { cliente: cid, ...cuerpo });
    aviso('Pedido enviado a Claude'); await trabajos.cargar();
    return j;
  }

  function pedirIdeas() {
    const cuantas = h('input', { type: 'number', min: 3, max: 12, value: 8 });
    const nota = h('textarea', { rows: 3, placeholder: 'Ej.: «para diciembre», «sobre el servicio nuevo»' });
    const cerrar = dialogo('Proponer ideas', h('div', { class: 'col' },
      h('p', { class: 'mute peq' }, 'Claude usa el perfil del cliente. Las fechas salen de su ritmo de publicación.'),
      campo('Cuántas', cuantas), campo('Indicaciones (opcional)', nota),
      h('div', { class: 'fila' }, boton('Pedir ideas', async () => { await pedir({ tipo: 'ideas', cuantas: Number(cuantas.value), pedido: nota.value }); cerrar(); }, { class: 'pri' }))));
  }

  async function crearConClaude(idea) {
    const C = cliente();
    const { ideas } = await get(`${base}/ideas`);
    const refs = C.referencias.filter((r) => r.estado === 'lista' && r.tipo !== 'video');
    const origenes = [['texto', 'Un tema o un texto'], ideas.length ? ['idea', 'Una idea guardada'] : null,
      C.lista_videos.length ? ['video', 'Un video del cliente'] : null, refs.length ? ['referencia', 'Un documento o imagen de referencias'] : null].filter(Boolean);
    const tipo = selector(origenes, idea ? 'idea' : 'texto', { onchange: () => cambiarOrigen() });
    const cual = h('div');
    let elegido = null;
    const texto = h('textarea', { rows: 6, maxLength: 8000 });
    const etiquetaTexto = h('span');
    const formato = selector(formatos.map((f) => [f.id, f.nombre]), '4x5');
    function cambiarOrigen() {
      const t = tipo.value;
      elegido = t === 'idea' ? selector(ideas.map((i) => [i.id, i.titulo]), idea?.id || ideas[0].id)
        : t === 'video' ? selector(C.lista_videos.map((v) => [v.id, `${v.titulo} · ${v.fecha || ''}`]), C.lista_videos[0].id)
          : t === 'referencia' ? selector(refs.map((r) => [r.id, r.nombre]), refs[0].id) : null;
      cambiar(cual, elegido ? campo({ idea: 'Idea', video: 'Video', referencia: 'Referencia' }[t], elegido,
        t === 'video' ? 'Claude usa lo que se dice y algunos fotogramas. Los fotogramas no se ponen en las láminas.' : null) : null);
      etiquetaTexto.textContent = t === 'texto' ? 'Tema o texto' : 'Indicaciones (opcional)';
      texto.placeholder = t === 'texto' ? 'Ej.: «cinco señales para reconocer un buen pan», o pega un artículo' : 'Ej.: «enfócalo en los errores comunes»';
    }
    const cerrar = dialogo('Crear carrusel con Claude', h('div', { class: 'col' }, campo('De dónde sale', tipo), cual,
      h('label', { class: 'campo' }, etiquetaTexto, texto), campo('Formato', formato),
      h('div', { class: 'fila' }, boton('Crear', async () => {
        if (tipo.value === 'texto' && !texto.value.trim()) return aviso('Escribe el tema o pega el texto', 'amar');
        await pedir({ tipo: 'carrusel', origen: { tipo: tipo.value, id: elegido?.value }, formato: formato.value, pedido: texto.value });
        cerrar();
      }, { class: 'pri' }))));
    cambiarOrigen();
    texto.focus();
  }

  function nuevo() {
    const titulo = h('input', { type: 'text', maxLength: 80, placeholder: 'Tema del carrusel' });
    const formato = selector(formatos.map((f) => [f.id, f.nombre]), '4x5');
    const cerrar = dialogo('Nuevo carrusel en blanco', h('div', { class: 'col' }, campo('Título', titulo), campo('Formato', formato),
      h('div', { class: 'fila' }, boton('Crear carrusel', async () => {
        const r = await post(`${base}/carruseles`, { titulo: titulo.value, formato: formato.value });
        cerrar(); location.hash = `#/carrusel/${cid}/${r.id}`;
      }, { class: 'pri' }))));
    titulo.focus();
  }

  function pintaIdeas({ ideas }) {
    cambiar(ideasEl, ideas.length ? [h('h2', null, `Ideas (${ideas.length})`), h('div', { class: 'listado' }, ideas.map((i) => h('div', { class: 'renglon idea' },
      h('div', { class: 'fecha-idea' }, i.fecha ? [h('b', null, dia(i.fecha)), h('span', { class: 'mute peq' }, i.hora || '')] : h('span', { class: 'mute peq' }, 'sin fecha')),
      h('div', { class: 'principal' }, h('b', null, i.titulo), i.gancho ? h('div', null, i.gancho) : null, i.enfoque ? h('div', { class: 'mute peq' }, i.enfoque) : null,
        h('div', { class: 'fila' }, i.pilar ? h('span', { class: 'chip' }, i.pilar) : null, OBJETIVOS[i.objetivo] ? h('span', { class: 'chip azul' }, `busca ${OBJETIVOS[i.objetivo]}`) : null)),
      boton('Crear carrusel', () => crearConClaude(i), { class: 'mini' }),
      boton('Descartar', async () => { await post(`${base}/ideas/${e(i.id)}`, { estado: 'descartada' }); await cargar(); }, { class: 'mini plano' }))))] : null);
  }

  function pintaLista({ carruseles }) {
    cambiar(listaEl, carruseles.length ? [h('h2', null, `Carruseles (${carruseles.length})`), h('div', { class: 'rejilla carruseles' }, carruseles.map((k) => {
      const [texto, color] = ESTADOS_CARRUSEL[k.estado];
      return h('a', { class: 'tarjeta', href: `#/carrusel/${e(cid)}/${e(k.id)}` },
        k.portada ? h('img', { class: 'portada-carrusel', loading: 'lazy', alt: '', src: `${base}/carruseles/${e(k.id)}/imagen?v=${k.portada}&i=1` })
          : h('div', { class: 'portada-carrusel sin-vista' }, 'sin generar'),
        h('strong', null, k.titulo), h('div', { class: 'peq mute' }, `${k.laminas} láminas · ${k.actualizado.slice(0, 10)}`),
        h('div', { class: 'fila' }, h('span', { class: 'estado ' + color }, texto)));
    }))] : h('div', { class: 'hueco' }, 'Este cliente no tiene carruseles. Créalo con Claude o en blanco: se dibuja con los colores, letras y logo de su pestaña «Marca».'));
  }

  async function cargar() {
    cambiar(cuerpo, actual === 'estilo' ? estilo.el : contenido);
    if (actual === 'estilo') { trabajos.detener(); return estilo.cargar(); }
    estilo.soltar();
    try {
      const [lista, ideas] = await Promise.all([get(`${base}/carruseles`), get(`${base}/ideas`), trabajos.cargar()]);
      if (parado) return;
      formatos = lista.formatos;
      alContar(lista.carruseles.length);
      pintaIdeas(ideas); pintaLista(lista);
    } catch (err) { fallo(err); }
  }

  const botonNuevo = boton('Nuevo carrusel', nuevo, {});
  botonNuevo.prepend(icono('mas'));
  const soltar = () => { trabajos.detener(); estilo.soltar(); };
  return { el, cargar, botonNuevo, soltar, detener: () => { parado = true; soltar(); } };
}
