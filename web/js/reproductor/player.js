// Reproductor por fotograma exacto con dibujo encima. Sirve para cualquier proporción de video.
import { get, e } from '../api.js';
import { h, cambiar, aviso, fallo, icono } from '../ui.js';
import { formaEn } from './dibujo.js';

export function crearReproductor({ alCambiar = () => {}, guias = () => null, alDibujar = () => {} } = {}) {
  const S = { medio: null, v: null, f: 0, playing: false, listo: false, formas: [], herr: null, borr: null, medioB: null, vB: null };
  const vid = h('video', { preload: 'auto', playsInline: true });
  const img = h('img', { alt: 'Fotograma actual' });
  const lz = h('canvas');
  const rot = h('div', { class: 'rot' });
  const visorA = h('div', { class: 'visor' }, vid, img, lz, rot);
  const imgB = h('img', { alt: 'Versión B' });
  const rotB = h('div', { class: 'rot' });
  const visorB = h('div', { class: 'visor' }, imgB, rotB);
  const huecoA = h('div', { class: 'hueco-visor' }, visorA);
  const huecoB = h('div', { class: 'hueco-visor', hidden: true }, visorB);
  const ctx = lz.getContext('2d');

  const bt = (t, titulo, f) => h('button', { type: 'button', title: titulo, 'aria-label': titulo, onclick: (ev) => { ev.currentTarget.blur(); f(); } }, t);
  const bPlay = bt(icono('reproducir'), 'Reproducir / pausa (Espacio)', () => (S.playing ? pausa() : play()));
  bPlay.className = 'pri';
  const ponPlay = (sonando) => cambiar(bPlay, icono(sonando ? 'pausa' : 'reproducir'));
  const reloj = h('div', { class: 'reloj' }, 'f 0 · 0.000 s');
  const irSeg = h('input', { type: 'number', step: '0.01', min: '0', onchange: (ev) => ir(fDe(+ev.target.value)) });
  const controles = h('div', { class: 'controles' },
    bt(icono('inicio'), 'Inicio (Home)', () => ir(0)), bt('−10', '−10 fotogramas (Mayús+←)', () => ir(S.f - 10)),
    bt(icono('izquierda'), '−1 fotograma (←)', () => ir(S.f - 1)), bPlay, bt(icono('derecha'), '+1 fotograma (→)', () => ir(S.f + 1)),
    bt('+10', '+10 fotogramas (Mayús+→)', () => ir(S.f + 10)), bt(icono('final'), 'Final (End)', () => ir(S.v.fotogramas - 1)),
    reloj, h('label', { class: 'mute' }, 'ir a ', irSeg, ' s'));
  const el = h('div', { class: 'escenario' }, h('div', { class: 'visores' }, huecoA, huecoB), controles);

  const tDe = (f) => f / S.v.fps;
  const fDe = (t) => Math.max(0, Math.min(S.v.fotogramas - 1, Math.round(t * S.v.fps)));
  const anchoImg = (v) => Math.min(1080, v.ancho);
  const urlF = (medio, v, f) => `/api/medios/fotograma?m=${e(medio)}&f=${f}&w=${anchoImg(v)}`;

  function encajar(visor, v) {
    // el mayor rectángulo con la proporción del video que cabe en su hueco
    const r = v.ancho / v.alto;
    visor.style.width = `min(100cqw, calc(100cqh * ${r}))`;
    visor.style.height = `min(100cqh, calc(100cqw / ${r}))`;
  }

  async function cargar(medio, info, etiqueta = '') {
    const t = S.v ? tDe(S.f) : 0;
    pausa();
    S.medio = medio; S.v = info; S.listo = false; S.formas = []; S.borr = null;
    lz.width = info.ancho; lz.height = info.alto;
    encajar(visorA, info);
    rot.textContent = etiqueta; rot.hidden = !etiqueta;
    vid.removeAttribute('src'); vid.load();
    bPlay.disabled = true; bPlay.title = 'Preparando la copia para reproducir…';
    ir(fDe(t));
    try {
      await get(`/api/medios/preparar?m=${e(medio)}`);
      if (S.medio !== medio) return;
      vid.src = `/api/medios/video?m=${e(medio)}`; vid.load();
      S.listo = true; bPlay.disabled = false; bPlay.title = 'Reproducir / pausa (Espacio)';
    } catch (err) { fallo(err); }
  }

  function ir(f) {
    if (!S.v) return;
    pausa();
    S.f = Math.max(0, Math.min(S.v.fotogramas - 1, f | 0));
    img.hidden = false;
    img.src = urlF(S.medio, S.v, S.f);
    [1, 2, -1].forEach((d) => { const g = new Image(); g.src = urlF(S.medio, S.v, Math.max(0, Math.min(S.v.fotogramas - 1, S.f + d))); });
    if (vid.readyState && Math.abs(vid.currentTime - (S.f + 0.5) / S.v.fps) > 0.5 / S.v.fps) vid.currentTime = (S.f + 0.5) / S.v.fps;
    ponB();
    refrescar();
  }

  function refrescar() {
    const t = tDe(S.f);
    reloj.textContent = `f ${S.f} / ${S.v.fotogramas - 1} · ${t.toFixed(3)} s · ${S.v.fps} fps`;
    dibujar();
    alCambiar(t, S.f);
  }

  function play() {
    if (!S.listo) { aviso('Un momento: preparando el video…', 'amar'); return; }
    S.playing = true; ponPlay(true);
    try { vid.currentTime = (S.f + 0.5) / S.v.fps; } catch { /* aún sin datos */ }
    vid.play().then(() => { img.hidden = true; bucle(); }).catch((err) => { S.playing = false; ponPlay(false); img.hidden = false; aviso('No se pudo reproducir: ' + err.message, 'mal'); });
  }
  function pausa() { if (!S.playing) return; S.playing = false; vid.pause(); ponPlay(false); img.hidden = false; img.src = urlF(S.medio, S.v, S.f); }
  function bucle() {
    if (!S.playing) return;
    S.f = fDe(vid.currentTime);
    refrescar();
    if (vid.ended) { ir(S.v.fotogramas - 1); return; }
    requestAnimationFrame(bucle);
  }
  vid.addEventListener('pause', () => { if (S.playing) ir(fDe(vid.currentTime)); });

  // ---------- comparación
  function comparar(medio, info, etiqueta) {
    S.medioB = medio; S.vB = info; huecoB.hidden = !medio;
    if (medio) { encajar(visorB, info); rotB.textContent = etiqueta || 'B'; ponB(); }
  }
  function ponB() {
    if (!S.medioB) return;
    const f = Math.max(0, Math.min(S.vB.fotogramas - 1, Math.round(tDe(S.f) * S.vB.fps)));
    imgB.src = urlF(S.medioB, S.vB, f);
  }

  // ---------- dibujo
  function dibujar() {
    if (!S.v) return;
    const W = lz.width, H = lz.height;
    ctx.clearRect(0, 0, W, H);
    const g = guias(tDe(S.f));
    if (g) {
      const k = Math.min(W, H) / 1080;
      ctx.save(); ctx.lineWidth = 3 * k; ctx.setLineDash([10 * k, 8 * k]); ctx.font = `600 ${26 * k}px sans-serif`;
      if (g.cara) { const c = g.cara; const [x, y, w, hh] = Array.isArray(c) ? [c[0], c[1], c[2] - c[0], c[3] - c[1]] : [c.x, c.y, c.w, c.h]; ctx.strokeStyle = '#ff3b3088'; ctx.strokeRect(x, y, w, hh); }
      for (const x of g.graficos || []) {
        if (!x.caja) continue;
        const [x0, y0, x1, y1] = x.caja; ctx.strokeStyle = ctx.fillStyle = '#22b5c9';
        ctx.strokeRect(x0 * W, y0 * H, (x1 - x0) * W, (y1 - y0) * H); ctx.fillText(x.id, x0 * W + 6 * k, y0 * H - 8 * k);
      }
      ctx.restore();
    }
    (S.borr ? [...S.formas, S.borr] : S.formas).forEach((fo, i) => formaEn(ctx, fo, i + 1, W, H));
  }
  function posEn(ev) {
    const r = lz.getBoundingClientRect(), k = Math.min(r.width / lz.width, r.height / lz.height), w = lz.width * k, hh = lz.height * k;
    const ox = (r.width - w) / 2, oy = (r.height - hh) / 2;
    return [Math.max(0, Math.min(1, (ev.clientX - r.left - ox) / w)), Math.max(0, Math.min(1, (ev.clientY - r.top - oy) / hh))];
  }
  lz.addEventListener('pointerdown', (ev) => {
    if (!S.herr) return;
    pausa();
    const [x, y] = posEn(ev);
    lz.setPointerCapture(ev.pointerId);
    if (S.herr === 'punto') { S.formas.push({ tipo: 'punto', c: [x, y] }); dibujar(); alDibujar(); return; }
    S.borr = { tipo: S.herr, c: S.herr === 'caja' ? [x, y, 0, 0] : [x, y, x, y], x0: x, y0: y };
  });
  lz.addEventListener('pointermove', (ev) => {
    if (!S.borr) return;
    const [x, y] = posEn(ev), b = S.borr;
    b.c = b.tipo === 'caja' ? [Math.min(b.x0, x), Math.min(b.y0, y), Math.abs(x - b.x0), Math.abs(y - b.y0)] : [b.x0, b.y0, x, y];
    dibujar();
  });
  lz.addEventListener('pointerup', () => {
    if (!S.borr) return;
    const b = S.borr; S.borr = null;
    const ok = b.tipo === 'caja' ? b.c[2] > 0.01 && b.c[3] > 0.005 : Math.hypot(b.c[2] - b.c[0], b.c[3] - b.c[1]) > 0.02;
    if (ok) S.formas.push({ tipo: b.tipo, c: b.c.map((v) => +v.toFixed(4)) });
    dibujar(); alDibujar();
  });

  const botonesHerr = [['caja', 'Caja', 'B'], ['flecha', 'Flecha', 'F'], ['punto', 'Punto', 'P']].map(([id, texto, tecla]) =>
    h('button', { type: 'button', 'data-h': id, title: `${texto} (${tecla})`, onclick: () => herramienta(id) }, icono(id), texto));
  function herramienta(id) {
    S.herr = S.herr === id ? null : id;
    botonesHerr.forEach((b) => b.classList.toggle('on', b.dataset.h === S.herr));
    lz.classList.toggle('dibujando', !!S.herr);
    if (S.herr) alDibujar();
  }
  const deshacer = () => { S.formas.pop(); dibujar(); };
  const limpiar = () => { S.formas = []; dibujar(); };
  const barraDibujo = () => h('div', { class: 'fila dibujo' }, botonesHerr, h('button', { type: 'button', class: 'icono plano', title: 'Deshacer (Ctrl/Cmd+Z)', 'aria-label': 'Deshacer', onclick: deshacer }, icono('deshacer')), h('button', { type: 'button', class: 'plano', onclick: limpiar }, 'Limpiar'));

  /** JPEG del fotograma actual con las marcas dibujadas. */
  async function captura() {
    const origen = new Image();
    origen.src = urlF(S.medio, S.v, S.f);
    await origen.decode();
    const c = h('canvas', { width: origen.naturalWidth, height: origen.naturalHeight });
    const k = c.getContext('2d');
    k.drawImage(origen, 0, 0);
    S.formas.forEach((fo, i) => formaEn(k, fo, i + 1, c.width, c.height));
    return c.toDataURL('image/jpeg', 0.88);
  }

  function tecla(ev) {
    if (['TEXTAREA', 'INPUT', 'SELECT'].includes(document.activeElement?.tagName) || !S.v) return false;
    const k = ev.key, may = ev.shiftKey;
    if ((ev.metaKey || ev.ctrlKey) && k.toLowerCase() === 'z') deshacer();
    else if (ev.metaKey || ev.ctrlKey || ev.altKey) return false;
    else if (k === 'ArrowLeft') ir(S.f - (may ? 10 : 1));
    else if (k === 'ArrowRight') ir(S.f + (may ? 10 : 1));
    else if (k === ' ') { if (document.activeElement?.tagName === 'BUTTON') document.activeElement.blur(); S.playing ? pausa() : play(); }
    else if (k === 'Home') ir(0);
    else if (k === 'End') ir(S.v.fotogramas - 1);
    else if (k.toLowerCase() === 'b') herramienta('caja');
    else if (k.toLowerCase() === 'f') herramienta('flecha');
    else if (k.toLowerCase() === 'p') herramienta('punto');
    else if (k === 'Escape') { if (S.herr) herramienta(S.herr); S.borr = null; dibujar(); }
    else return false;
    ev.preventDefault();
    return true;
  }

  return {
    el, S, cargar, ir, pausa, comparar, dibujar, captura, tecla, barraDibujo, limpiar, tDe, fDe, herramienta,
    quitarHerramienta: () => { if (S.herr) herramienta(S.herr); },
    destruir: () => { S.playing = false; vid.pause(); vid.removeAttribute('src'); vid.load(); },
  };
}
