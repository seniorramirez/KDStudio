"""Construye las carpetas temporales donde trabaja Claude (nunca se le da acceso a las originales)."""
import json
import os
import shutil

from ..dominio import capas, habilidades, notas, persona, referencias, videos
from ..motores.base import Archivo
from ..util import ErrorUsuario, confinar, copiar, guardar_json, guardar_texto, hoy, huella, leer_texto

MAX_SECUENCIA = 10


def vaciar(carpeta):
    shutil.rmtree(carpeta, ignore_errors=True)
    os.makedirs(carpeta, exist_ok=True)


def _contexto_comun(alm, cliente, destino, estilo=None):
    motor = alm.motor(cliente)
    guardar_texto(os.path.join(destino, "guia-motor.md"), motor.guia(cliente))
    guardar_texto(os.path.join(destino, "guia-capas.md"), capas.guia(cliente, motor))
    skill = habilidades.activa(cliente, estilo)
    if skill:
        guardar_texto(os.path.join(destino, "skill-cliente.md"), skill)
    efectos = motor.efectos_aprobados(cliente)
    if efectos:
        guardar_json(os.path.join(destino, "efectos-del-cliente.json"), efectos)


def video(alm, job, cliente, reel, carpeta, solo=None):
    """Carpeta para un ajuste. Devuelve (manifiesto, modo, version)."""
    motor = alm.motor(cliente)
    os.makedirs(carpeta, exist_ok=True)
    for d in ("editar", "contexto"):
        vaciar(os.path.join(carpeta, d))
    editar, contexto = os.path.join(carpeta, "editar"), os.path.join(carpeta, "contexto")

    nombres = motor.versiones(cliente, reel)
    descartadas = {k for k, v in videos.registro_versiones(reel).items() if v.get("descartada")}
    version = job.get("version") if job.get("version") in nombres else next((n for n in reversed(nombres) if n not in descartadas), None)
    receta = motor.receta(cliente, reel)
    modo = receta["modo"]
    info = None
    if version:
        info = alm.medios.probe(videos.ruta_version(alm, cliente, reel, version))
        detectado = videos.registro_versiones(reel).get(version, {}).get("modo") or (
            motor.modo_por_duracion(reel, info["dur"]) if version in motor.finales(reel) else None)
        if detectado and job["tipo"] == "ajuste":
            modo = detectado

    registrada = videos.registro_versiones(reel).get(version, {}) if version else {}
    propios = [Archivo("capas.json", capas.ruta(reel))]
    propios += [Archivo(f"codigo/{n}.py", e["ruta"], sensible=True, codigo=True)
                for n, e in capas.codigos_aprobados(cliente).items()]
    os.makedirs(os.path.join(editar, "codigo"), exist_ok=True)

    manifiesto = []
    for a in [*motor.archivos_edicion(cliente, reel, modo), *propios]:
        if solo and a.nombre not in solo:
            continue
        if not a.real:
            continue
        real = leer_texto(a.real)
        base = real if real is not None else motor.valor_inicial(cliente, reel, a)
        cambia_modo = False
        if a.nombre == "capas.json":
            # En un ajuste se parte de las capas de la versión revisada: «lo que ves es lo que editas»
            # en una muestra se parte de cero: se prueba el estilo sobre el video base
            partida = (capas.vacio() if job["tipo"] == "muestra" else
                       capas.normal(registrada.get("capas")) if job["tipo"] == "ajuste" else capas.leer(reel))
            cambia_modo = partida != capas.leer(reel)
            base = json.dumps(partida, ensure_ascii=False, indent=1)
        if a.nombre == "receta.json" and base is not None:
            r = json.loads(base)
            if r.get("modo") != modo:
                r["modo"], cambia_modo = modo, True
                base = json.dumps(r, ensure_ascii=False, indent=1)
        if base is not None:
            guardar_texto(os.path.join(editar, a.nombre), base)
        # La huella se toma ahora: si el original cambia mientras Claude trabaja, no se aplica nada.
        manifiesto.append({"nombre": a.nombre, "real": a.real, "sensible": a.sensible, "codigo": a.codigo, "base": base,
                           "existia": real is not None, "cambia_modo": cambia_modo, "huella": huella(a.real)})

    _contexto_comun(alm, cliente, contexto, job.get("skill"))
    efectos_skill = habilidades.efectos(cliente, job.get("skill"))
    if (job.get("toda_la_skill") or job["tipo"] == "muestra") and efectos_skill:
        guardar_json(os.path.join(contexto, "efectos-de-la-skill.json"), efectos_skill)
    for nombre, ruta in motor.archivos_lectura(cliente, reel).items():
        copiar(ruta, os.path.join(contexto, nombre))
    base_video = registrada.get("base") or version
    info_base = info
    if base_video and base_video != version and os.path.isfile(os.path.join(reel, base_video)):
        info_base = alm.medios.probe(os.path.join(reel, base_video))
    guardar_json(os.path.join(contexto, "version.json"), {
        "version": version, "modo": modo, "datos": info, "fecha": hoy(), "base": info_base,
        "cortes": capas.normal(registrada.get("capas"))["cortes"],
        "contexto": motor.contexto(cliente, reel, modo)["graficos"]})
    recursos = _recursos(alm, cliente)
    if recursos:
        def relativa(p):
            return os.path.relpath(os.path.join(cliente["ruta"], p), reel).replace("\\", "/")

        guardar_texto(os.path.join(contexto, "recursos.md"),
                      "Archivos del cliente. En capas.json usa la primera ruta; en «apoyos[].archivo» de plan.json, la segunda.\n"
                      + "\n".join(f"- {r}  ·  {relativa(r)}" for r in recursos))
    elegidas = [n for n in notas.leer(reel) if n["id"] in (job.get("notas_ids") or [])]
    bloques = []
    for n in elegidas:
        bloques.append("\n".join(notas.texto_nota(n, "contexto/capturas/")))
        if n.get("captura"):
            origen = os.path.join(notas.carpeta(reel), n["captura"])
            if os.path.isfile(origen):
                copiar(origen, os.path.join(contexto, "capturas", n["captura"]))
    guardar_texto(os.path.join(contexto, "notas.md"), "\n\n".join(bloques))
    if version and persona.disponible(alm.config):
        try:
            posiciones = persona.analizar(alm, os.path.join(reel, base_video))
            guardar_texto(os.path.join(contexto, "persona.md"),
                          "# Dónde está la persona (video base, fracciones 0-1 del cuadro)\n\n" + persona.tabla(posiciones))
        except Exception as e:
            guardar_texto(os.path.join(contexto, "persona.md"), f"No se pudo detectar a la persona: {e}")
    if version:
        try:
            fotogramas(alm, videos.ruta_version(alm, cliente, reel, version), elegidas, version, contexto)
        except Exception as e:                      # sin ellos se puede trabajar igual
            guardar_texto(os.path.join(contexto, "vista", "aviso.txt"), f"No se pudieron sacar fotogramas: {e}")
    return manifiesto, modo, version, "\n\n".join(bloques)


