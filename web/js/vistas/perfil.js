// Cuestionario de un cliente (pestaña «Perfil») y su kit de marca (pestaña «Marca»).
import { get, put, post, e } from '../api.js';
import { h, cambiar, boton, campo, selector, aviso, bloque, fallo } from '../ui.js';
import { grupoTrabajos } from './trabajos-cliente.js';

// Lo escrito y no guardado sobrevive a cambiar de pestaña o de pantalla (no a cerrar la página, que avisa).
const borradores = new Map();
addEventListener('beforeunload', (ev) => { if (borradores.size) ev.preventDefault(); });

/** Armazón común: carga, borrador, barra de guardar. «dibujar(datos, valores, tocado, repintar)» devuelve los nodos.
 *  «extra()» trae algo más antes de pintar (queda en datos.extra). */
function panel({ url, clave, extraer, cuerpo, dibujar, extra }) {
  const el = h('div', { class: 'col' }, h('p', { class: 'mute' }, 'Cargando…'));
  const estado = h('span', { class: 'mute peq', role: 'status' });
  let datos = null, turno = 0;

  function pintar() {
    const valores = borradores.get(clave) || structuredClone(extraer(datos));
    const tocado = () => { borradores.set(clave, valores); estado.textContent = 'Cambios sin guardar'; guardar.disabled = descartar.disabled = false; };
    const guardar = boton('Guardar', async () => {
      datos = { ...(await put(url, cuerpo(valores))), extra: datos.extra };
      borradores.delete(clave); aviso('Guardado'); pintar();
    }, { class: 'pri' });
    const descartar = boton('Descartar cambios', async () => { borradores.delete(clave); pintar(); }, { class: 'plano' });
    const pendiente = borradores.has(clave);
    estado.textContent = pendiente ? 'Cambios sin guardar' : '';
    cambiar(el, dibujar(datos, valores, tocado, pintar), h('div', { class: 'barra-guardar' }, estado, h('span', { class: 'esp' }), descartar, guardar));
    guardar.disabled = descartar.disabled = !pendiente;
  }

  async function cargar() {
    const mio = ++turno;
    try {
      const d = await get(url);
      if (extra) d.extra = await extra();
      if (mio === turno) { datos = d; pintar(); }
    } catch (err) { fallo(err); }
  }
  return { el, cargar };
}

