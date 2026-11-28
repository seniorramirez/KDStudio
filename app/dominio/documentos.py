"""Propuestas e informes: borrador → aprobar → versiones. La aplicación no los envía: los envías tú.

<cliente>/_editor/propuestas/<id>.json y <cliente>/_editor/informes/AAAA-MM.json

Claude puede equivocarse con los números: toda cifra de sus apartados que no salga del material entregado se señala, y
para aprobar hay que confirmarlas una a una.
"""
import os
import re
import shutil
import threading
import uuid
from datetime import date

from ..util import ErrorUsuario, ahora, firma, guardar_json, hoy, leer_json, nuevo_id
from . import carruseles, comercial, informes, kit, metricas, perfil, propuestas

TIPOS = {m.TIPO: m for m in (propuestas, informes)}
CARPETAS = {"propuesta": "propuestas", "informe": "informes"}
ID = {"propuesta": r"prop_[0-9a-f]{10}", "informe": r"20\d\d-(0[1-9]|1[0-2])"}
LARGOS = {"linea": 400, "texto": 6000}
FILAS = 80
_CANDADO = threading.RLock()


def _modulo(tipo):
    if tipo not in TIPOS:
        raise ErrorUsuario("Tipo de documento desconocido", 404)
    return TIPOS[tipo]


def carpeta(cliente, tipo):
    _modulo(tipo)
    return os.path.join(cliente["ruta"], "_editor", CARPETAS[tipo])


def ruta(cliente, tipo, did):
    c = carpeta(cliente, tipo)
    if not re.fullmatch(ID[tipo], str(did)):
        raise ErrorUsuario("Ese documento no existe", 404)
    return os.path.join(c, f"{did}.json")


def leer(cliente, tipo, did):
    d = leer_json(ruta(cliente, tipo, did))
    if not isinstance(d, dict) or d.get("id") != did:
        raise ErrorUsuario("Ese documento no existe", 404)
    return d


def existe(cliente, tipo, did):
    return os.path.isfile(ruta(cliente, tipo, did))


def todos(cliente, tipo):
    try:
        nombres = os.listdir(carpeta(cliente, tipo))
    except OSError:
        return []
    out = []
    for n in nombres:
        did, ext = os.path.splitext(n)
        if ext == ".json" and re.fullmatch(ID[tipo], did):
            d = leer_json(os.path.join(carpeta(cliente, tipo), n))
            if isinstance(d, dict) and d.get("id") == did:
                out.append(d)
    return out


# ---------------------------------------------------------------- contenido
def _cadena(v, nombre, largo, lineas=False):
    if v is None:
        return ""
    if not isinstance(v, (str, int, float)) or isinstance(v, bool):
        raise ErrorUsuario(f"«{nombre}»: debe ser un texto")
    v = str(v).replace("\r\n", "\n")
    if not lineas:
        v = " ".join(v.split())
    if len(v) > largo:
        raise ErrorUsuario(f"«{nombre}»: como mucho {largo} caracteres")
    return v.strip()


def _tabla(campo, filas):
    if not isinstance(filas or [], list) or len(filas or []) > FILAS:
        raise ErrorUsuario(f"«{campo['titulo']}»: como mucho {FILAS} filas")
    out = []
    for fila in filas or []:
        if not isinstance(fila, dict):
            raise ErrorUsuario(f"«{campo['titulo']}»: filas no válidas")
        n = {}
        for col in campo["columnas"]:
            v = fila.get(col["id"])
            if col["tipo"] == "numero":
                if v in (None, ""):
                    v = ""
                else:
                    try:
                        v = int(str(v).strip())
                    except ValueError:
                        raise ErrorUsuario(f"«{campo['titulo']}» · {col['nombre']}: escribe un número")
                    if not 1 <= v <= 99:
                        raise ErrorUsuario(f"«{campo['titulo']}» · {col['nombre']}: entre 1 y 99")
            elif col["tipo"] == "opcion":
                v = v if v in [k for k, _ in col["opciones"]] else ""
            else:
                v = _cadena(v, col["nombre"], 600)
            n[col["id"]] = v
        if any(v != "" for k, v in n.items() if next(c for c in campo["columnas"] if c["id"] == k)["tipo"] != "opcion"):
            out.append(n)
    return out


