"""Los estilos (skills) de cada cliente: varios por cliente, cada uno con borrador, aprobación, versiones y publicación.

En cliente.json: «estilos» = [{id, nombre, activa}] y «estilo_defecto». El estilo «principal» guarda sus archivos en
_editor/skill (donde vivía la skill única de antes); los demás en _editor/skills/<id>. «skill_activa» se mantiene como la
versión activa del estilo por defecto, por compatibilidad.
"""
import difflib
import os
import re
import shutil

from ..util import ErrorUsuario, ahora, guardar_json, guardar_texto, leer_json, leer_texto, slug
from . import capas

MAXIMO = 60_000
PRINCIPAL = "principal"
ID = re.compile(r"[a-z0-9][a-z0-9\-]{0,39}")


# ---------------------------------------------------------------- lista de estilos
def lista(cliente):
    """Los estilos del cliente (sin escribir nada: los clientes antiguos se interpretan al vuelo)."""
    if isinstance(cliente.get("estilos"), list):
        return [dict(e) for e in cliente["estilos"] if ID.fullmatch(str(e.get("id", "")))]
    if cliente.get("skill_activa") or os.path.isdir(os.path.join(cliente["ruta"], "_editor", "skill")):
        return [{"id": PRINCIPAL, "nombre": "Principal", "activa": cliente.get("skill_activa")}]
    return []


def defecto(cliente):
    ids = [e["id"] for e in lista(cliente)]
    d = cliente.get("estilo_defecto")
    return d if d in ids else (ids[0] if ids else None)


def obtener(cliente, sid=None, crear=False):
    """El estilo pedido (o el de por defecto). Con «crear», si el cliente no tiene ninguno se crea «Principal»."""
    sid = sid or defecto(cliente)
    for e in lista(cliente):
        if e["id"] == sid:
            return e
    if crear and sid in (None, PRINCIPAL):
        return {"id": PRINCIPAL, "nombre": "Principal", "activa": None}
    if sid is None:
        return None
    raise ErrorUsuario("Ese estilo no existe", 404)


def _guardar(alm, cliente, estilos, por_defecto=None):
    cliente["estilos"] = estilos
    ids = [e["id"] for e in estilos]
    cliente["estilo_defecto"] = por_defecto if por_defecto in ids else (cliente.get("estilo_defecto")
                                                                          if cliente.get("estilo_defecto") in ids else
                                                                          (ids[0] if ids else None))
    d = next((e for e in estilos if e["id"] == cliente["estilo_defecto"]), None)
    cliente["skill_activa"] = d.get("activa") if d else None
    if alm is not None:
        alm.guardar_cliente(cliente)


def _poner(alm, cliente, estilo):
    estilos = [e for e in lista(cliente) if e["id"] != estilo["id"]] + [estilo]
    orden = [e["id"] for e in lista(cliente)]
    estilos.sort(key=lambda e: orden.index(e["id"]) if e["id"] in orden else len(orden))
    _guardar(alm, cliente, estilos)


def crear(alm, cliente, nombre):
    nombre = " ".join(str(nombre or "").split())[:60]
    if not nombre:
        raise ErrorUsuario("Ponle un nombre al estilo")
    existentes = {e["id"] for e in lista(cliente)}
    if any(e["nombre"].lower() == nombre.lower() for e in lista(cliente)):
        raise ErrorUsuario("Ya hay un estilo con ese nombre")
    base = (slug(nombre) or "estilo")[:30].strip("-") or "estilo"
    sid, n = base, 2
    while sid in existentes:
        sid, n = f"{base}-{n}", n + 1
    estilo = {"id": sid, "nombre": nombre, "activa": None, "creado": ahora()}
    _poner(alm, cliente, estilo)
    return estilo


def renombrar(alm, cliente, sid, nombre):
    nombre = " ".join(str(nombre or "").split())[:60]
    if not nombre:
        raise ErrorUsuario("Ponle un nombre al estilo")
    e = obtener(cliente, sid)
    if any(x["nombre"].lower() == nombre.lower() and x["id"] != sid for x in lista(cliente)):
        raise ErrorUsuario("Ya hay un estilo con ese nombre")
    e["nombre"] = nombre
    _poner(alm, cliente, e)
    if e.get("activa"):
        publicar(alm, cliente, sid)


def predeterminar(alm, cliente, sid):
    obtener(cliente, sid)
    _guardar(alm, cliente, lista(cliente), sid)


def archivar(alm, cliente, sid):
    """Lo quita de la lista y aparta sus archivos a _editor/papelera (no se destruye nada)."""
    obtener(cliente, sid)
    origen = _base(cliente, sid)
    if os.path.isdir(origen):
        destino = os.path.join(cliente["ruta"], "_editor", "papelera", f"estilo-{sid}-{ahora().replace(':', '').replace(' ', '_')}")
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        shutil.move(origen, destino)
    publicada = _publicada(alm, cliente, sid)
    if os.path.isdir(publicada):
        shutil.rmtree(publicada, ignore_errors=True)
    _guardar(alm, cliente, [e for e in lista(cliente) if e["id"] != sid])