// ---------------------------------------------------------------- cuestionario
export function panelPerfil(cid) {
  const trabajos = grupoTrabajos(cid, (j) => j.tipo === 'perfil_ia', () => p.cargar(), { soloVigente: true });
  const p = panel({
    url: `/api/clientes/${e(cid)}/perfil`, clave: `perfil:${cid}`,
    extraer: (d) => d.respuestas, cuerpo: (v) => ({ respuestas: v }),
    // el último pedido: si terminó, sus respuestas propuestas
    extra: () => trabajos.cargar(),
    dibujar(D, valores, tocado, repintar) {
      const { hechas, total, bloques } = D.avance;
      const ultimo = D.extra.find((j) => j.tipo === 'perfil_ia' && j.estado === 'listo');
      const propuestas = new Map((ultimo?.resultado?.propuestas || []).map((x) => [`${x.bloque}.${x.campo}`, x]));
      const poner = (b, c, v) => {
        valores[b] = { ...(valores[b] || {}) };
        if (v === null) delete valores[b][c]; else valores[b][c] = v;
        tocado();
      };
      const distinta = (x) => JSON.stringify(valores[x.bloque]?.[x.campo] ?? null) !== JSON.stringify(x.valor);
      const vacias = [...propuestas.values()].filter((x) => valores[x.bloque]?.[x.campo] === undefined);
      return [
        h('div', { class: 'resumen-perfil' }, h('div', { class: 'fila' }, h('b', null, `${hechas} de ${total} preguntas respondidas`),
          h('span', { class: 'esp' }), D.actualizado ? h('span', { class: 'mute peq' }, `Guardado el ${D.actualizado.slice(0, 16)}`) : null),
        h('progress', { max: total, value: hechas, 'aria-label': 'Preguntas respondidas' }),
        h('p', { class: 'mute peq' }, 'Responde lo que sepas. Lo que quede vacío no se inventa.'),
        h('div', { class: 'fila' }, boton('Proponer respuestas con Claude', async () => {
          await post('/api/trabajos', { tipo: 'perfil_ia', cliente: cid }); aviso('Pedido enviado a Claude'); await p.cargar();
        }), vacias.length ? boton(`Usar las ${vacias.length} propuestas en preguntas vacías`, async () => { vacias.forEach((x) => poner(x.bloque, x.campo, x.valor)); repintar(); }, { class: 'pri' }) : null,
        h('span', { class: 'mute peq' }, 'Mira sus referencias, su guía y sus videos. Usa tu plan; tú decides qué se guarda.'))),
        trabajos.el,
        ultimo?.resultado?.sin_datos?.length ? h('details', null, h('summary', null, `Claude no encontró datos para ${ultimo.resultado.sin_datos.length} pregunta(s)`), h('ul', { class: 'peq mute sangrada' }, ultimo.resultado.sin_datos.map((x) => h('li', null, x)))) : null,
        h('div', { class: 'bloques' }, D.cuestionario.map((b) => bloque(b.titulo, `${b.ayuda} ${bloques[b.id].hechas}/${bloques[b.id].total}`,
          b.campos.map((c) => {
            const x = propuestas.get(`${b.id}.${c.id}`);
            const campoEl = pregunta(c, valores[b.id]?.[c.id], (v) => poner(b.id, c.id, v));
            if (!x || !distinta(x)) return campoEl;
            return h('div', { class: 'con-propuesta' }, campoEl, h('div', { class: 'propuesta' },
              h('div', { class: 'esp' }, h('b', null, 'Claude propone: '), enPalabras(c, x.valor),
                h('div', { class: 'mute peq' }, `Confianza ${x.confianza}${x.fuente ? ` · ${x.fuente}` : ''}`)),
              boton('Usar', async () => { poner(b.id, c.id, x.valor); repintar(); }, { class: 'mini' })));
          })))),
      ];
    },
  });
  return { ...p, soltar: () => trabajos.detener() };
}

function enPalabras(c, v) {
  const nombre = (x) => c.opciones?.find((o) => o.valor === x)?.nombre || String(x);
  return Array.isArray(v) ? v.map(nombre).join(' · ') : nombre(v);
}

function pregunta(c, valor, poner) {
  const ej = c.ejemplo ? `Ej.: ${c.ejemplo}` : '';
  if (c.tipo === 'opcion') {
    const s = selector([['', 'Sin responder'], ...c.opciones.map((o) => [o.valor, o.nombre])], valor || '', { onchange: () => poner(s.value || null) });
    return campo(c.pregunta, s);
  }
  if (c.tipo === 'varias') {
    const marcadas = new Set(valor || []);
    return h('fieldset', { class: 'campo grupo' }, h('legend', null, c.pregunta), h('div', { class: 'fila' }, c.opciones.map((o) =>
      h('label', { class: 'opcion' }, h('input', { type: 'checkbox', checked: marcadas.has(o.valor), onchange: (ev) => {
        if (ev.target.checked) marcadas.add(o.valor); else marcadas.delete(o.valor);
        poner(marcadas.size ? c.opciones.map((x) => x.valor).filter((x) => marcadas.has(x)) : null);
      } }), o.nombre))));
  }
  if (c.tipo === 'numero') {
    const n = h('input', { type: 'number', min: c.minimo, max: c.maximo, step: 1, value: valor ?? '', placeholder: ej, oninput: () => poner(n.value === '' ? null : Number(n.value)) });
    return campo(c.pregunta, n, `Entre ${c.minimo} y ${c.maximo}`);
  }
  if (c.tipo === 'lista') {
    // las líneas se separan al escribir; el servidor quita las vacías
    const t = h('textarea', { value: (valor || []).join('\n'), placeholder: ej, rows: 3, oninput: () => poner(t.value.trim() ? t.value.split('\n') : null) });
    return campo(c.pregunta, t, c.formato ? null : 'Una por línea');
  }
  const x = c.tipo === 'largo' ? h('textarea', { rows: 3 }) : h('input', { type: 'text' });
  x.value = valor || ''; x.placeholder = ej;
  x.addEventListener('input', () => poner(x.value.trim() ? x.value : null));
  return campo(c.pregunta, x);
}