def normal(tipo, d):
    """El contenido con todos sus apartados (vacíos si no vienen) y los tipos revisados."""
    modulo = _modulo(tipo)
    if not isinstance(d, dict):
        raise ErrorUsuario("Documento no válido")
    out = {}
    for c in modulo.CAMPOS:
        v = d.get(c["id"])
        if c["tipo"] == "tabla":
            out[c["id"]] = _tabla(c, v)
        elif c["tipo"] == "lista":
            if not isinstance(v or [], list) or len(v or []) > FILAS:
                raise ErrorUsuario(f"«{c['titulo']}»: como mucho {FILAS} líneas")
            out[c["id"]] = [x for x in (_cadena(e, c["titulo"], 600) for e in v or []) if x]
        elif c["tipo"] == "fecha":
            v = _cadena(v, c["titulo"], 10)
            if v:
                try:
                    date.fromisoformat(v)
                except ValueError:
                    raise ErrorUsuario(f"«{c['titulo']}»: elige una fecha válida")
            out[c["id"]] = v
        else:
            out[c["id"]] = _cadena(v, c["titulo"], LARGOS[c["tipo"]], c["tipo"] == "texto")
    if tipo == "propuesta":
        muestras = d.get("muestras") or []
        if not isinstance(muestras, list) or not all(re.fullmatch(r"car_[0-9a-f]{10}", str(x)) for x in muestras):
            raise ErrorUsuario("Carruseles de muestra no válidos")
        muestras = list(dict.fromkeys(muestras))
        if len(muestras) > propuestas.MUESTRAS:
            raise ErrorUsuario(f"Como mucho {propuestas.MUESTRAS} carruseles de muestra")
        out["muestras"] = muestras
    return out


def muestras(cliente, contenido):
    """Los carruseles de muestra: la versión aprobada o, si no hay, la última generada."""
    fichas = carruseles.fichas(cliente) if contenido.get("muestras") else {}
    out = []
    for kid in contenido.get("muestras") or []:
        f = fichas.get(kid)
        if not f or not f["versiones"]:
            out.append({"carrusel": kid, "titulo": f["titulo"] if f else "Carrusel que ya no está", "version": None,
                        "laminas": 0})
            continue
        n = (f.get("aprobada") or {}).get("version") or f["versiones"][-1]["n"]
        v = next((x for x in f["versiones"] if x["n"] == n), f["versiones"][-1])
        out.append({"carrusel": kid, "titulo": f["titulo"], "version": v["n"], "laminas": len(v["archivos"])})
    return out


def cifras(cliente, doc):
    return metricas.resumen(cliente, doc["id"]) if doc["tipo"] == "informe" else None


def _firma_cifras(r):
    return firma([[x["id"], x["valor"], x["anterior"]] for x in r["indicadores"]],
                 [[p["id"], p["titulo"], p["datos"]] for p in r["publicaciones"]], r["nota"])


# ---------------------------------------------------------------- revisión
NUMERO = re.compile(r"(?<![\w#.,])(?P<antes>[$€]\s?)?(?P<n>\d{1,3}(?:[.\u00a0\u202f]\d{3})+(?:,\d+)?|\d+(?:[.,]\d+)?)"
                    r"(?P<despues>\s?(?:%|por ciento\b|€|\$|(?:euros?|pesos|dólares|USD|COP|MXN|EUR)\b))?", re.I)
PEQUENO = 12                    # hasta aquí un número suelto («3 por semana», «semana 4») no se señala


def _valor(texto):
    if re.fullmatch(r"\d{1,3}(?:[.\u00a0\u202f]\d{3})+(?:,\d+)?", texto):
        texto = re.sub(r"[.\u00a0\u202f]", "", texto)
    return round(float(texto.replace(",", ".")), 2)


