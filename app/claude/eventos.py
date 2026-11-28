"""Traduce los eventos «stream-json» de Claude Code a líneas cortas de progreso en español."""
import json
import os

VERBOS = {"Read": "Leyendo", "Glob": "Buscando", "Grep": "Buscando en", "Edit": "Editando", "Write": "Escribiendo"}


def _donde(entrada, cwd):
    p = entrada.get("file_path") or entrada.get("path") or entrada.get("pattern") or ""
    try:
        if os.path.isabs(p):
            p = os.path.relpath(p, cwd)
    except ValueError:
        pass
    return p.replace("\\", "/")


def traducir(e, cwd):
    """Devuelve una lista de eventos {tipo, texto, ...} a partir de una línea del flujo."""
    t = e.get("type")
    if t == "system" and e.get("subtype") == "init":
        return [{"tipo": "info", "texto": f"Claude conectado ({e.get('model')})"}]
    if t == "system" and e.get("subtype") == "permission_denied":
        return [{"tipo": "aviso", "texto": "Se bloqueó un acceso fuera de la carpeta del trabajo"}]
    if t == "assistant":
        out = []
        for c in (e.get("message") or {}).get("content") or []:
            if c.get("type") == "tool_use" and c.get("name") in VERBOS:
                out.append({"tipo": "paso", "texto": f"{VERBOS[c['name']]} {_donde(c.get('input') or {}, cwd)}"})
            elif c.get("type") == "text" and c.get("text", "").strip():
                texto = c["text"].strip()
                if not texto.startswith("{"):
                    out.append({"tipo": "claude", "texto": texto[:1200]})
        return out
    if t == "rate_limit_event":
        info = e.get("rate_limit_info") or {}
        ventanas = info.get("unifiedWindows") or {}
        uso = {k: v.get("utilization") for k, v in ventanas.items() if isinstance(v, dict)}
        return [{"tipo": "uso", "texto": "", "uso": uso, "estado": info.get("status"), "reinicia": info.get("resetsAt")}]
    return []


def estructurado(resultado):
    """La respuesta con el formato pedido, venga en su campo o como texto JSON."""
    s = resultado.get("structured_output")
    if isinstance(s, dict):
        return s
    try:
        d = json.loads(resultado.get("result") or "")
        return d if isinstance(d, dict) else None
    except ValueError:
        return None
