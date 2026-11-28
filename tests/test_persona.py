"""Colocar cosas respecto a la persona y recortar referencias. No necesita la detección instalada: se usan posiciones
inventadas."""
import base64
import copy
import hashlib
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

from PIL import Image

from app.dominio import capas, editor, persona, recorte, referencias
from app.medios import capas_ancla, capas_render
from app.util import ErrorUsuario, guardar_json, leer_json

from .test_trabajos import Base

ORIGINAL = "FINAL - Así nace.mp4"


def muestra(t, x=0.5, y=0.45):
    """Una persona con la cabeza centrada en (x, y)."""
    return {"t": t, "cabeza": [x - 0.12, y - 0.1, x + 0.12, y + 0.1], "hombros": [x - 0.25, x + 0.25, y + 0.2],
            "pecho": [x, y + 0.3], "cintura": [x, y + 0.45], "cuerpo": [x - 0.3, y - 0.1, x + 0.3, 1.0]}


def posiciones(x_de=lambda t: 0.5, dur=2.0):
    return {"cada": 0.2, "ancho": 180, "alto": 320, "muestras": [muestra(round(i * 0.2, 2), x_de(i * 0.2)) for i in range(int(dur * 5))]}


def capa(tipo="texto", **d):
    return {"tipo": tipo, "t0": 0.0, "t1": 2.0, **d}


class Colocar(unittest.TestCase):
    def colocar(self, lista, datos=None):
        lista = copy.deepcopy(lista)
        return lista, persona.colocar(lista, datos or posiciones())

    def test_encima_de_la_cabeza_y_en_el_pecho(self):
        (a, b), avisos = self.colocar([capa(ancla="sobre_cabeza"), capa(ancla="pecho")])
        self.assertEqual(avisos, [])
        self.assertAlmostEqual(a["_ancla"]["puntos"][0][2], 0.35 - persona.MARGEN, places=3)
        self.assertEqual(a["_ancla"]["ay"], 1.0)
        self.assertAlmostEqual(b["_ancla"]["puntos"][0][2], 0.75, places=3)

    def test_tras_la_cabeza_la_cabeza_tapa_la_parte_de_abajo(self):
        (c,), _ = self.colocar([capa(ancla="tras_cabeza", detras=True)])
        a = c["_ancla"]
        self.assertEqual((a["ax"], a["ay"]), (0.5, 0.7))
        self.assertAlmostEqual(a["puntos"][0][2], 0.35 + 0.04 * 0.2, places=3)       # borde de arriba de la cabeza
        # no se encoge para caber encima: por detrás puede quedar tapado en parte
        self.assertEqual(capas_ancla.escala_para(a, 900, 300, 1080, 1920), 1.0)

    def test_el_lado_libre_es_el_que_tiene_hueco_y_el_texto_se_ajusta_a_el(self):
        (c,), _ = self.colocar([capa(ancla="lado_libre")], posiciones(lambda t: 0.3))
        self.assertEqual(c["_ancla"]["lugar"], "lado_derecho")
        self.assertEqual(c["_ancla"]["ax"], 0.0)
        self.assertLess(c["ancho_max"], 0.6)

    def test_seguir_acompana_el_movimiento(self):
        (quieta, movil), _ = self.colocar([capa(ancla="pecho"), capa(ancla="pecho", seguir=True)],
                                          posiciones(lambda t: 0.3 + 0.2 * t))
        self.assertEqual(len(quieta["_ancla"]["puntos"]), 1)
        xs = [p[1] for p in movil["_ancla"]["puntos"]]
        self.assertGreater(len(xs), 3)
        self.assertEqual(xs, sorted(xs))
        self.assertGreater(xs[-1] - xs[0], 0.25)

    def test_con_zoom_las_posiciones_siguen_a_la_imagen_ampliada(self):
        (z, t), _ = self.colocar([capa("zoom", escala=2.0, ancla="cabeza"), capa(ancla="cabeza")])
        self.assertAlmostEqual(z["y"], 0.45, places=3)
        self.assertAlmostEqual(t["_ancla"]["puntos"][0][1], 0.5, places=3)
        self.assertAlmostEqual(t["_ancla"]["puntos"][0][2], 0.5, places=3)
        # dos zooms seguidos no se acumulan (igual que al montar); separados por otra capa, sí
        m = persona.ampliar(muestra(1.0), [[capa("zoom", escala=2.0), capa("zoom", escala=2.0)]])
        self.assertAlmostEqual(m["cabeza"][2] - m["cabeza"][0], 0.48, places=3)
        m = persona.ampliar(muestra(1.0), [[capa("zoom", escala=2.0)], [capa("zoom", escala=2.0)]])
        self.assertAlmostEqual(m["cabeza"][2] - m["cabeza"][0], 0.96, places=3)

    def test_sin_persona_avisa_y_deja_la_posicion_fija(self):
        vacio = {"cada": 0.2, "muestras": [{"t": 0.0}, {"t": 0.2}]}
        (c,), avisos = self.colocar([capa(ancla="pecho", x=0.2)], vacio)
        self.assertNotIn("_ancla", c)
        self.assertEqual(len(avisos), 1)

    def test_nunca_se_sale_del_cuadro(self):
        ancla = {"ax": 0.5, "ay": 1.0, "puntos": [[0, 0.98, 0.02]], "libre": 1}
        x, y = capas_ancla.esquina(ancla, 0, 100, 80, 180, 320)
        self.assertTrue(0 <= x <= 80 and 0 <= y <= 240, (x, y))