def numeros(texto):
    """[(como está escrito, valor, es porcentaje, es dinero)]."""
    out = []
    for m in NUMERO.finditer(str(texto or "")):
        unidad = (m.group("despues") or "").strip().lower()
        porciento = unidad in ("%", "por ciento")
        out.append((" ".join(m.group(0).split()), _valor(m.group("n")), porciento,
                    bool(m.group("antes")) or bool(unidad and not porciento)))
    return out


def _trozos(campo, valor):
    """Los textos de un apartado (sin columnas numéricas ni de opciones)."""
    if campo["tipo"] == "tabla":
        textos = [c["id"] for c in campo["columnas"] if c["tipo"] == "linea"]
        return [fila[k] for fila in valor for k in textos]
    return valor if campo["tipo"] == "lista" else [valor]


def sin_origen(tipo, contenido, material):
    """Cifras escritas en el documento que no salen del material: [{clave, apartado, cifra, texto}]."""
    de_material = numeros(material)
    porcentajes = {v for _, v, p, _ in de_material if p}
    sueltos = {v for _, v, _, _ in de_material}
    # los años de estas fechas no son datos inventados
    sueltos |= {float(date.today().year), float(date.today().year + 1)}
    for conjunto in (porcentajes, sueltos):
        conjunto |= {float(round(v)) for v in conjunto}
    out, vistas = [], set()
    for c in TIPOS[tipo].CAMPOS:
        if c.get("propio") or c["tipo"] == "fecha":
            continue
        for trozo in _trozos(c, contenido[c["id"]]):
            for escrito, v, porciento, dinero in numeros(trozo):
                if porciento:
                    vale = v in porcentajes
                elif dinero:
                    vale = v in sueltos
                else:
                    vale = v <= PEQUENO or v in sueltos
                clave = f"{c['id']}|{escrito}"
                if not vale and clave not in vistas:
                    vistas.add(clave)
                    out.append({"clave": clave, "apartado": c["titulo"], "cifra": escrito, "texto": str(trozo)[:300]})
    return out


def revisar(cliente, tipo, doc, contenido=None):
    """{errores, avisos, verificar}. Con errores no se aprueba; lo de «verificar» se confirma uno a uno."""
    modulo = _modulo(tipo)
    contenido = contenido or doc["contenido"]
    errores, avisos = [], []
    cuerpo = [t for c in modulo.CAMPOS if not c.get("propio") and c["id"] != "titulo"
              for t in _trozos(c, contenido[c["id"]]) if str(t).strip()]
    if not contenido["titulo"]:
        errores.append("Falta el título")
    if not cuerpo:
        errores.append("El documento está vacío: escríbelo o pídeselo a Claude")
    if not contenido["de_parte"]:
        avisos.append("Falta «De parte de»: el documento saldrá sin firma")
    vetadas = perfil.vetadas(perfil.leer(cliente)["respuestas"])
    todo = "\n".join(str(t) for c in modulo.CAMPOS for t in _trozos(c, contenido[c["id"]]))
    avisos += [f"Usa «{p}», que está en las palabras prohibidas del perfil" for p in vetadas(todo)]
    if tipo == "propuesta":
        if not contenido["inversion"]:
            avisos.append("No has escrito la inversión: el documento saldrá sin precios")
        if not propuestas.resultados(cliente):
            avisos.append("No hay resultados anotados: los puntos de partida quedan sin datos")
        for m in muestras(cliente, contenido):
            if not m["version"]:
                errores.append(f"«{m['titulo']}» no tiene imágenes generadas: genera una versión o quítalo de las muestras")
    else:
        r = metricas.resumen(cliente, doc["id"])
        if not r["hay_datos"]:
            errores.append(f"Anota los resultados de {r['nombre']} antes de aprobar")
        else:
            if r["sin_confirmar"]:
                avisos.append(f"Hay {r['sin_confirmar']} publicación(es) de ese mes sin marcar como publicadas")
            if doc.get("firma_cifras") and doc["firma_cifras"] != _firma_cifras(r):
                avisos.append("Las cifras cambiaron desde que Claude redactó el texto: compruébalo")
        if date.today().isoformat()[:7] <= doc["id"]:
            avisos.append("El mes todavía no ha terminado")
    verificar = sin_origen(tipo, contenido, modulo.material(cliente, doc))
    return {"errores": errores, "avisos": avisos, "verificar": verificar}