def fotogramas(alm, ruta, elegidas, version, contexto):
    """Para que Claude no coloque cosas a ciegas: una hoja de todo el video, sus cambios de plano y, de cada nota,
    lo que pasa en los segundos siguientes."""
    medios = alm.medios
    v = medios.probe(ruta)
    ligero = medios.proxy(ruta)
    lv = medios.probe(ligero)

    def sacar(t, destino, ancho):
        f = max(0, min(lv["fotogramas"] - 1, int(round(t * lv["fps"]))))
        copiar(medios.fotograma(ligero, f, ancho), destino)

    cortes = medios.cambios_plano(ligero)
    vista = os.path.join(contexto, "vista")
    numeradas = os.path.join(vista, "_n")
    tiempos = [round((i + 0.5) * v["dur"] / 12, 2) for i in range(12)]
    for i, t in enumerate(tiempos, 1):
        sacar(t, os.path.join(numeradas, f"{i:04d}.jpg"), 360)
    medios.hoja(numeradas, os.path.join(vista, "hoja"))
    shutil.rmtree(numeradas, ignore_errors=True)
    guardar_json(os.path.join(vista, "indice.json"), {
        "version": version, "cambios_de_plano": cortes,
        "hoja-01.jpg": "12 fotogramas de izquierda a derecha y de arriba abajo, en estos segundos", "segundos": tiempos})
    for n in elegidas[:6]:
        if n.get("version") != version:
            continue
        r = n.get("rango") or [n["t"], n["t"]]
        if n.get("alcance") == "tramo" and r[1] > r[0]:
            momentos = [r[0] + (r[1] - r[0]) * k / 4 for k in range(5)]
        elif n.get("alcance") == "todo":
            continue
        else:
            momentos = [n["t"] + d for d in (-0.5, 0.5, 1.0, 2.0, 3.0)]
        carpeta = os.path.join(contexto, "capturas", f"nota-{n['id']:04d}-tramo")
        for t in sorted({round(max(0.0, min(t, v["dur"] - 0.05)), 2) for t in momentos}):
            sacar(t, os.path.join(carpeta, f"t_{t:07.2f}s.jpg"), 360)


