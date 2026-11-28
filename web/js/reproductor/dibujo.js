// Marcas sobre el fotograma. Coordenadas en fracciones 0-1; grosores proporcionales al tamaño del video.
function numero(c, n, x, y, k) {
  c.fillStyle = '#ff3b30'; c.beginPath(); c.arc(x, y, 22 * k, 0, Math.PI * 2); c.fill();
  c.fillStyle = '#fff'; c.font = `700 ${26 * k}px sans-serif`; c.textAlign = 'center'; c.textBaseline = 'middle'; c.fillText(n, x, y + k);
}

export function formaEn(c, fo, n, W, H) {
  const k = Math.min(W, H) / 1080;
  c.save(); c.strokeStyle = '#ff3b30'; c.fillStyle = '#ff3b30'; c.lineWidth = 6 * k; c.lineCap = 'round';
  const [a, b, d, e] = fo.c;
  if (fo.tipo === 'caja') { c.fillStyle = '#ff3b3022'; c.fillRect(a * W, b * H, d * W, e * H); c.strokeRect(a * W, b * H, d * W, e * H); numero(c, n, a * W, b * H, k); }
  if (fo.tipo === 'flecha') {
    const x1 = a * W, y1 = b * H, x2 = d * W, y2 = e * H, an = Math.atan2(y2 - y1, x2 - x1), p = 34 * k;
    c.beginPath(); c.moveTo(x1, y1); c.lineTo(x2, y2); c.stroke(); c.beginPath(); c.moveTo(x2, y2);
    c.lineTo(x2 - p * Math.cos(an - 0.45), y2 - p * Math.sin(an - 0.45)); c.lineTo(x2 - p * Math.cos(an + 0.45), y2 - p * Math.sin(an + 0.45));
    c.closePath(); c.fill(); numero(c, n, x1, y1, k);
  }
  if (fo.tipo === 'punto') { c.beginPath(); c.arc(a * W, b * H, 26 * k, 0, Math.PI * 2); c.stroke(); numero(c, n, a * W + 20 * k, b * H - 20 * k, k); }
  c.restore();
}