# ---------------------------------------------------------------- archivos de un estilo
def _base(cliente, sid, *p):
    if not ID.fullmatch(str(sid or "")):
        raise ErrorUsuario("Ese estilo no existe", 404)
    if sid == PRINCIPAL:
        return os.path.join(cliente["ruta"], "_editor", "skill", *p)
    return os.path.join(cliente["ruta"], "_editor", "skills", sid, *p)


def _sid(cliente, sid, crear=False):
    e = obtener(cliente, sid, crear=crear)
    return e["id"] if e else None


def versiones(cliente, sid=None):
    sid = _sid(cliente, sid)
    if not sid:
        return []
    try:
        return sorted(v for v in os.listdir(_base(cliente, sid, "versiones")) if re.fullmatch(r"v\d{3,}", v))
    except OSError:
        return []


def componer(cliente, cuerpo, estilo=None):
    """La cabecera la escribe siempre la aplicación: así el texto generado no puede pedir permisos ni herramientas."""
    cuerpo = str(cuerpo).replace("\r\n", "\n").strip()
    while cuerpo.startswith("---"):
        fin = cuerpo.find("\n---", 3)
        cuerpo = (cuerpo[fin + 4:] if fin > 0 else cuerpo[3:]).strip()
    nombre = " ".join(cliente["nombre"].replace('"', "'").split())
    if not estilo or estilo["id"] == PRINCIPAL:
        cabecera = (f"name: cliente-{cliente['slug']}\n"
                    f'description: "Estilo de edición de reels de {nombre}. Úsala al editar o ajustar videos de este cliente."')
    else:
        titulo = " ".join(estilo["nombre"].replace('"', "'").split())
        cabecera = (f"name: cliente-{cliente['slug']}-{estilo['id']}\n"
                    f'description: "Estilo «{titulo}» de los reels de {nombre}. Úsala cuando se pida ese estilo para este cliente."')
    return f"---\n{cabecera}\n---\n\n{cuerpo[:MAXIMO]}\n"


def texto(cliente, version, sid=None):
    sid = _sid(cliente, sid)
    return leer_texto(_base(cliente, sid, "versiones", version, "SKILL.md"), "") if version and sid else ""


def activa(cliente, sid=None):
    e = obtener(cliente, sid)
    return texto(cliente, e.get("activa"), e["id"]) if e else ""


def estado(cliente, sid=None):
    e = obtener(cliente, sid)
    if not e:
        return {"estilo": None, "activa": None, "texto_activa": "", "borrador": None, "diff": "", "analisis": None,
                "analisis_activa": None, "versiones": []}
    sid, act = e["id"], e.get("activa")
    borrador = leer_texto(_base(cliente, sid, "borrador", "SKILL.md"))
    diff = ""
    if borrador is not None:
        diff = "\n".join(difflib.unified_diff(activa(cliente, sid).splitlines(), borrador.splitlines(),
                                              act or "(sin skill)", "borrador", lineterm="", n=3))
    lista_v = [{"version": v, **(leer_json(_base(cliente, sid, "versiones", v, "meta.json"), {}) or {})} for v in versiones(cliente, sid)]
    return {"estilo": {**e, "defecto": sid == defecto(cliente)}, "activa": act, "texto_activa": activa(cliente, sid),
            "borrador": borrador, "diff": diff, "analisis": leer_json(_base(cliente, sid, "borrador", "analisis.json")),
            "analisis_activa": leer_json(_base(cliente, sid, "versiones", act, "analisis.json")) if act else None,
            "versiones": lista_v[::-1]}


def resumen(cliente):
    """Para la interfaz: cada estilo con lo justo para elegirlo."""
    d = defecto(cliente)
    return [{"id": e["id"], "nombre": e["nombre"], "activa": e.get("activa"), "defecto": e["id"] == d,
             "borrador": os.path.isfile(_base(cliente, e["id"], "borrador", "SKILL.md"))} for e in lista(cliente)]


def efectos(cliente, sid=None):
    """Los efectos que se detectaron al crear la versión activa del estilo."""
    e = obtener(cliente, sid)
    v = e.get("activa") if e else None
    return (leer_json(_base(cliente, e["id"], "versiones", v, "analisis.json"), {}) or {}).get("efectos", []) if v else []


def guardar_borrador(cliente, analisis, sid=None, alm=None):
    e = obtener(cliente, sid, crear=True)
    if e["id"] not in {x["id"] for x in lista(cliente)}:
        _poner(alm, cliente, e)
    guardar_texto(_base(cliente, e["id"], "borrador", "SKILL.md"), componer(cliente, analisis.get("skill_md", ""), e))
    guardar_json(_base(cliente, e["id"], "borrador", "analisis.json"), {k: v for k, v in analisis.items() if k != "skill_md"})