class Montaje(Base):
    def instalado(self, datos):
        """Finge que la detección está instalada y devuelve esas posiciones."""
        falso = {"python": sys.executable, "modelo": __file__}
        return (mock.patch.object(persona, "instalacion", return_value=falso),
                mock.patch.object(persona, "analizar", return_value=datos))

    def centro_blanco(self, archivo, t):
        """Centro (x, y), en fracciones, de lo blanco que se ve en ese segundo."""
        r = subprocess.run([self.e.app.herr.ffmpeg, "-v", "error", "-ss", str(t), "-i", os.path.join(self.reel, archivo), "-frames:v", "1",
                            "-vf", "scale=180:320,format=gray", "-f", "rawvideo", "pipe:1"], capture_output=True, check=True)
        puntos = [(i % 180, i // 180) for i, b in enumerate(r.stdout) if b > 225]
        self.assertGreater(len(puntos), 20, f"no se ve el texto en {t} s")
        return sum(p[0] for p in puntos) / len(puntos) / 180, sum(p[1] for p in puntos) / len(puntos) / 320

    def test_el_texto_se_monta_donde_esta_la_persona_y_la_sigue(self):
        datos = {"capas": [{"tipo": "texto", "texto": "YO", "t0": 0.0, "t1": 1.9, "ancla": "pecho", "seguir": True, "tamano": 200,
                            "entrada": "ninguna", "salida": "ninguna", "sombra": False}], "cortes": []}
        a, b = self.instalado(posiciones(lambda t: 0.25 + 0.25 * t))
        with a, b:
            j = self.e.trabajo(tipo="capas", video=self.vid, version=ORIGINAL, capas=datos)
            self.assertEqual(j["estado"], "listo", j["error"])
            self.assertTrue(editor.vista(self.alm, self.vid, ORIGINAL, datos, 1.0))
        x1, y1 = self.centro_blanco(j["salida"], 0.2)
        x2, y2 = self.centro_blanco(j["salida"], 1.6)
        self.assertAlmostEqual(x1, 0.30, delta=0.08)
        self.assertAlmostEqual(x2, 0.65, delta=0.08)
        self.assertAlmostEqual(y1, 0.75, delta=0.06)

    def test_sin_deteccion_instalada_no_se_admite_ancla(self):
        cliente, reel = self.alm.video(self.vid)
        datos = {"capas": [{"tipo": "texto", "texto": "x", "t0": 0, "t1": 1, "ancla": "pecho"}], "cortes": []}
        with mock.patch.object(persona, "instalacion", return_value=None):
            errores = capas.validar(cliente, self.alm.motor(cliente), reel, datos, 2.0)
            self.assertTrue(any("no está instalada" in e for e in errores), errores)
            self.assertIn("No hay detección", capas.guia(cliente, self.alm.motor(cliente)))
        a, b = self.instalado(posiciones())
        with a, b:
            self.assertEqual(capas.validar(cliente, self.alm.motor(cliente), reel, datos, 2.0), [])
            datos["capas"][0]["ancla"] = "en_la_luna"
            self.assertTrue(capas.validar(cliente, self.alm.motor(cliente), reel, datos, 2.0))

    def test_recortar_una_referencia(self):
        cliente, _ = self.alm.video(self.vid)
        ficha, destino = referencias.nueva(cliente, "comparativa.mp4")
        subprocess.run([self.e.app.herr.ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=blue:s=640x640:d=1:r=10", destino], check=True)
        ficha["estado"] = "preparando"
        referencias.guardar(cliente, ficha)
        rid = ficha["id"]
        j = self.e.trabajo(tipo="preparar_ref", cliente=cliente["id"], referencia=rid)
        self.assertEqual(j["estado"], "listo", j["error"])
        referencias.anotar(cliente, rid, {"t0": 0, "t1": 0.5, "decision": "tomar", "categoria": "texto", "texto": "así",
                                          "formas": [{"tipo": "punto", "c": [0.75, 0.5]}, {"tipo": "punto", "c": [0.1, 0.5]}]})
        referencias.recortar(cliente, rid, [0.5, 0.0, 0.5, 1.0])
        j = self.e.trabajo(tipo="preparar_ref", cliente=cliente["id"], referencia=rid)
        self.assertEqual(j["estado"], "listo", j["error"])
        v = self.alm.medios.probe(referencias.video_de(cliente, rid))
        self.assertAlmostEqual(v["ancho"] / v["alto"], 0.5, delta=0.02)
        # la marca de dentro se traslada y la de fuera se quita
        self.assertEqual(referencias.anotaciones(cliente, rid)[0]["formas"], [{"tipo": "punto", "c": [0.5, 0.5]}])
        referencias.recortar(cliente, rid, None)
        j = self.e.trabajo(tipo="preparar_ref", cliente=cliente["id"], referencia=rid)
        v = self.alm.medios.probe(referencias.video_de(cliente, rid))
        self.assertEqual(v["ancho"], v["alto"])
        self.assertEqual(referencias.anotaciones(cliente, rid)[0]["formas"], [{"tipo": "punto", "c": [0.75, 0.5]}])
        with self.assertRaises(ErrorUsuario):
            referencias.recortar(cliente, rid, [0.1, 0.1, 0.01, 0.5])

    # ---------- detrás de la persona
    def test_lo_de_detras_queda_tapado_por_la_persona(self):
        """La máscara falsa dice que la «persona» ocupa la mitad izquierda: allí el texto no puede verse."""
        ffmpeg = self.e.app.herr.ffmpeg
        mascara = os.path.join(self.e.dir, "mascara.mkv")
        subprocess.run([ffmpeg, "-v", "error", "-f", "lavfi", "-i", "color=black:s=180x320:r=30:d=2", "-vf",
                        "drawbox=x=0:y=0:w=90:h=320:color=white:t=fill,format=gray", "-c:v", "ffv1", mascara], check=True)
        foto = os.path.join(self.e.dir, "mascara.png")
        subprocess.run([ffmpeg, "-v", "error", "-i", mascara, "-frames:v", "1", foto], check=True)
        datos = {"capas": [{"tipo": "texto", "texto": "MMMMMM", "t0": 0.0, "t1": 1.9, "y": 0.5, "tamano": 260, "ancho_max": 1,
                            "detras": True, "entrada": "ninguna", "salida": "ninguna", "sombra": False}], "cortes": []}
        falso = {"python": sys.executable, "modelo": __file__}
        with mock.patch.object(recorte, "instalacion", return_value=falso),                 mock.patch.object(recorte, "plan_video", return_value=(mascara, None)),                 mock.patch.object(recorte, "foto", return_value=foto):
            j = self.e.trabajo(tipo="capas", video=self.vid, version=ORIGINAL, capas=datos)
            self.assertEqual(j["estado"], "listo", j["error"])
            vista = editor.vista(self.alm, self.vid, ORIGINAL, datos, 1.0)
        montado = os.path.join(self.e.dir, "montado.png")
        subprocess.run([ffmpeg, "-v", "error", "-ss", "1", "-i", os.path.join(self.reel, j["salida"]), "-frames:v", "1", montado], check=True)
        dibujado = os.path.join(self.e.dir, "vista.jpg")
        with open(dibujado, "wb") as f:
            f.write(base64.b64decode(vista.split(",", 1)[1]))
        for imagen in (montado, dibujado):
            with Image.open(imagen) as im:
                w, h = im.size
                gris = im.convert("L")
                blancos = lambda caja: sum(1 for v in gris.crop(caja).getdata() if v > 225)
                self.assertEqual(blancos((0, 0, w // 2 - 3, h)), 0, imagen)
                self.assertGreater(blancos((w // 2 + 3, 0, w, h)), 50, imagen)

    def test_detras_solo_si_el_recorte_esta_instalado_y_junta_tramos(self):
        cliente, reel = self.alm.video(self.vid)
        datos = {"capas": [{"tipo": "texto", "texto": "x", "t0": 0, "t1": 1, "detras": True}], "cortes": []}
        with mock.patch.object(recorte, "instalacion", return_value=None):
            errores = capas.validar(cliente, self.alm.motor(cliente), reel, datos, 2.0)
            self.assertTrue(any("recorte" in e for e in errores), errores)
        lista = [{"t0": 4, "t1": 5, "detras": True}, {"t0": 0, "t1": 1, "detras": True}, {"t0": 1.3, "t1": 2, "detras": True},
                 {"t0": 2.5, "t1": 3}]
        self.assertEqual(recorte.tramos(lista), [[0, 2], [4, 5]])


class Degradado(unittest.TestCase):
    def test_el_texto_pasa_de_un_color_al_otro(self):
        destino = os.path.join(tempfile.mkdtemp(), "t.png")
        capas_render.pintar_texto({"texto": "MMMMMMMM", "tamano": 200, "color": "#000000", "color2": "#FF0000", "sombra": False,
                                   "ancho_max": 1}, 1080, destino)
        with Image.open(destino) as im:
            rojos = lambda x0, x1: [p[0] for p in im.crop((int(im.width * x0), 0, int(im.width * x1), im.height)).getdata() if p[3] > 250]
            izq, der = rojos(0, 0.3), rojos(0.7, 1)
        self.assertLess(sum(izq) / len(izq), 90)
        self.assertGreater(sum(der) / len(der), 170)


class DibujosJuntos(unittest.TestCase):
    CODIGO = """from PIL import ImageDraw
def dibujar(imagen, t, dur, datos, ayuda):
    ImageDraw.Draw(imagen).rectangle(datos["caja"], fill=(255, 255, 255, 255))
"""

    def test_los_dibujos_seguidos_comparten_una_sola_secuencia(self):
        """Decenas de dibujos no pueden abrir decenas de entradas en ffmpeg: se agota la memoria."""
        tmp = tempfile.mkdtemp()
        ruta = os.path.join(tmp, "d.py")
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            f.write(self.CODIGO)
        with open(ruta, "rb") as f:
            sha = hashlib.sha256(f.read()).hexdigest()
        capa = lambda t0, t1, caja: {"tipo": "propia", "codigo": "d", "t0": t0, "t1": t1, "datos": {"caja": caja},
                                     "_ruta": ruta, "_sha": sha}
        esp = {"entrada": "x.mp4", "ancho": 40, "alto": 40, "fps": 10, "dur": 2.0, "audio": False,
               "capas": [capa(0.0, 0.5, [0, 0, 9, 9]), capa(0.2, 1.0, [20, 20, 29, 29]), capa(1.4, 1.8, [0, 20, 9, 29])]}
        g, _ = capas_render.construir(esp, tmp)
        self.assertEqual(g.n_entradas, 2)                           # el video y una sola secuencia
        carpeta = os.path.join(tmp, "d1")

        def blancos(n):
            with Image.open(os.path.join(carpeta, f"{n:05d}.png")) as im:
                return [im.getpixel(p)[3] > 0 for p in ((5, 5), (25, 25), (5, 25))]

        self.assertEqual(blancos(0), [True, False, False])
        self.assertEqual(blancos(3), [True, True, False])
        self.assertEqual(blancos(7), [False, True, False])
        self.assertEqual(blancos(12), [False, False, False])        # hueco sin nada
        self.assertEqual(blancos(15), [False, False, True])
        self.assertFalse(os.path.exists(os.path.join(carpeta, "00018.png")))