// ---------------------------------------------------------------- kit de marca
const fuentesCargadas = new Map();          // nombre de archivo → familia lista para usar (o null si el navegador no puede)

function familia(cid, nombre) {
  if (!nombre) return Promise.resolve(null);
  const clave = `${cid}/${nombre}`;
  if (!fuentesCargadas.has(clave)) {
    const f = `kit-${fuentesCargadas.size}`;
    const cara = new FontFace(f, `url("/api/clientes/${e(cid)}/fuente?n=${e(nombre)}")`);
    fuentesCargadas.set(clave, cara.load().then(() => { document.fonts.add(cara); return f; }).catch(() => null));
  }
  return fuentesCargadas.get(clave);
}

function luz(hex) {
  const [r, g, b] = [1, 3, 5].map((i) => { const c = parseInt(hex.slice(i, i + 2), 16) / 255; return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4; });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
const contraste = (a, b) => { const [x, y] = [luz(a), luz(b)].sort((m, n) => n - m); return (x + 0.05) / (y + 0.05); };
const PARES = [['texto', 'fondo', 4.5, 'Texto sobre el fondo'], ['acento', 'fondo', 3, 'Acento sobre el fondo (letra grande)'], ['texto', 'secundario', 4.5, 'Texto sobre el secundario']];
const HEX = /^#[0-9a-fA-F]{6}$/;

export function panelKit(cid) {
  return panel({
    url: `/api/clientes/${e(cid)}/kit`, clave: `kit:${cid}`,
    extraer: (d) => d.kit, cuerpo: (v) => v,
    dibujar(D, kit, tocado) {
      const archivo = (p) => `/api/clientes/${e(cid)}/archivo?ruta=${e(p)}`;
      const revision = h('ul', { class: 'contrastes' });
      const portada = h('div', { class: 'lamina' }), punto = h('div', { class: 'lamina' });
      const cambio = () => { tocado(); vista(); };

      async function vista() {
        const c = Object.fromEntries(Object.entries(kit.colores).map(([k, v]) => [k, HEX.test(v) ? v : '#888888']));
        cambiar(revision, PARES.map(([a, b, minimo, nombre]) => {
          const r = contraste(c[a], c[b]);
          return h('li', null, h('span', { class: 'estado ' + (r >= minimo ? 'ok' : 'amar') }, nombre),
            h('span', { class: 'mono mute' }, `${r.toFixed(1)} : 1`), r >= minimo ? null : h('span', { class: 'chip amar' }, 'se leerá mal'));
        }));
        const [titulos, cuerpo] = await Promise.all([familia(cid, kit.fuentes.titulos), familia(cid, kit.fuentes.cuerpo)]);
        const pie = () => h('div', { class: 'lamina-pie' }, kit.logo ? h('img', { alt: 'Logo', src: archivo(kit.logo) }) : null, h('span', null, kit.firma.usuario || '@usuario'));
        const titulo = (texto, clase) => h('div', { class: clase }, texto);
        for (const [caja, fondo] of [[portada, c.fondo], [punto, c.secundario]]) {
          Object.assign(caja.style, { background: fondo, color: c.texto, fontFamily: cuerpo ? `"${cuerpo}"` : '' });
        }
        const grande = titulo('Cinco ideas que vale la pena guardar', 'lamina-titulo');
        const numero = titulo('01', 'lamina-numero');
        const sub = titulo('Empieza por lo importante', 'lamina-subtitulo');
        for (const x of [grande, numero, sub]) x.style.fontFamily = titulos ? `"${titulos}"` : '';
        const raya = h('div', { class: 'lamina-raya' });
        raya.style.background = c.acento; numero.style.color = c.acento;
        cambiar(portada, raya, grande, h('div', null, 'Desliza para ver'), pie());
        cambiar(punto, numero, sub, h('div', null, 'Una idea por lámina, con frases cortas.'), pie());
      }

      const colores = D.roles.map(({ id, nombre }) => {
        const muestra = h('input', { type: 'color', value: HEX.test(kit.colores[id]) ? kit.colores[id].toLowerCase() : '#888888', 'aria-label': `Elegir el color de ${nombre}` });
        const texto = h('input', { type: 'text', value: kit.colores[id], maxLength: 7, spellcheck: false, 'aria-label': `Código del color de ${nombre}` });
        const poner = (v) => { kit.colores[id] = v; if (HEX.test(v)) muestra.value = v.toLowerCase(); cambio(); };
        muestra.addEventListener('input', () => { texto.value = muestra.value.toUpperCase(); poner(texto.value); });
        texto.addEventListener('input', () => poner(texto.value.trim()));
        const propios = D.sugeridos.length ? selector([['', 'Del cliente…'], ...D.sugeridos.map((s) => [s.color, `${s.nombre} ${s.color}`])], '', {
          'aria-label': `Usar un color del cliente como ${nombre}`,
          onchange: () => { if (propios.value) { texto.value = propios.value; poner(propios.value); propios.value = ''; } } }) : null;
        return h('div', { class: 'color-rol' }, h('span', null, nombre), muestra, texto, propios);
      });

      const fuente = (id, nombre) => {
        const grupos = [['cliente', 'Del cliente'], ['skill', 'De la skill'], ['sistema', 'Del equipo']];
        const s = h('select', { onchange: () => { kit.fuentes[id] = s.value; cambio(); } }, h('option', { value: '' }, 'La de la aplicación'),
          grupos.filter(([g]) => D.fuentes[g].length).map(([g, titulo]) => h('optgroup', { label: titulo }, D.fuentes[g].map((n) => h('option', { value: n }, n.replace(/\.(ttf|otf|ttc)$/i, ''))))));
        s.value = kit.fuentes[id] || '';
        return campo(nombre, s);
      };
      const firma = (id, nombre, ej) => {
        const x = h('input', { type: 'text', value: kit.firma[id] || '', placeholder: ej, oninput: () => { kit.firma[id] = x.value; cambio(); } });
        return campo(nombre, x);
      };
      const logo = selector([['', 'Sin logo'], ...D.logos.map((l) => [l, l.split('/').pop()])], kit.logo || '', { onchange: () => { kit.logo = logo.value; cambio(); } });

      vista();
      return [
        h('div', { class: 'cabeza-pagina' }, h('div', { class: 'esp' }, h('h2', null, 'Kit de marca para carruseles'),
          h('p', { class: 'mute peq' }, D.guardado ? 'Los carruseles de este cliente usarán estos colores y letras.' : 'Aún sin guardar: estos son valores neutros. Elige los del cliente y guarda.'))),
        h('div', { class: 'con-vista' },
          h('div', { class: 'bloques' },
            bloque('Colores', D.sugeridos.length ? 'Cada color tiene una función. Puedes tomar los que el cliente ya tiene en su marca.' : 'Cada color tiene una función.', colores, revision),
            bloque('Letras', 'Para una letra propia, súbela abajo en «Tipografías».', h('div', { class: 'dos' }, fuente('titulos', 'Títulos'), fuente('cuerpo', 'Texto'))),
            bloque('Firma', 'Aparece al pie de las láminas.', h('div', { class: 'dos' }, firma('usuario', 'Usuario de Instagram', '@usuario'), firma('nombre', 'Nombre', 'Nombre de la persona o marca'), firma('cargo', 'Cargo o especialidad', 'Ej.: Medicina estética'))),
            bloque('Logo', 'Súbelo abajo en «Logos».', campo('Logo de las láminas', logo))),
          h('aside', { class: 'laminas', 'aria-label': 'Vista aproximada' }, portada, punto, h('p', { class: 'mute peq' }, 'Vista aproximada.'))),
      ];
    },
  });
}