# ---------------------------------------------------------------- archivos
def estado(doc):
    if not doc["versiones"]:
        return "borrador"
    return "aprobado" if doc["contenido"] == doc["versiones"][-1]["contenido"] else "aprobado_con_cambios"


def listar(cliente, tipo):
    out = [{"id": d["id"], "titulo": d["contenido"]["titulo"], "creado": d["creado"], "actualizado": d["actualizado"],
            "estado": estado(d), "versiones": len(d["versiones"]), "enviada": d.get("enviada"),
            **({"mes": d["id"], "nombre_mes": metricas.nombre_mes(d["id"])} if tipo == "informe" else {})}
           for d in todos(cliente, tipo)]
    return sorted(out, key=lambda x: x["id"] if tipo == "informe" else x["creado"] + x["id"], reverse=True)


def firma_anterior(otros_clientes):
    """El «De parte de» usado la última vez, en cualquier cliente, para no escribirlo cada vez."""
    usadas = [(d["actualizado"], d["contenido"].get("de_parte")) for c in otros_clientes for t in TIPOS for d in todos(c, t)]
    return max((u for u in usadas if u[1]), default=("", ""))[1]


def nuevo(cliente, tipo, did=None, de_parte=""):
    """El contenido en blanco de un documento."""
    modulo = _modulo(tipo)
    titulo = f"{modulo.NOMBRE} · {cliente['nombre']}"
    if tipo == "informe":
        titulo = f"Informe de {metricas.nombre_mes(metricas.validar_mes(did))} · {cliente['nombre']}"
    return normal(tipo, {"titulo": titulo[:400], "de_parte": de_parte, "fecha": hoy()})


def _guardar(cliente, doc):
    doc["actualizado"] = ahora()
    guardar_json(ruta(cliente, doc["tipo"], doc["id"]), doc)


def crear(cliente, tipo, did=None, contenido=None, indicaciones="", redactado=False, de_parte=""):
    """Un documento nuevo. El informe se identifica por su mes: solo hay uno por mes."""
    if tipo == "informe":
        did = metricas.validar_mes(did)
    else:
        did = nuevo_id("prop")
    base = normal(tipo, contenido) if contenido else nuevo(cliente, tipo, did, de_parte)
    with _CANDADO:
        if existe(cliente, tipo, did):
            raise ErrorUsuario("Ese informe ya existe: ábrelo desde la lista", 409)
        doc = {"esquema": 1, "id": did, "tipo": tipo, "creado": ahora(), "contenido": base, "rev": 0,
               "indicaciones": indicaciones, "anterior": None, "versiones": [], "enviada": None, "firma_cifras": None}
        if redactado and tipo == "informe":
            doc["firma_cifras"] = _firma_cifras(metricas.resumen(cliente, did))
        _guardar(cliente, doc)
    return doc


def _al_dia(doc, rev, mensaje="El documento cambió en otro sitio: recarga la página antes de seguir"):
    if rev is not None and rev != doc["rev"]:
        raise ErrorUsuario(mensaje, 409)


def guardar(cliente, tipo, did, d):
    contenido = normal(tipo, d.get("contenido"))
    with _CANDADO:
        doc = leer(cliente, tipo, did)
        _al_dia(doc, d.get("rev"))
        if contenido != doc["contenido"]:
            doc.update(contenido=contenido, rev=doc["rev"] + 1)
            _guardar(cliente, doc)
    return doc


def aplicar(cliente, tipo, did, contenido, indicaciones, rev):
    """Lo redactado por Claude sobre el borrador «rev». Se guarda lo anterior para poder volver."""
    contenido = normal(tipo, contenido)
    with _CANDADO:
        doc = leer(cliente, tipo, did)
        _al_dia(doc, rev, "El documento cambió mientras Claude trabajaba. No se aplicó nada; haz el pedido de nuevo.")
        doc["anterior"] = {"contenido": doc["contenido"], "indicaciones": doc["indicaciones"],
                           "firma_cifras": doc.get("firma_cifras")}
        doc.update(contenido=contenido, indicaciones=indicaciones, rev=doc["rev"] + 1)
        if tipo == "informe":
            doc["firma_cifras"] = _firma_cifras(metricas.resumen(cliente, did))
        _guardar(cliente, doc)
    return doc


