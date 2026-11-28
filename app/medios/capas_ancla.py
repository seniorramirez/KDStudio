"""Cuentas compartidas por el montaje y la vista previa para las capas que van respecto a la persona.

«ancla» (la calcula la aplicación): {ax, ay, puntos: [[t, x, y]], libre, dx, dy, lugar}
"""
BORDE_X, BORDE_Y = 0.02, 0.035          # margen mínimo con el borde del cuadro


def escala_para(ancla, ancho_el, alto_el, ancho, alto):
    """Encoge un elemento que no cabe encima de la cabeza o al lado (como mucho hasta el 55 %)."""
    s = 1.0
    if ancla["ay"] == 1.0 and not ancla.get("detras"):      # detrás de la persona puede quedar parcialmente tapado
        sitio = (min(p[2] for p in ancla["puntos"]) + ancla.get("dy", 0) - BORDE_Y) * alto
        if alto_el > sitio:
            s = min(s, max(0.55, sitio / alto_el))
    if ancla["ax"] in (0.0, 1.0):
        sitio = ancla.get("libre", 1) * ancho
        if ancho_el > sitio:
            s = min(s, max(0.55, sitio / ancho_el))
    return min(s, max(0.2, (1 - 2 * BORDE_X) * ancho / ancho_el))


def valor_en(puntos, t, i):
    if t <= puntos[0][0]:
        return puntos[0][i]
    for a, b in zip(puntos, puntos[1:]):
        if t < b[0]:
            return a[i] + (b[i] - a[i]) * (t - a[0]) / max(b[0] - a[0], 1e-6)
    return puntos[-1][i]


def esquina(ancla, t, ancho_el, alto_el, ancho, alto):
    """Esquina superior izquierda del elemento en el instante t, sin salirse del cuadro."""
    x = (valor_en(ancla["puntos"], t, 1) + ancla.get("dx", 0)) * ancho - ancla["ax"] * ancho_el
    y = (valor_en(ancla["puntos"], t, 2) + ancla.get("dy", 0)) * alto - ancla["ay"] * alto_el
    mx, my = BORDE_X * ancho, BORDE_Y * alto
    return max(mx, min(ancho - mx - ancho_el, x)), max(my, min(alto - my - alto_el, y))


def _curva(puntos, i):
    """La trayectoria como expresión de ffmpeg en función de t (interpolación lineal)."""
    expr = f"{puntos[-1][i]:.4f}"
    for a, b in reversed(list(zip(puntos, puntos[1:]))):
        tramo = f"({a[i]:.4f}+({b[i] - a[i]:.4f})*clip((t-{a[0]:.3f})/{max(b[0] - a[0], 0.001):.3f},0,1))"
        expr = f"if(lt(t,{b[0]:.3f}),{tramo},{expr})"
    return expr


def expresiones(ancla, ancho, alto):
    """(x, y) para el filtro «overlay» de ffmpeg."""
    mx, my = BORDE_X * ancho, BORDE_Y * alto
    px = f"(({_curva(ancla['puntos'], 1)})+{ancla.get('dx', 0):.4f})*{ancho}-{ancla['ax']}*overlay_w"
    py = f"(({_curva(ancla['puntos'], 2)})+{ancla.get('dy', 0):.4f})*{alto}-{ancla['ay']}*overlay_h"
    return (f"max({mx:.1f},min({ancho - mx:.1f}-overlay_w,{px}))",
            f"max({my:.1f},min({alto - my:.1f}-overlay_h,{py}))")
