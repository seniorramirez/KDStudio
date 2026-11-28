// Apariencia: claro, oscuro o la del sistema. Se carga antes de pintar para que no parpadee.
(() => {
  const CLAVE = 'tema';
  const sistema = matchMedia('(prefers-color-scheme: dark)');
  let elegido = 'system';
  try { elegido = localStorage.getItem(CLAVE) || 'system'; } catch { /* sin almacenamiento */ }

  /** Aplica el tema y marca el botón elegido (en la barra y en Ajustes). */
  function pintar() {
    document.documentElement.dataset.theme = elegido === 'system' ? (sistema.matches ? 'dark' : 'light') : elegido;
    for (const b of document.querySelectorAll('[data-tema]')) {
      b.classList.toggle('on', b.dataset.tema === elegido);
      b.setAttribute('aria-pressed', String(b.dataset.tema === elegido));
    }
  }

  document.addEventListener('click', (ev) => {
    const b = ev.target.closest('[data-tema]');
    if (!b) return;
    elegido = b.dataset.tema;
    try { localStorage.setItem(CLAVE, elegido); } catch { /* sin almacenamiento */ }
    pintar();
  });
  sistema.addEventListener('change', pintar);
  window.tema = { pintar };
  pintar();
})();
