// Una referencia: en los videos, explicar fotograma a fotograma qué efectos tomar y cuáles no.
import { get, post, put, patch, borrar, e } from '../api.js';
import { h, cambiar, boton, campo, selector, aviso, confirmar, migas, pestanas, fallo, icono } from '../ui.js';
import { crearReproductor } from '../reproductor/player.js';
import { crearLinea } from '../reproductor/linea-tiempo.js';

const NOMBRES = { transicion: 'Transición', texto: 'Texto / subtítulos', zoom: 'Zoom / cámara', color: 'Color', sonido: 'Sonido / música', ritmo: 'Ritmo / cortes', grafico: 'Gráfico / animación', composicion: 'Composición', otro: 'Otro' };

export async function vista(el, [cid, rid]) {
  const base = `/api/clientes/${e(cid)}/referencias/${e(rid)}`;
  let D = await get(base), reloj = null, parado = false;
  migas(['Clientes', '#/'], [D.cliente.nombre, `#/cliente/${cid}/referencias`], [D.nombre]);

  const general = h('textarea', { value: D.nota_general || '', placeholder: '¿Qué te gusta de esta referencia y qué quieres que Claude tome de ella?' });
  const cajaGeneral = h('div', { class: 'col' }, campo('Sobre toda la referencia', general), h('div', { class: 'fila' }, boton('Guardar', async () => { await patch(base, { nota_general: general.value }); aviso('Guardado'); })));
  const volver = h('a', { class: 'boton plano mini', href: `#/cliente/${cid}/referencias` }, icono('izquierda'), 'Referencias del cliente');

  if (!D.medio) {
    cambiar(el, h('div', { class: 'pagina estrecha' }, h('div', { class: 'cabeza-pagina' }, h('div', { class: 'esp' }, h('h1', null, D.nombre), h('span', { class: 'chip' }, D.tipo)), volver),
      D.estado === 'error' ? h('div', { class: 'alerta mal' }, D.error || 'No se pudo preparar') : D.estado !== 'lista' ? h('div', { class: 'alerta' }, 'Preparando la referencia…') : null,
      D.tipo === 'imagen' && D.estado === 'lista' ? h('img', { alt: D.nombre, src: `${base}/imagen`, style: { maxHeight: '65vh', maxWidth: '100%', alignSelf: 'center', borderRadius: '10px' } }) : null,
      D.texto ? h('pre', null, D.texto) : null,
      D.tipo === 'pdf' ? h('div', { class: 'hueco' }, 'El PDF se entrega a Claude tal cual al analizar.') : null,
      h('div', { class: 'caja' }, cajaGeneral)));
    if (!['lista', 'error'].includes(D.estado)) reloj = setTimeout(() => dispatchEvent(new Event('hashchange')), 2500);
    return () => clearTimeout(reloj);
  }

  const info = D.video;
  let rango = null, editando = null;
  const R = crearReproductor({ alCambiar: (t) => L.cabeza(t), alDibujar: () => { if (pGeneral.hidden) lateral.elegir('anotar'); } });
  const L = crearLinea({ pistas: [['corte', 'Cortes'], ['tomar', 'Tomar'], ['no', 'No tomar']], alIr: (t) => R.ir(R.fDe(t)), alRango: (r) => { ponRango(r); lateral.elegir('anotar'); } });

  const txtRango = h('span', { class: 'mute peq' });
  function ponRango(r) { rango = r; L.rango(r); txtRango.textContent = r ? `${r[0].toFixed(3)} – ${r[1].toFixed(3)} s · ${Math.round((r[1] - r[0]) * info.fps) + 1} fotogramas` : 'sin marcar (se usará el fotograma actual)'; }
  const inicio = () => { const t = R.tDe(R.S.f); ponRango([t, rango ? Math.max(t, rango[1]) : t]); };
  const fin = () => { const t = R.tDe(R.S.f); ponRango([rango ? Math.min(t, rango[0]) : t, t]); };
  let decision = 'tomar';
  const bSi = h('button', { type: 'button', onclick: () => elegirDecision('tomar') }, '✔ Tomar');
  const bNo = h('button', { type: 'button', onclick: () => elegirDecision('no_tomar') }, '✘ No tomar');
  function elegirDecision(d) { decision = d; bSi.classList.toggle('on', d === 'tomar'); bNo.classList.toggle('on', d === 'no_tomar'); }
  const categoria = selector(D.categorias.map((c) => [c, NOMBRES[c] || c]), 'transicion');
  const texto = h('textarea', { placeholder: 'Explica el efecto: «entra el texto de abajo con rebote, una palabra a la vez», «ese flash blanco no», «el zoom empieza justo cuando dice el nombre»…' });
  const bGuardar = boton('Guardar anotación (Ctrl+Enter)', guardar, { class: 'pri' });
  const bCancelar = boton('Cancelar edición', () => limpiar(), { class: 'mini', hidden: true });
  const titulo = h('h3', null, 'Nueva anotación');
  const pAnotar = h('div', { class: 'panel' }, titulo,
    h('div', { class: 'fila' }, boton('Inicio del efecto (I)', inicio), boton('Fin (O)', fin)), h('div', { class: 'fila' }, txtRango, boton('Quitar tramo', () => ponRango(null), { class: 'mini' })),
    h('div', { class: 'fila' }, bSi, bNo), campo('Tipo de efecto', categoria), R.barraDibujo(), texto, h('div', { class: 'fila' }, bGuardar, bCancelar));
  const lista = h('div', { class: 'lista' });
  const pLista = h('div', { class: 'panel', hidden: true }, lista);
  const recortar = async (zona) => { await post(`${base}/recorte`, { recorte: zona }); aviso('Preparando la referencia de nuevo…'); dispatchEvent(new Event('hashchange')); };
  const cajaZona = h('div', { class: 'col' }, h('h3', null, 'Zona que importa'),
    h('div', { class: 'peq mute' }, 'Si es una comparativa o tiene marcos, dibuja una caja sobre la parte que Claude debe estudiar y úsala. El original no se toca.'),
    h('div', { class: 'fila' }, boton('1. Dibujar la zona', () => { R.limpiar(); if (R.S.herr !== 'caja') R.herramienta('caja'); lateral.elegir('general'); }),
      boton('2. Usar solo esa zona', async () => {
        const caja = [...R.S.formas].reverse().find((f) => f.tipo === 'caja');
        if (!caja) return aviso('Dibuja primero una caja sobre el video', 'amar');
        await recortar(caja.c);
      }, { class: 'pri' }),
      D.recorte ? boton('Ver el video completo', () => recortar(null)) : null),
    D.recorte ? h('div', { class: 'chip azul' }, 'Ahora se estudia solo una zona') : null);
  const pGeneral = h('div', { class: 'panel', hidden: true }, cajaZona, cajaGeneral, D.transcripcion ? h('div', null, h('h3', null, 'Lo que se dice'), h('pre', null, D.transcripcion)) : null);
  const paneles = { anotar: pAnotar, lista: pLista, general: pGeneral };
  const lateral = pestanas([['anotar', 'Anotar'], ['lista', 'Anotaciones'], ['general', 'General']], 'anotar', (id) => Object.entries(paneles).forEach(([k, p]) => (p.hidden = k !== id)));
  const elegir = lateral.elegir;
  lateral.el.classList.add('segmentada');
  lateral.elegir = (id) => { elegir(id, false); Object.entries(paneles).forEach(([k, p]) => (p.hidden = k !== id)); };

  function limpiar() { editando = null; texto.value = ''; ponRango(null); R.limpiar(); R.quitarHerramienta(); titulo.textContent = 'Nueva anotación'; bCancelar.hidden = true; }

  async function guardar() {
    if (!texto.value.trim()) { aviso('Explica el efecto', 'amar'); texto.focus(); return; }
    R.pausa();
    const t = R.tDe(R.S.f);
    const [t0, t1] = rango || [t, t];
    if (R.S.f !== R.fDe(t0) && R.S.formas.length === 0) R.ir(R.fDe(t0));          // la captura muestra dónde empieza
    const cuerpo = { t0, t1, decision, categoria: categoria.value, texto: texto.value, formas: R.S.formas, captura: await R.captura() };
    if (editando) await put(`${base}/anotaciones/${e(editando)}`, cuerpo); else await post(`${base}/anotaciones`, cuerpo);
    aviso(editando ? 'Anotación actualizada' : 'Anotación guardada');
    limpiar(); await recargar();
  }

  function editar(a) {
    editando = a.id; R.ir(R.fDe(a.t0)); ponRango([a.t0, a.t1]); elegirDecision(a.decision); categoria.value = a.categoria; texto.value = a.texto;
    R.S.formas = structuredClone(a.formas || []); R.dibujar(); titulo.textContent = `Editando ${a.id}`; bCancelar.hidden = false; lateral.elegir('anotar');
  }

  function pintar() {
    const A = D.anotaciones;
    lateral.texto('lista', `Anotaciones (${A.length})`);
    cambiar(lista, A.length ? A.map((a) => h('div', { class: 'nota' },
      a.captura ? h('img', { alt: '', src: `${base}/captura?n=${e(a.captura)}&k=${e(a.t0 + a.texto.length)}`, onclick: () => R.ir(R.fDe(a.t0)) }) : h('span'),
      h('div', null, h('div', { class: 'fila' }, h('span', { class: 'chip ' + (a.decision === 'tomar' ? 'ok' : 'mal') }, a.decision === 'tomar' ? 'tomar' : 'no tomar'), h('span', { class: 'chip' }, NOMBRES[a.categoria] || a.categoria)),
        h('div', { class: 'mute peq' }, `${a.t0.toFixed(2)}–${a.t1.toFixed(2)} s`), h('div', null, a.texto),
        h('div', { class: 'fila' }, boton('Ir', () => R.ir(R.fDe(a.t0)), { class: 'mini' }), boton('Editar', () => editar(a), { class: 'mini' }),
          boton('Borrar', async () => { if (await confirmar('Borrar anotación', a.texto, 'Borrar')) { await borrar(`${base}/anotaciones/${e(a.id)}`); await recargar(); } }, { class: 'mini peligro' })))))
      : h('div', { class: 'vacio' }, 'Sin anotaciones. Muévete fotograma a fotograma, marca el inicio y el fin del efecto y explica qué tomar.'));
    const bloques = (d, clase) => A.filter((a) => a.decision === d).map((a) => ({ t0: a.t0, t1: Math.max(a.t1, a.t0 + 1 / info.fps), clase, texto: NOMBRES[a.categoria], titulo: a.texto }));
    L.pintar('tomar', bloques('tomar', 'b-tomar'));
    L.pintar('no', bloques('no_tomar', 'b-no'));
    L.pintar('corte', (D.info?.cortes || []).map((t) => ({ t0: t, t1: t + 1 / info.fps, clase: 'b-corte', titulo: `cambio de plano ${t.toFixed(2)} s` })));
  }
  async function recargar() { D = await get(base); if (!parado) pintar(); }

  cambiar(el,
    h('div', { class: 'cabecera' }, h('div', { class: 'fila' }, volver, h('h1', null, D.nombre), h('span', { class: 'esp' }), h('span', { class: 'mono mute' }, `${info.ancho}×${info.alto} · ${info.fps} fps · ${info.dur.toFixed(1)} s`))),
    h('div', { class: 'revisor' }, R.el, h('aside', { class: 'lateral' }, lateral.el, Object.values(paneles),
      h('div', { class: 'atajos' }, '← → fotograma · Mayús ±10 · Espacio reproducir · I/O tramo · B caja · F flecha · P punto')), L.el));

  const teclado = (ev) => {
    if (document.querySelector('.velo')) return;
    if ((ev.metaKey || ev.ctrlKey) && ev.key === 'Enter') { ev.preventDefault(); guardar().catch(fallo); return; }
    if (['TEXTAREA', 'INPUT', 'SELECT'].includes(document.activeElement?.tagName)) return;
    if (!ev.ctrlKey && !ev.metaKey && ev.key.toLowerCase() === 'i') inicio();
    else if (!ev.ctrlKey && !ev.metaKey && ev.key.toLowerCase() === 'o') fin();
    else R.tecla(ev);
  };
  addEventListener('keydown', teclado);

  elegirDecision('tomar'); ponRango(null);
  L.cargar(D.medio, info); pintar();
  await R.cargar(D.medio, info);
  pintar();
  return () => { parado = true; removeEventListener('keydown', teclado); R.destruir(); };
}
