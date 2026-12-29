"""
Fórmulas de ingeniería de riego (hidráulica, agronómica y fotovoltaica), portadas del
Diseñador de Riego (misma fuente normativa: Manuales e Instructivos CNR en Drive —
Hazen-Williams, cadena de demanda agronómica ETo→ETc→AD→Dn→Fr→Db, dimensionamiento FV).

Se usan para RECALCULAR de forma determinística lo que el consultor declaró en el expediente,
y comparar — en vez de que la IA intente hacer la matemática de memoria a partir de texto
libre. Funciones puras, sin dependencias externas.
"""
import math
import unicodedata


# ── Hidráulica: Hazen-Williams ──────────────────────────────────────────────

# Coeficiente C de Hazen-Williams por material (mismo criterio del Diseñador de Riego)
C_HAZEN_WILLIAMS = {
    "aluminio": 140,
    "pvc": 150,
    "pe": 120,
    "pead": 120,
    "polietileno": 120,
}

VELOCIDAD_MIN_RECOMENDADA = 0.5   # m/s — bajo esto, riesgo de sedimentación
VELOCIDAD_MAX_RECOMENDADA = 2.0   # m/s — sobre esto, golpe de ariete / pérdidas excesivas

# Catálogo de tuberías comerciales — MISMOS datos que usa el Diseñador de Riego (array `TUBOS`
# por defecto en static/disenador_riego_v140.html), portado tal cual para que el Chequeo
# Hidráulico use el diámetro INTERIOR real en Hazen-Williams en vez del diámetro comercial/
# exterior que suele venir en la memoria. El espesor de pared NO es un único valor por
# diámetro+material — depende también de la clase de presión (PN/SDR), por eso esto es un
# catálogo de productos (el revisor elige el que corresponda), no una resta genérica que
# asumiera una clase por defecto.
#
# PVC 32/40/50mm (ago-2026, pedido por el usuario — no estaban ni en este catálogo ni en el del
# Diseñador): dint = dext − 2×e_mín, con e_mín de la Ficha Técnica "Tubería Hidráulica de PVC"
# de Tigre Chile (Tabla 2, norma NCh 399/2011) — 32mm: PN6 e=1,5mm, PN10 e=1,9mm; 40mm: PN6
# e=1,5mm, PN10 e=1,9mm; 50mm: PN6 e=1,6mm, PN10 e=2,4mm. No inventado: dato de fabricante real.
#
# PVC 75mm (ago-2026, pedido por el usuario): sin acceso a la ficha técnica en esta sesión (red
# bloqueada). Derivado en cambio de la propia serie SDR que ya cumplen EXACTO los datos de 63mm y
# 90mm ya presentes en este catálogo: Clase 6 = SDR33 (63mm→SDR33,16; 90mm→SDR33,33) y
# Clase 10 = SDR21 (63mm→SDR21,0 exacto; 90mm→SDR20,93). Aplicando esa misma serie a 75mm:
# PN6 e=75/33=2,3mm; PN10 e=75/21=3,6mm — mismo redondeo a 0,1mm que el resto de la tabla.
#
# PE 75mm (ago-2026): e_mín entregado directo por el usuario — PN10/SDR17 e≈4,5mm, PN16/SDR11
# e≈6,8mm (ambos calzan con la fórmula e=D/SDR: 75/17=4,41; 75/11=6,82). Mismo criterio de las
# demás filas PE del catálogo, que traen 2 clases por diámetro cuando el revisor las necesita.
TUBOS_CATALOGO = [
    {"nombre": 'Aluminio 2"',  "dext": 50,    "dint": 48,    "c": 140, "material": "aluminio"},
    {"nombre": 'Aluminio 3"',  "dext": 76.2,  "dint": 74.2,  "c": 140, "material": "aluminio"},
    {"nombre": 'Aluminio 4"',  "dext": 101.6, "dint": 99.6,  "c": 140, "material": "aluminio"},
    {"nombre": 'Aluminio 6"',  "dext": 152.4, "dint": 150.4, "c": 140, "material": "aluminio"},
    {"nombre": "PVC 32mm PN6",   "dext": 32,  "dint": 29.0,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 32mm PN10",  "dext": 32,  "dint": 28.2,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 40mm PN6",   "dext": 40,  "dint": 37.0,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 40mm PN10",  "dext": 40,  "dint": 36.2,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 50mm PN6",   "dext": 50,  "dint": 46.8,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 50mm PN10",  "dext": 50,  "dint": 45.2,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 63mm PN6",   "dext": 63,  "dint": 59.2,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 63mm PN10",  "dext": 63,  "dint": 57,    "c": 150, "material": "pvc"},
    {"nombre": "PVC 75mm PN6",   "dext": 75,  "dint": 70.4,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 75mm PN10",  "dext": 75,  "dint": 67.8,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 90mm PN6",   "dext": 90,  "dint": 84.6,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 90mm PN10",  "dext": 90,  "dint": 81.4,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 110mm PN6",  "dext": 110, "dint": 103.6, "c": 150, "material": "pvc"},
    {"nombre": "PVC 110mm PN10", "dext": 110, "dint": 99.4,  "c": 150, "material": "pvc"},
    {"nombre": "PVC 160mm PN6",  "dext": 160, "dint": 150.6, "c": 150, "material": "pvc"},
    {"nombre": "PVC 160mm PN10", "dext": 160, "dint": 144.6, "c": 150, "material": "pvc"},
    {"nombre": "PE 32mm SDR13.6 PN10",         "dext": 32, "dint": 27.2, "c": 120, "material": "pe"},
    {"nombre": "PE 40mm SDR13.6 PN10 (Ø36.4)", "dext": 40, "dint": 36.4, "c": 120, "material": "pe"},
    {"nombre": "PE 50mm SDR13.6 PN10 (Ø46.4)", "dext": 50, "dint": 46.4, "c": 120, "material": "pe"},
    {"nombre": "PE 63mm SDR13.6 PN10 (Ø57)",   "dext": 63, "dint": 57,   "c": 120, "material": "pe"},
    {"nombre": "PE 63mm SDR7.4 PN16 (Ø52.4)",  "dext": 63, "dint": 52.4, "c": 120, "material": "pe"},
    {"nombre": "PE 75mm SDR17 PN10 (Ø66)",     "dext": 75, "dint": 66,   "c": 120, "material": "pe"},
    {"nombre": "PE 75mm SDR11 PN16 (Ø61.4)",   "dext": 75, "dint": 61.4, "c": 120, "material": "pe"},
    {"nombre": "PE 90mm SDR13.6 PN10 (Ø81.4)", "dext": 90, "dint": 81.4, "c": 120, "material": "pe"},
    {"nombre": "Polietileno 16mm lat.", "dext": 16, "dint": 14, "c": 120, "material": "pe"},
]


def hazen_williams(q_ls: float, d_mm: float, l_m: float, c: float) -> float:
    """Pérdida de carga (Hf, en mca) por tramo de tubería. Q en l/s, D en mm, L en m."""
    if not q_ls or not d_mm or not l_m or not c:
        return 0.0
    q_m3s = q_ls / 1000
    d_m = d_mm / 1000
    return 10.67 * l_m * (q_m3s ** 1.852) / ((c ** 1.852) * (d_m ** 4.87))


def velocidad_tuberia(q_ls: float, d_mm: float) -> float:
    """Velocidad del flujo (m/s). Q en l/s, D en mm."""
    if not q_ls or not d_mm:
        return 0.0
    area_m2 = (math.pi / 4) * (d_mm / 1000) ** 2
    return (q_ls / 1000) / area_m2


def diametro_sugerido_mm(q_ls: float) -> float:
    """Diámetro mínimo sugerido (mm) para que V ≤ 1,5 m/s. Q en l/s."""
    if not q_ls:
        return 0.0
    return math.sqrt(849.6 * q_ls)


def evaluar_tramo(q_ls: float, d_mm: float, l_m: float = None, c: float = None,
                  f_salidas: float = 1.0) -> dict:
    """Evalúa un tramo de tubería: velocidad, diámetro sugerido, pérdida de carga (si hay
    longitud y material) y si la velocidad queda fuera del rango recomendado. `f_salidas`:
    factor de salidas múltiples (Christiansen, ver `salidas_multiples_tramo`) — 1 en conducción."""
    vel = velocidad_tuberia(q_ls, d_mm)
    d_sug = diametro_sugerido_mm(q_ls)
    hf = hazen_williams(q_ls, d_mm, l_m, c) * (f_salidas or 1.0) if (l_m and c) else None
    alerta = None
    if vel > VELOCIDAD_MAX_RECOMENDADA:
        alerta = f"velocidad {vel:.2f} m/s supera el máximo recomendado (2,0 m/s)"
    elif 0 < vel < VELOCIDAD_MIN_RECOMENDADA:
        alerta = f"velocidad {vel:.2f} m/s bajo el mínimo recomendado (0,5 m/s) — riesgo de sedimentación"
    return {
        "velocidad_ms": round(vel, 2) if vel else None,
        "diametro_sugerido_mm": round(d_sug, 1) if d_sug else None,
        "hf_mca": round(hf, 3) if hf is not None else None,
        "alerta": alerta,
    }


# Alias por los que se reconoce el `nombre` de un tramo como uno de los 3 niveles jerárquicos de
# una red ramificada (Matriz → Terciaria/Secundaria → Lateral). Coincidencia por SUBSTRING sobre
# el nombre normalizado (sin tildes/mayúsculas), para tolerar variantes razonables como "Tubería
# matriz" o "Línea terciaria PVC" — deliberadamente conservador: un nombre que no menciona
# ninguno de estos términos queda SIN CLASIFICAR, nunca se adivina. MISMOS alias que
# `exportar_disenador.py` usaba de forma duplicada (ago-2026: unificados acá, ver
# `clasificar_nivel_tramo`, para que Chequeo/Memoria y exportación compartan un solo criterio).
_ALIAS_NIVEL_TRAMO = {
    # dic-2026: "secundaria"/"submatriz" es un nivel propio (antes iba junto con terciaria y
    # una Secundaria + una Terciaria en serie se contaban como ramales alternativos → CDT
    # subestimada). Va PRIMERO: "submatriz" contiene "matriz". Mismo criterio que el Diseñador v140.
    "secundaria": {"secundaria", "submatriz"},
    "matriz": {"matriz", "principal"},
    "terciaria": {"terciaria"},
    "lateral": {"lateral", "portagotero", "portaemisor", "regante"},
}

# Palabras que identifican un tramo de llenado del acumulador (embalse/tranque/estanque):
# cuando el nombre del tramo contiene alguna de estas, se infiere que ese tramo pertenece al
# sistema de bombeo independiente fuente→acumulador, y se excluye del CDT de distribución.
_PALABRAS_LLENADO = {"acumulador", "embalse", "tranque", "estanque", "cisterna", "llenado", "reservorio"}


def _normalizar_nombre_tramo(nombre: str) -> str:
    """minúsculas, sin tildes, para comparar contra los alias de `_ALIAS_NIVEL_TRAMO`."""
    n = unicodedata.normalize("NFKD", (nombre or "").strip().lower())
    return "".join(c for c in n if unicodedata.category(c) != "Mn")


def es_tramo_llenado(nombre: str) -> bool:
    """True si el nombre del tramo indica que es el tramo fuente→acumulador con bomba propia.
    Esos tramos se excluyen del CDT de distribución — pertenecen a un sistema de bombeo
    independiente y tienen su propia AMT que el consultor dimensiona aparte."""
    n = _normalizar_nombre_tramo(nombre)
    return bool(n and any(p in n for p in _PALABRAS_LLENADO))


def clasificar_nivel_tramo(nombre: str) -> str:
    """"matriz"/"secundaria"/"terciaria"/"lateral" si el `nombre` de un tramo calza con alguno de los alias
    jerárquicos, o None si no calza con ninguno (nombre libre, ej. "Tramo 1")."""
    nombre_norm = _normalizar_nombre_tramo(nombre)
    if not nombre_norm:
        return None
    for nivel, alias in _ALIAS_NIVEL_TRAMO.items():
        if any(a in nombre_norm for a in alias):
            return nivel
    return None


def _hf_tramo(t: dict) -> float:
    """Hf del tramo con su factor de salidas múltiples si ya fue anotado por
    `anotar_salidas_multiples` (clave "salidas"); sin anotar, F=1 (conducción)."""
    c = C_HAZEN_WILLIAMS.get((t.get("material") or "").strip().lower())
    f = (t.get("salidas") or {}).get("f") or 1.0
    return hazen_williams(t.get("caudal_ls"), t.get("diametro_mm"), t.get("longitud_m"), c) * f


# ── Factor de salidas múltiples (Christiansen) ──────────────────────────────
# dic-2026: una terciaria/secundaria (porta-laterales) o un lateral entrega el caudal repartido
# en N salidas a lo largo de su longitud — su Hf real es Hf(Hazen-Williams) × F. Antes el Chequeo
# usaba F=1 en todos los tramos (sobreestimaba Hf en terciarias/laterales).
# Se usa Christiansen CLÁSICO (primera salida a un espaciamiento completo del inicio): es la
# variante MÁS conservadora — la de primera salida a medio espaciamiento (Scaloppi) da un F
# menor. Por el mismo criterio N = piso(L / espaciamiento): menos salidas → F mayor.
M_HAZEN_WILLIAMS = 1.852


def factor_christiansen(n: float, m: float = M_HAZEN_WILLIAMS) -> float:
    """F = 1/(m+1) + 1/(2N) + √(m−1)/(6N²). N ≤ 1 → 1,0 (salida única = conducción)."""
    if not n or n <= 1:
        return 1.0
    return 1 / (m + 1) + 1 / (2 * n) + math.sqrt(m - 1) / (6 * n * n)


def _espaciamiento_salidas(nivel: str, agro: dict) -> float:
    """Espaciamiento entre salidas del tramo según su nivel y el sistema de riego:
    terciaria → entre laterales (DEH en Goteo/Micro; esp. entre laterales en Aspersión);
    lateral → entre emisores (esp. emisores en Goteo/Micro; esp. aspersores en Aspersión).
    Carrete no tiene salidas distribuidas: None."""
    agro = agro or {}
    sistema = agro.get("sistema_riego")
    if sistema == "Carrete":
        return None
    goteo = ("distancia_hileras_m", "espaciamiento_emisores_m")
    asp = ("espaciamiento_laterales_m", "espaciamiento_aspersores_m")
    i = 1 if nivel == "lateral" else 0
    if sistema == "Aspersión":
        orden = (asp,)
    elif sistema in ("Goteo", "Microaspersión"):
        orden = (goteo,)
    else:  # sin declarar / Mixto: el primero que tenga dato
        orden = (goteo, asp)
    for campos in orden:
        v = agro.get(campos[i])
        if v:
            return v
    return None


def salidas_multiples_tramo(t: dict, agro: dict = None) -> dict:
    """{"n", "f", "origen", "esp_m"} del tramo. `origen`:
    - "conduccion": matriz, tramo sin clasificar o de llenado → F=1.
    - "calculado": N = piso(L / espaciamiento) con el marco del Chequeo Agronómico.
    - "declarado": sin marco/longitud para calcular → N declarado por el consultor.
    - "sin_dato": terciaria/lateral sin N calculable ni declarado → F=1 (sobreestima Hf, no
      bloquea el cálculo)."""
    nivel = clasificar_nivel_tramo(t.get("nombre"))
    if t.get("es_llenado") or nivel not in ("secundaria", "terciaria", "lateral"):
        return {"n": None, "f": 1.0, "origen": "conduccion", "esp_m": None}
    esp = _espaciamiento_salidas(nivel, agro)
    l = t.get("longitud_m")
    if esp and l:
        n = max(1, math.floor(l / esp + 1e-9))
        return {"n": n, "f": round(factor_christiansen(n), 4), "origen": "calculado", "esp_m": esp}
    n_decl = t.get("n_salidas_declarado")
    if n_decl and n_decl >= 1:
        return {"n": n_decl, "f": round(factor_christiansen(n_decl), 4), "origen": "declarado", "esp_m": None}
    return {"n": None, "f": 1.0, "origen": "sin_dato", "esp_m": None}


def anotar_salidas_multiples(tramos: list, agro: dict = None) -> list:
    """Copias de `tramos` con la clave "salidas" (ver `salidas_multiples_tramo`) — la leen
    `_hf_tramo`, `tramos_en_ruta_critica` y `amt_calculada_m`. Tramos vacíos quedan igual."""
    out = []
    for t in (tramos or []):
        t = dict(t or {})
        if t.get("caudal_ls") or t.get("diametro_mm") or t.get("nombre"):
            t["salidas"] = salidas_multiples_tramo(t, agro)
        out.append(t)
    return out


def tramos_en_ruta_critica(tramos: list) -> list:
    """Para cada tramo de `tramos`, en el mismo orden, devuelve True si pertenece a la ruta
    crítica (la que debe sumarse para la CDT) o False si es un ramal alternativo descartado.

    Criterio (ago-2026, auditoría técnica — reporte del usuario: "no todos los sectores o
    posturas operan a la vez, son ramales alternativos"): la red parte en la Matriz (tronco
    único, SIEMPRE en serie con todo lo demás — se incluyen todos los tramos así nombrados) y se
    ramifica en Terciarias/Laterales que alimentan sectores o posturas DISTINTOS, que no operan
    simultáneamente — declarar 2 o más tramos del MISMO nivel (ej. dos "Secundaria") es la señal
    de que son ramales alternativos, no tramos en serie. Por nivel Secundaria (dic-2026, separada
    de Terciaria), Terciaria y Lateral, solo el
    de MAYOR pérdida de carga (Hf) es la ruta crítica — el resto queda False. Con un solo tramo
    en el nivel (el caso típico: un camino representativo Matriz→Terciaria→Lateral), ese único
    tramo va en True — comportamiento idéntico al de antes de este cambio.

    Los tramos sin clasificar (nombre libre que no calza con ningún alias) se tratan igual que
    Matriz: se incluyen todos — no hay información de jerarquía para tratarlos como ramales
    alternativos, así que se mantiene el criterio anterior (sumarlos)."""
    tramos = tramos or []
    incluido = [False] * len(tramos)

    # Tramos con bomba independiente declarada explícitamente por el revisor (checkbox en UI):
    # excluidos del CDT de distribución — tienen su propio sistema de bombeo.
    llenado = [bool(t.get("es_llenado")) for t in tramos]
    distribucion = [i for i, ll in enumerate(llenado) if not ll]

    grupos = {"matriz": [], "secundaria": [], "terciaria": [], "lateral": [], None: []}
    for i in distribucion:
        grupos[clasificar_nivel_tramo(tramos[i].get("nombre"))].append(i)
    for i in grupos["matriz"] + grupos[None]:
        incluido[i] = True

    for nivel in ("secundaria", "terciaria", "lateral"):
        idxs = grupos[nivel]
        con_hf = [(i, _hf_tramo(tramos[i])) for i in idxs]
        con_hf = [(i, hf) for i, hf in con_hf if hf]
        if con_hf:
            i_critico, _ = max(con_hf, key=lambda par: par[1])
            incluido[i_critico] = True
        elif len(idxs) == 1:
            # único candidato del nivel pero sin Hf calculable (falta longitud/material) — se
            # mantiene incluido igual, mismo criterio de "un solo tramo = ruta crítica" de arriba.
            incluido[idxs[0]] = True
    return incluido


def amt_calculada_m(tramos: list, desnivel_m: float = None, perdida_cabezal_m: float = None, presion_emisor_mca: float = None,
                    prof_bomba_m: float = None) -> float:
    """AMT/CDT calculada = Σ Hf de los tramos de la RUTA CRÍTICA (ver `tramos_en_ruta_critica`) +
    desnivel del área de riego + pérdidas de carga en el cabezal de control + presión de
    operación del emisor (goteros/aspersores/cañón según el sistema) + profundidad de la bomba
    (electrobomba sumergible: altura desde la que eleva el agua en el pozo; dic-2026 — antes el
    revisor la sumaba al desnivel, que es solo la diferencia de cota del área de riego).

    **Ruta crítica, no suma de todos los tramos (ago-2026):** sumar TODOS los tramos declarados
    es correcto solo si describen un único camino en serie (Matriz→Terciaria→Lateral del sector
    más desfavorable) — si el consultor declaró ramales alternativos (ej. una Secundaria por
    cada sector, que no operan a la vez) como filas separadas, sumarlos todos sobrestima la CDT.
    Ver `tramos_en_ruta_critica` para el criterio de selección por nivel jerárquico.

    NO es la cadena CDT completa (le falta succión y margen de seguridad si el consultor no los
    incluyó como un tramo más de la tabla) — es la suma de lo que Revisor efectivamente puede
    calcular o el revisor declaró a mano. None si no hay NINGÚN dato para sumar (ni un Hf de
    tramo, ni desnivel, ni pérdida de cabezal, ni presión del emisor) — evita mostrar "0" como si
    fuera un resultado real cuando en verdad no hay nada calculado."""
    tramos = tramos or []
    incluido = tramos_en_ruta_critica(tramos)
    total = 0.0
    hubo_dato = False
    for t, inc in zip(tramos, incluido):
        if not inc:
            continue
        hf = _hf_tramo(t)
        if hf:
            total += hf
            hubo_dato = True
    if desnivel_m is not None:
        total += desnivel_m
        hubo_dato = True
    if perdida_cabezal_m is not None:
        total += perdida_cabezal_m
        hubo_dato = True
    if presion_emisor_mca is not None:
        total += presion_emisor_mca
        hubo_dato = True
    if prof_bomba_m is not None:
        total += prof_bomba_m
        hubo_dato = True
    return round(total, 2) if hubo_dato else None


# ── Agronómico: cadena ETo → ETc → AD → Dn → Fr → Db ────────────────────────

# Suelo por defecto (CC/PMP/Da) según textura — mismo criterio del Diseñador de Riego (v119,
# desglose de Humedad Aprovechable por capas): valores referenciales para autocompletar una
# capa al elegir su textura. El revisor puede sobrescribirlos si el expediente trae análisis
# de suelo propio.
SUELO_DEFAULT_POR_TEXTURA = {
    "franco_arenoso":   {"cc": 14, "pmp": 6,  "da": 1.50},
    "franco":           {"cc": 22, "pmp": 10, "da": 1.40},
    "franco_limoso":    {"cc": 20, "pmp": 10, "da": 1.30},
    "franco_arcilloso": {"cc": 27, "pmp": 13, "da": 1.35},
    "arcilloso":        {"cc": 35, "pmp": 17, "da": 1.25},
}


DA_MAX_PLAUSIBLE = 5.0    # g/cm³ — ningún suelo real supera ~2,2 g/cm³ (SUELO_DEFAULT_POR_TEXTURA
                          # arriba va de 1,25 a 1,50); un valor por sobre este umbral es
                          # físicamente imposible como g/cm³ y casi seguro viene en kg/m³ sin
                          # convertir (mismo valor ×1000 — kg/m³ típico de un suelo real es
                          # 1.000-1.800).


def _normalizar_da(da: float) -> tuple:
    """Corrige Da (densidad aparente) si viene en kg/m³ en vez de g/cm³ — ago-2026, caso real:
    un expediente declaró/extrajo Da=981,35 para una capa de suelo (imposible como g/cm³, un
    suelo real nunca supera ~2,2), que resultó ser 981,35 kg/m³ sin convertir (=0,98135 g/cm³,
    valor perfectamente normal). Ningún chequeo de rango sobre el RESULTADO final (AD) lo
    detectaba con suficiente anticipación — el número inflado (AD≈79.745mm) arrastraba Dn→Fr→Db
    en cascada, generando cifras absurdas (Fr>8.000 días) y falsos "no coincide" contra valores
    del consultor que en realidad eran correctos. Se corta en el ORIGEN, sobre el propio dato de
    entrada, con el mismo principio de "prueba de coherencia" que la unidad del caudal del
    aspersor — acá no hay ambigüedad de interpretación (un solo valor es físicamente posible).

    Devuelve `(da_corregida, hubo_correccion)` — `da_corregida` es la que debe USARSE en el
    cálculo; `hubo_correccion=True` implica que hay que avisarlo explícitamente, nunca corregir
    en silencio (el llamador es responsable de propagar el aviso)."""
    if da is not None and da > DA_MAX_PLAUSIBLE:
        return da / 1000, True
    return da, False


def ad_por_capas(capas: list, prof_radicular_cm: float = None) -> dict:
    """Agua Disponible (AD) total del suelo a partir de un desglose por capas — mismo criterio
    que el Diseñador de Riego (checkbox "Desglose de Humedad Aprovechable por capas de suelo",
    disponible en Aspersión y Carrete). Reemplaza el cálculo de capa única (CC/PMP/Da/Prof.
    radicular uniforme) cuando el consultor declara horizontes de suelo distintos.

    Por capa: Alt.ef[mm] = MAX(0, MIN(Hasta, z) − Desde)[cm] × 10
              Ha_capa[mm] = (CC − PMP)/100 × Da × Alt.ef
    AD total = Σ Ha_capa

    `prof_radicular_cm` (z, ago-2026 — Diseñador de Riego v121): cada capa se trunca a la
    profundidad radicular del cultivo. Una capa íntegramente bajo z no aporta nada (Alt.ef=0,
    Ha_capa=0, pero SIGUE siendo una capa válida — no se descarta); una capa que cruza z se corta
    justo ahí. Sin z (None, compatibilidad con datos guardados antes de este cambio), no trunca —
    se comporta como el modelo anterior (Alt.ef = espesor completo declarado).

    `capas`: lista de {"desde_cm", "hasta_cm", "cc_pct", "pmp_pct", "da"}. Una capa con datos
    incompletos, Hasta≤Desde o CC≤PMP se descarta silenciosamente (mismo criterio de validación
    que el Diseñador — nunca calcula con una capa a medio llenar; esto es independiente del
    truncamiento por z). Devuelve {} si no queda ninguna capa válida.

    Cada capa pasa su Da por `_normalizar_da()` (ago-2026) antes de calcular Ha_capa — si alguna
    capa tenía Da en kg/m³ sin convertir, `posible_unidad_da_kgm3=True` en el resultado (y en la
    capa misma) para que el llamador lo avise explícito, en vez de arrastrar un AD inflado 1.000
    veces en silencio."""
    validas = []
    ad_total = 0.0
    prof_total = 0.0
    max_hasta = 0.0
    hubo_correccion_da = False
    for c in (capas or []):
        desde, hasta = c.get("desde_cm"), c.get("hasta_cm")
        cc, pmp, da = c.get("cc_pct"), c.get("pmp_pct"), c.get("da")
        if None in (desde, hasta, cc, pmp, da) or hasta <= desde or cc <= pmp:
            continue
        da, da_corregida = _normalizar_da(da)
        hubo_correccion_da = hubo_correccion_da or da_corregida
        if hasta > max_hasta:
            max_hasta = hasta
        if prof_radicular_cm is not None:
            altura_ef = max(0.0, min(hasta, prof_radicular_cm) - desde) * 10
        else:
            altura_ef = (hasta - desde) * 10
        ha_capa = (cc - pmp) / 100 * da * altura_ef if altura_ef > 0 else 0.0
        capa_r = {**c, "altura_mm": round(altura_ef, 1), "ha_capa_mm": round(ha_capa, 2), "da_usada": round(da, 3)}
        if da_corregida:
            capa_r["posible_unidad_da_kgm3"] = True
        validas.append(capa_r)
        ad_total += ha_capa
        prof_total += altura_ef / 10
    if not validas:
        return {}
    r = {"capas": validas, "ad_total_mm": round(ad_total, 2), "prof_total_cm": round(prof_total, 1)}
    if prof_radicular_cm is not None:
        r["prof_radicular_cm"] = prof_radicular_cm
        r["capas_no_alcanzan_prof_radicular"] = max_hasta < prof_radicular_cm
    if hubo_correccion_da:
        r["posible_unidad_da_kgm3"] = True
    return r


def _redondear_fr(fr: float) -> int:
    """Redondeo al entero más próximo (no truncamiento hacia abajo) — mismo criterio que usan los
    consultores al declarar la frecuencia de riego (Fr), confirmado por el usuario (ago-2026):
    antes esta app y el Diseñador de Riego truncaban Fr con `floor`, lo que sistemáticamente subía
    la frecuencia de riego declarable y arrastraba una diferencia a toda la cadena aguas abajo
    (Dn_adj, Db, superficie de riego segura, N° de sectores/posturas).

    Se implementa como `floor(fr + 0.5)` en vez de usar `round()` de Python a propósito: `round()`
    usa redondeo bancario (`round(2.5) == 2`, `round(3.5) == 4`) — no es el redondeo aritmético
    clásico que espera un consultor ni el que aplica `Math.round` en JavaScript (que SIEMPRE
    redondea 0,5 hacia arriba). Con `floor(fr + 0.5)` el comportamiento es idéntico al de
    `Math.round` del Diseñador de Riego y del propio Chequeo (`recalcAgroSistema` en
    calculos.html), evitando que el mismo Fr redondee distinto en Python y en JS."""
    return int(math.floor(fr + 0.5))


def ad_sin_capas(ha_total_mm: float, suelo_completo: bool, dn_declarado_mm: float,
                 factor_agotamiento_pct: float):
    """Agua Disponible (AD) cuando el consultor NO entrega el suelo por capas (nov-2026): (1) la Humedad
    aprovechable TOTAL declarada (mm); (2) si no hay Ha ni datos de suelo completos (CC/PMP/Da/Prof.), se
    DEDUCE del Dn declarado: AD = Dn / (criterio de riego/100) — ej. Hd total 36,0 mm con umbral 27,45 % da
    AD = 131,2 mm, el mismo AD que resulta de sus capas. Devuelve (ad_mm, origen) o None. Con Ha declarada
    manda sobre CC/PMP/Da sueltos; las capas válidas mandan sobre ambas (se resuelve en el llamador). La Ha en
    sí no se puede verificar sin datos de suelo: solo permite continuar la cadena (Fr, Db, tiempo, sectores)."""
    if ha_total_mm:
        return float(ha_total_mm), "declarada"
    if not suelo_completo and dn_declarado_mm and factor_agotamiento_pct:
        return dn_declarado_mm / (factor_agotamiento_pct / 100.0), "deducida del Dn declarado"
    return None


def cadena_agronomica(cc_pct: float, pmp_pct: float, da: float, prof_cm: float,
                      kc: float, eto_dia_mm: float, factor_agotamiento_pct: float,
                      eficiencia_pct: float, alta_frecuencia: bool = False,
                      ad_mm_override: float = None, sistema_riego: str = None,
                      fr_redondeo: str = None) -> dict:
    """Recalcula la demanda agronómica con la misma cadena que usa el Diseñador de Riego.

    ETc = ETo × Kc, siempre. Después hay DOS modelos según el sistema de riego:

    · Aspersión / Carrete (por turnos, con agotamiento — `alta_frecuencia=False`):
        AD     = (CC − PMP)/100 × Da × Prof(m) × 1000   [mm — agua disponible del suelo]
        Dn     = AD × fa                                 [mm — lámina neta de riego]
        Fr     = Dn / ETc  →  Fr_adj = redondeo [días — frecuencia de riego]. El criterio de
                 redondeo DIFIERE por sistema desde oct-2026 (Diseñador de Riego v135, sincronizado
                 contra el Excel oficial "Anexo diseño agronómico" de la CNR):
                   - Carrete: redondeo al entero MÁS CERCANO (mín. 1) — sin cambios desde ago-2026,
                     ver docstring de `_redondear_fr`.
                   - Aspersión: PISO (floor, mín. 1) — la propia planilla oficial CNR de Aspersión
                     usa ROUNDDOWN(Dn/ETc, 0). Antes (ago-2026 a oct-2026) usaba el mismo redondeo
                     que Carrete; se diferenció porque auditar en reversa un proyecto de Aspersión
                     cuyo consultor usó esa planilla (muy común) con redondeo normal en vez de piso
                     da un Fr distinto al oficial, arrastrando la diferencia a toda la cadena
                     aguas abajo (Dn_adj, Db, superficie segura, N° de posturas...).
                   - Sin `sistema_riego` (compatibilidad con llamadas antiguas) o con cualquier
                     otro valor: redondeo normal, mismo comportamiento que antes de oct-2026.
        Dn_adj = ETc × Fr_adj
        Db     = Dn_adj / Ef                             [mm — demanda bruta]

    · Goteo / Microaspersión (riego localizado de ALTA FRECUENCIA — `alta_frecuencia=True`): se
        riega a diario reponiendo la ETc del día, así que la demanda bruta sale DIRECTO de la
        ETc, sin pasar por el factor de agotamiento (Fr = 1). Es el modelo `calcGA` del Diseñador
        de Riego — por eso estos dos sistemas no tienen campo "criterio de riego" ni usan la
        textura del suelo (CC/PMP/Da/Prof. radicular):
        Db = ETc / Ef,  Fr_adj = 1,  Dn = Dn_adj = ETc

    `factor_agotamiento_pct` se ignora cuando `alta_frecuencia=True` (puede venir None). AD se
    calcula igual (dato informativo) si están CC/PMP/Da/Prof; si falta alguno, queda None.

    `ad_mm_override`: si se pasa (típicamente el `ad_total_mm` de `ad_por_capas()`), reemplaza
    el cálculo de AD de capa única — Aspersión/Carrete con desglose de suelo por capas (v119
    del Diseñador). CC/PMP/Da/Prof dejan de ser necesarios en ese caso — y `_normalizar_da()` NO
    se aplica acá (ya se aplicó dentro de `ad_por_capas()`, por capa, antes de sumar).

    Da pasa por `_normalizar_da()` (ago-2026, ver docstring de esa función) — si venía en kg/m³
    sin convertir, `posible_unidad_da_kgm3=True` en el resultado."""
    etc = eto_dia_mm * kc
    posible_unidad_da_kgm3 = False
    if ad_mm_override is not None:
        ad = ad_mm_override
    elif None not in (cc_pct, pmp_pct, da, prof_cm):
        da, posible_unidad_da_kgm3 = _normalizar_da(da)
        ad = (cc_pct - pmp_pct) / 100 * da * (prof_cm / 100) * 1000
    else:
        ad = None

    if alta_frecuencia:
        fr = 1.0
        fr_adj = 1
        dn = etc
        dn_adj = etc
    else:
        dn = ad * (factor_agotamiento_pct / 100) if ad is not None else 0
        fr = dn / etc if etc else 0
        # `fr_redondeo` (dic-2026): el revisor puede forzar "abajo" (piso, criterio conservador del
        # consultor) o "arriba" (techo) en vez del criterio por defecto de la app; con eso se
        # recalcula todo lo que depende de Fr (Dn_adj, Db, tiempos, posturas...).
        if fr_redondeo == "abajo":
            fr_adj = max(1, int(math.floor(fr))) if fr else 1
        elif fr_redondeo == "arriba":
            fr_adj = max(1, int(math.ceil(fr))) if fr else 1
        elif sistema_riego == "Aspersión":
            fr_adj = max(1, int(math.floor(fr))) if fr else 1
        else:
            fr_adj = max(1, _redondear_fr(fr)) if fr else 1
        dn_adj = etc * fr_adj
    db = dn_adj / (eficiencia_pct / 100) if eficiencia_pct else 0
    # Db "diario" (ETc/Ef, SIN pasar por Fr) — el propio Diseñador de Riego lo calcula aparte
    # (`dbDiario`/`dbDiarioC` en `calcAA`/`calcCA`) para usarlo SOLO en "Superficie de Riego
    # Segura" (ITT-03 §1): esa verificación pregunta "¿alcanza el caudal para regar TODO en un
    # día?", una pregunta de balance diario — usar el Db de Fr días ahí subestimaría la demanda
    # real de agua por unidad de superficie. Aplica igual en alta frecuencia (donde db_mm YA es
    # ETc/Ef, así que db_diario_mm resulta idéntico a db_mm).
    db_diario = etc / (eficiencia_pct / 100) if eficiencia_pct else 0
    r = {
        "etc_mm_dia": round(etc, 3), "ad_mm": round(ad, 2) if ad is not None else None,
        "dn_mm": round(dn, 3), "fr_dias": round(fr, 2), "fr_adj_dias": fr_adj,
        "dn_adj_mm": round(dn_adj, 3), "db_mm": round(db, 3),
        "db_diario_mm": round(db_diario, 3),
        "fr_criterio": ("hacia abajo, elegido por el revisor" if fr_redondeo == "abajo"
                        else "hacia arriba, elegido por el revisor" if fr_redondeo == "arriba"
                        else "hacia abajo (criterio CNR Aspersión)" if sistema_riego == "Aspersión"
                        else "al entero más próximo"),
    }
    if posible_unidad_da_kgm3:
        r["posible_unidad_da_kgm3"] = True
        r["da_usada"] = round(da, 3)
    return r


def verificacion_diseno_riego(db_mm_dia: float, superficie_ha: float = None,
                              caudal_disponible_ls: float = None,
                              precipitacion_mmhr: float = None,
                              horas_disponibles_dia: float = None,
                              volumen_acumulador_m3: float = None,
                              db_diario_mm_dia: float = None,
                              n_posturas_ext: int = None,
                              posturas_dia_ext: int = None,
                              dias_necesarios_ext: int = None,
                              es_fuente_superficial: bool = None,
                              fr_adj_dias: int = None,
                              caudal_postura_ext: float = None,
                              horas_disponibles_turno: float = None,
                              periodo_turno_dias: float = None,
                              tiempo_postura_ext: float = None) -> dict:
    """Recalcula los resultados base del diseño de riego a partir de la demanda bruta (Db) —
    misma relación que usan los sistemas localizados (goteo/microaspersión) del Diseñador de
    Riego. Aspersión/carrete usan ahí un modelo de "posturas" más elaborado (caudal y tiempo
    por postura, N° de posturas por superficie) que no se replica acá a propósito — esto es
    una verificación general de la relación demanda↔caudal↔tiempo↔sectores↔volumen, no un
    diseño completo por tipo de sistema:

    Demanda[l/s/ha]         = Db_diario / 8,64              (1 mm/día/ha = 1/8,64 l/s/ha)
    Superficie riego segura = Caudal de la FUENTE / Demanda[l/s/ha]
    Tiempo de riego         = Db / Precipitación del sistema declarada   [hr/día — por sector,
                              independiente del área total]

    **Db_diario vs. Db (jul-2026, Diseñador v108):** "Superficie de Riego Segura" usa el Db
    "diario" (`db_diario_mm_dia`, = ETc/Ef, SIN pasar por Fr) — la misma distinción que hace el
    propio Diseñador de Riego (`calcAA`/`calcCA`, comentario explícito "SIEMPRE con demanda
    DIARIA, no con Db de Fr días") porque esa pregunta es de balance diario ("¿alcanza el caudal
    de la fuente para regar TODO en 24 horas?"), no de ciclo de riego. El resto de este bloque
    (Tiempo de riego, N° de sectores, balance/volumen del estanque) sigue usando `db_mm_dia` (el
    Db ajustado por Fr) como siempre — esas verificaciones sí son sobre el ciclo de riego. Si no
    se pasa `db_diario_mm_dia`, cae a `db_mm_dia` (compatible con el comportamiento anterior a
    este cambio, y exacto en alta frecuencia/Goteo donde ambos valores ya coinciden).

    N° de sectores (fórmula v104 del Diseñador de Riego, `calcGE`/`calcME`, FORMA CERRADA sin
    iterar). El criterio es de CAUDAL: si el caudal que exige regar TODA la superficie a la vez,
    al ritmo de precipitación del sistema, supera lo que puede entregar la fuente (más lo que
    aporte el acumulador durante el riego de un sector), hay que dividir en sectores:
        Q_requerido[l/s] = Precipitación del sistema[mm/hr] × Superficie[ha] × 10.000 / 3.600
        Q_estanque[l/s]  = Volumen acumulador[m³]×1000 / (Tiempo de riego×3600)  (0 si no declara)
        N° de sectores    = ⌈(Q_requerido − Q_estanque) / Caudal de la fuente⌉, mínimo 1
    Derivación (evita iterar: el requisito por sector es Q_requerido/n ≤ Q_fuente +
    Q_estanque_total/n, que multiplicado por n despeja directo la fórmula de arriba). El
    acumulador reparte su volumen ENTRE los sectores del día — por eso Q_estanque se resta UNA
    vez del Q_requerido total, no una vez por sector.

    **A diferencia de versiones anteriores del Diseñador (v101/v102), el acumulador YA NO se
    suma al caudal de la fuente para la Superficie de riego segura** — esa sigue calculándose
    solo con el caudal de la fuente. El rol del acumulador quedó acotado, con más precisión, a
    reducir el N° de sectores y a las dos verificaciones de volumen de abajo.

    Con el N° de sectores determinado, además:
    - Caudal de operación (`caudal_operacion_ls`) = Q_requerido / N° de sectores — el caudal que
      circula por la red mientras opera UN sector (el que el consultor debería haber usado para
      dimensionar diámetros/pérdidas de carga, distinto del caudal de la fuente).
    - Verificación de tiempo: N° sectores × Tiempo de riego vs. horas disponibles declaradas
      (`cabe_en_horas_disponibles`) — a diferencia del modelo viejo, ahora SÍ puede no caber.
    - Verificación de BALANCE DIARIO de volumen (NO depende del N° de sectores, es la condición
      de fondo): V_requerido/día = Q_requerido × Tiempo de riego × 3.600 vs. V_fuente/día =
      Caudal de la fuente × 86.400. Si la fuente no repone el volumen diario que exige el
      diseño, NINGÚN acumulador lo resuelve (hay que reducir superficie o aumentar el derecho
      de agua) — `balance_diario_ok`.
    - Si hay acumulador declarado: volumen MÍNIMO que debe tener = ΔQ × Tiempo total de UN día ×
      3.600, con ΔQ = Caudal de operación − Caudal de la fuente — compara contra el volumen
      declarado (`volumen_minimo_estanque_l`, `acumulador_ok`). Ver más abajo por qué es ΔQ×UN
      día y NO el volumen del ciclo completo menos un día de aporte (bug real, corregido
      ago-2026).
    - Datos INFORMATIVOS del aporte del estanque (Diseñador v106, `evalAcum` — mismo chequeo de
      volumen mínimo de arriba, expresado en unidades de tiempo, más intuitivo para el revisor):
        ΔQ que aporta el estanque = Caudal de operación − Caudal de la fuente (si es ≤ 0, la
          fuente sola alcanza y el estanque no necesita aportar nada) — `delta_q_estanque_ls`.
        Autonomía = Volumen del estanque / ΔQ — horas que el volumen sostiene ese déficit antes
          de vaciarse (solo si ΔQ > 0) — `autonomia_estanque_hr`.
        Tiempo de llenado = Volumen del estanque / Caudal de la fuente — horas que tarda en
          llenarse desde vacío usando solo la fuente — `tiempo_llenado_estanque_hr`.

    (El Diseñador calcula `Q_requerido` a partir del N° de emisores real; acá se deriva de
    Precipitación×Superficie, matemáticamente equivalente — ver CLAUDE.md para la derivación —
    y evita depender de datos de marco/emisores que no siempre se pueden extraer con
    confianza del expediente.)

    Cada resultado solo se calcula si están los datos que necesita — es aditivo, no todo o
    nada. `caudal_disponible_ls` habilita la superficie segura; `precipitacion_mmhr` habilita
    el tiempo de riego; el N° de sectores y el resto de las verificaciones necesitan
    precipitación + superficie; `horas_disponibles_dia` habilita la verificación de si el N° de
    sectores calculado cabe en el día.

    **`n_posturas_ext` (jul-2026) — Aspersión/Carrete usan POSTURAS, no sectores.** En esos dos
    sistemas el N° que declara el consultor no es de origen caudal (no se obtiene dividiendo el
    caudal requerido entre el disponible) — es GEOMÉTRICO/de equipo: cuántas veces hay que
    reposicionar un grupo fijo de aspersores, o el cañón, para cubrir el predio (ver
    `postura_aspersion()`/`diseno_carrete()`). Si se pasa `n_posturas_ext` (ese N° ya calculado
    con el modelo real del sistema), la función lo usa DIRECTO como `n_sectores` — NO recalcula
    por caudal ni lo reduce con el acumulador (`caudal_estanque_ls` no se calcula en este caso: el
    N° de posturas es fijo, no depende del acumulador). El resto del bloque (Caudal de operación,
    Tiempo total del día, Balance diario, Volumen mínimo/ΔQ/Autonomía/T. llenado) usa exactamente
    las MISMAS fórmulas de siempre, solo que con este N en vez del N° de sectores por caudal — por
    eso los resultados de esos cálculos cambian para Aspersión/Carrete respecto a antes de este
    parámetro. Sin `n_posturas_ext` (Goteo/Microaspersión, comportamiento de siempre), N° de
    sectores se sigue calculando por caudal, con la reducción por acumulador incluida.

    **`caudal_postura_ext` (ago-2026) — Caudal de operación de Aspersión/Carrete es GEOMÉTRICO/
    de equipo, NO Q_requerido/N_posturas.** Ese cociente es la fórmula correcta para "sectores"
    caudal-dependientes (Goteo/Microaspersión) pero no para posturas: el caudal que realmente
    circula mientras opera una postura lo fija el marco de aspersores (N×Q_aspersor,
    `postura_aspersion()`) o el cañón elegido (Q_diseño, `diseno_carrete()`), no la cantidad de
    posturas que hacen falta para cubrir el predio. Si se pasa este valor (ya calculado por el
    llamador), reemplaza a la división para `caudal_operacion_ls`; sin él, cae a la división de
    siempre (auditoría técnica ago-2026, diferencia confirmada con datos reales — entre 0,5% y
    30% según superficie/N° de posturas, no despreciable). Antes de sep-2026 requería que
    `n_posturas_ext` también estuviera presente — se eliminó (bug: Carrete sin viento tiene
    Q_cañón pero no N_posturas, y la condición compuesta lo dejaba caer a la división genérica).

    **`tiempo_postura_ext` (sep-2026) — T_postura geométrico del Carrete en vez de Db/PP para
    `tiempo_riego_hr`.** En Aspersión, T_riego = Db/PP (dosis ÷ tasa de aplicación). En Carrete,
    PP es pluviometría media del cañón, no un parámetro libre: el tiempo de UNA postura lo fija
    el modelo geométrico INIA-Carillanca (L_manguera/V_avance + Ti + Tfe). Si se pasa este valor
    (de `diseno_carrete()`), se usa directamente como `tiempo_riego_hr`. Cuando `n_posturas_ext`
    no está disponible (falta velocidad de viento) pero `caudal_postura_ext` sí, `n_sectores`
    queda None — T_ciclo, días_necesarios y volumen_mínimo_estanque no se calculan; sí se
    publican `caudal_operacion_ls` y `acumulador_requerido`.

    **`posturas_dia_ext`/`dias_necesarios_ext` (ago-2026) — corrige que Aspersión/Carrete
    regaban "todas las posturas en un día".** `postura_aspersion()`/`diseno_carrete()` ya
    calculan cuántas posturas caben por día según las horas disponibles (`posturas_dia`) y
    cuántos días toma el ciclo completo (`dias_necesarios`) — se reciben acá tal cual (no se
    recalculan, para no duplicar el criterio de tiempo de traslado). Con estos datos,
    `tiempo_total_dia_hr` pasa a ser el tiempo ocupado en UN día real (posturas/día × tiempo de
    riego), no el ciclo completo, y se agrega `dias_necesarios` al resultado. El llamador debe
    comparar `dias_necesarios` contra la frecuencia de riego (Fr) declarada/calculada — si el
    ciclo tarda más días que Fr, el diseño no alcanza a regar a tiempo (dato que esta función no
    tiene, se arma en el llamador). Sin estos parámetros (Goteo/Microaspersión, o Aspersión/
    Carrete sin horas disponibles declaradas), cae al comportamiento anterior (todo en un día).

    **`fr_adj_dias` / `cabe_en_ciclo_ok` (ago-2026) — corrige comparación ciclo-vs-día cuando
    ni una postura cabe en un día.** Si `posturas_dia_ext` es 0 (las horas disponibles no
    alcanzan ni para UNA postura), el bloque de arriba no puede armar un "día real" — antes,
    en ese caso, `tiempo_total_dia_hr` caía al cálculo del CICLO completo (N° posturas × tiempo
    de riego) pero seguía comparándose contra `horas_disponibles_dia` (UN día) vía
    `cabe_en_horas_disponibles`, una comparación ciclo-vs-día inválida que exageraba el déficit
    (ej. "131h de riego vs. 15h/día disponibles" cuando en realidad hay Fr días completos para
    regar, no uno). Ahora, si se pasa `fr_adj_dias` (la Fr ajustada del ciclo — ya la calcula
    `cadena_agronomica()` y el llamador la tiene a mano), se agrega un chequeo PRIMARIO y
    siempre en la base correcta: `tiempo_total_ciclo_hr` (N° posturas/sectores × tiempo de
    riego — el total del ciclo completo, tenga o no `posturas_dia_ext`) vs.
    `horas_disponibles_ciclo_hr` (horas disponibles por día × Fr días) → `cabe_en_ciclo_ok`.
    Este reemplaza a `cabe_en_horas_disponibles` como el veredicto de viabilidad temporal;
    `tiempo_total_dia_hr`/`cabe_en_horas_disponibles` se siguen publicando SOLO cuando
    describen de verdad "un día real" (con `posturas_dia_ext` > 0) — en el caso degenerado
    (`posturas_dia_ext == 0`) se omiten en vez de mostrar la comparación inválida.

    **Acumulador REQUERIDO — `acumulador_requerido` (ago-2026, ITT-03 §1):** distinto de
    `acumulador_ok` (que solo se calcula si el consultor YA declaró un volumen de estanque). Acá
    se determina si el diseño NECESITA uno: obligatorio cuando el caudal de operación del sector
    de mayor gasto supera el caudal continuo disponible — salvo que la fuente sea de aguas
    SUPERFICIALES (`es_fuente_superficial=True`) y la diferencia sea menor a un 20%
    (`diferencia_caudal_operacion_pct`), caso en que la excepción de ITT-03 exime del
    acumulador. Si el proyecto no declaró volumen de acumulador y `acumulador_requerido` es
    True, el llamador debe observarlo como falta de antecedente, no como error de cálculo.

    **Balance diario de volumen — corregido a base de 24 horas (ago-2026):** antes se comparaba
    el volumen de UN CICLO completo (Q_requerido×Tiempo_riego, que en Aspersión/Carrete son Fr
    días de agua) contra 1 día de la fuente — comparación inválida que el propio texto "L/día"
    ocultaba. Ahora usa Db_diario (ETc/Ef, ya disponible arriba) × superficie, la MISMA base de
    24 horas que la superficie segura — así ambos comparten el mismo criterio ITT-03. El volumen
    de un ciclo completo sigue existiendo, correctamente, como base del volumen mínimo del
    acumulador (`volumen_minimo_estanque_l`) — ese es un cálculo distinto, sobre cuánto debe
    aportar el estanque DURANTE el riego de un día, no sobre el balance de 24 horas.

    **`horas_disponibles_turno`/`periodo_turno_dias` (ago-2026) — caudal disponible NO continuo,
    por turnos.** Todo lo de arriba asume que `caudal_disponible_ls` está disponible las 24 horas
    del día. Hay proyectos donde el derecho es alto pero de uso intermitente — turnos de una
    comunidad de canalistas, disponible solo cierta cantidad de horas cada cierta cantidad de
    días (una semana, 15 días, un mes...) — y sin este dato la app comparaba el caudal nominal
    (el que corre MIENTRAS el turno está abierto) como si fuera continuo, concluyendo "sobra
    caudal, no hace falta acumulador" cuando en realidad el problema es de continuidad, no de
    magnitud. (Distinto del "derecho eventual" de la DGA/ITT-01 — categoría legal con su propio
    factor ×0,5, que es un chequeo textual del ítem de disponibilidad de aguas, no de este motor
    — acá se trata la disponibilidad HORARIA de uso, sea el derecho eventual o permanente.)

    `periodo_turno_dias` es cada cuántos días se repite el turno — 7 si no se declara (turno
    semanal, el caso más común; ago-2026: el campo era fijo a "horas por SEMANA" hasta que el
    usuario hizo notar que un turno cada 15 días o un mes no entra ahí sin que el consultor
    convierta el número a mano — se generaliza el período en vez de forzar esa conversión).
    Si se declara `horas_disponibles_turno`, se deriva un caudal promedio equivalente =
    `caudal_disponible_ls × horas_disponibles_turno / (periodo_turno_dias × 24)` y se usa ESE
    valor — no el nominal — en las verificaciones que son preguntas de BALANCE DE VOLUMEN en el
    tiempo (superficie segura, balance diario, acumulador requerido, volumen mínimo del estanque
    y sus datos informativos).

    **Volumen mínimo del estanque — corregido a ΔQ×UN día, no ciclo completo menos un día de
    aporte (ago-2026, bug real detectado al agregar el caudal por turnos):** la fórmula anterior
    (`V_ciclo − Caudal_fuente × Tiempo_total_día`) resta el aporte de la fuente durante SOLO un
    día de riego activo del volumen del CICLO COMPLETO (que en Aspersión/Carrete multi-día son
    varios días) — no cuenta que la fuente, si es continua, sigue aportando en los días
    siguientes del mismo ciclo y durante las horas sin riego de cada día, reponiendo el estanque
    antes de la siguiente sesión (exactamente el razonamiento de "así como se saca agua, entra
    agua" que ya modelaban, de forma separada, los datos informativos `delta_q_estanque_ls`/
    `autonomia_estanque_hr` — el comentario del código afirmaba que ambos chequeos eran
    "algebraicamente equivalentes", pero solo lo eran cuando el ciclo cabe en UN día (Goteo/
    Microaspersión, o Aspersión/Carrete sin multi-día) — en el caso multi-día real divergían
    hasta 3× en las pruebas). Ahora `volumen_minimo_estanque_l = ΔQ × Tiempo total de UN día ×
    3.600` (la MISMA fórmula que ya usaban esos datos informativos) es la ÚNICA fórmula — se
    dimensiona para sostener el déficit de UN día representativo del ciclo (asumiendo que la
    fuente repone durante las horas sin riego y los días siguientes), no para todo el ciclo de
    una sola vez. `v_ciclo_l` se sigue calculando y mostrando (informativo — volumen total que
    exige el ciclo completo), pero ya NO se usa para el volumen mínimo del estanque.
    `n_sectores`/`tiempo_riego`/`caudal_operacion_ls` (dimensionamiento de la red — cuánto
    circula MIENTRAS se opera) siguen usando el caudal NOMINAL a propósito: cuando el turno está
    abierto, el caudal real que corre por la tubería es el nominal, no el promedio — reducirlo
    ahí sería un error distinto. Sin este parámetro (caso continuo, el de siempre), el caudal
    "nominal" y el "efectivo" son el mismo número — comportamiento idéntico al de antes."""
    r = {}
    if not db_mm_dia:
        return r
    db_diario = db_diario_mm_dia if db_diario_mm_dia else db_mm_dia
    demanda_ls_ha = db_diario / 8.64
    r["demanda_ls_ha"] = round(demanda_ls_ha, 4)

    # Caudal disponible EFECTIVO (promedio en el tiempo) vs. NOMINAL (el que corre mientras el
    # turno está abierto) — ver docstring. Sin turno declarado, son el mismo valor.
    caudal_efectivo_ls = caudal_disponible_ls
    if caudal_disponible_ls and horas_disponibles_turno is not None:
        periodo = periodo_turno_dias if periodo_turno_dias else 7
        caudal_efectivo_ls = caudal_disponible_ls * horas_disponibles_turno / (periodo * 24)
        r["caudal_disponible_nominal_ls"] = round(caudal_disponible_ls, 3)
        r["caudal_disponible_efectivo_ls"] = round(caudal_efectivo_ls, 3)
        r["horas_disponibles_turno"] = horas_disponibles_turno
        r["periodo_turno_dias"] = periodo

    # Superficie de riego segura: SOLO el caudal de la fuente (v104 — el acumulador ya no se
    # suma acá, ver docstring). Con turno declarado, usa el caudal EFECTIVO (promedio) — es una
    # pregunta de volumen disponible en el tiempo, no de caudal instantáneo.
    if caudal_efectivo_ls and demanda_ls_ha:
        r["superficie_segura_ha"] = round(caudal_efectivo_ls / demanda_ls_ha, 4)

    # Balance diario de volumen — EN BASE A 24 HORAS (ITT-03 §1), con Db_diario (ETc/Ef, sin Fr)
    # y no con el Db del ciclo. Independiente de precipitación/tiempo de riego: solo necesita
    # superficie y caudal de la fuente, igual que la superficie segura de arriba.
    # (ago-2026 — corrige bug: antes esta cifra se calculaba con Q_requerido×Tiempo_riego, que
    # es el volumen de UN CICLO completo (Fr días) para Aspersión/Carrete, no de UN día; el
    # texto "L/día" resultante confundía al consultor. Ese volumen de ciclo sigue existiendo
    # más abajo, correctamente, como base del volumen mínimo del acumulador.)
    if superficie_ha and caudal_efectivo_ls:
        v_dia_requerido_l = db_diario * superficie_ha * 10000
        r["v_requerido_dia_l"] = round(v_dia_requerido_l, 0)
        v_fuente_dia_l = caudal_efectivo_ls * 24 * 3600
        r["v_fuente_dia_l"] = round(v_fuente_dia_l, 0)
        r["balance_diario_ok"] = v_dia_requerido_l <= v_fuente_dia_l

    tiempo_riego = None
    if tiempo_postura_ext is not None:
        # Carrete: tiempo geométrico de postura (INIA-Carillanca), no Db/PP — ver docstring.
        tiempo_riego = tiempo_postura_ext
        r["tiempo_riego_hr"] = round(tiempo_riego, 2)
    elif precipitacion_mmhr:
        tiempo_riego = db_mm_dia / precipitacion_mmhr
        r["tiempo_riego_hr"] = round(tiempo_riego, 2)

    if tiempo_riego and superficie_ha:
        q_requerido_total_ls = None
        if precipitacion_mmhr:
            q_requerido_total_ls = precipitacion_mmhr * superficie_ha * 10000 / 3600
            r["q_requerido_total_ls"] = round(q_requerido_total_ls, 4)

        vol_litros = (volumen_acumulador_m3 or 0) * 1000
        q_estanque_ls = (vol_litros / (tiempo_riego * 3600)) if vol_litros else 0.0

        # n_sectores: (1) posturas geométricas conocidas; (2) Carrete sin viento — Q de equipo
        # disponible pero N no calculable, se omiten T_ciclo y bloques derivados; (3) por caudal
        # (Goteo/Microaspersión, comportamiento histórico).
        n_sectores = None
        if n_posturas_ext is not None:
            # Aspersión/Carrete: N° de posturas (geométrico/de equipo), fijo — no se recalcula
            # por caudal ni se reduce con el acumulador.
            n_sectores = max(1, int(n_posturas_ext))
        elif caudal_postura_ext:
            pass  # n_sectores = None: Carrete sin datos de viento
        else:
            if vol_litros:
                r["caudal_estanque_ls"] = round(q_estanque_ls, 3)
            if q_requerido_total_ls is not None and caudal_disponible_ls:
                n_sectores = max(1, math.ceil((q_requerido_total_ls - q_estanque_ls) / caudal_disponible_ls))
            elif q_requerido_total_ls is not None:
                n_sectores = 1

        if n_sectores is not None:
            r["n_sectores"] = n_sectores

        # Bloques que requieren N° de sectores/posturas conocido.
        tiempo_total_dia = None
        if n_sectores is not None:
            # Tiempo total del CICLO completo (N° posturas/sectores × tiempo de riego) — base
            # siempre válida, independiente de si una postura individual cabe en un día. Chequeo
            # PRIMARIO de viabilidad temporal cuando se conoce la Fr ajustada del ciclo.
            tiempo_total_ciclo = n_sectores * tiempo_riego
            r["tiempo_total_ciclo_hr"] = round(tiempo_total_ciclo, 2)
            if horas_disponibles_dia and fr_adj_dias:
                horas_disponibles_ciclo = horas_disponibles_dia * fr_adj_dias
                r["horas_disponibles_ciclo_hr"] = round(horas_disponibles_ciclo, 2)
                r["cabe_en_ciclo_ok"] = tiempo_total_ciclo <= horas_disponibles_ciclo

            # Tiempo total de UN día real — para Aspersión/Carrete (posturas), NO son todas las
            # posturas en un solo día: usa las posturas/día reales (ya limitadas por horas
            # disponibles en postura_aspersion()/diseno_carrete()) y reporta cuántos días toma el
            # ciclo completo. Si ni una postura cabe en un día (posturas_dia_ext == 0), no hay
            # "día real" que describir — no se publica (el chequeo correcto es cabe_en_ciclo_ok),
            # pero `tiempo_total_dia` sigue necesitando un valor para el volumen mínimo del
            # acumulador de más abajo — cae al ciclo completo (mismo criterio que Goteo/Micro).
            tiempo_total_dia = tiempo_total_ciclo
            if n_posturas_ext is not None:
                if posturas_dia_ext:
                    tiempo_total_dia = min(n_sectores, posturas_dia_ext) * tiempo_riego
                    r["dias_necesarios"] = (dias_necesarios_ext if dias_necesarios_ext is not None
                                             else math.ceil(n_sectores / posturas_dia_ext))
                    r["tiempo_total_dia_hr"] = round(tiempo_total_dia, 2)
                    if horas_disponibles_dia:
                        r["cabe_en_horas_disponibles"] = tiempo_total_dia <= horas_disponibles_dia
            else:
                r["tiempo_total_dia_hr"] = round(tiempo_total_dia, 2)
                if horas_disponibles_dia:
                    r["cabe_en_horas_disponibles"] = tiempo_total_dia <= horas_disponibles_dia

        # Caudal de operación de la red: para Aspersión/Carrete (posturas) es GEOMÉTRICO/de
        # equipo — N_aspersores × Q_aspersor (Aspersión) o Q_diseño del cañón (Carrete) — el
        # caudal que efectivamente circula mientras opera UNA postura, fijo por el marco/equipo
        # elegido, NO por cuántas posturas hacen falta para cubrir el predio. Dividir
        # Q_requerido/N_posturas (fórmula de "sectores" por caudal, correcta solo en Goteo/
        # Microaspersión) da un número distinto y conceptualmente equivocado para posturas —
        # ago-2026, auditoría técnica, diferencia confirmada con datos reales (0,5% a 30%).
        caudal_operacion_ls = None
        if caudal_postura_ext:
            caudal_operacion_ls = caudal_postura_ext
        elif n_sectores is not None and q_requerido_total_ls is not None:
            caudal_operacion_ls = q_requerido_total_ls / n_sectores
        if caudal_operacion_ls is not None:
            r["caudal_operacion_ls"] = round(caudal_operacion_ls, 3)

        # Acumulador REQUERIDO (ITT-03 §1): obligatorio si el caudal de operación del sector de
        # mayor gasto supera el caudal disponible — salvo, en aguas superficiales, si la
        # diferencia es menor a un 20%. Con turno declarado, contra el caudal EFECTIVO (promedio
        # en el tiempo): aunque el nominal alcance mientras el turno está abierto, si la fuente
        # no repone en promedio lo que exige la operación, igual hace falta acumular para cubrir
        # las horas sin turno.
        if caudal_operacion_ls is not None and caudal_efectivo_ls:
            excede = caudal_operacion_ls > caudal_efectivo_ls
            if excede:
                diff_pct = (caudal_operacion_ls - caudal_efectivo_ls) / caudal_efectivo_ls
                r["diferencia_caudal_operacion_pct"] = round(diff_pct * 100, 1)
                excepcion = es_fuente_superficial is True and diff_pct < 0.20
                r["acumulador_requerido"] = not excepcion
            else:
                r["acumulador_requerido"] = False

        # Volumen del ciclo completo — informativo (cuánta agua exige el ciclo entero), ya NO es
        # la base del volumen mínimo del estanque (ver docstring, bug corregido ago-2026).
        if q_requerido_total_ls is not None:
            v_ciclo_l = q_requerido_total_ls * tiempo_riego * 3600
            r["v_ciclo_l"] = round(v_ciclo_l, 0)

        if caudal_operacion_ls is not None and caudal_efectivo_ls and vol_litros and tiempo_total_dia is not None:
            # Volumen mínimo del estanque = ΔQ × Tiempo total de UN día × 3.600 — dimensiona para
            # sostener el déficit de UN día representativo del ciclo (la fuente, si es continua,
            # repone durante las horas sin riego y los días siguientes del ciclo — ver docstring).
            delta_q_ls = caudal_operacion_ls - caudal_efectivo_ls
            r["delta_q_estanque_ls"] = round(max(delta_q_ls, 0.0), 3)
            v_min_l = max(0.0, delta_q_ls) * tiempo_total_dia * 3600
            r["volumen_minimo_estanque_l"] = round(v_min_l, 0)
            r["acumulador_ok"] = vol_litros >= v_min_l
            # Datos informativos del aporte del estanque (Diseñador v106, `evalAcum`).
            if delta_q_ls > 0:
                r["autonomia_estanque_hr"] = round(vol_litros / (delta_q_ls * 3600), 2)
            r["tiempo_llenado_estanque_hr"] = round(vol_litros / (caudal_efectivo_ls * 3600), 2)

    return r


def precipitacion_localizado(caudal_emisor_lhr: float, dist_hileras_m: float,
                             esp_emisores_m: float, n_lineas: float = None) -> dict:
    """Precipitación del sistema (mm/hr) de Goteo/Microaspersión derivada del emisor y el marco
    (nov-2026): I = (q_emisor[l/hr] × N° de líneas de emisor) / (distancia entre hileras[m] ×
    espaciamiento entre emisores[m]) — 1 l/hr/m² = 1 mm/hr. Es la misma relación del Diseñador de
    Riego (`calcGE`: I = q·N/(DEH·DSH)); en goteo la precipitación NO se elige, resulta del emisor y
    el marco. El ITT-03 pide declararla como PP en el Cuadro Resumen del Diseño Agronómico; si el
    consultor no la declara (o para compararla), se deriva acá. Sin N° de líneas se asume 1
    (`asumio_1_linea`). None si falta el caudal del emisor o alguna distancia."""
    if not (caudal_emisor_lhr and dist_hileras_m and esp_emisores_m):
        return None
    n = n_lineas if (n_lineas and n_lineas > 0) else 1
    return {"pp_mmhr": round(caudal_emisor_lhr * n / (dist_hileras_m * esp_emisores_m), 3),
            "n_lineas": n, "asumio_1_linea": not (n_lineas and n_lineas > 0)}


def verificacion_vib(vib_mmhr: float, precipitacion_mmhr: float) -> dict:
    """Verifica que la Velocidad de Infiltración Básica (VIB) del suelo supere la precipitación
    (velocidad de aplicación) del sistema de riego — si no, hay riesgo de escorrentía. Aplica
    solo a Aspersión (Goteo no la usa — aplica agua directo al bulbo húmedo, no en área). Mismo
    criterio del Diseñador de Riego ("VIB > VA" en aspersión, "Pls ≤ VIB" en microaspersión)."""
    if not vib_mmhr or not precipitacion_mmhr:
        return {}
    return {"vib_ok": vib_mmhr > precipitacion_mmhr}


def postura_aspersion(caudal_aspersor_m3h: float, espaciamiento_aspersores_m: float,
                      espaciamiento_laterales_m: float, n_aspersores: float,
                      superficie_ha: float, vib_mmhr: float = None,
                      db_mm: float = None, horas_disponibles_dia: float = None,
                      tiempo_traslado_hr: float = 0.5, tipo_aspersion: str = None,
                      n_aspersores_total: float = None) -> dict:
    """`tipo_aspersion` (dic-2026): "cobertura_total" | "semimovil" | "movil" | None. En COBERTURA
    TOTAL los emisores no se mueven: están TODOS instalados y se riega por sectores/etapas, con
    `n_aspersores` = los que operan a la vez en un sector. La geometría es la misma (lo que abajo se
    llama postura es el sector), pero no hay traslado y se agrega `n_aspersores_requeridos` =
    ⌈Superficie / marco⌉, los que deben estar en diseño, planos, cubicación y presupuesto
    (`aspersores_cubren_ok` contra `n_aspersores_total` declarado, 10 % de holgura por bordes).
    El traslado solo se descuenta si el tipo es móvil o semimóvil: si el expediente no lo dice, no
    se supone movimiento.

    Recalcula la distribución por POSTURAS de un sistema de Aspersión — mismo criterio del
    Diseñador de Riego (`calcAspP`). Aspersión NO riega por "sectores" (concepto de
    `verificacion_diseno_riego`, que reparte el caudal requerido entre el caudal disponible —
    pensado para Goteo/Microaspersión): mueve un grupo FIJO de aspersores (`n_aspersores`, con su
    marco de espaciamiento) de una posición a otra, y cada posición es una "postura". El N° de
    posturas es geométrico (superficie total / superficie que cubre una postura), no depende del
    caudal disponible — por eso puede no coincider con el "N° de sectores" genérico, y es el que
    corresponde comparar contra lo que declara el consultor (el propio Diseñador anota
    "N_posturas = ⌈A_total/A_pos⌉ (= Fr)" — una vuelta completa de posturas equivale al ciclo de
    riego).

    VA[mm/hr]        = Q_aspersor[l/hr] / Marco[m²] = (Q_aspersor×1.000) / (Esp.asp×Esp.lat)
    A_postura[ha]    = Esp.asp × Esp.lat × N° aspersores / 10.000
    Q_postura[l/s]   = N° aspersores × Q_aspersor / 3,6           (caudal simultáneo de la postura)
    N_posturas       = ⌈Superficie del proyecto / A_postura⌉
    T_postura[hr]    = Db / VA           (tiempo para aplicar la demanda bruta a esa velocidad —
                       necesita Db, la cadena agronómica completa)
    Posturas/día     = ⌊Horas disponibles / (T_postura + T_traslado)⌋   (T_traslado: 0,5 hr,
                       valor del Diseñador, solo en aspersión móvil/semimóvil)
    Días necesarios  = ⌈N_posturas / Posturas_día⌉  (ago-2026, Diseñador v121 — cuántos días
                       toma completar el ciclo de riego con las posturas/día que rinden las
                       horas disponibles)

    VA, A_postura, Q_postura y N_posturas son independientes del resto de la cadena agronómica
    (no necesitan AD/Dn/Fr/Db) — todos los argumentos salvo `vib_mmhr`/`db_mm`/
    `horas_disponibles_dia` son obligatorios. T_postura y Posturas/día solo se calculan si se
    pasa `db_mm` (y, además, `horas_disponibles_dia` para Posturas/día); Días_necesarios solo si
    Posturas/día resulta mayor que 0 (con menos horas que un traslado+postura, no se puede regar
    ni una postura al día — no hay ciclo posible que reportar)."""
    if not all([caudal_aspersor_m3h, espaciamiento_aspersores_m, espaciamiento_laterales_m,
                n_aspersores, superficie_ha]):
        return {}
    va_mmhr = (caudal_aspersor_m3h * 1000) / (espaciamiento_aspersores_m * espaciamiento_laterales_m)
    sup_postura_ha = (espaciamiento_aspersores_m * espaciamiento_laterales_m * n_aspersores) / 10000
    q_postura_ls = n_aspersores * caudal_aspersor_m3h / 3.6
    n_posturas = math.ceil(superficie_ha / sup_postura_ha) if sup_postura_ha else 0
    r = {
        "va_mmhr": round(va_mmhr, 2),
        "superficie_postura_ha": round(sup_postura_ha, 3),
        "caudal_postura_ls": round(q_postura_ls, 3),
        "n_posturas": n_posturas,
        "cobertura_total": tipo_aspersion == "cobertura_total",
        "traslado_hr": 0,
        "n_aspersores_requeridos": None,
        "aspersores_cubren_ok": None,
    }
    if tipo_aspersion in ("movil", "semimovil"):
        r["traslado_hr"] = tiempo_traslado_hr if tiempo_traslado_hr is not None else 0.5
    if r["cobertura_total"]:
        r["n_aspersores_requeridos"] = math.ceil(
            superficie_ha * 10000 / (espaciamiento_aspersores_m * espaciamiento_laterales_m) - 1e-9)
        if n_aspersores_total:
            r["aspersores_cubren_ok"] = n_aspersores_total >= 0.9 * r["n_aspersores_requeridos"]
    if vib_mmhr:
        r["vib_ok"] = vib_mmhr > va_mmhr
    if db_mm and va_mmhr:
        tiempo_postura_hr = db_mm / va_mmhr
        r["tiempo_postura_hr"] = round(tiempo_postura_hr, 2)
        if horas_disponibles_dia:
            posturas_dia = math.floor(horas_disponibles_dia / (tiempo_postura_hr + r["traslado_hr"]))
            r["posturas_dia"] = posturas_dia
            if posturas_dia > 0:
                r["dias_necesarios"] = math.ceil(n_posturas / posturas_dia)
    return r


def verificar_unidad_caudal_aspersor(caudal_aspersor_m3h: float, n_aspersores: float,
                                     caudal_declarado_ls: float, tolerancia_pct: float = 10) -> dict:
    """Coherencia cruzada de UNIDADES del caudal del aspersor (ago-2026, caso real reportado por
    el usuario) — detecta el patrón "el expediente da el caudal del aspersor en l/s, la
    extracción lo trata como si fuera m³/hr" (o el error inverso). NINGÚN chequeo de rango físico
    plausible lo detecta: 0,33 "m³/hr" cae perfectamente dentro de lo típico para un aspersor,
    aunque en realidad el consultor escribió 0,33 l/s (=1,188 m³/hr) — el número mal interpretado
    sigue pareciendo razonable en aislamiento, solo se delata al reconstruirlo contra otro dato
    independiente del expediente (mismo principio de "prueba de coherencia cruzada" que pide el
    usuario, no un chequeo de rango).

    Se reconstruye el caudal simultáneo de la postura (N_aspersores × Q_aspersor) de DOS formas:
    - LITERAL: asumiendo que `caudal_aspersor_m3h` efectivamente viene en m³/hr (la unidad que
      pide la extracción) → Q_postura = N×Q_aspersor/3,6 [l/s].
    - REINTERPRETADO: asumiendo que el valor extraído en realidad ya estaba en l/s (typo de
      unidad de la extracción o del propio expediente) → Q_postura = N×Q_aspersor [l/s]
      (sin dividir por 3,6 — si el número "es" l/s, N×ese número YA es l/s).
    Ambas se comparan contra el caudal de diseño/operación que declara el propio consultor
    (`caudal_declarado_ls`, el mismo dato que ya se compara contra Q_postura en otras partes del
    motor). Si la interpretación LITERAL no coincide pero la REINTERPRETADA sí (dentro de
    `tolerancia_pct`), es una señal fuerte de inversión de unidad — mucho más específica que un
    "no coincide" genérico, porque apunta a la causa, no solo al síntoma.

    Devuelve {} si falta algún dato para la prueba. `posible_inversion_unidad=True` SOLO en el
    caso descrito arriba (literal mal, reinterpretado bien) — si ambas interpretaciones fallan,
    o ambas coinciden, o la literal ya coincide, no hay nada que reportar acá (deja el
    diagnóstico al "no coincide" genérico de siempre, que sigue aplicando igual).

    `posible_caudal_agregado_no_individual=True` (ago-2026, caso real distinto del anterior):
    cuando el expediente NO trae el caudal de un aspersor individual, solo un "Caudal de
    Operación"/"Caudal de diseño" AGREGADO de toda la postura junto al N° de aspersores, la
    extracción puede copiar ese número agregado directo en `caudal_aspersor_m3h` — sin convertir
    unidad NI dividir por N°. Ninguna de las dos reconstrucciones de arriba lo detecta (para N>1,
    ni N×Q_agregado/3,6 ni N×Q_agregado se acercan al propio Q_agregado declarado). Se detecta
    comparando `caudal_aspersor_m3h` DIRECTO (sin transformar) contra `caudal_declarado_ls`: si
    coinciden casi exactos y hay más de un aspersor, es el mismo número duplicado en dos campos
    con significado distinto (uno individual, el otro toda la postura) — se reconstruye el valor
    correcto como (`caudal_declarado_ls` / `n_aspersores`) × 3,6."""
    if not caudal_aspersor_m3h or not n_aspersores or not caudal_declarado_ls:
        return {}
    q_postura_literal_ls = n_aspersores * caudal_aspersor_m3h / 3.6
    q_postura_reinterpretado_ls = n_aspersores * caudal_aspersor_m3h
    literal_ok = abs(q_postura_literal_ls - caudal_declarado_ls) / caudal_declarado_ls * 100 <= tolerancia_pct
    reinterpretado_ok = abs(q_postura_reinterpretado_ls - caudal_declarado_ls) / caudal_declarado_ls * 100 <= tolerancia_pct
    r = {
        "q_postura_literal_ls": round(q_postura_literal_ls, 3),
        "q_postura_reinterpretado_ls": round(q_postura_reinterpretado_ls, 3),
    }
    if not literal_ok and reinterpretado_ok:
        r["posible_inversion_unidad"] = True
    elif n_aspersores > 1 and abs(caudal_aspersor_m3h - caudal_declarado_ls) / caudal_declarado_ls * 100 <= tolerancia_pct:
        r["posible_caudal_agregado_no_individual"] = True
        r["caudal_aspersor_reconstruido_m3h"] = round((caudal_declarado_ls / n_aspersores) * 3.6, 3)
    return r


def verificar_q_necesario_aspersion(caudal_postura_ls: float, etc_mmdia: float, superficie_ha: float,
                                     eficiencia_pct: float, horas_disponibles_dia: float) -> dict:
    """Q mínimo necesario para cubrir la demanda agronómica de Aspersión (oct-2026, Diseñador de
    Riego v135, `calcAspP`) — mismo patrón que `verificar_q_necesario_carrete`, que ya existía
    para Carrete desde v134:

    Q_necesario [l/s] = ETc(mm/día) × 10.000(m²/ha) × Sup(ha) / (Ef × TRD(hr) × 3600)

    Fr se cancela algebraicamente en la ecuación completa — no interviene. Se llama DESPUÉS de
    `cadena_agronomica()` (para ETc) y de `postura_aspersion()` (para el caudal real de la
    postura, `caudal_postura_ls` = N° aspersores × Q_aspersor/3,6 — a diferencia del Carrete,
    Aspersión no tiene margen de sobredimensionamiento que restar: la postura ya es el caudal
    BASE del equipo, se compara directo contra ella).

    Caso de prueba (v135): ETc=4,839 mm/día, Sup=2,3 ha, Ef=75%, TRD=20 hr → Q_necesario=2,061
    l/s. Con 2 aspersores de 5,3 m³/hr → Q_postura=2,944 l/s → cubre la demanda."""
    r = {}
    if etc_mmdia and superficie_ha and horas_disponibles_dia and eficiencia_pct is not None:
        ef_frac = eficiencia_pct / 100
        q_nec = (etc_mmdia * 10000 * superficie_ha) / (ef_frac * horas_disponibles_dia * 3600)
        r["q_necesario_ls"] = round(q_nec, 3)
        if caudal_postura_ls is not None:
            r["equipo_cubre_demanda"] = caudal_postura_ls >= q_nec * 0.999
    return r


# ── Carrete de riego (cañón viajero): modelo INIA-Carillanca 2001 (Simpfendörfer) ───────────

ANGULO_SECTOR_CARRETE_DEG = 210    # ángulo de sector INIA por DEFECTO (usado solo si el
                                    # expediente no lo declara — rango recomendado 200-220°)
ANGULO_SECTOR_CARRETE_MIN = 200    # rango recomendado INIA — fuera de este rango, advertir
ANGULO_SECTOR_CARRETE_MAX = 220
VIB_MINIMA_CARRETE_MMHR = 7.5      # INIA-Carillanca: mínimo exigido para que el suelo sea apto


def _pct_espaciamiento_viento(vv_ms: float) -> float:
    """Porcentaje del diámetro mojado usado como espaciamiento entre franjas del cañón, según
    la velocidad del viento — tabla INIA-Carillanca (Cuadro 1), igual que el Diseñador de Riego."""
    if vv_ms <= 1:
        return 0.80
    if vv_ms <= 2.5:
        return 0.75
    if vv_ms <= 5:
        return 0.625
    return 0.525


def diseno_carrete(caudal_catalogo_m3h: float, margen_sobredim_pct: float, radio_alcance_m: float,
                   velocidad_viento_ms: float, longitud_franja_m: float, velocidad_avance_mh: float,
                   superficie_ha: float, vib_mmhr: float = None, horas_disponibles_dia: float = None,
                   tiempo_cambio_postura_hr: float = None, angulo_sector_deg: float = None,
                   ancho_potrero_m: float = None) -> dict:
    """Recalcula los parámetros de operación de un carrete de riego (cañón viajero) con el
    modelo INIA-Carillanca 2001 (Simpfendörfer) — la misma fórmula que usa el Diseñador de Riego
    (`calcCarP`, leída directo de su código fuente). A diferencia de goteo/microaspersión/
    aspersión (turnos con agotamiento AD→Dn→Fr→Db), el carrete no se diseña por "sectores de
    riego" sino por POSTURAS del cañón — posiciones sucesivas donde se detiene a regar una
    franja de terreno.

    Q_diseño[m³/hr]  = Q_catálogo × (1 + margen/100)      — sobredimensionado 15-20% (INIA:
                       cubre viento fuerte, mayor demanda del cultivo o averías)
    D_mojado[m]      = 2 × Radio de alcance
    %viento          = 80% (viento≤1 m/s) · 75% (≤2,5) · 62,5% (≤5) · 52,5% (>5)  — INIA Cuadro 1
    E_franjas[m]     = D_mojado × %viento                 — espaciamiento entre pasadas del cañón
    PP[mm/hr]        = Q_diseño / (π×(0,9×Radio)²) × (α/360) × 1000   — pluviometría media,
                       α=`angulo_sector_deg` si el expediente lo declara; si no, 210° por
                       defecto INIA (rango recomendado 200-220°; ago-2026 — antes α estaba fijo
                       en 210° sin extraerlo, y el ángulo mueve la PP hasta ±5% entre los
                       extremos del rango — relevante porque PP se compara contra la VIB y
                       contra el mínimo INIA de 7,5 mm/hr)
    A_postura[ha]    = (Longitud de franja × E_franjas) / 10.000
    N_posturas       = ⌈Superficie del proyecto / A_postura⌉
    L_manguera[m]    = máx(Longitud de franja/2 − 2/3×Radio, 10)
    Ti[hr]           = (2/3×Radio / V_avance) × (α/360)
    Tfe[hr]          = (2/3×Radio / V_avance) × (1 − α/360)
    T_postura[hr]    = L_manguera/V_avance + Ti + máx(Tfe, 0)
    Posturas/día     = ⌊Horas disponibles / (T_postura + T_cambio_postura)⌋   (ago-2026,
                       Diseñador v121 — T_cambio_postura: 1,5 hr por defecto si no se declara,
                       INIA-Carillanca: ≈1 hr cambio de posición + ≈0,5 hr puesta en posición)
    Días necesarios  = ⌈N_posturas / Posturas_día⌉

    Verificación VIB — DISTINTA de la de Aspersión (`verificacion_vib`, que compara contra la
    Precipitación del sistema declarada libremente por el consultor): acá el umbral es FIJO en
    7,5 mm/hr (INIA-Carillanca exige ese mínimo para que el suelo sea apto para carrete, sin
    importar el cañón elegido), y además se compara la VIB contra la Pluviometría (PP) recién
    calculada, no contra un dato declarado aparte.

    ADITIVO, no todo-o-nada (ago-2026): antes exigía los 6 datos base a la vez y devolvía {} si
    faltaba cualquiera. El usuario advirtió que, en la práctica, lo único que casi nunca se logra
    extraer del expediente es la velocidad del viento de diseño (y la VIB) — y esos dos datos NO
    son necesarios para Q_diseño, D_mojado, PP ni T_postura. Ahora cada resultado se calcula si
    están los datos que necesita — mismo criterio que el resto de `calculos_riego.py`
    (`verificacion_diseno_riego`, `cadena_agronomica`). Dependencias reales de cada salida:
      Q_diseño          → caudal_catalogo_m3h
      D_mojado          → radio_alcance_m
      PP                → caudal_catalogo_m3h, radio_alcance_m (NO necesita viento)
      E_franjas         → radio_alcance_m, velocidad_viento_ms
      A_postura         → longitud_franja_m, E_franjas (⇒ además radio y viento)
      N_posturas        → A_postura, superficie_ha
      T_postura         → radio_alcance_m, velocidad_avance_mh, longitud_franja_m (NO necesita
                          viento ni superficie)
      Posturas/día      → T_postura, horas_disponibles_dia (NO necesita viento ni N_posturas)
      Días necesarios   → Posturas/día, N_posturas (⇒ sí necesita viento, indirectamente)
    A diferencia de una verificación silenciosa, esta app NUNCA asume un viento medio por sector o
    suelo (a diferencia del Diseñador de Riego, que si el campo llega vacío completa un valor
    sugerido según su tabla INIA — ver `c-fv` en `exportar_disenador.py`): sin el dato declarado,
    los resultados que dependen de él simplemente no se calculan."""
    r = {}
    margen = margen_sobredim_pct if margen_sobredim_pct is not None else 15
    alfa = angulo_sector_deg if angulo_sector_deg is not None else ANGULO_SECTOR_CARRETE_DEG

    q_diseno_m3h = None
    if caudal_catalogo_m3h:
        q_diseno_m3h = caudal_catalogo_m3h * (1 + margen / 100)
        r["q_diseno_m3h"] = round(q_diseno_m3h, 1)
        r["q_diseno_ls"] = round(q_diseno_m3h / 3.6, 2)

    d_mojado = 2 * radio_alcance_m if radio_alcance_m else None
    if d_mojado is not None:
        r["d_mojado_m"] = round(d_mojado, 1)

    pp_mmhr = None
    if q_diseno_m3h and radio_alcance_m:
        pp_mmhr = q_diseno_m3h / (math.pi * (0.9 * radio_alcance_m) ** 2) * (alfa / 360) * 1000
        r["pluviometria_mmhr"] = round(pp_mmhr, 1)
        if vib_mmhr:
            r["vib_supera_pp"] = vib_mmhr > pp_mmhr
            r["vib_cumple_minimo_inia"] = vib_mmhr >= VIB_MINIMA_CARRETE_MMHR

    esp_franja = None
    if d_mojado is not None and velocidad_viento_ms is not None:
        esp_franja = d_mojado * _pct_espaciamiento_viento(velocidad_viento_ms)
        # Ancho del potrero (dic-2026, manual INIA-Carillanca paso 4): el espaciamiento
        # recomendado por viento se ajusta a un N° ENTERO de franjas, redondeando hacia arriba
        # para no superarlo — ej. 495 m / 91,5 m = 5,4 → 6 franjas → E = 82,5 m. Ese E ajustado
        # rige todo lo que sigue (Sup./postura, N° posturas, velocidad de avance).
        if ancho_potrero_m:
            n_franjas = max(1, math.ceil(ancho_potrero_m / esp_franja - 1e-9))
            r["espaciamiento_recomendado_m"] = round(esp_franja, 1)
            r["n_franjas"] = n_franjas
            esp_franja = ancho_potrero_m / n_franjas
        r["espaciamiento_franjas_m"] = round(esp_franja, 1)

    sup_postura_ha = None
    if longitud_franja_m and esp_franja is not None:
        sup_postura_ha = (longitud_franja_m * esp_franja) / 10000
        r["superficie_postura_ha"] = round(sup_postura_ha, 3)
        # Sin redondear — para `verificar_superficie_cubrible_carrete()`, que la multiplica por
        # Posturas/día. El Diseñador de Riego (JS) hace lo mismo: `fd(supPos,3)` solo formatea la
        # pantalla, el cálculo de Sup./día sigue usando el float `supPos` completo — redondear
        # ACÁ antes de multiplicar introduce una diferencia de ~0,01 ha vs. el Diseñador (oct-2026,
        # detectado al portar el chequeo: 25,66 ha en vez de 25,65 ha del caso de prueba oficial).
        r["_superficie_postura_ha_exacta"] = sup_postura_ha

    n_posturas = None
    if sup_postura_ha and superficie_ha:
        n_posturas = math.ceil(superficie_ha / sup_postura_ha)
        r["n_posturas"] = n_posturas

    t_postura_hr = None
    if radio_alcance_m and velocidad_avance_mh and longitud_franja_m:
        l_manguera = max(longitud_franja_m / 2 - (2 / 3) * radio_alcance_m, 10)
        ti = (2 / 3 * radio_alcance_m / velocidad_avance_mh) * (alfa / 360)
        tfe = (2 / 3 * radio_alcance_m / velocidad_avance_mh) * (1 - alfa / 360)
        t_postura_hr = l_manguera / velocidad_avance_mh + ti + max(tfe, 0)
        r["tiempo_postura_hr"] = round(t_postura_hr, 2)

    if t_postura_hr is not None and horas_disponibles_dia:
        t_cambio = tiempo_cambio_postura_hr if tiempo_cambio_postura_hr is not None else 1.5
        posturas_dia = max(0, math.floor(horas_disponibles_dia / (t_postura_hr + t_cambio)))
        r["posturas_dia"] = posturas_dia
        if posturas_dia > 0 and n_posturas is not None:
            r["dias_necesarios"] = math.ceil(n_posturas / posturas_dia)

    if pp_mmhr is not None or t_postura_hr is not None:
        r["angulo_sector_deg"] = alfa
        r["angulo_sector_declarado"] = angulo_sector_deg is not None
        if angulo_sector_deg is not None and not (ANGULO_SECTOR_CARRETE_MIN <= angulo_sector_deg <= ANGULO_SECTOR_CARRETE_MAX):
            r["angulo_sector_fuera_rango"] = True

    # TRD > 24h: validación bloqueante — TRD es tiempo de riego DIARIO, no de una pasada completa.
    if horas_disponibles_dia is not None:
        r["trd_supera_24h"] = horas_disponibles_dia > 24

    return r


def verificar_q_necesario_carrete(q_diseno_ls: float, etc_mmdia: float, superficie_ha: float,
                                   eficiencia_pct: float, horas_disponibles_dia: float,
                                   q_catalogo_ls: float = None) -> dict:
    """Q mínimo necesario para cubrir la demanda agronómica del Carrete (cañón viajero).

    Minuta Paso B del Diseñador de Riego (calcCarP, v134):
    Q_necesario [l/s] = ETc(mm/día) × 10.000(m²/ha) × Sup(ha) / (Ef × TRD(hr) × 3600)

    Fr se cancela algebraicamente en la ecuación completa (aparece igual en numerador y
    denominador) — no interviene. Se llama DESPUÉS de cadena_agronomica() para tener ETc.

    Comparar contra Q_catálogo (sep-2026: antes comparaba contra Q_diseño = Q_catálogo×(1+margen)
    — el margen de sobredimensionamiento ya compensa viento/averías; el criterio agronómico exige
    que el equipo BASE alcance, no su versión sobredimensionada). `q_diseno_ls` se sigue
    recibiendo para mostrarlo; la comparación usa `q_catalogo_ls` si se pasa, si no cae a
    `q_diseno_ls` (compatibilidad con llamadas sin ese parámetro). `q_catalogo_ls` también se
    agrega al dict de resultado para que las plantillas lo muestren con la etiqueta correcta.

    Caso de prueba (v134): ETc=4,70 mm/día, Sup=3,68 ha, Ef=75%, TRD=34,3 hr
    → Q_necesario = 1,868 l/s (y TRD>24h dispara alerta por separado)."""
    r = {}
    if etc_mmdia and superficie_ha and horas_disponibles_dia and eficiencia_pct is not None:
        ef_frac = eficiencia_pct / 100
        q_nec = (etc_mmdia * 10000 * superficie_ha) / (ef_frac * horas_disponibles_dia * 3600)
        r["q_necesario_ls"] = round(q_nec, 3)
        if q_catalogo_ls is not None:
            r["q_catalogo_ls"] = round(q_catalogo_ls, 3)
        q_comp = q_catalogo_ls if q_catalogo_ls is not None else q_diseno_ls
        if q_comp is not None:
            r["equipo_cubre_demanda"] = q_comp >= q_nec * 0.999
    return r


def verificar_superficie_cubrible_carrete(n_posturas: int, superficie_postura_ha: float,
                                           posturas_dia: int, fr_adj_dias: int,
                                           superficie_ha: float) -> dict:
    """Superficie máxima cubrible por el carrete dentro del ciclo de riego — chequeo NUEVO (oct-
    2026, Diseñador de Riego v135, `calcCarP`), COMPLEMENTO al de caudal
    (`verificar_q_necesario_carrete`, que ya existía): verifica que el equipo, operando las
    posturas necesarias, alcance a regar TODA la superficie del proyecto antes de que se cumpla
    la frecuencia de riego (Fr) exigida por el Diseño Agronómico — un cañón puede tener caudal de
    sobra y aun así no alcanzar a cubrir el predio si el calendario de posturas es muy lento.

    Sup./día [ha/día]       = Posturas/día × Sup./postura   (modo con una sola franja uniforme —
                              el único que soporta `diseno_carrete()`; el Diseñador también
                              admite posturas NO uniformes declaradas fila por fila —franjas de
                              largo distinto por postura—, caso en que usa en su lugar
                              Σ Sup.postura_declarada / Días_necesarios. Si el expediente trae una
                              tabla de posturas con largos distintos, este chequeo no aplica —
                              revisar a mano, sumando área y tiempo postura por postura)
    Sup. máx. cubrible [ha] = Fr (del Diseño Agronómico, ya ajustada) × Sup./día

    `fr_adj_dias`: la Fr AJUSTADA del Carrete (`cadena_agronomica()` — redondeo normal, el punto
    1 de esta sincronización solo cambió el criterio de Aspersión, Carrete sigue igual).

    Caso de prueba (v135, modo uniforme): N_posturas=5, Sup./postura=1,069 ha (sin redondear:
    1,06875), Posturas/día=2 → Sup./día=2,1375 ha/día. Con Fr=12 días → Sup. máx.
    cubrible=25,65 ha ≥ 4,85 ha del proyecto → cubre."""
    r = {}
    if n_posturas and superficie_postura_ha and posturas_dia and fr_adj_dias:
        sup_dia_ha = posturas_dia * superficie_postura_ha
        sup_max_cubrible_ha = fr_adj_dias * sup_dia_ha
        r["superficie_por_dia_ha"] = round(sup_dia_ha, 4)
        r["superficie_maxima_cubrible_ha"] = round(sup_max_cubrible_ha, 2)
        if superficie_ha is not None:
            r["cubre_superficie"] = sup_max_cubrible_ha >= superficie_ha * 0.999
    return r


def velocidad_avance_carrete(caudal_catalogo_m3h: float, db_mm: float, espaciamiento_franjas_m: float,
                             velocidad_declarada_mh: float = None) -> dict:
    """Velocidad de avance del cañón (dic-2026) — manual CNR/CORFO/INIA-Carillanca "Carretes de
    Riego" (2001), paso 5 del ejemplo de diseño:

        V [m/h] = Q [l/h] / (Db [mm] × E [m])     (1 mm sobre 1 m² = 1 litro)

    Q = caudal de catálogo del cañón (el manual usa el del cañón elegido, sin sobredimensionar);
    Db = lámina bruta del ciclo (con la Fr ajustada, incluido el redondeo elegido por el revisor);
    E = espaciamiento entre franjas. Rango de la máquina según el manual: 5 a 50 m/h.
    Caso del manual: 84.700 / (50,4 × 82,5) = 20,4 m/h. La fórmula usada por consultores
    V = (Q[m³/h] × 1.000) / (Db × E) es la misma con Q en m³/h."""
    r = {}
    if caudal_catalogo_m3h and db_mm and espaciamiento_franjas_m:
        v = caudal_catalogo_m3h * 1000 / (db_mm * espaciamiento_franjas_m)
        r["velocidad_avance_calc_mh"] = round(v, 1)
        r["velocidad_fuera_rango"] = not (VEL_AVANCE_CARRETE_MIN_MH <= v <= VEL_AVANCE_CARRETE_MAX_MH)
        if velocidad_declarada_mh:
            r["velocidad_dif_pct"] = round((velocidad_declarada_mh - v) / v * 100, 1)
    return r


VEL_AVANCE_CARRETE_MIN_MH, VEL_AVANCE_CARRETE_MAX_MH = 5, 50


# ── Fotovoltaico: misma metodología del Dimensionamiento Fotovoltaico (app hermana) ─────
# nov-2026: se reemplazó la cadena del Diseñador de Riego (día de diseño con hbom + HSP, N° de
# paneles, serie/paralelo, cable DC) por la del Dimensionamiento Fotovoltaico, construido sobre el Excel de
# la CNR: demanda de la bomba por MES (horas/día × días del mes) contra la generación anual por
# kWp del Explorador Solar. Motivo: el instructivo oficial (ITT-02 §4.5.1) solo exige comparar la
# energía generada anualmente (Explorador Solar) con la requerida en la temporada de riego —
# no define HSP, rendimiento, temperatura ni cable, y los consultores no declaran esos datos.


MESES_3 = ["Ene", "Feb", "Mar", "Abr", "May", "Jun", "Jul", "Ago", "Sep", "Oct", "Nov", "Dic"]
# Días por mes que usa el Dimensionamiento Fotovoltaico (dimensionamiento_fotovoltaico_v26.html, const DIAS) —
# incluye feb=29 fijo (no depende del año del proyecto).
DIAS_MES_FV = [31, 29, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31]


def demanda_fv_mensual(pkw: float, adic: float, horas_mensuales: list) -> dict:
    """Demanda energética mensual de la bomba con la MISMA fórmula que usa el Revisor
    Fotovoltaico (dimensionamiento_fotovoltaico_v26.html, función calc()):

    Dem_día[mes] = Horas_riego[mes] × P_bomba × (1 + Adicionales%/100)   [kWh/día]
    Dem_mes[mes] = Dem_día[mes] × Días_del_mes                          [kWh/mes]
    Dem_anual    = Σ Dem_mes[mes]                                       [kWh/año]

    Es la única parte de la metodología del Dimensionamiento Fotovoltaico que Revisor CNR puede
    recalcular de forma determinística: la generación, cobertura y potencia requerida
    dependen del perfil solar horario del predio (Explorador Solar), que solo se importa
    dentro del propio Dimensionamiento Fotovoltaico — no se replica acá.

    `pkw`: potencia de la bomba (kW). `adic`: consumos adicionales declarados (%, ej. 5).
    `horas_mensuales`: lista de 12 valores (horas de riego promedio/día por mes, Ene→Dic;
    None o 0 en meses sin riego). Devuelve {} si falta la potencia de la bomba o no hay
    ningún mes con horas declaradas."""
    if not pkw or not horas_mensuales or not any(h for h in horas_mensuales if h):
        return {}
    adic_pct = adic if adic is not None else 0
    meses = []
    dem_anual = 0.0
    horas_excedidas = []
    for i in range(12):
        h = horas_mensuales[i] if i < len(horas_mensuales) and horas_mensuales[i] is not None else 0
        if h > 24:
            horas_excedidas.append(MESES_3[i])
        dem_dia = h * pkw * (1 + adic_pct / 100)
        dem_mes = dem_dia * DIAS_MES_FV[i]
        dem_anual += dem_mes
        meses.append({"mes": MESES_3[i], "horas": h,
                      "dem_dia_kwh": round(dem_dia, 3), "dem_mes_kwh": round(dem_mes, 1)})
    return {"meses": meses, "dem_anual_kwh": round(dem_anual, 1),
            "horas_excedidas": horas_excedidas}


# Rango esperable del recurso solar (kWh/kWp/día, promedio anual) — mismo umbral que el Revisor
# Fotovoltaico (verificar(): "Recurso solar fuera de rango esperable"; en Chile se espera 3-7).
GU_DIA_RANGO = (2.0, 9.0)
# Holgura sobre la que el Dimensionamiento Fotovoltaico pide justificar el sobredimensionamiento.
HOLGURA_ALTA_PCT = 60


def verificacion_fv_anual(pkw: float, adic: float, horas_mensuales: list, gu_anual: float,
                          kwp_declarado: float = None, n_paneles: float = None,
                          wp: float = None, gen_anual_declarada: float = None,
                          dem_anual_declarada: float = None,
                          cobertura_declarada_pct: float = None) -> dict:
    """Verificación fotovoltaica con la metodología del Dimensionamiento Fotovoltaico (app hermana,
    dimensionamiento_fotovoltaico_v26.html, `calc()` modo on-grid + `verificar()`):

    Dem_anual    = Σ_mes  Horas[mes] × P_bomba × (1 + Adic%/100) × Días[mes]      [kWh/año]
    kWp_requerido= Dem_anual / GU_anual                                           [kWp]
    Gen_anual    = kWp_declarado × GU_anual                                       [kWh/año]
    Cobertura    = Gen_anual / Dem_anual × 100                                    [%]
    Holgura      = (kWp_declarado / kWp_requerido − 1) × 100                      [%]

    `gu_anual`: generación específica anual del predio, kWh por kWp instalado y por año (la que
    entrega el Explorador Solar del Ministerio de Energía, ya con pérdidas, inclinación y
    temperatura — por eso no hacen falta HSP, rendimiento ni derating acá).

    También entrega el %P del instructivo CNR (ITT-02 §4.5.1.2): ERNC generada anualmente
    (la declarada por el consultor, kWh/año) / energía requerida en la temporada (aquí, la
    demanda anual calculada). Según el instructivo, el %P aplicable queda tope en 1 (100 %) —
    el sobredimensionamiento por equipos comerciales es aceptable.

    `dem_anual_declarada` (kWh/año) y `cobertura_declarada_pct` (%): lo que el consultor declara en
    su análisis de generación vs energía requerida (ITT-02 §4.5.1.1) — se comparan contra la demanda
    y la cobertura que calcula la app (tolerancia 15 % y 10 puntos).

    Limitación (igual que el chequeo anual del Dimensionamiento FV): no verifica el modo aislado, que exige
    el perfil solar HORARIO (¿alcanza la potencia instantánea para mover la bomba en las horas de
    riego?, banco de baterías) — ese análisis se hace en el Dimensionamiento Fotovoltaico con el .json
    exportado desde el Chequeo.

    Devuelve {} si falta la potencia de la bomba o no hay ningún mes con horas declaradas."""
    dem = demanda_fv_mensual(pkw, adic, horas_mensuales)
    if not dem:
        return {}
    dem_anual = dem["dem_anual_kwh"]
    r = {"demanda": dem, "dem_anual_kwh": dem_anual}

    # Sin generación específica ingresada pero con generación anual y kWp declarados (el consultor
    # siempre declara la capacidad instalada), se deriva: GU = generación anual / kWp. OJO: así el
    # dato sale del propio consultor, no es independiente — la comparación "generación declarada vs
    # kWp × GU" pasa a ser trivial y se omite (ver `gu_derivada`).
    if not (gu_anual and gu_anual > 0) and gen_anual_declarada and kwp_declarado:
        gu_anual = gen_anual_declarada / kwp_declarado
        r["gu_derivada"] = True

    if gu_anual and gu_anual > 0 and dem_anual > 0:
        gu_dia = gu_anual / sum(DIAS_MES_FV)
        r["gu_anual"] = round(gu_anual, 1)
        r["gu_dia_prom"] = round(gu_dia, 2)
        r["recurso_en_rango"] = GU_DIA_RANGO[0] <= gu_dia <= GU_DIA_RANGO[1]
        kwp_req = dem_anual / gu_anual
        r["kwp_requerido"] = round(kwp_req, 2)
        if kwp_declarado and kwp_declarado > 0:
            gen = kwp_declarado * gu_anual
            r["gen_anual_kwh"] = round(gen, 1)
            r["cobertura_pct"] = round(gen / dem_anual * 100, 1)
            r["holgura_pct"] = round((kwp_declarado / kwp_req - 1) * 100, 1)
            r["cubre"] = kwp_declarado >= kwp_req * 0.999
            r["holgura_alta"] = r["holgura_pct"] > HOLGURA_ALTA_PCT

    if n_paneles and wp and kwp_declarado and kwp_declarado > 0:
        kwp_paneles = n_paneles * wp / 1000
        r["kwp_por_paneles"] = round(kwp_paneles, 2)
        r["paneles_coinciden"] = abs(kwp_paneles - kwp_declarado) / kwp_declarado * 100 <= 5

    if gen_anual_declarada and gen_anual_declarada > 0 and dem_anual > 0:
        pct_p = gen_anual_declarada / dem_anual
        r["pct_p"] = round(pct_p, 3)
        r["pct_p_aplicable"] = round(min(pct_p, 1.0), 3)
        if r.get("gen_anual_kwh") and not r.get("gu_derivada"):
            dif = abs(gen_anual_declarada - r["gen_anual_kwh"]) / r["gen_anual_kwh"] * 100
            r["gen_declarada_dif_pct"] = round(dif, 1)
            r["gen_declarada_coincide"] = dif <= 10

    if dem_anual_declarada and dem_anual_declarada > 0 and dem_anual > 0:
        dif = abs(dem_anual_declarada - dem_anual) / dem_anual * 100
        r["dem_declarada_dif_pct"] = round(dif, 1)
        r["dem_declarada_coincide"] = dif <= 15
    if cobertura_declarada_pct is not None and r.get("cobertura_pct") is not None:
        dif = abs(cobertura_declarada_pct - r["cobertura_pct"])
        r["cob_declarada_dif_pts"] = round(dif, 1)
        r["cob_declarada_coincide"] = dif <= 10
    return r
