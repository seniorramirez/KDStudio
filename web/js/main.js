// Navegación por «#/…» y barra de trabajos.
import { h, cambiar, icono } from './ui.js';
import { vigilarBarra } from './trabajos.js';
import * as clientes from './vistas/clientes.js';
import * as cliente from './vistas/cliente.js';
import * as video from './vistas/video.js';
import * as referencia from './vistas/referencia.js';
import * as ajustes from './vistas/ajustes.js';
import * as carrusel from './vistas/carrusel.js';
import * as calendario from './vistas/calendario.js';
import * as documento from './vistas/documento.js';

const RUTAS = { '': clientes, cliente, video, referencia, ajustes, carrusel, calendario, documento };
const contenedor = document.getElementById('vista');
let limpiar = null, turno = 0;

async function navegar() {
  const mio = ++turno;
  const [nombre = '', ...partes] = location.hash.replace(/^#\/?/, '').split('/').map((x) => decodeURIComponent(x));
  const vista = RUTAS[nombre] || clientes;
  if (limpiar) { limpiar(); limpiar = null; }
  const hoja = h('div', { class: 'vista' });
  cambiar(contenedor, hoja);
  try {
    const fin = await vista.vista(hoja, partes);
    if (mio !== turno) fin?.();          // el usuario ya cambió de pantalla
    else limpiar = fin || null;
  } catch (err) {
    if (mio === turno) cambiar(hoja, h('div', { class: 'pagina' }, h('div', { class: 'alerta mal' }, err.message), h('a', { href: '#/' }, 'Volver a los clientes')));
  }
}

// ---------- barra superior
const TEMAS = [['light', 'claro', 'Claro'], ['dark', 'oscuro', 'Oscuro'], ['system', 'sistema', 'Según el sistema']];
cambiar(document.getElementById('temas'), TEMAS.map(([id, dibujo, nombre]) => h('button', { type: 'button', 'data-tema': id, title: nombre, 'aria-label': nombre }, icono(dibujo))));
window.tema.pintar();
cambiar(document.getElementById('enlaceAjustes'), icono('ajustes'));
cambiar(document.getElementById('enlaceCalendario'), icono('calendario'));

const barra = document.getElementById('trabajosBarra'), botonTrabajos = document.getElementById('trabajosBoton');
function verTrabajos(si) { barra.hidden = !si; botonTrabajos.setAttribute('aria-expanded', String(si)); }
botonTrabajos.addEventListener('click', () => verTrabajos(barra.hidden));
barra.addEventListener('click', (ev) => { if (ev.target.closest('a')) verTrabajos(false); });          // aunque lleve a la pantalla actual
document.addEventListener('click', (ev) => { if (!barra.contains(ev.target) && !botonTrabajos.contains(ev.target)) verTrabajos(false); });
addEventListener('keydown', (ev) => { if (ev.key === 'Escape') verTrabajos(false); });

addEventListener('hashchange', () => { verTrabajos(false); navegar(); });
addEventListener('unhandledrejection', (ev) => console.error('[editor]', ev.reason));
vigilarBarra(barra, botonTrabajos);
navegar();
