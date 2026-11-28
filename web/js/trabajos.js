// Panel de un trabajo: progreso en vivo, aprobación de cambios, preguntas, reintentar y deshacer.
import { get, post, e } from './api.js';
import { h, cambiar, boton, aviso, confirmar, diffEn, fallo } from './ui.js';
import * as indicador from './indicador.js';

export const ESTADOS = {
  en_cola: ['En cola', 'azul'], ejecutando: ['Trabajando', 'azul'], pregunta: ['Necesita tu respuesta', 'amar'], aprobacion: ['Espera tu aprobación', 'amar'],
  listo: ['Listo', 'ok'], error: ['Error', 'mal'], cancelado: ['Cancelado', ''], interrumpido: ['Interrumpido', 'mal'], deshecho: ['Deshecho', ''],
};
const DOCUMENTOS = ['propuesta', 'informe'];
export const activo = (j) => ['en_cola', 'ejecutando'].includes(j.estado);
export const chipEstado = (estado) => h('span', { class: 'chip ' + (ESTADOS[estado]?.[1] || '') }, ESTADOS[estado]?.[0] || estado);

/** Devuelve { el, detener }. «alTerminar» se llama cuando el trabajo cambia a un estado de reposo. */
export function panelTrabajo(id, alTerminar = () => {}) {
  const cabecera = h('div', { class: 'fila' });
  const eventos = h('div', { class: 'eventos' });
  const controles = h('div', { class: 'col' });
  const avance = h('div', { class: 'avance', hidden: true });
  const el = h('div', { class: 'caja' }, cabecera, avance, eventos, controles);
  let desde = 0, reloj = null, parado = false, clave = '', previo = null;

  async function ciclo() {
    if (parado) return;
    try {
      const d = await get(`/api/trabajos/${e(id)}?desde=${desde}`);
      if (parado) return;
      const j = d.trabajo;
      const abajo = eventos.scrollTop + eventos.clientHeight >= eventos.scrollHeight - 10;
      for (const ev of d.eventos) {
        desde = ev.n;
        eventos.append(h('div', { class: 'ev ' + (ev.tipo === 'aviso' ? 'aviso-ev' : ev.tipo) }, h('time', null, ev.hora), h('span', null, ev.texto)));
      }
      if (abajo) eventos.scrollTop = eventos.scrollHeight;
      eventos.hidden = !eventos.childElementCount;
      pintar(j);
      if (previo && ['en_cola', 'ejecutando'].includes(previo) && !activo(j)) alTerminar(j);
      previo = j.estado;
      if (activo(j)) reloj = setTimeout(ciclo, 1000);
    } catch (err) { if (!parado) { fallo(err); reloj = setTimeout(ciclo, 5000); } }
  }

  const reanudar = async () => { clearTimeout(reloj); clave = ''; previo = 'en_cola'; await ciclo(); };
  const orden = (nombre, cuerpo) => async () => { await post(`/api/trabajos/${e(id)}/${nombre}`, cuerpo); await reanudar(); if (['deshacer', 'cancelar', 'rechazar'].includes(nombre)) alTerminar(); };

  function pintar(j) {
    const uso = j.uso?.ventanas;
    cambiar(cabecera, activo(j) ? h('span', { class: 'girando' }) : null, h('strong', null, j.titulo), chipEstado(j.estado), h('span', { class: 'esp' }),
      uso?.five_hour != null ? h('span', { class: 'peq mute', title: 'Uso de tu plan de Claude' }, `plan: ${Math.round(uso.five_hour * 100)} % de 5 h${uso.seven_day != null ? ` · ${Math.round(uso.seven_day * 100)} % semanal` : ''}`) : null,
      h('span', { class: 'peq mute' }, j.creado.slice(0, 16)));
    avance.hidden = !activo(j);
    if (activo(j)) cambiar(avance, h('div', { class: 'fila' }, h('span', null, textoFase(j)), h('span', { class: 'esp' }), j.progreso != null ? h('b', null, j.progreso + ' %') : null), barraAvance(j));
    const nueva = `${j.estado}|${j.etapa}|${j.propuesta.length}|${j.esperando || ''}`;
    if (nueva === clave) return;          // no redibujar mientras el usuario escribe
    clave = nueva;
    const partes = [];
    // en «toda la skill» solo se enseña lo que añadiste: el resto es el texto fijo que envía la aplicación
    const pedido = j.toda_la_skill ? ['aplicar todo lo posible de la skill', j.pedido.split('\n\nAdemás: ')[1]].filter(Boolean).join('. Además: ') : j.pedido;
    if (pedido) partes.push(h('div', { class: 'peq mute' }, 'Pediste: ' + pedido));
    if (j.error) partes.push(h('div', { class: 'alerta mal' }, j.error.mensaje));
    const r = j.resultado;
    if (r?.resumen && !activo(j)) partes.push(h('div', { class: 'item' }, r.resumen));
    if (r?.como_usarlo && !activo(j)) partes.push(h('div', null, h('h3', null, 'Cómo usarlo'), h('pre', null, r.como_usarlo)));
    if (r?.notas?.length && !activo(j)) {
      const nombres = { aplicada: ['aplicada', 'ok'], no_posible: ['no posible', 'mal'], pregunta: ['pregunta', 'amar'] };
      partes.push(h('div', null, h('h3', null, 'Tus notas'), r.notas.map((n) => h('div', { class: 'item' }, h('b', null, `#${n.id} `), h('span', { class: 'chip ' + nombres[n.estado]?.[1] }, nombres[n.estado]?.[0] || n.estado), ' ', n.detalle))));
    }
    if (r?.preguntas?.length && !activo(j)) partes.push(h('div', { class: 'alerta' }, 'Claude pregunta:\n• ' + r.preguntas.join('\n• ')));
    const reglas = [...(r?.reglas_propuestas || []), ...(r?.cambios_estilo || [])];
    if (reglas.length && !activo(j)) {
      partes.push(h('div', null, h('h3', null, '¿Recordar para este cliente?'), reglas.map((t) => {
        const b = boton('Añadir a la guía', async () => { await post(`/api/clientes/${e(j.cliente)}/reglas`, { regla: t }); b.disabled = true; b.textContent = 'Añadida'; }, { class: 'mini' });
        return h('div', { class: 'item fila' }, h('span', { class: 'esp' }, t), b);
      })));
    }
    if (j.estado === 'aprobacion' && j.esperando === 'imagen') {
      const otra = h('textarea', { rows: 3, maxLength: 1500, value: j.pedido, 'aria-label': 'Descripción de la imagen' });
      partes.push(h('div', { class: 'col' }, h('h3', null, '¿Usar esta imagen?'),
        h('img', { class: 'imagen-ia', alt: 'Imagen generada', src: `/api/trabajos/${e(id)}/imagen` }),
        h('div', { class: 'fila' }, boton('Usar esta imagen', orden('aprobar'), { class: 'pri' }), boton('Descartar', orden('rechazar'), { class: 'peligro' })),
        h('details', null, h('summary', null, 'Corregir la descripción y generar otra'), h('div', { class: 'col' }, otra, h('div', { class: 'fila' }, boton('Descartar y generar otra', async () => {
          await post(`/api/trabajos/${e(id)}/rechazar`);
          await post('/api/trabajos', { tipo: 'imagen', destino: j.destino, cliente: j.cliente, carrusel: j.carrusel, lamina: j.lamina, video: j.video, referencia: j.referencia, pedido: otra.value });
          await reanudar(); alTerminar();
        }))))));
    } else if (j.estado === 'aprobacion' && j.esperando === 'previa') {
      partes.push(h('div', { class: 'col' }, h('h3', null, 'Vista previa en baja calidad'),
        h('video', { class: 'previa', controls: true, playsInline: true, preload: 'metadata', src: `/api/trabajos/${e(id)}/previa` }),
        h('div', { class: 'fila' }, boton('Montar en calidad final', orden('aprobar'), { class: 'pri' }), boton('Descartar estos cambios', orden('rechazar'), { class: 'peligro' }))));
    } else if (j.estado === 'aprobacion') {
      const omitir = new Set();
      partes.push(h('div', { class: 'col' }, h('h3', null, 'Revisa antes de aplicar'),
        j.propuesta.map((c) => h('div', { class: 'col' },
          h('label', { class: 'opcion' }, h('input', { type: 'checkbox', checked: true, onchange: (ev) => (ev.target.checked ? omitir.delete(c.nombre) : omitir.add(c.nombre)) }),
            h('span', null, h('b', null, c.nombre), ' ', c.codigo ? h('span', { class: 'chip mal' }, 'código que se ejecutará') : c.sensible ? h('span', { class: 'chip amar' }, 'estilo del cliente') : h('span', { class: 'chip' }, 'este video'))),
          diffEn(c.diff))),
        h('div', { class: 'fila' }, boton('Aprobar lo marcado', () => orden('aprobar', { omitir: [...omitir] })(), { class: 'pri' }), boton('Rechazar todo', orden('rechazar'), { class: 'peligro' }))));
    }
    if (j.estado === 'pregunta') {
      const t = h('textarea', { placeholder: 'Responde aquí…' });
      partes.push(h('div', { class: 'col' }, t, h('div', { class: 'fila' }, boton('Responder', async () => { if (!t.value.trim()) return aviso('Escribe la respuesta', 'amar'); await orden('responder', { texto: t.value })(); }, { class: 'pri' }))));
    }
    const botones = [];
    if ((activo(j) || ['pregunta', 'aprobacion'].includes(j.estado)) && j.esperando !== 'imagen') botones.push(boton('Cancelar', orden('cancelar'), { class: 'peligro' }));
    if (['error', 'cancelado', 'interrumpido'].includes(j.estado) && j.etapa < j.etapas.length) botones.push(boton('Reintentar', orden('reintentar'), { class: 'pri' }));
    if (j.video && j.aplicado && ['listo', 'error', 'cancelado', 'interrumpido'].includes(j.estado)) {
      botones.push(boton('Deshacer cambios', async () => {
        if (await confirmar('Deshacer', 'Los archivos vuelven a como estaban antes de este trabajo y la versión generada queda descartada (no se borra).', 'Deshacer')) await orden('deshacer')();
      }));
    }
    if (j.estado === 'error' && j.error?.tipo === 'montaje') {
      botones.push(boton('Pedir a Claude que lo arregle', async () => {
        await post('/api/trabajos', { tipo: 'ajuste', video: j.video, pedido: 'El montaje falló con este mensaje. Revisa los archivos y corrige la causa:\n' + j.error.mensaje.slice(-3000) });
        aviso('Pedido enviado'); location.hash = `#/video/${j.video}/pedir`; dispatchEvent(new Event('hashchange'));
      }));
    }
    if (j.video && j.salida && j.estado === 'listo') botones.push(h('a', { class: 'boton', href: `#/video/${j.video}/revisar/${e(j.salida)}` }, 'Ver ' + j.salida.replace(/^FINAL - /, '')));
    if (j.etapas.includes('montar') && !activo(j)) {
      const detalle = h('pre', { hidden: true });
      botones.push(boton('Registro técnico', async () => { detalle.hidden = !detalle.hidden; if (!detalle.hidden) detalle.textContent = (await get(`/api/trabajos/${e(id)}/registro`)).texto || '(vacío)'; }, { class: 'mini' }));
      partes.push(detalle);
    }
    if (j.tipo === 'analizar' && j.estado === 'listo') botones.push(h('a', { class: 'boton', href: `#/cliente/${j.cliente}/skill` }, 'Revisar el estilo'));
    if (j.tipo === 'carrusel' && j.carrusel && j.estado === 'listo' && !location.hash.startsWith(`#/carrusel/${j.cliente}/${j.carrusel}`)) {
      botones.push(h('a', { class: 'boton pri', href: `#/carrusel/${j.cliente}/${j.carrusel}` }, 'Revisar el carrusel'));
    }
    if (DOCUMENTOS.includes(j.tipo) && j.documento && j.estado === 'listo' && !location.hash.startsWith(destino(j))) {
      botones.push(h('a', { class: 'boton pri', href: destino(j) }, j.tipo === 'informe' ? 'Revisar el informe' : 'Revisar la propuesta'));
    }
    partes.push(h('div', { class: 'fila' }, botones));
    cambiar(controles, partes);
  }

  ciclo();
  return { el, detener: () => { parado = true; clearTimeout(reloj); } };
}

