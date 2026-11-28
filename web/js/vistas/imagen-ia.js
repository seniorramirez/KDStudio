// Pedir una imagen a Codex, para una lámina o para un video. Se revisa en el panel del trabajo antes de usarla.
import { post } from '../api.js';
import { h, boton, dialogo, campo, selector, aviso } from '../ui.js';

/** «datos» dice dónde va ({destino, cliente, carrusel, lamina} o {destino: 'video', video}). */
export function pedirImagen(datos, { sugerencia = '', imagenes = [], alCrear = () => {} } = {}) {
  const texto = h('textarea', { rows: 4, maxLength: 1500, value: sugerencia, placeholder: 'Ej.: «una hogaza recién cortada sobre una mesa de madera, luz de mañana»' });
  const referencia = selector([['', 'Ninguna'], ...imagenes.filter((x) => !x.toLowerCase().endsWith('.svg')).map((x) => [x, x.split('/').pop()])], '');
  const cerrar = dialogo('Crear imagen con IA', h('div', { class: 'col' },
    h('p', { class: 'mute peq' }, 'La genera Codex con tu cuenta de ChatGPT y consume su límite de uso. La verás antes de que se use.'),
    campo('Qué debe mostrar', texto, 'Sin texto dentro de la imagen: los textos los pone la aplicación.'),
    imagenes.length ? campo('Imagen del cliente como referencia (opcional)', referencia) : null,
    h('div', { class: 'fila' }, boton('Generar', async () => {
      if (!texto.value.trim()) return aviso('Describe la imagen', 'amar');
      await post('/api/trabajos', { tipo: 'imagen', ...datos, pedido: texto.value, referencia: referencia.value });
      cerrar(); aviso('Pedido enviado a Codex'); await alCrear();
    }, { class: 'pri' }))));
  texto.focus();
}
