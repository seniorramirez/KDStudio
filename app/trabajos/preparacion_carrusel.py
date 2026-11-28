"""Carpetas temporales para los pedidos sobre perfil, ideas y carruseles. Claude solo lee copias."""
import json
import os

from ..dominio import carruseles, clientes, documentos, estilo_carrusel, habilidades, ideas, kit, metricas, perfil, propuestas, referencias, videos
from ..util import ErrorUsuario, copiar, guardar_json, guardar_texto, leer_texto
from . import preparacion

LARGO = 20_000              # caracteres como mucho por transcripción o documento
IMAGENES = 20
VIDEOS = 6


def transcripcion(motor, cliente, reel):
    """Lo que se dice en un video, si ya está transcrito."""
    for modo in ("completo", "toma"):
        palabras = motor.contexto(cliente, reel, modo).get("palabras") or []
        texto = " ".join(str(p.get("w") or "") for p in palabras).strip()
        if texto:
            return texto[:LARGO]
    return ""


def _videos(alm, cliente, destino):
    motor, hechos = alm.motor(cliente), 0
    for _, reel in alm.videos(cliente):
        texto = transcripcion(motor, cliente, reel)
        if texto:
            hechos += 1
            guardar_texto(os.path.join(destino, f"video-{hechos:02d}.md"), f"# {videos.titulo_de(reel)[0]}\n\n{texto}\n")
        if hechos >= VIDEOS:
            break


def _comun(alm, cliente, contexto):
    motor = alm.motor(cliente)
    guardar_texto(os.path.join(contexto, "perfil.md"), perfil.legible(perfil.leer(cliente)["respuestas"]))
    guia = motor.reglas(cliente)
    if guia.strip():
        guardar_texto(os.path.join(contexto, "guia-estilo.md"), guia[:LARGO])
    estilo = habilidades.defecto(cliente)
    skill = habilidades.activa(cliente, estilo) if estilo else ""
    if skill:
        guardar_texto(os.path.join(contexto, "skill-estilo.md"), skill[:LARGO])


def _estilo(cliente, contexto):
    texto = estilo_carrusel.legible(cliente)
    if texto:
        guardar_texto(os.path.join(contexto, "estilo-carrusel.md"), texto)


def _ya_hecho(cliente, contexto):
    lineas = [f"- Carrusel: {c['titulo']}" for c in carruseles.listar(cliente)]
    lineas += [f"- Idea: {i['titulo']}" for i in ideas.leer(cliente) if i["estado"] != "descartada"]
    guardar_texto(os.path.join(contexto, "ya-hecho.md"), "\n".join(lineas) or "Todavía no hay nada.")


def para_perfil(alm, cliente, carpeta):
    preparacion.vaciar(carpeta)
    contexto = os.path.join(carpeta, "contexto")
    _comun(alm, cliente, contexto)
    guardar_json(os.path.join(contexto, "cuestionario.json"), perfil.CUESTIONARIO)
    for r in referencias.listar(cliente)[:8]:
        origen = referencias.carpeta(cliente, r["id"])
        destino = os.path.join(contexto, "referencias", r["id"])
        guardar_json(os.path.join(destino, "ficha.json"), {"nombre": r["nombre"], "tipo": r["tipo"],
                                                            "nota_general": r.get("nota_general"),
                                                            "anotaciones": referencias.anotaciones(cliente, r["id"])})
        for n in ("transcripcion.txt", "texto.txt"):
            t = leer_texto(os.path.join(origen, "evidencia", n))
            if t:
                guardar_texto(os.path.join(destino, n), t[:LARGO])
    _videos(alm, cliente, os.path.join(contexto, "videos"))


def para_ideas(alm, cliente, carpeta):
    preparacion.vaciar(carpeta)
    contexto = os.path.join(carpeta, "contexto")
    _comun(alm, cliente, contexto)
    _ya_hecho(cliente, contexto)
    _videos(alm, cliente, os.path.join(contexto, "videos"))
    _estilo(cliente, contexto)
    mes, recomendaciones = documentos.recomendaciones(cliente)
    if recomendaciones:
        lineas = [f"# Recomendaciones del informe de {metricas.nombre_mes(mes)}", "", *("- " + x for x in recomendaciones)]
        guardar_texto(os.path.join(contexto, "recomendaciones.md"), "\n".join(lineas) + "\n")


def _actual(contexto, doc):
    if doc:
        guardar_json(os.path.join(contexto, "actual.json"), doc["contenido"])
        if doc["indicaciones"]:
            guardar_texto(os.path.join(contexto, "indicaciones-anteriores.md"), doc["indicaciones"])