def _publicada(alm, cliente, sid):
    nombre = f"cliente-{cliente['slug']}" if sid == PRINCIPAL else f"cliente-{cliente['slug']}-{sid}"
    return os.path.join(alm.config.espacio, ".claude", "skills", nombre)


def publicar(alm, cliente, sid=None):
    """Copia la versión activa a <espacio>/.claude/skills para usarla también desde Claude Code a mano."""
    e = obtener(cliente, sid)
    d = _publicada(alm, cliente, e["id"])
    guardar_texto(os.path.join(d, "SKILL.md"), componer(cliente, activa(cliente, e["id"]), e))
    return d


def aprobar(alm, cliente, editado=None, sid=None):
    e = obtener(cliente, sid, crear=True)
    sid = e["id"]
    borrador = leer_texto(_base(cliente, sid, "borrador", "SKILL.md"))
    if borrador is None and not editado:
        raise ErrorUsuario("No hay borrador que aprobar")
    cuerpo = componer(cliente, editado if editado is not None else borrador, e)
    ultimas = versiones(cliente, sid) if sid in {x["id"] for x in lista(cliente)} else []
    v = f"v{(int(ultimas[-1][1:]) if ultimas else 0) + 1:03d}"
    guardar_texto(_base(cliente, sid, "versiones", v, "SKILL.md"), cuerpo)
    analisis = leer_json(_base(cliente, sid, "borrador", "analisis.json"))
    if analisis is None and e.get("activa"):
        analisis = leer_json(_base(cliente, sid, "versiones", e["activa"], "analisis.json"))
    if analisis is not None:
        guardar_json(_base(cliente, sid, "versiones", v, "analisis.json"), analisis)
        # La ficha de cada referencia (por qué, qué se toma, qué no) queda junto a la referencia
        for r in analisis.get("referencias", []):
            ficha = os.path.join(cliente["ruta"], "_editor", "referencias", str(r.get("id")), "ref.json")
            if re.fullmatch(r"ref_\w+", str(r.get("id"))) and os.path.isfile(ficha):
                d = leer_json(ficha)
                d["analisis"] = {k: r.get(k) for k in ("por_que", "se_toma", "no_se_toma")}
                guardar_json(ficha, d)
    guardar_json(_base(cliente, sid, "versiones", v, "meta.json"), {"creada": ahora()})
    shutil.rmtree(_base(cliente, sid, "borrador"), ignore_errors=True)
    e["activa"] = v
    _poner(alm, cliente, e)
    publicar(alm, cliente, sid)
    return v


def descartar(cliente, sid=None):
    e = obtener(cliente, sid)
    if e:
        shutil.rmtree(_base(cliente, e["id"], "borrador"), ignore_errors=True)


def restaurar(alm, cliente, version, sid=None):
    e = obtener(cliente, sid)
    if not e or version not in versiones(cliente, e["id"]):
        raise ErrorUsuario("Esa versión no existe", 404)
    e["activa"] = version
    _poner(alm, cliente, e)
    publicar(alm, cliente, e["id"])


def copiar(alm, origen, sid, destino, nombre=None):
    """Copia la versión activa de un estilo a otro cliente, con sus dibujos a medida aprobados.

    Los dibujos ya revisados pasan con su aprobación (mismo código, misma huella). Si en el destino hay un dibujo con el
    mismo nombre y distinto código, no se pisa: se avisa. Devuelve (estilo nuevo, avisos)."""
    e = obtener(origen, sid)
    if not e or not e.get("activa"):
        raise ErrorUsuario("Ese estilo no tiene una versión aprobada que copiar")
    nuevo = crear(alm, destino, nombre or e["nombre"])
    guardar_texto(_base(destino, nuevo["id"], "borrador", "SKILL.md"), texto(origen, e["activa"], e["id"]))
    analisis = leer_json(_base(origen, e["id"], "versiones", e["activa"], "analisis.json"))
    if analisis is not None:
        analisis = {**analisis, "referencias": []}           # las referencias son del otro cliente
        guardar_json(_base(destino, nuevo["id"], "borrador", "analisis.json"), analisis)
    aprobar(alm, destino, sid=nuevo["id"])
    avisos = []
    ya = capas.codigos_aprobados(destino)
    os.makedirs(capas.carpeta_codigo(destino), exist_ok=True)
    for n, d in capas.codigos_aprobados(origen).items():
        if n in ya:
            if ya[n]["sha"] != d["sha"]:
                avisos.append(f"El dibujo «{n}» ya existe en el destino con otro código: no se copió.")
            continue
        real = os.path.join(capas.carpeta_codigo(destino), f"{n}.py")
        if os.path.isfile(real):
            avisos.append(f"Hay un «{n}.py» sin aprobar en el destino: no se pisó.")
            continue
        shutil.copy2(d["ruta"], real)
        capas.aprobar_codigo(destino, real)
    return obtener(destino, nuevo["id"]), avisos
