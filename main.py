"""
Revisor CNR - Aplicación de revisión de proyectos de riego Ley 18.450
"""
import os
import re
import json
from concurrent.futures import ThreadPoolExecutor
import collections
import threading
import time
import uuid
import asyncio
import unicodedata
import shutil
import sys
import tempfile
from datetime import datetime
from zoneinfo import ZoneInfo
from pathlib import Path
from typing import Optional, List
from urllib.parse import quote

from fastapi import FastAPI, Request, Form, File, UploadFile, HTTPException
from fastapi.responses import PlainTextResponse, HTMLResponse, RedirectResponse, FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.background import BackgroundTask
from starlette.middleware.gzip import GZipMiddleware
from markupsafe import Markup
import html as html_lib
from fastapi.templating import Jinja2Templates
import uvicorn
from dotenv import load_dotenv

from auth import create_token, verify_token, verify_password
from extractor import extract_text, extract_zip, parse_tabla_precios, truncar_texto_guardado
from analyzer import (consultar_expediente, analizar_item, chatear_item, resumir_proyecto,
                      extraer_metodologia_consultor, extraer_metodologia_fv,
                      CONCEPTOS_METODOLOGIA, CONCEPTOS_METODOLOGIA_FV,
                      consolidar_aprendizaje, consolidar_perfil_consultor, ITEMS_SEP,
                      ITEMS_ORDEN, RESUMEN_SECCIONES, RESUMEN_KEYS, _documentos_para_verificacion,
                      _solo_version_vigente,
                      MIN_CHARS_TEXTO, _truncar_inteligente, extraer_presupuesto_categorias,
                      CATEGORIAS_PRESUPUESTO_MOD, _extraer_datos_hidraulicos, _extraer_datos_agronomicos,
                      _extraer_datos_fv, extraer_documentos_obligatorios, _buscar_rango_kc,
                      _rango_eficiencia_oficial,
                      TIPOS_SIEMPRE_VISION, evaluar_respuesta_subsanacion, iniciar_costo,
                      sintetizar_evaluacion_item, evaluar_respuestas_item,
                      ITEMS_EVALUACION_CONJUNTA,
                      extraer_presupuesto_general, comparar_presupuesto_general,
                      numero_desde_texto,
                      ITEMS_MODIFICACION, ITEMS_MODIFICACION_ORDEN, TIPO_DOC_LABELS_MODIFICACION,
                      generar_justificacion_modificacion, _propuesta_de_texto)
import calculos_riego
import geo
import exportar_disenador
import respaldo
from variables_concurso import calcular_variables_concurso

# Dashboard público de la CNR con precios referenciales de materiales y equipos — el revisor
# lo consulta manualmente desde un botón en los ítems de Presupuesto (ver proyecto.html). La
# app NO puede leer este link en vivo (Power BI no expone datos ni API pública) — para la
# verificación automática, el revisor sube su propia tabla de precios PROMEDIO (no una copia
# oficial de este dashboard) en Excel desde /admin/precios.
URL_PRECIOS_CNR = ("https://app.powerbi.com/view?r=eyJrIjoiZDJhMjgwM2QtNGUyYy00YzEyLWEyZjctND"
                   "hjN2E0NjFlOTBiIiwidCI6IjBmOWNhOGViLWI4MjctNGEyMS1iNmNkLTAxNmRlODNkYmRlNyIs"
                   "ImMiOjR9")

# Visor CIREN/Minagri (IDE Minagri) para consultar roles y uso de suelo del predio — el revisor
# lo consulta manualmente desde un botón en los ítems de Estudio de suelos y Memoria de
# superficies (ver proyecto.html). Igual que con los precios CNR, es solo un link externo de
# apoyo — la app no lee estos datos en vivo.
URL_IDEMINAGRI = "https://esri.ciren.cl/portal/apps/experiencebuilder/experience/?id=77b51b8c89c3461ab7aea120be55c4b4"

# Visor Dlubal de zonas de carga (viento NCh432, nieve y sísmica) por coordenadas — el revisor lo
# consulta manualmente desde un botón en el ítem Estudios y diseños complementarios (ver
# proyecto.html), para verificar las cargas de diseño de estructuras (ej. invernaderos, estructura
# de soporte FV). Igual que los otros links de apoyo, es solo externo — la app no lee datos en vivo.
URL_CARGAS_VIENTO_NIEVE_SISMO = ("https://www.dlubal.com/es/zonas-de-cargas-para-nieve-viento-y-"
                                 "sismos/viento-nch-432.html")
from database import db


def _parse_coord_numero(valor):
    """Parsea un número simple (UTM o grados decimales) en texto libre extraído de un
    documento — no es un dato que el revisor tipee en un formulario con convención fija, así
    que el punto puede ser separador de miles (notación chilena, ej. "349.876") O decimal
    (notación GPS/GIS/CAD, ej. "349876.32", habitual si el consultor copió de un software
    topográfico). Regla de desambiguación: si hay coma, es notación chilena completa
    (punto=miles, coma=decimal); si no hay coma pero el o los puntos dividen el número en
    grupos de EXACTAMENTE 3 dígitos después del primero (ej. "349.876" o "6.294.127"), es
    agrupación de miles y se eliminan; cualquier otro patrón de un solo punto se trata como
    decimal."""
    if not valor:
        return None
    s = re.sub(r"[^\d,.\-]", "", str(valor).strip())
    if not s:
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif "." in s:
        partes = s.split(".")
        if len(partes) > 1 and all(len(p) == 3 for p in partes[1:]):
            s = "".join(partes)
    try:
        return float(s)
    except ValueError:
        return None


_RE_DMS_ESPACIOS = re.compile(
    r"-?\d+(?:[.,]\d+)?(?:\s+\d+(?:[.,]\d+)?){1,2}\s*[NnSsEeOoWw]?$")


def _parse_coord_dms(valor):
    """Parsea grados/minutos/segundos (DMS) a grados decimales — ej. 33°26'43"S, 33 26 43 S,
    -33 26 43. Solo se activa con símbolos de grado (° ' ") o con 2-3 números separados
    ESPECÍFICAMENTE por espacios (no por puntos, para no confundirse con una coordenada UTM en
    notación chilena de miles como "6.294.127", que también tiene varios grupos de dígitos
    pero separados por puntos). Retorna None si no calza, para que el llamador use el otro
    parser."""
    if not valor:
        return None
    s = str(valor).strip()
    tiene_simbolo_gms = bool(re.search(r"[°'\"]", s))
    if not tiene_simbolo_gms and not _RE_DMS_ESPACIOS.match(s):
        return None
    numeros = [float(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", s)]
    if not numeros:
        return None
    grados = numeros[0]
    if len(numeros) >= 2:
        grados += numeros[1] / 60
    if len(numeros) >= 3:
        grados += numeros[2] / 3600
    negativo = s.startswith("-") or bool(re.search(r"[SsWwOo]\s*$", s))
    return -grados if negativo else grados


def _parse_coord(valor):
    """Parsea una coordenada (UTM, grados decimales o DMS) en texto libre — el formato varía
    mucho según cómo lo haya escrito el consultor en el documento original. Retorna un número
    simple; quien llama decide si es una coordenada UTM o un grado decimal según su magnitud."""
    dms = _parse_coord_dms(valor)
    if dms is not None:
        return dms
    numero = _parse_coord_numero(valor)
    if numero is None:
        return None
    # Grado decimal simple con letra de hemisferio pero sin patrón DMS completo (ej.
    # "70.6158 O") — _parse_coord_numero ya descartó la letra, aplicamos el signo acá.
    if re.search(r"[SsWwOo]\s*$", str(valor).strip()):
        return -abs(numero)
    return numero


def _mapa_url_resumen(resumen: dict, codigo_sep: str) -> str:
    """Arma el link de Google Maps al punto declarado en el Resumen del proyecto (Coordenada E,
    Coordenada N, Huso), con el código del proyecto como etiqueta del pin. Acepta UTM (con
    Huso), grados decimales o grados/minutos/segundos (coord_e=longitud, coord_n=latitud en
    estos dos últimos casos) — se distinguen por la magnitud del número ya parseado: una
    longitud/latitud siempre cae en ±180/±90, mientras que una coordenada UTM siempre es mucho
    mayor. None si falta algún dato o no se puede interpretar."""
    este = _parse_coord(resumen.get("coord_e"))
    norte = _parse_coord(resumen.get("coord_n"))
    if este is None or norte is None:
        return None
    if abs(este) <= 180 and abs(norte) <= 90:
        lon, lat = este, norte
    else:
        huso_match = re.search(r"\d{1,2}", str(resumen.get("coord_h") or ""))
        # Rango plausible de una coordenada UTM real — evita convertir un número mal
        # interpretado y mostrar un pin en un lugar disparatado.
        if not huso_match or not (100000 <= este <= 900000 and 1000000 <= norte <= 10000000):
            return None
        huso = int(huso_match.group())
        if not (1 <= huso <= 60):
            return None
        try:
            lat, lon = geo.utm_a_latlon(este, norte, huso)
        except (ValueError, ZeroDivisionError):
            return None
    if not (-90 <= lat <= 90 and -180 <= lon <= 180):
        return None
    etiqueta = quote(codigo_sep or "Proyecto")
    return f"https://maps.google.com/maps?q={lat:.6f},{lon:.6f}({etiqueta})"

BASE_DIR = Path(__file__).parent
os.chdir(BASE_DIR)
load_dotenv(BASE_DIR / ".env")


def _extraer_concurso_id(codigo_sep: str) -> str:
    """
    Extrae el ID del concurso desde el código SEP.
    Ej: '204-2026-16-003' → '204-2026'
         '16-2026-8-001'  → '16-2026'
    """
    partes = codigo_sep.strip().split("-")
    if len(partes) >= 2:
        return f"{partes[0]}-{partes[1]}"
    return codigo_sep


def _conteo_estados(proyectos: list) -> list:
    """[(estado, cantidad)] en el orden de ESTADOS_PROYECTO, solo los estados con proyectos."""
    conteo = {}
    for p in proyectos:
        e = ESTADOS_LEGACY.get(p.get("estado"), p.get("estado")) or "Sin estado"
        conteo[e] = conteo.get(e, 0) + 1
    return ([(e, conteo[e]) for e in ESTADOS_PROYECTO if e in conteo]
            + [(e, n) for e, n in conteo.items() if e not in ESTADOS_PROYECTO])


def _agrupar_dashboard_por_concurso(proyectos: list) -> list:
    """Grupos del Inicio (nov-2026): un desplegable por concurso, con numeración PROPIA por
    antigüedad dentro del concurso (`numero_concurso`; el `numero` correlativo general lo pone el
    llamador). Conserva dentro de cada grupo el orden en que viene `proyectos`. Los concursos van
    del que tiene el proyecto creado más recientemente al más antiguo — el que se está revisando
    ahora queda arriba. Sin consultas a la BD."""
    grupos = {}
    for p in proyectos:
        cid = _extraer_concurso_id(p.get("codigo_sep") or "") or "Sin concurso"
        grupos.setdefault(cid, []).append(p)
    salida = []
    for cid, items in grupos.items():
        for i, p in enumerate(sorted(items, key=lambda p: p.get("fecha_creacion") or "")):
            p["numero_concurso"] = i + 1
        salida.append({
            "concurso_id": cid, "proyectos": items, "total": len(items),
            "conteo_estado": _conteo_estados(items),
            "ultima_creacion": max((p.get("fecha_creacion") or "") for p in items),
        })
    salida.sort(key=lambda g: g["ultima_creacion"], reverse=True)
    return salida


def _agrupar_proyectos_por_concurso(proyectos: list) -> list:
    """Agrupa `proyectos` (con codigo_sep/estado/fecha_creacion/fecha_estado) por concurso —
    mismo criterio que `_extraer_concurso_id` — para el resumen imprimible/exportable del
    dashboard. Cada grupo queda ordenado por estado (según ESTADOS_PROYECTO) y, DENTRO de cada
    estado, por última modificación (fecha_estado, o fecha_creacion si nunca cambió de estado)
    más reciente primero (oct-2026, pedido del usuario). Los grupos (concursos) se ordenan por
    actividad más reciente primero. Opera solo sobre la lista ya cargada (sin ir a la BD) — el
    nombre del concurso no se muestra, así se evita una consulta extra por concurso en cada
    carga del dashboard."""
    orden_estado = {e: i for i, e in enumerate(ESTADOS_PROYECTO)}
    fecha_mod = lambda p: p.get("fecha_estado") or p.get("fecha_creacion") or ""
    grupos = {}
    for p in proyectos:
        cid = _extraer_concurso_id(p.get("codigo_sep") or "")
        grupos.setdefault(cid, []).append(p)
    resumen = []
    for cid, items in grupos.items():
        # Dos sorts estables en cadena (Python conserva el orden relativo de empates): primero
        # por fecha descendente, luego por estado — así cada grupo de estado queda con sus
        # proyectos en orden de fecha sin tener que invertir el string ISO para mezclar
        # ascendente/descendente en una sola key.
        items_por_fecha = sorted(items, key=fecha_mod, reverse=True)
        items_ordenados = sorted(
            items_por_fecha,
            key=lambda p: orden_estado.get(ESTADOS_LEGACY.get(p.get("estado"), p.get("estado")), 99))
        ultima_actividad = max(
            (p.get("fecha_estado") or p.get("fecha_creacion") or "") for p in items_ordenados)
        conteo = {}
        for p in items_ordenados:
            e = ESTADOS_LEGACY.get(p.get("estado"), p.get("estado")) or "Sin estado"
            conteo[e] = conteo.get(e, 0) + 1
        # Desglose por estado dentro del concurso, en el mismo orden que ESTADOS_PROYECTO —
        # solo los estados que efectivamente tienen proyectos (no una fila en 0 por cada estado).
        conteo_estado = [(e, conteo[e]) for e in ESTADOS_PROYECTO if e in conteo]
        conteo_estado += [(e, n) for e, n in conteo.items() if e not in ESTADOS_PROYECTO]
        resumen.append({
            "concurso_id": cid,
            "proyectos": items_ordenados,
            "total": len(items_ordenados),
            "conteo_estado": conteo_estado,
            "ultima_actividad": ultima_actividad,
        })
    resumen.sort(key=lambda g: g["ultima_actividad"], reverse=True)
    return resumen


def _consultor_key(nombre: str) -> str:
    """Normaliza el nombre del consultor a una clave estable (minúsculas, sin acentos ni
    espacios extra), para agrupar sus proyectos aunque varíe la escritura."""
    import unicodedata
    n = (nombre or "").strip().lower()
    n = "".join(c for c in unicodedata.normalize("NFD", n)
                if unicodedata.category(c) != "Mn")   # quita acentos
    n = " ".join(n.split())                            # colapsa espacios
    return n


def _consultor_de_proyecto(proyecto: dict) -> tuple:
    """Devuelve (key, nombre_mostrado) del consultor del proyecto, tomado del resumen."""
    nombre = (proyecto.get("resumen", {}) or {}).get("consultor", "").strip()
    return (_consultor_key(nombre), nombre) if nombre else ("", "")


def _criterios_enfasis_combinados(item_key: str, concurso: dict) -> str:
    """Combina los criterios de énfasis PERMANENTES (globales, cruzan todos los concursos —
    ver db.get_criterios_item(), editados en /admin/aprendizaje) con los PUNTUALES de este
    concurso en particular (excepciones específicas de sus bases — ej. "no se acepta agua NO
    inscrita" — que el revisor sigue pudiendo agregar por ítem en /admin/concursos/{id}, ver
    concurso["criterios_enfasis"]). Se inyectan juntos en el prompt del ítem, con secciones
    separadas para que la IA distinga cuál es la regla general y cuál la excepción de este
    concurso."""
    clave = "item_" + item_key
    guardados = db.get_criterios_item().get("criterios", {}) or {}
    todos = guardados.get("item_general", "")   # caja "Todos los ítems"
    generales = guardados.get(clave, "")
    puntuales = (concurso.get("criterios_enfasis", {}).get(clave, "") if concurso else "")
    partes = []
    if todos.strip():
        partes.append("PARA TODOS LOS ÍTEMS:\n" + todos.strip())
    if generales.strip():
        partes.append("DE ESTE ÍTEM (todos los concursos):\n" + generales.strip())
    if puntuales.strip():
        partes.append("PUNTUALES DE ESTE CONCURSO:\n" + puntuales.strip())
    return "\n\n".join(partes)


def _criterios_modificacion(item_key: str) -> str:
    """Criterios de énfasis de Modificaciones (/admin/aprendizaje): los de todos sus ítems + los del ítem."""
    guardados = db.get_criterios_item().get("criterios", {}) or {}
    partes = []
    if (guardados.get("item_mod_general") or "").strip():
        partes.append("GENERALES DE MODIFICACIONES (todos los ítems):\n" + guardados["item_mod_general"].strip())
    if (guardados.get("item_" + item_key) or "").strip():
        partes.append("DE ESTE ÍTEM:\n" + guardados["item_" + item_key].strip())
    return "\n\n".join(partes)


def _estado_inicial_obs(obs: dict) -> str:
    """Una observación recién generada parte pendiente, salvo que contradiga un criterio del revisor
    (`criterio_aplicado`, ver analyzer.filtrar_por_criterios): queda descartada, recuperable."""
    return "descartada" if obs.get("criterio_aplicado") else "pendiente"


def _texto_len(texto: str) -> int:
    """Longitud "útil" de un texto extraído — 0 si está vacío o es el sentinel de PDF
    escaneado (`__PDF_ESCANEADO__`). Se guarda en el documento LIVIANO (`doc["texto_len"]`)
    para poder decidir si un documento tiene texto usable sin cargar el texto completo desde
    su clave aparte (ver la nota grande en `_con_texto()` más abajo)."""
    return len(texto) if texto and texto != "__PDF_ESCANEADO__" else 0


async def _marcar_archivo_presente(proyecto_id: str, documentos: list) -> None:
    """Muta cada `doc` de `documentos` agregando `necesita_archivo`/`archivo_presente`, de los
    que depende `_doc_disponible_analisis()` para un documento sin texto (escaneado, o un tipo de
    `TIPOS_SIEMPRE_VISION` — planos + pruebas de bombeo, que van a visión SIEMPRE aunque tenga
    texto). Antes este cálculo vivía inline solo en `pagina_items()`: `_items_con_documentos()`
    (botón "Revisar todos") leía un `proyecto` recién salido de `db.get_proyecto()`, SIN este
    campo — `_doc_disponible_analisis()` lo trataba como ausente (bool(None) = False) y un ítem
    cuyo único documento es un escaneado/plano quedaba fuera del lote POR COMPLETO, aunque la
    propia página mostrara "1 documento disponible" en su tarjeta (bug real, reportado nov-2026:
    2 ítems de 1 documento cada uno — un plano y un escaneado — nunca entraban al lote, y
    "Revisar todos" por segunda vez solo redirigía a `lote_vacio=1` sin analizar nada)."""
    carpeta_proyecto = UPLOAD_DIR / proyecto_id
    # En `to_thread` (consulta a Postgres + listado de disco). Se lista la carpeta UNA vez en vez
    # de hacer un `stat()` por documento dentro del bucle: con expedientes de 30-40 archivos eran
    # 40 llamadas al sistema de archivos en cada carga.
    ids_guardados_db, archivos_en_disco = await asyncio.to_thread(
        lambda: (db.ids_con_archivo(proyecto_id),
                 {f.name for f in carpeta_proyecto.iterdir()} if carpeta_proyecto.is_dir() else set()))
    for doc in documentos:
        doc["necesita_archivo"] = (doc.get("texto_len", 0) < MIN_CHARS_TEXTO
                                    or doc.get("tipo_doc") in TIPOS_SIEMPRE_VISION)
        doc["archivo_presente"] = (doc.get("filename", "") in archivos_en_disco
                                    or doc["id"] in ids_guardados_db)


def _doc_disponible_analisis(d: dict, permite_vision: bool = True) -> bool:
    """Un documento está disponible para el análisis si tiene texto usable, o si es un PDF
    escaneado/plano cuyo archivo físico existe (disco o base) y el grupo admite visión (todos
    menos Coherencia global). Debe reflejar exactamente lo que usa `_analizar_grupo()` en
    analyzer.py, para que el contador de documentos de cada eje/ítem no subestime lo que
    realmente se analiza."""
    if d.get("texto_len", 0) > 0:
        return True
    if not permite_vision:
        return False
    return bool(d.get("archivo_presente")) and d.get("filename", "").lower().endswith(".pdf")


def _restaurar_archivos_necesarios(proyecto_id: str, documentos: list):
    """Si el archivo físico de un documento que necesita visión se perdió tras un redeploy de
    Railway, lo recupera desde PostgreSQL antes de analizar — así no hay que resubirlo a mano
    mientras siga guardado en la base.

    "Necesita visión" son dos casos (mismo criterio que `_analizar_grupo` en analyzer.py):
    escaneado/con poco texto, O un tipo de `TIPOS_SIEMPRE_VISION` (planos + pruebas de bombeo —
    van a visión SIEMPRE que el archivo exista, aunque tengan texto). Antes este helper solo
    cubría el primer caso, así que un plano con harto texto (ej. exportado de AutoCAD con cotas
    como texto) que perdía su archivo físico en un redeploy quedaba sin restaurar — la visión
    nunca se disparaba pese a que el código la esperaba siempre para ese tipo, y el revisor no
    tenía forma de notarlo sin revisar manualmente el indicador de la página Documentos."""
    carpeta = UPLOAD_DIR / proyecto_id
    for d in documentos:
        necesita_vision = (d.get("texto_len", 0) < MIN_CHARS_TEXTO
                            or d.get("tipo_doc") in TIPOS_SIEMPRE_VISION)
        if not necesita_vision:
            continue
        filepath = carpeta / d.get("filename", "")
        if filepath.exists():
            continue
        contenido = db.obtener_archivo(proyecto_id, d["id"])
        if contenido:
            filepath.parent.mkdir(parents=True, exist_ok=True)
            filepath.write_bytes(contenido)


async def _con_texto(proyecto_id: str, documentos: list) -> list:
    """Devuelve una COPIA de `documentos` con `texto_extraido` restaurado desde su clave
    aparte en la base (`textos:{proyecto_id}`) — usar SOLO en el momento en que el texto
    realmente hace falta (análisis de un ítem, chat, autocompletar Resumen, consulta libre,
    Chequeo de Cálculos, evaluación de respuestas de subsanación). El proyecto guardado
    (`proyecto["documentos"]`) NUNCA lleva el texto embebido — no tocar/reasignar esa lista
    con el resultado de esta función, o el próximo `db.save_proyecto()` volvería a guardar el
    texto completo dentro del blob liviano del proyecto, perdiendo el sentido de separarlo."""
    textos = await asyncio.to_thread(db.get_textos_proyecto, proyecto_id)
    return [dict(d, texto_extraido=textos.get(d["id"], "")) for d in documentos]


def _volver_a(request: Request, proyecto_id: str, defecto: str = "resumen") -> str:
    """URL de la página del proyecto desde la que se envió el formulario (según Referer),
    para volver a ella tras acciones del encabezado (estado). Si no se puede, usa `defecto`."""
    ref = request.headers.get("referer", "") or ""
    base = f"/proyecto/{proyecto_id}/"
    for pag in ("resumen", "documentos", "items", "calculos", "respuestas"):
        if base + pag in ref:
            return base + pag
    return base + defecto


def _volver_a_modificacion(request: Request, mod_id: str) -> str:
    """Igual que `_volver_a()` pero para Modificaciones (oct-2026, pedido del usuario: el
    selector de Estado ahora también vive en Resumen y Respuestas, no solo en Revisión por
    ítem — cambiar el estado desde ahí no debe sacar al revisor de la pestaña en la que está).
    Revisión por ítem es la página "base" (sin sufijo en la URL), por eso va al final como
    default implícito en vez de listada."""
    ref = request.headers.get("referer", "") or ""
    base = f"/modificacion/{mod_id}"
    for pag in ("/resumen", "/respuestas", "/variables", "/presupuesto"):
        if base + pag in ref:
            return base + pag
    return base


def _editar_texto_obs(obs: dict, texto: str):
    """Cambia el texto de una observación conservando en `texto_ia` la sugerencia original de la IA
    (solo la primera vez), para que Aprendizaje compare lo sugerido con lo corregido."""
    # Se compara sin espacios ni saltos: el navegador devuelve \r\n aunque no se haya editado nada.
    if not obs.get("manual") and "texto_ia" not in obs and texto.split() != obs.get("texto", "").split():
        obs["texto_ia"] = obs.get("texto", "")
    obs["texto"] = texto


def _borrar_feedback_obs(proyecto: dict, obs_id: str):
    """Observación reabierta: su decisión anterior deja de contar hasta que se decida de nuevo."""
    db.remove_feedback(_extraer_concurso_id(proyecto.get("codigo_sep", "")),
                       _consultor_de_proyecto(proyecto)[0], obs_id)


def _registrar_feedback_obs(proyecto: dict, obs: dict, accion: str, user: dict, motivo: str = ""):
    """Registra en el concurso y en el consultor la decisión tomada sobre una observación
    (aprobada/descartada), para alimentar el aprendizaje por eje/ítem/consultor."""
    concurso_id = _extraer_concurso_id(proyecto.get("codigo_sep", ""))
    if obs.get("eje"):
        tipo_doc_obs = obs["eje"]
    elif obs.get("item"):
        tipo_doc_obs = "item_" + obs["item"]
    else:
        doc_de_obs = next(
            (d for d in proyecto.get("documentos", []) if d["id"] == obs.get("doc_id")), None
        )
        tipo_doc_obs = doc_de_obs["tipo_doc"] if doc_de_obs else "otro"
    entrada_fb = {
        "id":        obs["id"],
        "fecha":     _ahora().isoformat(),
        "tipo_doc":  tipo_doc_obs,
        # La propuesta (último párrafo): el primero es análisis y con el tope no llegaba al punto.
        "texto_obs": _propuesta_de_texto(obs["texto"])[:300],
        "accion":    accion,
        "revisor":   user["username"],
    }
    if motivo:
        entrada_fb["motivo"] = motivo[:300]
    if accion == "descartada":      # lo que detectó la IA, no solo lo que pedía al consultor
        analisis = re.split(r"\n\s*\n", obs["texto"].strip())
        if len(analisis) > 1:
            entrada_fb["problema"] = analisis[0].strip()[:300]
    if accion == "aprobada" and obs.get("texto_ia"):
        sugerido = _propuesta_de_texto(obs["texto_ia"])[:300]
        if sugerido.split() != entrada_fb["texto_obs"].split():
            entrada_fb["texto_sugerido"] = sugerido
    db.add_feedback_concurso(concurso_id, entrada_fb)
    ckey, cnombre = _consultor_de_proyecto(proyecto)
    if ckey:
        db.add_feedback_consultor(ckey, cnombre, entrada_fb)


def _aplicar_accion_chat(proyecto: dict, accion: dict, user: dict) -> bool:
    """Aplica sobre la observación real el cambio que la IA decidió en el chat (descartar,
    reclasificar a nota, o editar el texto). Devuelve True si se modificó algo, para que el
    llamador sepa que debe refrescar la vista de observaciones."""
    obs = next((o for o in proyecto.get("observaciones", [])
               if o.get("id") == accion.get("id")), None)
    if not obs:
        return False
    tipo = accion.get("accion")
    texto_nuevo = (accion.get("texto_nuevo") or "").strip()
    if tipo == "descartar":
        obs["estado"] = "descartada"
        obs["revisado_por"] = user["nombre"]
        _registrar_feedback_obs(proyecto, obs, "descartada", user)
    elif tipo == "reclasificar_nota":
        obs["severidad"] = "informativa"
        if texto_nuevo:
            _editar_texto_obs(obs, texto_nuevo)
        obs["revisado_por"] = user["nombre"]
        _registrar_feedback_obs(proyecto, obs, "descartada", user)
    elif tipo == "editar":
        if texto_nuevo:
            _editar_texto_obs(obs, texto_nuevo)
        obs["revisado_por"] = user["nombre"]
    elif tipo == "eliminar":
        # Igual señal de aprendizaje que "descartar" (no es válida), pero no reversible:
        # se borra el registro por completo en vez de solo marcarla como descartada.
        _registrar_feedback_obs(proyecto, obs, "descartada", user)
        proyecto["observaciones"] = [o for o in proyecto.get("observaciones", [])
                                     if o.get("id") != obs["id"]]
    else:
        return False
    return True


app = FastAPI(title="Revisor CNR")
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


class _Compresion:
    """GZip para las páginas (HTML de 50-200 KB que bajan 4-5 veces), excepto la descarga de
    documentos: PDF/Excel ya vienen comprimidos y recomprimir varios MB en el event loop solo
    gasta CPU."""
    def __init__(self, app_asgi):
        self.app = app_asgi
        self.gzip = GZipMiddleware(app_asgi, minimum_size=1000, compresslevel=6)

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and "/documento/" in scope.get("path", ""):
            await self.app(scope, receive, send)
        else:
            await self.gzip(scope, receive, send)


app.add_middleware(_Compresion)


_MAX_REQUEST_BYTES = 1024 * 1024 * 1024  # 1 GB: holgado para un expediente completo en ZIP


# ─── Diagnóstico de caídas (nov-2026) ────────────────────────────────────────
# La app "se cae" a ratos sin que Railway registre nada. Para dejar de adivinar se miden: cuánto
# lleva encendida (si se reinicia, vuelve a 0), memoria, peticiones lentas (con ruta y duración),
# atrasos del event loop (el loop congelado = todas las páginas colgadas) y la cola de hilos de
# trabajo. Se ve en /admin/diagnostico (solo admin) y lo lento sale también en los logs de Railway.
_DIAG_INICIO = time.time()
_DIAG_LENTAS = collections.deque(maxlen=80)      # peticiones > 3 s o con excepción
_DIAG_LAG = collections.deque(maxlen=80)         # atrasos del loop > 0,3 s
_DIAG_ESTADO = {"en_curso": 0, "max_en_curso": 0, "total": 0}
_EXECUTOR = None
_RUTAS_LARGAS_ESPERADAS = ("/revisar-item/", "/revisar-todos", "/subir", "/analizar", "/chat",
                           "/consultar", "/evaluar", "/extraer", "/resumir", "/ficha")


_DIAG_PREVIO = {}   # lo persistido por la ejecución anterior (se carga al encender)
_DIAG_REINICIOS = []


def _fmt_ts(epoch) -> str:
    try:
        return datetime.fromtimestamp(float(epoch), TZ_CHILE).strftime("%d-%m %H:%M:%S")
    except Exception:
        return "—"


def _diag_guardar(limpio: bool = False, reposo: bool = False) -> None:
    """Persiste el latido (hora + memoria), el historial de reinicios y lo lento/atrasos recientes.
    Si la app muere sin pasar por el apagado normal (OOM, kill), `limpio` queda en False y al
    volver a encender se registra como reinicio NO limpio, con la memoria del último latido."""
    from database import db
    mem = _leer_memoria()
    db.save_diag({
        "latido": {"ts": time.time(), "limpio": limpio, "reposo": reposo, "proceso_mb": mem.get("proceso_mb"),
                   "contenedor_mb": mem.get("contenedor_mb"), "limite_mb": mem.get("limite_mb"),
                   "en_curso": _DIAG_ESTADO["en_curso"]},
        "reinicios": _DIAG_REINICIOS[-40:],
        "lentas": list(_DIAG_LENTAS), "lag": list(_DIAG_LAG),
    })


async def _diag_arranque() -> None:
    """Compara con el latido de la ejecución anterior para registrar el reinicio y su tipo."""
    from database import db
    global _DIAG_PREVIO
    try:
        _DIAG_PREVIO = await asyncio.to_thread(db.get_diag) or {}
        _DIAG_REINICIOS.extend(_DIAG_PREVIO.get("reinicios") or [])
        lat = _DIAG_PREVIO.get("latido")
        if lat:
            _DIAG_REINICIOS.append({
                "encendida": _fmt_ts(_DIAG_INICIO), "ultimo_latido_previo": _fmt_ts(lat.get("ts")),
                "tipo": "normal (reposo por inactividad)" if lat.get("reposo")
                        else "normal (despliegue o parada)" if lat.get("limpio") else "NO LIMPIO (caída, falta de memoria o kill)",
                "memoria_previa_mb": lat.get("contenedor_mb") or lat.get("proceso_mb"),
                "limite_mb": lat.get("limite_mb"), "en_curso_previo": lat.get("en_curso")})
        await asyncio.to_thread(_diag_guardar, False)
    except Exception as e:
        print(f"⚠️ DIAG: no se pudo leer/guardar el diagnóstico previo: {e}")


# Reposo de Railway (Serverless, ene-2027): Railway duerme el servicio tras 5-10 min sin tráfico de
# SALIDA. El latido a Postgres es lo que mantiene despiertas a la app y a la base, así que se usa como
# interruptor: late en horario laboral, con uso reciente o con trabajo en curso; si no, guarda un
# último registro, suelta la conexión y deja dormir. Un feriado no despierta a nadie: si la app ya
# dormía de la noche anterior, este código ni siquiera corre.
_HORARIO_LABORAL = (9, 20)      # lunes a viernes, hora de Chile
_ULTIMA_VISITA = time.monotonic()
_EN_REPOSO = False


def _debe_seguir_despierta() -> bool:
    ahora = _ahora()
    return ((ahora.weekday() < 5 and _HORARIO_LABORAL[0] <= ahora.hour < _HORARIO_LABORAL[1])
            or bool(_tareas_fondo) or _DIAG_ESTADO["en_curso"] > 0
            or time.monotonic() - _ULTIMA_VISITA < 180)


_RESPALDO = {"dia": "", "reintentar": 0.0, "error": ""}


async def _respaldo_diario() -> None:
    """Un respaldo al día (respaldo.py, en un proceso aparte). Si falla, reintenta a la hora."""
    hoy = _ahora().date().isoformat()
    _RESPALDO["reintentar"] = time.monotonic() + 3600
    try:
        if (await asyncio.to_thread(db.get_respaldo)).get("fecha") != hoy:
            proc = await asyncio.create_subprocess_exec(
                sys.executable, str(BASE_DIR / "respaldo.py"), cwd=str(BASE_DIR),
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
            salida = (await proc.communicate())[0].decode(errors="replace").strip()
            if proc.returncode != 0:
                raise RuntimeError(salida.split("\n")[-1][-300:] or f"código {proc.returncode}")
            print(salida[-400:])
        _RESPALDO.update(dia=hoy, error="")
    except Exception as e:
        _RESPALDO["error"] = f"{_ahora().strftime('%d-%m %H:%M')} {e}"
        print(f"⚠️ RESPALDO falló: {e}")


def _lanzar_respaldo_si_toca() -> None:
    if (not respaldo.configurado() or _RESPALDO["dia"] == _ahora().date().isoformat()
            or time.monotonic() < _RESPALDO["reintentar"]):
        return
    tarea = asyncio.create_task(_respaldo_diario())
    _tareas_fondo.add(tarea)       # mantiene despierta a la app hasta que termine
    tarea.add_done_callback(_tareas_fondo.discard)


async def _diag_latido() -> None:
    global _EN_REPOSO
    from database import cerrar_pg_inactiva
    while True:
        await asyncio.sleep(60)
        try:
            if _debe_seguir_despierta():
                _EN_REPOSO = False
                await asyncio.to_thread(_diag_guardar, False)
                _lanzar_respaldo_si_toca()
            elif not _EN_REPOSO:
                await asyncio.to_thread(_diag_guardar, True, True)
                _EN_REPOSO = True
            else:
                await asyncio.to_thread(cerrar_pg_inactiva)
        except Exception as e:
            print(f"⚠️ DIAG: latido falló: {e}")


@app.on_event("shutdown")
async def _diag_apagado():
    if _EN_REPOSO:      # ya quedó registrado; volver a escribir despertaría a la base
        return
    try:
        await asyncio.wait_for(asyncio.to_thread(_diag_guardar, True), timeout=3)
    except Exception:
        pass


async def _monitor_event_loop():
    """Mide cuánto se atrasa un sleep(0.5): si el loop estuvo ocupado/bloqueado, se atrasa."""
    while True:
        t0 = time.perf_counter()
        await asyncio.sleep(0.5)
        atraso = time.perf_counter() - t0 - 0.5
        if atraso > 0.3:
            _DIAG_LAG.append({"ts": _ahora().strftime("%d-%m %H:%M:%S"), "seg": round(atraso, 2)})
            if atraso > 2:
                print(f"⚠️ DIAG: event loop atrasado {atraso:.1f}s (bloqueado por código síncrono)")


def _leer_memoria() -> dict:
    out = {}
    try:
        with open("/proc/self/status") as f:
            for linea in f:
                if linea.startswith("VmRSS:"):
                    out["proceso_mb"] = round(int(linea.split()[1]) / 1024)
    except Exception:
        pass
    for archivo, clave in (("/sys/fs/cgroup/memory.current", "contenedor_mb"),
                           ("/sys/fs/cgroup/memory.max", "limite_mb")):
        try:
            v = open(archivo).read().strip()
            if v.isdigit():
                out[clave] = round(int(v) / 1048576)
        except Exception:
            pass
    return out


@app.middleware("http")
async def _cabeceras_seguridad(request: Request, call_next):
    largo = request.headers.get("content-length", "")
    if largo.isdigit() and int(largo) > _MAX_REQUEST_BYTES:
        return Response("Archivo demasiado grande (máximo 1 GB por envío).", status_code=413)
    if request.url.path != "/login":    # /login es el chequeo automático de Railway cada 30 s
        global _ULTIMA_VISITA
        _ULTIMA_VISITA = time.monotonic()
    t0 = time.perf_counter()
    _DIAG_ESTADO["en_curso"] += 1
    _DIAG_ESTADO["total"] += 1
    _DIAG_ESTADO["max_en_curso"] = max(_DIAG_ESTADO["max_en_curso"], _DIAG_ESTADO["en_curso"])
    error = ""
    try:
        response = await call_next(request)
    except Exception as e:
        error = f"{type(e).__name__}: {e}"
        raise
    finally:
        _DIAG_ESTADO["en_curso"] -= 1
        dur = time.perf_counter() - t0
        if dur > 3 or error:
            esperada = any(r in request.url.path for r in _RUTAS_LARGAS_ESPERADAS)
            _DIAG_LENTAS.append({"ts": _ahora().strftime("%d-%m %H:%M:%S"), "metodo": request.method,
                                 "ruta": request.url.path, "seg": round(dur, 1), "error": error,
                                 "esperada": esperada})
            if not esperada or error:
                print(f"⚠️ DIAG: {request.method} {request.url.path} tardó {dur:.1f}s {error}")
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "same-origin")
    return response


def _content_disposition(tipo: str, nombre: str) -> str:
    """Header Content-Disposition válido para cualquier nombre de archivo. Antes iba el nombre
    original tal cual: un carácter fuera de latin-1 (ej. "–" o comillas tipográficas, comunes
    en nombres de Windows) daba error 500 al descargar, y una comilla doble rompía el header."""
    ascii_nombre = (unicodedata.normalize("NFKD", nombre).encode("ascii", "ignore").decode()
                    .replace('"', "").replace("\\", "").replace("\r", "").replace("\n", "")) or "archivo"
    return f"{tipo}; filename=\"{ascii_nombre}\"; filename*=UTF-8''{quote(nombre)}"

UPLOAD_DIR = Path(os.getenv("UPLOAD_DIR", str(BASE_DIR / "uploads")))
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

# Railway corre los contenedores en UTC, no en hora de Chile — usar datetime.now() a secas
# desataba timestamps ~3-4 h adelantados (ej: 13:07 en vez de las 09-10 am reales). Todo el
# código de la app debe usar _ahora() en vez de datetime.now() directo.
TZ_CHILE = ZoneInfo("America/Santiago")


def _ahora() -> datetime:
    return datetime.now(TZ_CHILE)


# Análisis de ítems en segundo plano (ver `revisar_item`/`_analizar_item_fondo`) — se guarda una
# referencia a cada tarea para que Python no la recolija como basura a mitad de camino (gotcha
# conocido de asyncio: una tarea sin referencias vivas puede destruirse "pending"). Se limpia sola
# al terminar via el callback en `_lanzar_analisis_fondo`.
_tareas_fondo: set = set()

# Anti-doble-cobro para llamadas SÍNCRONAS a la IA que no quedan registradas en el proyecto hasta
# que el revisor decide algo después (evaluar respuesta de subsanación, evaluar varias de un
# ítem) — mismo problema que resuelve el chequeo de `historial` en el chat de "Debate con la IA",
# pero esas rutas no tienen un historial propio donde comparar, así que se usa esta caché efímera
# en memoria del proceso. Si el navegador o el proxy de Railway reintentan la misma petición tras
# una desconexión breve que el revisor no llega a ver (ver CLAUDE.md), la copia repetida reusa el
# resultado en vez de volver a pagarle a la API. Vive solo en memoria — un reinicio del proceso la
# vacía, lo cual es aceptable: el peor caso es volver a pagar una llamada vieja, no el problema
# que esto previene (duplicados dentro de la misma conexión, segundos/minutos después).
_CACHE_ANTIDUP: dict = {}
_CACHE_ANTIDUP_TTL = 180   # segundos


def _resultado_antidup(clave) -> "dict | None":
    """Si `clave` tiene un resultado guardado hace menos de `_CACHE_ANTIDUP_TTL` segundos, lo
    devuelve; si no, None. De paso purga entradas vencidas para que la caché no crezca sin
    límite (el tráfico de estas rutas es bajo, no hace falta nada más elaborado)."""
    ahora = time.monotonic()
    vencidas = [k for k, (t, _) in _CACHE_ANTIDUP.items() if ahora - t > _CACHE_ANTIDUP_TTL]
    for k in vencidas:
        _CACHE_ANTIDUP.pop(k, None)
    entrada = _CACHE_ANTIDUP.get(clave)
    return entrada[1] if entrada else None


def _guardar_antidup(clave, resultado) -> None:
    _CACHE_ANTIDUP[clave] = (time.monotonic(), resultado)


def _fmt_fecha(iso_str: str, con_hora: bool = False) -> str:
    """Formatea un datetime ISO a notación chilena dd/mm/aaaa (o dd/mm/aaaa HH:MM si
    con_hora=True). Los registros de antes de este fix son naive (sin huso horario) y quedan
    tal cual estaban guardados — solo los timestamps nuevos usan hora de Chile correctamente."""
    if not iso_str:
        return ""
    try:
        dt = datetime.fromisoformat(iso_str)
    except ValueError:
        return iso_str
    return dt.strftime("%d/%m/%Y %H:%M" if con_hora else "%d/%m/%Y")


def _fmt_usd(valor, decimales: int = 2) -> str:
    """Monto en dólares con notación chilena (coma decimal), para el contador de costo."""
    try:
        return f"{float(valor):.{decimales}f}".replace(".", ",")
    except (TypeError, ValueError):
        return "0,00"


def _fmt_clp(valor) -> str:
    """Monto en pesos chilenos, separador de miles con punto (notación chilena) — sin decimales."""
    if valor is None:
        return "—"
    try:
        return f"{float(valor):,.0f}".replace(",", ".")
    except (TypeError, ValueError):
        return "—"


def _fmt_uf(valor) -> str:
    """Monto en UF, notación chilena (punto de miles, coma decimal, 2 decimales) — mismo formato
    en que el revisor ya escribe `costo_total_uf` en Resumen, para que un valor calculado acá se
    vea igual a uno tipeado a mano."""
    if valor is None:
        return "—"
    try:
        return f"{float(valor):,.2f}".replace(",", "§").replace(".", ",").replace("§", ".")
    except (TypeError, ValueError):
        return "—"


# Sistemas de riego de ALTA FRECUENCIA: se riegan a diario reponiendo la ETc del día, así que
# Db = ETc/Ef directo — sin AD, sin Fr, sin criterio de riego y sin la textura del suelo
# (CC/PMP/Da/Prof. radicular). Aspersión y Carrete sí usan la cadena con agotamiento.
# Debe coincidir con `alta_frec` en analyzer.py y con `esAltaFrecuencia` en calculos.html.
SISTEMAS_ALTA_FRECUENCIA = ("Goteo", "Microaspersión")

templates.env.filters["fecha"] = _fmt_fecha
templates.env.filters["fecha_hora"] = lambda s: _fmt_fecha(s, con_hora=True)
templates.env.filters["usd"] = _fmt_usd
templates.env.filters["clp"] = _fmt_clp
templates.env.filters["uf"] = _fmt_uf
# Monto de un presupuesto en su propia moneda (dic-2026): antes un cuadro en UF salía con "$".
templates.env.filters["monto"] = lambda v, moneda="CLP": (
    f"{_fmt_uf(v)} UF" if moneda == "UF" else f"${_fmt_clp(v)}".replace("$-", "-$")) if v is not None else "—"
# Expuesta como global de Jinja (no por contexto de cada ruta) para que las plantillas del
# Chequeo y de las Memorias de cálculo decidan con la MISMA lista que el motor, sin repetir la
# tupla ("Goteo", "Microaspersión") en cada `{% if %}`. Ver `_es_alta_frecuencia` más abajo:
# fue justamente una copia desalineada de este criterio la que dejó a Microaspersión sin
# verificación agronómica durante meses.
templates.env.globals["SISTEMAS_ALTA_FRECUENCIA"] = SISTEMAS_ALTA_FRECUENCIA
# json.dumps directo y no `|tojson`: tojson ordena las claves alfabéticamente, y el orden de
# este dict (de arenoso a arcilloso) es el orden del selector de textura en calculos.html.
templates.env.globals["SUELO_DEFAULT_POR_TEXTURA_JSON"] = Markup(
    json.dumps(calculos_riego.SUELO_DEFAULT_POR_TEXTURA))


# ── Contador de costo de la API por proyecto ────────────────────────────────────
# El costo real de cada llamada ya se calculaba (`analyzer._log_uso`), pero solo se imprimía en
# el log de Railway — que el revisor no mira. Sin esto, la única forma de saber cuánto costó un
# proyecto era comparar el saldo de la consola de Anthropic antes y después de revisarlo, que es
# lo que el usuario venía haciendo a mano. Ahora cada operación que llama a la IA abre un
# acumulador (`analyzer.iniciar_costo()`), y al terminar suma el resultado acá, en el propio
# proyecto, desglosado por paso — así el número queda a la vista en la app.
#
# NO se incluyen las llamadas que no son de un proyecto puntual (documentos obligatorios de un
# concurso, consolidar aprendizaje, perfil de consultor): son de administración, corren a demanda
# unas pocas veces y cargarlas a un proyecto cualquiera falsearía su costo.
PASOS_COSTO = {
    "revision":    "Revisión de ítems",
    "chequeo":     "Chequeo de cálculos",
    "resumen":     "Resumen del proyecto",
    "chat":        "Debatir con la IA",
    "consulta":    "Consulta al expediente",
    "subsanacion": "Respuestas del consultor",
    "evaluacion_consultor": "Evaluación del Consultor",
    "presupuesto": "Extracción de presupuesto",
}


def _registrar_costo(proyecto: dict, paso: str, acc: dict, detalle: str = None) -> None:
    """Suma al proyecto lo que costó una operación de IA. `acc` es el dict devuelto por
    `analyzer.iniciar_costo()`, ya poblado. `detalle` (opcional) es el item_key, para poder
    mostrar qué ítem salió más caro.

    Muta `proyecto` en memoria — NO guarda; el llamador ya hace `db.save_proyecto()` con el
    resto del resultado, así que sumarse a ese guardado evita un round-trip extra a Postgres.
    Si la operación no registró ninguna llamada (datos reusados del Chequeo, error antes de
    llamar a la IA), no escribe nada: un paso con 0 llamadas no debe ensuciar el desglose."""
    if not acc or not acc.get("llamadas"):
        return
    usd = round(acc.get("usd", 0.0), 6)
    costo = proyecto.setdefault("costo_api", {})
    costo["total_usd"] = round(costo.get("total_usd", 0.0) + usd, 6)
    costo["llamadas"]  = costo.get("llamadas", 0) + acc["llamadas"]
    p = costo.setdefault("pasos", {}).setdefault(paso, {"usd": 0.0, "llamadas": 0})
    p["usd"]      = round(p["usd"] + usd, 6)
    p["llamadas"] = p["llamadas"] + acc["llamadas"]
    if detalle:
        items = costo.setdefault("items", {})
        items[detalle] = round(items.get(detalle, 0.0) + usd, 6)
    costo["actualizado"] = _ahora().isoformat()


def _costo_para_vista(proyecto: dict) -> dict:
    """Arma el desglose que consumen las plantillas: total, y las líneas por paso ordenadas de
    mayor a menor (el ítem más caro primero dentro de Revisión). `None` si el proyecto todavía
    no gastó nada — así la plantilla puede no mostrar nada en vez de un '0,00' sin sentido."""
    costo = proyecto.get("costo_api") or {}
    if not costo.get("llamadas"):
        return None
    pasos = [{"nombre": PASOS_COSTO.get(k, k), "usd": v.get("usd", 0.0),
              "llamadas": v.get("llamadas", 0)}
             for k, v in (costo.get("pasos") or {}).items()]
    pasos.sort(key=lambda x: x["usd"], reverse=True)
    por_item = [{"nombre": ITEMS_SEP.get(k, {}).get("nombre", k), "usd": v}
                for k, v in (costo.get("items") or {}).items()]
    por_item.sort(key=lambda x: x["usd"], reverse=True)
    # OJO: la clave NO puede llamarse "items" — en Jinja `costo_api.items` resolvería al método
    # `dict.items()` en vez de a la lista, y el render revienta en runtime (mismo bug ya sufrido
    # con `grupo.items` en las observaciones, ver CLAUDE.md).
    return {
        "total_usd": costo.get("total_usd", 0.0),
        "llamadas": costo.get("llamadas", 0),
        "actualizado": costo.get("actualizado", ""),
        "pasos": pasos,
        "por_item": por_item,
    }


# ── Estados del proyecto ────────────────────────────────────────────────────────
# Única fuente de verdad para las 6 clasificaciones válidas — usada para validar el cambio de
# estado, armar el selector del encabezado del proyecto y colorear el badge en el dashboard
# (mismo color en los dos lugares). Reutiliza las clases `badge-*` ya existentes en base.html
# (mismo criterio de color que ya usaban obs./items: azul=neutro, amarillo=alerta liviana,
# morado=legal/en trámite, verde=aprobado, rojo=rechazo) en vez de definir CSS nuevo — salvo
# "Pendiente" (jul-2026), que sí necesitó una clase nueva (`badge-pendiente`, rosa/magenta) porque
# los 5 colores existentes ya estaban todos tomados y el usuario pidió explícitamente un color
# DISTINTO y bien visible, para que un proyecto que quedó a medio revisar (empezó, pero se dejó de
# lado por otro más urgente) no pase desapercibido en el dashboard.
ESTADOS_PROYECTO = ["En revisión", "Pendiente", "Observado", "Resp. Obs.1", "Obs. Ronda 2",
                    "Resp. Obs.2", "Obs. Ronda 3", "Resp. Obs.3", "Obs. Ronda 4", "Resp. Obs.4",
                    "Aprobado", "Rechazado", "Retirado"]
# "Con respuesta Observaciones"/"Con respuesta Obs." (nombres anteriores, hasta sep-2026) se
# reemplazan por un estado por ronda — el revisor elige cuál corresponde. Sin forma de saber a
# qué ronda corresponde un proyecto ya guardado con el nombre viejo, cae a la ronda 1 por
# defecto; ver ESTADOS_LEGACY para no perder el estado ya guardado en proyectos anteriores.
ESTADOS_LEGACY = {"Con respuesta Observaciones": "Resp. Obs.1", "Con respuesta Obs.": "Resp. Obs.1"}
# "Obs. Ronda 2"/"Obs. Ronda 3" (sep-2026): entre "Resp. Obs.N" y "Resp. Obs.N+1" — marca que ya
# se revisaron TODAS las respuestas de esa ronda (algunas se reiteraron) y el proyecto queda
# esperando que el consultor responda la ronda siguiente. Sin este estado intermedio, un proyecto
# en ese punto exacto no tenía dónde reflejarlo: "Resp. Obs.N" ya no aplica (esa ronda se terminó
# de revisar) y "Resp. Obs.N+1" tampoco (aún no llegan las respuestas de la ronda siguiente).
# "Obs. Ronda 4"/"Resp. Obs.4" (oct-2026): tope de subsanación MAX_RONDAS_SUBSANACION, ver más
# abajo — lo normal son hasta 3 rondas; la 4ª es el caso excepcional pero ya tiene su propio
# estado, igual que las anteriores.
# "Retirado" (nov-2026): el postulante decide no responder observaciones e ingresa una carta de
# retiro — antes no había forma de distinguirlo de "Rechazado" (una decisión del revisor por
# causa técnica), y el revisor terminaba declarándolo Rechazado igual, perdiendo esa distinción.
# Sin lógica especial propia: el revisor lo elige a mano en el mismo selector, como cualquier
# otro estado — color café/marrón nuevo (los 6 colores existentes ya estaban tomados, mismo
# criterio que "Pendiente" en su momento: necesitaba uno bien distinto de Aprobado/Rechazado).
# dic-2026 (VB del usuario): un color por significado, y la ronda se lee en el nombre — ámbar = le toca
# al consultor, morado = le toca al revisor. Clases `.est-*` en base.html; COLOR_SOLIDO son los mismos
# colores para el Excel.
ESTADOS_PROYECTO_BADGE = {
    "En revisión":         "est-azul",
    "Pendiente":           "est-rosa",
    "Observado":           "est-ambar",
    "Resp. Obs.1":         "est-morado",
    "Obs. Ronda 2":        "est-ambar",
    "Resp. Obs.2":         "est-morado",
    "Obs. Ronda 3":        "est-ambar",
    "Resp. Obs.3":         "est-morado",
    "Obs. Ronda 4":        "est-ambar",
    "Resp. Obs.4":         "est-morado",
    "Aprobado":            "est-verde",
    "Rechazado":           "est-rojo",
    "Retirado":            "est-cafe",
}
ESTADOS_PROYECTO_COLOR_SOLIDO = {
    "En revisión":         "#2b6cb0",
    "Pendiente":           "#b83280",
    "Observado":           "#b45309",
    "Resp. Obs.1":         "#5b4bb7",
    "Obs. Ronda 2":        "#b45309",
    "Resp. Obs.2":         "#5b4bb7",
    "Obs. Ronda 3":        "#b45309",
    "Resp. Obs.3":         "#5b4bb7",
    "Obs. Ronda 4":        "#b45309",
    "Resp. Obs.4":         "#5b4bb7",
    "Aprobado":            "#248a3d",
    "Rechazado":           "#c53030",
    "Retirado":            "#7a5c43",
}
templates.env.filters["estado_label"] = lambda e: ESTADOS_LEGACY.get(e, e)
templates.env.filters["estado_badge"] = lambda e: ESTADOS_PROYECTO_BADGE.get(ESTADOS_LEGACY.get(e, e), "est-azul")
# Solo el párrafo de "propuesta" de una observación en formato análisis+propuesta (ver
# `_propuesta_de_texto`) — usado en Respuestas de Modificaciones (oct-2026, pedido del usuario:
# el texto completo era muy largo para esa vista, solo hace falta la parte breve y accionable).
templates.env.filters["propuesta"] = _propuesta_de_texto
# Lo que `propuesta` deja fuera: el párrafo de análisis ('' si el texto tiene un solo párrafo).
templates.env.filters["sustento"] = lambda t: (t or "").strip().removesuffix(_propuesta_de_texto(t)).strip()


def _generar_excel_resumen_proyectos(resumen: list, titulo: str = "Resumen de proyectos — Revisor CNR") -> bytes:
    """Genera el .xlsx del resumen de proyectos (agrupado por concurso, ordenado por estado
    dentro de cada uno) para el botón "Descargar Excel" del modal del dashboard — reusada también
    por Modificaciones (nov-2026, mismo formato, `titulo` distinto). Colores de estado tomados de
    ESTADOS_PROYECTO_COLOR_SOLIDO — mismos que los badges de la app."""
    import io
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter

    def argb(hexcolor: str) -> str:
        return "FF" + hexcolor.lstrip("#").upper()

    wb = Workbook()
    ws = wb.active
    ws.title = "Resumen"
    for i, ancho in enumerate([20, 18, 14, 20], start=1):
        ws.column_dimensions[get_column_letter(i)].width = ancho

    lado = Side(style="thin", color=argb("#D9D9D9"))
    borde = Border(left=lado, right=lado, top=lado, bottom=lado)

    fila = 1
    ws.cell(row=fila, column=1, value=titulo).font = Font(bold=True, size=13)
    fila += 1
    ws.cell(row=fila, column=1,
            value=f"Generado el {_fmt_fecha(_ahora().isoformat(), con_hora=True)}").font = Font(size=9, color=argb("#808080"))
    fila += 2

    for grupo in resumen:
        ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=4)
        celda = ws.cell(row=fila, column=1,
                         value=f"Concurso {grupo['concurso_id']} — {grupo['total']} proyecto(s)")
        celda.font = Font(bold=True, color=argb("#FFFFFF"), size=11)
        celda.fill = PatternFill("solid", fgColor=argb("#1A365D"))
        celda.alignment = Alignment(vertical="center", indent=1)
        ws.row_dimensions[fila].height = 20
        fila += 1

        ws.merge_cells(start_row=fila, start_column=1, end_row=fila, end_column=4)
        desglose = "   ".join(f"{e}: {n}" for e, n in grupo["conteo_estado"])
        c = ws.cell(row=fila, column=1, value=desglose)
        c.font = Font(size=9, italic=True, color=argb("#666666"))
        fila += 1

        for col, texto in enumerate(["Código SEP", "Fecha de creación", "Estado", "Última actualización"], start=1):
            c = ws.cell(row=fila, column=col, value=texto)
            c.font = Font(bold=True, size=9, color=argb("#404040"))
            c.fill = PatternFill("solid", fgColor=argb("#EDEDED"))
            c.border = borde
        fila += 1

        for p in grupo["proyectos"]:
            estado = ESTADOS_LEGACY.get(p.get("estado"), p.get("estado")) or "—"
            color = argb(ESTADOS_PROYECTO_COLOR_SOLIDO.get(estado, "#6E6E73"))
            valores = [
                p.get("codigo_sep") or "",
                _fmt_fecha(p.get("fecha_creacion")) or "—",
                estado,
                _fmt_fecha(p.get("fecha_estado")) or "—",
            ]
            for col, valor in enumerate(valores, start=1):
                c = ws.cell(row=fila, column=col, value=valor)
                c.border = borde
                c.font = Font(size=9, bold=(col == 3), color=color if col == 3 else argb("#000000"))
            fila += 1
        fila += 1  # separador entre concursos

    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


@app.on_event("startup")
async def startup_event():
    # Más hilos para `asyncio.to_thread` (por defecto min(32, CPUs+4), que en un contenedor chico
    # son pocos): un análisis con IA o un render de PDF ocupa un hilo por muchos segundos, y las
    # lecturas de Postgres que esperan hilo libre dejaban las páginas colgadas (nov-2026).
    global _EXECUTOR
    _EXECUTOR = ThreadPoolExecutor(max_workers=64, thread_name_prefix="app")
    asyncio.get_running_loop().set_default_executor(_EXECUTOR)
    asyncio.create_task(_monitor_event_loop())
    asyncio.create_task(_diag_arranque())
    asyncio.create_task(_diag_latido())
    from database import DATABASE_URL, db
    if DATABASE_URL:
        print("🐘 Modo: PostgreSQL (persistencia garantizada)")
        try:
            from database import _get_pg
            _get_pg()
            print("✅ Conexión PostgreSQL OK")
            (await asyncio.to_thread(db.migrar_proyectos))
            # Antes que `migrar_criterios_enfasis()`, que recorre todos los concursos y los
            # vuelve a guardar: si corriera con el blob legacy todavía sin migrar, escribiría
            # las claves nuevas y la migración posterior las pisaría con la versión vieja.
            (await asyncio.to_thread(db.migrar_concursos))
            (await asyncio.to_thread(db.sincronizar_listado_proyectos))
        except Exception as e:
            print(f"❌ Error PostgreSQL: {e}")
    else:
        print(f"📁 Modo: JSON local (DATA_DIR = {os.getenv('DATA_DIR', 'data')})")

    try:
        (await asyncio.to_thread(db.migrar_textos_documentos))
    except Exception as e:
        print(f"❌ Error migrando textos de documentos: {e}")

    try:
        (await asyncio.to_thread(db.migrar_criterios_enfasis))
    except Exception as e:
        print(f"❌ Error migrando criterios de énfasis: {e}")

    if not (await asyncio.to_thread(db.get_user, "admin")):
        (await asyncio.to_thread(db.create_user, "admin", "admin123", "Administrador CNR", "admin"))
        print("✅ Usuario admin creado: admin / admin123")
    else:
        print("✅ Usuario admin existe — datos persistidos correctamente")

    try:
        _limpiar_analisis_huerfanos()
    except Exception as e:
        print(f"❌ Error limpiando análisis huérfanos: {e}")


def _limpiar_analisis_huerfanos():
    """Análisis de ítems que quedaron marcados "analizando" de un proceso ANTERIOR (Railway
    redespliega seguido en este proyecto) — la tarea asyncio que lo iba a terminar murió junto
    con ese proceso, así que el ítem quedaría "analizando" para siempre sin esta limpieza. Correr
    al arrancar es seguro y suficiente: cualquier entrada de `items_en_progreso` que exista en
    este momento es, por definición, huérfana (ningún proceso vivo la está trabajando todavía —
    recién estamos arrancando)."""
    ligeros = db.get_proyectos_ligero(["id", "items_en_progreso", "revision_lote"])
    afectados = [p for p in ligeros
                 if p.get("items_en_progreso") or (p.get("revision_lote") or {}).get("activo")]
    if not afectados:
        return
    for p_ligero in afectados:
        proyecto = db.get_proyecto(p_ligero["id"])
        if not proyecto:
            continue
        proyecto.setdefault("items_error", {})
        for item_key in list((proyecto.get("items_en_progreso") or {}).keys()):
            proyecto["items_error"][item_key] = {
                "mensaje": "El análisis se interrumpió (reinicio del servidor) — puedes volver a intentarlo.",
                "fecha": _ahora().isoformat(),
            }
        proyecto["items_en_progreso"] = {}
        # Una revisión en tanda del proceso anterior tampoco puede continuar: la tarea que la
        # encadenaba murió con ese proceso. Se cierra para que el botón vuelva a estar disponible
        # (los ítems que alcanzó a terminar quedan revisados; los que faltan se relanzan con otro
        # clic, que los tomará como pendientes por no estar en `items_revisados`).
        if (proyecto.get("revision_lote") or {}).get("activo"):
            proyecto["revision_lote"]["activo"] = False
            proyecto["revision_lote"]["actual"] = None
            proyecto["revision_lote"]["interrumpido"] = True
        db.save_proyecto(proyecto)
    print(f"🧹 Limpiados {len(afectados)} proyecto(s) con análisis huérfanos tras el reinicio")


# ─── Helpers ──────────────────────────────────────────────────────────────────

def get_current_user(request: Request) -> Optional[dict]:
    token = request.cookies.get("session")
    if not token:
        return None
    return verify_token(token)


# ─── Rutas de autenticación ───────────────────────────────────────────────────

@app.get("/login", response_class=HTMLResponse)
async def login_page(request: Request):
    return templates.TemplateResponse("login.html", {"request": request})


# Intentos fallidos de login por (IP, usuario) — en memoria del proceso, se reinicia en cada
# deploy (suficiente para frenar fuerza bruta; no es un registro de auditoría).
_LOGIN_FALLIDOS: dict = {}
_LOGIN_MAX_FALLIDOS = 8
_LOGIN_VENTANA_S = 15 * 60


def _ip_cliente(request: Request) -> str:
    # Detrás del proxy de Railway request.client es siempre el proxy.
    reenviada = request.headers.get("x-forwarded-for", "")
    return reenviada.split(",")[0].strip() or (request.client.host if request.client else "")


def _set_cookie_sesion(request: Request, response, token: str):
    https = (request.headers.get("x-forwarded-proto", request.url.scheme) == "https")
    response.set_cookie("session", token, httponly=True, max_age=28800,  # 8 horas
                        samesite="lax", secure=https)


@app.post("/login")
async def login(request: Request, username: str = Form(...), password: str = Form(...)):
    clave_intentos = (_ip_cliente(request), username.strip().lower())
    ahora = time.monotonic()
    recientes = [t for t in _LOGIN_FALLIDOS.get(clave_intentos, []) if ahora - t < _LOGIN_VENTANA_S]
    if len(recientes) >= _LOGIN_MAX_FALLIDOS:
        return templates.TemplateResponse("login.html", {
            "request": request,
            "error": "Demasiados intentos fallidos. Espera 15 minutos e inténtalo de nuevo."
        }, status_code=429)

    user = (await asyncio.to_thread(db.get_user, username))
    # bcrypt es deliberadamente lento (~100-300ms) — sin to_thread bloquea el event loop
    # entero (toda la app) durante ese rato en cada login.
    if not user or not await asyncio.to_thread(verify_password, password, user["password_hash"]):
        recientes.append(ahora)
        _LOGIN_FALLIDOS[clave_intentos] = recientes
        return templates.TemplateResponse("login.html", {
            "request": request,
            "error": "Usuario o contraseña incorrectos"
        })
    _LOGIN_FALLIDOS.pop(clave_intentos, None)
    token = create_token({"username": username, "nombre": user["nombre"], "rol": user["rol"]})
    # La contraseña inicial del admin está escrita en este código (repositorio público):
    # mientras siga siendo esa, se manda directo a cambiarla.
    destino = "/mi-cuenta?aviso=clave_inicial" if password == "admin123" else "/"
    response = RedirectResponse(url=destino, status_code=302)
    _set_cookie_sesion(request, response, token)
    return response


@app.get("/sw.js")
async def service_worker():
    """El service worker se sirve desde la RAÍZ (no desde /static/) para que su alcance cubra toda la app: desde
    /static/sw.js solo alcanzaba /static/ y no podía interceptar las cargas de página (nov-2026). Sin caché
    para que una versión nueva se active de inmediato."""
    return FileResponse(BASE_DIR / "static" / "sw.js", media_type="text/javascript",
                        headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"})


@app.get("/ping")
async def ping():
    """Latido de conexión (nov-2026): el navegador lo llama cada ~25 s mientras la app está visible, para
    mantener abierta la conexión HTTP/2 y evitar volver a resolver el nombre (DNS) en cada clic.
    Sin autenticación, sin base de datos, sin caché."""
    return PlainTextResponse("ok", headers={"Cache-Control": "no-store"})


@app.get("/logout")
async def logout():
    response = RedirectResponse(url="/login", status_code=302)
    response.delete_cookie("session")
    return response


# ─── Dashboard principal ──────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    # Listado liviano: dashboard.html solo necesita estos campos — evita traer el texto
    # extraído de todos los documentos de todos los proyectos en cada carga del dashboard.
    # "resumen" se pide completo (es chico, ~25 campos cortos) solo para sacar el consultor.
    proyectos = (await asyncio.to_thread(db.get_proyectos_ligero, ["id", "codigo_sep", "nombre", "postulante", "estado", "fecha_creacion", "fecha_estado",
         "revisor", "resumen", "costo_api", "tipo"], username=user["username"]))
    # Las Modificaciones de Proyecto (oct-2026) viven en la misma colección pero con su propio
    # listado — ver /modificaciones. Nunca deben aparecer mezcladas acá.
    proyectos = [p for p in proyectos if p.get("tipo") != "modificacion"]
    for p in proyectos:
        p["consultor"] = ((p.get("resumen") or {}).get("consultor") or "").strip()
        p["costo_usd"] = (p.get("costo_api") or {}).get("total_usd")
    return templates.TemplateResponse("dashboard.html", {
        "request": request,
        "user": user,
        "proyectos": proyectos,
        # Un desplegable por concurso (numeración propia) + conteo total por estado.
        "concursos": _agrupar_dashboard_por_concurso(proyectos),
        "conteo_total": _conteo_estados(proyectos),
        # Agrupado por concurso/estado para el modal "Resumen de proyectos" — cálculo en
        # memoria sobre la misma lista de arriba, sin consultas extra a la BD.
        "resumen_por_concurso": _agrupar_proyectos_por_concurso(proyectos)
    })


@app.get("/resumen-proyectos.xlsx")
async def resumen_proyectos_excel(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyectos = (await asyncio.to_thread(db.get_proyectos_ligero, ["id", "codigo_sep", "estado", "fecha_creacion", "fecha_estado", "revisor", "tipo"], username=user["username"]))
    proyectos = [p for p in proyectos if p.get("tipo") != "modificacion"]
    contenido = _generar_excel_resumen_proyectos(_agrupar_proyectos_por_concurso(proyectos))
    nombre_archivo = f"resumen_proyectos_{_ahora().strftime('%Y%m%d')}.xlsx"
    return Response(
        content=contenido,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": _content_disposition("attachment", nombre_archivo)})


@app.get("/resumen-modificaciones.xlsx")
async def resumen_modificaciones_excel(request: Request):
    """Mismo resumen que /resumen-proyectos.xlsx pero para Modificaciones (nov-2026, mismo
    criterio de agrupamiento por concurso que el Inicio de Revisión)."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mods = (await asyncio.to_thread(db.get_proyectos_ligero, ["id", "codigo_sep", "estado", "fecha_creacion", "fecha_estado", "revisor", "tipo"], username=user["username"]))
    mods = [m for m in mods if m.get("tipo") == "modificacion"]
    contenido = _generar_excel_resumen_proyectos(
        _agrupar_proyectos_por_concurso(mods), titulo="Resumen de modificaciones — Revisor CNR")
    nombre_archivo = f"resumen_modificaciones_{_ahora().strftime('%Y%m%d')}.xlsx"
    return Response(
        content=contenido,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={"Content-Disposition": _content_disposition("attachment", nombre_archivo)})


# ─── Proyectos ────────────────────────────────────────────────────────────────

@app.get("/proyecto/nuevo", response_class=HTMLResponse)
async def nuevo_proyecto_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse("nuevo_proyecto.html", {"request": request, "user": user})


@app.post("/proyecto/nuevo")
async def crear_proyecto(
    request: Request,
    codigo_sep: str = Form(...),
    nombre_proyecto: str = Form(...),
    postulante: str = Form(...)
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    proyecto_id = str(uuid.uuid4())[:8]
    proyecto = {
        "id": proyecto_id,
        "codigo_sep": codigo_sep,
        "nombre": nombre_proyecto,
        "postulante": postulante,
        "tipo_revision": "tecnica",   # única modalidad — la app solo hace revisión técnica
        "revisor": user["username"],
        "revisor_nombre": user["nombre"],
        "estado": "En revisión",
        "fecha_creacion": _ahora().isoformat(),
        "documentos": [],
        "observaciones": []
    }
    (await asyncio.to_thread(db.save_proyecto, proyecto))

    # Crear carpeta para documentos del proyecto
    (UPLOAD_DIR / proyecto_id).mkdir(exist_ok=True)

    return RedirectResponse(url=f"/proyecto/{proyecto_id}", status_code=302)


async def _render_proyecto(request: Request, proyecto_id: str, pagina: str):
    """Renderiza una de las páginas del proyecto (resumen/documentos/items).
    Todas comparten el mismo encabezado y barra de navegación; `pagina` decide qué se muestra."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    # En `to_thread`: psycopg2 es SINCRÓNICO, y esta es la ruta más caliente de la app (Resumen,
    # Documentos e Ítems pasan por acá). Llamarlo directo desde este `async def` bloqueaba el
    # event loop —o sea, congelaba TODAS las páginas para TODOS los usuarios— mientras duraba la
    # consulta y la deserialización del JSON. Mismo patrón de bug ya corregido para la API de
    # Anthropic, PyMuPDF, bcrypt y `_restaurar_archivos_necesarios`; este punto se había quedado
    # afuera pese a ser el que más veces se ejecuta.
    proyecto = await asyncio.to_thread(db.get_proyecto, proyecto_id)
    if not proyecto:
        raise HTTPException(status_code=404, detail="Proyecto no encontrado")
    concurso_id = _extraer_concurso_id(proyecto.get("codigo_sep", ""))
    # Resumen LIVIANO del concurso (existe / tiene bases / documentos obligatorios), no el
    # concurso completo: esta página solo necesita esos tres datos, y el concurso arrastra el
    # texto íntegro de las bases y su historial de feedback. Ver `db.resumen_concurso`.
    concurso = await asyncio.to_thread(db.resumen_concurso, concurso_id)
    # Ordenar documentos por número de anexo SEP
    proyecto["documentos"] = sorted(
        proyecto.get("documentos", []),
        key=lambda d: TIPO_DOC_ORDEN.get(d.get("tipo_doc", "otro"), 50)
    )
    # Documentos obligatorios de admisibilidad (según las bases) que faltan en este proyecto.
    # Solo advierte si el revisor ya confirmó la lista en /admin/concursos/{id} — una extracción
    # de la IA sin revisar nunca dispara esta advertencia (ver documentos_obligatorios_revisado).
    # `obligatorios_excepciones` (por proyecto, NO por concurso) cubre el caso puntual de un
    # documento que las bases exigen en general pero que no aplica a ESTE proyecto en particular
    # (ej. Prueba de bombeo cuando la fuente es superficial/canal o acumulación de aguas lluvias
    # tipo SCALL/tranque — no corresponde exigirla si no hay pozo/bomba) — desactivarlo en el
    # concurso afectaría a TODOS sus proyectos, la mayoría de los cuales sí la necesitan.
    faltan_obligatorios = []
    obligatorios_exceptuados = []
    if concurso["documentos_obligatorios_revisado"] and concurso["documentos_obligatorios"]:
        tipos_presentes = {d.get("tipo_doc") for d in proyecto["documentos"]}
        excepciones = proyecto.get("obligatorios_excepciones", {})
        for k in concurso["documentos_obligatorios"]:
            if k in tipos_presentes:
                continue
            if k in excepciones:
                obligatorios_exceptuados.append({"key": k, "label": TIPO_DOC_LABELS.get(k, k),
                                                 **excepciones[k]})
            else:
                faltan_obligatorios.append({"key": k, "label": TIPO_DOC_LABELS.get(k, k)})
    # Estado del archivo físico (se pierde tras cada re-despliegue de Railway) — ver
    # `_marcar_archivo_presente()`.
    await _marcar_archivo_presente(proyecto_id, proyecto["documentos"])
    n_faltan_resubir = len([d for d in proyecto["documentos"]
                            if d["necesita_archivo"] and not d["archivo_presente"]])
    # Construir info de ítems SEP: cuántos documentos tiene disponible cada ítem y si ya se revisó
    items_revisados = proyecto.get("items_revisados", {})
    items_en_progreso = proyecto.get("items_en_progreso", {})
    items_error = proyecto.get("items_error", {})
    item_chats = proyecto.get("item_chats", {})
    items_info = []
    for item_key in ITEMS_ORDEN:
        item = ITEMS_SEP[item_key]
        if item_key == "coherencia":
            # Usa TODOS los documentos con texto, igual que el eje homónimo (sin visión).
            n_docs = len([d for d in proyecto["documentos"]
                          if _doc_disponible_analisis(d, permite_vision=False)])
        else:
            tipos = set(item["tipo_docs"])
            n_docs = len([d for d in proyecto["documentos"]
                          if d.get("tipo_doc") in tipos and _doc_disponible_analisis(d)])
        items_info.append({
            "key": item_key,
            "nombre": item["nombre"],
            "n_docs": n_docs,
            "revisado": items_revisados.get(item_key),
            "chat": item_chats.get(item_key, []),
            # Análisis en segundo plano (ver revisar_item()/estado_item()) — la tarjeta del ítem
            # muestra "Analizando…" (con polling) o el error guardado en vez del botón normal.
            "en_progreso": item_key in items_en_progreso,
            "error_analisis": items_error.get(item_key),
        })

    # Agrupar observaciones bajo un solo título por ítem, en su orden lógico.
    orden_item = {ITEMS_SEP[k]["nombre"]: i for i, k in enumerate(ITEMS_ORDEN)}

    def _agrupar(observaciones, campo_nombre, campo_key, orden):
        grupos = {}
        for o in observaciones:
            nombre = o.get(campo_nombre) or "Otras observaciones"
            grupos.setdefault(nombre, {"key": o.get(campo_key, ""), "obs": []})
            grupos[nombre]["obs"].append(o)
        return [{"nombre": n, "key": g["key"], "obs": g["obs"]}
                for n, g in sorted(grupos.items(), key=lambda kv: orden.get(kv[0], 999))]

    todas_obs    = proyecto.get("observaciones", [])
    # Observaciones del método por ÍTEMS SEP (único método vigente; las tageadas con "eje" son
    # historial de proyectos revisados antes de eliminar el método por Ejes — la ficha las
    # sigue mostrando, agrupadas por su propio eje_nombre, aunque ya no se puedan generar más).
    obs_item     = [o for o in todas_obs if o.get("item")]
    prin_item    = [o for o in obs_item if o.get("severidad") != "informativa"]
    notas_item   = [o for o in obs_item if o.get("severidad") == "informativa"]

    def _contadores(principales):
        return {
            "n": len(principales),
            "pend": len([o for o in principales if o.get("estado") == "pendiente"]),
            "aprob": len([o for o in principales if o.get("estado") == "aprobada"]),
            "desc": len([o for o in principales
                         if o.get("estado") not in ("pendiente", "aprobada")]),
        }

    # Grupo revisado más recientemente (por fecha), para abrirlo desplegado por defecto y
    # dejar los demás contraídos — así la lista no obliga a bajar tanto en cada revisión nueva.
    def _mas_reciente(revisados: dict) -> str:
        if not revisados:
            return ""
        return max(revisados.items(), key=lambda kv: kv[1].get("fecha", ""))[0]

    item_reciente = _mas_reciente(items_revisados)

    # Ítems revisados SIN observaciones ni notas: cumplen con la normativa — mostrar un
    # mensaje positivo en vez de dejar la sección vacía y ambigua.
    items_cumplen = [{"key": k, "nombre": ITEMS_SEP[k]["nombre"]}
                     for k in ITEMS_ORDEN
                     if items_revisados.get(k) and items_revisados[k].get("n_obs", 0) == 0
                     and items_revisados[k].get("n_notas", 0) == 0]

    # Resumen del proyecto (formulario): valores guardados + auto-relleno de campos vacíos
    # desde los datos que el proyecto ya tiene (código, postulante, nombre).
    resumen = dict(proyecto.get("resumen", {}))
    for sec in RESUMEN_SECCIONES:
        for campo in sec["campos"]:
            k = campo["key"]
            if not resumen.get(k) and campo.get("auto"):
                resumen[k] = proyecto.get(campo["auto"], "") or ""

    return templates.TemplateResponse("proyecto.html", {
        "request": request,
        "user": user,
        "proyecto": proyecto,
        "concurso": concurso,
        "concurso_id": concurso_id,
        "items_info": items_info,
        # Revisión en tanda: `lote` solo si está corriendo ahora; `lote_pendientes` es cuántos
        # ítems tomaría el botón si se apretara (con documentos y todavía sin revisar) — sirve
        # para decidir si mostrarlo y para avisar el N° antes de gastar.
        "lote": (proyecto.get("revision_lote") or {}) if (proyecto.get("revision_lote") or {}).get("activo") else None,
        "lote_pendientes": len([k for k in _items_con_documentos(proyecto)
                                if k not in items_revisados and k not in items_en_progreso]),
        "n_faltan_resubir": n_faltan_resubir,
        "faltan_obligatorios": faltan_obligatorios,
        "obligatorios_exceptuados": obligatorios_exceptuados,
        # Método por ítems SEP
        "grupos_obs_item": _agrupar(prin_item, "item_nombre", "item", orden_item),
        "grupos_notas_item": _agrupar(notas_item, "item_nombre", "item", orden_item),
        "cont_item": _contadores(prin_item),
        "item_reciente": item_reciente,
        "items_cumplen": items_cumplen,
        # Evaluación del Consultor (cierre de la revisión por ítems, ver rutas /evaluacion*)
        "evaluacion_campos": EVALUACION_CONSULTOR_CAMPOS,
        "evaluacion": {k: proyecto.get("evaluacion_consultor", {}).get(k, "")
                       for k in EVALUACION_CONSULTOR_KEYS},
        # Resumen del proyecto (formulario)
        "resumen_secciones": RESUMEN_SECCIONES,
        "resumen": resumen,
        "mapa_url": _mapa_url_resumen(resumen, proyecto.get("codigo_sep", "")),
        # Página activa (resumen / documentos / items)
        "pagina": pagina,
        "url_precios_cnr": URL_PRECIOS_CNR,
        "url_ideminagri": URL_IDEMINAGRI,
        "url_cargas_viento_nieve_sismo": URL_CARGAS_VIENTO_NIEVE_SISMO,
        # Selector de estado del encabezado — (nombre, color sólido para el botón/opciones)
        "estados_proyecto_opciones": [(e, ESTADOS_PROYECTO_COLOR_SOLIDO[e]) for e in ESTADOS_PROYECTO],
        "costo_api": _costo_para_vista(proyecto),
    })


@app.get("/proyecto/{proyecto_id}", response_class=HTMLResponse)
async def ver_proyecto(request: Request, proyecto_id: str):
    # Al abrir un proyecto se entra al Resumen
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/resumen")


@app.get("/proyecto/{proyecto_id}/resumen", response_class=HTMLResponse)
async def pagina_resumen(request: Request, proyecto_id: str):
    return await _render_proyecto(request, proyecto_id, "resumen")


@app.get("/proyecto/{proyecto_id}/documentos", response_class=HTMLResponse)
async def pagina_documentos(request: Request, proyecto_id: str):
    return await _render_proyecto(request, proyecto_id, "documentos")


@app.get("/proyecto/{proyecto_id}/items", response_class=HTMLResponse)
async def pagina_items(request: Request, proyecto_id: str):
    return await _render_proyecto(request, proyecto_id, "items")


# ─── Cambiar estado del proyecto ─────────────────────────────────────────────

@app.post("/proyecto/{proyecto_id}/estado")
async def cambiar_estado_proyecto(
    request: Request,
    proyecto_id: str,
    estado: str = Form(...)
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    if estado in ESTADOS_PROYECTO:
        proyecto["estado"] = estado
        proyecto["fecha_estado"] = _ahora().isoformat()
        proyecto["estado_por"] = user["nombre"]
        (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=_volver_a(request, proyecto_id), status_code=302)


# ─── Excepciones a documentos obligatorios (por proyecto, no por concurso) ────────────────────

@app.post("/proyecto/{proyecto_id}/obligatorio/no-aplica")
async def marcar_obligatorio_no_aplica(
    request: Request, proyecto_id: str,
    tipo_doc: str = Form(...), motivo: str = Form(...)
):
    """Marca un documento obligatorio (según las bases del concurso) como NO aplicable a ESTE
    proyecto en particular — ej. Prueba de bombeo cuando la fuente es superficial/canal o
    acumulación de aguas lluvias (SCALL/tranque), caso en que no corresponde exigirla. A
    diferencia de desmarcarlo en /admin/concursos/{id} (que afectaría a TODOS los proyectos del
    concurso), esta excepción es puntual y queda registrada con motivo/autor/fecha para
    auditoría — no desaparece en silencio."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    motivo = motivo.strip()
    if not motivo:
        raise HTTPException(status_code=400, detail="Debe indicar un motivo")
    proyecto.setdefault("obligatorios_excepciones", {})[tipo_doc] = {
        "motivo": motivo, "por": user["nombre"], "fecha": _ahora().isoformat(),
    }
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=_volver_a(request, proyecto_id), status_code=302)


@app.post("/proyecto/{proyecto_id}/obligatorio/no-aplica/quitar")
async def quitar_obligatorio_no_aplica(request: Request, proyecto_id: str, tipo_doc: str = Form(...)):
    """Revierte una excepción — el documento vuelve a advertirse como faltante si sigue sin
    estar en el expediente."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    proyecto.setdefault("obligatorios_excepciones", {}).pop(tipo_doc, None)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=_volver_a(request, proyecto_id), status_code=302)


# ─── Documentos ───────────────────────────────────────────────────────────────

@app.post("/proyecto/{proyecto_id}/subir")
async def subir_documento(
    request: Request,
    proyecto_id: str,
    archivo: UploadFile = File(...),
    tipo_doc: str = Form(...)
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    # Guardar archivo
    ext = Path(archivo.filename).suffix.lower()
    doc_id = str(uuid.uuid4())[:8]
    filename = f"{doc_id}{ext}"
    filepath = UPLOAD_DIR / proyecto_id / filename
    filepath.parent.mkdir(parents=True, exist_ok=True)

    content = await archivo.read()
    with open(filepath, "wb") as f:
        f.write(content)
    await asyncio.to_thread(db.guardar_archivo, proyecto_id, doc_id, filename, content)

    # Extraer texto (en un thread aparte — PyMuPDF/openpyxl bloquean y un PDF grande
    # congelaría el resto de la app mientras se procesa)
    texto = await asyncio.to_thread(extract_text, str(filepath), ext)
    texto_guardado = truncar_texto_guardado(texto)

    doc = {
        "id": doc_id,
        "nombre_original": archivo.filename,
        "filename": filename,
        "tipo_doc": tipo_doc,
        "tipo_doc_label": TIPO_DOC_LABELS.get(tipo_doc, tipo_doc),
        "fecha_subida": _ahora().isoformat(),
        "texto_len": _texto_len(texto_guardado),
        "analizado": False
    }

    proyecto["documentos"].append(doc)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    await asyncio.to_thread(db.set_texto_documento, proyecto_id, doc_id, texto_guardado)

    return RedirectResponse(url=f"/proyecto/{proyecto_id}/documentos", status_code=302)


# ─── Revisión por eje temático ────────────────────────────────────────────────

@app.post("/proyecto/{proyecto_id}/revisar-item/{item_key}")
async def revisar_item(request: Request, proyecto_id: str, item_key: str):
    """Lanza el análisis del ítem en SEGUNDO PLANO y responde de inmediato — el navegador nunca
    vuelve a sostener una conexión HTTP larga esperando a la IA (ver `_analizar_item_fondo` y
    CLAUDE.md: esa espera era la causa de las pantallas en blanco con Presupuesto/Planos, cuando
    el proxy externo cortaba la conexión aunque el análisis terminara bien en el servidor). La
    página de Ítems SEP hace *polling* a `GET .../item/{item_key}/estado` hasta que termina."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    if item_key not in ITEMS_SEP:
        raise HTTPException(status_code=404, detail="Ítem no válido")

    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    # Ya está analizando este ítem (doble clic, u otra pestaña) — no relanzar, la tarea en curso
    # sigue su curso sola.
    if item_key in proyecto.get("items_en_progreso", {}):
        return RedirectResponse(url=f"/proyecto/{proyecto_id}/items#item-{item_key}", status_code=302)

    proyecto.setdefault("items_en_progreso", {})[item_key] = {"inicio": _ahora().isoformat()}
    proyecto.setdefault("items_error", {}).pop(item_key, None)
    (await asyncio.to_thread(db.save_proyecto, proyecto))

    tarea = asyncio.create_task(_analizar_item_fondo(proyecto_id, item_key))
    _tareas_fondo.add(tarea)
    tarea.add_done_callback(_tareas_fondo.discard)

    return RedirectResponse(url=f"/proyecto/{proyecto_id}/items#item-{item_key}", status_code=302)


def _finalizar_analisis_fondo(proyecto_id: str, item_key: str, mensaje_error: str,
                              sin_docs: bool = False, proyecto_ya_cargado: dict = None):
    """Cierra un análisis en segundo plano que terminó en error (o "sin documentos", tratado
    igual — ver `estado_item()`): saca el ítem de `items_en_progreso` y deja el motivo en
    `items_error` para que el próximo *poll* del navegador lo muestre."""
    proyecto = proyecto_ya_cargado or db.get_proyecto(proyecto_id)
    if not proyecto:
        return
    proyecto.setdefault("items_en_progreso", {}).pop(item_key, None)
    proyecto.setdefault("items_error", {})[item_key] = {
        "mensaje": mensaje_error, "fecha": _ahora().isoformat(), "sin_docs": sin_docs,
    }
    db.save_proyecto(proyecto)


async def _kwargs_analisis_item(proyecto_id: str, proyecto: dict, item_key: str) -> dict:
    """Argumentos de `analizar_item()` para un ítem SEP. Lo usan la revisión real
    (`_analizar_item_fondo`) y la prueba de modelos Sonnet, para que ambas reciban exactamente
    lo mismo. Restaura además los archivos al disco (necesarios para las imágenes)."""
    concurso_id = _extraer_concurso_id(proyecto.get("codigo_sep", ""))
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
    bases_texto       = concurso.get("bases_texto", "") if concurso else ""
    feedback_concurso = concurso.get("feedback", [])   if concurso else []
    criterios = (concurso.get("criterios_aprendidos", {}).get("item_" + item_key, "")
                 if concurso else "")
    if criterios:   # ya destilados: del historial crudo solo lo decidido después
        corte = concurso.get("criterios_fecha", "")
        feedback_concurso = [f for f in feedback_concurso if (f.get("fecha") or "") > corte]
    enfasis = await asyncio.to_thread(_criterios_enfasis_combinados, item_key, concurso)
    ckey, _ = _consultor_de_proyecto(proyecto)
    consultor = (await asyncio.to_thread(db.get_consultor, ckey)) if ckey else None

    verif_calc = proyecto.get("verificacion_calculos", {})

    # Si el Chequeo de Cálculos YA tiene datos guardados para este grupo, se reusan tal cual
    # en vez de volver a extraerlos con Haiku — SIN exigir que estén marcados "validado"
    # (ago-2026, corrección del usuario sobre cómo usa realmente la app; ver
    # "Reuso de la extracción del Chequeo de Cálculos" en CLAUDE.md). El tilde "Ya revisé
    # estos datos" sigue existiendo y mostrándose con fecha/autor, pero ya no decide esto.
    def _datos_guardados(valor):
        return valor if _tiene_datos(valor) else None

    n_sistemas = _n_sistemas_proyecto(verif_calc)
    verif_hid_norm = _normalizar_verif_multisistema(verif_calc.get("hidraulico"), n_sistemas, "tramos")
    datos_verificacion_hidraulica = (
        _datos_guardados({"sistemas": verif_hid_norm["sistemas"]})
        if item_key == "diseno_hidraulico" else None
    )
    verif_agro_norm = _normalizar_verif_multisistema(verif_calc.get("agronomico"), n_sistemas)
    datos_verificacion_agronomica = (
        _datos_guardados({"sistemas": verif_agro_norm["sistemas"]})
        if item_key == "diseno_hidraulico" else None
    )
    datos_verificacion_fv = (
        _datos_guardados(verif_calc.get("energetico"))
        if item_key == "diseno_fotovoltaico" else None
    )

    tabla_precios = None
    if item_key in ("presupuesto", "presupuesto_electrico"):
        precios_data = (await asyncio.to_thread(db.get_precios))
        tabla_precios = precios_data.get("items") if precios_data else None

    # Versión inicial del cuadro resumen del presupuesto general (para comparar más adelante
    # contra la última versión que entregue el consultor en subsanación) — se extrae solo la
    # PRIMERA vez que se analiza el ítem Presupuesto de este proyecto, nunca de nuevo al
    # reanalizar (evitaría reemplazar la versión inicial real por un reanálisis posterior).
    necesita_presupuesto_general = (
        item_key == "presupuesto"
        and not (proyecto.get("presupuesto_general") or {}).get("versiones")
    )

    # Lo ya observado en los OTROS ítems, para que este no lo repita (ver `_analizar_grupo`).
    # Antes solo se le pasaba a Coherencia Global; desde ago-2026 lo recibe todo ítem, porque
    # la repetición también se daba entre ítems normales (ej. el espesor no declarado de un
    # material observado en Especificaciones Técnicas y otra vez en Presupuesto). Se excluyen
    # las descartadas: si el revisor ya las descartó, no deben condicionar nada.
    observaciones_previas = [
        {"item_nombre": o.get("item_nombre", ""), "texto": o.get("texto", "")}
        for o in proyecto.get("observaciones", [])
        if o.get("item") and o.get("item") != item_key and o.get("estado") != "descartada"
    ]

    observaciones_pendientes_otros = [
        {"id": o.get("id"), "item_nombre": o.get("item_nombre", ""), "texto": o.get("texto", "")}
        for o in proyecto.get("observaciones", [])
        if o.get("item") and o.get("item") != item_key and o.get("estado") == "pendiente"
    ]

    # En `to_thread` (no directo): esta función es SINCRÓNICA y puede hacer varias lecturas
    # de `bytea` de varios MB desde Postgres MÁS la escritura de esos PDF al disco. Llamada
    # directo desde este `async def` bloqueaba el event loop entero mientras tanto — es decir,
    # congelaba TODAS las páginas para TODOS los usuarios, no solo este análisis. Mismo patrón
    # de bug ya corregido antes para las llamadas a la API de Anthropic, PyMuPDF y bcrypt
    # (ver "Auditoría de rendimiento" en CLAUDE.md); este punto se había quedado afuera.
    # Se nota sobre todo tras un redeploy de Railway (frecuentes en este proyecto), que es
    # justo cuando esta restauración tiene trabajo real que hacer.
    await asyncio.to_thread(_restaurar_archivos_necesarios, proyecto_id,
                            proyecto.get("documentos", []))
    documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))
    return {
        "item_key": item_key,
        "documentos": documentos_con_texto,
        "bases_texto": bases_texto,
        "concurso_id": concurso_id,
        "feedback_concurso": feedback_concurso,
        "criterios_aprendidos": criterios,
        "criterios_enfasis": enfasis,
        "chequeo_agro": {"sistemas": verif_agro_norm["sistemas"]},
        "consultor": consultor,
        "resumen": proyecto.get("resumen", {}),
        "datos_verificacion_hidraulica": datos_verificacion_hidraulica,
        "datos_verificacion_agronomica": datos_verificacion_agronomica,
        "n_sistemas": n_sistemas,
        "datos_verificacion_fv": datos_verificacion_fv,
        "tabla_precios": tabla_precios,
        "observaciones_previas": observaciones_previas,
        "observaciones_pendientes_otros": observaciones_pendientes_otros,
        "tipo_revision": proyecto.get("tipo_revision", "tecnica"),
        "ruta_uploads": str(UPLOAD_DIR / proyecto_id),
        "programa": proyecto.get("programa", "pequena_agricultura"),
        "necesita_presupuesto_general": necesita_presupuesto_general,
    }


async def _analizar_item_fondo(proyecto_id: str, item_key: str):
    """Cuerpo real del análisis de un ítem SEP — antes vivía dentro de `revisar_item()` y el
    navegador esperaba esta misma corrutina completa; ahora corre desatada como tarea asyncio
    (ver `revisar_item()`), así que nunca hay una conexión HTTP larga que un proxy externo pueda
    cortar. La lógica de negocio (qué se le pasa a `analizar_item()`, cómo se guardan las
    observaciones, la invalidación cruzada) es EXACTAMENTE la misma de siempre — no cambia el
    análisis, solo cuándo/cómo le llega el resultado al navegador."""
    acc_costo = iniciar_costo()
    try:
        proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
        if not proyecto:
            return

        resultado = await analizar_item(**await _kwargs_analisis_item(proyecto_id, proyecto, item_key))
    except Exception as e:
        import traceback
        print(f"❌ ERROR en _analizar_item_fondo {item_key}: {e}")
        print(traceback.format_exc())
        await asyncio.to_thread(_finalizar_analisis_fondo, proyecto_id, item_key, f"Error al revisar ítem: {str(e)}")
        return

    # Se relee el proyecto FRESCO justo antes de guardar — el análisis puede tardar minutos, y en
    # ese tiempo el revisor pudo haber hecho otros cambios (aprobar una observación, editar el
    # Resumen, etc.) desde otra pestaña. Aplicar el resultado sobre la copia más reciente posible
    # acota esa ventana — mismo riesgo que ya existía en el flujo síncrono de siempre mientras
    # esperaba a la IA (la app no usa transacciones, ver database.py), no uno nuevo de este cambio.
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        return

    if resultado.get("sin_documentos"):
        await asyncio.to_thread(
            _finalizar_analisis_fondo, proyecto_id, item_key,
            "Ese ítem no tiene documentos con texto disponibles en este expediente. Sube o clasifica los documentos correspondientes.",
            sin_docs=True, proyecto_ya_cargado=proyecto)
        return

    # Versión 0 del presupuesto general: guardarla recién acá (proyecto fresco), y solo si sigue
    # sin existir — si otra pestaña ya la guardó mientras este análisis corría, no se pisa.
    datos_pg = resultado.get("presupuesto_general")
    if datos_pg and datos_pg.get("items") and \
       not (proyecto.get("presupuesto_general") or {}).get("versiones"):
        proyecto.setdefault("presupuesto_general", {})["versiones"] = [{
            "fecha": _ahora().isoformat(), "origen": "revision_item",
            "items": datos_pg["items"], "total": datos_pg.get("total"),
            "moneda": datos_pg.get("moneda"), "detallado": bool(datos_pg.get("detallado")),
        }]

    # Reemplazar observaciones previas de este ítem — las AGREGADAS A MANO por el revisor
    # (obs["manual"]) se conservan: no son un resultado del análisis, así que re-analizar no
    # debe borrarlas.
    proyecto["observaciones"] = [
        o for o in proyecto.get("observaciones", [])
        if o.get("item") != item_key or o.get("manual")
    ]

    nombre_item  = ITEMS_SEP[item_key]["nombre"]
    docs_incluidos = resultado.get("docs_incluidos", [])
    resumen_docs = ", ".join(d["label"] for d in docs_incluidos)
    for obs in resultado.get("observaciones", []):
        obs["id"] = str(uuid.uuid4())[:8]
        obs["item"] = item_key
        obs["item_nombre"] = nombre_item
        obs["doc_id"] = ""
        obs["doc_nombre"] = f"Ítem SEP: {nombre_item} ({resumen_docs})"
        obs["fecha"] = _ahora().isoformat()
        obs["estado"] = _estado_inicial_obs(obs)
        proyecto["observaciones"].append(obs)

    # Registrar qué ítems se han revisado
    obs_generadas = [o for o in resultado.get("observaciones", []) if not o.get("criterio_aplicado")]
    n_notas = len([o for o in obs_generadas if o.get("severidad") == "informativa"])
    n_obs   = len(obs_generadas) - n_notas

    # Invalidación cruzada: auto-descartar observaciones PENDIENTES de OTROS ítems que el
    # contenido de este ítem resolvió (ver analyzer.revisar_invalidacion_cruzada). Solo toca
    # "pendiente" — si el revisor ya la aprobó o ya la había descartado, no se toca. Se guarda la
    # justificación que dio la IA (cita textual del contenido que la resolvió) junto con el
    # descarte, para que el revisor pueda juzgar de un vistazo si el criterio fue razonable —
    # bug real detectado (jul-2026): sin esta justificación visible, un descarte incorrecto (ej.
    # el Presupuesto marcado como si resolviera una observación de superficies del Diseño
    # hidráulico, cosa que no tiene sentido) pasaba desapercibido para el revisor.
    invalidadas = resultado.get("invalidadas") or []
    mapa_invalidadas = {i.get("id"): i.get("justificacion", "") for i in invalidadas if i.get("id")}
    n_invalidadas = 0
    if mapa_invalidadas:
        for o in proyecto["observaciones"]:
            if o.get("id") in mapa_invalidadas and o.get("estado") == "pendiente":
                justificacion = mapa_invalidadas[o["id"]]
                sufijo = f' — {justificacion}' if justificacion else ""
                o["estado"] = "descartada"
                o["texto"] = o["texto"] + f'\n\n[Auto-descartada: resuelta al revisar "{nombre_item}"{sufijo}]'
                n_invalidadas += 1

    proyecto.setdefault("items_revisados", {})
    proyecto["items_revisados"][item_key] = {
        "fecha": _ahora().isoformat(),
        "n_obs": n_obs,
        "n_notas": n_notas,
        "docs": docs_incluidos,   # [{id, nombre (archivo real), label (tipo)}] — para mostrar cuáles se usaron
        "criterios": resultado.get("criterios", ""),   # los de Aprendizaje que recibió este análisis
        "ultima_invalidadas": n_invalidadas,  # para que GET .../estado se lo pueda avisar al navegador
    }
    proyecto.setdefault("items_en_progreso", {}).pop(item_key, None)
    proyecto.setdefault("items_error", {}).pop(item_key, None)
    _registrar_costo(proyecto, "revision", acc_costo, detalle=item_key)
    (await asyncio.to_thread(db.save_proyecto, proyecto))


@app.get("/proyecto/{proyecto_id}/item/{item_key}/estado")
async def estado_item(request: Request, proyecto_id: str, item_key: str):
    """*Polling* liviano — la página de Ítems SEP pregunta cada pocos segundos si un análisis en
    segundo plano ya terminó, en vez de que el navegador sostenga una conexión larga. Nunca lee
    documentos ni llama a la IA, solo el estado guardado en el proyecto."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    # Proyección liviana: solo los 3 campos de estado. Este endpoint se consulta cada 4 segundos
    # mientras dura un análisis, y con el proyecto completo traía y deserializaba TODAS las
    # observaciones en cada vuelta solo para leer si el ítem ya terminó.
    proyecto = (await asyncio.to_thread(db.get_proyecto_campos, proyecto_id, ["items_en_progreso", "items_error", "items_revisados"]))
    if not proyecto:
        raise HTTPException(status_code=404)

    if item_key in (proyecto.get("items_en_progreso") or {}):
        return JSONResponse({"estado": "analizando"})

    # OJO con el `or {}`: la proyección de Postgres devuelve el campo en null (no ausente) cuando
    # el proyecto todavía no lo tiene, así que `.get(campo, {})` devolvería None, no {}.
    error = (proyecto.get("items_error") or {}).get(item_key)
    if error:
        return JSONResponse({"estado": "error", "mensaje": error.get("mensaje", ""),
                             "sin_documentos": bool(error.get("sin_docs"))})

    revisado = (proyecto.get("items_revisados") or {}).get(item_key)
    n_invalidadas = revisado.get("ultima_invalidadas", 0) if revisado else 0
    return JSONResponse({"estado": "listo", "item_invalidadas": n_invalidadas})


# ─── Revisión de todos los ítems en tanda (opcional, adicional a los botones por ítem) ──────

def _items_con_documentos(proyecto: dict) -> list:
    """Ítems que tienen al menos un documento disponible para analizar, en el orden del SEP.
    Misma cuenta que muestra cada tarjeta en la página ("N documentos disponibles")."""
    docs = proyecto.get("documentos", [])
    pendientes = []
    for item_key in ITEMS_ORDEN:
        if item_key == "coherencia":
            n_docs = len([d for d in docs if _doc_disponible_analisis(d, permite_vision=False)])
        else:
            tipos = set(ITEMS_SEP[item_key]["tipo_docs"])
            n_docs = len([d for d in docs
                          if d.get("tipo_doc") in tipos and _doc_disponible_analisis(d)])
        if n_docs:
            pendientes.append(item_key)
    return pendientes


async def _revisar_lote_fondo(proyecto_id: str):
    """Recorre los ítems del lote UNO DESPUÉS DEL OTRO (nunca en paralelo) y corre para cada uno
    exactamente el mismo análisis que el botón individual.

    El orden secuencial no es un detalle de implementación: la **invalidación cruzada** compara
    el ítem recién revisado contra las observaciones PENDIENTES de los otros ítems, así que solo
    funciona si los anteriores ya terminaron y dejaron sus observaciones guardadas. En paralelo,
    cada ítem no vería nada de los demás y el auto-descarte quedaría muerto.

    Vive en el servidor (no en el navegador) a propósito: un lote completo puede tardar bastante,
    y así el revisor puede cerrar la pestaña o irse sin cortarlo."""
    try:
        while True:
            proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
            lote = (proyecto or {}).get("revision_lote") or {}
            pendientes = lote.get("pendientes") or []
            if not proyecto or not lote.get("activo") or not pendientes:
                break

            item_key = pendientes[0]
            lote["pendientes"] = pendientes[1:]
            lote["actual"] = item_key
            proyecto["revision_lote"] = lote
            proyecto.setdefault("items_en_progreso", {})[item_key] = {"inicio": _ahora().isoformat()}
            proyecto.setdefault("items_error", {}).pop(item_key, None)
            (await asyncio.to_thread(db.save_proyecto, proyecto))

            # `_analizar_item_fondo` ya trae su propio try/except y cierra el ítem con su error
            # en `items_error`; un ítem que falle no debe cortar el resto del lote.
            await _analizar_item_fondo(proyecto_id, item_key)

            proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
            if not proyecto:
                break
            lote = proyecto.get("revision_lote") or {}
            lote.setdefault("completados", []).append(item_key)
            lote["actual"] = None
            proyecto["revision_lote"] = lote
            (await asyncio.to_thread(db.save_proyecto, proyecto))
    except Exception as e:
        import traceback
        print(f"❌ ERROR en _revisar_lote_fondo {proyecto_id}: {e}")
        print(traceback.format_exc())
    finally:
        # Cierre del lote pase lo que pase — si no, el botón quedaría deshabilitado para siempre.
        proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
        if proyecto and proyecto.get("revision_lote"):
            proyecto["revision_lote"]["activo"] = False
            proyecto["revision_lote"]["actual"] = None
            proyecto["revision_lote"]["fin"] = _ahora().isoformat()
            (await asyncio.to_thread(db.save_proyecto, proyecto))


@app.post("/proyecto/{proyecto_id}/revisar-todos")
async def revisar_todos_items(request: Request, proyecto_id: str):
    """Revisa en tanda todos los ítems que tengan documentos y NO estén revisados todavía.

    Deja fuera los ya revisados a propósito: `revisar_item()` borra las observaciones de la IA del
    ítem antes de insertar las nuevas, así que re-analizar en masa borraría observaciones que el
    revisor quizá ya aprobó o editó. Para rehacer un ítem puntual está su botón individual, y para
    rehacer todo está "Limpiar revisión"."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    if (proyecto.get("revision_lote") or {}).get("activo"):
        return RedirectResponse(url=f"/proyecto/{proyecto_id}/items", status_code=302)

    # Sin esto, `_items_con_documentos()` (vía `_doc_disponible_analisis()`) trata como "sin
    # documento disponible" cualquier ítem cuyo único documento sea un escaneado/plano — ver
    # `_marcar_archivo_presente()`.
    await _marcar_archivo_presente(proyecto_id, proyecto["documentos"])

    revisados = proyecto.get("items_revisados", {})
    en_progreso = proyecto.get("items_en_progreso", {})
    pendientes = [k for k in _items_con_documentos(proyecto)
                  if k not in revisados and k not in en_progreso]
    if not pendientes:
        return RedirectResponse(url=f"/proyecto/{proyecto_id}/items?lote_vacio=1", status_code=302)

    proyecto["revision_lote"] = {
        "activo": True, "pendientes": pendientes, "actual": None, "completados": [],
        "total": len(pendientes), "inicio": _ahora().isoformat(), "por": user["nombre"],
    }
    (await asyncio.to_thread(db.save_proyecto, proyecto))

    tarea = asyncio.create_task(_revisar_lote_fondo(proyecto_id))
    _tareas_fondo.add(tarea)
    tarea.add_done_callback(_tareas_fondo.discard)
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/items", status_code=302)


@app.post("/proyecto/{proyecto_id}/revisar-todos/detener")
async def detener_lote(request: Request, proyecto_id: str):
    """Corta el lote: el ítem que esté analizándose en este momento igual termina y se guarda
    (no se pierde lo pagado), pero no se empieza ninguno más."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    if proyecto.get("revision_lote"):
        proyecto["revision_lote"]["pendientes"] = []
        proyecto["revision_lote"]["detenido_por"] = user["nombre"]
        (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/items", status_code=302)


@app.get("/proyecto/{proyecto_id}/lote/estado")
async def estado_lote(request: Request, proyecto_id: str):
    """*Polling* del lote — mismo patrón liviano que `estado_item()`: solo lee el estado guardado.
    Mientras el lote corre, la página consulta esto en vez de que cada tarjeta haga su propio
    poll (que navegaría al terminar cada ítem e interrumpiría la tanda)."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    proyecto = (await asyncio.to_thread(db.get_proyecto_campos, proyecto_id, ["revision_lote"]))
    if not proyecto:
        raise HTTPException(status_code=404)
    lote = proyecto.get("revision_lote") or {}
    if not lote.get("activo"):
        return JSONResponse({"activo": False})
    actual = lote.get("actual")
    return JSONResponse({
        "activo": True,
        "actual": ITEMS_SEP[actual]["nombre"] if actual in ITEMS_SEP else None,
        "actual_key": actual,
        "completados_keys": lote.get("completados") or [],
        "hechos": len(lote.get("completados") or []),
        "total": lote.get("total", 0),
    })


# ─── Pendientes (nov-2026) ───────────────────────────────────────────────────
# Notas que el revisor deja para una etapa POSTERIOR a la aprobación, clasificadas por el momento
# en que deben resolverse (un mismo proyecto puede tener los tres tipos a la vez). Viven en
# `proyecto["pendientes"]` y NO son observaciones: no pasan por Respuestas/subsanación ni por la
# ficha de revisión.
TIPOS_PENDIENTE = {
    "inicio_obra":    "Al inicio de obra",
    "recepcion_obra": "A la recepción de obras",
    "pago":           "A la acreditación",
}
templates.env.globals["TIPOS_PENDIENTE"] = TIPOS_PENDIENTE

# Pendientes automáticos (nov-2026): suben al SEP vía la ficha, a diferencia de las notas. Se
# sincronizan (`_sincronizar_pendientes_auto`) al guardar el Chequeo FV, al cambiar los antecedentes
# de la tarjeta Pendientes y al abrir la ficha. Si el revisor elimina uno, queda en
# `pendientes_auto_descartados` y no se vuelve a agregar (salvo que cambie su antecedente).
_PEND_AUTO = {
    "mee":    ("recepcion_obra", "Presentar acreditación de transmisión efectiva de datos de acuerdo "
                                 "con el estándar de monitoreo de extracciones efectivas DGA que "
                                 "corresponda."),
    "fv_f4":  ("inicio_obra", "El beneficiario deberá presentar el Formulario de Respuesta a la "
                              "Solicitud de Conexión (F4)"),
    "fv_te4": ("recepcion_obra", "El beneficiario deberá presentar el documento TE4 y Protocolo de "
                                 "Conexión a la Red emitido por la empresa distribuidora de "
                                 "electricidad"),
    "fv_te1": ("recepcion_obra", "El beneficiario deberá presentar el documento TE1 del proyecto "
                                 "inscrito en la SEC"),
    "suelo_reclas": ("pago", "El beneficiario deberá presentar nuevo certificado de avalúo detallado "
                             "con la reclasificación aceptada"),
}
# Antecedentes que el revisor marca en la tarjeta Pendientes (clave -> pendiente que activan).
_PEND_CONFIG = {"mee": "mee", "reclasif_suelo": "suelo_reclas"}


def _f4_presente(proyecto: dict, textos: dict = None) -> bool:
    """Heurística: hay un F4 (Formulario de Respuesta a la Solicitud de Conexión) en el expediente,
    por nombre del archivo o por el título (primeros 1.500 car.) del texto extraído."""
    for d in proyecto.get("documentos", []):
        nombre = f"{d.get('nombre_original') or ''} {d.get('filename') or ''}".lower()
        if re.search(r"(?<![a-z0-9])f[-_ ]?4(?![a-z0-9])", nombre) or "solicitud de conexi" in nombre:
            return True
        t = ((textos or {}).get(d.get("id")) or "")[:1500].lower()
        if "respuesta a la solicitud de conexi" in t:
            return True
    return False


def _mee_por_texto(proyecto: dict) -> bool:
    """Pozo o puntera mencionados en el Resumen (obras / derechos de agua / características)."""
    res = proyecto.get("resumen") or {}
    txt = " ".join(str(res.get(k) or "") for k in ("obras", "daa", "caracteristicas_obras_resumen")).lower()
    return bool(re.search(r"\bpozos?\b|\bpunteras?\b", txt))


def _sincronizar_pendientes_auto(proyecto: dict, textos: dict = None) -> None:
    fv = (proyecto.get("verificacion_calculos") or {}).get("energetico") or {}
    decl = fv.get("declarado") or {}
    hay_fv = any(fv.get(c) is not None for c in ("pkw", "horas_mensuales", "gu_anual")) or \
        any(decl.get(c) is not None for c in ("n_paneles", "kwp_total", "gen_anual_kwh"))
    deseados = []
    if hay_fv:
        if (fv.get("conexion") or "aislado").lower() == "ongrid":  # on-grid y on-grid sin inyección
            deseados.append("fv_te4")
            if not _f4_presente(proyecto, textos):
                deseados.append("fv_f4")
        else:
            deseados.append("fv_te1")
    cfg = proyecto.get("pend_auto_cfg") or {}
    if cfg.get("mee") or _mee_por_texto(proyecto):
        deseados.append("mee")
    if cfg.get("reclasif_suelo"):
        deseados.append("suelo_reclas")
    for p in proyecto.get("pendientes", []):
        if p.get("tipo") == "acreditacion":  # tipo efímero previo: "acreditación" es el tipo "pago"
            p["tipo"] = "pago"
    descartados = set(proyecto.get("pendientes_auto_descartados") or [])
    lista = [p for p in proyecto.get("pendientes", [])
             if not p.get("auto") or p.get("auto") in deseados]
    por_clave = {p.get("auto"): p for p in lista if p.get("auto")}
    for clave in deseados:
        tipo, texto = _PEND_AUTO[clave]
        if clave in por_clave:  # texto/tipo vigentes (los pendientes automáticos no se editan)
            por_clave[clave]["texto"], por_clave[clave]["tipo"] = texto, tipo
        elif clave not in descartados:
            lista.append({"id": str(uuid.uuid4())[:8], "tipo": tipo, "texto": texto, "auto": clave,
                          "fecha": _ahora().isoformat(), "por": "Automático"})
    if lista or proyecto.get("pendientes") is not None:
        proyecto["pendientes"] = lista


async def _sync_pendientes(proyecto: dict) -> None:
    """Sincroniza los automáticos; carga los textos solo si hay que buscar un F4."""
    textos = None
    fv = (proyecto.get("verificacion_calculos") or {}).get("energetico") or {}
    if (fv.get("conexion") or "").lower() == "ongrid":
        textos = await asyncio.to_thread(db.get_textos_proyecto, proyecto["id"])
    _sincronizar_pendientes_auto(proyecto, textos)


@app.post("/proyecto/{proyecto_id}/pendientes/config")
async def config_pendientes(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    form = await request.form()
    cfg = {k: form.get(k) == "on" for k in _PEND_CONFIG}
    desc = set(proyecto.get("pendientes_auto_descartados") or [])
    for k, clave in _PEND_CONFIG.items():  # al cambiar un antecedente, vuelve a regir su pendiente
        if cfg[k] != bool((proyecto.get("pend_auto_cfg") or {}).get(k)):
            desc.discard(clave)
    proyecto["pend_auto_cfg"] = cfg
    proyecto["pendientes_auto_descartados"] = sorted(desc)
    await _sync_pendientes(proyecto)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/items?pend_ok=1#pendientes", status_code=302)


@app.post("/proyecto/{proyecto_id}/pendientes/agregar")
async def agregar_pendiente(request: Request, proyecto_id: str,
                            tipo: str = Form(...), texto: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    if tipo not in TIPOS_PENDIENTE:
        raise HTTPException(status_code=400, detail="Tipo de pendiente no válido")
    texto = texto.strip()
    if not texto:
        raise HTTPException(status_code=400, detail="El texto no puede estar vacío")
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    proyecto.setdefault("pendientes", []).append({
        "id": str(uuid.uuid4())[:8], "tipo": tipo, "texto": texto,
        "fecha": _ahora().isoformat(), "por": user["nombre"],
    })
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/items?pend_ok=1#pendientes", status_code=302)


@app.post("/proyecto/{proyecto_id}/pendientes/{pend_id}/eliminar")
async def eliminar_pendiente(request: Request, proyecto_id: str, pend_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    for p in proyecto.get("pendientes", []):
        if p.get("id") == pend_id and p.get("auto"):
            proyecto.setdefault("pendientes_auto_descartados", []).append(p["auto"])
    proyecto["pendientes"] = [p for p in proyecto.get("pendientes", []) if p.get("id") != pend_id]
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/items?pend_ok=1#pendientes", status_code=302)


@app.post("/proyecto/{proyecto_id}/item/{item_key}/observacion/agregar-manual")
async def agregar_observacion_manual(
    request: Request, proyecto_id: str, item_key: str,
    texto: str = Form(...), categoria: str = Form(...), severidad: str = Form(...),
    referencia_normativa: str = Form("")
):
    """El revisor agrega una observación a mano en un ítem (ej. algo que ya sabe sin necesidad
    de re-analizar, o que la IA no captó). Queda marcada `manual=True` para que revisar_item()
    NUNCA la borre al re-analizar el ítem — a diferencia de las observaciones de la IA, no es
    un resultado del análisis, es juicio directo del revisor.

    A partir de acá se trata EXACTAMENTE igual que cualquier observación (mismos campos: item,
    estado, categoria, severidad) — por eso, sin código extra en ningún otro lado, ya queda
    cubierta por todo lo que ya trata "toda observación del proyecto" igual sin mirar su origen:
    Coherencia Global la ve para no repetirla, la invalidación cruzada puede auto-descartarla si
    otro ítem la resuelve, al aprobarla/descartarla alimenta el aprendizaje del ítem/consultor
    igual que una de la IA, aparece en la ficha de revisión, y si se aprueba entra al flujo de
    Respuestas/subsanación como cualquier otra."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    if item_key not in ITEMS_SEP:
        raise HTTPException(status_code=404, detail="Ítem no válido")
    if categoria not in ("tecnica", "legal", "presupuesto", "administrativa"):
        raise HTTPException(status_code=400, detail="Categoría no válida")
    if severidad not in ("mayor", "menor", "informativa"):
        raise HTTPException(status_code=400, detail="Severidad no válida")
    texto = texto.strip()
    if not texto:
        raise HTTPException(status_code=400, detail="El texto no puede estar vacío")

    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    nombre_item = ITEMS_SEP[item_key]["nombre"]
    obs_item = [o for o in proyecto.get("observaciones", []) if o.get("item") == item_key]
    numero = max([o.get("numero", 0) for o in obs_item], default=0) + 1

    proyecto.setdefault("observaciones", []).append({
        "id": str(uuid.uuid4())[:8],
        "numero": numero,
        "categoria": categoria,
        "severidad": severidad,
        "texto": texto,
        "referencia_normativa": referencia_normativa.strip(),
        "item": item_key,
        "item_nombre": nombre_item,
        "doc_id": "",
        "doc_nombre": f"Ítem SEP: {nombre_item} (agregada manualmente)",
        "fecha": _ahora().isoformat(),
        "estado": "pendiente",
        "manual": True,
        "agregada_por": user["nombre"],
    })

    # El contador de la tarjeta del ítem (badge "N obs") es un conteo acumulado desde el último
    # análisis — se incrementa igual al sumar una manual, para que se refleje sin re-analizar.
    proyecto.setdefault("items_revisados", {})
    rev = proyecto["items_revisados"].setdefault(
        item_key, {"fecha": _ahora().isoformat(), "n_obs": 0, "n_notas": 0, "docs": []})
    if severidad == "informativa":
        rev["n_notas"] = rev.get("n_notas", 0) + 1
    else:
        rev["n_obs"] = rev.get("n_obs", 0) + 1

    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(
        url=f"/proyecto/{proyecto_id}/items?item_ok={item_key}#item-{item_key}", status_code=302)


async def _manejar_chat(request: Request, proyecto_id: str, tipo: str, key: str, mensaje: str):
    """Lógica del chat de refinamiento por ítem SEP. Si la IA decide aplicar un cambio a la
    observación (descartar/reclasificar/editar), lo aplica y avisa al frontend con
    "modificado": true para que refresque la página."""
    es_ajax = request.headers.get("x-requested-with") == "fetch"
    user = get_current_user(request)
    if not user:
        if es_ajax:
            return JSONResponse({"ok": False, "error": "sesion"}, status_code=401)
        return RedirectResponse(url="/login", status_code=302)

    pagina = "items"

    # A partir de aquí, TODO queda envuelto en un solo try/except: si una petición AJAX
    # entra aquí, SIEMPRE debe salir como JSON (nunca como HTMLException/texto plano que el
    # frontend no pueda interpretar — eso es lo que producía el mensaje genérico sin motivo).
    try:
        if key not in ITEMS_SEP:
            raise ValueError(f"'{key}' no es un {tipo} válido")
        proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
        if not proyecto:
            raise ValueError("proyecto no encontrado")

        mensaje = (mensaje or "").strip()
        if not mensaje:
            if es_ajax:
                return JSONResponse({"ok": False, "error": "vacio"}, status_code=400)
            return RedirectResponse(url=f"/proyecto/{proyecto_id}/{pagina}#chat-{tipo}-{key}",
                                    status_code=302)

        concurso_id = _extraer_concurso_id(proyecto.get("codigo_sep", ""))
        concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
        bases_texto = concurso.get("bases_texto", "") if concurso else ""

        observaciones_grupo = [o for o in proyecto.get("observaciones", []) if o.get("item") == key]
        proyecto.setdefault("item_chats", {})
        historial = proyecto["item_chats"].get(key, [])

        # Anti-doble-cobro (nov-2026): si el mismo mensaje, para este mismo ítem, ya se respondió
        # hace menos de 3 minutos, no se vuelve a llamar a la IA — se reusa la respuesta guardada.
        # Pasa cuando el navegador o el proxy de Railway reintentan la misma petición sin que el
        # revisor lo note (desconexión breve, ver CLAUDE.md): la primera copia ya terminó y se
        # cobró en la API de Anthropic, aunque el revisor nunca vio esa respuesta y volvió a
        # escribir/enviar el mismo mensaje creyendo que no se había mandado.
        if (len(historial) >= 2 and historial[-2].get("rol") == "revisor"
                and historial[-2].get("texto", "").strip() == mensaje
                and historial[-1].get("rol") == "ia"):
            try:
                fecha_previa = datetime.fromisoformat(historial[-2].get("fecha", ""))
                reciente = (_ahora() - fecha_previa).total_seconds() < 180
            except (ValueError, TypeError):
                reciente = False
            if reciente:
                respuesta_previa = historial[-1].get("texto", "")
                if es_ajax:
                    return JSONResponse({"ok": True, "mensaje": mensaje,
                                         "respuesta": respuesta_previa, "modificado": False})
                return RedirectResponse(url=f"/proyecto/{proyecto_id}/{pagina}#chat-{tipo}-{key}",
                                        status_code=302)

        documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))

        acc_costo = iniciar_costo()
        resultado = await chatear_item(
            item_key=key, documentos=documentos_con_texto,
            observaciones_item=observaciones_grupo, historial=historial,
            mensaje=mensaje, bases_texto=bases_texto, concurso_id=concurso_id,
            programa=proyecto.get("programa", "pequena_agricultura"),
            resumen=proyecto.get("resumen", {}),
            criterios=await asyncio.to_thread(_criterios_enfasis_combinados, key, concurso),
        )

        respuesta = resultado.get("texto", "")
        if not respuesta.strip():
            respuesta = ("La IA no devolvió una respuesta (posible corte por respuesta muy larga). "
                         "Intenta reformular la pregunta de forma más breve o vuelve a enviarla.")

        # Copia FRESCA tras la IA (dic-2026, mismo patrón que las rutas /extraer): la respuesta
        # tarda 10-60 s y en ese lapso pudo terminar un análisis en segundo plano (lote) o el
        # revisor aprobar observaciones — guardar la copia cargada al inicio las pisaría.
        proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
        if not proyecto:
            raise ValueError("proyecto no encontrado")
        historial = list((proyecto.get("item_chats") or {}).get(key) or [])

        # Si la IA decidió aplicar un cambio concreto a la observación, aplicarlo de verdad.
        modificado = False
        accion = resultado.get("accion")
        if accion:
            modificado = await asyncio.to_thread(_aplicar_accion_chat, proyecto, accion, user)

        historial.append({"rol": "revisor", "texto": mensaje, "fecha": _ahora().isoformat()})
        historial.append({"rol": "ia", "texto": respuesta, "fecha": _ahora().isoformat()})
        proyecto.setdefault("item_chats", {})[key] = historial[-40:]   # conservar últimos 40 turnos
        _registrar_costo(proyecto, "chat", acc_costo)
        (await asyncio.to_thread(db.save_proyecto, proyecto))
    except Exception as e:
        import traceback
        print(f"❌ ERROR en chat {tipo} {key}: {type(e).__name__}: {e}")
        print(traceback.format_exc())
        mensaje_error = f"{type(e).__name__}: {e}" if str(e) else type(e).__name__
        if es_ajax:
            return JSONResponse({"ok": False, "error": mensaje_error}, status_code=500)
        raise HTTPException(status_code=500, detail=f"Error en el chat: {mensaje_error}")

    if es_ajax:
        return JSONResponse({"ok": True, "mensaje": mensaje, "respuesta": respuesta,
                            "modificado": modificado})
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/{pagina}#chat-{tipo}-{key}", status_code=302)


@app.post("/proyecto/{proyecto_id}/item/{item_key}/chat")
async def chat_item(request: Request, proyecto_id: str, item_key: str,
                    mensaje: str = Form(...)):
    return await _manejar_chat(request, proyecto_id, "item", item_key, mensaje)


# ─── Chequeo de Cálculos (verificación numérica hidráulica y agronómica) ──────
# Página aparte donde el revisor puede ver/corregir los datos que la IA extrajo de los
# documentos, y "validarlos" — desde ahí en adelante esos datos (no la extracción automática)
# se usan para la comparación en el análisis del eje. Cubre solo Hidráulico (Hazen-Williams,
# tramos de tubería) y Agronómico (cadena ETo→ETc→AD→Dn→Fr→Db) por ahora — fotovoltaico,
# carrete y microaspersión quedan pendientes para una siguiente iteración.

N_TRAMOS_HIDRAULICOS = 6
N_CAPAS_SUELO = 6   # desglose de Humedad Aprovechable por capas de suelo (Aspersión/Carrete)


def _num_form(form, campo: str):
    v = (form.get(campo) or "").strip()
    if not v:
        return None
    try:
        return float(v.replace(",", "."))
    except ValueError:
        return None


def _tramos_con_calculo(tramos: list, agro: dict = None) -> list:
    """Adjunta a cada tramo su resultado recalculado (Hazen-Williams) y si pertenece a la ruta
    crítica de la CDT (`calculos_riego.tramos_en_ruta_critica` — ago-2026: declarar 2+ tramos del
    mismo nivel jerárquico, ej. dos "Secundaria", es un ramal alternativo, no un tramo en serie;
    solo el de mayor pérdida de carga por nivel cuenta para la CDT, ver `amt_calculada_m`), para
    mostrarlo en la UI. dic-2026: cada tramo lleva además su factor de salidas múltiples
    (`calculos_riego.anotar_salidas_multiples`, con el marco del Agronómico `agro`)."""
    tramos = calculos_riego.anotar_salidas_multiples(tramos, agro)
    en_ruta_critica = calculos_riego.tramos_en_ruta_critica(tramos)
    out = []
    for t, en_critica in zip(tramos, en_ruta_critica):
        t = dict(t)
        q, d = t.get("caudal_ls"), t.get("diametro_mm")
        if q and d:
            c = calculos_riego.C_HAZEN_WILLIAMS.get((t.get("material") or "").lower())
            t["calculo"] = calculos_riego.evaluar_tramo(
                q, d, t.get("longitud_m"), c, (t.get("salidas") or {}).get("f") or 1.0)
        else:
            t["calculo"] = None
        t["en_ruta_critica"] = en_critica
        t["es_llenado"] = bool(t.get("es_llenado"))
        t["es_llenado_detectado"] = calculos_riego.es_tramo_llenado(t.get("nombre"))
        out.append(t)
    return out


def _kc_dt05_calculo(cultivo, kc):
    """Rango Kc DT-05 para el cultivo declarado, si hay match — independiente del resto de la
    cadena agronómica (usado tanto en el preview de Chequeo de Cálculos como para completar
    agro_calc aunque falten los otros 7 campos base)."""
    if not cultivo or kc in (None, ""):
        return None
    match = _buscar_rango_kc(cultivo)
    if not match:
        return None
    clave, kc_min, kc_max = match
    return {"cultivo_match": clave, "kc_min": kc_min, "kc_max": kc_max,
            "kc_fuera_rango": not (kc_min <= float(kc) <= kc_max)}


def _eficiencia_oficial_calculo(sistema_riego, eficiencia_pct):
    """Contraste de la eficiencia de aplicación declarada contra los valores oficiales CNR
    (Tabla 4 de la Guía Metodológica DT-24 cruzada con DT-04) — independiente del resto de la
    cadena agronómica, igual que `_kc_dt05_calculo`. None si el sistema no tiene valor oficial
    (Carrete, Mixto o sin declarar) o si no hay eficiencia declarada."""
    rango = _rango_eficiencia_oficial(sistema_riego)
    if not rango or eficiencia_pct in (None, ""):
        return None
    ef_min, ef_max = rango
    ef = float(eficiencia_pct)
    return {"ef_min": ef_min, "ef_max": ef_max,
            "sobre_oficial": ef > ef_max,     # el caso que infla la superficie regable
            "bajo_oficial":  ef < ef_min}


_CLAVES_META_VERIF = ("validado", "fecha_validado", "validado_por", "n_sistemas")


def _tiene_datos(valor) -> bool:
    """True si hay AL MENOS UN dato real en cualquier nivel de la estructura (ignorando la
    metadata de validación, que existe siempre). Sirve para distinguir "el revisor ya cargó o
    extrajo datos en el Chequeo de Cálculos" de "la clave existe pero está vacía" — un
    formulario guardado en blanco deja `{"sistemas": [{"tramos": [], "desnivel_m": None, ...}]}`,
    que NO debe impedir que el análisis extraiga por su cuenta."""
    if isinstance(valor, dict):
        return any(_tiene_datos(v) for k, v in valor.items() if k not in _CLAVES_META_VERIF)
    if isinstance(valor, (list, tuple)):
        return any(_tiene_datos(v) for v in valor)
    if isinstance(valor, str):
        return bool(valor.strip())
    return valor is not None


def _n_sistemas_proyecto(verif: dict) -> int:
    """N° de sistemas de riego GLOBAL del proyecto (1 o 2) — selector ÚNICO, compartido entre
    el Chequeo Agronómico y el Hidráulico: un proyecto con 2 sistemas de riego tiene 2 diseños
    hidráulicos Y 2 cadenas agronómicas, nunca 2 en uno y 1 en el otro.
    Fuente de verdad: verificacion_calculos["n_sistemas"]. Si no existe (proyectos guardados
    antes de unificar el selector, jul-2026 — cuando el selector vivía solo en la tarjeta
    Agronómico), cae al valor que haya quedado ahí."""
    verif = verif or {}
    if verif.get("n_sistemas") in (1, 2):
        return verif["n_sistemas"]
    legacy = (verif.get("agronomico") or {}).get("n_sistemas")
    return legacy if legacy in (1, 2) else 1


def _fuente_docs_para_vista(docs_grupo: list) -> list:
    """Lista {nombre, fecha} de los documentos que alimentaron una extracción del Chequeo de
    Cálculos — se guarda junto a los datos extraídos para que el revisor sepa de qué documento
    salieron los números, sin tener que adivinar (sep-2026, ver `_solo_version_vigente`)."""
    return [{"nombre": d.get("nombre_original") or "", "fecha": d.get("fecha_subida") or ""}
            for d in docs_grupo]


def _normalizar_verif_multisistema(datos: dict, n_sistemas: int, campo_legacy: str = None) -> dict:
    """Normaliza un bloque de verificación (agronomico o hidraulico) a la forma
    {"sistemas": [...], "validado", "fecha_validado", "validado_por", "fuente_docs"}, ajustado al
    N° de sistemas GLOBAL del proyecto (`n_sistemas`, ver `_n_sistemas_proyecto`).

    Datos guardados ANTES de jul-2026 (multi-sistema) son un dict plano de un solo sistema, sin
    clave "sistemas": en Agronómico son campos sueltos (cc_pct, kc, ...); en Hidráulico están
    bajo una clave propia (`campo_legacy="tramos"`). Ambos se envuelven en una lista de 1 para
    no perder proyectos ya cargados.

    `fuente_docs`: lista {nombre, fecha} de los documentos que alimentaron la última extracción
    automática (sep-2026, ver `_fuente_docs_para_vista`) — None si los datos vienen de un
    "Guardar" manual del revisor, que no la escribe (una vez editado/validado a mano, ya no
    corresponde seguir mostrando "extraído de X")."""
    datos = datos or {}
    if isinstance(datos.get("sistemas"), list) and datos["sistemas"]:
        sistemas = list(datos["sistemas"])
    elif campo_legacy and campo_legacy in datos:
        sistemas = [{campo_legacy: datos[campo_legacy]}]
    elif datos:
        sistemas = [{k: v for k, v in datos.items()
                      if k not in ("validado", "fecha_validado", "validado_por", "n_sistemas",
                                   "sistemas", "fuente_docs")}]
    else:
        sistemas = [{}]
    while len(sistemas) < n_sistemas:
        sistemas.append({})
    sistemas = sistemas[:n_sistemas]
    return {"sistemas": sistemas, "validado": datos.get("validado"),
            "fecha_validado": datos.get("fecha_validado"), "validado_por": datos.get("validado_por"),
            "fuente_docs": datos.get("fuente_docs")}


def _es_alta_frecuencia(datos: dict) -> bool:
    """True si el sistema de riego declarado es de ALTA FRECUENCIA (Goteo o Microaspersión):
    riego localizado que se aplica a diario reponiendo la ETc del día, así que Db sale directo
    de ETc/Ef — sin AD, sin Fr y sin criterio de riego. Aspersión y Carrete sí usan la cadena
    con agotamiento (AD → Dn → Fr → Db).

    Microaspersión se sumó en ago-2026: el checklist que la app le entrega a la IA siempre la
    trató como alta frecuencia (y declara observable que el consultor le desarrolle AD→Dn→Fr),
    pero el motor solo eximía a Goteo — ver la nota extensa en `analyzer.py`, misma corrección."""
    return (datos or {}).get("sistema_riego") in SISTEMAS_ALTA_FRECUENCIA


def _es_fuente_superficial(tipo_fuente_agua):
    """None si no se declaró/extrajo el tipo de fuente (la excepción del 20% de ITT-03 §1 no se
    puede evaluar sin este dato — verificacion_diseno_riego simplemente no la aplica). True/False
    solo cuando el expediente lo deja explícito (derecho de aguas superficiales vs. subterráneas
    — ver `tipo_fuente_agua` en `_extraer_datos_agronomicos`, analyzer.py)."""
    if tipo_fuente_agua not in ("superficial", "subterranea"):
        return None
    return tipo_fuente_agua == "superficial"


def _agronomico_calculo(datos: dict):
    alta_frec = _es_alta_frecuencia(datos)
    # Desglose de Humedad Aprovechable por capas de suelo (Diseñador de Riego) — solo Aspersión y
    # Carrete. Si hay capas válidas, reemplazan el cálculo de AD de capa única (CC/PMP/Da/Prof
    # dejan de ser obligatorios) — igual que el checkbox del Diseñador.
    capas_calc = None
    if datos and datos.get("sistema_riego") in ("Aspersión", "Carrete") and datos.get("capas_suelo"):
        # z (profundidad radicular): usa la declarada; si no hay, cae al default del propio
        # Diseñador de Riego (v121, `_calcCapasGenerico`) — 60 cm en Aspersión, 30 en Carrete.
        prof_default = 60 if datos.get("sistema_riego") == "Aspersión" else 30
        prof_z = datos.get("prof_radicular_cm")
        capas_calc = calculos_riego.ad_por_capas(
            datos["capas_suelo"],
            prof_radicular_cm=prof_z if prof_z not in (None, "") else prof_default,
        ) or None
    usa_capas = capas_calc is not None
    # Sin capas (nov-2026): Ha total declarada, o deducida del Dn declarado (ver `ad_sin_capas`).
    ad_ext = None
    if datos and not alta_frec and not usa_capas:
        suelo_completo = all(datos.get(k) not in (None, "")
                             for k in ("cc_pct", "pmp_pct", "da", "prof_radicular_cm"))
        ad_ext = calculos_riego.ad_sin_capas(
            datos.get("humedad_aprovechable_mm"), suelo_completo,
            (datos.get("declarado") or {}).get("dn_mm"), datos.get("factor_agotamiento_pct"))
    # En alta frecuencia (Goteo/Microaspersión) Db sale directo de ETc/Ef (Fr=1) — CC/PMP/Da/Prof.
    # radicular NO entran en esa cuenta, solo se usan para el dato informativo AD (que ahí ni
    # siquiera se muestra). Exigirlos bloqueaba el cálculo sin necesidad — el revisor tenía
    # que rellenarlos con un valor cualquiera (ej. "1") solo para que el resto se calculara.
    campos = ["kc", "eto_dia_mm", "eficiencia_pct"]
    if not alta_frec:
        campos = ["kc", "eto_dia_mm", "factor_agotamiento_pct", "eficiencia_pct"]
        if not usa_capas and ad_ext is None:
            campos += ["cc_pct", "pmp_pct", "da", "prof_radicular_cm"]
    kc_dt05 = _kc_dt05_calculo(datos.get("cultivo") if datos else None,
                               datos.get("kc") if datos else None)
    # Eficiencia declarada vs. valores oficiales — independiente del resto de la cadena.
    eficiencia_check = _eficiencia_oficial_calculo(
        datos.get("sistema_riego") if datos else None,
        datos.get("eficiencia_pct") if datos else None)
    # VIB vs. Precipitación — independiente del resto, solo Aspersión.
    vib_check = None
    if datos and datos.get("sistema_riego") == "Aspersión":
        vib_check = calculos_riego.verificacion_vib(
            datos.get("vib_mmhr"), datos.get("precipitacion_sistema_mmhr")) or None
    # Postura de Aspersión (VA, superficie/caudal/N° por postura) — independiente del resto,
    # solo Aspersión. Tiempo por postura/posturas por día se agregan más abajo si la cadena
    # completa está disponible (necesitan Db).
    postura_check = None
    if datos and datos.get("sistema_riego") == "Aspersión":
        postura_check = calculos_riego.postura_aspersion(
            caudal_aspersor_m3h=datos.get("caudal_aspersor_m3h"),
            espaciamiento_aspersores_m=datos.get("espaciamiento_aspersores_m"),
            espaciamiento_laterales_m=datos.get("espaciamiento_laterales_m"),
            n_aspersores=datos.get("n_aspersores_postura"),
            superficie_ha=datos.get("superficie_riego_ha"),
            vib_mmhr=datos.get("vib_mmhr"),
            tipo_aspersion=datos.get("tipo_aspersion"), n_aspersores_total=datos.get("n_aspersores_total"),
        ) or None
        # Coherencia cruzada de unidades del caudal del aspersor (ago-2026, caso real) — corre
        # SIEMPRE que haya con qué comparar, independiente de si postura_check pudo calcularse
        # (necesita menos datos: solo caudal del aspersor, N° de aspersores y el caudal
        # declarado por el consultor).
        unidad_check = calculos_riego.verificar_unidad_caudal_aspersor(
            datos.get("caudal_aspersor_m3h"), datos.get("n_aspersores_postura"),
            (datos.get("declarado") or {}).get("caudal_diseno_ls")) or None
        if unidad_check:
            postura_check = dict(postura_check or {}, **unidad_check)
    # Operación del carrete (INIA-Carillanca) — independiente del resto, solo Carrete.
    carrete_check = None
    if datos and datos.get("sistema_riego") == "Carrete":
        carrete_check = calculos_riego.diseno_carrete(
            caudal_catalogo_m3h=datos.get("caudal_canon_m3h"),
            margen_sobredim_pct=datos.get("margen_sobredimensionamiento_pct"),
            radio_alcance_m=datos.get("radio_alcance_m"),
            velocidad_viento_ms=datos.get("velocidad_viento_ms"),
            longitud_franja_m=datos.get("longitud_franja_m"),
            velocidad_avance_mh=datos.get("velocidad_avance_mh"),
            superficie_ha=datos.get("superficie_riego_ha"),
            vib_mmhr=datos.get("vib_mmhr"),
            horas_disponibles_dia=datos.get("horas_disponibles_dia"),
            tiempo_cambio_postura_hr=datos.get("tiempo_cambio_postura_hr"),
            angulo_sector_deg=datos.get("angulo_sector_deg"),
            ancho_potrero_m=datos.get("ancho_potrero_m"),
        ) or None
    if not (datos and all(datos.get(k) not in (None, "") for k in campos)):
        r = {}
        if kc_dt05:
            r["kc_dt05"] = kc_dt05
        if eficiencia_check:
            r["eficiencia_check"] = eficiencia_check
        if vib_check:
            r["vib_check"] = vib_check
        if postura_check:
            r["postura_check"] = postura_check
        if carrete_check:
            r["carrete_check"] = carrete_check
        return r or None
    # cc_pct/pmp_pct/da/prof_radicular_cm van con .get() (no datos[...]): en alta frecuencia ya no
    # están garantizados por `campos` — cadena_agronomica los admite en None (AD queda None, dato
    # puramente informativo que ahí ni se usa ni se muestra). Con capas de suelo activas
    # tampoco están garantizados — el override de AD los hace innecesarios.
    r = calculos_riego.cadena_agronomica(
        datos.get("cc_pct"), datos.get("pmp_pct"), datos.get("da"), datos.get("prof_radicular_cm"),
        datos["kc"], datos["eto_dia_mm"], datos.get("factor_agotamiento_pct"),
        datos["eficiencia_pct"], alta_frecuencia=alta_frec,
        ad_mm_override=(capas_calc["ad_total_mm"] if capas_calc else (ad_ext[0] if ad_ext else None)),
        sistema_riego=datos.get("sistema_riego"), fr_redondeo=datos.get("fr_redondeo"))
    if capas_calc:
        r["capas_suelo_calc"] = capas_calc
    if ad_ext:
        r["ad_origen"] = ad_ext[1]
    ha_decl = (datos or {}).get("humedad_aprovechable_mm")
    if ha_decl and r.get("ad_mm") and (usa_capas or ad_ext is None):
        r["ha_declarada_dif_pct"] = round((ha_decl - r["ad_mm"]) / r["ad_mm"] * 100, 1)
    # Q mínimo necesario del Carrete — requiere ETc de la cadena agronómica (r["etc_mm_dia"]).
    # Se computa aquí (después de cadena_agronomica) porque diseno_carrete() se llama ANTES.
    if datos.get("sistema_riego") == "Carrete" and carrete_check is not None:
        _q_cat_m3h = datos.get("caudal_canon_m3h")
        q_nec = calculos_riego.verificar_q_necesario_carrete(
            q_diseno_ls=carrete_check.get("q_diseno_ls"),
            q_catalogo_ls=round(_q_cat_m3h / 3.6, 3) if _q_cat_m3h else None,
            etc_mmdia=r.get("etc_mm_dia"),
            superficie_ha=datos.get("superficie_riego_ha"),
            eficiencia_pct=datos.get("eficiencia_pct"),
            horas_disponibles_dia=datos.get("horas_disponibles_dia"),
        )
        carrete_check.update(q_nec)
        # Superficie máxima cubrible del Carrete dentro del ciclo de Fr (oct-2026) — complemento
        # al Q mínimo necesario de arriba: requiere N_posturas/Sup.postura/Posturas_día (ya en
        # carrete_check) y la Fr AJUSTADA del Diseño Agronómico (r["fr_adj_dias"], recién calculada).
        sup_cubrible = calculos_riego.verificar_superficie_cubrible_carrete(
            n_posturas=carrete_check.get("n_posturas"),
            # Sin redondear (ver docstring de `diseno_carrete`) — "superficie_postura_ha" (la
            # pública, mostrada con 3 decimales) introduce una diferencia de ~0,01 ha al
            # multiplicarla por Posturas/día; el Diseñador usa el float completo internamente.
            superficie_postura_ha=carrete_check.get("_superficie_postura_ha_exacta"),
            posturas_dia=carrete_check.get("posturas_dia"),
            fr_adj_dias=r.get("fr_adj_dias"),
            superficie_ha=datos.get("superficie_riego_ha"),
        )
        carrete_check.update(sup_cubrible)
        # Velocidad de avance V = Q/(Db×E) — manual CNR/INIA-Carillanca 2001 (dic-2026).
        carrete_check.update(calculos_riego.velocidad_avance_carrete(
            caudal_catalogo_m3h=datos.get("caudal_canon_m3h"), db_mm=r.get("db_mm"),
            espaciamiento_franjas_m=carrete_check.get("espaciamiento_franjas_m"),
            velocidad_declarada_mh=datos.get("velocidad_avance_mh")))
    # Recalcula Postura de Aspersión con la cadena agronómica completa (db_mm) ANTES de
    # verificacion_diseno_riego, para que posturas_dia/dias_necesarios ya estén disponibles.
    if postura_check and postura_check.get("va_mmhr"):
        postura_check = calculos_riego.postura_aspersion(
            caudal_aspersor_m3h=datos.get("caudal_aspersor_m3h"),
            espaciamiento_aspersores_m=datos.get("espaciamiento_aspersores_m"),
            espaciamiento_laterales_m=datos.get("espaciamiento_laterales_m"),
            n_aspersores=datos.get("n_aspersores_postura"),
            superficie_ha=datos.get("superficie_riego_ha"),
            vib_mmhr=datos.get("vib_mmhr"),
            db_mm=r["db_mm"], horas_disponibles_dia=datos.get("horas_disponibles_dia"),
            tipo_aspersion=datos.get("tipo_aspersion"), n_aspersores_total=datos.get("n_aspersores_total"),
        ) or postura_check
        # postura_aspersion() no calcula la coherencia de unidades — se vuelve a fusionar acá,
        # esta llamada REEMPLAZA por completo el dict anterior (ver arriba, antes de la cadena
        # agronómica) y se perdería si no se repite.
        if unidad_check:
            postura_check = dict(postura_check, **unidad_check)
    # Q mínimo necesario de Aspersión (oct-2026, mismo patrón que Carrete) — requiere ETc de la
    # cadena agronómica Y el caudal real de la postura (recién recalculado arriba).
    if datos.get("sistema_riego") == "Aspersión" and postura_check:
        q_nec_asp = calculos_riego.verificar_q_necesario_aspersion(
            caudal_postura_ls=postura_check.get("caudal_postura_ls"),
            etc_mmdia=r.get("etc_mm_dia"),
            superficie_ha=datos.get("superficie_riego_ha"),
            eficiencia_pct=datos.get("eficiencia_pct"),
            horas_disponibles_dia=datos.get("horas_disponibles_dia"),
        )
        postura_check.update(q_nec_asp)
    # Aspersión/Carrete: el N° de posturas real reemplaza al N° de sectores por caudal en Caudal
    # de operación/Tiempo total/Balance/Volumen del estanque (ver docstring de
    # verificacion_diseno_riego). posturas_dia/dias_necesarios también se traspasan, para que
    # Tiempo total del día refleje UN día real y no el ciclo completo (ago-2026).
    n_posturas_ext = posturas_dia_ext = dias_necesarios_ext = caudal_postura_ext = tiempo_postura_ext = None
    if datos.get("sistema_riego") == "Aspersión" and postura_check:
        n_posturas_ext = postura_check.get("n_posturas")
        posturas_dia_ext = postura_check.get("posturas_dia")
        dias_necesarios_ext = postura_check.get("dias_necesarios")
        caudal_postura_ext = postura_check.get("caudal_postura_ls")
    elif datos.get("sistema_riego") == "Carrete" and carrete_check:
        n_posturas_ext = carrete_check.get("n_posturas")
        posturas_dia_ext = carrete_check.get("posturas_dia")
        dias_necesarios_ext = carrete_check.get("dias_necesarios")
        caudal_postura_ext = carrete_check.get("q_diseno_ls")
        tiempo_postura_ext = carrete_check.get("tiempo_postura_hr")
    # Precipitación EFECTIVA (ago-2026, bug real): "Precipitación del sistema" era un dato
    # declarado a mano que alimentaba directo el Tiempo de riego/Caudal de operación/Diseño
    # Base, aunque en Aspersión/Carrete la app YA calcula el equivalente físico desde el marco
    # de emisores/cañón (VA/PP arriba) — más confiable que un valor tipeado por el consultor, que
    # puede estar mal transcrito. Usa el CALCULADO cuando existe (misma lógica que Dn/Fr/Db: la
    # cadena de la app manda, lo declarado solo se compara); cae al declarado si no se pudo
    # calcular (falta el marco de emisores/cañón) o en Goteo/Microaspersión (sin equivalente
    # físico calculado acá).
    precip_efectiva = datos.get("precipitacion_sistema_mmhr")
    precip_origen = "declarada"
    if datos.get("sistema_riego") == "Aspersión" and postura_check and postura_check.get("va_mmhr"):
        precip_efectiva = postura_check["va_mmhr"]
        precip_origen = "calculada (VA)"
    elif datos.get("sistema_riego") == "Carrete" and carrete_check and carrete_check.get("pluviometria_mmhr"):
        precip_efectiva = carrete_check["pluviometria_mmhr"]
        precip_origen = "calculada (PP)"
    # Goteo/Microaspersión (nov-2026): la precipitación resulta del emisor y el marco; si hay datos
    # para derivarla, ESA alimenta la cadena y la declarada solo se compara (misma lógica que
    # Aspersión/Carrete). Sin datos para derivarla, cae a la declarada.
    if datos.get("sistema_riego") in ("Goteo", "Microaspersión"):
        pp_loc = calculos_riego.precipitacion_localizado(
            datos.get("caudal_emisor_lhr"), datos.get("distancia_hileras_m"),
            datos.get("espaciamiento_emisores_m"), datos.get("n_lineas_emisor"))
        if pp_loc:
            r["pp_localizado_mmhr"] = pp_loc["pp_mmhr"]
            r["pp_localizado_nlineas"] = pp_loc["n_lineas"]
            r["pp_localizado_asumio_1_linea"] = pp_loc["asumio_1_linea"]
            precip_efectiva = pp_loc["pp_mmhr"]
            precip_origen = "calculada (emisor y marco)"
    if precip_efectiva is not None:
        r["precipitacion_efectiva_mmhr"] = precip_efectiva
        r["precipitacion_efectiva_origen"] = precip_origen
    r.update(calculos_riego.verificacion_diseno_riego(
        db_mm_dia=r["db_mm"],
        db_diario_mm_dia=r.get("db_diario_mm"),
        superficie_ha=datos.get("superficie_riego_ha"),
        caudal_disponible_ls=datos.get("caudal_disponible_ls"),
        precipitacion_mmhr=precip_efectiva,
        horas_disponibles_dia=datos.get("horas_disponibles_dia"),
        volumen_acumulador_m3=datos.get("volumen_acumulador_m3"),
        n_posturas_ext=n_posturas_ext,
        posturas_dia_ext=posturas_dia_ext,
        dias_necesarios_ext=dias_necesarios_ext,
        es_fuente_superficial=_es_fuente_superficial(datos.get("tipo_fuente_agua")),
        fr_adj_dias=r.get("fr_adj_dias"),
        caudal_postura_ext=caudal_postura_ext,
        tiempo_postura_ext=tiempo_postura_ext,
        horas_disponibles_turno=datos.get("horas_disponibles_turno"),
        periodo_turno_dias=datos.get("periodo_turno_dias"),
    ))
    # Validación de ciclo: si el diseño tarda más días en completar las posturas/sectores que
    # la frecuencia de riego (Fr) que el propio diseño usa, no alcanza a regar a tiempo.
    if r.get("dias_necesarios") is not None and r.get("fr_adj_dias"):
        r["ciclo_riego_ok"] = r["dias_necesarios"] <= r["fr_adj_dias"]
    if kc_dt05:
        r["kc_dt05"] = kc_dt05
    if eficiencia_check:
        r["eficiencia_check"] = eficiencia_check
    if vib_check:
        r["vib_check"] = vib_check
    if postura_check:
        r["postura_check"] = postura_check
    if carrete_check:
        r["carrete_check"] = carrete_check
    return r


# Datos del chequeo FV anterior (cadena del Diseñador de Riego: día de diseño + HSP + cable) — ya no
# se piden en el Chequeo (ver `calculos_riego.verificacion_fv_anual`), pero los proyectos
# guardados antes los traen y siguen alimentando el .json del Diseñador de Riego
# (`exportar_disenador`), así que se CONSERVAN al guardar o re-extraer en vez de borrarlos.
_FV_CAMPOS_LEGADO = ("hbom", "hsp", "fp", "vmp", "imp", "ct", "temp", "einv", "vsis",
                     "dias_riego")


def _fv_preservar_legado(previo: dict, nuevo: dict) -> dict:
    previo = previo or {}
    for k in _FV_CAMPOS_LEGADO:
        if nuevo.get(k) is None and previo.get(k) is not None:
            nuevo[k] = previo[k]
    if previo.get("reporte_explorador") and not nuevo.get("reporte_explorador"):
        nuevo["reporte_explorador"] = previo["reporte_explorador"]
    cable = (previo.get("declarado") or {}).get("seccion_cable_mm2")
    if cable is not None:
        nuevo.setdefault("declarado", {})
        if nuevo["declarado"].get("seccion_cable_mm2") is None:
            nuevo["declarado"]["seccion_cable_mm2"] = cable
    return nuevo


def _fv_calculo(datos: dict):
    """Verificación fotovoltaica con la metodología del Dimensionamiento Fotovoltaico (app hermana):
    demanda mensual de la bomba contra la generación anual por kWp del Explorador Solar."""
    if not datos:
        return None
    decl = datos.get("declarado") or {}
    return calculos_riego.verificacion_fv_anual(
        pkw=datos.get("pkw"), adic=datos.get("adic"),
        horas_mensuales=datos.get("horas_mensuales"), gu_anual=datos.get("gu_anual"),
        kwp_declarado=decl.get("kwp_total"), n_paneles=decl.get("n_paneles"),
        wp=datos.get("wp"), gen_anual_declarada=decl.get("gen_anual_kwh"),
        dem_anual_declarada=decl.get("dem_anual_kwh"),
        cobertura_declarada_pct=decl.get("cobertura_pct"),
    ) or None


@app.get("/proyecto/{proyecto_id}/calculos", response_class=HTMLResponse)
async def pagina_calculos(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    verif = proyecto.get("verificacion_calculos", {})
    n_sistemas = _n_sistemas_proyecto(verif)

    agro_norm = _normalizar_verif_multisistema(verif.get("agronomico"), n_sistemas)
    agro_sistemas = [
        {"idx": i, "datos": s, "calc": _agronomico_calculo(s)}
        for i, s in enumerate(agro_norm["sistemas"])
    ]

    # El nombre del sistema de riego (Goteo/Aspersión/...) solo se extrae en Agronómico — se
    # reutiliza acá para el título de cada tarjeta Hidráulico (mismo orden/índice: sistema i de
    # Hidráulico es el mismo sistema físico que sistema i de Agronómico).
    hid_norm = _normalizar_verif_multisistema(verif.get("hidraulico"), n_sistemas, "tramos")
    hid_sistemas = []
    for i, s in enumerate(hid_norm["sistemas"]):
        tramos = list((s or {}).get("tramos") or [])[:N_TRAMOS_HIDRAULICOS]
        while len(tramos) < N_TRAMOS_HIDRAULICOS:
            tramos.append({})
        agro_i = agro_norm["sistemas"][i] if i < len(agro_norm["sistemas"]) else {}
        sistema_riego = agro_i.get("sistema_riego")
        hid_sistemas.append({
            "idx": i, "tramos": _tramos_con_calculo(tramos, agro_i), "sistema_riego": sistema_riego,
            "amt_declarada_m": (s or {}).get("amt_declarada_m"),
            "caudal_bombeo_ls": (s or {}).get("caudal_bombeo_ls"),
            "desnivel_m": (s or {}).get("desnivel_m"),
            "perdida_cabezal_m": (s or {}).get("perdida_cabezal_m"),
            "prof_bomba_m": (s or {}).get("prof_bomba_m"),
            "amt_calculada_m": calculos_riego.amt_calculada_m(
                calculos_riego.anotar_salidas_multiples(tramos, agro_i),
                (s or {}).get("desnivel_m"), (s or {}).get("perdida_cabezal_m"),
                agro_norm["sistemas"][i].get("presion_emisor_mca"), (s or {}).get("prof_bomba_m")),
        })
    fv = verif.get("energetico", {})

    # Archivos que "Extraer de los documentos" lee en cada sección (misma selección que la
    # extracción: tipos del grupo, solo la presentación vigente) — enlaces en un <details>.
    docs_proyecto = proyecto.get("documentos", [])
    docs_seccion = {g: [{"id": d.get("id"), "nombre": d.get("nombre_original") or d.get("filename") or "",
                         "excluido": not inc, "anterior": ant}
                        for d, ant, inc in _docs_seccion_calculos(proyecto, g, docs_proyecto)]
                    for g in ("agronomico", "hidraulico", "energetico")}
    return templates.TemplateResponse("calculos.html", {
        "request": request, "user": user, "proyecto": proyecto, "docs_seccion": docs_seccion,
        "costo_api": _costo_para_vista(proyecto),
        "n_sistemas": n_sistemas,
        "hid_sistemas": hid_sistemas,
        "hid_validado": hid_norm.get("validado"), "hid_fecha": hid_norm.get("fecha_validado"),
        "hid_por": hid_norm.get("validado_por"), "hid_fuente_docs": hid_norm.get("fuente_docs"),
        "tubos_catalogo": calculos_riego.TUBOS_CATALOGO,
        "agro_sistemas": agro_sistemas,
        "agro_validado": agro_norm.get("validado"), "agro_fecha": agro_norm.get("fecha_validado"),
        "agro_por": agro_norm.get("validado_por"), "agro_fuente_docs": agro_norm.get("fuente_docs"),
        "fv": fv, "fv_calc": _fv_calculo(fv),
        "fv_validado": fv.get("validado"), "fv_fecha": fv.get("fecha_validado"),
        "fv_por": fv.get("validado_por"), "fv_fuente_docs": fv.get("fuente_docs"),
    })


@app.post("/proyecto/{proyecto_id}/calculos/n-sistemas")
async def calculos_guardar_n_sistemas(request: Request, proyecto_id: str):
    """Selector ÚNICO de N° de sistemas de riego (1 o 2), compartido entre el Chequeo
    Agronómico y el Hidráulico — se guarda aparte, a nivel de verificacion_calculos, para que
    ambas tarjetas lean siempre el mismo valor y nunca queden desincronizadas."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    form = await request.form()
    n_sistemas = 2 if form.get("n_sistemas") == "2" else 1
    proyecto.setdefault("verificacion_calculos", {})
    proyecto["verificacion_calculos"]["n_sistemas"] = n_sistemas
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/calculos", status_code=302)


# Estados en que el proyecto sigue en su PRIMERA revisión: aún no hay respuesta del consultor, así
# que no puede existir una "presentación nueva" — dos archivos del mismo tipo subidos en días
# distintos son complementarios (bug real, dic-2026: el revisor subió al día siguiente otro
# documento clasificado como Diseño hidráulico y la memoria principal, del día anterior, quedó fuera
# de la extracción del Chequeo y de la lista de archivos).
ESTADOS_PRIMERA_PRESENTACION = {"", "En revisión", "Pendiente"}


def _docs_seccion_calculos(proyecto: dict, grupo: str, docs: list) -> list:
    """[(doc, anterior, incluido), ...] de una sección del Chequeo de cálculos, ordenados por fecha.
    `anterior`: el doc es de una presentación previa del mismo tipo (solo después de la primera
    revisión, ver ESTADOS_PRIMERA_PRESENTACION) — se lista igual, desmarcado por defecto, para que
    el revisor lo vea y pueda volver a incluirlo. `incluido`: lo que usa "Extraer"
    (vigentes menos `calculos_excluidos[grupo]`, más anteriores en `calculos_incluidos[grupo]`)."""
    todos = sorted(_documentos_para_verificacion(grupo, docs), key=lambda d: d.get("fecha_subida") or "")
    if (proyecto.get("estado") or "") in ESTADOS_PRIMERA_PRESENTACION:
        vigentes = {d.get("id") for d in todos}
    else:
        vigentes = {d.get("id") for d in _solo_version_vigente(todos)}
    excl = set((proyecto.get("calculos_excluidos") or {}).get(grupo) or [])
    forz = set((proyecto.get("calculos_incluidos") or {}).get(grupo) or [])
    res = []
    for d in todos:
        ant = d.get("id") not in vigentes
        res.append((d, ant, (d.get("id") in forz) if ant else (d.get("id") not in excl)))
    return res


def _docs_extraccion_calculos(proyecto: dict, grupo: str, docs: list) -> list:
    return [d for d, _ant, inc in _docs_seccion_calculos(proyecto, grupo, docs) if inc]


@app.post("/proyecto/{proyecto_id}/calculos/{grupo}/excluir")
async def calculos_excluir_documento(request: Request, proyecto_id: str, grupo: str):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    if grupo not in ("agronomico", "hidraulico", "energetico"):
        raise HTTPException(status_code=400)
    form = await request.form()
    doc_id = str(form.get("doc_id") or "")
    incluido = form.get("incluido") == "1"
    proyecto = await asyncio.to_thread(db.get_proyecto, proyecto_id)
    if not proyecto:
        raise HTTPException(status_code=404)
    if doc_id not in {d.get("id") for d in proyecto.get("documentos", [])}:
        raise HTTPException(status_code=400)
    anterior = any(d.get("id") == doc_id and ant
                   for d, ant, _inc in _docs_seccion_calculos(proyecto, grupo, proyecto.get("documentos", [])))
    # Vigente: se guarda la EXCLUSIÓN; presentación anterior: se guarda la INCLUSIÓN forzada.
    clave, agregar = ("calculos_incluidos", incluido) if anterior else ("calculos_excluidos", not incluido)
    dic = proyecto.setdefault(clave, {})
    lista = [i for i in (dic.get(grupo) or []) if i != doc_id]
    if agregar:
        lista.append(doc_id)
    dic[grupo] = lista
    await asyncio.to_thread(db.save_proyecto, proyecto)
    return JSONResponse({"ok": True})


@app.post("/proyecto/{proyecto_id}/calculos/hidraulico/extraer")
async def calculos_extraer_hidraulico(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    n_sistemas = _n_sistemas_proyecto(proyecto.get("verificacion_calculos", {}))
    documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))
    docs_grupo = _docs_extraccion_calculos(proyecto, "hidraulico", documentos_con_texto)
    acc_costo = iniciar_costo()
    datos = await _extraer_datos_hidraulicos(docs_grupo, n_sistemas=n_sistemas)
    # Copia FRESCA antes de aplicar: la extracción tarda decenas de segundos y en ese lapso pudo
    # terminar un análisis de ítem en segundo plano o el revisor guardar otra cosa — guardar la
    # copia cargada al inicio las pisaría (p. ej. observaciones recién generadas).
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    sistemas = datos.get("sistemas") or [{} for _ in range(n_sistemas)]
    proyecto.setdefault("verificacion_calculos", {})
    proyecto["verificacion_calculos"]["hidraulico"] = {
        "sistemas": sistemas, "validado": False, "fuente_docs": _fuente_docs_para_vista(docs_grupo),
    }
    _registrar_costo(proyecto, "chequeo", acc_costo)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/calculos", status_code=302)


@app.post("/proyecto/{proyecto_id}/calculos/hidraulico/guardar")
async def calculos_guardar_hidraulico(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    n_sistemas = _n_sistemas_proyecto(proyecto.get("verificacion_calculos", {}))
    form = await request.form()
    sistemas = []
    for si in range(n_sistemas):
        sp = f"s{si}_"
        tramos = []
        for i in range(N_TRAMOS_HIDRAULICOS):
            nombre = (form.get(f"{sp}t{i}_nombre") or "").strip()
            q = _num_form(form, f"{sp}t{i}_caudal")
            d = _num_form(form, f"{sp}t{i}_diametro")
            if not nombre and not q and not d:
                continue
            tramos.append({
                "nombre": nombre or f"Tramo {i+1}",
                "caudal_ls": q, "diametro_mm": d,
                "longitud_m": _num_form(form, f"{sp}t{i}_longitud"),
                "material": (form.get(f"{sp}t{i}_material") or "").strip() or None,
                "velocidad_declarada_ms": _num_form(form, f"{sp}t{i}_vel_declarada"),
                "hf_declarada_mca": _num_form(form, f"{sp}t{i}_hf_declarada"),
                "n_salidas_declarado": _num_form(form, f"{sp}t{i}_n_salidas_decl"),
                "f_salidas_declarado": _num_form(form, f"{sp}t{i}_f_salidas_decl"),
                "es_llenado": form.get(f"{sp}t{i}_llenado_chk") == "on",
            })
        sistemas.append({
            "tramos": tramos,
            "amt_declarada_m": _num_form(form, f"{sp}amt_declarada"),
            "caudal_bombeo_ls": _num_form(form, f"{sp}caudal_bombeo"),
            "desnivel_m": _num_form(form, f"{sp}desnivel"),
            "perdida_cabezal_m": _num_form(form, f"{sp}perdida_cabezal"),
            "prof_bomba_m": _num_form(form, f"{sp}prof_bomba"),
        })

    validado = form.get("validar") == "on"
    proyecto.setdefault("verificacion_calculos", {})
    # `fuente_docs` NO se pierde al guardar a mano — el revisor puede corregir un campo puntual
    # sin que eso invalide de qué documento salió el resto de los datos (reportado sep-2026: el
    # mensaje "Datos extraídos de..." desaparecía con cada "Guardar").
    fuente_docs_previo = (proyecto["verificacion_calculos"].get("hidraulico") or {}).get("fuente_docs")
    proyecto["verificacion_calculos"]["hidraulico"] = {
        "sistemas": sistemas, "validado": validado,
        "fecha_validado": _ahora().isoformat() if validado else None,
        "validado_por": user["nombre"] if validado else None,
        "fuente_docs": fuente_docs_previo,
    }
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/calculos", status_code=302)


def _fecha_disenador() -> str:
    """Fecha/hora actual en el formato del Diseñador de Riego: 'dd-mm-aaaa, h:mm:ss a.m./p.m.'."""
    now = _ahora()
    ampm = "a.m." if now.hour < 12 else "p.m."
    h12 = now.hour % 12 or 12
    return f"{now.day:02d}-{now.month:02d}-{now.year}, {h12}:{now.minute:02d}:{now.second:02d} {ampm}"


# ── Normalización de un sistema para la Memoria de Cálculo ──────────────────────
# Estas listas y `_normalizar_sistema_informe` las comparten las DOS memorias (la completa,
# `/calculos/informe`, y la de un sistema, `/calculos/informe/{idx}`). Antes el bloque entero
# estaba copiado en las dos rutas: agregar un campo obligaba a editar ambas listas y olvidar una
# dejaba ese campo roto en solo uno de los dos informes, sin error visible.
_CAMPOS_AGRO_INFORME = (
    "tipo_aspersion", "n_aspersores_total",
    "cultivo", "cc_pct", "pmp_pct", "da", "prof_radicular_cm", "factor_agotamiento_pct",
    "kc", "eto_dia_mm", "eficiencia_pct", "presion_emisor_mca", "caudal_emisor_lhr",
    "distancia_hileras_m", "espaciamiento_emisores_m", "n_lineas_emisor",
    "superficie_riego_ha", "caudal_disponible_ls", "horas_disponibles_turno", "periodo_turno_dias",
    "tipo_fuente_agua", "precipitacion_sistema_mmhr",
    "horas_disponibles_dia", "volumen_acumulador_m3", "vib_mmhr", "humedad_aprovechable_mm",
    "caudal_aspersor_m3h", "caudal_canon_m3h",
    "margen_sobredimensionamiento_pct", "radio_alcance_m", "velocidad_viento_ms",
    "longitud_franja_m", "ancho_potrero_m", "velocidad_avance_mh", "tiempo_cambio_postura_hr", "angulo_sector_deg",
)
_CAMPOS_DECLARADO_INFORME = (
    "dn_mm", "fr_dias", "db_mm", "caudal_diseno_ls", "tiempo_riego_hr", "n_sectores",
    "pluviometria_mmhr",
)
_CAMPOS_CALC_INFORME = (
    "etc_mm_dia", "ad_mm", "dn_mm", "fr_dias", "fr_adj_dias", "dn_adj_mm", "db_mm",
    "db_diario_mm", "demanda_ls_ha", "superficie_segura_ha", "tiempo_riego_hr", "n_sectores",
    "tiempo_total_dia_hr", "caudal_operacion_ls", "v_requerido_dia_l", "v_fuente_dia_l",
    "volumen_minimo_estanque_l", "acumulador_ok", "delta_q_estanque_ls", "autonomia_estanque_hr",
    "tiempo_llenado_estanque_hr", "caudal_estanque_ls", "q_requerido_total_ls",
    "dias_necesarios", "diferencia_caudal_operacion_pct", "v_ciclo_l",
    "precipitacion_efectiva_mmhr", "precipitacion_efectiva_origen",
    "pp_localizado_mmhr", "pp_localizado_nlineas", "pp_localizado_asumio_1_linea",
    "ad_origen", "ha_declarada_dif_pct",
    "tiempo_total_ciclo_hr", "horas_disponibles_ciclo_hr",
)
_CAMPOS_TRAMO_INFORME = (
    "nombre", "caudal_ls", "diametro_mm", "longitud_m", "material",
    "velocidad_declarada_ms", "hf_declarada_mca", "n_salidas_declarado", "f_salidas_declarado",
)


def _rellenar_none(d: dict, claves) -> dict:
    for k in claves:
        d.setdefault(k, None)
    return d


def _normalizar_sistema_informe(agro: dict, tramos_raw: list) -> tuple:
    """Deja un sistema listo para los templates de Memoria de Cálculo. Muta `agro` (ambas rutas
    le pasan una copia) y devuelve `(calc, tramos)`.

    Varios de estos dicts son ADITIVOS por diseño (`calculos_riego.py`, y los datos "en bruto"
    recién extraídos por la IA, aún sin pasar por "Guardar"): una clave que no se pudo calcular
    o extraer queda AUSENTE del dict, no en None — correcto para el resto de la app (que solo
    lee con `.get()` en Python o la ignora en JS), pero en Jinja `dict.clave_ausente` devuelve
    `Undefined`, y `Undefined is not none` da `True` (mismo bug ya documentado para
    `fila-acumulador` en calculos.html) — rompería cada `{% if x is not none %}` de estos
    informes, que SÍ leen estos campos directo en el servidor (a diferencia de calculos.html, que
    los deja en "—" y los rellena por JS). Se normaliza acá, una sola vez por dict, en vez de
    repetir la trampa en cada condicional del template.

    Lo que NO se normaliza, a propósito:
    • `cabe_en_horas_disponibles` y `balance_diario_ok` — el template los distingue con
      `is defined` (¿se pudo verificar, o faltaban horas_disponibles_dia/caudal_disponible_ls?),
      no con `is not none`. Rellenarlos a None haría que "no se pudo verificar" se viera igual
      que "no cumple" (None es falsy): un falso positivo de incumplimiento sin datos reales.
    • `vib_supera_pp` / `vib_cumple_minimo_inia` de `carrete_check` — mismo caso: el template
      pregunta `is defined` (¿se declaró VIB?), así que "no se declaró VIB" pasaría a verse como
      "VIB no cumple".
    • `angulo_sector_fuera_rango` de `carrete_check` — mismo caso: su ausencia significa "dentro
      de rango o no declarado", no "fuera de rango".
    • `acumulador_requerido` (ago-2026) — mismo caso: solo se calcula si hay caudal de operación
      Y caudal disponible; su ausencia es "no se pudo evaluar", no "no requerido".
    • `ciclo_riego_ok` (ago-2026) — mismo caso: solo se calcula si hay `dias_necesarios` Y `Fr`
      (Aspersión/Carrete con horas disponibles declaradas); su ausencia es "no se pudo evaluar
      el ciclo", no "el ciclo no calza".
    • `cabe_en_ciclo_ok` (ago-2026) — mismo caso: solo se calcula si hay `horas_disponibles_dia`
      Y `fr_adj_dias`; es el chequeo PRIMARIO ciclo-completo-vs-horas-disponibles-del-ciclo (ver
      docstring de `verificacion_diseno_riego`) — corrige el caso degenerado en que ni una
      postura cabe en un día (`posturas_dia_ext == 0`), donde antes `cabe_en_horas_disponibles`
      comparaba erróneamente el ciclo completo contra UN día.
    • `posible_inversion_unidad` de `postura_check` (ago-2026) — mismo caso: solo se calcula si
      hay caudal de aspersor, N° de aspersores Y un caudal declarado para comparar; su ausencia
      es "no se pudo evaluar", no "no hay inversión de unidad".
    • `posible_caudal_agregado_no_individual` de `postura_check` (ago-2026) — mismo caso: solo se
      calcula junto con `posible_inversion_unidad` (mismos tres datos), son mutuamente excluyentes
      (dos diagnósticos distintos del mismo síntoma); su ausencia tampoco es "no hay problema".
    • `posible_unidad_da_kgm3` de `calc` (capa única, vía `cadena_agronomica()`) y de cada capa Y
      del total en `calc.capas_suelo_calc` (desglose por capas, vía `ad_por_capas()`) — ago-2026,
      mismo caso: solo se calcula si Da está fuera del rango físico plausible de un suelo real
      (`DA_MAX_PLAUSIBLE` en `calculos_riego.py`); su ausencia es "Da normal", no "no se pudo
      evaluar" — a diferencia de los otros casos de esta lista, PODRÍA parecer semánticamente
      igual a False, pero se deja igual con `is defined` por consistencia con el resto de estos
      diagnósticos de coherencia y para no arriesgar un futuro cambio de criterio.
    • `capas_suelo_calc` — su ausencia es justamente la señal de que el sistema NO usa desglose
      por capas y el AD sale de CC/PMP/Da/Prof. uniformes.
    """
    _rellenar_none(agro, _CAMPOS_AGRO_INFORME)
    if isinstance(agro.get("declarado"), dict):
        _rellenar_none(agro["declarado"], _CAMPOS_DECLARADO_INFORME)

    calc = _agronomico_calculo(agro) or {}
    _rellenar_none(calc, _CAMPOS_CALC_INFORME)
    if calc.get("postura_check"):
        _rellenar_none(calc["postura_check"], ("tiempo_postura_hr", "posturas_dia", "dias_necesarios",
                                                "q_postura_literal_ls", "q_postura_reinterpretado_ls",
                                                "caudal_postura_ls", "caudal_aspersor_reconstruido_m3h",
                                                "q_necesario_ls", "equipo_cubre_demanda",
                                                "cobertura_total", "traslado_hr",
                                                "n_aspersores_requeridos", "aspersores_cubren_ok"))
    if calc.get("carrete_check"):
        # ago-2026: diseno_carrete() es ADITIVO (cada clave puede faltar si no llegó el dato que
        # necesita, típicamente la velocidad del viento) — hay que rellenar TODAS las que la
        # Memoria lee con `is not none`/`val()`, no solo posturas_dia/dias_necesarios. Quedan
        # afuera a propósito vib_supera_pp/vib_cumple_minimo_inia (ver docstring de esta función).
        _rellenar_none(calc["carrete_check"], (
            "q_diseno_m3h", "q_diseno_ls", "d_mojado_m", "espaciamiento_franjas_m",
            "pluviometria_mmhr", "superficie_postura_ha", "n_posturas", "tiempo_postura_hr",
            "posturas_dia", "dias_necesarios", "angulo_sector_deg", "angulo_sector_declarado",
            "trd_supera_24h", "q_necesario_ls", "q_catalogo_ls", "equipo_cubre_demanda",
            "superficie_por_dia_ha", "superficie_maxima_cubrible_ha", "cubre_superficie",
        ))

    tramos = _tramos_con_calculo(tramos_raw, agro)
    for t in tramos:
        _rellenar_none(t, _CAMPOS_TRAMO_INFORME)
    return calc, tramos


@app.get("/proyecto/{proyecto_id}/calculos/informe")
async def informe_calculo_completo(request: Request, proyecto_id: str):
    """Memoria de cálculo completa del proyecto: todos los sistemas de riego + FV en un solo informe."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    verif = proyecto.get("verificacion_calculos", {})
    n_sistemas = _n_sistemas_proyecto(verif)
    agro_norm = _normalizar_verif_multisistema(verif.get("agronomico"), n_sistemas)
    hid_norm  = _normalizar_verif_multisistema(verif.get("hidraulico"),  n_sistemas, "tramos")

    sistemas = []
    for i in range(n_sistemas):
        agro = dict(agro_norm["sistemas"][i])
        hid_s = hid_norm["sistemas"][i] if i < len(hid_norm["sistemas"]) else {}
        tramos_raw = list((hid_s or {}).get("tramos") or [])[:N_TRAMOS_HIDRAULICOS]

        calc, tramos = _normalizar_sistema_informe(agro, tramos_raw)
        sistemas.append({
            "idx": i,
            "sistema_riego": agro.get("sistema_riego"),
            "agro": agro, "calc": calc, "tramos": tramos,
            "amt_declarada_m": (hid_s or {}).get("amt_declarada_m"),
            "caudal_bombeo_ls": (hid_s or {}).get("caudal_bombeo_ls"),
            "desnivel_m": (hid_s or {}).get("desnivel_m"),
            "perdida_cabezal_m": (hid_s or {}).get("perdida_cabezal_m"),
            "prof_bomba_m": (hid_s or {}).get("prof_bomba_m"),
            "amt_calculada_m": calculos_riego.amt_calculada_m(
                calculos_riego.anotar_salidas_multiples(tramos_raw, agro), (hid_s or {}).get("desnivel_m"), (hid_s or {}).get("perdida_cabezal_m"),
                agro.get("presion_emisor_mca"), (hid_s or {}).get("prof_bomba_m")),
        })

    fv = verif.get("energetico") or {}
    fv_calc = _fv_calculo(fv) or {}

    # Metodología del consultor para el informe completo
    mc_completo = (verif.get("metodologia_consultor") or {}).get("completo") or {}
    mc_sistemas = mc_completo.get("sistemas") or []
    mc_fv_raw   = mc_completo.get("fv") or {}
    # Preparar mc por sistema (normalizado igual que en informe individual)
    mc_por_sistema = []
    for i in range(n_sistemas):
        mc_raw = mc_sistemas[i] if i < len(mc_sistemas) else None
        mc = None
        if mc_raw and mc_raw.get("conceptos"):
            mc = {k: {"formula": (mc_raw["conceptos"].get(k) or {}).get("formula"),
                       "resultado": (mc_raw["conceptos"].get(k) or {}).get("resultado")}
                  for k, _ in CONCEPTOS_METODOLOGIA}
        mc_por_sistema.append(mc)
    mc_fv = None
    if mc_fv_raw.get("conceptos"):
        mc_fv = {k: {"formula": (mc_fv_raw["conceptos"].get(k) or {}).get("formula"),
                      "resultado": (mc_fv_raw["conceptos"].get(k) or {}).get("resultado")}
                 for k, _ in CONCEPTOS_METODOLOGIA_FV}

    return templates.TemplateResponse("informe_calculo_completo.html", {
        "request": request, "proyecto": proyecto,
        "n_sistemas": n_sistemas, "sistemas": sistemas,
        "fv": fv, "fv_calc": fv_calc,
        "mc_por_sistema": mc_por_sistema,
        "mc_fv": mc_fv,
        "mc_fecha": mc_completo.get("fecha", "")[:10] if mc_completo else None,
        "CONCEPTOS_METODOLOGIA": CONCEPTOS_METODOLOGIA,
        "CONCEPTOS_METODOLOGIA_FV": CONCEPTOS_METODOLOGIA_FV,
        "fecha_informe": _ahora().strftime("%d/%m/%Y"),
        "costo_api": _costo_para_vista(proyecto),
    })


@app.get("/proyecto/{proyecto_id}/calculos/informe/{idx}")
async def informe_calculo(request: Request, proyecto_id: str, idx: int):
    """Memoria de cálculo explicada, paso a paso, del sistema de riego `idx` — página aparte
    (pestaña nueva, mismo patrón que "Exportar para el Diseñador"), pensada para auditar de un
    vistazo lo que YA calculó/verificó el Chequeo de Cálculos, con la fórmula y una explicación
    breve en cada paso. No hace ninguna extracción ni cálculo nuevo — reutiliza exactamente los
    mismos datos guardados y las mismas funciones (`_agronomico_calculo`, `_tramos_con_calculo`)
    que ya alimentan la tabla de `calculos.html`, así nunca puede mostrar un número distinto al
    que efectivamente usó el análisis."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    verif = proyecto.get("verificacion_calculos", {})
    n_sistemas = _n_sistemas_proyecto(verif)
    agro_norm = _normalizar_verif_multisistema(verif.get("agronomico"), n_sistemas)
    if idx < 0 or idx >= len(agro_norm["sistemas"]):
        raise HTTPException(status_code=404, detail="Sistema no válido")

    agro = dict(agro_norm["sistemas"][idx])
    hid_norm = _normalizar_verif_multisistema(verif.get("hidraulico"), n_sistemas, "tramos")
    tramos_raw = list((hid_norm["sistemas"][idx] if idx < len(hid_norm["sistemas"]) else {}).get("tramos") or [])[:N_TRAMOS_HIDRAULICOS]
    hid_sistema = hid_norm["sistemas"][idx] if idx < len(hid_norm["sistemas"]) else {}

    calc, tramos = _normalizar_sistema_informe(agro, tramos_raw)

    # Metodología del consultor (ver "Comparar con la metodología del consultor", más abajo) —
    # guardada aparte de `verificacion_calculos.agronomico`/`hidraulico` porque es un dato de otra
    # naturaleza (texto libre citado del expediente, no un número recalculable) y porque se genera
    # bajo demanda, no en cada revisión. `mc_sistema` es None si el revisor todavía no lo pidió.
    mc_sistemas = (verif.get("metodologia_consultor") or {}).get("sistemas") or []
    mc_guardado = mc_sistemas[idx] if idx < len(mc_sistemas) else None
    mc = None
    if mc_guardado and mc_guardado.get("conceptos"):
        mc = dict(mc_guardado["conceptos"])
        for k, _ in CONCEPTOS_METODOLOGIA:
            c = mc.get(k) or {}
            mc[k] = {"formula": c.get("formula"), "resultado": c.get("resultado")}

    fv = verif.get("energetico") or {}
    fv_calc = _fv_calculo(fv) or {}

    return templates.TemplateResponse("informe_calculo.html", {
        "request": request, "proyecto": proyecto,
        "idx": idx, "n_sistemas": n_sistemas,
        "sistema_riego": agro.get("sistema_riego"),
        "agro": agro, "calc": calc,
        "tramos": tramos,
        "amt_declarada_m": (hid_sistema or {}).get("amt_declarada_m"),
        "caudal_bombeo_ls": (hid_sistema or {}).get("caudal_bombeo_ls"),
        "desnivel_m": (hid_sistema or {}).get("desnivel_m"),
        "perdida_cabezal_m": (hid_sistema or {}).get("perdida_cabezal_m"),
        "prof_bomba_m": (hid_sistema or {}).get("prof_bomba_m"),
        "amt_calculada_m": calculos_riego.amt_calculada_m(
            calculos_riego.anotar_salidas_multiples(tramos_raw, agro), (hid_sistema or {}).get("desnivel_m"), (hid_sistema or {}).get("perdida_cabezal_m"),
            agro.get("presion_emisor_mca"), (hid_sistema or {}).get("prof_bomba_m")),
        "fv": fv, "fv_calc": fv_calc,
        "fecha_informe": _ahora().strftime("%d/%m/%Y"),
        "mc": mc, "mc_fecha": (mc_guardado or {}).get("fecha"),
        "costo_api": _costo_para_vista(proyecto),
    })


@app.post("/proyecto/{proyecto_id}/calculos/informe/{idx}/metodologia-consultor")
async def extraer_metodologia_consultor_route(request: Request, proyecto_id: str, idx: int):
    """Botón "Comparar con la metodología del consultor" de la Memoria de cálculo explicada —
    a diferencia del resto del informe (Python puro, gratis), ESTA acción sí llama a la IA
    (Sonnet 5, sin caché — es una acción puntual, no repetida 19 veces como el resto del
    análisis) para leer el expediente y ver si el consultor MUESTRA su propio cálculo (fórmula,
    no solo el resultado) para cada concepto. Por eso es un botón explícito, nunca automática, y
    el resultado se GUARDA (no se vuelve a pagar en cada recarga de la página — el revisor puede
    volver a pedirlo a mano si sube documentos nuevos)."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    verif = proyecto.get("verificacion_calculos", {})
    n_sistemas = _n_sistemas_proyecto(verif)
    agro_norm = _normalizar_verif_multisistema(verif.get("agronomico"), n_sistemas)
    if idx < 0 or idx >= len(agro_norm["sistemas"]):
        raise HTTPException(status_code=404, detail="Sistema no válido")
    sistema_riego = agro_norm["sistemas"][idx].get("sistema_riego")

    documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))
    docs_grupo = _documentos_para_verificacion("hidraulico", documentos_con_texto)
    acc_costo = iniciar_costo()
    # Devuelve una lista (un dict por sistema); acá se pide uno solo.
    conceptos = (await extraer_metodologia_consultor(docs_grupo, [sistema_riego]))[0]

    # Copia fresca tras la IA — no pisar lo guardado mientras se extraía.
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    proyecto.setdefault("verificacion_calculos", {})
    mc_bloque = proyecto["verificacion_calculos"].setdefault("metodologia_consultor", {})
    sistemas_mc = list(mc_bloque.get("sistemas") or [])
    while len(sistemas_mc) <= idx:
        sistemas_mc.append(None)
    sistemas_mc[idx] = {"conceptos": conceptos, "fecha": _ahora().isoformat()}
    mc_bloque["sistemas"] = sistemas_mc
    _registrar_costo(proyecto, "chequeo", acc_costo)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/calculos/informe/{idx}", status_code=302)


@app.post("/proyecto/{proyecto_id}/calculos/informe/metodologia-completa")
async def extraer_metodologia_completa_route(request: Request, proyecto_id: str):
    """Extrae la metodología del consultor para TODOS los sistemas + FV en una sola operación,
    para el informe completo. Guarda en metodologia_consultor.completo."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    verif = proyecto.get("verificacion_calculos", {})
    n_sistemas = _n_sistemas_proyecto(verif)
    agro_norm = _normalizar_verif_multisistema(verif.get("agronomico"), n_sistemas)
    documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))
    docs_hidraulicos = _documentos_para_verificacion("hidraulico", documentos_con_texto)
    docs_fv = _documentos_para_verificacion("energetico", documentos_con_texto)

    acc_costo = iniciar_costo()

    # DOS llamadas en total, no una por sistema: los sistemas de riego comparten el mismo pool de
    # documentos hidráulicos, así que van juntos en una sola extracción (ver la nota de costo en
    # `extraer_metodologia_consultor`); el FV usa otros documentos, así que sí necesita la suya.
    # Ambas en paralelo — no se esperan entre sí.
    nombres_sistemas = [
        agro_norm["sistemas"][i].get("sistema_riego") if i < len(agro_norm["sistemas"]) else None
        for i in range(n_sistemas)
    ]
    conceptos_por_sistema, conceptos_fv = await asyncio.gather(
        extraer_metodologia_consultor(docs_hidraulicos, nombres_sistemas),
        extraer_metodologia_fv(docs_fv),
    )

    ahora = _ahora().isoformat()
    sistemas_mc = [{"conceptos": c, "fecha": ahora} for c in conceptos_por_sistema]
    fv_mc = {"conceptos": conceptos_fv, "fecha": ahora}

    proyecto.setdefault("verificacion_calculos", {})
    mc = proyecto["verificacion_calculos"].setdefault("metodologia_consultor", {})
    mc["completo"] = {"sistemas": sistemas_mc, "fv": fv_mc, "fecha": _ahora().isoformat()}
    _registrar_costo(proyecto, "chequeo", acc_costo)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/calculos/informe", status_code=302)


@app.get("/proyecto/{proyecto_id}/calculos/exportar-disenador")
async def exportar_para_disenador_todo(request: Request, proyecto_id: str):
    """Descarga un .json con TODOS los sistemas del proyecto en formato Diseñador de Riego.
    Si hay 1 sistema exportable → JSON simple; si hay 2 → array JSON. El Diseñador
    soporta arrays: importa todos los sistemas de una sola vez."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    verif = proyecto.get("verificacion_calculos", {})
    n_sistemas = _n_sistemas_proyecto(verif)
    agro_norm = _normalizar_verif_multisistema(verif.get("agronomico"), n_sistemas)
    hid_norm = _normalizar_verif_multisistema(verif.get("hidraulico"), n_sistemas, "tramos")
    fv = verif.get("energetico", {})
    resumen = dict(proyecto.get("resumen", {}))
    for k in ("coord_n", "coord_e"):
        num = _parse_coord_numero(resumen.get(k))
        if num is not None:
            resumen[k] = int(num) if float(num).is_integer() else num

    fecha = _fecha_disenador()
    exportados = []
    for idx in range(n_sistemas):
        sistema_agro = agro_norm["sistemas"][idx] if idx < len(agro_norm["sistemas"]) else {}
        hid_sistema = hid_norm["sistemas"][idx] if idx < len(hid_norm["sistemas"]) else {}
        tramos_hid = (hid_sistema or {}).get("tramos", [])
        nombre_sistema = (sistema_agro or {}).get("sistema_riego")
        data = exportar_disenador.construir(
            sistema_agro, tramos_hid, fv, resumen, proyecto, nombre_sistema, fecha,
            hid_sistema=hid_sistema)
        if data:
            exportados.append(data)

    if not exportados:
        return RedirectResponse(
            url=f"/proyecto/{proyecto_id}/calculos?export_sin_sistema=1", status_code=302)

    contenido = json.dumps(exportados[0] if len(exportados) == 1 else exportados,
                           ensure_ascii=False, indent=2)
    codigo = (proyecto.get("codigo_sep", "") or "").replace("/", "-").replace(" ", "")
    filename = f"DR_{codigo}.json"
    return Response(content=contenido, media_type="application/json",
                    headers={"Content-Disposition": _content_disposition("attachment", filename)})


@app.get("/proyecto/{proyecto_id}/calculos/exportar-disenador/{idx}")
async def exportar_para_disenador(request: Request, proyecto_id: str, idx: int):
    """Descarga un .json con el formato del Diseñador de Riego, armado con los datos GUARDADOS del
    Chequeo de Cálculos del sistema `idx`. Solo exporta lo que Revisor tiene (no inventa). Si el
    sistema no está declarado como uno de los cuatro exportables, vuelve al Chequeo con un aviso."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    verif = proyecto.get("verificacion_calculos", {})
    n_sistemas = _n_sistemas_proyecto(verif)
    agro_norm = _normalizar_verif_multisistema(verif.get("agronomico"), n_sistemas)
    hid_norm = _normalizar_verif_multisistema(verif.get("hidraulico"), n_sistemas, "tramos")
    if idx < 0 or idx >= len(agro_norm["sistemas"]):
        raise HTTPException(status_code=404, detail="Sistema no válido")

    sistema_agro = agro_norm["sistemas"][idx]
    nombre_sistema = (sistema_agro or {}).get("sistema_riego")
    hid_sistema = hid_norm["sistemas"][idx] if idx < len(hid_norm["sistemas"]) else {}
    tramos_hid = (hid_sistema or {}).get("tramos", [])
    fv = verif.get("energetico", {})
    # La UTM del Resumen puede venir en notación chilena de miles ("5.946.762"); el input
    # type="number" del Diseñador solo acepta un número plano, así que se normaliza aquí.
    resumen = dict(proyecto.get("resumen", {}))
    for k in ("coord_n", "coord_e"):
        num = _parse_coord_numero(resumen.get(k))
        if num is not None:
            resumen[k] = int(num) if float(num).is_integer() else num

    data = exportar_disenador.construir(
        sistema_agro, tramos_hid, fv, resumen, proyecto, nombre_sistema, _fecha_disenador(),
        hid_sistema=hid_sistema)
    if not data:
        return RedirectResponse(
            url=f"/proyecto/{proyecto_id}/calculos?export_sin_sistema=1", status_code=302)

    contenido = json.dumps(data, ensure_ascii=False, indent=2)
    codigo = (proyecto.get("codigo_sep", "") or "").replace("/", "-").replace(" ", "")
    # Nombre de archivo sin tildes/ñ ni espacios (el header Content-Disposition es ASCII-safe;
    # el __name interno del JSON sí conserva la tilde, es contenido, no header).
    sis_ascii = (unicodedata.normalize("NFKD", nombre_sistema)
                 .encode("ascii", "ignore").decode("ascii"))
    filename = f"DR_{sis_ascii}_{codigo}.json".replace(" ", "_")
    return Response(content=contenido, media_type="application/json",
                    headers={"Content-Disposition": _content_disposition("attachment", filename)})


@app.get("/proyecto/{proyecto_id}/calculos/exportar-revisor-fv")
async def exportar_para_revisor_fv(request: Request, proyecto_id: str):
    """Descarga un .json en el formato del Dimensionamiento Fotovoltaico (dimensionamiento_fotovoltaico_v26.html).
    Exporta SOLO lo que declara el consultor en el expediente (extraído o ingresado a mano en
    el Chequeo de Cálculos) — nunca los valores que recalcula la app, para no reemplazar el
    dato del proyecto por el criterio de Revisor CNR."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    verif = proyecto.get("verificacion_calculos", {})
    fv = verif.get("energetico") or {}
    declarado = fv.get("declarado") or {}

    # Caudal de diseño de la bomba: ya se declara/extrae en el Chequeo Agronómico
    # (agro.declarado.caudal_diseno_ls, comparado ahí contra el caudal de operación calculado).
    # El Dimensionamiento FV v26 lo usa como un solo valor para todo el proyecto (una bomba) — con 2
    # sistemas de riego se toma el MAYOR de los declarados: es el que más exige a la bomba.
    n_sistemas = _n_sistemas_proyecto(verif)
    agro_norm = _normalizar_verif_multisistema(verif.get("agronomico"), n_sistemas)
    caudales_diseno = [(s.get("declarado") or {}).get("caudal_diseno_ls")
                        for s in agro_norm["sistemas"]]
    caudales_diseno = [c for c in caudales_diseno if c is not None]
    caudal_diseno_ls = max(caudales_diseno) if caudales_diseno else None

    # Tipo de generación: Dimensionamiento FV usa "ongrid"/"offgrid"/"offgridbat"; Revisor CNR usa
    # "ongrid"/"aislado"/"aislado_bat".
    conexion_cnr = (fv.get("conexion") or "aislado").lower()
    tipo_gen = {"ongrid": "ongrid", "aislado_bat": "offgridbat"}.get(conexion_cnr, "offgrid")

    doc = {"formato": "riego-cnr-proyecto", "version": 1, "app": "revision-fv-riego",
           "generadoEn": _ahora().isoformat(), "bombeo": {}, "fotovoltaico": {}}

    pkw = fv.get("pkw")
    if pkw is not None:
        doc["bombeo"]["potenciaKW"] = pkw

    adic = fv.get("adic")
    if adic is not None:
        doc["bombeo"]["consumosAdicionalesPct"] = adic

    if caudal_diseno_ls is not None:
        doc["bombeo"]["caudalDisenoLs"] = caudal_diseno_ls

    horas_mensuales = fv.get("horas_mensuales")
    if horas_mensuales and any(h is not None for h in horas_mensuales):
        doc["bombeo"]["horasRiegoDiarias"] = [h if h is not None else 0 for h in horas_mensuales]

    doc["fotovoltaico"]["tipoGeneracion"] = tipo_gen
    doc["fotovoltaico"]["mesCritico"] = "auto"

    wp = fv.get("wp")
    if wp is not None:
        doc["fotovoltaico"]["potenciaPanelWp"] = wp

    n_paneles = declarado.get("n_paneles")
    if n_paneles is not None:
        doc["fotovoltaico"]["numPaneles"] = n_paneles

    kwp_total = declarado.get("kwp_total")
    if kwp_total is not None:
        doc["fotovoltaico"]["potenciaPropuestaKWp"] = kwp_total

    banco_kwh = declarado.get("banco_baterias_kwh")
    if banco_kwh is not None:
        doc["fotovoltaico"]["bancoBateriasKWh"] = banco_kwh

    # Datos del Chequeo que el Dimensionamiento FV (v26) todavía no tiene como campo propio — el perfil solar
    # horario del predio se importa DENTRO de esa app desde el Explorador Solar, y su importador
    # ignora las claves que no conoce. Van bajo una clave propia para no perderlos al compartir el
    # archivo y para contrastarlos con el resultado de esa app (cobertura anual, %P del ITT-02).
    extra_cnr = {}
    gu_export = fv.get("gu_anual")
    if gu_export is None and declarado.get("gen_anual_kwh") and declarado.get("kwp_total"):
        # Misma derivación por defecto que el Chequeo (`verificacion_fv_anual`): generación anual
        # declarada / kWp declarado.
        gu_export = round(declarado["gen_anual_kwh"] / declarado["kwp_total"], 1)
    if gu_export is not None:
        extra_cnr["generacionEspecificaAnualKWhKWp"] = gu_export
    if declarado.get("gen_anual_kwh") is not None:
        extra_cnr["generacionAnualDeclaradaKWh"] = declarado["gen_anual_kwh"]
    if declarado.get("dem_anual_kwh") is not None:
        extra_cnr["demandaAnualDeclaradaKWh"] = declarado["dem_anual_kwh"]
    if declarado.get("cobertura_pct") is not None:
        extra_cnr["coberturaDeclaradaPct"] = declarado["cobertura_pct"]
    if extra_cnr:
        doc["revisorCNR"] = extra_cnr

    # Validación mínima: debe haber al menos potencia de bomba o kWp propuesto declarado.
    if not doc["bombeo"].get("potenciaKW") and not doc["fotovoltaico"].get("potenciaPropuestaKWp"):
        return RedirectResponse(
            url=f"/proyecto/{proyecto_id}/calculos?revisor_fv_sin_datos=1", status_code=302)

    contenido = json.dumps(doc, ensure_ascii=False, indent=2)
    codigo = (proyecto.get("codigo_sep", "") or "").replace("/", "-").replace(" ", "")
    filename = f"FV_{codigo}.json" if codigo else "FV_proyecto.json"
    return Response(content=contenido, media_type="application/json",
                    headers={"Content-Disposition": _content_disposition("attachment", filename)})


@app.post("/proyecto/{proyecto_id}/calculos/agronomico/extraer")
async def calculos_extraer_agronomico(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    n_sistemas = _n_sistemas_proyecto(proyecto.get("verificacion_calculos", {}))
    documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))
    docs_grupo = _docs_extraccion_calculos(proyecto, "agronomico", documentos_con_texto)
    acc_costo = iniciar_costo()
    datos = await _extraer_datos_agronomicos(docs_grupo, n_sistemas=n_sistemas)
    # Copia FRESCA antes de aplicar: la extracción tarda decenas de segundos y en ese lapso pudo
    # terminar un análisis de ítem en segundo plano o el revisor guardar otra cosa — guardar la
    # copia cargada al inicio las pisaría (p. ej. observaciones recién generadas).
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    sistemas = datos.get("sistemas") or [{} for _ in range(n_sistemas)]
    proyecto.setdefault("verificacion_calculos", {})
    proyecto["verificacion_calculos"]["agronomico"] = {
        "sistemas": sistemas, "validado": False, "fuente_docs": _fuente_docs_para_vista(docs_grupo),
    }
    _registrar_costo(proyecto, "chequeo", acc_costo)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/calculos", status_code=302)


@app.post("/proyecto/{proyecto_id}/calculos/agronomico/guardar")
async def calculos_guardar_agronomico(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    n_sistemas = _n_sistemas_proyecto(proyecto.get("verificacion_calculos", {}))
    form = await request.form()
    campos = ["cc_pct", "pmp_pct", "da", "prof_radicular_cm", "kc", "eto_dia_mm",
              "factor_agotamiento_pct", "eficiencia_pct", "presion_emisor_mca", "caudal_emisor_lhr", "vib_mmhr", "humedad_aprovechable_mm",
              "superficie_riego_ha", "caudal_disponible_ls", "horas_disponibles_turno", "periodo_turno_dias",
              "precipitacion_sistema_mmhr", "horas_disponibles_dia", "volumen_acumulador_m3",
              "distancia_hileras_m", "distancia_plantas_m", "n_lineas_emisor",
              "espaciamiento_emisores_m", "espaciamiento_aspersores_m",
              "espaciamiento_laterales_m", "n_aspersores_postura", "n_aspersores_total", "caudal_aspersor_m3h",
              "caudal_canon_m3h", "margen_sobredimensionamiento_pct", "radio_alcance_m",
              "velocidad_viento_ms", "longitud_franja_m", "ancho_potrero_m", "velocidad_avance_mh",
              "tiempo_cambio_postura_hr", "angulo_sector_deg"]
    sistemas = []
    for i in range(n_sistemas):
        p = f"s{i}_"
        datos = {c: _num_form(form, p + c) for c in campos}
        datos["cultivo"] = (form.get(p + "cultivo") or "").strip() or None
        datos["sistema_riego"] = (form.get(p + "sistema_riego") or "").strip() or None
        tipo_asp = (form.get(p + "tipo_aspersion") or "").strip()
        datos["tipo_aspersion"] = tipo_asp if tipo_asp in ("cobertura_total", "semimovil", "movil") else None
        fr_red = (form.get(p + "fr_redondeo") or "").strip()
        datos["fr_redondeo"] = fr_red if fr_red in ("abajo", "arriba") else None
        tipo_fuente = (form.get(p + "tipo_fuente_agua") or "").strip() or None
        datos["tipo_fuente_agua"] = tipo_fuente if tipo_fuente in ("superficial", "subterranea") else None
        capas = []
        for j in range(N_CAPAS_SUELO):
            cp = f"{p}capa{j}_"
            desde = _num_form(form, cp + "desde")
            hasta = _num_form(form, cp + "hasta")
            cc = _num_form(form, cp + "cc")
            pmp = _num_form(form, cp + "pmp")
            da = _num_form(form, cp + "da")
            if desde is None and hasta is None and cc is None and pmp is None and da is None:
                continue
            capas.append({
                "desde_cm": desde, "hasta_cm": hasta,
                "textura": (form.get(cp + "tex") or "").strip() or None,
                "cc_pct": cc, "pmp_pct": pmp, "da": da,
            })
        datos["capas_suelo"] = capas
        datos["declarado"] = {
            "dn_mm": _num_form(form, p + "decl_dn"),
            "fr_dias": _num_form(form, p + "decl_fr"),
            "db_mm": _num_form(form, p + "decl_db"),
            "caudal_diseno_ls": _num_form(form, p + "decl_qdiseno"),
            "tiempo_riego_hr": _num_form(form, p + "decl_triego"),
            "n_sectores": _num_form(form, p + "decl_nsec"),
            "pluviometria_mmhr": _num_form(form, p + "decl_pp"),
        }
        sistemas.append(datos)

    validado = form.get("validar") == "on"
    proyecto.setdefault("verificacion_calculos", {})
    fuente_docs_previo = (proyecto["verificacion_calculos"].get("agronomico") or {}).get("fuente_docs")
    proyecto["verificacion_calculos"]["agronomico"] = {
        "sistemas": sistemas,
        "validado": validado,
        "fecha_validado": _ahora().isoformat() if validado else None,
        "validado_por": user["nombre"] if validado else None,
        "fuente_docs": fuente_docs_previo,
    }
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/calculos", status_code=302)


@app.post("/proyecto/{proyecto_id}/calculos/energetico/extraer")
async def calculos_extraer_fv(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))
    docs_grupo = _docs_extraccion_calculos(proyecto, "energetico", documentos_con_texto)
    acc_costo = iniciar_costo()
    datos = await _extraer_datos_fv(docs_grupo)
    # Copia FRESCA antes de aplicar: la extracción tarda decenas de segundos y en ese lapso pudo
    # terminar un análisis de ítem en segundo plano o el revisor guardar otra cosa — guardar la
    # copia cargada al inicio las pisaría (p. ej. observaciones recién generadas).
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    datos["validado"] = False
    datos["fuente_docs"] = _fuente_docs_para_vista(docs_grupo)
    proyecto.setdefault("verificacion_calculos", {})
    _fv_preservar_legado(proyecto["verificacion_calculos"].get("energetico"), datos)
    proyecto["verificacion_calculos"]["energetico"] = datos
    await _sync_pendientes(proyecto)
    _registrar_costo(proyecto, "chequeo", acc_costo)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/calculos", status_code=302)


@app.post("/proyecto/{proyecto_id}/calculos/energetico/guardar")
async def calculos_guardar_fv(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    form = await request.form()
    campos = ["pkw", "adic", "gu_anual", "wp"]
    datos = {c: _num_form(form, c) for c in campos}
    datos["conexion"] = form.get("conexion") or "aislado"
    horas_mensuales = [_num_form(form, f"hmes{i}") for i in range(12)]
    datos["horas_mensuales"] = horas_mensuales if any(h is not None for h in horas_mensuales) else None
    datos["declarado"] = {
        "n_paneles": _num_form(form, "decl_npaneles"),
        "kwp_total": _num_form(form, "decl_kwp"),
        "gen_anual_kwh": _num_form(form, "decl_gen_anual"),
        "dem_anual_kwh": _num_form(form, "decl_dem_anual"),
        "cobertura_pct": _num_form(form, "decl_cobertura"),
        "banco_baterias_kwh": _num_form(form, "decl_banco"),
    }
    # Los datos del chequeo anterior (hbom, hsp, cable, etc.) no se piden más pero se conservan.
    _fv_preservar_legado((proyecto.get("verificacion_calculos") or {}).get("energetico"), datos)
    validado = form.get("validar") == "on"
    datos["validado"] = validado
    datos["fecha_validado"] = _ahora().isoformat() if validado else None
    datos["validado_por"] = user["nombre"] if validado else None
    proyecto.setdefault("verificacion_calculos", {})
    datos["fuente_docs"] = (proyecto["verificacion_calculos"].get("energetico") or {}).get("fuente_docs")
    proyecto["verificacion_calculos"]["energetico"] = datos
    await _sync_pendientes(proyecto)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/calculos", status_code=302)


# ─── Subida ZIP ───────────────────────────────────────────────────────────────

@app.post("/proyecto/{proyecto_id}/subir-zip")
async def subir_zip(
    request: Request,
    proyecto_id: str,
    archivo: UploadFile = File(...)
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    # Guardar ZIP temporalmente
    zip_id = str(uuid.uuid4())[:8]
    zip_path = UPLOAD_DIR / proyecto_id / f"{zip_id}.zip"
    zip_path.parent.mkdir(parents=True, exist_ok=True)

    content = await archivo.read()
    with open(zip_path, "wb") as f:
        f.write(content)

    # Extraer y clasificar archivos (thread aparte: puede haber muchos PDF que procesar)
    dest_dir = str(UPLOAD_DIR / proyecto_id)
    archivos = await asyncio.to_thread(extract_zip, str(zip_path), dest_dir)

    # Registrar cada archivo como documento del proyecto
    textos_nuevos = {}
    for arch in archivos:
        doc_id = str(uuid.uuid4())[:8]
        doc = {
            "id": doc_id,
            "nombre_original": arch["nombre_original"],
            "filename": arch["filename"],
            "tipo_doc": arch["tipo_doc"],
            "tipo_doc_label": arch["label"],
            "fecha_subida": _ahora().isoformat(),
            "texto_len": _texto_len(arch["texto_extraido"]),
            "analizado": False,
            "origen": "zip"
        }
        proyecto["documentos"].append(doc)
        textos_nuevos[doc_id] = arch["texto_extraido"]
        archivo_extraido = UPLOAD_DIR / proyecto_id / arch["filename"]
        if archivo_extraido.exists():
            await asyncio.to_thread(db.guardar_archivo, proyecto_id, doc_id, arch["filename"], archivo_extraido.read_bytes())

    # Eliminar ZIP temporal
    zip_path.unlink(missing_ok=True)

    (await asyncio.to_thread(db.save_proyecto, proyecto))
    if textos_nuevos:
        await asyncio.to_thread(db.set_textos_documentos, proyecto_id, textos_nuevos)
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/documentos?zip_ok={len(archivos)}", status_code=302)


# ─── Subida múltiple (archivos sueltos o carpeta) ─────────────────────────────

@app.post("/proyecto/{proyecto_id}/subir-multiple")
async def subir_multiple(
    request: Request,
    proyecto_id: str,
    archivos: List[UploadFile] = File(...)
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    from extractor import detectar_anexo, FORMATOS_SOPORTADOS
    registrados = 0
    textos_nuevos = {}

    for archivo in archivos:
        ext = Path(archivo.filename).suffix.lower()
        nombre = Path(archivo.filename).name
        if ext not in FORMATOS_SOPORTADOS:
            continue

        doc_id = str(uuid.uuid4())[:8]
        filename = f"{doc_id}{ext}"
        filepath = UPLOAD_DIR / proyecto_id / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)

        content = await archivo.read()
        with open(filepath, "wb") as f:
            f.write(content)
        await asyncio.to_thread(db.guardar_archivo, proyecto_id, doc_id, filename, content)

        tipo_doc, label = detectar_anexo(nombre)
        texto = await asyncio.to_thread(extract_text, str(filepath), ext)
        texto_guardado = truncar_texto_guardado(texto)

        doc = {
            "id": doc_id,
            "nombre_original": nombre,
            "filename": filename,
            "tipo_doc": tipo_doc,
            "tipo_doc_label": label,
            "fecha_subida": _ahora().isoformat(),
            "texto_len": _texto_len(texto_guardado),
            "analizado": False,
            "origen": "multiple"
        }
        proyecto["documentos"].append(doc)
        textos_nuevos[doc_id] = texto_guardado
        registrados += 1

    (await asyncio.to_thread(db.save_proyecto, proyecto))
    if textos_nuevos:
        await asyncio.to_thread(db.set_textos_documentos, proyecto_id, textos_nuevos)
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/documentos?multi_ok={registrados}", status_code=302)


# ─── Eliminar documento ───────────────────────────────────────────────────────

def _purgar_adjuntos_huerfanos(proyecto: dict) -> bool:
    """Un documento puede haber llegado como respaldo de subsanación (`adjuntar-respaldo`) y
    quedar referenciado aparte, por `id`, en `adjuntos_pendientes` o ya archivado en el
    `adjuntos` de una ronda registrada (ver `registrar_respuesta_subsanacion`) — si ese
    documento se borra sin limpiar también esa referencia, la pestaña Respuestas sigue
    mostrando el enlace a un documento que ya no existe (link roto; bug real, nov-2026).
    Se llama al borrar un documento (individual o en lote) Y defensivamente al cargar
    Respuestas, para sanear datos que quedaron huérfanos de antes de este fix. Devuelve True
    si cambió algo (para que el caller decida si vale la pena guardar)."""
    doc_ids = {d["id"] for d in proyecto.get("documentos", [])}
    cambio = False
    for o in proyecto.get("observaciones", []):
        sub = o.get("subsanacion")
        if not sub:
            continue
        pend = sub.get("adjuntos_pendientes", [])
        pend_limpios = [a for a in pend if a.get("id") in doc_ids]
        if len(pend_limpios) != len(pend):
            sub["adjuntos_pendientes"] = pend_limpios
            cambio = True
        for ronda in sub.get("rondas", []):
            adj = ronda.get("adjuntos", [])
            adj_limpios = [a for a in adj if a.get("id") in doc_ids]
            if len(adj_limpios) != len(adj):
                ronda["adjuntos"] = adj_limpios
                cambio = True
    return cambio


@app.post("/proyecto/{proyecto_id}/documento/{doc_id}/eliminar")
async def eliminar_documento(request: Request, proyecto_id: str, doc_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    # Eliminar archivo físico y sus observaciones
    doc = next((d for d in proyecto["documentos"] if d["id"] == doc_id), None)
    if doc:
        filepath = UPLOAD_DIR / proyecto_id / doc["filename"]
        if filepath.exists():
            filepath.unlink()
        (await asyncio.to_thread(db.eliminar_archivo, proyecto_id, doc_id))
        (await asyncio.to_thread(db.eliminar_texto_documento, proyecto_id, doc_id))
        proyecto["documentos"] = [d for d in proyecto["documentos"] if d["id"] != doc_id]
        proyecto["observaciones"] = [o for o in proyecto["observaciones"] if o.get("doc_id") != doc_id]
        _purgar_adjuntos_huerfanos(proyecto)
        (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/documentos", status_code=302)


@app.post("/proyecto/{proyecto_id}/documentos/eliminar-todos")
async def eliminar_todos_documentos(request: Request, proyecto_id: str):
    """Elimina TODOS los documentos del expediente de una sola vez — pensado para el caso de
    subida duplicada por error (ej. los mismos 40 archivos subidos dos veces), donde borrar uno
    por uno con la confirmación individual de `eliminar_documento()` es tedioso. Mismo efecto
    neto que borrar cada documento uno por uno, pero en lote: borra la carpeta física del
    proyecto entera de una vez (en vez de archivo por archivo) y usa las versiones EN LOTE de
    `eliminar_archivos_proyectos()`/`eliminar_textos_proyecto()` en vez de iterar doc por doc.
    NO toca `items_revisados` ni las observaciones de ítem (no están ligadas a un `doc_id`,
    llevan `item`/`item_nombre`) — mismo alcance que el borrado individual, que tampoco las
    toca; solo se limpian observaciones legacy del método por documento (`doc_id` real)."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    doc_ids = {d["id"] for d in proyecto.get("documentos", [])}
    if doc_ids:
        carpeta = UPLOAD_DIR / proyecto_id
        if carpeta.exists():
            shutil.rmtree(carpeta)
        (await asyncio.to_thread(db.eliminar_archivos_proyectos, [proyecto_id]))
        (await asyncio.to_thread(db.eliminar_textos_proyecto, proyecto_id))
        proyecto["documentos"] = []
        proyecto["observaciones"] = [o for o in proyecto["observaciones"] if o.get("doc_id") not in doc_ids]
        _purgar_adjuntos_huerfanos(proyecto)
        (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/documentos", status_code=302)


# ─── Cambiar tipo de documento ───────────────────────────────────────────────

# Orden de visualización por número de anexo SEP
TIPO_DOC_ORDEN = {
    "plano_ubicacion":          1,
    "identificacion_riego":     2,
    "estudio_hidrologico":      3,
    "pruebas_bombeo":           4,
    "diseno_hidraulico":        5,
    "diseno_agronomico":        6,
    "diseno_fotovoltaico":      7,
    "reporte_explorador_solar": 8,
    "estudios_complementarios": 9,
    "especificaciones_tecnicas":10,
    "cronograma":               11,
    "cubicaciones":             12,
    "presupuesto":              13,
    "presupuesto_electrico":    14,
    "cotizaciones_facturas":    15,
    "cotizaciones":             16,
    "declaracion_iva":          17,
    "planos_tecnificacion":     18,
    "planos_obras_civiles":     19,
    "memoria_superficies":      20,
    "estudio_suelos":           21,
    "evaluacion_social":        22,
    "antecedentes_legales":     23,
    "lista_beneficiarios":      24,
    "otro":                     99,
}

# Mapa completo tipo_doc → label (coincide con las opciones del select en proyecto.html)
TIPO_DOC_LABELS = {
    "plano_ubicacion":          "Anexo 9.1 — Plano de ubicación",
    "identificacion_riego":     "Anexo 9.2 — Identificación área de riego",
    "estudio_hidrologico":      "Anexo 9.4 — Análisis Hidrológico",
    "pruebas_bombeo":           "Anexo 9.4.2 — Prueba de bombeo",
    "diseno_hidraulico":        "Anexo 9.5 — Diseño y cálculos hidráulicos",
    "diseno_agronomico":        "Anexo 9.5 — Diseño agronómico",
    "diseno_fotovoltaico":      "Anexo 9.5 — Diseño fotovoltaico",
    "reporte_explorador_solar": "Anexo 9.5 — Reporte Explorador Solar",
    "estudios_complementarios": "Anexo 9.6 — Estudios complementarios",
    "especificaciones_tecnicas":"Anexo 9.8 — Especificaciones técnicas",
    "cronograma":               "Anexo 9.8.1 — Cronograma",
    "cubicaciones":             "Anexo 9.9 — Cubicaciones",
    "presupuesto":              "Anexo 9.10.1 — Presupuesto obras",
    "presupuesto_electrico":    "Anexo 9.10.2 — Presupuesto electrificación",
    "cotizaciones_facturas":    "Anexo 9.10.3 — Cotizaciones y Facturas",
    "cotizaciones":             "Anexo 9.10.4 — Cotizaciones",
    "declaracion_iva":          "Anexo 9.10.5 — Declaración No Contribuyente IVA",
    "planos_tecnificacion":     "Anexo 9.12.1.1 — Planos tecnificación",
    "planos_obras_civiles":     "Anexo 9.12.1.2 — Planos obras civiles",
    "memoria_superficies":      "Anexo 9.13.1 — Memoria cálculo superficies",
    "estudio_suelos":           "Anexo 9.13.2 — Estudio de suelos",
    "evaluacion_social":        "Anexo 9.14 — Evaluación Social MIDESO",
    "antecedentes_legales":     "Antecedentes legales",
    "lista_beneficiarios":      "Lista de beneficiarios",
    "otro":                     "Otro documento",
}

# Catálogo para "Documentos obligatorios de admisibilidad" (checklist + extracción IA):
# excluye "diseno_agronomico" — no es un anexo propio del SEP (mismo Anexo 9.5 que
# diseno_hidraulico, ver CLAUDE.md), así que no debe poder marcarse como obligatorio aparte.
# Se mantiene en TIPO_DOC_LABELS solo para no romper el display de documentos ya
# clasificados así en proyectos antiguos.
TIPO_DOC_LABELS_OBLIGATORIOS = {k: v for k, v in TIPO_DOC_LABELS.items() if k != "diseno_agronomico"}


@app.post("/proyecto/{proyecto_id}/documento/{doc_id}/tipo")
async def actualizar_tipo_documento(
    request: Request, proyecto_id: str, doc_id: str,
    tipo_doc: str = Form(...)
):
    user = get_current_user(request)
    if not user:
        return {"error": "no autorizado"}
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        return {"error": "proyecto no encontrado"}
    doc = next((d for d in proyecto["documentos"] if d["id"] == doc_id), None)
    if not doc or doc.get("analizado"):
        return {"error": "documento no modificable"}
    label = TIPO_DOC_LABELS.get(tipo_doc, tipo_doc.replace("_", " ").title())
    doc["tipo_doc"] = tipo_doc
    doc["tipo_doc_label"] = label
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return {"ok": True, "label": label}


# ─── Ver / previsualizar documento ───────────────────────────────────────────

@app.get("/proyecto/{proyecto_id}/documento/{doc_id}/ver")
async def ver_documento(request: Request, proyecto_id: str, doc_id: str):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    doc = next((d for d in proyecto["documentos"] if d["id"] == doc_id), None)
    if not doc:
        raise HTTPException(status_code=404)
    filepath = UPLOAD_DIR / proyecto_id / doc["filename"]
    ext = Path(doc["filename"]).suffix.lower()
    media_types = {
        ".pdf":  "application/pdf",
        ".doc":  "application/msword",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xls":  "application/vnd.ms-excel",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    }
    media_type = media_types.get(ext, "application/octet-stream")
    # PDFs se abren inline en el navegador; el resto se descarga
    disposition = "inline" if ext == ".pdf" else "attachment"

    if not filepath.exists():
        # No está en disco (se pierde entre deploys en Railway) — probar la copia guardada
        # en PostgreSQL antes de resignarse a mostrar solo el texto extraído.
        contenido = await asyncio.to_thread(db.obtener_archivo, proyecto_id, doc_id)
        if contenido:
            return Response(
                content=contenido,
                media_type=media_type,
                headers={"Content-Disposition": _content_disposition(disposition, doc["nombre_original"])}
            )
        textos = await asyncio.to_thread(db.get_textos_proyecto, proyecto_id)
        texto = textos.get(doc_id, "")
        if texto == "__PDF_ESCANEADO__":
            texto = "(Documento escaneado — sin texto extraíble)"
        # Nombre y texto vienen de archivos del consultor: escapados, o un documento con
        # "<script>" en su texto se ejecutaría en la sesión del revisor.
        nombre_html = html_lib.escape(doc["nombre_original"])
        texto_html = html_lib.escape(texto[:50000]) if texto else "(Sin texto extraído)"
        html = f"""<!DOCTYPE html><html lang="es"><head><meta charset="UTF-8">
<title>{nombre_html}</title>
<style>body{{font-family:system-ui,sans-serif;max-width:860px;margin:2rem auto;padding:0 1rem;color:#1d1d1f}}
.aviso{{background:#fff8e6;border:1px solid #f6d860;border-radius:8px;padding:1rem 1.2rem;margin-bottom:1.5rem;font-size:0.9rem}}
h1{{font-size:1.1rem;margin-bottom:0.3rem}}pre{{white-space:pre-wrap;font-size:0.85rem;line-height:1.6;background:#f5f5f7;padding:1rem;border-radius:8px}}</style>
</head><body>
<h1>{nombre_html}</h1>
<div class="aviso">El archivo original no está disponible en el servidor.
Se muestra el texto extraído que sí está guardado en la base de datos.
Para ver el archivo original, vuelve a subirlo al proyecto.</div>
<pre>{texto_html}</pre>
</body></html>"""
        return HTMLResponse(content=html, status_code=200)

    return FileResponse(
        path=str(filepath),
        media_type=media_type,
        headers={"Content-Disposition": _content_disposition(disposition, doc["nombre_original"])}
    )


# ─── Ficha de revisión (imprimible) ──────────────────────────────────────────

@app.get("/proyecto/{proyecto_id}/ficha", response_class=HTMLResponse)
async def ficha_revision(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    # Proyectos con FV anteriores a los pendientes automáticos: se completan al abrir la ficha.
    _antes = json.dumps(proyecto.get("pendientes"), sort_keys=True)
    await _sync_pendientes(proyecto)
    if json.dumps(proyecto.get("pendientes"), sort_keys=True) != _antes:
        await asyncio.to_thread(db.save_proyecto, proyecto)
    try:
        obs_aprobadas = [o for o in proyecto.get("observaciones", [])
                         if o.get("estado") == "aprobada" and o.get("severidad") != "informativa"]
        # Agrupar por ítem en su orden lógico, para la ficha oficial (ingreso al SEP). Las
        # observaciones con eje_nombre son historial de proyectos revisados antes de eliminar
        # el método por Ejes — se siguen mostrando, ordenadas al final (no están en `orden`).
        orden = {ITEMS_SEP[k]["nombre"]: i for i, k in enumerate(ITEMS_ORDEN)}
        grupos = {}
        for o in obs_aprobadas:
            nombre = o.get("item_nombre") or o.get("eje_nombre") or "Otras observaciones"
            grupos.setdefault(nombre, []).append(o)
        grupos_ficha = [{"nombre": n, "obs": items}
                        for n, items in sorted(grupos.items(),
                                               key=lambda kv: orden.get(kv[0], 999))]
        return templates.TemplateResponse("ficha.html", {
            "request": request,
            "proyecto": proyecto,
            "user": user,
            "obs_aprobadas": obs_aprobadas,
            "grupos_ficha": grupos_ficha,
            "fecha_ficha": _ahora().strftime("%d/%m/%Y"),
            "evaluacion_campos": EVALUACION_CONSULTOR_CAMPOS,
            "evaluacion": {k: proyecto.get("evaluacion_consultor", {}).get(k, "")
                          for k in EVALUACION_CONSULTOR_KEYS},
        })
    except Exception as e:
        import traceback
        print(f"❌ ERROR en ficha {proyecto_id}: {e}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error al generar ficha: {str(e)}")


def _sistemas_riego_proyecto(proyecto: dict) -> str:
    """Sistema(s) de riego declarado(s) del proyecto (para el encabezado del informe) — lee
    verificacion_calculos["agronomico"], mismo dato que muestra el Chequeo de Cálculos. Con 2
    sistemas los une con " + " (ej. "Goteo + Aspersión"); si no hay ninguno declarado aún,
    "No especificado"."""
    verif = proyecto.get("verificacion_calculos", {})
    n_sistemas = _n_sistemas_proyecto(verif)
    agro_norm = _normalizar_verif_multisistema(verif.get("agronomico"), n_sistemas)
    vistos = []
    for s in agro_norm["sistemas"]:
        nombre = (s or {}).get("sistema_riego")
        if nombre and nombre not in vistos:
            vistos.append(nombre)
    return " + ".join(vistos) if vistos else "No especificado"


@app.get("/proyecto/{proyecto_id}/resumen/informe", response_class=HTMLResponse)
async def informe_resumen(request: Request, proyecto_id: str):
    """Informe imprimible del Resumen del proyecto (solo lectura) — botón "Imprimir informe" en
    la página Resumen. Mismo patrón que ficha.html: template standalone (no extiende base.html),
    botones Imprimir/Descargar PDF, y una sección "Notas" que solo aparece en la versión impresa
    (@media print), para anotar a mano sobre el papel — nunca se guarda ni se envía al backend."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    resumen = dict(proyecto.get("resumen", {}))
    for sec in RESUMEN_SECCIONES:
        for campo in sec["campos"]:
            k = campo["key"]
            if not resumen.get(k) and campo.get("auto"):
                resumen[k] = proyecto.get(campo["auto"], "") or ""

    return templates.TemplateResponse("informe_resumen.html", {
        "request": request,
        "proyecto": proyecto,
        "resumen": resumen,
        "resumen_secciones": RESUMEN_SECCIONES,
        "sistemas_riego_str": _sistemas_riego_proyecto(proyecto),
        "fecha_informe": _ahora().strftime("%d/%m/%Y"),
    })


# ─── Programa del proyecto (PEPA / Estándar) ──────────────────────────────────

@app.post("/proyecto/{proyecto_id}/programa")
async def guardar_programa(request: Request, proyecto_id: str, programa: str = Form("")):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    proyecto["programa"] = programa if programa in ("pequena_agricultura", "estandar") else "pequena_agricultura"
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/resumen", status_code=302)


# ─── Resumen del proyecto (formulario) ────────────────────────────────────────

@app.post("/proyecto/{proyecto_id}/resumen")
async def guardar_resumen(request: Request, proyecto_id: str):
    """Guarda los campos del formulario de resumen editados por el revisor."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    form = await request.form()
    resumen = dict(proyecto.get("resumen", {}))
    for k in RESUMEN_KEYS:
        resumen[k] = (form.get(k) or "").strip()
    proyecto["resumen"] = resumen
    # "Nombre del proyecto" en esta ficha es el mismo dato, en el mismo formulario, que el nombre
    # que muestran el listado del dashboard y el <h1> de la página (`proyecto["nombre"]`) — antes
    # quedaban desconectados: el revisor editaba y guardaba acá creyendo que actualizaba el
    # nombre visible en todos lados, pero solo persistía en `resumen`, que nadie más lee. No se
    # sobrescribe con vacío (el revisor podría limpiar la ficha sin querer borrar el nombre del
    # listado).
    if resumen.get("nombre_proyecto"):
        proyecto["nombre"] = resumen["nombre_proyecto"]
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/resumen?resumen_ok=1",
                            status_code=302)


@app.post("/proyecto/{proyecto_id}/resumen/autocompletar")
async def autocompletar_resumen(request: Request, proyecto_id: str):
    """Autocompleta con la IA los campos vacíos del resumen a partir de los documentos."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    concurso_id = _extraer_concurso_id(proyecto.get("codigo_sep", ""))
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
    bases_texto = concurso.get("bases_texto", "") if concurso else ""

    acc_costo = iniciar_costo()
    try:
        documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))
        datos = await resumir_proyecto(
            documentos=documentos_con_texto,
            bases_texto=bases_texto,
            concurso_id=concurso_id,
        )
    except Exception as e:
        import traceback
        print(f"❌ ERROR en autocompletar_resumen {proyecto_id}: {e}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error al autocompletar: {str(e)}")

    # Copia FRESCA: la IA tardó decenas de segundos; si el revisor guardó el Resumen mientras
    # tanto, hay que rellenar sobre SU versión (no pisarla con la copia del inicio).
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    # Rellenar SOLO los campos que estén vacíos (no pisar lo que el revisor ya escribió)
    resumen = dict(proyecto.get("resumen") or {})
    completados = 0
    for k in RESUMEN_KEYS:
        if not resumen.get(k) and datos.get(k):
            resumen[k] = datos[k]
            completados += 1
    proyecto["resumen"] = resumen
    _registrar_costo(proyecto, "resumen", acc_costo)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(
        url=f"/proyecto/{proyecto_id}/resumen?auto_ok={completados}",
        status_code=302)


# ─── Evaluación del Consultor (cierre de la revisión por ítems) ──────────────────────────────
# Tabla final que el revisor completa a mano (o con ayuda de la IA) tras revisar los ítems SEP,
# para copiar al Sistema Electrónico de Postulación igual que las observaciones. Vive en
# `proyecto["evaluacion_consultor"]`: 2 campos Sí/No de admisibilidad + 4 campos de veredicto
# (Diseño/Superficie/Presupuesto/Planos), cada uno con una lista desplegable y una observación de
# hasta 250 caracteres. Se muestra editable al final de /items y de solo lectura al final de la
# Ficha de Revisión (ficha.html), el informe que se imprime para el SEP.
EVALUACION_CONSULTOR_CAMPOS = [
    {"key": "diseno", "label": "Diseño",
     "items": ["diseno_hidraulico", "diseno_fotovoltaico"],
     "opciones": ["Está correcto", "Requiere modificaciones menores", "Requiere nuevo diseño"]},
    {"key": "superficie", "label": "Superficie",
     "items": ["memoria_superficies", "estudio_suelos"],
     "opciones": ["Está correcto", "Debe modificar superficie"]},
    {"key": "presupuesto", "label": "Presupuesto",
     "items": ["presupuesto", "presupuesto_electrico"],
     "opciones": ["Está correcto", "Requiere modificaciones menores", "Requiere nuevo presupuesto"]},
    {"key": "planos", "label": "Planos",
     "items": ["planos_tecnificacion", "planos_obras_civiles"],
     "opciones": ["Están correctos", "Requiere modificaciones menores", "Requiere nuevos planos"]},
]
EVALUACION_CONSULTOR_KEYS = (
    ["completa_revision", "visita_terreno"]
    + [f"{c['key']}_estado" for c in EVALUACION_CONSULTOR_CAMPOS]
    + [f"{c['key']}_obs" for c in EVALUACION_CONSULTOR_CAMPOS]
)


def _sugerir_estado_evaluacion(proyecto: dict, item_keys: list, opciones: list) -> tuple:
    """Deriva DETERMINÍSTICAMENTE (sin IA) el estado sugerido de un campo de la Evaluación del
    Consultor, a partir de las observaciones YA APROBADAS por el revisor (validadas) sobre los
    ítems SEP dados — mismo criterio que usa ficha.html para el resumen oficial:
    `estado == "aprobada" and severidad != "informativa"`. `opciones` viene en orden creciente de
    gravedad: sin observaciones aprobadas → la primera ("Está/Están correcto/s"); con 2
    alternativas, cualquier observación aprobada → la segunda; con 3, solo "mayor" empuja a la
    tercera ("requiere nuevo/a..."), "menor" sin mayor cae en la segunda ("modificaciones
    menores"). Devuelve (estado, [textos de esas observaciones]) — los textos alimentan la
    síntesis por IA en `sintetizar_evaluacion_item`."""
    obs = [o for o in proyecto.get("observaciones", [])
           if o.get("item") in item_keys and o.get("estado") == "aprobada"
           and o.get("severidad") != "informativa"]
    if not obs:
        estado = opciones[0]
    elif len(opciones) == 2:
        estado = opciones[1]
    else:
        n_mayor = len([o for o in obs if o.get("severidad") == "mayor"])
        estado = opciones[2] if n_mayor > 0 else opciones[1]
    textos = [o.get("texto", "") for o in obs if o.get("texto")]
    return estado, textos


@app.post("/proyecto/{proyecto_id}/evaluacion")
async def guardar_evaluacion_consultor(request: Request, proyecto_id: str):
    """Guarda los campos de Evaluación del Consultor editados a mano por el revisor."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    form = await request.form()
    evaluacion = dict(proyecto.get("evaluacion_consultor", {}))
    for k in EVALUACION_CONSULTOR_KEYS:
        valor = (form.get(k) or "").strip()
        evaluacion[k] = valor[:250] if k.endswith("_obs") else valor
    proyecto["evaluacion_consultor"] = evaluacion
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/items?eval_ok=1#evaluacion-consultor",
                            status_code=302)


@app.post("/proyecto/{proyecto_id}/evaluacion/sugerir")
async def sugerir_evaluacion_consultor(request: Request, proyecto_id: str):
    """Completa con la IA (más la regla determinística de estado) SOLO los campos vacíos de la
    Evaluación del Consultor — mismo patrón que 'Autocompletar con IA' del Resumen: nunca pisa lo
    que el revisor ya escribió o eligió."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    evaluacion = dict(proyecto.get("evaluacion_consultor", {}))
    acc_costo = iniciar_costo()
    try:
        pendientes = [(c, *_sugerir_estado_evaluacion(proyecto, c["items"], c["opciones"]))
                      for c in EVALUACION_CONSULTOR_CAMPOS
                      if not evaluacion.get(f"{c['key']}_estado")
                      or not evaluacion.get(f"{c['key']}_obs")]
        sintesis = await asyncio.gather(*[
            sintetizar_evaluacion_item(campo["label"], textos)
            for campo, estado, textos in pendientes
        ])
    except Exception as e:
        import traceback
        print(f"❌ ERROR en sugerir_evaluacion_consultor {proyecto_id}: {e}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error al sugerir evaluación: {str(e)}")

    # Copia FRESCA: la síntesis con IA tardó, y el revisor pudo haber guardado la Evaluación del
    # Consultor mientras tanto — se aplica sobre SU versión, y cada campo (incluidos
    # completa_revision/visita_terreno) solo si SIGUE vacío, mismo criterio que ya declara el
    # docstring: nunca pisar lo que el revisor ya escribió o eligió.
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    evaluacion = dict(proyecto.get("evaluacion_consultor") or {})
    completados = 0
    if not evaluacion.get("completa_revision"):
        evaluacion["completa_revision"] = "Sí"
        completados += 1
    if not evaluacion.get("visita_terreno"):
        evaluacion["visita_terreno"] = "No"
        completados += 1
    for (campo, estado, _textos), texto_obs in zip(pendientes, sintesis):
        k_estado, k_obs = f"{campo['key']}_estado", f"{campo['key']}_obs"
        if not evaluacion.get(k_estado):
            evaluacion[k_estado] = estado
            completados += 1
        if not evaluacion.get(k_obs) and texto_obs and evaluacion[k_estado] != campo["opciones"][0]:
            evaluacion[k_obs] = texto_obs
            completados += 1

    proyecto["evaluacion_consultor"] = evaluacion
    _registrar_costo(proyecto, "evaluacion_consultor", acc_costo)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(
        url=f"/proyecto/{proyecto_id}/items?eval_auto_ok={completados}#evaluacion-consultor",
        status_code=302)


# ─── Consultas al expediente ─────────────────────────────────────────────────

@app.get("/proyecto/{proyecto_id}/consultar", response_class=HTMLResponse)
async def consultar_page(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    return templates.TemplateResponse("consultar.html", {
        "request": request, "user": user, "proyecto": proyecto
    })


@app.post("/proyecto/{proyecto_id}/consultar", response_class=HTMLResponse)
async def consultar_post(request: Request, proyecto_id: str, pregunta: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    pregunta = pregunta.strip()

    # Anti-doble-cobro (nov-2026, mismo caso que el chat de "Debate con la IA"): si la misma
    # pregunta ya se respondió hace menos de 3 minutos (el navegador o el proxy de Railway
    # reintentaron la petición tras una desconexión breve que el revisor no llegó a ver), se
    # reusa esa respuesta en vez de volver a llamar a la IA.
    consultas_previas = proyecto.get("consultas", [])
    ultima = consultas_previas[0] if consultas_previas else None
    if ultima and ultima.get("pregunta", "").strip() == pregunta:
        try:
            fecha_previa = datetime.fromisoformat(ultima.get("fecha", ""))
            reciente = (_ahora() - fecha_previa).total_seconds() < 180
        except (ValueError, TypeError):
            reciente = False
        if reciente:
            return templates.TemplateResponse("consultar.html", {
                "request": request, "user": user, "proyecto": proyecto,
                "ultima_consulta": ultima
            })

    documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))
    acc_costo = iniciar_costo()
    respuesta = await consultar_expediente(pregunta, documentos_con_texto)

    # Copia fresca tras la IA — no pisar lo guardado mientras se respondía.
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    consulta = {
        "id": str(uuid.uuid4())[:8],
        "pregunta": pregunta,
        "respuesta": respuesta,
        "fecha": _ahora().isoformat(),
        "revisor": user["nombre"]
    }
    if "consultas" not in proyecto:
        proyecto["consultas"] = []
    proyecto["consultas"].insert(0, consulta)   # más reciente primero
    _registrar_costo(proyecto, "consulta", acc_costo)
    (await asyncio.to_thread(db.save_proyecto, proyecto))

    return templates.TemplateResponse("consultar.html", {
        "request": request, "user": user, "proyecto": proyecto,
        "ultima_consulta": consulta
    })


# ─── Eliminar proyecto ────────────────────────────────────────────────────────

@app.post("/proyecto/{proyecto_id}/limpiar-items")
async def limpiar_items(request: Request, proyecto_id: str):
    """Limpia SOLO la revisión por ítems SEP. No toca los ejes."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if proyecto:
        # Conservar las observaciones de ejes; borrar solo las de ítems
        proyecto["observaciones"] = [o for o in proyecto.get("observaciones", []) if not o.get("item")]
        proyecto["items_revisados"] = {}
        proyecto["item_chats"] = {}
        # No se toca items_en_progreso — si hay un análisis realmente corriendo en segundo plano,
        # se lo deja seguir su curso (interrumpirlo a mitad de camino no aporta nada, y su propio
        # `_finalizar_analisis_fondo`/actualización de `items_revisados` no rompe nada si corre
        # después de esta limpieza). Sí se limpian los errores viejos, para no dejar un banner de
        # error de un análisis anterior después de que el revisor pidió partir de cero.
        proyecto["items_error"] = {}
        (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/items", status_code=302)


@app.post("/proyecto/{proyecto_id}/eliminar")
async def eliminar_proyecto(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if proyecto:
        import shutil
        carpeta = UPLOAD_DIR / proyecto_id
        if carpeta.exists():
            shutil.rmtree(carpeta)
        (await asyncio.to_thread(db.eliminar_archivos_proyectos, [proyecto_id]))
        (await asyncio.to_thread(db.delete_proyecto, proyecto_id))
    return RedirectResponse(url="/", status_code=302)


# ─── Observaciones ────────────────────────────────────────────────────────────

@app.post("/proyecto/{proyecto_id}/observacion/{obs_id}/estado")
async def actualizar_observacion(
    request: Request,
    proyecto_id: str,
    obs_id: str,
    estado: str = Form(...),
    texto_editado: str = Form(None),
    motivo: str = Form("")
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)

    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    obs_actualizada = None
    for obs in proyecto.get("observaciones", []):
        if obs["id"] == obs_id:
            obs["estado"] = estado
            if texto_editado:
                _editar_texto_obs(obs, texto_editado)
            if estado == "descartada" and motivo.strip():
                obs["motivo_descarte"] = motivo.strip()[:300]
            obs["revisado_por"] = user["nombre"]
            obs_actualizada = obs
            break

    (await asyncio.to_thread(db.save_proyecto, proyecto))

    # ── Guardar feedback en el concurso/consultor para aprendizaje futuro ────
    if obs_actualizada and estado in ("aprobada", "descartada"):
        await asyncio.to_thread(_registrar_feedback_obs, proyecto, obs_actualizada, estado, user,
                                motivo.strip() if estado == "descartada" else "")
    elif obs_actualizada:   # reabierta
        await asyncio.to_thread(_borrar_feedback_obs, proyecto, obs_id)

    # Volver al MISMO grupo de Observaciones que ya estaba abierto, SIN reabrir la grilla
    # "Revisión por ítems del SEP" (no se re-revisó nada) ni usar #ancla: el navegador salta solo
    # a esa ancla ANTES de que corra el restaurador de scroll de base.html, y la pelea entre
    # ambos es justo el parpadeo/salto reportado por el usuario (nov-2026) al aprobar/descartar/
    # dejar pendiente. `obs_ok` (en vez de `item_ok`) solo controla el `<details>` del ítem en
    # bloque_observaciones/bloque_notas — ver proyecto.html — no `hay_item_activo`.
    item_key = obs_actualizada.get("item") if obs_actualizada else None
    if request.headers.get("x-requested-with") == "fetch":
        # Respuesta para el cambio de estado SIN recargar la página (nov-2026): la página recargada
        # saltaba arriba y luego volvía a la posición anterior. El navegador actualiza la tarjeta,
        # los contadores y el cierre automático del ítem con estos datos.
        prin = [o for o in proyecto.get("observaciones", [])
                if o.get("item") and o.get("severidad") != "informativa"]
        del_item = [o for o in prin if o.get("item") == item_key]
        return JSONResponse({
            "ok": True, "estado": estado, "item": item_key,
            "pend_item": len([o for o in del_item if o.get("estado") == "pendiente"]),
            "cont": {"pend": len([o for o in prin if o.get("estado") == "pendiente"]),
                     "aprob": len([o for o in prin if o.get("estado") == "aprobada"]),
                     "desc": len([o for o in prin if o.get("estado") not in ("pendiente", "aprobada")])},
        })
    extra = f"?obs_ok={item_key}" if item_key else ""
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/items{extra}", status_code=302)


@app.post("/proyecto/{proyecto_id}/observacion/{obs_id}/eliminar")
async def eliminar_observacion(request: Request, proyecto_id: str, obs_id: str):
    """Elimina una observación por completo (no reversible), a diferencia de Descartar que
    solo la marca como descartada conservando el registro."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    obs = next((o for o in proyecto.get("observaciones", []) if o["id"] == obs_id), None)
    item_key = None
    if obs:
        item_key = obs.get("item")
        # Misma señal de aprendizaje que descartar (no era válida) antes de borrarla.
        await asyncio.to_thread(_registrar_feedback_obs, proyecto, obs, "descartada", user)
        proyecto["observaciones"] = [o for o in proyecto["observaciones"] if o["id"] != obs_id]
        (await asyncio.to_thread(db.save_proyecto, proyecto))

    # Mismo criterio que actualizar_observacion(): `obs_ok`, sin ancla — ver el comentario ahí.
    extra = f"?obs_ok={item_key}" if item_key else ""
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/items{extra}", status_code=302)


@app.post("/proyecto/{proyecto_id}/observacion/{obs_id}/derivar-item")
async def derivar_observacion_item(
    request: Request, proyecto_id: str, obs_id: str, item_key: str = Form(...)
):
    """"Coherencia Global" no existe como ítem en el SEP real — es un cierre transversal interno
    de la app. Cuando una observación de ese grupo (incluida la falta de un documento completo,
    de un ítem que ni siquiera se pudo evaluar) debe copiarse al SEP, el revisor la deriva acá al
    ítem real que corresponde, para poder trasladarla directo. El ítem destino no necesita haber
    sido revisado (puede no tener documentos) — derivar es solo una reclasificación de a quién
    pertenece la observación, no depende de que exista un análisis previo de ese ítem."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    if item_key not in ITEMS_SEP or item_key == "coherencia":
        raise HTTPException(status_code=400, detail="Ítem destino no válido")

    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    obs = next((o for o in proyecto.get("observaciones", []) if o["id"] == obs_id), None)
    if not obs:
        raise HTTPException(status_code=404, detail="Observación no encontrada")

    origen_key = obs.get("item")
    origen_nombre = obs.get("item_nombre")
    # Solo se guarda la primera vez — si ya se había derivado antes, conserva el origen real.
    if origen_key == "coherencia" and not obs.get("derivada_de"):
        obs["derivada_de"] = origen_nombre

    obs["item"] = item_key
    obs["item_nombre"] = ITEMS_SEP[item_key]["nombre"]
    obs_destino = [o for o in proyecto.get("observaciones", [])
                   if o.get("item") == item_key and o["id"] != obs_id]
    obs["numero"] = max([o.get("numero", 0) for o in obs_destino], default=0) + 1
    obs["revisado_por"] = user["nombre"]

    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(
        url=f"/proyecto/{proyecto_id}/items?item_ok={item_key}#item-{item_key}", status_code=302)


# ─── Subsanación: revisión de las respuestas del consultor a las observaciones ────────────────
# Tras enviar las observaciones APROBADAS al consultor (fuera de la app, vía SEP), este tiene 10
# días hábiles para responder. El revisor transcribe cada respuesta acá y la evalúa: la resuelve
# (cierra el punto) o no la resuelve (reitera). El proyecto pasa a "Aprobado" solo
# cuando TODAS las observaciones enviadas quedan resueltas.

# Tope de rondas de subsanación — FIJO para todos los proyectos (oct-2026: hasta entonces era
# elegible por proyecto, 2 o 3, vía un selector "Rondas:" en Respuestas; se eliminó porque en la
# práctica el 100% de los proyectos revisados son Pequeña Agricultura y el usuario ya había
# llegado a una 4ª ronda manualmente, fuera de la app, cuando el tope más alto disponible era 3).
# Lo normal son hasta 3 rondas; la 4ª es el caso excepcional, y si tampoco se resuelve ahí queda
# "no_resuelta" automáticamente — el revisor decide entonces si el proyecto pasa a Rechazado.
MAX_RONDAS_SUBSANACION = 4

def _estado_subsanacion(obs: dict) -> dict:
    """Estado derivado del hilo de respuestas de UNA observación aprobada:
      estado: "esperando" (falta la respuesta de la ronda actual) | "resuelta" | "no_resuelta"
      ronda_actual: N° de la próxima ronda a responder, solo si estado=="esperando"
      puede_responder: si el revisor todavía puede registrar una respuesta
      rondas: rondas ya registradas.

    Tope fijo (MAX_RONDAS_SUBSANACION) — ya no varía por proyecto."""
    rondas = (obs.get("subsanacion") or {}).get("rondas", [])
    if not rondas:
        return {"estado": "esperando", "ronda_actual": 1, "puede_responder": True, "rondas": []}
    ultima = rondas[-1]
    if ultima.get("evaluacion") == "resuelta":
        return {"estado": "resuelta", "ronda_actual": None, "puede_responder": False, "rondas": rondas}
    # La última respuesta fue "reiterada": si aún quedan rondas, se espera la siguiente.
    if len(rondas) >= MAX_RONDAS_SUBSANACION:
        return {"estado": "no_resuelta", "ronda_actual": None, "puede_responder": False, "rondas": rondas}
    return {"estado": "esperando", "ronda_actual": len(rondas) + 1, "puede_responder": True, "rondas": rondas}


def _uf_apertura_concurso(proyecto: dict, total_inicial_clp, moneda: str = "CLP") -> dict:
    """Datos de conversión a UF del Presupuesto inicial (nov-2026, pedido del usuario): el
    concurso guarda, una sola vez, la fecha de apertura y el valor de la UF al primer día de ese
    mes (Admin Concursos) — de ahí se deriva el total inicial en UF de CUALQUIER proyecto de ese
    concurso, sin que el revisor tenga que calcularlo proyecto por proyecto. Sin ninguno de los
    dos datos configurados, o sin presupuesto inicial extraído todavía, `calculado` queda None y
    la plantilla muestra un aviso en vez del valor."""
    concurso_id = _extraer_concurso_id(proyecto.get("codigo_sep", ""))
    concurso = db.get_concurso(concurso_id) if concurso_id else None
    fecha_apertura = (concurso or {}).get("fecha_apertura") or ""
    valor_uf = numero_desde_texto((concurso or {}).get("valor_uf_apertura")) if concurso else None
    calculado = None
    if valor_uf and valor_uf > 0 and total_inicial_clp:
        calculado = total_inicial_clp / valor_uf
    if moneda == "UF":
        calculado = total_inicial_clp      # el presupuesto ya viene en UF: no hay nada que convertir
    return {"concurso_id": concurso_id, "fecha_apertura": fecha_apertura,
            "valor_uf": valor_uf, "calculado": calculado}


def _total_sep(proyecto: dict, lado: str, vigencia: str):
    """Total del cuadro del SEP que el revisor escribió para una versión que trae solo el detalle, o None.
    `vigencia` identifica la versión: si llega un presupuesto nuevo, el monto anterior deja de valer."""
    dato = (proyecto.get("presupuesto_total_sep") or {}).get(lado)
    if not isinstance(dato, dict) or dato.get("vigencia") != vigencia:
        return None
    return numero_desde_texto(dato.get("monto"))


def _vigencia_presupuesto(proyecto: dict, lado: str) -> str:
    """El presupuesto inicial no cambia; el final, según el día de su última versión; en Modificaciones,
    según los documentos subidos de ese lado (su fecha guardada es la de extracción, no sirve)."""
    if lado in ("original", "modificado"):
        tipo = _TIPO_DOC_PRESUPUESTO_MOD[lado]
        return ",".join(sorted(str(d.get("id")) for d in proyecto.get("documentos", [])
                               if d.get("tipo_doc") == tipo))
    if lado == "inicial":
        return "inicial"
    versiones = [v for v in ((proyecto.get("presupuesto_general") or {}).get("versiones") or [])
                 if isinstance(v, dict)]
    return f"{len(versiones)}:{(versiones[-1].get('fecha') or '')[:10]}" if versiones else ""


async def _guardar_total_sep(request: Request, pid: str, lados: tuple, url: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    form = await request.form()
    lado, texto = str(form.get("lado") or ""), str(form.get("monto") or "").strip()
    monto = numero_desde_texto(texto)
    if lado not in lados or (texto and (monto is None or monto <= 0)):
        return RedirectResponse(url=f"{url}?sep=error", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, pid))
    if not proyecto or (proyecto.get("tipo") == "modificacion") != ("original" in lados):
        raise HTTPException(status_code=404)
    totales = proyecto.setdefault("presupuesto_total_sep", {})
    if texto:
        totales[lado] = {"monto": monto, "vigencia": _vigencia_presupuesto(proyecto, lado)}
    else:
        totales.pop(lado, None)            # campo vacío: se borra
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=url, status_code=302)


@app.post("/proyecto/{proyecto_id}/presupuesto/total-sep")
async def guardar_total_sep_proyecto(request: Request, proyecto_id: str):
    return await _guardar_total_sep(request, proyecto_id, ("inicial", "final"),
                                    f"/proyecto/{proyecto_id}/presupuesto")


@app.post("/modificacion/{mod_id}/presupuesto/total-sep")
async def guardar_total_sep_modificacion(request: Request, mod_id: str):
    return await _guardar_total_sep(request, mod_id, ("original", "modificado"),
                                    f"/modificacion/{mod_id}/presupuesto")


def _resumen_presupuesto_general(proyecto: dict) -> dict:
    """Compara la versión INICIAL (extraída al revisar el ítem Presupuesto) contra la ÚLTIMA
    versión guardada del cuadro resumen del presupuesto (la más reciente entregada en una
    respuesta de subsanación) — usado tanto por la página Presupuesto como por el aviso en
    Respuestas. Sin costo de API: solo lee y compara lo ya extraído (`comparar_presupuesto_general`
    es matemática pura de emparejamiento de nombres, no una llamada a la IA)."""
    # Los montos se leen SIEMPRE por `numero_desde_texto`, aunque ya se saneen al extraer: hay
    # versiones guardadas antes del saneo, y un monto en texto haría fallar con TypeError la resta
    # de abajo — y con ella las páginas Respuestas y Presupuesto completas.
    versiones = [v for v in ((proyecto.get("presupuesto_general") or {}).get("versiones") or [])
                 if isinstance(v, dict)]
    if not versiones:
        return {"tiene_v0": False, "hay_comparacion": False, "filas": [],
                "total_inicial": None, "total_final": None, "diferencia_total": None,
                "n_versiones": 0}
    v0, vf = versiones[0], versiones[-1]
    hay_comparacion = len(versiones) > 1
    if hay_comparacion:
        filas = comparar_presupuesto_general(v0.get("items") or [], vf.get("items") or [])
        total_final = numero_desde_texto(vf.get("total"))
    else:
        filas = [{"item": it.get("item"), "costo_inicial": numero_desde_texto(it.get("monto")),
                  "costo_final": None, "diferencia": None}
                 for it in (v0.get("items") or []) if isinstance(it, dict)]
        total_final = None
    total_inicial = numero_desde_texto(v0.get("total"))
    moneda, moneda_final = v0.get("moneda") or "CLP", vf.get("moneda") or "CLP"
    if moneda != moneda_final:             # pesos contra UF: restar no tiene sentido
        filas = [dict(f, diferencia=None) for f in filas]
    detallado, detallado_final = bool(v0.get("detallado")), bool(vf.get("detallado"))
    # Versión con solo el detalle: su total real es el del cuadro del SEP, que escribe el revisor.
    # `detallado` queda en True solo mientras ese total falte.
    es_detalle, es_detalle_final = detallado, detallado_final
    suma_detalle, suma_detalle_final = total_inicial, total_final
    sep, sep_final = _total_sep(proyecto, "inicial", _vigencia_presupuesto(proyecto, "inicial")), _total_sep(proyecto, "final", _vigencia_presupuesto(proyecto, "final"))
    if detallado and sep is not None:
        total_inicial, detallado = sep, False
    if hay_comparacion and detallado_final and sep_final is not None:
        total_final, detallado_final = sep_final, False
    diferencia_total = (
        total_final - total_inicial
        if (hay_comparacion and moneda == moneda_final and detallado == detallado_final
            and total_inicial is not None and total_final is not None) else None
    )
    return {"tiene_v0": True, "hay_comparacion": hay_comparacion, "filas": filas,
            "total_inicial": total_inicial, "total_final": total_final,
            "diferencia_total": diferencia_total, "n_versiones": len(versiones),
            "es_detalle": es_detalle, "es_detalle_final": es_detalle_final,
            "suma_detalle": suma_detalle, "suma_detalle_final": suma_detalle_final,
            "total_sep": sep, "total_sep_final": sep_final,
            "detallado": detallado, "detallado_final": detallado_final,
            "moneda": moneda, "moneda_final": moneda_final,
            "fecha_inicial": v0.get("fecha"), "fecha_final": vf.get("fecha") if hay_comparacion else None}


def _tipos_respaldo(item: str, items: dict, labels: dict) -> tuple:
    """Tipos de documento con que se puede clasificar un respaldo en Respuestas: (opciones,
    preselección). Solo los del ítem observado (dic-2026, pedido del usuario): con uno solo la
    plantilla no muestra selector. Catálogo completo únicamente si el ítem no tiene tipos propios
    ("coherencia" o ítem no mapeado)."""
    tds = [t for t in (items.get(item) or {}).get("tipo_docs", []) if t in labels]
    if item in labels:                      # el tipo homónimo del ítem va primero (preseleccionado)
        tds = [item] + [t for t in tds if t != item]
    return [{"key": k, "label": labels[k]} for k in (tds or labels)], (tds[0] if tds else "")


@app.get("/proyecto/{proyecto_id}/respuestas", response_class=HTMLResponse)
async def pagina_respuestas(request: Request, proyecto_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    # Defensivo: sanea referencias a documentos ya borrados que hayan quedado huérfanas en
    # adjuntos_pendientes/rondas[].adjuntos ANTES de este fix (nov-2026) — así el link roto
    # desaparece solo, al abrir la página, sin esperar a que se borre otro documento más.
    if _purgar_adjuntos_huerfanos(proyecto):
        (await asyncio.to_thread(db.save_proyecto, proyecto))

    # Solo entran al flujo las observaciones APROBADAS (las que se enviaron al consultor).
    aprobadas = [o for o in proyecto.get("observaciones", []) if o.get("estado") == "aprobada"]
    orden_item = {ITEMS_SEP[k]["nombre"]: i for i, k in enumerate(ITEMS_ORDEN)}
    grupos = {}
    for o in aprobadas:
        nombre = o.get("item_nombre") or "Otras observaciones"
        grupos.setdefault(nombre, {"key": o.get("item", ""), "obs": []})
        opciones_td, preselect = _tipos_respaldo(o.get("item"), ITEMS_SEP, TIPO_DOC_LABELS)
        pendientes = (o.get("subsanacion") or {}).get("adjuntos_pendientes", [])
        grupos[nombre]["obs"].append({"obs": o, "sub": _estado_subsanacion(o),
                                      "tipo_docs": opciones_td, "preselect": preselect,
                                      "adjuntos_pendientes": pendientes})
    grupos_lista = [{"nombre": n, "key": g["key"], "obs": g["obs"]}
                    for n, g in sorted(grupos.items(), key=lambda kv: orden_item.get(kv[0], 999))]

    subs = [_estado_subsanacion(o) for o in aprobadas]
    total = len(aprobadas)
    n_resueltas = sum(1 for s in subs if s["estado"] == "resuelta")
    n_no_resueltas = sum(1 for s in subs if s["estado"] == "no_resuelta")
    # "esperando" agrupa dos casos: ronda 1 nunca respondida (esperando propiamente) y ronda 2
    # tras una reiteración del revisor (re-observada) — se distinguen igual que en el badge de
    # cada observación (ver sub-reobservada en respuestas.html).
    n_reobservadas = sum(1 for s in subs if s["estado"] == "esperando" and (s["ronda_actual"] or 0) > 1)
    n_esperando = sum(1 for s in subs if s["estado"] == "esperando" and (s["ronda_actual"] or 0) <= 1)

    return templates.TemplateResponse("respuestas.html", {
        "request": request, "user": user, "proyecto": proyecto,
        "costo_api": _costo_para_vista(proyecto),
        "grupos": grupos_lista, "total": total, "n_resueltas": n_resueltas,
        "n_no_resueltas": n_no_resueltas, "n_esperando": n_esperando,
        "n_reobservadas": n_reobservadas, "max_rondas": MAX_RONDAS_SUBSANACION,
        # Selector de estado del encabezado — mismo formato que usa proyecto.html.
        "estados_proyecto_opciones": [(e, ESTADOS_PROYECTO_COLOR_SOLIDO[e]) for e in ESTADOS_PROYECTO],
        # Ítems con botón de "evaluar en conjunto" (sep-2026) — el resto del panel no lo muestra.
        "items_evaluacion_conjunta": ITEMS_EVALUACION_CONJUNTA,
        "presupuesto_resumen": _resumen_presupuesto_general(proyecto),
    })


@app.get("/proyecto/{proyecto_id}/presupuesto", response_class=HTMLResponse)
async def pagina_presupuesto(request: Request, proyecto_id: str):
    """Compara ítem por ítem el cuadro RESUMEN GENERAL del presupuesto entre la versión inicial
    (revisada al analizar el ítem Presupuesto) y la última versión entregada por el consultor en
    una respuesta de subsanación — para que el revisor registre en el SEP los cambios de
    presupuesto entre versiones antes de dar por admitido o rechazado el proyecto. NO es el
    presupuesto detallado (partidas con precio unitario, comparado aparte contra la tabla de
    precios referenciales en el propio ítem Presupuesto)."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    resumen = _resumen_presupuesto_general(proyecto)
    return templates.TemplateResponse("presupuesto.html", {
        "request": request, "user": user, "proyecto": proyecto,
        "costo_api": _costo_para_vista(proyecto),
        "resumen": resumen,
        # Un presupuesto solo detallado no es el costo total (falta IVA, gastos generales…): no se pasa a UF.
        "uf_apertura": await asyncio.to_thread(_uf_apertura_concurso, proyecto,
                                               None if resumen.get("detallado") else resumen.get("total_inicial"),
                                               resumen.get("moneda") or "CLP"),
    })


@app.post("/proyecto/{proyecto_id}/presupuesto/usar-uf-resumen")
async def usar_uf_calculada_en_resumen(request: Request, proyecto_id: str):
    """Guarda en Resumen (`costo_total_uf`) el total del Presupuesto inicial ya convertido a UF
    con el valor de apertura del concurso (botón "Usar en Resumen" de la pestaña Presupuesto) —
    así ese campo no depende de que la IA lo haya adivinado bien del texto del presupuesto, ni de
    que el revisor lo tipee a mano. Si el revisor después edita el campo directo en Resumen, ese
    valor manda ahí — este botón solo ESCRIBE una vez, no mantiene un vínculo permanente."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    resumen_pres = _resumen_presupuesto_general(proyecto)
    uf = await asyncio.to_thread(_uf_apertura_concurso, proyecto,
                                 None if resumen_pres.get("detallado") else resumen_pres.get("total_inicial"),
                                 resumen_pres.get("moneda") or "CLP")
    if uf.get("calculado"):
        proyecto.setdefault("resumen", {})["costo_total_uf"] = _fmt_uf(uf["calculado"])
        (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/presupuesto?uf_ok=1", status_code=302)


@app.post("/proyecto/{proyecto_id}/presupuesto/extraer")
async def extraer_presupuesto_general_manual(request: Request, proyecto_id: str):
    """Botón "Extraer datos" de la página Presupuesto — respaldo MANUAL para los casos donde el
    flujo automático (versión 0 al analizar el ítem Presupuesto, versión N al registrar una
    respuesta de subsanación con adjunto nuevo) nunca corrió, típicamente proyectos que ya se
    revisaron antes de que existiera esta función: el ítem Presupuesto quedó resuelto en una
    ronda anterior y no vuelve a analizarse, así que la extracción automática no tiene gatillo.

    Relee directamente de los documentos YA SUBIDOS con `tipo_doc=="presupuesto"` — la
    presentación más antigua (inicial) y la más reciente (agrupando por día calendario, mismo
    criterio que `_solo_version_vigente`), y REEMPLAZA las versiones guardadas por esas dos. Es
    un atajo manual, no compite con el método automático (que sigue siendo el prioritario para
    proyectos nuevos): tras este reemplazo, si más adelante llega una respuesta de subsanación
    con un presupuesto nuevo, el flujo automático simplemente agrega la versión N siguiente."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)

    docs_presupuesto = [d for d in proyecto.get("documentos", []) if d.get("tipo_doc") == "presupuesto"]
    if not docs_presupuesto:
        return RedirectResponse(url=f"/proyecto/{proyecto_id}/presupuesto?extraer=sindocs",
                                status_code=302)

    # Los que el consultor entregó en una respuesta son la versión corregida, aunque se hayan subido
    # el mismo día que el inicial: antes, por fecha sola, se leían juntos como una única versión.
    ids_respuesta = {a.get("id") for o in proyecto.get("observaciones", [])
                     for sub in [o.get("subsanacion") or {}]
                     for a in (sub.get("adjuntos_pendientes") or [])
                     + [x for r in (sub.get("rondas") or []) for x in (r.get("adjuntos") or [])]}
    originales = [d for d in docs_presupuesto if d.get("id") not in ids_respuesta]
    respuestas = [d for d in docs_presupuesto if d.get("id") in ids_respuesta]
    separar = bool(originales and respuestas)
    docs_ordenados = sorted(docs_presupuesto, key=lambda d: d.get("fecha_subida") or "")
    fecha_inicial = docs_ordenados[0].get("fecha_subida") or ""
    fecha_final = docs_ordenados[-1].get("fecha_subida") or ""
    dia_inicial, dia_final = fecha_inicial[:10], fecha_final[:10]
    if separar:
        fecha_inicial = min(d.get("fecha_subida") or "" for d in originales)
        fecha_final = max(d.get("fecha_subida") or "" for d in respuestas)
        dia_inicial, dia_final = fecha_inicial[:10], fecha_final[:10]
    dos_presentaciones = separar or dia_final != dia_inicial
    ids_iniciales = {d.get("id") for d in (originales if separar else docs_presupuesto)
                     if (d.get("fecha_subida") or "")[:10] == dia_inicial}
    ids_finales = {d.get("id") for d in (respuestas if separar else docs_presupuesto)
                   if (d.get("fecha_subida") or "")[:10] == dia_final}

    await asyncio.to_thread(_restaurar_archivos_necesarios, proyecto_id, proyecto.get("documentos", []))
    documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))
    docs_ct = [d for d in documentos_con_texto if d.get("tipo_doc") == "presupuesto"]
    docs_iniciales = [d for d in docs_ct if d.get("id") in ids_iniciales]
    ruta = str(UPLOAD_DIR / proyecto_id)
    acc_costo = iniciar_costo()

    # Las dos extracciones son independientes (distinta presentación, mismo prompt) — en paralelo
    # en vez de una tras otra cuando hay dos días.
    if dos_presentaciones:
        docs_finales = [d for d in docs_ct if d.get("id") in ids_finales]
        datos_inicial, datos_final = await asyncio.gather(
            extraer_presupuesto_general(docs_iniciales, ruta),
            extraer_presupuesto_general(docs_finales, ruta))
    else:
        datos_inicial = await extraer_presupuesto_general(docs_iniciales, ruta)
        datos_final = None

    # Reemplaza las versiones guardadas SOLO si salió todo lo que correspondía: con una sola
    # presentación, que salga esa; con dos, que salgan las DOS. Si se esperaban dos y solo una
    # extrajo ítems, NO se reemplaza nada — guardar solo esa dejaría una "versión inicial" que en
    # realidad es la más reciente (o viceversa), y la comparación mostraría datos incorrectos sin
    # avisar. Se prefiere conservar lo que ya había y que el revisor reintente.
    versiones_nuevas = []
    if datos_inicial.get("items"):
        versiones_nuevas.append({"fecha": fecha_inicial, "origen": "extraccion_manual",
                                 "items": datos_inicial["items"], "total": datos_inicial.get("total"),
                                 "moneda": datos_inicial.get("moneda"),
                                 "detallado": bool(datos_inicial.get("detallado"))})
    if dos_presentaciones and datos_final and datos_final.get("items"):
        versiones_nuevas.append({"fecha": fecha_final, "origen": "extraccion_manual",
                                 "items": datos_final["items"], "total": datos_final.get("total"),
                                 "moneda": datos_final.get("moneda"),
                                 "detallado": bool(datos_final.get("detallado"))})

    n_esperadas = 2 if dos_presentaciones else 1
    proyecto_fresco = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if proyecto_fresco:
        if len(versiones_nuevas) == n_esperadas:
            proyecto_fresco["presupuesto_general"] = {"versiones": versiones_nuevas}
        _registrar_costo(proyecto_fresco, "presupuesto", acc_costo)
        (await asyncio.to_thread(db.save_proyecto, proyecto_fresco))
    if len(versiones_nuevas) == n_esperadas:
        estado = "ok"
    elif versiones_nuevas:
        estado = "parcial"   # se esperaban 2 presentaciones, solo se pudo extraer 1 — no se guarda
    else:
        estado = "vacio"     # no se pudo extraer nada — no se guarda

    return RedirectResponse(url=f"/proyecto/{proyecto_id}/presupuesto?extraer={estado}",
                            status_code=302)


@app.post("/proyecto/{proyecto_id}/observacion/{obs_id}/responder")
async def registrar_respuesta_subsanacion(
    request: Request, proyecto_id: str, obs_id: str,
    respuesta: str = Form(...), evaluacion: str = Form(...), comentario: str = Form(""),
    ia_recomendacion: str = Form(""), ia_fundamento: str = Form("")
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    obs = next((o for o in proyecto.get("observaciones", []) if o["id"] == obs_id), None)
    if not obs or obs.get("estado") != "aprobada":
        raise HTTPException(status_code=404, detail="Observación no válida para subsanación")
    if evaluacion not in ("resuelta", "reiterada"):
        raise HTTPException(status_code=400, detail="Evaluación no válida")

    sub = _estado_subsanacion(obs)
    if sub["puede_responder"] and respuesta.strip():
        obs.setdefault("subsanacion", {}).setdefault("rondas", [])
        ronda = {
            "ronda": sub["ronda_actual"],
            "respuesta": respuesta.strip(),
            "evaluacion": evaluacion,
            "comentario": comentario.strip(),
            "fecha": _ahora().isoformat(),
            "por": user["nombre"],
        }
        # Si el revisor consultó a la IA antes de decidir, se guarda su recomendación como
        # registro (queda visible en el hilo, junto al veredicto humano).
        if ia_recomendacion in ("resuelta", "no_resuelta"):
            ronda["ia_recomendacion"] = ia_recomendacion
            ronda["ia_fundamento"] = (ia_fundamento or "").strip()
        # Documentos de respaldo que el consultor entregó junto a esta respuesta (subidos antes
        # vía adjuntar-respaldo) — pasan de "pendientes" a formar parte de esta ronda.
        pendientes = obs["subsanacion"].get("adjuntos_pendientes", [])
        if pendientes:
            ronda["adjuntos"] = pendientes
            obs["subsanacion"]["adjuntos_pendientes"] = []
        obs["subsanacion"]["rondas"].append(ronda)

        # Nueva versión del presupuesto general: si esta respuesta (de CUALQUIER ítem, dic-2026: el
        # presupuesto corregido suele venir con otra observación) trae un adjunto clasificado como tipo_doc "presupuesto" (no "cubicaciones",
        # que es el detalle de cantidades, no el cuadro resumen), se extrae y se agrega como
        # versión nueva — la comparación en /presupuesto siempre usa la ÚLTIMA versión guardada.
        ids_presupuesto = []
        if pendientes:
            docs_by_id = {d["id"]: d for d in proyecto.get("documentos", [])}
            ids_presupuesto = [a["id"] for a in pendientes
                               if (docs_by_id.get(a["id"]) or {}).get("tipo_doc") == "presupuesto"]

        # La decisión del revisor (resuelta/reiterada) se GUARDA PRIMERO y no depende de nada más:
        # antes se guardaba después de la extracción con IA, así que una falla ahí (BD, archivo,
        # timeout) la perdía. Además evita que la copia del proyecto quede esperando a la IA.
        (await asyncio.to_thread(db.save_proyecto, proyecto))

        if ids_presupuesto:
            # Tarea secundaria y aislada: si falla, la ronda ya quedó registrada; el revisor puede
            # regenerar la comparación con "Extraer datos" en /presupuesto.
            try:
                await asyncio.to_thread(_restaurar_archivos_necesarios, proyecto_id,
                                        proyecto.get("documentos", []))
                documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))
                docs_nuevo = [d for d in documentos_con_texto if d.get("id") in ids_presupuesto]
                acc_costo = iniciar_costo()
                datos_pg = await extraer_presupuesto_general(docs_nuevo, str(UPLOAD_DIR / proyecto_id))
                if datos_pg.get("items"):
                    # Copia FRESCA: la extracción tarda segundos y el proyecto pudo cambiar.
                    proyecto_fresco = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
                    if proyecto_fresco:
                        proyecto_fresco.setdefault("presupuesto_general", {}).setdefault(
                            "versiones", []).append({
                                "fecha": _ahora().isoformat(), "origen": f"subsanacion:{obs_id}",
                                "items": datos_pg["items"], "total": datos_pg.get("total"),
                                "moneda": datos_pg.get("moneda"),
                                "detallado": bool(datos_pg.get("detallado")),
                            })
                        _registrar_costo(proyecto_fresco, "presupuesto", acc_costo)
                        (await asyncio.to_thread(db.save_proyecto, proyecto_fresco))
            except Exception as e:
                print(f"⚠️ versión de presupuesto tras subsanación {obs_id} no se pudo extraer: "
                      f"{type(e).__name__}: {e}")
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/respuestas#obs-{obs_id}", status_code=302)


@app.post("/proyecto/{proyecto_id}/observacion/{obs_id}/evaluar-respuesta")
async def evaluar_respuesta_ia(request: Request, proyecto_id: str, obs_id: str):
    """AJAX: la IA evalúa si la respuesta del consultor (aún sin guardar) resuelve la
    observación, usando todos los antecedentes del proyecto. Devuelve JSON con recomendación +
    fundamento — es un apoyo, la decisión final la toma el revisor."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "sesion"}, status_code=401)
    try:
        proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
        if not proyecto:
            return JSONResponse({"ok": False, "error": "proyecto no encontrado"}, status_code=404)
        obs = next((o for o in proyecto.get("observaciones", []) if o["id"] == obs_id), None)
        if not obs:
            return JSONResponse({"ok": False, "error": "observación no encontrada"}, status_code=404)
        form = await request.form()
        respuesta = (form.get("respuesta") or "").strip()
        if not respuesta:
            return JSONResponse({"ok": False, "error": "vacio"}, status_code=400)

        concurso_id = _extraer_concurso_id(proyecto.get("codigo_sep", ""))
        concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
        bases_texto = concurso.get("bases_texto", "") if concurso else ""

        # Incluir siempre los adjuntos que el consultor entregó con esta respuesta, aunque su
        # tipo_doc no sea del ítem observado.
        pendientes = (obs.get("subsanacion") or {}).get("adjuntos_pendientes", [])
        doc_ids_extra = [a.get("id") for a in pendientes]

        # Si algún documento que necesita visión (escaneado, plano, prueba de bombeo) perdió su
        # archivo físico tras un redeploy, lo recupera desde Postgres — mismo helper que usa
        # `_analizar_item_fondo()` antes de `analizar_item()`. Sin esto, `evaluar_respuesta_
        # subsanacion()` no podría renderizarlo aunque el proyecto lo tenga guardado en la base.
        await asyncio.to_thread(_restaurar_archivos_necesarios, proyecto_id,
                                proyecto.get("documentos", []))
        documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))

        # Cuántas observaciones aprobadas tiene ESTE ítem: los antecedentes que se le mandan a la
        # IA son los mismos para todas ellas, así que con varias conviene cachearlos en vez de
        # pagarlos frescos una vez por observación (ver `evaluar_respuesta_subsanacion`).
        item_obs = obs.get("item", "")
        n_obs_item = sum(1 for o in proyecto.get("observaciones", [])
                         if o.get("estado") == "aprobada" and o.get("item", "") == item_obs)

        # Si ya hubo una ronda reiterada, la "Contra Observación" que el revisor escribió ahí
        # suele acotar o precisar el punto (ej. "falta específicamente el cálculo de X") — se
        # suma al texto de la observación original con la MISMA categoría que esta, no como un
        # dato aparte, para que la IA evalúe la ronda nueva contra el foco real, no solo el
        # enunciado genérico inicial.
        observacion_texto = obs.get("texto", "")
        rondas_previas = (obs.get("subsanacion") or {}).get("rondas", [])
        if rondas_previas:
            ultima_ronda = rondas_previas[-1]
            contra_obs = (ultima_ronda.get("comentario") or "").strip()
            if ultima_ronda.get("evaluacion") == "reiterada" and contra_obs:
                observacion_texto += f"\n\nContra Observación del revisor (ronda {ultima_ronda.get('ronda')}, tras la respuesta anterior): {contra_obs}"

        clave_antidup = ("evaluar-respuesta", obs_id, respuesta)
        resultado = _resultado_antidup(clave_antidup)
        if resultado is not None:
            return JSONResponse({"ok": True, "recomendacion": resultado.get("recomendacion", ""),
                                 "fundamento": resultado.get("fundamento", ""),
                                 "costo_api": _costo_para_vista(proyecto)})

        acc_costo = iniciar_costo()
        resultado = await evaluar_respuesta_subsanacion(
            observacion_texto=observacion_texto,
            referencia=obs.get("referencia_normativa", ""),
            respuesta_consultor=respuesta, item_key=item_obs,
            documentos=documentos_con_texto, resumen=proyecto.get("resumen", {}),
            bases_texto=bases_texto, concurso_id=concurso_id, doc_ids_extra=doc_ids_extra,
            n_obs_item=n_obs_item, ruta_uploads=str(UPLOAD_DIR / proyecto_id),
            criterios=await asyncio.to_thread(_criterios_enfasis_combinados, item_obs, concurso),
        )
        _guardar_antidup(clave_antidup, resultado)

        # Esta ruta no modifica el proyecto (solo devuelve la recomendación por AJAX), pero el
        # costo sí hay que persistirlo. Se relee FRESCO antes de guardar porque la evaluación
        # tarda decenas de segundos y en ese lapso un análisis en segundo plano pudo haber
        # escrito sus observaciones — guardar la copia vieja las borraría.
        proyecto_fresco = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
        costo_api = None
        if proyecto_fresco:
            _registrar_costo(proyecto_fresco, "subsanacion", acc_costo)
            (await asyncio.to_thread(db.save_proyecto, proyecto_fresco))
            # Esta ruta es AJAX puro (no recarga la página) — sin esto el contador de costo del
            # encabezado quedaba "congelado" en el valor con el que se cargó la página, aunque el
            # costo sí se hubiera sumado y guardado bien en el servidor (bug reportado sep-2026:
            # "hice un par [de evaluaciones] que no suma nada" — el número real estaba bien, solo
            # no se refrescaba en pantalla). Se manda el desglose completo para que el JS reponga
            # el panel entero, no solo el total.
            costo_api = _costo_para_vista(proyecto_fresco)
            if costo_api:
                costo_api["actualizado"] = _fmt_fecha(costo_api["actualizado"], con_hora=True)

        return JSONResponse({"ok": True, "recomendacion": resultado.get("recomendacion", ""),
                             "fundamento": resultado.get("fundamento", ""), "costo_api": costo_api})
    except Exception as e:
        import traceback
        print(f"❌ ERROR en evaluar-respuesta {obs_id}: {type(e).__name__}: {e}")
        print(traceback.format_exc())
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)


@app.post("/proyecto/{proyecto_id}/item/{item_key}/evaluar-respuestas-item")
async def evaluar_respuestas_item_ia(request: Request, proyecto_id: str, item_key: str):
    """AJAX: evalúa TODAS las observaciones aprobadas de un mismo ítem en una sola llamada a la
    IA, en vez de una por una — solo para ítems donde las observaciones no son independientes
    entre sí (`ITEMS_EVALUACION_CONJUNTA`: Diseño Hidráulico y Diseño Fotovoltaico). Ruta NUEVA e
    independiente de `/observacion/{obs_id}/evaluar-respuesta`, que sigue intacta para el resto
    de los ítems del panel.

    El cliente manda, en el campo `datos` (JSON), un mapa {obs_id: respuesta} con las respuestas
    (aún sin guardar) que el revisor ya transcribió para ese ítem — mismo patrón que la
    evaluación individual, que tampoco guarda nada hasta que el revisor decide 'Marcar como
    resuelta'/'Reiterar'."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "sesion"}, status_code=401)
    if item_key not in ITEMS_EVALUACION_CONJUNTA:
        return JSONResponse({"ok": False, "error": "ítem no habilitado para evaluación conjunta"},
                            status_code=400)
    try:
        proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
        if not proyecto:
            return JSONResponse({"ok": False, "error": "proyecto no encontrado"}, status_code=404)
        form = await request.form()
        try:
            respuestas_por_obs = json.loads(form.get("datos") or "{}")
        except json.JSONDecodeError:
            return JSONResponse({"ok": False, "error": "datos inválidos"}, status_code=400)
        if not respuestas_por_obs:
            return JSONResponse({"ok": False, "error": "vacio"}, status_code=400)

        concurso_id = _extraer_concurso_id(proyecto.get("codigo_sep", ""))
        concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
        bases_texto = concurso.get("bases_texto", "") if concurso else ""

        await asyncio.to_thread(_restaurar_archivos_necesarios, proyecto_id,
                                proyecto.get("documentos", []))
        documentos_con_texto = await _con_texto(proyecto_id, proyecto.get("documentos", []))

        # Arma la lista de observaciones a evaluar — mismo criterio de "Contra Observación" que
        # la ruta individual (si ya hubo una ronda reiterada, ese comentario del revisor se suma
        # al texto de la observación para que la IA evalúe la ronda nueva contra el foco real).
        observaciones_lote = []
        for obs_id, respuesta in respuestas_por_obs.items():
            obs = next((o for o in proyecto.get("observaciones", []) if o["id"] == obs_id), None)
            if not obs or obs.get("item") != item_key:
                continue
            respuesta = (respuesta or "").strip()
            if not respuesta:
                continue
            observacion_texto = obs.get("texto", "")
            rondas_previas = (obs.get("subsanacion") or {}).get("rondas", [])
            if rondas_previas:
                ultima_ronda = rondas_previas[-1]
                contra_obs = (ultima_ronda.get("comentario") or "").strip()
                if ultima_ronda.get("evaluacion") == "reiterada" and contra_obs:
                    observacion_texto += (f"\n\nContra Observación del revisor (ronda "
                                          f"{ultima_ronda.get('ronda')}, tras la respuesta "
                                          f"anterior): {contra_obs}")
            pendientes_obs = (obs.get("subsanacion") or {}).get("adjuntos_pendientes", [])
            observaciones_lote.append({
                "obs_id": obs_id, "texto": observacion_texto,
                "referencia": obs.get("referencia_normativa", ""),
                "respuesta_consultor": respuesta,
                "doc_ids_extra": [a.get("id") for a in pendientes_obs],
            })
        if not observaciones_lote:
            return JSONResponse({"ok": False, "error": "sin observaciones válidas para evaluar"},
                                status_code=400)

        clave_antidup = ("evaluar-respuestas-item", proyecto_id, item_key,
                         tuple(sorted(respuestas_por_obs.items())))
        resultados = _resultado_antidup(clave_antidup)
        if resultados is not None:
            return JSONResponse({"ok": True, "resultados": resultados,
                                 "costo_api": _costo_para_vista(proyecto)})

        acc_costo = iniciar_costo()
        resultados = await evaluar_respuestas_item(
            observaciones=observaciones_lote, item_key=item_key,
            documentos=documentos_con_texto, resumen=proyecto.get("resumen", {}),
            bases_texto=bases_texto, concurso_id=concurso_id,
            ruta_uploads=str(UPLOAD_DIR / proyecto_id),
            criterios=await asyncio.to_thread(_criterios_enfasis_combinados, item_key, concurso),
        )
        _guardar_antidup(clave_antidup, resultados)

        proyecto_fresco = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
        costo_api = None
        if proyecto_fresco:
            _registrar_costo(proyecto_fresco, "subsanacion", acc_costo)
            (await asyncio.to_thread(db.save_proyecto, proyecto_fresco))
            costo_api = _costo_para_vista(proyecto_fresco)
            if costo_api:
                costo_api["actualizado"] = _fmt_fecha(costo_api["actualizado"], con_hora=True)

        return JSONResponse({"ok": True, "resultados": resultados, "costo_api": costo_api})
    except Exception as e:
        import traceback
        print(f"❌ ERROR en evaluar-respuestas-item {item_key}: {type(e).__name__}: {e}")
        print(traceback.format_exc())
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)


@app.post("/proyecto/{proyecto_id}/observacion/{obs_id}/adjuntar-respaldo")
async def adjuntar_respaldo_subsanacion(
    request: Request, proyecto_id: str, obs_id: str,
    archivo: UploadFile = File(...), tipo_doc: str = Form(...)
):
    """AJAX: sube un documento de respaldo que el consultor entregó con su respuesta. El archivo
    se agrega como documento del proyecto (canónico, con extracción + respaldo en Postgres, igual
    que la página Documentos) y se enlaza a la observación como adjunto PENDIENTE de la respuesta
    en curso — así la IA lo ve al evaluar y queda registrado en la ronda al decidir."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "sesion"}, status_code=401)
    try:
        proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
        if not proyecto:
            return JSONResponse({"ok": False, "error": "proyecto no encontrado"}, status_code=404)
        obs = next((o for o in proyecto.get("observaciones", []) if o["id"] == obs_id), None)
        if not obs:
            return JSONResponse({"ok": False, "error": "observación no encontrada"}, status_code=404)
        if not archivo.filename:
            return JSONResponse({"ok": False, "error": "sin archivo"}, status_code=400)

        ext = Path(archivo.filename).suffix.lower()
        doc_id = str(uuid.uuid4())[:8]
        filename = f"{doc_id}{ext}"
        filepath = UPLOAD_DIR / proyecto_id / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)
        content = await archivo.read()
        with open(filepath, "wb") as f:
            f.write(content)
        await asyncio.to_thread(db.guardar_archivo, proyecto_id, doc_id, filename, content)
        texto = await asyncio.to_thread(extract_text, str(filepath), ext)
        texto_guardado = truncar_texto_guardado(texto)
        label = TIPO_DOC_LABELS.get(tipo_doc, tipo_doc)
        doc = {
            "id": doc_id, "nombre_original": archivo.filename, "filename": filename,
            "tipo_doc": tipo_doc, "tipo_doc_label": label,
            "fecha_subida": _ahora().isoformat(),
            "texto_len": _texto_len(texto_guardado),
            "analizado": False, "origen_subsanacion": obs_id,
        }
        proyecto.setdefault("documentos", []).append(doc)
        obs.setdefault("subsanacion", {}).setdefault("adjuntos_pendientes", []).append(
            {"id": doc_id, "nombre": archivo.filename, "tipo_label": label})
        (await asyncio.to_thread(db.save_proyecto, proyecto))
        await asyncio.to_thread(db.set_texto_documento, proyecto_id, doc_id, texto_guardado)
        return JSONResponse({"ok": True, "doc": {"id": doc_id, "nombre": archivo.filename,
                                                 "tipo_label": label}})
    except Exception as e:
        import traceback
        print(f"❌ ERROR en adjuntar-respaldo {obs_id}: {type(e).__name__}: {e}")
        print(traceback.format_exc())
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)


@app.post("/proyecto/{proyecto_id}/observacion/{obs_id}/quitar-respaldo/{doc_id}")
async def quitar_respaldo_subsanacion(request: Request, proyecto_id: str, obs_id: str, doc_id: str):
    """AJAX: quita un respaldo adjuntado por error en la ronda EN CURSO y lo elimina del expediente.
    Sirve para proyectos y modificaciones. Solo acepta documentos que se subieron desde esa misma
    observación y siguen pendientes — los de rondas ya cerradas no se tocan."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "sesion"}, status_code=401)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    obs = next((o for o in (proyecto or {}).get("observaciones", []) if o["id"] == obs_id), None)
    pendientes = ((obs or {}).get("subsanacion") or {}).get("adjuntos_pendientes", [])
    doc = next((d for d in (proyecto or {}).get("documentos", []) if d["id"] == doc_id), None)
    if not doc or doc.get("origen_subsanacion") != obs_id or doc_id not in {a.get("id") for a in pendientes}:
        return JSONResponse({"ok": False, "error": "documento no encontrado"}, status_code=404)
    proyecto["documentos"] = [d for d in proyecto["documentos"] if d["id"] != doc_id]
    _purgar_adjuntos_huerfanos(proyecto)
    (await asyncio.to_thread(db.save_proyecto, proyecto))
    (UPLOAD_DIR / proyecto_id / doc["filename"]).unlink(missing_ok=True)
    await asyncio.to_thread(db.eliminar_archivo, proyecto_id, doc_id)
    await asyncio.to_thread(db.eliminar_texto_documento, proyecto_id, doc_id)
    return JSONResponse({"ok": True})


@app.post("/proyecto/{proyecto_id}/observacion/{obs_id}/subsanacion/deshacer")
async def deshacer_respuesta_subsanacion(request: Request, proyecto_id: str, obs_id: str):
    """Borra la ÚLTIMA ronda registrada (por si el revisor se equivocó al evaluar). Solo quita
    el último registro, conserva los anteriores. Los adjuntos que esa ronda se había llevado
    (ver `registrar_respuesta_subsanacion`, que los mueve de `adjuntos_pendientes` a la ronda al
    guardar) vuelven a `adjuntos_pendientes` — si no, el archivo seguía existiendo como documento
    del proyecto pero dejaba de aparecer en ningún lado de Respuestas."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    proyecto = (await asyncio.to_thread(db.get_proyecto, proyecto_id))
    if not proyecto:
        raise HTTPException(status_code=404)
    obs = next((o for o in proyecto.get("observaciones", []) if o["id"] == obs_id), None)
    if obs and (obs.get("subsanacion") or {}).get("rondas"):
        ronda = obs["subsanacion"]["rondas"].pop()
        adjuntos = ronda.get("adjuntos", [])
        if adjuntos:
            obs["subsanacion"]["adjuntos_pendientes"] = adjuntos + obs["subsanacion"].get("adjuntos_pendientes", [])
        (await asyncio.to_thread(db.save_proyecto, proyecto))
    return RedirectResponse(url=f"/proyecto/{proyecto_id}/respuestas#obs-{obs_id}", status_code=302)


# ─── Modificaciones de Proyecto ──────────────────────────────────────────────
# Sección NUEVA (oct-2026), separada por completo del flujo de Revisión de arriba — evalúa
# solicitudes de modificación a proyectos YA bonificados (Ley 18.450 art. 6°, Reglamento art.
# 33°-39°, Instructivo CNR "Modificaciones de Proyectos" Res. Ex. CNR N°3661/2021, y punto 14
# del "Manual de Supervisión de Obras", Res. Ex. CNR N°8477/2024 — ambos en Drive, carpeta
# "09 - Supervisión de Obras"). Decisión explícita del usuario (oct-2026): reutilizar SOLO
# funciones puras ya probadas (analizar_item() vía `item_override`, _estado_subsanacion(),
# extract_text) — rutas, plantillas y el modelo de datos son propios y viven en registros con
# "tipo":"modificacion" dentro de la misma colección `proyectos`, para no arriesgar el flujo de
# Revisión ya probado con una condicional nueva ahí. Los ítems y tipos de documento SON propios
# (ITEMS_MODIFICACION/TIPO_DOC_LABELS_MODIFICACION en analyzer.py) — las 9 categorías reales del
# SEP para modificaciones (confirmadas por el usuario oct-2026), DISTINTAS de ITEMS_SEP/
# TIPO_DOC_LABELS de la postulación original.
#
# v1 (MVP para empezar a probar con un caso real, sep el usuario): análisis de ítem SÍNCRONO
# (el navegador espera la respuesta de la IA) en vez del patrón de tarea en segundo plano +
# polling de la Revisión normal — más simple y más rápido de tener funcionando; si algún ítem
# con muchas imágenes tarda demasiado y el proxy corta la conexión, se migra a ese mismo patrón
# después. Quedan fuera de este v1 (quedan para la siguiente iteración, ya avisado al usuario):
# comparación automática del Cuadro de variables, prompt de IA comparativo (hoy usa el checklist
# propio de cada categoría, no uno que compare documento a documento contra el original),
# evaluación con IA de las respuestas en Respuestas, y la Ficha de Modificación.

# Categorías de modificación según el punto 2 del Instructivo 2021 — ayuda al revisor a
# clasificar el caso, útil más adelante para la Ficha (no condiciona el análisis todavía).
TIPOS_MODIFICACION = {
    "rediseno":             "Rediseño (mismo método de riego o tipo de obra)",
    "cambio_emplazamiento": "Cambio de emplazamiento de obras",
    "eliminacion_partidas": "Eliminación de partidas",
    "cambio_sin_calculo":   "Cambio sin cálculo hidráulico (marca/modelo/tipo)",
    "nueva_obra_entrega":   "Incorporación de nueva obra de entrega",
    "fuerza_mayor":         "Cambio o eliminación por fuerza mayor",
}

# Correo al que se envía la Ficha una vez sancionada la modificación (pedido del usuario, nov-2026:
# antes secretarias.fomento@). `mailto:` NO puede adjuntar archivos (ninguna convención de email lo
# permite desde una página web) — el botón solo precarga destinatario/asunto/cuerpo; el revisor
# arrastra la Ficha descargada del SEP a mano antes de enviar. Además del `mailto` (respaldo) se arma
# la URL de redacción de Gmail, que se abre directo en una pestaña; la cuenta (ruta `/mail/u/<correo>/`) la pone el
# navegador del revisor (localStorage, ver `abrirGmailFicha` en base.html) — NO va en el repo, que
# es público.
EMAIL_FOMENTO_CNR = "sebastian.silva@cnr.gob.cl"
# Con copia (CC) del correo de la Ficha (nov-2026, pedido del usuario).
EMAIL_CC_FOMENTO_CNR = "secretarias.fomento@cnr.gob.cl"


def _correo_ficha_modificacion(mod: dict) -> tuple:
    asunto = f"Informe de Modificación — {mod.get('codigo_sep', '')}"
    cuerpo = (
        "Estimado Sebastián,\n\nAdjunto envío la Ficha con el informe de Modificación "
        f"solicitada al proyecto {mod.get('codigo_sep', '')}.\n\nAtentamente,"
    )
    return asunto, cuerpo


def _mailto_ficha_modificacion(mod: dict) -> str:
    asunto, cuerpo = _correo_ficha_modificacion(mod)
    return f"mailto:{EMAIL_FOMENTO_CNR}?subject={quote(asunto)}&body={quote(cuerpo)}"


def _gmail_ficha_modificacion(mod: dict) -> str:
    asunto, cuerpo = _correo_ficha_modificacion(mod)
    # Sin `body`: con cuerpo precargado Gmail NO inserta la firma del usuario. El texto se copia al
    # portapapeles al hacer clic (`abrirGmailFicha`) y el revisor lo pega bajo la firma.
    return ("https://mail.google.com/mail/?view=cm&fs=1&to=" + quote(EMAIL_FOMENTO_CNR)
            + "&cc=" + quote(EMAIL_CC_FOMENTO_CNR) + "&su=" + quote(asunto))


@app.get("/modificaciones", response_class=HTMLResponse)
async def modificaciones_dashboard(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mods = (await asyncio.to_thread(db.get_proyectos_ligero, ["id", "codigo_sep", "nombre", "postulante", "tipo_modificacion",
         "estado", "fecha_creacion", "fecha_estado", "revisor", "tipo"], username=user["username"]))
    mods = [m for m in mods if m.get("tipo") == "modificacion"]
    mods.sort(key=lambda m: m.get("fecha_creacion") or "", reverse=True)
    for m in mods:
        m["tipo_modificacion_label"] = TIPOS_MODIFICACION.get(m.get("tipo_modificacion"), "—")
    return templates.TemplateResponse("modificaciones_dashboard.html", {
        "request": request, "user": user, "modificaciones": mods,
        # Mismo criterio que el Inicio de Revisión (nov-2026): un desplegable por concurso +
        # conteo total por estado, y el resumen imprimible/Excel agrupado por concurso.
        "concursos": _agrupar_dashboard_por_concurso(mods),
        "conteo_total": _conteo_estados(mods),
        "resumen_por_concurso": _agrupar_proyectos_por_concurso(mods),
    })


@app.get("/modificacion/nueva", response_class=HTMLResponse)
async def nueva_modificacion_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse("modificacion_nueva.html", {
        "request": request, "user": user, "tipos_modificacion": TIPOS_MODIFICACION,
    })


@app.post("/modificacion/nueva")
async def crear_modificacion(
    request: Request,
    codigo_sep: str = Form(...),
    nombre_proyecto: str = Form(...),
    postulante: str = Form(...),
    tipo_modificacion: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod_id = str(uuid.uuid4())[:8]
    modificacion = {
        "id": mod_id,
        "tipo": "modificacion",
        "codigo_sep": codigo_sep,
        "nombre": nombre_proyecto,
        "postulante": postulante,
        "tipo_modificacion": tipo_modificacion if tipo_modificacion in TIPOS_MODIFICACION else "",
        "revisor": user["username"],
        "revisor_nombre": user["nombre"],
        "estado": "En revisión",
        "fecha_creacion": _ahora().isoformat(),
        "documentos": [],
        "observaciones": [],
    }
    (await asyncio.to_thread(db.save_proyecto, modificacion))
    (UPLOAD_DIR / mod_id).mkdir(exist_ok=True)
    return RedirectResponse(url=f"/modificacion/{mod_id}", status_code=302)


@app.get("/modificacion/{mod_id}", response_class=HTMLResponse)
async def ver_modificacion(request: Request, mod_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    docs_por_tipo = {}
    for d in mod.get("documentos", []):
        docs_por_tipo.setdefault(d.get("tipo_doc"), []).append(d)
    # n_docs por ítem: "mod_coherencia" usa TODOS los documentos (igual que analizar_item() lo
    # trata — ver item_key in ("coherencia", "mod_coherencia")), el resto cuenta solo los de su
    # propio tipo_doc (mismo criterio que items_info en la Revisión normal, ver proyecto.html).
    items_lista = [
        {"key": k, "nombre": ITEMS_MODIFICACION[k]["nombre"],
         "n_docs": len(mod.get("documentos", [])) if k == "mod_coherencia"
                   else sum(len(docs_por_tipo.get(td, [])) for td in ITEMS_MODIFICACION[k]["tipo_docs"]),
         # Documentos de REFERENCIA (plano/presupuesto original): van a la IA, no se revisan.
         "n_ref": sum(len(docs_por_tipo.get(td, []))
                      for td in ITEMS_MODIFICACION[k].get("tipos_docs_referencia", []))}
        for k in ITEMS_MODIFICACION_ORDEN
    ]
    obs_por_item = {}
    for o in mod.get("observaciones", []):
        obs_por_item.setdefault(o.get("item"), []).append(o)
    n_pendientes_respuesta = sum(
        1 for o in mod.get("observaciones", [])
        if o.get("estado") == "aprobada" and _estado_subsanacion(o)["puede_responder"])
    return templates.TemplateResponse("modificacion.html", {
        "request": request, "user": user, "proyecto": mod,
        "items_lista": items_lista, "docs_por_tipo": docs_por_tipo, "obs_por_item": obs_por_item,
        "tipo_doc_opciones": TIPO_DOC_LABELS_MODIFICACION, "tipos_modificacion": TIPOS_MODIFICACION,
        "estados_proyecto_opciones": [(e, ESTADOS_PROYECTO_COLOR_SOLIDO[e]) for e in ESTADOS_PROYECTO],
        "costo_api": _costo_para_vista(mod),
        "n_pendientes_respuesta": n_pendientes_respuesta,
        "mailto_ficha": _mailto_ficha_modificacion(mod), "gmail_ficha": _gmail_ficha_modificacion(mod), "correo_ficha": _correo_ficha_modificacion(mod), "correo_destino": EMAIL_FOMENTO_CNR,
    })


@app.get("/modificacion/{mod_id}/ficha", response_class=HTMLResponse)
async def ficha_modificacion(request: Request, mod_id: str):
    """Informe imprimible de la Modificación (oct-2026, pedido del usuario) — versión reducida
    de `ficha_revision()` con 6 secciones fijas (ver `templates/modificacion_ficha.html`), sobre
    el formato real del Informe de Modificación del SEP. Carta/Calibri 11 en vez de A4/Arial."""
    user = get_current_user(request)
    if not user:
        raise HTTPException(status_code=401)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    try:
        obs_aprobadas = [o for o in mod.get("observaciones", []) if o.get("estado") == "aprobada"]
        orden = {ITEMS_MODIFICACION[k]["nombre"]: i for i, k in enumerate(ITEMS_MODIFICACION_ORDEN)}
        grupos = {}
        for o in obs_aprobadas:
            nombre = o.get("item_nombre") or "Otras observaciones"
            grupos.setdefault(nombre, []).append(o)
        grupos_ficha = [{"nombre": n, "obs": items}
                        for n, items in sorted(grupos.items(), key=lambda kv: orden.get(kv[0], 999))]
        datos_var = mod.get("variables_concurso_datos")
        resultado_var = calcular_variables_concurso(datos_var) if datos_var else None
        return templates.TemplateResponse("modificacion_ficha.html", {
            "request": request, "proyecto": mod, "user": user,
            "concurso_id": _extraer_concurso_id(mod.get("codigo_sep", "")),
            "obs_aprobadas": obs_aprobadas, "grupos_ficha": grupos_ficha,
            "fecha_ficha": _ahora().strftime("%d/%m/%Y"),
            "resumen": mod.get("resumen", {}), "resultado_var": resultado_var,
        })
    except Exception as e:
        import traceback
        print(f"❌ ERROR en ficha_modificacion {mod_id}: {e}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error al generar ficha: {str(e)}")


@app.post("/modificacion/{mod_id}/estado")
async def cambiar_estado_modificacion(request: Request, mod_id: str, estado: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    if estado in ESTADOS_PROYECTO:
        mod["estado"] = estado
        mod["fecha_estado"] = _ahora().isoformat()
        mod["estado_por"] = user["nombre"]
        (await asyncio.to_thread(db.save_proyecto, mod))
    return RedirectResponse(url=_volver_a_modificacion(request, mod_id), status_code=302)


@app.post("/modificacion/{mod_id}/eliminar")
async def eliminar_modificacion(request: Request, mod_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if mod and mod.get("tipo") == "modificacion":
        import shutil
        carpeta = UPLOAD_DIR / mod_id
        if carpeta.exists():
            shutil.rmtree(carpeta)
        (await asyncio.to_thread(db.eliminar_archivos_proyectos, [mod_id]))
        (await asyncio.to_thread(db.delete_proyecto, mod_id))
    return RedirectResponse(url="/modificaciones", status_code=302)


@app.post("/modificacion/{mod_id}/subir")
async def subir_documento_modificacion(
    request: Request, mod_id: str,
    archivo: UploadFile = File(...), tipo_doc: str = Form(...)
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)

    ext = Path(archivo.filename).suffix.lower()
    doc_id = str(uuid.uuid4())[:8]
    filename = f"{doc_id}{ext}"
    filepath = UPLOAD_DIR / mod_id / filename
    filepath.parent.mkdir(parents=True, exist_ok=True)
    content = await archivo.read()
    with open(filepath, "wb") as f:
        f.write(content)
    await asyncio.to_thread(db.guardar_archivo, mod_id, doc_id, filename, content)

    texto = await asyncio.to_thread(extract_text, str(filepath), ext)
    texto_guardado = truncar_texto_guardado(texto)

    doc = {
        "id": doc_id, "nombre_original": archivo.filename, "filename": filename,
        "tipo_doc": tipo_doc, "tipo_doc_label": TIPO_DOC_LABELS_MODIFICACION.get(tipo_doc, tipo_doc),
        "fecha_subida": _ahora().isoformat(), "texto_len": _texto_len(texto_guardado),
        "analizado": False,
    }
    mod["documentos"].append(doc)
    (await asyncio.to_thread(db.save_proyecto, mod))
    await asyncio.to_thread(db.set_texto_documento, mod_id, doc_id, texto_guardado)
    return RedirectResponse(url=f"/modificacion/{mod_id}", status_code=302)


@app.post("/modificacion/{mod_id}/documento/{doc_id}/eliminar")
async def eliminar_documento_modificacion(request: Request, mod_id: str, doc_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    mod["documentos"] = [d for d in mod.get("documentos", []) if d["id"] != doc_id]
    _purgar_adjuntos_huerfanos(mod)
    (await asyncio.to_thread(db.save_proyecto, mod))
    return RedirectResponse(url=f"/modificacion/{mod_id}", status_code=302)


@app.post("/modificacion/{mod_id}/documento/{doc_id}/tipo")
async def actualizar_tipo_documento_modificacion(
    request: Request, mod_id: str, doc_id: str, tipo_doc: str = Form(...)
):
    user = get_current_user(request)
    if not user:
        return {"error": "no autorizado"}
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        return {"error": "modificación no encontrada"}
    doc = next((d for d in mod["documentos"] if d["id"] == doc_id), None)
    if not doc or doc.get("analizado"):
        return {"error": "documento no modificable"}
    label = TIPO_DOC_LABELS_MODIFICACION.get(tipo_doc, tipo_doc.replace("_", " ").title())
    doc["tipo_doc"] = tipo_doc
    doc["tipo_doc_label"] = label
    (await asyncio.to_thread(db.save_proyecto, mod))
    return {"ok": True, "label": label}


@app.post("/modificacion/{mod_id}/revisar-item/{item_key}")
async def revisar_item_modificacion(request: Request, mod_id: str, item_key: str):
    """v1 SÍNCRONO (ver nota al inicio de esta sección) — reutiliza `analizar_item()` tal cual,
    con el checklist estándar del ítem (todavía NO compara contra el proyecto original; eso
    queda para cuando se diseñe el prompt comparativo)."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    if item_key not in ITEMS_MODIFICACION:
        raise HTTPException(status_code=404, detail="Ítem no válido")
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)

    await asyncio.to_thread(_restaurar_archivos_necesarios, mod_id, mod.get("documentos", []))
    documentos_con_texto = await _con_texto(mod_id, mod.get("documentos", []))

    # Contexto común de la modificación (nov-2026): qué cambia, cómo era antes y el cálculo propio
    # del revisor — ver `_contexto_modificacion`.
    contexto_extra = _contexto_modificacion(mod, item_key, documentos_con_texto)

    # Lo ya observado en los OTROS ítems (para no repetirlo) y las pendientes que este ítem pueda
    # resolver (auto-descarte), igual que la Revisión normal (nov-2026). Se excluyen las descartadas.
    observaciones_previas = [
        {"item_nombre": o.get("item_nombre", ""), "texto": o.get("texto", "")}
        for o in mod.get("observaciones", [])
        if o.get("item") and o.get("item") != item_key and o.get("estado") != "descartada"
    ]
    observaciones_pendientes_otros = [
        {"id": o.get("id"), "item_nombre": o.get("item_nombre", ""), "texto": o.get("texto", "")}
        for o in mod.get("observaciones", [])
        if o.get("item") and o.get("item") != item_key and o.get("estado") == "pendiente"
    ]

    # Criterios de énfasis permanentes de Modificaciones (/admin/aprendizaje): los generales de todos
    # sus ítems + los del ítem. Mismo canal que usa la Revisión normal (prioridad en el prompt).
    criterios_enfasis = await asyncio.to_thread(_criterios_modificacion, item_key)

    # Tabla de precios referenciales (común a la Revisión normal y a Modificaciones): solo "Presupuesto
    # modificado", y solo se verifican las partidas nuevas o cambiadas (ver `_partidas_modificadas`).
    tabla_precios = None
    if item_key == "mod_presupuesto":
        precios_data = await asyncio.to_thread(db.get_precios)
        tabla_precios = precios_data.get("items") if precios_data else None

    acc_costo = iniciar_costo()
    try:
        resultado = await analizar_item(
            tabla_precios=tabla_precios, criterios_enfasis=criterios_enfasis,
            item_key=item_key, documentos=documentos_con_texto,
            resumen=mod.get("resumen", {}), ruta_uploads=str(UPLOAD_DIR / mod_id),
            item_override=ITEMS_MODIFICACION[item_key], contexto_extra=contexto_extra,
            observaciones_previas=observaciones_previas,
            observaciones_pendientes_otros=observaciones_pendientes_otros,
        )
    except Exception as e:
        import traceback
        print(f"❌ ERROR en revisar_item_modificacion {item_key}: {e}")
        print(traceback.format_exc())
        return RedirectResponse(url=f"/modificacion/{mod_id}?error=analisis#item-{item_key}",
                                status_code=302)

    if resultado.get("sin_documentos"):
        return RedirectResponse(url=f"/modificacion/{mod_id}?error=sindocs#item-{item_key}",
                                status_code=302)

    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))  # fresco antes de guardar — mismo criterio que el resto de la app
    if not mod:
        return RedirectResponse(url=f"/modificacion/{mod_id}", status_code=302)

    # Reemplaza observaciones previas de este ítem (igual que la Revisión normal) — las
    # agregadas a mano por el revisor (obs["manual"]) se conservan.
    mod["observaciones"] = [
        o for o in mod.get("observaciones", []) if o.get("item") != item_key or o.get("manual")
    ]
    nombre_item = ITEMS_MODIFICACION[item_key]["nombre"]
    docs_incluidos = resultado.get("docs_incluidos", [])
    resumen_docs = ", ".join(d["label"] for d in docs_incluidos)
    for obs in resultado.get("observaciones", []):
        obs["id"] = str(uuid.uuid4())[:8]
        obs["item"] = item_key
        obs["item_nombre"] = nombre_item
        obs["doc_nombre"] = f"{nombre_item} ({resumen_docs})"
        obs["fecha"] = _ahora().isoformat()
        obs["estado"] = _estado_inicial_obs(obs)
        mod["observaciones"].append(obs)

    # Invalidación cruzada: auto-descarta observaciones PENDIENTES de otros ítems que este ítem
    # resolvió (mismo mecanismo y justificación visible que la Revisión normal). No toca las
    # aprobadas ni las ya descartadas.
    mapa_invalidadas = {i.get("id"): i.get("justificacion", "")
                        for i in (resultado.get("invalidadas") or []) if i.get("id")}
    for o in mod["observaciones"]:
        if o.get("id") in mapa_invalidadas and o.get("estado") == "pendiente":
            just = mapa_invalidadas[o["id"]]
            o["estado"] = "descartada"
            o["texto"] = o["texto"] + (f'\n\n[Auto-descartada: resuelta al revisar "{nombre_item}"'
                                       + (f" — {just}" if just else "") + "]")

    mod.setdefault("items_revisados", {})[item_key] = {
        "fecha": _ahora().isoformat(), "docs": docs_incluidos,
        "criterios": resultado.get("criterios", ""),
    }
    _registrar_costo(mod, "revision", acc_costo, detalle=item_key)
    (await asyncio.to_thread(db.save_proyecto, mod))
    # Presupuesto: extrae solo el cuadro resumen (nov-2026) — EN SEGUNDO PLANO para no alargar esta
    # petición (el análisis ya es síncrono y largo); aparece en Presupuesto/Respuestas/Variables
    # en cuanto termina.
    if item_key == "mod_presupuesto":
        tarea = asyncio.create_task(_autoextraer_presupuesto_modificacion(mod_id))
        _tareas_fondo.add(tarea)
        tarea.add_done_callback(_tareas_fondo.discard)
    return RedirectResponse(url=f"/modificacion/{mod_id}?item_ok={item_key}#item-{item_key}",
                            status_code=302)


@app.post("/modificacion/{mod_id}/observacion/agregar-manual")
async def agregar_observacion_manual_modificacion(
    request: Request, mod_id: str,
    item_key: str = Form(...), texto: str = Form(...),
    categoria: str = Form(...), severidad: str = Form(...),
    referencia_normativa: str = Form(""),
):
    """Equivalente a `agregar_observacion_manual()` de la Revisión normal (oct-2026, pedido del
    usuario) — el revisor agrega una observación que la IA no sugirió, eligiendo a qué ítem de
    Modificaciones pertenece. A diferencia de `proyecto.html` (un formulario fijo por grupo ya
    abierto), acá el ítem se elige con un <select> en un único formulario en la pestaña Revisión
    por ítem — así también sirve para un ítem que todavía no tiene ninguna observación (en la
    Revisión normal eso se resuelve con el bloque "Cumple con la normativa", que en Modificaciones
    no existe como tal). Queda marcada `manual=True`: el resto del código ya trata toda
    observación de Modificaciones por igual sin mirar su origen (revisar-item no la borra al
    reemplazar las de su ítem, ver más abajo)."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    if item_key not in ITEMS_MODIFICACION:
        raise HTTPException(status_code=404, detail="Ítem no válido")
    if categoria not in ("tecnica", "legal", "presupuesto", "administrativa"):
        raise HTTPException(status_code=400, detail="Categoría no válida")
    if severidad not in ("mayor", "menor", "informativa"):
        raise HTTPException(status_code=400, detail="Severidad no válida")
    texto = texto.strip()
    if not texto:
        raise HTTPException(status_code=400, detail="El texto no puede estar vacío")

    nombre_item = ITEMS_MODIFICACION[item_key]["nombre"]
    mod.setdefault("observaciones", []).append({
        "id": str(uuid.uuid4())[:8],
        "categoria": categoria,
        "severidad": severidad,
        "texto": texto,
        "referencia_normativa": referencia_normativa.strip(),
        "item": item_key,
        "item_nombre": nombre_item,
        "doc_nombre": f"{nombre_item} (agregada manualmente)",
        "fecha": _ahora().isoformat(),
        "estado": "pendiente",
        "manual": True,
        "agregada_por": user["nombre"],
    })
    (await asyncio.to_thread(db.save_proyecto, mod))
    return RedirectResponse(
        url=f"/modificacion/{mod_id}?item_ok={item_key}", status_code=302)


@app.post("/modificacion/{mod_id}/observacion/{obs_id}/derivar-item")
async def derivar_observacion_item_modificacion(
    request: Request, mod_id: str, obs_id: str, item_key: str = Form(...)
):
    """Equivalente a `derivar_observacion_item()` de la Revisión normal (oct-2026, pedido del
    usuario) — "Coherencia Global" tampoco existe como categoría real del SEP en Modificaciones
    (es un cierre transversal interno de la app), así que muchas de sus observaciones deben
    trasladarse al ítem real que corresponde (ej. "falta el plano actualizado" va al ítem
    Planos, no se queda en Coherencia Global). El ítem destino no necesita tener documentos ni
    haber sido revisado — derivar es solo una reclasificación de a quién pertenece."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    if item_key not in ITEMS_MODIFICACION or item_key == "mod_coherencia":
        raise HTTPException(status_code=400, detail="Ítem destino no válido")

    obs = next((o for o in mod.get("observaciones", []) if o["id"] == obs_id), None)
    if not obs:
        raise HTTPException(status_code=404, detail="Observación no encontrada")

    origen_key = obs.get("item")
    origen_nombre = obs.get("item_nombre")
    # Solo se guarda la primera vez — si ya se había derivado antes, conserva el origen real.
    if origen_key == "mod_coherencia" and not obs.get("derivada_de"):
        obs["derivada_de"] = origen_nombre

    obs["item"] = item_key
    obs["item_nombre"] = ITEMS_MODIFICACION[item_key]["nombre"]
    obs["revisado_por"] = user["nombre"]

    (await asyncio.to_thread(db.save_proyecto, mod))
    return RedirectResponse(
        url=f"/modificacion/{mod_id}?item_ok={item_key}", status_code=302)


@app.post("/modificacion/{mod_id}/observacion/{obs_id}/estado")
async def actualizar_observacion_modificacion(
    request: Request, mod_id: str, obs_id: str,
    estado: str = Form(...), texto_editado: str = Form(None)
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    item_key = None
    for obs in mod.get("observaciones", []):
        if obs["id"] == obs_id:
            obs["estado"] = estado
            if texto_editado:
                obs["texto"] = texto_editado
            obs["revisado_por"] = user["nombre"]
            item_key = obs.get("item")
            break
    (await asyncio.to_thread(db.save_proyecto, mod))
    if request.headers.get("x-requested-with") == "fetch":   # sin recargar la página (nov-2026)
        del_item = [o for o in mod.get("observaciones", []) if o.get("item") == item_key]
        return JSONResponse({
            "ok": True, "estado": estado, "item": item_key,
            "pend_item": len([o for o in del_item if o.get("estado") == "pendiente"]),
        })
    extra = f"?item_ok={item_key}#item-{item_key}" if item_key else ""
    return RedirectResponse(url=f"/modificacion/{mod_id}{extra}", status_code=302)


@app.post("/modificacion/{mod_id}/observacion/{obs_id}/eliminar")
async def eliminar_observacion_modificacion(request: Request, mod_id: str, obs_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    item_key = next((o.get("item") for o in mod.get("observaciones", []) if o["id"] == obs_id), None)
    mod["observaciones"] = [o for o in mod.get("observaciones", []) if o["id"] != obs_id]
    (await asyncio.to_thread(db.save_proyecto, mod))
    extra = f"?item_ok={item_key}#item-{item_key}" if item_key else ""
    return RedirectResponse(url=f"/modificacion/{mod_id}{extra}", status_code=302)


@app.get("/modificacion/{mod_id}/respuestas", response_class=HTMLResponse)
async def pagina_respuestas_modificacion(request: Request, mod_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    if _purgar_adjuntos_huerfanos(mod):
        (await asyncio.to_thread(db.save_proyecto, mod))
    aprobadas = [o for o in mod.get("observaciones", []) if o.get("estado") == "aprobada"]
    obs_con_estado = []
    for o in aprobadas:
        opciones_td, preselect = _tipos_respaldo(o.get("item"), ITEMS_MODIFICACION, TIPO_DOC_LABELS_MODIFICACION)
        obs_con_estado.append({
            "obs": o, "sub": _estado_subsanacion(o), "tipo_docs": opciones_td,
            "preselect": preselect,
            "adjuntos_pendientes": (o.get("subsanacion") or {}).get("adjuntos_pendientes", []),
        })
    n_pendientes_respuesta = sum(1 for par in obs_con_estado if par["sub"]["puede_responder"])
    # Agrupadas por ítem, con desplegable — mismo criterio visual que la Revisión normal (pedido
    # del usuario, oct-2026): antes era una lista plana, difícil de recorrer con varios ítems.
    por_item = {}
    for par in obs_con_estado:
        por_item.setdefault(par["obs"].get("item"), []).append(par)
    grupos_respuestas = [
        {"key": k, "nombre": ITEMS_MODIFICACION[k]["nombre"], "pares": por_item[k]}
        for k in ITEMS_MODIFICACION_ORDEN if k in por_item
    ]
    return templates.TemplateResponse("modificacion_respuestas.html", {
        "request": request, "user": user, "proyecto": mod, "grupos_respuestas": grupos_respuestas,
        "estados_proyecto_opciones": [(e, ESTADOS_PROYECTO_COLOR_SOLIDO[e]) for e in ESTADOS_PROYECTO],
        "n_pendientes_respuesta": n_pendientes_respuesta, "max_rondas": MAX_RONDAS_SUBSANACION,
        "costo_api": _costo_para_vista(mod),
        "presupuesto_resumen": _resumen_presupuesto_modificacion(mod),
        "item_ok": request.query_params.get("item_ok"),
    })


@app.post("/modificacion/{mod_id}/observacion/{obs_id}/responder")
async def registrar_respuesta_modificacion(
    request: Request, mod_id: str, obs_id: str,
    respuesta: str = Form(...), evaluacion: str = Form(...), comentario: str = Form(""),
    ia_recomendacion: str = Form(""), ia_fundamento: str = Form(""),
):
    """Mismo mecanismo de rondas que la Revisión normal (`_estado_subsanacion`, hasta
    MAX_RONDAS_SUBSANACION), con la recomendación de la IA y los respaldos adjuntados (nov-2026).
    Todavía SIN comparación de versiones de presupuesto."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    obs = next((o for o in mod.get("observaciones", []) if o["id"] == obs_id), None)
    if not obs or obs.get("estado") != "aprobada":
        raise HTTPException(status_code=404, detail="Observación no válida para subsanación")
    if evaluacion not in ("resuelta", "reiterada"):
        raise HTTPException(status_code=400, detail="Evaluación no válida")

    sub = _estado_subsanacion(obs)
    if sub["puede_responder"] and respuesta.strip():
        obs.setdefault("subsanacion", {}).setdefault("rondas", [])
        ronda = {
            "ronda": sub["ronda_actual"], "respuesta": respuesta.strip(), "evaluacion": evaluacion,
            "comentario": comentario.strip(), "fecha": _ahora().isoformat(), "por": user["nombre"],
        }
        if ia_recomendacion in ("resuelta", "no_resuelta"):
            ronda["ia_recomendacion"] = ia_recomendacion
            ronda["ia_fundamento"] = (ia_fundamento or "").strip()
        pendientes = obs["subsanacion"].get("adjuntos_pendientes", [])
        if pendientes:
            ronda["adjuntos"] = pendientes
            obs["subsanacion"]["adjuntos_pendientes"] = []
        obs["subsanacion"]["rondas"].append(ronda)
        (await asyncio.to_thread(db.save_proyecto, mod))
        # Un respaldo de tipo presupuesto cambia el cuadro: se re-extrae solo (como en la Revisión
        # normal) y se ESPERA, para que el aviso de diferencias ya aparezca al volver a Respuestas.
        if any(d.get("tipo_doc") in _TIPO_DOC_PRESUPUESTO_MOD.values()
               and d.get("id") in {a.get("id") for a in pendientes}
               for d in mod.get("documentos", [])):
            await _autoextraer_presupuesto_modificacion(mod_id)
    # Si al ítem ya no le queda ninguna observación por responder (ronda 1 sin tocar), el redirect
    # va SIN ancla: con `#obs-…` el navegador abre solo el <details> que contiene esa observación
    # y el ítem terminado quedaba desplegado (reproducido en Chromium, nov-2026).
    item_key = obs.get("item", "")
    quedan = any(o.get("estado") == "aprobada" and o.get("item") == item_key
                 and _estado_subsanacion(o)["estado"] == "esperando"
                 and (_estado_subsanacion(o)["ronda_actual"] or 1) <= 1
                 for o in mod.get("observaciones", []))
    ancla = f"#obs-{obs_id}" if quedan else ""
    return RedirectResponse(url=f"/modificacion/{mod_id}/respuestas?item_ok={item_key}{ancla}",
                            status_code=302)


@app.post("/modificacion/{mod_id}/observacion/{obs_id}/subsanacion/deshacer")
async def deshacer_respuesta_modificacion(request: Request, mod_id: str, obs_id: str):
    """Equivalente a `deshacer_respuesta_subsanacion` de la Revisión normal: borra la ÚLTIMA ronda
    (por un error al escribir o al presionar Reiterar/Resuelta) y devuelve sus adjuntos a
    `adjuntos_pendientes` para que el respaldo no quede invisible en Respuestas."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    obs = next((o for o in mod.get("observaciones", []) if o["id"] == obs_id), None)
    if obs and (obs.get("subsanacion") or {}).get("rondas"):
        ronda = obs["subsanacion"]["rondas"].pop()
        adjuntos = ronda.get("adjuntos", [])
        if adjuntos:
            obs["subsanacion"]["adjuntos_pendientes"] = adjuntos + obs["subsanacion"].get("adjuntos_pendientes", [])
        (await asyncio.to_thread(db.save_proyecto, mod))
    return RedirectResponse(
        url=f"/modificacion/{mod_id}/respuestas?item_ok={(obs or {}).get('item', '')}#obs-{obs_id}",
        status_code=302)


@app.post("/modificacion/{mod_id}/observacion/{obs_id}/adjuntar-respaldo")
async def adjuntar_respaldo_modificacion(
    request: Request, mod_id: str, obs_id: str,
    archivo: UploadFile = File(...), tipo_doc: str = Form("")
):
    """Equivalente a `adjuntar_respaldo` de la Revisión normal (nov-2026): sube un documento
    nuevo/corregido del consultor al expediente de la modificación y lo deja como "adjunto
    pendiente" de la observación, para que la IA lo vea al evaluar la respuesta."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "sesion"}, status_code=401)
    try:
        mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
        if not mod or mod.get("tipo") != "modificacion":
            return JSONResponse({"ok": False, "error": "modificación no encontrada"}, status_code=404)
        obs = next((o for o in mod.get("observaciones", []) if o["id"] == obs_id), None)
        if not obs:
            return JSONResponse({"ok": False, "error": "observación no encontrada"}, status_code=404)
        if not archivo.filename:
            return JSONResponse({"ok": False, "error": "sin archivo"}, status_code=400)
        if tipo_doc not in TIPO_DOC_LABELS_MODIFICACION:
            return JSONResponse({"ok": False, "error": "tipo de documento no válido"}, status_code=400)

        ext = Path(archivo.filename).suffix.lower()
        doc_id = str(uuid.uuid4())[:8]
        filename = f"{doc_id}{ext}"
        filepath = UPLOAD_DIR / mod_id / filename
        filepath.parent.mkdir(parents=True, exist_ok=True)
        content = await archivo.read()
        with open(filepath, "wb") as f:
            f.write(content)
        await asyncio.to_thread(db.guardar_archivo, mod_id, doc_id, filename, content)
        texto = await asyncio.to_thread(extract_text, str(filepath), ext)
        texto_guardado = truncar_texto_guardado(texto)
        label = TIPO_DOC_LABELS_MODIFICACION[tipo_doc]
        mod.setdefault("documentos", []).append({
            "id": doc_id, "nombre_original": archivo.filename, "filename": filename,
            "tipo_doc": tipo_doc, "tipo_doc_label": label,
            "fecha_subida": _ahora().isoformat(), "texto_len": _texto_len(texto_guardado),
            "analizado": False, "origen_subsanacion": obs_id,
        })
        obs.setdefault("subsanacion", {}).setdefault("adjuntos_pendientes", []).append(
            {"id": doc_id, "nombre": archivo.filename, "tipo_label": label})
        (await asyncio.to_thread(db.save_proyecto, mod))
        await asyncio.to_thread(db.set_texto_documento, mod_id, doc_id, texto_guardado)
        return JSONResponse({"ok": True, "doc": {"id": doc_id, "nombre": archivo.filename,
                                                 "tipo_label": label}})
    except Exception as e:
        import traceback
        print(f"❌ ERROR en adjuntar-respaldo (modificación) {obs_id}: {type(e).__name__}: {e}")
        print(traceback.format_exc())
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)


@app.post("/modificacion/{mod_id}/observacion/{obs_id}/evaluar-respuesta")
async def evaluar_respuesta_ia_modificacion(request: Request, mod_id: str, obs_id: str):
    """AJAX — equivalente a `evaluar_respuesta_ia` de la Revisión normal (nov-2026): la IA evalúa
    si la respuesta del consultor (aún sin guardar) resuelve la observación, contra los documentos
    de la modificación (incluidos los respaldos recién adjuntados). Reutiliza
    `evaluar_respuesta_subsanacion()` con `item_override=ITEMS_MODIFICACION[...]`. Sin bases de
    concurso: las Modificaciones no las usan. Es un apoyo — decide el revisor."""
    user = get_current_user(request)
    if not user:
        return JSONResponse({"ok": False, "error": "sesion"}, status_code=401)
    try:
        mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
        if not mod or mod.get("tipo") != "modificacion":
            return JSONResponse({"ok": False, "error": "modificación no encontrada"}, status_code=404)
        obs = next((o for o in mod.get("observaciones", []) if o["id"] == obs_id), None)
        if not obs:
            return JSONResponse({"ok": False, "error": "observación no encontrada"}, status_code=404)
        form = await request.form()
        respuesta = (form.get("respuesta") or "").strip()
        if not respuesta:
            return JSONResponse({"ok": False, "error": "vacio"}, status_code=400)
        item_key = obs.get("item", "")
        if item_key not in ITEMS_MODIFICACION:
            return JSONResponse({"ok": False, "error": "ítem no válido"}, status_code=400)

        pendientes = (obs.get("subsanacion") or {}).get("adjuntos_pendientes", [])
        doc_ids_extra = [a.get("id") for a in pendientes]
        await asyncio.to_thread(_restaurar_archivos_necesarios, mod_id, mod.get("documentos", []))
        documentos_con_texto = await _con_texto(mod_id, mod.get("documentos", []))
        n_obs_item = sum(1 for o in mod.get("observaciones", [])
                         if o.get("estado") == "aprobada" and o.get("item", "") == item_key)

        # Si hubo una ronda reiterada, su "Contra Observación" acota el punto — se suma al texto.
        observacion_texto = obs.get("texto", "")
        rondas_previas = (obs.get("subsanacion") or {}).get("rondas", [])
        if rondas_previas:
            ult = rondas_previas[-1]
            contra_obs = (ult.get("comentario") or "").strip()
            if ult.get("evaluacion") == "reiterada" and contra_obs:
                observacion_texto += (f"\n\nContra Observación del revisor (ronda {ult.get('ronda')}, "
                                      f"tras la respuesta anterior): {contra_obs}")

        # Anti-doble-cobro — mismo mecanismo que `evaluar_respuesta_ia` en la Revisión normal.
        clave_antidup = ("evaluar-respuesta-mod", obs_id, respuesta)
        resultado = _resultado_antidup(clave_antidup)
        if resultado is not None:
            return JSONResponse({"ok": True, "recomendacion": resultado.get("recomendacion", ""),
                                 "fundamento": resultado.get("fundamento", ""),
                                 "costo_api": _costo_para_vista(mod)})

        acc_costo = iniciar_costo()
        resultado = await evaluar_respuesta_subsanacion(
            observacion_texto=observacion_texto,
            referencia=obs.get("referencia_normativa", ""),
            respuesta_consultor=respuesta, item_key=item_key,
            documentos=documentos_con_texto, resumen=mod.get("resumen", {}),
            doc_ids_extra=doc_ids_extra, n_obs_item=n_obs_item,
            ruta_uploads=str(UPLOAD_DIR / mod_id),
            item_override=ITEMS_MODIFICACION[item_key],
            criterios=await asyncio.to_thread(_criterios_modificacion, item_key),
        )
        _guardar_antidup(clave_antidup, resultado)

        # Copia FRESCA antes de guardar el costo: la evaluación tarda decenas de segundos.
        mod_fresco = (await asyncio.to_thread(db.get_proyecto, mod_id))
        costo_api = None
        if mod_fresco:
            _registrar_costo(mod_fresco, "subsanacion", acc_costo)
            (await asyncio.to_thread(db.save_proyecto, mod_fresco))
            costo_api = _costo_para_vista(mod_fresco)
            if costo_api:
                costo_api["actualizado"] = _fmt_fecha(costo_api["actualizado"], con_hora=True)

        return JSONResponse({"ok": True, "recomendacion": resultado.get("recomendacion", ""),
                             "fundamento": resultado.get("fundamento", ""), "costo_api": costo_api})
    except Exception as e:
        import traceback
        print(f"❌ ERROR en evaluar-respuesta (modificación) {obs_id}: {type(e).__name__}: {e}")
        print(traceback.format_exc())
        return JSONResponse({"ok": False, "error": f"{type(e).__name__}: {e}"}, status_code=500)


@app.get("/modificacion/{mod_id}/variables", response_class=HTMLResponse)
async def pagina_variables_modificacion(request: Request, mod_id: str):
    """Calculadora del Cuadro de Variables de Concurso (oct-2026) — réplica del Excel oficial que
    presentan los consultores, con la regla de congelamiento de bonificación aplicada (ver
    `variables_concurso.calcular_variables_concurso`). El revisor ingresa los datos acá (sea para
    verificar el cuadro del consultor, o para calcularlo si no lo presentó) y el resultado queda
    guardado en `mod["variables_concurso"]` para que el ítem "Cuadro de Variables de Concurso" lo
    use como referencia al comparar contra lo que subió el consultor."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    datos = mod.get("variables_concurso_datos")
    resultado = calcular_variables_concurso(datos) if datos else None
    n_pendientes_respuesta = sum(
        1 for o in mod.get("observaciones", [])
        if o.get("estado") == "aprobada" and _estado_subsanacion(o)["puede_responder"])
    # Prellenado desde Resumen (oct-2026, pedido del usuario: evitar reingresar superficie/costo
    # si ya se cargaron ahí) — `resumen` guarda esos campos como texto libre, en notación chilena
    # (coma decimal); los inputs numéricos de este formulario son type="number" (punto decimal),
    # así que se normalizan acá con `numero_desde_texto` antes de usarlos como prellenado. Si el
    # revisor ya guardó algo en "Variables" (`datos`), el prellenado de Resumen ni se usa — el
    # template solo lo consulta `if datos else (resumen... )`.
    resumen_raw = mod.get("resumen", {})
    resumen_num = {
        "superficie_inicial_ha": numero_desde_texto(resumen_raw.get("superficie_inicial_ha")),
        "superficie_final_ha": numero_desde_texto(resumen_raw.get("superficie_final_ha")),
        "costo_inicial_uf": numero_desde_texto(resumen_raw.get("costo_inicial_uf")),
        "costo_final_uf": numero_desde_texto(resumen_raw.get("costo_final_uf")),
    }
    return templates.TemplateResponse("modificacion_variables.html", {
        "request": request, "user": user, "proyecto": mod,
        "datos": datos or {}, "resultado": resultado,
        "resumen": resumen_num, "presupuesto_resumen": _resumen_presupuesto_modificacion(mod),
        "n_pendientes_respuesta": n_pendientes_respuesta,
    })


@app.post("/modificacion/{mod_id}/variables")
async def guardar_variables_modificacion(
    request: Request, mod_id: str,
    orig_superficie_ha: float = Form(...), orig_metodo: str = Form(""),
    orig_costo_uf: float = Form(...),
    orig_n_beneficiarios: int = Form(1), orig_aporte_pct: float = Form(...),
    mod_superficie_ha: float = Form(...), mod_metodo: str = Form(""),
    mod_costo_uf: float = Form(...),
    mod_n_beneficiarios: int = Form(1),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)

    # El Aporte % se ingresa como porcentaje (ej. 60.21) — se guarda como fracción (0.6021) para
    # que `calcular_variables_concurso` lo use directo en sus fórmulas. La Superficie Beneficiada
    # ya no se pide aparte (oct-2026, reporte del usuario: el Excel oficial la pide separada por
    # un error del formato, pero siempre es el mismo dato que Superficie) — se deriva directo de
    # `superficie_ha` acá, no en `variables_concurso.py` (ese módulo mantiene su contrato de
    # entrada tal cual, por si algún caso real SÍ trae valores distintos a futuro).
    datos = {
        "original": {
            "superficie_ha": orig_superficie_ha, "metodo": orig_metodo.strip() or None,
            "superficie_beneficiada_ha": orig_superficie_ha,
            "costo_uf": orig_costo_uf, "n_beneficiarios": orig_n_beneficiarios,
            "aporte_pct": orig_aporte_pct / 100,
        },
        "modificado": {
            "superficie_ha": mod_superficie_ha, "metodo": mod_metodo.strip() or orig_metodo.strip() or None,
            "superficie_beneficiada_ha": mod_superficie_ha,
            "costo_uf": mod_costo_uf, "n_beneficiarios": mod_n_beneficiarios,
        },
    }
    mod["variables_concurso_datos"] = datos
    (await asyncio.to_thread(db.save_proyecto, mod))
    return RedirectResponse(url=f"/modificacion/{mod_id}/variables", status_code=302)


@app.get("/modificacion/{mod_id}/resumen", response_class=HTMLResponse)
async def pagina_resumen_modificacion(request: Request, mod_id: str):
    """Resumen simplificado de la modificación (oct-2026, pedido del usuario) — versión reducida
    del Resumen de la Revisión normal: datos básicos del proyecto + Justificación generada con IA
    a partir de lo que transcribe el revisor y los documentos ya subidos. También permite corregir
    el Tipo de modificación elegido al crear el registro, por si quedó mal desde el inicio."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    error = request.query_params.get("error")
    n_pendientes_respuesta = sum(
        1 for o in mod.get("observaciones", [])
        if o.get("estado") == "aprobada" and _estado_subsanacion(o)["puede_responder"])
    return templates.TemplateResponse("modificacion_resumen.html", {
        "request": request, "user": user, "proyecto": mod,
        "costo_api": _costo_para_vista(mod),
        "resumen": mod.get("resumen", {}), "tipos_modificacion": TIPOS_MODIFICACION,
        "n_pendientes_respuesta": n_pendientes_respuesta,
        "estados_proyecto_opciones": [(e, ESTADOS_PROYECTO_COLOR_SOLIDO[e]) for e in ESTADOS_PROYECTO],
        "mailto_ficha": _mailto_ficha_modificacion(mod), "gmail_ficha": _gmail_ficha_modificacion(mod), "correo_ficha": _correo_ficha_modificacion(mod), "correo_destino": EMAIL_FOMENTO_CNR, "error": error,
    })


@app.post("/modificacion/{mod_id}/resumen")
async def guardar_resumen_modificacion(
    request: Request, mod_id: str,
    consultor: str = Form(""), superficie_inicial_ha: str = Form(""),
    superficie_final_ha: str = Form(""), costo_inicial_uf: str = Form(""),
    costo_final_uf: str = Form(""), justificacion: str = Form(""),
    tipo_modificacion: str = Form(""), fecha_limite_respuestas: str = Form(""),
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    resumen = mod.setdefault("resumen", {})
    resumen["consultor"] = consultor.strip()
    resumen["superficie_inicial_ha"] = superficie_inicial_ha.strip()
    resumen["superficie_final_ha"] = superficie_final_ha.strip()
    resumen["costo_inicial_uf"] = costo_inicial_uf.strip()
    resumen["costo_final_uf"] = costo_final_uf.strip()
    resumen["justificacion"] = justificacion.strip()
    resumen["fecha_limite_respuestas"] = fecha_limite_respuestas.strip()
    if tipo_modificacion in TIPOS_MODIFICACION:
        mod["tipo_modificacion"] = tipo_modificacion
    (await asyncio.to_thread(db.save_proyecto, mod))
    return RedirectResponse(url=f"/modificacion/{mod_id}/resumen", status_code=302)


@app.post("/modificacion/{mod_id}/resumen/generar-justificacion")
async def generar_justificacion_modificacion_ruta(
    request: Request, mod_id: str, descripcion_consultor: str = Form(""),
):
    """Genera la Justificación con IA (`analyzer.generar_justificacion_modificacion`) a partir de
    lo que el revisor transcribió del consultor MÁS el texto de los documentos ya subidos a la
    modificación (sin filtrar por tipo — todo lo disponible da contexto, igual que "Coherencia
    Global"). Guarda `descripcion_consultor` junto al resultado para que quede visible al volver a
    generar (ej. si el revisor corrige el texto transcrito y pide regenerar)."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)

    await asyncio.to_thread(_restaurar_archivos_necesarios, mod_id, mod.get("documentos", []))
    documentos_con_texto = await _con_texto(mod_id, mod.get("documentos", []))
    texto_docs = "\n\n".join(
        f"--- {d.get('tipo_doc_label', d.get('tipo_doc'))} ---\n{d.get('texto_extraido', '')[:4000]}"
        for d in documentos_con_texto
        if d.get("texto_extraido", "").strip() not in ("", "__PDF_ESCANEADO__")
    )

    # Anti-doble-cobro — mismo mecanismo que `evaluar_respuesta_ia` (ver nota en `_CACHE_ANTIDUP`).
    clave_antidup = ("generar-justificacion-mod", mod_id, descripcion_consultor.strip())
    justificacion = _resultado_antidup(clave_antidup)
    if justificacion is None:
        acc_costo = iniciar_costo()
        try:
            justificacion = await generar_justificacion_modificacion(descripcion_consultor, texto_docs)
        except Exception as e:
            print(f"❌ ERROR en generar_justificacion_modificacion_ruta: {e}")
            return RedirectResponse(url=f"/modificacion/{mod_id}/resumen?error=justificacion",
                                    status_code=302)
        _guardar_antidup(clave_antidup, justificacion)
    else:
        acc_costo = iniciar_costo()   # sin llamada nueva — queda en 0, no infla el contador

    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))  # fresco antes de guardar — mismo criterio que el resto de la app
    if not mod:
        return RedirectResponse(url=f"/modificacion/{mod_id}/resumen", status_code=302)
    resumen = mod.setdefault("resumen", {})
    resumen["justificacion"] = justificacion
    resumen["descripcion_consultor"] = descripcion_consultor.strip()
    _registrar_costo(mod, "resumen", acc_costo)
    (await asyncio.to_thread(db.save_proyecto, mod))
    return RedirectResponse(url=f"/modificacion/{mod_id}/resumen", status_code=302)


def _contexto_modificacion(mod: dict, item_key: str, documentos: list) -> str:
    """Bloque de contexto que se antepone al prompt de CADA ítem de Modificaciones (nov-2026).

    Antes cada ítem veía solo sus propios documentos con un checklist genérico, sin saber qué
    cambia, cómo era antes ni si el conjunto sigue siendo viable. Acá se arma: (1) el marco de la
    revisión, (2) el tipo de modificación declarado, (3) la Solicitud (texto, truncado) cuando el
    ítem no es la propia Solicitud, (4) la comparación de presupuesto original vs. modificado
    (con alertas determinísticas de costos que no bajan), y (5) el cálculo propio de Variables de
    Concurso (solo Solicitud y Coherencia Global, donde se revisa el cuadro)."""
    sep = "=" * 60
    partes = [
        f"\n{sep}\nCONTEXTO DE LA MODIFICACIÓN (no son documentos a revisar: úsalo como referencia)\n{sep}\n"
        "Revisa este ítem con tres cosas a la vista: (a) la modificación solicitada, (b) los "
        "antecedentes previos del proyecto aprobado y (c) la factibilidad técnica de que el "
        "sistema de riego resultante funcione bien. Una modificación no debe empeorar el proyecto "
        "ni aumentar la bonificación."
    ]
    tipo = TIPOS_MODIFICACION.get(mod.get("tipo_modificacion") or "")
    if tipo:
        partes.append(f"Tipo de modificación declarado por el revisor: {tipo}.")

    if item_key != "mod_solicitud":
        for d in documentos:
            if d.get("tipo_doc") != "mod_solicitud":
                continue
            t = (d.get("texto_extraido") or "").strip()
            if t and t != "__PDF_ESCANEADO__" and len(t) >= MIN_CHARS_TEXTO:
                partes.append(f"SOLICITUD DE MODIFICACIÓN ({d.get('nombre_original', '')}), extracto:\n"
                              + _truncar_inteligente(t, 4000))
            else:
                partes.append(f"La Solicitud de Modificación ({d.get('nombre_original', '')}) está "
                              "escaneada: no hay texto disponible, no asumas su contenido.")

    if item_key in ("mod_presupuesto", "mod_cubicaciones", "mod_planos", "mod_diseno",
                    "mod_coherencia", "mod_solicitud"):
        r = _resumen_presupuesto_modificacion(mod)
        if r.get("hay_comparacion") and r.get("detallado") != r.get("detallado_final"):
            partes.append("Uno de los dos presupuestos trae solo el detalle de obras, sin gastos generales, IVA ni "
                          "total del proyecto: su suma NO es comparable con el total del otro.")
        if r.get("hay_comparacion") and not r.get("confiable"):
            # Estructuras distintas (ej. Excel resumido vs PDF extendido): comparar fila por fila
            # daría falsos "eliminada/agregada". Solo se entregan los totales.
            partes.append(
                "TOTALES DE PRESUPUESTO (el original y el modificado tienen estructuras distintas, no "
                f"comparables fila por fila): original {r['total_original']} {r['moneda']} -> modificado "
                f"{r['total_modificado']} {r['moneda_final']} (dif. {r['diferencia_total']}). No trates como eliminadas o "
                "agregadas las partidas solo porque su rótulo difiere: compara los documentos completos.")
        elif r.get("hay_comparacion"):
            lineas = []
            for f in r["filas"]:
                ini, fin, dif = f.get("costo_inicial"), f.get("costo_final"), f.get("diferencia")
                if ini is not None and fin is None:
                    estado = "solo en el ORIGINAL (eliminada o renombrada)"
                elif ini is None:
                    estado = "solo en el MODIFICADO (agregada)"
                else:
                    estado = f"original {ini:,.2f} -> modificado {fin:,.2f} (dif. {dif:+,.2f})"
                lineas.append(f"- {f.get('item')}: {estado}")
            partes.append("COMPARACIÓN DEL RESUMEN DE PRESUPUESTO"
                          + (" POR CATEGORÍAS COMUNES" if r.get("origen") == "categorias" else "")
                          + " (extraída por la app; los montos "
                          "están en la moneda del presupuesto):\n" + "\n".join(lineas)
                          + f"\nTOTAL: original {r['total_original']} -> modificado "
                            f"{r['total_modificado']} (dif. {r['diferencia_total']})")
            alertas = []
            elim = [f.get("item") for f in r["filas"]
                    if r.get("origen") == "literal"
                    and f.get("costo_inicial") is not None and f.get("costo_final") is None]
            if elim and r.get("diferencia_total") is not None and r["diferencia_total"] >= 0:
                alertas.append("hay partidas que figuran solo en el original y el costo total NO baja")
            if (mod.get("tipo_modificacion") in ("eliminacion_partidas",)
                    and r.get("diferencia_total") is not None and r["diferencia_total"] >= 0):
                alertas.append("la modificación se declara como eliminación de partidas y el costo no baja")
            if alertas:
                partes.append("ALERTA DETERMINÍSTICA: " + "; ".join(alertas)
                              + ". Investígalo como posible costo que no baja (sobreprecio).")

    if item_key in ("mod_solicitud", "mod_coherencia") and mod.get("variables_concurso_datos"):
        r = calcular_variables_concurso(mod["variables_concurso_datos"])
        if r["original"]["aporte_pct"] is not None:
            partes.append(
                f"CÁLCULO PROPIO DEL REVISOR (pestaña \"Variables\" de esta modificación) — referencia "
                f"para comparar contra el Cuadro de Variables del consultor:\n"
                f"ORIGINAL: superficie beneficiada {r['original']['superficie_beneficiada_ha']} ha, "
                f"costo {r['original']['costo_uf']} UF, aporte {r['original']['aporte_pct']:.2%}, "
                f"bonificación {r['original']['bonificacion_uf']:.2f} UF, "
                f"costo/ha {r['original']['costo_ha']:.2f}.\n"
                f"MODIFICADO: superficie beneficiada {r['modificado']['superficie_beneficiada_ha']} ha, "
                f"costo {r['modificado']['costo_uf']} UF, aporte {r['modificado']['aporte_pct']:.2%}, "
                f"bonificación {r['modificado']['bonificacion_uf']:.2f} UF, "
                f"costo/ha {r['modificado']['costo_ha']:.2f}.\n"
                f"Indicador variable de concurso (costo/ha no debe empeorar): "
                f"{r['variable_concurso_estado']}.")
    return "\n".join(partes) + "\n\n"


def _resumen_presupuesto_modificacion(mod: dict) -> dict:
    """Compara el cuadro RESUMEN GENERAL del Presupuesto ORIGINAL (del proyecto ya aprobado)
    contra el Presupuesto MODIFICADO (el que acompaña la Solicitud de Modificación), usando
    `comparar_presupuesto_general()` — la misma función pura de la Revisión normal.

    A DIFERENCIA de la Revisión normal (`_resumen_presupuesto_general`), acá NO se distingue
    "versión inicial" vs. "versión final" por FECHA de subida: en una Modificación, ambos
    presupuestos (el original y el modificado) suelen subirse el MISMO día, junto con el resto de
    la solicitud — una comparación por fecha no podría distinguirlos. En su lugar, cada uno vive
    en su propio tipo_doc (`mod_presupuesto_original` / `mod_presupuesto`), así que no hay
    ambigüedad posible sin importar cuándo se suban (pedido explícito del usuario, oct-2026: "¿Cómo
    se puede implementar eso solo para las Modificaciones?" — la respuesta es esta separación por
    categoría de documento, no por fecha)."""
    datos = mod.get("presupuesto_modificacion") or {}
    orig = datos.get("original")
    modi = datos.get("modificado")
    if not orig and not modi:
        return {"extraido": False, "hay_comparacion": False, "filas": [],
                "total_original": None, "total_modificado": None, "diferencia_total": None}
    hay_comparacion = bool(orig and modi)
    moneda = ((orig or {}).get("moneda") or "CLP")
    moneda_final = ((modi or {}).get("moneda") or "CLP") if modi else moneda
    if not orig:
        moneda = moneda_final
    origen, confiable = "literal", True
    if hay_comparacion:
        filas = comparar_presupuesto_general(orig.get("items") or [], modi.get("items") or [])
        # Comparación por CATEGORÍAS comunes (nov-2026): cuando ambos presupuestos tienen estructuras
        # distintas (Excel resumido vs PDF extendido), emparejar filas por nombre da falsos
        # "Eliminado"/"Nuevo". Se usan las categorías en que AMBOS tienen dato (las de un solo lado
        # no son comparables); el total va aparte en el pie de la tabla.
        co, cm = orig.get("categorias") or {}, modi.get("categorias") or {}
        # Categorías leídas en otra moneda que el cuadro de su mismo lado: no sirven.
        if (co.get("moneda") or "CLP") != moneda or (cm.get("moneda") or "CLP") != moneda_final:
            co, cm = {}, {}
        comunes = [(k, lbl) for k, lbl in CATEGORIAS_PRESUPUESTO_MOD
                   if k != "total" and co.get(k) is not None and cm.get(k) is not None]
        if len(comunes) >= 2:
            filas = [{"item": lbl, "costo_inicial": co[k], "costo_final": cm[k],
                      "diferencia": cm[k] - co[k]} for k, lbl in comunes]
            origen = "categorias"
        else:
            # Sin categorías: la comparación literal solo es confiable si la mayoría de las filas del
            # original tiene pareja en el modificado (≥60 %).
            n_orig = len([i for i in (orig.get("items") or []) if isinstance(i, dict)])
            con_pareja = len([f for f in filas if f["costo_inicial"] is not None
                              and f["costo_final"] is not None])
            confiable = bool(n_orig) and con_pareja / n_orig >= 0.6
        if moneda != moneda_final:         # pesos contra UF: restar no tiene sentido
            filas = [dict(f, diferencia=None) for f in filas]
            confiable = False
    elif orig:
        filas = [{"item": it.get("item"), "costo_inicial": numero_desde_texto(it.get("monto")),
                  "costo_final": None, "diferencia": None}
                 for it in (orig.get("items") or []) if isinstance(it, dict)]
    else:
        filas = [{"item": it.get("item"), "costo_inicial": None,
                  "costo_final": numero_desde_texto(it.get("monto")), "diferencia": None}
                 for it in (modi.get("items") or []) if isinstance(it, dict)]
    detallado, detallado_final = bool((orig or {}).get("detallado")), bool((modi or {}).get("detallado"))
    total_original = numero_desde_texto(orig.get("total")) if orig else None
    total_modificado = numero_desde_texto(modi.get("total")) if modi else None
    if total_original is None and orig and (orig.get("categorias") or {}).get("total") is not None:
        total_original = orig["categorias"]["total"]
    if total_modificado is None and modi and (modi.get("categorias") or {}).get("total") is not None:
        total_modificado = modi["categorias"]["total"]
    # Versión con solo el detalle: su total real es el del cuadro del SEP, que escribe el revisor.
    # `detallado` queda en True solo mientras ese total falte.
    es_detalle, es_detalle_final = detallado, detallado_final
    if hay_comparacion and es_detalle != es_detalle_final and origen == "literal":
        confiable = False                  # capítulos contra cuadro resumen: las filas no son pareja
    suma_detalle, suma_detalle_final = total_original, total_modificado
    sep, sep_final = _total_sep(mod, "original", _vigencia_presupuesto(mod, "original")), _total_sep(mod, "modificado", _vigencia_presupuesto(mod, "modificado"))
    if detallado and sep is not None:
        total_original, detallado = sep, False
    if detallado_final and sep_final is not None:
        total_modificado, detallado_final = sep_final, False
    diferencia_total = (total_modificado - total_original
                        if (moneda == moneda_final and detallado == detallado_final and total_original is not None
                            and total_modificado is not None) else None)
    return {"extraido": True, "hay_comparacion": hay_comparacion, "filas": filas,
            "origen": origen, "confiable": confiable, "moneda": moneda, "moneda_final": moneda_final,
            "detallado": detallado, "detallado_final": detallado_final,
            "es_detalle": es_detalle, "es_detalle_final": es_detalle_final,
            "suma_detalle": suma_detalle, "suma_detalle_final": suma_detalle_final,
            "total_sep": sep, "total_sep_final": sep_final,
            "total_original": total_original, "total_modificado": total_modificado,
            "diferencia_total": diferencia_total,
            "fecha_original": orig.get("fecha") if orig else None,
            "fecha_modificado": modi.get("fecha") if modi else None}


@app.get("/modificacion/{mod_id}/presupuesto", response_class=HTMLResponse)
async def pagina_presupuesto_modificacion(request: Request, mod_id: str):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    n_pendientes_respuesta = sum(
        1 for o in mod.get("observaciones", [])
        if o.get("estado") == "aprobada" and _estado_subsanacion(o)["puede_responder"])
    return templates.TemplateResponse("modificacion_presupuesto.html", {
        "request": request, "user": user, "proyecto": mod,
        "resumen_presupuesto": _resumen_presupuesto_modificacion(mod),
        "costo_api": _costo_para_vista(mod),
        "n_pendientes_respuesta": n_pendientes_respuesta,
        "extraer": request.query_params.get("extraer"),
    })


_TIPO_DOC_PRESUPUESTO_MOD = {"original": "mod_presupuesto_original", "modificado": "mod_presupuesto"}


def _lados_presupuesto_desactualizados(mod: dict) -> list:
    """Lados ("original"/"modificado") que tienen documento subido pero cuya extracción falta o es
    anterior al documento más reciente de ese tipo — son los únicos que vale la pena (y cuesta) volver
    a extraer solos. Las fechas son ISO generadas por `_ahora()`, comparables como texto."""
    datos = mod.get("presupuesto_modificacion") or {}
    pendientes = []
    for lado, tipo in _TIPO_DOC_PRESUPUESTO_MOD.items():
        docs = [d for d in mod.get("documentos", []) if d.get("tipo_doc") == tipo]
        if not docs:
            continue
        guardado = datos.get(lado)
        if not guardado or "categorias" not in guardado or any(
                (d.get("fecha_subida") or "") > (guardado.get("fecha") or "") for d in docs):
            pendientes.append(lado)
    return pendientes


async def _extraer_presupuesto_modificacion(mod_id: str, lados) -> str:
    """Extrae el cuadro resumen de los `lados` pedidos y lo guarda en
    `mod["presupuesto_modificacion"]` (copia FRESCA al guardar, el costo va al paso "presupuesto").
    Devuelve "ok", "parcial" (uno de los dos lados no se pudo leer), "vacio" (la IA no sacó nada: se conserva lo anterior) o "sindocs"."""
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod:
        return "sindocs"
    lados = [l for l in lados
             if any(d.get("tipo_doc") == _TIPO_DOC_PRESUPUESTO_MOD[l] for d in mod.get("documentos", []))]
    if not lados:
        return "sindocs"
    await asyncio.to_thread(_restaurar_archivos_necesarios, mod_id, mod.get("documentos", []))
    documentos_con_texto = await _con_texto(mod_id, mod.get("documentos", []))
    acc_costo = iniciar_costo()
    docs_lado = {l: [d for d in documentos_con_texto if d.get("tipo_doc") == _TIPO_DOC_PRESUPUESTO_MOD[l]]
                 for l in lados}
    # Dos extracciones por lado, en paralelo: el cuadro literal (filas tal como las rotula el
    # consultor) y el desglose por categorías comunes, que permite comparar estructuras distintas.
    ruta = str(UPLOAD_DIR / mod_id)
    generales = await asyncio.gather(*[extraer_presupuesto_general(docs_lado[l], ruta) for l in lados])
    categorias = await asyncio.gather(*[extraer_presupuesto_categorias(docs_lado[l], ruta) for l in lados])
    resultados = {l: dict(g or {}, categorias=c or {}) for l, g, c in zip(lados, generales, categorias)}
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod:
        return "vacio"
    datos = mod.setdefault("presupuesto_modificacion", {})
    estado = "vacio"
    for lado, datos_lado in resultados.items():
        if datos_lado.get("items"):
            datos[lado] = {"fecha": _ahora().isoformat(), "items": datos_lado["items"],
                           "total": datos_lado.get("total"), "moneda": datos_lado.get("moneda"),
                           "detallado": bool(datos_lado.get("detallado")),
                           "categorias": datos_lado.get("categorias") or {}}
            estado = "ok"
    if estado == "ok" and not all(d.get("items") for d in resultados.values()):
        estado = "parcial"
    _registrar_costo(mod, "presupuesto", acc_costo)
    (await asyncio.to_thread(db.save_proyecto, mod))
    return estado


async def _autoextraer_presupuesto_modificacion(mod_id: str) -> None:
    """Extracción AUTOMÁTICA (nov-2026): solo de los lados desactualizados, y sin romper al llamador
    si falla — el botón "Extraer datos" de la pestaña Presupuesto sigue como respaldo manual."""
    try:
        mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
        lados = _lados_presupuesto_desactualizados(mod) if mod else []
        if lados:
            await _extraer_presupuesto_modificacion(mod_id, lados)
    except Exception as e:
        print(f"⚠️ extracción automática de presupuesto ({mod_id}) falló: {type(e).__name__}: {e}")


@app.post("/modificacion/{mod_id}/presupuesto/extraer")
async def extraer_presupuesto_modificacion(request: Request, mod_id: str):
    """Extrae (o re-extrae) el cuadro resumen de AMBOS presupuestos a partir de los documentos ya
    subidos — `mod_presupuesto_original` y `mod_presupuesto` — y guarda el resultado en
    `mod["presupuesto_modificacion"]`. Si solo uno de los dos está subido, igual se extrae y se
    guarda (la comparación se completa cuando llegue el que falta). Respaldo manual: la extracción
    también corre sola (ver `_autoextraer_presupuesto_modificacion`)."""
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    mod = (await asyncio.to_thread(db.get_proyecto, mod_id))
    if not mod or mod.get("tipo") != "modificacion":
        raise HTTPException(status_code=404)
    estado = await _extraer_presupuesto_modificacion(mod_id, list(_TIPO_DOC_PRESUPUESTO_MOD))
    return RedirectResponse(url=f"/modificacion/{mod_id}/presupuesto?extraer={estado}",
                            status_code=302)


@app.get("/admin/respaldo/descargar")
async def admin_respaldo_descargar(request: Request):
    """Baja los datos (proyectos, observaciones, usuarios) sin los documentos, para guardarlos fuera de Railway."""
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    from database import DATABASE_URL
    if not DATABASE_URL:
        raise HTTPException(status_code=404, detail="Solo disponible con la base de datos del servidor")
    ruta = Path(tempfile.mkdtemp()) / "datos.jsonl.gz"

    def _volcar():
        conn = respaldo._conectar(DATABASE_URL)
        try:
            respaldo.volcar_datos(conn, str(ruta))
        finally:
            conn.close()
    await asyncio.to_thread(_volcar)
    return FileResponse(ruta, media_type="application/gzip",
                        filename=f"respaldo_revisor_{_ahora().strftime('%Y-%m-%d')}.jsonl.gz",
                        background=BackgroundTask(shutil.rmtree, ruta.parent, ignore_errors=True))


@app.get("/admin/diagnostico", response_class=HTMLResponse)
async def admin_diagnostico(request: Request):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    cola = None
    try:
        cola = _EXECUTOR._work_queue.qsize() if _EXECUTOR else None
    except Exception:
        pass
    seg = int(time.time() - _DIAG_INICIO)
    mem = _leer_memoria()
    L = ["DIAGNÓSTICO Revisor CNR (" + _ahora().strftime("%d-%m-%Y %H:%M:%S") + ")",
         f"Encendida desde {datetime.fromtimestamp(_DIAG_INICIO, TZ_CHILE).strftime('%d-%m %H:%M:%S')} "
         f"({seg // 3600} h {seg % 3600 // 60} min)",
         f"Memoria proceso {mem.get('proceso_mb')} MB; contenedor {mem.get('contenedor_mb')} MB; "
         f"límite {mem.get('limite_mb')} MB",
         f"Hilos {threading.active_count()}; cola de hilos {cola}; peticiones en curso "
         f"{_DIAG_ESTADO['en_curso']}, máx simultáneo {_DIAG_ESTADO['max_en_curso']}, "
         f"total {_DIAG_ESTADO['total']}",
         "REINICIOS (más reciente primero):"]
    L += [f"- {r['encendida']} | último latido previo {r['ultimo_latido_previo']} | {r['tipo']} | "
          f"memoria previa {r.get('memoria_previa_mb')} / límite {r.get('limite_mb')} MB | "
          f"peticiones en curso previas {r.get('en_curso_previo')}" for r in reversed(_DIAG_REINICIOS)] or ["- ninguno"]
    L.append("ATRASOS DEL SERVIDOR (event loop):")
    L += [f"- {l['ts']} {l['seg']} s" for l in reversed(_DIAG_LAG)] or ["- ninguno"]
    L.append("PETICIONES LENTAS O CON ERROR:")
    L += [f"- {p['ts']} {p['metodo']} {p['ruta']} {p['seg']} s {p.get('error') or ''}"
          f"{' (análisis largo esperado)' if p.get('esperada') else ''}" for p in reversed(_DIAG_LENTAS)] or ["- ninguna"]
    L.append("REGISTRADO ANTES DEL ÚLTIMO REINICIO:")
    prev = [f"- {l['ts']} servidor atrasado {l['seg']} s" for l in reversed(_DIAG_PREVIO.get("lag") or [])]
    prev += [f"- {p['ts']} {p['metodo']} {p['ruta']} {p['seg']} s {p.get('error') or ''}"
             for p in reversed(_DIAG_PREVIO.get("lentas") or [])]
    L += prev or ["- nada"]
    r = await asyncio.to_thread(db.get_respaldo)
    txt_respaldo = (f"{r['fecha']} {r['hora']}: {r['documentos']} de {r['documentos_base']} documentos, "
                    f"datos {r['datos_mb']} MB, {r['seg']} s") if r else "Todavía ninguno"
    if _RESPALDO["error"]:
        txt_respaldo += f" — último intento falló: {_RESPALDO['error']}"
    L.append(f"ÚLTIMO RESPALDO: {txt_respaldo}")
    return templates.TemplateResponse("admin_diagnostico.html", {
        "respaldo": txt_respaldo,
        "request": request, "user": user, "texto_copiar": "\n".join(L),
        "encendida": f"{seg // 3600} h {seg % 3600 // 60} min",
        "inicio": datetime.fromtimestamp(_DIAG_INICIO, TZ_CHILE).strftime("%d-%m %H:%M:%S"),
        "memoria": _leer_memoria(), "hilos": threading.active_count(), "cola_hilos": cola,
        "estado": _DIAG_ESTADO, "lentas": list(reversed(_DIAG_LENTAS)),
        "lag": list(reversed(_DIAG_LAG)),
        "reinicios": list(reversed(_DIAG_REINICIOS)),
        "lentas_previas": list(reversed(_DIAG_PREVIO.get("lentas") or [])),
        "lag_previos": list(reversed(_DIAG_PREVIO.get("lag") or [])),
    })


# ─── Prueba Haiku 4.5 vs 5.5 en extracciones (dic-2026) ───────────────────────
# Corre las 6 extracciones Haiku de un proyecto con ambos modelos y las muestra lado a lado.
# NO guarda nada en el proyecto: el costo solo queda en el log de Railway (etiquetas habituales).

def _aplanar(d, pref=""):
    if isinstance(d, dict):
        out = {}
        for k, v in d.items():
            out.update(_aplanar(v, f"{pref}.{k}" if pref else str(k)))
        return out
    if isinstance(d, list):
        out = {}
        for i, v in enumerate(d):
            out.update(_aplanar(v, f"{pref}[{i}]"))
        return out or {pref: "[]"}
    return {pref: d}


def _norm_valor(v):
    if v in (None, "", [], {}):
        return None
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return round(float(v), 4)
    if isinstance(v, str):
        t = v.strip().lower()
        try:
            return round(float(t.replace(",", ".")), 4)
        except ValueError:
            return t
    return v


@app.get("/admin/prueba-modelos", response_class=HTMLResponse)
async def admin_prueba_modelos(request: Request):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    proyectos = await asyncio.to_thread(db.get_proyectos_ligero, ["id", "codigo_sep", "nombre"])
    return templates.TemplateResponse("admin_prueba_modelos.html", {
        "request": request, "user": user, "proyectos": proyectos, "resultado": None})


@app.post("/admin/prueba-modelos", response_class=HTMLResponse)
async def admin_prueba_modelos_correr(request: Request):
    import analyzer as _an
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    form = await request.form()
    proyecto_id = form.get("proyecto_id") or ""
    proyecto = await asyncio.to_thread(db.get_proyecto, proyecto_id)
    if not proyecto:
        raise HTTPException(status_code=404)
    vc = proyecto.get("verificacion_calculos", {})
    n_sistemas = _n_sistemas_proyecto(vc)
    concurso = await asyncio.to_thread(db.get_concurso, _extraer_concurso_id(proyecto.get("codigo_sep", "")))
    bases_texto = concurso.get("bases_texto", "") if concurso else ""
    await asyncio.to_thread(_restaurar_archivos_necesarios, proyecto_id, proyecto.get("documentos", []))
    docs = await _con_texto(proyecto_id, proyecto.get("documentos", []))
    d_hid = _docs_extraccion_calculos(proyecto, "hidraulico", docs)
    d_agro = _docs_extraccion_calculos(proyecto, "agronomico", docs)
    d_fv = _docs_extraccion_calculos(proyecto, "energetico", docs)
    d_ppto = _solo_version_vigente([d for d in docs if d.get("tipo_doc") == "presupuesto"])
    tareas = [
        ("Hidráulica", d_hid, lambda: _extraer_datos_hidraulicos(d_hid, n_sistemas=n_sistemas)),
        ("Agronómica", d_agro, lambda: _extraer_datos_agronomicos(d_agro, n_sistemas=n_sistemas)),
        ("Fotovoltaica", d_fv, lambda: _extraer_datos_fv(d_fv)),
        ("Presupuesto general", d_ppto, lambda: extraer_presupuesto_general(
            d_ppto, str(UPLOAD_DIR / proyecto_id))),
        ("Partidas de presupuesto", d_ppto, lambda: _an._extraer_partidas_presupuesto(d_ppto)),
        ("Resumen del proyecto", docs, lambda: resumir_proyecto(
            documentos=docs, bases_texto=bases_texto,
            concurso_id=_extraer_concurso_id(proyecto.get("codigo_sep", "")))),
    ]
    modelos = ["claude-haiku-4-5", _an.MODELO_HAIKU_55]   # anterior vs actual (dic-2026)

    async def una(modelo, fn):
        _an._modelo_extraccion.set(modelo)
        acc = iniciar_costo()
        t0 = time.time()
        try:
            r, err = await fn(), ""
        except Exception as e:
            r, err = {}, f"{type(e).__name__}: {e}"
        return {"datos": r, "error": err, "seg": round(time.time() - t0, 1), "costo": dict(acc)}

    async def sonda(modelo):
        # Llamada mínima para que un rechazo de la API (p. ej. parámetro no aceptado) se vea acá:
        # las extracciones capturan sus errores y devuelven {} sin decir por qué.
        _an._modelo_extraccion.set(modelo)
        try:
            await asyncio.to_thread(_an._get_client().messages.create,
                                    **_an._kw_haiku(20), messages=[{"role": "user", "content": "Responde OK"}])
            return ""
        except Exception as e:
            return f"{type(e).__name__}: {e}"

    sondas = await asyncio.gather(*[sonda(m) for m in modelos])
    activas = [t for t in tareas if t[1]]
    res = await asyncio.gather(*[una(m, t[2]) for t in activas for m in modelos])
    filas, tot = [], {m: {"usd": 0.0, "seg": 0.0, "output": 0} for m in modelos}
    for i, (nombre, _, _) in enumerate(activas):
        a, b = res[2 * i], res[2 * i + 1]
        fa, fb = _aplanar(a["datos"]), _aplanar(b["datos"])
        difs = [(k, fa.get(k), fb.get(k)) for k in sorted(set(fa) | set(fb))
                if _norm_valor(fa.get(k)) != _norm_valor(fb.get(k))]
        for m, r in zip(modelos, (a, b)):
            tot[m]["usd"] += r["costo"]["usd"]; tot[m]["seg"] = max(tot[m]["seg"], r["seg"])
            tot[m]["output"] += r["costo"]["output"]
        filas.append({"nombre": nombre, "a": a, "b": b, "n_campos": len(set(fa) | set(fb)), "difs": difs,
                      "json_a": json.dumps(a["datos"], ensure_ascii=False, indent=1),
                      "json_b": json.dumps(b["datos"], ensure_ascii=False, indent=1)})
    omitidas = [t[0] for t in tareas if not t[1]]
    m0, m1 = modelos

    def _txt(v):
        return "—" if v is None else str(v)
    L = [f"PRUEBA DE MODELOS {m0} vs {m1} — proyecto {proyecto.get('codigo_sep') or proyecto_id}",
         f"Nombre: {proyecto.get('nombre') or ''}",
         f"Costo USD: {tot[m0]['usd']:.4f} vs {tot[m1]['usd']:.4f} · tokens salida: "
         f"{tot[m0]['output']} vs {tot[m1]['output']}",
         f"Llamada de prueba: {sondas[0] or 'OK'} / {sondas[1] or 'OK'}"]
    if omitidas:
        L.append("Sin documentos: " + ", ".join(omitidas))
    for f in filas:
        a, b = f["a"], f["b"]
        L += ["", f"== {f['nombre']} — campos distintos {len(f['difs'])} de {f['n_campos']}",
              f"USD {a['costo']['usd']:.4f} vs {b['costo']['usd']:.4f} · entrada/salida "
              f"{a['costo']['input']}/{a['costo']['output']} vs {b['costo']['input']}/{b['costo']['output']} · "
              f"s {a['seg']} vs {b['seg']}"]
        for m, r in ((m0, a), (m1, b)):
            if r["costo"].get("cortadas"):
                L.append(f"! {m}: respuesta CORTADA por max_tokens")
            if r["error"]:
                L.append(f"! {m}: error {r['error']}")
        L += [f"- {k}: {m0}={_txt(va)} | {m1}={_txt(vb)}" for k, va, vb in f["difs"]]
    proyectos = await asyncio.to_thread(db.get_proyectos_ligero, ["id", "codigo_sep", "nombre"])
    return templates.TemplateResponse("admin_prueba_modelos.html", {
        "request": request, "user": user, "proyectos": proyectos, "proyecto_id": proyecto_id,
        "resultado": {"filas": filas, "modelos": modelos, "tot": tot, "omitidas": omitidas,
                      "sondas": dict(zip(modelos, sondas)), "texto_copiar": "\n".join(L),
                      "proyecto": f"{proyecto.get('codigo_sep') or ''} {proyecto.get('nombre') or ''}".strip()}})


# ─── Prueba Sonnet 4.6 / 5 / 5.5 en la revisión de un ítem (dic-2026) ──────────
# Corre el MISMO análisis de un ítem ya revisado con los 3 modelos, en segundo plano (puede
# tardar minutos y la conexión no debe quedar abierta), sin tocar el proyecto. El resultado queda
# en la base (`prueba_modelos`) con un texto listo para copiar.
MODELOS_PRUEBA_SONNET = [("claude-sonnet-5-5", "medium"), ("claude-sonnet-5-5", "high"),
                         ("claude-sonnet-5-6", "high"), ("claude-opus-5-6", "medium"),
                         ("claude-sonnet-4-6", None), ("claude-sonnet-5", None)]
MODELOS_PRUEBA_MARCADOS = {2, 3}   # marcados al abrir la página: las alternativas en evaluación


def _etiqueta_modelo(m, effort):
    return f"{m} ({effort})" if effort else m


async def _correr_prueba_sonnet(proyecto_id: str, item_key: str, modelos: list):
    import copy
    import analyzer as _an
    estado = {"estado": "en_curso", "proyecto_id": proyecto_id, "item_key": item_key,
              "inicio": _ahora().isoformat()}
    try:
        proyecto = await asyncio.to_thread(db.get_proyecto, proyecto_id)
        kw = await _kwargs_analisis_item(proyecto_id, proyecto, item_key)
        kw["necesita_presupuesto_general"] = False

        async def una(modelo, effort):
            _an._modelo_analisis.set((modelo, effort))
            acc = iniciar_costo()
            t0 = time.time()
            try:
                r, err = await analizar_item(**copy.deepcopy(kw)), ""
            except Exception as e:
                r, err = {}, f"{type(e).__name__}: {e}"
            obs = [{"severidad": o.get("severidad", ""), "texto": o.get("texto", "")}
                   for o in (r.get("observaciones") or [])]
            return {"modelo": _etiqueta_modelo(modelo, effort), "obs": obs, "error": err,
                    "seg": round(time.time() - t0, 1), "costo": dict(acc)}

        res = await asyncio.gather(*[una(m, e) for m, e in modelos])
        # Costo ya registrado del ítem en el proyecto: SUMA de todas sus revisiones (si se
        # reanalizó, cuenta varias). Línea base sin volver a pagar el modelo actual.
        costo_guardado = ((proyecto.get("costo_api") or {}).get("items") or {}).get(item_key)
        guardadas = [{"severidad": o.get("severidad", ""), "estado": o.get("estado", ""),
                      "texto": o.get("texto", "")}
                     for o in proyecto.get("observaciones", []) if o.get("item") == item_key]
        nombre_item = ITEMS_SEP.get(item_key, {}).get("nombre", item_key)
        L = [f"PRUEBA SONNET — proyecto {proyecto.get('codigo_sep') or proyecto_id} — ítem {nombre_item}",
             "Costo incluye extracciones Haiku del ítem, si las hay. Caché: un modelo con "
             "caché ya escrita por uso reciente parte con ventaja; ver cache_leido/cache_creado.",
             "Revisión guardada: antes de dic-2026, Sonnet 4.6 si el ítem es solo texto y Sonnet 5 si "
             "incluye imágenes/planos; desde dic-2026, Sonnet 5.5 (medium). Costo guardado del ítem: "
             + (f"USD {costo_guardado:.4f} (suma de todas sus revisiones)" if costo_guardado else "sin registro"), ""]
        for r in res:
            c = r["costo"]
            L.append(f"{r['modelo']}: USD {c['usd']:.4f} · entrada {c['input']} · salida {c['output']} · "
                     f"cache_leido {c['cache_leido']} · cache_creado {c['cache_creado']} · {r['seg']} s · "
                     f"{len(r['obs'])} obs" + (f" · CORTADA {c['cortadas']}" if c.get('cortadas') else "")
                     + (f" · RECHAZO {c['rechazos']}" if c.get('rechazos') else "")
                     + (f" · ERROR {r['error']}" if r['error'] else ""))
        L += ["", f"== Revisión guardada en el proyecto ({len(guardadas)} obs; estado = lo que decidió el revisor)"]
        L += [f"- [{o['estado']}] ({o['severidad']}) {o['texto']}" for o in guardadas] or ["- ninguna"]
        for r in res:
            L += ["", f"== {r['modelo']} ({len(r['obs'])} obs)"]
            L += [f"{i}. ({o['severidad']}) {o['texto']}" for i, o in enumerate(r["obs"], 1)] or ["- ninguna"]
        estado.update({"estado": "listo", "fin": _ahora().isoformat(), "resultados": res,
                       "guardadas": guardadas, "nombre_item": nombre_item, "costo_guardado": costo_guardado,
                       "proyecto": f"{proyecto.get('codigo_sep') or ''} {proyecto.get('nombre') or ''}".strip(),
                       "texto_copiar": "\n".join(L)})
    except Exception as e:
        import traceback
        print(traceback.format_exc())
        estado.update({"estado": "error", "error": f"{type(e).__name__}: {e}"})
    await asyncio.to_thread(db.save_prueba_modelos, estado)


@app.get("/admin/prueba-sonnet", response_class=HTMLResponse)
async def admin_prueba_sonnet(request: Request):
    import analyzer as _an_mod
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    proyectos = await asyncio.to_thread(db.get_proyectos_ligero, ["id", "codigo_sep", "nombre"])
    ultimo = await asyncio.to_thread(db.get_prueba_modelos)
    return templates.TemplateResponse("admin_prueba_sonnet.html", {
        "request": request, "user": user, "proyectos": proyectos, "ultimo": ultimo or {},
        "items": [(k, v["nombre"]) for k, v in ITEMS_SEP.items()],
        "modelos": [(i, _etiqueta_modelo(m, e)) for i, (m, e) in enumerate(MODELOS_PRUEBA_SONNET)],
        # Lo que la app usa HOY: "high" en los ítems base, EFFORT_SONNET en el resto
        "hoy": {i: ("hoy en ítems base" if e == "high" else "hoy en el resto")
                for i, (m, e) in enumerate(MODELOS_PRUEBA_SONNET)
                if m == _an_mod.MODELO_SONNET and e in ("high", _an_mod.EFFORT_SONNET)},
        "marcados": MODELOS_PRUEBA_MARCADOS})


@app.post("/admin/prueba-sonnet")
async def admin_prueba_sonnet_correr(request: Request):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    form = await request.form()
    proyecto_id, item_key = form.get("proyecto_id") or "", form.get("item_key") or ""
    if item_key not in ITEMS_SEP or not await asyncio.to_thread(db.get_proyecto, proyecto_id):
        raise HTTPException(status_code=404)
    modelos = [MODELOS_PRUEBA_SONNET[int(i)] for i in form.getlist("modelo")
               if i.isdigit() and int(i) < len(MODELOS_PRUEBA_SONNET)]
    if not modelos:
        return RedirectResponse(url="/admin/prueba-sonnet", status_code=302)
    ultimo = await asyncio.to_thread(db.get_prueba_modelos) or {}
    if ultimo.get("estado") != "en_curso" or not _tareas_fondo:
        await asyncio.to_thread(db.save_prueba_modelos, {
            "estado": "en_curso", "proyecto_id": proyecto_id, "item_key": item_key,
            "inicio": _ahora().isoformat()})
        tarea = asyncio.create_task(_correr_prueba_sonnet(proyecto_id, item_key, modelos))
        _tareas_fondo.add(tarea)
        tarea.add_done_callback(_tareas_fondo.discard)
    return RedirectResponse(url="/admin/prueba-sonnet", status_code=302)


# ─── Administración de concursos ─────────────────────────────────────────────

@app.get("/admin/concursos", response_class=HTMLResponse)
async def admin_concursos(request: Request):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    concursos = (await asyncio.to_thread(db.get_all_concursos))
    msg_ok  = request.query_params.get("ok")
    msg_err = request.query_params.get("error")
    return templates.TemplateResponse("admin_concursos.html", {
        "request": request, "user": user, "concursos": concursos,
        "msg_ok": msg_ok, "msg_err": msg_err
    })


@app.post("/admin/concursos/crear")
async def admin_crear_concurso(
    request: Request,
    concurso_id: str = Form(...),
    nombre: str = Form(...)
):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    concurso_id = concurso_id.strip()
    if (await asyncio.to_thread(db.get_concurso, concurso_id)):
        return RedirectResponse(url="/admin/concursos?error=existe", status_code=302)
    (await asyncio.to_thread(db.save_concurso, {
        "id": concurso_id,
        "nombre": nombre.strip(),
        "bases_texto": "",
        "fecha_creacion": _ahora().isoformat(),
        "feedback": []
    }))
    return RedirectResponse(url=f"/admin/concursos/{concurso_id}?ok=creado", status_code=302)


@app.get("/admin/concursos/{concurso_id}", response_class=HTMLResponse)
async def admin_concurso_detalle(request: Request, concurso_id: str):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
    # Si llega desde el banner con ?crear=1 y el concurso no existe, lo creamos
    if not concurso and request.query_params.get("crear") == "1":
        concurso = {
            "id": concurso_id,
            "nombre": f"Concurso {concurso_id}",
            "bases_texto": "",
            "fecha_creacion": _ahora().isoformat(),
            "feedback": []
        }
        (await asyncio.to_thread(db.save_concurso, concurso))
        msg_ok = "creado"
    elif not concurso:
        raise HTTPException(status_code=404, detail="Concurso no encontrado")
    else:
        msg_ok = request.query_params.get("ok")
    # Resumen de criterios aprendidos (para mostrarlos y saber qué se puede consolidar)
    criterios = concurso.get("criterios_aprendidos", {})
    criterios_lista = []
    for item_key in ITEMS_ORDEN:
        if criterios.get("item_" + item_key):
            criterios_lista.append({"nombre": "Ítem SEP: " + ITEMS_SEP[item_key]["nombre"],
                                    "texto": criterios["item_" + item_key]})
    # Archivos guardados en la base para los proyectos de este concurso (para poder
    # "dar por terminado" el concurso y liberar ese espacio sin perder el análisis ya hecho).
    proyectos_concurso = [p for p in (await asyncio.to_thread(db.get_proyectos_ligero, ["id", "codigo_sep"]))
                          if _extraer_concurso_id(p.get("codigo_sep", "")) == concurso_id]
    resumen_archivos = (await asyncio.to_thread(db.resumen_archivos, [p["id"] for p in proyectos_concurso]))
    # Criterios PUNTUALES de este concurso (jul-2026): a diferencia de los criterios de énfasis
    # GENERALES (ahora permanentes, cruzan todos los concursos — se editan en /admin/aprendizaje),
    # este campo quedó para excepciones específicas de las bases de ESTE concurso en particular
    # (ej. "no se acepta agua NO inscrita") — no aplica a todo concurso ni a todo ítem, ver
    # CLAUDE.md. Ambos se combinan al analizar (_criterios_enfasis_combinados()).
    enfasis_guardados = concurso.get("criterios_enfasis", {})
    grupos_enfasis = []
    for item_key in ITEMS_ORDEN:
        grupos_enfasis.append({
            "key": "item_" + item_key, "tipo": "Ítem SEP",
            "nombre": ITEMS_SEP[item_key]["nombre"],
            "texto": enfasis_guardados.get("item_" + item_key, ""),
        })
    # Documentos obligatorios de admisibilidad: checklist de TODOS los tipos de documento
    # (orden del SEP), marcados según lo último guardado (extracción IA sin revisar, o ya
    # confirmado por el revisor — ver documentos_obligatorios_revisado).
    obligatorios_actuales = set(concurso.get("documentos_obligatorios", []))
    checklist_doc_obligatorios = [
        {"key": k, "label": TIPO_DOC_LABELS_OBLIGATORIOS[k], "checked": k in obligatorios_actuales}
        for k in sorted(TIPO_DOC_LABELS_OBLIGATORIOS, key=lambda k: TIPO_DOC_ORDEN.get(k, 999))
    ]
    return templates.TemplateResponse("admin_concurso_detalle.html", {
        "request": request, "user": user, "concurso": concurso, "msg_ok": msg_ok,
        "n_feedback": len(concurso.get("feedback", [])),
        "criterios_lista": criterios_lista,
        "criterios_fecha": concurso.get("criterios_fecha", ""),
        "n_proyectos_concurso": len(proyectos_concurso),
        "resumen_archivos": resumen_archivos,
        "grupos_enfasis": grupos_enfasis,
        "checklist_doc_obligatorios": checklist_doc_obligatorios,
    })


@app.post("/admin/concursos/{concurso_id}/criterios-enfasis")
async def guardar_criterios_enfasis(request: Request, concurso_id: str):
    """Guarda los criterios PUNTUALES de este concurso en particular — excepciones puntuales
    a las bases de ESTE concurso (ej. "no se acepta agua NO inscrita"), no la regla general
    (que ahora es permanente/global, ver db.get_criterios_item() y /admin/aprendizaje). Nunca
    se sobrescribe automáticamente — es supervisión directa del revisor."""
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
    if not concurso:
        raise HTTPException(status_code=404)

    form = await request.form()
    criterios_enfasis = dict(concurso.get("criterios_enfasis", {}))
    for campo, valor in form.items():
        if not campo.startswith("enfasis__"):
            continue
        grupo_key = campo[len("enfasis__"):]
        texto = (valor or "").strip()
        if texto:
            criterios_enfasis[grupo_key] = texto
        else:
            criterios_enfasis.pop(grupo_key, None)
    concurso["criterios_enfasis"] = criterios_enfasis
    (await asyncio.to_thread(db.save_concurso, concurso))
    return RedirectResponse(url=f"/admin/concursos/{concurso_id}?ok=enfasis_guardado", status_code=302)


# ─── Documentos obligatorios (admisibilidad según las bases) ─────────────────
# Las bases señalan qué documentos son obligatorios — su no presentación deja el proyecto como
# NO ADMITIDO — pero no siempre están en el mismo lugar del texto. La IA los extrae UNA VEZ POR
# CONCURSO (no por proyecto), pero el resultado solo se usa para advertir en los proyectos
# después de que el revisor lo revisa y guarda explícitamente ("documentos_obligatorios_revisado").

@app.post("/admin/concursos/{concurso_id}/documentos-obligatorios/extraer")
async def extraer_doc_obligatorios(request: Request, concurso_id: str):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
    if not concurso:
        raise HTTPException(status_code=404)
    if not concurso.get("bases_texto", "").strip():
        return RedirectResponse(url=f"/admin/concursos/{concurso_id}?error=sin_bases", status_code=302)

    resultado = await extraer_documentos_obligatorios(concurso["bases_texto"], TIPO_DOC_LABELS_OBLIGATORIOS)
    # Copia fresca tras la IA — el feedback del concurso puede haber crecido entretanto.
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id)) or concurso
    concurso["documentos_obligatorios"] = resultado["obligatorios"]
    concurso["documentos_obligatorios_referencia"] = resultado["referencia"]
    concurso["documentos_obligatorios_revisado"] = False   # requiere VB explícito antes de advertir
    (await asyncio.to_thread(db.save_concurso, concurso))
    return RedirectResponse(
        url=f"/admin/concursos/{concurso_id}?ok=doc_obl_extraidos_{len(resultado['obligatorios'])}#doc-obligatorios",
        status_code=302)


@app.post("/admin/concursos/{concurso_id}/documentos-obligatorios/guardar")
async def guardar_doc_obligatorios(request: Request, concurso_id: str):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
    if not concurso:
        raise HTTPException(status_code=404)

    form = await request.form()
    seleccionados = [k for k in TIPO_DOC_LABELS_OBLIGATORIOS if form.get(f"doc__{k}") == "on"]
    concurso["documentos_obligatorios"] = seleccionados
    concurso["documentos_obligatorios_referencia"] = (form.get("referencia") or "").strip()
    concurso["documentos_obligatorios_revisado"] = True
    concurso["documentos_obligatorios_fecha"] = _ahora().isoformat()
    concurso["documentos_obligatorios_por"] = user["nombre"]
    (await asyncio.to_thread(db.save_concurso, concurso))
    return RedirectResponse(
        url=f"/admin/concursos/{concurso_id}?ok=doc_obl_guardado#doc-obligatorios", status_code=302)


@app.post("/admin/concursos/{concurso_id}/consolidar")
async def consolidar_concurso(request: Request, concurso_id: str):
    """Destila el feedback acumulado en criterios aprendidos por ítem — solo de ESTE concurso
    (a diferencia de los perfiles de consultor, que cruzan concursos y se consolidan aparte
    desde /admin/aprendizaje, ver consolidar_consultores())."""
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
    if not concurso:
        raise HTTPException(status_code=404)

    feedback = concurso.get("feedback", [])
    criterios = dict(concurso.get("criterios_aprendidos", {}))
    n = 0
    try:
        for item_key in ITEMS_ORDEN:
            texto = await consolidar_aprendizaje(feedback, "item_" + item_key, ITEMS_SEP[item_key]["nombre"])
            if texto:
                criterios["item_" + item_key] = texto
                n += 1
    except Exception as e:
        import traceback
        print(f"❌ ERROR en consolidar_concurso {concurso_id}: {e}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error al consolidar aprendizaje: {str(e)}")

    # Copia fresca: las 19 llamadas tardan minutos y entretanto el feedback del concurso sigue
    # creciendo (`add_feedback_concurso` al aprobar/descartar) — guardar la copia del inicio lo borraría.
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id)) or concurso
    concurso["criterios_aprendidos"] = criterios
    concurso["criterios_fecha"] = _ahora().isoformat()
    (await asyncio.to_thread(db.save_concurso, concurso))
    return RedirectResponse(url=f"/admin/concursos/{concurso_id}?ok=consolidado_{n}", status_code=302)


@app.post("/admin/concursos/{concurso_id}/bases")
async def admin_guardar_bases(
    request: Request,
    concurso_id: str,
    bases_texto: str = Form(""),
    nombre: str = Form(""),
    fecha_apertura: str = Form(""),
    valor_uf_apertura: str = Form("")
):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
    if not concurso:
        raise HTTPException(status_code=404)
    if nombre.strip():
        concurso["nombre"] = nombre.strip()
    concurso["bases_texto"] = bases_texto.strip()
    # Fecha de apertura del concurso (según las bases) y el valor de la UF para el primer día de
    # ese mes (nov-2026, pedido del usuario) — de acá sale el total del Presupuesto inicial
    # convertido a UF en /proyecto/{id}/presupuesto, sin que el revisor tenga que calcularlo a
    # mano en cada proyecto del concurso. El valor de la UF se guarda tal cual lo escribe el
    # revisor (notación chilena, como el resto de los montos de la app) — no se consulta ninguna
    # API externa (sin acceso a internet verificado desde este entorno de desarrollo).
    concurso["fecha_apertura"] = fecha_apertura.strip()
    concurso["valor_uf_apertura"] = valor_uf_apertura.strip()
    concurso["fecha_actualizacion"] = _ahora().isoformat()
    (await asyncio.to_thread(db.save_concurso, concurso))
    return RedirectResponse(url=f"/admin/concursos/{concurso_id}?ok=guardado", status_code=302)


@app.post("/admin/concursos/{concurso_id}/bases-pdf")
async def admin_subir_bases_pdf(
    request: Request,
    concurso_id: str,
    archivo: UploadFile = File(...),
    nombre: str = Form("")
):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
    if not concurso:
        raise HTTPException(status_code=404)

    ext = Path(archivo.filename).suffix.lower()
    if ext not in (".pdf", ".doc", ".docx"):
        return RedirectResponse(url=f"/admin/concursos/{concurso_id}?error=formato", status_code=302)

    # Guardar temporalmente
    tmp_path = UPLOAD_DIR / f"_bases_{concurso_id}{ext}"
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    content = await archivo.read()
    with open(tmp_path, "wb") as f:
        f.write(content)

    # Extraer texto (thread aparte — las bases suelen ser un PDF largo)
    texto = await asyncio.to_thread(extract_text, str(tmp_path), ext)
    tmp_path.unlink(missing_ok=True)

    if texto.strip() == "__PDF_ESCANEADO__":
        return RedirectResponse(url=f"/admin/concursos/{concurso_id}?error=escaneado", status_code=302)

    if nombre.strip():
        concurso["nombre"] = nombre.strip()
    concurso["bases_texto"] = texto.strip()
    concurso["fecha_actualizacion"] = _ahora().isoformat()
    (await asyncio.to_thread(db.save_concurso, concurso))
    return RedirectResponse(url=f"/admin/concursos/{concurso_id}?ok=pdf_cargado", status_code=302)


@app.post("/admin/concursos/{concurso_id}/liberar-archivos")
async def liberar_archivos_concurso(request: Request, concurso_id: str):
    """Dar por terminado un concurso: borra los archivos físicos guardados (disco + base de
    datos) de todos sus proyectos, para liberar espacio. NO toca texto_extraido, observaciones
    ni el resto del análisis ya hecho — solo el archivo original, igual que si se hubiera
    perdido tras un redeploy (ya manejado en el resto de la app: se puede resubir si hiciera
    falta reanalizar con visión)."""
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    concurso = (await asyncio.to_thread(db.get_concurso, concurso_id))
    if not concurso:
        raise HTTPException(status_code=404)

    proyecto_ids = [p["id"] for p in (await asyncio.to_thread(db.get_proyectos_ligero, ["id", "codigo_sep"]))
                    if _extraer_concurso_id(p.get("codigo_sep", "")) == concurso_id]
    (await asyncio.to_thread(db.eliminar_archivos_proyectos, proyecto_ids))
    import shutil
    for pid in proyecto_ids:
        carpeta = UPLOAD_DIR / pid
        if carpeta.exists():
            shutil.rmtree(carpeta, ignore_errors=True)

    concurso["archivos_liberados"] = True
    concurso["fecha_archivos_liberados"] = _ahora().isoformat()
    (await asyncio.to_thread(db.save_concurso, concurso))
    return RedirectResponse(url=f"/admin/concursos/{concurso_id}?ok=archivos_liberados", status_code=302)


@app.post("/admin/concursos/{concurso_id}/eliminar")
async def admin_eliminar_concurso(request: Request, concurso_id: str):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    (await asyncio.to_thread(db.delete_concurso, concurso_id))
    return RedirectResponse(url="/admin/concursos?ok=eliminado", status_code=302)


# ─── Precios referenciales PROMEDIO (tabla global, para verificar sobreprecios/subvaluación) ──
# NO es una tabla oficial certificada por la CNR — la CNR publica sus propios precios de
# referencia en un dashboard de Power BI que no expone datos ni API pública (solo
# visualización). El revisor arma y sube acá su propia tabla de precios PROMEDIO en Excel
# (columnas categoria/item/unidad/precio) y esa tabla se usa para comparar contra las partidas
# del presupuesto de cada proyecto (ver analyzer.py: _bloque_verificacion_precios). Reemplaza
# la tabla completa en cada subida — no es un feed en vivo, se actualiza a mano cuando cambien
# los precios de referencia.

@app.get("/admin/precios", response_class=HTMLResponse)
async def admin_precios(request: Request):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    precios = (await asyncio.to_thread(db.get_precios))
    items = precios.get("items", []) if precios else []
    categorias = {}
    for it in items:
        categorias.setdefault(it.get("categoria", ""), []).append(it)
    grupos = [{"nombre": nombre, "productos": sorted(lista, key=lambda x: x.get("item", ""))}
              for nombre, lista in sorted(categorias.items())]
    msg_ok  = request.query_params.get("ok")
    msg_err = request.query_params.get("error")
    return templates.TemplateResponse("admin_precios.html", {
        "request": request, "user": user, "precios": precios, "grupos": grupos,
        "n_items": len(items), "url_precios_cnr": URL_PRECIOS_CNR,
        "msg_ok": msg_ok, "msg_err": msg_err,
    })


@app.post("/admin/precios/subir")
async def admin_subir_precios(request: Request, archivo: UploadFile = File(...)):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")

    ext = Path(archivo.filename).suffix.lower()
    if ext not in (".xlsx", ".xls"):
        return RedirectResponse(url="/admin/precios?error=formato", status_code=302)

    tmp_path = UPLOAD_DIR / "_precios_referenciales_tmp.xlsx"
    tmp_path.parent.mkdir(parents=True, exist_ok=True)
    content = await archivo.read()
    with open(tmp_path, "wb") as f:
        f.write(content)

    try:
        items = parse_tabla_precios(str(tmp_path))
    except Exception as e:
        tmp_path.unlink(missing_ok=True)
        from urllib.parse import quote
        return RedirectResponse(url=f"/admin/precios?error={quote(str(e))}", status_code=302)
    tmp_path.unlink(missing_ok=True)

    if not items:
        return RedirectResponse(url="/admin/precios?error=vacio", status_code=302)

    (await asyncio.to_thread(db.save_precios, {
        "items": items,
        "fecha_actualizado": _ahora().isoformat(),
        "actualizado_por": user["nombre"],
        "nombre_archivo": archivo.filename,
    }))
    return RedirectResponse(url=f"/admin/precios?ok=cargado_{len(items)}", status_code=302)


@app.post("/admin/precios/eliminar")
async def admin_eliminar_precios(request: Request):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    (await asyncio.to_thread(db.save_precios, {}))
    return RedirectResponse(url="/admin/precios?ok=eliminado", status_code=302)


# ─── Aprendizaje (página global, jul-2026) ────────────────────────────────────
# Reúne los dos mecanismos de aprendizaje que CRUZAN concursos (antes vivían dentro de la
# página de un concurso específico, lo que confundía — ver CLAUDE.md):
# 1. Criterios de énfasis por ítem — PERMANENTES, los escribe el revisor a mano, se inyectan
#    siempre en el prompt de ese ítem sin importar el concurso. Las excepciones puntuales de
#    un concurso en particular (ej. "no se acepta agua NO inscrita" en las bases de UN
#    concurso) se siguen agregando desde la página de ESE concurso — ver
#    guardar_criterios_enfasis() más arriba, ahora reetiquetado como "puntuales".
# 2. Aprendizaje por consultor — destilado del feedback (aprobar/descartar), cruza proyectos
#    y concursos por diseño desde que existe (ver database.py: consultores, keyed por nombre).

@app.get("/admin/aprendizaje", response_class=HTMLResponse)
async def admin_aprendizaje(request: Request):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    criterios_guardados = (await asyncio.to_thread(db.get_criterios_item)).get("criterios", {})
    grupos_enfasis = [{"key": "item_general", "nombre": "Todos los ítems",
                       "texto": criterios_guardados.get("item_general", "")}]
    grupos_enfasis += [
        {"key": "item_" + item_key, "nombre": ITEMS_SEP[item_key]["nombre"],
         "texto": criterios_guardados.get("item_" + item_key, "")}
        for item_key in ITEMS_ORDEN
    ]
    # Criterios para la revisión de MODIFICACIONES (nov-2026): una caja general para todos sus ítems
    # y una por ítem. Mismo mecanismo y mismo guardado que los ítems SEP (claves "item_mod_*").
    grupos_mod = [{"key": "item_mod_general", "nombre": "Todos los ítems de Modificaciones",
                   "texto": criterios_guardados.get("item_mod_general", "")}]
    grupos_mod += [
        {"key": "item_" + k, "nombre": ITEMS_MODIFICACION[k]["nombre"],
         "texto": criterios_guardados.get("item_" + k, "")}
        for k in ITEMS_MODIFICACION_ORDEN
    ]
    consultores_info = []
    for c in (await asyncio.to_thread(db.get_all_consultores)):
        n_fb = len(c.get("feedback", []))
        if n_fb > 0:
            consultores_info.append({
                "nombre": c.get("nombre", ""), "n_feedback": n_fb,
                "perfil": c.get("perfil", ""), "perfil_fecha": c.get("perfil_fecha", ""),
            })
    consultores_info.sort(key=lambda c: c["nombre"])
    msg_ok = request.query_params.get("ok")
    return templates.TemplateResponse("admin_aprendizaje.html", {
        "request": request, "user": user, "grupos_enfasis": grupos_enfasis,
        "grupos_mod": grupos_mod,
        "criterios_fecha": (await asyncio.to_thread(db.get_criterios_item)).get("fecha_actualizado", ""),
        "consultores_info": consultores_info, "msg_ok": msg_ok,
    })


@app.post("/admin/aprendizaje/criterios-item")
async def guardar_criterios_item(request: Request):
    """Guarda los criterios de énfasis PERMANENTES por ítem (globales, cruzan todos los
    concursos) — mismo mecanismo que antes vivía por concurso, ver
    db.migrar_criterios_enfasis() para la migración de lo que ya existía."""
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    form = await request.form()
    guardado = (await asyncio.to_thread(db.get_criterios_item))
    criterios = dict(guardado.get("criterios", {}))
    for campo, valor in form.items():
        if not campo.startswith("enfasis__"):
            continue
        grupo_key = campo[len("enfasis__"):]
        texto = (valor or "").strip()
        if texto:
            criterios[grupo_key] = texto
        else:
            criterios.pop(grupo_key, None)
    (await asyncio.to_thread(db.save_criterios_item, {
        "criterios": criterios,
        "fecha_actualizado": _ahora().isoformat(),
        "actualizado_por": user["nombre"],
    }))
    return RedirectResponse(url="/admin/aprendizaje?ok=enfasis_guardado", status_code=302)


@app.post("/admin/aprendizaje/consolidar-consultores")
async def consolidar_consultores(request: Request):
    """Destila el perfil de TODOS los consultores con historial (cruza proyectos/concursos por
    diseño) — separado de "Consolidar aprendizaje" de cada concurso, que ahora solo destila
    los criterios aprendidos por ítem DE ESE concurso."""
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    n = 0
    try:
        for c in (await asyncio.to_thread(db.get_all_consultores)):
            perfil = await consolidar_perfil_consultor(c.get("feedback", []), c.get("nombre", ""))
            if perfil:
                # Copia fresca: el feedback del consultor pudo crecer durante la llamada.
                c = (await asyncio.to_thread(db.get_consultor, c["key"])) or c
                c["perfil"] = perfil
                c["perfil_fecha"] = _ahora().isoformat()
                (await asyncio.to_thread(db.save_consultor, c))
                n += 1
    except Exception as e:
        import traceback
        print(f"❌ ERROR en consolidar_consultores: {e}")
        print(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"Error al consolidar aprendizaje: {str(e)}")
    return RedirectResponse(url=f"/admin/aprendizaje?ok=consolidado_{n}", status_code=302)


# ─── Administración de usuarios ──────────────────────────────────────────────

@app.get("/admin/usuarios", response_class=HTMLResponse)
async def admin_usuarios(request: Request):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    usuarios = (await asyncio.to_thread(db.get_all_users))
    msg_ok  = request.query_params.get("ok")
    msg_err = request.query_params.get("error")
    return templates.TemplateResponse("admin_usuarios.html", {
        "request": request, "user": user, "usuarios": usuarios,
        "msg_ok": msg_ok, "msg_err": msg_err
    })


@app.post("/admin/usuarios/crear")
async def admin_crear_usuario(
    request: Request,
    username: str = Form(...),
    nombre: str = Form(...),
    password: str = Form(...),
    rol: str = Form(...)
):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    if (await asyncio.to_thread(db.get_user, username)):
        return RedirectResponse(url="/admin/usuarios?error=existe", status_code=302)
    (await asyncio.to_thread(db.create_user, username, password, nombre, rol))
    return RedirectResponse(url="/admin/usuarios?ok=creado", status_code=302)


@app.post("/admin/usuarios/{username}/eliminar")
async def admin_eliminar_usuario(request: Request, username: str):
    user = get_current_user(request)
    if not user or user.get("rol") != "admin":
        return RedirectResponse(url="/")
    if username == user["username"]:
        return RedirectResponse(url="/admin/usuarios?error=self", status_code=302)
    (await asyncio.to_thread(db.delete_user, username))
    return RedirectResponse(url="/admin/usuarios?ok=eliminado", status_code=302)


# ─── Mi cuenta (cambio de contraseña) ────────────────────────────────────────

@app.get("/mi-cuenta", response_class=HTMLResponse)
async def mi_cuenta_page(request: Request):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    return templates.TemplateResponse("mi_cuenta.html", {
        "request": request, "user": user,
        "aviso_clave_inicial": request.query_params.get("aviso") == "clave_inicial"})


@app.post("/mi-cuenta", response_class=HTMLResponse)
async def cambiar_password(
    request: Request,
    password_actual: str = Form(...),
    password_nuevo: str = Form(...),
    password_confirmar: str = Form(...)
):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    db_user = (await asyncio.to_thread(db.get_user, user["username"]))

    def _render(error=None, ok=False):
        return templates.TemplateResponse("mi_cuenta.html", {
            "request": request, "user": user, "error_pass": error, "ok_pass": ok
        })

    if not await asyncio.to_thread(verify_password, password_actual, db_user["password_hash"]):
        return _render("Contraseña actual incorrecta.")
    if password_nuevo != password_confirmar:
        return _render("Las contraseñas nuevas no coinciden.")
    if len(password_nuevo) < 6:
        return _render("La contraseña debe tener al menos 6 caracteres.")
    if password_nuevo == "admin123":
        return _render("Esa es la contraseña inicial pública — elige otra.")
    (await asyncio.to_thread(db.update_password, user["username"], password_nuevo))
    return _render(ok=True)


@app.post("/mi-cuenta/nombre", response_class=HTMLResponse)
async def cambiar_nombre(request: Request, nombre_nuevo: str = Form(...)):
    user = get_current_user(request)
    if not user:
        return RedirectResponse(url="/login", status_code=302)
    nombre_nuevo = nombre_nuevo.strip()

    def _render(error=None, ok=False, user_actual=None):
        return templates.TemplateResponse("mi_cuenta.html", {
            "request": request, "user": user_actual or user, "error_nombre": error, "ok_nombre": ok
        })

    if not nombre_nuevo:
        return _render("El nombre no puede quedar vacío.")
    (await asyncio.to_thread(db.update_nombre, user["username"], nombre_nuevo))
    # El nombre viaja en el JWT de la sesión (fijado al hacer login) — sin reemitir la cookie,
    # el cambio no se vería reflejado en la app (nav, "Mi cuenta", registros nuevos como
    # "validado_por"/"agregada_por") hasta el próximo login. Se reemite con el mismo patrón que
    # usa login() (mismo max_age de 8 h, no reinicia el conteo de la sesión desde cero salvo por
    # la duración total).
    user_actualizado = {**user, "nombre": nombre_nuevo}
    token = create_token({"username": user["username"], "nombre": nombre_nuevo, "rol": user["rol"]})
    response = _render(ok=True, user_actual=user_actualizado)
    _set_cookie_sesion(request, response, token)
    return response


# ─── Inicio ───────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    # Crear usuario admin por defecto si no existe
    if not db.get_user("admin"):
        db.create_user("admin", "admin123", "Administrador CNR", "admin")
        print("✅ Usuario creado: admin / admin123")
        print("   ⚠️  Cambia la contraseña después del primer ingreso")

    print("\n🌊 Revisor CNR iniciado")
    print("   Abre tu navegador en: http://localhost:8000")
    print("   Presiona Ctrl+C para detener\n")
    port = int(os.getenv("PORT", 8000))
    host = "0.0.0.0" if os.getenv("RAILWAY_ENVIRONMENT") else "127.0.0.1"
    uvicorn.run(app, host=host, port=port)