def volver(cliente, tipo, did):
    with _CANDADO:
        doc = leer(cliente, tipo, did)
        if not doc.get("anterior"):
            raise ErrorUsuario("No hay ningún cambio de Claude que deshacer", 409)
        doc.update(doc["anterior"], anterior=None, rev=doc["rev"] + 1)
        _guardar(cliente, doc)
    return doc


def aprobar(cliente, tipo, did, revisado, confirmadas, rev):
    """Congela una versión con sus cifras. «confirmadas»: las claves de las cifras señaladas que se comprobaron."""
    if revisado is not True:
        raise ErrorUsuario("Para aprobar, confirma que leíste el documento entero")
    with _CANDADO:
        doc = leer(cliente, tipo, did)
        _al_dia(doc, rev)
        revision = revisar(cliente, tipo, doc)
        if revision["errores"]:
            raise ErrorUsuario("\n".join(revision["errores"]))
        if {x["clave"] for x in revision["verificar"]} - {str(x) for x in confirmadas or []}:
            raise ErrorUsuario("Para aprobar, comprueba y marca cada cifra señalada")
        version = {"contenido": doc["contenido"], "cifras": cifras(cliente, doc),
                   "muestras": muestras(cliente, doc["contenido"]), "marca": kit.leer(cliente)[0]}
        ultima = doc["versiones"][-1] if doc["versiones"] else None
        if ultima and all(ultima.get(k) == v for k, v in version.items()):
            return doc                                      # nada cambió: no se repite la versión
        version = {"n": len(doc["versiones"]) + 1, "fecha": ahora(), **version,
                   "confirmadas": [x["cifra"] for x in revision["verificar"]]}
        doc["versiones"].append(version)
        if tipo == "informe":
            doc["firma_cifras"] = _firma_cifras(version["cifras"])
        _guardar(cliente, doc)
    return doc


def marcar_enviada(cliente, tipo, did):
    """Apunta que la enviaste tú (también en el seguimiento del cliente). La aplicación no envía nada."""
    with _CANDADO:
        doc = leer(cliente, tipo, did)
        if not doc["versiones"]:
            raise ErrorUsuario("Primero aprueba el documento", 409)
        n = doc["versiones"][-1]["n"]
        if (doc.get("enviada") or {}).get("version") == n:
            raise ErrorUsuario("Esa versión ya figura como enviada", 409)
        doc["enviada"] = {"fecha": ahora(), "version": n}
        _guardar(cliente, doc)
    titulo = doc["versiones"][-1]["contenido"]["titulo"]
    comercial.nota(cliente, f"Enviado: {titulo} (versión {n})")
    if tipo == "propuesta" and comercial.leer(cliente)["estado"] in ("", "prospecto"):
        comercial.cambiar(cliente, {"estado": "propuesta"})
    return doc


def archivar(cliente, tipo, did):
    """Lo aparta a _editor/papelera; no se destruye."""
    with _CANDADO:
        leer(cliente, tipo, did)
        destino = os.path.join(cliente["ruta"], "_editor", "papelera", f"{tipo}-{did}-{uuid.uuid4().hex[:4]}.json")
        os.makedirs(os.path.dirname(destino), exist_ok=True)
        shutil.move(ruta(cliente, tipo, did), destino)


def recomendaciones(cliente):
    """(mes, [recomendaciones]) del último informe aprobado, para las ideas siguientes."""
    for doc in sorted(todos(cliente, "informe"), key=lambda d: d["id"], reverse=True):
        if doc["versiones"]:
            r = doc["versiones"][-1]["contenido"]["recomendaciones"]
            if r:
                return doc["id"], r
    return None, []
