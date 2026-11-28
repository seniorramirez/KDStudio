// Probar estilos sobre un video: una vista previa por estilo, una al lado de otra, sin tocar el video.
import { get, post, e } from '../api.js';
import { h, cambiar, boton, campo, selector, aviso, fallo } from '../ui.js';
import { panelTrabajo, chipEstado, activo } from '../trabajos.js';

const corto = (n) => n.replace(/^.*\//, '').replace(/^FINAL - /, '').replace(/\.(mp4|mov|m4v|mkv|webm)$/i, '');

export function crearMuestras({ vid, datos, alUsar }) {
  const el = h('div', { class: 'pagina' });
  let parado = false, reloj = null, paneles = [];

  function soltar() { clearTimeout(reloj); paneles.forEach((p) => p.detener()); paneles = []; }

  async function pintar() {
    soltar();
    const I = datos();
    const estilos = I.cliente.estilos || [];
    const versiones = I.versiones.filter((v) => !v.error && !v.descartada);
    const todas = (await get(`/api/trabajos?video=${e(vid)}`)).filter((j) => j.tipo === 'muestra');
    if (parado) return;
    // la última muestra de cada estilo
    const ultima = {};
    for (const j of todas) if (!ultima[j.skill]) ultima[j.skill] = j;

    const marcados = new Set();
    const elegirVersion = selector(versiones.slice().reverse().map((v) => [v.nombre, `${corto(v.nombre)}${v.modo === 'toma' ? ' (toma sin editar)' : v.capas ? ` (${v.capas} capa(s) encima)` : ''}`]), versiones[versiones.length - 1]?.nombre);
    const indicaciones = h('textarea', { placeholder: 'Opcional: «solo los primeros 20 segundos», «sin sonidos», «usa el logo nuevo»…' });
    const esToma = () => versiones.find((v) => v.nombre === elegirVersion.value)?.modo === 'toma';
    // Aplicar: un solo pedido a Claude que crea la versión. Sobre la toma sin editar es la primera edición completa.
    const aplicar = async (x) => {
      await post('/api/trabajos', esToma()
        ? { tipo: 'primera_edicion', video: vid, modo: 'completo', skill: x.id, pedido: indicaciones.value }
        : { tipo: 'ajuste', video: vid, toda_la_skill: true, skill: x.id, version: elegirVersion.value, pedido: indicaciones.value });
      aviso(`Aplicando «${x.nombre}»: se crea una versión nueva`);
      alUsar();
    };
    const formulario = !estilos.length
      ? h('div', { class: 'hueco' }, 'Este cliente no tiene estilos aprobados. Créalos en Cliente → Estilos.')
      : !versiones.length ? h('div', { class: 'hueco' }, 'Este video todavía no tiene toma ni versiones. Elige su toma en «Montaje».')
        : h('div', { class: 'col' }, h('div', { class: 'caja' }, h('h2', null, 'Aplicar un estilo'),
          h('p', { class: 'mute peq' }, 'Un solo pedido a Claude: aplica todo lo que pueda del estilo y monta una versión nueva. Las anteriores no se pisan. Si la versión ya tiene textos o efectos encima, Claude parte de ellos. Sobre la toma sin editar hace la primera edición completa (cortes, subtítulos y estilo).'),
          campo('Sobre', elegirVersion), indicaciones,
          h('div', { class: 'fila' }, estilos.map((x) => boton(`Aplicar «${x.nombre}»`, () => aplicar(x), { class: x.defecto ? 'pri' : '' })))),
        h('details', { class: 'caja' }, h('summary', null, h('b', null, 'Comparar antes con muestras'), h('span', { class: 'mute peq' }, ' · un pedido a Claude por cada estilo marcado')),
          h('p', { class: 'mute peq' }, 'Útil cuando dudas entre varios: cada estilo se prepara sobre el video elegido y se monta una vista previa rápida, sin tocar el video. Si eliges una versión con textos o efectos encima, la muestra parte de ella sin ellos. «Usar este estilo» monta después la versión con esas capas sin gastar más.'),
          h('div', { class: 'fila' }, estilos.map((x) => h('label', { class: 'opcion' }, h('input', { type: 'checkbox', onchange: (ev) => (ev.target.checked ? marcados.add(x.id) : marcados.delete(x.id)) }),
            x.nombre, x.defecto ? h('span', { class: 'chip azul' }, 'por defecto') : null))),
          h('div', { class: 'fila' }, boton('Crear muestras', async () => {
            if (!marcados.size) return aviso('Marca al menos un estilo', 'amar');
            const fallos = [];
            for (const sid of marcados) {
              try { await post('/api/trabajos', { tipo: 'muestra', video: vid, skill: sid, version: elegirVersion.value, pedido: indicaciones.value }); } catch (err) { fallos.push(err.message); }
            }
            if (fallos.length) aviso(fallos.join(' · '), 'amar'); else aviso('Muestras en marcha: se preparan una tras otra');
            await pintar();
          }))));

    const tarjetas = estilos.filter((x) => ultima[x.id]).map((x) => {
      const j = ultima[x.id];
      const cuerpo = h('div', { class: 'col' });
      if (j.estado === 'listo') {
        cuerpo.append(h('video', { class: 'previa', controls: true, playsInline: true, preload: 'metadata', src: `/api/trabajos/${e(j.id)}/previa?k=${e(j.actualizado)}` }),
          h('div', { class: 'peq mute' }, `Sobre ${corto(j.version || '')}, sin sus capas · ${j.capas_muestra ?? '?'} capa(s) · calidad baja`),
          j.resultado?.resumen ? h('details', null, h('summary', null, 'Lo que hizo Claude'), h('div', { class: 'peq resumen' }, j.resultado.resumen)) : null,
          h('div', { class: 'fila' }, boton('Usar este estilo', async () => {
            await post(`/api/trabajos/${e(j.id)}/usar`, {});
            aviso('Montando la versión con este estilo (sin volver a llamar a Claude)');
            alUsar();
          }, { class: 'pri', title: 'Monta una versión nueva del video con estas mismas capas' })));
      } else {
        const p = panelTrabajo(j.id, () => pintar().catch(fallo));
        paneles.push(p);
        cuerpo.append(p.el);
      }
      return h('div', { class: 'tarjeta prueba-estilo' }, h('div', { class: 'fila' }, h('strong', null, x.nombre), chipEstado(j.estado), h('span', { class: 'esp' }),
        h('span', { class: 'mute peq' }, j.creado.slice(0, 16))), cuerpo);
    });
    cambiar(el, formulario, tarjetas.length ? h('div', { class: 'rejilla muestras' }, tarjetas) : null);
    if (todas.some((j) => activo(j))) reloj = setTimeout(() => pintar().catch(fallo), 4000);
  }

  return { el, abrir: () => pintar().catch(fallo), detener: () => { parado = true; soltar(); }, pausar: soltar };
}