def _recursos(alm, cliente):
    from ..dominio import clientes
    return clientes.logos(alm, cliente) + clientes.imagenes(alm, cliente) + alm.motor(cliente).musica(cliente)


def material_referencia(alm, cliente, rid, destino, solo_anotaciones=False):
    """Copia a «destino» lo que Claude necesita de una referencia, con la secuencia de cada anotación."""
    ficha = referencias.leer(cliente, rid)
    origen = referencias.carpeta(cliente, rid)
    os.makedirs(destino, exist_ok=True)
    guardar_json(os.path.join(destino, "ficha.json"), {k: ficha.get(k) for k in ("id", "nombre", "tipo", "nota_general", "analisis")})
    ev = os.path.join(origen, "evidencia")
    if os.path.isdir(ev) and not solo_anotaciones:
        shutil.copytree(ev, os.path.join(destino, "evidencia"), dirs_exist_ok=True,
                        ignore=shutil.ignore_patterns("_*"))
    anot = referencias.anotaciones(cliente, rid)
    guardar_json(os.path.join(destino, "anotaciones.json"), anot)
    if ficha["tipo"] == "video" and not solo_anotaciones and persona.disponible(alm.config):
        try:
            posiciones = persona.analizar(alm, referencias.video_de(cliente, rid))
            guardar_texto(os.path.join(destino, "persona.md"), "# Dónde está la persona en la referencia\n\n"
                          + persona.tabla(posiciones))
        except ErrorUsuario:
            pass
    if ficha["tipo"] != "video" or not anot:
        return
    proxy = referencias.video_de(cliente, rid)
    v = alm.medios.probe(proxy)
    for a in anot:
        if a.get("captura"):
            p = os.path.join(origen, "capturas", a["captura"])
            if os.path.isfile(p):
                copiar(p, os.path.join(destino, "capturas", a["captura"]))
        f0 = max(0, min(v["fotogramas"] - 1, int(round(a["t0"] * v["fps"]))))
        f1 = max(f0, min(v["fotogramas"] - 1, int(round(a["t1"] * v["fps"]))))
        n = min(MAX_SECUENCIA, f1 - f0 + 1)
        cuadros = sorted({f0 + round(i * (f1 - f0) / max(1, n - 1)) for i in range(n)})
        for f in cuadros:
            copiar(alm.medios.fotograma(proxy, f, 480),
                   os.path.join(destino, "secuencias", a["id"], f"t_{f / v['fps']:08.3f}s.jpg"))


def analisis(alm, cliente, refs, carpeta, estilo=None):
    vaciar(carpeta)
    for rid in refs:
        material_referencia(alm, cliente, rid, os.path.join(carpeta, "referencias", rid))
    guardar_texto(os.path.join(carpeta, "motor", "guia-motor.md"), alm.motor(cliente).guia(cliente))
    guardar_texto(os.path.join(carpeta, "motor", "guia-capas.md"), capas.guia(cliente, alm.motor(cliente)))
    existe = estilo in {e["id"] for e in habilidades.lista(cliente)} or (estilo is None and habilidades.defecto(cliente))
    skill = habilidades.activa(cliente, estilo) if existe else ""
    if skill:
        guardar_texto(os.path.join(carpeta, "actual", "skill-cliente.md"), skill)
    motor = alm.motor(cliente)
    guardar_texto(os.path.join(carpeta, "estilo", "Reglas-de-estilo.md"), motor.reglas(cliente))
    marca = motor.ruta(cliente, "marca")
    if marca and os.path.isfile(marca):
        copiar(marca, os.path.join(carpeta, "estilo", "marca.json"))


def efecto(alm, cliente, pedido, carpeta, estilo=None):
    vaciar(carpeta)
    os.makedirs(os.path.join(carpeta, "editar", "efectos"))
    contexto = os.path.join(carpeta, "contexto")
    guardar_json(os.path.join(contexto, "efecto.json"), pedido)
    _contexto_comun(alm, cliente, contexto, estilo)
    existentes = {r["id"] for r in referencias.listar(cliente)}
    for rid in pedido.get("referencias") or []:
        if rid in existentes:
            material_referencia(alm, cliente, rid, os.path.join(contexto, "referencias", rid), solo_anotaciones=True)
    motor = alm.motor(cliente)
    if motor.skill:
        for n in ("apoyos.py", "reel.py"):
            p = os.path.join(motor.skill, "scripts", n)
            if os.path.isfile(p):
                copiar(p, os.path.join(contexto, "motor", n))
    for e in motor.efectos_aprobados(cliente):
        copiar(confinar(cliente["ruta"], e["archivo"]), os.path.join(contexto, "motor", "propios", os.path.basename(e["archivo"])))
    return os.path.join(carpeta, "editar", "efectos")