def para_propuesta(alm, cliente, carpeta, doc):
    preparacion.vaciar(carpeta)
    contexto = os.path.join(carpeta, "contexto")
    _comun(alm, cliente, contexto)
    _ya_hecho(cliente, contexto)
    _videos(alm, cliente, os.path.join(contexto, "videos"))
    medidos = [metricas.legible(r) for r in propuestas.resultados(cliente)]
    guardar_texto(os.path.join(contexto, "resultados.md"),
                  "\n".join(medidos) or "Sin datos: todavía no hay resultados anotados.\n")
    _actual(contexto, doc)


def para_informe(alm, cliente, carpeta, mes, doc):
    preparacion.vaciar(carpeta)
    contexto = os.path.join(carpeta, "contexto")
    _comun(alm, cliente, contexto)
    guardar_texto(os.path.join(contexto, "resultados.md"), metricas.legible(metricas.resumen(cliente, mes)))
    guardar_texto(os.path.join(contexto, "mes-anterior.md"),
                  metricas.legible(metricas.resumen(cliente, metricas.anterior(mes))))
    _actual(contexto, doc)


def _imagenes(alm, cliente, contexto):
    """Copias pequeñas de las fotos del cliente y la lista de rutas que Claude puede usar."""
    lineas = []
    for i, relativa in enumerate([x for x in clientes.imagenes(alm, cliente) if not x.lower().endswith(".svg")][:IMAGENES], 1):
        copia = os.path.join(contexto, "imagenes", f"{i:02d}.jpg")
        os.makedirs(os.path.dirname(copia), exist_ok=True)
        r = alm.medios.correr(["-v", "error", "-y", "-i", os.path.join(cliente["ruta"], relativa), "-vf", "scale='min(640,iw)':-2",
                               "-frames:v", "1", copia], timeout=60)
        lineas.append(f"- `{relativa}`" + (f"  (se ve en imagenes/{i:02d}.jpg)" if r.returncode == 0 else ""))
    guardar_texto(os.path.join(contexto, "imagenes.md"),
                  "# Fotos del cliente que puedes usar\n\n" + ("\n".join(lineas) or "No tiene fotos: no pongas imágenes."))


def para_carrusel(alm, cliente, carpeta, job):
    preparacion.vaciar(carpeta)
    contexto = os.path.join(carpeta, "contexto")
    _comun(alm, cliente, contexto)
    _ya_hecho(cliente, contexto)
    _estilo(cliente, contexto)
    _imagenes(alm, cliente, contexto)
    guardar_json(os.path.join(contexto, "plantillas.json"), carruseles.PLANTILLAS)
    guardar_json(os.path.join(contexto, "marca.json"), kit.leer(cliente)[0])
    if job.get("carrusel"):
        _, ficha = carruseles.buscar(cliente, job["carrusel"])
        guardar_texto(os.path.join(contexto, "actual.json"),
                      json.dumps({"titulo": ficha["titulo"], **carruseles.contenido(ficha)}, ensure_ascii=False, indent=1))
    _origen(alm, cliente, os.path.join(contexto, "origen"), job.get("origen") or {})


def _origen(alm, cliente, destino, origen):
    os.makedirs(destino, exist_ok=True)
    tipo = origen.get("tipo")
    if tipo == "idea":
        guardar_json(os.path.join(destino, "idea.json"), ideas.buscar(cliente, origen["id"]))
    elif tipo == "referencia":
        preparacion.material_referencia(alm, cliente, origen["id"], os.path.join(destino, "documento"))
    elif tipo == "video":
        c, reel = alm.video(origen["id"])
        motor = alm.motor(c)
        texto = transcripcion(motor, c, reel)
        if not texto:
            raise ErrorUsuario("Ese video todavía no está transcrito: hazle primero una edición o elige otro origen")
        guardar_texto(os.path.join(destino, "video.md"), f"# {videos.titulo_de(reel)[0]}\n\nLo que se dice:\n\n{texto}\n")
        descartadas = {k for k, v in videos.registro_versiones(reel).items() if v.get("descartada")}
        version = next((n for n in reversed(motor.versiones(c, reel)) if n not in descartadas), None)
        if version:
            try:                    # los fotogramas ayudan a entenderlo; sin ellos también se puede
                preparacion.fotogramas(alm, videos.ruta_version(alm, c, reel, version), [], version, destino)
            except Exception as e:
                guardar_texto(os.path.join(destino, "aviso.txt"), f"No se pudieron sacar fotogramas: {e}")
    else:
        guardar_texto(os.path.join(destino, "texto.md"), "El carrusel sale de lo escrito en «Pedido del usuario».")