const textoFase = (j) => (j.estado === 'en_cola' ? 'En cola: empieza cuando termine el anterior' : j.fase || 'Trabajando…');
// sin porcentaje, la barra se mueve sola (el programa no dice cuánto falta)
const barraAvance = (j) => (j.progreso != null ? h('progress', { max: 100, value: j.progreso }) : h('progress', { max: 100 }));

/** Indicador de la barra superior e icono de la pestaña: qué está en marcha, cuánto lleva y aviso al terminar. */
export function vigilarBarra(barra, indicadorBoton) {
  const ocultar = () => { indicadorBoton.hidden = true; barra.hidden = true; indicadorBoton.setAttribute('aria-expanded', 'false'); };
  let enMarcha = new Map(), pintado = '', pidiendo = false, tic = 0, hay = false;
  async function consultar() {
    pidiendo = true;
    try {
      const todos = await get('/api/trabajos');
      const vivos = todos.filter((j) => ['en_cola', 'ejecutando', 'pregunta', 'aprobacion'].includes(j.estado));
      for (const [id] of enMarcha) {
        const j = todos.find((x) => x.id === id);
        if (!j || activo(j)) continue;
        const nombre = j.video_titulo || j.titulo;
        if (j.estado === 'listo') { indicador.terminado('listo'); aviso(`Terminado: ${nombre}`); }
        else if (j.estado === 'error') { indicador.terminado('error'); aviso(`Falló: ${nombre}`, 'mal'); }
        else if (['pregunta', 'aprobacion'].includes(j.estado)) { indicador.terminado('espera'); aviso(`${ESTADOS[j.estado][0]}: ${nombre}`, 'amar'); }
      }
      enMarcha = new Map(vivos.filter(activo).map((j) => [j.id, j]));
      const actual = vivos.find((j) => j.estado === 'ejecutando') || vivos.find(activo);
      indicador.trabajando(actual ? { progreso: actual.progreso ?? null } : null);
      hay = vivos.length > 0;
      if (!hay) ocultar(); else indicadorBoton.hidden = false;
      const firma = JSON.stringify(vivos.map((j) => [j.id, j.estado, j.fase, j.progreso]));
      if (firma !== pintado) {
        pintado = firma;
        const esperan = vivos.filter((j) => !activo(j)).length;
        indicadorBoton.classList.toggle('espera', esperan > 0);
        cambiar(indicadorBoton, actual ? h('span', { class: 'girando' }) : h('span', { class: 'punto-aviso' }),
          h('span', null, [`${vivos.length} ${vivos.length === 1 ? 'trabajo' : 'trabajos'}`, actual?.progreso != null ? `${actual.progreso} %` : null, esperan ? 'te necesita' : null].filter(Boolean).join(' · ')));
        cambiar(barra, vivos.map((j) => h('a', { class: activo(j) ? '' : 'espera', href: destino(j) },
          activo(j) ? h('span', { class: 'girando' }) : '● ', ` ${j.cliente_nombre} · ${j.video_titulo || j.titulo} — `,
          activo(j) ? [textoFase(j), ' ', barraAvance(j), j.progreso != null ? ` ${j.progreso} %` : ''] : ESTADOS[j.estado][0])));
      }
    } catch { ocultar(); } finally { pidiendo = false; }
  }
  // El reloj va en un «worker»: el navegador no lo frena cuando la pestaña está en segundo plano.
  const reloj = new Worker('js/reloj.js');
  reloj.onmessage = () => {
    indicador.animar();
    if (!pidiendo && tic++ % (hay ? 3 : 10) === 0) consultar();
  };
  consultar();
}

export function destino(j) {
  if (j.tipo === 'imagen') return j.destino === 'video' ? `#/video/${j.video}/pedir` : `#/carrusel/${j.cliente}/${j.carrusel}`;
  if (j.tipo === 'estilo_carrusel') return `#/cliente/${j.cliente}/carruseles/estilo`;
  if (j.video) return `#/video/${j.video}/${j.tipo === 'muestra' ? 'estilos' : 'pedir'}`;
  if (j.tipo === 'preparar_ref') return `#/cliente/${j.cliente}/referencias`;
  if (j.tipo === 'perfil_ia') return `#/cliente/${j.cliente}/perfil`;
  if (j.tipo === 'carrusel' && j.carrusel) return `#/carrusel/${j.cliente}/${j.carrusel}`;
  if (j.tipo === 'carrusel' || j.tipo === 'ideas') return `#/cliente/${j.cliente}/carruseles`;
  if (DOCUMENTOS.includes(j.tipo)) return j.documento ? `#/documento/${j.cliente}/${j.tipo}/${j.documento}` : `#/cliente/${j.cliente}/crecimiento/${j.tipo}s`;
  return `#/cliente/${j.cliente}/skill`;
}
