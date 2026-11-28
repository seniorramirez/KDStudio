// Icono y título de la pestaña: se ve desde otra ventana si está trabajando, cuánto lleva y cuándo termina.
const enlace = document.querySelector('link[rel="icon"]');
const lienzo = document.createElement('canvas');
lienzo.width = lienzo.height = 64;
const c = lienzo.getContext('2d');
const FINALES = { listo: ['#70c99d', '✓', 'Listo'], error: ['#f1908a', '✕', 'Error'], espera: ['#e0b75f', '!', 'Te necesita'] };

let base = document.title, marcha = null, final = null, giro = 0, quitar = null, ultimo = '';

export function titulo(texto) { base = texto; pintarTitulo(); }

/** { progreso } mientras hay un trabajo en marcha; null cuando no. */
export function trabajando(estado) {
  marcha = estado;
  pintar();
}

/** El resultado se queda a la vista hasta que vuelvas a la pestaña (y unos segundos más). */
export function terminado(tipo) {
  final = tipo;
  clearTimeout(quitar); quitar = null;
  if (!document.hidden) olvidarLuego();
  pintar();
}

export function animar() { if (marcha) { giro = (giro + 1) % 8; pintar(); } }

function olvidarLuego() {
  if (final && !quitar) quitar = setTimeout(() => { final = null; quitar = null; pintar(); }, 8000);
}
document.addEventListener('visibilitychange', () => { if (!document.hidden) olvidarLuego(); });

function pintarTitulo() {
  const antes = final && (!marcha || document.hidden) ? `${FINALES[final][1]} ${FINALES[final][2]} · `
    : marcha ? `⏳ ${marcha.progreso != null ? marcha.progreso + ' % · ' : ''}` : '';
  document.title = antes + base;
}

function pintar() {
  pintarTitulo();
  const ver = final && (!marcha || document.hidden) ? final : marcha ? 'marcha' : null;
  const firma = ver === 'marcha' ? `m${marcha.progreso}:${marcha.progreso == null ? giro : ''}` : String(ver);
  if (firma === ultimo) return;
  ultimo = firma;
  if (!ver) { enlace.type = 'image/svg+xml'; enlace.href = 'icono.svg'; return; }
  c.clearRect(0, 0, 64, 64);
  c.textAlign = 'center'; c.textBaseline = 'middle';
  if (ver === 'marcha') {
    c.fillStyle = '#14171c'; c.beginPath(); c.arc(32, 32, 32, 0, Math.PI * 2); c.fill();
    c.lineWidth = 9; c.lineCap = 'round';
    c.strokeStyle = '#3a414a'; c.beginPath(); c.arc(32, 32, 25, 0, Math.PI * 2); c.stroke();
    const p = marcha.progreso;
    const inicio = p == null ? (giro / 8) * Math.PI * 2 : -Math.PI / 2;
    const largo = p == null ? Math.PI / 2 : Math.max(0.04, p / 100) * Math.PI * 2;
    c.strokeStyle = '#8caaf5'; c.beginPath(); c.arc(32, 32, 25, inicio, inicio + largo); c.stroke();
    if (p != null) { c.fillStyle = '#fff'; c.font = '700 24px sans-serif'; c.fillText(String(p), 32, 34); }
  } else {
    const [color, signo] = FINALES[ver];
    c.fillStyle = color; c.beginPath(); c.arc(32, 32, 32, 0, Math.PI * 2); c.fill();
    c.fillStyle = '#14171c'; c.font = '900 40px sans-serif'; c.fillText(signo, 32, 35);
  }
  enlace.type = 'image/png';
  enlace.href = lienzo.toDataURL('image/png');
}
