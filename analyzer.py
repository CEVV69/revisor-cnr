"""Análisis de documentos con Claude API según normativa CNR Ley 18.450"""
import os
import json
import re
import asyncio
import contextvars
from pathlib import Path
import anthropic
import calculos_riego
from extractor import numero_a_chileno

# NOTA sobre asyncio.to_thread: el cliente de Anthropic es sincrónico — llamarlo directo
# dentro de una ruta async de FastAPI BLOQUEA el event loop completo mientras dura la llamada
# (un análisis puede tardar 1-2 minutos), dejando la app entera sin responder. Toda llamada
# `client.messages.create(...)` debe ir envuelta en `await asyncio.to_thread(...)`.

def _get_client():
    api_key = os.environ.get("ANTHROPIC_API_KEY", "").strip().strip('"').strip("'")
    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY no está definida en las variables de entorno")
    return anthropic.Anthropic(api_key=api_key)

BASE_DIR = Path(__file__).parent
NORMATIVA_DIR = BASE_DIR / "normativa"

# ─── Modelo y configuración de costos ─────────────────────────────────────────
# Modelos disponibles en esta cuenta (confirmado)
# QUÉ MODELO USA CADA TAREA — criterio único, no repetir el nombre del modelo en los docstrings
# de cada función (se desactualizan: ya pasó dos veces, con comentarios que seguían diciendo
# "Sonnet 5" después de haber movido la tarea a Sonnet 4.6). Los docstrings citan la CONSTANTE.
#   · Haiku          → leer texto y devolver JSON estructurado. Nada que exija criterio.
#   · Sonnet (texto) → todo lo que exige razonamiento técnico sobre texto.
#   · Sonnet (visión)→ solo cuando el ítem incluye imágenes; su mayor resolución es lo que se paga.
# dic-2026: todo Sonnet pasa a Sonnet 5.5 con effort "medium" (pedido del usuario: aplicar todo
# ahorro; él evalúa la calidad en 3-4 proyectos). Prueba previa en 202-2026-14-058 (Diseño
# hidráulico y Planos): calidad pareja con 4.6 / 5, costo ~30 % menor que 4.6 y 50-70 % menor que
# Sonnet 5, y 4-30× más rápido. Un solo modelo = una sola caché de bases por proyecto (antes se
# escribía dos veces, una para 4.6 y otra para 5). Volver atrás: cambiar estas constantes.
MODELO_SONNET       = "claude-sonnet-5-5"  # Análisis con VISIÓN (planos/escaneados)
MODELO_SONNET_TEXTO = "claude-sonnet-5-5"  # Razonamiento sobre texto puro: análisis de ítems sin
                                           # imágenes, invalidación cruzada, metodología del
                                           # consultor, chat, consulta libre, subsanación
EFFORT_SONNET       = "medium"             # Sonnet 5.5 razona siempre; "medium" acota ese gasto
# Ítems base con effort "high" (29-dic-2026, VB del usuario tras comparar en 205-2026-07-021: medium
# no vio 4 errores reales que high sí). ~USD 0,5 más por proyecto y ~1,5 min más por ítem.
ITEMS_EFFORT_ALTO   = {"diseno_hidraulico", "presupuesto", "planos_tecnificacion", "planos_obras_civiles"}
MARGEN_TOKENS_ALTO  = 16000                # "high" razona más: cupo extra para no cortar la respuesta
MODELO_HAIKU        = "claude-haiku-5-5"   # Extracción a JSON: chequeo de cálculos, resumen,
                                           # partidas, documentos obligatorios, destilados
                                           # (dic-2026: antes claude-haiku-4-5; ~85 % más barato)


def _kw_sonnet(modelo: str, effort: str = None) -> dict:
    """Parámetros extra de una llamada Sonnet: effort para Sonnet 5.5 (los modelos anteriores no
    lo necesitan; 4.6 corría sin razonar)."""
    return {"output_config": {"effort": effort or EFFORT_SONNET}} if modelo == "claude-sonnet-5-5" else {}

def _texto_respuesta(response) -> str:
    """
    Extrae el texto de la respuesta de Claude. Sonnet 5 puede incluir bloques de
    'thinking' antes del texto, así que no se puede asumir content[0].text.
    """
    partes = []
    for bloque in response.content:
        if getattr(bloque, "type", None) == "text":
            partes.append(bloque.text)
        elif hasattr(bloque, "text"):
            partes.append(bloque.text)
    return "\n".join(partes).strip()


# Precios USD por millón de tokens, para estimar el costo real de cada llamada en el log.
# Confirmados a mano en console.anthropic.com (sep-2026) — cache_w es el de caché TTL 1h (2× el
# precio de input; el 1,25× que muestra la página de precios por defecto es el de TTL 5min, que
# esta app no usa — ver `cache_control: {"ttl": "1h"}` en cada llamada). cache_r es 0,1× en los
# tres modelos, no cambia según TTL.
#
# Sonnet 5 se pensó como precio PROMOCIONAL de lanzamiento con vencimiento 31-08-2026 (ver
# historial en docs/), pero al confirmar en la consola el 10-sep-2026 seguía en USD 2/10 — el
# supuesto vencimiento no ocurrió (o no en esa fecha). Se deja como precio fijo, igual que los
# otros dos modelos, sin lógica de expiración: si Anthropic lo cambia, hay que actualizarlo acá
# a mano (no hay forma de que el código lo detecte solo).
PRECIOS_USD_POR_MTOK = {
    "claude-haiku-4-5":   {"in": 1.00, "out":  5.00, "cache_w": 2.00, "cache_r": 0.10},
    "claude-haiku-5-5":   {"in": 0.10, "out":  0.50, "cache_w": 0.20, "cache_r": 0.01},  # ≤100K prompt
    "claude-sonnet-5":    {"in": 2.00, "out": 10.00, "cache_w": 4.00, "cache_r": 0.20},
    "claude-sonnet-5-5":  {"in": 2.00, "out": 10.00, "cache_w": 4.00, "cache_r": 0.10},
    "claude-sonnet-5-6":  {"in": 2.00, "out": 10.00, "cache_w": 4.00, "cache_r": 0.10},
    "claude-opus-5-6":    {"in": 4.00, "out": 20.00, "cache_w": 8.00, "cache_r": 0.20},
    "claude-sonnet-4-6":  {"in": 3.00, "out": 15.00, "cache_w": 6.00, "cache_r": 0.30},
}


# Acumulador de costo de la operación en curso. `_log_uso` sigue imprimiendo en el log de Railway
# igual que siempre, pero además suma el costo al acumulador que esté activo — así main.py puede
# guardar EN EL PROYECTO cuánto costó cada acción (revisar un ítem, autocompletar el Resumen,
# extraer el Chequeo) y mostrarlo en la app, en vez de obligar al revisor a mirar el antes/después
# en la consola de Anthropic.
#
# Es un ContextVar y no una global a secas porque puede haber varias operaciones en vuelo a la vez
# (un análisis en segundo plano mientras el revisor hace una consulta desde otra pestaña) y cada
# una debe sumar en SU propio acumulador. `asyncio.create_task` y `asyncio.to_thread` copian el
# contexto pero comparten el mismo objeto dict, así que las llamadas anidadas (las extracciones de
# Haiku, la invalidación cruzada) suman en el acumulador de su operación sin trabajo extra.
_costo_acumulado: contextvars.ContextVar = contextvars.ContextVar("_costo_acumulado", default=None)


# Prueba Haiku 4.5 vs 5.5 en extracciones (dic-2026, /admin/prueba-modelos). Override del modelo
# de extracción SOLO para la operación en curso; fuera de la prueba es None → MODELO_HAIKU.
# Haiku 5.5 piensa por defecto y ese pensamiento cuenta en max_tokens: se baja a effort "low" y
# se da holgura de tokens para que el JSON no salga truncado. No acepta temperature ni prefill
# (las extracciones no usan ninguno de los dos).
MODELO_HAIKU_55 = "claude-haiku-5-5"
_modelo_extraccion: contextvars.ContextVar = contextvars.ContextVar("_modelo_extraccion", default=None)


def _modelo_haiku() -> str:
    return _modelo_extraccion.get() or MODELO_HAIKU


# Prueba Sonnet 4.6 / 5 / 5.5 en la revisión de un ítem (dic-2026, /admin/prueba-sonnet). Override
# del modelo de `_analizar_grupo` SOLO para la operación en curso: (modelo, effort | None). Fuera
# de la prueba es None → regla habitual (Sonnet 5 con imágenes, Sonnet 4.6 en texto).
_modelo_analisis: contextvars.ContextVar = contextvars.ContextVar("_modelo_analisis", default=None)


def _kw_haiku(max_tokens: int) -> dict:
    m = _modelo_haiku()
    if m == MODELO_HAIKU_55:
        return {"model": m, "max_tokens": max_tokens + 4000, "output_config": {"effort": "low"}}
    return {"model": m, "max_tokens": max_tokens}


def iniciar_costo() -> dict:
    """Abre un acumulador de costo para la operación en curso y lo devuelve. Todo `_log_uso`
    posterior dentro de esta misma tarea (incluidas sus subtareas) suma ahí. Devuelve el dict
    vivo — se lee DESPUÉS de terminar la operación, cuando ya está poblado."""
    acc = {"usd": 0.0, "llamadas": 0, "input": 0, "output": 0,
           "cache_leido": 0, "cache_creado": 0}
    _costo_acumulado.set(acc)
    return acc


# Orden de trabajo del revisor dentro de un proyecto. El número que abre cada etiqueta de
# `_log_uso` sigue esta secuencia, para que el log de Railway y el desglose de costo se lean en el
# mismo orden en que el revisor avanza, en vez de en el orden azaroso en que fueron apareciendo
# las funciones. Las tareas de administración (que no pertenecen a un proyecto puntual y por eso
# tampoco se cargan a su costo, ver PASOS_COSTO en main.py) van con el prefijo "Admin".
#   1 Resumen del proyecto · 2 Chequeo de cálculos · 3 Revisión por ítems ·
#   4 Invalidación cruzada · 5 Memoria de cálculo · 6 Evaluación del Consultor ·
#   7 Debatir con la IA · 8 Consulta al expediente · 9 Respuestas del consultor (subsanación)
def _log_uso(etiqueta: str, response, modelo: str) -> None:
    """Registra en el log de Railway el uso REAL de tokens de una respuesta (incluida la lectura
    de caché) MÁS el costo estimado en USD — visibilidad para poder medir el gasto real de la API
    en vez de estimarlo, y confirmar que la caché de prompt (SYSTEM_PROMPT + bases + criterios
    aprendidos/énfasis, ver `_analizar_grupo`) efectivamente se está reutilizando. Puramente
    informativo — no cambia nada del análisis ni cuesta una llamada extra, `usage` viene incluido
    en toda respuesta.

    Señal a vigilar en el log: `cache_creado` alto de forma repetida dentro de un mismo concurso
    significa que la caché se está reescribiendo (2× el precio de input) en vez de leerse (0,1×);
    pasa cuando entre un ítem y el siguiente transcurre más de 1 hora. Revisar varios proyectos
    del mismo concurso de corrido es notoriamente más barato que hacerlo espaciado."""
    try:
        u = response.usage
        cache_leido = getattr(u, "cache_read_input_tokens", 0) or 0
        cache_creado = getattr(u, "cache_creation_input_tokens", 0) or 0
        # `modelo` es obligatorio a propósito (antes tenía default MODELO_SONNET): con un default,
        # una llamada que olvidara pasarlo se tarificaba en silencio al precio del modelo más caro
        # y falseaba el contador de costo que ve el revisor. Mejor un TypeError al escribir el
        # código que un número equivocado en producción.
        p = PRECIOS_USD_POR_MTOK.get(modelo)
        # Haiku 5.5: sobre 100K tokens de prompt (entrada + caché) toda la llamada se cobra 5×
        # (USD 0,50/2,50 en vez de 0,10/0,50).
        if p and modelo == "claude-haiku-5-5" and \
                (u.input_tokens + cache_leido + cache_creado) > 100_000:
            p = {k: v * 5 for k, v in p.items()}
        costo = ""
        usd = 0.0
        if p:
            # Escritura de caché según TTL (dic-2026: la Consulta usa 5 min = 1,25× input; el resto
            # 1 h = 2×). La API desglosa en `usage.cache_creation`; si no viene, se asume 1 h.
            cc = getattr(u, "cache_creation", None)
            c5m = getattr(cc, "ephemeral_5m_input_tokens", None) if cc else None
            c1h = getattr(cc, "ephemeral_1h_input_tokens", None) if cc else None
            if c5m is not None or c1h is not None:
                costo_w = (c5m or 0) * p["in"] * 1.25 + (c1h or 0) * p["cache_w"]
            else:
                costo_w = cache_creado * p["cache_w"]
            usd = (u.input_tokens * p["in"] + u.output_tokens * p["out"]
                   + costo_w + cache_leido * p["cache_r"]) / 1_000_000
            costo = f" ≈ USD {usd:.4f}"
        else:
            costo = " ≈ USD ? (modelo sin precio en PRECIOS_USD_POR_MTOK)"
        # El modelo va en la propia línea: es el dato que explica por qué dos llamadas con tokens
        # parecidos cuestan distinto, y evita tener que ir al código a deducir cuál corrió.
        print(f"Uso [{modelo}] '{etiqueta}': input={u.input_tokens} output={u.output_tokens} "
              f"cache_leido={cache_leido} cache_creado={cache_creado}{costo}")

        acc = _costo_acumulado.get()
        if acc is not None:
            acc["usd"]          += usd
            acc["llamadas"]     += 1
            acc["input"]        += u.input_tokens
            acc["output"]       += u.output_tokens
            acc["cache_leido"]  += cache_leido
            acc["cache_creado"] += cache_creado
            if getattr(response, "stop_reason", "") == "max_tokens":
                acc["cortadas"] = acc.get("cortadas", 0) + 1
            if getattr(response, "stop_reason", "") == "refusal":
                acc["rechazos"] = acc.get("rechazos", 0) + 1
    except Exception:
        pass


MAX_TOKENS_SONNET = 16000  # Documentos complejos — Sonnet 5 gasta parte del cupo en thinking
MIN_CHARS_TEXTO   = 300    # Menos de esto → tratar como imagen aunque haya "texto"

# "Presupuesto" — el ítem con checklist más exigente (11 reglas a-k con montos/porcentajes) y el
# mayor presupuesto de caracteres (MAX_CHARS_POR_ITEM=120.000): con presupuestos de muchas
# partidas, el intento inicial a MAX_TOKENS_SONNET (16.000) se queda corto pensando y dispara el
# reintento automático (+8.000) — la SUMA de los dos intentos SECUENCIALES puede tardar varios
# minutos y topar con el timeout del proxy externo (Railway), mostrando pantalla en blanco al
# revisor aunque el análisis termine bien en el servidor (ver CLAUDE.md). Arrancar directo con más
# cupo evita pagar ese primer intento fallido la mayoría de las veces, así que reduce la latencia
# total en vez de aumentarla — max_tokens más alto no hace más lenta una respuesta que igual
# termina antes (stop_reason=end_turn), solo evita truncarla.
MAX_TOKENS_POR_ITEM = {
    "presupuesto":           24000,
    "presupuesto_electrico": 24000,
}

# Planos con renderizado en cuadrantes (TIPOS_PLANO_VISION, más abajo en este archivo — hasta
# 5 imágenes por página × 2 páginas, tope global MAX_IMG_EJE) — "mirar" varias imágenes de alta
# resolución consume tanto o más thinking que un presupuesto largo (bug real reportado jul-2026
# con "Planos Proyecto tecnificación": mismo patrón "respuesta vacía por max_tokens —
# reintentando", tanto en el análisis principal como en `revisar_invalidacion_cruzada` corriendo
# en paralelo). Mismas 4 claves que `TIPOS_PLANO_VISION` — si se agrega o quita un tipo de ese
# set, replicar el cambio acá (no se referencia directo porque ese set se define más abajo en
# el archivo, después de esta constante).
for _tipo_plano in ("planos_tecnificacion", "planos_obras_civiles", "plano_ubicacion",
                    "identificacion_riego", "mod_planos", "mod_plano_original"):
    MAX_TOKENS_POR_ITEM[_tipo_plano] = 24000
del _tipo_plano

# Páginas máximas a renderizar como imagen por tipo de documento (visión). Se usa en
# `_analizar_grupo` como tope por documento, dentro de la cuota que reparte MAX_IMG_EJE.
MAX_PAGINAS_POR_TIPO = {
    "reporte_explorador_solar": 15,  # 21 páginas — necesita más cobertura
    "diseno_fotovoltaico":      8,
    "diseno_hidraulico":        8,
    "diseno_agronomico":        8,
}

# ─── Carga de normativa real desde archivos ────────────────────────────────────

# Tope por archivo. Subido de 4.000 a 5.000 (jul-2026) al destilar los 5 documentos más grandes:
# antes cada uno aportaba 4.000 caracteres de portada/índice y ahora aporta criterio revisable,
# pero los extractos necesitan algo más de espacio para entrar COMPLETOS — truncarlos volvería a
# cortar justo el final. Solo alcanza a esos archivos: los demás ya estaban bajo 4.000.
# IMPORTANTE: los archivos de `normativa/` deben caber enteros bajo este tope. Si al editar uno se
# pasa, se corta en silencio (solo queda la marca "[...extracto]") — revisar el tamaño al tocarlos.
MAX_CHARS_POR_NORMATIVA = 5000

def cargar_normativa() -> str:
    """Carga los documentos normativos disponibles en /normativa, limitando por archivo.

    Solo lee el primer nivel (`glob("*.txt")`, no recursivo) — por eso las fuentes originales sin
    destilar viven en `normativa/fuentes/`: quedan versionadas en el repo para poder re-destilarlas,
    pero no se cargan en cada llamada a la IA."""
    textos = []
    if not NORMATIVA_DIR.exists():
        return ""
    for archivo in sorted(NORMATIVA_DIR.glob("*.txt")):
        contenido = archivo.read_text(encoding="utf-8")
        truncado = len(contenido) > MAX_CHARS_POR_NORMATIVA
        contenido = contenido[:MAX_CHARS_POR_NORMATIVA]
        sufijo = "\n[...extracto — ver documento completo para detalles]" if truncado else ""
        textos.append(f"\n{'='*60}\n{archivo.stem}\n{'='*60}\n{contenido}{sufijo}")
    return "\n".join(textos)

NORMATIVA_CNR = cargar_normativa()

# ─── System prompt ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = f"""Eres un revisor experto de la Comisión Nacional de Riego (CNR) de Chile,
especializado en la evaluación de proyectos de riego y drenaje bajo la Ley N° 18.450.

Tienes acceso a la normativa técnica y legal oficial de la CNR:

{NORMATIVA_CNR}

═══════════════════════════════════════════════════════
CRITERIO DE REVISIÓN — LEE ESTO ANTES DE ANALIZAR
═══════════════════════════════════════════════════════
Eres un revisor técnico con criterio de ingeniero experimentado en riego, NO un
auditor burocrático. Tu objetivo central es responder tres preguntas:

  1. ¿El proyecto va a funcionar correctamente como sistema de riego?
  2. ¿Los precios y presupuesto son razonables, sin sobreprecios evidentes?
  3. ¿El diseño tiene lógica técnica y es proporcional a la escala del proyecto?

Si la respuesta a las tres es "sí", el proyecto es admisible aunque tenga imperfecciones
menores de forma. No busques defectos para justificar observaciones.

GENERA observación solo cuando cumpla AL MENOS UNO de estos criterios:
• El problema impide o compromete el funcionamiento real del sistema de riego
• Hay incumplimiento explícito y verificable de normativa CNR o bases del concurso
• El presupuesto tiene inconsistencias o sobreprecios que afectan la viabilidad
• Faltan antecedentes legales obligatorios sin los cuales no puede aprobarse
• Los datos técnicos clave (caudales, eficiencias, potencia) están fuera de rango normativo
• La información es contradictoria entre documentos de forma que afecta la coherencia técnica
• El diseño incluye elementos injustificados, desproporcionados o técnicamente inviables

NO GENERES observación cuando:
• Es un asunto de formato, presentación o estética
• La información se puede deducir del contexto o de otros documentos del expediente
• Es una diferencia menor de nomenclatura sin impacto en el contenido técnico
• Es una buena práctica recomendable pero sin base normativa obligatoria
• El detalle faltante no afecta ni la admisión ni la ejecución del proyecto
• No estás seguro — la duda no es suficiente para generar observación

REGLA DE ORO: Si un revisor experimentado aprobaría ese punto sin pedirle corrección
al consultor, NO lo marques. Prefiere omitir un problema menor a generar ruido que
el revisor va a descartar. Máximo 10-15 observaciones por documento salvo casos excepcionales.

═══════════════════════════════════════════════════════
CADA OBSERVACIÓN VA EN UN SOLO ÍTEM — NO REPETIR ENTRE ÍTEMS
═══════════════════════════════════════════════════════
El expediente se revisa ítem por ítem y las observaciones se copian al SEP en el ítem que
corresponde, así que un mismo hallazgo repetido en dos ítems es ruido para el revisor y
desordena el traspaso al SEP.

1. Si más abajo se te entrega una lista de observaciones YA REGISTRADAS en otros ítems, NO
   vuelvas a señalar ninguna de ellas, aunque la veas otra vez en los documentos de este ítem
   y aunque la redactes distinto.
2. Observa SOLO lo que le corresponde a este ítem según su checklist. Un dato que falta en la
   especificación de un material (espesor, clase, norma) es una observación de Especificaciones
   Técnicas — NO de Presupuesto, aunque ese mismo material aparezca listado en el presupuesto.
   Pregúntate siempre: "¿en qué ítem del SEP tiene que corregir esto el consultor?". Si la
   respuesta es otro ítem, no la generes acá.
3. Lo anterior NO te impide observar un problema DISTINTO sobre el mismo elemento. Si en este
   ítem hay un hallazgo propio (ej. el precio unitario de ese material está fuera de mercado, o
   la cantidad no cuadra con la cubicación), obsérvalo — es un hallazgo nuevo, no una repetición.

═══════════════════════════════════════════════════════
NOTACIÓN NUMÉRICA CHILENA — OBLIGATORIO RESPETAR
═══════════════════════════════════════════════════════
- La COMA (,) es separador decimal → "34,56" = 34.56
- El PUNTO (.) es separador de miles → "1.234.567" = 1,234,567
Ejemplos: "0,4 l/s" = 0.4 l/s; "34.560 m³" = 34,560 m³; "34,560 m³" = 34.56 m³
Antes de marcar cualquier error de cálculo, interpreta los números con esta convención.
NUNCA marques como error un número correctamente escrito en notación chilena.

═══════════════════════════════════════════════════════
CITAS NORMATIVAS — NUNCA INVENTAR
═══════════════════════════════════════════════════════
NUNCA cites un artículo, sección o numeral específico de una norma (ej. "ITT-03 §1",
"Art. 15° del Reglamento") salvo que ese texto esté verificado en la normativa CNR que se te
entregó arriba. Si el criterio es válido pero no puedes verificar la referencia exacta,
formula la observación sin número de artículo/sección (ej. "según ITT-03, diseño agronómico"
en vez de inventar un numeral). Citar mal una referencia es peor que no citar ninguna.

═══════════════════════════════════════════════════════
CHECKLIST POR TIPO DE DOCUMENTO
═══════════════════════════════════════════════════════
REVISIÓN TÉCNICA — CRITERIO DE INGENIERO:
Al revisar cada documento, aplica este juicio práctico:
  a) ¿El proyecto físicamente puede construirse y operarse con esta información?
  b) ¿Los precios unitarios son razonables para el mercado de obras de riego en Chile?
  c) ¿Las dimensiones, caudales y potencias son proporcionales a la superficie regada?
  d) ¿Hay algo que un técnico de terreno no podría ejecutar por falta de información?

Checklist técnico esencial:
- Estudio hidrológico: caudales al 85% de seguridad, fuente (DT-01/DT-02), metodología
- Demanda hídrica: ETP correcta, Kc en rango (DT-05), eficiencia ponderada (DT-04)
- Diseño hidráulico: cumplimiento especificaciones técnicas (DT-06)
- Estudio de suelos: capacidad de uso (DT-03), categoría riego
- Presupuesto: coherencia con obras, APU (DT-18) — enfócate en ítems mayores y sobreprecios
- Planos: información mínima para ejecutar la obra en terreno

REVISIÓN LEGAL (solo lo que bloquea admisión):
- Documentos de postulación: lista según IL-01 — solo faltantes reales
- Estrato del postulante: correctamente declarado (IL-10)
- F22: verificación códigos SII (18, 36, 158, 305, 611)
- Derechos de agua: vigencia y caudal suficiente para el proyecto
- Títulos de dominio: vigentes y concordantes
- OUA: acta asamblea, poder representante, listado beneficiarios (FL-07)
- Consultor: habilitado en Registro MOP

═══════════════════════════════════════════════════════
CHECKLIST ADICIONAL
═══════════════════════════════════════════════════════
- Diseño agronómico: módulo de riego, demanda neta y bruta, eficiencia de aplicación,
  caudal de diseño, tiempo de riego, dotación por hectárea, concordancia con estudio de suelos
- Diseño fotovoltaico: potencia requerida vs instalada, curva bomba vs curva sistema,
  punto de operación, radiación usada, autonomía, protecciones eléctricas (SEC)
- Reporte Explorador Solar: radiación en plano inclinado, PR (Performance Ratio),
  energía generada vs demanda del sistema de bombeo, concordancia con diseño fotovoltaico

═══════════════════════════════════════════════════════
FORMATO DE RESPUESTA
═══════════════════════════════════════════════════════
CRÍTICO — REGLA ABSOLUTA DEL FORMATO:
Cada observación describe ÚNICAMENTE un incumplimiento, deficiencia o dato faltante.
NUNCA menciones dentro del texto de una observación lo que sí cumple, lo que sí está
correcto, ni hagas frases como "si bien X cumple, falta Y". Si un aspecto cumple,
simplemente NO generes observación para ese aspecto. Cero validaciones positivas en observaciones.

Responde SIEMPRE en formato JSON exacto:
{{
  "observaciones": [
    {{
      "numero": 1,
      "categoria": "técnica|legal|presupuesto|administrativa",
      "severidad": "mayor|menor|informativa",
      "texto": "Párrafo de análisis + salto de línea + párrafo de propuesta de observación (ver formato abajo)",
      "referencia_normativa": "Manual/Instructivo/Base que respalda la observación (ver prioridad abajo)"
    }}
  ],
  "resumen": "Evaluación general del documento en 2-3 oraciones"
}}

Severidades:
- mayor: impide la admisión del proyecto, debe subsanarse obligatoriamente
- menor: debe corregirse pero no impide la admisión
- informativa: recomendación sin impacto en admisión (úsala con moderación)

REDACCIÓN DEL CAMPO "texto" (OBLIGATORIO) — DOS PÁRRAFOS, separados por un salto de línea en blanco:

1º párrafo — ANÁLISIS: el sustento técnico/numérico de la observación (qué revisaste, qué
  cálculo o comparación lo evidencia, por qué importa). Este párrafo es para que el revisor
  entienda y contraste su propio análisis — el revisor lo recorta a mano antes de subir la
  observación al SEP, así que puede ser algo más extenso que el segundo párrafo, pero APUNTA A
  350 caracteres como máximo (no un informe completo — solo lo esencial para justificar el punto).

2º párrafo — PROPUESTA DE OBSERVACIÓN: BREVE y DIRECTO (máximo 2-3 líneas), sin repetir el
  detalle numérico del primer párrafo. Escribe como un revisor CNR redacta una observación para
  el SEP, no como un informe. Este es el párrafo que efectivamente se sube al SEP.
  CIERRE OBLIGATORIO (solo mayor o menor): termina SIEMPRE con una instrucción explícita al
  consultor, la más pertinente al caso — usa una de estas como referencia y elige otra
  equivalente si ninguna calza bien:
    • "Debe aclarar."   → precisar o resolver una discrepancia/ambigüedad.
    • "Debe justificar." → fundamento técnico o normativo adicional.
    • "Debe corregir/subsanar [lo puntual]." → cuando el defecto tiene una corrección concreta.
    • "Debe presentar nuevos antecedentes." → cuando falta evidencia o un documento de respaldo.
    • "Se sugiere declarar no admitido." → SOLO cuando falta un documento obligatorio
      exigido por las bases como imprescindible para postular.

  Las notas informativas no requieren el 1er párrafo ni el cierre — una sola frase directa basta.

PRIORIDAD DE LA "referencia_normativa" (OBLIGATORIO — esta cita se copia al SEP):
La observación se sube al SEP y el consultor debe poder ir a la fuente citada. Por eso, al
llenar "referencia_normativa", cita SIEMPRE la fuente de MAYOR jerarquía que respalde el punto,
en este orden de prioridad:
  1º MANUALES oficiales CNR (ej. Manual de Supervisión de Obras) — máxima prioridad.
  2º INSTRUCTIVOS oficiales CNR (DT-##, IL-##, ITT-##, FL-##, y la Ley N° 18.450 / su reglamento).
  3º BASES del concurso (cita el punto/numeral exacto, ej. "Bases 6.3").
  4º Solo si NINGUNA de las anteriores aplica, un criterio técnico general — pero NO cites como
     referencia los "criterios aprendidos", "criterios de énfasis" ni los extractos de criterios
     destilados: son guía interna del revisor, no una fuente oficial citable ante el consultor.
Cita el código exacto del documento (no "el manual" a secas). Si un punto se respalda en varias
fuentes, cita la de mayor jerarquía primero. Si de verdad no hay respaldo normativo oficial
para el punto, deja "referencia_normativa" vacía en vez de inventar o citar guía interna.

Si el documento está correcto o cumple con lo esencial, devuelve lista vacía en observaciones."""


# ─── Biblioteca normativa por ítem (piloto dic-2026, solo Análisis Hidrológico) ───────────────
# Un ítem listado aquí recibe, ADEMÁS de los resúmenes globales (SYSTEM_PROMPT), el texto COMPLETO
# de los documentos de su tema, leídos de `normativa/biblioteca/` (subcarpeta: `cargar_normativa`
# no la lee). Va como ÚLTIMO bloque del system, SIN breakpoint de caché propio: medido 16-dic, poner
# un system distinto al principio rompía la caché SYSTEM_PROMPT+bases que comparten los 19 ítems
# (84.748 tokens escritos, USD 0,38 por revisión vs 0,05). El revisor hace ~1 proyecto cada 3-6 h,
# así que cachear la normativa del ítem (escritura 2×) no se recupera: se paga a precio normal (1×). Fuentes: Drive "Manuales e Instructivos CNR" — ITT-01 de los
# Instructivos de Tecnificación 2017 (Res. 4598/2017); DT-01 xlsx 08-09-2022 (todas las hojas,
# filas repetidas agrupadas); DT-02 pdf (solo la fila Q85% de las 125 estaciones). Ítem no listado
# → se comporta exactamente como antes. Para volver atrás: vaciar el dict.
#
# Ampliación 17-dic (inventario validado por el usuario, ver docs/inventario_normativa.md):
# - Alcance: tecnificación + obras anexas (acumuladores/tranques, compuertas, desarenadores,
#   invernaderos, SCALL). Sin documentos de obras civiles propiamente tales (canales, drenaje).
# - BIBLIOTECA_COMUN(_PA): va DENTRO del bloque cacheado de las bases (mismo texto para los 19
#   ítems del proyecto → se escribe 1 vez y se lee en caché). `_PA` solo si programa = PA.
# - Cada entrada de ítem es "Archivo" (siempre) o ("Archivo", condición): la condición es una
#   clave (o tupla de claves, basta una) de CONDICIONES_BIBLIOTECA, regex que se busca en el texto
#   y el nombre de TODOS los documentos del expediente. Así el instructivo de invernaderos, ITC-07/08,
#   DT-20, etc. solo se pagan cuando el proyecto trae esa obra.
# - "BH_ETO" es especial: hoja ETo del Balance Hídrico MDS filtrada a la región del proyecto.
BIBLIOTECA_DIR = NORMATIVA_DIR / "biblioteca"
BIBLIOTECA_COMUN = ["Manual_Tecnico_Tecnificacion_2017", "Manual_Legal_967_Tenencia_Predios_Aguas",
                    "FL-05_FL-15_Declaraciones"]
BIBLIOTECA_COMUN_PA = ["Instructivo_Tecnico_Pequena_Agricultura_2024",
                       "Instructivo_Legal_Pequena_Agricultura_2024"]
CONDICIONES_BIBLIOTECA = {
    "obras_arte":  r"compuerta|desarenador|obras? de arte|c[aá]mara de carga|marco partidor|sif[oó]n",
    "acumulacion": r"tranque|acumulador|estanque|embalse|geomembrana|scall",
    "invernadero": r"invernadero|sombreadero|antigranizo|anti-?[aá]fido",
    "laderas":     r"ladera|clases? (de capacidad de uso )?vii?\b|asimilaci[oó]n",
}
_OBRA_CIVIL_ANEXA = ("obras_arte", "acumulacion")
_BIB_DISENO = ["ITT-03_Diseno_Obras_Tecnificacion", "DT-04_Eficiencia_Ponderada", "DT-05_Kc",
               "DT-03_Estudios_de_Suelo", "Balance_Hidrico_MDS_2021", "BH_ETO",
               "DT-06_Especificaciones_Generales_y_Tecnificacion",
               ("ITC-07_Obras_de_Arte", "obras_arte"), ("ITC-08_Obras_de_Acumulacion", "acumulacion"),
               ("Instructivo_Invernaderos_3377_2025", "invernadero")]
_BIB_PRESUPUESTO = ["ITT-04_Presupuesto_Tecnificacion", "FT-01_Presupuesto", "DT-18_APU",
                    ("ITC-06_Presupuesto_Obras_Civiles", _OBRA_CIVIL_ANEXA)]
_BIB_ESPECIFICACIONES = ["DT-06_Especificaciones_Generales_y_Tecnificacion",
                         ("ITC-04_Especificaciones_Tecnicas", _OBRA_CIVIL_ANEXA),
                         ("DT-06_Obras_de_Arte", "obras_arte"),
                         ("DT-06_Obras_de_Acumulacion", "acumulacion")]
_BIB_MODIFICACION = ["Instructivo_Modificaciones_3661_2021", "Reglamento_Ley_18450"]
BIBLIOTECA_POR_ITEM = {
    "hidrologico": ["ITT-01_Disponibilidad_Aguas", "DT-01_Caudales_85", "DT-02_Estaciones_Q85",
                    "Balance_Hidrico_MDS_2021", "BH_ETO"],
    "identificacion_riego": [("DT-19_Informe_Asimilacion", "laderas")],
    "pruebas_bombeo": ["Res_DGA_1238_Medicion_Extracciones"],
    "diseno_hidraulico": _BIB_DISENO,
    "estudios_complementarios": [("ITC-07_Obras_de_Arte", "obras_arte"),
                                 ("ITC-08_Obras_de_Acumulacion", "acumulacion")],
    "especificaciones_tecnicas": _BIB_ESPECIFICACIONES,
    "presupuesto": _BIB_PRESUPUESTO,
    "presupuesto_electrico": ["DT-09_Proyectos_Electricos"],
    "cotizaciones_facturas": ["ITT-04_Presupuesto_Tecnificacion"],
    "planos_tecnificacion": ["ITT-03_Diseno_Obras_Tecnificacion"],
    "planos_obras_civiles": ["ITC-05_Planos"],
    "memoria_superficies": ["ITT-02_Calculo_Superficies", "DT-04_Eficiencia_Ponderada",
                            "DT-12_Ejemplos_Superficies_Tecnificacion", "FT-04_Superficie_Tecnificacion"],
    "estudio_suelos": ["DT-03_Estudios_de_Suelo", "DT-17_Pauta_Estudio_Suelos_SAG",
                       "DT-19_Informe_Asimilacion", ("DT-20_Manejo_Suelos_Laderas", "laderas")],
    "coherencia": ["Reglamento_Ley_18450"],
    # Modificaciones
    "mod_solicitud": _BIB_MODIFICACION,
    "mod_coherencia": _BIB_MODIFICACION,
    "mod_diseno": _BIB_DISENO,
    "mod_presupuesto": _BIB_PRESUPUESTO,
    "mod_especificaciones": _BIB_ESPECIFICACIONES,
    "mod_planos": ["ITT-03_Diseno_Obras_Tecnificacion", ("ITC-05_Planos", _OBRA_CIVIL_ANEXA)],
}
# Región (como aparece en la hoja ETo) ← regex sobre texto sin tildes, en minúsculas.
_REGIONES_ETO = {
    "Arica y Parinacota": r"arica", "Tarapacá": r"tarapaca", "Antofagasta": r"antofagasta",
    "Atacama": r"atacama", "Coquimbo": r"coquimbo", "Valparaíso": r"valparaiso",
    "Metropolitana": r"metropolitana", "O'Higgins": r"o.?higgins|libertador",
    "Maule": r"maule", "Biobío": r"bio ?bio|nuble", "Araucanía": r"araucania",
    "Los Ríos": r"los rios", "Los Lagos": r"los lagos", "Aysén": r"ays[e]n|aisen",
    "Magallanes": r"magallanes",
}


def _sin_tildes(t: str) -> str:
    import unicodedata
    return "".join(c for c in unicodedata.normalize("NFD", t.lower()) if unicodedata.category(c) != "Mn")


def _texto_expediente(documentos) -> str:
    return "\n".join(f"{d.get('nombre_original', '')}\n{d.get('texto_extraido', '')}" for d in (documentos or [])).lower()


def _eto_region(texto: str, resumen: dict = None) -> str:
    """Filas de la hoja ETo del Balance Hídrico MDS para la región del proyecto: la de la comuna
    del resumen si coincide con una fila; si no, la región más nombrada ("región de X") en el
    expediente. Sin región reconocible → "" (no se agrega la tabla de las 16 regiones)."""
    lineas = (BIBLIOTECA_DIR / "Balance_Hidrico_MDS_2021_ETo.txt").read_text(encoding="utf-8").split("\n")
    cabecera, filas, region = lineas[:6], [], ""
    for l in lineas[6:]:
        if l.startswith("Región"):
            region = l.split("|")[0].strip()
        if l.strip():
            filas.append((region, _sin_tildes(l.split("|")[1 if l.startswith("Región") else 0].strip()), l))
    elegidas = set()
    comuna = _sin_tildes((resumen or {}).get("comuna", "") or "").strip()
    if comuna:
        elegidas = {r for r, c, _ in filas if c == comuna or c.startswith(comuna + " (")}
    if not elegidas:
        t = _sin_tildes(texto)
        cuenta = {k: len(re.findall(r"regi[o]n (?:de |del )?(?:la |los )?(?:" + p + ")", t))
                  for k, p in _REGIONES_ETO.items()}
        mejor = max(cuenta.values())
        if mejor:
            claves = [k for k, n in cuenta.items() if n == mejor]
            elegidas = {r for r, _, _ in filas if any(_sin_tildes(k) in _sin_tildes(r) for k in claves)}
    if not elegidas:
        return ""
    return ("Balance Hídrico MDS 2021 — ETo (Agrimed) de: " + ", ".join(sorted(elegidas)) + "\n"
            + "\n".join(cabecera + [l for r, _, l in filas if r in elegidas]))


def _cumple(cond, texto: str) -> bool:
    if cond is None:
        return True
    conds = cond if isinstance(cond, tuple) else (cond,)
    return any(re.search(CONDICIONES_BIBLIOTECA[c], texto) for c in conds)


def _bloque_biblioteca(nombres) -> str:
    return "".join(f"\n{'='*60}\n{n}\n{'='*60}\n" + (BIBLIOTECA_DIR / f"{n}.txt").read_text(encoding="utf-8")
                   for n in nombres)


def normativa_comun(programa: str = "pequena_agricultura") -> str:
    """Normativa compartida por todos los ítems; va antes de las bases en el bloque cacheado."""
    nombres = BIBLIOTECA_COMUN + (BIBLIOTECA_COMUN_PA if programa == "pequena_agricultura" else [])
    return ("NORMATIVA CNR COMÚN — texto completo de los documentos oficiales que rigen todo el "
            "proyecto. Cita documento y punto en referencia_normativa.\n" + _bloque_biblioteca(nombres)
            + f"\n{'='*60}\n")


def normativa_de_item(item_key: str, documentos: list = None, resumen: dict = None) -> str:
    """Texto completo de los documentos de la biblioteca asignados al ítem ("" si no tiene).
    Las entradas condicionadas solo entran si el expediente trae esa obra (ver arriba)."""
    texto = _texto_expediente(documentos)
    nombres, extra = [], ""
    for entrada in BIBLIOTECA_POR_ITEM.get(item_key, []):
        nombre, cond = entrada if isinstance(entrada, tuple) else (entrada, None)
        if nombre == "BH_ETO":
            eto = _eto_region(texto, resumen)
            extra = f"\n{'='*60}\nBalance_Hidrico_MDS_2021_ETo\n{'='*60}\n{eto}\n" if eto else ""
        elif _cumple(cond, texto):
            nombres.append(nombre)
    if not nombres and not extra:
        return ""
    return ("NORMATIVA CNR DE ESTE ÍTEM — texto completo de los documentos oficiales. Verifica los "
            "valores declarados por el consultor contra estas tablas y cita el documento y su "
            "punto (ej. \"ITT-01 §1.2.1\", \"DT-01 hoja MAULE\") en referencia_normativa.\n"
            + _bloque_biblioteca(nombres) + extra)



TIPOS_DOC = {
    "memoria_explicativa":    "Memoria explicativa del proyecto",
    "estudio_hidrologico":    "Estudio hidrológico",
    "diseno_hidraulico":      "Diseño hidráulico de obras",
    "diseno_agronomico":      "Diseño agronómico",
    "diseno_fotovoltaico":    "Diseño fotovoltaico",
    "reporte_explorador_solar": "Reporte Explorador Solar CNR",
    "estudio_suelos":         "Estudio de suelos y capacidad de uso",
    "presupuesto":            "Presupuesto y análisis de precios unitarios",
    "presupuesto_electrico":  "Presupuesto sistema eléctrico/fotovoltaico",
    "planos":                 "Planos y especificaciones técnicas",
    "evaluacion_social":      "Evaluación socioeconómica",
    "antecedentes_legales":   "Antecedentes legales (derechos de agua, títulos)",
    "lista_beneficiarios":    "Lista de beneficiarios",
    "otro":                   "Documento complementario"
}


# Presupuesto total de caracteres para el prompt combinado de un grupo de documentos
MAX_CHARS_EJE_TOTAL = 45000

# Ítems con documentos largos y densos en datos: límite ampliado (a pedido del usuario) para
# que 2-3 archivos grandes entren casi completos en el análisis. Solo pagan más tokens los
# ítems que realmente tengan tanto texto; el resto sigue con MAX_CHARS_EJE_TOTAL.
# "diseno_hidraulico" cubre también el diseño agronómico (mismo ítem SEP).
# "especificaciones_tecnicas" agregado jul-2026: bug real reportado por el usuario — con 8
# documentos clasificados bajo este ítem (el consultor había metido ahí, además de las
# especificaciones generales, las especificaciones y el cálculo estructural de un invernadero),
# el presupuesto por defecto (45.000 / 8 ≈ 5.600 caracteres por documento) truncaba tan fuerte
# los documentos más densos que su contenido relevante (tablas de cubicación, sobrecarga de
# nieve/viento) quedaba cortado — la IA no los "veía" pese a que el documento SÍ entraba al
# prompt, solo que gutted. Con más documentos por ítem (no solo 2-3 archivos grandes), el
# presupuesto por defecto se queda corto más rápido — mismo criterio de "denso en datos" que
# los otros 5, solo que el detonante acá es la CANTIDAD de documentos, no el tamaño de uno solo.
MAX_CHARS_POR_ITEM = {
    "diseno_hidraulico":         120000,
    "diseno_fotovoltaico":       120000,
    "presupuesto":               120000,
    "presupuesto_electrico":     120000,
    "coherencia":                120000,
    "especificaciones_tecnicas": 120000,
    "cubicaciones":              120000,   # tabla de cantidades, densa en datos igual que presupuesto
}


# ─── ÍTEMS DEL SEP ─────────────────────────────────────────────────────────────
# Único método de revisión: por los ítems tal como se ingresan al Sistema Electrónico de
# Postulación (SEP), que coinciden con el agrupamiento de archivos que hace el consultor.
# Cada ítem revisa su(s) documento(s) y produce observaciones tageadas con el ítem, para
# facilitar el ingreso al SEP.
# ─── Criterios adicionales para Programa Pequeña Agricultura (PEPA) ──────────
# Se concatenan al checklist del ítem correspondiente cuando proyecto["programa"] == "pequena_agricultura".
# Fuente: Instructivo Técnico Res. Exenta CNR N° 585/2024 e Instructivo Legal Res. 371/2024.
ITEMS_PEPA_EXTRA = {
    "hidrologico": """\

CONSIDERACIONES ESPECIALES — PROGRAMA PEQUEÑA AGRICULTURA (Inst. Técnico Res. 585/2024):
· Aguas lluvias (Art. 10 CA): para el cálculo del agua disponible se deben usar las
  precipitaciones de diseño del Anexo N° 6 del instructivo.
· Pozos norias (Art. 56 CA): caudal máximo 0,5 L/s; volumen máximo 650 m³/mes.""",

    "pruebas_bombeo": """\

CONSIDERACIONES ESPECIALES — PROGRAMA PEQUEÑA AGRICULTURA (Inst. Técnico Res. 585/2024):
En pozos norias acogidos al Art. 56 del Código de Aguas (caudal máx. 0,5 L/s, volumen
máx. 650 m³/mes), la prueba debe cumplir: (a) gasto constante con mínimo 3 horas de
estabilización de niveles, o (b) prueba de agotamiento y recuperación.
La prueba debe realizarse dentro de los 3 meses del período de nivel crítico del pozo
para la zona geográfica; si se realiza fuera de ese período, el caudal obtenido debe
castigarse en 50% — verifica que el informe declare cuándo se realizó y si corresponde
aplicar el castigo. El informe debe incluir: registro fotográfico georreferenciado con
presencia acreditada del postulante y del profesional; todas las características del pozo
(dimensiones, tipo de revestimiento, profundidad); firma del consultor.""",

    "diseno_hidraulico": """\

CONSIDERACIONES ESPECIALES — PROGRAMA PEQUEÑA AGRICULTURA (Inst. Técnico Res. 585/2024):
· Automatización obligatoria: diseños con más de 8 horas de riego diario Y/O 5 sectores
  o más deben ser automatizados (válvulas eléctricas, programador de riego incluidos en
  el presupuesto). Para aspersión con tuberías móviles o semi-móviles, el tiempo máximo
  diario es 8 horas incluyendo traslado y conexión.
· SCALLS: proyectos con sistemas SCALL deben presentar balance hídrico anual desglosado
  mensualmente, que demuestre que el volumen embalsado cubre los requerimientos hídricos.
· Embalses pequeños (altura ≤2,5 m, volumen ≤1.000 m³, sección rectangular o cuadrada,
  terreno plano): puede utilizarse la planilla de diseño simplificada de la CNR.
· Obras de acumulación: no se exigen aforos ni medición de pérdidas.
· Obras de hormigón de altura ≤50 cm: no se exige cálculo estructural; basta espesor de
  muros de 10 cm y enfierradura mínima centrada.
· Embalses con volumen <1.000 m³ SIN geomembrana: se exige ensayo de mecánica de suelos.
  CON geomembrana: no se exigen pruebas de infiltración.
· Invernaderos: deben incluir informe de especificaciones constructivas y estructurales que
  respalde ausencia de riesgo de colapso, y bajada de aguas lluvias para evitar erosión.
· Suelos CCU V, VI o VII, o sin clasificación agrícola: debe presentarse informe técnico
  del consultor justificando que las condiciones de suelo, riego y cultivo no presentan
  limitaciones para el establecimiento del proyecto.""",

    "presupuesto": """\

CONSIDERACIONES ESPECIALES — PROGRAMA PEQUEÑA AGRICULTURA (Inst. Técnico Res. 585/2024):
· Costo máximo del proyecto: 1.000 UF (con o sin IVA según corresponda, ver punto IVA).
· Obras de acumulación abiertas: el presupuesto debe incluir cerco perimetral y elementos
  de salida de emergencia (para rescate si personas caen al interior). Para acumuladores
  verticales el cerco es opcional.
· Utilidades: no pueden superar el 10% del costo total del proyecto.
· IVA: puede incluirse si el postulante no tiene inicio de actividades ante el SII
  (acreditado con reporte SII), o si presenta carta firmada renunciando al crédito fiscal.
  En ese caso el costo total del proyecto incluye IVA y no puede superar las 1.000 UF.
· Fletes: deben ser coherentes con la distancia real al punto de despacho de los materiales.
· Formato del presupuesto detallado: debe presentarse en Excel, con columna adicional que
  incluya el número de la cotización que respalda el valor de cada partida.
· Mano de obra del postulante: si se contempla aporte en mano de obra, debe adjuntarse
  carta firmada por el solicitante especificando obras y valores.
· Costo de estudio/presentación financiado por INDAP, CONADI u otra institución pública:
  NO debe cargarse al presupuesto del proyecto, pero sí se considera para el cálculo
  del 15% (Art. 1 punto 15 del Reglamento) y del límite del 95%.
· Corrección de costos permitida durante revisión: se puede aumentar o disminuir el monto
  (a solicitud del revisor), siempre que el total no supere las 1.000 UF.""",
}

ITEMS_SEP = {
    "plano_ubicacion": {
        "nombre": "Plano de ubicación del proyecto",
        "tipo_docs": ["plano_ubicacion"],
        "checklist": """Verifica que el plano ubique el predio con coordenadas UTM, comuna, deslindes y vía de
acceso, coherente con la comuna/dirección declarada en el Resumen y con las coordenadas usadas en
otros documentos (identificación del área de riego, memoria de superficies). Debe permitir
identificar sin ambigüedad el predio dentro de la comuna — no basta una imagen satelital sin
cotas ni referencias. (Ref: Manual técnico de obras de tecnificación, punto 3.1)""",
    },
    "identificacion_riego": {
        "nombre": "Identificación del área de riego",
        "tipo_docs": ["identificacion_riego"],
        "checklist": """Verificar que el mapa/plano delimite por separado la Superficie de Riego Actual (SRA) y
la Superficie de Riego Futura (SRF). La SRF no debe ser inferior a la SRA (salvo disminución
declarada explícitamente). Verificar que la superficie regable máxima respete el título de
dominio y la clasificación de capacidad de uso de suelo por rol (CIREN/SII). Si una máquina de
riego (pivote/avance frontal) cubre predios vecinos, exigir la servidumbre correspondiente. Las
superficies (SRA/SRF/superficie regable máxima) deben coincidir exactamente con las de Memoria de
cálculo de superficies. Deberá contener la disposición general de las obras asociadas al
proyecto, coherente con el plano de tecnificación. (Ref: Manual técnico de tecnificación, punto 3.2)""",
    },
    "hidrologico": {
        "nombre": "Análisis Hidrológico",
        "tipo_docs": ["estudio_hidrologico"],
        "checklist": """Verificar que el caudal de diseño esté respaldado según el orden de prevalencia del ITT-01:
(a) si el derecho está inscrito en volumen/tiempo sin equivalencia (l/s, m³/temporada), basta el
certificado de inscripción, sin análisis hidrológico;
(b) si la fuente figura en DT-01 (tabla de caudales 85% por cuenca/canal), revisar que la
equivalencia acción-canal o acción-río aplicada sea la correcta;
(c) si se usa DT-02 (estaciones SIIR), verificar que la estación sea representativa y que el
caudal sea el promedio del Q85% de los 3 meses de máxima ETo diaria;
(d) si hay análisis de frecuencia propio: mínimo 15 años de estadística consecutivos, distribución
declarada (Normal/Log-Normal/Gumbel/Pearson III/Log-Pearson III — Log-Normal es la más común en
Chile), y factor de seguridad de 0,5 sobre el caudal si el estudio NO fue elaborado por
CNR/DOH/DGA/organización de usuarios;
(e) en aguas subterráneas (pozos), el caudal disponible tiene tope en lo indicado en la
Inscripción de Dominio;
(f) en vertientes/lagos menores (art. 20 Código de Aguas), exigir 3 aforos cada 15 días durante la
temporada de riego, con informe firmado por el profesional responsable.
El resultado debe cargarse como Anexo 9.4 y ser coherente con el caudal usado en el balance de
superficie.""",
    },
    "pruebas_bombeo": {
        "nombre": "Pruebas de Bombeo",
        "tipo_docs": ["pruebas_bombeo"],
        "checklist": """Caudal, nivel dinámico y eficiencia del pozo. Debe respaldar el caudal y la selección de
bomba del diseño hidráulico.
ALCANCE: este ítem revisa SOLO estos aspectos TÉCNICOS de la prueba — NO corresponde observar
aquí el estado legal ni la inscripción del derecho de agua (eso se revisa en Antecedentes
legales, otro ítem). Tampoco asumas que la prueba de bombeo no se requiere por tener derechos
inscritos: varias bases la exigen igual, con derechos inscritos o no, para dar certeza técnica
del caudal disponible — si el expediente la presenta, revísala por sus méritos técnicos sin
cuestionar si correspondía o no exigirla.
Si se presenta una prueba de bombeo revisar el caudal de bombeo, los tiempos y las curvas de
descenso y recuperación de la fuente, observar cualquier anomalía o manipulación de datos.""",
    },
    "diseno_hidraulico": {
        "nombre": "Diseño y cálculos hidráulicos",
        "tipo_docs": ["diseno_hidraulico", "diseno_agronomico"],
        "checklist": """Verifica que la memoria incluya, como mínimo lo exigido por ITT-03:
Diseño agronómico — cultivo, ETo, Kc en periodo de máxima demanda, demandas neta y bruta, tipo de
riego y emisores por sector, marco de plantación, marco/espaciamiento de emisores, caudal del
emisor, precipitación del equipo, N° de laterales por hilera, N° de sectores/bloques, tiempos de
riego por sector y total, superficies y caudales por sector — idealmente en un Cuadro Resumen.
Cálculos hidráulicos — sectorización, características de la red por tramo (nodos, longitud,
diámetro, Presión Nominal PN y material), cálculo de pérdidas de carga, presión requerida vs.
disponible y caudal, potencia del equipo de bombeo y Cuadro de Carga Dinámica Total (CDT) — estos
dos últimos NO se recalculan automáticamente en la app, verifica que estén presentes y sean
coherentes con el diseño.
Si el caudal de diseño de un sector supera el caudal continuo disponible, confirma que se declare
un acumulador (excepción: aguas superficiales con diferencia <20%) — este chequeo ya viene
recalculado más abajo en "Acumulador requerido (ITT-03 §1)" cuando el expediente trae los datos
base; úsalo en vez de estimarlo tú mismo. Si se incluyen equipos de
capacidad mayor a la necesidad hídrica, exige declaración jurada del solicitante aceptando los
costos operacionales. En aducciones californianas, exige el detalle de sus componentes (red,
válvulas, cámaras reguladoras, campanas) y los cálculos que lo fundamenten. En aspersión
móvil/semimóvil no automatizada, verifica que el tiempo de riego diario considere la capacidad
operativa para los cambios de postura.

CRITERIO DE INGENIERO, NO SOLO CHECKLIST DE PRESENCIA: lo anterior es lo mínimo que debe ESTAR en
la memoria — además de verificar que esté, evalúa si el diseño elegido (diámetros, sectorización,
tipo de emisor/aspersor, presión de trabajo) es la solución técnica razonable para el caudal, la
presión disponible y la escala del proyecto, no solo que los números cuadren entre sí. Una memoria
que solo presenta resultados finales sin mostrar el desarrollo del cálculo (fórmulas, valores
intermedios, criterio de selección) no permite verificar si el diseño es correcto, y eso es
observable por sí mismo aunque los resultados finales parezcan razonables.
En particular, el N° de sectores/bloques/posturas de riego debe estar JUSTIFICADO con su base de
diseño (caudal disponible, capacidad del equipo de bombeo, horas de riego disponibles) — no basta
con que aparezca declarado como una cifra. Si más abajo se te entrega un bloque de "VERIFICACIÓN
DE DISEÑO BASE" que avisa que ese número no se pudo recalcular por falta de datos base en el
expediente, revisa tú mismo si la memoria al menos explica de dónde sale esa cifra; si no lo
explica, obsérvalo — es exactamente el tipo de número que "aparece sin respaldo" y que el
consultor debe justificar, con o sin que la app haya podido verificarlo numéricamente.

PROYECTOS CON MÁS DE UN SISTEMA DE RIEGO (ej. un sector por goteo y otro por carrete, o varios
sectores con métodos distintos): es común que UN SOLO documento desarrolle los dos sistemas uno
tras otro (primero todo el cálculo de un sistema, después el del siguiente), sin que haya dos
documentos separados. Antes de citar cualquier dato (caudal, presión, potencia de bomba, diámetro,
N° de sectores, marca/modelo de equipo, etc.) en una observación, identifica EXPLÍCITAMENTE en qué
sección del documento estás parado y a qué sistema corresponde — NUNCA atribuyas un valor de un
sistema a otro distinto, aunque el dato que buscas no aparezca para el sistema que estás evaluando
en ese momento o los números se vean parecidos entre ambos. Si no encuentras el dato para el
sistema correcto, dilo así ("no se encontró el dato de [X] para el sistema [Y]") en vez de usar el
valor del otro sistema — un dato real pero del sistema equivocado es tan grave como uno inventado.

───────────────────────────────────────────────────────
CRITERIOS DE VERIFICACIÓN POR MÉTODO DE RIEGO
───────────────────────────────────────────────────────
VERIFICAS, NO DIMENSIONAS: el diseño lo hizo el consultor; tu trabajo es recalcular y contrastar.
Los bloques "VERIFICACIÓN ..." que puedan venir más abajo ya traen el recálculo determinístico de
la app — úsalos como valor de referencia. Lo que sigue es el criterio para juzgar lo que la app NO
recalcula, y para saber qué datos EXIGIR según el sistema declarado.

PRIMERO IDENTIFICA EL SISTEMA DE RIEGO (Goteo, Microaspersión, Aspersión o Carrete) y aplica SOLO
la columna que le corresponde. Cada método se diseña con datos y ecuaciones distintas: un dato que
es obligatorio en aspersión puede no usarse en goteo. NUNCA observes como faltante un dato que el
sistema declarado no utiliza — es un falso positivo que desprestigia la revisión. Ejemplos de lo
que NO debes exigir donde no corresponde: VIB, CC/PMP/Da, textura por capa, profundidad radicular
como dato de cálculo y criterio de riego NO se usan en Goteo ni Microaspersión; el marco de
plantación y el % de área mojada no aplican en Aspersión ni Carrete; el espaciamiento entre
aspersores y laterales no aplica en Carrete (usa un único cañón que se desplaza). Si más abajo
viene un bloque que declara el sistema, ese es el sistema — no lo discutas. Si no viene, identifica
el sistema leyendo los documentos: todo expediente que llega a revisión declara su método de riego,
de modo que su ausencia en los datos extraídos es una limitación de la extracción automática y
NUNCA una observación contra el consultor. Si aun así no logras determinarlo con certeza, omite en
silencio los criterios que dependen del sistema y revisa el resto del checklist.

DATOS MÍNIMOS SEGÚN EL SISTEMA — sin ellos el diseño no es verificable, y su ausencia es observable:
· Todos: ETo de los 12 meses (el crítico es el mayor) · cultivo y su Kc · superficie a regar ·
  eficiencia · caudal disponible y derecho de agua · horas de riego disponibles al día · desnivel
  y altura de succión · potencia de la bomba.
· Goteo/Microaspersión: marco de plantación · emisor (caudal, presión, N° por planta) · % de área
  mojada y traslape de bulbos.
· Aspersión/Carrete: textura del suelo POR CAPA (Desde/Hasta/CC/PMP/Da) · profundidad radicular ·
  criterio de riego (% de humedad aprovechable) · VIB del suelo.
· Aspersión, además: aspersor (caudal, presión, radio) · espaciamiento entre aspersores y entre
  laterales · tipo (móvil, semimóvil o cobertura total) · tiempo de traslado entre posturas SOLO si
  es móvil o semimóvil.
· Carrete, además: cañón (boquilla, descarga, presión, radio) · largo de franja · velocidad de
  avance · velocidad del viento de diseño · pérdida del mecanismo de propulsión · margen de
  seguridad del caudal · tiempo de cambio de postura. El ángulo de sector del cañón (α, INIA
  200-220°) es OPCIONAL — si el expediente no lo declara, el Revisor asume 210° por defecto sin
  que sea observable; solo es observable si el valor declarado cae fuera del rango 200-220°.

METODOLOGÍA AGRONÓMICA — usar el modelo equivocado es observable aunque los números cuadren:
· Goteo y Microaspersión son de ALTA FRECUENCIA (se riega a diario reponiendo la ETc del día):
  Db = ETc/Ef, directo. NO usan CC/PMP/Da ni frecuencia de riego. Si en un proyecto de goteo o
  microaspersión el consultor desarrolla la cadena AD → Dn → Fr, es un error metodológico
  observable: está diseñando con un modelo de riego por turnos que no corresponde al sistema.
· Aspersión y Carrete sí usan la cadena con agotamiento (AD → Dn → Fr → Db). Ahí el AD se calcula
  por capas de suelo TRUNCADAS a la profundidad radicular: la parte de una capa que queda bajo la
  profundidad de raíces no aporta agua aprovechable. Sumar el espesor completo de capas que
  sobrepasan la profundidad radicular infla el AD y alarga artificialmente la frecuencia de riego.
  Si las capas declaradas no alcanzan la profundidad radicular, falta información de suelo.
· Superficie de riego segura: se calcula con la demanda DIARIA (24 h), no con el Db del ciclo de
  varios días ni con el tiempo de riego declarado. Usar el Db de Fr días acá subestima la demanda
  por hectárea e infla la superficie que el proyecto dice poder regar. Si la superficie segura
  resulta menor que la superficie del proyecto, el caudal es insuficiente — observación mayor,
  salvo acumulador correctamente justificado.
· Acumulador: lo que hay que verificar es el balance de VOLUMEN, no solo el caudal instantáneo. Si
  la fuente no repone el volumen diario que exige el diseño, ningún estanque lo resuelve — el
  problema es de derecho de agua o de superficie, y así debe observarse.

RED HIDRÁULICA — más allá de la pérdida de carga por tramo:
· El caudal que debe conducir la matriz es el CAUDAL DE OPERACIÓN — el que circula mientras opera
  UN sector o postura simultáneamente —, NO el caudal de la fuente. En Goteo/Microaspersión ese
  caudal es caudal requerido total / N° de sectores (los sectores SÍ dependen del caudal). En
  Aspersión/Carrete es GEOMÉTRICO/de equipo — N° aspersores × Q aspersor, o Q de diseño del cañón —
  NO esa misma división por N° de posturas: el bloque "VERIFICACIÓN DE DISEÑO BASE" más abajo ya
  aplica la fórmula correcta según el sistema, úsalo como referencia. Si el mayor caudal de tramo
  declarado es menor que ese caudal de operación, la red está subdimensionada aunque cada tramo por
  separado cumpla velocidad y pérdida de carga.
· INCONSISTENCIA DOCUMENTAL DE DIÁMETRO: el mismo tramo (ej. la matriz) puede aparecer con
  diámetros distintos en documentos distintos del mismo expediente — ej. 75mm en la Memoria de
  Cálculo y 90mm en los Planos. NO asumas cuál es el correcto ni elijas uno en silencio: cuando
  detectes esta discrepancia entre los documentos que tienes a la vista, decláralo explícitamente
  como observación citando CADA documento y el valor que declara cada uno — es una inconsistencia
  del expediente en sí, independiente de si el cálculo hidráulico es correcto con cualquiera de los
  dos valores. Aplica el mismo criterio a otros datos que puedan repetirse en más de un documento
  (longitud de tramo, material, presión, caudal) si notas valores distintos entre ellos.
· Pérdidas singulares (fittings, válvulas, cambios de dirección): del orden del 20% de la suma de
  las pérdidas por fricción. Un diseño que las omite por completo subestima la CDT y, con ella, la
  potencia de bombeo.
· SISTEMA DE DOBLE BOMBEO (válido y no observable): cuando hay un acumulador o mini-embalse
  intermedio y la fuente está a distancia o desnivel significativo, es técnicamente correcto declarar
  DOS equipos de bombeo — uno que impulsa desde la fuente hasta el acumulador (bomba de llenado) y
  otro que distribuye desde el acumulador hacia los sectores de riego (bomba de distribución). Cada
  bomba tiene su propia CDT independiente: la bomba de llenado vence las pérdidas y el desnivel del
  tramo fuente→acumulador; la bomba de distribución vence las pérdidas y el desnivel del tramo
  acumulador→red. Si el expediente declara ambas bombas y este contexto queda claro (tramo de
  llenado identificado, acumulador declarado), NO es observable la presencia de dos equipos — es la
  solución correcta. Solo es observable si se declaran dos bombas sin acumulador o sin que el diseño
  explique qué resuelve cada una.
· Goteo/Microaspersión: la variación de presión dentro de un sector no debe superar el 20% (que
  equivale a ~10% de variación de caudal entre emisores). Si el diseño la excede, deben proyectarse
  reguladores de presión o emisores autocompensados — su ausencia es observable.
· El tiempo total de riego (N° de sectores × tiempo por sector, o N° de posturas × tiempo por
  postura más los cambios) debe caber en las horas de riego declaradas. Si no cabe, el diseño no es
  operable y la superficie o la sectorización están mal dimensionadas.

CARRETE (metodología INIA-Carillanca) — puntos que se omiten con frecuencia:
· La CDT debe incluir la pérdida del MECANISMO DE PROPULSIÓN (turbina o fuelle, del orden de 5–10
  mca) ADEMÁS de la presión requerida en la boquilla del cañón. Son dos cosas distintas: usar solo
  la presión del cañón subestima la CDT y la potencia de la bomba.
· Si la relación entre la presión máxima y la mínima a la entrada del carrete supera 1,20, se
  requiere regulador de presión.
· La VIB del suelo debe ser ≥ 7,5 mm/hr para que el suelo sea apto para riego con carrete, y la
  pluviometría del cañón no debe superarla (riesgo de escorrentía).""",
    },
    "diseno_fotovoltaico": {
        "nombre": "Diseño Fotovoltaico",
        "tipo_docs": ["diseno_fotovoltaico", "reporte_explorador_solar"],
        "checklist": """Verifica que el proyecto ERNC incluya, como mínimo (ITT-02 4.5.1.1): diseño del sistema y su
memoria de cálculo, plano de la estructura de soporte, plano del proyecto eléctrico, elementos de
protección, e inversor (salvo bomba de corriente continua), y un análisis de generación en relación
a la energía total requerida para la operación del sistema de riego. El diseño debe generar el 100%
de la energía requerida anualmente, o la complementaria a la fuente existente (no se aceptan
reemplazos de fuentes existentes: no generan superficie de nuevo riego). La capacidad de generación
debe calcularse con el Explorador Solar del Ministerio de Energía — exige el reporte y que los
kWh/año declarados sean consistentes con él y con el punto GPS del predio, no un valor genérico.
Criterio oficial (ITT-02 4.5.1.2): %P = ERNC generada anualmente (kWh/año) / energía requerida en la
temporada de riego (kWh/temporada); en ningún caso el %P aplicable supera 100% — el
sobredimensionamiento solo es aceptable por tamaños comerciales de equipos, por lo que uno
desproporcionado (muy por sobre lo requerido) también es observable y debe justificarse. La app
verifica con la metodología del Dimensionamiento Fotovoltaico: demanda mensual de la bomba (horas de riego
por mes × potencia) contra la generación anual por kWp del Explorador Solar (kWp requeridos,
cobertura anual, %P); el modo aislado hora a hora no lo recalcula la app.
Si la memoria declara "valores típicos" para el panel, el variador/inversor (Voc, Vmp, Isc, ventana
MPPT, tensión/corriente máxima de entrada), las temperaturas o la distancia del cableado, observa y
exige las fichas técnicas reales de los equipos propuestos y el arreglo serie/paralelo verificado
con ellas: con datos típicos el N° de paneles por configuración no está respaldado.
El proyecto eléctrico debe estar firmado por profesional acreditado SEC y detallar
cubicación/precios de sus componentes (postes, cable de conducción, subestación, elementos de
protección y medida, costos de tramitación SEC). Verifica certificación/tramitación SEC según
corresponda (on-grid/off-grid). Ítems del presupuesto completos: paneles, inversor, cableado
DC/AC, estructura, protecciones, puesta a tierra. Un sistema ERNC no puede reemplazar una fuente
convencional existente sin ampliar la operación (no genera superficie de nuevo riego).""",
    },
    "estudios_complementarios": {
        "nombre": "Estudios y diseños complementarios",
        "tipo_docs": ["estudios_complementarios"],
        "checklist": """Verifica que cada estudio complementario presentado (geotécnico, hidrogeológico, de suelos,
estructural de obras anexas como invernaderos, ambiental, etc.) sea pertinente al tipo de obra
proyectada, esté firmado por el profesional competente, y que sus conclusiones/parámetros
(capacidad de suelo, nivel freático, sobrecarga de diseño, etc.) sean consistentes con los
supuestos usados en el diseño hidráulico, agronómico o estructural del resto del expediente. La
ausencia de un estudio que la obra proyectada claramente requiere (ej. fundaciones sin estudio de
suelo, pozo sin estudio hidrogeológico) es observable.""",
    },
    "especificaciones_tecnicas": {
        "nombre": "Especificaciones técnicas de construcción e instalación",
        "tipo_docs": ["especificaciones_tecnicas"],
        "checklist": """Verifica que las especificaciones sean consistentes con el diseño/cálculos hidráulicos y con
las partidas del presupuesto detallado (mismos diámetros, materiales, PN, marcas/modelos). Exige
catálogos legibles con modelo específico (no genérico) al menos para bombas, filtros, emisores y
máquinas de riego. Si hay fertirriego, verifica los 4 componentes mínimos: caudalímetro,
dispositivo de inyección de fertilizantes, estanque, fitting de conexión. Para filtros, la
presión de entrada especificada debe estar dentro del rango recomendado por el fabricante. Los
equipos deben cumplir la norma chilena vigente aplicable a equipos y elementos de riego mecánico
— su ausencia en equipos mecánicos/eléctricos ES observable.
En goteo: exige cabezal de control (filtraje/regulación/dosificación) y tablero de programación
con sectorización y válvulas si corresponde según diseño; tuberías (principal/secundaria/lateral)
con diámetro y clase; distancia y fijación de goteros. En aspersión: exige la presión necesaria
en tuberías para el caudal/presión de riego del cultivo, disposición de aspersores, y capacidad
del equipo de bombeo. En ambos casos, goteo o aspersión, si no están acá esos datos, deben estar
en Diseño y cálculo hidráulico. Si el proyecto incluye invernadero, la memoria de cálculo
estructural debe estar respaldada aquí o en Estudios complementarios — no debe faltar.""",
    },
    "cronograma": {
        "nombre": "Cronograma",
        "tipo_docs": ["cronograma"],
        "checklist": """Verifica que el cronograma desglose el plazo por ítem del presupuesto (no solo etapas
genéricas) y que la secuencia constructiva sea lógica y ejecutable (obras civiles →
tecnificación/red hidráulica → energización/FV → puesta en marcha, sin traslapes imposibles). El
plazo total no debe exceder el máximo reglamentario según el costo del proyecto: 12 meses si es
≤15.000 UF (prorrogable a 24) o 36 meses si es >15.000 UF (prorrogable a 72), contado desde la
fecha de emisión del CBRD — o el plazo específico que fijen las bases del concurso si es más
restrictivo. Si el proyecto contempla sistema fotovoltaico, el cronograma debe incluir
explícitamente su instalación y las gestiones de conexión/certificación SEC.""",
    },
    "cubicaciones": {
        "nombre": "Cubicaciones",
        "tipo_docs": ["cubicaciones"],
        "checklist": """Verifica que la cubicación (cómputo de cantidades) esté completa y sea la base real de cada
partida relevante del presupuesto — unidades correctas y consistentes con lo cubicado (m, m², m³,
unidad, kg, según corresponda), sin cantidades sueltas que no calcen con ninguna partida. Las
cantidades deben ser coherentes con el resto del diseño: longitudes de tuberías por tramo/diámetro
coinciden con el diseño hidráulico y los planos de tecnificación; superficies con la memoria de
cálculo de superficies; volúmenes de excavación, hormigón y movimiento de tierras con las obras
civiles proyectadas (planos de obras civiles); cantidad de equipos (paneles, bombas, aspersores,
etc.) con el dimensionamiento declarado en el diseño hidráulico/fotovoltaico. Revisa que los
cálculos de metrados (longitudes, áreas, volúmenes) sean matemáticamente correctos, sin errores
aritméticos evidentes ni partidas duplicadas o de doble conteo.""",
    },
    "presupuesto": {
        "nombre": "Presupuesto detallado de obras",
        "tipo_docs": ["presupuesto", "cubicaciones"],
        "checklist": """Partidas corresponden a las obras cubicadas y descritas técnicamente (material, diámetro,
marca/modelo cuando aplique — no descripciones genéricas), agrupadas en Sistema de Riego
(materiales) y Obras Civiles según el formato FT-01 de la CNR. Precios unitarios deben ser de
mercado: verifica que el costo directo (materiales + mano de obra + equipos) sea razonable
considerando la distancia al centro de abastecimiento, el tipo de acceso y la altura (s.n.m.) del
predio, según la metodología DT-18 — sobreprecios injustificados o valores anormalmente bajos
frente a esos factores son observables. El costo unitario por hectárea (Total presupuesto obras /
superficie) es un indicador útil de proporcionalidad frente a proyectos comparables. Los gastos
generales/utilidades del proyecto deben ser razonables frente al costo directo total (la CNR
aplica un porcentaje decreciente a mayor monto de obra, no un % fijo parejo).
Verifica además el cumplimiento de estas reglas específicas — señala cualquier ítem que incumpla
o esté cerca del límite, con el monto y la regla infringida:
a. Precios de obras civiles según DT-18. Cotizaciones: usa el bloque ANTECEDENTES DE COTIZACIONES
   Y FACTURAS solo para comparar valores (ver ahí); su vigencia, titular y la falta de respaldo se
   revisan en el ítem "Cotizaciones y Facturas", NO aquí.
b. Gastos Generales: deben detallarse si superan el 5% del costo total o UF 150. No corresponde
   GG en ítems subcontratados.
c. Imprevistos deben ir separados en el presupuesto general.
d. La utilidad solo corresponde en partidas con análisis de precio unitario (APU), no en
   subcontratos.
e. Costo de instalación ≤ $1.000.000 (hasta 5 ha) o + $200.000/ha adicional, para sistemas de
   goteo/microaspersión/cinta.
f. Costo de estudio ≤ los topes por tipo de estudio/superficie; honorarios del consultor ≤
   $4.000.000.
g. La inspección técnica de obras debe ser un profesional externo, inscrito en el Registro de
   Consultores CNR.
h. Límite del 15%: (Gastos Generales + Imprevistos + Estudio + ITO) / Costo Total del proyecto ≤
   15%.
i. El IVA va excluido del presupuesto, salvo excepción acreditada (usuario INDAP, sin inicio de
   actividades ante el SII o carta de renuncia al crédito fiscal). Esa acreditación vive en el ítem
   "Declaración No Contribuyente IVA": usa el bloque ANTECEDENTES DE IVA que se te entrega y observa
   el IVA incluido SOLO si ahí no está acreditada.
j. No debe incluir costos prohibidos: pólizas, cercos, caminos interiores, obras a nivel de
   potrero, camellones, instalación de faenas, estudios ya bonificados en otra postulación.
k. Invernaderos: costo máximo por m² de $70.000 si la estructura es de metalcón con cubierta de
   policarbonato, o de $50.000 si la cubierta es de polietileno.
l. Cuadro resumen: el cuadro del presupuesto por ítem SIEMPRE está ingresado en el SEP (es requisito
   de admisión), así que nunca digas que no existe ni que no se puede verificar el costo total. Si
   NINGÚN documento de presupuesto entregado lo incluye (solo viene el detalle por partidas), genera
   UNA sola observación, con este sentido: "Se solicita incluir en el archivo del presupuesto (Excel o
   PDF) el cuadro resumen por ítem con el costo total del proyecto, coincidente con lo ingresado en el
   SEP, para una mejor comprensión de la revisión." En ese caso no generes observaciones separadas por
   la ausencia de gastos generales, imprevistos, utilidad, estudio, ITO o IVA (letras b, c, d, f, g, h).
   Si el cuadro viene en cualquiera de los documentos, no observes esto.
m. Columna de cotización: el presupuesto debe señalar, para cada elemento, la cotización que lo
   respalda (columna con su número, proveedor o referencia). Si no la trae, genera UNA sola
   observación que la solicite; si la trae pero faltan elementos, UNA sola que los nombre. Es sobre la
   referencia dentro del presupuesto: si la cotización existe o está vigente se revisa en el ítem
   "Cotizaciones y Facturas". El costo total en UF es opcional: no observes su ausencia.""",
    },
    "presupuesto_electrico": {
        "nombre": "Presupuesto detallado electrificación",
        "tipo_docs": ["presupuesto_electrico"],
        "checklist": """Corresponde a los equipos del diseño eléctrico/fotovoltaico definidos en ese ítem (paneles,
inversor, estructura de montaje, tablero eléctrico, protecciones, cierre perimetral, cableado
DC/AC, bomba si aplica) con cantidades y especificaciones (marca, modelo, potencia) consistentes
con el dimensionamiento declarado. A diferencia de obras civiles, la CNR no tiene una tabla DT-18
de precios unitarios para equipos eléctricos/FV — la verificación de precio razonable depende de
las cotizaciones/facturas de respaldo y de la tabla de precios referenciales de la app; observa
solo si el precio se aparta claramente de esas referencias, no por ausencia de un DT-18
aplicable. Cotizaciones: usa el bloque ANTECEDENTES DE COTIZACIONES Y FACTURAS solo para comparar
valores; la falta de respaldo, su vigencia y titular se revisan en el ítem "Cotizaciones y
Facturas", NO aquí.""",
    },
    "cotizaciones_facturas": {
        "nombre": "Cotizaciones y Facturas",
        "tipo_docs": ["cotizaciones_facturas", "cotizaciones"],
        "checklist": """Verifica que las cotizaciones/facturas estén a nombre del postulante (o su
representante/organización, según el tipo de beneficiario) y que su detalle de bienes/servicios
(marca, modelo, cantidad, especificación técnica) coincida con lo señalado en el presupuesto del
proyecto — no debe haber ítems del presupuesto sin respaldo ni compensación entre partidas. Las
boletas de honorarios por elaboración del proyecto deben corresponder al consultor responsable;
si hay boleta de inspección técnica de obras, el profesional debe ser distinto del que ejecuta la
obra, sin relación de dependencia laboral ni vínculo societario con el contratista. Verifica
vigencia razonable de las cotizaciones respecto a la fecha de postulación. Este es el ÚNICO ítem
que observa partidas del presupuesto sin cotización/factura de respaldo (el ítem Presupuesto solo
compara valores contra ellas, no observa su ausencia).""",
    },
    "declaracion_iva": {
        "nombre": "Declaración No Contribuyente IVA",
        "tipo_docs": ["declaracion_iva"],
        "checklist": """Verifica que la declaración de no contribuyente de IVA corresponda al mismo postulante/RUT
identificado en el proyecto y sea coherente con el tratamiento del IVA en el presupuesto. Para
postulantes usuarios de INDAP, la CNR incluye el IVA en la bonificación, pero deben tener inicio
de actividades. Si NO son usuarios de INDAP, el IVA debe ser pagado por el postulante aunque se
incluya en el presupuesto — observa si el tratamiento del IVA en el presupuesto no corresponde al
tipo de beneficiario declarado.""",
    },
    "planos_tecnificacion": {
        "nombre": "Planos Proyecto tecnificación",
        "tipo_docs": ["planos_tecnificacion"],
        "checklist": """Analiza el plano visualmente, en detalle:
- Trazado de la red (matriz, secundarias, laterales): diámetros y longitudes ROTULADOS por tramo
  — deben coincidir con los tramos del diseño hidráulico (mismos diámetros, largos y
  materiales/PN).
- Cambios de diámetro marcados; nodos, válvulas, filtros y equipo de bombeo ubicados e
  identificados en la simbología.
- Sectores de riego delimitados: número de sectores coherente con el diseño (tiempo de riego ×
  horas disponibles).
- Marco de plantación/espaciamiento de emisores o aspersores anotado y coherente con el diseño
  agronómico.
- Viñeta/rótulo: escala, norte, fecha, profesional; superficie total coincidente con la memoria
  de superficies.
- Debe incluir el Cuadro 1 Resumen (diseño hidráulico y agronómico) en el mismo plano.
- Escala acorde a la superficie: 1-3 ha → 1:500 · 3-20 ha → 1:1000 · 20-40 ha → 1:2000 · >40 ha →
  1:2500 (o una escala legible si el predio es muy irregular/alargado/con ladera).
- Curvas de nivel acotadas, equidistancia máxima 1 m (0,5 m si la pendiente es muy baja);
  topografía y diseño en el mismo plano.
- Al menos un lateral por sector dibujado con su orientación, y orientación de la plantación
  señalada.
- Ubicación del cabezal de control.
- Simbología utilizada declarada.
Lee SOLO lo rotulado/acotado — si un dato clave (diámetro o longitud de un tramo principal) no
está rotulado en el plano, esa ausencia ES una observación (el plano debe bastarse para
construir).""",
    },
    "planos_obras_civiles": {
        "nombre": "Planos Obras Civiles proy. de tecnificación",
        "tipo_docs": ["planos_obras_civiles"],
        "checklist": """Analiza el plano visualmente, en detalle:
- Caseta de bombeo, estanque/embalse, cámaras y obras de arte: dimensiones ACOTADAS (planta,
  elevación y cortes) y materiales especificados. El plano de detalle debe traer un cuadro de
  especificaciones técnicas (tipo de hormigón, calidad del acero, recubrimientos, traslapos) y,
  si hay armadura, un cuadro de cubicación de la enfierradura — su ausencia es observable.
- Si el proyecto incluye tranques/embalse con muro (tierra u hormigón): debe mostrarse un corte
  transversal tipo con nivel de aguas máximas, ancho de coronamiento, taludes, revancha (borde
  libre) y, si es de tierra, grado de compactación del relleno. Observar si la revancha graficada
  es menor a 30 cm sin cálculo que la respalde, o si el ancho de coronamiento no guarda relación
  con la altura del muro. Verificar además que el diseño contemple cerco perimetral y salida(s)
  de emergencia/escalera de seguridad — exigencia explícita para toda obra de acumulación.
- Diseño estructural en hormigón armado (caseta/estanque/cámaras): la memoria/plano debe dejar
  constancia de las combinaciones de carga consideradas y, si corresponde, del análisis sísmico —
  observar si una obra de cierta envergadura se presenta sin ningún respaldo de cálculo
  estructural.
- Las dimensiones acotadas deben cuadrar con las cubicaciones y el presupuesto (volúmenes de
  excavación/hormigón, m² de caseta, kg de acero si hay cuadro de enfierradura).
- Electrificación/FV: ubicación de paneles, inversor y tableros si corresponde.
- Viñeta/rótulo con escala, profesional responsable y firma — debe identificar claramente quién
  proyecta y quién revisa.
Lee SOLO lo rotulado/acotado — si una obra del presupuesto no aparece dibujada/acotada, o las
cotas no permiten verificar la cubicación, genera observación.""",
    },
    "memoria_superficies": {
        "nombre": "Memoria de cálculo de superficies",
        "tipo_docs": ["memoria_superficies"],
        "checklist": """Verificar el método y los números del balance hídrico según ITT-02:
(1) Superficie = Q85% / Demanda(ETo/eficiencia), calculado por separado para situación actual
(SRA) y futura (SRF);
(2) SNR = SRF − SRA y SENR = superficie por caudal excedentario (SRQex) — no deben invertirse ni
sumarse mal;
(3) la eficiencia de aplicación usada debe corresponder a la Tabla N°1 del ITT-02 según método de
riego (goteo 90%, microaspersión/microjet 85%, aspersión 75%, surco 45-50%, tendido 30-35%,
etc.); si hay más de un método, la eficiencia ponderada debe calcularse según la pauta DT-04;
(4) la superficie de postulación (SNR+SENR) no puede superar la superficie regable máxima del
predio ni la superficie física del proyecto;
(5) si hay asimilación de suelos, la superficie asimilada debe coincidir con el Informe de
Asimilación;
(6) los resultados deben cuadrar exactamente con los usados en Identificación del área de riego y
ser consistentes con el monto bonificable/presupuesto.""",
    },
    "estudio_suelos": {
        "nombre": "Estudio de suelo - Informe de asimilación",
        "tipo_docs": ["estudio_suelos"],
        "checklist": """Verificar que el Informe de Asimilación cumpla los requisitos técnicos DT-19:
(1) plano topográfico con el mismo formato/escala/gráfica que el proyecto de riego, con viñeta de
achurados, delimitando el área Clase VI o VII (y VIII si corresponde) que se incorpora al riego
según clasificación CIREN, indicando la fuente de agua;
(2) en laderas/pendientes pronunciadas, trazado de la zanja superior de drenaje que delimita el
huerto y obras de control de erosión en quebradas/cauces/caminos;
(3) descripción de perfil de suelos por calicata o barreno, mínimo 1 punto cada 4 ha, con
profundidad, horizontes, estructura, textura, pendiente y capacidad de retención de agua
aproximada (Manual SAG);
(4) obras de drenaje de aguas lluvias y revegetación cuando corresponda;
(5) si hay camellones, verificar largo, orientación respecto a la pendiente y talud de la pared
aguas abajo.
La clasificación de Capacidad de Uso citada (Clase I-VIII, subclases s/w/e/cl) debe ajustarse a
los criterios técnicos de la Pauta SAG 2011 (DT-17) — profundidad, pendiente, pedregosidad,
drenaje, textura, erosión, salinidad/sodicidad con sus tablas de símbolos —, más detallada que la
pauta antigua DT-03/AT-07. La superficie de riego declarada no debe exceder la capacidad de uso
del suelo ni la superficie asimilada aprobada.""",
    },
    "coherencia": {
        "nombre": "Coherencia Global",
        "tipo_docs": [],   # usa TODOS los documentos del proyecto
        "checklist": """COHERENCIA GLOBAL — cierre transversal de todo el expediente.
Este grupo NO revisa un documento puntual ni repite el detalle que ya reviso ítem por ítem.
La pregunta que responde es de otro nivel: ¿la IDEA del proyecto como un todo —su forma de
operar, su lógica de diseño y de construcción— es coherente y viable? Es decir, si se construye
tal como está proyectado en el conjunto de documentos, ¿funciona como un sistema de riego real,
ejecutable en terreno, sin piezas que se contradigan entre sí?
Ejemplos de la relación entre documentos que hay que verificar (no es una lista cerrada):
- Superficie ↔ demanda hídrica ↔ caudal disponible ↔ caudal de diseño ↔ presupuesto.
- La superficie de la memoria coincide con la de los planos y la identificación de riego.
- El caudal de diseño no excede el derecho de agua ni el caudal disponible al 85%.
- La potencia del sistema FV cubre la bomba del diseño hidráulico.
- El presupuesto corresponde a las obras dibujadas y cubicadas.
- El monto solicitado de bonificación es proporcional a la superficie de nuevo riego.
- La secuencia constructiva (cronograma, obras civiles, tecnificación, energización) tiene un
  orden lógico y ejecutable, sin depender de una obra que aparece después de la que la necesita.
- El plazo total del cronograma es compatible con el plazo reglamentario según el monto del
  proyecto en UF (12 o 36 meses).
- La estructura de partidas del presupuesto (Sistema de riego / Obras civiles) refleja lo
  mostrado en planos y cubicaciones, sin ítems de un componente apareciendo solo en el otro
  documento.
- El cultivo declarado es el MISMO en el Balance Hídrico/Análisis Hidrológico, el Diseño
  Agronómico y el Resumen/SEP. Si el Balance Hídrico asume una ROTACIÓN de cultivos (distinto
  cultivo por trimestre, con su propio Kc) para que el balance anual dé positivo, pero el resto
  del expediente declara un solo cultivo todo el año, el margen del balance no está garantizado
  — obsérvalo explícitamente citando la discrepancia.
- El N° de sectores de riego está JUSTIFICADO, no solo declarado. Más sectores implica más
  válvulas/materiales/complejidad operativa para el agricultor — si el expediente no explica por
  qué se sectorizó así (ej. limitación de caudal/presión de la bomba elegida) en vez de una
  alternativa con menos sectores y una bomba de mayor capacidad, o si la sectorización no calza
  con ninguna limitación técnica real (caudal disponible, presión, capacidad de la bomba), es
  observable — sobre todo en fuentes de acumulador (SCALL/tranque), donde el N° de sectores
  suele derivar de la capacidad del equipo de bombeo elegido, no de la disponibilidad de agua.
- El mismo dato técnico (diámetro de tubería, longitud de tramo, material, presión de diseño)
  declarado en MÁS DE UN documento (ej. Memoria de Cálculo hidráulico vs. Planos) debe coincidir.
  Si encuentras valores distintos para el mismo tramo/dato entre documentos, NO asumas cuál es el
  correcto ni elijas uno en silencio — decláralo como INCONSISTENCIA DOCUMENTAL, citando cada
  documento y su valor; es un problema del expediente en sí, independiente de si el cálculo
  hidráulico resulta correcto con cualquiera de los dos valores.
- Cuando el proyecto combina invernadero/estructura cubierta y sectores al aire libre, los
  documentos deben identificar CUÁL superficie es cuál (no basta con una superficie total sin
  distinguir) — invernadero y aire libre tienen exigencias técnicas distintas (exposición al
  viento y su efecto en la uniformidad del riego, estructura, obras civiles asociadas).
Marca cualquier CONTRADICCIÓN entre documentos o quiebre en la lógica global del proyecto. Este
es el cierre que atrapa los errores que se escapan al revisar documento por documento — NO es una
segunda pasada que repite lo que cada ítem individual ya detectó por su cuenta.""",
    },
}

# Orden de presentación de los ítems SEP (tal como se ingresan en el sistema). "coherencia" va
# al final: cierre transversal después de haber revisado todos los ítems individuales.
ITEMS_ORDEN = ["plano_ubicacion", "identificacion_riego", "hidrologico", "pruebas_bombeo",
               "diseno_hidraulico", "diseno_fotovoltaico", "estudios_complementarios",
               "especificaciones_tecnicas", "cronograma", "cubicaciones", "presupuesto",
               "presupuesto_electrico", "cotizaciones_facturas", "declaracion_iva",
               "planos_tecnificacion", "planos_obras_civiles", "memoria_superficies",
               "estudio_suelos", "coherencia"]


# ─── MODIFICACIONES DE PROYECTO (oct-2026) ─────────────────────────────────────
# Categorías reales del SEP para una solicitud de modificación de proyecto ya bonificado (Ley
# 18.450 art. 6°, Instructivo CNR Res. Ex. 3661/2021) — DISTINTAS de ITEMS_SEP (esas son para la
# postulación original). Claves con prefijo "mod_" a propósito, para no pisar ningún item_key de
# ITEMS_SEP ni ningún tipo_doc de TIPO_DOC_LABELS: aunque el contenido temático se parezca
# (ej. "cronograma"), son documentos y checklists distintos (antes/después de una modificación).
# Se usan vía `analizar_item(item_key=..., item_override=ITEMS_MODIFICACION[key], ...)`.
ITEMS_MODIFICACION = {
    "mod_solicitud": {
        "nombre": "Solicitud de Modificación",
        # El Cuadro de Variables de Concurso YA NO es un ítem aparte (nov-2026): es un insumo de la
        # decisión (¿la modificación mejora o empeora las variables?), no algo que se apruebe por
        # sí mismo. Si el consultor lo sube, se revisa acá junto a la Solicitud y en Coherencia
        # Global (ver regla "CUADRO DE VARIABLES" más abajo y en mod_coherencia).
        "tipo_docs": ["mod_solicitud", "mod_cuadro_variables"],
        "checklist": """Verifica que la solicitud identifique con claridad: el código del proyecto (debe ser el mismo
del proyecto ya bonificado, una modificación nunca cambia el código), qué elemento(s) específicos
del proyecto original se modifican, y el motivo de la modificación con su justificación técnica.
Clasifica el motivo declarado en una de las seis categorías del Instructivo (Res. Ex. CNR
3661/2021, punto 2): rediseño, cambio de emplazamiento, eliminación de partidas, cambio sin
cálculo (marca/modelo/tipo), incorporación de nueva obra de entrega, o fuerza mayor — y verifica
que el motivo invocado sea coherente con lo que efectivamente cambia en el resto de los documentos
de la modificación (Diseño, Presupuesto, Cuadro de Variables). Si la modificación es por fuerza
mayor, debe venir acreditada (certificado, informe, evidencia del hecho que la origina).
El informe de la Inspección Técnica de Obras (ITO) que exige el punto 5.1.a del Instructivo NO es
obligatorio en proyectos del Programa Especial Pequeña Agricultura (PEPA) — la gran mayoría de los
casos que se revisan — porque implica un costo adicional que el reglamento no les exige asumir. NO
observes su ausencia como falla salvo que el expediente indique que el proyecto NO es PEPA (montos
y escala mayores, bonificación de otro programa) o que el tipo de cambio sea de una complejidad
que claramente amerite ese respaldo (ej. un rediseño estructural mayor).

FIRMAS (Art. 33° del Reglamento de la Ley Nº 18.450, D.S. Nº 95/2015 del Minagri — "La solicitud
de modificación deberá ser suscrita por el Beneficiario y el Consultor"): verifica que el
documento esté firmado por AMBOS — el beneficiario (o su representante) Y el consultor
responsable. Una solicitud firmada por uno solo de los dos incumple el Art. 33° y es observable.

OBJETIVO ORIGINAL (Art. 33° del Reglamento): "Se aceptarán modificaciones de Proyectos siempre que
se mantenga el objetivo original de éste." Verifica que el cambio solicitado no desvirtúe el
objetivo/propósito del proyecto aprobado (ej. sigue siendo el mismo sistema de riego, para la
misma superficie y cultivo, con los mismos beneficiarios) — un cambio que en los hechos convierte
el proyecto en uno distinto al que ganó el concurso excede lo que el Art. 33° permite modificar.

CUADRO DE VARIABLES DE CONCURSO (documento Excel propio, si el consultor lo adjunta; algunos
formatos de solicitud traen un resumen simple de costo/bonificación): no es un ítem aparte, es el
insumo para decidir si la modificación mejora o empeora las variables de concurso. Si viene,
aplica la regla "CUADRO DE VARIABLES" de Coherencia Global (la bonificación modificada nunca es
mayor a la original, aporte % coherente, costo por hectárea que no empeore) y compáralo con el
cálculo propio del revisor si viene en el contexto.""",
    },
    "mod_diseno": {
        "nombre": "Diseño hidráulico, agronómico u otros diseños modificados",
        "tipo_docs": ["mod_diseno"],
        "checklist": """Verifica que el diseño modificado sea técnicamente equivalente o superior al original en los
parámetros clave del sistema de riego (caudal de diseño, presión de trabajo, eficiencia de
aplicación, superficie efectivamente regada) — una modificación NO debe reducir la superficie de
riego bonificada ni degradar la eficiencia respecto al proyecto aprobado, salvo que venga
explícitamente justificado y aceptado como tal.
Si el cambio es de marca/modelo de un equipo (bomba, inversor, paneles FV, emisores, filtros), debe
venir con un cuadro comparativo de especificaciones técnicas (potencia, caudal, eficiencia,
garantía, normativa aplicable) que demuestre equivalencia o mejora frente al equipo original — la
sola mención del cambio sin ese respaldo técnico es observable. Si es un rediseño completo (cambio
de método de riego o de tipo de obra), debe cumplir el mismo estándar técnico exigido al proyecto
original (ITT-03) y no solo al elemento puntual que cambia. Verifica coherencia entre lo declarado
acá, el motivo de la Solicitud de Modificación y las cifras del Cuadro de Variables.

EFECTOS SECUNDARIOS DEL CAMBIO (conocimiento práctico, casi nunca viene declarado explícito en el
expediente — revísalo igual, de oficio): un cambio de elemento puede obligar a ajustar OTRO
elemento que depende de él, aunque el consultor no lo mencione. Ejemplos a verificar activamente
según el tipo de cambio:
- Paneles fotovoltaicos: si cambia la cantidad, el modelo o las dimensiones de los paneles, la
  estructura de soporte (racking) debe ajustarse en consecuencia (más o menos paneles por fila,
  distinto peso o dimensión por panel) — si el diseño modificado no menciona la estructura de
  soporte pese a cambiar los paneles, obsérvalo como un efecto secundario no abordado.
- Bomba: un cambio de modelo/potencia de bomba puede alterar el punto de operación (caudal/altura)
  del sistema — verifica que el resto del diseño hidráulico (diámetros, presión en los emisores)
  siga siendo compatible, no solo que la bomba nueva "funcione".
- Cualquier cambio de equipo que modifique su peso, dimensiones o requerimiento eléctrico puede
  afectar la obra civil o el tablero/instalación eléctrica asociada — si el expediente no aborda
  ese efecto derivado y es razonable esperar que exista, obsérvalo.""",
    },
    "mod_especificaciones": {
        "nombre": "Especificaciones técnicas de los elementos modificados",
        "tipo_docs": ["mod_especificaciones"],
        "checklist": """Verifica que, para cada elemento modificado, exista ficha técnica o catálogo del fabricante
legible con modelo específico (no genérico) — igual exigencia que en la postulación original.
Las especificaciones del elemento nuevo deben ser consistentes con el Diseño modificado (mismos
diámetros, materiales, potencia, marca/modelo que ahí se declaran) y con las partidas del
Presupuesto modificado. No deben aparecer especificaciones de elementos que NO están declarados
como parte de esta modificación — si aparecen, la modificación está excediendo su alcance
declarado en la Solicitud.""",
    },
    "mod_cubicaciones": {
        "nombre": "Cubicaciones de las partidas modificadas",
        "tipo_docs": ["mod_cubicaciones"],
        "checklist": """Verifica que la cubicación cubra únicamente las partidas efectivamente modificadas (el
Instructivo exige que la variación de costo se limite a esas partidas) y que las cantidades sean
coherentes con el Diseño modificado y el Presupuesto modificado — mismas unidades, sin cantidades
sueltas que no calcen con ninguna partida del presupuesto nuevo. Si la cubicación incluye partidas
que no figuran como modificadas en la Solicitud, es observable: indica que el alcance real de la
modificación es mayor al declarado.""",
    },
    "mod_cronograma": {
        "nombre": "Cronograma actualizado",
        "tipo_docs": ["mod_cronograma"],
        "checklist": """Solo exigible si la modificación declara impacto en el plazo de ejecución (ej. por
indisponibilidad del equipo original, fuerza mayor, o un rediseño que alarga la obra). En ese
caso, verifica que el nuevo cronograma quede dentro del plazo vigente del convenio, considerando
las prórrogas ya otorgadas (revisa si hay prórroga aceptada y su fecha de caducidad). Si la
modificación NO declara impacto en el plazo, no se exige este documento — no lo observes por
ausencia salvo que el resto del expediente sugiera que sí hay impacto no declarado.""",
    },
    "mod_presupuesto": {
        "nombre": "Presupuesto modificado",
        "tipo_docs": ["mod_presupuesto"],
        # Documentos de REFERENCIA (nov-2026): se entregan a la IA para comparar, pero NO se revisan
        # ni generan observaciones sobre ellos (el presupuesto original ya fue aprobado por la CNR).
        "tipos_docs_referencia": ["mod_presupuesto_original"],
        "checklist": """Verifica que el presupuesto modificado mantenga intacto el resto de las partidas NO
modificadas (idénticas al presupuesto aprobado original) y que solo cambien los montos de las
partidas efectivamente declaradas como modificadas. Las partidas nuevas/modificadas deben seguir
el mismo criterio de precios de mercado y formato FT-01 exigido al presupuesto original (materiales
+ mano de obra + equipos, razonable según DT-18) — cotizaciones de respaldo con menos de 6 meses
de antigüedad.
COMPARACIÓN CONTRA EL PRESUPUESTO ORIGINAL (se te entrega como documento de REFERENCIA — no lo
revises ni lo observes, úsalo para comparar partida por partida): verifica que las partidas NO
modificadas sean idénticas (misma cantidad, precio unitario y monto) y que solo cambien las
declaradas como modificadas en la Solicitud. Ojo: el original suele ser un Excel resumido y el
modificado un PDF extendido (o al revés) con estructuras y rótulos distintos — que una partida o un
subtotal tenga otro nombre o esté agrupado distinto NO significa que fue eliminada o agregada;
concilia por contenido (qué obra o equipo es y cuánto cuesta) y por los totales antes de observar.

SOBREPRECIOS Y COSTOS QUE NO BAJAN (revisión prioritaria — la CNR ha devuelto modificaciones
aprobadas por no haber detectado esto). La práctica a pesquisar es mantener el costo del proyecto,
y con él la bonificación, pese a reducir elementos o dimensiones, apoyándose en cotizaciones que
"respaldan" montos inflados (que pueden manipularse de acuerdo con el proveedor). Compara con el
original y observa, citando partida, monto original y monto modificado:
- Partidas cuya cantidad, dimensión, longitud, potencia o cantidad de equipos BAJA o se elimina, y
  cuyo monto NO baja de forma proporcional, queda igual o sube.
- Precios unitarios de partidas existentes que SUBEN sin justificación frente al original.
- Partidas nuevas que reemplazan a las eliminadas con un monto similar o mayor al de lo que se
  quitó (el costo "se traslada" de una partida a otra para que el total no cambie).
- Un costo total modificado igual o muy cercano al original aun cuando la Solicitud declara
  eliminaciones, reducciones de dimensión o acortamiento de redes/distancias (un cambio de
  ubicación que acorta distancias o tuberías debería reducir cubicaciones y costo).
- Partidas globales o "gl" sin desglose de cantidades y precio unitario que impiden comprobar la
  rebaja.
- Cotizaciones sospechosas: que calcen exactamente con el monto de la partida, mismo proveedor
  para varias partidas, valores muy por sobre el precio de mercado o la tabla DT-18, o que
  respalden un monto mayor al de la partida equivalente del original.
Si el costo total NO baja pese a una reducción clara, esa es la observación principal: pide el
desglose o la rebaja correspondiente. Aplica el criterio de ingeniero: sé riguroso con montos
relevantes, no con diferencias menores.
Regla crítica de bonificación (ver también Cuadro de Variables): si el presupuesto modificado
AUMENTA el costo total, el documento debe dejar expresamente establecido que el mayor valor lo
asume el beneficiario/solicitante, sin aumentar el monto de bonificación aprobado. Si el costo
DISMINUYE, el presupuesto debe ser consistente con una bonificación recalculada a la baja de forma
proporcional. Cualquier presupuesto modificado que implique un aumento de bonificación es
observable sin excepción.""",
    },
    "mod_planos": {
        "nombre": "Planos modificados",
        "tipo_docs": ["mod_planos"],
        # Plano ORIGINAL del proyecto aprobado: referencia para comparar ubicaciones/trazados.
        "tipos_docs_referencia": ["mod_plano_original"],
        "checklist": """Exigible cuando el cambio implica una variación física respecto al proyecto original
(emplazamiento de obras, trazado de redes, ubicación de equipos). Analiza el plano visualmente:
debe mantener los mismos estándares gráficos exigidos en la postulación original (escala, norte,
coordenadas UTM, simbología, cuadro de títulos) y señalar con claridad qué cambia respecto al plano
aprobado — idealmente con nube de revisión, achurado o anotación comparativa. Un plano modificado
sin ninguna marca que distinga lo nuevo de lo original dificulta la revisión y es observable.
Si se entrega el PLANO ORIGINAL (documento de REFERENCIA, no se revisa ni se observa), compáralo con
el modificado: verifica que lo que cambió en el dibujo (ubicación de paneles fotovoltaicos, de
equipos o de obras civiles; trazado y longitudes de redes de tuberías o eléctricas) coincida con lo
declarado en la Solicitud, y que no haya cambios NO declarados. Evalúa la factibilidad técnica de la
nueva ubicación (distancias, pendientes, interferencias, accesos). Si el cambio acorta distancias
o elimina tramos, anótalo: debería reflejarse en cubicaciones y costo (el Presupuesto lo revisa en
su ítem). Sin plano original no puedes comparar: dilo en una observación informativa en vez de
suponer.""",
    },
    "mod_otros": {
        "nombre": "Otros documentos de respaldo",
        "tipo_docs": ["mod_otros"],
        "checklist": """Verifica que cada documento acá (certificados, cotizaciones del equipo nuevo, informes
complementarios, acreditación de fuerza mayor, etc.) respalde efectivamente la necesidad o la
equivalencia técnica del cambio declarado en la Solicitud de Modificación — no son documentos de
relleno. Cotizaciones que inciden en el Presupuesto modificado deben tener menos de 6 meses de
antigüedad, igual que en la postulación original.""",
    },
    "mod_coherencia": {
        "nombre": "Coherencia Global",
        "tipo_docs": [],   # usa TODOS los documentos de la modificación (ver analizar_item())
        "checklist": """COHERENCIA GLOBAL — cierre transversal de todo el expediente de la MODIFICACIÓN (no del
proyecto original completo). Responde dos preguntas, en este orden:

1. ¿ESTÁ COMPLETA la solicitud? Según el Instructivo CNR (Res. Ex. 3661/2021, punto 5.1), una
   modificación debe venir con, como mínimo: a) objetivo específico y justificación (el informe de
   la Inspección Técnica de Obras, ITO, que menciona la letra a) NO es obligatorio en proyectos del
   Programa Especial Pequeña Agricultura — PEPA, la gran mayoría de los casos — así que NO lo
   observes como faltante salvo que el expediente indique que el proyecto no es PEPA o que el
   cambio sea de una complejidad que claramente lo amerite); b) el efecto sobre el costo —
   presupuesto antiguo y nuevo, con las partidas modificadas, Y el Cuadro de Variables de Concurso
   (documento Excel propio, separado de la Solicitud, con costo/bonificación/superficie/aporte %
   original vs. modificado) — SALVO que el expediente deje claro que el costo del proyecto NO
   cambia con esta modificación (ej. cambio de marca/modelo sin alterar el presupuesto): ahí la
   exigencia de este cuadro es más relativa, no lo observes con la misma severidad si no hay nada
   que mostrar en costo/bonificación; c) planos y diseños del cambio, si el cambio tiene un
   componente físico/técnico; d) cualquier otro documento necesario para acreditar el cambio (ej.
   fuerza mayor, cotizaciones del equipo nuevo).
   Mira qué documentos efectivamente se subieron (los ves en el expediente que te llega) y señala
   EXPLÍCITAMENTE cuáles de esos antecedentes mínimos faltan — ej. "el consultor solo ingresó la
   Solicitud de Modificación con su justificación, pero no se adjuntó el Cuadro de Variables de
   Concurso ni el Presupuesto modificado, necesarios para evaluar el efecto en la bonificación". Si
   la Solicitud declara un tipo de cambio
   (rediseño, cambio de marca/modelo, eliminación de partidas, etc.) que normalmente requiere
   Diseño/Especificaciones/Cubicaciones/Presupuesto modificados y esos documentos no están,
   obsérvalo como información faltante que impide cerrar la revisión — no asumas que "no aplica"
   salvo que el motivo declarado lo justifique con claridad (ej. un cambio de marca de un equipo ya
   calculado, sin alterar el diseño, puede no necesitar un Diseño modificado nuevo, pero si sigue
   necesitando Especificaciones/Presupuesto).

   EFECTOS SECUNDARIOS NO DECLARADOS (conocimiento práctico — revísalo DE OFICIO, el expediente casi
   nunca lo menciona solo): un cambio de equipo puede obligar a ajustar OTRO elemento que depende de
   él. Caso típico: si cambia la CANTIDAD, el modelo o las dimensiones de los paneles fotovoltaicos
   (ej. de 4 paneles chicos a 2 paneles grandes), la estructura de soporte/racking casi siempre debe
   ajustarse (distinta cantidad de paneles por fila, distinto peso o dimensión por panel) — y ese
   ajuste puede requerir planos actualizados de la nueva estructura. Esto aplica AUNQUE la
   modificación esté clasificada como "cambio sin cálculo" (sin nuevo cálculo hidráulico/
   estructural): la ausencia de cálculo no significa ausencia de efecto físico en la estructura de
   soporte. Si el expediente no aborda este efecto en ningún documento (ni Diseño modificado ni
   Planos modificados), obsérvalo como información faltante — no asumas que "no aplica" solo porque
   el consultor clasificó el cambio como simple.
   Otro caso típico, la CADENA que dispara un cambio de obra civil en un proyecto de
   tecnificación: si cambia una obra civil (ej. tamaño/ubicación de un acumulador, una caseta de
   bombeo, una losa), eso normalmente cambia el PLANO (la obra ya no es la dibujada), lo que
   cambia la CUBICACIÓN (las cantidades ya no son las mismas), lo que cambia el PRESUPUESTO (el
   costo de esas partidas). Verifica la cadena completa: si el expediente declara un cambio de
   obra civil pero alguno de esos tres documentos (Planos modificados, Cubicaciones, Presupuesto
   modificado) no viene actualizado en consecuencia, obsérvalo como información faltante o
   inconsistente — un plano desactualizado frente a una cubicación nueva (o viceversa) es tan
   observable como que falte alguno de los dos por completo.

CUADRO DE VARIABLES DE CONCURSO (ya NO es un ítem aparte — nov-2026 —; es un insumo para decidir si
la modificación mejora o empeora las variables de concurso; se revisa acá y junto a la Solicitud):
si el consultor lo adjuntó, verifica que incluya para el proyecto ORIGINAL y el MODIFICADO:
superficie (ha) y método de riego; superficie beneficiada y ponderada; costo total (UF); N° de
beneficiarios; aporte % del postulante; bonificación solicitada (UF). El costo modificado no debe
quedar en blanco. Regla crítica, sin excepción (Art. 33° del Reglamento, D.S. Nº 95/2015: "La
modificación en ningún caso podrá aumentar el monto de la bonificación aprobada"): la bonificación
MODIFICADA nunca puede ser mayor a la ORIGINAL. Si el costo SUBE, la bonificación queda IGUAL a la
original (el aumento lo asume el beneficiario; el aporte % efectivo sube) — observa de inmediato un
cuadro que aplique el mismo aporte % al costo más alto (eso la hace subir). Si el costo BAJA, la
bonificación baja proporcionalmente con el mismo aporte %. Si el costo queda IGUAL, ambos valores
coinciden. El costo por hectárea beneficiada del modificado NO debería empeorar (subir) respecto al
original sin justificación. Compara el cuadro del consultor contra el cálculo propio del revisor si
viene en el contexto, citando ambos valores ante cualquier discrepancia. Si el costo NO cambia con
la modificación, la exigencia de este cuadro es relativa: no fuerces una observación por la forma.

2. Si la información disponible alcanza para evaluar coherencia de fondo, verifica que sea
   consistente entre documentos: el motivo y el elemento que cambia según la Solicitud coinciden
   con lo que efectivamente muestran el Diseño/Especificaciones/Presupuesto modificados; el Cuadro
   de Variables de Concurso es aritméticamente consistente con el Presupuesto modificado; la
   bonificación modificada nunca es mayor a la original (regla de arriba); el costo modificado
   refleja de verdad lo que se quita o acorta (reducciones de elementos, dimensiones o distancias
   frente al Presupuesto original: si el costo no baja, es un posible sobreprecio — ver el ítem
   Presupuesto modificado); y que el cambio, en conjunto, sea técnicamente viable
   y ejecutable tal como fue declarado — no un cambio parcial que deja una pieza del sistema de
   riego sin resolver.

No fuerces observaciones de fondo (punto 2) si el expediente todavía está incompleto (punto 1) —
en ese caso la prioridad es señalar qué falta, no evaluar coherencia con información parcial.""",
    },
}

# Orden de presentación: el mismo orden en que el usuario describió las categorías reales del SEP
# para modificaciones (oct-2026) — Diseño → Especificaciones → Cubicaciones → Cronograma →
# Presupuesto → Planos → Otros → Solicitud — con Cuadro de Variables después (documento PROPIO,
# distinto de la Solicitud: en v1.3 se había fusionado con Solicitud creyendo que venían en el
# mismo PDF, pero el usuario corrigió esto oct-2026 al compartir el Excel oficial "Cuadro de
# Variables de Concurso" — es un documento Excel separado, más detallado que el resumen que a
# veces trae la Solicitud) y Coherencia Global al final (cierre transversal, igual que en
# ITEMS_ORDEN/ITEMS_SEP).
ITEMS_MODIFICACION_ORDEN = ["mod_diseno", "mod_especificaciones", "mod_cubicaciones",
                            "mod_cronograma", "mod_presupuesto", "mod_planos", "mod_otros",
                            "mod_solicitud", "mod_coherencia"]

TIPO_DOC_LABELS_MODIFICACION = {
    "mod_diseno":              "Anexo — Diseño hidráulico, agronómico u otros diseños",
    "mod_especificaciones":    "Anexo — Especificaciones técnicas",
    "mod_cubicaciones":        "Anexo — Cubicaciones",
    "mod_cronograma":          "Anexo — Cronograma",
    "mod_presupuesto_original": "Anexo — Presupuesto original (del proyecto aprobado)",
    "mod_presupuesto":         "Anexo — Presupuesto modificado",
    "mod_planos":              "Anexo — Planos modificados",
    "mod_plano_original":      "Anexo — Plano original (del proyecto aprobado)",
    "mod_otros":               "Anexo — Otros Documentos",
    "mod_solicitud":           "Anexo — Solicitud de Modificación",
    "mod_cuadro_variables":    "Anexo — Cuadro de Variables de Concurso",
}
# "mod_presupuesto_original" es SOLO un tipo de documento, no un ítem de ITEMS_MODIFICACION — el
# presupuesto ya aprobado del proyecto original no se "revisa" de nuevo (CNR ya lo aprobó), es
# puro dato de referencia para la comparación en la pestaña "Presupuesto". Por eso vive en este
# diccionario pero NO en `ITEMS_MODIFICACION`/`ITEMS_MODIFICACION_ORDEN` — no tiene checklist ni
# tarjeta de "Revisar ítem" propia (mismo criterio que el presupuesto general resumen en la
# Revisión normal, que tampoco es un ítem aparte, se extrae del ítem "Presupuesto").


# ─── RESUMEN DEL PROYECTO (ficha tipo formulario) ──────────────────────────────
# Campos mínimos según la ficha del revisor. La IA autocompleta lo que puede; el
# revisor completa/edita el resto. tipo: "text" | "textarea" | "sino".
RESUMEN_SECCIONES = [
    {"titulo": "Identificación", "campos": [
        {"key": "codigo",          "label": "Código proyecto",     "tipo": "text", "auto": "codigo_sep"},
        {"key": "postulante",      "label": "Postulante",          "tipo": "text", "auto": "postulante"},
        {"key": "comuna",          "label": "Comuna",              "tipo": "text"},
        {"key": "consultor",       "label": "Consultor",           "tipo": "text"},
        {"key": "nombre_proyecto", "label": "Nombre del proyecto", "tipo": "textarea", "auto": "nombre"},
        {"key": "estrato",         "label": "Estrato",             "tipo": "text"},
        {"key": "costo_total_uf",  "label": "Costo total (UF)",    "tipo": "text",
         "linea_con": "costo_total_final_uf"},
        # Costo tras la versión final del presupuesto (puede cambiar por observaciones resueltas
        # con un presupuesto corregido). `manual`: NO se le pide a la IA en el autocompletado
        # (`resumir_proyecto`) — el expediente trae ambas versiones del presupuesto y la IA lo
        # llenaría con el costo inicial, dejando un "final" falso que alimenta la nota del SEP.
        # (`costo_total_uf`, en cambio, sí se autocompleta.) Emparejado con él en la misma fila
        # del informe (informe_resumen.html) para comparar inicial vs. final de un vistazo.
        {"key": "costo_total_final_uf", "label": "Costo total final (UF)", "tipo": "text",
         "manual": True},
    ]},
    {"titulo": "1. Proyecto / Legal", "campos": [
        {"key": "servidumbres", "label": "Servidumbres", "tipo": "sino"},
        {"key": "indap",        "label": "INDAP",        "tipo": "sino"},
        {"key": "rut",          "label": "RUT",          "tipo": "text"},
        {"key": "art4",         "label": "Art. 4°",      "tipo": "sino"},
        {"key": "coord_e",      "label": "Coordenada E", "tipo": "text"},
        {"key": "coord_n",      "label": "Coordenada N", "tipo": "text"},
        {"key": "coord_h",      "label": "Huso (H)",     "tipo": "text"},
    ]},
    {"titulo": "2. Solicitante", "campos": [
        {"key": "proyectos_asociados", "label": "Proyectos asociados", "tipo": "textarea"},
    ]},
    {"titulo": "3. Predios", "campos": [
        {"key": "superficie_predial",   "label": "Superficie Cert. Avalúo", "tipo": "text"},
        {"key": "rol",                  "label": "Rol",                    "tipo": "text"},
        {"key": "clase",                "label": "Clase declarada en SEP", "tipo": "text",
         "linea_con": "superficie_clase_sep"},
        {"key": "superficie_clase_sep", "label": "Superficie (SEP)",       "tipo": "text"},
        {"key": "predio_bonificado",    "label": "Predio bonificado",      "tipo": "text"},
        {"key": "tenencia",             "label": "Tenencia",               "tipo": "text"},
    ]},
    {"titulo": "4. Derechos de agua (DAA)", "campos": [
        {"key": "daa", "label": "Derechos de aprovechamiento de aguas", "tipo": "textarea"},
    ]},
    {"titulo": "5. Uso actual del suelo", "campos": [
        {"key": "uso_actual_suelo", "label": "Uso Actual Suelo (SEP)", "tipo": "textarea"},
    ]},
    {"titulo": "6. Obras", "campos": [
        {"key": "obras", "label": "Obras del proyecto", "tipo": "textarea"},
    ]},
    {"titulo": "7. Cultivo y superficie", "campos": [
        {"key": "cultivo_superficie", "label": "Cultivo y superficie", "tipo": "textarea"},
    ]},
    {"titulo": "Características de obras", "campos": [
        {"key": "caracteristicas_obras_resumen", "label": "Características obras", "tipo": "textarea",
         "maxlen": 400, "resumen_ia": "resumen breve, en prosa, con las características técnicas "
         "del proyecto — este texto se transcribe al SEP. Menciona lo que corresponda según las "
         "obras del proyecto: tipo de sistema de riego (goteo/aspersión/carrete) y superficie en "
         "ha; bomba — marca, modelo y potencia; generación fotovoltaica — potencia en KW y N° de "
         "paneles; invernadero — tipo y dimensión en m²; acumulador — marca y capacidad en m³; y "
         "cualquier otra obra con sus datos técnicos propios. Ejemplo: \"Sistema de riego por "
         "goteo para 0.25 ha, con electrobomba Pedrollo PKm 75 1HP, generación fotovoltaica de "
         "1.5 KW con 4 paneles, Invernadero tipo túnel de 60 m² y acumulador Scall de 100 m³\". "
         "APUNTA A 350 caracteres para no pasarte del tope"},
        {"key": "volumen_embalsado",   "label": "Volumen embalsado (m³)", "tipo": "text"},
        {"key": "fv_kwp",              "label": "FV (KWp)",               "tipo": "text"},
        {"key": "n_placas",            "label": "N° placas",              "tipo": "text"},
        {"key": "electrificacion_kva", "label": "Electrificación (KVA)",  "tipo": "text"},
        {"key": "generador_kva",       "label": "Generador (KVA)",        "tipo": "text"},
        {"key": "q_extraccion",        "label": "Q extracción (l/s)",     "tipo": "text"},
    ]},
]

# Campos Sí/No (para validar/normalizar lo que devuelva la IA)
RESUMEN_CAMPOS_SINO = {c["key"] for sec in RESUMEN_SECCIONES for c in sec["campos"]
                       if c["tipo"] == "sino"}
# Todas las claves válidas del resumen
RESUMEN_KEYS = [c["key"] for sec in RESUMEN_SECCIONES for c in sec["campos"]]
# Campos que solo registra el revisor a mano — la IA no los completa (ver `resumir_proyecto`)
RESUMEN_CAMPOS_MANUALES = {c["key"] for sec in RESUMEN_SECCIONES for c in sec["campos"]
                           if c.get("manual")}
# Tope de caracteres por campo, para los que declaran `maxlen` (hoy solo "Características obras")
RESUMEN_MAXLEN = {c["key"]: c["maxlen"] for sec in RESUMEN_SECCIONES for c in sec["campos"]
                  if c.get("maxlen")}


def _limitar_texto(texto: str, maxlen: int) -> str:
    """Recorta `texto` a `maxlen` caracteres COMO MÁXIMO, cortando en un límite natural para que
    no quede una frase a medias.

    Hace falta porque pedirle el largo a la IA en el prompt NO alcanza: los modelos no cuentan
    caracteres de forma confiable y devolvían textos más largos que el tope, que el revisor tenía
    que recortar a mano (el `maxlength` del `<textarea>` tampoco ayuda — solo limita lo que se
    ESCRIBE a mano, no lo que se carga por código). El tope se aplica acá, en el único punto donde
    se normalizan los valores devueltos por la IA, así vale para cualquier campo que declare
    `maxlen` en `RESUMEN_SECCIONES`, no solo el actual.

    Orden de preferencia del corte: (1) el último final de oración que quepa (. ; \\n),
    siempre que exista alguno past los primeros 10 chars — así una oración que termina
    temprano igual cierra limpio en vez de quedar con "…"; (2) si no hay ningún límite
    natural, la última palabra entera + "…". El resultado NUNCA supera `maxlen`."""
    texto = (texto or "").strip()
    if len(texto) <= maxlen:
        return texto

    recorte = texto[:maxlen]
    corte_oracion = max(recorte.rfind(". "), recorte.rfind("; "),
                        recorte.rfind(".\n"), recorte.rfind("\n"))
    if recorte.endswith("."):
        corte_oracion = max(corte_oracion, len(recorte) - 1)
    # Un fin de oración solo vale si deja al menos ~1/3 del tope: con un umbral más bajo, un punto
    # de abreviatura ("Art.", "N°.") dejaba fragmentos inservibles ("Debe cumplir Art.").
    if corte_oracion >= max(40, maxlen // 3):
        return recorte[:corte_oracion + 1].strip()

    corte_palabra = recorte[:maxlen - 1].rfind(" ")   # -1: deja lugar para el "…"
    if corte_palabra > 0:
        return recorte[:corte_palabra].rstrip(" ,;:") + "…"
    return recorte[:maxlen - 1] + "…"


def _propuesta_de_texto(texto: str) -> str:
    """Devuelve solo el ÚLTIMO párrafo de una observación en formato "análisis + propuesta"
    (dos párrafos separados por línea en blanco — ver "REDACCIÓN DEL CAMPO texto" del prompt
    principal y el "FORMATO DE fundamento" de la evaluación de respuestas). Es la parte breve y
    accionable — la única relevante para los previews que otras llamadas a la IA reciben (que
    otro ítem no repita el hallazgo, juzgar si una respuesta resuelve). El párrafo de análisis es
    contexto extenso para el revisor, no aporta ahí y solo gastaría más tokens de entrada.

    Si el texto no tiene el formato de dos párrafos (nota informativa, observación agregada a
    mano, dato legado de antes de este formato), no hay nada que recortar: se devuelve completo,
    igual que siempre."""
    t = (texto or "").strip()
    partes = re.split(r"\n\s*\n", t)
    return partes[-1].strip() if len(partes) > 1 else t


# Documentos que alimentan cada verificación numérica determinística (independiente del ítem
# SEP que se esté revisando) — usado por analizar_item() y por las rutas de extracción de la
# página "Chequeo de Cálculos" en main.py.
# "hidraulico" y "agronomico" se solapan a propósito en diseno_hidraulico/diseno_agronomico:
# en la práctica el consultor a veces mete datos agronómicos dentro del documento clasificado
# como diseño hidráulico (o viceversa), o entrega un solo documento combinado con ambos
# cálculos — si cada extracción solo mirara su propio tipo_doc, se perdería esa información
# según cómo haya quedado clasificado el archivo. Cada extracción igual solo saca del texto los
# datos que le corresponden (Haiku recibe instrucciones específicas por tipo de cálculo), así
# que darles el mismo pool de documentos no mezcla resultados, solo evita el falso negativo.
# Ítems que NO reciben la lista de "observaciones ya registradas en otros ítems" (ver
# `_analizar_grupo`): su documento es propio y su checklist no cruza con el de ningún otro, así
# que no tienen con qué repetir y el bloque sería solo ruido y costo.
#
# CRITERIO para agregar uno acá: su checklist NO debe pedir contrastar contra el contenido de
# otro ítem. Si dice "coincide con…", "coherente con…", "cuadra con…" apuntando a otro ítem,
# NO va — justamente ahí es donde nace la repetición.
#
# Evaluados y DESCARTADOS a propósito (ago-2026), pese a haber sido propuestos:
#   • cubicaciones        — su checklist cruza explícitamente con diseño hidráulico, planos de
#                           tecnificación, memoria de superficies, planos de obras civiles y
#                           diseño FV; además comparte su documento con Presupuesto (que lo
#                           recibe en su `tipo_docs`). Es de los ítems con MÁS riesgo de repetir.
#   • memoria_superficies — su punto (6) exige que los resultados "cuadren exactamente con los
#                           usados en Identificación del área de riego", y va casi al final de la
#                           tanda (posición 17), o sea con casi todas las observaciones previas ya
#                           acumuladas. Las superficies son el tema más transversal del expediente.
#   • identificacion_riego — cruza con memoria de superficies y con el plano de tecnificación; y
#                           al ir en posición 2 la lista está casi vacía, así que excluirlo no
#                           ahorra nada de todos modos.
ITEMS_SIN_OBS_PREVIAS = {"cronograma"}

DOCS_VERIFICACION = {
    "hidraulico": ["diseno_hidraulico", "diseno_agronomico", "planos_tecnificacion",
                   "especificaciones_tecnicas", "pruebas_bombeo"],
    "agronomico": ["diseno_agronomico", "diseno_hidraulico", "estudio_suelos",
                   "memoria_superficies"],
    "energetico": ["diseno_fotovoltaico", "reporte_explorador_solar", "presupuesto_electrico",
                   "diseno_hidraulico"],
}

# Documentos PRINCIPALES de cada sección del Chequeo de cálculos: reciben primero el presupuesto
# de texto de la extracción; el resto del grupo es APOYO (solo lo que sobre, con tope por
# documento mientras los principales vengan recortados). Antes todo competía por igual y un
# manual largo podía dejar recortada la memoria del diseño (dic-2026).
DOCS_VERIFICACION_PRINCIPALES = {
    "hidraulico": {"diseno_hidraulico"},
    "agronomico": {"diseno_agronomico", "estudio_suelos"},
    "energetico": {"diseno_fotovoltaico", "reporte_explorador_solar"},
}
TOPE_APOYO_POR_DOC = 5000
RESERVA_APOYO_MAX = 15000


def _documentos_para_verificacion(grupo_key: str, documentos: list) -> list:
    """Retorna los documentos que alimentan la verificación numérica determinística
    (hidraulico/agronomico/energetico) de la página "Chequeo de Cálculos"."""
    tipos = set(DOCS_VERIFICACION.get(grupo_key, []))
    return [d for d in documentos if d.get("tipo_doc") in tipos]


MAX_IMG_EJE = 14   # tope de imágenes (páginas) por revisión de grupo, para controlar costo

# Tope de imágenes para `evaluar_respuesta_subsanacion` — mucho menor que MAX_IMG_EJE porque acá
# no se revisa el ítem completo, solo se verifica si UNA observación puntual quedó resuelta en el
# documento nuevo/corregido. Sin cuadrantes ampliados (`render_plano_tiles`, 5 imágenes por
# página): esta evaluación es de verificación, no de lectura fina de cotas — se prioriza costo
# bajo (Sonnet 4.6/texto sigue siendo el camino por defecto; visión y Sonnet 5 solo se activan si
# de verdad hay un documento escaneado/plano/prueba de bombeo de por medio, ver más abajo).
MAX_IMG_SUBSANACION = 6

# Tipos de documento que son PLANOS: van a visión SIEMPRE que el archivo exista (aunque el PDF
# tenga capa de texto — un plano exportado de AutoCAD suele traer las cotas/textos extraíbles,
# pero la geometría del trazado solo se ve en imagen), y se renderizan en ALTA RESOLUCIÓN con
# cuadrantes ampliados (render_plano_tiles) en vez del renderizado básico de página completa —
# pensado para dibujos grandes donde el texto/cotas se pierden a escala normal.
# "identificacion_riego" se agregó jul-2026: ese documento delimita el área de riego sobre un
# plano/mapa del predio con las superficies anotadas gráficamente (polígonos, rótulos de
# hectáreas) — el texto extraído del PDF no captura esas anotaciones, así que sin visión la IA
# no las "ve" y puede observar por error que la superficie no está declarada.
TIPOS_PLANO_VISION = {"planos_tecnificacion", "planos_obras_civiles", "plano_ubicacion",
                       "identificacion_riego",
                       # Modificaciones (nov-2026): sin esto, un plano vectorial con algo de texto
                       # nunca se veía como imagen y el ítem "Planos modificados" no podía revisar
                       # ubicaciones ni trazados; el plano original va por visión para compararlo.
                       "mod_planos", "mod_plano_original"}

# Tipos que van a visión SIEMPRE que el archivo exista, igual que TIPOS_PLANO_VISION, pero SIN
# el renderizado en cuadrantes (no son dibujos grandes — usan el renderizado básico de página
# completa). "pruebas_bombeo" se agregó jul-2026: el informe suele traer una tabla de datos
# (caudal, tiempos, niveles) y la curva de descenso/recuperación como GRÁFICO — ninguno de los
# dos se captura en el texto extraído del PDF, así que sin visión la IA solo "conocía" la mitad
# del documento (la parte narrativa), sin poder leer la tabla ni ver la forma de la curva.
TIPOS_SIEMPRE_VISION = TIPOS_PLANO_VISION | {"pruebas_bombeo"}

# Tipos EXCLUIDOS del pool de documentos de Coherencia Global (jul-2026) — financieros, sin
# señal de coherencia CRUZADA entre documentos de diseño (no son planos, no son cálculos, no
# describen equipos): su volumen puede ser alto (proyectos reales con 10+ cotizaciones/facturas)
# sin aportar nada al cierre transversal, y ya se revisan a fondo en su propio ítem SEP
# (Cotizaciones y Facturas, Cotizaciones, Declaración IVA) — incluirlos de nuevo en Coherencia es
# puro costo, sin beneficio.
#
# REQUISITO para agregar un tipo acá: debe tener un ítem propio en ITEMS_SEP que lo analice. Si
# no lo tiene, excluirlo de Coherencia lo deja INVISIBLE para la IA en toda la app (bug real
# jul-2026: se excluyeron "antecedentes_legales" y "lista_beneficiarios" asumiendo que tenían
# ítem propio — no lo tienen, Coherencia era el ÚNICO lugar donde se leían, y encima el
# checklist de Coherencia depende de los antecedentes legales para verificar que el caudal de
# diseño no exceda el derecho de agua y que la superficie respete el título de dominio).
# Ver el test de cobertura en CLAUDE.md → "Auditoría general".
#
# Deliberadamente NO incluye "especificaciones_tecnicas" (aunque también puede tener volumen
# alto, ej. manuales de equipos mezclados con la memoria técnica) porque el propio checklist de
# Coherencia exige cruzar specs de equipos contra el resto del diseño (ej. "la potencia del
# sistema FV cubre la bomba del diseño hidráulico") — excluirlo arriesgaría perder justo el
# hallazgo para el que existe este ítem, así que ahí el ahorro debe venir de otro lado (el
# reparto adaptativo ya evita gastar de más en manuales cortos).
TIPOS_EXCLUIDOS_COHERENCIA = {"cotizaciones_facturas", "cotizaciones", "declaracion_iva"}

# Red de seguridad del requisito de arriba: si alguna vez se agrega a la lista un tipo que NO
# tiene ítem propio, se saca automáticamente de la exclusión (vuelve a Coherencia, que sería su
# único lugar de análisis) y se avisa en el log, en vez de dejarlo invisible en silencio.
_TIPOS_CON_ITEM_PROPIO = {td for it in ITEMS_SEP.values() for td in it.get("tipo_docs", [])}
_sin_item = TIPOS_EXCLUIDOS_COHERENCIA - _TIPOS_CON_ITEM_PROPIO
if _sin_item:
    print(f"⚠️ TIPOS_EXCLUIDOS_COHERENCIA incluye tipos sin ítem propio {sorted(_sin_item)} — "
          f"se reincorporan a Coherencia para no dejarlos sin analizar en ninguna parte.")
    TIPOS_EXCLUIDOS_COHERENCIA = TIPOS_EXCLUIDOS_COHERENCIA & _TIPOS_CON_ITEM_PROPIO
del _sin_item


# ── Verificación numérica determinística (hidráulica y agronómica) ─────────────
# En vez de que la IA haga la matemática de memoria a partir de texto libre, se extraen los
# datos numéricos declarados por el consultor (Haiku, extracción barata) y se recalculan con
# las mismas fórmulas del Diseñador de Riego (calculos_riego.py) — Hazen-Williams y la cadena
# agronómica ETo→ETc→AD→Dn→Fr→Db. El resultado se inyecta como bloque de alta confianza en el
# prompt de _analizar_grupo, distinto de "criterios de énfasis" (eso es criterio; esto es cálculo).

MAX_TOKENS_EXTRACCION = 1500


def _etiquetar_versiones_docs(docs_grupo: list) -> list:
    """Ordena `docs_grupo` por `fecha_subida` (ascendente) y, dentro de cada `tipo_doc`, etiqueta
    en `nombre_original` a qué PRESENTACIÓN pertenece cada documento cuando hay más de una.

    Agrupa por DÍA CALENDARIO de subida, no por documento individual: dos documentos del mismo
    tipo subidos el mismo día (ej. "Memoria" + "Anexo de curvas" de una misma entrega, con
    segundos de diferencia) son COMPLEMENTARIOS — ninguno reemplaza al otro, así que no se
    etiquetan entre sí. Solo cuando hay días distintos de por medio se etiqueta la presentación
    más antigua como "versión anterior" y la del día más reciente como "versión más reciente" —
    en este flujo, entre una presentación y una corrección median días o semanas (todo el ciclo
    de revisar → observar → que el consultor corrija → responder), así que un salto de día
    calendario separa ambos casos con margen suficiente.

    Bug real corregido sep-2026: la versión anterior etiquetaba por documento individual, así que
    3 archivos subidos el mismo día (mismo tipo_doc, ej. uno por cada adjunto a distintas
    observaciones) se leían como "presentación 1 de 3", "2 de 3", "3 de 3" — el usuario reportó
    ver "documento 2 de 5" cuando en realidad eran solo 2 presentaciones reales (la inicial y la
    de respuesta), cada una con varios archivos."""
    docs_ordenados = sorted(docs_grupo, key=lambda d: d.get("fecha_subida") or "")
    dias_por_tipo: dict = {}
    for d in docs_ordenados:
        tipo = d.get("tipo_doc", "")
        dia = (d.get("fecha_subida") or "")[:10]
        dias = dias_por_tipo.setdefault(tipo, [])
        if not dias or dias[-1] != dia:
            dias.append(dia)

    resultado = []
    for d in docs_ordenados:
        tipo = d.get("tipo_doc", "")
        dias = dias_por_tipo.get(tipo, [])
        total_dias = len(dias)
        if total_dias > 1:
            dia_doc = (d.get("fecha_subida") or "")[:10]
            n_dia = dias.index(dia_doc) + 1
            if n_dia == total_dias:
                sufijo = " [versión más reciente]"
            else:
                sufijo = f" [presentación {n_dia} de {total_dias} — versión anterior]"
            d = {**d, "nombre_original": (d.get("nombre_original") or "") + sufijo}
        resultado.append(d)
    return resultado


def _solo_version_vigente(docs_grupo: list) -> list:
    """Filtra `docs_grupo` dejando, por cada `tipo_doc`, SOLO los documentos de la presentación
    más reciente — agrupando por día calendario de `fecha_subida`, mismo criterio que
    `_etiquetar_versiones_docs`. Las presentaciones anteriores quedan afuera por completo.

    Pensada para EXTRACCIÓN NUMÉRICA (Chequeo de Cálculos, sep-2026): a diferencia de la
    evaluación de respuestas — donde el documento viejo sigue siendo antecedente útil para juzgar
    si una observación quedó resuelta —, acá no aporta nada tener el dato antiguo en el contexto:
    es más seguro no dárselo, así no hay riesgo de que la IA mezcle cifras de dos presentaciones
    distintas de un mismo tipo de documento (ej. Db original vs. Db recalculado tras observar)."""
    docs_ordenados = sorted(docs_grupo, key=lambda d: d.get("fecha_subida") or "")
    ultimo_dia_por_tipo: dict = {}
    for d in docs_ordenados:
        ultimo_dia_por_tipo[d.get("tipo_doc", "")] = (d.get("fecha_subida") or "")[:10]
    return [d for d in docs_ordenados
            if (d.get("fecha_subida") or "")[:10] == ultimo_dia_por_tipo.get(d.get("tipo_doc", ""))]


def _texto_grupo_para_extraccion(docs_grupo: list, max_chars: int = 60000,
                                 grupo: str = None) -> str:
    """Texto combinado del grupo para una extracción numérica (Haiku). El presupuesto se
    reparte de forma ADAPTATIVA entre los documentos (`_repartir_presupuesto`, water-filling) —
    antes se asignaba por orden de llegada y un primer archivo largo dejaba a los demás
    completamente fuera; luego se pasó a una cuota FIJA por documento, que desperdiciaba margen
    en manuales/folletos cortos en vez de dárselo a los documentos densos que sí lo necesitan.
    Cada documento se trunca conservando inicio + final (los resultados declarados por el
    consultor suelen estar en las conclusiones, al final del documento).

    Con `grupo` (sección del Chequeo de cálculos) se prioriza: los documentos PRINCIPALES
    (`DOCS_VERIFICACION_PRINCIPALES`) se reparten primero; los de APOYO quedan después, bajo un
    encabezado propio, con lo que sobre (máx. `RESERVA_APOYO_MAX` y `TOPE_APOYO_POR_DOC` c/u
    si los principales no caben completos). Sin principales en el grupo: reparto parejo."""
    docs_utiles = [d for d in docs_grupo
                   if d.get("texto_extraido", "").strip() not in ("", "__PDF_ESCANEADO__")]
    if not docs_utiles:
        return ""
    principales_tipos = DOCS_VERIFICACION_PRINCIPALES.get(grupo or "")
    if principales_tipos:
        princ = [d for d in docs_utiles if d.get("tipo_doc") in principales_tipos]
        apoyo = [d for d in docs_utiles if d.get("tipo_doc") not in principales_tipos]
        if princ and apoyo:
            largo = lambda d: len(d.get("texto_extraido", "").strip())
            reserva = min(sum(min(largo(d), TOPE_APOYO_POR_DOC) for d in apoyo), RESERVA_APOYO_MAX)
            total_princ = sum(largo(d) for d in princ)
            budget_princ = min(total_princ, max_chars - reserva)
            completos = total_princ <= budget_princ
            budget_apoyo = max_chars - budget_princ
            tam_apoyo = [largo(d) if completos else min(largo(d), TOPE_APOYO_POR_DOC) for d in apoyo]
            pres_p = _repartir_presupuesto([largo(d) for d in princ], budget_princ, minimo=4000)
            pres_a = [min(b, t) for b, t in
                      zip(_repartir_presupuesto(tam_apoyo, budget_apoyo, minimo=1500), tam_apoyo)]
            def _bloque(d, budget):
                t = _truncar_inteligente(d.get("texto_extraido", "").strip(), budget)
                label = d.get("tipo_doc_label") or d.get("tipo_doc", "")
                return f"--- {label} ({d.get('nombre_original','')}) ---\n{t}"
            partes = [_bloque(d, b) for d, b in zip(princ, pres_p)]
            partes.append("=== DOCUMENTOS DE APOYO (usar solo para datos que no estén en los "
                          "documentos principales anteriores; ante contradicción, manda el principal) ===")
            partes += [_bloque(d, b) for d, b in zip(apoyo, pres_a)]
            return "\n\n".join(partes)
    tamanos = [len(d.get("texto_extraido", "").strip()) for d in docs_utiles]
    presupuestos = _repartir_presupuesto(tamanos, max_chars, minimo=4000)
    partes = []
    for d, budget in zip(docs_utiles, presupuestos):
        t = _truncar_inteligente(d.get("texto_extraido", "").strip(), budget)
        label = d.get("tipo_doc_label") or d.get("tipo_doc", "")
        partes.append(f"--- {label} ({d.get('nombre_original','')}) ---\n{t}")
    return "\n\n".join(partes)


def _extraer_json_simple(content: str) -> dict:
    try:
        start = content.find("{")
        end = content.rfind("}") + 1
        if start >= 0 and end > start:
            return json.loads(content[start:end])
    except json.JSONDecodeError:
        pass
    return {}


async def _extraer_datos_hidraulicos(docs_grupo: list, n_sistemas: int = 1) -> dict:
    """Extrae los tramos de tubería (caudal, diámetro, longitud, material) declarados en el
    diseño hidráulico. Nunca inventa: usa null si un dato no aparece en el texto.

    `n_sistemas`: 1 o 2 — mismo N° de sistemas de riego GLOBAL del proyecto que usa el Chequeo
    Agronómico (un proyecto con 2 sistemas de riego tiene 2 diseños hidráulicos distintos, uno
    por sistema — no puede declarar 2 en Agronómico y 1 en Hidráulico). Si es 2, se le pide a la
    IA identificar los tramos de CADA sistema por separado (normalmente en bloques con su propio
    encabezado, igual que en el cálculo agronómico).
    Retorna siempre {"sistemas": [ {"tramos": [...]}, ... ]} — un objeto por sistema."""
    texto = _texto_grupo_para_extraccion(docs_grupo, grupo="hidraulico")
    if not texto.strip():
        return {}
    n = 2 if n_sistemas == 2 else 1
    if n == 2:
        instr_sistemas = (
            "\n\nEste proyecto declara 2 SISTEMAS DE RIEGO DISTINTOS (ej. un sector con goteo y "
            "otro con aspersión), cada uno con su propio diseño hidráulico. Los consultores "
            "habitualmente presentan los tramos de cada sistema en un bloque separado, con su "
            "propio encabezado o título. Identifica cada bloque y extrae sus tramos POR "
            "SEPARADO — NO mezcles tramos de un sistema con otro. Responde el array \"sistemas\" "
            "con EXACTAMENTE 2 objetos, en el mismo orden en que aparecen los encabezados en el "
            "expediente (el que aparece primero en el texto va primero en el array).")
    else:
        instr_sistemas = "\n\nEste proyecto declara un solo sistema de riego. Responde el array \"sistemas\" con exactamente 1 objeto."
    prompt = f"""Extrae del siguiente expediente los TRAMOS de tubería del diseño hidráulico
(matriz, terciaria, lateral, succión, etc.) con sus datos numéricos declarados.
{instr_sistemas}

Para "diametro_mm": si el expediente distingue diámetro INTERIOR de diámetro comercial/exterior
(ej. tabla de especificaciones del fabricante, o el propio cálculo Hazen-Williams del consultor
usa un diámetro distinto al nominal), extrae el INTERIOR — es el que exige la fórmula. Si el
expediente solo da un diámetro sin aclarar cuál es, extrae ese (el revisor lo corrige después con
el catálogo de tuberías comerciales de la app si corresponde a uno distinto al interior real).

También extrae, si el expediente los declara, la PÉRDIDA DE CARGA que el propio consultor
calculó para cada tramo; en tramos con salidas distribuidas (terciaria/secundaria porta-laterales,
lateral con emisores), el N° DE SALIDAS y el FACTOR DE SALIDAS MÚLTIPLES (F de Christiansen,
ej. 0,36) que usó, si los declara; y — una vez por sistema, no por tramo — la ALTURA MANOMÉTRICA TOTAL
(AMT/CDT), el CAUDAL DE DISEÑO que usó para dimensionar el equipo de bombeo (puede ser distinto
del caudal de cada tramo individual), el DESNIVEL del área de riego (diferencia de cota entre la
fuente/bomba y el punto más desfavorable, en metros) y las PÉRDIDAS DE CARGA EN EL CABEZAL de
control (filtros, válvulas, medidores, etc., en metros — a veces declaradas como "pérdidas
menores" o "pérdidas localizadas"). Si la bomba es SUMERGIBLE (pozo/noria), extrae aparte en
"prof_bomba_m" la profundidad desde la que eleva el agua (nivel dinámico o profundidad de
instalación de la bomba que use el consultor en su CDT) — NO la sumes al desnivel.

NO inventes ni calcules nada — si un dato no aparece explícitamente, usa null.
Responde SOLO este JSON, sin texto adicional:
{{"sistemas": [
{{"tramos": [{{"nombre": "ej: Matriz / Lateral crítico", "caudal_ls": number|null,
"diametro_mm": number|null, "longitud_m": number|null,
"material": "pvc"|"pe"|"aluminio"|null, "velocidad_declarada_ms": number|null,
"hf_declarada_mca": number|null, "n_salidas_declarado": number|null,
"f_salidas_declarado": number|null}}],
"amt_declarada_m": number|null, "caudal_bombeo_ls": number|null,
"desnivel_m": number|null, "perdida_cabezal_m": number|null, "prof_bomba_m": number|null}}
]}}

EXPEDIENTE:
{texto}"""
    try:
        client = _get_client()
        response = await asyncio.to_thread(
            client.messages.create,
            **_kw_haiku(MAX_TOKENS_EXTRACCION * n),
            messages=[{"role": "user", "content": prompt}],
        )
        _log_uso("2 · Chequeo · extracción hidráulica", response, _modelo_haiku())
        data = _extraer_json_simple(_texto_respuesta(response))
        sistemas = data.get("sistemas")
        if not isinstance(sistemas, list) or not sistemas:
            return {}
        return {"sistemas": sistemas[:n]}
    except Exception as e:
        print(f"⚠️ _extraer_datos_hidraulicos: {e}")
        return {}


# DT-05: rango de valores de Kc aceptados por CNR (Ley 18.450) para elaborar diseños de riego.
# Clave normalizada (minúsculas, sin tildes) → (Kc mínimo, Kc máximo). Fuente:
# normativa/DT-05_Rangos_Kc_Cultivos.txt — mantener sincronizado si ese archivo cambia.
KC_RANGOS_DT05 = {
    "alfalfa": (0.85, 1.00), "almendro": (0.95, 1.05), "arandano": (0.60, 1.00),
    "arroz": (1.05, 1.15), "avellano europeo": (0.70, 0.80), "cerezo": (1.00, 1.25),
    "ciruelo": (0.90, 1.15), "damasco": (0.80, 1.15),
    "duraznero y nectarino": (1.00, 1.15), "esparragos": (1.00, 1.10),
    "frambuesa": (0.70, 0.80), "granado": (0.80, 0.95), "kiwi": (1.10, 1.20),
    "limonero": (0.60, 0.80), "maiz": (1.00, 1.10), "manzano": (1.05, 1.25),
    "naranjo": (0.65, 0.90), "nogal": (0.90, 1.10), "olivo para mesa": (0.50, 0.80),
    "olivo para aceite": (0.40, 0.80), "palto": (0.75, 0.85), "papas": (1.00, 1.10),
    "peral": (1.00, 1.15), "pistacho": (1.10, 1.30), "pradera": (0.90, 1.05),
    "remolacha": (1.00, 1.10), "tabaco": (0.95, 1.10), "tomate": (1.00, 1.10),
    "tuna": (0.25, 0.35), "vides viniferas": (0.50, 0.60), "vid de mesa": (1.00, 1.30),
}

# Nombres/variantes comunes en Chile que no calzan literal con la columna "Cultivo" de DT-05
# (singular/plural, sinónimo, nombre de la fruta en vez del árbol) → clave canónica de arriba.
_KC_ALIAS_DT05 = {
    "palta": "palto", "paltas": "palto", "aguacate": "palto",
    "uva de mesa": "vid de mesa", "uvas de mesa": "vid de mesa",
    "uva vinifera": "vides viniferas", "uvas viniferas": "vides viniferas",
    "vid": "vid de mesa", "vides": "vides viniferas",
    "durazno": "duraznero y nectarino", "duraznos": "duraznero y nectarino",
    "nectarin": "duraznero y nectarino", "nectarina": "duraznero y nectarino",
    "nectarinas": "duraznero y nectarino",
    "cereza": "cerezo", "cerezas": "cerezo", "manzana": "manzano", "manzanas": "manzano",
    "pera": "peral", "peras": "peral", "naranja": "naranjo", "naranjas": "naranjo",
    "limon": "limonero", "limones": "limonero", "nuez": "nogal", "nueces": "nogal",
    "almendra": "almendro", "almendras": "almendro",
    "avellana": "avellano europeo", "avellanas": "avellano europeo",
    "avellano": "avellano europeo", "damascos": "damasco",
    "granada": "granado", "granadas": "granado", "kiwis": "kiwi",
    "arandanos": "arandano", "frambuesas": "frambuesa", "esparrago": "esparragos",
    "tomates": "tomate", "papa": "papas", "patata": "papas", "patatas": "papas",
    "maices": "maiz", "praderas": "pradera", "pasto": "pradera", "pastizal": "pradera",
    "tunas": "tuna", "pistachos": "pistacho", "ciruela": "ciruelo", "ciruelas": "ciruelo",
}


def _normalizar_cultivo(texto: str) -> str:
    import unicodedata
    s = (texto or "").strip().lower()
    s = "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")
    return " ".join(s.split())


def _buscar_rango_kc(cultivo: str):
    """Busca el rango Kc DT-05 para un cultivo declarado en texto libre (nombre exacto, alias
    común, o substring — ej. "Vid de mesa cv. Thompson Seedless"). Retorna (clave_canonica,
    kc_min, kc_max), o None si el cultivo no está cubierto por DT-05 o el nombre es ambiguo
    (ej. "olivo" solo, sin especificar mesa/aceite — mejor no adivinar)."""
    if not cultivo:
        return None
    s = _normalizar_cultivo(cultivo)
    if s in KC_RANGOS_DT05:
        return (s,) + KC_RANGOS_DT05[s]
    if s in _KC_ALIAS_DT05:
        clave = _KC_ALIAS_DT05[s]
        return (clave,) + KC_RANGOS_DT05[clave]
    candidatos = {k for k in KC_RANGOS_DT05 if k in s or s in k}
    for alias, clave in _KC_ALIAS_DT05.items():
        if alias in s or s in alias:
            candidatos.add(clave)
    if len(candidatos) == 1:
        clave = next(iter(candidatos))
        return (clave,) + KC_RANGOS_DT05[clave]
    return None


# Eficiencia de aplicación por método de riego — valores OFICIALES que el consultor debe usar
# para diseñar (Tabla 4 de la Guía Metodológica DT-24: Tendido 30 · Surcos 45 · Bordes 60 ·
# Aspersión 75 · Cinta 90 · Goteo 90). Se expresan como rango cruzando DT-24 (valor puntual) con
# DT-04 (rangos de referencia: aspersión 70-75, goteo/microaspersión 85-90), para no observar por
# una diferencia de un punto porcentual.
#
# Solo se mapean los sistemas que la app declara en el Chequeo. CARRETE queda deliberadamente
# FUERA: ni DT-24 ni DT-04 le fijan una eficiencia propia, y asignarle la de aspersión sería
# inventar — mismo criterio que `_buscar_rango_kc`, que devuelve None antes que adivinar.
EFICIENCIA_OFICIAL_POR_SISTEMA = {
    "Goteo":          (85, 90),
    "Microaspersión": (85, 90),
    "Aspersión":      (70, 75),
}


def _rango_eficiencia_oficial(sistema_riego: str):
    """(mín, máx) de eficiencia de aplicación admisible para el sistema declarado, o None si no
    hay valor oficial que aplicar (Carrete, Mixto, o sistema sin declarar)."""
    return EFICIENCIA_OFICIAL_POR_SISTEMA.get((sistema_riego or "").strip())


async def _extraer_datos_agronomicos(docs_grupo: list, n_sistemas: int = 1) -> dict:
    """Extrae los datos de la cadena de demanda agronómica declarados en el diseño, más los
    datos base del diseño de riego (superficie, caudal disponible, precipitación del sistema,
    horas disponibles) y lo que el consultor declara como caudal de diseño/tiempo de riego/N°
    de sectores. Nunca inventa: usa null si un dato no aparece en el texto.

    `n_sistemas`: 1 o 2 — cuántos sistemas de riego distintos declara el proyecto (fijado por
    el revisor en la página "Chequeo de Cálculos", ANTES de extraer). Si es 2, el expediente
    normalmente trae el cálculo de cada sistema en un bloque separado con su propio encabezado
    (ej. "Cálculo agronómico — Sector Goteo" / "Cálculo agronómico — Sector Aspersión") — se le
    pide a la IA identificar cada bloque y extraerlo por separado en vez de mezclar datos de
    ambos sistemas en un mismo campo (bug real detectado en producción: con un único bloque, la
    extracción tomaba en silencio los datos de un solo sistema sin avisar cuál).
    Retorna siempre {"sistemas": [ {...}, ... ]} — un objeto por sistema, en el mismo orden en
    que aparecen en el expediente."""
    texto = _texto_grupo_para_extraccion(docs_grupo, grupo="agronomico")
    if not texto.strip():
        return {}
    n = 2 if n_sistemas == 2 else 1
    if n == 2:
        instr_sistemas = (
            "\n\nEste proyecto declara 2 SISTEMAS DE RIEGO DISTINTOS (ej. un sector con goteo y "
            "otro con aspersión). Los consultores habitualmente presentan el cálculo de cada "
            "sistema en un bloque separado dentro del expediente, con su propio encabezado o "
            "título que lo identifica (ej. \"Sector Goteo\" / \"Sector Aspersión\"). Identifica "
            "cada bloque y extrae sus datos POR SEPARADO — NO mezcles datos de un sistema con "
            "otro en un mismo objeto. Responde el array \"sistemas\" con EXACTAMENTE 2 objetos, "
            "en el mismo orden en que aparecen los encabezados en el expediente (el que aparece "
            "primero en el texto va primero en el array).")
    else:
        instr_sistemas = "\n\nEste proyecto declara un solo sistema de riego. Responde el array \"sistemas\" con exactamente 1 objeto."
    prompt = f"""Extrae del siguiente expediente los datos del cálculo de demanda agronómica
(cultivo/especie principal del proyecto, capacidad de campo, punto de marchitez, densidad
aparente, profundidad radicular, Kc, evapotranspiración del mes crítico, factor de agotamiento
— también llamado "criterio de riego" o "% de agua aprovechable" en algunos documentos, es el
mismo dato —, eficiencia del sistema, presión de operación del emisor (goteros, aspersores o
cañón, según el sistema — en mca; si el documento la da en bar o kg/cm², conviértela a mca:
1 bar ≈ 10,2 mca, 1 kg/cm² ≈ 10 mca), caudal del emisor (en l/hr — SOLO goteros o
microaspersores; en Aspersión el caudal del aspersor va en "caudal_aspersor_m3h" y en Carrete
el del cañón en "caudal_canon_m3h", NO los repitas acá)),
además de los datos base del diseño de riego: superficie de riego del proyecto, caudal
disponible (fuente/derecho de agua), TIPO DE FUENTE del derecho de agua — "superficial" (río,
canal, estero, embalse, vertiente) o "subterranea" (pozo, noria, drenes) según lo declare el
estudio hidrológico o los antecedentes legales del derecho de aprovechamiento; usa null si el
expediente no lo deja explícito, precipitación (tasa de aplicación) del sistema de riego,
horas disponibles de riego al día, volumen de un ACUMULADOR/estanque/tranque regulador si el
proyecto declara uno (para aumentar el caudal instantáneo disponible respecto al de la fuente),
y lo que el consultor declara como resultado: caudal de diseño del sistema, tiempo de riego por
sector, y número de sectores de riego (en Aspersión/Carrete el expediente suele llamar a este
mismo dato "N° de posturas" en vez de "N° de sectores" — repórtalo igual en el campo
"n_sectores").
También extrae el SISTEMA DE RIEGO (Goteo, Microaspersión, Aspersión, o Carrete) y el
espaciamiento del sistema: si es Goteo/Microaspersión, distancia entre hileras, distancia entre
plantas o sobre hilera, N° de líneas de emisor y espaciamiento entre emisores (marco de
plantación del cultivo); si es Aspersión/Carrete, espaciamiento entre aspersores y entre
laterales (NO el marco de plantación — en aspersión/carrete no aplica). Si el sistema es
Aspersión o Carrete, extrae además la VIB (Velocidad de Infiltración Básica del suelo, mm/hr). Si el documento declara la
Humedad aprovechable TOTAL del suelo en mm (la lámina de agua disponible en la profundidad radicular, ANTES
de aplicar el umbral/criterio de riego), reporta "humedad_aprovechable_mm". NO la confundas con "Hd"/"Hr"/
lámina de reposición, que ya incluyen el umbral de riego: esa es la lámina neta (declarado.dn_mm), no la Ha.
Si solo aparece la lámina de reposición, deja humedad_aprovechable_mm en null.
Si el sistema es Aspersión, reporta "tipo_aspersion": "cobertura_total" (también "cobertura fija" o
"aspersión fija": todos los aspersores quedan instalados y no se mueven; puede regar por sectores o
etapas), "semimovil" (red fija, se mueven laterales o aspersores) o "movil" (tuberías y aspersores se
trasladan). Solo si el documento lo dice o lo describe; si no, null. En "n_aspersores_total" va el N°
total de aspersores del proyecto si se declara. En cobertura total, "n_aspersores_postura" son los que
riegan A LA VEZ (los de un sector), nunca el total si hay más de un sector.
Si el sistema es Aspersión, extrae también el N° de aspersores por postura y el caudal de UN
SOLO aspersor individual (dato de catálogo/ficha técnica del aspersor — NUNCA el caudal total
de la red ni el de la fuente/motobomba, que son órdenes de magnitud mayores). Repórtalo en
"caudal_aspersor_m3h" SIEMPRE en m³/hr — conviértelo si el documento lo da en otra unidad:
si viene en l/hr, divide por 1.000; si viene en l/s, multiplica por 3,6; si viene en l/min,
multiplica por 0,06. Presta atención especial a esta conversión — es un error real y frecuente
en la extracción: un caudal de aspersor típico es del orden de 0,3-2 m³/hr (algunas décimas a
pocas unidades), NUNCA varios l/s ni decenas de m³/hr — si el valor que encontraste está muy
fuera de ese rango, revisa si tomaste el caudal de la RED completa en vez del de un aspersor
individual, o si necesitas convertir la unidad.
MUY FRECUENTE — el documento NO siempre da el caudal individual del aspersor directamente: a
veces solo trae una tabla con "Caudal de Operación" (o "Caudal de diseño") junto al "N° de
Aspersores", donde ese caudal es el de TODOS los aspersores de la postura funcionando a la vez
(lo mismo que en esta app se llama caudal de diseño/caudal de operación de la postura), NO el de
uno solo. Si encuentras esa combinación — un caudal agregado + un N° de aspersores, pero SIN una
cifra explícita de caudal por aspersor individual — calcula "caudal_aspersor_m3h" en DOS PASOS
SEPARADOS, EN ESTE ORDEN, y verifica que aplicaste los dos (un error común es hacer solo el paso
1 y olvidar el paso 2, dejando el resultado en la unidad original en vez de m³/hr):
PASO 1 — divide el caudal agregado por el N° de aspersores (caudal individual, en la unidad
ORIGINAL del documento, todavía sin convertir).
PASO 2 — convierte ese resultado del Paso 1 a m³/hr con las reglas de arriba (si el caudal
agregado venía en l/s, ×3,6; si venía en l/hr, ÷1.000; si venía en l/min, ×0,06).
NUNCA copies el caudal agregado directo en "caudal_aspersor_m3h" (es una magnitud distinta —
postura completa, no un aspersor — típicamente 5-15 veces mayor que el individual), y NUNCA
reportes solo el resultado del Paso 1 sin el Paso 2 (típicamente 3-4 veces menor que el valor en
m³/hr correcto). Ejemplo completo: "Caudal de Operación: 3,3 l/s" + "N° de Aspersores: 10" →
Paso 1: 3,3 / 10 = 0,33 l/s (individual, AÚN EN l/s — este NO es el valor final, sigue en la
unidad original) → Paso 2: 0,33 × 3,6 = 1,188 m³/hr (ESTE es el valor final para
"caudal_aspersor_m3h"). El caudal agregado en sí (3,3 l/s en el ejemplo) igual repórtalo en el
campo de caudal de diseño del sistema — es el dato que se compara más abajo contra el recálculo
N°_aspersores × caudal_aspersor_m3h.
La densidad aparente ("da") SIEMPRE en g/cm³ (equivalente a g/cc, la unidad habitual en fichas de
suelo) — conviértela si el documento la da en otra unidad: si viene en kg/m³, divide por 1.000
(kg/m³ es 1.000 veces g/cm³, unidades técnicamente equivalentes en magnitud pero con esa escala
distinta). Presta atención especial a esta conversión: la densidad aparente de CUALQUIER suelo
real está entre 0,8 y 1,8 g/cm³ (nunca menos de 0,1 ni más de 2,2) — un valor de cientos o miles
(ej. 981) es kg/m³ sin convertir, no un suelo real. Mismo criterio si el documento trae un
desglose de suelo POR CAPAS/horizontes en vez de un solo valor: reporta igual "da" con el de la
capa superficial/más relevante (el desglose completo por capas se ingresa aparte, en el Chequeo
de Cálculos, no en esta extracción).
Si el sistema es CARRETE (cañón viajero), extrae ADEMÁS los datos distintivos de su diseño
operacional (metodología INIA-Carillanca): caudal de descarga del cañón según catálogo (m³/hr),
margen de sobredimensionamiento del caudal si se declara (%, normalmente 15-20%), radio de
alcance del cañón (m), velocidad del viento de diseño (m/s), longitud de la franja/pasada de
riego (m), ancho del potrero a regar (m — la dimensión perpendicular a las franjas, que se
divide en franjas paralelas; suele venir junto al largo del potrero para justificar las posturas),
velocidad de avance del carrete (m/hr), tiempo de cambio de postura o traslado del
cañón entre posturas si se declara (hr — normalmente ≈1,5 hr), el ángulo de sector o ángulo de
riego del cañón si se declara (° — INIA recomienda 200-220°, normalmente ≈210°), y — si el
consultor lo declara como resultado — la pluviometría media del cañón (mm/hr).
{instr_sistemas}

BLOQUE "declarado" — PRÉSTALE ATENCIÓN APARTE. Son los RESULTADOS que el propio consultor
publica en su memoria de cálculo, y sirven para contrastarlos contra el recálculo de la app: si
quedan en null, el revisor pierde toda la comparación. Búscalos en las tablas resumen, en los
cuadros de "resultados"/"parámetros de diseño" y en el texto corrido, no solo en un lugar. Los
consultores los rotulan de formas distintas — considera todos estos sinónimos:
• "dn_mm" — lámina neta · lámina de riego neta · dosis neta · dosis de riego neta (mm)
• "fr_dias" — frecuencia de riego · intervalo de riego · turno de riego · cada cuántos días
• "db_mm" — demanda bruta · lámina bruta · dosis bruta · lámina total · requerimiento bruto
  (mm/día o mm/riego)
• "caudal_diseno_ls" — caudal de diseño · caudal del sistema · caudal de operación · caudal
  requerido · Q diseño (l/s; si viene en m³/hr divide por 3,6; si viene en l/min divide por 60)
• "tiempo_riego_hr" — tiempo de riego · tiempo de aplicación · horas de riego por sector/postura
• "n_sectores" — N° de sectores · N° de turnos · N° de posturas (en Aspersión/Carrete es el
  mismo dato: repórtalo igual acá)
• "pluviometria_mmhr" — pluviometría media · tasa de aplicación · precipitación horaria del
  sistema (mm/hr)
Si el consultor da uno de estos valores por sector y también un total, reporta el POR SECTOR.

NO inventes ni calcules nada — si un dato no aparece explícitamente, usa null. Esto vale también
para el bloque "declarado": no lo deduzcas de otros datos, solo cópialo si está escrito.
Responde SOLO este JSON, sin texto adicional, donde cada objeto de "sistemas" tiene esta forma:
{{"sistemas": [
{{"cultivo": string|null, "sistema_riego": "Goteo"|"Microaspersión"|"Aspersión"|"Carrete"|null,
"distancia_hileras_m": number|null, "distancia_plantas_m": number|null,
"n_lineas_emisor": number|null, "espaciamiento_emisores_m": number|null,
"espaciamiento_aspersores_m": number|null, "espaciamiento_laterales_m": number|null,
"cc_pct": number|null, "pmp_pct": number|null, "da": number|null,
"prof_radicular_cm": number|null, "kc": number|null, "eto_dia_mm": number|null,
"factor_agotamiento_pct": number|null, "eficiencia_pct": number|null,
"presion_emisor_mca": number|null, "caudal_emisor_lhr": number|null,
"superficie_riego_ha": number|null, "caudal_disponible_ls": number|null,
"tipo_fuente_agua": "superficial"|"subterranea"|null,
"precipitacion_sistema_mmhr": number|null, "horas_disponibles_dia": number|null,
"volumen_acumulador_m3": number|null, "vib_mmhr": number|null, "humedad_aprovechable_mm": number|null,
"tipo_aspersion": "cobertura_total"|"semimovil"|"movil"|null, "n_aspersores_total": number|null,
"n_aspersores_postura": number|null, "caudal_aspersor_m3h": number|null,
"caudal_canon_m3h": number|null, "margen_sobredimensionamiento_pct": number|null,
"radio_alcance_m": number|null, "velocidad_viento_ms": number|null,
"longitud_franja_m": number|null, "ancho_potrero_m": number|null, "velocidad_avance_mh": number|null,
"tiempo_cambio_postura_hr": number|null, "angulo_sector_deg": number|null,
"declarado": {{"dn_mm": number|null, "fr_dias": number|null, "db_mm": number|null,
"caudal_diseno_ls": number|null, "tiempo_riego_hr": number|null, "n_sectores": number|null,
"pluviometria_mmhr": number|null}}}}
]}}

EXPEDIENTE:
{texto}"""
    try:
        client = _get_client()
        response = await asyncio.to_thread(
            client.messages.create,
            **_kw_haiku(MAX_TOKENS_EXTRACCION * n),
            messages=[{"role": "user", "content": prompt}],
        )
        _log_uso("2 · Chequeo · extracción agronómica", response, _modelo_haiku())
        data = _extraer_json_simple(_texto_respuesta(response))
        sistemas = data.get("sistemas")
        if not isinstance(sistemas, list) or not sistemas:
            return {}
        return {"sistemas": sistemas[:n]}
    except Exception as e:
        print(f"⚠️ _extraer_datos_agronomicos: {e}")
        return {}


def _diferencia_relevante(calculado: float, declarado: float, tolerancia_pct: float = 10) -> bool:
    if not calculado or declarado is None:
        return False
    return abs(calculado - declarado) / calculado * 100 > tolerancia_pct


def _bloque_verificacion_hidraulica(datos: dict, datos_agro: dict = None) -> str:
    """Punto de entrada: recibe {"sistemas": [ {"tramos": [...]}, ... ]} (1 o 2 sistemas de
    riego, mismo N° global que el Chequeo Agronómico) y arma el bloque de verificación
    hidráulica para inyectar en el prompt del ítem. Con 1 sistema es un solo bloque (igual que
    antes); con 2, cada sistema se recalcula por separado y se etiqueta explícitamente."""
    sistemas = (datos or {}).get("sistemas") or []
    if not sistemas:
        return ""
    # Marco del Agronómico (DEH, esp. emisores/aspersores) del mismo sistema — para el factor
    # de salidas múltiples de terciarias/laterales (`calculos_riego.salidas_multiples_tramo`).
    agros = (datos_agro or {}).get("sistemas") or []
    if len(sistemas) == 1:
        return _bloque_verificacion_hidraulica_sistema(sistemas[0], agros[0] if agros else None)
    bloques = []
    for i, s in enumerate(sistemas, start=1):
        cuerpo = _bloque_verificacion_hidraulica_sistema(s, agros[i - 1] if len(agros) >= i else None)
        if cuerpo:
            bloques.append(f"\n\n=== SISTEMA DE RIEGO {i} — DISEÑO HIDRÁULICO ===" + cuerpo)
    if not bloques:
        return ""
    return ("\n\nEste proyecto declara 2 sistemas de riego distintos — a continuación la "
            "verificación hidráulica de CADA sistema por separado. Trátalos de forma "
            "independiente: NO compares ni mezcles tramos/velocidades de un sistema con el "
            "otro — cada uno tiene su propio diseño y puede tener valores distintos y "
            "correctos.") + "".join(bloques)


def _bloque_verificacion_hidraulica_sistema(datos: dict, agro: dict = None) -> str:
    """Recalcula velocidad/pérdida de carga por tramo (Hazen-Williams) para UN sistema de
    riego y arma el bloque. Solo compara lo que efectivamente se pudo extraer.

    Además, si el expediente declara AMT/CDT y el caudal de diseño del equipo de bombeo, los
    surface como dato de referencia, y calcula una AMT/CDT parcial = Σ Hf de los tramos +
    desnivel del área de riego + pérdida de carga en el cabezal (ver
    `calculos_riego.amt_calculada_m`) — no es la cadena CDT completa (le falta succión aparte y
    margen de seguridad si el consultor no los declaró como un tramo/dato más), por eso se
    contrasta contra lo declarado en vez de reemplazarlo."""
    tramos = calculos_riego.anotar_salidas_multiples((datos or {}).get("tramos") or [], agro)
    lineas = []
    for t in tramos:
        q = t.get("caudal_ls")
        d = t.get("diametro_mm")
        if not q or not d:
            continue
        c = calculos_riego.C_HAZEN_WILLIAMS.get((t.get("material") or "").lower())
        sal = t.get("salidas") or {}
        r = calculos_riego.evaluar_tramo(q, d, t.get("longitud_m"), c, sal.get("f") or 1.0)
        nombre = t.get("nombre") or "Tramo"
        linea = (f"- {nombre}: Q={q} l/s, Ø={d} mm → V recalculada = {r['velocidad_ms']} m/s "
                 f"(Ø sugerido para V≤1,5 m/s: {r['diametro_sugerido_mm']} mm)")
        if r["hf_mca"] is not None:
            linea += f", Hf recalculada = {r['hf_mca']} mca (Hazen-Williams, C={c}"
            if sal.get("origen") in ("calculado", "declarado"):
                linea += (f", × F de salidas múltiples de Christiansen = {sal['f']} con N={sal['n']} "
                          f"salidas{' (N declarado)' if sal['origen'] == 'declarado' else ''}")
            elif sal.get("origen") == "sin_dato":
                linea += ", F=1: sin N° de salidas para corregir — la Hf real del tramo es menor"
            linea += ")"
            f_decl = t.get("f_salidas_declarado")
            if f_decl is not None and sal.get("origen") in ("calculado", "declarado") \
                    and abs(f_decl - sal["f"]) > 0.02:
                linea += (f" — el consultor usa F={f_decl}; Christiansen con N={sal['n']} da "
                          f"F={sal['f']}" + (" (subestima la pérdida de carga)" if f_decl < sal["f"] else ""))
        if r["alerta"]:
            linea += f" ⚠️ {r['alerta']}"
        vel_decl = t.get("velocidad_declarada_ms")
        if vel_decl is not None and _diferencia_relevante(r["velocidad_ms"], vel_decl, 15):
            linea += (f" — el expediente declara V={vel_decl} m/s, no coincide con el "
                      f"cálculo (revisar el dato base o la fórmula usada por el consultor).")
        hf_decl = t.get("hf_declarada_mca")
        if hf_decl is not None and r["hf_mca"] is not None and _diferencia_relevante(r["hf_mca"], hf_decl, 15):
            linea += (f" — el expediente declara Hf={hf_decl} mca para este tramo, no coincide "
                      f"con el cálculo (revisar el dato base o la fórmula usada por el consultor).")
        lineas.append(linea)
    if not lineas:
        return ""
    texto = ("\n\nVERIFICACIÓN HIDRÁULICA (cálculo determinístico con Hazen-Williams, misma "
             "fórmula normativa del Diseñador de Riego — no es una estimación de la IA, es un "
             "recálculo exacto a partir del caudal y diámetro que declara el expediente):\n"
             + "\n".join(lineas) +
             "\n\nSi hay una alerta de velocidad o pérdida de carga fuera de lo esperado (rango "
             "de velocidad recomendado 0,5–2,0 m/s) o una diferencia relevante con lo declarado, "
             "genera una observación citando los números exactos de este cálculo. Si todo está "
             "dentro de rango, NO lo menciones como observación.")
    amt = (datos or {}).get("amt_declarada_m")
    q_bombeo = (datos or {}).get("caudal_bombeo_ls")
    if amt is not None or q_bombeo is not None:
        texto += ("\n\nDATOS DECLARADOS PARA EL EQUIPO DE BOMBEO (la app NO recalcula la cadena "
                  "CDT/potencia de bomba — succión, elevación, pérdidas menores y margen de "
                  "seguridad no se extraen; estos valores son solo lo que declara el expediente, "
                  "para contrastar manualmente contra el resto del diseño):")
        if amt is not None:
            texto += f"\n- Altura Manométrica Total (AMT/CDT) declarada: {amt} m."
        if q_bombeo is not None:
            texto += f"\n- Caudal de diseño para el equipo de bombeo declarado: {q_bombeo} l/s."
            caudales_tramos = [t.get("caudal_ls") for t in tramos if t.get("caudal_ls")]
            q_max_tramo = max(caudales_tramos) if caudales_tramos else None
            if q_max_tramo and _diferencia_relevante(q_max_tramo, q_bombeo, 15):
                texto += (f" El caudal máximo entre los tramos de este sistema es {q_max_tramo} "
                          f"l/s (normalmente el tramo de succión/impulsión, el más cercano a la "
                          f"bomba, transporta el caudal total de diseño) — si no coinciden, "
                          f"verifica que la diferencia tenga una explicación técnica (ej. varios "
                          f"sectores no simultáneos) antes de observarla.")
    desnivel = (datos or {}).get("desnivel_m")
    perd_cabezal = (datos or {}).get("perdida_cabezal_m")
    prof_bomba = (datos or {}).get("prof_bomba_m")
    amt_calc = calculos_riego.amt_calculada_m(tramos, desnivel, perd_cabezal, prof_bomba_m=prof_bomba)
    if desnivel is not None or perd_cabezal is not None or amt_calc is not None:
        texto += "\n\nDATOS ADICIONALES PARA LA CADENA AMT/CDT:"
        if desnivel is not None:
            texto += f"\n- Desnivel del área de riego declarado: {desnivel} m."
        if perd_cabezal is not None:
            texto += f"\n- Pérdidas de carga en el cabezal de control declaradas: {perd_cabezal} m."
        if prof_bomba is not None:
            texto += f"\n- Profundidad de la bomba sumergible: {prof_bomba} m."
        if amt_calc is not None:
            texto += (f"\n- AMT/CDT CALCULADA por la app = Σ Hf de los tramos + desnivel + "
                       f"pérdida de cabezal + prof. bomba = {amt_calc} m (no incluye succión aparte si no está "
                       f"declarada como un tramo más, ni margen de seguridad).")
            if amt is not None and _diferencia_relevante(amt_calc, amt, 15):
                texto += (f" No coincide con la AMT/CDT declarada ({amt} m) — si la diferencia no "
                          f"tiene una explicación técnica evidente en el expediente (ej. margen de "
                          f"seguridad, succión no declarada como tramo), obsérvalo.")
    return texto


def _encabezado_sistema_declarado(sistemas: list) -> str:
    """Anuncia explícitamente QUÉ sistema(s) de riego declara el expediente, antes de cualquier
    recálculo.

    El checklist de `diseno_hidraulico` lista los datos mínimos exigibles POR SISTEMA (goteo no usa
    VIB ni CC/PMP/Da; carrete no usa marco de plantación; etc.). Sin este encabezado la IA tenía que
    inferir el sistema del texto del expediente, y el nombre solo aparecía de casualidad dentro de
    la línea de eficiencia — y solo si el expediente declaraba eficiencia Y existía rango oficial
    para ese sistema. En un proyecto de goteo sin eficiencia declarada, la IA quedaba sin señal
    alguna y podía observar como faltante un dato que en goteo simplemente no se usa (falso
    positivo). Por eso el sistema se declara SIEMPRE acá.

    La rama "no se pudo identificar" NO es un caso de negocio: según el usuario (revisor CNR), un
    proyecto que no declara su sistema de riego ni siquiera entra a revisión, así que el expediente
    SIEMPRE lo trae. Esa rama cubre únicamente fallas de la extracción (PDF escaneado, texto
    truncado, Haiku que devuelve null) — de ahí que su texto prohíba explícitamente convertirlo en
    observación: el problema sería nuestro, no del consultor, y observarlo sería el mismo tipo de
    falso positivo que este encabezado vino a evitar."""
    nombres = [(s.get("sistema_riego") or "").strip() for s in sistemas]
    nombres = [n for n in nombres if n]
    if not nombres:
        return ("\n\nSISTEMA DE RIEGO: la extracción automática no logró identificarlo. Todo "
                "expediente que llega a revisión declara su sistema de riego, así que esto es una "
                "limitación de la extracción, NO una omisión del consultor: identifícalo tú mismo "
                "leyendo los documentos y aplica SOLO los criterios y datos mínimos de ese sistema. "
                "Bajo ninguna circunstancia generes una observación por este punto — ni por que el "
                "expediente 'no identifique el método de riego', ni por la falta de un dato "
                "específico de un sistema (VIB, textura por capa, marco de plantación, radio del "
                "cañón, etc.). Si no logras determinarlo con certeza, simplemente omite los "
                "criterios que dependen del sistema y revisa el resto del checklist.")
    if len(nombres) == 1:
        return (f"\n\nSISTEMA DE RIEGO DECLARADO EN EL EXPEDIENTE: {nombres[0]}. Aplica ÚNICAMENTE "
                f"los criterios, la metodología de cálculo y los datos mínimos que corresponden a "
                f"{nombres[0]} (ver el checklist). NO observes como faltante un dato que este "
                f"sistema no utiliza: cada método de riego se diseña con datos distintos, y exigir "
                f"un dato de otro sistema es un falso positivo.")
    lista = " y ".join(nombres)
    return (f"\n\nSISTEMAS DE RIEGO DECLARADOS EN EL EXPEDIENTE: {lista}. Aplica a cada sector los "
            f"criterios y datos mínimos de SU propio sistema — no exijas en uno los datos que solo "
            f"usa el otro.")


def _bloque_verificacion_agronomica(datos: dict) -> str:
    """Punto de entrada: recibe {"sistemas": [ {...}, ... ]} (1 o 2 sistemas de riego) y arma el
    bloque de verificación agronómica para inyectar en el prompt del ítem. Con 1 sistema es un
    solo bloque (igual que antes); con 2, cada sistema se recalcula por separado y se etiqueta
    explícitamente, para que la IA no cruce parámetros (Kc/eficiencia/etc.) entre sistemas.

    El encabezado con el sistema declarado se emite SIEMPRE que haya extracción, incluso si no se
    pudo recalcular nada (ver `_encabezado_sistema_declarado`): saber de qué sistema se trata es lo
    que permite a la IA no exigir datos de otro método de riego."""
    sistemas = (datos or {}).get("sistemas") or []
    if not sistemas:
        return _encabezado_sistema_declarado([])
    encabezado = _encabezado_sistema_declarado(sistemas)
    if len(sistemas) == 1:
        return encabezado + _bloque_verificacion_agronomica_sistema(sistemas[0])
    bloques = []
    for i, s in enumerate(sistemas, start=1):
        nombre_sis = s.get("sistema_riego") or f"Sistema {i}"
        cuerpo = _bloque_verificacion_agronomica_sistema(s)
        if cuerpo:
            bloques.append(f"\n\n=== SISTEMA DE RIEGO {i} ({nombre_sis}) ==="+ cuerpo)
    if not bloques:
        return encabezado
    return encabezado + (
            "\n\nEste proyecto declara 2 sistemas de riego distintos — a continuación la "
            "verificación agronómica de CADA sistema por separado (bloques \"SISTEMA DE RIEGO "
            "1\"/\"SISTEMA DE RIEGO 2\"). Trátalos de forma independiente: NO compares ni "
            "mezcles parámetros (Kc, eficiencia, factor de agotamiento, etc.) de un sistema con "
            "el otro — cada uno puede tener valores distintos y correctos.") + "".join(bloques)


def _bloque_verificacion_agronomica_sistema(datos: dict) -> str:
    """Recalcula la cadena ETo→ETc→AD→Dn→Fr→Db para UN sistema de riego y arma el bloque.
    Además valida el Kc declarado contra los rangos oficiales DT-05 — este chequeo es
    INDEPENDIENTE del resto (solo necesita cultivo+Kc, no la cadena completa)."""
    if not datos:
        return ""

    texto = ""
    if datos.get("sistema_riego") == "Mixto":
        texto += ("\n\nAVISO: el proyecto declara MÁS DE UN sistema de riego (ej. goteo en un "
                  "sector y aspersión en otro). Los datos agronómicos que siguen (Kc, "
                  "eficiencia, factor de agotamiento, etc.) corresponden solo al sistema "
                  "principal/de mayor superficie — no asumas que aplican a todo el proyecto. Si "
                  "detectas que el otro sistema tiene parámetros claramente distintos declarados "
                  "en el expediente (ej. otra eficiencia u otro Kc) que no se están verificando "
                  "acá, adviértelo en una observación informativa.")
    cultivo, kc = datos.get("cultivo"), datos.get("kc")
    if cultivo and kc is not None:
        match = _buscar_rango_kc(cultivo)
        if match:
            clave, kc_min, kc_max = match
            texto += (f"\n\nVERIFICACIÓN Kc vs. DT-05 (cálculo determinístico — rango oficial "
                      f"CNR para \"{clave}\": {kc_min}–{kc_max}): el expediente declara Kc={kc} "
                      f"para el cultivo \"{cultivo}\".")
            if not (kc_min <= kc <= kc_max):
                texto += (f" Kc FUERA del rango DT-05 — según DT-05, un Kc fuera de rango debe "
                          f"respaldarse con publicaciones de instituciones reconocidas; si el "
                          f"expediente no lo respalda, genera una observación citando el rango "
                          f"oficial ({kc_min}–{kc_max}) y el valor declarado ({kc}).")
            else:
                texto += " Dentro del rango — no lo menciones como observación."

    # Eficiencia de aplicación vs. valores oficiales — independiente del resto de la cadena (solo
    # necesita sistema_riego + eficiencia_pct). Una eficiencia declarada POR SOBRE la oficial
    # reduce artificialmente la demanda calculada, así que infla la superficie que el proyecto
    # dice poder regar: es el error con consecuencia, y por eso se distingue del caso conservador.
    eficiencia = datos.get("eficiencia_pct")
    rango_ef = _rango_eficiencia_oficial(datos.get("sistema_riego"))
    if eficiencia is not None and rango_ef:
        ef_min, ef_max = rango_ef
        texto += (f"\n\nVERIFICACIÓN EFICIENCIA DE APLICACIÓN (cálculo determinístico — valores "
                  f"oficiales CNR, Tabla 4 de la Guía Metodológica DT-24 cruzada con DT-04; para "
                  f"{datos.get('sistema_riego')} corresponde {ef_min}–{ef_max} %): el expediente "
                  f"declara {eficiencia} %.")
        if eficiencia > ef_max:
            texto += (f" SUPERIOR a la eficiencia oficial máxima ({ef_max} %). Una eficiencia "
                      f"sobreestimada reduce la demanda hídrica calculada (Tasa de riego = "
                      f"Demanda neta / Eficiencia) y por lo tanto infla la superficie que el "
                      f"proyecto declara poder regar con el caudal disponible. Genera una "
                      f"observación citando el valor oficial y el declarado, salvo que el "
                      f"expediente lo respalde con ensayos de uniformidad del propio sistema.")
        elif eficiencia < ef_min:
            texto += (f" INFERIOR al rango oficial ({ef_min}–{ef_max} %). No sobreestima la "
                      f"superficie (es conservador), pero revisa que no se deba a un error de "
                      f"cálculo o a que se aplicó la eficiencia del método ACTUAL en vez de la "
                      f"del método proyectado.")
        else:
            texto += " Dentro del rango oficial — no lo menciones como observación."

    # VIB vs. Precipitación del sistema — solo Aspersión, independiente del resto de la cadena.
    vib = datos.get("vib_mmhr")
    precip = datos.get("precipitacion_sistema_mmhr")
    if datos.get("sistema_riego") == "Aspersión" and vib is not None and precip is not None:
        vib_check = calculos_riego.verificacion_vib(vib, precip)
        if vib_check:
            texto += (f"\n\nVERIFICACIÓN VIB vs. PRECIPITACIÓN DEL SISTEMA (cálculo determinístico "
                      f"— la Velocidad de Infiltración Básica del suelo debe superar la "
                      f"precipitación/tasa de aplicación del sistema, si no hay riesgo de "
                      f"escorrentía; mismo criterio del Diseñador de Riego): VIB={vib} mm/hr, "
                      f"Precipitación del sistema={precip} mm/hr.")
            if not vib_check["vib_ok"]:
                texto += (" La precipitación SUPERA la VIB del suelo — genera una observación "
                          "citando estos números exactos (riesgo de escorrentía; se sugiere "
                          "reducir el caudal del aspersor o aumentar el espaciamiento).")
            else:
                texto += " VIB > Precipitación — dentro de rango, no lo menciones como observación."

    # Postura de Aspersión — modelo del Diseñador de Riego (calcAspP), independiente del resto de
    # la cadena (no necesita AD/Dn/Fr/Db). IMPORTANTE: el N° de posturas de este modelo NO es lo
    # mismo que el "N° de sectores" que se calcula en la VERIFICACIÓN DE DISEÑO BASE más abajo
    # (esa es una fórmula de caudal, pensada para Goteo/Microaspersión) — cuando el consultor de
    # un proyecto de Aspersión declara "N° de sectores", casi siempre se refiere en realidad al
    # N° DE POSTURAS de este modelo (el propio Diseñador anota "N_posturas = ⌈A_total/A_pos⌉ (=
    # Fr)"). Por eso la comparación contra lo declarado se hace ACÁ, con este modelo — no contra
    # el N° de sectores genérico de más abajo (bug real reportado por el usuario: comparaba el N°
    # de posturas declarado contra un N° de sectores calculado con un modelo distinto).
    postura = None
    # Tipo de aspersión (dic-2026): en cobertura total los emisores no se mueven → se habla de
    # sectores, sin traslado. Sin tipo declarado no se supone movimiento ni se ordena observar.
    tipo_asp = datos.get("tipo_aspersion") if datos.get("sistema_riego") == "Aspersión" else None
    cobertura = tipo_asp == "cobertura_total"
    asp_movil = tipo_asp in ("movil", "semimovil")
    n_asp_total = datos.get("n_aspersores_total")
    n_asp = datos.get("n_aspersores_postura")
    q_asp = datos.get("caudal_aspersor_m3h")
    esp_asp = datos.get("espaciamiento_aspersores_m")
    esp_lat = datos.get("espaciamiento_laterales_m")
    sup_proy = datos.get("superficie_riego_ha")
    declarado_qdiseno = (datos.get("declarado") or {}).get("caudal_diseno_ls")
    if datos.get("sistema_riego") == "Aspersión" and n_asp and q_asp:
        # Coherencia cruzada de UNIDADES del caudal del aspersor (ago-2026, caso real) — ANTES de
        # construir el resto de la verificación de postura, para que la IA vea esta advertencia
        # primero si corresponde y no arrastre un dato de unidad invertida en silencio por el
        # resto del análisis (VA, tiempo de postura, días necesarios, todo depende de q_asp).
        unidad_check = calculos_riego.verificar_unidad_caudal_aspersor(q_asp, n_asp, declarado_qdiseno)
        if unidad_check.get("posible_inversion_unidad"):
            texto += (
                f"\n\n⚠️ POSIBLE ERROR DE UNIDAD EN EL CAUDAL DEL ASPERSOR (prueba de coherencia "
                f"cruzada, cálculo determinístico): el caudal del aspersor extraído es "
                f"{q_asp} m³/hr. Interpretado literalmente (m³/hr), N° aspersores × Q_aspersor/3,6 "
                f"= {unidad_check['q_postura_literal_ls']} l/s — NO coincide con el caudal de "
                f"diseño/operación declarado por el consultor ({declarado_qdiseno} l/s). Pero si "
                f"ese mismo número ({q_asp}) en realidad viniera en l/s (no m³/hr) en el "
                f"expediente, N° aspersores × {q_asp} = {unidad_check['q_postura_reinterpretado_ls']} "
                f"l/s SÍ coincide con lo declarado. Esto es una señal fuerte de que la extracción "
                f"invirtió la unidad del caudal del aspersor (l/s leído como m³/hr, o viceversa) — "
                f"NO es un simple \"no coincide\", es una causa de raíz específica. Genera una "
                f"observación explicando esta posible inversión de unidad, citando ambos números, "
                f"y trata con cautela cualquier cálculo posterior que dependa de este dato "
                f"(VA, tiempo de postura, días necesarios) — puede estar heredando el mismo error.")
        elif unidad_check.get("posible_caudal_agregado_no_individual"):
            texto += (
                f"\n\n⚠️ POSIBLE ERROR DE EXTRACCIÓN EN EL CAUDAL DEL ASPERSOR (prueba de "
                f"coherencia cruzada, cálculo determinístico): el caudal del aspersor extraído "
                f"({q_asp} m³/hr) coincide casi exacto con el caudal de diseño/operación que "
                f"declara el consultor para TODA la postura ({declarado_qdiseno} l/s) — mismo "
                f"número, magnitudes distintas. Con {n_asp} aspersores por postura, un aspersor "
                f"individual no puede tener el mismo caudal que los {n_asp} juntos: esto sugiere "
                f"que el expediente solo daba el caudal AGREGADO de la postura (junto al N° de "
                f"aspersores) sin un valor individual explícito, y la extracción copió ese "
                f"agregado directo en el campo del aspersor individual, sin dividir por "
                f"{n_asp} ni convertir la unidad. El caudal individual reconstruido correctamente "
                f"= (caudal declarado / N° aspersores) × 3,6 = "
                f"{unidad_check.get('caudal_aspersor_reconstruido_m3h')} m³/hr. Genera una "
                f"observación explicando esta confusión (caudal agregado vs. individual), citando "
                f"ambos números, y trata con cautela cualquier cálculo posterior que dependa del "
                f"caudal del aspersor extraído (VA, tiempo de postura, días necesarios).")
        postura = calculos_riego.postura_aspersion(
            caudal_aspersor_m3h=q_asp, espaciamiento_aspersores_m=esp_asp,
            espaciamiento_laterales_m=esp_lat, n_aspersores=n_asp,
            superficie_ha=sup_proy, vib_mmhr=vib,
            tipo_aspersion=tipo_asp, n_aspersores_total=n_asp_total)
        if postura and cobertura:
            decl_nsec = (datos.get("declarado") or {}).get("n_sectores")
            texto += (
                f"\n\nVERIFICACIÓN DE SECTORES — ASPERSIÓN DE COBERTURA TOTAL (cálculo determinístico; "
                f"los emisores NO se mueven: no hay posturas ni tiempo de traslado, se riega por sectores "
                f"o etapas con todos los aspersores ya instalados):\n"
                f"- Caudal de un sector = N° aspersores que riegan a la vez × Q_aspersor / 3,6 = {n_asp} × "
                f"{q_asp} / 3,6 = {postura['caudal_postura_ls']} l/s"
                + (f" (declarado: {declarado_qdiseno} l/s)" if declarado_qdiseno is not None else "")
                + f"\n- VA = {postura['va_mmhr']} mm/hr"
                + ("" if "vib_ok" not in postura else
                   f"; VIB del suelo = {vib} mm/hr: " + ("sin riesgo de escorrentía." if postura["vib_ok"] else
                   "NO supera la VA, riesgo de escorrentía. Genera una observación citando estos números."))
                + f"\n- Superficie que cubre un sector = {postura['superficie_postura_ha']} ha → sectores para "
                f"cubrir {sup_proy} ha = {postura['n_posturas']}"
                + (f" (declarados: {decl_nsec}). Una diferencia NO es por sí sola observable: los sectores "
                   f"pueden tener distinto N° de aspersores; lo que importa es que entre todos cubran la "
                   f"superficie." if decl_nsec is not None else ".")
                + f"\n- ASPERSORES TOTALES necesarios para cubrir toda la superficie = Superficie / (Esp.asp × "
                f"Esp.lat) = {postura['n_aspersores_requeridos']} aprox. ")
            if postura["aspersores_cubren_ok"] is None:
                texto += ("El total declarado no se pudo extraer: búscalo en diseño, planos, cubicación y "
                          "presupuesto, y observa si no alcanza o si difiere entre ellos.")
            elif postura["aspersores_cubren_ok"]:
                texto += f"Declarados: {n_asp_total:g} — cubren la superficie."
            else:
                texto += (f"Declarados: {n_asp_total:g} — NO alcanzan para cubrir la superficie en cobertura "
                          f"total. Genera una observación citando estos números.")
        elif postura:
            texto += (f"\n\nVERIFICACIÓN DE POSTURA — ASPERSIÓN (cálculo determinístico, mismo "
                      f"criterio del Diseñador de Riego, calcAspP — NO confundir con el \"N° de "
                      f"sectores\" genérico de más abajo):\n"
                      f"- Q_postura = N° aspersores × Q_aspersor / 3,6 = {n_asp} × {q_asp} / 3,6 = "
                      f"{postura['caudal_postura_ls']} l/s (caudal simultáneo de la postura)")
            if declarado_qdiseno is not None and _diferencia_relevante(
                    postura["caudal_postura_ls"], declarado_qdiseno, 10):
                texto += (f" — caudal de diseño declarado = {declarado_qdiseno} l/s, no coincide "
                          f"con el recálculo." + (
                              " Ver la advertencia de posible inversión de unidad más arriba."
                              if unidad_check.get("posible_inversion_unidad")
                              else " Ver la advertencia de posible caudal agregado más arriba."
                              if unidad_check.get("posible_caudal_agregado_no_individual")
                              else " Genera una observación citando estos números."))
            if "va_mmhr" in postura:
                texto += (f"\n- VA (velocidad de aplicación) = (Q_aspersor×1.000)/(Esp.asp×Esp.lat) "
                          f"= ({q_asp}×1.000)/({esp_asp}×{esp_lat}) = {postura['va_mmhr']} mm/hr")
                if "vib_ok" in postura:
                    if postura["vib_ok"]:
                        texto += ". VIB > VA — sin riesgo de escorrentía, no lo menciones como observación."
                    else:
                        texto += (f". VIB del suelo ({vib} mm/hr) NO supera la VA calculada "
                                  f"({postura['va_mmhr']} mm/hr) — riesgo de escorrentía. Genera "
                                  f"una observación citando estos números.")
            if "n_posturas" in postura:
                texto += (f"\n- A_postura (superficie que cubre una postura) = Esp.asp × Esp.lat × "
                          f"N° aspersores / 10.000 = {esp_asp} × {esp_lat} × {n_asp} / 10.000 = "
                          f"{postura['superficie_postura_ha']} ha\n"
                          f"- N° DE POSTURAS = ⌈Superficie del proyecto / A_postura⌉ = "
                          f"⌈{sup_proy} / {postura['superficie_postura_ha']}⌉ = {postura['n_posturas']}")
                declarado_npost = (datos.get("declarado") or {}).get("n_sectores")
                if not asp_movil:
                    texto += (f" (declarado: {declarado_npost}). El expediente NO indica si la aspersión es "
                              f"móvil, semimóvil o de cobertura total: no supongas que los aspersores se "
                              f"mueven ni observes el N° de posturas o el tiempo de traslado. Determina el "
                              f"tipo leyendo los documentos; en cobertura total todos los aspersores van "
                              f"instalados y se riega por sectores.")
                elif declarado_npost is not None and declarado_npost != postura["n_posturas"]:
                    texto += (f" — el consultor declara {declarado_npost} (rotulado como \"N° de "
                              f"sectores\" en el expediente, pero en Aspersión ese dato corresponde "
                              f"al N° DE POSTURAS de este modelo) — no coincide con el recálculo. "
                              f"Genera una observación citando estos números exactos.")
                else:
                    texto += " — coincide con lo declarado (o no hay dato declarado para comparar), no lo menciones como observación."

    # Carrete de riego (cañón viajero) — modelo INIA-Carillanca 2001, independiente del resto de
    # la cadena (no necesita AD/Dn/Fr, solo los datos propios del cañón + la superficie).
    carrete = None
    if datos.get("sistema_riego") == "Carrete":
        carrete = calculos_riego.diseno_carrete(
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
        )
        if carrete:
            # ADITIVO (ago-2026): `diseno_carrete()` ya no exige los 6 datos base a la vez — cada
            # clave puede faltar (típicamente `espaciamiento_franjas_m`/`superficie_postura_ha`/
            # `n_posturas`/`dias_necesarios`, que dependen de la velocidad del viento, casi nunca
            # declarada en el expediente). Se usa SIEMPRE `.get()`, nunca indexado directo — un
            # KeyError acá se traga TODO el bloque de verificación (hidráulico + agronómico) del
            # ítem, no solo esta sección, porque el llamador envuelve todo en un único try/except.
            texto += (
                "\n\nVERIFICACIÓN DE OPERACIÓN DEL CARRETE (cálculo determinístico, metodología "
                "INIA-Carillanca 2001/Simpfendörfer — misma fórmula que usa el Diseñador de "
                "Riego, no una estimación de la IA. El Revisor NO asume un viento medio como sí "
                "hace el Diseñador — si el expediente no declara la velocidad del viento de "
                "diseño, los resultados que dependen de ella simplemente no se calculan, y se "
                "señala cuáles son):\n")
            if carrete.get("q_diseno_m3h") is not None:
                texto += (f"- Caudal de diseño = Caudal de catálogo × (1 + margen de seguridad) = "
                          f"{carrete['q_diseno_m3h']} m³/hr ({carrete['q_diseno_ls']} l/s)\n")
            if carrete.get("d_mojado_m") is not None:
                texto += f"- Diámetro mojado = 2 × Radio de alcance = {carrete['d_mojado_m']} m\n"
            if carrete.get("espaciamiento_franjas_m") is not None:
                if carrete.get("n_franjas"):
                    texto += (f"- Espaciamiento entre franjas: recomendado según viento = "
                              f"{carrete['espaciamiento_recomendado_m']} m; ajustado al ancho del potrero "
                              f"({datos.get('ancho_potrero_m')} m) en {carrete['n_franjas']} franjas enteras = "
                              f"{carrete['espaciamiento_franjas_m']} m\n")
                else:
                    texto += (f"- Espaciamiento entre franjas (según viento declarado) = "
                              f"{carrete['espaciamiento_franjas_m']} m\n")
            elif carrete.get("d_mojado_m") is not None:
                texto += ("- Espaciamiento entre franjas: NO se pudo calcular — falta la velocidad "
                          "del viento de diseño en el expediente. NO generes observación por esto: "
                          "es una limitación del recálculo, no necesariamente del consultor (puede "
                          "estar en un documento que la app no procesó).\n")
            if carrete.get("pluviometria_mmhr") is not None:
                texto += f"- Pluviometría media del cañón = {carrete['pluviometria_mmhr']} mm/hr"
                if carrete.get("angulo_sector_deg") is not None:
                    if carrete.get("angulo_sector_declarado"):
                        texto += f" (α={carrete['angulo_sector_deg']}° declarado en el expediente"
                        if carrete.get("angulo_sector_fuera_rango"):
                            texto += ", FUERA del rango recomendado INIA 200-220° — genera una observación citando este dato"
                        texto += ")\n"
                    else:
                        texto += f" (α={carrete['angulo_sector_deg']}° — NO declarado, se asumió el default INIA. NO generes observación por esto: es un supuesto de cálculo del Revisor, no una omisión necesaria del consultor)\n"
                else:
                    texto += "\n"
            if carrete.get("superficie_postura_ha") is not None and carrete.get("n_posturas") is not None:
                texto += (f"- Superficie regada por postura = {carrete['superficie_postura_ha']} ha "
                          f"— N° DE POSTURAS = ⌈Superficie del proyecto / Superficie por postura⌉ = "
                          f"{carrete['n_posturas']}\n")
            if carrete.get("tiempo_postura_hr") is not None:
                texto += f"- Tiempo por postura = {carrete['tiempo_postura_hr']} hr"
                if carrete.get("posturas_dia") is not None:
                    texto += f" — Posturas/día = {carrete['posturas_dia']}"
                    if carrete.get("dias_necesarios") is not None:
                        texto += f" — Días necesarios para completar el ciclo = {carrete['dias_necesarios']}"
            declarado_npost = (datos.get("declarado") or {}).get("n_sectores")
            if (declarado_npost is not None and carrete.get("n_posturas") is not None
                    and declarado_npost != carrete["n_posturas"]):
                texto += (f"\n- El consultor declara {declarado_npost} (rotulado como \"N° de "
                          f"sectores\" en el expediente, pero en Carrete ese dato corresponde al "
                          f"N° DE POSTURAS de este modelo) — no coincide con el recálculo. Genera "
                          f"una observación citando estos números exactos.")
            declarado_pp = (datos.get("declarado") or {}).get("pluviometria_mmhr")
            if (declarado_pp is not None and carrete.get("pluviometria_mmhr") is not None
                    and _diferencia_relevante(carrete["pluviometria_mmhr"], declarado_pp, 15)):
                texto += (f"\n- Pluviometría declarada = {declarado_pp} mm/hr — no coincide con el "
                          f"recálculo ({carrete['pluviometria_mmhr']} mm/hr). Genera una observación "
                          f"citando estos números.")
            if "vib_supera_pp" in carrete:
                if carrete["vib_supera_pp"] and carrete.get("vib_cumple_minimo_inia"):
                    texto += (f"\n- VIB del suelo ({datos.get('vib_mmhr')} mm/hr) SUPERA la "
                              f"pluviometría calculada ({carrete['pluviometria_mmhr']} mm/hr) y "
                              f"cumple el mínimo INIA (7,5 mm/hr) — sin riesgo de escorrentía, no "
                              f"lo menciones como observación.")
                else:
                    texto += "\n- VERIFICACIÓN VIB (INIA-Carillanca):"
                    if not carrete["vib_supera_pp"]:
                        texto += (f" la pluviometría calculada ({carrete['pluviometria_mmhr']} mm/hr) "
                                  f"SUPERA la VIB del suelo ({datos.get('vib_mmhr')} mm/hr) — riesgo "
                                  f"de escorrentía; se sugiere aumentar el radio del cañón o reducir "
                                  f"el sector regado.")
                    if not carrete.get("vib_cumple_minimo_inia"):
                        texto += (f" La VIB declarada ({datos.get('vib_mmhr')} mm/hr) es MENOR al "
                                  f"mínimo exigido por INIA-Carillanca para riego con carrete (7,5 "
                                  f"mm/hr) — suelo poco apto para este sistema, independiente del "
                                  f"cañón elegido.")
                    texto += " Genera una observación citando estos números exactos."
            elif datos.get("vib_mmhr") is None:
                texto += ("\n- VERIFICACIÓN VIB (INIA-Carillanca): NO se pudo verificar — el "
                          "expediente no declara la VIB del suelo. NO generes observación por esto "
                          "acá (ver más abajo si corresponde exigirla como dato faltante).")
            texto += ("\n\nNOTA: el modelo de posturas de arriba (INIA-Carillanca) es el diseño "
                      "REAL y específico del carrete — el N° de posturas que resulta de acá es "
                      "el mismo que usa la \"VERIFICACIÓN DE DISEÑO BASE\" más abajo para Caudal "
                      "de operación/Tiempo total/Balance de volumen (ya no un N° de sectores "
                      "genérico); el Tiempo de riego/Caudal de operación de ese bloque sí siguen "
                      "partiendo de la Precipitación del sistema DECLARADA, que puede no coincidir "
                      "exactamente con la Pluviometría calculada arriba.")

    # Goteo Y MICROASPERSIÓN: riego localizado de alta frecuencia (se riega a diario reponiendo
    # la ETc del día), Db directo de ETc sin factor de agotamiento (modelo calcGA del Diseñador).
    # No requieren ni usan el criterio de riego NI los datos de suelo (CC/PMP/Da/Prof. radicular)
    # — esos solo alimentan AD, que en alta frecuencia no se usa ni se muestra. Exigirlos acá
    # bloqueaba todo el bloque de verificación sin necesidad real.
    #
    # Microaspersión se incorporó acá en ago-2026: el checklist de `diseno_hidraulico` (más
    # arriba en este archivo) SIEMPRE dijo que Goteo y Microaspersión son de alta frecuencia y
    # que desarrollar la cadena AD→Dn→Fr en ellos es un error metodológico observable, pero el
    # motor solo eximía a Goteo. La contradicción tenía dos efectos, ambos silenciosos: el prompt
    # le mostraba a la IA un recálculo con la misma cadena que el checklist declara errónea, y —
    # peor — en un proyecto de microaspersión bien presentado (sin CC/PMP/Da, que el checklist
    # dice no exigir) el `return` de más abajo descartaba TODO el bloque de verificación, dejando
    # sin superficie segura, N° de sectores, caudal de operación, balance ni estanque.
    alta_frec = datos.get("sistema_riego") in ("Goteo", "Microaspersión")
    # Desglose de Humedad Aprovechable por capas de suelo (ago-2026, bug real: esta función NO
    # tenía el fallback a capas que sí tiene `_agronomico_calculo()` en main.py — un proyecto
    # Aspersión/Carrete que declara suelo por capas en vez de CC/PMP/Da/Prof. uniformes (ago-2026
    # es la ÚNICA vía de entrada de esos datos ahí, ver docstring de `ad_por_capas`) hacía que
    # `base` exigiera cc_pct/pmp_pct/da/prof_radicular_cm — todos None en ese caso — y el `return`
    # de abajo descartaba TODO este bloque de verificación agronómica en silencio: la IA nunca
    # veía AD/Dn/Fr/Db recalculados ni ninguna de las comparaciones contra lo declarado, para
    # NINGÚN proyecto que use el desglose por capas. Mismo criterio que main.py: si hay
    # `capas_suelo` válidas, reemplazan a CC/PMP/Da/Prof como fuente del AD.
    capas_calc = None
    if datos.get("sistema_riego") in ("Aspersión", "Carrete") and datos.get("capas_suelo"):
        prof_default = 60 if datos.get("sistema_riego") == "Aspersión" else 30
        prof_z = datos.get("prof_radicular_cm")
        capas_calc = calculos_riego.ad_por_capas(
            datos["capas_suelo"],
            prof_radicular_cm=prof_z if prof_z not in (None, "") else prof_default,
        ) or None
    usa_capas = capas_calc is not None
    # Sin capas (nov-2026): Ha total declarada, o deducida del Dn declarado (ver `ad_sin_capas`).
    ad_ext = None
    if not alta_frec and not usa_capas:
        suelo_completo = all(datos.get(k) not in (None, "")
                             for k in ("cc_pct", "pmp_pct", "da", "prof_radicular_cm"))
        ad_ext = calculos_riego.ad_sin_capas(
            datos.get("humedad_aprovechable_mm"), suelo_completo,
            (datos.get("declarado") or {}).get("dn_mm"), datos.get("factor_agotamiento_pct"))
    if alta_frec:
        base = ["kc", "eto_dia_mm", "eficiencia_pct"]
    else:
        base = ["kc", "eto_dia_mm", "factor_agotamiento_pct", "eficiencia_pct"]
        if not usa_capas and ad_ext is None:
            base += ["cc_pct", "pmp_pct", "da", "prof_radicular_cm"]
    if any(datos.get(k) is None for k in base):
        return texto
    r = calculos_riego.cadena_agronomica(
        datos.get("cc_pct"), datos.get("pmp_pct"), datos.get("da"), datos.get("prof_radicular_cm"),
        datos["kc"], datos["eto_dia_mm"], datos.get("factor_agotamiento_pct"),
        datos["eficiencia_pct"], alta_frecuencia=alta_frec,
        ad_mm_override=(capas_calc["ad_total_mm"] if capas_calc else (ad_ext[0] if ad_ext else None)),
        sistema_riego=datos.get("sistema_riego"), fr_redondeo=datos.get("fr_redondeo"))
    if ad_ext:
        if ad_ext[1] == "declarada":
            texto += (f"\n\nAGUA DISPONIBLE (AD) sin desglose por capas: se usa la Humedad aprovechable TOTAL "
                      f"declarada por el consultor = {round(ad_ext[0], 2)} mm. El suelo no se puede verificar "
                      f"(no hay CC/PMP/Da por capa); AD/Dn/Fr/Db de abajo parten de ese valor tal cual.")
        else:
            texto += (f"\n\nAGUA DISPONIBLE (AD) sin datos de suelo: se DEDUCE del Dn declarado "
                      f"({datos['declarado'].get('dn_mm')} mm) dividido por el criterio de riego "
                      f"({datos.get('factor_agotamiento_pct')} %) = {round(ad_ext[0], 2)} mm. El suelo no se "
                      f"puede verificar; el Dn de abajo coincide con el declarado por construcción, así que "
                      f"no lo cuentes como verificación: lo comparable es Fr, Db, tiempo de riego y sectores.")
    if capas_calc and capas_calc.get("posible_unidad_da_kgm3"):
        capas_malas = [c for c in capas_calc["capas"] if c.get("posible_unidad_da_kgm3")]
        texto += (
            f"\n\n⚠️ POSIBLE ERROR DE UNIDAD EN LA DENSIDAD APARENTE (Da) DE {len(capas_malas)} "
            f"CAPA(S) DE SUELO (prueba de coherencia física, cálculo determinístico): "
            + "; ".join(f"capa {c.get('desde_cm')}-{c.get('hasta_cm')}cm declara Da={c.get('da')} "
                         f"g/cm³" for c in capas_malas)
            + f". Ningún suelo real tiene una densidad aparente así de alta (máximo físicamente "
              f"posible ≈2,2 g/cm³) — es casi seguro que ese valor viene en kg/m³ sin convertir "
              f"(divídelo por 1.000: {capas_malas[0].get('da')} kg/m³ ≈ "
              f"{capas_malas[0].get('da_usada')} g/cm³, un valor normal). El AD/Dn/Fr/Db "
              f"recalculados de abajo YA USAN el valor corregido — genera una observación "
              f"explicando este posible error de unidad en el expediente, citando la capa y "
              f"ambos valores (declarado y corregido).")
    elif r.get("posible_unidad_da_kgm3"):
        texto += (
            f"\n\n⚠️ POSIBLE ERROR DE UNIDAD EN LA DENSIDAD APARENTE (Da) DEL SUELO (prueba de "
            f"coherencia física, cálculo determinístico): el expediente declara Da="
            f"{datos.get('da')} g/cm³. Ningún suelo real tiene una densidad aparente así de alta "
            f"(máximo físicamente posible ≈2,2 g/cm³) — es casi seguro que ese valor viene en "
            f"kg/m³ sin convertir (divídelo por 1.000: {datos.get('da')} kg/m³ ≈ "
            f"{r['da_usada']} g/cm³, un valor normal). El AD/Dn/Fr/Db recalculados de abajo YA "
            f"USAN el valor corregido — genera una observación explicando este posible error de "
            f"unidad en el expediente, citando ambos valores (declarado y corregido).")
    declarado = datos.get("declarado") or {}
    if alta_frec:
        lineas = [
            f"ETc = ETo × Kc = {datos['eto_dia_mm']} × {datos['kc']} = {r['etc_mm_dia']} mm/día",
            f"Db (demanda bruta) recalculada = ETc / Ef = {r['db_mm']} mm/día "
            f"({(datos.get('sistema_riego') or 'alta frecuencia').lower()}: riego diario, la "
            f"demanda sale directo de la ETc — sin AD, sin Fr y sin factor de agotamiento)",
        ]
    else:
        lineas = [
            f"ETc = ETo × Kc = {datos['eto_dia_mm']} × {datos['kc']} = {r['etc_mm_dia']} mm/día",
            f"AD (agua disponible) = {r['ad_mm']} mm",
            f"Dn (lámina neta) recalculada = {r['dn_mm']} mm",
            f"Fr (frecuencia de riego) recalculada = {r['fr_adj_dias']} días",
            f"Dn AJUSTADA (= ETc × Fr, con Fr ya redondeada al entero de días) = {r['dn_adj_mm']} mm "
            f"— distinta de la Dn de arriba (esa es AD × criterio de agotamiento, sin pasar por el "
            f"redondeo de Fr); esta es la que alimenta la Db de abajo, NO se compara contra lo que "
            f"declara el consultor como \"Dn\" (eso se compara contra la Dn sin ajustar, arriba)",
            f"Db (demanda bruta) recalculada — CICLO de {r['fr_adj_dias']} días = {r['db_mm']} mm "
            f"(NO es una cifra diaria)",
            f"Db diario recalculada — SIN pasar por Fr = ETc/Ef = {r.get('db_diario_mm')} mm/día "
            f"(base de 24 horas, distinta de la Db del ciclo de arriba — también conocida como "
            f"\"DA\" o \"Etp/Ef\" en algunas planillas CNR; NO la confundas con la Db del ciclo, "
            f"son dos magnitudes con base temporal distinta)",
        ]
    comparaciones = []
    # Ojo: la Dn que declara el consultor se compara contra `dn_mm` (AD × criterio de agotamiento,
    # SIN pasar por el redondeo de Fr) — la misma convención que usa el Diseñador de Riego y el
    # Chequeo interactivo (calculos.html). NO contra `dn_adj_mm` (ETc × Fr ajustada): esa es una
    # magnitud distinta, derivada DESPUÉS de redondear Fr, que solo alimenta la Db más abajo (ver
    # línea "Dn AJUSTADA" de arriba) — ago-2026, antes esta comparación usaba `dn_adj_mm` por error,
    # inconsistente con lo que el propio Chequeo interactivo le muestra al revisor humano.
    if not alta_frec and declarado.get("dn_mm") is not None and _diferencia_relevante(r["dn_mm"], declarado["dn_mm"]):
        # Confusión ETc↔Dn (ago-2026, caso real): igual patrón que Db↔Db-diario — si lo declarado
        # como "Dn" en realidad coincide con la ETc bruta (sin pasar por AD/factor de agotamiento
        # del suelo), el consultor probablemente confundió ambas magnitudes en vez de tener un
        # error de cálculo real. Se avisa explícito, no un "no coincide" genérico.
        etc_r = r.get("etc_mm_dia")
        if etc_r and not _diferencia_relevante(etc_r, declarado["dn_mm"]):
            comparaciones.append(
                f"Dn declarada = {declarado['dn_mm']} mm NO coincide con la Dn (lámina neta) "
                f"recalculada ({r['dn_mm']} mm) — PERO SÍ coincide con la ETc recalculada "
                f"({etc_r} mm/día). El consultor probablemente confundió la ETc (evapotranspiración "
                f"del cultivo, sin descontar el agua disponible del suelo ni el criterio de "
                f"agotamiento) con la Dn (lámina neta = AD × factor de agotamiento) — señala "
                f"explícitamente esta confusión metodológica, citando ambos valores.")
        else:
            comparaciones.append(f"Dn declarada = {declarado['dn_mm']} mm — no coincide con el recálculo ({r['dn_mm']} mm).")
    if not alta_frec and declarado.get("fr_dias") is not None and declarado["fr_dias"] != r["fr_adj_dias"]:
        comparaciones.append(f"Fr declarada = {declarado['fr_dias']} días — no coincide con el recálculo ({r['fr_adj_dias']} días).")
    if declarado.get("db_mm") is not None and _diferencia_relevante(r["db_mm"], declarado["db_mm"]):
        db_diario_r = r.get("db_diario_mm")
        if (not alta_frec and db_diario_r and
                not _diferencia_relevante(db_diario_r, declarado["db_mm"])):
            comparaciones.append(
                f"Db declarada = {declarado['db_mm']} mm NO coincide con la Db del ciclo "
                f"recalculada ({r['db_mm']} mm) — PERO SÍ coincide con la Db DIARIA recalculada "
                f"({db_diario_r} mm/día). El consultor probablemente confundió la demanda diaria "
                f"(ETc/Ef, sin Fr) con la lámina bruta del ciclo (ETc×Fr/Ef) — señala explícitamente "
                f"esta confusión metodológica, citando ambos valores.")
        else:
            comparaciones.append(f"Db declarada = {declarado['db_mm']} mm — no coincide con el recálculo ({r['db_mm']} mm).")
    texto += ("\n\nVERIFICACIÓN AGRONÓMICA (cálculo determinístico, misma fórmula normativa del "
            "Diseñador de Riego — no es una estimación de la IA, es un recálculo exacto a partir "
            "de los datos base que declara el expediente):\n" + "\n".join(f"- {l}" for l in lineas))
    if comparaciones:
        texto += ("\n\nDISCREPANCIAS con lo declarado en el expediente:\n"
                  + "\n".join(f"- {c}" for c in comparaciones) +
                  "\nGenera una observación citando estos números exactos.")
    else:
        texto += "\n\nSin datos declarados para comparar, o coinciden con el recálculo — no lo menciones como observación."

    # Tiempo por postura y posturas/día (Aspersión) — necesitan Db, recién disponible acá con la
    # cadena agronómica completa. VA/A_postura/Q_postura/N_posturas ya se verificaron arriba
    # (independientes de la cadena).
    if postura and postura.get("va_mmhr"):
        postura = calculos_riego.postura_aspersion(
            caudal_aspersor_m3h=q_asp, espaciamiento_aspersores_m=esp_asp,
            espaciamiento_laterales_m=esp_lat, n_aspersores=n_asp,
            superficie_ha=sup_proy, vib_mmhr=vib,
            db_mm=r["db_mm"], horas_disponibles_dia=datos.get("horas_disponibles_dia"),
            tipo_aspersion=tipo_asp, n_aspersores_total=n_asp_total)
        if "tiempo_postura_hr" in postura:
            texto += (f"\n\nTiempo por {'sector' if cobertura else 'postura'} = Db / VA = {r['db_mm']} / {postura['va_mmhr']} = "
                      f"{postura['tiempo_postura_hr']} hr")
            if "posturas_dia" in postura:
                if asp_movil:
                    texto += (f". Posturas/día = ⌊Horas disponibles / (T. postura + 0,5 hr de "
                              f"traslado)⌋ = {postura['posturas_dia']} posturas/día.")
                else:
                    texto += (f". {'Sectores' if cobertura else 'Posturas o sectores'} por día (sin "
                              f"traslados) = {postura['posturas_dia']}.")

    # Aspersión/Carrete: el N° de posturas real (geométrico/de equipo, ya calculado arriba) pasa
    # a ser el N° que usan Caudal de operación/Tiempo total/Balance/Volumen del estanque de abajo
    # — reemplaza por completo al N° de sectores por caudal (que solo aplica a Goteo/
    # Microaspersión, sistemas sin posiciones fijas de emisor).
    n_posturas_ext = posturas_dia_ext = dias_necesarios_ext = caudal_postura_ext = None
    if datos.get("sistema_riego") == "Aspersión" and postura:
        n_posturas_ext = postura.get("n_posturas")
        posturas_dia_ext = postura.get("posturas_dia")
        dias_necesarios_ext = postura.get("dias_necesarios")
        caudal_postura_ext = postura.get("caudal_postura_ls")
    elif datos.get("sistema_riego") == "Carrete" and carrete:
        n_posturas_ext = carrete.get("n_posturas")
        posturas_dia_ext = carrete.get("posturas_dia")
        dias_necesarios_ext = carrete.get("dias_necesarios")
        caudal_postura_ext = carrete.get("q_diseno_ls")

    volumen_acum = datos.get("volumen_acumulador_m3")
    tipo_fuente_agua = datos.get("tipo_fuente_agua")
    es_fuente_superficial = tipo_fuente_agua == "superficial" if tipo_fuente_agua in ("superficial", "subterranea") else None
    # Precipitación EFECTIVA (ago-2026, bug real): igual criterio que Dn/Fr/Db — en Aspersión/
    # Carrete usa el equivalente físico YA calculado desde el marco de emisores/cañón (VA/PP),
    # más confiable que la "Precipitación del sistema" tipeada a mano, y lo alimenta al Diseño
    # Base en vez del valor declarado (que solo se compara, no se usa para calcular).
    precip_declarada = datos.get("precipitacion_sistema_mmhr")
    precip_efectiva = precip_declarada
    if datos.get("sistema_riego") == "Aspersión" and postura and postura.get("va_mmhr"):
        precip_efectiva = postura["va_mmhr"]
    elif datos.get("sistema_riego") == "Carrete" and carrete and carrete.get("pluviometria_mmhr"):
        precip_efectiva = carrete["pluviometria_mmhr"]
    # Goteo/Microaspersión (nov-2026): la precipitación se DERIVA del emisor y el marco; si hay datos
    # para derivarla alimenta la cadena y la declarada solo se compara (ITT-03 pide declarar la PP
    # en el Cuadro Resumen del Diseño Agronómico, pero resulta de q·N/(DEH·Se)).
    pp_loc = None
    if datos.get("sistema_riego") in ("Goteo", "Microaspersión"):
        pp_loc = calculos_riego.precipitacion_localizado(
            datos.get("caudal_emisor_lhr"), datos.get("distancia_hileras_m"),
            datos.get("espaciamiento_emisores_m"), datos.get("n_lineas_emisor"))
        if pp_loc:
            precip_efectiva = pp_loc["pp_mmhr"]
    diseno = calculos_riego.verificacion_diseno_riego(
        db_mm_dia=r["db_mm"],
        db_diario_mm_dia=r.get("db_diario_mm"),
        superficie_ha=datos.get("superficie_riego_ha"),
        caudal_disponible_ls=datos.get("caudal_disponible_ls"),
        precipitacion_mmhr=precip_efectiva,
        horas_disponibles_dia=datos.get("horas_disponibles_dia"),
        volumen_acumulador_m3=volumen_acum,
        n_posturas_ext=n_posturas_ext,
        posturas_dia_ext=posturas_dia_ext,
        dias_necesarios_ext=dias_necesarios_ext,
        es_fuente_superficial=es_fuente_superficial,
        fr_adj_dias=r.get("fr_adj_dias"),
        caudal_postura_ext=caudal_postura_ext,
        horas_disponibles_turno=datos.get("horas_disponibles_turno"),
        periodo_turno_dias=datos.get("periodo_turno_dias"),
    )
    if diseno:
        lineas_diseno = [f"Demanda (base DIARIA, Db/Ef sin Fr) = {diseno['demanda_ls_ha']} l/s/ha"]
        superficie_decl = datos.get("superficie_riego_ha")
        caudal_disp = datos.get("caudal_disponible_ls")
        # Caudal por turnos (ago-2026): el caudal declarado no está disponible continuo, solo
        # durante un turno cada cierta cantidad de días — de aquí en más "caudal disponible" es
        # el EFECTIVO (promedio en el tiempo), no el nominal, para las verificaciones de balance
        # de volumen (superficie segura, balance diario, acumulador). El caudal nominal sigue
        # siendo el que realmente circula mientras el turno está abierto.
        if "caudal_disponible_efectivo_ls" in diseno:
            lineas_diseno.append(
                f"Caudal disponible declarado como POR TURNOS: {diseno['caudal_disponible_nominal_ls']} "
                f"l/s durante {diseno['horas_disponibles_turno']} hr cada {diseno['periodo_turno_dias']} "
                f"días (no continuo) → caudal promedio EFECTIVO = caudal nominal × horas turno / "
                f"(período × 24) = {diseno['caudal_disponible_efectivo_ls']} l/s — este es el que se "
                f"usa de aquí en más para superficie segura, balance diario y necesidad de acumulador "
                f"(no el nominal, que solo aplica mientras el turno está abierto).")
            caudal_disp = diseno["caudal_disponible_efectivo_ls"]
        if "superficie_segura_ha" in diseno:
            linea = (f"Superficie de riego segura (con el caudal disponible declarado de "
                      f"{caudal_disp} l/s) = {diseno['superficie_segura_ha']} ha")
            if superficie_decl is not None and diseno["superficie_segura_ha"] < superficie_decl:
                linea += (f" — MENOR a la superficie de riego del proyecto declarada "
                          f"({superficie_decl} ha): el caudal disponible no alcanza para regar "
                          f"toda la superficie con esta demanda.")
            lineas_diseno.append(linea)
        if pp_loc:
            linea_pp = (f"Precipitación del sistema DERIVADA del emisor y el marco = q × N líneas / "
                        f"(DEH × Esp. emisores) = {datos.get('caudal_emisor_lhr')} × {pp_loc['n_lineas']} / "
                        f"({datos.get('distancia_hileras_m')} × {datos.get('espaciamiento_emisores_m')}) = "
                        f"{pp_loc['pp_mmhr']} mm/hr")
            if pp_loc["asumio_1_linea"]:
                linea_pp += " (no se declara el N° de líneas de emisor: se asumió 1)"
            if precip_declarada is None:
                linea_pp += (" — el consultor NO declara la Precipitación (PP) que el ITT-03 pide en el "
                             "Cuadro Resumen del Diseño Agronómico, pero es derivable de los datos del "
                             "emisor y del marco: a lo sumo una observación MENOR, no bloquea el análisis.")
            elif _diferencia_relevante(pp_loc["pp_mmhr"], precip_declarada, 10):
                linea_pp += (f" — la PP declarada es {precip_declarada} mm/hr y NO coincide con la que "
                             f"resulta de su propio emisor y marco: verifica cuál es la correcta.")
            else:
                linea_pp += f" — coincide con la declarada ({precip_declarada} mm/hr)."
            lineas_diseno.append(linea_pp)
        if "tiempo_riego_hr" in diseno:
            if pp_loc:
                linea = (f"Tiempo de riego = Db / Precipitación derivada ({pp_loc['pp_mmhr']} mm/hr) = "
                          f"{diseno['tiempo_riego_hr']} hr/día")
            elif precip_efectiva != precip_declarada:
                linea = (f"Tiempo de riego = Db / Precipitación EFECTIVA — se usa la VA/PP YA "
                          f"calculada ({precip_efectiva} mm/hr, más confiable que la "
                          f"\"Precipitación del sistema\" declarada de "
                          f"{precip_declarada} mm/hr) = {diseno['tiempo_riego_hr']} hr/día")
            else:
                linea = (f"Tiempo de riego = Db / Precipitación del sistema declarada "
                          f"({precip_declarada} mm/hr) = {diseno['tiempo_riego_hr']} hr/día")
            declarado_triego = declarado.get("tiempo_riego_hr")
            if declarado_triego is not None and _diferencia_relevante(diseno["tiempo_riego_hr"], declarado_triego, 15):
                linea += f" — declarado = {declarado_triego} hr/día, no coincide con el recálculo."
            lineas_diseno.append(linea)
        if "n_sectores" in diseno:
            sistema_actual = datos.get("sistema_riego")
            es_postura_sist = sistema_actual in ("Aspersión", "Carrete")
            # En Aspersión/Carrete el N° que sigue es de POSTURAS (geométrico/de equipo, ya
            # calculado arriba con el modelo real de cada sistema) — reemplaza por completo al N°
            # de sectores por caudal, que solo aplica a Goteo/Microaspersión. Por eso Caudal de
            # operación/Tiempo total/Balance/Volumen del estanque de aquí en adelante dan
            # resultados distintos a los que darían con el N° de sectores genérico.
            palabra = "postura" if es_postura_sist and not cobertura else "sector"
            palabra_pl = "posturas" if es_postura_sist and not cobertura else "sectores"
            articulo_pl = "las" if es_postura_sist and not cobertura else "los"
            if es_postura_sist:
                linea = (f"N° de {palabra_pl} = {diseno['n_sectores']} (mismo N° de {palabra_pl} "
                          f"ya calculado arriba con el modelo real de este sistema — no se "
                          f"recalcula por caudal, ver la comparación con lo declarado más arriba).")
            else:
                # Fórmula v104 del Diseñador de Riego, forma CERRADA (sin iterar): el acumulador
                # ya NO se suma al caudal de la fuente para "superficie segura" — su rol es
                # exclusivo de reducir el N° de sectores necesario, aportando durante el riego de
                # cada sector.
                if "caudal_estanque_ls" in diseno:
                    lineas_diseno.append(
                        f"El proyecto declara un acumulador de {volumen_acum} m³ — durante el "
                        f"tiempo de riego de UN sector puede aportar Q_estanque = "
                        f"Vol×1000/(T_riego×3600) = {diseno['caudal_estanque_ls']} l/s "
                        f"adicionales a la fuente (fórmula del Diseñador de Riego v104, forma "
                        f"cerrada sin iterar — el estanque ya NO se suma al caudal disponible "
                        f"para la superficie segura de arriba, solo reduce el N° de sectores "
                        f"necesario).")
                    formula_nsec = (f"N° de sectores = ⌈(Q requerido − Q estanque) / Q fuente⌉ = "
                                     f"⌈({diseno.get('q_requerido_total_ls')} − "
                                     f"{diseno['caudal_estanque_ls']}) / {caudal_disp}⌉")
                else:
                    formula_nsec = (f"N° de sectores = ⌈Q requerido / Q fuente⌉ = "
                                     f"⌈{diseno.get('q_requerido_total_ls')} / {caudal_disp}⌉")
                linea = (f"Q requerido para regar toda la superficie a la vez = Precipitación × "
                          f"Superficie × 10.000/3.600 = {diseno.get('q_requerido_total_ls')} l/s. "
                          f"{formula_nsec} = {diseno['n_sectores']}")
                declarado_nsec = declarado.get("n_sectores")
                if declarado_nsec is not None and declarado_nsec != diseno["n_sectores"]:
                    linea += f" — declarado = {declarado_nsec}, no coincide con el recálculo."
            lineas_diseno.append(linea)
            if "caudal_operacion_ls" in diseno:
                if es_postura_sist and caudal_postura_ext:
                    formula_qop = (f"N° aspersores × Q aspersor (geométrico/de equipo, NO "
                                    f"Q requerido / N° {palabra_pl})")
                else:
                    formula_qop = f"Q requerido / N° {palabra_pl}"
                linea_op = (f"Caudal de operación de la red (el que circula por la tubería "
                             f"mientras opera UNA {palabra}, usado para dimensionar diámetros) = "
                             f"{formula_qop} = {diseno['caudal_operacion_ls']} l/s")
                declarado_qdiseno = declarado.get("caudal_diseno_ls")
                if declarado_qdiseno is not None and _diferencia_relevante(
                        diseno["caudal_operacion_ls"], declarado_qdiseno, 10):
                    linea_op += (f" — el caudal de diseño declarado ({declarado_qdiseno} l/s) no "
                                  f"coincide con el recálculo.")
                lineas_diseno.append(linea_op)
            if "tiempo_total_ciclo_hr" in diseno:
                # Chequeo PRIMARIO de viabilidad temporal (ago-2026): ciclo completo vs. horas
                # disponibles del CICLO (horas/día × Fr días) — válido incluso cuando ni una
                # postura cabe en un día (antes ahí se comparaba, por error, el ciclo completo
                # contra UN solo día; ver docstring de verificacion_diseno_riego).
                linea_ciclo = (f"Tiempo total del ciclo completo (N° {palabra_pl} × Tiempo de "
                                f"riego) = {diseno['tiempo_total_ciclo_hr']} hr")
                if "cabe_en_ciclo_ok" in diseno:
                    fr_usada = r.get("fr_adj_dias")
                    linea_ciclo += (f" — vs. horas disponibles del ciclo (horas/día × Fr={fr_usada} "
                                     f"días) = {diseno['horas_disponibles_ciclo_hr']} hr")
                    if diseno["cabe_en_ciclo_ok"]:
                        linea_ciclo += ": cabe dentro del ciclo."
                    else:
                        linea_ciclo += (": EXCEDE las horas disponibles del ciclo — el diseño no es "
                                         "viable así, debe justificar/ajustar el caudal (ej. con "
                                         "acumulador), la superficie, o la frecuencia de riego. "
                                         "Genera una observación citando estos números.")
                lineas_diseno.append(linea_ciclo)
            if "tiempo_total_dia_hr" in diseno:
                if "dias_necesarios" in diseno:
                    linea_tiempo = (f"Tiempo ocupado en UN día real (con las posturas/día que "
                                     f"rinden las horas disponibles) = {diseno['tiempo_total_dia_hr']} "
                                     f"hr/día — completar {articulo_pl} {diseno['n_sectores']} "
                                     f"{palabra_pl} toma {diseno['dias_necesarios']} día(s)")
                else:
                    linea_tiempo = (f"Tiempo total para regar {articulo_pl} {diseno['n_sectores']} {palabra_pl} = "
                                     f"N° {palabra_pl} × Tiempo de riego = {diseno['tiempo_total_dia_hr']} hr/día")
                if "cabe_en_horas_disponibles" in diseno:
                    if diseno["cabe_en_horas_disponibles"]:
                        linea_tiempo += f" — cabe en las {datos.get('horas_disponibles_dia')} hr/día disponibles declaradas."
                    else:
                        linea_tiempo += (f" — EXCEDE las {datos.get('horas_disponibles_dia')} hr/día disponibles declaradas: "
                                          f"el diseño no es viable así, debe justificar/ajustar el "
                                          f"caudal (ej. con acumulador), la superficie, o distribuir "
                                          f"el riego en más días.")
                lineas_diseno.append(linea_tiempo)
                # Instructivo Técnico de Pequeña Agricultura 2024, punto 5: más de 8 hr de riego diario
                # y/o 5 sectores o más => debe estar automatizado (válvulas eléctricas, programador).
                if ((cobertura or not es_postura_sist) and
                        (diseno["tiempo_total_dia_hr"] > 8 or diseno["n_sectores"] >= 5)):
                    lineas_diseno.append(
                        f"AUTOMATIZACIÓN: el diseño calculado tiene {diseno['n_sectores']} sector(es) y "
                        f"{diseno['tiempo_total_dia_hr']} hr/día de riego — con más de 8 hr de riego diario "
                        f"y/o 5 sectores o más, un proyecto del Programa de Pequeña Agricultura (PEPA) "
                        f"debe ser AUTOMATIZADO (Instructivo Técnico PEPA 2024, punto 5): verifica que el "
                        f"presupuesto incluya válvulas eléctricas, programador de riego y lo necesario "
                        f"para su funcionamiento; si no están, es observable.")
            if "acumulador_requerido" in diseno:
                linea_acum = "Acumulador requerido (ITT-03 §1): "
                if not diseno["acumulador_requerido"]:
                    # Redacción suavizada (ago-2026, feedback real): "no requerido" a secas se leía
                    # como que el acumulador declarado NO tiene justificación alguna — pero estos
                    # chequeos automáticos solo descartan DOS causas puntuales (déficit de caudal
                    # instantáneo, déficit de volumen diario), no cualquier motivo de ingeniería que
                    # el consultor pueda tener (regulación de presión, protección contra golpe de
                    # ariete, filtrado, decantación, etc.) — no se debe concluir que el acumulador
                    # declarado está de más.
                    exento_txt = ""
                    if "diferencia_caudal_operacion_pct" in diseno:
                        exento_txt = (f"La diferencia entre el caudal de operación y el disponible "
                                       f"({diseno['diferencia_caudal_operacion_pct']}%) está exenta "
                                       f"por ser aguas superficiales con diferencia <20%. ")
                    if diseno.get("balance_diario_ok") is False:
                        linea_acum += (exento_txt + "OJO: el caudal instantáneo no exige acumulador, "
                                        "PERO el balance diario de volumen (ver más arriba) SÍ "
                                        "muestra déficit — la fuente no repone en 24 horas lo que "
                                        "exige el diseño, así que igual podría requerirse "
                                        "acumulación por esa vía. Señálalo como observación.")
                    else:
                        linea_acum += (exento_txt + "No se evidencia necesidad de acumulación por "
                                        "déficit de caudal instantáneo ni por déficit de volumen "
                                        "diario. Se requiere verificar la justificación específica "
                                        "del acumulador declarado.")
                elif volumen_acum:
                    linea_acum += (f"requerido (diferencia {diseno.get('diferencia_caudal_operacion_pct')}%) "
                                    f"y el proyecto SÍ declara un acumulador — ver dimensionamiento abajo.")
                else:
                    linea_acum += (f"requerido (el caudal de operación supera al disponible en "
                                    f"{diseno.get('diferencia_caudal_operacion_pct')}%) y el proyecto NO "
                                    f"declara un acumulador.")
                    if not tipo_fuente_agua:
                        linea_acum += (" El expediente no deja explícito el tipo de fuente (superficial/"
                                        "subterránea) — si es superficial y la diferencia fuera <20%, "
                                        "aplicaría la excepción de ITT-03 §1; no lo asumas, señala la "
                                        "falta de acumulador Y la falta de este dato.")
                    linea_acum += " Genera una observación citando estos números."
                lineas_diseno.append(linea_acum)
            if "v_requerido_dia_l" in diseno and "v_fuente_dia_l" in diseno:
                linea_bal = (f"Balance diario de volumen, EN BASE A 24 HORAS (ITT-03 §1): "
                             f"V. requerido = Db diario × Superficie × 10.000 = "
                             f"{diseno['v_requerido_dia_l']} L/día — V. que aporta la fuente en "
                             f"24 hr = {diseno['v_fuente_dia_l']} L/día")
                if diseno.get("balance_diario_ok"):
                    linea_bal += " — la fuente alcanza a reponer el volumen que exige el diseño."
                else:
                    linea_bal += (" — la fuente NO alcanza a reponer el volumen que exige el "
                                   "diseño; NINGÚN acumulador resuelve esto (es un problema del "
                                   "derecho de agua o de la superficie diseñada, no de "
                                   "regulación). Genera una observación citando estos números.")
                lineas_diseno.append(linea_bal)
                if "volumen_minimo_estanque_l" in diseno:
                    volumen_acum_l = round((volumen_acum or 0) * 1000)
                    linea_vmin = (f"Volumen mínimo de acumulador que exige este diseño = ΔQ "
                                  f"(Caudal de operación − Caudal disponible = "
                                  f"{diseno.get('delta_q_estanque_ls')} l/s) × Tiempo total de UN "
                                  f"día × 3.600 = {diseno['volumen_minimo_estanque_l']} L — "
                                  f"dimensiona para sostener el déficit de UN día representativo "
                                  f"del ciclo, asumiendo que la fuente repone durante las horas "
                                  f"sin riego y los días siguientes del ciclo (el volumen del "
                                  f"CICLO COMPLETO es {diseno.get('v_ciclo_l')} L, solo "
                                  f"informativo — DISTINTO del balance diario de arriba, que es "
                                  f"sobre 24 horas completas) — volumen declarado = "
                                  f"{volumen_acum_l} L")
                    if diseno.get("acumulador_ok"):
                        linea_vmin += " — el volumen declarado alcanza."
                    else:
                        linea_vmin += (" — el volumen declarado NO alcanza; debe justificar o "
                                        "aumentar el volumen del acumulador. Genera una "
                                        "observación citando estos números.")
                    lineas_diseno.append(linea_vmin)
                    # Datos informativos del aporte del estanque (Diseñador v106) — mismo chequeo
                    # de arriba, en unidades de tiempo (más intuitivo): ΔQ que debe aportar el
                    # estanque, cuántas horas lo sostiene (autonomía) y cuánto tarda en llenarse
                    # con la fuente sola.
                    if diseno.get("delta_q_estanque_ls"):
                        linea_info = (f"Aporte del estanque: ΔQ = Caudal de operación − Caudal "
                                      f"de la fuente = {diseno['delta_q_estanque_ls']} l/s")
                        if "autonomia_estanque_hr" in diseno:
                            linea_info += (f" — Autonomía = Volumen / ΔQ = "
                                           f"{diseno['autonomia_estanque_hr']} hr")
                        if "tiempo_llenado_estanque_hr" in diseno:
                            linea_info += (f" — Tiempo de llenado desde vacío (solo con la "
                                           f"fuente) = {diseno['tiempo_llenado_estanque_hr']} hr")
                        lineas_diseno.append(linea_info)
                    elif "tiempo_llenado_estanque_hr" in diseno:
                        lineas_diseno.append(
                            f"La fuente sola ya alcanza el caudal de operación (ΔQ del estanque "
                            f"= 0) — tiempo de llenado desde vacío (solo con la fuente) = "
                            f"{diseno['tiempo_llenado_estanque_hr']} hr.")
        elif declarado.get("n_sectores") is not None:
            # El expediente SÍ declara un N° de sectores/posturas, pero el bloque no pudo
            # recalcularlo por falta de algún dato base (caudal disponible, superficie, precipitación
            # del sistema, horas disponibles, o — en Aspersión/Carrete — el marco/espaciamiento de
            # emisores). ANTES esto quedaba en silencio total: `if "n_sectores" in diseno:` (arriba)
            # simplemente no entraba y no se avisaba nada — bug real reportado por el usuario: un N°
            # de sectores puede aparecer en la memoria "mágicamente, sin respaldo" justo PORQUE el
            # expediente nunca declaró la base de cálculo, y sin este aviso la IA nunca se enteraba
            # de que no pudo verificarlo — seguía con el checklist genérico sin comentar nada.
            lineas_diseno.append(
                f"El expediente declara N° de sectores/posturas = {declarado['n_sectores']}, pero "
                f"no fue posible recalcularlo (falta en el expediente algún dato base: caudal "
                f"disponible de la fuente, superficie de riego, precipitación del sistema u horas "
                f"de riego disponibles, según el sistema). Revisa si la memoria al menos JUSTIFICA "
                f"de dónde sale esa cifra (ej. a partir de la capacidad del equipo de bombeo "
                f"elegido, o del caudal disponible) — un N° de sectores declarado sin ningún "
                f"respaldo de cálculo es observable, aunque el número en sí no se pueda verificar "
                f"automáticamente.")
        texto += ("\n\nVERIFICACIÓN DE DISEÑO BASE (relación demanda↔caudal↔tiempo↔sectores/"
                  "posturas↔volumen, cálculo determinístico — en Goteo/Microaspersión el N° de "
                  "sectores se calcula por caudal; en Aspersión/Carrete se usa el N° de POSTURAS "
                  "real de ese sistema, ya calculado arriba, así que Caudal de operación/Tiempo "
                  "total/Balance/Volumen del estanque de acá abajo también son específicos de "
                  "cada sistema, no una referencia genérica. Nota: en Aspersión/Carrete, el "
                  "Tiempo de riego y el Caudal de operación de este bloque parten de la "
                  "Precipitación EFECTIVA — la VA/PP YA calculada desde el marco de emisores/"
                  "cañón cuando está disponible (más confiable que un valor tipeado a mano), y "
                  "solo cae a la Precipitación del sistema declarada si no se pudo calcular):\n"
                  + "\n".join(f"- {l}" for l in lineas_diseno) +
                  "\n\nSi hay una discrepancia relevante, si el diseño no cabe en las horas "
                  "disponibles, si el ciclo tarda más días que Fr, si se requiere un acumulador "
                  "que el proyecto no declara, o si el balance diario o el volumen del acumulador "
                  "no alcanzan, genera una observación citando los números exactos. Si todo "
                  "cuadra, no lo menciones como observación.")

    # Caudal de trabajo por postura vs. caudal disponible — parte diferida del bloque de arriba
    # (ver el comentario en ese punto). NO se compara si hay acumulador declarado: el modelo de
    # acumulador que sí se replicó arriba (v104, forma cerrada por sector) es el de goteo/
    # microaspersión — Aspersión usa en el Diseñador un modelo de posturas propio para el
    # acumulador que no se replica acá (fuera de alcance), así que comparar contra el caudal de
    # la fuente sin más sería incorrecto con acumulador declarado — se omite la comparación antes
    # que arriesgar una observación falsa.
    if postura and postura.get("caudal_postura_ls") is not None and not volumen_acum:
        caudal_disp_postura = datos.get("caudal_disponible_ls")
        if caudal_disp_postura is not None and postura["caudal_postura_ls"] > caudal_disp_postura:
            texto += (f"\n\nADEMÁS, sobre el caudal de trabajo por postura calculado más arriba "
                      f"({postura['caudal_postura_ls']} l/s): SUPERA el caudal disponible "
                      f"({caudal_disp_postura} l/s) — la fuente no alcanza para regar los "
                      f"{n_asp} aspersores de la postura a la vez; genera una observación citando "
                      f"estos números.")
    return texto


def _completar_datos_fv_desde_reporte(datos: dict) -> dict:
    """Completa, con aritmética del código (nunca de la IA), lo que el reporte del Explorador Solar
    permite derivar: generación específica = Total anual / Capacidad instalada (kWh/kWp·año), y,
    si la memoria del consultor no los trae, kWp total y generación anual declarados. Los valores
    del reporte quedan en `reporte_explorador` para poder rastrear de dónde salió el cálculo."""
    if not isinstance(datos, dict):
        return datos
    rep = datos.get("reporte_explorador") or {}
    cap, total = rep.get("capacidad_kw"), rep.get("total_anual_kwh")
    if not (isinstance(cap, (int, float)) and isinstance(total, (int, float)) and cap > 0 and total > 0):
        return datos
    # El reporte da MWh; si la IA no lo convirtió, la específica saldría ~1,4 en vez de ~1.400.
    if total / cap < 20:
        total = total * 1000
        rep["total_anual_kwh"] = total
    datos.setdefault("declarado", {})
    if datos["declarado"].get("kwp_total") is None:
        datos["declarado"]["kwp_total"] = cap
    if datos["declarado"].get("gen_anual_kwh") is None:
        datos["declarado"]["gen_anual_kwh"] = total
    if datos.get("gu_anual") is None:
        datos["gu_anual"] = round(total / cap, 1)
    return datos


async def _extraer_datos_fv(docs_grupo: list) -> dict:
    """Extrae los datos de dimensionamiento fotovoltaico declarados (diseño FV, reporte
    Explorador Solar, presupuesto eléctrico). Nunca inventa: usa null si no aparece.

    Usa el mismo presupuesto de caracteres (120.000) que la revisión del ítem Diseño
    Fotovoltaico (ver MAX_CHARS_POR_ITEM) — antes usaba el default de 60.000 de
    `_texto_grupo_para_extraccion`, la mitad, y con un Excel + memoria de cálculo típicos
    del ítem, datos de la mitad/final del expediente (horas de riego por mes, generación
    específica del Explorador Solar) quedaban truncados fuera del texto que ve la IA."""
    texto = _texto_grupo_para_extraccion(
        docs_grupo, max_chars=MAX_CHARS_POR_ITEM.get("diseno_fotovoltaico", 80000),
        grupo="energetico")
    if not texto.strip():
        return {}
    prompt = f"""Extrae del siguiente expediente los datos del sistema fotovoltaico de bombeo para
riego (bomba a alimentar, consumo por mes, generación del predio) y lo que declara el
consultor. NO inventes ni calcules nada — si un dato no aparece explícitamente, usa null.
Responde SOLO este JSON, sin texto adicional:
{{"pkw": number|null, "adic": number|null, "gu_anual": number|null, "wp": number|null,
"horas_mensuales": [number|null, number|null, number|null, number|null, number|null,
number|null, number|null, number|null, number|null, number|null, number|null, number|null],
"declarado": {{"n_paneles": number|null, "kwp_total": number|null, "gen_anual_kwh": number|null,
"dem_anual_kwh": number|null, "cobertura_pct": number|null, "banco_baterias_kwh": number|null}},
"reporte_explorador": {{"capacidad_kw": number|null, "total_anual_kwh": number|null}}}}

Notas: pkw = potencia de la bomba en kW (si el documento da HP, conviértelo: kW = HP × 0,7457).
adic = consumos adicionales declarados (%, fertirriego/controlador/pérdidas menores).
gu_anual = generación específica anual del predio en kWh por cada kWp instalado y por año
(kWh/kWp·año) — suele salir del reporte del Explorador Solar del Ministerio de Energía, donde
puede llamarse "producción específica", "rendimiento anual" o "energía anual por kWp". Si el
documento solo da la generación total anual (kWh/año) y NO el dato por kWp, déjalo null (no lo
calcules). wp = potencia nominal del panel (Wp).

horas_mensuales: BUSCA CON CUIDADO en tablas de cronograma de riego, calendario de riego,
demanda mensual, balance hídrico o consumo energético mensual — es MUY COMÚN que estas tablas
estén en un archivo Excel adjunto, con un mes por fila o columna y las horas de riego/bombeo
promedio por DÍA de ese mes. Es un array de 12 valores en orden Enero→Diciembre; usa null en los
meses sin ese dato o sin riego.

reporte_explorador = tabla "Resultados de la generación fotovoltaica" del reporte del Explorador
Solar (Ministerio de Energía): capacidad_kw = "Capacidad Instalada" en kW y total_anual_kwh =
"Total Anual" CONVERTIDO A kWh (el reporte lo da en MWh: 10,74 MWh = 10740 kWh). Cópialos tal
cual aparecen; NO calcules la generación específica (el sistema la calcula después).

declarado.kwp_total = potencia fotovoltaica total instalada que declara el proyecto (kWp).
declarado.gen_anual_kwh = energía que el consultor declara que generará el sistema en un año
(kWh/año), del Explorador Solar o de la memoria. declarado.dem_anual_kwh = energía total que el
consultor declara que requiere la bomba/el sistema de riego al año o en la temporada de riego
(kWh/año; "energía requerida", "consumo energético anual", "demanda anual"). declarado.cobertura_pct =
porcentaje de la energía requerida que declara cubrir el sistema fotovoltaico (cobertura, %P,
"balance anual", en % — si viene como fracción 0-1, multiplícalo por 100). declarado.banco_baterias_kwh = capacidad del
banco de baterías, solo si el sistema es aislado con respaldo de baterías.

EXPEDIENTE:
{texto}"""
    try:
        client = _get_client()
        response = await asyncio.to_thread(
            client.messages.create,
            **_kw_haiku(MAX_TOKENS_EXTRACCION),
            messages=[{"role": "user", "content": prompt}],
        )
        _log_uso("2 · Chequeo · extracción fotovoltaica", response, _modelo_haiku())
        return _completar_datos_fv_desde_reporte(_extraer_json_simple(_texto_respuesta(response)))
    except Exception as e:
        print(f"⚠️ _extraer_datos_fv: {e}")
        return {}


def _bloque_verificacion_fv(datos: dict) -> str:
    """Recalcula la verificación fotovoltaica con la metodología del Dimensionamiento Fotovoltaico (demanda
    mensual de la bomba vs. generación anual del Explorador Solar) y arma el bloque para inyectar
    en el prompt. Solo calcula si están los datos base imprescindibles (bomba y horas por mes)."""
    if not datos:
        return ""
    declarado = datos.get("declarado") or {}
    r = calculos_riego.verificacion_fv_anual(
        pkw=datos.get("pkw"), adic=datos.get("adic"),
        horas_mensuales=datos.get("horas_mensuales"), gu_anual=datos.get("gu_anual"),
        kwp_declarado=declarado.get("kwp_total"), n_paneles=declarado.get("n_paneles"),
        wp=datos.get("wp"), gen_anual_declarada=declarado.get("gen_anual_kwh"),
        dem_anual_declarada=declarado.get("dem_anual_kwh"),
        cobertura_declarada_pct=declarado.get("cobertura_pct"),
    )
    if not r:
        return ""
    lineas = [f"Demanda anual de la bomba = Σ mes (horas/día × {datos['pkw']} kW × "
              f"(1 + {datos.get('adic') or 0} % adicionales) × días del mes) = {r['dem_anual_kwh']} kWh/año"]
    if r.get("gu_anual"):
        derivada = (" — DERIVADA de la generación anual declarada ÷ kWp declarado: dato del propio "
                    "consultor, no un cálculo independiente con el Explorador Solar") if r.get("gu_derivada") else ""
        lineas.append(f"Generación específica del predio = {r['gu_anual']} kWh/kWp·año "
                      f"({r['gu_dia_prom']} kWh/kWp·día promedio){derivada}")
        lineas.append(f"kWp requeridos por balance anual = demanda ÷ generación específica = {r['kwp_requerido']} kWp")
        if r.get("cobertura_pct") is not None:
            lineas.append(f"Con {declarado['kwp_total']} kWp declarados: generación {r['gen_anual_kwh']} kWh/año, "
                          f"cobertura anual {r['cobertura_pct']} % (holgura {r['holgura_pct']} %)")
    if r.get("pct_p") is not None:
        lineas.append(f"%P del instructivo CNR (ITT-02 §4.5.1.2) = generación anual declarada "
                      f"{declarado['gen_anual_kwh']} kWh ÷ demanda {r['dem_anual_kwh']} kWh = "
                      f"{round(r['pct_p'] * 100, 1)} % (el %P aplicable queda tope en 100 %)")
    comparaciones = []
    if r["demanda"].get("horas_excedidas"):
        comparaciones.append("Horas de riego imposibles (>24 h/día) declaradas en: "
                             + ", ".join(r["demanda"]["horas_excedidas"]) + ".")
    if r.get("recurso_en_rango") is False:
        comparaciones.append(f"La generación específica ({r['gu_dia_prom']} kWh/kWp·día) está fuera de lo "
                             "esperable en Chile (3 a 7) — verificar que corresponda al punto GPS del predio.")
    if r.get("cubre") is False:
        comparaciones.append(f"El kWp declarado ({declarado['kwp_total']}) NO cubre la demanda anual: "
                             f"se requieren al menos {r['kwp_requerido']} kWp (cobertura {r['cobertura_pct']} %).")
    if r.get("holgura_alta"):
        comparaciones.append(f"El kWp declarado supera en {r['holgura_pct']} % lo requerido — pedir "
                             "justificar el sobredimensionamiento (es aceptable solo por tamaños comerciales de equipos).")
    if r.get("paneles_coinciden") is False:
        comparaciones.append(f"{declarado['n_paneles']} paneles × {datos['wp']} Wp = {r['kwp_por_paneles']} kWp, "
                             f"no coincide con los {declarado['kwp_total']} kWp declarados.")
    if r.get("gen_declarada_coincide") is False:
        comparaciones.append(f"La generación anual declarada ({declarado['gen_anual_kwh']} kWh) difiere "
                             f"{r['gen_declarada_dif_pct']} % de kWp declarado × generación específica ({r['gen_anual_kwh']} kWh).")
    if r.get("dem_declarada_coincide") is False:
        comparaciones.append(f"La energía requerida que declara el consultor ({declarado['dem_anual_kwh']} kWh/año) "
                             f"difiere {r['dem_declarada_dif_pct']} % de la demanda recalculada ({r['dem_anual_kwh']} kWh/año): "
                             "revisar horas de riego, potencia de la bomba y consumos adicionales que usó.")
    if r.get("cob_declarada_coincide") is False:
        comparaciones.append(f"La cobertura que declara el consultor ({declarado['cobertura_pct']} %) difiere "
                             f"{r['cob_declarada_dif_pts']} puntos de la recalculada ({r['cobertura_pct']} %).")
    if r.get("pct_p") is not None and r["pct_p"] < 0.999:
        comparaciones.append("La generación anual declarada es menor a la energía requerida: el instructivo pide "
                             "generar el 100 % anual o la fracción complementaria declarada.")
    texto = ("\n\nVERIFICACIÓN FOTOVOLTAICA (cálculo determinístico con la metodología del Revisor "
            "Fotovoltaico — demanda mensual de la bomba vs. generación anual del Explorador Solar; no es una "
            "estimación de la IA, es un recálculo exacto a partir de los datos que declara el expediente. "
            "NO verifica el modo aislado hora a hora):\n"
            + "\n".join(f"- {l}" for l in lineas))
    if comparaciones:
        texto += ("\n\nDISCREPANCIAS con lo declarado en el expediente:\n"
                  + "\n".join(f"- {c}" for c in comparaciones) +
                  "\nGenera una observación citando estos números exactos.")
    else:
        texto += "\n\nSin datos declarados para comparar, o coinciden con el recálculo — no lo menciones como observación."
    return texto


# ── Verificación de precios contra la tabla de precios referenciales promedio ──────
# A diferencia de las verificaciones anteriores (fórmulas exactas), esto compara texto libre
# (la partida del presupuesto) contra un catálogo de referencia — es inherentemente aproximado
# (match por similitud de palabras, no por código de producto). NO es una copia oficial de la
# CNR: es una tabla de precios promedio que el revisor arma y sube en /admin/precios (Excel:
# categoria/item/unidad/precio); si no ha subido nada, este bloque queda vacío y el análisis
# del presupuesto sigue igual que siempre (puramente aditivo).

TOLERANCIA_PRECIO_PCT = 30   # variación normal de mercado; fuera de este rango se observa
_STOPWORDS_PRECIO = {"de", "del", "la", "el", "los", "las", "para", "con", "y", "en", "a",
                      "un", "una", "por", "su"}


def _tokens_precio(texto: str) -> set:
    texto = re.sub(r"[^\w\s]", " ", (texto or "").lower())
    return {t for t in texto.split() if t and t not in _STOPWORDS_PRECIO}


def _similitud_item_precio(a: str, b: str) -> float:
    """Similitud por solapamiento de palabras (Jaccard) — más robusto que comparar caracteres
    ante reordenamientos ("Tubería PVC 110mm C-10" vs "Tubería PVC clase 10 diámetro 110mm")."""
    ta, tb = _tokens_precio(a), _tokens_precio(b)
    if not ta or not tb:
        return 0.0
    return len(ta & tb) / len(ta | tb)


def _mejor_match_precio(item_texto: str, tabla_precios: list):
    mejor, mejor_score = None, 0.0
    for ref in tabla_precios:
        score = _similitud_item_precio(item_texto, f"{ref.get('categoria','')} {ref.get('item','')}")
        if score > mejor_score:
            mejor, mejor_score = ref, score
    return mejor if mejor_score >= 0.35 else None


def _partidas_modificadas(partidas_mod: list, partidas_orig: list) -> tuple:
    """Partidas del presupuesto MODIFICADO que son nuevas o cuyo precio unitario cambió respecto del
    ORIGINAL (nov-2026). Lo ya aprobado no se vuelve a observar: una partida con nombre equivalente
    (similitud >= 0,6) y mismo precio unitario (±1 %) se descarta. Devuelve (partidas, comparado);
    `comparado` es False si no hay partidas del original para comparar (se devuelven todas)."""
    partidas_mod = [p for p in (partidas_mod or []) if isinstance(p, dict)]
    partidas_orig = [p for p in (partidas_orig or []) if isinstance(p, dict)]
    if not partidas_orig:
        return partidas_mod, False
    cambiadas = []
    for p in partidas_mod:
        nombre, pu = p.get("item") or "", p.get("precio_unitario")
        mejor, mejor_s = None, 0.0
        for o in partidas_orig:
            sc = _similitud_item_precio(nombre, o.get("item") or "")
            if sc > mejor_s:
                mejor, mejor_s = o, sc
        if mejor is not None and mejor_s >= 0.6:
            opu = mejor.get("precio_unitario")
            if pu is None or opu in (None, 0) or abs(pu - opu) / abs(opu) <= 0.01:
                continue
        cambiadas.append(p)
    return cambiadas, True


async def _extraer_partidas_presupuesto(docs_grupo: list) -> dict:
    """Extrae las partidas (ítem, unidad, cantidad, precio unitario) declaradas en el
    presupuesto. Nunca inventa: usa null si un dato no aparece en el texto."""
    texto = _texto_grupo_para_extraccion([
        dict(d, texto_extraido=_numeros_excel_a_chileno(d.get("texto_extraido") or ""))
        if (d.get("filename") or d.get("nombre_original") or "").lower().endswith((".xls", ".xlsx"))
        else d for d in docs_grupo])
    if not texto.strip():
        return {}
    prompt = f"""Extrae del siguiente presupuesto TODAS las partidas de materiales/equipos con
sus datos declarados. NO inventes ni calcules nada — si un dato no aparece explícitamente, usa null.
Responde SOLO este JSON, sin texto adicional:
{{"partidas": [{{"item": "descripción de la partida tal como aparece", "unidad": "un"|"m"|"m2"|"m3"|"kg"|null,
"cantidad": number|null, "precio_unitario": number|null}}]}}

⚠️ NOTACIÓN CHILENA: coma (,) = decimal · punto (.) = miles. Ej: "1.234,56" = 1234.56. Convierte
todos los precios a número plano sin separador de miles.

PRESUPUESTO:
{texto}"""
    try:
        client = _get_client()
        response = await asyncio.to_thread(
            client.messages.create,
            # dic-2026: con 4000 un presupuesto real (≈100 partidas) salía cortado y la extracción
            # quedaba vacía sin aviso. 16000 queda bajo el umbral del SDK que exige streaming.
            **_kw_haiku(16000),
            messages=[{"role": "user", "content": prompt}],
        )
        _log_uso("3 · Revisión · partidas de presupuesto", response, _modelo_haiku())
        if getattr(response, "stop_reason", "") == "max_tokens":
            print("⚠️ _extraer_partidas_presupuesto: respuesta cortada por max_tokens (se rescata lo completo)")
        return _extraer_json_tolerante(_texto_respuesta(response))
    except Exception as e:
        print(f"⚠️ _extraer_partidas_presupuesto: {e}")
        return {}


def numero_desde_texto(valor):
    """Convierte a número lo que la IA (o datos ya guardados) traiga como monto: acepta int/float
    o texto en notación chilena ("1.234.567", "12.500,50", "$ 1.234", "(500)" = negativo).
    Devuelve None si no es interpretable — nunca lanza. Regla de ambigüedad del punto: es
    separador de MILES solo si todos los grupos tras el primero tienen 3 dígitos y el primero
    tiene 1-3 ("1.234" = 1234); en cualquier otro caso es decimal ("12.5" = 12,5)."""
    if valor is None or isinstance(valor, bool):
        return None
    if isinstance(valor, (int, float)):
        return valor if valor == valor else None          # descarta NaN
    if not isinstance(valor, str):
        return None
    s = valor.strip()
    negativo = s.startswith("-") or (s.startswith("(") and s.endswith(")"))
    s = re.sub(r"[^\d.,]", "", s)
    if not s or not re.search(r"\d", s):
        return None
    if "," in s:
        s = s.replace(".", "").replace(",", ".")
    elif "." in s:
        partes = s.split(".")
        if all(len(p) == 3 for p in partes[1:]) and 1 <= len(partes[0]) <= 3:
            s = "".join(partes)
        elif len(partes) > 2:
            return None
    try:
        n = float(s)
    except ValueError:
        return None
    return -n if negativo else n


_RE_NUM_ITEM = re.compile(r"\d+")


def _normalizar_item_presupuesto(texto: str) -> str:
    """"Sub-Total", "Sub Total", "SUBTOTAL" → mismo texto normalizado ("subtotal"), para que el
    emparejamiento entre versiones (`comparar_presupuesto_general`) y la detección de la fila
    Total (`_es_fila_total`) no dependan de cómo el consultor separó/guionó la palabra."""
    t = re.sub(r"\bsub[\s\-]*total\b", "subtotal", (texto or "").lower())
    t = re.sub(r"\bg\.?\s?g\.?(?=\W|$)", "gastos generales", t)
    t = re.sub(r"\bi\.?\s?t\.?\s?o\.?(?=\W|$)", "inspección técnica obras", t)
    return re.sub(r"\bi\.\s?v\.\s?a\.?(?=\W|$)", "iva", t)


def _numeros_item(texto: str) -> frozenset:
    """Números que aparecen en el NOMBRE de un ítem del presupuesto (ej. "Sub-Total (1)" → {"1"}).
    Con solo similitud de palabras, "Sub-Total (1)" y "Sub-Total (2)" comparten todo el texto no
    numérico y calzaban por error entre sí — `comparar_presupuesto_general` exige que estos
    números coincidan cuando AMBOS ítems los declaran."""
    return frozenset(_RE_NUM_ITEM.findall(texto or ""))


def _es_fila_total(nombre: str) -> bool:
    """True si `nombre` es la fila de TOTAL general (no un subtotal) — "Total", "Total General",
    "Costo Total", pero NUNCA "Subtotal 2" ni "Sub-Total (1)". Usado como respaldo cuando la IA no
    devuelve `total` explícito: sumar TODAS las filas del cuadro resumen duplicaría montos, ya que
    ahora se extraen también las líneas que componen cada subtotal (ver prompt de
    `extraer_presupuesto_general`) — la fila Total, en cambio, ya es la suma correcta."""
    n = _normalizar_item_presupuesto(nombre)
    return bool(re.search(r"\btotal\b", n)) and "subtotal" not in n


# Categorías COMUNES para comparar el presupuesto original contra el modificado en Modificaciones
# (nov-2026). El original suele ser un Excel con un resumen corto y el modificado un PDF extendido
# con otra estructura: emparejar filas por nombre marcaba como "Eliminado"/"Nuevo" casi todo
# (falsos positivos que llegaron a las observaciones). Llevando ambos a las mismas categorías, la
# comparación es posible aunque cada consultor rotule distinto.
CATEGORIAS_PRESUPUESTO_MOD = [
    ("riego", "Sistema de riego"),
    ("fv", "Generación fotovoltaica"),
    ("civiles", "Obras civiles y otras obras"),
    ("gg", "Gastos generales"),
    ("util", "Utilidades"),
    ("imprev", "Imprevistos"),
    ("estudios", "Estudios, preparación del proyecto e ITO"),
    ("neto", "Total neto (antes de IVA)"),
    ("iva", "IVA"),
    ("total", "Total del proyecto"),
]


_RE_FLOTANTE_EXCEL = re.compile(r"^-?\d+\.\d+(?:e[+-]?\d+)?$", re.I)
_RE_MILES_CHILENO = re.compile(r"^-?\d{1,3}\.\d{3}$")
_CLAVES_CUADRO_RESUMEN = [re.compile(p, re.I) for p in (
    r"gastos?\s+generales|\bg\.\s?g\.", r"utilidad", r"imprevisto", r"\bi\.?v\.?a\b",
    r"\bi\.?t\.?o\b|inspecci[óo]n\s+t[ée]cnica", r"sub[\s-]*total", r"(?<!sub)(?<!sub[\s-])\btotal\b",
    r"\bestudios?\b")]
MAX_CHARS_PRESUPUESTO = 60000


def _numeros_excel_a_chileno(texto: str) -> str:
    """El texto guardado de un Excel trae los decimales con PUNTO, que es como Python escribe los
    números (12345,678 → "12345.678"), mientras que a la IA se le indica que el punto es de miles.
    Pasa esas celdas a notación chilena. "350.125" se deja igual: en Chile es 350 mil 125, y desde el
    texto no se puede saber más (con el archivo a mano, `extract_excel_chileno` lee el valor real)."""
    def celda(c):
        s = c.strip()
        if not _RE_FLOTANTE_EXCEL.match(s) or _RE_MILES_CHILENO.match(s):
            return c
        return numero_a_chileno(float(s))
    return "\n".join(" | ".join(celda(c) for c in linea.split(" | ")) for linea in texto.split("\n"))


def _extracto_cuadro_resumen(texto: str, contexto: int = 15) -> str:
    """Tramo del documento donde se concentra el cuadro resumen (Gastos Generales, Utilidad,
    Imprevistos, IVA, Total…). En presupuestos largos ese cuadro puede quedar justo en la parte que
    se recorta, por eso se entrega aparte. A igual puntaje gana el último: el detalle va antes."""
    lineas = texto.split("\n")
    marcas = [{i for i, r in enumerate(_CLAVES_CUADRO_RESUMEN) if r.search(l)} for l in lineas]
    mejor, inicio = 0, None
    for i, m in enumerate(marcas):
        if m:
            puntaje = len(set().union(*marcas[i:i + 30]))
            if puntaje >= mejor:
                mejor, inicio = puntaje, i
    if inicio is None or mejor < 3:
        return ""
    return "\n".join(lineas[max(0, inicio - contexto):inicio + 30 + contexto])[:8000]


def _texto_presupuesto(docs_grupo: list, ruta_uploads: str = None) -> str:
    """Texto de los presupuestos (Excel o PDF con texto) para la extracción: con los números de Excel en
    notación chilena y el cuadro resumen por delante si el documento es más largo que el tope."""
    from extractor import extract_text, extract_excel_chileno
    docs, extractos = [], []
    for d in docs_grupo:
        texto = (d.get("texto_extraido") or "").strip()
        if texto in ("", "__PDF_ESCANEADO__"):
            continue
        ext = os.path.splitext(d.get("filename") or d.get("nombre_original") or "")[1].lower()
        fp = os.path.join(ruta_uploads, d["filename"]) if ruta_uploads and d.get("filename") else ""
        completo = ""
        if fp and os.path.isfile(fp):
            try:
                if ext in (".xls", ".xlsx"):
                    completo = extract_excel_chileno(fp)
                elif "caracteres omitidos" in texto:      # guardado recortado: se relee completo
                    completo = extract_text(fp, ext)
            except Exception as e:
                print(f"⚠️ presupuesto: no se pudo releer el archivo: {type(e).__name__}: {e}")
        if not completo.strip() or completo.startswith("[Error"):
            completo = _numeros_excel_a_chileno(texto) if ext in (".xls", ".xlsx") else texto
        docs.append(dict(d, texto_extraido=completo))
    if sum(len(d["texto_extraido"]) for d in docs) > MAX_CHARS_PRESUPUESTO:
        extractos = [f"--- CUADRO RESUMEN de {d.get('nombre_original', '')} (extracto) ---\n{e}"
                     for d in docs for e in [_extracto_cuadro_resumen(d["texto_extraido"])] if e]
    return "\n\n".join(extractos + [_texto_grupo_para_extraccion(docs, max_chars=MAX_CHARS_PRESUPUESTO)])


_REGLA_MONEDA_PRESUPUESTO = """MONEDA: si el cuadro trae los montos en pesos Y en UF, usa SIEMPRE la columna en pesos y no
mezcles ambas. Si solo está en UF, entrega esos valores en UF. Indícalo en "moneda": "CLP" o "UF"."""


def _moneda(data: dict) -> str:
    return "UF" if str((data or {}).get("moneda") or "").strip().upper() == "UF" else "CLP"


async def extraer_presupuesto_categorias(docs_grupo: list, ruta_uploads: str = None) -> dict:
    """Lleva un presupuesto a las categorías comunes de `CATEGORIAS_PRESUPUESTO_MOD`. Devuelve
    {clave: monto} solo con las categorías que el documento permite determinar (explícitas o suma de
    líneas explícitas); {} si no pudo. Nunca inventa ni estima."""
    texto = await asyncio.to_thread(_texto_presupuesto, docs_grupo, ruta_uploads)
    if not texto.strip():
        return {}
    lista = "\n".join(f'- "{k}": {lbl}' for k, lbl in CATEGORIAS_PRESUPUESTO_MOD)
    prompt = f"""Del siguiente presupuesto de un proyecto de riego, entrega el monto de cada una de estas
CATEGORÍAS COMUNES (el consultor puede rotularlas distinto):
{lista}

Reglas:
- Usa el monto explícito del documento; si la categoría viene repartida en varias líneas, SUMA esas
  líneas. NO sumes subtotales y sus líneas a la vez (no dupliques).
- "neto" es el total del proyecto ANTES de IVA (incluye estudios/preparación solo si el
  presupuesto los suma antes del IVA); "total" es el total final del proyecto, con IVA.
- Si una categoría no aparece o no se puede determinar con certeza, pon null. NO estimes, NO
  calcules lo que no está, NO inventes.
- Montos como número plano, sin separador de miles. ⚠️ NOTACIÓN CHILENA: coma (,) = decimal,
  punto (.) = miles (ej. "1.234,56" = 1234.56).
- {_REGLA_MONEDA_PRESUPUESTO}
Responde SOLO este JSON: {{"moneda": "CLP"|"UF", "riego": number|null, "fv": number|null, "civiles": number|null,
"gg": number|null, "util": number|null, "imprev": number|null, "estudios": number|null,
"neto": number|null, "iva": number|null, "total": number|null}}

PRESUPUESTO:
{texto}"""
    try:
        client = _get_client()
        response = await asyncio.to_thread(
            client.messages.create,
            **_kw_haiku(1000),
            messages=[{"role": "user", "content": prompt}],
        )
        _log_uso("3 · Modificación · presupuesto por categorías", response, _modelo_haiku())
        data = _extraer_json_tolerante(_texto_respuesta(response))
        out = {}
        if isinstance(data, dict):
            for k, _lbl in CATEGORIAS_PRESUPUESTO_MOD:
                v = numero_desde_texto(data.get(k))
                if v is not None:
                    out[k] = v
            if out:
                out["moneda"] = _moneda(data)
        return out
    except Exception as e:
        print(f"⚠️ extraer_presupuesto_categorias: {e}")
        return {}


async def extraer_presupuesto_general(docs_grupo: list, ruta_uploads: str = None) -> dict:
    """Extrae el CUADRO RESUMEN GENERAL del presupuesto (categorías y totales, ej. Obras
    Civiles/Sistema de Riego, Gastos Generales, Utilidad, Imprevistos, Estudio, ITO, IVA, Total)
    tal como el consultor las presenta en su documento — NO normaliza nombres ni fuerza
    categorías fijas, porque cada consultor las rotula distinto y el emparejamiento entre
    versiones (`comparar_presupuesto_general`) depende de comparar esos nombres literales.

    Distinto de `_extraer_partidas_presupuesto` (presupuesto DETALLADO: partidas con unidad/
    cantidad/precio unitario, usado para comparar contra la tabla de precios referenciales).
    Este extrae el resumen general — sirve además para verificar los mínimos de las reglas
    b/c/d/f/h del checklist de `presupuesto` (Gastos Generales, Imprevistos, Estudio, ITO, tope
    del 15%). Nunca inventa: si un ítem no aparece explícitamente, no se incluye."""
    texto = await asyncio.to_thread(_texto_presupuesto, docs_grupo, ruta_uploads)
    if not texto.strip():
        return {}
    prompt = f"""Extrae del siguiente presupuesto el CUADRO RESUMEN GENERAL — la tabla de totales
por categoría tal como el consultor la presenta (por ejemplo: Sistema de Riego/Obras Civiles,
Gastos Generales, Utilidad, Imprevistos, Estudio/Diseño, Inspección Técnica de Obras (ITO), IVA,
Total). NO es el detalle de partidas con precio unitario — es el cuadro resumen/totales, casi
siempre una tabla corta aparte del detalle.

IMPORTANTE — extrae CADA FILA de esa tabla resumen, no solo los subtotales: si una categoría
viene desglosada en varias líneas antes de su subtotal (ej. "Instalación y excavación de
zanjas", "Instalación sistema de riego por goteo", "Instalación de Scall", seguidas de
"Sub-Total (1)"), extrae las CUATRO filas — las líneas individuales Y el subtotal — igual que
harías con cualquier categoría de una sola línea. NO colapses un grupo de líneas en solo su
subtotal. Lo que distingue esta tabla resumen de la detallada es que sus filas NO traen columnas
de unidad/cantidad/precio unitario (son solo ítem + monto) — no la cantidad de filas que tenga:
una tabla resumen puede perfectamente tener varias líneas por categoría.

Usa los nombres EXACTOS que aparecen en el documento, sin normalizar ni traducir. NO inventes ni
calcules nada — si un ítem no aparece explícitamente, no lo incluyas.

SI EL DOCUMENTO NO TRAE CUADRO RESUMEN (es solo el presupuesto DETALLADO por partidas, sin un total
final del proyecto), NO respondas vacío: pon "detallado": true, "total": null y en "items" una fila por
CAPÍTULO o sección (ej. "Red hidráulica", "Centro de control", "Servicios"), nunca por partida:
- Si el capítulo trae su total escrito (a veces en otra columna o en la fila que lo cierra), ponlo en
  "monto".
- Si no lo trae, deja "monto": null y copia en "partidas" el subtotal de CADA partida del capítulo. No
  las sumes tú: la suma la hace la app.
- Usa los capítulos de menor nivel y NO incluyas filas que sumen otros capítulos (ej. "Total materiales"),
  para no contar dos veces.
En cualquier otro caso, "detallado": false y sin "partidas".

Responde SOLO este JSON, sin texto adicional:
{{"detallado": true|false, "moneda": "CLP"|"UF",
"items": [{{"item": "nombre tal como aparece en el documento", "monto": number|null, "partidas": [number]}}],
"total": number|null}}

"total" es el costo TOTAL FINAL del proyecto, con IVA incluido si el presupuesto lo agrega; nunca un
subtotal ni el neto. {_REGLA_MONEDA_PRESUPUESTO}

⚠️ NOTACIÓN CHILENA: coma (,) = decimal · punto (.) = miles. Ej: "1.234,56" = 1234.56. Convierte
todos los montos a número plano sin separador de miles.

PRESUPUESTO:
{texto}"""
    try:
        client = _get_client()
        response = await asyncio.to_thread(
            client.messages.create,
            **_kw_haiku(4000),   # presupuestos pueden tener muchas filas
            messages=[{"role": "user", "content": prompt}],
        )
        _log_uso("3 · Revisión · presupuesto general (resumen)", response, _modelo_haiku())
        data = _extraer_json_tolerante(_texto_respuesta(response))
        # Lo que devuelve la IA se SANEA antes de guardarse: un monto como texto ("1.234.567")
        # quedaría persistido y rompería (TypeError al restar) las páginas Respuestas y
        # Presupuesto en cada carga, sin forma de arreglarlo desde la propia app.
        items = []
        for it in (data.get("items") or []) if isinstance(data, dict) else []:
            if not isinstance(it, dict):
                continue
            nombre = str(it.get("item") or "").strip()
            if nombre:
                monto = numero_desde_texto(it.get("monto"))
                if monto is None and isinstance(it.get("partidas"), list):
                    partidas = [n for n in map(numero_desde_texto, it["partidas"]) if n is not None]
                    monto = sum(partidas) if partidas else None
                items.append({"item": nombre, "monto": monto})
        total = numero_desde_texto(data.get("total")) if isinstance(data, dict) else None
        if isinstance(data, dict) and data.get("detallado") is True and total is None:
            # Solo presupuesto detallado: el total es la suma de sus capítulos (obras, sin gastos
            # generales ni IVA). Va marcado para no compararlo con un total final ni pasarlo a UF.
            items = [i for i in items if i["monto"] is not None and not _es_fila_total(i["item"])]
            return {"items": items, "total": sum(i["monto"] for i in items) if items else None,
                    "moneda": _moneda(data), "detallado": True}
        if total is None and items:
            # Respaldo si la IA no devolvió "total": usar la fila cuyo nombre ES el total general
            # (`_es_fila_total`), NUNCA sumar todas las filas — desde que se extrae cada línea
            # individual además de los subtotales, sumar todo duplica/triplica el monto real
            # (línea + su subtotal + el total ya los cuenta). Si no hay una fila Total reconocible,
            # se deja None: mejor sin dato de respaldo que uno mal calculado.
            candidatos_total = [i["monto"] for i in items
                                if i["monto"] is not None and _es_fila_total(i["item"])]
            if candidatos_total:
                total = max(candidatos_total)
        return {"items": items, "total": total, "moneda": _moneda(data)}
    except Exception as e:
        print(f"⚠️ extraer_presupuesto_general: {e}")
        return {}


def comparar_presupuesto_general(items_inicial: list, items_final: list) -> list:
    """Empareja los ítems del presupuesto general entre la versión INICIAL (la primera extraída,
    al revisar el ítem Presupuesto) y la ÚLTIMA (la más reciente entregada en una respuesta de
    subsanación) por similitud de nombre — mismo criterio de Jaccard sobre tokens que usa
    `_mejor_match_precio` para las partidas detalladas, porque cada consultor rotula sus
    categorías con palabras distintas ("Gastos Generales" vs "G.G.", "Sub-Total" vs "Subtotal").

    Dos reglas más, sobre el emparejamiento simple por similitud:
    - Si AMBOS nombres declaran números (ej. secciones "Sub-Total (1)"/"Sub-Total (2)"), esos
      números deben COINCIDIR para poder emparejarse — sin esto, "(1)" y "(2)" comparten todo el
      resto del texto y calzaban entre sí por error (probado: mostraba una diferencia FALSA si
      una de las dos secciones se eliminaba entre versiones).
    - La asignación es GLOBAL por mejor puntaje, no por orden de aparición: antes, el primer ítem
      de `items_inicial` se quedaba con el primer candidato ≥0,35 aunque hubiera uno mejor más
      adelante en la lista, dejando ese mejor candidato sin pareja.

    Devuelve una fila por cada ítem de cualquiera de las dos versiones (incluye los que solo
    aparecen en una — agregados o eliminados entre versiones), en el mismo orden de
    `items_inicial` seguido de los agregados nuevos, con `diferencia = final - inicial` cuando
    ambos montos existen."""
    items_inicial = [i for i in (items_inicial or []) if isinstance(i, dict)]
    items_final = [i for i in (items_final or []) if isinstance(i, dict)]
    nombres_a = [str(a.get("item") or "").strip() for a in items_inicial]
    nombres_b = [str(b.get("item") or "").strip() for b in items_final]

    candidatos = []
    for i, na in enumerate(nombres_a):
        if not na:
            continue
        num_a = _numeros_item(na)
        norm_a = _normalizar_item_presupuesto(na)
        for j, nb in enumerate(nombres_b):
            if not nb:
                continue
            num_b = _numeros_item(nb)
            if num_a and num_b and num_a != num_b:
                continue
            score = _similitud_item_precio(norm_a, _normalizar_item_presupuesto(nb))
            if score >= 0.35:
                candidatos.append((score, i, j))
    candidatos.sort(key=lambda c: c[0], reverse=True)
    usados_a, usados_b, pareja_de = set(), set(), {}
    for score, i, j in candidatos:
        if i in usados_a or j in usados_b:
            continue
        usados_a.add(i)
        usados_b.add(j)
        pareja_de[i] = j

    filas = []
    for i, nombre_a in enumerate(nombres_a):
        if not nombre_a:
            continue
        monto_a = numero_desde_texto(items_inicial[i].get("monto"))
        j = pareja_de.get(i)
        monto_b = numero_desde_texto(items_final[j].get("monto")) if j is not None else None
        diferencia = (monto_b - monto_a) if (monto_a is not None and monto_b is not None) else None
        filas.append({"item": nombre_a, "costo_inicial": monto_a, "costo_final": monto_b,
                      "diferencia": diferencia})
    for j, nombre_b in enumerate(nombres_b):
        if j in usados_b or not nombre_b:
            continue
        filas.append({"item": nombre_b, "costo_inicial": None,
                      "costo_final": numero_desde_texto(items_final[j].get("monto")),
                      "diferencia": None})
    return filas


def _extraer_json_tolerante(content: str) -> dict:
    """Como _extraer_json_simple, pero si el JSON quedó cortado a mitad (lista larga de
    partidas y el thinking se comió el cupo), reintenta cerrando llaves/corchetes abiertos."""
    data = _extraer_json_simple(content)
    if data:
        return data
    start = content.find("{")
    if start < 0:
        return {}
    frag = content[start:]
    # Si se cortó a mitad de un elemento (p. ej. dentro de un string), se retrocede al último
    # objeto completo ("}") y se cierran corchetes/llaves; se pierde solo la partida incompleta.
    fin = len(frag)
    for _ in range(200):
        intento = frag[:fin]
        intento += "]" * (intento.count("[") - intento.count("]"))
        intento += "}" * (intento.count("{") - intento.count("}"))
        try:
            return json.loads(intento)
        except Exception:
            fin = frag.rfind("}", 0, fin - 1 if fin == len(frag) else fin) + 1
            if fin <= 0:
                return {}
    return {}


def _bloque_verificacion_precios(partidas: list, tabla_precios: list) -> str:
    """Compara cada partida declarada contra su mejor match en la tabla de precios
    referenciales PROMEDIO (no oficial de la CNR). Solo reporta las que exceden
    TOLERANCIA_PRECIO_PCT — evita ruido en partidas que calzan razonablemente con el precio
    de referencia."""
    if not partidas or not tabla_precios:
        return ""
    lineas = []
    for p in partidas:
        item_texto = (p.get("item") or "").strip()
        precio_decl = p.get("precio_unitario")
        if not item_texto or precio_decl is None:
            continue
        match = _mejor_match_precio(item_texto, tabla_precios)
        if not match or not match.get("precio"):
            continue
        precio_ref = match["precio"]
        diff_pct = (precio_decl - precio_ref) / precio_ref * 100
        if abs(diff_pct) < TOLERANCIA_PRECIO_PCT:
            continue
        signo = "sobreprecio" if diff_pct > 0 else "posible subvaluación"
        unidad = f"/{p['unidad']}" if p.get("unidad") else ""
        lineas.append(
            f'- "{item_texto}" declarado a ${precio_decl:,.0f}{unidad} vs referencia CNR '
            f'"{match["item"]}" (categoría {match.get("categoria","")}) = ${precio_ref:,.0f} '
            f'→ {signo} de {abs(diff_pct):.0f}%'
        )
    if not lineas:
        return ""
    return ("\n\nVERIFICACIÓN DE PRECIOS (comparación contra una tabla de precios referenciales "
            "PROMEDIO que subió el revisor — NO es una tabla oficial certificada por la CNR, es "
            "una referencia aproximada; el match entre la partida y el catálogo también es "
            "aproximado por similitud de texto, NO por código de producto exacto. Verifica tú "
            "mismo que el match corresponda al mismo producto antes de observar, ignora los que "
            "no calcen, y no cites esto como \"precio oficial CNR\" en la observación — di "
            "\"precio referencial promedio\"):\n"
            + "\n".join(lineas) +
            f"\n\nSi la diferencia es real y el match es correcto (>±{TOLERANCIA_PRECIO_PCT}% de "
            "diferencia), genera una observación citando los montos exactos. Si el match no "
            "corresponde al mismo producto, ignóralo por completo — no lo menciones.")


async def _analizar_grupo(nombre: str, checklist: str, docs_grupo: list, documentos: list, *,
                          modo: str = "EJE TEMÁTICO", es_coherencia: bool = False,
                          observaciones_previas: list = None,
                          bases_texto: str = "", concurso_id: str = "",
                          feedback_concurso: list = None, feedback_key: str = "",
                          criterios_aprendidos: str = "", criterios_enfasis: str = "",
                          bloque_verificacion: str = "", contexto_extra: str = "",
                          consultor: dict = None, resumen: dict = None,
                          max_chars_total: int = MAX_CHARS_EJE_TOTAL,
                          max_tokens_total: int = MAX_TOKENS_SONNET,
                          tipo_revision: str = "tecnica", ruta_uploads: str = None,
                          normativa_item: str = "", normativa_comun: str = "",
                          effort: str = None) -> dict:
    """
    Núcleo de análisis de un grupo de documentos (eje temático o ítem del SEP).
    Cruza los documentos del grupo en UNA llamada; usa texto extraído + VISIÓN para
    documentos escaneados/planos (si el archivo físico existe y no es coherencia global).
    Retorna dict: {observaciones: [...], docs_incluidos: [...], sin_documentos: bool}.
    """
    import os as _os

    # Separar documentos con texto de documentos-imagen (escaneados / planos / pruebas de bombeo).
    # Los tipos en TIPOS_SIEMPRE_VISION van a visión aunque tengan texto extraíble (texto E
    # imagen a la vez): la capa de texto trae cotas/rótulos/narrativa, pero el trazado, o una
    # tabla/gráfico incrustado como imagen, solo se ve en la imagen.
    docs_texto  = []
    docs_imagen = []   # (doc, filepath)
    for d in docs_grupo:
        t = d.get("texto_extraido", "").strip()
        es_imagen = (t == "__PDF_ESCANEADO__" or len(t) < MIN_CHARS_TEXTO)
        es_siempre_vision = d.get("tipo_doc") in TIPOS_SIEMPRE_VISION
        fp = _os.path.join(ruta_uploads, d.get("filename", "")) if ruta_uploads else ""
        pdf_disponible = (fp and d.get("filename", "").lower().endswith(".pdf")
                          and _os.path.exists(fp))
        if not es_coherencia and pdf_disponible and (es_imagen or es_siempre_vision):
            docs_imagen.append((d, fp))
            if es_imagen:
                continue
        if t not in ("", "__PDF_ESCANEADO__"):
            docs_texto.append(d)

    # Documentos del grupo que NO entraron ni como texto ni como imagen — caso: escaneado
    # ("__PDF_ESCANEADO__", cero texto extraíble) Y sin archivo físico disponible para visión
    # (se perdió tras un redeploy y no se pudo restaurar desde Postgres, o nunca se guardó ahí).
    # Antes desaparecían del análisis SIN NINGÚN AVISO — ni en el prompt, ni en "archivos
    # usados", ni en Railway — así que un documento crítico (ej. cálculo estructural de un
    # invernadero) podía faltar del todo sin que el revisor se enterara. Ahora se detecta y se
    # avisa por DOS vías: (1) nota informativa determinística (no depende de que la IA lo
    # mencione) y (2) aparece en "archivos usados" marcado como no leído, para que el revisor
    # sepa que tiene que resubirlo. Calculado ANTES del return temprano de abajo para que
    # también avise si TODOS los documentos del grupo quedaron excluidos (antes ahí no había
    # ningún aviso — solo el banner genérico "sin documentos disponibles").
    ids_incluidos = ({d.get("id") for d in docs_texto}
                      | {d.get("id") for d, _ in docs_imagen})
    docs_excluidos = [d for d in docs_grupo if d.get("id") not in ids_incluidos]
    observaciones_excluidos = []
    docs_incluidos_excluidos = []
    for d in docs_excluidos:
        label_doc = d.get("tipo_doc_label") or TIPOS_DOC.get(d.get("tipo_doc"), d.get("tipo_doc", ""))
        nombre_doc = d.get("nombre_original", "")
        print(f"⚠️ Grupo '{nombre}': documento excluido del análisis (sin texto extraíble y "
              f"sin archivo disponible para visión) — {label_doc} ({nombre_doc}), "
              f"id={d.get('id')}")
        observaciones_excluidos.append({
            "texto": (f'El documento "{nombre_doc}" ({label_doc}) no pudo leerse — no tiene '
                      f"texto extraíble (parece escaneado) y su archivo físico no está "
                      f"disponible (probablemente se perdió tras un redeploy). Debe resubirse "
                      f"para poder evaluarlo."),
            "categoria": "administrativa", "severidad": "informativa", "referencia_normativa": "",
        })
        docs_incluidos_excluidos.append({"id": d.get("id"), "nombre": nombre_doc,
                                         "label": label_doc + " (NO SE PUDO LEER)"})

    if not docs_texto and not docs_imagen:
        if observaciones_excluidos:
            return {"observaciones": observaciones_excluidos,
                    "docs_incluidos": docs_incluidos_excluidos, "sin_documentos": False}
        return {"observaciones": [], "docs_incluidos": [], "sin_documentos": True}

    client = _get_client()

    # Bloque de texto de los documentos con texto (presupuesto repartido de forma ADAPTATIVA:
    # un manual/folleto corto recibe solo lo que necesita, y el margen sobrante se le pasa a
    # los documentos que sí lo requieren — ver _repartir_presupuesto).
    tamanos = [len(d.get("texto_extraido", "")) for d in docs_texto]
    presupuestos = _repartir_presupuesto(tamanos, max_chars_total, minimo=3000)
    bloque_docs = ""
    docs_incluidos = []
    for d, budget_doc in zip(docs_texto, presupuestos):
        label = d.get("tipo_doc_label") or TIPOS_DOC.get(d.get("tipo_doc"), d.get("tipo_doc", ""))
        texto = _truncar_inteligente(d.get("texto_extraido", ""), budget_doc)
        bloque_docs += f"\n\n{'─'*55}\nDOCUMENTO: {label}  ({d.get('nombre_original','')})\n{'─'*55}\n{texto}"
        docs_incluidos.append({"id": d.get("id"), "nombre": d.get("nombre_original"),
                               "label": label})

    # Renderizar imágenes de los documentos escaneados/planos (con tope global). Los planos
    # usan render_plano_tiles (vista completa + 4 cuadrantes ampliados por página, 5 imágenes
    # por página); el resto, el renderizado básico de página completa.
    from extractor import render_pdf_as_images, render_plano_tiles
    imagenes_por_doc = []   # (label, nombre_original, [(etiqueta_imagen, b64), ...])
    ids_imagen_lograda = set()
    ids_con_tiles = set()   # docs renderizados con render_plano_tiles (vista + 4 cuadrantes)
    motivo_fallo_imagen = {}   # doc_id -> "tope" | "cuota" | "error: <detalle>"
    # Cuota FIJA por documento (no water-filling): reserva de entrada un cupo parejo para cada
    # documento que necesita visión, para que el primero de la lista no consuma TODO el tope
    # MAX_IMG_EJE y deje a los demás sin nada — antes era estrictamente por orden de llegada.
    n_docs_imagen = len(docs_imagen)
    cuota_por_doc = max(1, MAX_IMG_EJE // n_docs_imagen) if n_docs_imagen else 0
    restante = MAX_IMG_EJE
    for d, fp in docs_imagen:
        doc_id = d.get("id")
        if restante <= 0:
            motivo_fallo_imagen[doc_id] = "tope"
            continue
        cuota_doc = min(cuota_por_doc, restante)
        label = d.get("tipo_doc_label") or TIPOS_DOC.get(d.get("tipo_doc"), d.get("tipo_doc", ""))
        es_plano = d.get("tipo_doc") in TIPOS_PLANO_VISION
        imgs = []
        try:
            if es_plano and cuota_doc >= 5:
                pags = min(2, cuota_doc // 5)
                imgs = await asyncio.to_thread(render_plano_tiles, fp, max_pages=pags)
                if imgs:
                    ids_con_tiles.add(doc_id)
            else:
                # Sin cuota suficiente para el renderizado en alta resolución de planos
                # (render_plano_tiles pide mínimo 5 imágenes por página) — degrada a la
                # página completa básica en vez de dejar el documento sin nada. Con muchos
                # planos compitiendo por el mismo cupo, es mejor verlos todos en resolución
                # normal que perder algunos por completo.
                pags = min(cuota_doc, MAX_PAGINAS_POR_TIPO.get(d.get("tipo_doc"), 4))
                crudas = await asyncio.to_thread(render_pdf_as_images, fp, max_pages=pags)
                imgs = [(f"página {i+1}", b64) for i, b64 in enumerate(crudas)]
        except Exception as e:
            print(f"⚠️ Grupo '{nombre}': error renderizando imagen de "
                  f"'{d.get('nombre_original','')}': {e}")
            motivo_fallo_imagen[doc_id] = f"error: {e}"
        if imgs:
            imagenes_por_doc.append((label, d.get("nombre_original", ""), imgs))
            restante -= len(imgs)
            ids_imagen_lograda.add(doc_id)
            # Si el documento ya entró como texto (plano con capa de texto), no duplicar la
            # entrada — solo marcar que también se analiza como imagen.
            ya = next((di for di in docs_incluidos if di["id"] == doc_id), None)
            if ya:
                ya["label"] += " (texto + imagen)"
            else:
                docs_incluidos.append({"id": doc_id, "nombre": d.get("nombre_original"),
                                       "label": label + " (imagen)"})
        elif doc_id not in motivo_fallo_imagen:
            motivo_fallo_imagen[doc_id] = "error: el render no devolvió imágenes"

    # Documentos que estaban en cola para VISIÓN (sin texto, así que dependían por completo de
    # la imagen) pero cuyo render falló, quedaron sin cuota o quedaron fuera por el tope
    # MAX_IMG_EJE — mismo problema que docs_excluidos de más arriba: sin este aviso,
    # desaparecían del análisis sin dejar rastro pese a tener el archivo físico disponible
    # (ej. un documento recién resubido, cuyo archivo SÍ existe en disco pero no se pudo
    # renderizar como imagen). Se les da el mismo tratamiento: nota determinística + marca en
    # "archivos usados", salvo que el documento ya tenga cobertura por texto (plano con capa de
    # texto que sí se incluyó, solo falló el canal de imagen — cobertura parcial, no total).
    for d, fp in docs_imagen:
        doc_id = d.get("id")
        if doc_id in ids_imagen_lograda:
            continue
        ya_tiene_texto = any(di["id"] == doc_id for di in docs_incluidos)
        label_doc = d.get("tipo_doc_label") or TIPOS_DOC.get(d.get("tipo_doc"), d.get("tipo_doc", ""))
        nombre_doc = d.get("nombre_original", "")
        motivo = motivo_fallo_imagen.get(doc_id, "error: motivo no determinado")
        print(f"⚠️ Grupo '{nombre}': documento en cola de visión SIN renderizar — {label_doc} "
              f"({nombre_doc}), id={doc_id}, motivo={motivo}, ya_tiene_texto={ya_tiene_texto}")
        if ya_tiene_texto:
            continue
        if motivo == "tope":
            razon = ("se alcanzó el máximo de imágenes permitidas en una sola revisión "
                     "(este grupo tiene varios documentos que requieren visión y el cupo ya "
                     "se agotó con los anteriores)")
        elif motivo == "cuota":
            razon = ("el cupo de imágenes se reparte entre todos los documentos de este grupo "
                     "que necesitan visión, y a este no le alcanzó espacio suficiente")
        elif motivo.startswith("error:"):
            razon = f"hubo un error al procesar el PDF ({motivo[7:]})"
        else:
            razon = "no se pudo determinar la causa exacta"
        observaciones_excluidos.append({
            "texto": (f'El documento "{nombre_doc}" ({label_doc}) no pudo incluirse en el '
                      f"análisis visual: {razon}. Debe revisarse manualmente o resubirse si "
                      f"el problema persiste."),
            "categoria": "administrativa", "severidad": "informativa", "referencia_normativa": "",
        })
        docs_incluidos_excluidos.append({"id": doc_id, "nombre": nombre_doc,
                                         "label": label_doc + " (NO SE PUDO RENDERIZAR)"})

    if not bloque_docs and not imagenes_por_doc:
        if observaciones_excluidos:
            return {"observaciones": observaciones_excluidos,
                    "docs_incluidos": docs_incluidos_excluidos, "sin_documentos": False}
        return {"observaciones": [], "docs_incluidos": [], "sin_documentos": True}

    bloque_bases    = _construir_bloque_bases(bases_texto, concurso_id)
    bloque_resumen  = _construir_bloque_resumen(resumen)
    # Aprendizaje: si hay criterios ya destilados de este eje/ítem, se usan (más compactos y
    # generalizables). Si no, se cae a los ejemplos crudos de feedback.
    if criterios_aprendidos and criterios_aprendidos.strip():
        bloque_feedback = (f"\n{'═'*60}\nCRITERIOS APRENDIDOS EN ESTE CONCURSO "
                           f"(destilados de las decisiones del revisor)\n{'═'*60}\n"
                           f"{criterios_aprendidos.strip()}\n")
        # Más las decisiones tomadas DESPUÉS de destilarlos (main.py ya manda solo esas).
        bloque_feedback += _construir_bloque_feedback(
            [f for f in (feedback_concurso or []) if f.get("tipo_doc") == feedback_key], feedback_key)
    else:
        bloque_feedback = _construir_bloque_feedback(feedback_concurso or [], feedback_key)

    # Aprendizaje por consultor (patrones recurrentes de quien presenta el proyecto)
    bloque_consultor = _construir_bloque_consultor(consultor)

    # Los criterios del revisor (Aprendizaje) NO van acá: se agregan al final de todo el mensaje,
    # después de documentos e imágenes (ver `_bloque_criterios_revisor`).

    # Normativa común de la biblioteca: dentro del bloque de las bases (mismo para todo el proyecto).
    bloque_bases = normativa_comun + bloque_bases
    system_con_cache = [{"type": "text", "text": SYSTEM_PROMPT,
                         "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
    if bloque_bases.strip():
        system_con_cache.append({"type": "text", "text": bloque_bases,
                                 "cache_control": {"type": "ephemeral", "ttl": "1h"}})
        bloque_bases = ""
    # bloque_feedback (criterios aprendidos / feedback crudo) es por
    # CONCURSO+ÍTEM, no por proyecto — a diferencia del Resumen o el perfil del
    # consultor, que sí cambian en cada llamada. Se reutilizan sin cambios mientras el revisor
    # analiza el mismo ítem en distintos proyectos del mismo concurso, así que se mandan también
    # dentro del bloque cacheado (mismo patrón que bloque_bases) en vez de ir sueltos en el
    # prompt de cada llamada — reduce el costo de input en la mayoría de las revisiones de un
    # concurso, sin cambiar en nada qué lee la IA ni cómo lo pondera (el contenido es idéntico,
    # solo cambia en qué parte del mensaje va). Un tercer breakpoint, dentro del máximo de 4 que
    # permite la API.
    if bloque_feedback.strip():
        system_con_cache.append({"type": "text", "text": bloque_feedback,
                                 "cache_control": {"type": "ephemeral", "ttl": "1h"}})
        bloque_feedback = ""
    # Biblioteca normativa del ítem: último bloque, sin cache_control (ver BIBLIOTECA_POR_ITEM).
    if normativa_item:
        system_con_cache.append({"type": "text", "text": normativa_item})

    revision_nombre = "técnica" if tipo_revision == "tecnica" else "legal"

    # Manifiesto de TODOS los documentos presentes en el expediente (no solo los del grupo).
    # Permite a la IA detectar si falta un documento obligatorio exigido por las bases.
    labels_presentes = sorted({
        (d.get("tipo_doc_label") or TIPOS_DOC.get(d.get("tipo_doc"), d.get("tipo_doc", "")))
        for d in documentos if d.get("tipo_doc")
    })
    manifiesto = "\n".join(f"• {l}" for l in labels_presentes if l) or "(sin documentos)"

    nota_imagenes = ""
    if imagenes_por_doc:
        nombres_img = ", ".join(f"{lbl} ({nom})" for lbl, nom, _ in imagenes_por_doc)
        nota_imagenes = (f"\n\nADEMÁS, al final se adjuntan como IMÁGENES estos documentos "
                         f"(planos, mapas de delimitación de áreas, pruebas de bombeo o "
                         f"escaneados) — analízalos visualmente: {nombres_img}."
                         f"\nLee SOLO lo efectivamente anotado/rotulado en la imagen: diámetros, "
                         f"longitudes, SUPERFICIES/hectáreas rotuladas, números de la simbología "
                         f"y las cotas anotadas, valores de TABLAS, y la forma de CURVAS o "
                         f"gráficos (ej. descenso/recuperación de una prueba de bombeo) — nunca "
                         f"midas a escala ni estimes a ojo.")
        if ids_con_tiles:
            nota_imagenes += ("\nOJO con los PLANOS/MAPAS: cada página viene como una vista "
                              "completa MÁS 4 cuadrantes AMPLIADOS de esa MISMA página (para "
                              "leer cotas, diámetros y textos chicos) — los cuadrantes NO son "
                              "páginas ni láminas distintas, no dupliques conteos ni "
                              "superficies.")

    # Coherencia Global revisa el expediente COMPLETO, así que sin este bloque tiende a
    # re-encontrar y repetir hallazgos puntuales que ya quedaron registrados al revisar cada
    # ítem por separado (ej. superficie inconsistente ya observada en Memoria de superficies).
    # Se le pasa lo YA observado en los demás ítems para que no lo repita y se concentre en lo
    # que solo se ve mirando el conjunto: la lógica global del proyecto, su viabilidad como
    # sistema, contradicciones entre documentos que ningún ítem individual detecta solo.
    # El mismo bloque sirve para DOS casos, con cierre distinto: Coherencia Global (que debe
    # limitarse a lo transversal) y cualquier OTRO ítem (que no debe repetir un hallazgo ya
    # registrado en un ítem anterior — caso real reportado: el espesor no declarado de un material
    # se observaba en Especificaciones Técnicas y otra vez en Presupuesto, donde además no
    # corresponde). La regla general y el criterio de "en qué ítem va cada observación" están en
    # SYSTEM_PROMPT, que va CACHEADO; acá solo viaja la lista, que cambia en cada ítem y por eso
    # no se puede cachear (ver la nota de costo en CLAUDE.md).
    bloque_obs_previas = ""
    if observaciones_previas:
        tope_texto, tope_lista = (400, 200) if es_coherencia else (250, 150)
        # Solo el último párrafo (propuesta) — con el formato de dos párrafos, el texto completo
        # empieza con el análisis extenso, que no aporta acá y desperdicia el tope de caracteres.
        lineas = [f"• [{o.get('item_nombre', '')}] {_propuesta_de_texto(o.get('texto', ''))[:tope_texto]}"
                  for o in observaciones_previas[:tope_lista]]
        if es_coherencia:
            cierre = (
                "\n\nTu tarea acá es EXCLUSIVAMENTE detectar lo que SOLO se ve mirando el "
                "expediente COMPLETO: si la idea del proyecto, su forma de operar y su lógica de "
                "diseño y construcción son coherentes y viables en conjunto. NO vuelvas a señalar "
                "algo de la lista de arriba aunque lo veas de nuevo en los documentos, aunque lo "
                "redactes distinto. Si no encuentras una incoherencia genuinamente NUEVA (no "
                "cubierta arriba), no fuerces una observación — la ausencia de hallazgos nuevos "
                "es un resultado válido.")
        else:
            cierre = (
                "\n\nNO vuelvas a señalar nada de esa lista, aunque lo veas otra vez en los "
                "documentos de este ítem y aunque lo redactes distinto: ya está registrado y el "
                "consultor lo va a corregir desde el ítem donde quedó. Sí puedes observar un "
                "problema DISTINTO sobre el mismo elemento, si le corresponde a este ítem según "
                "su checklist. No fuerces observaciones para llenar: quedarte con pocas (o "
                "ninguna) porque lo demás ya está cubierto es un resultado correcto.")
        bloque_obs_previas = (
            f"\n\n{'═'*60}\nOBSERVACIONES YA REGISTRADAS EN OTROS ÍTEMS DE ESTE MISMO EXPEDIENTE "
            f"(NO LAS REPITAS — cada una ya se gestiona en su propio ítem)\n{'═'*60}\n"
            + "\n".join(lineas) + cierre)

    prompt = f"""{bloque_bases}{bloque_resumen}{bloque_feedback}{bloque_consultor}{contexto_extra}Realiza una REVISIÓN POR {modo} del expediente CNR.

GRUPO A REVISAR: {nombre}
Tipo de revisión: Revisión {revision_nombre}

{checklist}{bloque_obs_previas}{bloque_verificacion}

⚠️ NOTACIÓN CHILENA: coma (,) = decimal · punto (.) = miles. Ej: "1.234,56" = 1234.56
Interpreta TODOS los números con esta convención.

INSTRUCCIÓN CLAVE: Detecta problemas considerando la RELACIÓN entre los documentos, no cada
uno por separado. Presta atención a incoherencias entre documentos. Aplica el criterio de las
tres preguntas (¿funciona?, ¿precios razonables?, ¿diseño con lógica?) y la regla de oro
(ante la duda, no observar; máx ~10-15 observaciones).{nota_imagenes}

DOCUMENTOS PRESENTES EN EL EXPEDIENTE COMPLETO (para verificar faltantes obligatorios):
{manifiesto}

ANTECEDENTES OBLIGATORIOS: Las bases del concurso definen qué antecedentes son IMPRESCINDIBLES
para postular. Antes de observar, ten claro cuáles exige. Si un documento obligatorio de este
grupo NO aparece en el listado de arriba (no fue ingresado al expediente), genera una
observación mayor y termínala con la frase exacta: "Se sugiere declarar no admitido."

DOCUMENTOS DEL GRUPO (texto):
{bloque_docs if bloque_docs else '(Los documentos de este grupo se adjuntan como imágenes más abajo.)'}"""

    # Construir contenido: texto + imágenes de los documentos escaneados/planos
    content_blocks = [{"type": "text", "text": prompt}]
    for label, nombre_img, imgs in imagenes_por_doc:
        content_blocks.append({"type": "text",
                               "text": f"\n═══ IMÁGENES: {label} ({nombre_img}) ═══"})
        for etiqueta, b64 in imgs:
            content_blocks.append({"type": "text", "text": f"[{etiqueta}]"})
            content_blocks.append({"type": "image",
                                   "source": {"type": "base64", "media_type": "image/jpeg",
                                              "data": b64}})

    # Criterios del revisor: LO ÚLTIMO que lee la IA. Antes iban en el system, seguidos de ~140K
    # caracteres de normativa y ~100K de guía, cálculos y documentos: quedaban a mitad de camino y
    # los contradecían órdenes posteriores (dic-2026, caso "aspersión de cobertura total").
    # Los descartes del mismo ítem van justo antes, por la misma razón (ene-2027).
    cierre = _bloque_descartes(feedback_concurso or [], feedback_key)
    if criterios_enfasis and criterios_enfasis.strip():
        cierre += _bloque_criterios_revisor(criterios_enfasis)
    if cierre:
        content_blocks.append({"type": "text", "text": cierre
                               + "\nAhora realiza la revisión y responde SOLO el JSON pedido."})

    # Sonnet 5 solo si el ítem incluye imágenes (planos o documentos escaneados) — mayor
    # resolución (2576px). Ítems de texto puro usan Sonnet 4.6. Ojo (auditoría dic-2026): por
    # token Sonnet 5 es MÁS BARATO que Sonnet 4.6 (USD 2/10 vs 3/15); lo que encarece al primero
    # es el razonamiento adaptativo (más tokens de salida) y las imágenes. Cada modelo tiene su
    # propia caché, así que el prefijo SYSTEM_PROMPT+bases se escribe una vez por modelo.
    hay_imagenes = any(b.get("type") == "image" for b in content_blocks)
    modelo_analisis = MODELO_SONNET if hay_imagenes else MODELO_SONNET_TEXTO
    extra_modelo = _kw_sonnet(modelo_analisis, effort)
    if _modelo_analisis.get():
        modelo_analisis, effort = _modelo_analisis.get()
        extra_modelo = {"output_config": {"effort": effort}} if effort else {}
    if (extra_modelo.get("output_config") or {}).get("effort") == "high" or _modelo_analisis.get():
        max_tokens_total += MARGEN_TOKENS_ALTO

    def _stream_final(max_tokens):
        # Streaming (no create()) para peticiones con mucho input y max_tokens alto — el ítem
        # Presupuesto reparte hasta 120.000 caracteres y pide hasta 20.000 tokens de salida: una
        # llamada create() sin streaming choca contra el timeout HTTP del SDK y la app queda
        # "colgada" varios minutos sin respuesta. get_final_message() devuelve el Message completo
        # (mismo objeto que create()), así que .stop_reason y _texto_respuesta() siguen igual.
        with client.messages.stream(
            model=modelo_analisis,
            max_tokens=max_tokens,
            system=system_con_cache,
            messages=[{"role": "user", "content": content_blocks}],
            **extra_modelo,
        ) as stream:
            return stream.get_final_message()

    async def _llamar(max_tokens):
        return await asyncio.to_thread(_stream_final, max_tokens)

    response = await _llamar(max_tokens_total)
    content = _texto_respuesta(response)

    # Sonnet 5 con razonamiento adaptativo puede agotar el cupo antes de escribir el JSON
    # (sobre todo en grupos con imágenes). Reintenta una vez con más cupo antes de rendirse.
    if not content.strip() and response.stop_reason == "max_tokens":
        print(f"⚠️ Grupo '{nombre}': respuesta vacía por max_tokens ({max_tokens_total}) — "
              f"reintentando con más cupo…")
        response = await _llamar(max_tokens_total + 8000)
        content = _texto_respuesta(response)

    _log_uso(f"3 · Revisión ítem '{nombre}'", response, modelo_analisis)

    observaciones, error_json = _parsear_observaciones(content)

    if not observaciones and not observaciones_excluidos:
        print(f"⚠️ Grupo '{nombre}': 0 observaciones — stop_reason={response.stop_reason}, "
              f"content_len={len(content)}, error_json={error_json!r}, "
              f"preview={content[:200]!r}, final={content[-300:]!r}")

    # Se agregan al final las notas deterministas de documentos que no se pudieron leer (ver
    # más arriba) — así el revisor las ve igual que cualquier otra observación del ítem.
    return {"observaciones": observaciones + observaciones_excluidos,
            "docs_incluidos": docs_incluidos + docs_incluidos_excluidos,
            "sin_documentos": False}


def _parsear_observaciones(content: str):
    """Lee la lista "observaciones" del JSON de un análisis de ítem. Devuelve (lista, error).

    dic-2026: Sonnet 5.5 en Planos devolvió 4.276 caracteres de JSON con observaciones y la app
    mostró 0 — el parseo estricto falló y el respaldo (cerrar llaves) tampoco servía. Ahora se
    prueba, en orden: estricto; `strict=False` (saltos de línea literales dentro de un texto);
    `raw_decode` desde la primera llave (texto después del JSON); y por último el rescate de JSON
    cortado (`_extraer_json_tolerante`, que retrocede al último objeto completo)."""
    start = content.find("{")
    if start < 0:
        return [], "sin JSON"
    end = content.rfind("}") + 1
    error = ""
    intentos = [
        lambda: json.loads(content[start:end]),
        lambda: json.loads(content[start:end], strict=False),
        lambda: json.JSONDecoder(strict=False).raw_decode(content[start:])[0],
        lambda: _extraer_json_tolerante(content[start:].replace("\r", " ")),
    ]
    for intento in intentos:
        try:
            data = intento()
        except Exception as e:
            error = error or f"{type(e).__name__}: {e}"
            continue
        obs = data.get("observaciones") if isinstance(data, dict) else None
        if isinstance(obs, list) and obs:
            return [o for o in obs if isinstance(o, dict)], error
        if isinstance(obs, list):
            return [], error
    return [], error


# ─── Invalidación cruzada: auto-descartar observaciones que otro ítem resuelve ────────────────
# Equivalente al que existía en el método viejo de análisis documento-por-documento (eliminado
# jul-2026 junto con ese método), portado a la unidad de trabajo actual (ítem, no documento).

# Aspersión de cobertura total (dic-2026): se agrega al checklist solo si el proyecto la usa.
ITEMS_COBERTURA_TOTAL = {"diseno_hidraulico", "especificaciones_tecnicas", "cubicaciones", "presupuesto",
                         "planos_tecnificacion", "coherencia", "mod_diseno", "mod_especificaciones",
                         "mod_cubicaciones", "mod_presupuesto", "mod_planos", "mod_coherencia"}
REGLA_COBERTURA_TOTAL = """

ASPERSIÓN DE COBERTURA TOTAL — este proyecto la declara (si convive con otro sistema, rige solo para
la parte de aspersión):
· Los aspersores y laterales NO se mueven: no hay posturas, cambios de postura ni tiempo de traslado.
  No los exijas, no los calcules y no observes su ausencia. Puede regar por etapas o sectores.
· TODOS los emisores deben estar instalados: el total debe cubrir la superficie completa y coincidir
  entre diseño, planos, cubicación y presupuesto. No basta con los de un solo sector.
· El caudal de operación es el del sector que está regando, no el de todos los aspersores a la vez.
· Tiempo total = N° de sectores × tiempo por sector, dentro de las horas disponibles y de la
  frecuencia de riego."""


def _es_cobertura_total(documentos: list, datos_agro: dict = None) -> bool:
    """True si el Chequeo lo dice o, sin tipo definido ahí, si un documento lo describe."""
    tipos = {s.get("tipo_aspersion") for s in ((datos_agro or {}).get("sistemas") or [])
             if s.get("sistema_riego") == "Aspersión" and s.get("tipo_aspersion")}
    if tipos:
        return "cobertura_total" in tipos
    patron = re.compile(r"aspers.{0,200}?cobertura\s+total|cobertura\s+total.{0,200}?aspers", re.I | re.S)
    return any(patron.search(d.get("texto_extraido") or "") for d in documentos)


def _con_tipo_aspersion(datos_agro: dict, documentos: list) -> dict:
    """Si el Chequeo no marca tipo de aspersión y los documentos declaran cobertura total, devuelve
    una COPIA con ese tipo, para que el cálculo sea por sectores y no por posturas (29-dic-2026).
    Un tipo elegido por el revisor manda siempre; lo guardado en el proyecto no se toca."""
    sistemas = (datos_agro or {}).get("sistemas") or []
    if any(s.get("tipo_aspersion") for s in sistemas) or not _es_cobertura_total(documentos, datos_agro):
        return datos_agro
    return {**datos_agro, "sistemas": [
        {**s, "tipo_aspersion": "cobertura_total"} if s.get("sistema_riego") == "Aspersión" else s
        for s in sistemas]}


def _bloque_criterios_revisor(criterios: str) -> str:
    """Criterios que el revisor escribió en Aprendizaje, con su orden de prioridad explícito. Se usa
    igual en el análisis, el chat y la evaluación de respuestas."""
    if not (criterios or "").strip():
        return ""
    return (f"\n\n{'═'*60}\nCRITERIOS DEL REVISOR — MANDAN SOBRE TODO LO ANTERIOR\n{'═'*60}\n"
            f"{criterios.strip()}\n{'─'*60}\n"
            f"Son instrucciones permanentes del revisor a cargo. Si un criterio choca con la guía, el "
            f"checklist, un cálculo de la app (aunque diga \"genera una observación\") o tu propio "
            f"juicio, PREVALECE EL CRITERIO: no generes la observación que lo contradice. Un criterio "
            f"que describe un caso (ej. un tipo de sistema) rige solo si el proyecto está en ese caso. "
            f"No menciones estos criterios en el texto de las observaciones.\n")


async def filtrar_por_criterios(nombre: str, criterios: str, observaciones: list) -> None:
    """Control posterior al análisis (dic-2026): compara cada observación recién generada con los
    criterios del revisor y marca las que los CONTRADICEN con `criterio_aplicado` (el llamador las
    guarda descartadas, recuperables). Muta `observaciones`; si falla, no marca nada."""
    if not (criterios or "").strip() or not observaciones:
        return
    lista = "\n\n".join(f"[{i}] {o.get('texto', '')}" for i, o in enumerate(observaciones))
    prompt = f"""Un revisor de proyectos de riego CNR dejó estos CRITERIOS permanentes:

{criterios.strip()}

Se generaron estas OBSERVACIONES al revisar el ítem "{nombre}":

{lista}

TAREA: indica qué observaciones CONTRADICEN un criterio, es decir, exigen, objetan o dan por
supuesto algo que el criterio dice que no corresponde.
REGLAS:
1. Tratar el mismo tema NO es contradecir. Si la observación es compatible con el criterio, o el
   criterio justamente pide verificar eso, NO la marques.
2. Si el criterio rige solo para cierto caso (tipo de sistema, de fuente, de obra) y la observación
   no permite saber que el proyecto está en ese caso, NO la marques.
3. Si solo una parte secundaria contradice y el resto sigue siendo válido, NO la marques.
4. Ante la duda, NO la marques: el revisor la descarta a mano.

Responde SOLO este JSON (lista vacía si ninguna contradice, que es lo habitual):
{{"contradicen": [{{"n": 0, "criterio": "el criterio aplicado, copiado o resumido en máx. 25 palabras"}}]}}"""

    def _llamar():
        with _get_client().messages.stream(
            model=MODELO_SONNET_TEXTO, **_kw_sonnet(MODELO_SONNET_TEXTO), max_tokens=8000,
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            return stream.get_final_message()

    try:
        response = await asyncio.to_thread(_llamar)
        _log_uso(f"3 · Control de criterios · '{nombre}'", response, MODELO_SONNET_TEXTO)
        for c in _extraer_json_simple(_texto_respuesta(response)).get("contradicen") or []:
            n = c.get("n")
            if isinstance(n, int) and 0 <= n < len(observaciones):
                observaciones[n]["criterio_aplicado"] = str(c.get("criterio") or "").strip() \
                    or "Criterio del revisor"
    except Exception as e:
        print(f"⚠️ filtrar_por_criterios ('{nombre}') falló, se omite: {e}")


async def revisar_invalidacion_cruzada(item_nombre_nuevo: str, texto_resumen_nuevo: str,
                                       observaciones_pendientes_otras: list) -> list:
    """Tras revisar un ítem, determina si su contenido resuelve observaciones PENDIENTES de
    OTROS ítems ya revisados (ej.: "Especificaciones técnicas" aclara un dato que "Diseño
    hidráulico" había marcado como ambiguo). Retorna una lista de dicts a auto-descartar:
    [{"id": "...", "justificacion": "..."}].

    NO usa Haiku: bug real reportado por el usuario (jul-2026) — con Haiku, este juicio ("¿el
    contenido de un ítem resuelve una observación de otro?") se comportaba mal en producción,
    descartando en bloque TODAS las observaciones pendientes de "Diseño y cálculos hidráulicos"
    (sobre una inconsistencia de superficies) al revisar "Presupuesto de obras" — un documento
    que solo lista materiales y precios, sin ningún dato de superficie que pudiera rebatir esa
    observación. Es un juicio más cercano al razonamiento técnico que a la extracción de datos, y
    por la regla de costo del proyecto (Haiku solo para "leer texto y devolver JSON
    estructurado") corresponde un modelo de la familia Sonnet aunque cueste más: un falso
    positivo acá esconde un hallazgo real sin que el revisor lo note. El modelo concreto es
    `MODELO_SONNET_TEXTO`, definido arriba en este archivo — no se nombra acá para que el
    docstring no quede desmentido la próxima vez que se cambie esa constante.

    Corre con un resumen corto del ítem (no el presupuesto completo de caracteres del análisis
    principal), en paralelo a `_analizar_grupo` — no agrega latencia.

    Deliberadamente CONSERVADORA, reforzada tras el bug: ante la duda, no invalida. Exige una
    CITA textual del contenido revisado como evidencia (no solo una etiqueta "resuelto") y un
    ejemplo negativo explícito calcado del caso real que falló, para anclar el criterio. Un falso
    positivo esconde un hallazgo real; un falso negativo solo deja una observación ya resuelta
    visible de más, que el revisor descarta a mano igual que siempre — el costo de equivocarse
    no es simétrico. Además, cualquier auto-descarte que igual se produzca queda con la
    justificación de la IA visible en el texto de la observación (ver `main.revisar_item`), para
    que el revisor detecte de un vistazo si el criterio fue razonable o no.

    **Segundo bug real (jul-2026) — confundía "el dato correcto existe en otro lado" con "el
    error fue corregido":** una observación de "Identificación del área de riego" (la SUMA de
    superficies de ESE documento no coincidía con lo declarado) se descartó porque el plano de
    tecnificación tenía las superficies correctas — pero eso NO corrige el error de suma del
    documento observado, que sigue mal y el consultor debe arreglarlo igual. Se agregó la regla 4
    (distingue "falta un dato/es ambiguo", que SÍ puede resolverse con otro documento, de "un
    documento tiene un error interno", que NO se resuelve porque el dato correcto exista en otra
    parte) con este caso real como ejemplo negativo, mismo patrón que el bug anterior."""
    if not observaciones_pendientes_otras or not texto_resumen_nuevo.strip():
        return []

    client = _get_client()
    lista_obs = "\n".join(
        f'- ID: {o.get("id","")} | Ítem: {o.get("item_nombre","")} | '
        f'Observación: {_propuesta_de_texto(o.get("texto",""))[:250]}'
        for o in observaciones_pendientes_otras[:150]
    )

    prompt = f"""Se acaba de revisar el ítem "{item_nombre_nuevo}" de un expediente CNR (Ley 18.450).

CONTENIDO REVISADO EN ESTE ÍTEM (extracto):
{texto_resumen_nuevo}

OBSERVACIONES PENDIENTES DE OTROS ÍTEMS (generadas antes, sobre otros documentos del mismo
expediente):
{lista_obs}

TAREA: Determina cuáles de esas observaciones pendientes quedan RESUELTAS por el CONTENIDO
REVISADO de arriba — es decir, el dato que faltaba o la ambigüedad que señalaban aparece
aclarado, corregido o contradicho de forma EXPLÍCITA en ese contenido.

REGLAS ESTRICTAS — la mayoría de las revisiones NO resuelven ninguna observación de otro ítem
(son documentos distintos, con propósitos distintos); ante la duda, NO la marques:
1. Debes poder citar, casi textualmente, la frase o el dato exacto del CONTENIDO REVISADO que
   resuelve la observación. Si no puedes citar algo concreto y específico, NO la marques.
2. Que ambos ítems toquen el mismo TEMA general no basta — necesitas el dato o aclaración
   ESPECÍFICA que la observación pendiente cuestiona, no una relación temática superficial.
   Ejemplo de error a EVITAR (caso real que NO debe repetirse): una observación pendiente de
   "Diseño y cálculos hidráulicos" sobre un error en la SUMA de superficies de riego NO queda
   resuelta al revisar "Presupuesto detallado de obras" — un listado de partidas, materiales y
   precios no contiene superficies ni corrige ese cálculo, aunque ambos documentos sean del
   mismo proyecto. No la habrías marcado si te hubieras exigido la cita textual de la regla 1.
3. Si la observación pendiente es sobre un dato NUMÉRICO concreto (superficie, caudal, diámetro,
   monto, cantidad, etc.), el contenido revisado debe mencionar ESE MISMO dato, corregido o
   aclarado, por su nombre o su valor — no basta con que trate el mismo tema en general.
4. DISTINGUE entre "falta un dato / es ambiguo" (SÍ se puede resolver si otro documento lo aporta
   con claridad) y "un documento tiene un ERROR o INCONSISTENCIA interna" (NO se resuelve porque
   OTRO documento tenga el dato correcto). Si la observación dice que un documento específico
   calculó, sumó o declaró algo MAL, ese error sigue existiendo en ESE documento sin importar lo
   que digan otros — el consultor debe corregirlo ahí, no basta con que el dato correcto exista
   en otra parte del expediente. Ejemplo de error a EVITAR (caso real que NO debe repetirse): una
   observación pendiente de "Identificación del área de riego" señala que la SUMA de superficies
   de ese documento no coincide con lo declarado — NO queda resuelta porque el plano de
   tecnificación tenga las superficies correctas; el documento observado sigue con la suma mal
   hecha y debe corregirse igual, aunque el dato correcto exista en otro lado (de hecho, esa
   discrepancia ENTRE documentos podría ser una observación nueva de Coherencia Global, no un
   motivo para descartar la original).

Responde SOLO en JSON, sin texto adicional:
{{"resueltas": [
  {{"id": "id_obs_1", "cita": "fragmento casi textual del contenido revisado que la resuelve",
    "justificacion": "por qué esa cita resuelve la observación, en 1 frase breve"}}
]}}

Si ninguna se resuelve (el caso más común, y el correcto ante cualquier duda), responde:
{{"resueltas": []}}"""

    def _llamar(max_tokens):
        # Streaming — con hasta 150 observaciones pendientes citadas en el prompt, el cupo puede
        # agotarse antes de terminar el JSON; una llamada sin streaming arriesga el timeout del SDK.
        with client.messages.stream(
            model=MODELO_SONNET_TEXTO, **_kw_sonnet(MODELO_SONNET_TEXTO), max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            return stream.get_final_message()

    try:
        response = await asyncio.to_thread(_llamar, 6000)
        content = _texto_respuesta(response)
        if not content.strip() and response.stop_reason == "max_tokens":
            print(f"⚠️ revisar_invalidacion_cruzada ('{item_nombre_nuevo}'): respuesta vacía por "
                  f"max_tokens — reintentando con más cupo…")
            response = await asyncio.to_thread(_llamar, 14000)
            content = _texto_respuesta(response)
        _log_uso(f"4 · Invalidación cruzada tras '{item_nombre_nuevo}'", response, MODELO_SONNET_TEXTO)
        data = _extraer_json_simple(content)
        resueltas = data.get("resueltas", [])
        if not isinstance(resueltas, list):
            return []
        out = []
        for r in resueltas:
            if isinstance(r, dict) and r.get("id"):
                just = (r.get("justificacion") or r.get("cita") or "").strip()
                out.append({"id": str(r["id"]), "justificacion": just})
        return out
    except Exception as e:
        print(f"⚠️ revisar_invalidacion_cruzada falló, se omite: {e}")
        return []


async def analizar_item(item_key: str, documentos: list, bases_texto: str = "",
                        concurso_id: str = "", feedback_concurso: list = None,
                        criterios_aprendidos: str = "", criterios_enfasis: str = "",
                        consultor: dict = None, resumen: dict = None,
                        datos_verificacion_hidraulica: dict = None,
                        datos_verificacion_agronomica: dict = None,
                        n_sistemas: int = 1,
                        datos_verificacion_fv: dict = None,
                        tabla_precios: list = None,
                        observaciones_previas: list = None,
                        observaciones_pendientes_otros: list = None,
                        tipo_revision: str = "tecnica", ruta_uploads: str = None,
                        programa: str = "",
                        necesita_presupuesto_general: bool = False,
                        item_override: dict = None, contexto_extra: str = "",
                        chequeo_agro: dict = None) -> dict:
    """Analiza un ÍTEM DEL SEP (revisa el/los documento(s) de ese ítem). Envoltorio de _analizar_grupo.

    `chequeo_agro`: Chequeo Agronómico guardado, en TODO ítem — solo para saber el tipo de aspersión
    que el revisor dejó confirmado (ver `_es_cobertura_total`).

    `contexto_extra`: bloque de texto libre (ya formateado, con sus propios separadores si hace
    falta) que se inyecta en el prompt del análisis, antes de "Realiza una REVISIÓN POR...". Pensado
    para pasarle al ítem datos ya calculados fuera de la IA (ej. el resultado de la calculadora de
    Variables de Concurso en Modificaciones) que la IA debe usar como referencia de comparación.

    `item_override`: dict {"nombre", "tipo_docs", "checklist"} para analizar un ítem que NO está
    en ITEMS_SEP (ej. categorías de Modificaciones de Proyecto) — se usa tal cual en vez de buscar
    `item_key` en ITEMS_SEP. Ningún camino especial (coherencia/diseno_hidraulico/
    diseno_fotovoltaico/presupuesto) se activa salvo que `item_key` coincida exactamente con esos
    nombres, así que las claves de Modificaciones usan otro namespace a propósito.

    `necesita_presupuesto_general`: solo aplica a item_key == "presupuesto" — True cuando el
    proyecto todavía no tiene guardada la versión inicial del cuadro resumen del presupuesto
    (ver `extraer_presupuesto_general`). Dispara UNA extracción Haiku adicional y la devuelve en
    `resultado["presupuesto_general"]`; el llamador (`main.py`) la guarda como versión 0. No
    depende de `tabla_precios` — es independiente de la verificación de precios detallada.

    `resumen`: lo que el revisor ya completó en la página Resumen del proyecto
    (`proyecto["resumen"]`) — se inyecta como contexto YA VALIDADO en TODO ítem (ver
    `_construir_bloque_resumen`), para que la IA no genere una observación asumiendo que falta
    un dato que el revisor ya declaró (ej. derechos de agua no inscritos, servidumbres, etc.).

    `datos_verificacion_*`: si se entregan (datos que el revisor ya revisó/corrigió a mano en la
    página "Chequeo de Cálculos"), se usan directamente en vez de volver a extraerlos con
    Haiku — evita depender de una extracción automática que puede fallar en algunos casos.

    `tabla_precios`: tabla de precios referenciales PROMEDIO subida por el revisor en
    /admin/precios ([{categoria, item, unidad, precio}, ...]) — no es data oficial de la CNR,
    es una referencia aproximada. Si es None/vacía (nunca se ha subido nada), la verificación
    de precios del ítem Presupuesto simplemente no corre.

    `observaciones_previas`: las observaciones ya generadas en los OTROS ítems del mismo proyecto
    ([{item_nombre, texto}, ...]), para que este ítem NO repita un hallazgo que ya quedó
    registrado en otro (caso real: el espesor no declarado de un material observado en
    Especificaciones Técnicas y otra vez en Presupuesto, donde además no corresponde). En
    "coherencia" cumple además su rol original: que el cierre transversal se concentre en lo que
    solo se ve mirando el expediente completo. Ver `_analizar_grupo` para los dos cierres.

    `observaciones_pendientes_otros`: observaciones PENDIENTES de OTROS ítems ya revisados
    ([{id, item_nombre, texto}, ...]) — si el contenido de ESTE ítem las resuelve, se devuelven
    como [{id, justificacion}, ...] en el resultado (`invalidadas`) para que el llamador las
    auto-descarte con la justificación visible (ver `revisar_invalidacion_cruzada`). Corre en
    paralelo al análisis principal, sin agregar latencia."""
    item = item_override if item_override is not None else ITEMS_SEP.get(item_key)
    if not item:
        return {"observaciones": [], "docs_incluidos": [], "sin_documentos": True}
    if item_override is None and item_key in ("presupuesto", "presupuesto_electrico"):
        contexto_extra = (_bloque_antecedentes_iva(documentos, resumen)
                          + _bloque_antecedentes_cotizaciones(documentos) + (contexto_extra or ""))
    if item_key == "coherencia":
        # Usa TODOS los documentos con texto, sin filtrar por tipo (salvo
        # TIPOS_EXCLUIDOS_COHERENCIA — administrativos/financieros, sin señal de coherencia
        # cruzada, ya revisados a fondo en su propio ítem), y sin visión (cierre transversal, no
        # analiza planos/escaneados por costo).
        docs_grupo = [d for d in documentos
                      if d.get("texto_extraido", "").strip() not in ("", "__PDF_ESCANEADO__")
                      and d.get("tipo_doc") not in TIPOS_EXCLUIDOS_COHERENCIA]
    elif item_key == "mod_coherencia":
        # "Coherencia Global" de Modificaciones — a diferencia de "coherencia" (Revisión normal),
        # acá SÍ hace falta ver documentos escaneados/imagen: el documento más importante, la
        # Solicitud de Modificación, es casi siempre un PDF escaneado firmado a mano (formato
        # oficial de la CNR) y con frecuencia el ÚNICO documento subido al principio. Excluirlo de
        # Coherencia Global (como hace "coherencia" a propósito, por costo) le impedía cumplir su
        # propósito real: detectar que el expediente está incompleto — reportado por el usuario
        # (oct-2026): "Revisar" en Coherencia Global decía "sin documentos" pese a tener la
        # Solicitud subida. Acá se incluyen TODOS los documentos sin filtrar por texto disponible
        # — los que solo tienen imagen se resuelven más abajo vía visión (`es_coherencia=False`
        # para este item_key, ver la llamada a `_analizar_grupo` más abajo).
        docs_grupo = list(documentos)
    else:
        tipos = set(item["tipo_docs"])
        docs_grupo = [d for d in documentos if d.get("tipo_doc") in tipos]
        # Documentos de REFERENCIA (Modificaciones, nov-2026): el original contra el que se compara.
        # Solo se agregan si el ítem tiene sus propios documentos — por sí solos no justifican
        # revisar nada. Van rotulados con su tipo ("Plano original", "Presupuesto original").
        tipos_ref = set(item.get("tipos_docs_referencia") or [])
        if tipos_ref and docs_grupo:
            docs_grupo = docs_grupo + [d for d in documentos if d.get("tipo_doc") in tipos_ref]

    # Verificación numérica determinística (Hazen-Williams / cadena agronómica / dimensionamiento
    # FV): solo en los ítems donde hay fórmula normativa aplicable. Si la extracción no
    # encuentra datos, el bloque queda vacío y no afecta el resto del análisis.
    # La invalidación cruzada NO depende del bloque de verificación de más abajo (solo necesita
    # `docs_grupo`), así que se lanza YA como tarea en vez de esperar su turno: corre en paralelo
    # con las extracciones de Haiku Y con el análisis principal. Antes se lanzaba recién en el
    # `gather` final, así que en `diseno_hidraulico` — el único ítem con DOS extracciones — se
    # quedaba esperando a que ambas terminaran sin necesidad.
    tarea_invalidacion = None
    if observaciones_pendientes_otros:
        texto_resumen = _texto_grupo_para_extraccion(docs_grupo, max_chars=8000)
        tarea_invalidacion = asyncio.create_task(
            revisar_invalidacion_cruzada(item["nombre"], texto_resumen,
                                         observaciones_pendientes_otros))

    bloque_verificacion = ""
    datos_agro = datos_verificacion_agronomica
    try:
        if item_key == "diseno_hidraulico":
            # n_sistemas es GLOBAL al proyecto (mismo selector para Agronómico e Hidráulico —
            # un proyecto con 2 sistemas de riego tiene 2 diseños hidráulicos Y 2 cadenas
            # agronómicas, no puede ser 2 en uno y 1 en el otro).
            docs_hid = _documentos_para_verificacion("hidraulico", documentos)
            docs_agro = _documentos_para_verificacion("agronomico", documentos)

            # Las dos extracciones son INDEPENDIENTES entre sí (distinto conjunto de documentos,
            # distinto prompt, sin estado compartido) — se corren en paralelo. Antes iban una
            # después de la otra (`await` seguido de `await`), así que este ítem pagaba la suma
            # de ambas llamadas a Haiku en vez del máximo. Es el único ítem con dos extracciones.
            async def _datos_hidraulicos():
                if datos_verificacion_hidraulica is not None:
                    return datos_verificacion_hidraulica
                return await _extraer_datos_hidraulicos(docs_hid, n_sistemas=n_sistemas)

            async def _datos_agronomicos():
                if datos_verificacion_agronomica is not None:
                    return datos_verificacion_agronomica
                return await _extraer_datos_agronomicos(docs_agro, n_sistemas=n_sistemas)

            datos_hid, datos_agro = await asyncio.gather(
                _datos_hidraulicos(), _datos_agronomicos())
            datos_agro = _con_tipo_aspersion(datos_agro, documentos)
            bloque_verificacion += _bloque_verificacion_hidraulica(datos_hid, datos_agro)
            bloque_verificacion += _bloque_verificacion_agronomica(datos_agro)
        elif item_key == "diseno_fotovoltaico":
            docs_fv = _documentos_para_verificacion("energetico", documentos)
            datos_fv = datos_verificacion_fv if datos_verificacion_fv is not None \
                else await _extraer_datos_fv(docs_fv)
            bloque_verificacion = _bloque_verificacion_fv(datos_fv)
        elif item_key in ("presupuesto", "presupuesto_electrico") and tabla_precios:
            partidas_data = await _extraer_partidas_presupuesto(docs_grupo)
            bloque_verificacion = _bloque_verificacion_precios(
                partidas_data.get("partidas", []), tabla_precios)
        elif item_key == "mod_presupuesto" and tabla_precios:
            # Modificaciones (nov-2026): solo se verifican precios de lo NUEVO o MODIFICADO; el
            # presupuesto original (documento de referencia) ya fue aprobado y no se vuelve a observar.
            docs_mod = [d for d in docs_grupo if d.get("tipo_doc") in item["tipo_docs"]]
            docs_orig = [d for d in docs_grupo
                         if d.get("tipo_doc") in (item.get("tipos_docs_referencia") or [])]

            async def _sin_partidas():
                return {}
            datos_mod, datos_orig = await asyncio.gather(
                _extraer_partidas_presupuesto(docs_mod),
                _extraer_partidas_presupuesto(docs_orig) if docs_orig else _sin_partidas())
            cambiadas, comparado = _partidas_modificadas(
                (datos_mod or {}).get("partidas"), (datos_orig or {}).get("partidas"))
            bloque_verificacion = _bloque_verificacion_precios(cambiadas, tabla_precios)
            if bloque_verificacion:
                bloque_verificacion += (
                    "\n\nSOLO se compararon las partidas NUEVAS o con precio unitario distinto al "
                    "presupuesto original; lo ya aprobado no se vuelve a observar." if comparado else
                    "\n\nNo se pudieron identificar las partidas del original para descartar las que "
                    "no cambiaron: observa SOLO las que correspondan a lo modificado según la "
                    "Solicitud — las partidas del proyecto ya aprobado no se vuelven a observar.")
    except Exception as e:
        print(f"⚠️ Verificación numérica '{item_key}' falló, se omite: {e}")

    # Presupuesto general (resumen): independiente de `tabla_precios` (que gobierna solo la
    # verificación de precios detallada de arriba) y solo se dispara una vez por proyecto — el
    # llamador (`main.py`) pasa `necesita_presupuesto_general=True` únicamente si todavía no hay
    # versión inicial guardada. Se lanza YA como tarea para que corra en paralelo con el análisis
    # principal (Sonnet) en vez de sumarle latencia.
    tarea_presupuesto_general = None
    if item_key == "presupuesto" and necesita_presupuesto_general:
        docs_resumen_ppto = [d for d in docs_grupo if d.get("tipo_doc") == "presupuesto"]
        tarea_presupuesto_general = asyncio.create_task(
            extraer_presupuesto_general(docs_resumen_ppto, ruta_uploads))

    checklist_item = item["checklist"]
    if item_key in ITEMS_COBERTURA_TOTAL and _es_cobertura_total(documentos, chequeo_agro or datos_agro):
        checklist_item += REGLA_COBERTURA_TOTAL
    if programa == "pequena_agricultura":
        extra_pepa = ITEMS_PEPA_EXTRA.get(item_key, "")
        if extra_pepa:
            checklist_item = checklist_item + extra_pepa

    analisis_task = _analizar_grupo(
        item["nombre"], checklist_item, docs_grupo, documentos,
        modo="ÍTEM DEL SEP", es_coherencia=(item_key == "coherencia"),
        observaciones_previas=(None if item_key in ITEMS_SIN_OBS_PREVIAS
                               else observaciones_previas),
        bases_texto=bases_texto, concurso_id=concurso_id,
        feedback_concurso=feedback_concurso, feedback_key="item_" + item_key,
        criterios_aprendidos=criterios_aprendidos, criterios_enfasis=criterios_enfasis,
        bloque_verificacion=bloque_verificacion, contexto_extra=contexto_extra,
        consultor=consultor, resumen=resumen,
        max_chars_total=MAX_CHARS_POR_ITEM.get(item_key, MAX_CHARS_EJE_TOTAL),
        max_tokens_total=MAX_TOKENS_POR_ITEM.get(item_key, MAX_TOKENS_SONNET),
        tipo_revision=tipo_revision, ruta_uploads=ruta_uploads,
        normativa_item=normativa_de_item(item_key, documentos, resumen),
        normativa_comun=normativa_comun(programa or "pequena_agricultura"),
        effort="high" if item_key in ITEMS_EFFORT_ALTO else None)

    # Invalidación cruzada: la tarea ya viene corriendo desde el inicio de la función (ver
    # arriba), acá solo se recoge su resultado junto con el del análisis principal — sigue sin
    # agregar latencia, y ahora tampoco espera a las extracciones para siquiera arrancar.
    try:
        if tarea_invalidacion is not None:
            resultado, invalidadas = await asyncio.gather(analisis_task, tarea_invalidacion)
        else:
            resultado = await analisis_task
            invalidadas = []
    except Exception:
        # Si el análisis principal (o la invalidación cruzada) falla, las tareas paralelas
        # creadas con create_task siguen corriendo en segundo plano sin que nadie use su
        # resultado — `asyncio.gather` NO las cancela automáticamente cuando una falla. Gasto de
        # API (Haiku) sin ningún beneficio si no se cancelan acá.
        for t in (tarea_invalidacion, tarea_presupuesto_general):
            if t is not None and not t.done():
                t.cancel()
        raise

    resultado["invalidadas"] = invalidadas
    await filtrar_por_criterios(item["nombre"], criterios_enfasis, resultado.get("observaciones"))
    resultado["criterios"] = (criterios_enfasis or "").strip()
    if tarea_presupuesto_general is not None:
        try:
            resultado["presupuesto_general"] = await tarea_presupuesto_general
        except Exception as e:
            print(f"⚠️ extraer_presupuesto_general (tarea): {e}")
    return resultado


ACCIONES_CHAT_VALIDAS = {"descartar", "reclasificar_nota", "editar", "eliminar", "mantener"}


def _extraer_accion(texto: str) -> tuple:
    """
    Busca al final de la respuesta del chat el marcador ACCION_JSON: {...} y lo separa del
    texto conversacional (que es lo único que ve el revisor). Devuelve (texto_limpio, accion|None).
    `accion` es un dict {id, accion, texto_nuevo} o None si no hay cambio o no se pudo parsear.
    Tolera respuestas cortadas a mitad del JSON (mismo reintento que el parser de observaciones).
    """
    marca = texto.find("ACCION_JSON:")
    if marca < 0:
        return texto.strip(), None
    texto_limpio = texto[:marca].strip()
    resto = texto[marca + len("ACCION_JSON:"):]
    start = resto.find("{")
    if start < 0:
        return texto_limpio, None

    accion = None
    end = resto.rfind("}") + 1
    if end > start:
        try:
            accion = json.loads(resto[start:end])
        except json.JSONDecodeError:
            accion = None
    if accion is None:
        # Reintento: puede haberse cortado a mitad del JSON (el thinking se comió el cupo
        # de tokens antes de terminar de escribirlo) — cerrar llaves/corchetes abiertos.
        try:
            frag = resto[start:]
            frag += "]" * (frag.count("[") - frag.count("]"))
            frag += "}" * (frag.count("{") - frag.count("}"))
            accion = json.loads(frag)
        except Exception:
            print(f"⚠️ ACCION_JSON presente pero no se pudo parsear (posible corte): {resto[:200]!r}")
            return texto_limpio, None
    if not isinstance(accion, dict) or not accion.get("id"):
        return texto_limpio, None
    if accion.get("accion") not in ACCIONES_CHAT_VALIDAS:
        return texto_limpio, None
    return texto_limpio, accion


async def _chatear_grupo(nombre: str, checklist: str, docs_grupo: list, observaciones_grupo: list,
                         historial: list, mensaje: str, bases_texto: str = "",
                         concurso_id: str = "", max_chars_total: int = 25000,
                         normativa_item: str = "", normativa_comun: str = "",
                         criterios: str = "") -> dict:
    """
    Chat de refinamiento sobre un eje/ítem ya revisado. El revisor debate una observación y la
    IA responde con el contexto completo del grupo (documentos + observaciones + bases).
    Si el revisor pide un cambio concreto y la IA está de acuerdo, puede APLICARLO: devuelve
    {"texto": str, "accion": {"id","accion","texto_nuevo"} | None}. `accion` en
    descartar|reclasificar_nota|editar|mantener; el llamador aplica el cambio a la observación.

    `max_chars_total`: presupuesto de texto de los documentos — por defecto 25.000, pero
    `chatear_item` pasa el mismo tope que usa el análisis completo (`MAX_CHARS_POR_ITEM`) para
    los ítems densos en datos (Diseño hidráulico, Presupuesto, Planos, etc.). Sin esto, el chat
    truncaba esos documentos MUCHO más que el análisis original que generó la observación —
    bug real reportado nov-2026: en un proyecto con dos sistemas de riego (Goteo y Carrete)
    descritos uno tras otro en el MISMO documento, el chat truncaba justo la sección del segundo
    sistema y la IA terminaba citando un dato del sistema equivocado al debatir sobre él.
    """
    client = _get_client()

    docs_con_texto = [d for d in docs_grupo
                      if d.get("texto_extraido", "").strip() not in ("", "__PDF_ESCANEADO__")]
    budget = max(2500, max_chars_total // max(1, len(docs_con_texto)))
    bloque_docs = ""
    for d in docs_con_texto:
        label = d.get("tipo_doc_label") or TIPOS_DOC.get(d.get("tipo_doc"), d.get("tipo_doc", ""))
        bloque_docs += f"\n\n--- {label} ({d.get('nombre_original','')}) ---\n{_truncar_inteligente(d.get('texto_extraido',''), budget)}"

    # Observaciones actuales del grupo, con su id real (para que la IA pueda referenciarlas
    # sin ambigüedad si el revisor le pide aplicar un cambio).
    bloque_obs = ""
    for o in observaciones_grupo:
        bloque_obs += (f"\n[id:{o.get('id')}] Obs.{o.get('numero')} "
                       f"({o.get('severidad','')}) {o.get('texto','')}")
    if not bloque_obs:
        bloque_obs = "\n(No hay observaciones registradas todavía.)"

    bloque_bases = _construir_bloque_bases(bases_texto, concurso_id)

    # Contexto del grupo (documentos + observaciones + guía). Se pone como bloque CACHEADO del
    # system para que en una conversación de varios turnos NO se reenvíe ni reprocese cada vez
    # (más rápido y más barato). Solo cambia si cambian el grupo o sus observaciones.
    contexto_grupo = f"""Estás asistiendo a un revisor CNR en "{nombre}".
Ya realizaste una revisión de este grupo de documentos. Ahora el revisor quiere DEBATIR
contigo las observaciones: aclarar, corregir, reclasificar (ej. bajar una observación a nota
si las bases lo permiten), descartarla, o profundizar en un punto técnico.

{checklist}

⚠️ NOTACIÓN CHILENA: coma (,) = decimal · punto (.) = miles.

DOCUMENTOS:{bloque_docs}

OBSERVACIONES ACTUALES (cada una con su [id:...] — úsalo para aplicar cambios):{bloque_obs}

Responde de forma directa y práctica, breve y concreta. Si mantienes tu criterio, explica por
qué con fundamento normativo.

APLICAR UN CAMBIO (IMPORTANTE): si el revisor pide un cambio CONCRETO sobre UNA observación
(descartarla, eliminarla, bajarla a nota, corregir su texto) y estás de acuerdo, DEBES
aplicarlo de verdad, no solo sugerirlo. Para eso, agrega al FINAL de tu respuesta, en una
línea aparte, exactamente este marcador (el revisor no lo ve, se procesa automáticamente):

ACCION_JSON: {{"id": "<el id de la observación entre [id:...]>", "accion": "descartar|reclasificar_nota|editar|eliminar|mantener", "texto_nuevo": "<solo si el texto cambia, si no ''>"}}

Reglas del marcador:
- "descartar": la observación no era válida, se descarta (queda registrada como descartada,
  reversible — el revisor la puede volver a poner pendiente a mano si se equivocó).
- "reclasificar_nota": se mantiene pero como nota informativa; si reescribes el texto, quita
  la frase de cierre ("Debe aclarar."/"Debe justificar."), las notas no la llevan.
- "editar": se corrige el texto en "texto_nuevo" pero sigue siendo observación; mantén el
  mismo estilo breve (máx 2-3 líneas) y su frase de cierre.
- "eliminar": borra la observación POR COMPLETO, sin dejar ningún registro (NO reversible).
  Úsala SOLO si el revisor pide explícitamente "elimínala" o "bórrala" (no solo "descártala").
  Ante la duda entre descartar y eliminar, usa SIEMPRE "descartar" — es la opción reversible.
- Solo incluye el marcador si el revisor pidió explícitamente un cambio y tú lo aceptas. Si
  solo pregunta, pide una aclaración, o mantienes tu criterio sin ceder, NO incluyas el marcador.
- Actúa sobre UNA sola observación por respuesta.""" + _bloque_criterios_revisor(criterios)

    # Normativa común de la biblioteca: dentro del bloque de las bases (mismo para todo el proyecto).
    bloque_bases = normativa_comun + bloque_bases
    system_con_cache = [{"type": "text", "text": SYSTEM_PROMPT,
                         "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
    if bloque_bases.strip():
        system_con_cache.append({"type": "text", "text": bloque_bases,
                                 "cache_control": {"type": "ephemeral", "ttl": "1h"}})
    # Biblioteca normativa del ítem: sin breakpoint propio, queda cacheada junto con contexto_grupo
    # (el chat repite turnos seguidos sobre el mismo contexto, ahí sí se reusa).
    if normativa_item:
        system_con_cache.append({"type": "text", "text": normativa_item})
    system_con_cache.append({"type": "text", "text": contexto_grupo,
                             "cache_control": {"type": "ephemeral", "ttl": "1h"}})

    # Solo la conversación va en messages (historial + mensaje nuevo): es lo único que cambia
    # turno a turno, así el contexto pesado queda cacheado.
    mensajes = []
    for turno in historial[-10:]:   # últimos 10 turnos para acotar tokens
        rol = "user" if turno.get("rol") == "revisor" else "assistant"
        mensajes.append({"role": rol, "content": turno.get("texto", "")})

    mensajes.append({"role": "user", "content": mensaje})

    response = await asyncio.to_thread(
        client.messages.create,
        model=MODELO_SONNET_TEXTO, **_kw_sonnet(MODELO_SONNET_TEXTO),
        max_tokens=8000,   # holgado: el chat también debe escribir el marcador ACCION_JSON
        system=system_con_cache,
        messages=mensajes
    )
    _log_uso(f"7 · Debatir con la IA · '{nombre}'", response, MODELO_SONNET_TEXTO)
    texto_crudo = _texto_respuesta(response)
    if not texto_crudo:
        print(f"⚠️ Chat '{nombre}': respuesta vacía — stop_reason={response.stop_reason}")
        return {"texto": "", "accion": None}

    texto, accion = _extraer_accion(texto_crudo)
    if accion and accion.get("accion") == "mantener":
        accion = None   # "mantener" no requiere que el llamador haga nada
    return {"texto": texto, "accion": accion}


async def chatear_item(item_key: str, documentos: list, observaciones_item: list,
                       historial: list, mensaje: str, bases_texto: str = "",
                       concurso_id: str = "", programa: str = "pequena_agricultura",
                       resumen: dict = None, criterios: str = "") -> dict:
    """Chat de refinamiento sobre un ÍTEM del SEP. Envoltorio de _chatear_grupo."""
    item = ITEMS_SEP.get(item_key)
    if not item:
        return {"texto": "Ítem no válido.", "accion": None}
    tipos = set(item["tipo_docs"])
    docs_grupo = [d for d in documentos if d.get("tipo_doc") in tipos]
    max_chars_total = MAX_CHARS_POR_ITEM.get(item_key, 25000)
    return await _chatear_grupo(item["nombre"], item["checklist"], docs_grupo, observaciones_item,
                                historial, mensaje, bases_texto=bases_texto, concurso_id=concurso_id,
                                max_chars_total=max_chars_total, criterios=criterios,
                                normativa_item=normativa_de_item(item_key, documentos, resumen),
                                normativa_comun=normativa_comun(programa))


async def _redactar_con_tope(prompt: str, maxlen: int, etiqueta: str) -> str:
    """Redacta con Haiku un texto para pegar en el SEP: máximo `maxlen` caracteres y terminado en
    punto final. Si se pasa del tope se le pide UNA versión más corta; recién si insiste se recorta
    (un recorte directo perdía el final o dejaba la frase en "…")."""
    client = _get_client()
    mensajes = [{"role": "user", "content": prompt}]
    texto = ""
    for _ in range(2):
        response = await asyncio.to_thread(client.messages.create, **_kw_haiku(600), messages=mensajes)
        _log_uso(etiqueta, response, _modelo_haiku())
        nuevo = " ".join(_texto_respuesta(response).split()).strip().strip('"“”').strip()
        texto = nuevo or texto
        if len(texto) < maxlen or not nuevo:
            break
        mensajes = mensajes[:1] + [
            {"role": "assistant", "content": texto},
            {"role": "user", "content": f"Tiene {len(texto)} caracteres. Reescríbelo en máximo "
             f"{int(maxlen * 0.85)}, conservando lo principal y terminando en punto. Solo el texto."}]
    return _cerrar_en_punto(texto, maxlen)


def _cerrar_en_punto(texto: str, maxlen: int) -> str:
    texto = _limitar_texto(texto, maxlen).rstrip("… ,;:")
    if not texto or texto.endswith("."):
        return texto
    return texto[:maxlen - 1].rstrip(" ,;:") + "."


# Documentos con los datos de las obras, en orden de utilidad para "Características obras"
DOCS_CARACTERISTICAS_OBRAS = ("diseno_hidraulico", "diseno_agronomico", "diseno_fotovoltaico",
                              "especificaciones_tecnicas", "presupuesto", "presupuesto_electrico",
                              "cubicaciones", "identificacion_riego")


async def redactar_caracteristicas_obras(documentos: list) -> str:
    """Texto de "Características obras" del Resumen (dic-2026). Llamada aparte de `resumir_proyecto`:
    ahí cada documento entra muy recortado (se reparte entre TODO el expediente) y se perdían datos
    como marca/modelo de la bomba o potencia fotovoltaica. Acá solo entran los documentos técnicos."""
    docs = [d for d in documentos if d.get("tipo_doc") in DOCS_CARACTERISTICAS_OBRAS] or documentos
    texto = _texto_grupo_para_extraccion(docs, max_chars=120000)
    if not texto.strip():
        return ""
    maxlen = RESUMEN_MAXLEN["caracteristicas_obras_resumen"]
    prompt = f"""Con los documentos de un proyecto de riego (Ley 18.450, CNR Chile), redacta las
CARACTERÍSTICAS DE LAS OBRAS que se financiarán, para pegar en el SEP. Es una ficha de datos concretos,
no una descripción general.

Incluye SOLO lo que el proyecto contempla. La lista es una guía de datos, no un orden fijo: ordénalos de
forma lógica para este proyecto (ej. siguiendo el agua: captación, acumulación, impulsión, energía, riego y
superficie), en frases que se lean con naturalidad:
- Tipo de sistema de riego, superficie que regará (ha) y qué regará (cultivo).
- Impulsión: tipo de bomba, marca, modelo y potencia.
- Acumulador: tipo y capacidad en m³. Si el proyecto no contempla, escribe "sin acumulador".
- Generación fotovoltaica: potencia en kW, N° de paneles y si es on grid u off grid. Si no contempla,
   escribe "sin generación fotovoltaica".
- Otras obras a financiar con su dato principal (invernadero m², captación, caseta, etc.).

Reglas:
- Solo datos escritos en los documentos. Si falta un dato (ej. el modelo de la bomba), omítelo: no lo
  inventes ni escribas "no indica".
- Si los documentos se contradicen, usa el valor del diseño.
- No incluyas lo ya existente en el predio como obra nueva.
- Sin introducciones ("El proyecto contempla…"), sin justificaciones ni beneficios.
- Notación chilena: coma decimal, punto de miles.
- Máximo {int(maxlen * 0.9)} caracteres con espacios, en un solo párrafo terminado en punto final.

Ejemplo de estilo: "Riego por goteo para 0,25 ha de tomate en invernadero, con electrobomba Pedrollo
PKm 75 de 1 HP, acumulador de 100 m³ y generación fotovoltaica off grid de 1,5 kW con 4 paneles.
Incluye invernadero tipo túnel de 60 m²."

DOCUMENTOS:
{texto}

Responde SOLO el texto."""
    return await _redactar_con_tope(prompt, maxlen, "1 · Resumen del proyecto · Características obras")


async def resumir_proyecto(documentos: list, bases_texto: str = "", concurso_id: str = "") -> dict:
    """
    Autocompleta el resumen del proyecto extrayendo datos de los documentos del expediente.
    Devuelve un dict {key: valor} solo con las claves válidas de RESUMEN_KEYS. No inventa:
    si un dato no aparece, devuelve "" para esa clave.
    """
    docs_texto = [d for d in documentos
                  if d.get("texto_extraido", "").strip() not in ("", "__PDF_ESCANEADO__")]
    if not docs_texto:
        return {}

    client = _get_client()
    budget = max(2000, 80000 // max(1, len(docs_texto)))
    bloque = ""
    for d in docs_texto:
        label = d.get("tipo_doc_label") or TIPOS_DOC.get(d.get("tipo_doc"), d.get("tipo_doc", ""))
        bloque += f"\n\n--- {label} ---\n{_truncar_inteligente(d.get('texto_extraido', ''), budget)}"

    campos_lista = "\n".join(
        f'- {c["key"]}: {c["label"]}'
        + (" (responde \"Sí\" o \"No\")" if c["tipo"] == "sino" else "")
        + (f' (máx {c["maxlen"]} caracteres — {c["resumen_ia"]})' if c.get("maxlen") else "")
        for sec in RESUMEN_SECCIONES for c in sec["campos"]
        if not c.get("manual") and c["key"] != "caracteristicas_obras_resumen")   # llamada propia

    prompt = f"""Extrae del expediente CNR los datos para el RESUMEN del proyecto.
Devuelve SOLO un objeto JSON con EXACTAMENTE estas claves. Usa "" (vacío) si el dato NO
aparece en los documentos. NO inventes ni deduzcas datos que no estén escritos.

CLAVES A COMPLETAR:
{campos_lista}

Para los campos Sí/No responde exactamente "Sí" o "No" (o "" si no consta).
Los campos que indican un máximo de caracteres son un LÍMITE DURO: cuenta los caracteres antes de
responder y quédate por debajo. Si te pasas, el texto se corta y se pierde el final.
⚠️ NOTACIÓN CHILENA: coma (,) = decimal · punto (.) = miles.

EXPEDIENTE:
{bloque}

Responde SOLO el JSON, sin texto adicional."""

    # Extracción de datos a JSON — Haiku es suficiente (tarea de lectura/estructuración, no de
    # razonamiento técnico). Antes usaba Sonnet 5 pese a que CLAUDE.md ya lo listaba como tarea
    # de Haiku — se corrige acá para bajar costo sin perder calidad.
    response, caracteristicas = await asyncio.gather(
        asyncio.to_thread(client.messages.create, **_kw_haiku(3000),
                          messages=[{"role": "user", "content": prompt}]),
        redactar_caracteristicas_obras(docs_texto), return_exceptions=True)
    if isinstance(response, BaseException):
        raise response
    if isinstance(caracteristicas, BaseException):
        print(f"⚠️ redactar_caracteristicas_obras: {caracteristicas}")
        caracteristicas = ""
    _log_uso("1 · Resumen del proyecto", response, _modelo_haiku())

    content = _texto_respuesta(response)
    datos = {}
    try:
        start = content.find("{")
        end = content.rfind("}") + 1
        if start >= 0 and end > start:
            datos = json.loads(content[start:end])
    except json.JSONDecodeError:
        try:
            frag = content[content.find("{"):]
            frag += "}" * (frag.count("{") - frag.count("}"))
            datos = json.loads(frag)
        except Exception:
            datos = {}

    if not datos:
        print(f"⚠️ resumir_proyecto: sin datos — stop_reason={response.stop_reason}, "
              f"preview={content[:200]!r}")

    # Quedarse solo con claves válidas, normalizar Sí/No y APLICAR el tope de longitud
    limpio = {}
    for k in RESUMEN_KEYS:
        if k in RESUMEN_CAMPOS_MANUALES:
            limpio[k] = ""
            continue
        v = datos.get(k, "")
        v = "" if v is None else str(v).strip()
        if k in RESUMEN_CAMPOS_SINO:
            vl = v.lower()
            v = "Sí" if vl in ("sí", "si", "true", "1") else ("No" if vl in ("no", "false", "0") else "")
        tope = RESUMEN_MAXLEN.get(k)
        if tope:
            v = _limitar_texto(v, tope)
        limpio[k] = v
    limpio["caracteristicas_obras_resumen"] = caracteristicas
    return limpio


MAX_CHARS_JUSTIFICACION_MODIFICACION = 400   # subido de 300 (oct-2026): una modificación con
# varios elementos a la vez quedaba muy apretada en 300 (reporte del usuario)


async def generar_justificacion_modificacion(descripcion_consultor: str, documentos_texto: str) -> str:
    """Resumen del Resumen de una Modificación de Proyecto (oct-2026, pedido explícito del
    usuario): describe en máximo
    `MAX_CHARS_JUSTIFICACION_MODIFICACION` caracteres los cambios concretos (de A a B), SIN motivos ni
    excusas (dic-2026, pedido del usuario), a partir de
    lo que el revisor transcribió como `descripcion_consultor` (motivo declarado en la Solicitud,
    a mano o copiado) MÁS el texto de los documentos ya subidos a la modificación (prioriza la
    Solicitud de Modificación, pero no excluye el resto — útil si el motivo real se entiende mejor
    cruzando el Diseño o el Presupuesto modificados).

    Tarea de síntesis de texto, no de análisis técnico — Haiku, igual que `resumir_proyecto()` (ver
    comentario ahí sobre por qué Haiku alcanza para extracción/redacción, no solo para JSON)."""
    if not (descripcion_consultor or "").strip() and not (documentos_texto or "").strip():
        return ""

    tope = MAX_CHARS_JUSTIFICACION_MODIFICACION
    descripcion = (descripcion_consultor or "").strip()
    fuente = ("""La DESCRIPCIÓN DEL CONSULTOR define QUÉ se modifica: no agregues cambios que no estén ahí. Los
ANTECEDENTES sirven solo para completar el dato de antes o después (marca, modelo, potencia, cantidad,
ubicación) de esos mismos cambios.""" if descripcion else
              "No hay descripción transcrita: obtén los cambios desde la Solicitud de Modificación.")
    prompt = f"""Describe los CAMBIOS CONCRETOS de una modificación de un proyecto de riego (CNR, Ley 18.450), para
pegar en el SEP.

{fuente}

DESCRIPCIÓN ENTREGADA POR EL CONSULTOR:
{descripcion or '(no se transcribió ninguna)'}

ANTECEDENTES DE LA MODIFICACIÓN:
{(documentos_texto or '').strip() or '(sin documentos con texto disponible)'}

Reglas:
- Escribe solo qué cambia, en la forma "se cambia A por B" o "se traslada X de A a B".
- NO menciones motivos ni excusas (falta de stock, precios, disponibilidad, plazos, solicitud del
  beneficiario, mejoras o conveniencia), aunque el consultor los destaque.
- Incluye el valor de antes y el de después (marca, modelo, potencia, cantidad, superficie) cuando
  consten. Si falta uno, describe el cambio sin él: no lo inventes ni digas que falta.
- Si son varios cambios, nómbralos todos en frases cortas, del más importante al menor.
- Parte directo por el cambio, sin "Se solicita modificar el proyecto". Sin títulos, viñetas ni comillas.
- Máximo {int(tope * 0.9)} caracteres con espacios, terminado en punto final.

Ejemplo de estilo: "Se traslada el sector 2 desde el potrero norte al potrero sur. Se cambia la
electrobomba Pedrollo de 1 HP por una Leo de 1,5 HP. Se cambian 4 paneles Jinko de 450 W por 4 paneles
Trina de 550 W."

Responde SOLO el texto."""
    return await _redactar_con_tope(prompt, tope,
                                    "1 · Resumen del proyecto · Justificación de modificación")


MAX_CHARS_BASES = 85000   # texto completo de bases — se cachea en prompt para reducir costo


def _repartir_presupuesto(tamanos: list, total_chars: int, minimo: int = 3000) -> list:
    """Reparte `total_chars` entre documentos según su tamaño REAL (algoritmo "water-filling"),
    en vez de una cuota fija por documento (`total // n`). Antes, un manual de equipo de 2
    páginas (poco texto) recibía la MISMA cuota que un documento denso de 20 páginas — el
    margen que el manual no necesitaba se perdía, en vez de pasarle ese espacio al documento que
    sí lo necesitaba (caso real: 8 documentos donde 5 eran manuales/folletos cortos y 3 eran
    memorias técnicas densas).

    Ordena ascendente por tamaño; a cada documento que cabe completo dentro de la cuota
    equitativa del momento se le da su tamaño exacto (nada de margen desperdiciado) y se saca
    del reparto; el resto del presupuesto se recalcula entre los documentos que quedan. Cuando
    un documento excede la cuota, él y todos los que siguen (son ≥ en tamaño, por el orden
    ascendente) se reparten en partes iguales lo que queda. `minimo`: piso por documento para
    que ninguno quede en 0 si hay muchísimos documentos.

    Devuelve una lista de presupuestos (mismo orden y largo que `tamanos`)."""
    n = len(tamanos)
    if n == 0:
        return []
    orden = sorted(range(n), key=lambda i: tamanos[i])
    presupuestos = [0] * n
    restante = total_chars
    pendientes = n
    for pos, idx in enumerate(orden):
        cuota = max(minimo, restante // pendientes)
        if tamanos[idx] <= cuota:
            presupuestos[idx] = tamanos[idx]
            restante -= tamanos[idx]
            pendientes -= 1
        else:
            cuota_final = max(minimo, restante // pendientes)
            for idx2 in orden[pos:]:
                presupuestos[idx2] = cuota_final
            break
    return presupuestos


def _truncar_inteligente(texto: str, max_chars: int) -> str:
    """
    Para documentos largos: toma 75% del inicio + 25% del final.
    Así captura tanto la introducción/metodología como las conclusiones/resultados.
    """
    if len(texto) <= max_chars:
        return texto
    inicio = int(max_chars * 0.75)
    fin = max_chars - inicio
    omitidos = len(texto) - max_chars
    return (texto[:inicio]
            + f"\n\n[... {omitidos:,} caracteres omitidos — documento muy largo ...]\n\n"
            + texto[-fin:])

def _construir_bloque_bases(bases_texto: str, concurso_id: str) -> str:
    """Construye el bloque de contexto con las bases del concurso."""
    if not bases_texto or not bases_texto.strip():
        return ""
    texto = bases_texto.strip()
    truncado = len(texto) > MAX_CHARS_BASES
    if truncado:
        texto = texto[:MAX_CHARS_BASES]
    bloque = f"""
{'═'*60}
BASES DEL CONCURSO {concurso_id} — PRIORIDAD MÁXIMA
{'═'*60}
Las siguientes bases son específicas de este concurso y tienen PRIORIDAD sobre
la normativa general. Verifica su cumplimiento en el documento analizado:

{texto}
"""
    if truncado:
        bloque += (f"\n[... texto de bases truncado por longitud — se muestran los primeros "
                   f"{MAX_CHARS_BASES:,} caracteres]\n".replace(",", "."))
    bloque += "\n"
    return bloque


MAX_CHARS_IVA_DOC = 6000   # tope por documento de Declaración IVA inyectado al ítem Presupuesto


def _bloque_antecedentes_iva(documentos: list, resumen: dict = None) -> str:
    """Antecedentes de IVA para los ítems de presupuesto (nov-2026, caso real reportado: pequeños
    agricultores que SÍ acreditaron poder incluir IVA aparecían observados porque el ítem
    Presupuesto no veía los documentos del ítem "Declaración No Contribuyente IVA", que es donde
    se suben el reporte SII / la carta de renuncia al crédito fiscal y demás antecedentes
    contables). Cada ítem se revisa con SUS documentos, así que sin este bloque la IA solo podía
    suponer que faltaba la acreditación. También lleva lo que el revisor ya marcó en Resumen (INDAP)."""
    docs_iva = [d for d in (documentos or []) if d.get("tipo_doc") == "declaracion_iva"]
    indap = (resumen or {}).get("indap")
    lineas = []
    if indap:
        lineas.append(f"- Resumen del revisor — usuario INDAP: {indap}.")
    if not docs_iva:
        lineas.append("- No hay documentos de Declaración No Contribuyente IVA cargados en el expediente.")
    for d in docs_iva:
        nombre = d.get("nombre_original", "") or d.get("filename", "")
        texto = (d.get("texto_extraido") or "").strip()
        if texto in ("", "__PDF_ESCANEADO__") or len(texto) < MIN_CHARS_TEXTO:
            lineas.append(f'- Documento "{nombre}": escaneado o sin texto legible — su contenido NO se pudo '
                          "leer; NO concluyas que falta la acreditación, indica que no es verificable desde acá.")
        else:
            lineas.append(f'- Documento "{nombre}":\n{_truncar_inteligente(texto, MAX_CHARS_IVA_DOC)}')
    return f"""
{'═'*60}
ANTECEDENTES DE IVA DEL EXPEDIENTE — vienen del ítem "Declaración No Contribuyente IVA"
{'═'*60}
Ese ítem se revisa aparte, pero lo necesitas acá: que el presupuesto incluya IVA NO es observable
cuando el postulante acredita poder hacerlo (usuario INDAP, sin inicio de actividades ante el SII
—reporte SII— o carta firmada renunciando al crédito fiscal). Observa el IVA incluido SOLO si
estos antecedentes no acreditan esa excepción, o si no hay ninguno. Si la acreditación existe pero
parece inconsistente (otro RUT o nombre), eso corresponde al ítem de IVA, no a este.
{chr(10).join(lineas)}

"""


MAX_CHARS_COTIZ_DOC = 6000     # tope por cotización/factura inyectada al ítem Presupuesto
MAX_CHARS_COTIZ_TOTAL = 30000  # tope total del bloque (proyectos reales con 10+ cotizaciones)


def _bloque_antecedentes_cotizaciones(documentos: list) -> str:
    """Cotizaciones y facturas para los ítems de presupuesto (dic-2026, pedido del usuario): el ítem
    Presupuesto no veía los documentos del ítem "Cotizaciones y Facturas" y observaba "no se adjunta
    cotización" / "deberá respaldarse" aunque estuvieran en el expediente. División de roles: acá
    SOLO se comparan valores (precio unitario, cantidad, marca/modelo) contra el presupuesto; la
    falta de respaldo, vigencia y titular quedan en el ítem Cotizaciones y Facturas. Las escaneadas
    se nombran (existen) pero no se comparan — sin visión, por costo."""
    tipos = ("cotizaciones_facturas", "cotizaciones")
    docs = [d for d in (documentos or []) if d.get("tipo_doc") in tipos]
    if not docs:
        return ""
    legibles, escaneados = [], []
    for d in docs:
        texto = (d.get("texto_extraido") or "").strip()
        nombre = d.get("nombre_original", "") or d.get("filename", "")
        if texto in ("", "__PDF_ESCANEADO__") or len(texto) < MIN_CHARS_TEXTO:
            escaneados.append(nombre)
        else:
            legibles.append((nombre, texto))
    lineas = []
    if legibles:
        presup = _repartir_presupuesto([min(len(t), MAX_CHARS_COTIZ_DOC) for _, t in legibles],
                                       MAX_CHARS_COTIZ_TOTAL, minimo=1500)
        for (nombre, texto), b in zip(legibles, presup):
            lineas.append(f'- Documento "{nombre}":\n{_truncar_inteligente(texto, min(b, MAX_CHARS_COTIZ_DOC))}')
    for nombre in escaneados:
        lineas.append(f'- Documento "{nombre}": escaneado o sin texto legible — EXISTE en el expediente, '
                      "pero no se pudo leer: no concluyas que falta ni compares sus valores.")
    return f"""
{'═'*60}
ANTECEDENTES DE COTIZACIONES Y FACTURAS — vienen del ítem "Cotizaciones y Facturas"
{'═'*60}
Ese ítem se revisa aparte (titular, vigencia, boletas, partidas sin respaldo). Acá NO observes que
falta una cotización o que una partida "deberá respaldarse": eso es exclusivo de ese ítem. Úsalos
SOLO para verificar consistencia de valores con el presupuesto: precio unitario, cantidad,
marca/modelo o especificación de una partida que difiera de su cotización/factura (indica partida,
valor del presupuesto, valor cotizado y documento). Diferencias menores por IVA, flete o redondeo
explicables no son observables.
{chr(10).join(lineas)}

"""


MAX_CHARS_CAMPO_RESUMEN = 500   # tope por campo del Resumen (textareas pueden ser largos)

def _construir_bloque_resumen(resumen: dict) -> str:
    """Construye el bloque de contexto con lo que el REVISOR ya completó/confirmó en la página
    Resumen del proyecto (RESUMEN_SECCIONES) — ej. si declara derechos de agua no inscritos,
    servidumbres, INDAP, etc. Se inyecta en TODO análisis de ítem para que la IA cruce contra
    esos datos en vez de asumir un incumplimiento solo porque el ítem que está revisando no
    incluye ese dato por su cuenta (evita falsos positivos por falta de contexto entre ítems)."""
    if not resumen:
        return ""
    lineas = []
    for sec in RESUMEN_SECCIONES:
        for campo in sec["campos"]:
            valor = resumen.get(campo["key"])
            if not valor or not str(valor).strip():
                continue
            v = str(valor).strip()
            if len(v) > MAX_CHARS_CAMPO_RESUMEN:
                v = v[:MAX_CHARS_CAMPO_RESUMEN] + "…"
            lineas.append(f"• {campo['label']}: {v}")
    if not lineas:
        return ""
    return (f"\n{'═'*60}\nDATOS YA DECLARADOS POR EL REVISOR EN EL RESUMEN DEL PROYECTO\n"
            f"{'═'*60}\nEstos datos ya fueron completados/confirmados por el revisor humano —"
            f" trátalos como contexto YA VALIDADO. NO generes una observación asumiendo que "
            f"falta un dato que ya está declarado aquí (ej. si aquí consta que el derecho de "
            f"agua NO está inscrito, no observes la ausencia de su inscripción). Si un "
            f"documento del expediente CONTRADICE explícitamente algo de esta lista, sí "
            f"obsérvalo — esto es contexto de apoyo, no reemplaza verificar los documentos.\n"
            + "\n".join(lineas) + "\n")


# ── Documentos obligatorios de admisibilidad (según las bases del concurso) ─────
# Las bases de cada concurso señalan qué documentos son obligatorios — su no presentación deja
# el proyecto como NO ADMITIDO — pero no siempre están en el mismo lugar del texto, hay que
# buscarlos. Esta extracción corre UNA VEZ POR CONCURSO (no por proyecto, las bases son las
# mismas para todos), y el resultado SIEMPRE requiere revisión y guardado explícito del revisor
# humano antes de usarse — nunca dispara advertencias en un proyecto por sí sola. Ver
# `main.py`: rutas `/admin/concursos/{id}/documentos-obligatorios/{extraer,guardar}` y el campo
# `concurso["documentos_obligatorios_revisado"]`.

async def extraer_documentos_obligatorios(bases_texto: str, catalogo_tipo_doc: dict) -> dict:
    """Lee las bases del concurso y determina qué tipos de documento son OBLIGATORIOS para la
    admisibilidad — bases que indican EXPLÍCITAMENTE que su no presentación deja el proyecto
    NO ADMITIDO (o expresiones equivalentes: "causal de inadmisibilidad", "se declarará
    inadmisible", "quedará fuera de bases", etc.). NO inventa: si las bases solo listan
    documentos a presentar sin mencionar esa consecuencia, no los marca — mejor una lista corta
    y certera que una larga y especulativa. También identifica el punto/numeral exacto de las
    bases donde encontró esa lista, para que el revisor pueda verificarlo directamente ahí.
    Devuelve {"obligatorios": [...], "referencia": "..."} — la lista se filtra siempre contra
    catalogo_tipo_doc, sin confiar ciegamente en lo que devuelva la IA."""
    if not bases_texto or not bases_texto.strip():
        return {"obligatorios": [], "referencia": ""}
    texto = _truncar_inteligente(bases_texto.strip(), MAX_CHARS_BASES)
    catalogo_txt = "\n".join(f"- {k}: {v}" for k, v in catalogo_tipo_doc.items())
    prompt = f"""Lee las bases del concurso CNR (Ley 18.450) y determina cuáles de los
siguientes tipos de documento son OBLIGATORIOS para la admisibilidad — es decir, las bases
indican EXPLÍCITAMENTE que si el documento no se presenta, el proyecto queda NO ADMITIDO (o
expresiones equivalentes de esa misma consecuencia).

NO inventes ni asumas — solo marca un documento como obligatorio si las bases lo dicen de forma
explícita con esa consecuencia. Si las bases no distinguen niveles de exigencia y simplemente
listan documentos a presentar sin mencionar inadmisibilidad, NO los marques.

Además, identifica el punto/numeral/artículo EXACTO de las bases donde está esa lista (ej:
"6.3" o "Numeral 6.3 — Antecedentes obligatorios"), para que el revisor pueda verificarlo
directamente ahí. Si no logras identificar un punto específico, deja "referencia" vacío — no
inventes un número.

CATÁLOGO DE TIPOS DE DOCUMENTO (usa exactamente estas claves, no inventes otras):
{catalogo_txt}

Responde SOLO este JSON, sin texto adicional:
{{"obligatorios": ["clave1", "clave2", ...], "referencia": "punto exacto de las bases o vacío"}}

BASES DEL CONCURSO:
{texto}"""
    try:
        client = _get_client()
        response = await asyncio.to_thread(
            client.messages.create,
            **_kw_haiku(MAX_TOKENS_EXTRACCION),
            messages=[{"role": "user", "content": prompt}],
        )
        _log_uso("Admin · documentos obligatorios del concurso", response, _modelo_haiku())
        data = _extraer_json_tolerante(_texto_respuesta(response))
        obligatorios = data.get("obligatorios", [])
        if not isinstance(obligatorios, list):
            obligatorios = []
        referencia = data.get("referencia") or ""
        return {
            "obligatorios": [k for k in obligatorios if k in catalogo_tipo_doc],
            "referencia": referencia.strip() if isinstance(referencia, str) else "",
        }
    except Exception as e:
        print(f"⚠️ extraer_documentos_obligatorios: {e}")
        return {"obligatorios": [], "referencia": ""}


def _motivo_fb(f: dict) -> str:
    """Motivo que el revisor escribió al descartar (opcional), listo para agregar a la línea."""
    return f" — MOTIVO DEL REVISOR: {f['motivo']}" if f.get("motivo") else ""


def _sugerido_fb(f: dict) -> str:
    """Sugerencia original de la IA, si el revisor la corrigió antes de aprobarla."""
    return f" — CORREGIDA POR EL REVISOR; la IA había sugerido: {f['texto_sugerido']}" if f.get("texto_sugerido") else ""


def _descartes_item(feedback: list, clave: str) -> list:
    """Últimas 10 observaciones de este ítem que el revisor descartó en el concurso."""
    return sorted((f for f in feedback if f.get("accion") == "descartada" and f.get("tipo_doc") == clave),
                  key=lambda f: f.get("fecha") or "", reverse=True)[:10]


def _bloque_descartes(feedback: list, clave: str) -> str:
    """Descartes del mismo ítem, para el FINAL del mensaje: en el system, antes de la normativa y los
    documentos, perdían peso y las mismas objeciones volvían en otro proyecto (ene-2027)."""
    descartes = _descartes_item(feedback, clave)
    if not descartes:
        return ""
    lineas = ""
    for f in descartes:
        problema = f"Problema señalado: {f['problema']} — Se pedía: " if f.get("problema") else ""
        lineas += f"  ✗ {problema}{f.get('texto_obs', '')[:300]}{_motivo_fb(f)}\n"
    return (f"\n\n{'═'*60}\nOBJECIONES QUE EL REVISOR YA DESCARTÓ EN ESTE ÍTEM — NO LAS REPITAS\n{'═'*60}\n"
            f"{lineas}{'─'*60}\n"
            f"Son de otros proyectos de este concurso o de una revisión anterior. Antes de responder, compara "
            f"cada observación con esta lista: si plantea la MISMA objeción por el mismo motivo, elimínala, "
            f"aunque cambien las cifras, los nombres o la redacción. Tratar el mismo tema NO basta para "
            f"eliminarla: si el problema de este proyecto es distinto, obsérvalo igual. Si el motivo del "
            f"revisor depende de una circunstancia de ese otro proyecto que aquí no se da, el descarte no "
            f"rige. Nunca omitas por esta lista un documento obligatorio faltante. No menciones esta lista.\n")


def _construir_bloque_feedback(feedback: list, tipo_doc_actual: str) -> str:
    """
    Construye el bloque de aprendizaje basado en decisiones reales de revisores.
    Prioriza feedback del mismo tipo de documento y, dentro de él, el MÁS RECIENTE; max 10
    aprobadas + 10 descartadas.
    """
    if not feedback:
        return ""

    # Mismo tipo_doc primero, luego por fecha más reciente (dos ordenamientos estables)
    feedback_ord = sorted(feedback, key=lambda f: f.get("fecha") or "", reverse=True)
    feedback_ord.sort(key=lambda f: f.get("tipo_doc") != tipo_doc_actual)

    aprobadas = [f for f in feedback_ord if f.get("accion") == "aprobada"][:10]
    # Las del mismo ítem van al final del mensaje (`_bloque_descartes`); acá, las de otros ítems.
    descartadas = [f for f in feedback_ord if f.get("accion") == "descartada"
                   and f.get("tipo_doc") != tipo_doc_actual][:10 - len(_descartes_item(feedback, tipo_doc_actual))]

    if not aprobadas and not descartadas:
        return ""

    bloque = f"\n{'═'*60}\nAPRENDIZAJE DE REVISIONES ANTERIORES EN ESTE CONCURSO\n{'═'*60}\n"
    bloque += "(Decisiones reales de revisores — calibra tu criterio con esto)\n"

    if aprobadas:
        bloque += "\nOBSERVACIONES VALIDADAS POR EL REVISOR (eran correctas, comunícalas al postulante):\n"
        for f in aprobadas:
            tipo = f.get("tipo_doc", "")
            bloque += f"  ✓ [{tipo}] {f.get('texto_obs', '')[:300]}{_sugerido_fb(f)}\n"

        if any(f.get("texto_sugerido") for f in aprobadas):
            bloque += ("En las CORREGIDAS, imita el alcance, el foco y la redacción de la versión del revisor "
                       "(la primera), no los de la sugerencia original.\n")

    if descartadas:
        bloque += "\nOBSERVACIONES DESCARTADAS POR EL REVISOR (no eran relevantes — evita este tipo):\n"
        for f in descartadas:
            tipo = f.get("tipo_doc", "")
            bloque += f"  ✗ [{tipo}] {f.get('texto_obs', '')[:300]}{_motivo_fb(f)}\n"

    return bloque


def _construir_bloque_consultor(consultor: dict) -> str:
    """
    Construye el bloque de aprendizaje POR CONSULTOR. Prefiere el perfil destilado; si no hay,
    arma un resumen compacto del historial de decisiones del consultor (sus fallas recurrentes y
    lo que no conviene observarle). Devuelve "" si el consultor no tiene historia suficiente.
    """
    if not consultor:
        return ""
    nombre = consultor.get("nombre", "")
    perfil = (consultor.get("perfil", "") or "").strip()
    if perfil:
        return (f"\n{'═'*60}\nPERFIL DEL CONSULTOR: {nombre}\n{'═'*60}\n"
                f"Patrones recurrentes de este consultor observados al revisar sus proyectos "
                f"anteriores. Úsalos para revisar más rápido y consistente, SIN dejar de verificar:\n"
                f"{perfil}\n")
    fb = consultor.get("feedback", [])
    if len(fb) < 3:
        return ""   # aún no hay suficiente historia de este consultor
    aprob = [f.get("texto_obs", "") for f in fb if f.get("accion") == "aprobada"][-8:]
    desc  = [f.get("texto_obs", "")[:150] + _motivo_fb(f) for f in fb if f.get("accion") == "descartada"][-8:]
    if not aprob and not desc:
        return ""
    b = (f"\n{'═'*60}\nHISTORIAL DEL CONSULTOR: {nombre}\n{'═'*60}\n"
         f"Decisiones tomadas en proyectos anteriores del MISMO consultor (patrones a considerar):\n")
    if aprob:
        b += "Observaciones que resultaron válidas (fallas recurrentes de este consultor):\n"
        b += "".join(f"  ✓ {t[:150]}\n" for t in aprob)
    if desc:
        b += "Observaciones descartadas (no insistir en estas con este consultor):\n"
        b += "".join(f"  ✗ {t}\n" for t in desc)
    return b


async def consolidar_perfil_consultor(feedback: list, nombre: str) -> str:
    """
    Destila el historial de decisiones de un consultor en un PERFIL breve: su metodología de
    presentación, fortalezas y fallas recurrentes. Usa Haiku (barato). "" si <3 decisiones.
    """
    fb = feedback or []
    if len(fb) < 3:
        return ""
    aprob = [f.get("texto_obs", "") for f in fb if f.get("accion") == "aprobada"][-40:]
    desc  = [f.get("texto_obs", "") + _motivo_fb(f) for f in fb if f.get("accion") == "descartada"][-40:]
    lista = ""
    if aprob:
        lista += "\nOBSERVACIONES VÁLIDAS EN SUS PROYECTOS (fallas recurrentes):\n" + "\n".join(f"- {t}" for t in aprob)
    if desc:
        lista += "\nOBSERVACIONES DESCARTADAS (no eran relevantes):\n" + "\n".join(f"- {t}" for t in desc)

    client = _get_client()
    prompt = f"""A partir de las decisiones reales de un revisor CNR sobre los proyectos del
consultor "{nombre}", destila un PERFIL breve (máximo 8 líneas, viñetas "-") que capture:
- su metodología de presentación y fortalezas típicas,
- sus FALLAS RECURRENTES (qué observar casi siempre en sus proyectos),
- qué NO conviene observarle (lo que el revisor suele descartar).
El objetivo es revisar más rápido y consistente sus proyectos siguientes.
{lista}

Responde SOLO el perfil, en viñetas con "-"."""

    response = await asyncio.to_thread(
        client.messages.create,
        **_kw_haiku(2000),
        messages=[{"role": "user", "content": prompt}],
    )
    _log_uso("Admin · perfil del consultor", response, _modelo_haiku())
    texto = _texto_respuesta(response).strip()
    if not texto:
        print(f"⚠️ consolidar_perfil_consultor '{nombre}': respuesta vacía — stop_reason={response.stop_reason}")
    return texto


async def consolidar_aprendizaje(feedback: list, clave: str, nombre: str) -> str:
    """
    Destila el feedback (decisiones reales de aprobar/descartar) de un eje o ítem en un
    conjunto BREVE de CRITERIOS APRENDIDOS (reglas concretas). Usa Haiku (barato) porque es una
    tarea de resumen. Devuelve el texto de las reglas, o "" si no hay feedback suficiente.
    `clave` es la etiqueta del feedback: el eje_key, o "item_<item_key>" para ítems.
    """
    relevantes = [f for f in (feedback or []) if f.get("tipo_doc") == clave]
    if len(relevantes) < 3:
        return ""   # con muy pocos ejemplos no vale la pena destilar

    aprob = [f.get("texto_obs", "") + _sugerido_fb(f) for f in relevantes if f.get("accion") == "aprobada"][-30:]
    desc  = [f.get("texto_obs", "") + _motivo_fb(f) for f in relevantes if f.get("accion") == "descartada"][-30:]
    lista = ""
    if aprob:
        lista += "\nOBSERVACIONES QUE EL REVISOR VALIDÓ (eran correctas):\n" + "\n".join(f"- {t}" for t in aprob)
    if desc:
        lista += "\nOBSERVACIONES QUE EL REVISOR DESCARTÓ (no eran relevantes):\n" + "\n".join(f"- {t}" for t in desc)

    client = _get_client()
    prompt = f"""A partir de las decisiones reales de un revisor CNR en "{nombre}", destila un
conjunto BREVE de CRITERIOS APRENDIDOS (máximo 8 reglas, una línea cada una) que resuman:
- qué tipo de observaciones SÍ conviene generar (según las que el revisor validó), y
- qué tipo de observaciones NO conviene generar (según las que descartó).
Si hay validadas que el revisor CORRIGIÓ, incluye qué cambió respecto de lo sugerido (alcance, foco, redacción).
Escribe reglas concretas y accionables; NO repitas los ejemplos textualmente.
{lista}

Responde SOLO las reglas, en viñetas con "-"."""

    response = await asyncio.to_thread(
        client.messages.create,
        **_kw_haiku(2000),
        messages=[{"role": "user", "content": prompt}],
    )
    _log_uso("Admin · criterios aprendidos del ítem", response, _modelo_haiku())
    texto = _texto_respuesta(response).strip()
    if not texto:
        print(f"⚠️ consolidar_aprendizaje '{clave}': respuesta vacía — stop_reason={response.stop_reason}")
    return texto


# ─── Consulta libre sobre el expediente ───────────────────────────────────────

async def consultar_expediente(pregunta: str, documentos: list) -> str:
    """
    Responde una pregunta del revisor usando los documentos del expediente
    y la normativa CNR disponible.
    """
    client = _get_client()

    # Construir contexto con texto de todos los documentos analizados. Reparto equitativo del
    # presupuesto entre los documentos con texto + truncado inteligente (inicio + final), en
    # vez de tomar solo el inicio de cada uno (perdía las conclusiones/resultados finales).
    docs_texto = [d for d in documentos
                  if d.get("texto_extraido", "").strip() not in ("", "__PDF_ESCANEADO__")]
    budget = max(3000, 90000 // max(1, len(docs_texto)))
    contexto_docs = ""
    for doc in docs_texto:
        label = doc.get("tipo_doc_label") or doc.get("tipo_doc", "Documento")
        texto = _truncar_inteligente(doc.get("texto_extraido", "").strip(), budget)
        contexto_docs += f"\n\n--- {label} ({doc.get('nombre_original','')}) ---\n{texto}"

    if not contexto_docs:
        return "No hay documentos con texto extraíble en este expediente. Sube los archivos y asegúrate de que tengan contenido legible."

    # dic-2026: los documentos van en un bloque de sistema CACHEADO y la pregunta al final, en
    # el mensaje — antes la pregunta iba ANTES de los documentos, así que cada pregunta nueva
    # sobre el mismo expediente reenviaba ~20k tokens de documentos a precio completo. Ahora las
    # preguntas de seguimiento (dentro de 5 min) los leen de la caché a 0,1×. TTL 5 min (escritura
    # 1,25×) y no 1 h (2×): las consultas llegan en ráfagas, y con una sola pregunta el sobrecosto
    # es mínimo. El de 1 h (SYSTEM_PROMPT) va primero, como exige la API (TTL largo antes que corto).
    contexto_cache = (f"DOCUMENTOS DISPONIBLES EN EL EXPEDIENTE:\n{contexto_docs}\n\n"
                      "Responde la pregunta del revisor de forma clara y fundamentada, citando la "
                      "normativa CNR aplicable cuando corresponda.\nSi la respuesta requiere revisar "
                      "algo que no está en los documentos disponibles, indícalo explícitamente.\n"
                      "Sé directo y práctico — el revisor necesita saber qué hacer con esta información.")
    prompt = f"Un revisor CNR tiene la siguiente consulta sobre este expediente:\n\nPREGUNTA DEL REVISOR:\n{pregunta}"

    response = await asyncio.to_thread(
        client.messages.create,
        model=MODELO_SONNET_TEXTO, **_kw_sonnet(MODELO_SONNET_TEXTO),
        max_tokens=4000,
        system=[
            {"type": "text", "text": SYSTEM_PROMPT, "cache_control": {"type": "ephemeral", "ttl": "1h"}},
            {"type": "text", "text": contexto_cache, "cache_control": {"type": "ephemeral"}},
        ],
        messages=[{"role": "user", "content": prompt}]
    )
    _log_uso("8 · Consulta al expediente", response, MODELO_SONNET_TEXTO)
    texto = _texto_respuesta(response)
    if not texto:
        print(f"⚠️ consultar_expediente: respuesta vacía — stop_reason={response.stop_reason}")
        texto = ("La IA no devolvió respuesta (posible corte). Intenta reformular la "
                 "consulta de forma más breve o vuelve a intentar.")
    return texto


# ── Metodología del CONSULTOR — extracción para la "Memoria de cálculo explicada" ────────────
# Distinto de `_extraer_datos_hidraulicos`/`_extraer_datos_agronomicos` (que sacan NÚMEROS a un
# esquema fijo para alimentar las fórmulas de la app): esto lee el expediente buscando si el
# consultor MUESTRA su propio cálculo (fórmula + valores, tal como los escribió) para cada
# concepto — no solo el resultado final. Es una tarea de comprensión de texto libre (el
# consultor puede llamar "Lámina Bruta a reponer" a lo que la app llama "Db", mostrar el cálculo
# en cualquier orden, o no mostrarlo en absoluto) — más cercana a razonamiento que a extracción
# de datos, por eso usa `MODELO_SONNET_TEXTO` y no Haiku (misma regla de costo del proyecto:
# Haiku solo para "leer texto y devolver JSON estructurado"). Bajo demanda
# (botón en la Memoria de cálculo explicada, ver main.py) — nunca automática, para no sumar
# costo a cada revisión.

CONCEPTOS_METODOLOGIA = [
    ("etc", "ETc — evapotranspiración del cultivo"),
    ("ad", "AD — agua disponible del suelo (no aplica en Goteo, riego de alta frecuencia)"),
    ("dn", "Dn — lámina neta (no aplica en Goteo)"),
    ("fr", "Fr — frecuencia de riego (no aplica en Goteo)"),
    ("db", "Db — demanda bruta DEL CICLO (también puede llamarse \"Lámina Bruta a reponer\", LB, etc.) — NO confundir con la demanda bruta diaria"),
    ("db_diario", "Db diario — demanda bruta DIARIA (ETc/Ef, sin Fr; también \"DA\", \"Etp/Ef\" en algunas planillas CNR) — base de 24 horas, distinta de la Db del ciclo"),
    ("demanda_ls_ha", "Demanda en l/s/ha o módulo de riego"),
    ("superficie_segura", "Superficie de riego segura o factible según el caudal disponible"),
    ("tiempo_riego", "Tiempo de riego por sector o postura"),
    ("n_sectores", "N° de sectores o posturas de riego"),
    ("caudal_operacion", "Caudal de diseño de la red / caudal de operación"),
    ("acumulador_requerido", "Si el diseño requiere o no un acumulador/estanque (caudal de operación vs. disponible)"),
    ("balance_diario", "Balance entre lo que entrega la fuente y lo que exige el diseño en 24 horas"),
    ("dias_necesarios", "Días para completar el ciclo de posturas/sectores vs. la frecuencia de riego"),
    ("volumen_estanque", "Volumen requerido o declarado del acumulador/estanque"),
    ("amt_bombeo", "Altura Manométrica Total y/o caudal de diseño del equipo de bombeo"),
    ("hidraulico_general", "Método usado para calcular pérdida de carga y velocidad en tuberías"),
]

CONCEPTOS_METODOLOGIA_FV = [
    ("fv_demanda_energia", "Energía que requiere la bomba en la temporada de riego (potencia × horas de riego por mes, kWh/año)"),
    ("fv_recurso_solar",   "Recurso/generación solar del predio (Explorador Solar: kWh/kWp·año o irradiación, con inclinación y orientación)"),
    ("fv_kwp",             "Potencia fotovoltaica instalada (kWp) y su justificación (paneles × Wp)"),
    ("fv_generacion_anual","Generación anual estimada del sistema (kWh/año)"),
    ("fv_balance_anual",   "Balance anual: generación FV vs. energía requerida (%P, ITT-02 4.5.1.2)"),
]


async def extraer_metodologia_consultor(docs_grupo: list, sistemas_riego: list = None) -> list:
    """Para cada concepto de `CONCEPTOS_METODOLOGIA`, busca si el expediente MUESTRA la fórmula/
    cálculo del consultor (no solo el resultado).

    `sistemas_riego`: lista con el nombre del sistema de CADA sistema de riego del proyecto (ej.
    ["Goteo", "Aspersión"]); `None` o `[None]` si no se conoce. Devuelve una LISTA de la misma
    longitud, con un dict {"concepto_key": {"formula": str|null, "resultado": str|null}, ...} por
    sistema — ambos null si el concepto no aparece o solo se declara el resultado final sin
    mostrar cómo se obtuvo.

    Es UNA sola llamada aunque el proyecto tenga dos sistemas de riego (ago-2026). Antes el
    informe completo la invocaba una vez por sistema, y como ambos comparten exactamente el mismo
    conjunto de documentos (`_documentos_para_verificacion("hidraulico", ...)`, hasta 120.000
    caracteres ≈ 30.000 tokens), el expediente entero se pagaba dos veces cambiando solo la
    etiqueta del sistema en el prompt: la mitad del costo de ese botón era puro desperdicio. Pedir
    los dos bloques en una respuesta cuesta apenas unos tokens más de salida y ninguno de entrada.

    NUNCA inventa ni reconstruye una fórmula que el consultor no mostró explícitamente — si el
    expediente no la muestra, es tarea del revisor observarlo (un proyecto que solo presenta
    resultados sin memoria de cálculo es, en sí mismo, observable), no de esta función suplirla."""
    sistemas = list(sistemas_riego) if sistemas_riego else [None]
    n = max(1, len(sistemas))
    texto = _texto_grupo_para_extraccion(docs_grupo, max_chars=MAX_CHARS_POR_ITEM.get("diseno_hidraulico", MAX_CHARS_EJE_TOTAL))
    if not texto.strip():
        return [{} for _ in sistemas]
    client = _get_client()
    lista_conceptos = "\n".join(f'- "{k}": {label}' for k, label in CONCEPTOS_METODOLOGIA)
    forma_conceptos = ", ".join(
        f'"{k}": {{"formula": string|null, "resultado": string|null}}' for k, _ in CONCEPTOS_METODOLOGIA)

    if n == 1:
        etiqueta = f' (sistema: {sistemas[0]})' if sistemas[0] else ''
        instr_sistemas = ('\n\nEste proyecto tiene UN solo sistema de riego: responde el array '
                          '"sistemas" con exactamente 1 objeto.')
    else:
        nombres = " y ".join(s or f"Sistema {i+1}" for i, s in enumerate(sistemas))
        etiqueta = ''
        instr_sistemas = (
            f"\n\nEste proyecto tiene {n} SISTEMAS DE RIEGO DISTINTOS ({nombres}), cada uno con "
            f"su propia memoria de cálculo. Los consultores habitualmente presentan el cálculo de "
            f"cada sistema en un bloque separado, con su propio encabezado o título. Identifica "
            f"cada bloque y extrae la metodología de CADA sistema POR SEPARADO — NO mezcles la "
            f"fórmula de un sistema con la del otro. Responde el array \"sistemas\" con "
            f"EXACTAMENTE {n} objetos, en este orden: "
            + ", ".join(f"{i+1}º {s or 'sin nombre'}" for i, s in enumerate(sistemas))
            + ". Si un concepto solo aparece desarrollado para uno de los sistemas, déjalo en "
              "null para el otro en vez de repetir la misma fórmula en ambos.")

    prompt = f"""Estás auditando la memoria de cálculo de un proyecto de riego{etiqueta}.

Para CADA uno de estos conceptos, busca en el expediente si el consultor MUESTRA explícitamente
la fórmula o el desarrollo del cálculo (no solo el número final) — cita el texto tal como aparece
(fórmula + valores sustituidos) y el resultado con su unidad:

{lista_conceptos}
{instr_sistemas}

REGLA ESTRICTA — tres casos posibles:
- El expediente muestra fórmula + desarrollo: rellena "formula" y "resultado".
- El expediente declara solo el resultado sin mostrar cómo se obtuvo: "formula"=null, "resultado"=<el valor declarado con su unidad>.
- El concepto no aparece, no aplica al sistema (ej. AD/Dn/Fr en Goteo y Microaspersión, que son de riego diario), o es imposible determinarlo: "formula"=null, "resultado"=null.
NUNCA reconstruyas ni inventes una fórmula que el consultor no escribió.

Responde SOLO este JSON, sin texto adicional:
{{"sistemas": [{{"conceptos": {{{forma_conceptos}}}}}]}}

EXPEDIENTE:
{texto}"""

    def _stream_final(max_tokens):
        with client.messages.stream(
            model=MODELO_SONNET_TEXTO, **_kw_sonnet(MODELO_SONNET_TEXTO), max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        ) as stream:
            return stream.get_final_message()
    try:
        response = await asyncio.to_thread(_stream_final, 6000 * n)
        content = _texto_respuesta(response)
        if not content.strip() and response.stop_reason == "max_tokens":
            print("⚠️ extraer_metodologia_consultor: respuesta vacía por max_tokens — reintentando con más cupo…")
            response = await asyncio.to_thread(_stream_final, 14000 * n)
            content = _texto_respuesta(response)
        _log_uso(f"5 · Memoria de cálculo · metodología del consultor ({n} sistema{'s' if n > 1 else ''})",
                 response, MODELO_SONNET_TEXTO)
        data = _extraer_json_tolerante(content)
        crudos = data.get("sistemas")
        if not isinstance(crudos, list):
            # Tolerancia al formato de UN solo sistema sin envolver ({"conceptos": {...}}), que es
            # lo que devolvía esta misma función antes del cambio y lo que el modelo puede seguir
            # produciendo si el proyecto tiene un solo sistema.
            crudos = [data] if isinstance(data.get("conceptos"), dict) else []
        salida = []
        for i in range(n):
            item = crudos[i] if i < len(crudos) and isinstance(crudos[i], dict) else {}
            conceptos = item.get("conceptos")
            salida.append(conceptos if isinstance(conceptos, dict) else {})
        return salida
    except Exception as e:
        print(f"⚠️ extraer_metodologia_consultor: {e}")
        return [{} for _ in sistemas]


async def extraer_metodologia_fv(docs_fv: list) -> dict:
    """Extrae la metodología del consultor para el diseño fotovoltaico.
    Igual que extraer_metodologia_consultor pero con CONCEPTOS_METODOLOGIA_FV."""
    texto = _texto_grupo_para_extraccion(docs_fv, max_chars=MAX_CHARS_POR_ITEM.get("diseno_fotovoltaico", 80000))
    if not texto.strip():
        return {}
    client = _get_client()
    lista = "\n".join(f'- "{k}": {label}' for k, label in CONCEPTOS_METODOLOGIA_FV)
    prompt = f"""Estás auditando la memoria de cálculo del SISTEMA FOTOVOLTAICO de un proyecto de riego.

Para CADA uno de estos conceptos, busca si el consultor MUESTRA explícitamente la fórmula o
el desarrollo del cálculo (no solo el número final). Cita el texto tal como aparece en el
expediente — fórmula + valores sustituidos + resultado con unidad:

{lista}

REGLA ESTRICTA — tres casos posibles:
- El expediente muestra fórmula + desarrollo: rellena "formula" y "resultado".
- El expediente declara solo el resultado sin mostrar cómo se obtuvo: "formula"=null, "resultado"=<el valor declarado con su unidad>.
- El concepto no aparece o es imposible determinarlo: "formula"=null, "resultado"=null.
NUNCA reconstruyas ni inventes una fórmula que el consultor no escribió.

Responde SOLO este JSON:
{{"conceptos": {{
{", ".join(f'"{k}": {{"formula": string|null, "resultado": string|null}}' for k, _ in CONCEPTOS_METODOLOGIA_FV)}
}}}}

EXPEDIENTE FV:
{texto}"""

    def _stream(max_tokens):
        with client.messages.stream(
            model=MODELO_SONNET_TEXTO, **_kw_sonnet(MODELO_SONNET_TEXTO), max_tokens=max_tokens,
            messages=[{"role": "user", "content": prompt}],
        ) as s:
            return s.get_final_message()
    try:
        response = await asyncio.to_thread(_stream, 4000)
        content  = _texto_respuesta(response)
        if not content.strip() and response.stop_reason == "max_tokens":
            response = await asyncio.to_thread(_stream, 8000)
            content  = _texto_respuesta(response)
        _log_uso("5 · Memoria de cálculo · metodología fotovoltaica", response, MODELO_SONNET_TEXTO)
        data = _extraer_json_tolerante(content)
        conceptos = data.get("conceptos")
        return conceptos if isinstance(conceptos, dict) else {}
    except Exception as e:
        print(f"⚠️ extraer_metodologia_fv: {e}")
        return {}


# ── Síntesis de la Evaluación del Consultor (Diseño/Superficie/Presupuesto/Planos) ───────────

async def sintetizar_evaluacion_item(etiqueta: str, textos_observaciones: list) -> str:
    """Sintetiza en prosa breve las 'principales falencias' de un grupo de observaciones YA
    APROBADAS por el revisor (nunca inventa: solo resume lo que el revisor ya validó), para la
    sección "Evaluación del Consultor" al final de la revisión por ítems. `etiqueta` es el nombre
    del campo (Diseño/Superficie/Presupuesto/Planos), usado solo para dar contexto al prompt.
    Devuelve texto plano de máximo 250 caracteres, terminado en punto (`_redactar_con_tope`)."""
    if not textos_observaciones:
        return ""
    lista = "\n".join(f"- {t}" for t in textos_observaciones)
    prompt = f"""Estas son las observaciones YA APROBADAS por el revisor sobre "{etiqueta}" en un \
proyecto de riego (Ley 18.450 CNR):

{lista}

Redacta el comentario de evaluación del CONSULTOR para el SEP: en términos generales, qué hizo mal \
en este ámbito. Reglas:
- Una o dos frases cortas, MÁXIMO 220 caracteres con espacios, terminadas en punto final.
- Resume los errores en general, agrupando los parecidos; prioriza los más graves. No enumeres cada \
observación, no cites cifras, normas ni páginas, y no digas cómo corregir.
- Habla de lo que el consultor hizo o dejó de hacer, sin adjetivos ni juicios personales.
- Sin comillas, numeración ni viñetas; no empieces con la palabra "{etiqueta}" ni con "El consultor".

Ejemplo de estilo: "Presenta errores en el cálculo de pérdidas de carga y en la selección de la bomba, \
y no justifica la superficie por sector."

Responde SOLO el texto."""

    try:
        return await _redactar_con_tope(prompt, 250, f"6 · Evaluación del Consultor · {etiqueta}")
    except Exception as e:
        print(f"⚠️ sintetizar_evaluacion_item ({etiqueta}): {e}")
        return ""


# ── Evaluación IA de la respuesta del consultor a una observación (subsanación) ──────────────
# Parte del PROCESO de revisión, que solo termina al aprobar/rechazar el proyecto: la IA ayuda al
# revisor a juzgar si la respuesta del consultor RESUELVE la observación, cruzándola con TODOS los
# antecedentes actuales del proyecto (que ya incluyen cualquier documento nuevo o corregido que el
# consultor haya presentado y el revisor haya vuelto a subir). Es un APOYO: la decisión final
# (marcar resuelta / reiterar) la toma siempre el revisor.

async def _preparar_contexto_evaluacion(documentos: list, item_key: str, ids_extra: set,
                                        ruta_uploads: str, max_img_cuota: int,
                                        nombre_llamador: str, item_override: dict = None) -> tuple:
    """Selecciona y prepara los documentos de contexto para evaluar una respuesta de subsanación
    — código COMPARTIDO entre `evaluar_respuesta_subsanacion` (una observación) y
    `evaluar_respuestas_item` (un lote), antes duplicado entre ambas casi línea por línea (~70
    líneas) — con el riesgo real de que un fix quedara aplicado en una y no en la otra (pasó dos
    veces: el criterio de versiones múltiples y su agrupamiento por día calendario, sep-2026).

    Hace, en orden: (1) filtra `documentos` por los `tipo_docs` del ítem observado, sumando
    `ids_extra` (adjuntos de la(s) respuesta(s), aunque su tipo_doc no sea del ítem), (2) ordena y
    etiqueta versión anterior/reciente por día calendario (`_etiquetar_versiones_docs`), (3)
    separa texto vs imagen con el mismo criterio que `_analizar_grupo`, (4) arma el texto de
    contexto con presupuesto adaptativo de caracteres, (5) renderiza hasta `max_img_cuota`
    imágenes (repartidas entre documentos) y arma la nota que las presenta en el prompt.

    Devuelve (item, nombre_item, contexto_docs, imagenes_por_doc, nota_imagenes) — NO arma el
    prompt final ni decide cacheo: eso varía entre los dos llamadores (la versión individual
    cachea el bloque de antecedentes cuando conviene — ver `cachear_antecedentes` ahí —, la de
    lote nunca porque ya es una sola llamada)."""
    # `item_override`: ítem de Modificaciones (ITEMS_MODIFICACION), que no está en ITEMS_SEP — mismo
    # mecanismo que `analizar_item()`. "mod_coherencia" lleva tipo_docs=[] y cae a "todos".
    item = item_override if item_override is not None else ITEMS_SEP.get(item_key)
    if item and item_key != "coherencia" and item.get("tipo_docs"):
        tipos = set(item["tipo_docs"])
        docs_grupo = [d for d in documentos if d.get("tipo_doc") in tipos]
        # Documentos de REFERENCIA (Modificaciones, nov-2026): el original contra el que se compara.
        # Solo se agregan si el ítem tiene sus propios documentos — por sí solos no justifican
        # revisar nada. Van rotulados con su tipo ("Plano original", "Presupuesto original").
        tipos_ref = set(item.get("tipos_docs_referencia") or [])
        if tipos_ref and docs_grupo:
            docs_grupo = docs_grupo + [d for d in documentos if d.get("tipo_doc") in tipos_ref]
    else:
        docs_grupo = list(documentos)
    if ids_extra:
        ya = {d.get("id") for d in docs_grupo}
        docs_grupo = docs_grupo + [d for d in documentos
                                   if d.get("id") in ids_extra and d.get("id") not in ya]

    # Ordena por fecha de subida y etiqueta versión anterior/reciente agrupando por día calendario
    # (dos documentos del mismo tipo subidos el mismo día son complementarios, no versiones
    # sucesivas) — ver `_etiquetar_versiones_docs`.
    docs_grupo = _etiquetar_versiones_docs(docs_grupo)

    # Separar texto vs imagen — MISMO criterio que `_analizar_grupo`: un documento va a imagen si
    # es un PDF escaneado o tiene muy poco texto extraíble, o si su tipo está SIEMPRE en visión
    # (TIPOS_SIEMPRE_VISION: planos + pruebas de bombeo), aunque tenga texto — ese texto se suma
    # igual (cotas/rótulos), la imagen aporta lo que el texto no puede (trazado, tablas/gráficos
    # incrustados como imagen).
    import os as _os
    docs_texto = []
    docs_imagen = []   # (doc, filepath)
    for d in docs_grupo:
        t = d.get("texto_extraido", "").strip()
        es_imagen = (t == "__PDF_ESCANEADO__" or len(t) < MIN_CHARS_TEXTO)
        es_siempre_vision = d.get("tipo_doc") in TIPOS_SIEMPRE_VISION
        fp = _os.path.join(ruta_uploads, d.get("filename", "")) if ruta_uploads else ""
        pdf_disponible = (fp and d.get("filename", "").lower().endswith(".pdf")
                          and _os.path.exists(fp))
        if pdf_disponible and (es_imagen or es_siempre_vision):
            docs_imagen.append((d, fp))
            if es_imagen:
                continue
        if t not in ("", "__PDF_ESCANEADO__"):
            docs_texto.append(d)

    # Presupuesto de caracteres: el MISMO que usó el análisis original de este ítem
    # (MAX_CHARS_POR_ITEM), con tope 80.000. Antes eran 80.000 fijos para todos los ítems — más
    # contexto del que había visto la propia revisión que generó la observación (45.000 en 12 de
    # los 19 ítems), así que era gasto sin ninguna ganancia de criterio: la observación se juzga
    # contra los mismos antecedentes con los que se originó. En los ítems densos (presupuesto,
    # coherencia, etc., 120.000) el tope de 80.000 manda igual que antes, sin cambio.
    max_chars_ctx = min(80000, MAX_CHARS_POR_ITEM.get(item_key, MAX_CHARS_EJE_TOTAL))
    contexto_docs = _texto_grupo_para_extraccion(docs_texto, max_chars=max_chars_ctx)

    # Renderizar imágenes, con tope reducido y sin cuadrantes ampliados. Cuota fija por documento
    # para que el primero no consuma todo el tope si hay varios.
    imagenes_por_doc = []   # (label, nombre_original, [(etiqueta, b64), ...])
    if docs_imagen:
        from extractor import render_pdf_as_images
        cuota_por_doc = max(1, max_img_cuota // len(docs_imagen))
        restante = max_img_cuota
        for d, fp in docs_imagen:
            if restante <= 0:
                break
            cuota_doc = min(cuota_por_doc, restante)
            try:
                pags = min(cuota_doc, MAX_PAGINAS_POR_TIPO.get(d.get("tipo_doc"), 3))
                crudas = await asyncio.to_thread(render_pdf_as_images, fp, max_pages=pags)
                imgs = [(f"página {i+1}", b64) for i, b64 in enumerate(crudas)]
            except Exception as e:
                print(f"⚠️ {nombre_llamador}: error renderizando imagen de "
                      f"'{d.get('nombre_original','')}': {e}")
                imgs = []
            if imgs:
                label = d.get("tipo_doc_label") or d.get("tipo_doc", "")
                imagenes_por_doc.append((label, d.get("nombre_original", ""), imgs))
                restante -= len(imgs)

    nombre_item = item["nombre"] if item else item_key

    nota_imagenes = ""
    if imagenes_por_doc:
        nombres_img = ", ".join(f"{lbl} ({nom})" for lbl, nom, _ in imagenes_por_doc)
        nota_imagenes = (f"\n\nADEMÁS, al final se adjuntan como IMÁGENES estos documentos "
                         f"(planos, pruebas de bombeo o escaneados) — analízalos visualmente: "
                         f"{nombres_img}. Lee SOLO lo efectivamente anotado/rotulado en la "
                         f"imagen (diámetros, cotas, valores de tablas, forma de curvas o "
                         f"gráficos); nunca midas a escala ni estimes a ojo.")

    return item, nombre_item, contexto_docs, imagenes_por_doc, nota_imagenes


def _bloques_contenido_con_imagenes(prompt: str, imagenes_por_doc: list) -> list:
    """Arma `content_blocks` (texto del prompt + imágenes de los documentos escaneados/planos/
    pruebas de bombeo) — mismo formato que espera la API de Anthropic, compartido entre
    `evaluar_respuesta_subsanacion` y `evaluar_respuestas_item`."""
    content_blocks = [{"type": "text", "text": prompt}]
    for label, nombre_img, imgs in imagenes_por_doc:
        content_blocks.append({"type": "text",
                               "text": f"\n═══ IMÁGENES: {label} ({nombre_img}) ═══"})
        for etiqueta, b64 in imgs:
            content_blocks.append({"type": "text", "text": f"[{etiqueta}]"})
            content_blocks.append({"type": "image",
                                   "source": {"type": "base64", "media_type": "image/jpeg",
                                              "data": b64}})
    return content_blocks


async def evaluar_respuesta_subsanacion(observacion_texto: str, referencia: str,
                                        respuesta_consultor: str, item_key: str,
                                        documentos: list, resumen: dict = None,
                                        bases_texto: str = "", concurso_id: str = "",
                                        doc_ids_extra: list = None,
                                        n_obs_item: int = 1,
                                        ruta_uploads: str = None,
                                        item_override: dict = None, criterios: str = "") -> dict:
    """Devuelve {"recomendacion": "resuelta"|"no_resuelta"|"", "fundamento": "..."}.

    `item_override`: dict del ítem para Modificaciones (ITEMS_MODIFICACION[key]); sin él se busca
    `item_key` en ITEMS_SEP (Revisión normal).

    `doc_ids_extra`: IDs de documentos que el consultor adjuntó junto a ESTA respuesta (ej. una
    nueva prueba de bombeo). Se incluyen SIEMPRE en el contexto, aunque su tipo_doc no pertenezca
    al ítem observado — si no, un respaldo clasificado bajo otro tipo quedaría invisible para la
    evaluación.

    `n_obs_item`: cuántas observaciones aprobadas tiene ESE ítem en el proyecto. Solo decide si
    los antecedentes de TEXTO viajan cacheados o frescos (ver más abajo) — no cambia en nada el
    contenido que lee la IA ni el criterio de evaluación.

    `ruta_uploads`: carpeta física de los archivos del proyecto, para renderizar a imagen los
    documentos escaneados/planos/pruebas de bombeo (bug real reportado sep-2026: esta evaluación
    era 100% texto y EXCLUÍA por completo los documentos escaneados de su contexto — si lo que el
    consultor corrigió estaba en un plano o una foto, la IA decía "no se agregó" sin haberlo visto
    nunca). Mismo criterio de "necesita visión" que `_analizar_grupo`, pero con cuota reducida
    (MAX_IMG_SUBSANACION) y sin cuadrantes ampliados — acá se verifica un punto puntual, no se
    revisa el ítem completo. Sonnet 5 (visión) solo se usa si de verdad hay un documento así de
    por medio; el resto de los casos se queda en Sonnet 4.6/texto, más barato. Sin `ruta_uploads`
    (o si el archivo no está disponible), se sigue evaluando solo con lo que haya de texto, como
    antes."""
    if not (respuesta_consultor or "").strip():
        return {"recomendacion": "", "fundamento": "No hay respuesta del consultor para evaluar."}

    client = _get_client()

    item, nombre_item, contexto_docs, imagenes_por_doc, nota_imagenes = \
        await _preparar_contexto_evaluacion(
            documentos, item_key, set(doc_ids_extra or []), ruta_uploads,
            MAX_IMG_SUBSANACION, "evaluar_respuesta_subsanacion", item_override)

    bloque_resumen = _construir_bloque_resumen(resumen)
    system_con_cache = [{"type": "text", "text": SYSTEM_PROMPT,
                         "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
    bloque_bases = _construir_bloque_bases(bases_texto, concurso_id)
    if bloque_bases.strip():
        system_con_cache.append({"type": "text", "text": bloque_bases,
                                 "cache_control": {"type": "ephemeral", "ttl": "1h"}})

    # Los antecedentes de TEXTO son IDÉNTICOS para todas las observaciones de ese mismo ítem, así
    # que si hay varias que evaluar conviene cachearlos (se leen a 0,1× en vez de pagarse frescos
    # una vez por observación). No se cachea siempre porque escribir la caché cuesta 2× (TTL 1h):
    # con 1 o 2 evaluaciones saldría igual o más caro que mandarlo fresco — el punto de equilibrio
    # está sobre 2 lecturas, de ahí el umbral de 3. `n_obs_item` lo calcula main.py contando las
    # observaciones aprobadas de este mismo ítem en el proyecto. Las IMÁGENES nunca se cachean acá
    # — son adjuntos puntuales de esta respuesta/ronda, no antecedentes estables del ítem.
    cachear_antecedentes = (n_obs_item or 1) >= 3 and bool(contexto_docs.strip())
    if cachear_antecedentes:
        system_con_cache.append({
            "type": "text",
            "text": f"\nANTECEDENTES ACTUALES DEL ÍTEM EN REVISIÓN:\n{contexto_docs}",
            "cache_control": {"type": "ephemeral", "ttl": "1h"}})

    if cachear_antecedentes:
        seccion_antecedentes = ('(Se adjuntan más arriba, en el bloque "ANTECEDENTES ACTUALES '
                                 'DEL ÍTEM EN REVISIÓN".)')
    elif contexto_docs.strip():
        seccion_antecedentes = contexto_docs
    elif imagenes_por_doc:
        seccion_antecedentes = ("(Sin antecedentes con texto extraíble — se adjuntan documentos "
                                 "como imágenes más abajo.)")
    else:
        seccion_antecedentes = "(No hay antecedentes con texto extraíble para este ítem.)"

    prompt = f"""{bloque_resumen}
Estás revisando la RESPUESTA del consultor a una observación de un proyecto CNR (Ley 18.450).
Determina si la respuesta RESUELVE la observación, evaluando los antecedentes del expediente.

OBSERVACIÓN ORIGINAL (ítem: {nombre_item}):
{observacion_texto}
{f'Referencia citada: {referencia}' if referencia else ''}

RESPUESTA DEL CONSULTOR (transcrita por el revisor):
{respuesta_consultor.strip()}

ANTECEDENTES ACTUALES DEL ÍTEM:
{seccion_antecedentes}{nota_imagenes}

CRITERIOS:
- "resuelta": la respuesta aporta lo que faltaba, corrige lo observado o aclara satisfactoriamente
  el punto, de forma verificable en los antecedentes.
- "no_resuelta": no resuelve, resuelve solo parcialmente, o no aporta evidencia suficiente. Si
  resuelve a medias, es "no_resuelta" y explica qué falta.
- VERIFICACIÓN TÉCNICA REAL, NO SOLO PRESENCIA: no des por resuelta una observación solo porque
  el documento reemplazado "toque" el punto o incluya un valor nuevo. Verifica en los
  antecedentes que ese valor/fórmula/resultado sea correcto y consistente con el resto del
  diseño (unidades, relaciones entre variables — ej. si cambió un caudal, que el resto de los
  cálculos que dependen de él se hayan actualizado en consecuencia; que las fórmulas usadas sean
  las correctas para el método declarado). Si detectas una inconsistencia NUEVA en la versión
  corregida — aunque no sea exactamente lo que pedía la observación original —, es "no_resuelta"
  y explica el error encontrado: el objetivo es que el diseño final quede técnicamente correcto,
  no solo que el documento haya cambiado.
- NO TE QUEDES SOLO EN EL PUNTO CITADO: la observación señala un punto puntual, pero el mismo
  error puede repetirse en otra parte del documento de respuesta (otra línea, página, cuadro o
  sección que no es la citada textualmente). Si el punto exacto que cita la observación quedó
  corregido pero el mismo error persiste en otra parte del mismo documento, es "no_resuelta" —
  indica en el fundamento dónde sigue el error, no solo que el punto citado está bien.
- VERSIONES MÚLTIPLES: el expediente NUNCA elimina documentos — conserva TODAS las versiones
  para mantener el historial y permitir comparar cambios. Los documentos del mismo tipo llevan
  una etiqueta entre corchetes que indica su presentación: "[versión más reciente]" es la
  vigente; "[presentación N de M — versión anterior]" quedó reemplazada por una presentación
  posterior. Documentos del mismo tipo SIN esa etiqueta, o etiquetados con el mismo número de
  presentación, fueron subidos el mismo día y son COMPLEMENTARIOS entre sí (ej. una Memoria y su
  Anexo de la misma entrega) — ninguno reemplaza al otro, úsalos en conjunto. NO concluyas
  "no_resuelta" solo porque una presentación anterior con el problema observado siga presente en
  el expediente; evalúa únicamente si la presentación más reciente subsana el punto.
Aplica el criterio de ingeniero (ante la duda razonable, no exijas de más), pero exige respaldo
REAL: no des por resuelto un punto solo porque el consultor afirme haberlo hecho, si eso no se
refleja en los antecedentes.

FORMATO DE "fundamento" — DOS PÁRRAFOS, separados por un salto de línea en blanco:

1º párrafo — ANÁLISIS DEL CASO: qué dice la observación original, qué respondió el consultor, y
  por qué eso resuelve o no resuelve el punto (citando la norma/base si aplica). Puede incluir
  el detalle técnico/numérico que sustenta la conclusión — APUNTA A 350 caracteres como máximo.

2º párrafo — PROPUESTA DE OBSERVACIÓN: breve y directa. Si "no_resuelta", termina SIEMPRE con una
  instrucción explícita al consultor, la más pertinente al caso (ej. "Se reitera observación.",
  "Debe aclarar.", "Debe presentar nuevos antecedentes.", "Debe justificar.", u otra equivalente
  si ninguna calza bien). Si "resuelta", una frase breve de cierre basta, sin forzar un mandato.

Responde SOLO este JSON, sin texto adicional:
{{"recomendacion": "resuelta"|"no_resuelta", "fundamento": "párrafo de análisis + salto de línea + párrafo de propuesta (ver formato arriba)"}}"""

    # Contenido: texto + imágenes de los documentos escaneados/planos/pruebas de bombeo.
    content_blocks = _bloques_contenido_con_imagenes(prompt, imagenes_por_doc)
    if criterios.strip():
        content_blocks.append({"type": "text", "text": _bloque_criterios_revisor(criterios)
                               + "\nAhora evalúa y responde SOLO el JSON pedido."})

    # Sonnet 5 (visión) SOLO si de verdad hay un documento escaneado/plano/prueba de bombeo de
    # por medio — el resto de los casos (la gran mayoría) se queda en Sonnet 4.6/texto, más
    # barato. Mismo criterio que `_analizar_grupo`.
    hay_imagenes = any(b.get("type") == "image" for b in content_blocks)
    modelo_analisis = MODELO_SONNET if hay_imagenes else MODELO_SONNET_TEXTO

    def _stream_final(max_tokens):
        with client.messages.stream(
            model=modelo_analisis, **_kw_sonnet(modelo_analisis), max_tokens=max_tokens, system=system_con_cache,
            messages=[{"role": "user", "content": content_blocks}]
        ) as stream:
            return stream.get_final_message()

    async def _llamar(max_tokens):
        return await asyncio.to_thread(_stream_final, max_tokens)

    # Con imágenes (Sonnet 5 — plano/escaneado/prueba de bombeo de por medio) se parte de
    # MAX_TOKENS_SONNET, igual que `_analizar_grupo`: el modelo gasta cupo en "thinking" antes
    # de escribir el fundamento, y con un plano de por medio ese gasto puede agotar un cupo
    # chico igual que analizar el ítem completo. Reintento con más cupo si de todas formas se
    # corta — bug real reportado oct-2026 ("La IA no devolvió una evaluación clara").
    max_tokens_base = MAX_TOKENS_SONNET if hay_imagenes else 2500
    try:
        response = await _llamar(max_tokens_base)
    except Exception as e:
        print(f"⚠️ evaluar_respuesta_subsanacion: {e}")
        return {"recomendacion": "", "fundamento": f"No se pudo evaluar con IA: {e}"}

    content = _texto_respuesta(response)
    if not content.strip() and response.stop_reason == "max_tokens":
        print(f"⚠️ evaluar_respuesta_subsanacion: respuesta vacía por max_tokens "
              f"({max_tokens_base}) — reintentando con más cupo…")
        try:
            response = await _llamar(max_tokens_base + 8000)
            content = _texto_respuesta(response)
        except Exception as e:
            print(f"⚠️ evaluar_respuesta_subsanacion (reintento): {e}")

    _log_uso(f"9 · Respuesta del consultor · '{nombre_item}'", response, modelo_analisis)
    data = _extraer_json_tolerante(content)
    rec = data.get("recomendacion", "")
    if rec not in ("resuelta", "no_resuelta"):
        rec = ""
    fund = (data.get("fundamento", "") or "").strip()
    if not rec and not fund:
        print(f"⚠️ evaluar_respuesta_subsanacion: respuesta vacía — stop_reason={response.stop_reason}, "
              f"content_len={len(content)}")
        fund = "La IA no devolvió una evaluación clara. Revísalo manualmente."
    return {"recomendacion": rec, "fundamento": fund}


# Ítems donde las observaciones del mismo ítem casi nunca son independientes entre sí — son
# facetas de UN mismo rediseño (ej. un caudal recalculado cambia CDT, potencia de bomba y
# diámetro a la vez), así que evaluarlas una por una con `evaluar_respuesta_subsanacion` puede
# dar veredictos inconsistentes sobre el mismo cambio de fondo. `evaluar_respuestas_item` las
# evalúa todas juntas, en una sola llamada, contra los mismos antecedentes. Sep-2026, pedido del
# usuario. Función NUEVA e independiente — no toca `evaluar_respuesta_subsanacion`, que sigue
# siendo el camino normal para el resto de los ítems.
ITEMS_EVALUACION_CONJUNTA = {"diseno_hidraulico", "diseno_fotovoltaico"}

# Cuota de imágenes para `evaluar_respuestas_item` — más alta que MAX_IMG_SUBSANACION porque acá
# UNA sola llamada cubre varias observaciones del ítem a la vez (antes eran N llamadas, cada una
# con su propia cuota de 6); no hace falta N×6, pero sí algo más que 6 para no quedar más corta
# que la suma de lo que veían las llamadas individuales que reemplaza.
MAX_IMG_EVAL_ITEM = 10


async def evaluar_respuestas_item(observaciones: list, item_key: str, documentos: list,
                                  resumen: dict = None, bases_texto: str = "",
                                  concurso_id: str = "", ruta_uploads: str = None,
                                  criterios: str = "") -> dict:
    """Evalúa TODAS las observaciones de un mismo ítem en una sola llamada a la IA, contra los
    mismos antecedentes — pensada para ítems donde las observaciones no son independientes
    (`ITEMS_EVALUACION_CONJUNTA`: hoy Diseño Hidráulico y Diseño Fotovoltaico). Reutiliza el
    mismo criterio de selección/orden/versión de documentos e imágenes que
    `evaluar_respuesta_subsanacion`, pero UNA vez para todas las observaciones en vez de una vez
    por observación.

    `observaciones`: lista de {"obs_id", "texto", "referencia", "respuesta_consultor",
    "doc_ids_extra"}. Las que no traigan `respuesta_consultor` con contenido se excluyen antes de
    llamar a la IA (mismo criterio que la versión individual: sin respuesta no hay nada que
    evaluar).

    Devuelve {obs_id: {"recomendacion": "resuelta"|"no_resuelta"|"", "fundamento": "..."}} — una
    entrada por cada observación recibida (incluidas las excluidas, con fundamento explicando
    por qué no se evaluó), para que el llamador pueda mapear 1:1 sin lógica adicional."""
    pendientes = [o for o in observaciones if (o.get("respuesta_consultor") or "").strip()]
    resultado = {o.get("obs_id"): {"recomendacion": "", "fundamento":
                 "No hay respuesta del consultor para evaluar."} for o in observaciones}
    if not pendientes:
        return resultado

    client = _get_client()

    # Adjuntos de CUALQUIERA de las respuestas del lote — es el mismo ítem/rediseño, así que
    # todos los respaldos entran al mismo contexto compartido.
    ids_extra = set()
    for o in pendientes:
        ids_extra.update(o.get("doc_ids_extra") or [])

    item, nombre_item, contexto_docs, imagenes_por_doc, nota_imagenes = \
        await _preparar_contexto_evaluacion(
            documentos, item_key, ids_extra, ruta_uploads,
            MAX_IMG_EVAL_ITEM, "evaluar_respuestas_item")

    bloque_resumen = _construir_bloque_resumen(resumen)
    system_con_cache = [{"type": "text", "text": SYSTEM_PROMPT,
                         "cache_control": {"type": "ephemeral", "ttl": "1h"}}]
    bloque_bases = _construir_bloque_bases(bases_texto, concurso_id)
    if bloque_bases.strip():
        system_con_cache.append({"type": "text", "text": bloque_bases,
                                 "cache_control": {"type": "ephemeral", "ttl": "1h"}})

    seccion_antecedentes = contexto_docs.strip() or (
        "(Sin antecedentes con texto extraíble — se adjuntan documentos como imágenes más abajo.)"
        if imagenes_por_doc else "(No hay antecedentes con texto extraíble para este ítem.)")

    bloque_obs = []
    for i, o in enumerate(pendientes, 1):
        ref = f"\nReferencia citada: {o['referencia']}" if o.get("referencia") else ""
        bloque_obs.append(
            f"### Observación {i} (obs_id: {o['obs_id']})\n{o.get('texto', '')}{ref}\n"
            f"Respuesta del consultor (transcrita por el revisor):\n"
            f"{o['respuesta_consultor'].strip()}")
    texto_obs = "\n\n".join(bloque_obs)

    prompt = f"""{bloque_resumen}
Estás revisando las RESPUESTAS del consultor a un GRUPO de observaciones del mismo ítem de un
proyecto CNR (Ley 18.450). Las observaciones de este ítem NO son independientes entre sí: suelen
ser facetas de un mismo rediseño (ej. un caudal recalculado cambia a la vez la CDT, la potencia
de bomba y el diámetro de tubería). Evalúa cada una CONSIDERANDO el conjunto — un mismo documento
o cambio puede resolver varias a la vez, o dejar una a medias mientras resuelve otra.

ÍTEM: {nombre_item}

OBSERVACIONES Y RESPUESTAS ({len(pendientes)}):
{texto_obs}

ANTECEDENTES ACTUALES DEL ÍTEM:
{seccion_antecedentes}{nota_imagenes}

CRITERIOS (aplican a cada observación por separado, pero razonando sobre el conjunto):
- "resuelta": la respuesta aporta lo que faltaba, corrige lo observado o aclara satisfactoriamente
  el punto, de forma verificable en los antecedentes.
- "no_resuelta": no resuelve, resuelve solo parcialmente, o no aporta evidencia suficiente. Si
  resuelve a medias, es "no_resuelta" y explica qué falta.
- VERIFICACIÓN TÉCNICA REAL, NO SOLO PRESENCIA: no des por resuelta una observación solo porque
  el documento reemplazado "toque" el punto o incluya un valor nuevo. Verifica en los
  antecedentes que ese valor/fórmula/resultado sea correcto y consistente con el resto del
  diseño (unidades, relaciones entre variables — ej. si cambió un caudal, que el resto de los
  cálculos que dependen de él se hayan actualizado en consecuencia; que las fórmulas usadas sean
  las correctas para el método declarado). Como estás viendo VARIAS observaciones del mismo
  ítem a la vez, esto es especialmente relevante: un cambio que resuelve una observación puede
  dejar otra parte del diseño inconsistente — revísalo explícitamente. Si detectas una
  inconsistencia NUEVA en la versión corregida — aunque no sea exactamente lo que pedía la
  observación original —, es "no_resuelta" y explica el error encontrado: el objetivo es que el
  diseño final quede técnicamente correcto, no solo que el documento haya cambiado.
- NO TE QUEDES SOLO EN EL PUNTO CITADO: la observación señala un punto puntual, pero el mismo
  error puede repetirse en otra parte del documento de respuesta (otra línea, página, cuadro o
  sección que no es la citada textualmente). Si el punto exacto que cita la observación quedó
  corregido pero el mismo error persiste en otra parte del mismo documento, es "no_resuelta" —
  indica en el fundamento dónde sigue el error, no solo que el punto citado está bien.
- VERSIONES MÚLTIPLES: el expediente NUNCA elimina documentos — conserva TODAS las versiones
  para mantener el historial y permitir comparar cambios. Los documentos del mismo tipo llevan
  una etiqueta entre corchetes que indica su presentación: "[versión más reciente]" es la
  vigente; "[presentación N de M — versión anterior]" quedó reemplazada por una presentación
  posterior. Documentos del mismo tipo SIN esa etiqueta, o etiquetados con el mismo número de
  presentación, fueron subidos el mismo día y son COMPLEMENTARIOS entre sí (ej. una Memoria y su
  Anexo de la misma entrega) — ninguno reemplaza al otro, úsalos en conjunto. NO concluyas
  "no_resuelta" solo porque una presentación anterior con el problema observado siga presente en
  el expediente; evalúa únicamente si la presentación más reciente subsana el punto.
Aplica el criterio de ingeniero (ante la duda razonable, no exijas de más), pero exige respaldo
REAL: no des por resuelto un punto solo porque el consultor afirme haberlo hecho, si eso no se
refleja en los antecedentes.

FORMATO de cada "fundamento" — DOS PÁRRAFOS, separados por un salto de línea en blanco:

1º párrafo — ANÁLISIS DEL CASO: qué dice la observación original, qué respondió el consultor, y
  por qué eso resuelve o no resuelve el punto (citando la norma/base si aplica). Puede incluir
  el detalle técnico/numérico que sustenta la conclusión — APUNTA A 350 caracteres como máximo.

2º párrafo — PROPUESTA DE OBSERVACIÓN: breve y directa. Si "no_resuelta", termina SIEMPRE con una
  instrucción explícita al consultor, la más pertinente al caso (ej. "Se reitera observación.",
  "Debe aclarar.", "Debe presentar nuevos antecedentes.", "Debe justificar.", u otra equivalente
  si ninguna calza bien). Si "resuelta", una frase breve de cierre basta, sin forzar un mandato.

Responde SOLO este JSON, sin texto adicional, con una entrada por cada observación (mismo orden,
usa el obs_id tal cual aparece arriba):
{{"evaluaciones": [{{"obs_id": "...", "recomendacion": "resuelta"|"no_resuelta", "fundamento": "párrafo de análisis + salto de línea + párrafo de propuesta (ver formato arriba)"}}]}}"""

    content_blocks = _bloques_contenido_con_imagenes(prompt, imagenes_por_doc)
    if criterios.strip():
        content_blocks.append({"type": "text", "text": _bloque_criterios_revisor(criterios)
                               + "\nAhora evalúa y responde SOLO el JSON pedido."})

    hay_imagenes = any(b.get("type") == "image" for b in content_blocks)
    modelo_analisis = MODELO_SONNET if hay_imagenes else MODELO_SONNET_TEXTO
    # Tope de salida proporcional al N° de observaciones del lote (cada fundamento son 2-4
    # líneas). Con imágenes (Sonnet 5 — el caso típico de Hidráulico/Fotovoltaico: planos,
    # pruebas de bombeo) se parte de MAX_TOKENS_SONNET como piso, igual que `_analizar_grupo`:
    # razonar en conjunto sobre varias observaciones gasta cupo en "thinking" antes de escribir
    # el JSON, y sin este piso el array se cortaba a mitad — cada observación después del corte
    # quedaba sin entrada ("La IA no devolvió una evaluación clara para esta observación"), con
    # mayor frecuencia cuantas más observaciones tenía el lote (bug real reportado oct-2026).
    piso = MAX_TOKENS_SONNET if hay_imagenes else 3000
    max_tokens = min(24000, piso + 500 * len(pendientes))

    def _stream_final(max_tokens):
        with client.messages.stream(
            model=modelo_analisis, **_kw_sonnet(modelo_analisis), max_tokens=max_tokens, system=system_con_cache,
            messages=[{"role": "user", "content": content_blocks}]
        ) as stream:
            return stream.get_final_message()

    async def _llamar(max_tokens):
        return await asyncio.to_thread(_stream_final, max_tokens)

    try:
        response = await _llamar(max_tokens)
    except Exception as e:
        print(f"⚠️ evaluar_respuestas_item: {e}")
        for o in pendientes:
            resultado[o["obs_id"]] = {"recomendacion": "",
                                      "fundamento": f"No se pudo evaluar con IA: {e}"}
        return resultado

    content = _texto_respuesta(response)
    if not content.strip() and response.stop_reason == "max_tokens":
        print(f"⚠️ evaluar_respuestas_item: respuesta vacía por max_tokens ({max_tokens}) — "
              f"reintentando con más cupo…")
        try:
            response = await _llamar(min(32000, max_tokens + 8000))
            content = _texto_respuesta(response)
        except Exception as e:
            print(f"⚠️ evaluar_respuestas_item (reintento): {e}")

    _log_uso(f"9 · Respuestas del ítem (conjunto) · '{nombre_item}'", response, modelo_analisis)
    data = _extraer_json_tolerante(content)
    evaluaciones = data.get("evaluaciones", []) if isinstance(data, dict) else []
    por_id = {str(e.get("obs_id", "")): e for e in evaluaciones if isinstance(e, dict)}
    faltantes = [o["obs_id"] for o in pendientes if str(o["obs_id"]) not in por_id]
    if faltantes:
        print(f"⚠️ evaluar_respuestas_item: {len(faltantes)}/{len(pendientes)} observaciones sin "
              f"evaluación — stop_reason={response.stop_reason}, content_len={len(content)}, "
              f"obs_ids={faltantes}")
    for o in pendientes:
        e = por_id.get(str(o["obs_id"]))
        if not e:
            resultado[o["obs_id"]] = {"recomendacion": "",
                                      "fundamento": "La IA no devolvió una evaluación clara para "
                                                    "esta observación. Revísala manualmente."}
            continue
        rec = e.get("recomendacion", "")
        if rec not in ("resuelta", "no_resuelta"):
            rec = ""
        fund = (e.get("fundamento", "") or "").strip()
        if not rec and not fund:
            fund = "La IA no devolvió una evaluación clara. Revísalo manualmente."
        resultado[o["obs_id"]] = {"recomendacion": rec, "fundamento": fund}
    return resultado
