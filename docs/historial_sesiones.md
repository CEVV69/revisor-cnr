## Sesión 29-dic-2026 — Interfaz: celular, filtro por estado, Chequeo limpio

- Celular (≤760px, `base.html`): `nav {height:52px}` afectaba también a `.proj-nav` (es un `<nav>`) y las pestañas
  tapaban el contenido; ahora ambas barras se parten en líneas y no quedan fijas. `.item-lote-cell` con
  `grid-column:-1` creaba una segunda columna fuera de pantalla. Medido a 390 px: 0 px de desborde en las 11 páginas.
- Revisión Ítem SEP: los contadores pendientes/aprobadas/descartadas son filtros (`aplicarFiltroObs`); solo ocultan,
  NO reordenan. "Cumple con la normativa" parte cerrado. Modificaciones no tiene este filtro.
- Chequeo agronómico: sin sistema elegido y sin datos (`.sin-sistema`) muestra solo el selector; con datos, todo.
- Corregido "observaciónes".
- Minimalismo (pedido explícito, reemplaza "los colores de los botones no cambian" de nov-2026): botones planos y
  chicos (`.btn-sm` ~24 px, 30 px en celular; primero se habían agrandado y el usuario lo rechazó). Único color
  sólido: `.btn-primary`. Azul = acción/enlace, rojo = eliminar/descartar/"mayor", franja fina ámbar/verde/gris/rojo
  = estado de la observación. Badges, avisos, tarjetas y encabezados en neutro. PDFs (Ficha, memorias) sin cambios.

## Sesión 29-dic-2026 — Aprendizaje: los criterios del revisor mandan · aspersión de cobertura total

Reporte: un criterio escrito en Aprendizaje ("cobertura total no mueve emisores") no se reflejaba. Causa: iba
en el system, seguido de ~240.000 caracteres de normativa, guía y documentos, y la guía + el recálculo de la app
ordenaban lo contrario ("Genera una observación" por N° de posturas).
- `_bloque_criterios_revisor`: los criterios son lo ÚLTIMO que lee la IA (después de documentos e imágenes),
  con prioridad explícita. También en el chat y en la evaluación de respuestas (Revisión y Modificaciones).
- `filtrar_por_criterios`: llamada Sonnet corta tras cada análisis, solo si el ítem tiene criterios y hubo
  observaciones; marca `criterio_aplicado` → la observación nace "descartada" en su mismo ítem, recuperable.
  Si falla, no descarta nada. En el log: "Control de criterios" (ahí se mide su costo real).
- Caja "Todos los ítems" (`item_general`). Cada ítem guarda en `items_revisados[k]["criterios"]` lo que recibió
  y lo muestra en su tarjeta.
- Bug: `_construir_bloque_feedback` y los destilados tomaban las decisiones MÁS ANTIGUAS; ahora las más
  recientes, guarda la propuesta (no el primer párrafo) y el motivo opcional al descartar (`motivo`). Con
  criterios ya destilados se suman las decisiones posteriores.
- `tipo_aspersion` (cobertura_total/semimovil/movil/vacío) y `n_aspersores_total`: extracción, Chequeo, ambas
  memorias, exportador (`a-tras`=0). Cobertura total: sectores, sin traslado, aspersores totales = Sup/marco.
  Sin tipo indicado NO se supone movimiento: ya no se descuentan 0,5 h (antes siempre). `REGLA_COBERTURA_TOTAL`
  entra al checklist solo si el proyecto la usa.
- Decisión del usuario: NO reordenar los ítems (el orden es el del SEP, para copiar y pegar).
- Probado con IA simulada y Chromium; falta confirmar con análisis reales.

### Estado de CLAUDE.md al 17-dic-2026 (movido)
**En prueba, sin confirmar:** lista completa en `docs/historial_sesiones.md` ("En prueba al 16-dic-2026").
Lo principal: **cambio de modelos (9-dic): Sonnet 5.5 "medium" / Haiku 5.5 "low"**, el usuario evalúa en
3-4 proyectos (volver atrás = constantes en analyzer.py) · **biblioteca normativa (16-dic), todos los ítems**:
`BIBLIOTECA_COMUN`/`BIBLIOTECA_POR_ITEM`/`CONDICIONES_BIBLIOTECA` en analyzer.py + `normativa/biblioteca/` (36 textos
de Drive, carga condicional). **Costo medido (17-dic): B USD 2,11 vs A 1,19 = +0,93/proyecto** (Presupuesto
+0,21, Diseño +0,16, Hidrológico +0,13, Especificaciones +0,09; detalle en historial). **Pendiente:** el usuario compara
observaciones A vs B en esos 4 ítems → decidir si se mantiene o se recorta la norma del ítem que no aporte.

## Sesión 16-dic-2026 — Biblioteca normativa por ítem (piloto: Análisis Hidrológico)

- Pregunta del usuario: ¿la IA usa la carpeta de Drive "Manuales e Instructivos CNR"? No: la app no lee
  Drive. Solo tenía `normativa/*.txt` (17 resúmenes ≤5.000 car., ~51.000 car.) metidos en el
  SYSTEM_PROMPT de TODOS los ítems. El DT-01 ahí era un resumen de 2.000 car. sin tabla por canal.
- Diseño aprobado: texto completo de cada documento en `normativa/biblioteca/` (subcarpeta → no la
  carga `cargar_normativa`), asignado por ítem en `BIBLIOTECA_POR_ITEM` (analyzer.py), agregado al
  system del ítem (ver costo abajo). Aplica en `_analizar_grupo` y en `_chatear_grupo`. NO aplica aún en subsanación ni Modificaciones.
- Decisiones del usuario: sin NCh/ACI/Metalcon (los usan las apps hermanas); FL/FT solo en lo que toca
  agua, tierra y superficie de riego (revisión técnica, no legal); solo versiones vigentes.
- Piloto Hidrológico (83.000 car.): ITT-01 completo (Instructivos Tecnificación 2017, Res. 4598,
  18.000 car.); DT-01 xlsx 08-09-2022 todas las hojas, filas que difieren en una columna agrupadas con
  " ; " (36.000 car.); DT-02 pdf: solo fila Q85% de las 125 estaciones (29.000 car.; la copia previa en
  `normativa/fuentes/` estaba truncada en la estación 78). Scripts de conversión: openpyxl / PyMuPDF.
- Costo medido (1ª versión): Hidrológico pasó de USD 0,053 a 0,398 por revisión. Log de Railway:
  cache_creado=84.748 tokens — el system distinto al inicio (SYSTEM_PROMPT_BIBLIOTECA) rompía la caché
  SYSTEM_PROMPT+bases que comparten los 19 ítems. Además el usuario revisa ~1 proyecto cada 3-6 h: la
  caché de 1 h NO sirve entre proyectos, solo entre ítems del mismo proyecto. Corregido el mismo día:
  SYSTEM_PROMPT normal (con resúmenes globales) + normativa del ítem como ÚLTIMO bloque sin
  cache_control (1×). En el chat va antes de contexto_grupo y se cachea con él. Volver atrás: vaciar
  `BIBLIOTECA_POR_ITEM`.
- Pendiente detectado (no tocado): el checklist de "hidrologico" no menciona dos reglas del ITT-01 que
  ahora la IA sí lee: §2 derechos eventuales NO se aceptan salvo zona Sur/Extremo Sur (con factor 0,5), y
  §3.1 aguas lluvia: método racional o Verni-King, ≥30 años de precipitación, Normal/Log-normal/Gumbel/Weibull.

### En prueba al 16-dic-2026 (movido desde CLAUDE.md)
Modificaciones (contexto por ítem, Planos con original como referencia,
auto-descarte, sobreprecios, Ficha) · lectura con IA real del reporte del Explorador y energía FV ·
extracción automática de presupuesto en Modificaciones · tope de bonificación en diff de Presupuesto ·
`<details>` cerrados en Revisión Ítem SEP (probar en Chromium real, no TestClient) ·
Prof. radicular oculta en Goteo/Micro (dic-2026; sigue en Aspersión/Carrete) · factor de salidas múltiples
(Christiansen) en terciaria/lateral · export FV al Diseñador v139 (ids nuevos, 10-dic) · Presupuesto ve cotizaciones (solo comparar valores, 10-dic) · Prof. bomba sumergible en AMT (10-dic) · Chequeo sin filtro de versión en 1ª revisión, "(anterior)" incluible (15-dic) · **cambio de modelos (9-dic-2026): todo Sonnet → Sonnet 5.5
"medium", todo Haiku → Haiku 5.5 "low"; el usuario evalúa calidad en 3-4 proyectos** (pruebas en
`/admin/prueba-modelos` y `/admin/prueba-sonnet`; volver atrás = constantes en analyzer.py).

## Sesión 15-dic-2026 — Bug: Chequeo dejaba fuera la memoria principal (filtro de "versión vigente")

- Caso real: expediente creado un día; al siguiente el revisor subió OTRO documento clasificado como
  Diseño hidráulico (otro nombre, otro contenido). `_solo_version_vigente` (por tipo, solo el día de
  subida más reciente) tomó el nuevo como versión que reemplaza y dejó fuera la memoria "Diseño
  agronómico e hidráulico" en Agronómico e Hidráulico: la extracción trajo solo 6 datos.
- Fix (main.py): `_docs_seccion_calculos(proyecto, grupo, docs)` → [(doc, anterior, incluido)].
  Si el proyecto sigue en primera revisión (`ESTADOS_PRIMERA_PRESENTACION`: "", En revisión,
  Pendiente) NO hay versiones: todo es complementario. Después (respuestas del consultor) se mantiene
  el criterio por día, pero las presentaciones anteriores SE LISTAN en el desplegable, marcadas
  "(anterior)" y desmarcadas; marcarlas las incluye (`proyecto["calculos_incluidos"][grupo]`; las
  vigentes desmarcadas siguen en `calculos_excluidos`). Usado por la lista, las 3 rutas Extraer y la
  página de prueba de modelos (`_docs_extraccion_calculos`). Reemplaza a `_sin_excluidos`.
- `_etiquetar_versiones_docs` (evaluación de respuestas) no se tocó: ahí sí hay rondas.
- Verificado con TestClient: En revisión → ambos docs; Resp. Obs.1 → "1 de 2", anterior visible y
  re-incluible; excluir/incluir persisten.

## Sesión 10-dic-2026 — Chequeo FV: 12 meses de horas de riego en una sola fila

`calculos.html`: grilla de horas mensuales `repeat(auto-fill, minmax(64px,1fr))` → `repeat(12, minmax(0,1fr))`
(siempre 12 columnas; Dic ya no baja de fila). Verificado en Chromium a 1280 y 1440 px: 12 campos de 64 px
en la misma línea.

## Sesión 10-dic-2026 — Ajustes UI: fila AMT en una línea + menú Apps se cierra al elegir

- `calculos.html`: inputs Desnivel/Pérd. cabezal/Prof. bomba 68→51 px y gap de la fila 1.1→0.8rem
  (con solo el ancho faltaban ~17 px: la fila mide 925 px). Verificado en Chromium a 1440 px: "AMT
  calc." queda en la misma línea.
- `_apps_menu.html`: listener único (`window._appsMenuCierre`) cierra el `<details>` al hacer clic en
  una app o fuera del menú. Verificado en Chromium (se abre la pestaña y el menú queda cerrado).

## Sesión 10-dic-2026 — Chequeo Hidráulico: campo "Prof. bomba" (electrobomba sumergible)

- El revisor sumaba la profundidad de la bomba sumergible al Desnivel (incorrecto: el desnivel es la
  diferencia de cota del área de riego). Nuevo `prof_bomba_m` por sistema, al final de la fila
  AMT/Q/Desnivel/Pérd. cabezal; se suma a la AMT calculada.
- Llegó a los tres lados: `calculos_riego.amt_calculada_m(..., prof_bomba_m)` + recálculo JS en
  `calculos.html`; ambas Memorias (fila "Profundidad de la bomba (sumergible)" y fórmula); export →
  `-hs` del Diseñador v139 ("Altura de Succión": "diferencia vertical entre el nivel de agua y la
  bomba", sumada a su CDT). También la extracción IA (`prof_bomba_m`, "no la sumes al desnivel") y el
  bloque de verificación hidráulica del análisis. Verificado: guardado, pantalla, recálculo en
  Chromium, 2 Memorias y export (g-hs=40).

## Sesión 10-dic-2026 — Presupuesto ve las cotizaciones y facturas (solo para comparar valores)

- Usuario: el ítem Presupuesto observaba "no se adjunta cotización / deberá respaldarse" aunque
  estaban en el ítem Cotizaciones y Facturas (cada ítem ve solo sus documentos).
- `analyzer._bloque_antecedentes_cotizaciones(documentos)` (mismo patrón que el de IVA): texto de los
  docs `cotizaciones_facturas`/`cotizaciones` (6.000 car. c/u, 30.000 total, water-filling); los
  escaneados se nombran ("existe, no comparar"), sin visión por costo. Se antepone en
  `analizar_item` para `presupuesto` y `presupuesto_electrico` (no Modificaciones).
- División de roles en checklists: Presupuesto solo compara valores (precio unitario, cantidad,
  marca/modelo) y NO observa falta de respaldo; regla a. ya no exige vigencia <6 meses (pasa a
  Cotizaciones). Cotizaciones y Facturas = único ítem que observa partidas sin respaldo.
- Verificado con `_analizar_grupo` simulado: el bloque llega junto al de IVA. Sin probar con API real.

## Sesión 10-dic-2026 — Diseñador de Riego v136 → v139 (FV homologado con ITT-02)

- `static/disenador_riego_v139.html` reemplaza a v136 (menú Apps, CLAUDE.md, docstrings). FIELD_IDS y
  TUBOS sin cambios. El Diseñador adoptó la metodología FV del Revisor/Dimensionamiento FV v26
  (handoff del 9-dic): Dem mensual, GU del Explorador, kWp_req, %P tope 100 % en todo proyecto,
  holgura >60 %; además dimensiona arreglo serie/paralelo y cable con fichas (o "valores típicos").
- `exportar_disenador.py`: FV ahora exporta `fv-pkw, fv-adic, fv-h0..h11, fv-gu, fv-wp, fv-vmp,
  fv-imp, fv-banco, fv-conexion` (aislado→offgrid, aislado_bat→offgridbat; un valor desconocido el
  Diseñador lo vuelve ongrid). Ya no exporta hbom/hsp/fp/ct/einv/vsis/diasriego (ignorados) ni
  `temp` (T° sitio; el Diseñador lo leería como T° máx. de CELDA). Verificado en Chromium:
  `fvRestore` + `fvCalcular` con el caso de prueba → Dem 7.207,2 kWh, kWp_req 4,99 (= Revisor);
  13 × 575 Wp por configuración típica, Gen 10.790 kWh.
- Checklist Diseño Fotovoltaico: memoria con "valores típicos" → exigir fichas reales.

## Sesión 9-dic-2026 — Chequeo de cálculos: prioridad principal/apoyo + exclusión de documentos

- Problema: cada sección mezclaba todos los tipos de su grupo en un solo texto de 60k (80k FV)
  repartido parejo; un manual largo recortaba la memoria, y Rol/Dominio/DJ (clasificados como
  memoria_superficies) metían ruido en Agronómico.
- `analyzer.DOCS_VERIFICACION_PRINCIPALES` + `_texto_grupo_para_extraccion(..., grupo=)`:
  principales (agro: diseno_agronomico, estudio_suelos · hid: diseno_hidraulico · FV:
  diseno_fotovoltaico, reporte_explorador_solar) reciben primero; apoyo va después bajo un
  encabezado "DOCUMENTOS DE APOYO", con reserva ≤15k y tope 5k/doc si los principales vienen
  recortados (si caben completos, el apoyo usa todo lo que sobra). Sin principal: reparto parejo.
- Casillas en el desplegable "N archivos" (`archivos_seccion(docs, grupo)`): desmarcar excluye el
  documento de esa sección (`proyecto["calculos_excluidos"][grupo]`, POST
  `/proyecto/{id}/calculos/{grupo}/excluir`); summary muestra "N de M archivos". Filtro
  `_sin_excluidos` en las 3 rutas "Extraer". No aplica a la extracción de respaldo dentro de
  `analizar_item` ni a la página de prueba de modelos.

## Sesión dic-2026 — AUDITORÍA 2 (código muerto, coherencia, caché de la API)

**Código muerto:** ninguno — barrido propio (funciones/constantes de módulo sin referencias en .py ni
templates, templates y estáticos sin uso, funciones JS sin llamadas): 0. pyflakes: solo un `import
time` duplicado en main.py (eliminado). Parámetros sin uso: `bases_texto`/`concurso_id` de
`resumir_proyecto` (inocuo, no tocado).

**Corregido — pérdida de datos por guardar copia vieja tras esperar a la IA** (patrón "C" de la
auditoría sep-2026, que quedó pendiente fuera de alcance). Las rutas cargaban el proyecto/concurso,
esperaban 10 s–minutos a la IA y guardaban la copia del inicio, pisando lo escrito entretanto:
- `_manejar_chat` (chat de ítem): borraba observaciones de un lote "Revisar todos" que terminara
  durante el chat. Ahora recarga y reaplica historial/acción sobre la copia fresca.
- `extraer_metodologia_consultor_route`, `consultar_post`: idem.
- `consolidar_concurso` (19 llamadas, minutos) y `extraer_doc_obligatorios`: perdían el feedback
  agregado por `add_feedback_concurso` mientras corrían. `consolidar_consultores`: idem por consultor.
- Verificado con TestClient + IA simulada que escribe en la BD durante la llamada: todo se conserva.

**Caché / tokens (aplicado, sin cambio de calidad):**
- Header `anthropic-beta: prompt-caching-2024-07-31` eliminado (5 llamadas): el caching es estable.
- `consultar_expediente`: la pregunta iba ANTES de ~90k caracteres de documentos → cada pregunta los
  pagaba completos. Ahora documentos en bloque de sistema cacheado (TTL 5 min) y pregunta en el
  mensaje: las preguntas de seguimiento leen a 0,1×.
- `_log_uso`: costo de escritura según TTL real (`usage.cache_creation` 5m = 1,25×, 1h = 2×).

**Propuesto, pendiente de decisión del usuario (cambia modelo → puede cambiar calidad):**
Haiku 4.5 → Haiku 5.5 en extracciones (10× más barato por token); Sonnet 4.6 → Sonnet 5.5 en
texto y unificar con visión (una sola caché del prefijo SYSTEM_PROMPT+bases ≈35–40k tokens, en vez
de una por modelo). Requiere medir con 2–3 proyectos reales antes de adoptar.

**Revisado y NO cambiado:** TTL 1h del análisis por ítem (cubre pausas entre proyectos del mismo
concurso); invalidación cruzada (contenido variable antes de las reglas, ~1k tokens: no compensa);
cola del chat sin caché (turnos cortos); `add_feedback_concurso` lee-modifica-escribe sin bloqueo
entre peticiones (ventana de ms, riesgo bajo).

## Sesión dic-2026 — Diseñador de Riego v135 → v136

Reemplazo en `static/` (v135 eliminada; referencias en `_apps_menu.html`, `calculos_riego.py`,
`exportar_disenador.py`, CLAUDE.md). Verificado en el código de v136 (no solo en la descripción):
- Christiansen con √(m−1) (`Math.sqrt(0.852)`) en todas las ocurrencias; texto √(m+1) eliminado;
  `F_lat=0.36` fijo reemplazado por `hid.F` (F realmente aplicado).
- `calcSalidasG`/`calcSalidasM`: N = max(1, floor(L/esp)); Micro usa `m-dl` para la terciaria y
  `m-de` para el lateral. Mismo criterio que Revisor.
- Aspersión: `__tramos` gana la clave `n` (nombre del tramo, `.atn`/`.ctn`); `_clasificarTramo`
  usa los mismos alias que `clasificar_nivel_tramo` y aplica F a la terciaria con `a-elat`.
  → `exportar_disenador.py` ahora exporta `n` = nombre del tramo en `__tramos`.
- IDs de campos (`id="x-..."`): sin cambios respecto de v135.

## Sesión dic-2026 — Factor de salidas múltiples (Christiansen) en el Chequeo Hidráulico

Problema reportado: el Chequeo usaba F=1 en todos los tramos. Caso real: secundaria 37,5 m, Q=3,43 l/s,
Ø 58,6 mm PVC → HW puro 1,018 mca; el consultor declaró 0,371 con F=0,36.

Implementado (los tres lados de la regla 10):
- `calculos_riego.py`: `factor_christiansen(n)` (F = 1/(m+1) + 1/(2N) + √(m−1)/(6N²), m=1,852),
  `salidas_multiples_tramo(t, agro)`, `anotar_salidas_multiples(tramos, agro)`; `_hf_tramo` lee la
  clave `salidas` → ruta crítica y AMT usan Hf × F. `evaluar_tramo(..., f_salidas)`.
- Criterio (conservador, pedido del usuario): Christiansen CLÁSICO (1ª salida a un espaciamiento
  completo) y N = piso(L / espaciamiento). Solo niveles Terciaria y Lateral (alias por nombre);
  Matriz/sin clasificar/llenado → F=1. Espaciamiento: terciaria = DEH (Goteo/Micro) o esp. entre
  laterales (Aspersión); lateral = esp. emisores o esp. aspersores. Carrete → sin N.
  Prioridad de N: calculado > declarado por el consultor > sin dato (F=1 + aviso, no bloquea).
- Tramo guarda `n_salidas_declarado` y `f_salidas_declarado` (columnas "N sal. Dec." y "F Dec.").
  Alertas: F declarado difiere >0,02 del calculado (marca "subestima Hf" si es menor); N declarado
  difiere >15% del calculado.
- Memoria (ambas): columna F con N; fórmula en la sección 5 del informe individual.
- IA (`analyzer.py`): extracción pide N y F declarados; el bloque de verificación recibe el
  marco agronómico (`_bloque_verificacion_hidraulica(datos_hid, datos_agro)`).
- Export: no se exporta N/F — `-nst`/`-nsl` del Diseñador son readonly recalculados desde L y el
  marco (ya exportados). Anotado en el docstring de `exportar_disenador.py`.
- Hallazgos en el Diseñador v135 (para handoff): √(m+1) en vez de √(m−1) (líneas ~2991/4501 y
  texto de la fórmula); `F_lat=0.36` fijo; nST = ceil(L/DEH)+1 (menos conservador); en
  Microaspersión `calcSalidasM` usa `m-de` (dist. entre emisores) también para la terciaria.

## Sesión oct-2026 — Sincronización con Diseñador de Riego v135 (Aspersión + Carrete)

El usuario subió la v135 del Diseñador de Riego (reemplaza v134 en `static/`, mismo criterio de
siempre: se elimina la versión anterior, no convive con la nueva) + un prompt de handoff con 3
cambios a replicar, verificados leyendo el código fuente real de la v135 (nunca por la
descripción del prompt sola — una de las fórmulas descritas en el prompt no coincidía con su
propio caso de prueba numérico, ver punto 3).

**Archivo**: `disenador_riego_v134.html` → `disenador_riego_v135.html`. Referencias actualizadas
en `calculos_riego.py`, `CLAUDE.md`, `templates/_apps_menu.html`, `exportar_disenador.py` (los
dos primeros solo mencionan el archivo en comentarios/docstrings; `_apps_menu.html` es el link
real del menú "Apps"). `docs/historial_sesiones.md` NO se reescribe (historial).

**1. Aspersión: Fr usa PISO (floor), no redondeo al más cercano** — la planilla oficial CNR de
Aspersión usa `ROUNDDOWN(Dn/ETc,0)`; Carrete sigue con redondeo normal, sin cambios. Confirmado
en el HTML fuente: `calcAA` (Aspersión) usa `Math.floor(fr)||1`; `calcCA` (Carrete) sigue con
`Math.round(fr)||1`. `calculos_riego.cadena_agronomica()` ganó el parámetro `sistema_riego`
(ambos llamadores — `main.py` y `analyzer.py` — ya pasan `datos.get("sistema_riego")`); sin ese
parámetro (compatibilidad) sigue con redondeo normal. `calculos.html` (JS) replica la misma
rama según `sistema === "Aspersión"`.

**2. Aspersión: Caudal Mínimo Necesario** (mismo patrón que el que ya existía para Carrete desde
v134) — `Q_necesario = ETc×10.000×Sup / (Ef×TRD×3600)`, Fr se cancela algebraicamente. Nueva
`calculos_riego.verificar_q_necesario_aspersion()`, llamada en `main.py` después de recalcular
`postura_aspersion()` (necesita `caudal_postura_ls` = N°aspersores×Q_aspersor/3,6 — a diferencia
de Carrete, Aspersión no tiene margen de sobredimensionamiento que restar). Agregado a
`calculos.html` (fila nueva "Q mínimo necesario — demanda agronómica (Aspersión)") y a AMBAS
Memorias de Cálculo (nunca se había agregado el equivalente de Carrete a `analyzer.py` tampoco —
se mantuvo esa misma convención, solo el criterio de Fr del punto 1 se propagó ahí).

**3. Carrete: Superficie Máxima Cubrible** (chequeo nuevo, complementa al de caudal) —
`Sup./día = Posturas/día × Sup./postura`; `Sup. máx. cubrible = Fr (Diseño Agronómico) × Sup./día`.
El prompt describía la fórmula como `N°_posturas × Sup./postura / Días_necesarios`, pero esa
fórmula NO reproducía el caso de prueba numérico del propio prompt (1,78 ha/día en vez de 2,1375)
cuando N_posturas no divide exacto por Posturas/día — se verificó contra el HTML fuente de la
v135 (`supDiaC=nPostDia*supPos` en modo de postura uniforme) y se implementó la fórmula real, no
la descrita. Nueva `calculos_riego.verificar_superficie_cubrible_carrete()`. Bug propio detectado
al portarla: `diseno_carrete()` redondeaba `superficie_postura_ha` a 3 decimales ANTES de
guardarla, y el nuevo chequeo reusaba ese valor ya redondeado (multiplicado por Posturas/día,
arrastraba ~0,01 ha de diferencia vs. el Diseñador, que usa el float completo internamente y
solo redondea para mostrar) — se agregó `"_superficie_postura_ha_exacta"` (interna, sin
redondear, nunca se guarda ni se exporta) para que el cálculo use la misma precisión que la v135.
Modo de posturas NO uniformes (franjas de largo distinto, declaradas fila por fila — nuevo en
v135, solo informativo): no implementado en el Revisor, el propio prompt lo marca como
"no requiere cambio... salvo que el proyecto lo declare así" — si aparece un expediente real con
esa tabla, revisar a mano.

`exportar_disenador.py`: revisado, NO necesitó cambios — los tres chequeos son resultados
DERIVADOS (no campos de entrada del Diseñador), y todos los datos base que necesitan
(`eficiencia_pct`, `superficie_riego_ha`, `horas_disponibles_dia`, `caudal_aspersor_m3h`,
`n_aspersores_postura`, `caudal_canon_m3h`, `radio_alcance_m`, `velocidad_viento_ms`,
`longitud_franja_m`, `velocidad_avance_mh`, `tiempo_cambio_postura_hr`) ya se exportaban antes de
esta sesión — confirmado leyendo el export real generado por `/calculos/exportar-disenador/0`.

**Verificación**: los 3 casos de prueba exactos del prompt de handoff, más casos de borde
(Carrete sin viento declarado — aditivo, no revienta; superficie que NO alcanza a cubrirse),
contra `_agronomico_calculo()` directo Y contra las rutas HTTP reales (`/calculos`,
`/calculos/informe`, `/calculos/informe/{idx}`, `/calculos/exportar-disenador/{idx}`) — sin
regresión en el chequeo de rondas de subsanación de la sesión anterior.

---

## Sesión oct-2026 — Subsanación: tope de rondas fijo en 4 (elimina el selector 2/3)

Reporte del usuario: en un proyecto con 2 rondas ya reiteradas, la app no dejaba registrar la
respuesta de la ronda 3 ("No resuelta" automático). Causa: tope por defecto 2, y el selector
"Rondas: 2/3" (ver sesión más abajo que lo introdujo) estaba en "2" porque nadie lo había
cambiado — no era un bug, el proyecto era PEPA y necesitaba activar el tope de 3.

El usuario pidió ir más allá de solo activarlo caso a caso: en la práctica el 100% de los
proyectos revisados son Pequeña Agricultura, y alguna vez necesitó incluso una 4ª ronda
(resuelta a mano, fuera de la app, porque el tope más alto disponible era 3). Decisión: eliminar
el selector por proyecto y dejar un tope FIJO de 4 rondas para todos — simplifica la UI y cubre
el caso excepcional sin que el revisor tenga que acordarse de nada.

Cambios: `MAX_RONDAS_SUBSANACION` 2→4 (constante global, ya no hay override por proyecto);
`_estado_subsanacion()` perdió el parámetro `max_rondas`; eliminada la ruta
`POST /proyecto/{id}/max-rondas` y el selector de `respuestas.html`. El campo
`max_rondas_subsanacion` que quedó guardado en proyectos anteriores se ignora sin migración (ya
no lo lee nadie). Si la 4ª ronda tampoco resuelve el punto, sigue cerrando sola como
"no_resuelta" — el revisor decide ahí si pasa el proyecto a Rechazado, igual que antes.

Verificado con test dedicado (4 rondas reiteradas se registran todas, la 5ª se bloquea; un
proyecto con 3 rondas ya guardadas bajo el tope viejo puede ahora registrar la 4ª con
normalidad).

---

## Sesión sep-2026 — AUDITORÍA (riesgos, inconsistencias, código muerto, costo)

**Método:** pyflakes en todos los módulos + búsqueda de definiciones sin uso + lectura crítica
de lo trabajado en las últimas sesiones + pruebas de borde ejecutadas sobre las funciones nuevas.
**Código muerto:** ninguno (0 imports sin uso, 0 funciones/constantes sin referencias; solo 8
f-strings sin placeholders, cosmético). Capa de datos sana (una clave por proyecto, lecturas
ligeras, polling barato).

**Corregido en la misma sesión (defectos de mi propio trabajo reciente):**
1. `presupuesto.html`: la tarjeta UF daba 500 en proyectos SIN clave `resumen` (un proyecto nuevo
   no la trae hasta guardar el Resumen). Además la nota "Se modificó…" salía aunque inicial=final.
2. `respuestas.html`: `restaurarIA` (fix de la sesión anterior) reponía la respuesta y el veredicto
   IA de la ronda 1 dentro del formulario de la ronda 2 tras "Reiterar" — el sessionStorage no se
   limpiaba al enviar. Ahora `onsubmit` lo borra.
3. `_limitar_texto`: umbral `> 10` dejaba fragmentos tras abreviaturas ("Debe cumplir Art.").
   Ahora exige 1/3 del tope.
4. Autocompletar Resumen: "Costo total final (UF)" se le pedía a la IA (yo había afirmado que no)
   y la IA lo llenaba con el costo inicial. Ahora `manual: True` + `RESUMEN_CAMPOS_MANUALES`.

**APLICADO tras el OK del usuario (mismo día): A, B, C y F.**
- A: nuevo `numero_desde_texto()` (analyzer.py; notación chilena, nunca lanza) — `extraer_presupuesto_general`
  ahora devuelve `items`/`total` saneados (ítems mal formados descartados, montos a número),
  `comparar_presupuesto_general` y `_resumen_presupuesto_general` (main.py) también leen todo por
  ese helper, así que versiones ya guardadas con texto tampoco rompen Respuestas/Presupuesto.
- B: `registrar_respuesta_subsanacion` guarda la ronda ANTES de extraer el presupuesto; la extracción
  va en try/except y agrega la versión sobre una copia fresca (si falla, se regenera con "Extraer datos").
- C: las 3 rutas `/calculos/*/extraer` y `autocompletar_resumen` recargan el proyecto fresco tras el
  `await` de la IA antes de aplicar y guardar. (Mismo patrón, NO tocado por estar fuera del alcance
  aprobado: `sugerir_evaluacion_consultor` y otras rutas que esperan a la IA antes de guardar.)
- F: `fecha_subida` ausente/None ya no rompe `_etiquetar_versiones_docs`, `_solo_version_vigente`,
  `_fuente_docs_para_vista` ni la ruta manual de presupuesto.
- **Verificación:** prueba integral con TestClient sobre la app real (BD local, IA simulada; 14
  comprobaciones, todas OK): decisión guardada aunque falle la extracción, no se pisan cambios hechos
  durante una extracción larga, /presupuesto y /respuestas cargan con montos en texto y sin clave
  `resumen`. Además, `resumir_proyecto` real con IA falsa: ya no pide ni devuelve el campo manual.

**APLICADO tras "Haz todas las mejoras" (mismo día): D, E, G, H, I, J, K, L, y un fix extra
de la misma clase que C en `sugerir_evaluacion_consultor`. Por prioridad:**
- **D (medio) Emparejamiento de nombres del presupuesto.** Probado: si "Sub-Total (1)" desaparecía
  en la versión final, se emparejaba con "Sub-Total (2)" y mostraba una diferencia FALSA; "Sub-Total"
  vs "Subtotal" no se emparejaban (filas Nuevo/Eliminado espurias); el emparejamiento era codicioso
  por orden de entrada. Fix en `comparar_presupuesto_general`: `_normalizar_item_presupuesto`
  ("sub total"→"subtotal"), `_numeros_item` exige igualdad de tokens numéricos entre candidatos, y
  el emparejamiento ahora arma todos los pares con score ≥0.35 y asigna por mejor puntaje global
  (no por orden).
- **E (medio) `extraer_presupuesto_general_manual` podía borrar una buena versión 0.** Fix: las dos
  extracciones (inicial/final) corren en paralelo con `asyncio.gather`; solo se reemplaza
  `versiones` si salió la cantidad esperada (1 o 2 según cuántas presentaciones hay); si no,
  se mantiene lo guardado y la página muestra un aviso (`sindocs`/`vacio`/`parcial`) vía
  `?extraer=` en el redirect — tres tarjetas nuevas en `presupuesto.html`.
- **G (medio-bajo) Total de respaldo incorrecto.** Fix en `extraer_presupuesto_general`: el
  fallback ya no suma todas las filas (doble/triple conteo con subtotales); usa
  `_es_fila_total()` para encontrar la fila "Total" real (excluye "subtotal").
- **H (bajo) `max_tokens`** de `extraer_presupuesto_general` subido de 2000 a 4000 — evita
  truncar presupuestos con muchas filas.
- **I (ahorro/precisión)** La extracción de versión 0 (automática, primer análisis) ahora filtra
  `docs_grupo` a `tipo_doc=="presupuesto"` antes de llamar `extraer_presupuesto_general`, igual
  que la manual y la de subsanación — menos tokens de entrada, mismo criterio en los 3 caminos.
- **J (ahorro/precisión)** Nuevo `_propuesta_de_texto()`: los previews de `observaciones_previas`
  y `revisar_invalidacion_cruzada` ahora toman el último párrafo (la propuesta), no el primero
  (el análisis). Además el prompt de ambas funciones de evaluación pide explícitamente que el
  párrafo de análisis apunte a ~350 caracteres como máximo — menos tokens de salida por observación.
- **K (deuda)** `evaluar_respuestas_item` y `evaluar_respuesta_subsanacion` compartían ~70 líneas
  duplicadas de preparación de contexto (filtrado por `tipo_docs`, etiquetado de versiones,
  split texto/imagen, render de imágenes). Extraídas a `_preparar_contexto_evaluacion()` y
  `_bloques_contenido_con_imagenes()`; cada función conserva su propia caché y prompt. Verificado
  de punta a punta contra las rutas reales `/observacion/{id}/evaluar-respuesta` e
  `/item/{key}/evaluar-respuestas-item` con IA simulada.
- **L (menor)** Si `_analizar_grupo` falla, las tareas paralelas (`tarea_invalidacion`,
  `tarea_presupuesto_general`) ahora se cancelan explícitamente en el `except` en vez de seguir
  corriendo sin consumidor. (El sub-punto de huso horario en el agrupado por día queda como
  limitación menor aceptada, sin cambio — solo afecta cortes cerca de medianoche.)
- **M (menor)** CLAUDE.md recortado de vuelta a ≤150 líneas en el mismo commit.
- **Extra (misma clase que C):** `sugerir_evaluacion_consultor` guardaba sobre una copia vieja del
  proyecto tras el `await`/`gather` de la IA — incluidos los booleanos `completa_revision`/
  `visita_terreno`, que podían pisar un cambio del revisor hecho durante esos 10–30 s. Ahora
  recarga el proyecto fresco después de la IA y solo completa los campos (booleanos incluidos)
  que sigan vacíos en esa copia fresca, respetando el contrato ya documentado de la función
  ("nunca pisa lo que el revisor ya escribió").

**Verificación (misma sesión):** tres scripts de prueba integral con `TestClient` sobre la app
real (BD local, IA simulada) — ~41 comprobaciones en total, todas OK, incluida una re-verificación
de A/B/C/F sin regresión. Además `pyflakes` en todos los módulos tocados: limpio (solo f-strings
cosméticos preexistentes).

---

## Sesión sep-2026 — Presupuesto: botón "Extrayendo…" + nota UF para el SEP

Dos pedidos del usuario sobre `/proyecto/{id}/presupuesto`:
1. El botón "Extraer datos" no cambiaba de texto al hacer clic — no se sabía si estaba
   procesando, y se podía hacer doble clic sin darse cuenta. Mismo patrón ya usado en
   calculos.html: `disabled=true` + texto "Extrayendo…" en el `onsubmit`.
2. Mostrar al final de la tabla el presupuesto inicial y final en UF, y si es posible, la nota
   ya redactada para pegar en el SEP ("Se modificó el presupuesto del proyecto, pasando de X UF
   iniciales a Y UF finales.").

**Diseño:** en vez de agregar una extracción nueva, se reutilizan los campos "Costo total (UF)"/
"Costo total final (UF)" de Resumen (agregados esta misma sesión, manuales, sin IA) — son
exactamente el dato que pedía el usuario y ya existían. Nueva tarjeta en presupuesto.html con
ambos valores; si los dos están completos arma la nota automáticamente con un botón "Copiar"
(`navigator.clipboard`); si falta alguno, aviso con link directo a Resumen para completarlo.

---

## Sesión sep-2026 — Fix: extracción de Presupuesto general colapsaba líneas en su subtotal

Tras el "funciona perfecto" (ver sesión siguiente), el usuario encontró un caso puntual: la
extracción elige bien la hoja del Excel y saca bien montos/totales/diferencias, pero para un
grupo de categorías (ej. "Sub-Total (1)") solo extraía la fila del subtotal, sin las líneas
individuales que lo componen (Instalación y excavación de zanjas, Instalación sistema de riego
por goteo, Instalación de Scall) — mientras que para otro grupo (Subtotal 2) sí extraía cada
línea. Inconsistente entre secciones del mismo documento.

**Causa:** el prompt de `extraer_presupuesto_general()` describía el cuadro resumen como "casi
siempre una tabla corta" sin ser explícito sobre extraer cada fila — la IA interpretaba a veces
que el criterio de "resumen, no detallado" significaba colapsar grupos de líneas en su subtotal.

**Fix:** el prompt ahora dice explícitamente que hay que extraer CADA fila de la tabla resumen
(líneas individuales Y subtotales), y aclara el criterio real que distingue resumen de
detallado: la ausencia de columnas de unidad/cantidad/precio unitario — NO la cantidad de filas.
Una tabla resumen puede perfectamente tener varias líneas por categoría.

**Pendiente:** que el usuario vuelva a extraer con el mismo presupuesto y confirme que ahora
salen las líneas del Sub-Total (1) también.

---

## Sesión sep-2026 — Presupuesto: confirmado por el usuario + últimos ajustes visuales

**"Funciona perfecto"** — el usuario confirmó la sección Presupuesto completa (pestaña, botón
manual "Extraer datos" y su función) tras probarla. Pidió solo 3 ajustes cosméticos, sin tocar
nada de la lógica:

1. **Colores de la diferencia invertidos.** Pidió verde si la diferencia es positiva (el
   presupuesto subió) y rojo si es negativa (bajó) — antes era al revés. Clases renombradas
   `ppto-alerta`/`ppto-baja` → `ppto-positivo`/`ppto-negativo` (mismo criterio en las 3 filas que
   las usan: fila por ítem, total de la tabla, tarjeta resumen de arriba). El total ya estaba en
   negrita en los dos lugares (`.ppto-tbl tfoot td` y `.ppto-resumen-item .val` ya traían
   `font-weight:700`) — no hizo falta agregar nada para eso.
2. **Aviso en Respuestas simplificado a una línea.** Quitó el botón "Ver detalle por ítem", el
   borde naranja izquierdo, y pidió en su lugar un ícono circular de exclamación (CSS, no emoji —
   `<span>` con `border-radius:50%`, fondo ámbar `#c05621`, "!" blanco) seguido de una sola línea:
   "Cambios en el presupuesto final: $X de fecha A, $Y de fecha B" (monto inicial + su fecha,
   monto final + su fecha, con el filtro `clp` ya corregido).

Estado: **cerrado y confirmado**, movido a "Cerrado, probado y OK" en `CLAUDE.md`. Sesión
anterior — dos ajustes previos sobre la misma sección:

**1. Notación chilena de miles.** Los montos usaban `'{:,.0f}'.format()` (coma de miles, estilo
US) — el usuario lo marcó de inmediato: "en Chile los miles se separan con puntos". Se agregó el
filtro Jinja `clp` (`main.py`, junto a `usd`): `f"{valor:,.0f}".replace(",", ".")`. Reemplazado en
todos los montos de `presupuesto.html`. De paso se quitó la nota final "Extraído automáticamente
por IA..." de esa página — el usuario la pidió eliminar por innecesaria.

**2. Botón manual "Extraer datos" — caso real que el flujo automático no cubre.** El usuario
explicó: para proyectos que YA revisó antes de que existiera esta función (revisión inicial +
respuesta de subsanación ya evaluadas, pendiente solo la ronda 3), el ítem Presupuesto quedó
"resuelto" y no se vuelve a analizar — así que el gatillo automático de versión 0 (al analizar el
ítem) y versión N (al registrar una respuesta con adjunto nuevo) nunca corre para esos casos
históricos. Pidió un botón chico, sin empujar el resto del layout, que dispare la extracción
directa contra los documentos ya subidos.

Implementado como POST `/proyecto/{id}/presupuesto/extraer` (`extraer_presupuesto_general_manual`
en main.py): toma todos los documentos `tipo_doc=="presupuesto"` del proyecto, agrupa por día
calendario de `fecha_subida` (mismo criterio que `_solo_version_vigente`), extrae con
`extraer_presupuesto_general()` la presentación más antigua y, si hay más de un día distinto, la
más reciente — y REEMPLAZA `proyecto["presupuesto_general"]["versiones"]` con esas 1 o 2 entradas
(`origen: "extraccion_manual"`). Es un atajo manual, no compite con el flujo automático: tras
usarlo, una respuesta de subsanación posterior con presupuesto nuevo simplemente agrega la
siguiente versión encima, igual que si el historial hubiera partido con datos automáticos.
Botón en el header de `presupuesto.html` (`<form method="post">`, `btn-outline btn-sm`,
`margin-left:auto` para no empujar el resto hacia abajo), visible siempre (incluso sin versión 0
guardada, que es justamente el caso que resuelve).

## Sesión sep-2026 — Presupuesto general: comparación entre versiones

**Estado (actualizado):** el usuario hizo un chequeo parcial y confirma que se ve y funciona
bien. La verificación punto por punto queda pendiente para cuando tome un proyecto nuevo desde
cero — no tocar nada de esto hasta que reporte ese resultado.

El usuario pidió una forma de saber si el presupuesto cambió entre versiones (ítem por ítem del
**presupuesto general/resumen**, no del detallado con precios unitarios) — porque si cambia, el
revisor debe registrar esos cambios en el SEP antes de aprobar/rechazar. Propuso dos ideas
(extraer en la misma sección Respuestas, o una sección nueva) y pidió análisis honesto orientado
a minimizar gasto de API antes de elegir. Se recomendó la sección nueva, porque la idea 1 no tenía
forma de comparar sin guardar la versión inicial en algún lado — no existía ese dato.

**Diseño implementado:**
- `analyzer.extraer_presupuesto_general(docs_grupo)` (Haiku): extrae el CUADRO RESUMEN del
  presupuesto (categorías y montos, ej. Obras Civiles, Gastos Generales, Imprevistos, Estudio,
  ITO, IVA, Total) **tal como el consultor las rotula** — sin normalizar nombres, porque el
  emparejamiento entre versiones depende de comparar esos nombres literales. Distinta de
  `_extraer_partidas_presupuesto` (detallado, con unidad/cantidad/precio unitario, usado para
  comparar contra la tabla de precios referenciales — sigue igual, sin tocar).
- `analyzer.comparar_presupuesto_general(items_inicial, items_final)`: empareja por similitud de
  nombre (mismo Jaccard de tokens que `_mejor_match_precio`) — sin costo de API, es solo lectura
  de lo ya extraído. Filas sin match en la otra versión (ítems agregados o eliminados) igual
  aparecen, con el lado faltante en `None`.
- Modelo de datos nuevo: `proyecto["presupuesto_general"]["versiones"]`, lista de
  `{fecha, origen, items:[{item, monto}], total}`. `origen` es `"revision_item"` (versión 0) o
  `"subsanacion:{obs_id}"` (versión N). Solo importan la **primera** (versión 0) y la **última**
  (`versiones[-1]`) — pueden existir intermedias, se ignoran para la comparación.
- **Cuándo se extrae, sin gasto redundante:**
  - Versión 0: en `_analizar_item_fondo` (main.py), al analizar el ítem `presupuesto`, SOLO si
    `proyecto["presupuesto_general"]["versiones"]` está vacío (`necesita_presupuesto_general`).
    Reanalizar el ítem después NO vuelve a extraerla — evitaría reemplazar la versión inicial
    real por un reanálisis posterior. Corre como tarea en paralelo al análisis principal
    (mismo patrón que la invalidación cruzada), sin agregar latencia.
  - Versión N: en `registrar_respuesta_subsanacion` (main.py), solo si la observación es del
    ítem `presupuesto` Y alguno de los adjuntos de esa respuesta tiene `tipo_doc=="presupuesto"`
    (no `"cubicaciones"`, que es el detalle de cantidades). El `tipo_doc` se resuelve cruzando
    el id del adjunto contra `proyecto["documentos"]` — los adjuntos guardados en
    `adjuntos_pendientes` no traen ese campo, solo `tipo_label`.
- **Página nueva `/proyecto/{id}/presupuesto`** (`presupuesto.html`, pestaña nueva en
  `proyecto.html`/`calculos.html`/`respuestas.html`): tabla Ítem/Costo inicial/Costo final/
  Diferencia + fila de totales. Si solo existe la versión 0, muestra el presupuesto sin columna
  de comparación y un aviso de que aún no hay respuesta con presupuesto nuevo.
- **Aviso en Respuestas**: banner rojo si `presupuesto_resumen.diferencia_total` es distinto de
  cero, con link a la página nueva. `_resumen_presupuesto_general(proyecto)` (main.py) es el
  helper compartido entre ambas rutas — sin costo de API, solo arma la comparación desde lo
  guardado.
- Validado con render de Jinja en los 3 escenarios (sin versión 0 / solo versión 0 / con
  comparación) y con un caso de fuzzy-match manual (`comparar_presupuesto_general`) — pendiente
  de prueba real del usuario con un expediente que tenga una respuesta de subsanación de
  Presupuesto con adjunto nuevo.

## Sesión sep-2026 — Observaciones en dos párrafos: análisis + propuesta

**Pedido del usuario:** la IA (tanto en el análisis inicial por ítem como en la evaluación de
respuestas) debería estructurar su salida en dos partes: un análisis del caso (considerando
Proyecto/Observación/Respuesta/Resuelve-No resuelve) y una propuesta de observación breve que
cierre siempre con una sentencia-mandato pertinente ("Se reitera observación", "Debe aclarar",
"Presentar nuevos antecedentes", etc. — no limitado a un set fijo).

**Aclaración clave del usuario, tras una primera propuesta mía que iba a agregar un campo nuevo
`analisis` al modelo de datos:** no quería dos campos separados ni nueva UI — solo que el MISMO
campo (`texto` en el análisis inicial, `fundamento` en la evaluación de respuestas) quedara
internamente organizado en dos párrafos. Contexto que dio el giro: hoy, para el análisis inicial,
el usuario YA recorta a mano el análisis numérico de cada observación antes de subirla al SEP
(la observación final solo debe llevar lo esencial) — el análisis completo le sirve a él para
entender y contrastar su propio criterio, pero no es pertinente para el consultor. Formalizar el
texto en dos párrafos (análisis primero, propuesta después) simplemente hace ese recorte manual
más fácil, sin automatizarlo ni agregar nada al modelo de datos.

**Implementación — 100% en los PROMPTS, cero cambios de esquema:**
- `_analizar_grupo` (análisis inicial, todos los ítems): la instrucción "REDACCIÓN DEL CAMPO
  texto" ahora pide DOS párrafos separados por salto de línea en blanco — 1º análisis técnico/
  numérico (más extenso, el revisor lo recorta), 2º propuesta breve con cierre-mandato. El set de
  cierres obligatorios se amplió de 3 frases fijas a un criterio abierto con 5 ejemplos de
  referencia ("Debe aclarar.", "Debe justificar.", "Debe corregir/subsanar [lo puntual].", "Debe
  presentar nuevos antecedentes.", "Se sugiere declarar no admitido."). Las notas informativas
  siguen sin necesitar el 1er párrafo ni cierre.
- `evaluar_respuesta_subsanacion` y `evaluar_respuestas_item`: mismo tratamiento en "fundamento"
  — 1er párrafo análisis del caso (observación original + respuesta del consultor + por qué
  resuelve o no), 2º párrafo propuesta con el mismo criterio de cierre abierto (solo si
  "no_resuelta"; si "resuelta" no se fuerza un mandato).
- **Fix de CSS necesario:** `.ia-box`/`.ia-ronda` (respuestas.html) y `.obs-texto` (ficha.html) no
  tenían `white-space:pre-wrap` — sin eso, el salto de línea entre párrafos se perdía visualmente
  en HTML (aunque el dato SÍ lo traía). El `<textarea>` editable de proyecto.html no necesitó
  tocarse: ya preserva saltos de línea de forma nativa.
- **Nada más se tocó**: sin campos nuevos en el modelo de datos, sin cambios en main.py (parseo
  de observaciones ya pasa cualquier campo del JSON tal cual, sin whitelist), sin cambios en las
  rutas de subsanación ni en los hidden inputs de respuestas.html (`ia_recomendacion`/
  `ia_fundamento` siguen siendo los mismos dos campos de siempre).

**Pendiente:** que el usuario pruebe con un ítem real y confirme que el recorte manual antes del
SEP queda efectivamente más fácil.

---

## Sesión sep-2026 — Fix: nota de procedencia se perdía al Guardar

El usuario probó el fix anterior y reportó que el mensaje "Datos extraídos de: ..." desaparecía
al hacer clic en "Guardar" (incluso solo para marcar "validado", sin cambiar ningún valor).
Causa: las tres rutas `/calculos/{hidraulico,agronomico,energetico}/guardar` reconstruyen el
dict de `verificacion_calculos[...]` desde cero con los campos del formulario, y "fuente_docs"
nunca viaja en ese formulario — se perdía sin querer, no a propósito (el diseño original SÍ
pretendía resetearlo solo cuando ya no correspondía, pero en la práctica se perdía siempre).

**Fix:** las tres rutas de guardar ahora leen el `fuente_docs` que ya estaba guardado y lo
preservan en el nuevo dict. Además, a pedido del usuario: el mensaje se simplifica a "Datos del
dd/mm/aaaa" (la fecha más reciente entre los documentos usados, vía el nuevo filtro Jinja
`fecha` — ya existía, solo no se usaba acá) y se mueve a la MISMA fila que el botón "Extraer de
los documentos" (antes quedaba en una línea aparte debajo). El detalle de qué archivos
específicos se usaron queda en el `title` (tooltip), sin agregar texto visible de más —
consistente con la instrucción de minimalismo UI del usuario.

---

## Sesión sep-2026 — Chequeo de Cálculos: extracción usa solo la presentación vigente

Pedido del usuario: los ítems núcleo (Diseño Agronómico/Hidráulico, Fotovoltaico) pueden cambiar
casi por completo tras una ronda de subsanación — el consultor corrige parámetros que derivan en
un diseño distinto. Preguntó si era posible un botón para re-extraer del documento de RESPUESTA
específicamente, y re-chequear los cálculos con rigurosidad, sin confundir al revisor sobre qué
datos está viendo (originales vs. corregidos).

**Hallazgo al investigar:** las tres funciones de extracción numérica del Chequeo de Cálculos
(`_extraer_datos_hidraulicos`, `_extraer_datos_agronomicos`, `_extraer_datos_fv`) usaban
`_documentos_para_verificacion()`, que junta TODOS los documentos de cada tipo sin fecha ni
orden — el mismo problema de versiones múltiples ya corregido en la evaluación de respuestas,
pero sin arreglar acá. Si el consultor sube una Memoria corregida, el original (nunca se borra,
queda de historial) se mezclaba con el corregido en el mismo contexto de extracción.

**Decisión de diseño — sin botón ni estado nuevo:** en vez de un botón "Extraer de respuesta"
separado (requiere clasificar qué documento es "de respuesta" — frágil, ya que el mismo archivo
puede subirse por la pestaña Respuestas o directamente en Documentos) y guardar dos copias del
cálculo (original vs. respuesta, más UI para compararlas), se optó por corregir el botón
existente "Extraer de los documentos" para que SIEMPRE use la presentación vigente:

- **`_solo_version_vigente()`** (analyzer.py): filtra dejando, por `tipo_doc`, solo los
  documentos de la presentación más reciente (agrupa por día calendario, igual que
  `_etiquetar_versiones_docs` de la sesión anterior). A diferencia de la evaluación de
  respuestas, acá se FILTRA en vez de etiquetar: es extracción numérica pura, no hay ganancia en
  que la IA "vea y descarte" el dato viejo — es más seguro no dárselo, evita que mezcle cifras de
  dos presentaciones distintas de un mismo campo.
- Las tres rutas `/calculos/{hidraulico,agronomico,energetico}/extraer` (main.py) aplican el
  filtro antes de extraer, y guardan `fuente_docs` (nombre + fecha de cada documento usado) junto
  a los datos extraídos. `_normalizar_verif_multisistema()` se extendió para no descartar esa
  clave (antes solo dejaba pasar sistemas/validado/fecha_validado/validado_por).
- `fuente_docs` se resetea a None si el revisor guarda manualmente (`/guardar`) — una vez
  editado/validado a mano, ya no corresponde seguir mostrando "extraído de X".
- `calculos.html`: nota "Datos extraídos de: {nombre} ({fecha})" bajo cada botón "Extraer de los
  documentos" — resuelve la necesidad de "no confundir al revisor" sin una vista/estado paralelo.

**Efecto práctico:** el mismo botón de siempre, al re-hacer clic tras una corrección del
consultor, ahora trae los datos del documento corregido (antes podía mezclar ambos sin avisar) y
resetea "validado" — obliga a revalidar con los datos nuevos.

---

## Sesión sep-2026 — Fix: versiones se etiquetaban por documento, no por presentación

El usuario reportó ver "documento 2 de 5" en una sugerencia de la IA cuando en realidad solo
había 2 presentaciones (inicial y respuesta a observaciones) — la confusión venía de que cada
presentación traía varios archivos complementarios (ej. Memoria + Anexo de curvas), subidos el
mismo día con segundos de diferencia, y `fecha_subida` tiene precisión de microsegundos: la
lógica anterior contaba y ordenaba por DOCUMENTO individual, así que 3 archivos del mismo día
quedaban etiquetados "1 de 5", "2 de 5", "3 de 5" como si cada uno reemplazara al anterior.

**Fix — nueva función compartida `_etiquetar_versiones_docs()`:** agrupa por DÍA CALENDARIO de
`fecha_subida` (no por documento) dentro de cada `tipo_doc`. Documentos del mismo tipo subidos
el mismo día son COMPLEMENTARIOS (sin etiqueta entre sí); solo un salto de día calendario indica
una presentación nueva. Se eligió "mismo día = complementario" porque en este flujo el ciclo
completo entre una presentación y su corrección (revisar → observar → el consultor corrige →
responde) media días o semanas — un salto de un día separa ambos casos con margen sin falsos
positivos previsibles.

Esta función REEMPLAZA el código de ordenar+etiquetar que estaba duplicado a propósito en
`evaluar_respuesta_subsanacion` y `evaluar_respuestas_item` (duplicado la sesión anterior para no
arriesgar tocar una función al arreglar la otra) — ahora que había que corregir un bug real en
esa lógica, mantenerla en un solo lugar evita que quede desincronizada entre las dos otra vez.
Actualizado también el criterio "VERSIONES MÚLTIPLES" del prompt en ambas funciones para explicar
el nuevo formato de etiqueta ("[versión más reciente]" / "[presentación N de M — versión
anterior]").

**Pendiente:** aplicar el mismo criterio (agrupar por día, no por documento) cuando se diseñe la
extracción de datos para el Chequeo de Cálculos que reflexionamos en esta sesión (ver más abajo
la conversación sobre "Extraer de documentos respuesta") — la función ya queda lista para
reutilizarse ahí.

---

## Sesión sep-2026 — Fix: guardar una observación borraba las sugerencias de las demás

Perdida de datos real reportada por el usuario: evaluó las 8 observaciones de Diseño Hidráulico
con "Evaluar ítem con IA", luego hizo clic en "Marcar como resuelta" en la primera — y las
sugerencias de las otras 7 desaparecieron al recargarse la página.

**Causa:** el formulario de "Marcar como resuelta"/"Reiterar" es un POST normal (no AJAX) que
termina en `RedirectResponse` → recarga completa de la página. Los textarea de "respuesta" de
las observaciones AÚN NO guardadas vuelven a renderizarse vacíos (nunca se persisten en el
servidor hasta que el revisor decide esa observación puntual). `restaurarIA()` sí tenía guardada
la evaluación en `sessionStorage` (sobrevive la recarga, misma pestaña), pero la descartaba
porque comparaba `textarea.value` (ahora vacío) contra el texto que se evaluó — nunca calzaban,
así que borraba la entrada en silencio sin avisar. Este problema YA EXISTÍA en el flujo
individual (evaluar de a una sin guardar), pero pasaba inadvertido porque ese flujo no invita a
acumular varios borradores sin guardar; el botón nuevo "Evaluar ítem con IA" sí lo hace por
diseño, así que lo volvió doloroso y visible.

**Fix — 100% client-side, sin tocar backend ni modelo de datos:** en `restaurarIA()`
(`respuestas.html`), si el textarea está vacío al comparar, se restaura primero el texto de la
respuesta guardado en `sessionStorage` y LUEGO se compara/restaura la sugerencia — completa la
intención original de la función (ya decía en su comentario que debía sobrevivir recargas) sin
tocar `evaluar_respuesta_subsanacion`, `evaluar_respuestas_item` ni ninguna ruta.

---

## Sesión sep-2026 — Fixes tras primera prueba de la evaluación conjunta

Dos ajustes reportados por el usuario en su primera prueba del botón "Evaluar ítem con IA":

**1. Botón mal ubicado.** Quedaba DESPUÉS de las badges de conteo (`grupo-resumen`), que tienen
`margin-left:auto` — el botón terminaba empujado más a la derecha que las badges, rompiendo la
alineación consistente con el resto de los ítems. Movido a ANTES de `grupo-resumen`, junto al
nombre del ítem: las badges vuelven a quedar pegadas al borde derecho, igual que siempre.

**2. Evaluación superficial (el hallazgo más importante).** El usuario subió el documento de
diseño agronómico corregido a otra IA y esta encontró inconsistencias de fórmulas/datos; sin
embargo la app había dado por resueltas TODAS las observaciones de ese ítem. Causa: el prompt de
`evaluar_respuesta_subsanacion` y `evaluar_respuestas_item` solo pedía comprobar que el documento
reemplazado "tocara" el punto observado (presencia), sin pedir verificar si el valor/fórmula
corregido es correcto y consistente con el resto del diseño. Se agregó el criterio
"VERIFICACIÓN TÉCNICA REAL, NO SOLO PRESENCIA" en AMBAS funciones: exige revisar unidades,
relaciones entre variables y coherencia de fórmulas contra el método declarado, y marcar
"no_resuelta" si aparece una inconsistencia NUEVA en la versión corregida aunque no sea
exactamente lo que pedía la observación original. En la versión batch se agregó además una
frase explícita: un cambio que resuelve una observación puede dejar otra parte del diseño
inconsistente, y hay que revisarlo porque se están viendo varias observaciones a la vez.

**Pendiente de confirmar:** el usuario debe volver a probar con el mismo documento/observaciones
que generaron el hallazgo, para verificar que el nuevo criterio efectivamente detecta las
inconsistencias que la IA externa sí encontró.

---

## Sesión sep-2026 — Evaluación conjunta con IA para ítems núcleo (Respuestas)

**Problema planteado por el usuario:** en Diseño Hidráulico y Diseño Fotovoltaico, las
observaciones del mismo ítem casi nunca son independientes — son facetas de un mismo rediseño
(ej. un caudal recalculado cambia a la vez la CDT, la potencia de bomba y el diámetro de
tubería). Evaluarlas una por una con `evaluar_respuesta_subsanacion()` (una llamada IA por
observación) podía dar veredictos inconsistentes sobre el mismo cambio de fondo, además de ser
más caro (N llamadas en vez de una).

**Solución implementada — 100% aditiva, no se tocó nada existente:**
- `analyzer.py`: nueva función `evaluar_respuestas_item()`, independiente de
  `evaluar_respuesta_subsanacion()` (duplica su lógica de selección/orden/versión de documentos
  e imágenes a propósito, para no arriesgar la función que ya funcionaba bien). Recibe una LISTA
  de observaciones del mismo ítem, arma un solo prompt que las enumera contra los mismos
  antecedentes, y pide de vuelta `{"evaluaciones": [{"obs_id", "recomendacion", "fundamento"}]}`.
  Mismo criterio de versiones múltiples que la función individual (ver sesión anterior).
  `ITEMS_EVALUACION_CONJUNTA = {"diseno_hidraulico", "diseno_fotovoltaico"}` — gatilla en qué
  ítems se ofrece esta evaluación conjunta.
- `main.py`: nueva ruta AJAX `POST /proyecto/{id}/item/{item_key}/evaluar-respuestas-item`,
  hermana de `/observacion/{obs_id}/evaluar-respuesta` (que queda intacta). Recibe del cliente
  un mapa `{obs_id: respuesta}` vía `FormData` (campo `datos` en JSON), arma la lista de
  observaciones con el mismo criterio de "Contra Observación" que la ruta individual, llama una
  vez a `evaluar_respuestas_item()`, devuelve `{resultados: {obs_id: {...}}}`.
- `respuestas.html`: botón "Evaluar ítem con IA" en el encabezado de grupo (`grupo-h2`), visible
  SOLO si `grupo.key in items_evaluacion_conjunta` (pasado desde `pagina_respuestas()`). Nueva
  función JS `evaluarGrupoIA()` que junta las respuestas transcritas (aún sin guardar) de todas
  las observaciones abiertas del grupo, llama a la ruta nueva, y por cada resultado reutiliza
  TAL CUAL `mostrarResultadoIA()`/`guardarIA()` — el resto del flujo (guardar, deshacer,
  sessionStorage) no cambió en absoluto.

**Estado:** pusheado, pendiente de prueba del usuario en un proyecto real con observaciones
abiertas en Diseño Hidráulico o Fotovoltaico.

---

## Sesión sep-2026 — Cierre de pendientes confirmados por el usuario

Confirmados OK en producción (sep-2026): Sección Respuestas (rondas, estados, badges);
PEPA + Ficha tacha resueltas; Caudal del emisor por sistema.
Pendientes sin probar aún: Caudal por turnos + CDT ruta crítica; Word presupuesto tabla.
Bloqueado explicado: FV en Memoria Completa requiere perfil solar horario que solo existe
dentro de fotovoltaico_riego_v15.html — no hay forma de desbloquearlo sin exportar esos datos.

---

## Sesión sep-2026 — Evaluación del Consultor: fix truncación de observaciones

`_limitar_texto()` en `analyzer.py` tenía el umbral para usar límite de oración en `>= maxlen//2`
(125 chars para maxlen=250). Si la primera oración terminaba antes de los 125 chars, caía al
fallback `palabra + "…"`, dejando el texto truncado mid-idea. Bajado el umbral a `> 10`:
cualquier fin de oración (`. `, `; `, `.\n`, `\n`) pasado los primeros 10 chars se usa como
punto de corte, completando la idea correctamente.

Confirmados como OK en producción (sep-2026): Memoria COMPLETA con paridad total; costo de API
en Memorias standalone. Sin confirmar en expediente real: caudal del emisor por sistema; Word
con presupuesto en tabla.

---

## Sesión sep-2026 — Actualización app: Diseño de Invernadero v14 → v20

Reemplazada `static/invernadero_diseno_v14.html` por `invernadero_diseno_v20.html` (199KB).
Enlace en `_apps_menu.html` y CLAUDE.md actualizados a v20.

---

## Sesión sep-2026 — Actualización app: Diseño de Invernadero v7 → v14

Reemplazada `static/invernadero_diseno_v7.html` por `invernadero_diseno_v14.html` (188KB).
Enlace en `_apps_menu.html` y CLAUDE.md actualizados a v14.

---

## Sesión sep-2026 — Nueva app: Diseño de Invernadero v7

Agregada app standalone `static/invernadero_diseno_v7.html` al ecosistema de apps de riego.
La app cubre diseño de invernaderos que aparecen como obras anexas o complementarias en
proyectos CNR. Se agrega al menú "Apps" en `templates/_apps_menu.html` con el ítem
"Diseño de Invernadero". Se actualiza la lista de static/ en CLAUDE.md.

---

## Sesión sep-2026 — Carrete: tres bugs en `verificacion_diseno_riego()` y Q_necesario

**Bug 1 — `caudal_postura_ext` requería `n_posturas_ext` (no debería):**
En `verificacion_diseno_riego()`, la condición para usar Q_equipo del Carrete era
`if n_posturas_ext is not None and caudal_postura_ext:`. N_posturas solo se calcula cuando
hay velocidad de viento (necesaria para el espaciamiento de franjas). Sin viento, `n_posturas_ext`
queda `None` aunque Q_cañón sí esté disponible — la condición compuesta caía al genérico
`Q_requerido / n_sectores`, que produce un Q_operación incorrecto. Ahora la condición es
solo `if caudal_postura_ext:`.

**Bug 2 — Sin viento, `n_sectores` se calculaba con la fórmula de Goteo/Microaspersión:**
Cuando n_posturas_ext=None y caudal_postura_ext existe (Carrete sin viento), el código caía al
branch `else` que divide `Q_requerido/Q_fuente`. No corresponde para Carrete: el N° de
posturas es geométrico y sin viento no es calculable — no hay que inventarlo. Se agrega un
branch `elif caudal_postura_ext: pass` → `n_sectores = None`. Los bloques T_ciclo,
T_total_dia, días_necesarios y volumen_mínimo_estanque se omiten cuando `n_sectores is None`.

**Bug 3 — `tiempo_riego` se derivaba de Db/PP en vez de T_postura geométrico:**
Para Carrete, PP (pluviometría del cañón) es un dato de verificación, no de diseño. El tiempo
que dura una postura lo fija el modelo INIA-Carillanca (L_manguera/V_avance + Ti + Tfe). Se agrega
`tiempo_postura_ext` a la firma de `verificacion_diseno_riego()` — si se pasa (de
`diseno_carrete()`), se usa directo como `tiempo_riego_hr` sin dividir Db por PP.

**Bug 4 — Q_necesario comparaba contra Q_diseño (con margen) en vez de Q_catálogo:**
`verificar_q_necesario_carrete()` recibía `q_diseno_ls = Q_catálogo × 1,15`. La comparación
agronómica correcta es contra Q_catálogo puro: el margen de sobredimensionamiento ya compensa
viento/averías, el criterio agrónómico exige que el equipo BASE alcance. Se agrega `q_catalogo_ls`
a la función y al resultado dict (para que las plantillas lo muestren con la etiqueta correcta).
En `main.py` se pasa `datos["caudal_canon_m3h"] / 3.6`. En los templates se muestra "Q catálogo"
en vez de "Q diseño elegido (catálogo + margen)". El JS de `calculos.html` también usa
`caudalCanon / 3.6` para la comparación en vivo.

**Cambios en los tres lados (Regla 10):**
- `calculos_riego.py`: `verificacion_diseno_riego()` + `verificar_q_necesario_carrete()`
- `main.py`: inicialización de `tiempo_postura_ext`, extracción desde `carrete_check`,
  paso a `verificacion_diseno_riego()`, paso de `q_catalogo_ls` a Q_necesario,
  `q_catalogo_ls` en `_rellenar_none` de carrete_check
- `templates/informe_calculo.html` + `informe_calculo_completo.html`: etiqueta "Q catálogo"
- `templates/calculos.html` JS: comparación usa `caudalCanon / 3.6`

---

## Sesión sep-2026 — Carrete: chequeos Q_necesario y TRD>24h (Diseñador v134)

El usuario pidió agregar dos chequeos nuevos al sistema Carrete del Chequeo interactivo,
replicando exactamente lo que hace `calcCarP()` en el Diseñador de Riego v134.

**Chequeo 1 — Q mínimo necesario (demanda agronómica pura):**
```
Q_nec [l/s] = ETc × 10.000 × Sup / (Ef × TRD × 3600)
```
Fr se cancela algebraicamente — no interviene. Se compara contra Q_diseño (catálogo × (1 + margen)),
ya calculado en `diseno_carrete()`. Si Q_diseño < Q_necesario → alerta de rechazo.

**Chequeo 2 — Validación TRD ≤ 24 hr:**
Si el TRD declarado supera 24 horas → alerta bloqueante: TRD es el tiempo de riego DIARIO, no el
de una pasada completa del ciclo (eso lo calcula Días Necesarios).

**Caso de prueba validado contra el Diseñador (ETc=4,70 mm/día, Sup=3,68 ha, Ef=75%, TRD=34,3 hr):**
→ Q_necesario = 1,868 l/s ✓ · TRD>24h alerta ✓

**Arquitectura:** Q_necesario requiere ETc de `cadena_agronomica()`, que se llama DESPUÉS de
`diseno_carrete()`. Solución: nueva función `verificar_q_necesario_carrete()` en `calculos_riego.py`,
llamada desde `main.py` inmediatamente después de `cadena_agronomica()`, que actualiza
`carrete_check` con los campos `q_necesario_ls` y `equipo_cubre_demanda`. `trd_supera_24h` no
necesita ETc, se calcula dentro de `diseno_carrete()` directamente.

**Implementado en los tres lados (Regla 10):**
- `calculos_riego.py`: `trd_supera_24h` en `diseno_carrete()` + nueva `verificar_q_necesario_carrete()`
- `calculos.html`: 2 filas HTML nuevas `.campo-carrete` + JS (TRD en bloque Carrete; Q_nec post-ETc)
- `informe_calculo.html` + `informe_calculo_completo.html`: bloques formula/compara/explica

**No requirió cambios en `exportar_disenador.py`** — son chequeos de validación, no datos que
se exportan al Diseñador.

**Versión del Diseñador:** el usuario adjuntó v134 (mismo `calcCarP()`, con la Minuta Paso B que
incluye Q_necesario). Se instaló como `static/disenador_riego_v134.html` en commit posterior (ver
próxima entrada), pero los chequeos se implementaron en este commit.

## Sesión sep-2026 — Instalación Diseñador de Riego v134

Se instaló `disenador_riego_v134.html` en `static/`, reemplazando v133. Sin cambios de IDs
(diff de IDs v133↔v134 vacío → `exportar_disenador.py` no requirió ajustes). Se actualizaron
referencias v133→v134 en: `_apps_menu.html`, `CLAUDE.md` (3 ocurrencias), `calculos_riego.py`,
`exportar_disenador.py`.

---

## Sesión sep-2026 — Nueva app "Cálculo de Superficies" en el menú Apps

El usuario adjuntó `Superficies-Tecnificacion-V2.html`, una app standalone nueva (sin relación
directa con el resto de las apps hermanas, calcula superficies de tecnificación de riego) y pidió
agregarla al menú desplegable "Apps".

Copiada a `static/superficies_tecnificacion_v2.html` (mismo patrón de nombres que las demás:
`<nombre>_vN.html`, sin build, HTML único). Agregado el link en `templates/_apps_menu.html`
(único punto de mantención del menú, ya documentado ahí) como "Cálculo de Superficies" — nombre
corto, autoexplicativo, sin texto de acompañamiento. `CLAUDE.md` actualizado con el nuevo archivo
en el listado de `static/`.

No requirió cambios en `exportar_disenador.py` ni en los cálculos: es una app independiente, no
extiende ni reemplaza el Diseñador de Riego ni ningún dato validado de los tres lados (Regla 10).

---

## Sesión sep-2026 — Estado "Aprobado Técnicamente" → "Aprobado"

El usuario avisó que el primer proyecto llegó al final del proceso de subsanación y queda en
condiciones de aprobarse — y de paso pidió sacar "Técnicamente" del nombre del estado, porque el
sistema hoy solo hace revisión Técnica (no hay revisión Legal implementada), así que la palabra
sobraba.

Rename limpio en `main.py`: `ESTADOS_PROYECTO`, `ESTADOS_PROYECTO_BADGE`,
`ESTADOS_PROYECTO_COLOR_SOLIDO` y el comentario de la sección de subsanación. Sin entrada nueva en
`ESTADOS_LEGACY` — el usuario confirmó que es el PRIMER proyecto que llega a este estado, no hay
ningún proyecto guardado con el nombre viejo que migrar (mismo criterio que otros renames de esta
app: shim de compatibilidad solo cuando de verdad hay datos existentes que perderían el valor).

Grepeado el repo completo (`.py`/`.html`/`.md`) antes de cerrar: sin más referencias activas a
"Aprobado Técnicamente" salvo entradas de este mismo historial (registro de lo que pasó en su
momento, no se reescribe).

---

## Sesión sep-2026 — Respuestas: selector de estado a la fila del conteo (ahorro de filas)

Pedido del usuario, inmediatamente después de la entrada siguiente (3ª ronda opcional + botón
Rechazar): mover el selector de estado del encabezado a la fila del conteo de observaciones,
alineado a la derecha, y eliminar el texto explicativo — "siempre es un objetivo deseado" ahorrar
filas verticales.

**Implementado en `templates/respuestas.html`:** el selector de estado (botón + menú desplegable,
mismo patrón que `proyecto.html`) se sacó del encabezado y pasó a ocupar el espacio a la derecha
de la fila "{{ n_resueltas }} de {{ total }} resueltas · ...", reemplazando ahí los botones "Dar
por Aprobado Técnicamente"/"Rechazar Proyecto" (de la entrada anterior) y el texto muted
condicional. Con el selector general siempre visible y sin gating, esos dos botones específicos
quedaron redundantes — un solo control para todo el estado del proyecto, en vez de tres piezas de
UI distintas turnándose en el mismo lugar.

**Limpieza de código muerto en `main.py`** (confirmado con grep antes de borrar, cero
referencias): ruta `POST /proyecto/{id}/aprobar-tecnicamente` (sin más llamador tras sacar su
botón) y las variables `todas_resueltas`/`todas_finalizadas` en `pagina_respuestas()` (ya no se
leen en el template). `n_resueltas`/`n_no_resueltas`/`n_esperando`/`n_reobservadas` se mantienen
— siguen alimentando el conteo de la fila.

Validado: `ast.parse` de `main.py` y parseo completo de `respuestas.html` con
`jinja2.Environment` (filtros custom stubeados), sin errores.

---

## Sesión sep-2026 — Respuestas: 3ª ronda opcional + botón Rechazar

Dos pedidos del usuario, revisando la 2ª (última) ronda de un proyecto real:

### 1. Botón "Reiterar — última ronda" → "Obs. No resuelta"

En la última ronda, hacer clic ahí no reitera nada — cierra la observación como no resuelta sin
más ciclos. El texto anterior ("Reiterar — última ronda") describía la acción de reiterar, no el
resultado. Cambiado a "Obs. No resuelta" (texto del usuario, literal).

### 2. Tercera ronda opcional por proyecto (Pequeña Agricultura permite hasta 3)

No es automático por `programa == "pequena_agricultura"` — hay proyectos PEPA que se resuelven en
2 rondas sin necesitar la 3ª, así que es un campo NUEVO e independiente:
`proyecto["max_rondas_subsanacion"]` (2 por defecto cuando no existe, 2 o 3 al guardar).

**Backend (`main.py`):**
- `MAX_RONDAS_SUBSANACION = 2` queda como default/fallback, ya no como tope fijo.
- `_estado_subsanacion(obs, max_rondas=MAX_RONDAS_SUBSANACION)` — recibe el tope como parámetro
  en vez de leer la constante global directo. Los 4 lugares que la llaman
  (`pagina_respuestas` ×2, `registrar_respuesta_subsanacion`, `aprobar_tecnicamente`) le pasan
  `proyecto.get("max_rondas_subsanacion") or MAX_RONDAS_SUBSANACION`.
  - Bug real evitado en `registrar_respuesta_subsanacion`: antes llamaba a `_estado_subsanacion(obs)`
    SIN pasar el tope — con un proyecto en tope 3, al llegar a la ronda 3 el default (2) habría
    hecho que `_estado_subsanacion` devolviera `estado="no_resuelta"`/`puede_responder=False` y
    bloqueara al revisor de registrar esa 3ª ronda aunque el proyecto sí la permitiera. Corregido
    ANTES de que llegara a producción (revisado en el diseño, no reportado por el usuario).
- Ruta nueva `POST /proyecto/{id}/max-rondas` (`max_rondas: int`, valida 2 o 3, guarda, vuelve a
  `/respuestas`) — mismo patrón que `/programa`.
- Cambiar el tope a mitad de camino no necesita migración: si una obs. ya estaba "no_resuelta"
  con 2 rondas y el revisor sube el tope a 3, `_estado_subsanacion` la vuelve a mostrar
  "esperando" ronda 3 automáticamente (se deriva del tope vigente en cada carga, no se guarda un
  estado congelado).

**Frontend (`respuestas.html`):**
- Selector simple "Rondas: [2/3]" en el encabezado (junto a Ficha/estado), siempre visible —
  `<select onchange="this.form.submit()">`, mismo patrón que el selector de Programa en Resumen.
  Tooltip: "Pequeña Agricultura permite hasta 3, opcional según lo necesite cada caso."
- Botón "Obs. No resuelta" (antes "Reiterar — última ronda"): la condición pasó de
  `sub.ronda_actual == 1` (hardcodeaba que la ronda 2 SIEMPRE era la última) a
  `sub.ronda_actual == max_rondas` — con tope 3, la ronda 2 sigue diciendo "Reiterar (no la
  resuelve)" porque todavía queda la 3ª.
- Badge "No resuelta (2 rondas)" → "No resuelta ({{ sub.rondas|length }} rondas)": usa el conteo
  REAL de rondas de esa observación (más robusto que reflejar el tope del proyecto, que pudo
  haber cambiado después de que esa observación quedara no resuelta).

### 3. Texto contradictorio "Aprobado Técnicamente" vs selector de estado (reportado de paso)

El usuario notó que el texto "El botón 'Aprobado Técnicamente' se habilita cuando todas las
observaciones estén resueltas" implicaba que ESE era el único camino — pero el selector de
estado del encabezado ya permite elegir "Rechazado" en cualquier momento, sin ninguna validación
contra el estado de las observaciones (útil cuando el consultor no respondió dentro del plazo).
Contradicción real: el texto sonaba a que había que esperar, cuando "Rechazar" siempre estuvo
disponible aparte.

**Fix:** la franja superior de Respuestas ahora tiene 3 estados en vez de 2:
- `todas_resueltas` → botón "Dar por Aprobado Técnicamente" (sin cambios).
- `todas_finalizadas` (ninguna obs. "esperando"/"re-observada", pero no todas resueltas — o sea,
  queda al menos una "no_resuelta") → botón NUEVO "Rechazar Proyecto", mismo endpoint
  `POST /proyecto/{id}/estado` que ya usa el selector (`estado=Rechazado`), con confirm.
- Si no (todavía queda algo pendiente de responder) → texto reescrito, aclara que Rechazar está
  disponible en cualquier momento desde el selector, no solo al terminar las rondas.

Se calcula `todas_finalizadas = total > 0 and (n_esperando + n_reobservadas) == 0` en
`pagina_respuestas()`. Se eliminó el párrafo secundario viejo ("Hay N observación(es) que no se
resolvieron tras las 2 rondas...") — quedó redundante con el botón nuevo y el texto reescrito.

**Validado:** `python3 -m py_compile`/`ast.parse` de `main.py`, y parseo completo de
`respuestas.html` con `jinja2.Environment` (filtros custom stubeados) — ambos sin errores.

---

## Sesión sep-2026 — Diseñador de Riego actualizado a v133 (limpieza interna)

El usuario subió `disenador_riego_v133.html` ("se corrigieron algunos errores internos"). Diff
completo contra v131 (199 líneas) revisado antes de reemplazar:

- **Bug real corregido:** `id="m-dl"` estaba DUPLICADO en v131 (Microaspersión) — "Dist. entre
  Laterales [m]" Y "Ø Int. Lateral [mm]" compartían el mismo id. `getElementById` solo
  encontraba el primero (Dist. entre Laterales), así que la lógica que debía leer/escribir el
  diámetro interior (`calcSalidasM()`) estaba tocando el campo equivocado. Renombrado a
  `id="m-dl2"` para el diámetro; el campo de distancia conserva `m-dl`.
- **Limpieza de referencias rotas:** `a-aspmod`/`c-cmod` se referenciaban en JS
  (`document.getElementById(...)`) pero NO tenían elemento HTML real en v131 (huérfanos, ya sin
  efecto salvo el fallback `?.value` → `'—'`) — reemplazados por el selector `a-tipe`/`c-tipe`
  (con la función nueva `_emisorNombre()`, que resuelve el nombre real desde el array
  `EMISORES` por índice), que ya existía y sí funcionaba.
- **Código muerto eliminado:** funciones duplicadas o sin uso (`loadProject`, `delSectorUI` +
  `delSector` duplicado, `addSector`/`commitSector` obsoletos, `mgrPrecios`,
  `_toggleCapasGenerico`/`toggleCapasA`/`toggleCapasC`, `fmt()` duplicado, cuerpo de
  `showDerechoArt`).
- Ajustes menores: filtro de goteo (`g-filtro`, campo que no existe — cae fijo a "Malla", con
  comentario); textura de goteo (`g-tex`, ídem, cae fija a "franco"); criterio de riego de
  Microaspersión (`m-crit`, ídem, fijo 50%); filtro `isAsp` ahora también excluye emisores tipo
  "micro" de la lista de aspersores.

**Verificado contra `exportar_disenador.py` antes de aplicar** (Regla 10): se comparó el SET
COMPLETO de `id="..."` entre v131 y v133 (no solo los cambios visibles en el diff) — el único id
nuevo es `m-dl2`, ninguno se eliminó. `exportar_disenador.py` no referencia `a-aspmod`/`c-cmod`
en ningún lado (grepeado, 0 resultados) y su `put("dl", ...)` sigue apuntando al `m-dl` correcto
("Dist. entre Laterales", sin cambios) — la exportación queda intacta, sin necesidad de tocar
`exportar_disenador.py`.

**Cambio mecánico en este repo:** `static/disenador_riego_v131.html` → `v133.html` (`git rm` +
`git add`), enlace en `_apps_menu.html`, comentarios en `calculos_riego.py`/
`exportar_disenador.py`, y las 2 menciones en `CLAUDE.md`.

---

## Sesión sep-2026 — Los "pendientes" del Diseñador de Riego ya estaban resueltos

El usuario pidió el prompt de handoff para los 2 bugs que CLAUDE.md daba por pendientes desde la
actualización a v129 (turno "cada X días" ÷168, `reponeOk` multi-día) — pidiendo explícitamente
verificar que la solución esté bien resuelta y no "en duda". Antes de armar el prompt, se leyó el
código real de `evalAcum()` en `static/disenador_riego_v131.html` (línea 6799) en vez de confiar
en la nota vieja — y AMBOS bugs ya estaban corregidos ahí:

1. **Turno "cada X días":** líneas 6804-6809. Dos campos por sistema (`{pfx}-turno-hrs` +
   `{pfx}-turno-dias`, con label "Cada cuántos días" en el HTML), fórmula
   `qFef = qF*(turnoHrs/(turnoDias*24))` — exactamente la generalización ÷(N×24) que pedía el
   handoff, no el ÷168 fijo. Sin rastro de `168` en todo el archivo.
2. **`reponeOk` multi-día:** líneas 6816-6821. Recibe `diasCiclo` como parámetro de `evalAcum()`,
   `ventanaReposicion = (diasCiclo*24) - T`, `reponeOk = tRepone <= ventanaReposicion` —
   exactamente el fix que pedía el handoff (antes comparaba contra `24-T` fijo, fallaba siempre
   con T>24h de Aspersión/Carrete multi-día).

**Conclusión: ambos ya estaban aplicados en v129** (el diff v129→v131, revisado en la entrada de
abajo, no toca estas líneas — así que venían de antes). La nota "pendiente, prompt entregado, aún
no aplicado" quedó arrastrándose sin verificar contra el archivo real durante dos actualizaciones
de versión (v129→v131) — corregida en `CLAUDE.md`. No se armó ningún prompt de handoff: no hacía
falta.

Detalle menor, NO reportado como bug (diferencia de comportamiento, no error): en Python
(`calculos_riego.py`, `verificacion_diseno_riego`) si se declara `horas_disponibles_turno` sin
`periodo_turno_dias`, éste cae a 7 por defecto (turno semanal implícito). En el JS, si
`turno-dias` queda vacío, `qFef=qF` (sin ajuste — se trata como continuo), aunque `turno-hrs` sí
tenga un valor. Distinto default, no un error — el placeholder "continuo" en `turno-hrs` ya
comunica que hace falta completar ambos campos para que aplique el turno.

---

## Sesión sep-2026 — Diseñador de Riego actualizado a v131

El usuario subió `disenador_riego_v131.html`. Diff completo contra la v129 (21 líneas): agrega
importación de cultivos/fuentes nuevos y de anexos desde "Ficha de Terreno" (`importProject`) —
nada relacionado con los bugs pendientes (turno "cada X días" ÷168, `reponeOk` multi-día), que
siguen SIN aplicar en esta versión. Se reemplazó `static/disenador_riego_v129.html` por
`static/disenador_riego_v131.html` (`git rm` + `git add`, no queda el archivo viejo en el repo) y
se actualizó el enlace en `templates/_apps_menu.html`, más las referencias de comentario en
`exportar_disenador.py` y `calculos_riego.py` (catálogo `TUBOS`) y en `CLAUDE.md` (índice de
archivos, instrucción del export, nota de bugs pendientes).

---

## Sesión sep-2026 — Respuestas: colapso de ítems, estado "Obs. Ronda 2", fixes de costo/precio

Serie de ajustes sobre `templates/respuestas.html` (más `main.py` y `analyzer.py` puntuales),
todos ya pusheados a `main`, usuario probando.

### Colapso de ítems (3 iteraciones hasta el criterio correcto)

Pedido: comprimir en Respuestas los ítems ya evaluados, igual que la grilla compacta de la
sección Revisión, para despejar la vista.

1ª vuelta: colapso condicional a que el ítem no tuviera obs. "esperando" — mal, porque la
condición se evaluaba en cada carga de página, así que un ítem con algo pendiente aparecía
SIEMPRE expandido, incluso recién abierta la página (el usuario pidió justo lo contrario: todos
comprimidos al inicio). 2ª vuelta: colapso incondicional para todos al cargar — mejor, pero al
marcar una observación (resuelta/reiterada) el POST recarga la página entera y, si el ítem
todavía tenía otras obs. por analizar, se volvía a comprimir en cada vuelta — molesto a mitad de
trabajo. Criterio final (`respuestas.html`):

- **Carga inicial de la página:** TODOS los ítems arrancan comprimidos, sin excepción — cada
  `.grupo-card` lleva `data-grupo-key` (nombre del ítem) y `data-cnt-esp` (N° de obs. en
  "Esperando", ronda 1 sin tocar) como atributos `data-*`.
- **Expandir a mano:** `toggleGrupo()` guarda la intención en `sessionStorage` (clave
  `grupoAbierto_{proyecto_id}_{nombre}`, por pestaña del navegador) cuando el revisor abre un
  ítem. Sobrevive el reload de cada envío de formulario dentro de ese ítem — no hay que
  reabrirlo entre observación y observación.
- **Cierre automático:** `restaurarGrupos()` (en `DOMContentLoaded`) reabre solo los ítems
  marcados en `sessionStorage` Y con `data-cnt-esp > 0` (todavía queda algo en "Esperando" —
  ver más abajo por qué "Re-observada" NO cuenta acá). Si ya no queda nada "Esperando", el ítem
  se comprime solo y se borra la marca de `sessionStorage` — el revisor no tiene que cerrarlo a
  mano cuando termina.
- Bug colateral: `autoResize()` (alto de los textareas "Respuesta"/"Contra Observación" según su
  contenido) medía `scrollHeight` mientras el grupo estaba oculto (`display:none` → da 0),
  dejando el textarea con alto inline forzado a `0px` aunque el grupo se expandiera después. Fix:
  `autoResize()` se salta la medición si `el.offsetParent === null` (oculto); `toggleGrupo()` la
  vuelve a llamar al abrir. Se agregó `min-height:2.6rem` en el CSS como respaldo.

### Distinguir "Esperando" (ronda 1) de "Re-observada" (ronda 2 pendiente)

`_estado_subsanacion()` (`main.py`) devuelve `estado: "esperando"` tanto para una obs. nunca
respondida (ronda 1) como para una ya reiterada por el revisor que espera la ronda 2 — mismo
badge naranja "Esperando respuesta" para ambos casos, confuso. Se distingue en todos lados con
`sub.ronda_actual > 1` (backend) sin tocar `_estado_subsanacion()`:

- Badge de cada observación: "Re-observada", morado (`.sub-reobservada`, mismo tono que
  `badge-legal`), en vez de "Esperando respuesta (ronda N)".
- Borde izquierdo del `.obs-card`: morado en vez de naranja para el mismo caso.
- Resumen del ítem colapsado (badges de conteo) y franja superior del proyecto (contador
  general): separan "N esperando" de "N re-observada(s)" — `main.py` calcula `n_esperando` y
  `n_reobservadas` por separado en `pagina_respuestas()`.

Importante: "Re-observada" NO cuenta como pendiente para el criterio de colapso — el revisor ya
actuó sobre esa observación (la reiteró), no hay razón para mantener el ítem abierto por ella.
Solo "Esperando" (ronda 1, sin tocar) mantiene el ítem expandido.

### Nuevo estado de proyecto "Obs. Ronda 2"

Entre "Resp. Obs.1" y "Resp. Obs.2" en `ESTADOS_PROYECTO` (`main.py`) — marca que ya se
revisaron TODAS las respuestas de la ronda 1 (algunas se reiteraron) y el proyecto queda
esperando que el consultor responda la ronda 2; sin este estado intermedio no había dónde
reflejar ese punto exacto del flujo. Color propio: `badge-administrativa` / `#6e6e73` (gris) —
al principio se probó con el mismo morado de "Resp. Obs.1/2" pero se confundían, el usuario pidió
un color distinto.

### Encabezado de Respuestas: botón Ficha + selector de estado

Se replicó el botón "Generar Ficha de Revisión" (ya existente en `proyecto.html`) y el selector
de estado del proyecto (mismo patrón de menú desplegable + `toggleMenuEstado()`) en el
encabezado de `respuestas.html`, alineados a la derecha con `margin-left:auto`/`0.5rem` para no
sumar alto ni quedar pegados. El `POST /proyecto/{id}/estado` ya volvía a la página de origen vía
`_volver_a()` (Referer) — no hizo falta tocar el backend, solo pasar `estados_proyecto_opciones`
al contexto de `pagina_respuestas()`.

### Fix: contador de costo "congelado" tras evaluar con IA

Reportado como "hice un par de evaluaciones que no suman nada". Investigado a fondo (acumulador
por `ContextVar`, `_registrar_costo`, posible carrera de escritura en Postgres — descartada
porque el usuario confirmó que nunca evalúa 2 observaciones en paralelo) hasta confirmar la causa
real: "Evaluar respuesta con IA" es AJAX puro (`fetch`), no recarga la página — el badge de costo
del encabezado (`_costo_api.html`) se arma en el servidor y se pinta una sola vez al cargar. El
costo SÍ se sumaba y guardaba bien; el número en pantalla solo quedaba desactualizado hasta el
próximo F5. Fix: `/observacion/{id}/evaluar-respuesta` ahora devuelve el desglose completo
(`_costo_para_vista()`, con la fecha ya formateada) en el JSON; `actualizarCostoApi()` (JS) repone
el panel entero del badge (total, por paso, por ítem, pie) sin esperar un reload.

### Fix: precio de Sonnet 5 desactualizado

`_precio_sonnet5()` (`analyzer.py`) asumía que el precio promocional de lanzamiento (USD 2/10 por
MTok) vencía el 31-08-2026 y volvía sola al precio de lista (3/15). El usuario confirmó a mano en
`console.anthropic.com` (10-sep-2026) que Sonnet 5 seguía en USD 2/10 — el vencimiento asumido no
ocurrió. Como la fecha de hoy ya había pasado el supuesto corte, el código llevaba desde el
1-sep sobreestimando 50% el costo de cada llamada con visión (planos/escaneados). Se reemplazó la
lógica de expiración por un precio fijo en `PRECIOS_USD_POR_MTOK`, igual que Haiku 4.5 y Sonnet
4.6 — sin mecanismo de detección automática; si Anthropic lo cambia de nuevo hay que actualizarlo
a mano. De paso se confirmaron con la misma consola los multiplicadores de caché: escritura 2× el
precio de input para TTL 1h (el que usa esta app en todas sus llamadas — la página de precios por
defecto muestra el 1,25× de TTL 5min, que no aplica acá) y lectura 0,1× en los tres modelos —
coincidían con lo que ya tenía el código para Haiku 4.5 y Sonnet 4.6, sin cambios ahí.

---

## Sesión sep-2026 — Programa Pequeña Agricultura (PEPA) + Ficha tacha resueltas

### Programa Pequeña Agricultura (PEPA)

El usuario agregó al Drive dos instructivos oficiales de la CNR para el Programa Especial de
Pequeña Agricultura — Instructivo Legal (Res. 371/2024) e Instructivo Técnico (Res. 585/2024).
Se leyeron con Google Drive MCP y se implementó soporte completo en la app.

**Campo `programa` en el proyecto** (`"pequena_agricultura"` | `"estandar"`, default PEPA).
Ruta `POST /proyecto/{id}/programa` en `main.py` lo guarda. Por defecto todos los proyectos son
PEPA (todos los actuales lo son); el revisor puede cambiarlo a "Estándar" si corresponde.

**Badge en el encabezado** (visible en todas las páginas del proyecto): texto "PEPA" en
`var(--text-2)`, sin fondo, junto al código y postulante en la línea 3 del header. Solo aparece
cuando `programa == "pequena_agricultura"` (o si no está seteado, ya que el default es PEPA).

**Selector en la página Resumen**: `<select>` con "Pequeña Agricultura (PEPA)" y "Estándar",
alineado a la derecha junto al botón "Imprimir informe" (`margin-left:auto` para que funcione
incluso con `flex-wrap`). Cambia al instante (onchange submit). Archivo: `templates/proyecto.html`.

**`ITEMS_PEPA_EXTRA`** en `analyzer.py` — dict con texto adicional para los 4 ítems más
relevantes según el Inst. Técnico 585/2024. Se concatena al `checklist` del ítem cuando el
proyecto es PEPA, antes de llamar a `_analizar_grupo()`. La función `analizar_item()` recibe
el nuevo parámetro `programa: str = ""`. En `main.py`, `_analizar_item_fondo()` pasa
`programa=proyecto.get("programa", "pequena_agricultura")`.

Criterios inyectados por ítem:
- **`hidrologico`**: Art. 56 (0,5 L/s, 650 m³/mes), Art. 10 precipitaciones Anexo 6.
- **`pruebas_bombeo`**: Art. 56 — mínimo 3h estabilización o prueba agotamiento/recuperación;
  castigo 50% si la prueba no fue en los 3 meses de nivel crítico; foto georreferenciada con
  postulante y profesional; informe firmado por consultor.
- **`diseno_hidraulico`**: automatización obligatoria si >8h/día y/o ≥5 sectores; aspersión
  móvil máx 8h incluyendo traslado; SCALLS con balance hídrico anual mensualizado; embalses
  ≤2,5m/1.000m³ con diseño simplificado; obras hormigón ≤50cm sin cálculo estructural; embalses
  <1.000m³ sin geomembrana → mecánica de suelos; invernaderos con informe estructural + bajada
  aguas lluvias; suelos CCU V/VI/VII → informe técnico del consultor.
- **`presupuesto`**: máx 1.000 UF; obras acumulación abiertas → cerco + salida emergencia;
  utilidades máx 10%; IVA permitido sin inicio actividades SII o con renuncia crédito fiscal;
  flete coherente con distancia; Excel con columna N° cotización; carta mano de obra del
  postulante; costo estudio no se carga si financiado por INDAP/CONADI/institución pública.

### Ficha: tacha observaciones resueltas

En `templates/ficha.html`: cuando la última ronda de una observación tiene `evaluacion ==
"resuelta"`, la clase `.obs-resuelta` aplica `text-decoration:line-through` + `opacity:0.65`
a todo el bloque (`.obs-resuelta, .obs-resuelta *`), igual que la vista del SEP en la imagen
que mostró el usuario. La condición se evalúa con `rondas_obs[-1].get("evaluacion") == "resuelta"`
(se renombró la variable `rondas` a `rondas_obs` para no colisionar con la declaración de `es_resuelta`).

---

## Sesión sep-2026 — Sección Respuestas: 3ª ronda de correcciones (auto-alto, formato y reorden)

Tras probar la 2ª ronda (ver entrada siguiente), el usuario pidió 3 ajustes más, todos en
`templates/respuestas.html` y `templates/ficha.html` (sin cambios en `main.py`):

**1. Textareas con alto fijo desperdiciaban espacio.** "Respuesta del consultor" (`rows="3"`) y
"Contra Observación" (`rows="2"`) mostraban mucho blanco vacío para una respuesta de una línea.
Se cambiaron a `rows="1"` + auto-resize por JS: función `autoResize(el)` (`el.style.height =
'auto'` y luego `= el.scrollHeight + 'px'`), llamada en el `oninput` de cada textarea y también
para todas las `.form-resp textarea` al cargar la página (por si el navegador restaura texto ya
escrito tras un back). CSS: `resize:none; overflow:hidden` (el resize manual del usuario ya no
tiene sentido si la altura la controla el contenido).

**2. La Contra Observación "se perdía" con formato de nota, y el usuario quería que definiera el
inicio de la ronda siguiente.** Antes vivía DENTRO del `ronda-box` de la ronda que la originó,
con caja ámbar (`.contra-obs`, borde `#c05621` + fondo tenue) y label inline ("**Contra
Observación:** texto..."), muy parecida visualmente a cualquier nota secundaria. Pedido del
usuario: "cada ronda se inicia con la Observación o con la Contra Observación según
corresponda" — es decir, la Contra Observación de la ronda N es conceptualmente la Observación
que abre la ronda N+1, y debe verse EXACTAMENTE igual que la Observación original (misma clase,
sin caja de color), con su label arriba (línea propia), no inline.

Se reestructuró el loop de rondas en ambos templates: para la ronda de índice `i` (0-based), si
`i > 0` se muestra ANTES del bloque de esa ronda un label "Contra Observación" + el `comentario`
de la ronda `i-1`, usando la MISMA clase que la Observación original (`.resp-txt` en
`respuestas.html`, `.obs-texto` en `ficha.html`) — cero CSS de "nota". La ronda 0 nunca lleva
este bloque porque su "observación de apertura" ya es el `obs.texto` de más arriba (mostrado una
sola vez, fuera del loop). Caso borde cubierto: si la ÚLTIMA ronda registrada fue `reiterada` y
tiene comentario pero no hay ronda siguiente (2 rondas agotadas, o el revisor aún no respondió
la próxima), se muestra el mismo bloque DESPUÉS del loop — es la última palabra del revisor y no
puede perderse solo porque no hay una ronda N+1 que la "abra" todavía.

CSS eliminado: `.contra-obs`/`.contra-obs-label` en ambos templates (ya no se usan). En
`ficha.html` se dejó solo `.obs-contra-label` (heading chico en línea propia, igual peso visual
que el resto de labels de la ficha) — el contenido usa `.obs-texto` sin clase nueva.

**3. Párrafo explicativo de la página eliminado.** La tarjeta introductoria al inicio de
`respuestas.html` ("Aquí se revisan las respuestas del consultor...", 4 líneas fijas siempre
visibles) se quitó completa — ahorra espacio vertical permanente en una página donde cada
observación aprobada ya ocupa su propia tarjeta; el flujo se entiende por los propios labels/
botones (ver Regla 8 de CLAUDE.md, minimalismo UI).

---

## Sesión sep-2026 — Sección Respuestas: 2ª ronda de correcciones (afinado tras la primera)

El usuario probó la primera ronda de correcciones (ver entrada siguiente) y pidió 7 ajustes más
finos, todos sobre el mismo flujo:

**1. Estado aún más corto, y por RONDA.** "Con respuesta Obs." pasó a ser DOS estados:
"Resp. Obs.1" (1ª ronda) y "Resp. Obs.2" (2ª ronda) — el revisor elige cuál corresponde al
subir el proyecto de estado, igual que antes. `ESTADOS_PROYECTO` ahora las lista a ambas;
`ESTADOS_LEGACY` (`main.py`) mapea las DOS grafías anteriores ("Con respuesta Observaciones" Y
"Con respuesta Obs.") a "Resp. Obs.1" por defecto, ya que no hay forma de saber a qué ronda
corresponde un proyecto ya guardado con el nombre viejo. Mismos filtros `estado_label`/
`estado_badge` de la ronda anterior, sin cambios ahí.

**2. "Nota del revisor" → "Contra Observación", y debe llegar a la ficha.** Cuando la respuesta
NO se da por resuelta (reiterada), lo que el revisor escribe ahí es en la práctica una nueva
observación — más acotada, apuntando a lo específico que sigue faltando — no una nota
secundaria. Se renombró la label en `respuestas.html` y se le dio tratamiento visual de
observación (no de nota muda): clase `.contra-obs` nueva, borde izquierdo naranja (`#c05621`,
mismo tono que "esperando"/"observado" en el resto de la app) + fondo tenue, en vez del texto
gris chico que tenía antes. En `ficha.html` se agrega, bajo el "R:" de cada ronda, un bloque
"Contra Observación:" (clase `.obs-contra`, mismo criterio de color) — SOLO cuando esa ronda fue
`reiterada` y tiene comentario. Con esto la ficha queda con trazabilidad completa por ronda:
Observación → R (ronda 1) → Contra Observación (si reiteró) → R (ronda 2).

**3. La Contra Observación debe alimentar a la IA en la ronda siguiente.** En
`evaluar_respuesta_ia` (`main.py`), antes de llamar a `evaluar_respuesta_subsanacion`, si la
última ronda registrada fue `reiterada` y tiene `comentario`, se concatena al
`observacion_texto` original (no se manda como parámetro aparte) — el pedido explícito del
usuario fue que tuviera "la misma categoría que una observación, no solo una nota", así que se
suma al mismo texto que la IA ya trata como LA observación a resolver, en vez de vivir en un
campo secundario que la IA podría ponderar menos.

**4. Reordenar el formulario de respuesta.** Orden nuevo: Respuesta del consultor → Contra
Observación → Documento de respaldo/respuesta → una sola fila con [Evaluar respuesta con IA]
[Marcar como resuelta] [Reiterar] → resultado de la IA debajo. Antes el adjunto iba primero y
la nota del revisor quedaba después de evaluar con IA y separada de los botones de decisión.
Se eliminó el texto explicativo bajo el botón IA ("La IA la cruza con los antecedentes..." —
ya se entiende por el nombre del botón, redundante) — ahorra una línea completa por observación,
en línea con "minimizar la longitud vertical".

**5. `Deshacer última ronda` perdía los adjuntos.** `registrar_respuesta_subsanacion` mueve los
archivos de `adjuntos_pendientes` a `ronda["adjuntos"]` al guardar la ronda. Al deshacer
(`deshacer_respuesta_subsanacion`), se hacía `pop()` de la ronda entera sin recuperar esos
adjuntos — el archivo seguía existiendo como documento del proyecto (nunca se borra), pero
dejaba de aparecer en cualquier lista de Respuestas. Fix: el `pop()` ahora captura la ronda,
y sus `adjuntos` (si tiene) vuelven a `adjuntos_pendientes` (antepuestos, por si ya había algo
pendiente sin usar).

**6. Badges redundantes en cada ronda.** El badge superior de la tarjeta ya dice "Resuelta" /
"No resuelta (2 rondas)" / "Esperando respuesta (ronda N)". Cada `ronda-box` individual
ADEMÁS mostraba "La resuelve" (verde) o "Reiterada" (rojo) junto al título "Ronda N —
respuesta del consultor" — puramente redundante con el badge de arriba. Se eliminaron ambos,
el título de la ronda queda solo con el número.

Los 3 archivos tocados: `main.py` (estados por ronda + Contra Observación a la IA + fix
deshacer), `templates/respuestas.html` (reorden de formulario, badges, estilo Contra
Observación), `templates/ficha.html` (Contra Observación bajo la respuesta reiterada).

---

## Sesión sep-2026 — Sección Respuestas: 5 correcciones tras las primeras respuestas reales

Llegaron las primeras respuestas del consultor a observaciones en producción y el usuario
reportó 5 problemas de uso real:

**1. Estado "Con respuesta Observaciones" muy largo — acorralaba el resto de la fila/encabezado.**
Se acortó a "Con respuesta Obs." en `ESTADOS_PROYECTO`/`ESTADOS_PROYECTO_BADGE`/
`ESTADOS_PROYECTO_COLOR_SOLIDO` (`main.py`). Para no romper proyectos ya guardados con el valor
largo, se agregó `ESTADOS_LEGACY = {"Con respuesta Observaciones": "Con respuesta Obs."}` y dos
filtros Jinja: `estado_label` (mapea legacy→nuevo para mostrar) y `estado_badge` (ídem antes de
buscar la clase CSS). Aplicado en `dashboard.html`, `ficha.html`, y en `proyecto.html` (botón de
estado + comparaciones de resaltado en el menú desplegable — ambas pasaban por `==` directo
contra `proyecto.estado`, se cambiaron a `(proyecto.estado | estado_label) ==`). El valor que se
GUARDA al hacer clic en cualquier opción del menú siempre es el nuevo (`est[0]` ya viene de la
lista corta) — autocorrectivo la primera vez que el revisor cambia el estado de un proyecto
legacy.

**2. Observaciones no se renumeraban — mantenían el número original del ítem.** `respuestas.html`
usaba `obs.numero` (numeración interna POR ÍTEM, asignada al crear la observación — ver
`main.py` línea ~1482, `max(numero de las obs del mismo item) + 1`) en vez de una posición
secuencial de las que realmente se muestran (solo las aprobadas). Si de 4 observaciones de un
ítem solo la 2 y la 4 se aprobaron, se veían como "Obs. 2" y "Obs. 4" en vez de "Obs. 1" y
"Obs. 2". Cambiado a `{{ loop.index }}` (dentro de `{% for par in grupo.obs %}`) — mismo patrón
que ya usaba `ficha.html` (`{{ loop.index }})` dentro de su propio `{% for obs in grupo.obs %}`),
así ambas páginas quedan consistentes entre sí.

**3. Archivo recién subido no quedaba como link — había que ir a Documentos a buscarlo.** Ya
existía la ruta `/proyecto/{id}/documento/{doc_id}/ver` (sirve el archivo, PDF inline/resto
descarga) usada en `proyecto.html` con `target="_blank"`. Se aplicó el mismo patrón en
`respuestas.html` en los 3 lugares donde aparece un adjunto:
- Lista inicial de `adjuntos_pendientes` (Jinja, server-side).
- El `<li>` que agrega el JS de `adjuntar()` tras la subida AJAX (antes `li.textContent`, ahora
  arma un `<a href=".../documento/" + data.doc.id + "/ver" target="_blank">`).
- La lista "Documentos adjuntados" de cada ronda ya registrada (`r.adjuntos`, mismo shape
  `{id, nombre, tipo_label}` que ya se guardaba — no hizo falta cambiar el backend).

**4. Respuestas del consultor no se veían en la ficha de revisión técnica.** `ficha.html`
mostraba el texto de la observación pero no la respuesta. Se agregó, debajo de cada
`obs-texto`/`obs-ref`, un bloque por cada ronda ya registrada:
`{% set rondas = (obs.subsanacion or {}).get("rondas", []) %}` + `{% for r in rondas %}` con
`<span class="obs-resp-r">R{% if rondas|length > 1 %} (ronda {{ r.ronda }}){% endif %}:</span>
{{ r.respuesta }}`. Con 1 sola ronda queda simple "R: texto"; con 2 rondas (reiterada) muestra
"R (ronda 1):" y "R (ronda 2):" para no confundir cuál respuesta es cuál. CSS nuevo `.obs-resp`
(borde punteado arriba, separación visual del texto de la observación) y `.obs-resp-r` (verde,
igual que el resto de indicadores "resuelto" de la app). No requirió cambios en `main.py` — la
ficha ya recibe `obs` completo desde `proyecto.get("observaciones", [])`, que incluye
`subsanacion.rondas` con `respuesta` — mismo dato que ya usa `respuestas.html`.

**5. La evaluación de la IA se borraba al cambiar de pestaña del proyecto y volver.** El estado
de la evaluación (`ia-result-{obsId}` box + los 2 `<input type="hidden">` con la recomendación/
fundamento) vivía SOLO en el DOM — nunca se guardaba hasta que el revisor de hecho enviaba el
formulario ("Marcar como resuelta"/"Reiterar"). Como `.proj-nav` son links reales (navegación
completa, no SPA), ir a Documentos a mirar un archivo y volver a Respuestas recargaba la página
entera y perdía la evaluación recién pedida — obligando a re-evaluar. Se agregó persistencia en
`sessionStorage` (por pestaña del navegador, se limpia sola al cerrarla — no necesita backend ni
limpieza manual):
- `guardarIA(obsId, resp, rec, fundamento)`: guarda `{respuesta, rec, fundamento}` bajo la key
  `iaEval_{proyecto.id}_{obsId}`, llamado al final de `evaluarIA()` cuando la respuesta del
  servidor viene OK.
- `restaurarIA(obsId)`: al cargar la página (`DOMContentLoaded`, recorre todos los `obs.id` del
  proyecto), si hay algo guardado Y el texto del `<textarea>` sigue siendo EXACTAMENTE igual al
  que se evaluó, repinta el resultado con `mostrarResultadoIA()` (función nueva, extraída del
  bloque que antes armaba el HTML inline en `evaluarIA()`, ahora compartida por las dos rutas de
  entrada). Si el texto ya no coincide (el revisor lo editó, o es una ronda nueva con textarea
  vacío), se descarta silenciosamente (`borrarIAGuardada`) — nunca muestra una evaluación que ya
  no corresponde a lo escrito.
- `limpiarIA(obsId)` (ya existía, se dispara al editar el textarea o al subir un adjunto nuevo)
  ahora también llama a `borrarIAGuardada(obsId)` — mismo criterio de invalidación en ambos
  sentidos.

Los 3 archivos tocados: `main.py` (estado + filtros), `templates/respuestas.html` (ítems 2, 3,
5), `templates/ficha.html` (ítem 4) + `templates/dashboard.html`/`templates/proyecto.html`
(ítem 1, consumo de los filtros nuevos).

---

## Sesión sep-2026 — Sistema de doble bombeo (fuente→acumulador + acumulador→red)

**Problema:** proyectos con mini-embalse intermedio declaran dos equipos de bombeo. El Chequeo
sumaba todos los tramos en un solo CDT (incorrecto) y la IA observaba "2 equipos sin
justificación" (falso positivo).

**Solución implementada:**

`calculos_riego.py`:
- `_PALABRAS_LLENADO`: set con palabras clave ("acumulador", "embalse", "tranque", "estanque",
  "cisterna", "llenado", "reservorio").
- `es_tramo_llenado(nombre)`: detecta el tramo fuente→acumulador por su nombre — función de
  solo UI (controla visibilidad del checkbox). NO controla la exclusión del CDT directamente.
- `tramos_en_ruta_critica()`: usa `bool(t.get("es_llenado"))` — campo explícito guardado por
  el revisor — para excluir tramos. Nunca auto-detecta por nombre.

`main.py`:
- `_tramos_con_calculo()`: marca `t["es_llenado"] = bool(t.get("es_llenado"))` (estado
  guardado del checkbox) y `t["es_llenado_detectado"] = es_tramo_llenado(nombre)` (hint para
  mostrar el checkbox en la UI).
- `calculos_guardar_hidraulico()`: guarda `"es_llenado": form.get(..._llenado_chk) == "on"`.

`templates/calculos.html`:
- `PALABRAS_LLENADO` + `esTramolLenado()` en JS (espejo de Python) — solo para visibilidad.
- Jinja: `<label id=".._llenado_label" style="display:{{ 'block' if t.es_llenado_detectado else 'none' }}>
  <input type="checkbox" name=".._llenado_chk"> Bomba independiente (excluir del CDT)</label>`
  dentro del `<td>` del nombre — siempre en el DOM, hidden si no detectado.
- `recalcHidraulicoSistema()`: a) actualiza `display` del label según `esTramolLenado()`, b)
  lee `chkEl.checked` para `esLlenado` (no la detección por nombre), c) excluye del CDT solo
  cuando checked. Nota "tramo de llenado" en result cell aparece solo cuando checked.
- `<div id="{{ sp }}nota-llenado">`: nota debajo del CDT solo cuando hay tramo(s) con checkbox
  marcado, controlada por JS.

**Comportamiento correcto:** un consultor con una sola bomba que llena el acumulador y luego
riega NO tiene checkbox marcado → todos sus tramos se suman al CDT (correcto). Solo si el
revisor marca "Bomba independiente" en el tramo detectado, ese tramo se excluye del CDT. El
checkbox nunca aparece en tramos sin palabras clave de llenado (sin ruido).

`templates/informe_calculo.html` + `informe_calculo_completo.html`: nota en la columna de
nombre cuando `t.es_llenado` (estado guardado, no detectado). Sin cambios.

`analyzer.py` → checklist `diseno_hidraulico`: párrafo "SISTEMA DE DOBLE BOMBEO" — instruye
que dos bombas con acumulador intermedio es válido y NO observable; solo es observable si se
declaran sin acumulador o sin explicar el rol de cada una. Sin cambios.

---

## Sesión sep-2026 — Diseñador de Riego actualizado a v129

El usuario subió `disenador_riego_v129.html`. Se reemplazó `static/disenador_riego_v126.html`
por `static/disenador_riego_v129.html` y se actualizó el enlace en `templates/_apps_menu.html`,
el comentario en `calculos_riego.py` y el docstring en `exportar_disenador.py`. El v126 se borró.

**Pendiente en v129 (prompt de handoff entregado sep-2026):**
1. Turno generalizado "cada X días": el campo `pfx-turno-hrs` existe y usa `÷168` (hr/semana
   fijo). Cambiar a dos campos: "Horas disponibles" + "Cada cuántos días" (placeholder "7"),
   fórmula `÷(N×24)`. Actualizar también el texto de salida de `calcAcum`.
2. Bug `reponeOk` multi-día: `evalAcum` usa `tRepone <= (24-T)` donde T puede ser > 24h para
   Aspersión/Carrete multi-día → siempre falla. Corregir a `tRepone <= (diasCiclo×24 - T)`,
   pasando `diasNec` desde el bloque de Aspersión. Para Gotero/Micro (ciclo diario),
   `diasCiclo=1` → sin cambio de comportamiento.

---

## Sesión ago-2026 — Costo de API ausente en las Memorias de Cálculo (sin confirmar aún)

El usuario hizo "Comparar con la metodología del consultor" en la Memoria de Cálculo Completa
(`informe_calculo_completo.html`) y notó que el contador de gasto de API no reflejó esa acción.

Investigado el flujo completo antes de tocar nada: `extraer_metodologia_completa_route` (main.py)
sí abre el acumulador (`analyzer.iniciar_costo()`), corre `extraer_metodologia_consultor` +
`extraer_metodologia_fv` en paralelo con `asyncio.gather` (ambas funciones SÍ llaman `_log_uso`
tras su respuesta de la API), y sí cierra con `_registrar_costo(proyecto, "chequeo", acc_costo)` +
`db.save_proyecto(proyecto)` — el mecanismo de acumulador (`contextvars.ContextVar`, ver
`analyzer._costo_acumulado`) está diseñado justamente para sobrevivir `asyncio.gather`/
`to_thread` (cada Task hijo copia el contexto pero comparte el mismo dict). Todo el pipeline de
REGISTRO estaba correcto.

La causa real: `informe_calculo.html` e `informe_calculo_completo.html` son páginas standalone
(no usan `{% extends "base.html" %}`, tienen su propio `<html><head>` completo, pensadas para
imprimir/exportar a PDF) — nunca incluyeron `_costo_api.html` (el widget vive solo en
`proyecto.html`/`calculos.html`/`respuestas.html`, las páginas con `.proj-nav`) NI recibían
`costo_api` en el contexto de sus rutas GET (`informe_calculo_completo`, `informe_calculo` en
main.py). El costo se registraba bien en `proyecto["costo_api"]`, simplemente no había forma de
verlo en esa página.

**Fix:** agregado `"costo_api": _costo_para_vista(proyecto)` al contexto de ambas rutas, y una
línea de texto simple (no el widget `<details>` completo de `_costo_api.html`, que depende de CSS
de `base.html` que estas páginas no cargan) en la barra `.no-print` de ambos templates: "Costo API
del proyecto: US$ X,XX". Usa el filtro Jinja `usd` (registrado globalmente en
`templates.env.filters`, disponible aunque la plantilla no extienda `base.html`).

Sin confirmar todavía que el usuario lo vea correctamente al recargar.

## Sesión ago-2026 — App Desarenador + Embalses v9 + 2 fixes puntuales (todo probado, OK)

**App "Diseño de Desarenador" agregada al menú Apps.** El usuario subió `Desarenador_V5.html`
(mismo patrón standalone que las otras apps hermanas — motor hidráulico Newton-Allen-Stokes para
velocidad de sedimentación, geometría, armadura por familia de suelo/zona sísmica, cubicación y
presupuesto con precios DT-18). Guardado como `static/desarenador_diseno_v5.html`, agregado como
5ta entrada en `_apps_menu.html` — una sola línea, gracias al menú centralizado de la sesión
anterior.

**"Diseño de Pequeños Embalses" actualizado a v9.** El usuario subió una nueva versión que suma
el chequeo de capacidad de embalsamiento vs. operación del sistema de riego (tiempos de riego,
llenado y ciclos) — reemplaza v7 (no se guardan versiones anteriores, mismo criterio que el resto
de las apps hermanas: `git rm` la vieja, se agrega la nueva, se actualiza el link en
`_apps_menu.html` y la referencia en `CLAUDE.md`).

**Fix 1 — "Nombre del proyecto" del Resumen no llegaba al listado.** El usuario preguntó si se
podía hacer editable el nombre que aparece en el listado del dashboard, asumiendo que el campo
"Nombre del proyecto" que ya edita en la ficha Resumen (`RESUMEN_SECCIONES` en `analyzer.py`, key
`nombre_proyecto`) era ese mismo dato. Investigado: es un campo DISTINTO — guarda en
`proyecto["resumen"]["nombre_proyecto"]`, mientras que el listado del dashboard y el `<h1>` de la
página leen `proyecto["nombre"]` (fijado una sola vez al crear el proyecto). El campo de Resumen
se autocompletaba desde `proyecto["nombre"]` al mostrarse (`"auto": "nombre"`), pero guardar NO
escribía de vuelta — quedaban desconectados en un solo sentido. Corregido en
`guardar_resumen()` (`main.py`): si `resumen["nombre_proyecto"]` no queda vacío al guardar,
también actualiza `proyecto["nombre"]`. No se sobrescribe con vacío (evita borrar el nombre del
listado si el revisor limpia el campo sin querer).

**Fix 2 — Tab no avanzaba entre campos del Desglose de Humedad Aprovechable por capas de
suelo.** Causa raíz en 2 capas: (1) cada cambio en un campo de capa reconstruye TODA la lista con
`cont.innerHTML = ...` (`renderCapas()` en `calculos.html`) — eso destruye el `<input>` al que el
navegador está por mover el foco justo cuando se aprieta Tab (dispara `change` antes de completar
el salto nativo), y el foco queda sin destino. (2) Al arreglar eso interceptando el Tab a mano
(computar el siguiente campo con un orden fijo `['desde','hasta','tex','cc','pmp','da']`,
aplicar el cambio, reconstruir y enfocar el siguiente), quedaba un segundo bug más sutil: quitar
del DOM el input original (dentro del rebuild) le dispara `blur` y, si el VALOR cambió respecto
al inicial, también `change` — ese `onchange` inline tardío volvía a llamar `actualizarCapa` con
el mismo valor y reconstruía la lista una SEGUNDA vez, destruyendo el campo que recién se había
enfocado. Con el campo vacío ese segundo `change` no se disparaba (el valor no cambiaba de
"" a ""), por eso el primer intento de fix "funcionaba sin datos pero no con datos tipeados" — el
síntoma que reportó el usuario en vivo, clave para encontrar la causa real. Solución final: anular
`t.onchange = null` ANTES de tocar el DOM, así el evento tardío no hace nada. Los bordes de la
lista (última fila+columna al tabular hacia adelante, primera fila+columna con Shift+Tab) dejan
pasar el Tab nativo sin problema, porque ese destino vive fuera del contenedor que se reconstruye.

## Sesión ago-2026 — App "Diseño de Pequeños Embalses" + menú "Apps" (probado, OK)

El usuario subió `DisenoPequenosEmbalsesv7.html` (app hermana standalone, mismo patrón que
Diseñador de Riego/Scall/Fotovoltaico) y pidió un botón en el Chequeo para abrirla. Se guardó
como `static/embalses_diseno_v7.html`.

Sobre dónde poner el botón, el usuario preguntó por una idea mejor: una franja/desplegable único
para las apps complementarias, visible desde Chequeo, Respuestas y el Revisor por Ítems, sin
agregar espacio vertical. Se le dio la opinión (recomendación + trade-off, sin implementar hasta
confirmar) y el usuario aprobó explícitamente el diseño: un botón "Apps ▾" al final de la misma
franja de pestañas (Resumen/Documentos/Ítems/Chequeo/Respuestas), que despliega Diseñador Riego,
Scall, Fotovoltaico y Mini Embalses — eliminando los botones sueltos que abrían cada app hoy.

**Implementado:**
- `templates/_apps_menu.html` — partial nuevo, `<details>/<summary>` con las 4 apps, SIN
  JavaScript propio (mismo patrón que `.costo-api`, el contador de costo de API — ya probado en
  la app). Único punto de mantención: agregar/quitar una app es editar solo este archivo.
- CSS `.apps-menu*` en `base.html` (junto a `.costo-api*`, mismo criterio de reutilizar el patrón
  visual ya validado).
- Incluido al final de `<nav class="proj-nav">` en las 3 plantillas que la tienen duplicada
  (`proyecto.html` — cubre Resumen/Documentos/Ítems con un solo template y el parámetro `pagina`,
  `calculos.html`, `respuestas.html`) — no hay un partial compartido para `.proj-nav` en sí, así
  que quedó triplicada la inclusión, pero el contenido del menú (la lista de apps) vive en un
  solo lugar.
- `margin-left:auto` en `.apps-menu` empuja el botón al extremo derecho de la franja sin tocar el
  `gap` entre pestañas — no se "juntan" los ítems existentes, pedido explícito del usuario.
- Eliminados los botones sueltos "Abrir Diseñador de Riego", "Cálculo Scall", "Diseño de Pequeños
  Embalses" y "Revisor Fotovoltaico" de `calculos.html` (quedan ahí solo los que EXPORTAN datos
  hacia esas apps — "Exportar para el Diseñador (.json)", "Exportar al Revisor FV (.json)" —, que
  no son parte del menú de apps). Limpiado el JS/CSS muerto de `.campo-scall` (toggle de
  visibilidad por sistema de riego que ya no aplica, al no vivir más el botón dentro de la grilla
  `.agro-grid`).

**Iteración de layout previa (mismo hilo):** antes de llegar al menú, se probaron 2 pasos
intermedios que el usuario fue corrigiendo en vivo — (1) sacar el botón "Cálculo Scall" de la
fila donde compartía ancho con el nuevo campo "Tipo de fuente" (que quedaba cortado, "Aguas
Super...") no alcanzó, porque mover el botón no cambia cuántas columnas reparte la grilla
`auto-fill` entre los campos restantes; (2) el fix real fue `grid-column:span 2` en el campo
Tipo de fuente. Confirmado por el usuario ("Todo bien ahora en la apariencia") antes de pasar al
tema de Embalses/menú Apps.

## Sesión ago-2026 — Criterios de revisión por método de riego (detalle, comprimido en CLAUDE.md)

El checklist de `diseno_hidraulico` (`ITEMS_SEP` en `analyzer.py`) ganó un bloque
"CRITERIOS DE VERIFICACIÓN POR MÉTODO DE RIEGO" con lo que la app NO recalcula
automáticamente pero el revisor SÍ debe exigir en la memoria: datos mínimos por sistema (Goteo/
Micro: espaciamiento+caudal de emisores, diámetro/espesor de línea; Aspersión móvil/semimóvil:
tiempo de riego diario considerando mano de obra para cambios de postura; Aspersión/
gravitacional con aducción californiana: frecuencia de riego fundamentada en CC/PMP/Da/Prof.
efectiva/Textura); el error metodológico de usar la cadena AD→Dn→Fr en Goteo/Microaspersión (son
de alta frecuencia, Db sale directo de ETc/Ef); truncamiento de capas de suelo a la profundidad
radicular; caudal de operación vs. caudal de la fuente; pérdidas singulares del orden de 20% de
las de fricción; variación de presión dentro de un sector ≤20% (Goteo/Micro) o ≤±10% (Aspersión,
uniformidad de riego); y en el Carrete, turbina/fuelle de accionamiento y regulador de presión
obligatorio si Hmáx/Hmín>1,20. `diseno_fotovoltaico` sumó el tope de dimensionamiento on-grid
≤100% de la potencia contratada/consumo, salvo justificación técnica explícita.

## Sesión ago-2026 — Normativa ITT-03 + 4 bugs reportados en vivo (Aspersión)

El usuario subió `prompt_fix_revisor_cnr.md` (4 bugs que la Diseñador-Riego-Claude encontró
comparando el Chequeo de Revisor contra el flujo del Diseñador con un proyecto real). Se
verificó cada uno contra el código corriendo (no solo leyéndolo), se preguntó al usuario sobre
el modelo de acumulador, y se verificaron todas las conclusiones contra los documentos CNR
REALES en Google Drive (no solo el `normativa/` distilado del repo) — surgieron correcciones
importantes. El usuario aprobó todo con "Si implementa esa mejora y las que hablamos antes" y
pegó 3 observaciones reales generadas por la app en un proyecto de Aspersión, como insumo de
validación.

**Hallazgo clave en Drive:** el `normativa/ITT-03_Diseno_Obras.txt` distilado le faltaba
COMPLETO el numeral "1. Diseño agronómico" del ITT-03 real (el archivo solo tenía el numeral
2, "Cálculos hidráulicos", bajo el título "1. DISEÑO HIDRÁULICO" — un desplazamiento de
numeración, no una alucinación de la cita "ITT-03 §1" que se había sospechado). Se agregó una
sección "1. DISEÑO AGRONÓMICO" nueva con el texto verbatim verificado: *"La superficie física
del proyecto no podrá ser mayor a la superficie posible de ser regada con el agua disponible
con 85% de seguridad según el diseño agronómico EN 24 HORAS. [...] se deberá considerar un
acumulador [...] Solo en el caso de aguas superficiales, no se exigirá el acumulador siempre
que la diferencia [...] sea inferior a un 20%."* — y se renumeraron las secciones existentes.

**Modelo de acumulador "por ventana de tiempo" — descartado tras verificar ITT-01.** El usuario
explicó conceptualmente un modelo de continuidad (ΔQ=máx(0,Q_operación−Q_fuente), V_aporte,
V_recarga dependiente del tipo de derecho: permanente recarga siempre, eventual/turnos solo
cuando hay agua) — se le propuso implementarlo, pero al leer el ITT-01 real la regla oficial
resultó mucho más simple: un factor ×0,5 fijo sobre el caudal disponible para derechos
eventuales, aplicado en la demostración del Q85% (una etapa anterior y separada de este
acumulador). Se le informó la corrección al usuario en vez de mantener en silencio la propuesta
ya invalidada, y se implementó SOLO la regla documentada (la excepción del 20%), no el modelo
de ventana de tiempo.

**Implementado** (`calculos_riego.verificacion_diseno_riego`, docstring extendido con el
detalle de cada punto):
1. **Excepción 20%/aguas superficiales** — nuevo parámetro `es_fuente_superficial`, nuevas
   claves `acumulador_requerido`/`diferencia_caudal_operacion_pct`. Nuevo dato declarado
   `tipo_fuente_agua` ("superficial"/"subterranea") en extracción (`analyzer.py`), formulario
   (`calculos.html`), guardado (`main.py`) y ambas Memorias — NO se exporta al Diseñador (no
   tiene campo equivalente real, ver docstring de `exportar_disenador.py`).
2. **Bug ciclo-vs-día (recién encontrado, no estaba en el prompt original):** "Balance diario de
   volumen" comparaba `Q_requerido×Tiempo_riego` (que en Aspersión/Carrete es el volumen de UN
   CICLO completo, Fr días) contra 1 día de fuente — comparación inválida que el propio texto
   "L/día" ocultaba (confirmado con la Observación 3 del usuario: "requiere 431.144 L/día"
   resultó ser el volumen del ciclo completo de 8 días, no de un día). Ahora usa
   `Db_diario × Superficie × 10.000` (misma base de 24h que la superficie segura) — el volumen
   de ciclo se conserva, correctamente, solo como base de `volumen_minimo_estanque_l` (nueva
   clave `v_ciclo_l` expuesta para que la Memoria muestre la fórmula real).
3. **Bug 3 — posturas todo en un día:** `tiempo_total_dia_hr` asumía que todas las posturas de
   Aspersión/Carrete cabían en un solo día. Ahora usa `posturas_dia`/`dias_necesarios` (ya
   calculados por `postura_aspersion()`/`diseno_carrete()`) cuando están disponibles; nueva
   validación `dias_necesarios ≤ Fr` (`ciclo_riego_ok`). Sin ese dato (u horas disponibles no
   declaradas), cae al comportamiento anterior — validado con la Observación 3: con solo 15 hr
   disponibles y una postura de 20,89 hr, ni siquiera cabe UNA postura al día (posturas_dia=0),
   así que el fallback "83,56 hr, no cabe" sigue siendo la alarma correcta, no un bug.
4. **Bug 4 — precipitación declarada vs. calculada:** "Precipitación del sistema" era un dato
   tipeado a mano que alimentaba Tiempo de riego/Diseño Base, aunque la app YA calcula el
   equivalente físico (VA en Aspersión, PP en Carrete) desde el marco de emisores/cañón. Ahora
   la "Precipitación EFECTIVA" (calculada cuando existe, declarada si no) alimenta la cadena —
   mismo criterio que Dn/Fr/Db, donde la cadena de la app manda y lo declarado solo se compara.
5. **Bug 1 — Db diario sin fila propia:** `db_diario_mm` (ETc/Ef, sin Fr) se calculaba pero
   nunca se mostraba — un consultor que declara Db = ETc/Ef (confundiendo la demanda DIARIA con
   la lámina bruta del CICLO) nunca quedaba en evidencia. Nueva fila "Db diario" en las 3 capas
   (Chequeo, ambas Memorias); detección automática: si lo declarado coincide con Db diario pero
   no con Db del ciclo, se señala la confusión explícitamente citando ambos valores — validado
   exacto contra la Observación 1 del usuario (declaró Db=6,27mm, que es ETc/Ef=4,7/0,75=6,267,
   NO el Db del ciclo real de 50,13mm).
6. **Bug 2 — extracción de `caudal_aspersor_m3h`:** sin guía de conversión de unidades (a
   diferencia de `caudal_diseno_ls`, que sí la tenía) — instrucción nueva con conversión
   explícita (l/hr→÷1.000, l/s→×3,6, l/min→×0,06) y rango de sanity-check (0,3-2 m³/hr típico,
   nunca varios l/s). La validación cruzada `caudal_postura vs. caudal declarado/disponible` YA
   existía en el código (`analyzer.py`, narrativa de Aspersión) — no hubo que construirla.
7. **Salvaguarda anti-alucinación:** nueva sección en `SYSTEM_PROMPT` (`analyzer.py`) — nunca
   citar artículo/sección de norma salvo verificado en la normativa entregada.

Todo verificado con `py_compile`, parseo Jinja2 de las 3 plantillas tocadas, `node --check` del
bloque JS de `calculos.html`, e importación completa de `main.py`. Se corrieron pruebas
numéricas directas de `verificacion_diseno_riego()` contra los números de las 3 observaciones
reales y contra casos sintéticos del camino multi-día y la excepción del 20% — todos calzan.
Sin probar todavía en la app real (pendiente que el usuario lo haga y reporte).

**Evaluación de las 3 observaciones reales pegadas por el usuario (post-fix, antes de re-probar
en la app):**
1. **Confusión Dn/Db (demanda diaria vs. lámina del ciclo) — correcta.** La cadena AD→Dn→Fr→Db
   ya estaba bien calculada antes de esta sesión; el fix de hoy (fila "Db diario" propia) la hace
   más robusta/sistemática, no corrige un error de cálculo previo. Debería seguir saliendo.
2. **Caudal de postura vs. caudal de fuente/motobomba — criterio válido, cifras sospechosas.**
   El caudal de aspersor citado (0,00924 l/s ≈ 0,033 m³/hr) es 10-60× menor que un aspersor real
   típico (0,3-2 m³/hr) — coincide con el patrón exacto del Bug 2 (extracción sin conversión de
   unidades) recién corregido. Además la aritmética de la observación no cuadra (10×0,00924=
   0,0924, no 0,026 que cita el texto). Recomendado: re-extraer datos agronómicos de este
   proyecto y comparar el caudal de aspersor que sale ahora.
3. **Balance diario deficitario — conclusión central INCORRECTA, causada por el bug ciclo-vs-día
   ya corregido.** El "431.144 L/día" citado es en realidad el volumen de TODO el ciclo (Fr=8
   días), no de un día — comparado (mal) contra 1 día de fuente. El balance real en 24h: 53.896
   L/día requeridos vs. 319.680 L/día que aporta la fuente — sobra caudal, no hay déficit de
   derecho de agua. Esa frase no debería volver a aparecer así. Lo que SÍ sigue siendo válido y
   distinto: el tiempo total de las 4 posturas (83,56 hr) excede las 15 hr/día disponibles — un
   problema real de capacidad operativa, no de derecho de agua; con el fix de reparto multi-día
   la app ahora debería poder decir además cuántos días toma el ciclo completo.

El usuario va a re-correr la revisión de diseño agronómico e hidráulico de este mismo proyecto
para comparar las observaciones "post-fix" contra esta evaluación.

## Sesión ago-2026 — Catálogo de tuberías: agregado PVC/PE 75mm

El usuario pidió agregar 3 tuberías al catálogo del Chequeo Hidráulico (`TUBOS_CATALOGO` en
`calculos_riego.py`, único punto de verdad — se renderiza server-side en el `<select>` de
`calculos.html` vía `main.py`, sin duplicado en JS ni en las Memorias): PVC C6 75mm, PVC C10
75mm, PE 75mm. El catálogo ya tenía 63mm y 90mm para ambos materiales pero saltaba 75mm.

**Intento de conseguir la ficha técnica real — bloqueado por red.** Mismo criterio que las
entradas 32/40/50mm de una sesión anterior (comentario "No inventado: dato de fabricante real"):
se intentó bajar la Ficha Técnica de Tigre Chile (la misma fuente ya citada en el código) y
varias alternativas (globalriego.cl, tigre.cl, studocu, centralriego.cl, icofesa.com, agru.cl,
scribd). El entorno de esta sesión bloqueó el acceso a TODOS esos dominios
(`EGRESS_BLOCKED` — parece una lista blanca muy acotada, no una lista negra); el único que no
fue bloqueado por el proxy (un bucket S3 de Tigre) devolvió 403 del propio servidor. No se pudo
confirmar el dato contra una ficha técnica citable esta sesión.

**PVC 75mm — resuelto igual, sin necesitar la ficha, por consistencia interna del catálogo ya
verificado.** Se recalculó el SDR (Standard Dimension Ratio = dext/e) de las filas 63mm y 90mm ya
presentes: Clase 6 da SDR33,16 y SDR33,33 — calza con la serie estándar real SDR33; Clase 10 da
SDR21,0 exacto y SDR20,93 — calza con SDR21 exacto. Ambas clases están dentro de la MISMA serie
en los dos diámetros ya verificados, así que aplicar la misma fórmula a 75mm no es adivinar un
número — es extender la serie que el propio catálogo ya demuestra seguir: PN6 e=75/33=2,3mm
(Ø int. 70,4mm), PN10 e=75/21=3,6mm (Ø int. 67,8mm). Agregadas como "PVC 75mm PN6"/"PVC 75mm
PN10", mismo formato de nombre que las filas vecinas (el "C6"/"C10" que usó el usuario es la
misma Clase/PN chilena, ya así nombrada en todo el catálogo).

**PE 75mm — NO se pudo resolver igual, y se le preguntó al usuario en vez de adivinar.** A
diferencia del PVC, las filas PE del catálogo NO siguen una serie SDR consistente: "PE 63mm
SDR13.6" calcula en realidad SDR≈21 con sus propios números (dext=63, dint=57 → e=3,0mm →
SDR=21, no 13,6), y "PE 63mm SDR7.4" calcula SDR≈11,9 — ambas etiquetas no calzan con su propia
fórmula, señal de que son productos reales sueltos de fichas distintas, no una serie derivable.
Se encontró por búsqueda web un valor de mercado para 75mm PN10 HDPE (e=5,6mm, Ø int. 63,8mm)
que matemáticamente SÍ calza con SDR13.6 exacto, pero solo desde una página de producto sin
respaldo de ficha técnica — mismo estándar de "no inventar" que ya rige este catálogo. Se le
preguntó al usuario con `AskUserQuestion` (3 alternativas: usar ese valor encontrado / que él
diera el dato real / dejar PE 75mm pendiente). Contestó con datos propios para AMBAS clases —
"PN10 (SDR17): el espesor es de aproximadamente 4,5mm. PN16 (SDR11): el espesor es de
aproximadamente 6,8mm" — que además calzan con la fórmula e=D/SDR (75/17=4,41; 75/11=6,82).
Como el catálogo ya trae 2 clases de PE en 63mm (SDR13.6/PN10 y SDR7.4/PN16), se agregaron
también las 2 clases acá, mismo criterio: "PE 75mm SDR17 PN10 (Ø66)" (Ø int. 75−2×4,5=66mm) y
"PE 75mm SDR11 PN16 (Ø61.4)" (Ø int. 75−2×6,8=61,4mm).

Catálogo queda con 29 tuberías (antes 25). Verificado que compila, que el Jinja del `<select>`
parsea, y que no hay ningún otro punto en la app (Memorias, export al Diseñador) que duplique
esta tabla y necesite el mismo dato aparte.

## Sesión ago-2026 — v121 confirmado OK; 2 filas mudas corregidas; color "Falta"; anchos tabla; v123+c-alfa

El usuario probó v121 en la app: "funciona bien, con resultados esperados" — primera confirmación
positiva de todo lo hecho la sesión anterior (Fr redondeado, Carrete aditivo, Dn separado, ángulo
de sector). Reportó 2 huecos puntuales que sobrevivieron a esa sesión, más 2 pedidos de estética,
y subió `disenadorRiegoV123.html` (ya con el campo de ángulo de sector que faltaba).

**1. Dos filas mudas — mismo bug de origen que el viento ausente, en un punto que no se cubrió.**
"N° de posturas" y "Caudal de diseño (operación de la red) vs. declarado" no mostraban resultado
NI aviso de dato faltante — un guión "—" indistinguible de "no hay problema". Investigado: ambas
dependen de `nPosturasReal`, que la sesión anterior dejó sin setear (ni con valor ni con "Falta:")
cuando el Carrete no podía calcular N° de posturas por falta de viento — el fix aditivo de esa
sesión cubrió las 5 filas propias del bloque Carrete, pero no las 2 filas de la sección GENÉRICA
más abajo ("VERIFICACIÓN DE DISEÑO BASE", compartida con Goteo/Micro/Aspersión) que consumen ese
mismo N° de posturas. Corregido en `calculos.html`:
- Bloque Carrete (`agro-car-post-calc`): cuando no puede calcular N° de posturas (falta viento o
  superficie), ahora también escribe explícitamente en `agro-nsec-calc` — "Falta: superficie de
  riego." o "Falta: velocidad del viento (para el N° de posturas)."/"Falta: longitud de franja."
- Bloque genérico (`agro-qdiseno-calc`, Caudal de operación): antes cualquier combinación de datos
  faltantes caía al mismo `else` mudo (`"—"`). Ahora distingue 3 motivos posibles (precipitación
  del sistema / superficie de riego / N° de posturas-sectores "ver fila anterior") y los declara.

**2. Color propio para "Falta: ..." — pedido explícito, no solo un nice-to-have.** El usuario:
"podrías poner el texto donde se señala que falta un dato en un color diferente al negro y al de
alerta de diferencias de resultados." Se agregó `.calc-falta { color:#a35b00; font-style:italic; }`
(ámbar, tono de la misma familia que `#744210` ya usado en la app para severidad "Menor" — no un
color inventado) y se modificó el helper `setText()` para que TOGGLEE esa clase automáticamente
cuando el texto empieza con "Falta:" — un solo punto de cambio que cubre los ~10 call-sites
existentes (y cualquiera futuro) sin tener que envolver cada uno a mano. `.calc-alerta` (rojo,
`#c0392b`) sigue siendo exclusivo de "no coincide con lo declarado" — nunca se mezclan.

**3. Ajuste de anchos — solo en Chequeo Agronómico, no en la tabla gemela de Fotovoltaico.** El
archivo tiene 2 tablas con la misma clase `calc-resultados-tbl` y el mismo colgroup
(`<col><col 210px><col 230px>`): la de Chequeo Agronómico (línea ~198) y la de Fotovoltaico (línea
~577, "N° paneles declarado", etc.). El usuario pidió el ajuste "en Chequeo Agronómico" — se
verificó cuál era cuál antes de tocar nada, y solo se editó el colgroup de la primera:
`<col 210px>`→`<col 191px>` (Extraído/declarado, −0,5cm≈19px) y `<col 230px>`→`<col 287px>`
(Calculado por la app, +1,5cm≈57px). La primera columna ("Resultado") no tiene ancho explícito —
es la fila flexible/restante de `table-layout:fixed`, así que al mover 0,5cm de la segunda columna
y 1,5cm hacia la tercera, la primera pierde automáticamente el 1cm neto que pidió el usuario, sin
necesidad de fijarle un ancho propio (la aritmética: −1cm(col1) −0,5cm(col2) +1,5cm(col3) = 0 neto).

**4. Encabezados en negrita y minúscula con inicial mayúscula.** El texto de los `<th>` YA estaba
escrito así en el HTML ("Resultado", "Extraído / declarado", "Calculado por la app") — el problema
era que `base.html` tiene una regla GLOBAL `th { text-transform:uppercase; letter-spacing:0.04em;
}` que los mostraba en MAYÚSCULAS en pantalla pese a estar escritos en minúscula en el código, y
`.calc-resultados-tbl th` no tenía un override como sí lo tiene `.calc-tbl th` (la tabla de tramos
hidráulicos, más arriba en el mismo archivo). Agregado `text-transform:none; letter-spacing:normal;`
y subido `font-weight` de 600 a 700 (negrita real). Como esta regla es de la clase COMPARTIDA con
la tabla de Fotovoltaico, el cambio de estilo (no el de ancho, que sí se acotó al colgroup) aplica
a las dos tablas por igual — incidental pero deseable (mismos encabezados, mismo criterio).

**5. Diseñador v121 → v123 + campo `c-alfa`.** El usuario confirmó que agregaría el campo de
ángulo de sector al Diseñador — lo hizo: `disenadorRiegoV123.html` trae `<input id="c-alfa"
type="number" value="210" min="180" max="270">` ("Ángulo Sector Cañón [°]"), leído en `calcCarP`
como `v('c-alfa',210)`. Confirmado el ID contra el HTML fuente (no adivinado, regla 10). Se
reemplazó el archivo (`static/disenador_riego_v121.html` → `v123.html`), se actualizó el enlace en
`calculos.html` y las referencias de comentario en `calculos_riego.py`/`exportar_disenador.py`, y
se completó el mapeo pendiente: `exportar_disenador.py` ahora manda `put("alfa",
sistema_agro.get("angulo_sector_deg"))` — solo si el revisor lo declaró/extrajo (la regla de "nunca
inventar valores" sigue aplicando: si no hay dato, no se manda la clave y el Diseñador cae a su
propio default 210° al importar). De paso confirmado que v123 ya trae `Math.round(fr)` en los 3
lugares donde v121 tenía `Math.floor(fr)` (parche local de la sesión anterior) — la resincronización
del usuario con la sesión del Diseñador ya incorporó ese fix, no hizo falta reaplicarlo.

## Sesión ago-2026 — Fr redondeo, Carrete aditivo, Dn separado, ángulo de sector (primera prueba real)

El usuario probó por primera vez en la app el Diseñador v121 y comparó, con los MISMOS datos
(exportados de Revisor al Diseñador), los resultados de ambas apps. Reportó una tabla de
diferencias. Antes de tocar código se investigó cada fila numéricamente (no se asumió nada de la
causa a partir del reporte) — el detalle completo de esa investigación y las 3 alternativas
propuestas (con orden de prioridad sugerido) quedó en el mensaje de "reporte y sugerencias" previo
a implementar; acá solo el resumen de lo que efectivamente se implementó, en el orden que pidió el
usuario (2, luego 1, luego 3 de ese reporte) más una corrección transversal (Fr) que pidió aparte.

**0. Fr redondea al entero más próximo, no al piso (pedido transversal del usuario).** "En general
los consultores redondean al entero más próximo... la app y el diseñador lo hacen al más bajo y
con eso cambian todos los demás cálculos." Confirmado: `fr_adj = floor(fr)` en las 3 apps. Con el
ejemplo real del usuario (Dn=18,359, Fr=3,906) el piso da Fr_adj=3 → Dn_adj=14,1 (lo que el
Chequeo mostraba); el redondeo da Fr_adj=4 → Dn_adj=18,8. Se implementó:
- `calculos_riego.py`: nueva `_redondear_fr(fr)` = `floor(fr+0.5)`, NO `round()` de Python (que usa
  redondeo bancario — `round(2.5)==2`, `round(3.5)==4` — distinto del redondeo aritmético clásico
  que espera un consultor y del que usa `Math.round` de JavaScript, que SIEMPRE sube el 0,5).
  Usada en `cadena_agronomica()`.
- `calculos.html`: `Math.floor(fr)` → `Math.round(fr)` (JS ya redondea 0,5 hacia arriba nativo).
- `static/disenador_riego_v121.html`: los 4 lugares que calculaban Fr_adj (`calcAA`/`calcMA`/
  `calcCA`, más un cálculo duplicado en la sección de "informe" de suelo) tenían el mismo
  `Math.floor(fr)||1` — cambiado a `Math.round(fr)||1`. También se corrigieron las 5 etiquetas de
  UI que mostraban "⌊Fr⌋"/"entero inferior"/"Math.floor" (ya no describían lo que el código hace).
  **Esta es la copia LOCAL del Diseñador dentro del repo de Revisor** — el usuario avisó que va a
  resincronizarla con la sesión que lo desarrolla; si esa resincronización trae una versión más
  nueva sin este fix, hay que reaplicarlo (o pedirle a esa sesión que lo aplique del lado de ella).

**2. Carrete "(sin dato)" — ahora ADITIVO, no todo-o-nada.** El bloque completo (5 filas: Q diseño,
diámetro/espaciamiento, pluviometría, superficie por postura, tiempo por postura, posturas/día)
exigía los 6 datos base A LA VEZ (`if (caudalCanon !== null && radioAlcance !== null && ...)`) — si
faltaba UNO, las 5 filas quedaban en "—" sin decir cuál. El usuario confirmó: "Los únicos datos que
faltan de los extraídos en el revisor son VIB y Velocidad del viento... el Revisor no debe asumir,
pero debe calcular todo lo que no implique necesariamente esos datos faltantes, y que declare lo
faltante para el cálculo." Se mapearon las dependencias reales de cada resultado (documentadas en
el nuevo docstring de `diseno_carrete()`):
```
Q_diseño → caudal catálogo            D_mojado → radio
PP       → caudal catálogo + radio (NO necesita viento)
E_franjas/A_postura/N_posturas → SÍ necesitan viento (en cadena)
T_postura → radio + avance + longitud (NO necesita viento)
Posturas/día → T_postura + horas (NO necesita viento ni N_posturas)
Días necesarios → Posturas/día + N_posturas (SÍ necesita viento, indirecto)
```
- `calculos_riego.py`: `diseno_carrete()` reescrita de raíz — cada resultado se calcula solo si
  están sus propios datos, ya no `if not all([...]): return {}`. Sigue sin asumir NUNCA un viento
  medio (a diferencia del Diseñador, que si el campo llega vacío se autocompleta con un valor
  sugerido por su tabla INIA — eso es lo que el usuario confirmó como correcto para el Diseñador y
  explícitamente incorrecto para el Revisor).
- `calculos.html`: mismo criterio aditivo en JS, con mensajes explícitos por fila ("Falta:
  velocidad del viento de diseño (el Revisor no asume un valor medio)", etc.) en vez de un guión.
- **Bug encontrado de paso, con potencial de romper la app**: `analyzer.py` construía el texto de
  verificación para la IA indexando el dict de `carrete_check` directo (`carrete['n_posturas']`,
  etc.) asumiendo que SIEMPRE estaban las 10 claves. Con el nuevo `diseno_carrete()` aditivo eso
  genera `KeyError` en cualquier proyecto Carrete con viento no declarado — y como esa función va
  dentro de un único `try/except` que envuelve TODA la verificación de `diseno_hidraulico`
  (hidráulica + agronómica), el error se habría tragado en silencio el bloque completo, justo en el
  escenario que se estaba intentando mejorar. Reescrito con `.get()` en todo, construyendo cada
  línea del texto solo si el dato está, y explicando a la IA que la ausencia es "una limitación del
  recálculo, no necesariamente del consultor" (para que no lo tome como excusa para observar).
- `main.py`: `_normalizar_sistema_informe` — el `_rellenar_none` de `carrete_check` cubría solo
  `posturas_dia`/`dias_necesarios` (los únicos que podían faltar en el modelo viejo, todo-o-nada);
  ahora cubre las 10 claves que pueden faltar, para no pisar el mismo bug del trampa
  Undefined-vs-None en Jinja que ya estaba documentado para otros casos en esta misma función.
- Verificado con los 3 escenarios (todo presente / viento+VIB ausentes / todo vacío) en los 3
  consumidores (`calculos_riego.py` directo, `main._agronomico_calculo`/`_normalizar_sistema_
  informe`, render real de ambas Memorias) — sin crash, con "sin dato"/mensajes de falta correctos.

**1. Dn — fila separada en Dn y Dn ajustada.** El Diseñador rotula "Dn (lámina neta)" = AD×fa
(18,359 en el ejemplo del usuario); el Chequeo de Revisor mostraba, bajo el MISMO rótulo "Dn —
lámina neta", el valor `dn_adj_mm` = ETc×Fr_adj (14,100) — dos pasos distintos de la misma cadena
confundidos en una sola fila. Peor: la Memoria de Cálculo mostraba la fórmula con `dn_mm` (18,359,
coincidiendo con el Diseñador) pero comparaba el valor DECLARADO contra `dn_adj_mm` por debajo,
sin mostrar ese segundo número en ningún lado — una contradicción interna silenciosa. El usuario
confirmó: "que presente ambos, pero agregando una fila más... son dos datos distintos." Se
implementó en los 3 lados:
- `calculos.html`: la fila "Dn — lámina neta" ahora muestra/compara `dn` (AD×fa, sin ajustar) —
  coherente con lo que declara el consultor y con el Diseñador. Fila nueva "Dn ajustada — ETc × Fr
  entero" con `dnAdj`.
- `informe_calculo.html` / `informe_calculo_completo.html`: el bloque "compara" de Dn ahora
  compara contra `calc.dn_mm` (antes comparaba contra `calc.dn_adj_mm` sin mostrarlo). Nuevo paso
  informativo "Dn ajustada = ETc × Fr" entre Fr y Db (sin comparación contra un valor declarado —
  el consultor no reporta por separado un "Dn ajustada", es un intermedio del modelo).
- No se tocó `calculos_riego.py`: `dn_mm` y `dn_adj_mm` ya existían ambos en `cadena_agronomica()`,
  el problema era enteramente de presentación (qué campo se mostraba bajo cada rótulo).

**3. Ángulo de sector (α) del carrete — se extrae, con default explícito, no fijo mudo.** Estaba
hardcodeado en 210° en las 3 apps sin posibilidad de declararlo, pese a que INIA da un RANGO
(200-220°) y el ángulo mueve la Pluviometría hasta ±5% entre extremos — relevante porque PP se
compara contra la VIB y contra el mínimo INIA 7,5 mm/hr, así que un proyecto límite puede cambiar
de veredicto según el ángulo asumido. El usuario: "hay que extraerlo, y si no está asumir un 210,
pero explicitar que se asume eso." Implementado:
- `calculos_riego.py`: `diseno_carrete()` gana `angulo_sector_deg` (opcional). Si se declara, se
  usa; si no, cae a `ANGULO_SECTOR_CARRETE_DEG=210`. Devuelve `angulo_sector_deg` (el que
  efectivamente se usó), `angulo_sector_declarado` (bool) y `angulo_sector_fuera_rango` (solo si
  está fuera de 200-220°, mismo patrón `is defined` que los campos de VIB — su ausencia significa
  "dentro de rango o no declarado", nunca "fuera de rango").
- `calculos.html`: campo nuevo "Ángulo de sector del cañón (°)", placeholder 210. La fila de
  Pluviometría ahora dice "α=210° por defecto INIA, no declarado" o "α=205° declarado", con aviso
  si cae fuera de 200-220°.
- `analyzer.py`: se agrega a la extracción IA (schema + prompt de Carrete) y al texto de
  verificación que ve la IA, con instrucción explícita de NO observar el default (es un supuesto
  del Revisor, no una omisión del consultor) pero SÍ observar si el declarado cae fuera de rango.
  El checklist de `diseno_hidraulico` (agregado la sesión anterior) también se actualizó: el
  ángulo es dato OPCIONAL, no de los "mínimos exigibles" del Carrete.
- Memorias: fórmula de Pluviometría ahora dice `× (α/360)` en vez de `× (210°/360)`, con el mismo
  texto de declarado/default/fuera de rango.
- **Export al Diseñador — NO implementado a propósito.** El Diseñador v121 no tiene un campo para
  α (fijo en su propio código). El usuario: "Modificaré el dato para que sí se considere un campo
  para ello en el Diseñador, así cuando se exporte, use el declarado o asuma uno de no ser
  encontrado." Queda un comentario en `exportar_disenador.py` explicando por qué no se mapea
  todavía y qué hacer cuando el campo exista — confirmar el ID real contra el HTML fuente, nunca
  adivinarlo (regla 10 de `CLAUDE.md`).

## Sesión ago-2026 — Criterios de revisión por método de riego (prompt del Claude del Diseñador)

El usuario subió `prompt_revision_diseno_riego.md`, escrito por el Claude que desarrolla el
Diseñador de Riego a partir del contexto acumulado de esa app y de los documentos CNR. Pidió
evaluarlo y decidir si convenía incorporarlo, advirtiendo él mismo que "puede que mucho de eso
quizás ya lo tengamos en los lineamientos". Efectivamente: se contrastó punto por punto contra
`normativa/*.txt` (que va cacheada dentro de `SYSTEM_PROMPT`) y contra los `checklist` de
`ITEMS_SEP`, y buena parte ya estaba. Se incorporó SOLO lo que no existía.

**Ya cubierto — NO se agregó (para no volver a evaluarlo cada vez):**
- Toda la sección 5 (COSTOS) del prompt: eficiencias por método (Goteo 90/Micro 85/Aspersión 75/
  Borboteo 70/Surcos 45/Tendido 30), honorarios ITT-04 ($900k/$600k/$800k, tope $4M), límite 15%
  (GG+Imprevistos+Estudio+ITO), y los precios de excavación DT-18 ($3.208–3.686/m³ etc.) están
  literalmente en `normativa/ITT_Criterios_Tecnificacion.txt` y en las reglas a-k del checklist de
  `presupuesto`. Cero que agregar ahí.
- Kc por DT-05, ETc = ETo×Kc, Hazen-Williams y el rango de velocidad 0,5–2,0 m/s: los tres primeros
  en `normativa/`, y el de velocidad ya lo inyecta el bloque determinístico "VERIFICACIÓN
  HIDRÁULICA" que arma `analyzer.py` con los números recalculados por `calculos_riego.py`.
- Espaciamiento de franjas del carrete por viento, pluviometría del cañón, T_postura, posturas/día:
  ya recalculados determinísticamente (`diseno_carrete()`) e inyectados al prompt.

**Descartado a propósito:**
- **Sección 6 (SALIDA)** del prompt — formato `[OK]/[OBSERVACIÓN]/[RECHAZO]` con resumen final.
  CHOCA con el formato de salida de esta app, que es un JSON estricto con
  `categoria`/`severidad`/`texto`/`referencia_normativa` y reglas propias de redacción (cierre
  obligatorio "Debe aclarar/justificar", cero validaciones positivas). Meterlo habría roto el
  parseo de observaciones.
- **"Tolerancia ±5%"** — la app usa tolerancias propias por concepto (10% en Dn/Db/caudal, 15% en
  pluviometría) tanto en el Chequeo como en las Memorias. Una tolerancia global distinta en el
  prompt habría contradicho los números que la propia app le entrega ya comparados.
- El preámbulo "Eres revisor técnico CNR" — duplica el rol que ya fija `SYSTEM_PROMPT`.

**Incorporado — al checklist de `diseno_hidraulico`** (el ítem SEP que cubre diseño agronómico E
hidráulico, ver comentario en `analyzer.py`), como bloque "CRITERIOS DE VERIFICACIÓN POR MÉTODO DE
RIEGO". Se eligió el checklist del ítem y no un archivo nuevo en `normativa/` por la arquitectura
"cada observación va en UN solo ítem": estos criterios son para juzgar el diseño, y meterlos en el
prompt cacheado los habría puesto también frente a los ítems legales. El costo es equivalente en
ambas vías (el checklist son ~2.000 tokens sin cachear de un ítem, contra ~2.000 tokens cacheados
a 0,30 USD/Mtok en los 19). Contenido:
- **Datos mínimos exigibles por sistema** (comunes / Goteo-Micro / Aspersión-Carrete / Aspersión /
  Carrete) — permite observar "falta la VIB" o "falta la velocidad de avance" con precisión, en vez
  de una queja genérica de información incompleta.
- **Error metodológico Goteo/Micro:** son de ALTA FRECUENCIA (Db = ETc/Ef directo, sin CC/PMP/Da ni
  Fr). Si el consultor desarrolla AD→Dn→Fr en goteo, está usando un modelo de turnos que no
  corresponde — observable aunque los números cuadren entre sí. La app YA modela esta distinción
  (`cadena_agronomica(alta_frecuencia=...)`) pero a la IA nunca se le había dicho que el error es
  observable.
- **Truncamiento de capas a la profundidad radicular** (lo implementado en la sesión anterior con
  el Diseñador v121): sumar el espesor completo de capas bajo la profundidad de raíces infla el AD
  y alarga la frecuencia de riego.
- **Superficie de riego segura con demanda DIARIA**, no con el Db del ciclo de Fr días — la misma
  distinción que ya hace `db_diario_mm` en `calculos_riego.py`, ahora explicada como error frecuente.
- **Caudal de operación vs. caudal de la fuente:** la matriz debe conducir el caudal del sector que
  opera simultáneamente (Q_requerido/N°sectores). Si el mayor caudal de tramo declarado es menor,
  la red está subdimensionada aunque cada tramo cumpla velocidad y pérdida de carga por separado.
- **Pérdidas singulares ≈20% de Σhf** (no estaba en ninguna parte).
- **Variación de presión ≤20% dentro del sector** (⇒ ≤10% de caudal entre emisores) en Goteo/Micro,
  o reguladores/emisores autocompensados (no estaba en ninguna parte).
- **Carrete:** la CDT debe incluir la pérdida del mecanismo de propulsión (turbina/fuelle, 5–10 mca)
  APARTE de la presión del cañón — corresponde al campo `c-pturb` del Diseñador, que Revisor no
  verificaba; y regulador de presión obligatorio si Hmáx/Hmín > 1,20 a la entrada del carrete.
- **Acumulador:** el chequeo de fondo es de VOLUMEN diario, no de caudal instantáneo — si la fuente
  no repone el volumen diario, ningún estanque lo resuelve.

**Corrección inmediata: el análisis no siempre sabía QUÉ sistema estaba revisando.** El usuario
levantó el riesgo apenas se pusheó lo anterior: "que no observe la falta de un dato que en Goteo no
se usa". Al verificarlo resultó ser un defecto real que el bloque nuevo habría amplificado. El
sistema de riego sí se extrae (`_extraer_datos_agronomicos` lo trae en `sistema_riego`), pero su
NOMBRE solo llegaba al prompt de casualidad, embebido en la línea de la verificación de eficiencia
— y esa línea únicamente se emite si el expediente declara eficiencia Y existe rango oficial para
ese sistema. Probado con 4 casos realistas, en 3 la IA no recibía ninguna señal del sistema:
goteo sin eficiencia declarada, goteo con solo la superficie, y sistema no detectado. Con el
checklist nuevo listando los datos mínimos de los cuatro métodos, eso podía producir el falso
positivo exacto que el usuario temía ("falta la VIB" en un proyecto de goteo). Se corrigió por dos
vías, a propósito redundantes:
- `_encabezado_sistema_declarado()` (nueva en `analyzer.py`): antepone SIEMPRE al bloque de
  verificación el sistema declarado, con la instrucción de aplicar solo sus criterios. Cubre los
  tres casos — 1 sistema, 2 sistemas, y sistema indeterminado.
  `_bloque_verificacion_agronomica` ahora emite ese encabezado incluso cuando no pudo recalcular
  nada, que antes era el caso en que devolvía cadena vacía.

**Aclaración del usuario sobre la rama "sistema indeterminado" — corregida en el momento.** La
primera versión de esa rama le decía a la IA que, si no lograba identificar el sistema, "lo
observable es que el expediente no identifica con claridad el método de riego". El usuario corrigió
el supuesto: un proyecto que no declara su sistema de riego NI SIQUIERA entra a revisión, así que
ese caso de negocio no existe. La consecuencia es que esa rama solo se activa por fallas de la
extracción (PDF escaneado, texto truncado, Haiku que devuelve null) — es decir, un problema NUESTRO,
no del consultor. Tal como estaba redactada habría generado exactamente el mismo tipo de falso
positivo que el encabezado vino a evitar, pero contra el expediente completo. Se reescribió para
prohibir explícitamente cualquier observación por ese punto: la IA identifica el sistema leyendo los
documentos y, si no lo logra, omite EN SILENCIO los criterios que dependen del sistema y sigue con
el resto del checklist. Misma corrección aplicada a la frase equivalente del checklist.
- El propio checklist abre con "PRIMERO IDENTIFICA EL SISTEMA DE RIEGO", con ejemplos explícitos de
  qué NO exigir dónde (VIB/CC/PMP/Da/textura por capa/criterio de riego no aplican en Goteo ni
  Micro; marco de plantación y % de área mojada no aplican en Aspersión ni Carrete; espaciamiento
  entre aspersores y laterales no aplica en Carrete). Esta vía es la que protege cuando la
  extracción falla por completo y no hay bloque de verificación que enviar.

**Incorporado — al checklist de `diseno_fotovoltaico`:** la HSP debe ser la del punto GPS del predio
(no un valor por defecto), y en sistemas ON-GRID la generación anual NO debe superar el consumo del
proyecto (tope de la Ley de Generación Distribuida). El checklist ya exigía cubrir el 100% del
consumo, pero no decía que pasarse también es observable.

Se descartó el ángulo de descarga 20–21° con viento >4 m/s: es criterio de operación en terreno,
no de verificación de un expediente de postulación.

## Sesión ago-2026 — Diseñador de Riego v121 (Carrete + capas de suelo); UI Evaluación del Consultor

**0. Ajustes de UI menores de la sesión anterior.** (a) Botón "Sugerir con IA" de Evaluación del
Consultor: se sacó de la fila del título y se puso al pie de la tarjeta, en la misma fila que
"Guardar evaluación" (izquierda) pero a la derecha — usa el atributo HTML5 `form="eval-form"` para
que "Guardar" siga apuntando al `<form>` aunque el botón quedó fuera de él (evita anidar
`<form>`s). (b) Encabezado "Evaluación del Consultor" de `ficha.html`: pasó de `.titulo-obs` (azul
oscuro `#1a365d`, igual que "Observaciones") a azul medio `#2b6cb0` con borde `#bee3f8` — visualmente
subordinado. (c) El usuario aclaró que pedía el relleno de las CELDAS `.label` de esa sección, no
el título: se agregó `.eval-tablas td.label { background: #e8f3fb; }` (antes `#d0d8e8`, el mismo
gris-azul de toda la Ficha) scopeado a esa sección con un wrapper `<div class="eval-tablas">`.

**1. Diseñador de Riego v119 → v121 — cambios reales, no solo un reemplazo de archivo.** El
usuario subió `disenadorRiegoV121.html` (aviso: cambios en Carrete + en la lógica de capas de
suelo, "considerándose ahora la profundidad radicular") junto con `formato_json_import.md` (spec
del formato de exportación, escrito por el Claude que trabaja en el Diseñador). Antes de tocar
nada se comparó el HTML nuevo contra el v119 que vivía en el repo, función por función — no se
asumió nada del anuncio del usuario. Hallazgos:

- **Truncamiento de capas por Profundidad radicular (Aspersión Y Carrete, no solo Carrete).**
  `_calcCapasGenerico(pfx,cls)` del Diseñador (usada por `calcCapasA`/`calcCapasC`) ahora trunca
  cada capa a `z` = Prof. radicular (`a-pr`/`c-pr`, default 60cm Aspersión / 30cm Carrete si no se
  declara): `Alt.ef = MAX(0, MIN(Hasta,z) − Desde) × 10`. Antes sumaba `(Hasta−Desde)×10` sin
  importar la profundidad radicular. `ad_por_capas()` de `calculos_riego.py` ganó el parámetro
  `prof_radicular_cm` con la misma fórmula (capa bajo z aporta 0 pero sigue siendo "válida", no se
  descarta); `main.py` resuelve el default por sistema antes de llamarla. Replicado en el JS de
  `calculos.html` (`calcAdCapas(p, prof, sistema)`) y en las dos Memorias (tabla de capas ahora
  dice "Alt. efectiva" en vez de "Altura", con nota de la Prof. radicular usada y alerta si las
  capas declaradas no alcanzan esa profundidad — `capas_no_alcanzan_prof_radicular`).

- **Carrete gana Posturas/día y Días necesarios (campos nuevos `c-hrs`/`c-tras` en el
  Diseñador).** Antes Carrete no tenía esos campos; Aspersión sí (`a-hrs`/`a-tras`, ya replicados
  como `posturas_dia` en `postura_aspersion()`). Se agregó a `diseno_carrete()`:
  `posturas_dia = ⌊horas_disponibles_dia / (tiempo_postura_hr + tiempo_cambio_postura_hr)⌋` y
  `dias_necesarios = ⌈n_posturas / posturas_dia⌉`. "Horas disponibles al día" ya existía como
  campo genérico en el Chequeo (no estaba restringido a un sistema) — se reutilizó tal cual. Para
  "Tiempo cambio de postura" el usuario pidió explícitamente que fuera un campo EDITABLE (no un
  default fijo interno como el 0,5hr de traslado de Aspersión, que nunca se expuso en el Chequeo):
  "Déjalo con dato, pero editable, para ver algún caso en que si pongan dato y se desee probar".
  Se agregó `tiempo_cambio_postura_hr` (default visual 1,5hr, placeholder) en Chequeo, extracción
  IA (`analyzer.py`, tanto el schema JSON de `_extraer_datos_agronomicos` como el texto que arma
  `chatear_item`/análisis del ítem de cálculos), Memoria (ambas) y exportación (`c-tras`). Se
  aprovechó de sumarle "Días necesarios" a Aspersión también (`postura_aspersion()`), que el
  Diseñador v121 agregó ahí igual — antes solo tenía Posturas/día.

- **2 bugs reales encontrados en `exportar_disenador.py` al leer `formato_json_import.md` contra
  el código actual** (no relacionados con Carrete per se, pero el archivo exportado quedaba corrupto
  para el Diseñador desde que este migró a v120/121):
  1. Seguía mandando `cc`/`pmp`/`da` (capa única) para Aspersión Y Carrete. Esos campos
     (`a-cc`/`a-pmp`/`a-da`/`c-cc`/`c-pmp`/`c-da`) se eliminaron del Diseñador en v120 — la
     textura ahora entra SOLO por `__capasA`/`__capasC`. Solo Microaspersión los conserva
     (no tocada en esa reestructuración). Corregido: el `put("cc"/"pmp"/"da", ...)` ahora es
     exclusivo de `sys_code == "mic"`.
  2. Mandaba `-pres` para Carrete (`c-pres`). Ese campo se eliminó y se fusionó en `c-pb`
     ("Presión en el Cañón"), que antes simplemente no se exportaba. Corregido: Carrete ahora
     manda `presion_emisor_mca` a `c-pb`; Aspersión sigue en `a-pres` (no tocado, sigue existiendo).
  3. (Menor, no bug) `c-hrs` no se mandaba para Carrete porque antes no existía ese campo allá —
     ahora se manda igual que los otros 3 sistemas (el `put("hrs",...)` dejó de estar restringido
     por `sys_code`).

Verificado end-to-end con datos reales simulados (no solo `py_compile`): `ad_por_capas()` con
truncamiento, `diseno_carrete()`/`postura_aspersion()` con Posturas/día y Días necesarios,
`_agronomico_calculo()` completo (incluye resolución del default de Prof. radicular por sistema),
render real de `informe_calculo.html` e `informe_calculo_completo.html` con Jinja, y el JSON de
`exportar_disenador.py` para Carrete/Aspersión/Microaspersión (confirmando que ya NO manda
claves muertas y que `c-pb`/`c-hrs`/`c-tras` salen bien). Archivo viejo `disenador_riego_v119.html`
borrado del repo, nuevo `disenador_riego_v121.html` subido, enlace "Abrir Diseñador de Riego" en
`calculos.html` actualizado. Nada de esto se ha probado dentro de la app en un proyecto real
(el usuario prueba y reporta la próxima sesión, mismo patrón de siempre).

## Sesión ago-2026 — Evaluación del Consultor; migración de texto a Sonnet 4.6; Scall v21

**1. Sonnet 5 vs Sonnet 4.6, decidido.** El usuario confirmó migrar los ítems de texto a Sonnet
4.6 de inmediato (no esperar al 31-08-2026, fin de la promo de Sonnet 5). `analyzer.py` ganó
`MODELO_SONNET_TEXTO = "claude-sonnet-4-6"`; `MODELO_SONNET` (Sonnet 5) queda reservado para
`_analizar_grupo` SOLO cuando el grupo trae imágenes (`any(b["type"]=="image" for b in
content_blocks)`) — planos y documentos escaneados siguen en la resolución más alta (2576px).
Todas las demás llamadas (chat, consulta libre, metodología del consultor, invalidación cruzada,
subsanación) pasaron a `MODELO_SONNET_TEXTO`. Se agregó su precio a `PRECIOS_USD_POR_MTOK` para
que `_log_uso` siga calculando el costo real (antes solo tenía Haiku; Sonnet 5 se calcula aparte
por `_precio_sonnet5()` según la fecha).

**2. Comparación FV con metodología del consultor — confirmado correcto, no era un bug.** El
usuario revisó el expediente real: el consultor efectivamente NO muestra la fórmula de cálculo
para 8 de 9 conceptos FV — el prompt estricto ("nunca reconstruyas una fórmula que el consultor
no escribió") estaba funcionando como debía. Pero pidió una mejora real: aunque falte la fórmula,
SIEMPRE mostrar el resultado/dato declarado por el consultor, para poder observarle que falta la
memoria de cálculo (antes, si "formula" era null, el prompt a veces dejaba "resultado" también en
null aunque el expediente sí declarara un valor final). Se reescribió la regla en
`extraer_metodologia_consultor()` y `extraer_metodologia_fv()` con tres casos explícitos:
fórmula+resultado / solo resultado declarado / nada. El macro `paso_mc()` de
`informe_calculo_completo.html` ahora muestra "Sin desarrollo de cálculo — el consultor debe
presentar la memoria" junto al resultado, en vez de ocultar el resultado cuando falta la fórmula.

**3. Scall v20 → v21.** El usuario subió un nuevo archivo de la app hermana Scall
(`scalldisenoV21.html`). Reemplazado sin dejar la versión anterior (`static/scall_diseno_v20.html`
eliminado, el enlace "Cálculo Scall" en `calculos.html` apunta a `scall_diseno_v21.html`) — pedido
explícito del usuario de no guardar versiones anteriores.

**4. Evaluación del Consultor — sección nueva al cierre de la revisión por ítems.** El usuario
pidió una tabla final (equivalente a lo que se copia al SEP junto con las observaciones) con:
admisibilidad del proyecto (¿es posible su completa revisión? / ¿visita terreno?, Sí/No) y
veredicto de Diseño/Superficie/Presupuesto/Planos (lista desplegable con 2-3 alternativas según
el campo, más una observación de hasta 250 caracteres). Antes de implementar se le preguntó al
usuario 3 puntos que la app no podía resolver sola (se usó `AskUserQuestion`, patrón "revisa,
propone y luego con mi VB ejecuta" de sesiones anteriores):
- **Título de la sección:** "Evaluación del Consultor" (no "del Revisor" — el usuario lo usó
  primero pero corrigió al final del mensaje; se le preguntó directo y confirmó el segundo).
- **Síntesis del texto de Observaciones (≤250 caracteres):** IA breve (Haiku), no concatenación
  determinística — el usuario prefirió prosa más natural aunque cueste unos centavos por uso.
- **Sugerencia para los 2 campos Sí/No de Proyecto:** sin señal derivable de la app (a diferencia
  de Diseño/Superficie/Presupuesto/Planos, que sí tienen observaciones aprobadas de qué partir),
  el usuario fijó defaults constantes: "Es posible su completa revisión" = Sí, "Visita terreno" = No.

Diseño de la solución:
- `proyecto["evaluacion_consultor"]`: `completa_revision`, `visita_terreno`,
  `{diseno,superficie,presupuesto,planos}_estado` y `_obs`.
- Mapeo Revisión → ítems SEP de los que se sacan las observaciones APROBADAS (mismo criterio que
  usa `ficha.html` para el resumen oficial: `estado=="aprobada" and severidad!="informativa"`):
  Diseño = `diseno_hidraulico` (incluye agronómico, mismo ítem SEP) + `diseno_fotovoltaico`;
  Superficie = `memoria_superficies` + `estudio_suelos`; Presupuesto = `presupuesto` +
  `presupuesto_electrico`; Planos = `planos_tecnificacion` + `planos_obras_civiles`.
- Regla determinística de estado (`_sugerir_estado_evaluacion()`, main.py, SIN IA): sin
  observaciones aprobadas → primera opción ("Está/Están correcto/s"); con 2 alternativas (caso
  Superficie), cualquier aprobada → la segunda; con 3, solo severidad "mayor" empuja a la tercera
  ("requiere nuevo/a..."), "menor" sin "mayor" cae en la del medio ("modificaciones menores").
- Texto de observaciones: `sintetizar_evaluacion_item()` (analyzer.py, Haiku) recibe los textos de
  esas observaciones aprobadas y sintetiza en ≤220 caracteres (el llamador recorta a 250 con
  `_limitar_texto`, ya que los modelos no cuentan caracteres de forma confiable).
- Botón único "Sugerir con IA" (mismo patrón que "Autocompletar con IA" del Resumen): llena SOLO
  los campos que estén vacíos, nunca pisa lo que el revisor ya escribió o eligió — ni el estado
  determinístico ni el texto de la IA se recalculan una vez que el campo tiene un valor guardado.
- Vive editable al final de `/proyecto/{id}/items` (antes del botón "Limpiar revisión por
  ítems") y de solo lectura al final de `ficha.html` (el informe que se imprime para el SEP).
- Rutas nuevas: `POST /proyecto/{id}/evaluacion` (guardar el formulario) y
  `POST /proyecto/{id}/evaluacion/sugerir` (autocompletar con la regla + IA).
- Costo registrado bajo el paso `"evaluacion_consultor"` en `PASOS_COSTO`, mismo mecanismo que el
  resto de las operaciones de IA (`iniciar_costo()`/`_registrar_costo()`).

No forma parte de la regla 10 de CLAUDE.md (los tres lados de un cambio de cálculo/dato): esto es
un veredicto administrativo del revisor, no un dato de diseño — no toca `calculos_riego.py`,
las Memorias de cálculo ni `exportar_disenador.py`.

Verificado: `python3 -m py_compile main.py analyzer.py` sin errores; render Jinja aislado de
`ficha.html` completo y del bloque nuevo de `proyecto.html` con evaluación vacía y con datos
(incluido un caso de texto de 260 caracteres para confirmar que el render no revienta aunque el
dato llegue más largo de lo esperado). Nunca probado en la app real — el usuario lo prueba y
reporta la próxima sesión.

---

## Sesión ago-2026 — la Memoria COMPLETA pasa a tener paridad total con la Memoria por sistema

El usuario pidió portar la sección que faltaba, con el criterio de que "una memoria de cálculos
completa debe reflejar todos los datos obtenidos y calculados para aprovecharlos". Antes de portar
se comparó campo por campo qué renderiza cada template (extrayendo los `calc.*`/`agro.*` de cada
uno): la brecha era mucho mayor que la sección que se había detectado.

**Faltaba en la Memoria completa:**
- Las 5 verificaciones (`kc_dt05`, `eficiencia_check`, `vib_check`, `postura_check` con VA/
  superficie/tiempo por postura, y `carrete_check` completo: Q diseño INIA, diámetro mojado,
  pluviometría, mínimo VIB 7,5 mm/hr, superficie y tiempo por postura).
- En "Diseño base": demanda l/s·ha, superficie de riego segura, Q requerido total, Q del estanque,
  el chequeo de "cabe en las horas disponibles", el balance diario con volúmenes, y TODO el bloque
  de acumulador (volumen mínimo, ΔQ, autonomía, tiempo de llenado).
- En la cadena agronómica: `fr_dias` sin redondear y la comparación contra `declarado.fr_dias`.

**Resultado:** secciones renumeradas a `.1` Datos base, `.2` Cadena agronómica, `.3`
Verificaciones (nueva), `.4` Diseño base (ahora completa), `.5` Hidráulico, `.6` Bombeo. Los
bloques portados usan `paso_mc(clave, mc_sis)` cuando la clave existe en `CONCEPTOS_METODOLOGIA`
(así ganan gratis la columna "Consultor" de comparación de metodología) y `<div class="paso">`
cuando no la hay — las verificaciones no tienen concepto de metodología asociado.

**Verificación:** se dejó una comprobación de paridad — extraer los `calc.*`/`agro.*` de ambos
templates y restar los conjuntos debe dar vacío. Hoy da vacío. Renderizado además con datos
reales en Goteo, Aspersión y Carrete, y con 2 sistemas a la vez para confirmar que la numeración
queda correlativa (1.1–1.6, 2.1–2.6). **Repetir esa comprobación de paridad cada vez que se toque
una de las dos Memorias** — es lo que detectó que el port inicial se quedaba corto.

---

## Sesión ago-2026 — el `.json` de exportación al Diseñador también debe reflejar los cambios

El usuario fijó una regla nueva (ahora la #10 de CLAUDE.md): todo cambio validado debe llegar a
los TRES lados — Chequeo interactivo, Memoria de Cálculo (las dos) y el `.json` de exportación.
Faltaba el tercero.

**Agregado al export:**
- `desnivel_m` → `-dz` ("ΔZ [m]" / "Dif. de Cota ΔZ [m]"), existe en los 4 sistemas.
- `perdida_cabezal_m` → `-pcab` ("Pérdidas Cabezal [mca]"), **solo Goteo y Microaspersión**: en
  Aspersión/Carrete el Diseñador no tiene equivalente (`a-pb` es "Presión Mín. Aspersor" y `c-pb`
  la presión en la boquilla del cañón — otro dato).
Ambos viven en el bloque hidráulico, no en `sistema_agro`, así que `construir()` recibe un
parámetro nuevo `hid_sistema` y las dos rutas de main.py se lo pasan.

**Bug encontrado de paso:** el export emitía `g-cc`/`g-pmp`/`g-da`, que NO existen en el Diseñador
— Goteo no tiene esos campos, por la misma razón por la que Revisor los oculta ahí (alta
frecuencia: Db sale directo de ETc/Ef sin pasar por el agotamiento del suelo). Eran 3 claves
muertas en cada archivo exportado. Ahora se omiten en Goteo. `g-pr` sí existe, se mantiene.

**Datos que NO se pueden exportar** (documentado en el docstring del módulo para no reintentarlo):
`caudal_emisor_lhr` (el Diseñador saca el caudal del gotero de su propio catálogo de emisores
`g-tipe`, no de un campo numérico); `eto_dia_mm` (su campo es "ETo Mes Crítico [mm/MES]",
convertir exigiría asumir los días del mes); `amt_declarada_m`/`caudal_bombeo_ls` (`-bomb-h`/
`-bomb-q` son "H/Q Nominal", la placa de la bomba elegida, no la AMT que exige el diseño).

**Método de verificación (repetirlo en todo cambio al export):** se validan TODAS las claves
generadas contra los `id="..."` reales de `static/disenador_riego_v119.html`, en los 4 sistemas.
Ojo con dos trampas que dan falsos positivos: `__capasA`/`__capasC`/`__tramos` no son `id=` sino
claves especiales del formato, y los campos FV se generan por JS (`id="'+pfx+'-fv-hsp"`), así que
un grep de `id="..."` a secas no los ve. Resultado tras el fix: 0 claves inválidas en los 4.

---

## Sesión ago-2026 — caudal del emisor por sistema + columna "Extraído/declarado"

El usuario probó la auditoría anterior y reportó dos cosas.

**1. En Aspersión sobraba "Caudal emisor (l/hr)".** Ya existía "Caudal del aspersor (m³/hr)"
(`caudal_aspersor_m3h`), y el desempate es objetivo: ese SÍ alimenta cálculos —`postura_aspersion()`:
VA, superficie y caudal por postura, N° de posturas, tiempo por postura— y se exporta al Diseñador
como `qasp`; `caudal_emisor_lhr` no aparece ni una vez en `calculos_riego.py` ni en
`exportar_disenador.py`, era un dato inerte. Ahora "Caudal emisor" solo se muestra en Goteo y
Microaspersión. **Regla:** el caudal del emisor es un campo DISTINTO por sistema y no son
intercambiables — aspersor (m³/hr) / cañón (m³/hr) / emisor (l/hr); la fila de las dos Memorias
elige cuál mostrar según `sistema_riego`, antes imprimía siempre el de l/hr y quedaba vacía justo
en los dos sistemas donde el dato existe. Se agregó `caudal_aspersor_m3h` a `_CAMPOS_AGRO_INFORME`
(sin eso Jinja lo rendía como `Undefined`, que `val()` trata como "no es none" y lo imprime vacío).
También se le dijo al prompt de extracción que no repita el caudal del aspersor/cañón en
`caudal_emisor_lhr`.

**2. La columna "Extraído/declarado" salía vacía en varias filas.** Eran DOS causas distintas:

*Causa A — la casilla no existía.* 14 filas tenían un `<td class="text-muted">—</td>` escrito a
mano, sin `id` ni `input`: nunca podían mostrar nada. Son pasos intermedios que el consultor no
publica como número suelto (ETc, AD, superficie/tiempo por postura, balance diario, las 4 de
acumulador y varias de Carrete). Ahora la celda de concepto ocupa las dos columnas (`colspan=2`) y
la fila se lee sola como "esto es solo cálculo, no hay nada que comparar", sin agregar texto y
manteniendo alineada la columna "Calculado por la app". **Ojo al editar esa tabla:** cada `<tr>`
debe sumar exactamente 3 columnas contando los `colspan`.

*Causa B — la casilla existía pero la IA la devolvió vacía* (Db en Goteo, Caudal de diseño en
Aspersión). Se verificó que el `declarado` que devuelve la IA se guarda íntegro (`main.py`, ruta de
extracción) — no se perdía por el camino. El problema era el prompt: los 7 campos de `declarado`
iban enterrados al final de un párrafo largo. Ahora hay un bloque propio y explícito, con los
sinónimos reales de los expedientes (Db = "demanda bruta"/"lámina bruta"/"dosis bruta"; Q diseño =
"caudal de diseño"/"caudal del sistema"/"caudal de operación", con conversión desde m³/hr y l/min)
y la instrucción de reportar el valor POR SECTOR cuando el consultor da sector y total.

**Fila VA conectada (mejora nueva).** "Precipitación del sistema" que el consultor declara ES la
VA: misma magnitud, mm/hr. Antes la fila VA mostraba solo el cálculo. Ahora se contrasta contra la
VA que sale de SU propio marco de aspersores y caudal de aspersor, en el Chequeo y en la Memoria
por sistema — si no coinciden (>10%), uno de los dos datos del expediente está mal. Dato cero
nuevo: ya estaba todo guardado. Verificado: Q=3,6 m³/hr con marco 12×18 da VA=16,67 mm/hr contra
15,0 declarada → marca discrepancia (10,02%).

**PENDIENTE detectado, no implementado:** la **Memoria de Cálculo Completa no tiene la sección
"Verificaciones contra valores oficiales"** que sí tiene la Memoria por sistema (Kc vs DT-05,
Eficiencia vs DT-24/DT-04, VIB, bloque de postura de Aspersión y bloque de Carrete). Por eso el
caudal del aspersor y la VA no aparecen ahí aunque sí se calculen. Portar esa sección es un cambio
aparte, propuesto al usuario y a la espera de su VB.

---

## Auditoría ago-2026 — código muerto y bugs encontrados en revisión completa

El usuario pidió revisar toda la app buscando código muerto o problemas. Resultado: la base está
sana (sin imports muertos, funciones/constantes/rutas huérfanas, funciones JS sin llamar, clases
CSS sin usar, claves duplicadas en dicts, `except:` desnudos ni dependencias sobrantes en
`requirements.txt`), pero salieron tres bugs reales y algo de peso muerto. Todo corregido.

**1. El campo "Caudal emisor (l/hr)" nunca se mostraba.** El `<div>` (calculos.html) se declaró
con DOS clases: `sistema-riego-campo campo-caudal-emisor`. La primera la oculta el CSS salvo que
tenga `.activo`; el JS, en cambio, lo manejaba con `style.display = ""`, que solo borra el estilo
inline y deja mandando al `display:none` de la regla. Resultado: invisible en los 4 sistemas, con
el backend guardándolo, extrayéndolo por IA y mostrándolo en los informes igual. Corregido usando
`classList.toggle("activo", ...)`, como ya hacían `campo-goteo`/`campo-aspersion`/`campo-carrete`.
**Lección:** un campo con `sistema-riego-campo` se muestra/oculta con `.activo`, NUNCA con
`style.display` — mezclar los dos patrones lo deja invisible sin error en consola.

**2. La Memoria de Cálculo imprimía una fórmula que no cuadraba al usar capas de suelo.**
`_agronomico_calculo` ya calculaba y adjuntaba `capas_suelo_calc` (main.py), pero NINGUNO de los
dos informes lo leía: ambos imprimían siempre la fórmula de capa única
`AD = (CC − PMP)/100 × Da × Prof`, con operandos vacíos (CC/PMP/Da/Prof. no se llenan cuando hay
capas) y un AD que sí traía valor — una igualdad falsa en un documento que se adjunta al SEP.
Ahora, cuando hay desglose activo, ambas memorias muestran `AD = Σ Ha por capa` con una tabla por
capa (textura, desde/hasta, altura, CC, PMP, Da, Ha capa) y el total con la profundidad
acumulada; y la fila de datos base dice "Desglose por capas (N capas, X cm)" en vez de mostrar
CC/PMP/Da vacíos, que se leía como si faltaran datos del expediente. Verificado renderizando los
dos templates en las dos vías (con y sin capas) contra `ad_por_capas` (C1=56,70 + C2=54,60 =
111,30 mm).

**3. Word: se perdía todo el texto de las tablas.** `_from_word` (extractor.py) leía solo
`doc.paragraphs`, que en python-docx NO incluye lo que está dentro de tablas — o sea, en estos
expedientes se perdían presupuestos, cuadros de cultivos y planillas de sectores, justo lo más
tabulado. Ahora recorre el cuerpo del documento a nivel XML e intercala párrafos y tablas en el
orden real de lectura (una tabla malformada se salta sola sin costar el documento entero). El
`.doc` binario (Word 97-2003) no lo abre python-docx: antes devolvía el error crudo de la
librería como si fuera el contenido; ahora devuelve un marcador claro pidiendo convertirlo a
.docx o PDF — como queda bajo `MIN_CHARS_TEXTO`, el documento se marca solo como "Resubir?".

**Deduplicación:** el bloque de normalización para los informes (~40 líneas rellenando None) estaba
copiado íntegro en las dos rutas de Memoria. Agregar un campo obligaba a editar ambas listas, y
olvidar una lo dejaba roto en un solo informe sin error visible (ya había pasado con
`caudal_emisor_lhr`). Extraído a `_normalizar_sistema_informe` + las listas `_CAMPOS_*_INFORME`
en main.py. `FORMATOS_SOPORTADOS` también estaba definido dos veces (subida suelta y subida ZIP);
ahora vive solo en extractor.py.

**Código muerto eliminado (8,9 MB):** `static/disenador_riego_v112.html` y `v114.html` (4,4 MB
c/u, superados por v119), `static/fotovoltaico_riego_v9.html` (superado por v15) y `pagina.html`
en la raíz — ninguno referenciado desde ningún lado. Se agregó `docs/` y `normativa/fuentes/` al
`.railwayignore`: ninguno se lee en runtime (`cargar_normativa()` usa `glob("*.txt")` de primer
nivel, no recursivo) y viajaban en cada deploy.

**Estado al cierre de la sesión:** los tres fixes quedaron pusheados a `main` y desplegados, pero
**verificados solo en banco de pruebas, no en la app real**: los números de capas contra
`ad_por_capas` (C1=56,70 + C2=54,60 = 111,30 mm), los dos templates de Memoria renderizados en sus
cuatro combinaciones (por sistema / completa × con capas / sin capas), y la extracción de un
`.docx` de prueba con una tabla de presupuesto. El usuario los probará con un expediente real y
comenta en la próxima sesión — no rehacer nada de esto sin que él reporte primero qué falló.

**Rama muerta:** `claude/revisor-cnr-design-adjustments-gt7pyc` quedó 22 commits atrás de main.
Un commit anterior resolvió mal un conflicto de stash ahí y dejó JS apuntando a clases que en el
HTML de esa rama no existen. Se verificó commit por commit que no contuviera trabajo único (el
único candidato, el ajuste visual de las capas, ya estaba en main y mejorado: casillas de 80px vs
69px y separación de 11px). **El trabajo real de esta app va a `main`** — es lo que despliega
Railway.

---

## Sesión ago-2026 — nuevo campo: Presión Operación del Emisor (mca)

Pedido del usuario: agregar "Presión Operación del Emisor" al Chequeo Agronómico, para TODOS los
sistemas (no específico de Goteo/Aspersión/Carrete, a diferencia de VIB o el marco de plantación).
Implementado como `presion_emisor_mca` en `templates/calculos.html` (junto a Eficiencia sistema),
`main.py` (guardado + Memoria de Cálculo, siguiendo la regla nueva de CLAUDE.md #10), extracción
por IA (`_extraer_datos_agronomicos`, con instrucción de convertir bar/kg·cm² a mca si el
expediente usa otra unidad), y `exportar_disenador.py` — mapea a `a-pres`/`c-pres` (Aspersión/
Carrete) o `g-pem`/`m-pem` (Goteo/Microaspersión) en el Diseñador de Riego, confirmado en su HTML
fuente (mismo dato, mismas unidades mca, en los 4 sistemas). No se agregó ninguna verificación/
comparación automática (no hay un rango oficial CNR conocido para contrastar, a diferencia de Kc o
Eficiencia) — por ahora es solo un dato de referencia declarado.

---

## Sesión ago-2026 — fix: selector de catálogo no recordaba la elección al guardar

El usuario probó en la app real y reportó que, al elegir un producto en "Tubería (catálogo)" y
guardar, el selector volvía a mostrar "— elegir —" — se perdía la elección visualmente (el dato
Ø int./Material sí quedaba guardado bien, era solo el `<select>` el que no reflejaba nada al
recargar). Causa: las `<option>` del catálogo nunca marcaban `selected` según lo ya guardado en
el tramo. Fix en `templates/calculos.html`: `{% if t.diametro_mm == tb.dint and t.material ==
tb.material %}selected{% endif %}` en cada `<option>`. Probado con un tramo PVC 110mm PN10
(dint=99.4) — la opción correspondiente queda marcada selected tras el render.

También se agregó, a la Memoria de Cálculo (`informe_calculo.html`/`informe_calculo_completo.html`),
Desnivel y Pérdida de carga en cabezal como filas propias — antes solo se sumaban en silencio
dentro de "AMT calc." sin mostrar sus valores declarados por separado (el usuario preguntó si esto
llegaba a la Memoria; al revisar se encontró y corrigió este hueco).

**Regla nueva del usuario, agregada a CLAUDE.md (instrucción #10):** todo cambio de cálculo/dato
que el usuario valide en el Chequeo de Cálculos debe reflejarse también en la Memoria de Cálculo —
no alcanza con que viva solo en la página interactiva. Revisar esto antes de cerrar cualquier
cambio futuro en calculos.html/calculos_riego.py.

---

## Sesión ago-2026 — Chequeo Hidráulico: AMT/Q diseño restaurados, catálogo con columnas separadas

Corrección sobre las 2 sesiones anteriores (ver secciones de abajo), en 3 rondas de feedback de UI
del usuario tras ver el resultado en la app real.

**AMT declarada y Q diseño declarado — restaurados por completo.** La sesión anterior los había
eliminado interpretando literalmente "Elimínate el AMT y Qdiseño declarado, nunca te pedí eso" —
el usuario aclaró después que NO había que eliminarlos. Se revirtió en los 4 lugares donde se
habían retirado: `templates/calculos.html` (los 2 `<input>` vuelven a la fila, junto a Desnivel/
Pérdida cabezal/AMT calc., mismo estilo sin flechas + más separación), `main.py` (guardado en
`calculos_guardar_hidraulico`, despliegue en `pagina_calculos`/`informe_calculo`/
`informe_calculo_completo`), `analyzer.py` (`_extraer_datos_hidraulicos` vuelve a pedírselos a la
IA; `_bloque_verificacion_hidraulica_sistema` vuelve a compararlos contra los tramos y contra la
AMT calculada). Los informes (`informe_calculo.html`/`informe_calculo_completo.html`) ahora
muestran los 3 juntos en la sección "Equipo de bombeo": AMT declarada, Q diseño declarado, AMT
calculada — con alerta si calculada y declarada difieren >15%, preservando el contraste de caudal
máximo por tramo que ya existía antes de esta sesión.

**Catálogo de tuberías — vuelta a columnas separadas.** La sesión anterior había fusionado
"Tubería (catálogo)" y "Ø int. (mm)" en una sola celda (select arriba, número abajo) para bajar el
ancho de la tabla — el usuario dijo que se veía mal apilado. Se separaron de nuevo en 2 columnas
angostas, una al lado de la otra (`select` de catálogo | `input` de Ø int., mismo `onchange`
`aplicarTuboCatalogo` sin cambios de lógica).

**Columna Material — eliminada de la vista, no del dato.** El usuario notó que, al elegir un
producto del catálogo, el C de Hazen-Williams ya queda determinado — mostrar el `<select>` de
Material aparte es redundante. Se cambió a `<input type="hidden">` con el mismo `name`/`id` de
siempre (ningún cambio en `main.py`: el form sigue mandando `material` igual, solo cambió de qué
tipo de elemento HTML sale). Sigue autocompletándose vía `aplicarTuboCatalogo` al elegir un
producto del catálogo. Limitación aceptada (no pedida resolver): un tramo con diámetro tipeado a
mano SIN elegir ningún producto del catálogo se queda sin `material`, y por lo tanto sin C para
calcular Hf — antes tenía un `<select>` de Material independiente para cubrir ese caso, ahora no.

**Nota técnica de implementación (informes):** al remover temporalmente `amt_declarada_m`/
`caudal_bombeo_ls` del contexto de `informe_calculo.html`/`informe_calculo_completo.html` en la
sesión anterior, se detectó (con un test aislado en Jinja2) que OMITIR una clave del contexto deja
la variable `Undefined` en la plantilla, y `Undefined is not none` evalúa `True` — el bloque
condicional habría intentado mostrar el dato igual, sin ocultarse. La lección para futuras
sesiones: si se retira un dato de un template, pasar `None` explícito en vez de omitir la clave, o
tocar también la condición del template — nunca asumir que "no pasar la clave" es equivalente a
pasar `None`.

---

## Sesión ago-2026 — Chequeo Hidráulico: corrección de UI atochada + AMT/Q diseño declarado eliminados

Feedback del usuario tras la sesión del catálogo de tuberías (ver más abajo): la tabla de tramos
quedó con 9 columnas, muy ancha — la última (Resultado) quedaba fuera de vista con scroll
horizontal, y los textos de ayuda eran demasiado largos. Además, aclaró que AMT/Q diseño
DECLARADOS nunca los pidió — solo Desnivel + Pérdida cabezal + el resultado calculado.

**Fusión de columnas:** "Tubería (catálogo)" y "Ø int. (mm)" (2 columnas separadas) pasan a UNA
sola celda — `<select>` de catálogo arriba, `<input>` numérico abajo, mismo `onchange`
(`aplicarTuboCatalogo`) sin cambios de lógica. `min-width` de `.calc-tbl` baja de 970px a 820px.

**Textos recortados:** los 2 párrafos de ayuda (Hazen-Williams/Ø interior, convención de nombres
Matriz/Terciaria/Lateral) se comprimieron a una línea cada uno; el detalle se movió a `title`
(tooltip) — mismo criterio que ya pedía CLAUDE.md ("aclaraciones indispensables van en `title`,
no como texto visible") y que no se había aplicado bien en la sesión anterior.

**AMT/Q diseño declarados — eliminados por completo, no solo ocultados.** Se retiraron de:
- `templates/calculos.html`: los 2 `<input>` (quedan solo Desnivel, Pérdida cabezal, AMT calc.).
- `main.py` `calculos_guardar_hidraulico`: ya no lee esos 2 campos del form.
- `main.py` `pagina_calculos`/`informe_calculo`/`informe_calculo_completo`: ya no los pasan al
  template (importante: se pasó `None` explícito para `amt_calculada_m`, NO se omitió la clave —
  omitirla deja la variable `Undefined` en Jinja, y `Undefined is not none` da `True` — verificado
  con un test aislado — así que el bloque condicional habría intentado renderizar sin dato en vez
  de ocultarse. Confirmado con `env.from_string(...).render(sis={})` vs. `sis={"amt_calculada_m":
  None}` — solo el segundo caso, el real, oculta el bloque correctamente).
- `analyzer.py` `_extraer_datos_hidraulicos`: el prompt ya no le pide a la IA extraer AMT/Q diseño.
- `analyzer.py` `_bloque_verificacion_hidraulica_sistema`: se quitó el bloque de comparación
  "DATOS DECLARADOS PARA EL EQUIPO DE BOMBEO" que se le inyectaba a la IA del ítem.

**Informes (`informe_calculo.html`/`informe_calculo_completo.html`):** la sección "Equipo de
bombeo" existía ANTES de esta sesión con los valores declarados, envuelta en `paso()`/`paso_mc()`
— macros que también renderizan la comparación con la "metodología del consultor" (columna
"Consultor: cita del expediente") cuando existe. Simplemente borrar la sección habría apagado esa
comparación (una feature previa e independiente, no pedida para eliminar). Se cambió el CONTENIDO
de la sección (ahora muestra "AMT/CDT calculada" en vez de "declarada") manteniendo el wrapper
`paso()`/`paso_mc()` intacto, para no perder esa comparación.

**Espaciado:** gap entre Desnivel/Pérdida cabezal subido de 0.6rem a 1.1rem; "AMT calc." alineado
a la derecha con `margin-left:auto`; clase `.input-sin-flechas` (oculta las flechas nativas de
`<input type=number>`) aplicada a Ø int., Desnivel y Pérdida cabezal.

---

## Sesión ago-2026 — Chequeo Hidráulico: fix validación, Desnivel/Pérdida cabezal, AMT calculada

**Bug reportado:** al intentar guardar datos corregidos en el Chequeo Hidráulico, el navegador
mostraba "Ingrese un valor válido. Los dos valores válidos más aproximados son X y Y" y no
guardaba nada. Causa: los inputs de Q/Ø/Longitud/V declarada/Hf declarada de cada tramo, y de AMT/
Q diseño, tenían `step` restrictivo (0.01/0.1/0.001) — la validación HTML5 nativa del navegador
revisa TODOS los number inputs del formulario al hacer submit, no solo el que se está editando; un
valor extraído por la IA con más decimales que el `step` permitido (ej. diámetro convertido desde
pulgadas, o un caudal repartido entre tramos) bloqueaba el envío del formulario COMPLETO, aunque el
revisor solo quisiera corregir otro campo. Fix: `step="any"` en los 7 campos de
`templates/calculos.html` dentro del formulario hidráulico (`form-hid`).

**Nuevos campos:** Desnivel del área de riego (m) y Pérdidas de carga en cabezal (m), junto a AMT/
Q diseño — extraíbles por la IA (`_extraer_datos_hidraulicos` en analyzer.py) o a mano. Se agregó
`calculos_riego.amt_calculada_m(tramos, desnivel_m, perdida_cabezal_m)`: suma Σ Hf de los tramos
(Hazen-Williams, mismo criterio de `evaluar_tramo`) + desnivel + pérdida de cabezal → "AMT
calculada", mostrada en un campo de solo lectura junto a los demás, con recálculo en vivo en JS
(espejo exacto de la función Python, mismo patrón que el resto del Chequeo). Explícitamente NO es
la cadena CDT completa — le falta succión aparte (si el consultor no la declaró como un tramo más
de la tabla) y margen de seguridad — así que se contrasta contra la AMT declarada en vez de
reemplazarla (mismo criterio ya usado para Hf/velocidad por tramo). También se sumó al bloque de
contexto que recibe la IA al analizar el ítem SEP "Diseño y cálculos hidráulicos"
(`_bloque_verificacion_hidraulica_sistema`), con alerta si AMT calculada no coincide con la
declarada (>15%, sin explicación técnica evidente).

**Compactación:** la fila de AMT/Q diseño (antes 2 campos en `agro-grid`, generosos) ahora es una
sola línea flex con los 5 campos (AMT, Q diseño, Desnivel, Pérdida cabezal, AMT calc.), labels
abreviados a sigla+unidad, inputs de 68px.

**Diámetro interior vs. exterior — resuelto, catálogo portado del Diseñador.** El usuario reportó
que el recálculo de pérdida de carga usa el diámetro tal como se declara en la tabla de tramos,
que en la práctica suele ser el diámetro COMERCIAL/exterior (ej. "PVC Ø110mm" en la memoria), no
el interior real que exige Hazen-Williams, y pidió que la app reste el espesor "que corresponda"
según el material. El Diseñador de Riego (`static/disenador_riego_v119.html`, array `TUBOS`
~línea 1691) ya tenía esto resuelto con un catálogo de productos comerciales reales (PVC/PE/
Aluminio, por diámetro nominal Y clase de presión PN — el espesor NO es un único valor por
diámetro+material, depende también de la clase; ej. "PVC 110mm PN6" dint=103.6mm vs. "PVC 110mm
PN10" dint=99.4mm). El usuario eligió portar ese mismo catálogo (para no perder automatización).

Implementado: `calculos_riego.TUBOS_CATALOGO` — copia literal de los 19 productos del array
`TUBOS` del Diseñador (mismos nombres/dext/dint/C, no inventados). En cada tramo del Chequeo
Hidráulico se agregó un `<select>` "Tubería (catálogo)" (`templates/calculos.html`): al elegir un
producto, JS (`aplicarTuboCatalogo`) completa el `Ø int. (mm)` con el `dint` del catálogo y el
`Material` correspondiente, y dispara `recalcHidraulico()`. Deliberadamente NO reemplaza los
campos Ø/Material existentes — solo los autocompleta — así que un tramo con un producto fuera del
catálogo sigue editable a mano exactamente como antes (misma columna, mismo dato, mismo flujo de
guardado en `main.py` y de export a `exportar_disenador.py`: ninguno de los dos necesitó cambios,
porque el catálogo resuelve HACIA los mismos campos `diametro_mm`/`material` de siempre). El
campo Ø se relabeló a "Ø int. (mm)" y se agregó un `title` + texto de ayuda aclarando que debe ser
el interior real. La extracción por IA (`_extraer_datos_hidraulicos`) se instruyó para preferir el
interior si el expediente lo distingue explícitamente del comercial, aunque en la práctica seguirá
extrayendo lo que declare el documento (probablemente el comercial) — el catálogo es la
herramienta para que el revisor lo corrija en un clic si conoce el producto exacto.

Limitación conocida (no resuelta, de alcance menor): si el usuario agregó tuberías personalizadas
en el Diseñador (localStorage `dr_tubos`, botón "+ Agregar tubería" del propio Diseñador), esas
NO aparecen en el catálogo de Revisor CNR — son datos de sesión/navegador del Diseñador, no
sincronizados con la base de datos de Revisor. Si hace falta, se puede agregar una gestión de
catálogo propia en Revisor más adelante; no se implementó por no haber sido pedida.

---

## Sesión ago-2026 — Goteo: lateral crítico cuando hay varios tramos "Lateral"

Seguimiento del punto (c) de la sesión anterior (Matriz/Terciaria/Lateral de Goteo sin exportar).
El usuario confirmó que sus tramos quedaron con nombre genérico ("Tramo 1"...) — no era un bug de
matching, así que el aviso agregado en `templates/calculos.html` (visible solo para Goteo/
Microaspersión, junto a la tabla de tramos hidráulicos) es la solución: el usuario va a renombrar
sus tramos reales usando las palabras clave.

De paso, el usuario aclaró una regla de negocio nueva: puede haber VARIOS tramos "Lateral" (uno
por sector/hilera — normal en Goteo, a diferencia de Matriz/Terciaria que son troncales únicos),
y pidió exportar el "lateral crítico" = el más largo, para simplificar. Se implementó en
`_clasificar_tramos_jerarquico()` (`exportar_disenador.py`): Matriz/Terciaria siguen exigiendo un
único candidato (ambiguo con 2+ → no se exporta, sin cambios); Lateral con 2+ candidatos ahora
exporta el de mayor `longitud_m`; si ninguno de los múltiples candidatos tiene longitud declarada,
sigue sin poder determinar cuál es el crítico y no se exporta (mismo criterio de "nunca adivinar").
Probado con 4 casos (`python3 -c "..."`, ver commit `fa3dec0`): 1 lateral, varios laterales con
longitud, matriz ambigua, varios laterales sin longitud — los 4 se comportan como se espera.

---

## Sesión ago-2026 — auditoría export→import Diseñador v119: 2 bugs más + 1 pendiente

Tras el fix del array (ver sección de abajo), el usuario reportó 3 problemas más al probar la
importación real y pidió auditoría completa. Resultado:

**(a) Capas de suelo: CC/PMP/Da llegaban con los valores por defecto de la textura, no los reales.**
Causa en `restoreFieldData()` (`static/disenador_riego_v119.html`): al restaurar cada capa,
`addCapaA`/`addCapaC` ya dejaban CC/PMP/Da correctos (los del archivo importado), pero el código
además hacía `sel.value = cp.tex` seguido de `sel.dispatchEvent(new Event('change'))` sobre el
`<select>` de textura — y el `onchange` de ese `<select>` (definido en `_capaRowHTML`, línea
~2404) autocompleta CC/PMP/Da con una tabla `SDB_` fija por textura, pisando los valores reales
que se acababan de restaurar. Fix: fijar `sel.value` sin disparar `change`.

**(b) Datos de Chequeo Fotovoltaico no aparecían al abrir el archivo.** Causa: los campos
`<pfx>-fv-*` (pkw, hbom, hsp, fp, wp, vmp, imp, ct, temp, einv, vsis) NO existen en el DOM hasta
que el usuario responde "Sí, incluir FV" para ese sistema — es una compuerta por sistema
(`dr_fv_include_<sys>` en localStorage) que por defecto es `null` en cualquier sesión/navegador
nuevo del Diseñador. Si la compuerta no está en `true`, `renderFVUI()` muestra la pregunta en vez
del formulario, así que esos elementos simplemente no existen y `restoreFieldData` los descarta en
silencio (mismo patrón que (a): sin error, sin aviso). Fix: si el archivo trae algún dato `-fv-*`,
forzar la compuerta a `true` y llamar `renderFVUI(sys)` ANTES del loop de restauración — y además
llamar `saveFVData(sys)` después, porque `renderFVUI` reconstruye el formulario desde un caché
propio (`dr_fv_<sys>`, formato de claves cortas: pkw/hbom/diasriego/hsp/... — DISTINTO del
autoguardado general) cada vez que se revisita el paso 6 del asistente; sin este segundo paso, los
valores importados se perderían la próxima vez que el usuario abra esa pestaña.

Nota al margen (NO se tocó, no confirmado como causa del reporte): existen campos `-fv-cdt` y
`-fv-qm3` en el formulario FV del Diseñador (calculadora auxiliar de potencia de bomba) que ni
siquiera están en `FIELD_IDS`, así que nunca se restauran vía import — pero como Revisor ya manda
`fv-pkw` directo (el dato definitivo), esto es a lo sumo un dato de conveniencia perdido, no la
causa de "no aparecen los datos FV". Los datos equivalentes existen en Revisor bajo `hidraulico`
(`amt_declarada_m`, `caudal_bombeo_ls`) pero `exportar_disenador.construir()` ni siquiera los
recibe hoy (main.py solo le pasa la lista de tramos, no el dict completo). Pendiente de decidir si
vale la pena, no es prioritario.

**(c) Matriz/Terciaria/Lateral (Goteo/Microaspersión) NO exporta — pendiente, no resuelto.**
`_clasificar_tramos_jerarquico()` en `exportar_disenador.py` exige que el campo `nombre` de cada
tramo hidráulico de Revisor contenga un alias reconocido (matriz/principal, terciaria/secundaria/
submatriz, lateral/portagotero/portaemisor/regante) Y que sea el ÚNICO tramo que calce con ese
nivel — si hay cero o dos-o-más tramos con el mismo nivel, ese nivel no se exporta (deliberado:
"mejor no exportar que adivinar mal", ver docstring del módulo). Dos causas posibles, sin poder
confirmar cuál aplica sin ver el proyecto real del usuario:
  1. El campo `nombre` de sus tramos de Goteo no usa ninguno de esos alias (ej. quedó con el
     default "Tramo 1"/"Tramo 2"/"Tramo 3" que pone main.py cuando no se completa).
  2. Tiene más de un tramo por nivel (ej. varios tramos "Lateral" — uno por sector — en vez de un
     valor representativo único), lo que dispara la regla de ambigüedad.
  Ninguna de las dos se corrige adivinando (violaría la regla "NUNCA se inventan valores" del
  módulo) — queda pendiente preguntarle al usuario cuál es su caso antes de decidir el fix: ¿ampliar
  los alias, o pedirle un criterio de desempate cuando hay varios tramos por nivel (¿el primero?
  ¿el de mayor diámetro? ¿sumar longitudes?).

---

## Sesión ago-2026 — fix import Diseñador de Riego v119 (array multi-sistema)

Bug reportado: exportar un proyecto de Revisor CNR con más de un sistema declarado (ej. Goteo +
Aspersión, mismo predio) y abrirlo en el Diseñador no cargaba ningún dato — "no aparece ninguno".

Causa: `/proyecto/{id}/calculos/exportar-disenador` (main.py) arma un ARRAY de objetos cuando hay
2+ sistemas exportables (uno por sistema, mismo formato `{__sys, __name, __date, fields}` que un
archivo de un solo sistema). Pero `importProject()` en `static/disenador_riego_v119.html` hacía
`var data = obj.fields || obj;` — con un array, `obj.fields` es `undefined`, así que `data` quedaba
siendo el array completo, y `restoreFieldData` nunca encontraba las claves de campo esperadas
(itera `data[id]` buscando strings, no encuentra nada en un array de objetos). No lanzaba error:
el `try/catch` no detectaba nada raro, por eso el fallo era silencioso — coincide con el reporte.

Fix (`static/disenador_riego_v119.html`, función `importProject`): normaliza siempre a una lista
(`Array.isArray(obj) ? obj : [obj]`) y restaura cada entrada con `restoreFieldData(entry.__sys ||
sys, data)` — usa el `__sys` propio de la entrada, NO el de la pestaña donde se hizo clic en
"Abrir". Esto tiene un beneficio extra: como los campos de los 4 sistemas (got/mic/asp/car)
conviven en la misma página HTML (confirmado: `openProjectsMgr('asp'|'car'|'got'|'mic')` está
hardcodeado por sección, no hay show/hide de un "sys activo" que oculte el resto del DOM), un
archivo con varios sistemas los carga TODOS de una vez sin importar en qué pestaña se abrió el
diálogo, y de paso un archivo de un solo sistema ya no depende de que el usuario esté en la
pestaña "correcta" — antes, si el `__sys` del archivo no coincidía con la pestaña abierta, también
fallaba en silencio (mismo síntoma, causa distinta).

Verificado: nombres de campo (`g-*`/`a-*`/`c-*`) de `exportar_disenador.py` contra 3 archivos
reales exportados DESDE el Diseñador v119 que el usuario adjuntó (Goteo, Aspersión y Carrete de
proyectos reales/en curso) — coinciden.

De paso, al revisar esos 3 archivos se notó que `exportar_disenador.py` NUNCA exportaba el
Desglose de Humedad Aprovechable por capas de suelo (`capas_suelo` en Revisor → `__capasA`/
`__capasC` en el Diseñador, mismo formato `{on, capas:[{desde,hasta,tex,cc,pmp,da}]}` confirmado
contra el archivo de Aspersión adjuntado, que sí traía capas reales). Se agregó en `construir()`
(solo Aspersión/Carrete, mismas claves de textura en ambas apps). Probado con
`python3 -c "import exportar_disenador..."` (sin la app corriendo) — arma el dict esperado.

Pendiente: el usuario probar la exportación real desde Revisor CNR → import en el Diseñador, con
el proyecto Goteo+Aspersión que motivó el reporte, y confirmar que las capas de suelo también
llegan cuando el sistema (Aspersión/Carrete) las tiene cargadas.

---

## Estado al cierre de esta sesión (ago-2026) — leer antes de seguir

El usuario sigue usando la app con el concurso 202-2026 con proyectos reales. No hay ningún bug
abierto conocido a esta fecha — si retomas y el usuario reporta algo raro, lo más probable es
que sea un caso nuevo, no una regresión de lo ya resuelto.

**PENDIENTE para la próxima sesión — dos decisiones del usuario, no acciones nuestras:**
1. El usuario va a revisar un proyecto nuevo casi idéntico a otros ya revisados, específicamente
   para ver si el ítem "Diseño y cálculos hidráulicos" cambia de comportamiento con el fix de
   ago-2026 (ver más abajo — criterio de ingeniero + aviso de N° de sectores sin respaldo). Si
   reporta que sigue viendo observaciones "simples" pese al fix, profundizar desde ahí — no
   asumir que el fix ya cerró el tema.
2. El usuario va a revisar la comparación Sonnet 5 vs. Sonnet 4.6 (se le explicó en prosa, sin
   tabla ancha, porque la vio desde el celular) y decidirá si migra a 4.6 como modelo por defecto
   dejando Sonnet 5 solo para los ítems que van por visión (planos, ubicación, identificación de
   riego, pruebas de bombeo). Datos clave que ya tiene para decidir: (a) hoy Sonnet 5 sale más
   barato pese a tokenizar ~30% más, por el precio promocional vigente hasta el 31-08-2026 — si
   migra a 4.6 solo para los ítems de texto, esa fecha deja de importar para esos ítems (siguen
   yéndose a 4.6 sea antes o después del 31-08); (b) el código NUNCA fija `thinking`/`effort`
   explícito en ninguna llamada a Sonnet, así que corre con el default de cada modelo — Sonnet 5
   piensa (adaptativo) por defecto, Sonnet 4.6 NO piensa por defecto — es probablemente el mayor
   factor de costo real, más que el precio por token, y explica parte de los reintentos por
   `max_tokens` ya documentados; (c) Sonnet 5 tiene visión de mayor resolución (2576px vs 1568px),
   por eso la idea del usuario de dejarlo solo para los ítems de planos/imagen tiene sentido
   técnico, no es solo por costo.

**Lo último de esta sesión (ago-2026) — botón "Eliminar todos" en Documentos del expediente:**
a pedido del usuario, tras subir por error los mismos ~40 archivos dos veces al mismo proyecto —
borrar uno por uno con la confirmación individual de siempre es tedioso a esa escala. Botón nuevo
`POST /proyecto/{id}/documentos/eliminar-todos` (`eliminar_todos_documentos()`, main.py),
alineado a la derecha en la misma línea del título "Documentos del expediente"
(`templates/proyecto.html`, mismo patrón `<span style="flex:1;"></span>` de separador ya usado en
otras filas de la app) — visible solo cuando el proyecto tiene documentos (dentro del
`{% if proyecto.documentos %}` que ya envuelve toda la tarjeta), con `confirm()` citando la
cantidad real de documentos y clase `btn-danger` (mismo rojo del botón "Eliminar" individual de
cada fila, por ser igual de destructivo).
- **Mismo efecto neto que borrar cada documento uno por uno, pero en LOTE**, no un mecanismo
  nuevo: borra la carpeta física del proyecto entera de una vez (`shutil.rmtree`, en vez de
  archivo por archivo) y usa `db.eliminar_archivos_proyectos([proyecto_id])` +
  `db.eliminar_textos_proyecto(proyecto_id)` — las mismas dos funciones EN LOTE que ya existían
  para "liberar archivos" al cerrar un concurso (ver esa sección más abajo), reusadas acá para un
  solo proyecto en vez de iterar `eliminar_archivo`/`eliminar_texto_documento` documento por
  documento. `proyecto["documentos"]` queda `[]`.
- **Mismo alcance que el borrado individual** (`eliminar_documento()`): filtra de
  `proyecto["observaciones"]` solo las que tengan `doc_id` (formato legado, del método por
  documento ya eliminado) — las observaciones de ítem (`item`/`item_nombre`, sin `doc_id`) NO se
  tocan, ni tampoco `items_revisados`/`items_en_progreso`/`items_error` — el revisor puede volver
  a subir los documentos y re-analizar los ítems normalmente, sin perder el historial de qué ya
  se había revisado.
- Si el proyecto ya no tiene documentos (`doc_ids` vacío), la ruta es no-op — no llama a la base
  ni reescribe el proyecto (aunque en la práctica el botón nunca se muestra en ese caso, por el
  `{% if proyecto.documentos %}` que envuelve la tarjeta completa).
- Verificado con `eliminar_todos_documentos()` real (mocks de `db.get_proyecto`/`save_proyecto`/
  `eliminar_archivos_proyectos`/`eliminar_textos_proyecto`, carpeta temporal real para confirmar
  que `shutil.rmtree` borra el directorio físico): caso con documentos (carpeta borrada, las 2
  llamadas en lote con los argumentos correctos, `documentos=[]`, observación de `doc_id` filtrada
  y observación de ítem conservada), caso sin documentos (no-op, no toca la base) y caso sin
  sesión (redirige a `/login`). Más el snippet HTML del botón renderizado de forma aislada,
  confirmando alineación a la derecha, cantidad correcta en el `confirm()` y la URL de acción.

**Antes de eso, en la misma sesión — calidad de análisis en "Diseño y cálculos hidráulicos":**
el usuario reportó, con casos reales, que las observaciones de ese ítem eran "simples" (superficies
distintas, un caudal faltante en una tabla) y nunca evaluaban la lógica de ingeniería del diseño
— dio como ejemplo un N° de sectores que "aparece mágicamente" sin que la IA lo advirtiera. Se
agregó (SIN borrar nada del checklist existente, a pedido explícito) un párrafo de "criterio de
ingeniero" al checklist del ítem, y se corrigió un bug real: el bloque de verificación
determinística del N° de sectores quedaba en silencio total cuando el expediente no declaraba la
base del cálculo (superficie/precipitación/caudal disponible) — exactamente el caso "número
mágico" — ahora avisa explícitamente y pide evaluar si la memoria al menos justifica la cifra. Ver
la entrada dedicada "Ítem 'Diseño y cálculos hidráulicos' — de checklist de presencia a criterio
de ingeniero" más abajo (dentro de "Verificación de diseño base"). **Principio de producto que
dejó el usuario para las próximas sesiones: los ítems Diseño agronómico/hidráulico, Presupuesto y
Planos son la BASE del proyecto de riego — su análisis debe tener el mayor criterio de ingeniería
posible, más que el resto de los ítems** (ver punto 9 de "Instrucciones del usuario" al final).

**Antes de eso, en la misma sesión:** tres ajustes puntuales — color/alineación del botón
"Revisar todos" (pasó a `btn-outline`, alineado con `grid-column:-1` a la fila de Coherencia
Global) y avance visual tarjeta por tarjeta durante la tanda (antes solo el contador de texto se
actualizaba); y un **bug de precio real**: `PRECIOS_USD_POR_MTOK` tenía el precio de LISTA de
Sonnet 5 (USD 3/15) en vez del promocional vigente hoy (USD 2/10, hasta el 31-08-2026) —
sobreestimaba el costo real ~40 % desde que existe el contador. `_precio_sonnet5()` ahora calcula
el precio según la fecha, sin necesidad de tocar código después del 31-08 (ver "Bug de precio
real encontrado" más abajo, dentro de la sección del contador de costo).

**Y antes de eso, en la misma sesión:** auditoría completa de la app (ver "Auditoría general
(ago-2026)" más abajo — 7 puntos: bug de bloqueo del event loop, `database.py` thread-safe, dos
extracciones de Haiku paralelizadas, reuso de la extracción del Chequeo sin exigir el tilde
"validado", código muerto, `_log_uso` en las 8 llamadas de Haiku) y, a partir de un proyecto real
que salió USD 4,48 contra los ~3 habituales, un **contador de costo por proyecto visible en la
app** (punto 7 de esa sección): US$ discreto en el encabezado, con desglose por paso y por ítem al
hacer clic. Antes de esto el costo solo existía en el log de Railway, así que el usuario lo
verificaba a mano comparando el saldo de la consola de Anthropic antes y después de revisar.
También se agregó el botón **"Revisar todos"** (tanda secuencial de ítems), el tope duro de 300
caracteres en "Características obras" del Resumen, y el mecanismo para que un ítem NO repita una
observación ya hecha en otro (ver "Observaciones repetidas entre ítems").

**Y antes de eso, en la misma sesión:** a partir de dos Excel reales de un consultor que el
usuario compartió (memoria de cálculo de Goteo/invernadero con SCALL + balance hídrico), se
reforzó el checklist de Coherencia Global (consistencia de cultivo entre documentos, N° de
sectores justificado, invernadero vs. aire libre identificado — ver "Checklist de Coherencia
Global" más abajo) y se construyó la **"Memoria de cálculo explicada"** (`/proyecto/{id}/
calculos/informe/{idx}`, botón junto a "Exportar para el Diseñador de Riego" en la tarjeta de
cada sistema del Chequeo de Cálculos): un informe paso a paso, sin recalcular ni extraer nada
nuevo (reutiliza los mismos datos ya guardados), con un botón opcional "Comparar con la
metodología del consultor (usa IA)" que arma una vista en 2 columnas (cómo lo calculó el
consultor, citado textual del expediente — vs. cómo lo calcula la app) para los 14 conceptos de
`CONCEPTOS_METODOLOGIA` — ver la sección dedicada "Memoria de cálculo explicada" más abajo para
el detalle completo (diseño, costo ~US$0,15–0,25/sistema, alcance acotado, verificación).
**Pasada de minimalismo (ago-2026):** a pedido explícito del usuario, se quitó el texto
explicativo que acompañaba a los botones "Ver memoria de cálculo explicada", "Exportar para el
Diseñador de Riego" y "Comparar con la metodología del consultor" (los botones ya son
autoexplicativos por su etiqueta) y los dos primeros se pusieron en la misma fila — ver el
punto 8 de "Instrucciones del usuario" al final de este documento: **por defecto, para toda UI
nueva, minimizar texto de acompañamiento y preferir botones autoexplicativos** (aclaraciones
indispensables van en el `title`/tooltip, no como texto siempre visible).

**Nota:** el resto de esta sección ("Checklists de los 18 ítems del SEP reescritos...") es el
cierre de una sesión bastante anterior (jul-2026) — se mantiene como historial/referencia, no
como el estado más reciente.

**Checklists de los 18 ítems del SEP reescritos con normativa real (jul-2026):** el pendiente de
la sesión anterior (revisar los `checklist` fijos de `ITEMS_SEP`) se cerró. Proceso: 4 lecturas
en paralelo de la carpeta de normativa CNR en Drive (DT-01 a DT-20, IL-01/04, Instructivos de
Tecnificación 2017 — ITT-01 a ITT-04, Instructivos de Obras Civiles 2019 — ITC-05/07/08, Manual
de Supervisión de Obras, formatos FT-01/03/04), presentadas al usuario como propuesta en un
Artifact HTML (tabla actual vs. propuesto + fuente citada + notas por ítem), que el usuario
revisó, corrigió y devolvió con contenido adicional propio (topes numéricos de presupuesto,
tratamiento de IVA por tipo de beneficiario, etc.) — ese texto final es el que quedó en
`ITEMS_SEP`. Los 18 checklists ahora son considerablemente más técnicos y específicos que la
versión anterior (genérica de una o dos líneas en la mayoría). Cambios más relevantes:
- **`diseno_hidraulico`**: se sacó la cita "(DT-04/05/06)" que no correspondía al contenido real
  de esos documentos (confirmado por el usuario) — ahora detalla lo exigido por ITT-03 (diseño
  agronómico + cálculos hidráulicos, con nota explícita de que CDT y potencia de bomba NO se
  recalculan automáticamente en la app, a diferencia de Hazen-Williams/cadena agronómica que sí).
- **`presupuesto`**: pasó de una línea genérica a una lista de reglas concretas con montos y
  porcentajes (a–k: antigüedad de cotizaciones, tope de Gastos Generales, límite del 15%
  GG+Imprevistos+Estudio+ITO, costos prohibidos, tope de $/m² para invernaderos según tipo de
  cubierta, etc.) — contenido aportado directamente por el usuario, no de los documentos leídos.
- **`declaracion_iva`**: agregado el criterio real (usuarios INDAP: IVA incluido en la
  bonificación si tienen inicio de actividades; no-INDAP: IVA lo paga el postulante aunque figure
  en el presupuesto) — también aportado por el usuario, no había documento CNR que lo cubriera.
- **`presupuesto_electrico`**: se confirmó (búsqueda en DT-18) que la CNR NO tiene tabla de
  precios unitarios para equipos eléctricos/FV — el checklist ahora lo explicita, para que la
  verificación de precio dependa solo de cotizaciones + la tabla de precios referenciales de la
  app, sin asumir un DT-18 "eléctrico" que no existe.
- **`pruebas_bombeo`**: se mantuvo el ALCANCE ya existente (solo aspectos técnicos, no legales) y
  se sumó qué mirar en la curva de la prueba (caudal, tiempos, curvas de descenso/recuperación,
  anomalías o manipulación de datos).
- **`planos_tecnificacion`**: se fusionaron al checklist ya detallado los puntos nuevos de ITT-03
  §4 (Cuadro 1 Resumen en el plano, escala según superficie, equidistancia de curvas de nivel,
  etc.) en vez de dejarlos aparte.
- **`planos_obras_civiles`**: el alcance de "obras civiles" para este revisor se confirmó con el
  usuario — casetas, muros de protección, tranques/pequeños acumuladores y fundaciones de
  invernaderos u otras obras del proyecto (no obras colectivas de conducción tipo canal/bocatoma,
  que es el objeto principal de los Instructivos de Obras Civiles de donde salió el resto del
  checklist).
- **`cotizaciones_facturas`**: confirmado que el alcance de este ítem es solo la etapa de
  POSTULACIÓN — la acreditación/supervisión posterior a la adjudicación (que regula IL-04, la
  fuente usada para este checklist) queda fuera del trabajo de este revisor.
**Corrección registrada para no repetir el error:** al repartir la lectura de documentos entre 4
investigaciones en paralelo, el "Manual técnico de tecnificación" (`Manual de Tecnificacion
2017.pdf` en Drive) se le pasó solo a una de las 4, así que las otras 3 (que sí lo necesitaban,
para `plano_ubicacion` e `identificacion_riego`) reportaron el documento como "no disponible en
la carpeta" — el usuario detectó el error y hay que tenerlo presente: antes de repartir lectura
de normativa entre varias investigaciones paralelas, verificar que cada una tenga acceso a TODOS
los documentos que puede necesitar, no solo a los "obviamente" temáticos de su grupo.

---

## Qué hace este proyecto

**Revisor CNR** es una app web para los revisores de la Comisión Nacional de Riego (CNR)
de Chile. Permite validar proyectos de riego postulados bajo la **Ley N° 18.450**.
El revisor sube los documentos del proyecto (PDF, Word, Excel, ZIP), Claude los analiza
contra la normativa CNR + las bases del concurso, y genera observaciones estructuradas
(mayor / menor / informativa) que alimentan una **ficha de revisión** imprimible y
descargable en PDF.

---

## Cómo trabajar en este proyecto

### Desde la oficina (navegador, sin instalar nada)
Todo el código está en GitHub: **`CEVV69/revisor-cnr`**. Cada `git push` a `main`
dispara automáticamente un deploy en Railway. Para trabajar desde el navegador:
- **Recomendado:** `claude.ai/code` → conectar el repo `CEVV69/revisor-cnr` → editar,
  commitear y pushear desde la nube (dispara el deploy solo).
- El chat normal de claude.ai con el conector de GitHub sirve para leer/razonar, pero
  para commitear/pushear es limitado.

### Desde Claude Code local (Mac)
```bash
cd ~/revisor-cnr
source venv/bin/activate
python3 main.py          # corre en http://localhost:8000 (sin hot-reload)
```
El usuario corre los comandos de servidor él mismo — dale el comando, no lo levantes tú.

### Deploy
`git push` a `main` → Railway despliega en ~1-2 min → `revisor-cnr-production.up.railway.app`.
El push automático ya está configurado por SSH (no pide credenciales).

---

## Stack

- **Backend:** FastAPI + Jinja2 (renderizado server-side, sin framework JS)
- **Base de datos:** PostgreSQL en Railway (persiste). En local sin `DATABASE_URL` usa JSON.
- **IA:** Anthropic API — Claude **Sonnet 5** (revisión por ítems, chat y consultas) ·
  **Haiku 4.5** (TODA extracción de datos: autocompletar resumen, extracciones del Chequeo de
  Cálculos —hidráulica/agronómica/FV/partidas de presupuesto—, documentos obligatorios, y
  destilar aprendizaje/perfiles). Regla de costo: si la tarea es leer texto y devolver JSON
  estructurado, usa Haiku; Sonnet 5 solo para lo que exige razonamiento técnico (análisis por
  ítems, chat, consulta libre). El autocompletar del Resumen usaba Sonnet por error hasta
  jul-2026 — corregido a Haiku.
- **Auth:** JWT (HS256, 8 h, en cookie) + bcrypt
- **Extracción:** PyMuPDF (fitz), python-docx, openpyxl, xlrd

## Variables de entorno (Railway)
```
ANTHROPIC_API_KEY   → clave Anthropic
DATABASE_URL        → postgresql://...@postgres.railway.internal:5432/railway
DATA_DIR            → /storage/data     (solo fallback JSON local)
UPLOAD_DIR          → /storage/uploads
```
> **Los volúmenes de Railway NO funcionan** en esta cuenta (no montan). La persistencia
> se resolvió con **PostgreSQL** — datos (`storage`) y, desde jul-2026, también los
> **archivos subidos** (tabla `archivos`, ver sección "Restricciones y gotchas" más abajo).
> Ignorar cualquier volumen que aparezca en el dashboard.

---

## Arquitectura de archivos

```
main.py          Rutas FastAPI — toda la lógica de negocio vive aquí
analyzer.py      Llamadas a Claude (análisis por ítem, chat de refinamiento, consulta libre)
extractor.py     Extracción de texto de PDF / Word / Excel / ZIP + clasificación de anexos
database.py      Capa dual: PostgreSQL si hay DATABASE_URL, si no JSON local
auth.py          bcrypt + JWT
normativa/       *.txt de normativa CNR, cargados al inicio (máx 4.000 chars c/u)
                 Incluye DT-*, IL-*, Manual_Supervision y criterios destilados de los
                 Instructivos de Tecnificación (ITT-01 a ITT-04 + ITT_Criterios), extraídos
                 del PDF oficial del Drive para guiar la revisión sin cargar el PDF completo.
                 También `Invernaderos_Criterios.txt` (jul-2026, ver sección dedicada) —
                 mismo patrón: extracto destilado, no el documento fuente completo.
uploads/         Una subcarpeta por proyecto. El disco NO persiste entre deploys, pero cada
                 archivo se respalda también en Postgres (tabla `archivos`) y se restaura
                 solo cuando hace falta — ver "Restricciones y gotchas".
templates/       Jinja2 (base.html, proyecto.html, ficha.html, admin_concursos.html, …)
```

### Modelo de datos (PostgreSQL: tabla `storage (key TEXT, value TEXT)`)
CINCO colecciones guardadas como JSON: `users`, `proyectos`, `concursos`, `consultores`, `precios`.

- **proyectos** → dict keyed por UUID: `id, nombre, codigo_sep, postulante, tipo_revision,
  revisor, revisor_nombre, estado, documentos[], observaciones[], consultas[]`, y además
  `resumen{}` (ficha-formulario), `items_revisados{}`, `item_chats{}`.
  - `documentos[]`: `id, nombre_original, filename, tipo_doc, tipo_doc_label, texto_extraido,
    analizado (bool), fecha_subida`.
  - `observaciones[]`: `id, texto, categoria, severidad (mayor|menor|informativa),
    referencia_normativa, estado (pendiente|aprobada|descartada), numero, fecha`, y
    `item`+`item_nombre`. Las observaciones **aprobadas** pueden llevar además `subsanacion:
    {rondas: [{ronda, respuesta, evaluacion (resuelta|reiterada), comentario, fecha, por}]}` —
    el hilo de respuestas del consultor (ver sección "Subsanación" más abajo). **Nota
    histórica:** proyectos revisados antes de jul-2026 (cuando
    existía el método por Ejes, ver más abajo) pueden tener observaciones antiguas con
    `eje`+`eje_nombre` en vez de `item`/`item_nombre` — la ficha las sigue mostrando (agrupadas
    al final, sin orden específico), pero ya no se pueden generar más ni gestionar desde la UI.
- **concursos** → `id (ej "204-2026"), nombre, bases_texto, feedback[], fecha_*`, más
  `criterios_aprendidos{}` (clave "item_"+item_key → texto destilado), `criterios_fecha`,
  `documentos_obligatorios[]` (claves tipo_doc), `documentos_obligatorios_referencia` (punto de
  las bases citado, ej. "6.3"), `documentos_obligatorios_revisado` (bool — VB del revisor, ver
  sección dedicada más abajo), `documentos_obligatorios_fecha/_por`.
  - `feedback[]`: decisiones reales del revisor (`accion: aprobada|descartada, tipo_doc,
    texto_obs, fecha`). `tipo_doc` = "item_"+item_key o tipo_doc real. Máx 200.
- **consultores** → keyed por nombre normalizado (`_consultor_key`): `key, nombre, feedback[]
  (máx 300, cruza concursos), perfil (texto destilado), perfil_fecha`.
- **precios** → blob único global (no keyed, no es por concurso/proyecto): `items[]
  ({categoria, item, unidad, precio}), fecha_actualizado, actualizado_por, nombre_archivo`.
  Tabla de precios referenciales PROMEDIO subida a mano por el revisor (NO es una copia
  oficial certificada por la CNR) — ver la sección "Verificación de precios contra tabla de
  referencia promedio" más abajo.

`database.py` lee/escribe cada colección completa en cada llamada (sin transacciones) — con
UNA excepción desde jul-2026: en PostgreSQL, los **proyectos** viven en una clave separada por
proyecto (`proyecto:{id}`), porque el blob único con el texto extraído de todos los documentos
de todos los proyectos crecía a varios MB y cada clic pagaba cargar+reescribir todo.
`db.migrar_proyectos()` (llamada al startup en main.py) migró el blob legacy `proyectos` a
claves separadas una única vez, idempotente. En modo JSON local se conserva el archivo único
de siempre. `get_proyectos()` en PG usa `SELECT ... WHERE key LIKE 'proyecto:%'` (una query).

---

## Flujo de análisis IA (`analyzer.py`) — núcleo `_analizar_grupo()`

El análisis documento-por-documento fue **eliminado**. Hoy todo pasa por `_analizar_grupo()`,
que revisa un GRUPO de documentos (un ítem del SEP) en UNA llamada a Sonnet 5. `analizar_item()`
es un envoltorio delgado sobre él.

1. **Selección de documentos** — el envoltorio filtra por `tipo_docs` del ítem. Coherencia
   global usa todos los documentos con texto.
2. **Texto vs imagen** — docs con `texto_extraido` van como texto; escaneados/planos (texto
   `< MIN_CHARS_TEXTO` = 300, o `__PDF_ESCANEADO__`) van por **visión** si el archivo físico
   existe (`render_pdf_as_images`, JPEG, tope global `MAX_IMG_EJE=10`). Coherencia NO usa visión.
3. **Presupuesto de caracteres** — `MAX_CHARS_EJE_TOTAL=45000` repartido EQUITATIVAMENTE entre
   los docs del grupo (`max_chars_total // len(docs_texto)`, luego `_truncar_inteligente` por
   documento). **Ampliado a 120.000** (`MAX_CHARS_POR_ITEM`, jul-2026) para los ítems densos en
   datos: `diseno_hidraulico` (incluye el agronómico), `diseno_fotovoltaico`, `presupuesto`,
   `presupuesto_electrico`, `coherencia`, `especificaciones_tecnicas` (este último agregado más
   tarde — ver el bug dedicado más abajo, el detonante ahí no es 2-3 archivos grandes sino MUCHOS
   documentos repartiéndose el mismo presupuesto) y `cubicaciones` (agregado jul-2026 junto con
   el ítem, ver "Ítem Cubicaciones agregado" más abajo — tabla de cantidades, igual de densa en
   datos que presupuesto) — el resto de los ítems sigue en 45.000.
4. **Manifiesto del expediente** — se inyecta la lista de TODOS los tipos de documento presentes,
   para que la IA detecte faltantes obligatorios ("Se sugiere declarar no admitido.").
5. **System cacheado** — `SYSTEM_PROMPT` (normativa) + bases del concurso, con
   `cache_control: ephemeral` (header beta de prompt caching).
6. **Aprendizaje** — si el concurso tiene `criterios_aprendidos` del grupo, se inyectan (compactos);
   si no, `_construir_bloque_feedback` mete ejemplos crudos. Además `_construir_bloque_consultor`
   inyecta el perfil/historial del consultor del proyecto.
7. **max_tokens** — `MAX_TOKENS_SONNET=12000` (Sonnet 5 gasta parte en *thinking*, ver bug abajo).
8. **Parser JSON** — dos intentos; el 2º cierra llaves/corchetes si se truncó. Si vuelve vacío,
   loguea `stop_reason` + preview.

`seleccionar_modelo`, `MAX_CHARS_POR_TIPO`, `MAX_PAGINAS_POR_TIPO`, `DOCS_FORZAR_*` siguen
definidos pero eran del flujo viejo; hoy el análisis por grupo usa siempre Sonnet 5.

### Tipos de documento (`TIPOS_DOC` / `TIPO_DOC_ORDEN` / `TIPO_DOC_LABELS`)
Plano ubicación · Identificación área riego · Análisis hidrológico · Prueba de bombeo ·
Diseño hidráulico · Diseño agronómico · Diseño fotovoltaico · Reporte Explorador Solar ·
Estudios complementarios · Especificaciones técnicas · Cronograma · Cubicaciones ·
Presupuesto obras · Presupuesto electrificación · Cotizaciones y Facturas · Cotizaciones ·
Declaración IVA · Planos tecnificación · Planos obras civiles · Memoria superficies ·
Estudio suelos · Evaluación Social MIDESO · Antecedentes legales · Lista beneficiarios · Otro.

---

## Criterio de análisis (SYSTEM_PROMPT en `analyzer.py`)

Tres preguntas guía antes de observar:
1. ¿El proyecto va a **funcionar** correctamente como sistema de riego?
2. ¿Los **precios** son razonables, sin sobreprecios?
3. ¿El **diseño** tiene lógica técnica y es proporcional a la escala?

- **Regla de oro:** ante la duda, NO observar. Máx ~10-15 obs por documento.
- Observaciones describen **solo incumplimientos** — nunca mencionan lo que sí cumple.
- **Notación chilena** reforzada en cada prompt: coma = decimal, punto = miles.
- Criterio de ingeniero: ¿puede construirse?, ¿ejecutable en terreno?, ¿precios de mercado?
- **Redacción de la observación (`texto`):** breve y directa (máx 2-3 líneas), sin relatar
  antecedentes largos. Cada obs mayor/menor cierra con una frase explícita:
  `"Debe aclarar."` (precisar/resolver ambigüedad), `"Debe justificar."` (falta fundamento
  técnico/normativo) o `"Se sugiere declarar no admitido."` (falta un documento obligatorio
  exigido por las bases). Las notas informativas no llevan cierre.
- **Documentos obligatorios:** `_analizar_grupo` inyecta un manifiesto de TODOS los tipos de
  documento presentes en el expediente para que la IA detecte faltantes obligatorios.
- **Observaciones agrupadas por ítem:** en `proyecto.html` y en la ficha, las obs se
  muestran bajo UN solo título por ítem (no un encabezado por observación). El
  agrupamiento se arma en `_render_proyecto()` / `ficha_revision()` y se pasa a la plantilla.
  **OJO Jinja:** la clave de la lista de observaciones dentro de cada grupo es `obs`
  (`grupo.obs`), NO `items` — `grupo.items` colisiona con el método `dict.items()` y rompe
  el render en runtime (bug ya sufrido). Nunca usar `items` como nombre de clave de grupo.

## Páginas del proyecto (no pestañas) — navegación arriba

`proyecto.html` es **una sola plantilla** que renderiza 3 páginas según la variable `pagina`,
con una barra de navegación arriba (`.proj-nav`/`.proj-tab`). Son URLs reales (navegación de
página completa, no toggle JS). El helper `_render_proyecto(request, id, pagina)` arma el
contexto; hay una ruta GET por página:
- `/proyecto/{id}` → redirige a `/resumen` (al abrir un proyecto se entra al Resumen).
- `/proyecto/{id}/resumen` → ficha-formulario (ver sección Resumen).
- `/proyecto/{id}/documentos` → subida + gestión + tabla de documentos.
- `/proyecto/{id}/items` → 19 ítems SEP (`ITEMS_SEP`/`ITEMS_ORDEN`) + chat + obs de ítem.

Dos páginas más, `/proyecto/{id}/calculos` (Chequeo de Cálculos) y `/proyecto/{id}/respuestas`
(Respuestas del consultor / subsanación), tienen su propia plantilla y ruta, fuera de
`_render_proyecto()` — ver las secciones dedicadas más abajo.

Núcleo de análisis en `_analizar_grupo()`; `analizar_item()` es su envoltorio. Obs de ítem:
`obs.item`/`obs.item_nombre`. Ruta de análisis: `POST /proyecto/{id}/revisar-item/{key}`.
Avance en `proyecto["items_revisados"]`. Limpieza: `POST /proyecto/{id}/limpiar-items` (borra
obs de ítem + items_revisados + item_chats). Los redirects de cada acción vuelven a su página.

**Revisión por EJES TEMÁTICOS eliminada (jul-2026):** existió como método alternativo que
convivía con Ítems SEP. Se eliminó por completo a pedido del usuario — detalle completo del
cambio (qué se portó, qué se preservó, compatibilidad con datos históricos) en el changelog
"Revisión por Ejes eliminada por completo" dentro de la sección "Revisión por ÍTEMS DEL SEP",
más abajo.

**Grupos de observaciones desplegables (`<details>`):** en `bloque_observaciones()`/
`bloque_notas()` (proyecto.html), cada grupo (ítem) es un `<details>` — evita tener que bajar
cada vez más al ir sumando revisiones. Se abre automáticamente el grupo recién analizado
(`item_ok`, el query param del redirect) o si no hay ninguno en la URL, el más reciente por
fecha (`item_reciente`, calculado en `_render_proyecto()` con `max(revisados.items(),
key=fecha)`); el resto queda contraído pero expandible a mano. El grupo se identifica por
`grupo.key` (item_key), agregado en `_agrupar()`.

**Orden de secciones en la página Ítems SEP — "Debatir con la IA" DESPUÉS de Observaciones/Notas
(jul-2026):** a pedido del usuario, por practicidad de su flujo real: abre un ítem, revisa sus
documentos y observaciones, y solo a veces necesita discutirlo con la IA — con el chat primero
(orden original) tenía que bajar de más en cada vuelta para llegar a las observaciones. Se
invirtió el orden en `proyecto.html` (página `/proyecto/{id}/items`): ahora
`bloque_observaciones()` y `bloque_notas()` van primero, `bloque_chat()` después, y
`bloque_cumplimiento()` al final (sin cambios). Es solo un reordenamiento de las mismas 4 llamadas
a macro, con los mismos argumentos — no cambió nada del contenido ni del comportamiento de cada
bloque (anclas `#chat-item-...`, auto-apertura por `item_ok`, etc., siguen funcionando igual, no
dependen del orden en el DOM).

**Bug resuelto — aprobar/descartar una observación cerraba el ítem y saltaba a otro (jul-2026):**
las rutas `POST /proyecto/{id}/observacion/{obs_id}/estado` (aprobar/descartar/pendiente) y
`.../eliminar` (`actualizar_observacion`/`eliminar_observacion`, main.py) redirigían a
`/proyecto/{id}/items` a secas, sin `item_ok`. Como `abrir_item = item_ok or item_reciente`
(ver arriba), sin `item_ok` el `<details>` que se auto-abre pasaba a ser `item_reciente` (el
ítem más recientemente ANALIZADO por fecha, no el que el revisor tenía abierto) — el ítem en el
que estaba trabajando se colapsaba y la página "saltaba" a otro. Arreglado: ambas rutas ahora
capturan `item_key = obs.get("item")` ANTES de aplicar el cambio y redirigen con
`?item_ok={item_key}#item-{item_key}` (mismo patrón que `revisar_item()`), así el mismo ítem
queda abierto. De paso se le agregó `id="item-{{ grupo.key }}"` (`bloque_observaciones`) /
`id="item-nota-{{ grupo.key }}"` (`bloque_notas`, prefijo distinto para no duplicar id cuando un
ítem tiene ambos tipos) a los `<details>` — el ancla `#item-...` no apuntaba a nada antes de
esto (no rompía nada, pero tampoco hacía scroll). Si `obs.get("item")` es `None` (observación
histórica de Ejes, sin `item`/`item_nombre`), cae al comportamiento anterior sin `item_ok`.

**Mensaje de cumplimiento cuando no hay observaciones:** si un ítem fue revisado y no generó
ninguna observación ni nota, antes no aparecía nada — ahora `bloque_cumplimiento()` muestra una
tarjeta verde "Cumple con la normativa" listando esos ítems (calculado en `_render_proyecto()`:
`items_cumplen`, filtrando `revisados[key].n_obs==0 and n_notas==0`).

**Ver qué archivos reales se usaron en cada análisis:** cada tarjeta de ítem ya revisado tiene
un `<details>` "Ver los N archivos usados en este análisis" con el nombre real de cada archivo
(`nombre_original`, no solo el tipo/label) — para que el revisor pueda comprobar que la
asignación de documentos a cada ítem fue correcta. Se guarda `docs_incluidos` completo (`{id,
nombre, label}` por documento, devuelto por `_analizar_grupo()`). La plantilla soporta ambos
formatos (`{% if d is mapping %}`) para no romper con proyectos que ya tenían el formato viejo
(lista de strings) guardado antes de ese cambio.
**Cada archivo del listado es un link al documento (jul-2026):** el nombre de archivo en ese
`<details>` ahora es un `<a href="/proyecto/{id}/documento/{doc_id}/ver" target="_blank">` —
misma ruta `ver_documento()` que ya usaba la página Documentos, sin lógica nueva en el backend.
Solo aplica si `d is mapping and d.id` (formato nuevo con id); el formato legado (string, sin id)
sigue mostrándose como texto plano porque no hay id para armar el link.
**Si un ítem "solo declara 1" documento existiendo 2 clasificados con ese tipo_doc:** revisar
en la página Documentos si el que falta tiene el indicador rojo "necesita resubir" — un
documento escaneado/con poco texto cuyo archivo físico ya no existe (post-deploy) se descarta
en silencio en `_analizar_grupo` (ni texto ni imagen disponible). Solución: resubirlo.

## Resumen del proyecto (página, formulario)

Ficha tipo formulario con los datos mínimos del proyecto (`RESUMEN_SECCIONES` en analyzer.py:
identificación, legal, predios, DAA, uso de suelo, obras, cultivo, características de obras).
Campos `text` / `textarea` / `sino` (select Sí/No). Se guarda en `proyecto["resumen"]` (dict
key→valor). Botón **Autocompletar con IA** → `resumir_proyecto()` (analyzer) lee los documentos
y devuelve JSON con lo que encuentra (no inventa; "" si no consta); en el backend solo rellena
campos VACÍOS (no pisa lo que el revisor escribió). Campos con `auto` (código, postulante,
nombre) se pre-rellenan desde el propio proyecto si están vacíos. Rutas:
`POST /proyecto/{id}/resumen` (guardar) y `POST /proyecto/{id}/resumen/autocompletar`.
`nombre_proyecto` es `tipo: "textarea"` (no "text") — un `<input>` de una línea no muestra
nombres de proyecto largos completos, había que hacer scroll dentro del campo.

**Campo "Características obras" — resumen en prosa autocompletado por IA (implementado,
jul-2026):** primer campo de la sección "Características de obras" (antes de Volumen embalsado,
FV, N° placas, etc.), `textarea` de tope 300 caracteres donde la IA explica de qué se trata el
proyecto (qué construye/instala y para qué), no una lista de datos sueltos. Se agregó un
mecanismo GENERALIZABLE en `RESUMEN_SECCIONES` (antes solo existía el caso especial `tipo:
"sino"` para Sí/No): cualquier campo puede llevar `maxlen` (int) + `resumen_ia` (instrucción de
estilo/contenido para la IA) — `resumir_proyecto()` arma `campos_lista` agregando
`(máx {maxlen} caracteres — {resumen_ia})` a la línea de ese campo en el prompt, igual que ya
hacía con `(responde "Sí" o "No")`. El límite de 300 se refuerza también en la UI
(`maxlength="{{ campo.maxlen }}"` en el `<textarea>` de `proyecto.html`, condicional a que el
campo declare `maxlen`) para que una edición manual del revisor tampoco pueda superarlo. Sirve
de patrón reutilizable para futuros campos de resumen con restricción de longitud/estilo, sin
tocar la lógica de `resumir_proyecto()` de nuevo.

**Campos de "3. Predios" y "5. Uso actual del suelo" — aclarados y ampliados (jul-2026):** a
pedido del usuario, insumo directo para los ítems "Memoria de cálculo de superficies" y
"Estudio de suelos":
- `clase` renombrado de "Clase" a **"Clase declarada en SEP"** — evita confundirlo con el campo
  siguiente.
- Campo nuevo **`superficie_clase_sep`** ("Superficie (SEP)") en "3. Predios", justo después de
  `clase` — la superficie declarada en el SEP POR esa clase de uso de suelo (no la superficie
  predial total, que ya tiene su propio campo `superficie_predial` al inicio de la sección).
- `uso_actual_suelo` renombrado de "Uso actual del suelo (revisar Rol)" a **"Uso Actual Suelo
  (SEP)"** — el usuario aclaró que este campo NO es la clase de uso de suelo (clasificación,
  campo `clase` de arriba) sino el CULTIVO/uso existente actualmente en el predio; el label
  anterior ("revisar Rol") inducía a confundirlo con la clasificación de uso de suelo del Rol,
  que es otro dato — de ahí la confusión que reportó el usuario.
- `superficie_predial` renombrado de "Superficie" a **"Superficie Cert. Avalúo"** — deja
  explícito que ese dato sale del Certificado de Avalúo Fiscal del predio (superficie predial
  total), distinto de `superficie_clase_sep` ("Superficie (SEP)", ver abajo).
- **Fila combinada en el Informe Resumen impreso:** para que `clase` + `superficie_clase_sep`
  no sigan agregando altura al informe (formulario ya bastante largo), se imprimen en LA MISMA
  fila de la tabla en vez de una fila por campo. Mecanismo GENERALIZABLE nuevo en
  `RESUMEN_SECCIONES` (mismo espíritu que `maxlen`/`resumen_ia`): cualquier campo puede llevar
  `"linea_con": "otro_key"` para indicar que, en `informe_resumen.html`, se imprime junto al
  campo referenciado en una sola fila de 4 celdas (label/valor/label/valor) en vez de 2 —
  `clase` es hoy el único campo que lo usa (`"linea_con": "superficie_clase_sep"`). El loop de
  `informe_resumen.html` calcula `combinados` (los `linea_con` de la sección) para saltarse el
  campo ya combinado como fila propia, y les agrega `colspan="3"` a las filas normales de esa
  misma sección para que el total de columnas cuadre con la fila de 4 celdas. **No afecta el
  formulario de edición** (`proyecto.html`, página Resumen) — ahí cada campo sigue en su propia
  línea como siempre, el mecanismo `linea_con` solo lo lee el informe impreso.

**Campo "Costo total (UF)" en Identificación (implementado, jul-2026):** a pedido del usuario,
campo nuevo `costo_total_uf` (tipo `text`, sin `auto` ni `maxlen`) al final de la sección
"Identificación" de `RESUMEN_SECCIONES` — el monto total del proyecto, en UF. Al ser puramente
declarativo del mecanismo ya genérico de `RESUMEN_SECCIONES` (documentado en el resto de esta
sección), no requirió tocar `main.py` ni las plantillas: aparece solo en el formulario editable
(`proyecto.html`, página Resumen), en el Informe Resumen impreso, y queda disponible para el
autocompletar con IA y para `_construir_bloque_resumen()` (se inyecta como contexto en todo
análisis de ítem, ver la entrada siguiente) — los tres puntos iteran `RESUMEN_SECCIONES` sin
conocer las claves de antemano. No lleva `resumen_ia` porque no hace falta una instrucción de
estilo especial (a diferencia de "Características obras") — la IA ya interpreta "UF" del label.
**Combinado con "Código proyecto" en el informe impreso (jul-2026):** a pedido del usuario, para
no seguir sumando altura al informe — mismo mecanismo `"linea_con"` ya usado por `clase` +
`superficie_clase_sep` en "3. Predios" (ver esa entrada más arriba), acá aplicado a `codigo`
(`"linea_con": "costo_total_uf"`). Solo afecta `informe_resumen.html` — el formulario editable
sigue con cada campo en su propia línea, sin cambios.

**El Resumen se inyecta como contexto en TODO análisis de ítem (implementado, jul-2026):** bug
real reportado por el usuario — en "Prueba de bombeo" la IA observaba que faltaba la inscripción
del derecho de agua, pese a que el Resumen del proyecto ya declaraba "No tiene derechos de agua
inscritos" (campo `daa`). Causa raíz: ningún análisis de ítem recibía `proyecto["resumen"]` como
contexto — cada ítem solo veía sus propios documentos, a ciegas de lo que el revisor ya había
confirmado en el formulario, así que asumía incumplimientos por ausencia sin poder cruzarlos.
Solución GENERALIZABLE (no un parche puntual para este caso): `_construir_bloque_resumen(resumen)`
(analyzer.py) arma un bloque con los campos no vacíos de `RESUMEN_SECCIONES` — etiquetado
explícitamente "YA VALIDADO por el revisor humano, no observes su ausencia; si un documento lo
CONTRADICE sí obsérvalo" — y se inyecta en **todo** `analizar_item()` (parámetro `resumen`,
wireado desde `revisar_item()` en main.py con `proyecto.get("resumen", {})`). Va en el prompt
por-llamada (NO en los bloques `system_con_cache`), porque a diferencia de las bases del concurso
(compartidas entre proyectos) el Resumen es específico de CADA proyecto — mezclarlo en el system
cacheado rompería la reutilización de caché entre proyectos del mismo concurso. Al ser genérico
por diseño, de paso corrige el mismo patrón de falso positivo con cualquier otro campo del
Resumen (Servidumbres, INDAP, uso de suelo, etc.), no solo con derechos de agua.
**Costo:** despreciable — el Resumen son ~25 campos cortos (tope 500 caracteres cada uno,
`MAX_CHARS_CAMPO_RESUMEN`), nada comparable a los 45.000–120.000 caracteres de los documentos.

**Checklist de "Pruebas de Bombeo" — aclarado el alcance (jul-2026):** junto con el bug de
arriba, el usuario corrigió una primera hipótesis mía: NO es cierto que "si el agua está
inscrita no se requiere prueba de bombeo" — varias bases la exigen igual, con derechos inscritos
o no, para dar certeza técnica del caudal. Por eso el fix NO fue una regla de "cuándo se
requiere" (sería falsa en algunos concursos), sino aclarar el ALCANCE del ítem: verifica SOLO
aspectos técnicos (caudal, nivel dinámico, eficiencia del pozo) y NO debe observar el estado
legal/inscripción del derecho de agua — eso es de otro ítem (Antecedentes legales). Si el
expediente presenta la prueba, se revisa por sus méritos técnicos sin cuestionar si correspondía
exigirla o no.

**Botón "Ver en Google Maps" junto a Huso (implementado, jul-2026):** el Resumen guarda un punto
en `coord_e`, `coord_n`, `coord_h` (Este/Norte/Huso). **El formato de esos 3 campos varía
mucho** — normalmente los llena el botón "Autocompletar con IA" copiando tal cual lo que
encontró en el documento del consultor, y cada consultor/topógrafo escribe distinto: UTM WGS84
(la mayoría), lat/long decimal, o grados/minutos/segundos (DMS). `_parse_coord()` (main.py)
intenta interpretar cualquiera de los tres:
1. **DMS** (`_parse_coord_dms`) — solo se activa con símbolos ° ' " o con 2-3 números separados
   ESPECÍFICAMENTE por espacios con letra de hemisferio opcional al final (ej. `33°26'43"S`,
   `33 26 43 S`, `-33 26 43`) — deliberadamente exige espacios, no puntos, para no confundirse
   con una coordenada UTM en notación chilena de miles (`6.294.127` también tiene varios grupos
   de dígitos, pero separados por puntos, no espacios).
2. **Número simple** (`_parse_coord_numero`, UTM o grado decimal) — mismo problema de notación
   que los precios: si hay coma, es notación chilena completa (punto=miles, coma=decimal, igual
   que `_parse_precio` en extractor.py); si no hay coma pero el número queda dividido en grupos
   de EXACTAMENTE 3 dígitos tras cada punto (ej. `349.876` o `6.294.127`), son separadores de
   miles y se eliminan; cualquier otro patrón de un solo punto se trata como decimal (ej.
   `349876.32` o `-70.6158` quedan intactos). Si el número simple trae una letra de hemisferio
   suelta sin patrón DMS completo (ej. `70.6158 O`), `_parse_coord` igual le aplica el signo.
`_mapa_url_resumen()` decide qué es cada número YA PARSEADO por su magnitud (no por el
formato original): si Este/Norte caen dentro de ±180/±90, son longitud/latitud directas (sin
necesidad de Huso ni conversión); si no, se tratan como UTM — ahí sí exige un Huso válido y que
Este/Norte caigan en un rango UTM plausible (100.000–900.000 / 1.000.000–10.000.000), y se
convierte con `geo.py` (módulo nuevo, función pura sin dependencias, fórmula estándar de Snyder
sobre el elipsoide WGS84 — datum WGS84/SIRGAS-Chile y hemisferio sur). Si el parseo da un
número fuera de rango en cualquiera de los dos casos, no se muestra el botón en vez de ubicar
un pin en un lugar disparatado. El link usa el formato clásico de Google Maps
`https://maps.google.com/maps?q=LAT,LON(ETIQUETA)`, que ubica un pin en las coordenadas exactas
con el código del proyecto como etiqueta (a diferencia del formato `search/?api=1&query=...`
más nuevo, que no permite una etiqueta custom en un punto arbitrario). Se calcula en
`_render_proyecto()` y se pasa como `mapa_url` (None si falta algún dato o no se puede
interpretar). En la plantilla, el botón (`btn btn-outline btn-sm`, no un link de texto) aparece
junto a la etiqueta "Huso (H)" en la página Resumen — solo visible si `mapa_url` existe, se abre
en pestaña nueva.
**Alcance:** cubre los 3 formatos que reportó el usuario como los más comunes. Formatos más
exóticos (otros datums declarados explícitamente, coordenadas con separadores no estándar)
pueden seguir sin interpretarse — en ese caso simplemente no aparece el botón, nunca se
adivina ni se muestra un pin en un lugar incorrecto.

---

## Funcionalidades implementadas ✅

- Subida PDF/Word/Excel/ZIP → extracción → clasificación por anexo
- **Proyecto en 3 páginas** (Resumen / Documentos / Revisión por Ítems SEP), navegación arriba
  — ver sección "Páginas del proyecto", más una 5ª página aparte "Chequeo de Cálculos".
- **Revisión por 19 ÍTEMS del SEP** (único método vigente — el método por Ejes se eliminó, ver
  sección "Páginas del proyecto"). El análisis documento-por-documento fue eliminado de raíz.
- **Resumen del proyecto** tipo formulario, autocompletable con IA y editable (campos Sí/No).
- **Limpieza** de la revisión por ítems (`limpiar-items`).
- **Aprendizaje**: por ítem (criterios destilados del feedback) y por CONSULTOR (perfil que
  cruza proyectos/concursos). Se consolida desde `/admin/concursos/{id}`.
- **Normativa de tecnificación** destilada (ITT-01 a ITT-04) guía cada análisis.
- Bases del concurso (admin `/admin/concursos`): subir PDF → extrae texto → se cachea
- Chat de refinamiento por ÍTEM (AJAX, sin recargar) — la IA puede modificar la
  observación (descartar/reclasificar a nota/editar) directamente desde la conversación
- Consulta libre al expediente
- Dark mode automático 19:00–07:00 con toggle manual (localStorage)
  **Fix de destello blanco al navegar (jul-2026):** el cálculo de si toca modo oscuro vivía en
  un `<script>` al final del `<body>` — con navegación de página completa (sin SPA), cada
  cambio de página pintaba primero en claro y recién al final aplicaba `dark-mode`, un destello
  molesto reportado por el usuario (más notorio ahora que la navegación entre páginas del
  proyecto es más rápida, ver la separación del texto extraído del blob del proyecto más
  arriba). Se movió el cálculo (localStorage + hora automática) a un `<script>` sincrónico al
  inicio del `<head>`, antes de cualquier `<link>`/`<style>` — corre y aplica la clase
  `dark-mode` al `<html>` antes de que el navegador pinte nada. El script del final del `<body>`
  quedó solo con lo que sí necesita el DOM ya cargado: actualizar el ícono sol/luna y el
  `toggleModo()` manual.
- **Estados del proyecto (6, jul-2026):** En revisión · Pendiente · Observado · Con respuesta
  Observaciones · Aprobado Técnicamente · Rechazado — única fuente de verdad: `ESTADOS_PROYECTO`
  (lista, define también el orden del selector) + `ESTADOS_PROYECTO_BADGE` (clase `badge-*` para
  el color) + `ESTADOS_PROYECTO_COLOR_SOLIDO` (hex, para el botón/opciones del selector), las 3 en
  main.py. Se retiró **"Revisado"** (el usuario lo consideró redundante con el resto de la
  clasificación) y se agregó **"Con respuesta Observaciones"** (el consultor ya respondió, en
  línea con la página Respuestas/subsanación). `cambiar_estado_proyecto()` valida contra
  `ESTADOS_PROYECTO` directamente (antes era un `set` hardcodeado aparte, quedaba fácil que se
  desincronizara del selector). **Colores** (mismo criterio en el badge del dashboard y en el
  badge/selector del encabezado del proyecto — filtro Jinja `estado_badge`, registrado junto a
  `fecha`/`fecha_hora`): reutiliza las clases `badge-*` YA existentes en `base.html` en vez de CSS
  nuevo — En revisión → `badge-estado` (celeste), Observado → `badge-menor` (amarillo), Con
  respuesta Observaciones → `badge-legal` (morado claro), Aprobado Técnicamente → `badge-tecnica`
  (verde), Rechazado → `badge-mayor` (rojo). Un valor legado que ya no está en la lista (ej.
  "Revisado" en un proyecto viejo) cae al fallback neutro `badge-estado` en vez de romper — el
  estado guardado en un proyecto antiguo no se migra, solo deja de poder volver a asignarse desde
  el selector. (El estado "Aprobado Técnicamente" se agregó originalmente junto con la
  subsanación — ver sección dedicada más abajo.)
  **"Pendiente" agregado (jul-2026):** a pedido del usuario, para proyectos que empezó a revisar
  pero dejó a medio camino por atender otro más urgente — necesita un color BIEN DISTINTO de los
  demás para no perderlo de vista en el dashboard. Como los 5 colores/badges existentes ya
  estaban todos tomados por los otros 5 estados, se creó una clase nueva `badge-pendiente`
  (rosa/magenta — `#ffe3f1` fondo, `#c2185b` texto, en `base.html`, mismo patrón de las demás
  `.badge-*`) en vez de reutilizar una — es el único estado de los 6 que no comparte clase con
  ningún otro. Insertado justo después de "En revisión" en `ESTADOS_PROYECTO` (segunda posición,
  define el orden del selector) por ser conceptualmente un sub-estado de ese — un proyecto que
  ya se empezó a trabajar, no uno nuevo sin tocar.
  **Bug de z-index resuelto (jul-2026):** el menú desplegable del selector (`#menu-estado`)
  quedaba tapado detrás de las pestañas "Chequeo de Cálculos"/"Respuestas" — causa: el selector
  genérico `nav { position:sticky; z-index:100; }` de `base.html` (pensado para la barra
  superior del sitio) también alcanza a `<nav class="proj-nav">` (la barra de pestañas del
  proyecto), porque sigue siendo un `<nav>`. Se subió el z-index del menú a `200` (por encima
  de 100) en vez de tocar el selector genérico de `base.html`, para no arriesgar otras páginas.
- **Dashboard — columna "Revisión" eliminada, botón Eliminar como "×" (jul-2026):** a pedido
  del usuario, para dar más espacio al resto de la información de la tabla. Se quitó la
  columna con el badge Técnica/Legal (ya no aporta nada — la app solo hace revisión técnica,
  ver "Solo revisión técnica" más abajo) y `db.get_proyectos_ligero()` en `dashboard()` ya no
  pide el campo `tipo_revision` (un campo menos en la proyección liviana). El botón "Eliminar"
  de cada fila pasó a mostrar solo "×" (con `title="Eliminar proyecto"` para accesibilidad) —
  mismo `confirm()` de siempre, solo cambia el texto visible.
  **Separado de "Abrir" (jul-2026):** al quedar tan angosto, el botón "×" terminó muy pegado a
  "Abrir" — fácil de apretar por error. Se le agregó `margin-left:1.5rem` al form que lo
  contiene para separarlo con claridad.
  **Columna "Consultor" agregada (jul-2026):** a pedido del usuario, entre Postulante y Estado.
  `dashboard()` agrega `"resumen"` a la proyección liviana (`db.get_proyectos_ligero`) — se pide
  COMPLETO (no campo por campo) porque es chico (~25 campos cortos, tope 500 caracteres c/u,
  nada comparable al texto de los documentos que esa función existe para evitar cargar) — y
  calcula `p["consultor"] = (p.get("resumen") or {}).get("consultor", "").strip()` por cada
  proyecto antes de pasarlo a la plantilla (mismo dato que ya usa `_consultor_de_proyecto()` en
  el resto de la app). Muestra "—" si el campo está vacío o el proyecto es legado sin `resumen`.
  **Columna "N°" — numeración por antigüedad (jul-2026):** a pedido del usuario, primera columna
  de la tabla. NO cambia el orden de las filas (se consultó explícitamente y el usuario prefirió
  mantener los proyectos más recientes arriba, el orden de siempre) — solo numera cada proyecto
  según su antigüedad relativa (el más antiguo = 1), como referencia estable independiente del
  orden visual. `dashboard()` ordena una copia de `proyectos` por `fecha_creacion` ascendente
  para asignar el número (`numero_por_id`), y lo aplica sobre la lista real (que sigue en su
  orden descendente de siempre) — el número más alto queda arriba, junto al proyecto más
  reciente. Un proyecto legado sin `fecha_creacion` (cadena vacía) ordena como el más antiguo,
  sin romper.
- Documentos ordenados por tipo · indicador de cuáles resubir tras un deploy
- **Ficha de revisión** (`/proyecto/{id}/ficha`): HTML imprimible + descargar PDF
  (html2pdf.js), obs agrupadas por ítem, sin firmas ni "R)"
  **Sin badges de Mayor/Menor ni de categoría por observación (jul-2026):** el usuario pidió
  quitarlos porque el SEP no tiene esa categorización — se eliminaron los `<span class="badge
  badge-{{ obs.severidad }}">`/`badge-{{ obs.categoria }}"` de cada ítem de observación (y el
  CSS `.badge*` que quedó sin uso). El resumen de arriba ("Resumen observaciones aprobadas:
  Mayor: X · Menor: Y") NO se tocó — es una ayuda interna para juzgar admisibilidad, no un
  rótulo que se copie punto por punto al SEP, que es lo que pidió eliminar el usuario.
  **Margen izquierdo +0,5cm para perforar y archivar (jul-2026):** mismo bug de doble margen ya
  resuelto antes en `informe_resumen.html` (ver esa entrada más abajo) — `ficha.html` es el
  template MÁS ANTIGUO con ese patrón (standalone, Imprimir/Descargar PDF con html2pdf), y no
  tenía el fix. Aplicado igual: `@page { margin: 0; }` + `padding: 1.5cm 1.5cm 2cm 2cm` (el
  cambio real: left 1,5→2cm, el resto intacto) como ÚNICA fuente de margen en los dos caminos —
  se quitó el `body { padding: 0; }` que tenía `@media print` (dejaba el margen nativo del
  navegador, no controlado) y se cambió `margin: [10,10,10,10]` a `margin: 0` en el `opt` de
  `descargarPDF()` (sumaba con el padding del body, doblando el margen en el PDF descargado).
  **Margen superior desde la 2ª hoja (jul-2026):** mismo síntoma que en `informe_resumen.html`
  (título/texto pegado arriba en las hojas siguientes a la 1ª) pero con una diferencia clave: en
  `ficha.html` los saltos de página son NATURALES, no forzados por una clase `.salto-pagina` en
  un elemento fijo — el N° de hojas depende de cuántas observaciones tenga el proyecto (2 o 3
  hojas típicamente), así que no hay un único elemento al que agregarle `padding-top` como se
  hizo en el otro informe. Solución general para cualquier cantidad de hojas: `@page` pasó de
  `margin: 0` a `margin: 0.5cm 0 0 0` — a diferencia del padding del body (que solo empuja el
  inicio del flujo en la primera hoja), el margen de `@page` lo repite el navegador en CADA hoja
  automáticamente, así que cubre la 2ª, 3ª o las que hagan falta sin depender de dónde caiga el
  corte. Mismo criterio en "Descargar PDF": el `opt.margin` de html2pdf pasó de `0` a
  `[5, 0, 0, 0]` (formato `[top, left, bottom, right]` en mm) — html2pdf también repite ese
  margen en cada página del PDF generado.
  **Corrección — la 1ª hoja NO debía tocarse (jul-2026):** la primera versión de este fix dejaba
  que la 1ª hoja también ganara el medio centímetro extra (efecto secundario asumido por
  analogía con `informe_resumen.html`, donde sí se había aceptado) — pero el usuario aclaró que
  acá, igual que allá, la 1ª hoja YA estaba bien y no debía cambiar; solo faltaba margen desde la
  2ª en adelante. Como `@page margin` y `opt.margin` de html2pdf se aplican PAREJO a todas las
  páginas (no hay forma nativa de excluir "solo la primera" con `opt.margin` de html2pdf, y
  `@page :first` para excluirla en impresión nativa tiene soporte inconsistente entre navegadores
  — no se usó por eso), la solución fue restarle a la 1ª hoja, por JS, el mismo 0,5cm que
  `@page`/html2pdf le suman a todas: se agregó la clase `body.imprimiendo { padding-top: 1cm; }`
  (dentro de `@media print`, así no afecta la pantalla) que se activa/desactiva con los eventos
  nativos `beforeprint`/`afterprint` para el camino de Imprimir — la 1ª hoja queda en 1cm (body)
  + 0,5cm (`@page`) = 1,5cm de siempre, y las hojas 2+ (que no heredan el padding del body) en
  0 + 0,5cm = el margen nuevo. Para "Descargar PDF", como html2canvas no dispara `@media print`
  de forma confiable (mismo motivo documentado para la sección Notas de `informe_resumen.html`),
  `descargarPDF()` hace el mismo ajuste directo por JS (`document.body.style.paddingTop = '1cm'`
  antes de llamar a html2pdf, restaurado a `''` en el `.then()`) en vez de depender de la clase.
- **Informe Resumen** (`/proyecto/{id}/resumen/informe`, jul-2026): versión imprimible de la
  página Resumen (`templates/informe_resumen.html`, mismo patrón standalone que `ficha.html` —
  no extiende `base.html`, botones Imprimir/Descargar PDF con html2pdf.js). Encabezado con
  "{código del proyecto} — {sistema(s) de riego}" (`_sistemas_riego_proyecto()` en main.py, lee
  `verificacion_calculos["agronomico"]` con los mismos helpers multi-sistema del Chequeo de
  Cálculos — con 2 sistemas los une "Goteo + Aspersión"; sin ninguno declarado, "No
  especificado"). Todas las secciones/campos del Resumen en solo lectura (tablas label:valor,
  "—" si está vacío). Sección **"Notas"** al final — SOLO aparece en la versión impresa/PDF
  (`display:none` en pantalla, `@media print { display:block }`; en `descargarPDF()` se fuerza
  `display:block` a mano porque html2canvas no dispara `@media print` de forma confiable) — un
  recuadro con líneas en blanco para que el revisor anote a mano sobre el papel, nunca se
  guarda ni se envía al backend. Botón "Imprimir informe" (`target="_blank"`) en la página
  Resumen, mismo patrón que el botón "Generar Ficha de Revisión" de la página Ítems SEP.
  **Ajustado tras probarlo (jul-2026):** 24 líneas en vez de 6 (a pedido del usuario, en dos
  rondas: primero triplicado a 18, después subido a 24 al ver que sobraba espacio en la hoja) y
  `padding-left` del `body` a 2cm (vs. 1,5cm del resto) tanto en la regla base como dentro de
  `@media print` — deja margen para perforar y archivar. **Bug encontrado y corregido en la
  primera vuelta: el margen quedaba de 3,8cm en vez de los 2,8cm pedidos** — la causa era que
  `descargarPDF()` tenía su PROPIO margen (`margin: [10,10,10,10]` en el `opt` de html2pdf, 10mm
  = 1cm) que se sumaba al `padding` del CSS (2,8 + 1 = 3,8). Se corrigió por partida doble: (1)
  `margin: 0` en el `opt` de html2pdf, para que el padding del `body` sea la ÚNICA fuente de
  margen en el PDF descargado (recordar: html2canvas usa el padding de la regla BASE, no el de
  `@media print`, mismo motivo por el que la sección Notas se fuerza a mano ahí); (2) `@page {
  margin: 0; }` agregado al inicio del `<style>`, para que `window.print()` nativo tampoco sume
  el margen de impresión propio del navegador — el `padding` del `body` dentro de `@media print`
  queda como única fuente también en ese camino. Verificado midiendo el PDF resultante con
  PyMuPDF (posición x mínima del texto): exactamente 2,0cm en el camino de impresión nativa; el
  camino de html2pdf no se pudo probar en este entorno (el CDN de html2pdf.js está bloqueado por
  la red del sandbox — no es un problema de la app, es la misma librería que ya usa `ficha.html`
  en producción sin problemas) pero la lógica es la misma (padding base + margin:0 = 2cm exactos,
  sin doble suma) y quedó verificado indirectamente confirmando que el `padding-left` de la regla
  BASE (la que usa html2canvas) es exactamente 2cm.
  **Ajuste posterior con datos reales (jul-2026):** 24→32 líneas de Notas (a pedido del usuario,
  volvió a quedar corto tras usarlo con proyectos reales del 202-2026) — con 32 el documento se
  corría a una 3ª hoja, así que se bajó a 28 (en prueba, el usuario puede seguir ajustando el
  número exacto). Además, "Características
  de obras" (última sección del Resumen) quedaba cortada a mitad entre la primera y la segunda
  hoja al imprimir — se le agregó la clase `.salto-pagina` (`page-break-before: always; break-
  before: page;`) a su `.titulo-seccion` para forzar que arranque siempre en hoja nueva. La regla
  se dejó FUERA de `@media print` a propósito (sin efecto visual en pantalla, pero necesaria para
  que el modo `pagebreak: {mode: ['css', ...]}` de html2pdf —usado en "Descargar PDF"— la
  respete; si quedara solo dentro de `@media print`, html2canvas no la vería, mismo motivo por el
  que la sección Notas se fuerza a mano vía JS en vez de depender de `@media print`).
  **Ajuste 28→26 líneas (jul-2026):** al agregar el campo "Características obras" (ver sección
  "Resumen del proyecto" más arriba) se le restaron 2 líneas a Notas para darle espacio en la
  hoja al contenido nuevo, a pedido explícito del usuario.
  **Margen superior de la 2ª hoja (jul-2026):** el usuario reportó que el título de
  "Características de obras" (que arranca la 2ª hoja gracias a `.salto-pagina`) quedaba pegado
  arriba del todo, con parte del texto cortado — el padding del `body` NO se repite en cada
  hoja impresa (solo empuja el inicio del flujo en la 1ª), así que una hoja que arranca por un
  salto de página explícito no hereda ningún margen superior. Se agregó `padding-top: 0.5cm`
  directo a la regla `.salto-pagina` (no a `@page`, que sigue en `margin: 0` a propósito, ver
  nota del margen izquierdo) — al estar DENTRO del elemento que arranca la hoja nueva, el
  padding se renderiza como espacio en blanco antes del título tanto en impresión nativa
  (`window.print()`) como en el PDF descargado (html2canvas capta el padding porque es parte
  del layout real del DOM, a diferencia de un margen `@page` que no ve).
- Ver documento: si el archivo físico no existe (post-deploy), muestra el texto extraído
- **Verificación de precios** en Presupuesto/Presupuesto electrificación contra una tabla de
  precios referenciales PROMEDIO subida a mano (`/admin/precios`, no oficial de la CNR) —
  detecta sobreprecio y subvaluación. Botón "Precios referenciales CNR ↗" al dashboard oficial
  en las tarjetas de esos ítems (consulta manual — ver sección dedicada más abajo).
- **Instalable como PWA** (jul-2026): `static/manifest.json` + `static/sw.js` (service worker
  mínimo, sin caché — solo existe para que el navegador ofrezca "Instalar app") + íconos en
  `static/icons/` (192/512/apple-touch/favicons), generados desde una imagen que subió el
  usuario. Enlazados en el `<head>` de `base.html` y `login.html` (este último NO extiende
  `base.html`, tiene su propio `<head>` — hay que mantener el manifest/íconos/SW duplicados
  ahí también si se edita uno). `ficha.html` (documento imprimible) queda afuera a propósito.
  Para cambiar el ícono: reemplazar los PNG en `static/icons/` con el mismo nombre y tamaño.
- **Documentos obligatorios de admisibilidad** (jul-2026): la IA sugiere, desde las bases,
  qué documentos son obligatorios (`/admin/concursos/{id}`) — requiere VB explícito del
  revisor antes de usarse. Si al proyecto le falta alguno confirmado, se muestra un banner
  rojo (no bloqueante) al entrar — ver sección dedicada más abajo.

---

## Subsanación — revisión de las respuestas del consultor (implementado, jul-2026)

Nueva **página aparte** `/proyecto/{id}/respuestas` (`templates/respuestas.html`, standalone como
`calculos.html`, misma nav de tabs, fuera de `_render_proyecto`). Cubre la fase POSTERIOR a
generar observaciones: una vez enviadas al consultor, este tiene 10 días hábiles para responder
(fuera de la app, vía SEP), y el revisor revisa esas respuestas para verificar que resuelven cada
punto. Decisiones de diseño confirmadas con el usuario: (1) página aparte, no dentro de Ítems SEP;
(2) el consultor NO usa la app — el revisor **transcribe** la respuesta y sube los antecedentes
nuevos por la página Documentos; (3) tras las 2 rondas sin resolver, el punto queda "no resuelta"
y el revisor decide a mano (no hay rechazo automático).
- **Qué observaciones entran:** SOLO las `estado == "aprobada"` (las que efectivamente se
  enviaron con la ficha). Las pendientes/descartadas no aparecen. Se agrupan por ítem (mismo
  `orden_item` de `ITEMS_ORDEN`).
- **Modelo de datos:** cada observación aprobada gana `obs["subsanacion"]["rondas"]` — lista de
  `{ronda, respuesta, evaluacion (resuelta|reiterada), comentario, fecha, por}`. No hay estado
  guardado aparte: `_estado_subsanacion(obs)` (main.py) lo **deriva** de las rondas → `esperando`
  (falta la respuesta de la ronda actual) | `resuelta` (última ronda resuelta) | `no_resuelta`
  (2 rondas y la última reiterada). `MAX_RONDAS_SUBSANACION = 2`.
- **Rutas (main.py):** `GET .../respuestas` (`pagina_respuestas`), `POST
  .../observacion/{id}/responder` (registra una ronda: `respuesta`+`evaluacion`+`comentario`;
  valida que la obs sea aprobada, que `puede_responder`, y que la respuesta no esté vacía),
  `POST .../observacion/{id}/subsanacion/deshacer` (borra la última ronda, por si el revisor se
  equivocó), `POST .../aprobar-tecnicamente` (marca el proyecto "Aprobado Técnicamente", **solo
  si TODAS las aprobadas quedaron resueltas** — guard en el backend, no solo en la UI).
- **UI:** tarjeta de resumen arriba (X de Y resueltas · esperando · no resueltas) con el botón
  "Dar por Aprobado Técnicamente" (visible solo si `todas_resueltas`); si hay `no_resuelta`, un
  aviso de que decida a mano con el menú de estado (Rechazar u otra vía). Cada observación es una
  tarjeta con su texto (solo lectura), su hilo de rondas ya registradas (respuesta + veredicto +
  nota + fecha/por), y —si `puede_responder`— un formulario con textarea de respuesta + nota
  opcional + dos botones ("Marcar como resuelta" / "Reiterar"). Ancla `#obs-{id}` para volver a
  la misma observación tras cada acción.
- **Evaluación con IA (parte del proceso de revisión, no solo transcripción):** botón "Evaluar
  respuesta con IA" en el formulario de cada observación → AJAX `POST
  .../observacion/{id}/evaluar-respuesta` → `analyzer.evaluar_respuesta_subsanacion()` (Sonnet 5,
  streaming). La IA cruza la respuesta transcrita con TODOS los antecedentes ACTUALES del ítem
  (los documentos ya incluyen lo que el consultor haya presentado/corregido y el revisor haya
  vuelto a subir) + el Resumen + las bases, y devuelve `{recomendacion: resuelta|no_resuelta,
  fundamento}`. Es SOLO un apoyo — la decisión final (marcar resuelta / reiterar) la toma el
  revisor. Selección de documentos: los del `tipo_docs` del ítem (todos con texto para
  "coherencia"/ítem desconocido), reparto adaptativo, solo texto (sin visión, por costo/latencia
  — se puede sumar visión en una iteración futura). El JS muestra la recomendación en un recuadro
  verde/rojo y rellena dos hidden inputs (`ia_recomendacion`/`ia_fundamento`) que, al registrar la
  ronda, se guardan JUNTO al veredicto humano (quedan visibles en el hilo como "IA sugirió:
  resuelve/no resuelve — <fundamento>", para auditoría). Si el revisor edita la respuesta después
  de evaluar, `limpiarIA()` borra la recomendación previa (ya no corresponde). Regla de siempre:
  la llamada usa streaming + `get_final_message()` (input grande) y va envuelta en
  `asyncio.to_thread`.
- **Estado del proyecto:** se agregó **"Aprobado Técnicamente"** a los estados válidos
  (`cambiar_estado_proyecto`) y al menú/badge de estado en `proyecto.html` (verde). El botón
  guardado de la página Respuestas es el camino previsto; el menú de estado sigue permitiendo
  fijarlo a mano (el revisor es la autoridad). Ver la lista completa de los 5 estados vigentes
  y sus colores en "Estados del proyecto", más arriba.
- **Documentos de respaldo del consultor (implementado, jul-2026):** la respuesta puede ser solo
  texto, o texto + archivos (una nueva prueba de bombeo, cálculo estructural corregido, etc.).
  Decisión de diseño: esos archivos SON documentos del proyecto (única fuente de verdad — es lo
  que leen la evaluación IA y el re-análisis), pero se suben **directo desde la página
  Respuestas**, sin cambiar a Documentos. Botón "Adjuntar" en el formulario de cada observación →
  AJAX `POST .../observacion/{id}/adjuntar-respaldo` (multipart: archivo + tipo_doc) → reusa el
  MISMO pipeline de subida que la página Documentos (extracción de texto en `to_thread`, respaldo
  en Postgres, `truncar_texto_guardado`), agrega el doc a `proyecto["documentos"]` con
  `origen_subsanacion=obs_id`, y lo enlaza a la observación en
  `obs["subsanacion"]["adjuntos_pendientes"]`. El `tipo_doc` se elige de un `<select>` con las
  opciones del ítem observado (todas si es "coherencia") — así cae en su grupo y el re-análisis
  lo ve. Al registrar la ronda, los `adjuntos_pendientes` pasan a `ronda["adjuntos"]` (quedan
  visibles en el hilo como "Documentos adjuntados: X"). **Importante:** la evaluación IA
  (`evaluar_respuesta_subsanacion`, parámetro `doc_ids_extra`) incluye SIEMPRE esos adjuntos
  aunque su `tipo_doc` no pertenezca al ítem observado (ej. una prueba de bombeo adjuntada a una
  observación de Diseño hidráulico) — si no, el respaldo quedaría invisible para el juicio. Flujo:
  adjuntar (AJAX, no recarga, preserva el texto) → evaluar con IA (ya ve el doc nuevo) → decidir.
  El JS avisa subirlo ANTES de evaluar; `adjuntar()` llama a `limpiarIA()` porque una evaluación
  previa no consideraba el documento recién subido.
- **Retención:** el proyecto, sus antecedentes y las observaciones deben permanecer disponibles
  hasta Aprobado/Rechazado. Nada se borra automáticamente — la única purga es el botón manual
  "Liberar archivos" del concurso (`/admin/concursos/{id}`), que NO debe usarse hasta cerrar el
  proyecto. La subsanación no agrega ninguna limpieza automática.
- **Alcance actual (v1):** el revisor transcribe la respuesta como texto y puede pedir la
  evaluación con IA (ver arriba); los archivos nuevos van por Documentos (se puede re-revisar el
  ítem si hace falta). No hay: recordatorio del plazo de 10 días hábiles, ni versión imprimible
  del pliego de reiteración para el SEP, ni acceso del consultor, ni visión en la evaluación IA —
  quedan como posibles iteraciones futuras.

---

## Auditoría general (ago-2026) — rendimiento, código muerto y costo de API

Segunda revisión completa a pedido del usuario ("elimina código muerto, optimiza procesos, y
busca cualquier tipo de mejora en velocidad o ahorro en llamadas a la API"). Lo aplicado:

**1. Bug de bloqueo del event loop — `_restaurar_archivos_necesarios` congelaba la app entera.**
Es una función SINCRÓNICA que puede hacer varias lecturas de `bytea` de varios MB desde Postgres
más la escritura de esos PDF al disco, y se llamaba **directo** (sin `asyncio.to_thread`) desde
`_analizar_item_fondo`, que es `async`. Mientras corría, el event loop quedaba bloqueado: ninguna
página respondía para NINGÚN usuario, no solo el que analizaba. Es exactamente el mismo patrón de
bug ya corregido dos veces en este proyecto (llamadas a Anthropic/PyMuPDF en la 1ª auditoría,
`bcrypt` en `login()` en la 2ª) — este punto se había quedado afuera de ambas. Se nota sobre todo
**tras un redeploy de Railway** (frecuentes acá), que es justo cuando esta restauración tiene
trabajo real que hacer. Arreglado con `await asyncio.to_thread(...)`.

**2. Consecuencia del anterior: `database.py` necesitaba ser thread-safe de verdad.** Hasta ahora
TODO el código que tocaba la única conexión psycopg2 compartida corría en el mismo hilo, así que
no hacía falta sincronizar nada — la 2ª auditoría ya había identificado esto como el requisito
previo para cualquier `to_thread` sobre la base, y lo dejó pendiente. Con el fix anterior hay un
segundo hilo, así que se cerró: `_pg_lock` (`threading.RLock`) dentro de `_reintenta_si_cae`.
- **Por qué ahí y no en cada función:** las 12 funciones que tocan Postgres pasan SIN EXCEPCIÓN
  por ese decorador (verificado con un barrido AST de `database.py`) — un solo punto, no 12.
- **Qué cubre exactamente:** psycopg2 declara `threadsafety = 2` ("threads may share the module
  and connections") y cada función de acá abre su PROPIO cursor (`with conn.cursor()`), que es la
  condición que esa garantía exige. Lo que NO cubre es el camino de reconexión del decorador, que
  cierra y reemplaza la global `_pg_conn` mientras otro hilo podría estar usando la vieja — esa
  es la ventana que cierra el lock.
- **`RLock` y no `Lock`** por prudencia: si alguna vez una función decorada llama a otra, un
  `Lock` simple se trabaría solo. No cuesta rendimiento — el acceso a la base YA estaba
  serializado de hecho (un solo hilo); esto solo lo hace explícito y seguro ahora que hay dos.

**3. Latencia — dos extracciones de Haiku que corrían una después de la otra.** En
`analizar_item()`, el ítem `diseno_hidraulico` (el ÚNICO con dos extracciones) hacía
`await _extraer_datos_hidraulicos(...)` y recién después `await _extraer_datos_agronomicos(...)`,
pese a ser completamente independientes (distinto conjunto de documentos, distinto prompt, sin
estado compartido) — pagaba la SUMA de ambas llamadas en vez del máximo. Ahora van con
`asyncio.gather`. Además, `revisar_invalidacion_cruzada` (que no depende del bloque de
verificación, solo de `docs_grupo`) se lanza con `asyncio.create_task` al INICIO de la función en
vez de recién en el `gather` final, así corre en paralelo también con las extracciones.
- **No cambia ni una llamada a la API** — mismas llamadas, mismos prompts, mismo resultado; solo
  cuándo arrancan. El costo es idéntico, baja la latencia.
- Verificado con las funciones reales de `analyzer.py` (extracciones simuladas con
  `asyncio.sleep`, sin mocks de HTTP): las 3 tareas arrancan en t≈0 y el total pasa de la suma
  (0,5+0,5+0,4 = 1,4 s) al máximo (0,9 s). Más las 4 regresiones: datos ya validados por el
  revisor siguen sin gastar ninguna llamada a Haiku, sin observaciones pendientes no se lanza la
  invalidación, los demás ítems quedan igual, y una excepción en la extracción se sigue tragando
  sin dejar la tarea de invalidación colgada (probado con `warnings.simplefilter("error")`).

**4. Reuso de la extracción del Chequeo de Cálculos — ya NO exige el tilde "validado"
(ago-2026).** Hasta ahora, al revisar "Diseño y cálculos hidráulicos" la app solo reusaba los
datos del Chequeo si estaban marcados "Ya revisé estos datos"; si no, los volvía a extraer con
Haiku desde cero. En la auditoría lo dejé así con dos argumentos, y **el usuario corrigió que
ambos eran falsos** para cómo usa realmente la app:
- *"Los documentos pueden haber cambiado entre extraer y revisar"* — **no pasa**: nunca se sube
  un documento nuevo entre una cosa y la otra.
- *"Sin el tilde, nadie revisó esos datos"* — **falso**: el revisor SIEMPRE revisa lo extraído en
  el Chequeo. No tilda "validado" por un motivo distinto y deliberado: los números de la app y
  los del consultor a veces no cuadran, y **la referencia de la revisión son siempre los datos
  del consultor**, no los recalculados por la app (esos son solo para comparar y, si la
  diferencia es grande, observarla). O sea que el tilde no significa "esto está revisado" sino
  otra cosa, y no correspondía usarlo como condición para reusar.
- **Argumento adicional del usuario, y es el más fuerte:** si una extracción ya encontró ciertos
  datos, una segunda extracción sobre los MISMOS documentos con el MISMO prompt debería devolver
  lo mismo — pero "debería", no "garantiza". Al re-extraer, el análisis puede terminar usando
  números levemente distintos a los que el revisor tiene a la vista en la página Chequeo. Reusar
  elimina esa inconsistencia: lo que se analiza es exactamente lo que el revisor vio.
- **Implementado:** `_datos_guardados()` + `_tiene_datos()` (main.py) reemplazan al `_validado()`
  anterior en `_analizar_item_fondo`, para los 3 grupos (hidráulico, agronómico, energético). La
  condición pasó de "está validado" a "hay algún dato real guardado". El tilde "Ya revisé estos
  datos" **se mantiene** y se sigue mostrando con fecha/autor — simplemente ya no decide esto.
- **La guarda que sí hace falta:** un formulario guardado EN BLANCO deja la clave existiendo pero
  vacía (`{"sistemas": [{"tramos": [], "amt_declarada_m": None, ...}]}`). Reusar eso habría
  matado la verificación numérica en silencio, que es peor que pagar la extracción. `_tiene_datos`
  recorre la estructura completa ignorando la metadata de validación y solo devuelve `True` si hay
  al menos un valor real — si está en blanco, el análisis extrae por su cuenta, como antes.
- Verificado con `_analizar_item_fondo()` real (mocks de `db.*` y de `analizar_item`, sin mocks de
  HTTP), interceptando qué recibe `analizar_item`: extraído-sin-tildar ahora se reusa; validado se
  reusa igual que antes; formulario en blanco NO se reusa y deja extraer; sin Chequeo previo
  extrae como siempre. Más `_tiene_datos` contra los shapes reales de los 3 grupos.

**5. Código muerto eliminado:** `calculos_riego.factor_christiansen()` (nunca se llamó desde
Python — solo existe una fórmula homónima dentro del HTML del Diseñador de Riego, que es una app
aparte) y el import sin uso de `hash_password` en `main.py`. Barrido AST de símbolos definidos vs.
usados sobre los 8 módulos + los templates: no quedó nada más.

**6. `_log_uso` cableado a las 8 llamadas de Haiku (ago-2026).** Hasta ahora solo registraban
costo las llamadas a Sonnet 5; las de Haiku (extracción hidráulica, agronómica, FV, partidas de
presupuesto, autocompletar Resumen, documentos obligatorios y las dos consolidaciones de
aprendizaje) no aparecían en el log, así que **una parte del gasto de cada proyecto era
literalmente invisible** al intentar explicar por qué costó lo que costó. Ahora todas pasan por
`_log_uso(..., MODELO_HAIKU)` — con el precio de Haiku, no el de Sonnet.

**7. Contador de costo POR PROYECTO, visible en la app (ago-2026).** Al explicarle el punto
anterior al usuario, la pregunta obvia: *"¿dónde se ven los costos? Yo solo lo verifico en la
página de la API de Claude, viendo el antes y el después de una revisión"* — y tenía razón: hasta
acá `_log_uso` solo imprimía en el log de Railway, que él no mira. Pidió *"un contador de costo,
visible en revisión y en cada paso que use API, es decir en resumen, chequeo y revisión, algo
discreto"*. Implementado:
- **`analyzer.iniciar_costo()` + el ContextVar `_costo_acumulado`.** La operación en curso abre un
  acumulador y todo `_log_uso` posterior suma ahí, además de seguir imprimiendo en el log igual
  que siempre. Es un ContextVar y no una global porque puede haber varias operaciones en vuelo a
  la vez (un análisis en segundo plano mientras el revisor consulta desde otra pestaña) y cada una
  debe sumar en el suyo. **El truco que lo hace no invasivo:** `asyncio.create_task` y
  `asyncio.to_thread` COPIAN el contexto pero comparten el mismo objeto dict — así las llamadas
  anidadas (las extracciones de Haiku, la invalidación cruzada, que corren como subtareas) suman
  solas, sin tocar ni una firma de `analyzer.py`.
- **`main._registrar_costo(proyecto, paso, acc, detalle)`** suma al proyecto:
  `proyecto["costo_api"] = {total_usd, llamadas, pasos:{paso:{usd,llamadas}}, items:{item_key:usd},
  actualizado}`. Muta en memoria y NO guarda — el llamador ya hace `db.save_proyecto()` con el
  resto del resultado, así que se suma a ese guardado en vez de pagar un round-trip extra. Si la
  operación no hizo ninguna llamada (datos reusados del Chequeo, error antes de llegar a la IA) no
  escribe nada: un paso con 0 llamadas no debe ensuciar el desglose.
- **Cableado en los 9 puntos del proyecto:** revisar ítem (con `detalle=item_key`, de ahí el
  desglose por ítem), chat, las 3 extracciones del Chequeo, metodología del consultor,
  autocompletar Resumen, consulta libre y evaluar respuesta de subsanación. **NO** se cargan las
  llamadas de administración (documentos obligatorios de un concurso, consolidar aprendizaje,
  perfil de consultor): no son de un proyecto puntual y cargarlas a uno cualquiera falsearía su
  costo.
- **Caso especial — evaluar respuesta de subsanación.** Es la única de las 9 que NO modifica el
  proyecto (devuelve la recomendación por AJAX y nada más), así que hubo que agregarle un
  guardado. Relee el proyecto FRESCO antes de guardar: la evaluación tarda decenas de segundos y
  en ese lapso un análisis en segundo plano pudo haber escrito sus observaciones — guardar la
  copia vieja las habría borrado.
- **UI (`templates/_costo_api.html`, incluido en proyecto.html / calculos.html / respuestas.html;
  CSS `.costo-api*` en base.html).** Discreto por el punto 8 de las instrucciones del usuario: un
  `US$ 3,32` gris en la fila de badges del encabezado; al hacer clic se abre un panel FLOTANTE
  (`position:absolute`, igual que el menú de estado) con el desglose por paso, el desglose por
  ítem ordenado de mayor a menor, y el total de llamadas. Flotante y no inline a propósito: un
  `<details>` que expandiera en el flujo empujaría toda la fila de badges hacia abajo al abrirse
  (verificado con Playwright que el botón de estado no se mueve). Si el proyecto no gastó nada,
  `_costo_para_vista()` devuelve `None` y no se muestra NADA — un "US$ 0,00" no aporta.
- **Bug pisado en el camino, el mismo de siempre:** la clave de la lista por ítem NO puede
  llamarse `items` — en Jinja `costo_api.items` resuelve al método `dict.items()` y el render
  revienta en runtime. Se llama `por_item`. Es la tercera vez que este proyecto tropieza con eso
  (ver la nota de `grupo.items` en "Criterio de análisis"); **nunca usar `items` como clave de un
  dict que se lea desde una plantilla.**
- **Lo que el contador NO es:** una factura. Son los precios de lista aplicados al `usage` que
  devuelve cada respuesta — sirve para comparar proyectos entre sí y detectar uno anómalo, no para
  cuadrar al centavo contra la consola de Anthropic. Y solo cuenta desde que se desplegó: los
  proyectos ya revisados arrancan sin `costo_api` y no muestran nada (no hay dato histórico que
  reconstruir, el log de Railway rota).
- Verificado con las funciones reales (sin mocks de HTTP): acumulación correcta sumando una
  subtarea de `create_task` y una llamada dentro de `to_thread`; dos operaciones en paralelo no se
  mezclan; sin acumulador activo `_log_uso` no falla; el registro ignora los pasos con 0 llamadas
  y ordena el desglose de mayor a menor; render de las 5 páginas (Resumen/Documentos/Ítems/
  Chequeo/Respuestas) con y sin costo; y captura de pantalla del panel abierto.

**Cómo diagnosticar un proyecto que costó de más** (el usuario reportó uno de USD 4,48 contra los
~3 habituales, sin saber por qué). Con el contador del punto 7 el desglose por ítem ya se ve en la
propia app; para la causa, los dos sospechosos, en orden de magnitud, ambos visibles en el log de
Railway:
- **Reintento por `max_tokens`** — el primer intento se paga COMPLETO y se descarta. En
  Presupuesto o Planos (`max_tokens` 24.000) eso son **USD 0,36 tirados por reintento**; en un
  ítem normal (16.000), USD 0,24. Tres o cuatro reintentos explican solo eso el salto. Se ve
  buscando en el log: `respuesta vacía por max_tokens — reintentando con más cupo`. Si un ítem lo
  hace SIEMPRE, la solución es subirle su entrada en `MAX_TOKENS_POR_ITEM` (arrancar en el cupo
  del reintento sale más barato que pagar dos intentos).
- **Caché reescrita en vez de leída** — el `SYSTEM_PROMPT` son 14.318 tokens: leerlo cuesta USD
  0,0043 y escribirlo USD 0,086, o sea **USD 0,082 de diferencia por ítem**. Si pasan más de 1 h
  entre un ítem y el siguiente, la caché expira y se reescribe: con los 19 ítems fallando son
  **+USD 1,55 en el proyecto**. Se ve en el log como `cache_creado` alto de forma repetida con
  `cache_leido` en 0. Es la palanca más grande que NO requiere tocar código: revisar de corrido
  (o con el botón de tanda) en vez de espaciado.

**Evaluado y NO cambiado (con el motivo, para no volver a revisarlo desde cero):**
- **El caché de prompt está bien montado, no había el bug que sospeché.** Se verificó contra la
  referencia oficial de la API: el prompt caching es **GA** y el `ttl: "1h"` NO requiere ningún
  header beta, así que el `anthropic-beta: prompt-caching-2024-07-31` que manda la app es un
  vestigio inofensivo (se dejó: quitarlo no gana nada medible y un error ahí se pagaría en costo
  real). El mínimo cacheable para Sonnet 5 es **1024 tokens** y el `SYSTEM_PROMPT` son ~14.300
  (57.275 caracteres), así que los 3 breakpoints de `_analizar_grupo` sí pegan — el mínimo aplica
  al prefijo ACUMULADO, no a cada bloque suelto.
- **Cachear el bloque de reglas de `revisar_invalidacion_cruzada`: descartado por medición.** Se
  midió su parte estática (las REGLAS ESTRICTAS + ejemplos negativos, idénticas en las ~18
  llamadas por proyecto): **745 tokens**, bajo el mínimo de 1024 — un breakpoint ahí NO se
  cachearía, y la API no avisa, simplemente `cache_creation_input_tokens: 0`. **Regla para el
  futuro: medir el bloque antes de agregar un `cache_control`; bajo 1024 tokens no hace nada.**
- **Cachear el bloque de reglas — revisar de nuevo SI se agregan más reglas fijas.** Los 745
  tokens son de la parte estática actual (TAREA + las 4 REGLAS ESTRICTAS + los 2 ejemplos
  negativos). Si a futuro se suma más texto fijo a ese mismo prompt (una regla 5 con su ejemplo,
  etc.) y el bloque cruza los 1024 tokens, ahí sí conviene cachearlo — medirlo de nuevo antes de
  decidir, no asumir que sigue quedando corto.
- **Envolver las ~127 llamadas `db.*` restantes en `to_thread`:** sigue descartado por el mismo
  motivo de la 2ª auditoría (no acelera la latencia de la propia acción del revisor), pero con el
  `_pg_lock` de arriba ya no está el impedimento técnico si alguna vez se quiere hacer.
- **Migraciones de startup** (`migrar_proyectos`, `migrar_textos_documentos`,
  `migrar_criterios_enfasis`): las 3 tienen guarda idempotente (marcador o blob vacío) y cuestan
  una query trivial por arranque. Se dejan — quitarlas arriesgaría el entorno JSON local del Mac
  si no hubiera arrancado desde jul-2026.

---

## Auditoría general (jul-2026) — hallazgos y correcciones

Revisión completa del código a pedido del usuario, buscando fallas, conflictos, código muerto y
cualquier cosa que amenace el funcionamiento o gaste de más. Lo aplicado:

**1. Regresión propia corregida — 2 tipos de documento quedaron INVISIBLES para la IA.** Al
excluir tipos del pool de Coherencia Global (ver esa entrada más arriba) se incluyeron
`antecedentes_legales` y `lista_beneficiarios` con la justificación de que "ya se revisan a fondo
en su propio ítem SEP" — **falso**: ninguno de los dos tiene ítem propio en `ITEMS_SEP`.
Coherencia era el ÚNICO lugar donde se leían, así que quedaron sin analizarse en ninguna parte de
la app. Agravante: el checklist de Coherencia depende de los antecedentes legales para verificar
que el caudal de diseño no exceda el derecho de agua y que la superficie respete el título de
dominio — justo el documento que se estaba excluyendo. Corregido: `TIPOS_EXCLUIDOS_COHERENCIA`
quedó solo con los 3 que sí tienen ítem propio (`cotizaciones_facturas`, `cotizaciones`,
`declaracion_iva`). **Blindaje para que no se repita:** al lado de la constante hay ahora una red
de seguridad que compara la lista contra la cobertura real de `ITEMS_SEP` y, si alguien agrega un
tipo sin ítem propio, lo reincorpora a Coherencia automáticamente avisando en el log, en vez de
dejarlo invisible en silencio.
- **Regla para el futuro:** antes de excluir un tipo de Coherencia, verificar que exista un ítem
  en `ITEMS_SEP` cuyo `tipo_docs` lo incluya. Hoy quedan 4 tipos sin ítem propio que dependen
  únicamente de Coherencia: `antecedentes_legales`, `lista_beneficiarios`, `evaluacion_social` y
  `otro` (los dos últimos nunca se excluyeron). Si alguna vez se quiere revisar Evaluación Social
  MIDESO a fondo, necesitaría su propio ítem — hoy solo la ve Coherencia.

**2. La app quedaba caída hasta reiniciarla si Postgres cortaba la conexión.** `_get_pg()`
reconectaba solo si `conn.closed`, pero psycopg2 marca eso únicamente cuando el CLIENTE cierra la
conexión — no cuando el servidor la corta por su cuenta (reinicio de Postgres en Railway, timeout
de inactividad, corte de red). En ese caso `_get_pg()` devolvía una conexión muerta y el error
recién saltaba al ejecutar la consulta, sin que nadie lo atrapara: **error 500 en todas las
páginas hasta reiniciar el proceso**. Corregido con el decorador `_reintenta_si_cae` (database.py)
aplicado a las 11 funciones que tocan Postgres: ante `OperationalError`/`InterfaceError` cierra la
conexión muerta, reconecta y reintenta una vez. El reintento es seguro porque todas las escrituras
del módulo son idempotentes (UPSERT `ON CONFLICT DO UPDATE`, o DELETE). Verificado simulando una
conexión que el servidor cortó (`closed == 0` pero la consulta falla): se recupera sola.

**3. Bug latente — el dashboard entero caía con 500 por un solo proyecto sin `fecha_creacion`.**
`get_proyectos_ligero` ordena por ese campo, pero la proyección de Postgres
(`jsonb_build_object`) devuelve los campos ausentes como **null, no ausentes** — así que
`.get("fecha_creacion", "")` daba `None` y `sorted()` reventaba mezclando `None` con `str`.
Corregido con `or ""` ahí y en la numeración por antigüedad del dashboard. **Esta diferencia
(null vs. ausente) es la trampa principal de las proyecciones** — cualquier lectura de un campo
proyectado debe usar `or {}` / `or ""`, nunca el default de `.get()`.

**4. Polling del análisis: traía el proyecto COMPLETO cada 4 segundos.** `estado_item` (el
endpoint que consulta la página mientras corre un análisis en segundo plano) usaba
`db.get_proyecto()`, cargando y deserializando todas las observaciones del proyecto en cada
vuelta solo para leer 3 campos de estado. Se agregó `db.get_proyecto_campos(proyecto_id, campos)`
(+ `_pg_load_campos`, con coincidencia EXACTA de clave, no `LIKE` con prefijo) y el endpoint
ahora pide solo `items_en_progreso`/`items_error`/`items_revisados`. Verificados los 5 casos
(sin campos, en progreso, error, listo con invalidadas, inexistente) en modo JSON y el SQL
generado en el camino PostgreSQL.

**5. Código muerto eliminado** (todo del flujo viejo de análisis documento-por-documento, ya
marcado como obsoleto en este documento): `seleccionar_modelo`, `DOCS_COMPLEJOS`,
`DOCS_FORZAR_HAIKU`, `DOCS_FORZAR_VISION`, `MAX_TOKENS_HAIKU`, `MAX_PAGINAS_ESCANEADO`,
`MAX_CHARS_POR_TIPO`, `MAX_CHARS_COMPLEJO_DEFAULT`, `MAX_CHARS_SIMPLE` (analyzer.py) y
`require_user` (main.py, además usaba `HTTPException(302)`, un patrón que no corresponde). Se
conservó `MAX_PAGINAS_POR_TIPO`, que SÍ sigue en uso (tope de páginas por documento en visión).
También se quitaron 3 imports sin uso en main.py (`timedelta`, `Depends`, `HTTPBearer`).

**6. Endpoint `/debug-env` eliminado (seguridad).** Estaba rotulado "Debug temporal" y era un
workaround de un problema de Railway V2 ya superado. Aunque exigía rol admin, devolvía los
**primeros 10 caracteres de `ANTHROPIC_API_KEY`** más la lista completa de nombres de variables
de entorno del contenedor — no hay razón para exponer eso desde la app. Se eliminó junto con su
helper `_leer_env_proc1()`.

---

## Normativa destilada — los 5 documentos grandes reescritos como criterios (jul-2026)

**El problema:** los 5 archivos más grandes de `normativa/` (DT-02, DT-06, DT-18, DT-24,
Manual_Supervision, todos de 51-72 KB) se cargaban truncados a los primeros 4.000 caracteres
(`MAX_CHARS_POR_NORMATIVA`) — apenas el 5-7 % de cada uno, y en 4 de los 5 esos primeros
caracteres eran **portada, índice con números de página o encabezado legal**. Eran ~20.000
caracteres viajando en el `SYSTEM_PROMPT` de CADA llamada sin aportar criterio.

**La solución (misma que ya usaban ITT-01 a 04 e `Invernaderos_Criterios`):** destilarlos a
extractos de CRITERIOS que caben completos, en vez de volcar el documento y truncarlo. Proceso:
propuesta en Artifact + archivo descargable → el usuario revisó y corrigió → recién ahí se
instalaron (mismo flujo que los checklists de los 18 ítems).

- **`normativa/fuentes/`** (nueva): las 5 fuentes originales sin destilar viven ahí, versionadas
  en el repo para poder re-destilarlas, pero **no se cargan** — `cargar_normativa()` usa
  `glob("*.txt")`, que NO es recursivo. Si se agregan fuentes nuevas, van a esa subcarpeta.
- **`MAX_CHARS_POR_NORMATIVA` subido de 4.000 a 5.000**: los destilados necesitan algo más de
  espacio para entrar enteros (el mayor, DT-06, quedó en 4.991). Solo alcanza a estos archivos —
  los otros 12 ya estaban bajo 4.000. **Regla: todo archivo de `normativa/` debe caber bajo el
  tope; si se pasa, se corta en silencio.** Verificar el tamaño al editar cualquiera.
- **DT-24 se dividió en dos** (`DT-24a_Balance_Hidrico`, y el de evaluación social que NO se
  instaló, ver abajo) — son dominios distintos que alimentan ítems distintos, mismo criterio con
  que los ITT están separados por tema.
- **Evaluación Social MIDESO: deliberadamente NO se instaló.** El usuario decidió excluirla —
  esos proyectos son obras más grandes que no se revisan en esta app. El extracto está hecho y
  quedó en el historial de la conversación; si algún día se necesita, se reinstala y ahí sí
  convendría darle ítem propio (hoy `evaluacion_social` no tiene ítem, solo lo ve Coherencia).
- **Manual de Supervisión — recorte fuerte a pedido del usuario** (4.518 → 3.288): regula la
  supervisión POSTERIOR a la adjudicación, que no es objeto de esta app. Quedaron solo 4 puntos
  verificables sobre el expediente al postular (plazos de construcción para el cronograma, regla
  de ITO según tamaño para el presupuesto, detalle exigible a las EETT para que los equipos sean
  acreditables después, e inicio anticipado de obras). El encabezado del extracto le dice
  explícitamente a la IA que NO observe nada de ejecución de obra. **Criterio general: nada de
  etapa de construcción entra a esta app.**
- **Hallazgo de la 2ª ronda:** el usuario notó que los extractos estaban "muy acotados" y tenía
  razón — en la 1ª versión solo se había mineado la sección 3 del DT-24 (evaluación social),
  saltándose toda la sección 2, que trae lo más aprovechable de los 5 documentos: la cadena
  completa de cálculo de la demanda hídrica y la tabla oficial de eficiencias. **Lección: al
  destilar un documento largo, recorrer su índice completo antes de decidir qué entra — no
  quedarse con la primera sección que parezca relevante.**
- **Costo:** 47.724 → 51.201 caracteres (~+870 tokens por llamada, ~USD 0,10/mes con el volumen
  actual, al ir en el bloque cacheado). Sube, a diferencia de lo estimado en la 1ª versión, y es
  un cambio favorable: entra criterio aplicable donde antes había índices.
- **DT-02 y DT-18 no crecieron a propósito:** el 95 % de ambos son tablas de consulta (caudales
  por estación, precios por partida) que no tiene sentido cargar — de DT-02 caben 3 estaciones de
  cientos, así que la IA nunca encontraría la que busca. Se destiló la metodología: en DT-02, la
  advertencia de que los caudales DGA NO descuentan extracciones aguas arriba; en DT-18, que cada
  partida tiene un RANGO y qué factores justifican moverse dentro de él (distancia al centro de
  abastecimiento, acceso, altura, zona extrema). **En DT-18 se decidió NO incluir precios**: se
  desactualizan y competirían con la tabla de precios referenciales de `/admin/precios`, que es
  la que la app usa para el contraste partida por partida.

**Verificación de la EFICIENCIA DE APLICACIÓN contra valores oficiales (implementado junto con
lo anterior):** salió de la Tabla 4 del DT-24 (Tendido 30 · Surcos 45 · Bordes 60 · Aspersión 75
· Cinta 90 · Goteo 90 %), que el usuario confirmó como "oficial y lo que debe considerar el
consultor para diseñar". Mismo mecanismo que la verificación de Kc contra DT-05:
- `EFICIENCIA_OFICIAL_POR_SISTEMA` + `_rango_eficiencia_oficial()` (analyzer.py) — se expresa
  como RANGO cruzando DT-24 (valor puntual) con DT-04 (rangos: aspersión 70-75, goteo/micro
  85-90), para no observar por un punto porcentual de diferencia.
- **Carrete queda deliberadamente FUERA**: ni DT-24 ni DT-04 le fijan eficiencia propia, y
  asignarle la de aspersión sería inventar — mismo criterio que `_buscar_rango_kc`, que devuelve
  None antes que adivinar. Mixto y "sin declarar" tampoco se validan.
- Asimetría a propósito en el mensaje: una eficiencia **sobre** la oficial reduce la demanda
  calculada (`TR = DHN / Ef`) y por lo tanto **infla la superficie que el proyecto dice poder
  regar** — ese es el error con consecuencia, y se instruye a observarlo. Una **bajo** el rango
  es conservadora: solo se advierte que puede ser un error o la eficiencia del método ACTUAL en
  vez del proyectado.
- Wiring: bloque en `_bloque_verificacion_agronomica_sistema` (independiente del resto de la
  cadena, solo necesita `sistema_riego` + `eficiencia_pct`), `_eficiencia_oficial_calculo()` en
  main.py para el preview, y fila nueva "Eficiencia vs. valor oficial (DT-24 / DT-04)" en
  `calculos.html`. **La tabla está duplicada en el `<script>` (`EF_OFICIAL`)** — misma regla de
  siempre: si se corrige en analyzer.py, replicar a mano en el template. Verificado con paridad
  automática (el test lee la tabla JS del propio template y la compara con la de Python) más 11
  casos de contraste.

---

## Mi cuenta — cambiar nombre (implementado, jul-2026)

El usuario notó que su perfil mostraba "Administrador CNR" (nombre por defecto del usuario admin
creado al iniciar la app) y preguntó si se podía cambiar el nombre — solo existía cambio de
contraseña. Se agregó `POST /mi-cuenta/nombre` (además del `GET/POST /mi-cuenta` ya existentes) —
mismo patrón que el cambio de contraseña, ambos en la misma página/tarjeta, cada uno con su
propio formulario y sus propias variables de error/ok (`ok_nombre`/`error_nombre` vs.
`ok_pass`/`error_pass` — antes el cambio de contraseña usaba las genéricas `ok`/`error`, se
renombraron para no colisionar entre los dos formularios de la misma página).
- `db.update_nombre(username, nuevo_nombre)` (database.py, mismo patrón que `update_password`).
- **El nombre viaja en el JWT de la sesión** (`create_token({"username", "nombre", "rol"})`,
  fijado al hacer login, 8 h de expiración) — sin reemitir la cookie, el cambio no se habría
  reflejado en la app (barra de navegación, "Mi cuenta", y cualquier registro nuevo que guarde
  `user["nombre"]` — ej. `validado_por` de Chequeo de Cálculos, `agregada_por` de una observación
  manual) hasta el próximo login. `cambiar_nombre()` reemite la cookie con el mismo patrón que
  `login()` (mismo `max_age=28800`) apenas guarda el cambio, y arma el `user` del contexto de
  render con el nombre ya actualizado — así la propia página, sin recargar, ya muestra el nombre
  nuevo en el campo y en la barra de navegación.
- **Registros ya guardados con el nombre anterior NO se migran** (mismo criterio que el resto de
  la app con cambios de nombre/etiqueta — ver por ejemplo el estado "Revisado" retirado sin
  migrar proyectos viejos) — es un registro histórico de quién hizo qué en su momento, no algo
  que deba reescribirse retroactivamente.
- **De paso, mismo bug de bcrypt bloqueante ya corregido en `login()` pero no en
  `cambiar_password()`:** `verify_password(...)` (bcrypt, deliberadamente lento, ~100-300 ms) se
  llamaba sincrónico dentro de la ruta `async def cambiar_password()`, bloqueando el event loop
  entero — mismo patrón de bug ya documentado y arreglado en `login()` (ver "Auditoría de
  rendimiento — 2ª ronda", punto 3) pero que no se había replicado acá. Corregido al tocar esta
  función: `await asyncio.to_thread(verify_password, ...)`.
- Verificado con pruebas funcionales sobre las rutas reales (`main.cambiar_nombre`, sin mocks de
  HTTP): actualiza la base, reemite la cookie con el nombre nuevo (confirmado decodificando el
  JWT resultante), el contexto de render ya trae el nombre actualizado, y un nombre vacío se
  rechaza sin tocar la base. Render completo de `mi_cuenta.html` (Jinja + captura de pantalla)
  confirmando los dos formularios uno debajo del otro, sin solaparse.

---

## Diseñador de Riego v114 + Fotovoltaico + Revisor Fotovoltaico (implementado, ago-2026)

Sesión larga en torno a fotovoltaico, con tres apps involucradas: **Diseñador de Riego** (la app
hermana donde el consultor diseña, `static/disenador_riego_v114.html`), **Revisor Fotovoltaico**
(app hermana nueva para chequear el dimensionamiento FV con otra metodología,
`static/fotovoltaico_riego_v9.html`) y Revisor CNR (esta app).

**1. Diseñador v112→v114 + Balance Anual FV (Manual CNR-Ministerio de Energía §5.1):**
- `calculos_riego.dimensionamiento_fv()` ganó `dias_riego`/`conexion`: Gen_anual = E_panel ×
  N_real × 365, Consumo_anual = P_bomba × H_bombeo × días_riego, Balance = Gen/Consumo × 100 %.
  `balance_ok` solo aplica si `conexion == "ongrid"` (Ley de Generación Distribuida); aislado no
  tiene el criterio de ≤100 %.
- `disenador_riego_v114.html`: `importProject()` ahora acepta también un ARRAY JSON (antes solo
  un objeto) — necesario para importar los 1-2 sistemas de un proyecto de una sola vez.
- Nuevo endpoint `GET /calculos/exportar-disenador` (sin `idx`) que exporta TODOS los sistemas
  del proyecto en un solo archivo (objeto si hay 1, array si hay 2) — reemplazó los botones de
  exportación individuales por sistema en `calculos.html` (ahora un solo botón arriba, junto a
  "Abrir Diseñador de Riego" y "Memoria de cálculo completa", los tres en la misma línea).

**2. Editor de tramos hidráulicos — agregar/eliminar filas:**
El usuario reportó que la IA a veces clasifica mal los tramos (mezcla goteo/aspersión). Se agregó
un botón "× eliminar" bajo el nombre de cada tramo con datos (vacía los inputs + oculta la fila,
`window.eliminarTramo` — **debe colgar de `window`**, el HTML usa `onclick` inline y el resto del
JS de la página vive en un IIFE `(function(){"use strict";...})()`, así que una función declarada
ahí NO es visible al scope global que `onclick` resuelve) y un botón "+ Agregar tramo" que revela
el siguiente slot oculto (máx. `N_TRAMOS_HIDRAULICOS = 6`, main.py). `initTramos(sp)` oculta al
cargar las filas sin nombre/Q/Ø — el backend (`calculos_guardar_hidraulico`) ya ignoraba esas
filas vacías desde antes, el cambio fue solo de UI.
- De paso, ajustes visuales pedidos: columna "Tramo" 200→180px, "V/Hf declarada" abreviadas a "V
  Dec."/"Hf Dec." con la unidad en una 2ª línea del header (55→72px, hasta 3 decimales), columna
  "Longitud" con "m" en 2ª línea. Los headers de `.calc-tbl` heredaban `text-transform:uppercase`
  del CSS global (`base.html th`) — se anuló con `text-transform:none` en `.calc-tbl th`, que
  también se puso en negrita y centrado.

**3. Revisor Fotovoltaico (`fotovoltaico_riego_v9.html`) — integración:**
App hermana independiente con OTRA metodología: usa el perfil solar HORARIO del predio
(importado desde el Explorador Solar CNR, `solar.minenergia.cl`) para calcular potencia
requerida, generación, cobertura anual y banco de baterías — cálculos que Revisor CNR NO puede
replicar porque esa matriz horaria vive solo dentro del Revisor Fotovoltaico. Se agregaron 3
botones en la sección FV de `calculos.html` (misma línea que "Extraer de los documentos"):
"Revisor Fotovoltaico" (abre la app), "Exportar al Revisor FV (.json)", "Explorador Solar".
- Formato de export: `{"formato": "riego-cnr-proyecto", "version": 1, "bombeo": {...},
  "fotovoltaico": {...}}` — mapeo de campos confirmado leyendo `construirProyectoJSON()` /
  `aplicarProyectoJSON()` del HTML fuente del Revisor FV, NO adivinado.
- **Bug corregido antes de pushear a producción:** el primer intento exportaba
  `fv_calc.n_paneles_real`/`kwp_total` — los valores CALCULADOS por Revisor CNR — sobrescribiendo
  el criterio del consultor. El usuario lo pescó de inmediato ("son los datos que ha declarado el
  consultor, no los que calcula la app"). Corregido: exporta `fv.declarado.n_paneles`/
  `kwp_total`/`banco_baterias_kwh` (los mismos campos que ya se usan para la comparación
  "declarado vs. calculado" del propio Chequeo de Cálculos).
- Campos nuevos capturados para alimentar el export, ninguno existía antes: **horas de riego
  mensuales** (12 inputs Ene-Dic en `calculos.html`, `fv.horas_mensuales`), **consumos
  adicionales %** (`fv.adic`), **banco de baterías declarado**
  (`fv.declarado.banco_baterias_kwh`), y tercera opción de conexión "Aislado con baterías"
  (`conexion == "aislado_bat"`, mapea a `offgridbat` del Revisor FV; el criterio de balance
  ≤100 % del punto 1 sigue aplicando solo a `ongrid`).
- Nuevo chequeo liviano en `calculos.html`/informe: consistencia interna de lo declarado (N°
  paneles × Wp panel vs. kWp total declarado) — mismo chequeo que hace el propio Revisor
  Fotovoltaico con sus datos, sin pedir ningún dato nuevo (reutiliza `decl_npaneles`/`wp`/
  `decl_kwp`, ya existentes).

**4. Memoria de Cálculo Completa — sección FV.4 (demanda mensual):**
`calculos_riego.demanda_fv_mensual(pkw, adic, horas_mensuales)` replica la fórmula de demanda del
Revisor Fotovoltaico: `Dem_día[mes] = Horas[mes] × P_bomba × (1+Adic%)`, `Dem_mes = Dem_día ×
Días_mes` (`DIAS_MES_FV`, constante copiada tal cual del Revisor FV, incluye feb=29 fijo),
`Dem_anual = Σ Dem_mes`. **Es la única parte de la metodología del Revisor FV que se puede
recalcular acá** — generación/cobertura/potencia requerida necesitan el perfil solar horario, que
no existe en Revisor CNR; el informe lo deja explícito y remite al botón "Revisor Fotovoltaico".
- **Bug encontrado por el usuario tras el primer despliegue:** la nueva sección FV.3 (declarado
  vs. calculado) había quedado anidada dentro del `{% if fv_calc %}` de FV.2, que exige los 6
  campos base del dimensionamiento completos (potencia bomba, horas bombeo, HSP, Wp, Vmp, Imp).
  Si faltaba uno, `fv_calc` quedaba vacío y FV.3 entera desaparecía — incluida la consistencia
  interna y el banco de baterías, que NO necesitan ese recálculo. El usuario preguntó si tenía que
  ver con el botón "Comparar con metodología del consultor" (no tenía relación — ese alimenta
  `mc_fv`, las cajas de comparación 2 columnas de FV.2). Corregido: FV.3 ahora es independiente de
  `fv_calc` (se mueve el `{% endif %}` de FV.2 antes de FV.3); las 3 filas que sí comparan contra
  el cálculo de la app quedan en un `{% if fv_calc %}` interno con una nota si falta, en vez de
  hacer desaparecer toda la sección.
- Verificado con render Jinja standalone (no solo `ast.parse`) en ambos escenarios — datos
  completos y datos declarados sin los 6 campos base — antes de pushear.

**5. Bug de extracción encontrado por el usuario — presupuesto de texto a medias:**
El usuario reportó que HSP, voltaje de sistema, horas de bombeo y sección de cable no se
extraían pese a estar en los documentos del ítem Diseño Fotovoltaico. Causa real, no adivinada:
`_extraer_datos_fv()` (el botón "Extraer de los documentos" del Chequeo de Cálculos) llamaba a
`_texto_grupo_para_extraccion()` **sin** `max_chars`, cayendo al default de 60.000 caracteres —
mientras que la revisión del ítem "Diseño Fotovoltaico" (mismo grupo de documentos) usa 120.000
vía `MAX_CHARS_POR_ITEM`. Con un Excel + memoria de cálculo típicos del ítem, el texto supera 60K
fácil y se trunca (75% inicio + 25% final) — datos de mitad de documento quedaban fuera. Corregido
para usar el mismo presupuesto de 120K. De paso se agregaron sinónimos al prompt para `vsis`
("voltaje bus DC" / "arreglo FV" / "entrada inversor") y sección de cable declarada ("calibre",
"conductor DC", puede estar en la lista de materiales del presupuesto eléctrico en vez de la
memoria de cálculo). **Pendiente de confirmar por el usuario en un proyecto real** (ver Estado
actual en CLAUDE.md).

También se agregó `horas_mensuales` al prompt de extracción (antes ni existía el campo en el
schema — no era que la IA "no detectara" el dato en el Excel, es que no tenía dónde reportarlo).

---

## Fix comparación FV + intento fallido de "Horas de riego mensual (Kc)" (ago-2026)

**1. Bug real: comparación FV con metodología del consultor siempre vacía.**
El usuario reportó que en FV.2 de la Memoria de Cálculo Completa, el botón "Comparar con
metodología del consultor" no mostraba las cajas de 2 columnas (App/Consultor) como en el resto
de las secciones. Causa encontrada por inspección directa del código, no adivinada:
`extraer_metodologia_completa_route()` (main.py) llamaba a
`_documentos_para_verificacion("diseno_fotovoltaico", documentos_con_texto)` — pero
`DOCS_VERIFICACION` (analyzer.py) solo tiene las claves `"hidraulico"`/`"agronomico"`/
`"energetico"`, NO `"diseno_fotovoltaico"`. `.get(grupo_key, [])` devolvía silenciosamente una
lista vacía, así que `extraer_metodologia_fv()` nunca recibía texto y siempre retornaba `{}` —
`mc_fv` quedaba `None` y `paso_mc()` caía siempre en la rama de una sola columna. Corregido a
`"energetico"` (la misma clave que usa el resto del chequeo FV, `calculos_extraer_fv`).
Después de probar el fix, el usuario reportó 8 de 9 ítems sin información — evaluado como
comportamiento esperado del prompt (deliberadamente estricto: "NUNCA reconstruyas ni inventes
una fórmula que el consultor no escribió"), no un bug nuevo. Queda como decisión pendiente del
usuario (ver Estado actual en CLAUDE.md): verificar contra el expediente real, o relajar el
criterio.

**2. "Horas de riego mensual (Kc)" — implementado, y luego revertido por completo.**
El usuario pidió una página secundaria para corroborar "Horas de riego promedio/día por mes"
(campo `fv.horas_mensuales` de la sesión anterior) reconstruyendo la demanda vía Kc mensual por
cultivo, con instrucción explícita de NO pushear hasta su aprobación ("con mi VB despliega, no
antes" — la única vez en el proyecto que se pidió retener el push; se hizo commit+push solo
después de su confirmación explícita).
- Se extrajo la tabla de Kc mensual (98 cultivos × 12 meses, MIDESO/CNR) del Excel que subió el
  usuario, sin retipeo manual (script Python leyendo el .xlsx directo a dict).
- **Primer diseño (incorrecto):** promediar el Kc de los cultivos ponderado por % de superficie y
  correr una sola cadena `cadena_agronomica()` para la "mezcla". El usuario subió el HTML fuente
  de otra app hermana, **Scall** (`scalldisenoV20.html` — una calculadora de captación de agua
  lluvia, no de riego como se asumió inicialmente), pidiendo revisar su pestaña "Demanda" para
  ver "formato y tipo de combinación" de cultivos — sin decir que había un error, solo pidiendo
  comparar metodologías antes de decidir el push.
- **Hallazgo al leer Scall:** su `calcDem()` NO promedia Kc entre cultivos — calcula la demanda de
  CADA cultivo por separado (con su Kc propio) y **suma los volúmenes** resultantes, cada uno
  multiplicado por SU PROPIA superficie (`S.dem[i] += bruta*c.sup`). Promediar Kc antes de
  calcular distorsiona el resultado cuando los cultivos tienen curvas muy distintas. Se rediseñó
  siguiendo ese criterio: demanda bruta diaria por cultivo (ETc/Ef, sin necesitar AD/Dn/Fr — el
  promedio diario da igual con o sin frecuencia de riego) × superficie propia → volumen → suma →
  horas, usando el CAUDAL DE BOMBEO declarado en Hidráulico (no el caudal de la fuente ni la
  pluviometría del emisor) para convertir volumen a horas.
- Verificado con render Jinja + `node --check` del JS extraído + un caso numérico realista
  (Python, con la tabla Kc real) antes de pedir el visto bueno — todo dio resultados sanos.
- **El usuario aprobó y se pusheó** ("Vamos con el Commit+push"). Inmediatamente después cayó en
  la cuenta de que todo el pedido era para la app de **Revisión Fotovoltaico** (`fotovoltaico_
  riego_v9.html`), no para Revisor CNR — el chequeo FV de esta app trabaja con un solo valor
  diario promedio, no con un motor agronómico multi-cultivo; ese tipo de verificación no
  corresponde acá. **Se revirtió por completo en el commit siguiente**: endpoint
  `/calculos/informe/kc-mensual`, `templates/informe_kc_mensual.html`, el botón en FV.2, y la
  tabla `KC_MENSUAL_MIDESO` de `calculos_riego.py` — sin dejar residuos (verificado con grep).
  Se le entregaron al usuario las instrucciones (metodología + fórmulas + ubicación del botón)
  para pedir la misma funcionalidad en el chat de la app de Revisión Fotovoltaico.
- **Lección:** cuando un pedido de funcionalidad no encaja naturalmente con el chequeo existente
  de la app (acá: pedir un motor agronómico completo dentro del chequeo FV, que normalmente solo
  usa un valor diario), vale la pena confirmar el alcance/la app correcta ANTES de construir,
  no solo después. La instrucción del usuario de retener el push en este caso fue justamente lo
  que evitó que el error llegara a producción.

---

## Revisor Fotovoltaico v15 + Diseñador v119 + capas de suelo + limpieza UI (ago-2026)

**1. Revisor Fotovoltaico actualizado a v15 (`fotovoltaico_riego_v9.html` se mantiene sin
borrar).** El usuario subió el JSON real que había exportado con la v9 vieja y notó que la v15
agrega dos campos nuevos al formato de intercambio: `bombeo.caudalDisenoLs` y
`bombeo.verificacionKc`.
- `caudalDisenoLs`: confirmado por lectura directa del HTML fuente (`aplicarProyectoJSON`/
  `construirProyectoJSON`) que corresponde 1:1 a `agro.declarado.caudal_diseno_ls` — un campo que
  YA existe en el Chequeo Agronómico (comparado ahí contra el caudal de operación calculado, no
  es nuevo). Se agregó a `exportar_para_revisor_fv()` en main.py. **Con 2 sistemas de riego se
  exporta el caudal MAYOR entre ambos** (pedido explícito del usuario en el mismo hilo: "usar
  siempre el Caudal mayor, porque es el que más exige" — la bomba única del proyecto debe cubrir
  el caso más exigente).
- `verificacionKc` (estación DGA + cultivos con trimestre/método/superficie): es el panel de
  verificación de horas de riego por Kc mensual que el Revisor FV agregó siguiendo las
  instrucciones que se le dieron la sesión anterior (ver sección de arriba, "Fix comparación FV +
  intento fallido...") — es estado propio de ESA app (el revisor lo tipea directo ahí), no un
  dato que Revisor CNR extraiga de documentos. Confirmado que NO corresponde exportarlo desde
  acá — coherente con la decisión de la sesión anterior de que ese tipo de verificación
  multi-cultivo es dominio del Revisor Fotovoltaico.

**2. Diseñador de Riego actualizado a v112→v119** (`disenador_riego_v114.html` se mantiene sin
borrar, mismo patrón). Referencias de versión actualizadas en `calculos.html`,
`exportar_disenador.py`, `main.py` (comentarios/docstrings).

**3. Desglose de Humedad Aprovechable por capas de suelo — Aspersión y Carrete.** El usuario pidió
"ver si se puede implementar" una funcionalidad nueva del Diseñador v119: en vez de un CC/PMP/Da/
Prof. radicular uniforme para todo el perfil de suelo, permite declarar varias capas (horizontes)
con su propia textura/CC/PMP/Da, y el AD total sale de sumar el aporte de cada capa. Confirmado
por diff línea a línea entre v114 y v119 que el feature es EXCLUSIVO de Aspersión y Carrete (no
Goteo, que ya no usa AD en absoluto desde antes; no Microaspersión, que no lo recibió).
- `calculos_riego.py`: `SUELO_DEFAULT_POR_TEXTURA` (5 texturas → CC/PMP/Da referenciales, mismos
  valores que la tabla `SDB` del Diseñador) y `ad_por_capas(capas)` — por capa, Altura[mm] =
  (Hasta−Desde)×10, Ha_capa = (CC−PMP)/100×Da×Altura; AD total = Σ Ha_capa. Capas con datos
  incompletos, Hasta≤Desde o CC≤PMP se descartan silenciosamente (mismo criterio del Diseñador:
  nunca calcula con una capa a medio llenar).
- `cadena_agronomica()` gana `ad_mm_override` — si se pasa, reemplaza el cálculo de AD de capa
  única sin tocar el resto de la cadena (Dn=AD×fa, Fr=Dn/ETc, etc., todas iguales).
- `main.py`: `_agronomico_calculo()` detecta `capas_suelo` válidas (solo si `sistema_riego` es
  Aspersión o Carrete) y relaja el requisito de CC/PMP/Da/Prof. radicular — mismo patrón que ya
  existía para Goteo (alta frecuencia). `calculos_guardar_agronomico()` persiste hasta
  `N_CAPAS_SUELO = 6` capas por sistema (mismo tope que `N_TRAMOS_HIDRAULICOS`).
- `calculos.html`: checkbox "Desglose de Humedad Aprovechable por capas de suelo" (mismo texto
  que el Diseñador) que revela filas agregar/eliminar por capa (Desde/Hasta/Textura/CC/PMP/Da),
  con la textura autocompletando CC/PMP/Da — mismo patrón de UI que los tramos hidráulicos
  (`agregarCapa`/`eliminarCapa`/`renderCapas`, con `name` attrs en los inputs generados por JS
  para que viajen con el submit normal del form, sin campos ocultos duplicados). El recálculo en
  vivo (`recalcAgroSistema`) usa `calcAdCapas(p)` para obtener el AD desde las capas cuando el
  checkbox está activo, y solo entonces relaja el `base` (lista de campos obligatorios) para no
  exigir CC/PMP/Da/Prof. Verificado con `node --check` sobre el bloque `<script>` completo y un
  render Jinja end-to-end (checkbox `checked`, caja `display:block`, JSON de hidratación) antes
  de pushear.
- **Nota para revisar en próxima sesión:** implementado y verificado con datos de prueba
  (aritmética + render), pero aún no probado por el usuario con un proyecto real.

**4. Limpieza de UI en `proyecto.html`** (pedido explícito, "son redundantes y no aportan"):
- Los badges "Tipo revisión: Técnica/Legal" y el badge de estado (`{{ proyecto.estado }}`) que
  aparecían antes del widget de costo se eliminaron — el badge de estado duplicaba al botón de
  estado (`● En revisión ▾`) que ya está más a la derecha en la misma fila y además permite
  cambiarlo, así que no se perdió información. Reemplazados por un texto simple "Costo API:".
- La franja verde "Concurso xxx — bases cargadas (N caracteres)" se eliminó (esa info ya está en
  la pestaña de Concurso). Se mantuvo la franja naranja de advertencia cuando el concurso NO
  tiene bases cargadas — esa sí es información accionable (los análisis no podrán verificar
  cumplimiento de bases), no redundante.

**5. Ajuste visual de la fila de capas de suelo (mismo día, follow-up):** el usuario pidió que
cada capa quede en una sola línea sin comprimirse (`flex-wrap:nowrap` + `flex-shrink:0` en cada
campo, `overflow-x:auto` de respaldo en el contenedor), el botón de eliminar solo con el símbolo
"×" (antes "× eliminar"), el `<select>` de textura al ancho de su opción más larga ("Franco-
Arcilloso", 150→165px) y los campos CC/PMP/Da un 33% más angostos (75→50px, 75→50px, 80→53px,
con placeholders acortados a "CC %"/"PMP %"/"Da" para que no se corten).

---

## Auditoría técnica del motor de revisión de Aspersión + 10 errores reales (ago-2026)

El usuario pidió una auditoría formal, en dos partes: (1) un pedido de 20 secciones actuando como
"ingeniero especialista en diseño agronómico e hidráulico" + "auditor de sistemas de revisión
automatizados", cubriendo unidades, demanda neta/bruta, posturas vs. sectores, balance hídrico,
acumulador, hidráulica, y una taxonomía de severidad con el principio "NO uses 'no coincide' como
sinónimo de 'está mal'"; (2) los 10 errores reales que la app produjo revisando un proyecto real
de Aspersión (0,86 ha, papas, ETo=4,7mm/día, Kc=1, Ef=75%, CC=55,7%/PMP=28,6%/Da=0,98/Prof=30cm,
agotamiento 50%, caudal fuente=3,7l/s, aspersor con boquilla 5mm/1,5bar, N=10, marco 12×18m,
caudal declarado=3,3l/s, 15h/día disponibles, matriz declarada 75mm en un documento y 90mm en
otro). Reconciliando ambos (7 puntos confirmados tal cual, 1 confirmado pero no dominante en ese
caso puntual, 2 hallazgos nuevos no vistos por ninguno de los dos) se acordó un plan de 7 cambios,
implementados en este orden:

**1. Coherencia cruzada de unidades — aspersor vs. N×Q declarado** (`calculos_riego.py`,
`verificar_unidad_caudal_aspersor()`, nueva función): un caudal de aspersor mal interpretado en
unidades (0,33 "m³/hr" en vez de 0,33 l/s = 1,188 m³/hr) cae dentro de un rango físico plausible
y ningún chequeo de rango lo detecta — solo se delata reconstruyendo N×Q_aspersor de DOS formas
(literal y reinterpretada) y comparando ambas contra el caudal declarado por el consultor. Si la
literal falla pero la reinterpretada coincide, `posible_inversion_unidad=True`. Integrado en
`main.py`/`analyzer.py` (narrativa IA con aviso explícito de inversión de unidad) y
`calculos.html` (JS, misma detección en vivo).

**2. Fix ciclo-vs-día cuando `posturas_dia=0`** (`verificacion_diseno_riego()`): si ni una
postura cabe en un día (horas disponibles insuficientes para T_postura+T_traslado), el código
anterior comparaba el CICLO COMPLETO contra UN SOLO DÍA de horas disponibles (bug propio de una
sesión anterior, reproducía exactamente el "131h vs. 15h/día" que reportó el usuario). Ahora se
agrega un chequeo PRIMARIO siempre calculado en la base correcta: `tiempo_total_ciclo_hr` (N×T)
vs. `horas_disponibles_ciclo_hr` (horas/día × Fr_adj) → `cabe_en_ciclo_ok`, nuevo parámetro
`fr_adj_dias` propagado desde `main.py`/`analyzer.py`. `tiempo_total_dia_hr`/
`cabe_en_horas_disponibles` solo se publican cuando describen un día real (posturas_dia > 0).
Reflejado en `calculos.html` (fila "Ciclo completo vs. frecuencia de riego", antes rotulada
"Días para completar el ciclo...") y ambas Memorias (paso `dias_necesarios` con rama alternativa
en horas).

**3. `caudal_operacion_ls` por reconstrucción N×Q en Aspersión/Carrete** (mismo archivo): la
fórmula Q_requerido/N_sectores es correcta para Goteo/Microaspersión (sectores caudal-
dependientes) pero conceptualmente equivocada para posturas — el caudal que realmente circula
mientras opera una postura lo fija el equipo (N_aspersores×Q_aspersor, o Q_diseño del cañón), no
cuántas posturas hacen falta para cubrir el predio. Confirmado con datos reales: la brecha entre
ambas fórmulas va de 0,5% a 30% según superficie/N° de posturas. Nuevo parámetro
`caudal_postura_ext` en `verificacion_diseno_riego()`, poblado desde `postura_check.
caudal_postura_ls`/`carrete_check.q_diseno_ls` en ambos llamadores; reemplaza a la división
cuando está disponible. Propagado a `calculos.html` (JS) y ambas Memorias (fórmula condicional
según si se usó reconstrucción o división).

**4. Detector de confusión ETc↔Dn** (`analyzer.py`, `calculos.html`, ambas Memorias): mismo
patrón que el detector Db↔Db-diario de una sesión anterior — en el proyecto real, el consultor
declaró "Dn=4,7" que en realidad es la ETc bruta (4,7 mm/día), sin pasar por AD ni el criterio de
agotamiento del suelo. Si lo declarado como Dn coincide con la ETc recalculada pero no con la Dn
recalculada, se señala explícitamente la confusión metodológica en vez de un "no coincide"
genérico.

**5. Fix de inconsistencia interna en el texto de Dn para la IA** (`analyzer.py`): la narrativa
mostraba "Dn recalculada" citando `dn_mm` (AD×criterio, sin ajustar por Fr) pero la comparación
contra lo declarado usaba `dn_adj_mm` (ETc×Fr_adj, una magnitud distinta que solo alimenta la Db)
— dos números distintos llamados "el recálculo" sin distinguirlos, inconsistente además con
`calculos.html`/ambas Memorias, que siempre compararon contra `dn_mm`. Corregido para comparar
siempre contra `dn_mm`, con una línea nueva "Dn AJUSTADA" explicando la diferencia.

**6. Redacción suavizada de "acumulador no requerido"** (`analyzer.py`, `calculos.html`, ambas
Memorias): el texto anterior ("no requerido — el caudal de operación no supera al disponible")
se leía como que el acumulador declarado no tiene ninguna justificación, cuando el chequeo
automático solo descarta DOS causas (déficit de caudal instantáneo, déficit de volumen diario) y
no cualquier motivo de ingeniería del consultor (regulación de presión, golpe de ariete,
filtrado...). Nueva redacción, a pedido del usuario: "No se evidencia necesidad de acumulación
por déficit de caudal instantáneo ni por déficit de volumen diario. Se requiere verificar la
justificación específica del acumulador declarado." — con una rama adicional si el balance diario
de volumen SÍ muestra déficit (para no afirmar algo falso).

**7. Inconsistencia documental de diámetro** (`analyzer.py`, checklist de ítems SEP, NO el
Chequeo determinístico): el usuario aclaró que este caso (75mm en la Memoria Hidráulica vs. 90mm
en los Planos) es temática de la REVISIÓN POR ÍTEMS (`diseno_hidraulico`/`coherencia`), no del
Chequeo de cálculos — la IA ya recibe todos los documentos del ítem juntos en una sola llamada,
así que basta con instruirla a comparar activamente el mismo dato entre documentos y declarar
"INCONSISTENCIA DOCUMENTAL" citando cada documento y su valor, sin elegir uno en silencio. Se
agregó un bullet nuevo en `diseno_hidraulico` (sección RED HIDRÁULICA, que de paso se corrigió
para reflejar el punto 3 de arriba) y otro en `coherencia` (lista de ejemplos de relación entre
documentos), generalizado a otros datos que puedan repetirse (longitud, material, presión,
caudal).

**Validación:** los 7 cambios se verificaron con el caso numérico completo del usuario —
reproduciendo tanto el escenario CON el bug de unidad (VA=1,53mm/hr, tiempo_total_ciclo_hr=131,07h
vs. horas_disponibles_ciclo_hr=120h → `cabe_en_ciclo_ok=False`, ya no comparado contra 15h de un
solo día) como el escenario CORRECTO (VA=5,50mm/hr, T=9,12h/postura, 4 posturas×9,12≈36,5h,
caudal_operacion_ls=3,3 l/s exacto vs. declarado — "cadena coherente" tal como pedía el prompt
original) — además de `py_compile` en los 4 módulos tocados, `get_template()` de los 3 templates
afectados a través de la propia app (no un `Environment` aislado, por los filtros custom), y
`node --check` sobre el `<script>` completo de `calculos.html` con las expresiones Jinja
reemplazadas por literales.

**Archivos tocados:** `calculos_riego.py` (nueva función + 2 parámetros nuevos en
`verificacion_diseno_riego()` + restructuración del bloque tiempo/caudal), `main.py` (propagación
de parámetros + `_rellenar_none`/`_CAMPOS_CALC_INFORME`), `analyzer.py` (narrativa IA + 2 bullets
de checklist), `exportar_disenador.py` (solo docstring, los campos nuevos son verificación del
Revisor, no parámetros de diseño del Diseñador — no se exportan, documentado el porqué),
`templates/calculos.html`, `templates/informe_calculo.html`, `templates/informe_calculo_completo.html`.

---

## Follow-up mismo día: caso real del consultor + 2° patrón de error en el caudal del aspersor

El usuario probó los 7 fixes en la app y reportó dos cosas del mismo caso real (proyecto con
Aspersor "FUNNY", boquilla 5mm, 1,5bar, N°=10, Caudal de Operación=3,3 l/s, marco 12×18m):

**1. Bug de UI menor:** el campo "Caudal del aspersor (m³/hr)" en `calculos.html` tenía
`step="0.01"`, que rechaza valores de 3 decimales (ej. 1,188, el valor reconstruido
correctamente en este caso) con el mensaje nativo del navegador "los valores válidos están entre
1,18 y 1,19". Cambiado a `step="any"`, igual que otros campos que también reciben valores
reconstruidos (`superficie_riego_ha`, `presion_emisor_mca`, caudal de tramos).

**2. Segundo patrón de error real, distinto del "inversión de unidad" (tarea #9):** el
expediente de este consultor NO da el caudal de un aspersor individual — solo trae una tabla con
"Caudal de Operación: 3,3 l/s" (agregado de LOS 10 aspersores juntos) + "Número de Aspersores:
10". La extracción copió el "3,3" directo en `caudal_aspersor_m3h` (sin dividir por 10 ni
convertir la unidad), muy distinto del caso de inversión de unidad ya cubierto (ahí SÍ había un
valor individual, solo con la unidad mal interpretada). Con estos números, ninguna de las dos
reconstrucciones de `verificar_unidad_caudal_aspersor()` (literal N×Q/3,6, reinterpretada N×Q)
se acerca al declarado — el chequeo existente no lo detectaba.

**Fix, mismo patrón "aditivo" de siempre:**
- `calculos_riego.py` — `verificar_unidad_caudal_aspersor()` gana un tercer diagnóstico,
  `posible_caudal_agregado_no_individual`: compara `caudal_aspersor_m3h` DIRECTO (sin
  transformar) contra `caudal_declarado_ls`; si coinciden casi exactos y hay más de un aspersor,
  es el mismo número duplicado en dos campos de significado distinto. Reconstruye el valor
  correcto como `caudal_aspersor_reconstruido_m3h = (caudal_declarado_ls / n_aspersores) × 3,6`.
  Verificado con los números reales del usuario: `verificar_unidad_caudal_aspersor(3.3, 10, 3.3)`
  → `{'posible_caudal_agregado_no_individual': True, 'caudal_aspersor_reconstruido_m3h': 1.188}`.
- `main.py` — el nuevo campo booleano se deja FUERA de `_rellenar_none` (mismo criterio que
  `posible_inversion_unidad`, semántica `is defined`); `caudal_aspersor_reconstruido_m3h` sí se
  agrega a la lista de `postura_check` (semántica `is not none`, como sus pares numéricos).
- `analyzer.py` — nuevo bloque de advertencia `elif unidad_check.get("posible_caudal_agregado_no_individual")`
  en la narrativa IA, paralelo al de inversión de unidad; el mensaje "no coincide con el
  recálculo" también referencia esta advertencia cuando corresponde. Además, la propia
  instrucción de EXTRACCIÓN (`prompt` de datos agronómicos) gana un párrafo nuevo explicando
  este patrón exacto con el mismo ejemplo numérico, para que la próxima vez la IA divida por N°
  de aspersores en vez de copiar el agregado — ataca la causa en la extracción, no solo el
  síntoma en la verificación.
- `templates/calculos.html` (JS) y ambas Memorias — mismo diagnóstico y mensaje reflejados en el
  Chequeo interactivo y en la Memoria de Cálculo, con el mismo texto explicativo.
- Validado con `py_compile`, `get_template()` de los 3 templates vía la app, y `node --check`
  del `<script>` completo de `calculos.html`.

---

## Bug real y grave: Da (densidad aparente) en kg/m³ sin convertir + gap de capas en analyzer.py

El usuario subió la Memoria de Cálculo Completa real generada tras los fixes anteriores, pidiendo
evaluar su efectividad. Los 7+2 fixes previos se confirmaron TODOS funcionando correctamente en
el documento real (Q_postura=3,3 l/s coincide exacto, caudal de operación por N×Q coincide,
ciclo-vs-Fr ya no compara contra un solo día, redacción del acumulador suavizada, detectores
ETc↔Dn y Db↔Db-diario disparando bien) — pero apareció un bug nuevo, grave, no relacionado:

**AD = 79.745,48 mm en vez de ~79,7 mm** (mismo síntoma que el usuario había reportado antes como
"typo mío" — resultó ser un bug real). Causa raíz encontrada en la tabla de capas de la Memoria:
la Capa 1 declaraba **Da = 981,35 g/cc** — físicamente imposible (ningún suelo real supera ~2,2
g/cc) — casi con certeza 981,35 **kg/m³** sin convertir (=0,98135 g/cc, un valor normal). El error
se arrastraba en cascada: Fr=8.484 días, Db=53.166 mm, T.postura=9.666 hr, y generaba al menos
una observación FALSA contra un valor del consultor (9,12 hr/postura) que en realidad era
correcto.

**Fix — coherencia física de Da, mismo principio que el caudal del aspersor pero SIN ambigüedad
de interpretación** (acá solo hay UN valor físicamente posible):
- `calculos_riego.py` — `_normalizar_da(da)` (nueva, `DA_MAX_PLAUSIBLE=5.0` g/cm³): si Da supera
  el umbral, la corrige (÷1.000) y avisa. Integrada en `ad_por_capas()` (por capa — cada capa
  guarda `da_usada` y, si corresponde, `posible_unidad_da_kgm3`; el total también lo hereda) Y en
  `cadena_agronomica()` (capa única). Verificado con los datos reales exactos del documento:
  `ad_por_capas([...Da=981.35...], prof_radicular_cm=30)` → `ad_total_mm=79.75` (antes 79745.48),
  `posible_unidad_da_kgm3=True`.
- **Hallazgo colateral, igual de importante:** `analyzer.py` — `_bloque_verificacion_agronomica_
  sistema()` (la función que arma el texto agronómico que RECIBE LA IA para generar
  observaciones en la revisión por ítems) NUNCA tuvo el fallback a `capas_suelo` que
  `_agronomico_calculo()` en `main.py` sí tiene — exigía `cc_pct`/`pmp_pct`/`da`/
  `prof_radicular_cm` SIEMPRE para Aspersión/Carrete, incluso cuando el proyecto usa el desglose
  por capas (que deja esos 4 campos en None a propósito). Efecto: para CUALQUIER proyecto
  Aspersión/Carrete con desglose por capas, el bloque de verificación agronómica completo se
  descartaba en silencio — la IA nunca veía AD/Dn/Fr/Db recalculados ni ninguna comparación
  contra lo declarado, para ese sistema. Corregido con el mismo patrón de `main.py`: calcula
  `capas_calc` primero, y si hay capas válidas, la `base` de campos exigidos cae a solo
  `kc`/`eto_dia_mm`/`factor_agotamiento_pct`/`eficiencia_pct` (usando `ad_mm_override`). Se
  agregó además el aviso de Da explícito para la IA (dos variantes: por capas y capa única).
  Verificado con los datos reales completos del proyecto: la cadena ahora da exactamente lo
  esperado (AD=79,75mm, Fr=8 días, Dn_adj=37,6mm, T.postura=9,12hr, 4 posturas×9,12≈36,46hr,
  Caudal de operación=3,3 l/s — reproduce EXACTO el ejemplo numérico original del usuario) y el
  volumen mínimo del acumulador ahora muestra correctamente un déficit real (309.731 L
  necesarios vs. 107.000 L declarados — antes, con el bug, daba 0 L necesarios, un FALSO
  NEGATIVO que ocultaba un problema real de dimensionamiento).
- `main.py` — `posible_unidad_da_kgm3`/`da_usada` documentados en la lista de campos NO
  normalizados (semántica `is defined`, mismo criterio que `posible_inversion_unidad`).
- `templates/calculos.html` (JS) — `normalizarDa()` nueva, misma lógica y umbral, aplicada en
  `calcAdCapas()` y en el cálculo de AD de capa única; nueva fila de nota `agro-ad-nota`
  (la fila de AD no tenía `<span>` de nota antes).
- Ambas Memorias — nueva columna "Da usada" en la tabla de capas (fila resaltada si hubo
  corrección), aviso explícito arriba de la tabla, y aviso equivalente en el caso de capa única.
  De paso se corrigió en `informe_calculo_completo.html` que la fórmula de AD de capa única
  (mostrada al lector, no el cálculo real) omitía el factor de conversión Prof(cm)→mm (÷100×1000)
  — mostraba "× Prof" en vez de "× (Prof/100) × 1000"; `informe_calculo.html` ya la tenía bien.
- `exportar_disenador.py` — sin cambio de comportamiento, pero se documentó explícitamente que
  `da` se exporta TAL CUAL lo declaró el consultor (no el valor corregido de Revisor) — el export
  es un traspaso de lo declarado al Diseñador de Riego, no la interpretación de Revisor.
- El prompt de EXTRACCIÓN (`analyzer.py`) ganó guía de unidades para "da" (g/cm³, con ejemplo de
  conversión desde kg/m³ y rango físico plausible 0,8-1,8), mismo patrón que ya existía para
  `caudal_aspersor_m3h` — ataca la causa en el origen, no solo el síntoma en la verificación.
- Validado con `py_compile` de los 5 módulos tocados, `get_template()` de los 3 templates vía la
  app, `node --check` del `<script>` completo de `calculos.html`, y una prueba end-to-end con los
  datos EXACTOS del documento real (`main._agronomico_calculo()` y
  `analyzer._bloque_verificacion_agronomica_sistema()`) confirmando que toda la cadena reproduce
  los números correctos y que el aviso de Da aparece con el diagnóstico y la cifra corregida
  exactos.

---

## Cierre del arco de auditoría: se abandona el caso de extracción de caudal agregado + bug encontrado en el Diseñador de Riego (ago-2026)

**Se refuerza el prompt de extracción (commit 846e94e)** con el mismo patrón de "dos pasos
explícitos numerados" para el caso "Caudal de Operación agregado + N° aspersores, sin caudal
individual" — el usuario volvió a re-extraer y **el resultado siguió siendo el mismo (0,33
m³/hr en vez de 1,188)**: la IA divide el agregado por N° de aspersores pero sigue sin aplicar
el ×3,6 final. Confirmado en la Memoria real re-generada: el chequeo `posible_inversion_unidad`
sí lo detectó y diagnosticó correctamente igual (mismo patrón que el caso original de inversión
de unidad — 0,33 es exactamente el valor SIN convertir, así que cae en la misma detección).

**Decisión del usuario, compartida:** dejar de insistir en este caso puntual de extracción. Ya
van dos rondas de prompt cada vez más explícito sin resultado, y el chequeo de coherencia
determinístico sigue funcionando como red de seguridad — el review no queda ciego ni silencioso
aunque la extracción falle en este caso específico, solo arrastra alertas en cascada (VA/tiempo
por postura/ciclo) que el revisor puede identificar como consecuencia del mismo error ya
señalado. Costo/beneficio de seguir puliendo el prompt ya no compensa frente a la diversidad real
de formatos con que los consultores entregan sus memorias (excel con fórmulas, PDF con
fórmulas+resultados, solo resultados finales, o mínimos indispensables) — ese es un problema de
variabilidad documental que ningún prompt de extracción resuelve por completo.

**Bug real encontrado en el Diseñador de Riego (`static/disenador_riego_v123.html`, APP
HERMANA — no se toca desde este repo) — investigado a raíz del mismo caso:** la tabla "Cuadro 1
— Resumen Diseño por Sector (ITT-03 CNR)" (aparece en `renderSectores()` línea ~3661 y dentro de
`buildInfHtml()` línea ~4803) tiene la columna "Q emisor" con encabezado hardcodeado "l/hr" —
correcto para Goteo/Microaspersión (`R.GE.qem`/`R.ME.qem`, del catálogo `EMISORES`, genuinamente
l/hr), pero **incorrecto para Aspersión**: `R.ASP.qem` (armado en `calcAspP()` línea ~2241) es
un alias directo de `qAsp`, el caudal del aspersor en **m³/hr** (confirmado contra la sección
"Diseño del Aspersor" del mismo informe, línea ~4625, que sí rotula "m³/hr" correctamente para
el mismo dato). Efecto: en un proyecto Aspersión, el Cuadro 1 oficial ITT-03 muestra "Q emisor:
1,188 l/hr" cuando en realidad son 1,188 m³/hr — 1.000 veces distinto de lo que dice la etiqueta.
Carrete tiene su propio branch de tabla con headers propios y correctos ("Q cañón / m³/hr"), no
está afectado.

**No se corrigió en esta sesión** (vive en el código del Diseñador de Riego, fuera de este
repo/proyecto) — se le entregó al usuario en el chat un prompt preciso, listo para copiar a la
sesión que mantiene esa app, con la ubicación exacta (archivo, funciones, líneas aproximadas),
el diagnóstico completo, y la corrección recomendada (header condicional por sistema, mismo
patrón que ya usa el branch `sys==='car'` un poco más arriba en el mismo archivo — no forzar una
conversión a l/hr no estándar para aspersores). Pendiente que el usuario lo lleve a esa sesión.

---

## Diseñador de Riego v123 → v125 (ago-2026)

El usuario preguntó, con muy buen criterio, si el Diseñador de Riego cometía los mismos errores
de fondo que se venían corrigiendo en Revisor (división vs. reconstrucción, posturas/ciclo, Da
sin control de unidad). Se investigó el código de `static/disenador_riego_v123.html` y se
confirmaron DOS bugs reales, análogos a los de Revisor pero más graves — viven en el DISEÑO
mismo, no solo en su verificación:

1. **Sin control de unidad de Da** en `_calcCapasGenerico()` (línea ~2419, compartida por
   Aspersión y Carrete) — mismo riesgo de AD ×1000 que se encontró y corrigió en Revisor.
2. **Aspersión sin chequeo de días necesarios** en `calcAspP()` (línea ~2226) — Carrete (`calcCA()`,
   línea ~2534) ya tenía `diasNec`/aviso cuando `nPostDia<1` (ni una postura cabe en un día);
   Aspersión no, y encima rotulaba `mcard('Posturas Tot.', nPost, '= Fr días')` asumiendo sin
   verificar que 1 postura = 1 día.

Se entregó un prompt preciso en el chat (ubicaciones exactas, mismo patrón que el prompt anterior
del Cuadro 1) para que el usuario lo lleve a la sesión que mantiene el Diseñador.

**El usuario volvió con `disenador_riego_v125.html` ya corregido.** Se verificó el diff completo
contra la v123 (vía `git show HEAD:static/disenador_riego_v123.html`, 178 líneas de diff) antes
de aceptarlo:

- ✅ **Bug 1 corregido:** nueva función `_checkDaPlausible(da)` (`if(da>5) return {da:da/1000,
  alerta:true,...}`), aplicada en `_calcCapasGenerico()` (Aspersión Y Carrete) Y en `calcMA()`
  (Microaspersión — el usuario/dev revisó por su cuenta si aplicaba ahí también, y sí). Nunca
  corrige en silencio: siempre deja un aviso `⚠ Da declarada (...) parece estar en kg/m³, no
  g/cc` junto al resultado de la capa afectada. Mismo umbral (`da>5`) y misma fórmula
  (`da/1000`) que `_normalizar_da()` de Revisor — sin coordinación explícita, llegaron al mismo
  criterio por ser la única interpretación físicamente plausible.
- ✅ **Bug 2 corregido:** `calcAspP()` ahora calcula `diasNec=nPostDia>0?Math.ceil(nPost/nPostDia):null`
  (idéntico a Carrete), lo agrega a `R.ASP`, agrega la misma alerta `nPostDia<1`, y separa el
  mcard en "N° Posturas" + "Días Necesarios" (antes "Posturas Tot. = Fr días", la etiqueta
  engañosa que asumía sin verificar).
- 🎁 **2 fixes no pedidos, encontrados y corregidos por el dev de esa sesión:**
  - El INFORME (`buildInfHtml()`) recalculaba Fr_adj con `Math.floor` en línea, una fórmula
    STALE/duplicada que ya no coincidía con el criterio de redondeo (`Math.round`) que el resto
    de la app usa desde hace tiempo — el informe podía mostrar un Fr distinto al que realmente
    usó el diseño. Corregido leyendo `_ag_inf.frAdj` (el valor ya calculado) en vez de
    recalcular. Mismo texto del informe actualizado ("redondeo(Fr real) → entero más cercano" en
    vez de "⌊Fr real⌋ → entero inferior").
  - El catálogo `EMISORES` (usado también para cañón/aspersor al elegir un modelo) está en
    l/hr, pero se copiaba directo a los campos `c-desc`/`a-qasp`, que están en m³/hr — corregido
    con conversión `/1000` al setear esos campos desde el catálogo.
  - De paso, el informe ahora distingue en su texto si el AD viene de capas (`Σ Ha_capa`) o de
    capa única, en vez de mostrar siempre la fórmula de capa única aunque el cálculo real usara
    capas — mismo tipo de inconsistencia de display que se corrigió en las Memorias de Revisor.

**El bug del Cuadro 1 "l/hr" (prompt anterior, sesión previa) NO está corregido en este diff** —
verificado con grep, no aparece ningún cambio en `renderSectores()`/`buildInfHtml()` alrededor
del header `Q emisor<br><small>l/hr</small>`. Sigue pendiente, hay que confirmar con el usuario
si ese prompt se le entregó al mismo dev o si falta llevarlo.

**Cambio mecánico en este repo:** `git mv` (detectado automático por `git rm` + `git add`) de
`static/disenador_riego_v123.html` → `static/disenador_riego_v125.html`; actualizado el link en
`templates/_apps_menu.html` y las menciones de nombre de archivo en comentarios/docstrings de
`calculos_riego.py`, `exportar_disenador.py` y `CLAUDE.md` (2 lugares: listado de `static/` y la
Regla 10 sobre confirmar IDs de export). No se tocó `exportar_disenador.py` en su lógica — se
comparó el diff completo y ningún `id`/`class`/`name` de campo cambió entre v123 y v125, solo
lógica interna y textos de display, así que el mapeo de exportación sigue siendo válido.

---

## Diseñador de Riego v125 → v126: se cierra el bug del Cuadro 1 (ago-2026)

**Error de proceso detectado por el usuario:** el prompt del bug "Cuadro 1 rotula 'l/hr' un valor
que en Aspersión es m³/hr" se había entregado en una sesión ANTERIOR a la del prompt de Da/días-
necesarios — al armar ESE segundo prompt no se volvió a incluir el pendiente del primero, así que
se perdió (no es que el otro Claude lo ignorara, nunca se lo pasaron). Corregido reconstruyendo
el prompt con líneas exactas contra el archivo v125 real (no v123, que ya no correspondía) y
agregada la Regla 11 a CLAUDE.md: revisar pendientes de rondas anteriores del mismo tema antes de
armar un prompt de handoff nuevo, siempre incluirlos.

**El usuario volvió con `disenador_riego_v126.html` ya corregido.** Diff contra v125: 3 líneas
(1 línea de código + 2 de comentario), en `renderSectores()` — decidieron mantener el header
"Q emisor / l/hr" FIJO (según el formato oficial del Cuadro 1 ITT-03 — opción que el prompt había
dejado abierta a confirmar) y en cambio CONVERTIR el valor de Aspersión antes de mostrarlo:
`qem3=ge?fd((sys==='asp'?(ge.qem||0)*1000:(ge.qem||0)),3):'—'` (m³/hr×1000→l/hr, solo para
Aspersión). Solución más simple que la sugerida (header condicional) y igual de correcta.

Un solo punto de cambio basta para las dos ubicaciones que originalmente se habían señalado
(`renderSectores()` y el Cuadro 1 dentro de `buildInfHtml()`) porque **no son dos cálculos
independientes**: `buildInfHtml()` lee `qem` desde `lsGet('dr_cuadro1_'+sys,[])`, el mismo array
`saved` que `renderSectores()` construye/actualiza y persiste en localStorage — no lo recalcula
por su cuenta. Corrigiendo el único punto donde se calcula `qem3`, ambas vistas quedan
correctas. (Detalle menor, no perseguido: el loop que "refresca" filas YA guardadas en
`renderSectores()` no toca `row.qem` — solo `cultivo`/`kc`/`pp`/`tRiego`/`sup`/`qSec` — así que
una fila creada ANTES de este fix podría quedar con el valor viejo hasta que el usuario regenere
el Cuadro, ej. agregando/quitando un sector. No es el bug reportado, es una limitación general de
ese patrón de refresco parcial que aplica igual a otros campos.)

**Con esto se cierran los 3 bugs del Diseñador de Riego encontrados en esta auditoría** (Da fuera
de rango, Aspersión sin días-necesarios, Cuadro 1 l/hr) — los tres verificados presentes y
corregidos, confirmado línea por línea contra el diff real en cada actualización (v123→v125→v126),
nunca aceptado "de oídas".

**Cambio mecánico en este repo:** mismo patrón que la actualización anterior — `git mv` de
`static/disenador_riego_v125.html` → `static/disenador_riego_v126.html`, link en
`_apps_menu.html`, comentarios en `calculos_riego.py`/`exportar_disenador.py`, y las 3 menciones
en `CLAUDE.md`. Sin cambios en `exportar_disenador.py`: diff de 3 líneas, ningún campo tocado.

---

## Memoria Completa: V/Hf en blanco en la tabla de tramos hidráulicos (ago-2026)

**Reporte del usuario:** en la Memoria de Cálculo Completa, sección Diseño hidráulico, la tabla
de tramos no mostraba Velocidad calculada ni Pérdida de carga calculada (columnas en blanco),
pese a que el Chequeo interactivo (`calculos.html`) sí las calcula y muestra bien para el mismo
proyecto.

**Causa:** `templates/informe_calculo_completo.html` (sección "Diseño hidráulico — tramos de
tubería", ~línea 484-486) leía los campos calculados PLANOS: `t.velocidad_ms`, `t.hf_mca`,
`t.velocidad_ok`. Ninguno de los tres existe en esa forma. `main.py`'s `_tramos_con_calculo()`
(usada tanto por el Chequeo como por ambas Memorias, vía `_normalizar_sistema_informe()`) adjunta
el resultado de Hazen-Williams ANIDADO: `t["calculo"] = calculos_riego.evaluar_tramo(...)`, es
decir `t.calculo.velocidad_ms` / `t.calculo.hf_mca` / `t.calculo.alerta` (no existe ningún
`velocidad_ok` en todo el código — era una referencia inventada, solo en esta plantilla).
Como Jinja trata un atributo inexistente como `Undefined`, y `Undefined is not none` evalúa
`True`, el `{% if t.velocidad_ms is not none %}` pasaba pero `num(t.velocidad_ms)` no tenía nada
que mostrar — mismo patrón de trampa Jinja que otros bugs de esta sesión (Da, agronómico).

Se confirmó por grep que `informe_calculo.html` (Memoria por sistema) y `calculos.html` YA usaban
la ruta anidada correcta (`t.calculo.velocidad_ms`, `t.calculo.alerta`) — el bug era exclusivo de
`informe_calculo_completo.html`. El motor de cálculo (`calculos_riego.evaluar_tramo()`) nunca
estuvo mal: probado con datos reales de un documento (`q_ls=3.7, d_mm=81.4, l_m=430.0`) devuelve
`velocidad_ms=0.71, hf_mca=4.098` correctamente.

**Fix:** corregidas las dos celdas para leer `t.calculo.velocidad_ms` / `t.calculo.hf_mca`
(con guarda `t.calculo and ...`), y usar `t.calculo.alerta` para decidir la clase `alerta`/`ok`
(en vez del inexistente `velocidad_ok`), agregando además el texto de la alerta bajo el valor
cuando corresponde — mismo comportamiento visual que ya tenía `informe_calculo.html`. Solo
plantilla, sin cambios en `calculos_riego.py` ni `main.py`. Validado importando la plantilla vía
`main.templates.env.get_template(...)` (Jinja real, con los filtros custom del proyecto).
Commit `8cf4a61`.

---

## Caudal por turnos (acumulador) + CDT por ruta crítica (ago-2026)

El usuario planteó dos temas de ingeniería, con análisis y propuesta discutidos antes de
implementar (no fixes reactivos a un bug reportado, sino mejoras conceptuales del motor):

**1. Acumulador y caudal "eventual"/por turnos.** Reporte: proyectos con caudal inscrito alto
pero de uso intermitente (turnos de una comunidad de canalistas, ej. disponible solo ciertas
horas a la semana) — la app comparaba ese caudal como si fuera continuo 24h y concluía "sobra
caudal, no hace falta acumulador" cuando el problema real es de continuidad, no de magnitud.
Distinto del "derecho eventual" de la DGA/ITT-01 (categoría legal, factor ×0,5, chequeo textual
del ítem de disponibilidad de aguas — no vive en `calculos_riego.py` y no se tocó).

Fix: nuevo parámetro `horas_disponibles_turno_semana` en `verificacion_diseno_riego()`. Si se
declara, deriva `caudal_disponible_efectivo_ls = caudal_disponible_ls × horas_turno_semana/168`
(caudal promedio equivalente) y lo usa — en vez del nominal — en las verificaciones que son
preguntas de BALANCE DE VOLUMEN en el tiempo: `superficie_segura_ha`, balance diario
(`v_fuente_dia_l`/`balance_diario_ok`), `acumulador_requerido`, `volumen_minimo_estanque_l` y
sus datos informativos (`delta_q_estanque_ls`/`autonomia_estanque_hr`/
`tiempo_llenado_estanque_hr`). Deliberadamente NO afecta `n_sectores`/`tiempo_riego_hr`/
`caudal_operacion_ls` (dimensionamiento de red — el caudal que circula MIENTRAS el turno está
abierto es el nominal, no el promedio; reducirlo ahí sería un error distinto). Sin el parámetro
(caso continuo, el de siempre), nominal y efectivo son el mismo valor — comportamiento idéntico
al de antes, verificado con `horas_disponibles_turno_semana=168` reproduciendo exacto el caso
base.

Campo nuevo 100% MANUAL (sin intentar extracción automática) — mismo criterio ya adoptado este
mes para el caso del caudal agregado del aspersor: la diversidad de formatos de los expedientes
hace la extracción poco confiable para un dato tan variable en cómo se redacta.

**2. CDT: suma de todos los tramos vs. ruta crítica.** Reporte: `amt_calculada_m()` sumaba el Hf
de TODOS los tramos declarados sin distinguir si están en serie o son ramales alternativos (ej.
una Secundaria por cada sector, que no operan a la vez) — sobrestimaba la CDT si el consultor
declaraba más de un tramo por nivel jerárquico.

Se encontró que `exportar_disenador.py` ya resolvía un problema hermano:
`_clasificar_tramos_jerarquico()` reconoce tramos como Matriz/Terciaria/Lateral por alias del
`nombre` (substring, sin tildes) y ya sabía que declarar 2+ Laterales es normal (uno por
sector) — resolvía la ambigüedad exportando el "lateral crítico" (el de mayor `longitud_m`, un
proxy). Se unificó la clasificación por alias en `calculos_riego.clasificar_nivel_tramo()`
(antes duplicada en `exportar_disenador.py` como `_ALIAS_TRAMO_JERARQUICO`/
`_normalizar_nombre_tramo` — ahora ese módulo solo importa la función de `calculos_riego`, sin
cambiar su criterio de selección "más largo" para el export).

Nueva función `calculos_riego.tramos_en_ruta_critica(tramos)`: Matriz y tramos sin clasificar
(nombre libre) van SIEMPRE incluidos — troncal en serie, o sin info de jerarquía para tratarlos
como alternativos (se mantiene el comportamiento de sumarlos, decisión del usuario). Terciaria y
Lateral: si hay 2+ tramos del mismo nivel, solo el de MAYOR Hf calculado entra a la CDT (más
preciso que "más largo", que es solo un proxy — acá ya se calcula Hf de todos modos); el resto
queda excluido. Con un único tramo por nivel (el caso típico Matriz→Terciaria→Lateral), el
comportamiento es IDÉNTICO al de antes (se verificó con 3 casos sintéticos: serie pura, dos
ramales paralelos, y tramos sin clasificar — ver commit).

`amt_calculada_m()` ahora usa `tramos_en_ruta_critica()` para decidir qué Hf sumar. `main.py`'s
`_tramos_con_calculo()` marca cada tramo con `en_ruta_critica` (bool) para que la UI lo muestre.

Propagación a los 3 lados (Regla 10):
- `calculos_riego.py`: `clasificar_nivel_tramo()`, `tramos_en_ruta_critica()`,
  `amt_calculada_m()` reescrito; `verificacion_diseno_riego()` con el nuevo parámetro.
- `main.py`: `_tramos_con_calculo()` marca `en_ruta_critica`; `_agronomico_calculo()` pasa
  `horas_disponibles_turno_semana`; nuevo campo en `_CAMPOS_AGRO_INFORME` y en la lista de
  `campos` de `calculos_guardar_agronomico`.
- `analyzer.py`: `_bloque_verificacion_agronomica_sistema()` pasa el nuevo parámetro y agrega el
  párrafo narrativo nominal-vs-efectivo para la IA (mismo texto que ve el revisor).
- `calculos.html`: campo nuevo "Disponible por turno (hr/semana)" junto a Caudal disponible;
  JS `caudalDispEf` (mirror exacto del cálculo Python) reemplaza a `caudalDisp` SOLO en los 4
  bloques de balance de volumen (superficie segura, acumulador requerido, balance diario,
  volumen mínimo/deltaQ/autonomía/tiempo de llenado) — no en el chequeo instantáneo de postura
  ni en N° de sectores, que siguen con el nominal. Nota informativa `agro-sup-info` (neutra, no
  alerta) muestra nominal vs. efectivo cuando hay turno declarado. Tabla de tramos: función
  `clasificarNivelTramo()` (espejo de la de Python) + lógica de ruta crítica en
  `recalcHidraulicoSistema()`, con nota "no incluido en la CDT" en el tramo excluido — validado
  reproduciendo los mismos 3 casos sintéticos en Node, mismos números exactos que Python.
- `informe_calculo.html`/`informe_calculo_completo.html`: fila "Disponible por turno" en datos
  declarados; nota nominal-vs-efectivo antes de la fórmula de superficie segura (que ahora usa
  el efectivo cuando corresponde); marca "no incluido en la CDT" en la tabla de tramos.
- `exportar_disenador.py`: docstring documenta que `horas_disponibles_turno_semana` no tiene
  campo equivalente en el Diseñador (concepto nuevo) — no se exporta. La ruta crítica es solo un
  cambio de CÁLCULO del lado Revisor, no afecta qué se exporta (sigue exportando el tramo crudo
  por nivel, igual que antes).

Validado end-to-end: render real de `informe_calculo.html`/`informe_calculo_completo.html` vía
Jinja con datos sintéticos (turno 10h/semana + 2 Secundarias paralelas) — confirma que el HTML
generado contiene tanto la nota "POR TURNOS" como "no incluido en la CDT". `py_compile` de los
4 módulos tocados, carga de plantilla Jinja real para `calculos.html`, y `node --check` +
ejecución del bloque `<script>` extraído, todos sin errores.

**Pendiente:** el Diseñador de Riego probablemente tiene el mismo par de problemas (asume
caudal continuo; no distingue ruta crítica al sumar tramos para la bomba) — fuera del alcance de
esta sesión. Prompt de handoff entregado al usuario en el chat (no un archivo — Regla 5); no
confirmado si ya se aplicó.

---

## Volumen mínimo del estanque: bug real de ciclo-vs-día (ago-2026)

El usuario probó el campo de caudal por turnos recién agregado y reportó dos cosas: (1) esperaba
un selector "Continuo/Turno" que revelara el campo de horas, no un solo campo (queda como
pregunta abierta, ver más abajo); (2) la fila "Volumen mínimo del estanque" casi siempre decía
"no alcanza", y su intuición era correcta: "si el caudal que llena el estanque es continuo, así
como se saca agua entra agua, se va reponiendo" — sospechaba que el chequeo no modelaba bien esa
reposición continua.

**Diagnóstico confirmado, no fue un malentendido del usuario.** La fórmula (preexistente,
anterior a esta sesión) era:
```
volumen_minimo = V_ciclo_completo − Caudal_fuente × Tiempo_total_de_UN_día
```
`V_ciclo_completo` es el agua que exige TODO el ciclo (todas las posturas/sectores, puede ser
varios días en Aspersión/Carrete con horas limitadas — `dias_necesarios>1`). Pero solo se
restaba lo que la fuente aporta durante UN día — no contaba que, si la fuente es continua, sigue
aportando en los días SIGUIENTES del mismo ciclo y durante las horas sin riego de cada día. En
ciclos de 1 día (Goteo/Microaspersión, o Aspersión/Carrete que cabe en un día) la fórmula daba
lo mismo que la alternativa correcta — coincidencia algebraica que ocultó el bug hasta ahora. En
ciclos multi-día la sobrestimaba fuerte: probado con un caso sintético de 3 días, la fórmula
vieja pedía 2.797.500 L; la correcta, 922.500 L — 3× de diferencia. El propio código ya tenía,
aparte, un bloque "informativo" (`delta_q_estanque_ls`/`autonomia_estanque_hr`/
`tiempo_llenado_estanque_hr`, del Diseñador v106) que SÍ modelaba la reposición continua
correctamente — con un comentario que afirmaba "equivalencia algebraica exacta" con el volumen
mínimo, cierta solo en el caso de 1 día.

**Fix:** `volumen_minimo_estanque_l` pasa a ser exactamente `ΔQ × Tiempo total de UN día × 3.600`
— la MISMA fórmula que ya usaban los datos informativos (ya no son dos cálculos distintos que
"casualmente" coinciden en un caso). Dimensiona para sostener el déficit de UN día representativo
del ciclo, asumiendo que la fuente repone durante las horas sin riego y los días siguientes.
`v_ciclo_l` se sigue calculando y mostrando (informativo — cuánta agua exige el ciclo completo)
pero ya no alimenta el mínimo del estanque. Verificado: caso Goteo (1 día) da resultado idéntico
al de antes; caso Aspersión 3 días pasa de "no alcanza con 50 m³" (mínimo falso: 2.797 m³) a
"alcanza con 950 m³" (mínimo real: 922,5 m³) — un tamaño de estanque plausible para un proyecto
real, no la cifra inflada de antes.

Propagado a los 3 lados: `calculos_riego.py` (fórmula + docstring), `calculos.html` (JS,
`agro-vmin-calc`), `informe_calculo.html`/`informe_calculo_completo.html` (fórmula en texto),
`analyzer.py` (narrativa para la IA). No se toca `exportar_disenador.py` — este campo es un
resultado derivado de Revisor, nunca se exportó.

**Pregunta abierta del usuario, sin resolver aún:** si prefiere el selector Continuo/Turno (como
esperaba) o el campo único actual con tooltip "vacío=continuo" (más alineado con la Regla 8 de
minimalismo UI, pero fue una simplificación que no se le avisó explícitamente al proponer el
diseño original). Pendiente de su respuesta.

---

## Turno generalizado a "cada X días" (ago-2026)

Respuesta del usuario a la pregunta de UI de arriba: mantener el campo único (sin selector
Continuo/Turno), pero mostrar "Continuo" como placeholder dentro del campo vacío en vez de
depender solo del tooltip — implementado (`placeholder="Continuo"` en el input HTML).

De paso, el usuario hizo una observación de fondo: el campo estaba fijo a "horas por SEMANA"
(`horas_disponibles_turno_semana`, ÷168) — pero un turno de una comunidad de canalistas puede
repetirse cada 15 días, un mes, etc., no solo semanalmente. Con el campo semanal, el consultor
tendría que convertir su turno real a un equivalente semanal a mano antes de ingresarlo — la
misma fricción de "hacerle la conversión al usuario" que ya se había evitado deliberadamente al
elegir "horas por semana" sobre "horas + período" en la pregunta de diseño original de este
mismo tema (la respuesta cambió al ver el caso real en la práctica).

**Fix:** se generalizó a DOS campos — "Horas disponibles por turno" (`horas_disponibles_turno`,
sin unidad de período fija) + "Cada cuántos días" (`periodo_turno_dias`, default 7 si se omite —
turno semanal, el caso más común, para no forzar a completarlo siempre). Fórmula:
```
caudal_efectivo = caudal_nominal × horas_disponibles_turno / (periodo_turno_dias × 24)
```
Con `periodo_turno_dias` no declarado (o 7), da EXACTAMENTE el mismo resultado que la fórmula
semanal anterior (÷168 = ÷(7×24)) — verificado. Con un turno real de "24 horas cada 15 días"
(ejemplo del usuario), la fórmula anterior habría exigido convertir a mano (24×7/15 ≈ 11,2
hr/semana); ahora se ingresa tal cual aparece en el expediente.

**Rename limpio, sin shim de compatibilidad** (Regla del proyecto: no backwards-compat hacks
cuando se puede simplemente cambiar el código) — el campo se había agregado y pusheado esta misma
sesión, sin datos reales guardados todavía con el nombre viejo, así que se renombró directo:
`horas_disponibles_turno_semana` → `horas_disponibles_turno` + `periodo_turno_dias` en los 3
lados (`calculos_riego.py`, `main.py` — `_CAMPOS_AGRO_INFORME` y campos de
`calculos_guardar_agronomico` —, `analyzer.py`, `calculos.html` JS y HTML, ambas Memorias,
docstring de `exportar_disenador.py`). Validado: `py_compile` de los 4 módulos, carga Jinja real
de las 3 plantillas, render end-to-end de ambas Memorias con un caso "24 hr cada 15 días"
(confirma el texto "cada 15 días" en el HTML generado), y `node --check` del `<script>` de
`calculos.html`.

---

## Resumen archivado — "Estado actual" previo a oct-2026 (lista larga movida desde CLAUDE.md)

**Cerrado, probado y OK:** auditoría motor Aspersión; doble bombeo; menú "Apps"; precios de la
API; costo en Respuestas en vivo; Memoria COMPLETA paridad total; costo API Memorias standalone;
Evaluación del Consultor (fix truncación sep-2026); Sección Respuestas; PEPA + Ficha tacha;
Caudal del emisor por sistema; Presupuesto general: comparación entre versiones (confirmado
"funciona perfecto"); fix max_tokens/reintento en evaluación de respuestas (confirmado oct-2026;
criterio adicional del prompt —mismo error en otra parte del documento— aún sin confirmar).

**Pendiente de prueba del usuario** (implementado):
1. Caudal por turnos + CDT ruta crítica.
2. Word con presupuesto en tabla (sin expediente real aún).
3. Evaluación conjunta con IA (Respuestas) — botón solo en Hidráulico/Fotovoltaico.
4. Chequeo de Cálculos: solo presentación vigente.
5. Observaciones en dos párrafos (análisis + propuesta, mismo campo, sin esquema nuevo).
6. "Costo total final (UF)" en Resumen/Presupuesto + nota UF copiable al SEP.
7. Auditoría de código completa (A–M) — lost updates, tokens, dup. en evaluación IA.
8. Dashboard: resumen de proyectos por concurso/estado (modal, imprimir, Excel con formato).
9. Subsanación: tope de rondas fijo en 4 (sin selector) + estados "Obs. Ronda 4"/"Resp. Obs.4".
10. Sincronización Diseñador v135 (Aspersión/Carrete): Fr de Aspersión ahora usa PISO (Carrete
    sigue con redondeo normal); Q mínimo necesario nuevo en Aspersión; Superficie máxima
    cubrible nueva en Carrete.

---

## Modificaciones de Proyecto — v1 (oct-2026)

### Contexto y marco legal

El usuario necesita revisar solicitudes de **modificación de proyectos ya bonificados** (Ley
18.450 art. 6°, Reglamento art. 33°-39°, Instructivo CNR Res. Ex. 3661/2021, punto 14 del Manual
de Supervisión de Obras Res. Ex. 8477/2024 — ambos en Google Drive, carpeta "09 - Supervisión de
Obras"). Un consultor pide modificar elementos del proyecto durante la ejecución (falta de stock,
rediseño necesario en terreno, etc.) y debe justificarlo técnicamente ante CNR.

**Contenido mínimo de la solicitud** (Instructivo, punto 5.1): a) objetivo específico y
justificación + informe ITO; b) efecto sobre el costo (presupuesto antiguo y nuevo, partidas
modificadas: cantidad, precios unitarios, totales); c) planos y diseños; d) **Cuadro con
variables de concurso** (original y modificado); e) cualquier otro documento necesario.

**Criterios de revisión** (punto 5.2): a) factibilidad técnica y legal; b) diseño y cálculo
hidráulico; c) cálculos estructurales; d) calidad de materiales; e) cubicaciones; f) presupuesto
nuevo.

**Regla de costo/bonificación (confirmada por el usuario, crítica, no implementada aún en
pantalla):** la bonificación nunca sube — queda topada en lo originalmente aprobado. Si el costo
aumenta, el solicitante/beneficiario absorbe el 100% del aumento. Si el costo baja, la
bonificación baja proporcionalmente. Solo se aceptan variaciones de costo en las partidas
efectivamente modificadas. Modificaciones bajo 5% del costo total se aprueban directo en el Libro
de Obras (fuera del alcance de esta sección — solo le interesan al revisor las que van a SEP).

Seis categorías de modificación (punto 2, reflejadas en `TIPOS_MODIFICACION` en `main.py`):
rediseño, cambio de emplazamiento, eliminación de partidas, cambio sin cálculo (marca/modelo),
nueva obra de entrega, fuerza mayor.

### Decisión de arquitectura (acordada explícitamente con el usuario)

El usuario rechazó dos alternativas antes de llegar a esta: (1) agregar una columna/badge al
listado de proyectos existente — "ya está apretado, prefiero un listado independiente"; (2)
compartir literalmente las mismas rutas/páginas que la Revisión normal con un flag condicional.
Lo acordado — **su cita exacta fue el criterio que gobierna todo lo que viene**: *"Lo principal,
no tocar ni dañar nada de lo que hoy ya funciona"*:

- Misma colección `proyectos` (Postgres/JSON), discriminada por el campo nuevo `tipo:
  "modificacion"` — nunca se mezcla con la Revisión: tanto el dashboard (`/`) como
  `/resumen-proyectos.xlsx` filtran explícitamente `p.get("tipo") != "modificacion"`.
- **Rutas y templates 100% propios** (`/modificacion/...`, `modificacion*.html`), nunca
  comparten destino con `/proyecto/...` — ni siquiera con flags. Los templates se armaron
  mirando `proyecto.html`/`nuevo_proyecto.html`/`respuestas.html` como referencia de estilo, no
  copiándolos literal.
- **Reutiliza solo funciones puras/sin-efectos-de-ruta**: `_estado_subsanacion()` (motor de
  rondas, el mismo tope `MAX_RONDAS_SUBSANACION=4`), `ITEMS_SEP`/`ITEMS_ORDEN` (checklist),
  `analizar_item()` (análisis IA, ver alcance v1 abajo), `_restaurar_archivos_necesarios`/
  `_con_texto` (helpers de preparación de documentos), `_costo_para_vista`, `TIPO_DOC_LABELS`,
  `ESTADOS_PROYECTO*`. El route de servir archivo (`ver_documento`, `/proyecto/{id}/documento/
  {doc_id}/ver`) también se reutiliza tal cual: es puro servido de archivo sin redirect y no
  valida `tipo`, así que no hay riesgo de que una modificación "se escape" a una página de
  Revisión.
- **Nunca se reutilizan**: rutas de subida/clasificación/eliminación de documento, de
  ítems/observaciones, ni de subsanación de la Revisión — todas tienen su gemela dedicada en la
  sección nueva, porque sus redirects apuntan a `/proyecto/...` (llevarían a la plantilla
  equivocada si se les pasara una modificación).

### Alcance v1 (deliberadamente acotado, documentado en el código)

Para que el usuario pudiera empezar a probar YA con un caso real que tenía ingresado
(petición explícita: *"ya tengo una modificación ingresada y la quiero revisar con la app para
ir probando"*), v1 prioriza velocidad de entrega sobre completitud:

- **Análisis síncrono**, no el patrón de tarea en segundo plano + polling que usa la Revisión
  normal (`items_en_progreso`, `_analizar_item_fondo`, `/item/{key}/estado`). El navegador espera
  la respuesta de la IA directo. Documentado en el docstring de `revisar_item_modificacion()`
  como limitación v1 a revisar si algún ítem real resulta demasiado lento.
- El análisis por ítem reutiliza el **checklist estándar** de `analizar_item()` — todavía NO
  compara contra el proyecto original. El revisor compara a ojo por ahora.
- Nuevo tipo de documento `cuadro_variables` ("Cuadro de variables de concurso (original y
  modificado)") en `TIPO_DOC_LABELS` — se sube el original y el modificado como el mismo
  `tipo_doc` en fechas distintas, mismo criterio de versionado por fecha que ya usa el resto de
  la app.
- Rondas de subsanación: mismo motor y tope de 4 que la Revisión, sin IA de apoyo en la
  evaluación de respuestas (eso sí existe en Revisión vía `/evaluar-respuesta`, acá no).

**Explícitamente fuera de v1** (pendiente para cuando el usuario confirme que el MVP sirve):
prompt comparativo original-vs-modificado; comparación automática del Cuadro de variables; diff
de presupuesto incorporando el tope de bonificación (aumento → lo asume el beneficiario sin
subir la bonificación; baja → bonificación baja proporcional); evaluación con IA de las
respuestas del consultor en `/modificacion/{id}/respuestas`; una Ficha de Modificación (informe
PDF); eventual migración del análisis por ítem al patrón asíncrono si hace falta.

### Rutas y archivos nuevos

- `main.py`: sección `# ─── Modificaciones de Proyecto ───` (antes de "Administración de
  concursos"), con `TIPOS_MODIFICACION` y las rutas `/modificaciones` (listado independiente,
  ordenado por fecha de creación desc.), `/modificacion/nueva` (GET+POST), `/modificacion/{id}`
  (vista principal), `/modificacion/{id}/estado`, `/modificacion/{id}/eliminar`,
  `/modificacion/{id}/subir`, `/modificacion/{id}/documento/{doc_id}/eliminar|tipo`,
  `/modificacion/{id}/revisar-item/{item_key}`, `/modificacion/{id}/observacion/{obs_id}/
  estado|eliminar|responder`, `/modificacion/{id}/respuestas`.
- Templates nuevos: `modificaciones_dashboard.html`, `modificacion_nueva.html`,
  `modificacion.html`, `modificacion_respuestas.html`.
- `templates/dashboard.html`: botón "Modificaciones" junto a "+ Nuevo proyecto".

### Validación hecha esta sesión

`py_compile` de `main.py` OK, `pyflakes` sin hallazgos nuevos (el único warning preexistente,
línea 676, no tiene relación). Test end-to-end con `TestClient` (crear modificación → verla en
el listado independiente y confirmarla ausente del dashboard/Excel de Revisión → subir documento
`cuadro_variables` → cambiar estado → aprobar una observación (inyectada directo en BD para no
depender de la API real) → ver `/respuestas` → responder ronda 1 con evaluación "reiterada" →
confirmar que la ronda quedó registrada → eliminar documento → eliminar la modificación completa)
— todo OK. Se volvió a correr el test de regresión de la sincronización Diseñador v135 (Memoria
completa/individual + `calculos.html`) para confirmar que la Revisión normal sigue intacta —
OK, sin cambios de comportamiento.

---

## Modificaciones de Proyecto — v1.1, primeras correcciones tras prueba real (oct-2026)

El usuario probó v1 con un caso real ingresado y volvió con 6 observaciones. Todas corregidas
esta sesión salvo la última (solo informativa, para cuando se haga la Ficha):

1. **Código SEP duplicado** — el formulario de alta pedía "Código SEP de la modificación" Y
   "Código SEP del proyecto original" como si fueran distintos. Corregido: la modificación NUNCA
   cambia el código del proyecto (confirmado con el PDF real del SEP que el usuario adjuntó, ver
   más abajo) — ahora hay un solo campo "Código SEP del proyecto". Se eliminó el campo
   `codigo_sep_original` del modelo de datos, el formulario y la columna del listado
   `/modificaciones`.
2. **Cuadro de Variables de Concurso sin ítem de revisión propio** — existía como tipo de
   documento pero no como categoría analizable. Se decidió con el usuario (pregunta directa):
   Cuadro de Variables es una **categoría propia** (la 9na), no se mezcla con Solicitud ni con
   Presupuesto.
3. **Faltaba navegación entre páginas** — agregada una barra `.proj-nav` (mismo patrón visual que
   `proyecto.html`) con pestañas Revisión por ítem / Respuestas / Presupuesto (esta última
   deshabilitada con tooltip "pendiente de implementar", sin link) en `modificacion.html` y
   `modificacion_respuestas.html`.
4. **No existía dónde subir la Solicitud de Modificación** (el PDF escaneado oficial que CNR
   emite/recibe para la modificación) — ahora es su propia categoría `mod_solicitud`, con
   checklist propio (exige informe ITO de respaldo, motivo clasificado en las 6 categorías del
   Instructivo, coherencia con el resto del expediente).
5. **Categorías de documento no coincidían con el SEP real** — se reemplazaron los 19 ítems
   genéricos de `ITEMS_SEP` (que son de la Revisión normal, no de Modificaciones) por 9 categorías
   propias confirmadas por el usuario, con checklist propio cada una:
   `ITEMS_MODIFICACION`/`TIPO_DOC_LABELS_MODIFICACION`, ambos en `analyzer.py`, claves con prefijo
   `mod_` a propósito para no pisar ningún `item_key`/`tipo_doc` de `ITEMS_SEP`/`TIPO_DOC_LABELS`:
   `mod_diseno` (Diseño hidráulico/agronómico/otros), `mod_especificaciones`, `mod_cubicaciones`,
   `mod_cronograma`, `mod_presupuesto`, `mod_planos`, `mod_otros`, `mod_solicitud`,
   `mod_cuadro_variables` — ese orden es el que el usuario dio para las primeras 7 (igual al
   listado real del SEP), con Solicitud y Cuadro de Variables al final por ser las 2 categorías
   sin anexo numerado equivalente en la postulación original.
   - Cambio de arquitectura necesario para esto: `analizar_item()` (`analyzer.py`) antes buscaba
     el ítem SIEMPRE en `ITEMS_SEP[item_key]`. Se agregó un parámetro opcional
     `item_override: dict` — si viene, se usa tal cual (`{"nombre", "tipo_docs", "checklist"}`) en
     vez de buscar en `ITEMS_SEP`. Cambio aditivo y seguro: ningún camino especial de la función
     (coherencia/diseno_hidraulico/diseno_fotovoltaico/presupuesto) se activa para las claves
     `mod_*` porque ninguna coincide con esos nombres exactos. `revisar_item_modificacion()` en
     `main.py` ahora llama `analizar_item(..., item_override=ITEMS_MODIFICACION[item_key])`.
   - Los checklists de las 9 categorías están redactados para el contexto de una modificación
     (no de una postulación nueva): exigen equivalencia técnica del cambio, que el costo
     modificado solo toque las partidas realmente modificadas, y — el más importante — la regla
     de bonificación que el usuario confirmó explícitamente: la bonificación modificada NUNCA
     puede ser mayor a la original; si el costo sube, el mayor valor lo asume el
     beneficiario/solicitante sin tocar la bonificación; si baja, la bonificación baja
     proporcional. Esta regla está en el checklist de `mod_cuadro_variables` y `mod_presupuesto`,
     pero el DIFF visual propiamente tal (como el de Presupuesto general en la Revisión normal)
     sigue pendiente — por ahora la IA solo la verifica como parte del checklist de esos dos ítems.
6. **Referencia real para la futura Ficha de Modificación** — el usuario adjuntó el "Informe de
   Modificación" que genera el SEP para el caso 202-2024-16-078 (aún vacío en los campos de
   revisión porque no se ha revisado). Campos reales a replicar cuando se construya la Ficha:
   Código, Concurso, Grupo-subgrupo, Comuna, Beneficiario, Consultor (+ e-mail/teléfono),
   Descripción de Obra, Características Obras, Revisor Técnico/Legal CNR ORIGINAL, Fecha de
   ingreso modificación, Pendiente al Inicio de Obras/Recepción de Obras/Pago, Motivo Solicitud
   Modificación (texto libre), bloque "Revisión Convenio CNR" (Estado Revisión, Motivo, Revisor
   CNR, Plazo respuesta observaciones, Posee inicio efectivo obras, Prórroga/Estado/Caducidad,
   Recepción provisional, Bono Vigente), Notas Revisor CNR, Observaciones CNR, y el bloque
   "Conclusión" con la tabla Aumenta/Igual/Disminuye en UF y el "CUADRO VARIABLES CONCURSO" (Costo
   Total UF ORIGINAL/MODIFICADO, Bonificación UF/MODIFICADO, Aporte %). No se implementa todavía
   — queda como referencia para cuando se aborde la Ficha de Modificación.

### Validación de esta ronda

`py_compile` de `main.py` y `analyzer.py` OK. `pyflakes` sin hallazgos nuevos (mismos warnings
preexistentes de f-strings sin placeholder, sin relación). Se actualizó y volvió a correr el test
end-to-end (`TestClient`): crear modificación con un solo código → confirmar que
`codigo_sep_original`/"Proyecto original" ya no aparecen en ningún HTML → ver las 9 categorías
nuevas en el panel (Cuadro de Variables y Solicitud de Modificación incluidas) → subir un
documento `mod_cuadro_variables` → revisar un ítem SIN documentos de ese tipo (camino
`sin_documentos` de `analizar_item()`, confirma que `item_override` resuelve bien SIN necesidad de
pegarle a la API real) → confirmar 404 con un `item_key` inválido → resto del flujo (estado,
aprobar observación, responder ronda) igual que v1. Se repitió también el test de regresión de la
sincronización Diseñador v135 — Revisión normal sigue intacta.

---

## Modificaciones de Proyecto — v1.2: Coherencia Global + conteo de documentos (oct-2026)

Tras seguir probando con el caso real (el consultor solo había ingresado la Solicitud de
Modificación y su justificación), el usuario hizo dos preguntas:

1. **¿Debería haber una revisión de "Coherencia Global" como en la Revisión de proyectos, que
   detecte que faltan fichas/documentos?** Sí — se agregó `mod_coherencia` ("Coherencia Global")
   como 10ma categoría de `ITEMS_MODIFICACION`, al final del orden (mismo rol que `"coherencia"`
   en `ITEMS_SEP`: cierre transversal, usa TODOS los documentos de la modificación en vez de
   filtrar por tipo). Su checklist responde, EN ESTE ORDEN: (1) ¿está completa la solicitud según
   los antecedentes mínimos del Instructivo 5.1 (a-e) — objetivo+justificación+informe ITO, efecto
   en costo, planos/diseños, Cuadro de Variables, otros? Si falta algo, lo señala explícitamente
   (ej. "solo se ingresó la Solicitud con su justificación, falta el Cuadro de Variables y el
   Presupuesto modificado"), sin asumir que "no aplica" salvo que el motivo declarado lo
   justifique. (2) Solo si hay información suficiente, evalúa coherencia de fondo entre
   documentos (motivo declarado vs. lo que muestran Diseño/Presupuesto, aritmética del Cuadro de
   Variables, que la bonificación modificada nunca sea mayor a la original). Instrucción explícita
   en el checklist: no forzar el punto 2 si el expediente sigue incompleto.
   - Cambio de código: `analizar_item()` (`analyzer.py`) tenía `if item_key == "coherencia":` para
     usar todos los documentos sin filtrar por `tipo_docs` — se cambió a
     `if item_key in ("coherencia", "mod_coherencia"):` (mismo criterio en el segundo lugar donde
     aparecía, el `es_coherencia=` que pasa a `_analizar_grupo()`). Cambio aditivo: solo agrega un
     valor reconocido a una comparación de igualdad, no toca el comportamiento para `"coherencia"`
     ni para ningún otro `item_key`.
   - Decisión explícita de alcance: NO se implementó una lista hardcodeada de "documentos
     obligatorios por tipo de modificación" (como si existe para la postulación original vía
     `extraer_documentos_obligatorios`/bases del concurso) — el Instructivo no da un mínimo fijo
     igual para las 6 categorías de modificación (ej. un cambio de marca sin cálculo no
     necesariamente requiere Diseño modificado, pero un rediseño sí). Se prefirió dejar que la IA
     de Coherencia Global lo juzgue caso a caso con el motivo declarado en la Solicitud, en vez de
     adivinar una tabla fija que podría generar falsos positivos/negativos.
2. **Al subir un documento no se refleja en ningún ítem de abajo, como si pasa en la Revisión de
   proyectos (que muestra cuántos documentos tiene cada ítem)** — confirmado como una omisión real
   (no era a propósito). `ver_modificacion()` en `main.py` ahora calcula `n_docs` por ítem
   (contando documentos por `tipo_doc` igual que `items_info` en la Revisión normal, salvo
   `mod_coherencia` que cuenta el TOTAL de documentos de la modificación, consistente con que usa
   todos). `modificacion.html` muestra "N documentos disponibles" en cada tarjeta y deshabilita el
   botón "Revisar ítem" cuando `n_docs == 0` (mismo patrón que `item-card-sep` en `proyecto.html`).

### Validación

`py_compile` OK, `pyflakes` sin hallazgos nuevos. Test end-to-end actualizado: confirma que un
ítem sin documentos sale deshabilitado y muestra "0 documentos disponibles"; tras subir un
documento el contador sube a 1 y "Coherencia Global" (que cuenta el total) deja de estar
deshabilitada; se llamó `revisar-item/mod_coherencia` con un documento real cargado y se confirmó
que el flujo llega limpio hasta la llamada real a la API de Claude (falla con 401 por la API key
falsa del test, capturado por el `try/except` de la ruta — confirma que el wiring de
`item_override` no tiene ningún bug propio antes de ese punto). Se repitió el test de regresión de
la sincronización Diseñador v135 — Revisión normal sigue intacta.

---

## Modificaciones de Proyecto — v1.3: fusión Cuadro de Variables + ITO condicional (oct-2026)

El usuario subió el PDF real "Solicitud de Modificación" (caso 202-2024-16-078) y confirmó dos
correcciones sobre la revisión de este mismo caso de prueba:

1. **El Cuadro de Variables de Concurso NO es un documento aparte** — el formato oficial de la CNR
   para "SOLICITA MODIFICACIÓN DE PROYECTO" trae el cuadro (Costo Total UF, Bonificación UF,
   Aporte %, Cuenta con inicio de obra — Original/Modificado) incluido en el mismo PDF que la
   justificación y la firma del beneficiario. Tener `mod_cuadro_variables` como categoría separada
   no se justifica: obligaría a subir el mismo archivo dos veces. **Se eliminó** esa categoría de
   `ITEMS_MODIFICACION`/`ITEMS_MODIFICACION_ORDEN`/`TIPO_DOC_LABELS_MODIFICACION` (quedan 9
   categorías + Coherencia Global = 10 ítems) y su checklist se fusionó dentro de `mod_solicitud`
   ("Anexo — Solicitud de Modificación (incluye Cuadro de Variables)"), que ahora revisa en el
   mismo documento: identificación del cambio + motivo + clasificación en las 6 categorías del
   Instructivo + la aritmética y regla de bonificación del cuadro (bonificación modificada nunca
   mayor a la original; aumento de costo lo asume el beneficiario; baja de costo baja la
   bonificación proporcional). El checklist de `mod_coherencia` y los comentarios de
   `mod_presupuesto` se actualizaron para dejar de referirse al Cuadro de Variables como anexo
   propio.
   - Documentos ya subidos por el usuario con el tipo_doc viejo `mod_cuadro_variables` (si los
     hay) NO se rompen: siguen guardados con su `tipo_doc_label` tal como se guardó al subirlos,
     solo dejan de contarse en el conteo de documentos de ningún ítem del panel (ya no hay ítem
     `mod_cuadro_variables` que los cuente) — conviene que el usuario los reclasifique a
     `mod_solicitud` si corresponden al mismo documento.
2. **El informe de la ITO no es obligatorio en proyectos Pequeña Agricultura (PEPA)** — exigirlo
   implica un costo adicional que el reglamento no les impone, y el caso de prueba del usuario es
   justamente PEPA. El checklist de `mod_solicitud` (antes exigía el informe ITO "sin excepción",
   según el punto 5.1.a del Instructivo leído literal) ahora aclara que NO es obligatorio en
   proyectos PEPA — la gran mayoría de los casos que se revisan — y que no debe observarse su
   ausencia salvo que el expediente indique que el proyecto no es PEPA o que la complejidad del
   cambio claramente lo amerite. Mismo ajuste en el checklist de `mod_coherencia`. No se agregó un
   campo "programa"/PEPA al modelo de datos de Modificaciones (a diferencia de Revisión, que sí
   distingue `proyecto.programa`) — se dejó que la IA lo infiera del contexto del expediente
   (escala del proyecto, tipo de obra) en vez de pedirle al revisor un campo nuevo; si en la
   práctica esto da falsos positivos/negativos, se puede agregar ese campo después.

### Validación

`py_compile`/`pyflakes` OK (sin hallazgos nuevos). Test end-to-end actualizado: confirma que
`mod_cuadro_variables` ya no aparece en ningún HTML (ni como ítem ni como opción del selector de
subida), que `mod_solicitud` sigue existiendo y es seleccionable, y el resto del flujo (conteo de
documentos, Coherencia Global, rondas de subsanación) sigue funcionando igual que en v1.2. Se
repitió el test de regresión de la sincronización Diseñador v135 — Revisión normal sigue intacta.

---

## Modificaciones de Proyecto — v1.4: costo API y formato de observaciones (oct-2026)

El usuario reportó dos fallas tras seguir probando con su caso real (2 revisiones hechas, contador
en US$ 0,00 y preguntó si era por ser un documento de una sola página — no lo era):

1. **El contador de costo API nunca se registraba en Modificaciones.** Causa real: a diferencia de
   `_analizar_item_fondo()` (Revisión normal), `revisar_item_modificacion()` nunca llamaba a
   `analyzer.iniciar_costo()` antes de `analizar_item()` ni a `main._registrar_costo()` después —
   sin abrir el acumulador (`ContextVar` que `_log_uso()` consulta internamente en cada llamada a
   la API), no había nada que sumar al campo `costo_api` del proyecto, sin importar el tamaño del
   documento. **Fix:** se agregó `acc_costo = iniciar_costo()` antes del `try/except` que llama a
   `analizar_item()`, y `_registrar_costo(mod, "revision", acc_costo, detalle=item_key)` justo
   antes de `db.save_proyecto(mod)` — mismo patrón exacto que usa la Revisión normal, reutilizando
   el paso `"revision"` de `PASOS_COSTO` (sin crear una etiqueta nueva: son proyectos separados, no
   se mezclan en ningún desglose).
2. **Las observaciones de dos párrafos (análisis técnico + propuesta simple y directa) se veían
   como un solo bloque de texto**, sin la separación acordada con el usuario para el formato de
   observaciones. Causa real: NO es un problema del prompt — `SYSTEM_PROMPT` (compartido, cacheado,
   usado por `_analizar_grupo()` sin importar el ítem) ya exige el formato de dos párrafos
   ("REDACCIÓN DEL CAMPO texto") para cualquier llamada a `analizar_item()`, incluidas las de
   Modificaciones vía `item_override`. El bug estaba en las plantillas nuevas: `modificacion.html`
   y `modificacion_respuestas.html` renderizaban `{{ obs.texto }}` dentro de un `<p>` sin
   `white-space:pre-wrap`, así que el salto de línea en blanco entre los dos párrafos se colapsaba
   visualmente (HTML ignora saltos de línea literales sin esa propiedad). Las plantillas de
   Revisión normal ya resuelven esto con `.obs-texto`/`.resp-txt` (`white-space:pre-wrap` en
   `ficha.html`/`respuestas.html`) o con un `<textarea>` (que preserva saltos de línea nativamente)
   en `proyecto.html` — las nuevas plantillas de Modificaciones no habían copiado ese detalle.
   **Fix:** se agregó `white-space:pre-wrap` en los 4 lugares donde estas plantillas muestran texto
   libre potencialmente multilínea: la observación en `modificacion.html`, y la observación +
   respuesta de ronda + comentario del revisor en `modificacion_respuestas.html`.

### Validación

`py_compile`/`pyflakes` OK. Test end-to-end actualizado: para el costo, como la API real no está
disponible en el entorno de pruebas (la llamada real de IA falla con 401 por la key falsa, antes
de que `_log_uso()` registre ninguna llamada), se verificó `_registrar_costo()` directamente con un
acumulador simulado (`{"usd":..., "llamadas": 1, ...}`) y se confirmó que el campo `costo_api` del
proyecto queda bien escrito y se muestra en la página (`"US$" in r.text`). Para el formato, se
guardó una observación con texto de dos párrafos separados por línea en blanco y se confirmó que
la página incluye `white-space:pre-wrap` junto al texto. Se repitió el test de regresión de la
sincronización Diseñador v135 — Revisión normal sigue intacta.

---

## Modificaciones de Proyecto — v1.5: Cuadro de Variables real + pestaña "Variables" (oct-2026)

El usuario compartió el Excel oficial que presentan los consultores ("Cuadro_variables_de_
concurso.xlsx", caso 202-2024-16-078) y corrigió la decisión de v1.3: el Cuadro de Variables de
Concurso NO viene incluido en la Solicitud de Modificación — es un documento Excel propio, más
detallado, que compara la situación aprobada vs. la modificada. Pidió dos cosas:

1. Reponer el ítem/documento "Cuadro de Variables de Concurso" como categoría propia (deshacer la
   fusión de v1.3).
2. Una nueva pestaña **"Variables"** (junto a Revisión por ítem/Respuestas/Presupuesto) con una
   calculadora integrada — igual en espíritu a las apps hermanas (Diseñador, SCALL) pero dentro de
   esta misma sección — para que el revisor ingrese los datos del cuadro y vea el resultado, y
   para comparar ese resultado contra el cuadro que suba el consultor en el ítem de revisión.

### La fórmula del Excel vs. la regla real de bonificación

El Excel oficial calcula `Bonificación = (1 − Aporte%) × Costo`, con el Aporte% del modificado
SIEMPRE igual al original (`I12 = I11`, literal en la fórmula). Eso significa que si el costo
modificado SUBE, la fórmula del Excel hace SUBIR la bonificación proporcionalmente — contradice
directamente la regla que el usuario había confirmado antes (sesión anterior): la bonificación
nunca puede superar la original.

Se preguntó explícitamente al usuario qué representa esa cifra cuando el costo sube (AskUserQuestion:
¿es la bonificación final, o solo referencial con un tope aparte?). Confirmó, en sus palabras: *"La
Modificación no puede implicar una subida del monto de la bonificación... si un proyecto sube su
costo... el diferencial de esa alza de dinero lo debe asumir el postulante. Por el contrario, si el
proyecto... disminuye su costo, entonces se debe rebajar el Bono... Todo esto es para mantener las
variables que le dieron puntaje en el concurso original."*

**Conclusión de diseño:** la fórmula del Excel es correcta SOLO cuando el costo baja o se mantiene
(ahí sí coincide exactamente con el cálculo propio). Cuando el costo sube, se implementó la regla
real en vez de la fórmula literal:
```
si costo_modificado <= costo_original:
    aporte%_modificado = aporte%_original            # igual que el Excel
    bonificación_modificada = (1 − aporte%_original) × costo_modificado
si costo_modificado > costo_original:
    bonificación_modificada = bonificación_original  # CONGELADA — el Excel NO hace esto
    aporte%_modificado = 1 − (bonificación_original / costo_modificado)  # sube, no se mantiene
```
Validado numéricamente contra el caso real del Excel (costo baja de 4.525,83 a 2.678,51 UF):
bonificación 1.800,83→1.065,78 UF, aporte 60,21%→60,21% — coincide exacto con el Excel. Con un
caso de prueba de costo SUBIENDO (4.525,83→5.000 UF): bonificación se queda en 1.800,83 UF (NO
sube), aporte efectivo sube a 63,98%, y el beneficiario debe asumir 474,17 UF adicionales.

El indicador "variable de concurso" (OK/ERROR, réplica de la celda H14 del Excel) es un chequeo
APARTE, sobre el costo por hectárea beneficiada (no debe empeorar) — una de las variables que le
dio puntaje al proyecto en el concurso original; no está relacionado con el tope de bonificación.

### Implementación

- **`variables_concurso.py`** (nuevo módulo, función pura `calcular_variables_concurso(datos)`) —
  implementa la lógica de arriba. Reutilizable: lo usa tanto la pestaña "Variables" como el
  contexto que se le pasa al ítem de revisión "Cuadro de Variables de Concurso".
- **`main.py`**: rutas `GET/POST /modificacion/{id}/variables` — el revisor ingresa Superficie,
  Método, Superficie Beneficiada, Costo, N° Beneficiarios y Aporte % (original y modificado, salvo
  Aporte% modificado que SIEMPRE se calcula, nunca se ingresa) y ve el resultado. Los datos crudos
  se guardan en `mod["variables_concurso_datos"]`, no el resultado (se recalcula cada vez — barato,
  y evita que quede un resultado guardado desincronizado si se corrige un dato).
- **`analyzer.py`**: se restauró `ITEMS_MODIFICACION["mod_cuadro_variables"]` con checklist propio
  (superficie/costo/N° beneficiarios/aporte%/bonificación/indicador de variable de concurso, con
  la regla de bonificación explícita) y se revirtió el contenido fusionado de `mod_solicitud` (solo
  identificación/motivo/clasificación/ITO condicional a PEPA, ya no habla de Cuadro de Variables).
  Se actualizó `mod_coherencia` para volver a tratar el Cuadro de Variables como antecedente propio
  del punto 5.1.b del Instructivo.
- **Nuevo parámetro `contexto_extra`** en `analizar_item()`/`_analizar_grupo()` (aditivo, default
  `""`, no cambia nada para los llamadores existentes) — permite inyectar al prompt un bloque de
  texto con datos ya calculados fuera de la IA. `revisar_item_modificacion()` lo usa SOLO para
  `mod_cuadro_variables`: si el revisor ya completó la pestaña "Variables", arma un resumen del
  cálculo propio (superficie, costo, aporte%, bonificación, costo/ha e indicador OK/ERROR) y se lo
  pasa a la IA como referencia explícita para comparar contra el cuadro que subió el consultor.
- **Nuevo template** `modificacion_variables.html` — tabla Original/Modificado para el ingreso y
  tabla de resultado con badges para el indicador de variable de concurso y el monto que debe
  asumir el beneficiario (solo se muestra si el costo sube). Pestaña "Variables" agregada a la
  barra de navegación de `modificacion.html` y `modificacion_respuestas.html` (ya no placeholder
  "próxima implementación" como Presupuesto, que sigue pendiente).

### Validación

`py_compile`/`pyflakes` OK (sin hallazgos nuevos). Test dedicado (`test_variables_concurso.py`):
confirma que el ítem "Cuadro de Variables de Concurso" volvió a aparecer en el panel y en el
selector de subida; que la pestaña "Variables" carga vacía al principio; que guardar los datos
reales del Excel (costo baja) reproduce EXACTO los valores del Excel oficial (1.800,83→1.065,78 UF,
variable de concurso OK); que guardar un caso de costo subiendo congela la bonificación en el
monto original, muestra el monto adicional que asume el beneficiario, y marca la variable de
concurso como ERROR; y que revisar el ítem `mod_cuadro_variables` no revienta por un problema de
wiring (llega limpio hasta la llamada real a la API, que falla por la key falsa del entorno de
pruebas). Se actualizó el test end-to-end general de Modificaciones (la aserción de v1.3 que
confirmaba la fusión ahora confirma lo contrario) y se repitió el test de regresión de la
sincronización Diseñador v135 — Revisión normal sigue intacta.

---

## Modificaciones de Proyecto — v1.6: Resumen, Justificación con IA y correo a CNR (oct-2026)

Trabajo hecho MIENTRAS Railway tenía problemas de despliegue (segunda vez en la sesión) — el
usuario pidió seguir avanzando y guardando en git normalmente ("guarda lo que se hizo... así al
menos ganamos tiempo"), sin forzar ningún redeploy extra hasta que Railway se recupere solo. Dos
features nuevas, confirmadas con el usuario antes de implementar (`AskUserQuestion`: el botón de
correo solo visible con estado "Aprobado"; "Resumen" como pestaña propia, no inline).

### 1. Botón "Enviar Ficha a CNR"

Una vez sancionada la modificación, hay que mandar un correo a `secretarias.fomento@cnr.gob.cl`
adjuntando la Ficha que el revisor descarga del SEP, con un texto fijo. **Limitación técnica
avisada al usuario antes de implementar:** un enlace `mailto:` (único mecanismo posible desde una
página web) puede precargar destinatario/asunto/cuerpo, pero NUNCA puede adjuntar archivos —
ningún navegador lo permite. El botón abre el cliente de correo con todo listo; el revisor sigue
teniendo que arrastrar la Ficha a mano antes de enviar.

- `main.py`: `EMAIL_FOMENTO_CNR = "secretarias.fomento@cnr.gob.cl"` y
  `_mailto_ficha_modificacion(mod)` arma el link con `urllib.parse.quote` (no `urlencode` de
  Jinja, que por defecto usa `+` para espacios — inválido en un `mailto`, que espera `%20`).
  Asunto: "Informe de Modificación — {código}". Cuerpo: el texto exacto que dio el usuario
  ("Estimados Sres. Gestión Administrativa. Adjunto envío a ustedes la Ficha con el informe de
  Modificación.", con un salto de línea antes de "Atentamente,").
- Botón visible SOLO cuando `proyecto.estado == "Aprobado"` — en el encabezado de
  `modificacion.html` y también en `modificacion_resumen.html` (título `title=` explica la
  limitación de adjuntar a mano).

### 2. Pestaña "Resumen" (versión simplificada del Resumen de la Revisión normal)

Pestaña nueva (primera en el orden de navegación, igual que en Revisión normal), con:

- **Datos básicos**: Nombre del proyecto y Beneficiario se MUESTRAN de solo lectura (ya existen
  como `proyecto.nombre`/`proyecto.postulante` — no se duplica el campo, mismo criterio que la
  lección del Código SEP en v1.1). Campos nuevos editables: Consultor, Superficie de riego inicial
  /final (ha), Costo inicial/final (UF) — guardados como texto libre en `mod["resumen"]`, sin
  validación numérica: son datos de referencia para el resumen administrativo, no alimentan ningún
  cálculo (a diferencia de "Variables", donde sí importa la precisión numérica).
- **Tipo de modificación editable** — selector con las 6 categorías del Instructivo, por si quedó
  mal elegido al crear la modificación (pedido explícito del usuario: "por si existió un error al
  crear la modificación").
- **Justificación con IA**: nueva función `analyzer.generar_justificacion_modificacion(
  descripcion_consultor, documentos_texto)` — Haiku (tarea de síntesis de texto, no de análisis
  técnico, mismo criterio que `resumir_proyecto()`), tope DURO de 300 caracteres aplicado con
  `_limitar_texto()` (ya existía, reutilizada tal cual — recorta en un límite natural de oración,
  no a la mitad de una palabra). El revisor transcribe o pega la descripción del consultor (ej. el
  "Motivo de la Modificación" de la Solicitud) en un campo separado; la IA la resume cruzando
  además el texto de TODOS los documentos ya subidos a la modificación (sin filtrar por tipo,
  mismo criterio que "Coherencia Global" — no solo la Solicitud, por si el motivo real se entiende
  mejor con el Diseño o el Presupuesto modificados). El resultado queda en un `<textarea>`
  editable a mano antes de guardar — la IA propone, el revisor decide.
- Rutas: `GET/POST /modificacion/{id}/resumen` (ver/guardar datos + tipo + justificación editada a
  mano) y `POST /modificacion/{id}/resumen/generar-justificacion` (dispara la IA, guarda el
  resultado + la descripción transcrita, para que quede visible al volver a generar). Costo
  registrado bajo el paso `"resumen"` de `PASOS_COSTO` (ya existía, reutilizado).

### Validación

`py_compile`/`pyflakes` OK. Tests nuevos/actualizados (`test_resumen_modificacion.py` +
regresión de `test_modificaciones.py`/`test_variables_concurso.py`): confirman que la pestaña
"Resumen" aparece en la navegación de las 4 páginas de una modificación; que guardar
Consultor/superficies/costos/Tipo de modificación persiste correctamente; que generar la
justificación con IA no revienta con un 500 pese a que la API real falla en el entorno de pruebas
(key falsa — llega limpio hasta la llamada, se captura el error, redirige con
`error=justificacion`); que el botón "Enviar Ficha a CNR" NO aparece mientras el estado no es
"Aprobado" y SÍ aparece (con el `mailto:` correcto, incluido el código SEP en el asunto) una vez
cambiado a "Aprobado". Se repitió el test de regresión de la sincronización Diseñador v135 —
Revisión normal sigue intacta.

---

## Modificaciones de Proyecto — v1.7: ronda grande de correcciones + Presupuesto (oct-2026)

Tras seguir probando (con Railway ya recuperado), el usuario volvió con una lista larga de
observaciones de UI/UX + 2 bugs reales + el pedido de implementar la pestaña Presupuesto. Todo
corregido/implementado esta sesión.

### Pestaña Variables
- Tabla de ingreso y de resultado CENTRADAS en la página (antes quedaban pegadas a la izquierda).
- Columna "Modificado" con fondo celeste tenue (`.col-mod`, `rgba(0,113,227,0.06)`) en ambas
  tablas, para diferenciarla de un vistazo de "Original".
- Método de riego: de `<input type="text">` a `<select>` con las 4 opciones reales (Goteo,
  Aspersión, Microaspersión, Carrete).
- **Se eliminó el campo "Superficie beneficiada (ha)"** — el usuario detectó que es un error del
  Excel oficial: pide ese dato aparte, pero siempre es idéntico a "Superficie (ha)". Ya no se
  pide, se deriva automáticamente en `main.py` (`orig_superficie_beneficiada_ha =
  orig_superficie_ha`, ídem modificado) antes de pasarlo a `variables_concurso.py` — ese módulo
  mantiene su contrato de entrada tal cual por si algún caso real trajera valores distintos a
  futuro.
- **Mensaje de "Variable de concurso" más informativo** — antes decía solo "OK"/"ERROR — empeoró"
  sin explicar la dirección; el usuario lo probó en un caso sin cambios (costo/ha igual) y el
  mensaje no aclaraba nada. `calcular_variables_concurso()` ahora devuelve
  `variable_concurso_estado`: `"mejora"` (costo/ha bajó) / `"igual"` (sin cambio) / `"empeora"`
  (costo/ha subió) — `variable_concurso_ok` se mantiene por compatibilidad. El badge ahora dice
  explícitamente "MEJORA — el costo/ha bajó...", "SE MANTIENE — el costo/ha no cambió..." o
  "EMPEORA — el costo/ha subió...".
- **Prellenado desde Resumen**: si el revisor ya cargó Superficie/Costo inicial y final en
  Resumen, Variables los usa como valor por defecto (solo mientras no se haya guardado nada en
  Variables todavía — si ya hay datos propios, esos mandan). Los campos de Resumen son texto
  libre en notación chilena (coma decimal); como los inputs de Variables son `type="number"`
  (punto decimal), se normalizan con `numero_desde_texto()` en el route antes de prellenar — sin
  esto, un valor como "31,57" se habría descartado silenciosamente por el navegador.

### Pestaña Resumen
- Justificación: tope subido de 300 a 400 caracteres (`MAX_CHARS_JUSTIFICACION_MODIFICACION` en
  `analyzer.py`) — el usuario reportó que una modificación con varios elementos quedaba muy
  apretada en 300.

### Pestaña Revisión por ítem — 3 cambios
1. **Spinner al analizar**: v1 es síncrono (el navegador espera la respuesta de la IA sin tarea en
   segundo plano), pero el botón "Revisar ítem" no cambiaba en nada al hacer clic — el usuario no
   tenía forma de saber si estaba corriendo. Nueva función JS `iniciarAnalisisItem()`: deshabilita
   el botón y lo reemplaza por un spinner + "Analizando…" al enviar el formulario (reutiliza
   `.spinner-chico`/`@keyframes girar-spinner` de `proyecto.html`).
2. **Bug real: "Coherencia Global" no reconocía el único documento subido** (la Solicitud de
   Modificación) y decía "sin documentos". Causa: `analizar_item()` filtraba `docs_grupo` de
   `mod_coherencia` igual que `coherencia` de la Revisión normal — solo documentos CON texto
   extraíble, excluyendo escaneados a propósito (ahí, por costo: "cierre transversal, no analiza
   planos/escaneados"). Pero la Solicitud de Modificación es CASI SIEMPRE un PDF escaneado
   (formato oficial CNR, firmado a mano) y con frecuencia el único documento subido al principio
   — excluirla de Coherencia Global le impedía cumplir su propósito real (detectar expediente
   incompleto). **Fix:** `mod_coherencia` ahora usa su propia rama en `analizar_item()` — incluye
   TODOS los documentos sin filtrar por texto disponible, y se le pasa `es_coherencia=False` a
   `_analizar_grupo()` (antes `True`, igual que `"coherencia"`) para habilitar VISIÓN en
   escaneados — `"coherencia"` (Revisión normal) no cambió en nada, sigue sin vision por costo.
3. **Observaciones agrupadas por ítem con `<details>`/`<summary>`** desplegable — mismo patrón
   visual que `proyecto.html` (antes eran bloques planos sin agrupar). Mismo cambio en Respuestas.

### Pestaña Respuestas — 2 cambios
1. Observaciones agrupadas por ítem con desplegable (`grupos_respuestas`, armado en
   `pagina_respuestas_modificacion()` a partir de `ITEMS_MODIFICACION_ORDEN`, mismo criterio que
   el panel principal).
2. **Solo se muestra el párrafo "propuesta"**, no el texto completo (análisis + propuesta) — el
   usuario lo pidió porque el texto completo es largo para esa vista. Se reutiliza
   `analyzer._propuesta_de_texto()` (ya existía, usada internamente para previews a la IA) como
   nuevo filtro Jinja `|propuesta`, registrado en `main.py`.

### Pestaña Presupuesto (implementada desde cero)

El usuario preguntó explícitamente cómo resolver un caso real: el Presupuesto ORIGINAL (del
proyecto ya aprobado) y el Presupuesto MODIFICADO (de la solicitud) a veces se suben el MISMO día
— a diferencia de la Revisión normal, donde `_resumen_presupuesto_general` distingue "versión
inicial" vs. "última versión" por FECHA de subida (correcto ahí porque las correcciones ocurren en
momentos distintos). Por fecha sola, dos documentos subidos el mismo día son indistinguibles.

**Solución implementada**: en vez de versionar por fecha, cada presupuesto vive en su propio TIPO
DE DOCUMENTO — se agregó `mod_presupuesto_original` ("Anexo — Presupuesto original (del proyecto
aprobado)") en `TIPO_DOC_LABELS_MODIFICACION`, junto al ya existente `mod_presupuesto`
("Presupuesto modificado"). Da lo mismo cuándo se suba cada uno: la comparación siempre sabe cuál
es cuál. `mod_presupuesto_original` es SOLO un tipo de documento — no se agregó a
`ITEMS_MODIFICACION`/`ITEMS_MODIFICACION_ORDEN`: el presupuesto ya aprobado no se "revisa" de
nuevo (CNR ya lo aprobó), es dato puro de referencia para la comparación (mismo criterio que el
presupuesto general resumen de la Revisión normal, que tampoco es un ítem aparte).

- `main.py`: `_resumen_presupuesto_modificacion(mod)` — misma `comparar_presupuesto_general()`
  pura que usa la Revisión normal, pero comparando `mod["presupuesto_modificacion"]["original"]`
  vs. `["modificado"]` (sin lista de "versiones" por fecha). Rutas `GET /modificacion/{id}/
  presupuesto` (vista) y `POST /modificacion/{id}/presupuesto/extraer` (dispara
  `extraer_presupuesto_general()` — la misma función de extracción de la Revisión normal — sobre
  los documentos de cada tipo, en paralelo si hay de los dos).
- Template nuevo `modificacion_presupuesto.html`, mismo estilo visual que `presupuesto.html`
  (clases `ppto-tbl`/`ppto-resumen-card`, filtro `clp`) pero con sus propias rutas/acciones — nota
  explícita: para el efecto en la bonificación (que nunca puede subir), remite a la pestaña
  Variables, que ya implementa esa regla — el diff de Presupuesto en sí no la aplica todavía
  (pendiente, ver CLAUDE.md).
- Pestaña "Presupuesto" deja de ser el placeholder deshabilitado "pendiente de implementar" en las
  4 páginas de Modificaciones — ahora es un link real a todas partes.

### Validación

`py_compile`/`pyflakes` OK (sin hallazgos nuevos). Tests nuevos/actualizados: `test_variables_
concurso.py` (wording MEJORA/SE MANTIENE/EMPEORA, sin campo de superficie beneficiada),
`test_resumen_modificacion.py` (prellenado de Variables desde Resumen con conversión de coma a
punto), `test_coherencia_escaneado.py` (nuevo — simula un documento marcado `__PDF_ESCANEADO__`
sin archivo físico disponible y confirma que YA NO devuelve "sin documentos": genera una
observación informativa en su lugar, prueba determinística que no depende de la API real),
`test_presupuesto_modificacion.py` (nuevo — sube Presupuesto original y modificado el MISMO día,
confirma que conviven sin ambigüedad por tener tipos de documento distintos, y que la comparación
se arma bien con datos simulados). Se repitió el test de regresión de la sincronización Diseñador
v135 — Revisión normal sigue intacta.

---

## Modificaciones de Proyecto — v1.8: diagnóstico Respuestas + criterios de dominio (oct-2026)

### "Las observaciones de Coherencia Global no aparecen en Respuestas"

El usuario reportó que, tras revisar el ítem Coherencia Global (2 observaciones generadas), estas
no se veían en la pestaña Respuestas — solo las de Solicitud de Modificación, que ya estaban antes.

**Diagnóstico**: se armó un test dedicado (`test_respuestas_coherencia.py`) que inyecta
observaciones `aprobada` directo en la base de datos para los ítems `mod_solicitud` y
`mod_coherencia` y confirma que `pagina_respuestas_modificacion()`/`grupos_respuestas` SÍ las
agrupa y muestra correctamente a las dos — el texto de ambas observaciones de Coherencia Global
aparece en el HTML sin problema. **No se encontró ningún bug** en el agrupamiento ni en el
guardado: la pestaña Respuestas, igual que en toda la app (Revisión normal incluida), solo muestra
observaciones con `estado == "aprobada"` — las recién generadas por "Revisar ítem" nacen en estado
`"pendiente"` y necesitan aprobarse a mano en el panel principal antes de pasar a Respuestas. La
explicación más probable es que las 2 observaciones de Coherencia Global todavía no se habían
aprobado cuando el usuario revisó Respuestas. Se le explicó esto y se le pidió confirmar si ya
estaban en estado "aprobada" cuando no aparecieron — si el problema persiste con observaciones
efectivamente aprobadas, hace falta un caso puntual (ID de la modificación/observación) para seguir
investigando, porque con datos simulados el flujo funciona como se espera.

### Dónde incorporar criterios de dominio/práctica a la revisión de Modificaciones

El usuario preguntó dónde puede agregar conocimiento práctico que no está escrito en ningún
documento del expediente pero que un revisor humano aplicaría igual — dio dos ejemplos concretos,
y ambos se implementaron esta sesión como demostración del mecanismo:

1. **Efectos secundarios de un cambio de equipo** (ej. cambiar el N° de paneles FV obliga a
   revisar/ajustar la estructura de soporte, aunque el consultor no lo mencione). Se agregó un
   bloque nuevo "EFECTOS SECUNDARIOS DEL CAMBIO" al checklist de `mod_diseno` en `analyzer.py`,
   con 3 ejemplos concretos (paneles FV → estructura de soporte; cambio de bomba → compatibilidad
   del resto del diseño hidráulico; cambio de peso/dimensión/requerimiento eléctrico → obra civil
   o instalación eléctrica asociada) — instruye a la IA a verificarlos DE OFICIO, no solo cuando
   el expediente los menciona.
2. **Exigibilidad relativa del Cuadro de Variables cuando el costo no cambia** — si la modificación
   no altera el costo total del proyecto, exigir el Cuadro de Variables con la misma severidad que
   cuando sí hay efecto en costo/bonificación no tiene sentido (no hay nada que mostrar). Se agregó
   esta excepción al checklist de `mod_cuadro_variables` (no observar con la misma severidad un
   cuadro ausente/incompleto si el costo no varía) y al punto 1 de `mod_coherencia` (el mismo
   criterio aplicado al chequeo de completitud del expediente).

**Mecanismo general, para que el usuario pueda seguir agregando criterios él mismo o pidiéndolo**:
todo el conocimiento de revisión de Modificaciones vive como texto plano en el campo `"checklist"`
de cada entrada de `ITEMS_MODIFICACION` (`analyzer.py`) — exactamente el mismo mecanismo que
`ITEMS_SEP` usa para los 19 ítems de la Revisión normal. Agregar un criterio nuevo es escribirlo
ahí, en el ítem que corresponda (o en `mod_coherencia` si es un criterio transversal que cruza
varios documentos). Anotado en `CLAUDE.md` (sección Archivos clave) para que quede a la vista en
cualquier sesión futura.

### Validación

`py_compile`/`pyflakes` OK. Se repitió toda la suite de tests de Modificaciones + el test de
regresión de la sincronización Diseñador v135 — todo sigue pasando, sin cambios de comportamiento
fuera de los dos checklists ampliados.

---

## Modificaciones de Proyecto — v1.9: desplegables cerrados + Art. 33° + caso real FV (oct-2026)

### Desplegables cerrados por defecto

El usuario reportó que los `<details>` de Revisión por ítem y Respuestas (agregados en v1.7)
siempre aparecían TODOS desplegados — deberían estar cerrados salvo el que se acaba de generar o
se estaba trabajando. Se agregó el parámetro `item_ok` (mismo patrón que usa `proyecto.html` para
abrir el ítem recién revisado) a los redirects relevantes de `main.py`:
- `revisar_item_modificacion()` → `?item_ok={item_key}#item-{item_key}` en el camino exitoso.
- `actualizar_observacion_modificacion()` (aprobar/descartar/pendiente) y
  `eliminar_observacion_modificacion()` → idem, leyendo el `item` de la observación tocada.
- `registrar_respuesta_modificacion()` → `?item_ok={obs.item}#obs-{obs_id}` en Respuestas.
- `pagina_respuestas_modificacion()` pasa `item_ok` al template igual que la página principal.

En las plantillas, `<details open>` (siempre abierto) pasó a `<details {% if item.key == item_ok %}open{% endif %}>` en `modificacion.html`, y `{% if grupo.key == item_ok %}` en
`modificacion_respuestas.html`. Los caminos de error (`error=analisis`/`error=sindocs`) NO llevan
`item_ok` a propósito — si el análisis falló o no hay documentos, no hay nada nuevo que mostrar
abierto; el ancla `#item-{key}` ya hace scroll hasta la tarjeta igual.

### Caso real: cambio de 4→2 paneles FV no generó la observación esperada

El usuario probó con su caso real (reducción de 4 paneles de 280W a 2 paneles de 560W) y notó que
"Coherencia Global" NO generó la observación sobre la estructura de soporte ni sobre planos de la
nueva estructura, pese al criterio agregado en la ronda anterior (v1.8). Causa: ese criterio se
había agregado al checklist de `mod_diseno` ("Diseño hidráulico, agronómico u otros diseños
modificados") — pero como esta modificación está clasificada como "cambio sin cálculo", lo más
probable es que el consultor NO subió ningún documento de tipo `mod_diseno` (cree que no aplica un
nuevo diseño) — así que el ítem `mod_diseno` nunca se analiza (sin documentos, no hay nada que
revisar) y el criterio nunca se dispara. **Fix**: el mismo criterio de "efectos secundarios no
declarados" se agregó TAMBIÉN al punto 1 (completitud) de `mod_coherencia` — que corre sobre TODOS
los documentos de la modificación sin importar qué falte, exactamente el lugar correcto para
detectar "se declaró un cambio que típicamente implica un efecto secundario, pero ningún documento
lo aborda". El texto es explícito en que esto aplica AUNQUE la modificación esté clasificada como
"cambio sin cálculo" — la ausencia de cálculo no implica ausencia de efecto físico en la estructura
de soporte, y puede seguir requiriendo planos actualizados aunque no requiera un nuevo cálculo
hidráulico/estructural.

Lección para criterios futuros: un criterio de dominio que debe pescar un CASO FALTANTE (el
consultor no subió lo que debería) tiene que vivir en `mod_coherencia` (corre siempre, con lo que
haya), no solo en el ítem temático al que lógicamente pertenece (que solo corre si hay documentos
de ese tipo). Si el criterio es sobre CALIDAD de un documento que sí se subió, el ítem temático
basta.

### Nuevo criterio legal: Art. 33° del Reglamento de la Ley Nº 18.450

El usuario subió a Google Drive el Reglamento vigente (D.S. Nº 95/2015, Minagri — "antiguo pero al
no existir uno nuevo, se considera") y señaló que el Art. 33° exige que la Solicitud de
Modificación esté firmada por el Beneficiario Y el Consultor. Se leyó el artículo completo desde
Drive; además de la firma, confirma/da base legal más fuerte a varios criterios ya implementados:

> "La Comisión aceptará modificaciones a los proyectos una vez resuelto el Concurso, siempre que
> estas modificaciones mantengan o mejoren las variables de Concurso que le permitieron obtener su
> bonificación. [...] Se aceptarán modificaciones de Proyectos siempre que se mantenga el objetivo
> original de éste. [...] La modificación en ningún caso podrá aumentar el monto de la bonificación
> aprobada. La solicitud de modificación deberá ser suscrita por el Beneficiario y el Consultor y
> contener al menos los siguientes antecedentes: a) Objetivo específico y justificación detallada
> de la misma; b) Efectos sobre el costo del proyecto; c) Adjuntar planos y diseños, cuando
> corresponda; y d) Cualquier otro documento que sea necesario [...]"

Cambios en `analyzer.py`:
- `mod_solicitud`: dos bloques nuevos — **FIRMAS** (verificar que el documento esté firmado por
  AMBOS, Beneficiario y Consultor — una solicitud firmada por uno solo incumple el Art. 33°) y
  **OBJETIVO ORIGINAL** (el cambio no debe desvirtuar el objetivo/propósito del proyecto aprobado).
- `mod_cuadro_variables`: la regla de "bonificación nunca sube" ahora cita el Art. 33° de forma
  literal como base legal, además de la consistencia con Presupuesto modificado.
- La letra a-d del Art. 33° coincide con los antecedentes mínimos que ya se verificaban vía el
  Instructivo CNR (no fue necesario reescribir esa parte) — el Instructivo es la reglamentación
  operativa de este mismo artículo.

### Validación

`py_compile`/`pyflakes` OK. Test nuevo `test_details_cerrados.py`: confirma que, sin `item_ok` en
la URL, ningún `<details>` viene abierto; que con `?item_ok=mod_coherencia` SOLO ese grupo viene
abierto (los demás cerrados); y que el flujo de `revisar-item` exitoso no revienta. Se repitió
toda la suite de Modificaciones (`test_modificaciones.py`, `test_variables_concurso.py`,
`test_resumen_modificacion.py`, `test_coherencia_escaneado.py`,
`test_presupuesto_modificacion.py`, `test_respuestas_coherencia.py`) y el test de regresión de la
sincronización Diseñador v135 — todo sigue pasando, Revisión normal sigue intacta.

---

## Modificaciones de Proyecto — v1.10: criterio de cadena obra civil → presupuesto (oct-2026)

El usuario confirmó que el fix anterior (estructura de soporte FV en Coherencia Global) ya generó
la observación esperada en su caso real. De paso dio un criterio nuevo, de la misma familia
"efectos secundarios no declarados": si cambia una obra civil de un proyecto de tecnificación
(ej. tamaño/ubicación de un acumulador, caseta de bombeo, losa), eso dispara una cadena —
cambia el PLANO (ya no dibuja la obra real) → cambia la CUBICACIÓN (las cantidades ya no
corresponden) → cambia el PRESUPUESTO (el costo de esas partidas). Se agregó como un segundo caso
dentro del mismo bloque "EFECTOS SECUNDARIOS NO DECLARADOS" del punto 1 de `mod_coherencia` en
`analyzer.py` (junto al de paneles FV/estructura de soporte) — instruye a observar tanto la
ausencia de alguno de los tres documentos (Planos/Cubicaciones/Presupuesto modificados) como la
inconsistencia entre ellos si alguno quedó desactualizado respecto a los otros.

### Validación

`py_compile`/`pyflakes` OK. Se repitió toda la suite de tests de Modificaciones y el test de
regresión de la sincronización Diseñador v135 — todo sigue pasando (cambio de solo texto en un
checklist, sin tocar lógica de código).

---

## Modificaciones de Proyecto — v1.11: Ficha de Modificación (informe imprimible) (oct-2026)

El usuario adjuntó el "Informe de Modificación 202-2024-16-078.pdf" real del SEP como formato de
referencia y pidió una versión más simple, análoga a `ficha.html` de la Revisión normal pero con
6 secciones fijas. Se implementó:

**Ruta** `GET /modificacion/{mod_id}/ficha` (`main.py`, justo después de `ver_modificacion()`,
antes de `cambiar_estado_modificacion()`) — modelada en `ficha_revision()` (la Ficha de la
Revisión normal), pero sin la sección "Evaluación del Consultor" (no existe para Modificaciones).
Agrupa observaciones APROBADAS por `item_nombre` (sin excluir severidad "informativa" — a
diferencia de `ficha_revision()`, que sí filtra esa severidad; en Modificaciones el usuario no
pidió esa exclusión y se mantuvo todo lo aprobado), ordenadas según `ITEMS_MODIFICACION_ORDEN`.
Extrae el Concurso con `_extraer_concurso_id()` (la misma función ya usada en otras partes del
código — la plantilla de la Revisión normal lo hace inline con `.split('-')`, pero para la nueva
Ficha se preferió llamar al helper directamente). El Cuadro de Variables se recalcula en caliente
con `calcular_variables_concurso(mod["variables_concurso_datos"])` — igual que en
`pagina_variables_modificacion()`, no se cachea el resultado.

**Template** `templates/modificacion_ficha.html` — standalone (no extiende `base.html`, igual que
`ficha.html`), con las 6 secciones pedidas por el usuario, en este orden exacto:
1. Código / Concurso / Beneficiario (`proyecto.postulante`) / Consultor (`resumen.consultor`).
2. "Motivo Solicitud Modificación": `resumen.justificacion`.
3. "Revisión Convenio CNR": Revisor (`proyecto.revisor_nombre`) / Estado revisión
   (`proyecto.estado | estado_label`).
4. "Observaciones CNR": observaciones aprobadas agrupadas por ítem (mismo patrón visual que
   `ficha.html`, pero sin el detalle de rondas de subsanación — se omitió a propósito, el usuario
   pidió "puede ser más simple").
5. "Conclusión" (estado de revisión) + tabla de 3 columnas [Aumenta en UF | Igual | Disminuye en
   UF] — un solo valor se llena según el signo de `resultado_var.diferencia_costo_uf`
   (positivo → Aumenta, cero → Igual, negativo → Disminuye con el valor absoluto), las otras dos
   celdas muestran "—". El PDF real de referencia mostraba un comportamiento distinto (diferencia
   0 cayendo en la columna "Disminuye" en vez de "Igual") que se interpretó como una
   particularidad/bug del sistema del SEP, no replicada acá.
6. "Cuadro de Variables de Concurso": Costo UF / Aporte % / Bonificación UF (original vs.
   modificado, igual que `modificacion_variables.html`) + una frase de conclusión con el estado
   (`variable_concurso_estado`: mejora/igual/empeora) y, si corresponde, el monto que asume el
   beneficiario (`monto_asumido_beneficiario_uf`).

Si el revisor aún no completó Resumen o Variables, las secciones 2/5/6 muestran un texto
"— pendiente de completar en la pestaña [Resumen|Variables] —" en vez de reventar.

**Formato**: a diferencia de `ficha.html` (A4 implícito, Arial 13px), esta Ficha pide
explícitamente tamaño carta y Calibri 11 — `@page { size: letter; ... }` y
`body { font-family: Calibri, "Carlito", Arial, sans-serif; font-size: 11pt; }`, y en
`descargarPDF()` el jsPDF usa `format: 'letter'` en vez de `'a4'`. El resto del patrón de
impresión/PDF (botones `.no-print`, clase `.imprimiendo` en `beforeprint`/`afterprint`, ajuste de
`padding-top` para que la 1ª hoja no duplique el margen superior, html2pdf.js vía CDN) se copió
tal cual de `ficha.html`.

**Botón**: se agregó "Generar Ficha" en `templates/modificacion.html`, en el header de la card
"Observaciones" (antes era solo un `<h2>` sin acciones), con el mismo estilo
(`btn btn-outline btn-sm`, borde azul `#2b6cb0`) y mismo criterio (`target="_blank"`) que el botón
"Generar Ficha de Revisión" de `proyecto.html`.

### Validación

Test nuevo en el scratchpad de sesión (`test_ficha_modificacion.py`): crea una modificación, pide
la Ficha sin Resumen/Variables completos (verifica 200 + mensajes "pendiente" + formato carta +
Calibri + Concurso extraído bien), completa Resumen y Variables con un caso de costo QUE SUBE
(para probar la columna "Aumenta en UF"), aprueba una observación, y vuelve a pedir la Ficha
verificando que aparezcan Beneficiario, Consultor, Justificación, la observación y el monto
correcto (1000.00 UF) en la columna "Aumenta en UF". También se verificó que el botón "Generar
Ficha" apunta a la ruta nueva desde la página principal de la modificación. `pyflakes` limpio
(único warning preexistente en `main.py:690`, no relacionado). Se repitió el test de regresión de
sincronización Diseñador v135 y toda la suite existente de Modificaciones
(`test_modificaciones.py`, `test_variables_concurso.py`, `test_resumen_modificacion.py`,
`test_details_cerrados.py`) — todo sigue pasando.

---

## Modificaciones de Proyecto — v1.12: Observación manual con selector de ítem (oct-2026)

El usuario pidió que, igual que en la Revisión normal, se pudiera agregar una observación que la
IA no hubiese sugerido, eligiendo a qué ítem va. En `proyecto.html` eso existe como
`_form_obs_manual(proyecto_id, item_key)` — un formulario FIJO a un ítem, incrustado dentro de
cada grupo ya abierto en Observaciones/Notas/"Cumple con la normativa" (`main.py`,
`agregar_observacion_manual()`, ruta `POST /proyecto/{id}/item/{item_key}/observacion/agregar-manual`,
con `item_key` en la URL). Eso funciona ahí porque TODO ítem termina en alguno de esos tres grupos
una vez revisado. En Modificaciones eso no aplica igual: un ítem sin documentos ni observaciones
nunca aparece en ningún grupo de la card "Observaciones", así que un formulario fijo por grupo
dejaría sin forma de agregarle una observación manual a esos ítems.

Se optó por un único formulario con un `<select name="item_key">` (todas las opciones de
`ITEMS_MODIFICACION_ORDEN`), en vez de un formulario por grupo:

- **Ruta** `POST /modificacion/{mod_id}/observacion/agregar-manual` (`main.py`, antes de
  `actualizar_observacion_modificacion()`) — a diferencia de la Revisión normal, el `item_key` NO
  va en la URL sino como campo del formulario (`Form(...)`), justamente porque el selector es uno
  solo para cualquier ítem. Misma validación que la versión de Proyectos (`categoria` en
  tecnica/legal/presupuesto/administrativa, `severidad` en mayor/menor/informativa, texto no
  vacío, 404 si el ítem no existe en `ITEMS_MODIFICACION`). La observación queda con
  `manual: True` y `agregada_por`, y por eso ya la protege la línea existente de
  `revisar_item_modificacion()` que conserva las `manual` al reemplazar las de su ítem
  (`mod["observaciones"] = [o for o in ... if o.get("item") != item_key or o.get("manual")]`) —
  sin tocar código ahí. A diferencia de la versión de Proyectos, NO actualiza ningún contador tipo
  `items_revisados[item_key].n_obs`: Modificaciones no usa ese contador para la tarjeta de cada
  ítem (usa `obs_por_item` calculado al vuelo en cada render de `ver_modificacion()`), así que no
  hay nada que mantener sincronizado.

- **Template** `modificacion.html`, dentro de la card "Observaciones", justo bajo el botón
  "Generar Ficha": un `<details>` colapsable "+ Agregar observación manual" (mismo patrón visual
  que `_form_obs_manual` de Proyectos: textarea + fila de categoría/severidad/referencia +
  botón), con el `<select>` de ítem agregado arriba del textarea. Siempre visible (no depende de
  `hay_obs`), para cubrir también el caso de la primera observación de la modificación.

### Validación

Test nuevo en el scratchpad (`test_obs_manual_modificacion.py`): confirma que el formulario con
selector aparece en la página principal con todas las opciones de ítem; agrega una observación
manual a un ítem SIN documentos ni análisis previo (`mod_otros`); verifica el redirect con
`item_ok`, los campos guardados (`manual=True`, `item`, `agregada_por`), que el texto se vea en la
página, que un `item_key` inválido devuelva 404, y que la observación sobreviva a un
`revisar-item` posterior sobre el mismo ítem (sin documentos). Al correr la suite completa,
`test_details_cerrados.py` falló por una razón de FRAGILIDAD DEL TEST, no del producto: su
búsqueda de texto para ubicar el `<details>` de cada grupo partía de después del `<h2>`
"Observaciones", y el nuevo `<select>` (que lista "Coherencia Global"/"Solicitud de Modificación"
como texto de sus `<option>`) quedó ANTES de los grupos reales, adelantando el primer match. Se
corrigió el test para buscar a partir del cierre (`</form>`) del nuevo formulario — comportamiento
real verificado aparte con un script de depuración: abre/cierra exactamente el grupo correcto.
`pyflakes` limpio (mismo warning preexistente de siempre, no relacionado). Se repitió toda la
suite de Modificaciones y el test de regresión de sincronización Diseñador v135 — todo pasa.

---

## Modificaciones de Proyecto — v1.13: faltaba mostrar la referencia normativa (oct-2026)

El usuario notó que, a diferencia de la Revisión normal, las observaciones sugeridas por la IA en
Modificaciones no mostraban la referencia normativa (manual/instructivo/base que la respalda). No
era un problema de generación: `analizar_item()`/`_analizar_grupo()` usan el mismo `SYSTEM_PROMPT`
único para ambos flujos (Revisión normal y Modificaciones comparten la misma función, solo cambia
`item_override`/`ITEMS_MODIFICACION` vs. `ITEMS_SEP`), así que el modelo ya devuelve
`referencia_normativa` en el JSON y `revisar_item_modificacion()` ya la guarda sin tocarla (el
`for obs in resultado.get("observaciones", [])` solo AGREGA campos como `id`/`item`/`fecha`, no
filtra los que ya trae el modelo). El dato estaba guardado en la base, simplemente ningún
template de Modificaciones lo leía de vuelta — el único lugar que la mencionaba era el campo
`<input name="referencia_normativa">` del formulario para agregarla A MANO.

Se agregó el mismo patrón que usa la Revisión normal, en las 3 vistas de lectura:
- `templates/modificacion.html` (Revisión por ítem): `<p class="text-muted">Ref. normativa:
  {{ obs.referencia_normativa }}</p>` bajo el texto de cada observación — mismo patrón que
  `proyecto.html` línea 126-130.
- `templates/modificacion_respuestas.html`: igual, bajo `{{ obs.texto | propuesta }}` — mismo
  patrón que `respuestas.html` línea 168-169.
- `templates/modificacion_ficha.html`: clase `.obs-ref` nueva (copiada de `ficha.html`, 9pt
  italic gris) y `<div class="obs-ref">Ref.: {{ obs.referencia_normativa }}</div>` bajo cada
  observación de la sección "Observaciones CNR" — mismo patrón que `ficha.html` línea 153-155.

Las 3 vistas ya ocultan la línea cuando `referencia_normativa` viene vacía (observaciones
manuales sin referencia, o notas informativas que no la llevan).

### Validación

Test nuevo en el scratchpad (`test_referencia_normativa_mod.py`): crea una modificación con una
observación aprobada con `referencia_normativa` seteada, confirma que aparece en las 3 vistas
(Revisión por ítem, Respuestas, Ficha — con el formato "Ref.:" exacto de esta última), y que al
vaciar el campo la etiqueta deja de mostrarse (sin quedar un "Ref. normativa:" vacío). `pyflakes`
limpio (mismo warning preexistente, no relacionado). Se repitió toda la suite de Modificaciones
(`test_modificaciones.py`, `test_variables_concurso.py`, `test_resumen_modificacion.py`,
`test_details_cerrados.py`, `test_ficha_modificacion.py`, `test_obs_manual_modificacion.py`) y el
test de regresión de sincronización Diseñador v135 — todo sigue pasando.

---

## Modificaciones de Proyecto — v1.15: tablas de la Ficha no se cortan entre hojas (oct-2026)

El usuario reportó que al imprimir o exportar a PDF el Informe de Modificación, las tablas de la
Conclusión (Aumenta/Igual/Disminuye en UF) o del Cuadro de Variables de Concurso podían quedar
cortadas a la mitad y repartidas en dos hojas, dependiendo de cuántas observaciones hubiera antes
(la sección 4 "Observaciones CNR" es de largo variable, así que dónde cae el salto de página de
las secciones 5/6 varía caso a caso).

En `templates/modificacion_ficha.html` se agregó `page-break-inside: avoid;` a `.tabla-proyecto`,
`.tabla-conclusion` y `.vc-tabla` (ya existía ese mismo criterio en `.obs-item`, de la sección 4).
Además, se envolvió cada sección completa (encabezado + tabla(s) + párrafo de conclusión) en un
`<div class="bloque-no-partir">` nuevo (mismo `page-break-inside: avoid`) para las secciones 5 y
6 — así, si una de las dos no entra completa en lo que queda de la hoja actual, salta ENTERA a la
siguiente en vez de partir solo la tabla a la mitad y dejar el título o el párrafo de conclusión
separado de ella.

Esto alcanza para `window.print()` (el navegador respeta `page-break-inside` nativamente), pero
para "Descargar PDF" (html2pdf.js, que renderiza vía html2canvas + corta el canvas resultante en
páginas) se agregó además la opción `pagebreak: { mode: ['css', 'legacy'], avoid: ['table',
'.bloque-no-partir', '.obs-item'] }` en `descargarPDF()` — el modo `'css'` solo a veces alcanza a
aplicarse bien sobre `<table>` en el render por canvas, así que se lo indica también de forma
explícita vía `avoid` para no depender solo de que html2pdf detecte el CSS por sí mismo.

### Validación

Test nuevo en el scratchpad (`test_ficha_no_partir.py`): confirma que la clase `.bloque-no-partir`
está definida con `page-break-inside: avoid`, que las secciones "Conclusión" y "Cuadro de
Variables de Concurso" quedan envueltas en ella, que `.tabla-conclusion` y `.vc-tabla` tienen el
mismo `page-break-inside: avoid`, y que la opción `pagebreak` explícita llega al script de
`descargarPDF()`. No se puede probar el resultado visual del PDF/impreso desde un TestClient (no
hay navegador real) — la validación queda a nivel de que el HTML/CSS/opciones generadas son las
correctas; el usuario confirma el resultado visual en la app. `pyflakes` limpio (mismo warning
preexistente, no relacionado). Se repitió toda la suite de Modificaciones y el test de regresión
de sincronización Diseñador v135 — todo pasa.

---

## Modificaciones de Proyecto — v1.18: campo "Fecha límite respuestas" (oct-2026)

El usuario pidió un campo nuevo "Fecha límite respuestas:" en el Resumen, visible también en la
Ficha — en la sección "Revisión Convenio CNR", como una tercera columna de la fila
Revisor/Estado revisión (no una fila nueva).

- `templates/modificacion_resumen.html`: se agregó un `<input type="date" name=
  "fecha_limite_respuestas">`, emparejado en la misma fila flex con "Tipo de modificación" (que
  antes iba solo) para no sumar una fila nueva al formulario.
- `main.py`, `guardar_resumen_modificacion()`: nuevo parámetro `fecha_limite_respuestas: str =
  Form("")`, guardado tal cual (string ISO `YYYY-MM-DD`, el formato nativo de `<input
  type="date">`) en `resumen["fecha_limite_respuestas"]` — sin conversión, igual que el resto de
  los campos de ese formulario.
- `templates/modificacion_ficha.html`, sección "Revisión Convenio CNR": se agregaron dos `<td>`
  más a la fila existente (`Fecha límite respuestas` / valor), usando el filtro `|fecha` ya
  existente (`_fmt_fecha()` en `main.py`) para mostrarla en formato chileno dd/mm/aaaa —
  `datetime.fromisoformat()` acepta directamente una fecha sin hora, así que no hizo falta
  tocar el filtro. Si no se ha completado, muestra "—" en vez de dejar la celda vacía o reventar.

### Validación

Test nuevo en el scratchpad (`test_fecha_limite_respuestas.py`): confirma que el campo aparece en
el formulario de Resumen, que se guarda y se precarga al volver a esa página, que aparece en la
Ficha ya formateada (`2026-11-15` → `15/11/2026`), y que una modificación sin esa fecha muestra
"—" en la Ficha en vez de fallar. `pyflakes` limpio (mismo warning preexistente). Se repitió toda
la suite de Modificaciones y el test de regresión de sincronización Diseñador v135 — todo pasa.

---

## Modificaciones de Proyecto — v1.17.1: selector de Estado en Respuestas mal ubicado (oct-2026)

El usuario reportó que, tal como se agregó en v1.16, el selector de Estado dentro del `<nav
class="proj-nav">` de Respuestas estaba mal: al vivir dentro del mismo contenedor flex que las
pestañas, las empujaba y las apilaba a la izquierda en vez de dejarlas en una fila prolija. Pidió
sacarlo de ahí y, ya que se crea una fila nueva para alojarlo, aprovechar esa misma fila para
agregar "Costo API:" — que, a diferencia de Resumen y Revisión por ítem, nunca había existido en
Respuestas.

En `templates/modificacion_respuestas.html` se revirtió el selector fuera del `<nav>` (que vuelve
a ser solo las 5 pestañas, sin estilos ni contenido extra) y se creó una `<div>` nueva ARRIBA del
`<nav>` con: `<span>Costo API:</span>` + `{% include "_costo_api.html" %}` a la izquierda, y el
mismo selector de Estado (sin cambios internos, solo de ubicación) empujado al extremo derecho
con el truco de siempre (`<span style="flex:1;">`). En `main.py`, `pagina_respuestas_
modificacion()` ahora pasa `"costo_api": _costo_para_vista(mod)` al contexto — antes no lo tenía,
así que `_costo_api.html` (que espera esa variable) no mostraba nada.

### Validación

Se amplió `test_estado_resumen_respuestas.py`: confirma que el selector YA NO está dentro del
`<nav class="proj-nav">...</nav>` (se busca el contenido entre esas dos etiquetas y se verifica
que no contenga `menu-estado-wrapper`), y que "Costo API:" ya aparece en la página. `pyflakes`
limpio (mismo warning preexistente, solo corrido de línea). Se repitió toda la suite de
Modificaciones y el test de regresión de sincronización Diseñador v135 — todo pasa.

---

## Modificaciones de Proyecto — v1.17: derivar observaciones de Coherencia Global (oct-2026)

El usuario pidió el equivalente al "Derivar a ítem del SEP" que ya existe en la Revisión normal
para Coherencia Global: igual que ahí, "Coherencia Global" en Modificaciones no es una categoría
real del SEP — es un cierre transversal interno de la app que revisa el expediente completo — y
muchas de sus observaciones corresponden en realidad a un ítem real (ej. "no se adjuntó el plano
actualizado" debe terminar en el ítem Planos, no quedarse en Coherencia Global).

- **Ruta** `POST /modificacion/{mod_id}/observacion/{obs_id}/derivar-item` (`main.py`, justo
  después de `agregar_observacion_manual_modificacion()`) — copia exacta de la lógica de
  `derivar_observacion_item()` (Revisión normal): valida que el `item_key` destino exista en
  `ITEMS_MODIFICACION` y no sea `mod_coherencia`; guarda `obs["derivada_de"]` con el nombre de
  origen SOLO la primera vez que se deriva desde Coherencia Global (si ya tenía ese campo, no se
  pisa — conserva el origen real aunque se vuelva a derivar); actualiza `item`/`item_nombre`; no
  usa el campo `numero` (Modificaciones no numera observaciones de forma persistente, a
  diferencia de la Revisión normal — el número que se ve en pantalla/Ficha es solo
  `loop.index` al renderizar).
- **Template** `modificacion.html`: el formulario (mismo markup que `_form_derivar_item` de
  `proyecto.html`, sin crear una macro nueva ya que en Modificaciones solo se necesita en un
  lugar) aparece SOLO dentro del grupo cuyo `item.key == 'mod_coherencia'` — el `<select>` lista
  todos los ítems de `items_lista` excepto `mod_coherencia` mismo. Se agregó también el badge
  `<span class="badge badge-administrativa" title="Derivada desde ...">derivada</span>`, igual
  al de `proyecto.html`, junto a los demás badges de cada observación.

### Validación

Test nuevo en el scratchpad (`test_derivar_item_modificacion.py`): confirma que el formulario de
derivar aparece solo en el grupo Coherencia Global (no en otros ítems) y que su `<select>` no
ofrece `mod_coherencia` como destino; deriva una observación real a "Planos modificados" y
confirma `item`/`item_nombre`/`derivada_de` actualizados, el redirect con `item_ok`, el badge
"derivada" visible después, y que el formulario de derivar ya no aparece (no quedan observaciones
en Coherencia Global); y que derivar a `mod_coherencia` o a un ítem inexistente devuelve 400.
`pyflakes` limpio (mismo warning preexistente, solo corrido de línea). Se repitió toda la suite
de Modificaciones y el test de regresión de sincronización Diseñador v135 — todo pasa.

---

## Modificaciones de Proyecto — v1.16: selector de Estado también en Resumen/Respuestas (oct-2026)

El usuario notó que el selector de Estado de la modificación (menú desplegable con los estados
tipo "Pendiente"/"Observado"/"Aprobado", igual al de la Revisión normal) solo existía en Revisión
por ítem, y lo pidió también en Resumen y Respuestas — con la condición explícita de no agregar
una fila nueva al layout (empujar contenido hacia abajo), sino insertarlo en una fila ya existente.

- `templates/modificacion_resumen.html`: el selector se agregó al final de la fila que ya tenía
  "← Volver" + el `<h1>` (antes solo esos dos elementos); se le puso `flex-wrap:wrap` al
  contenedor y un `<span style="flex:1;">` de relleno para empujar el selector al extremo
  derecho de esa misma fila.
- `templates/modificacion_respuestas.html`: esa página no tenía ninguna fila de encabezado propia
  (solo el `<nav class="proj-nav">` con las pestañas), así que el selector se agregó al final del
  propio `<nav>` — con el mismo truco del `<span style="flex:1;">` para empujarlo al extremo
  derecho de la fila de pestañas, sin agregar una fila nueva.
- Ambas plantillas necesitaban `estados_proyecto_opciones` en el contexto (Respuestas ya lo
  recibía desde antes; a `pagina_resumen_modificacion()` en `main.py` se le agregó
  `"estados_proyecto_opciones": [(e, ESTADOS_PROYECTO_COLOR_SOLIDO[e]) for e in
  ESTADOS_PROYECTO]`, igual que en las otras 3 rutas que ya lo pasaban) y el script
  `toggleMenuEstado()` + el listener de click-afuera-cierra-el-menú (copiados tal cual del
  `<script>` que ya existía en `modificacion.html`, ninguna de las dos plantillas tenía uno).
- El formulario de cada opción del menú sigue apuntando al mismo
  `POST /modificacion/{mod_id}/estado` ya existente — pero esa ruta (`cambiar_estado_
  modificacion()`) redirigía SIEMPRE a la página principal (`/modificacion/{mod_id}`), sin
  importar desde qué pestaña se cambió el estado. Con el selector ahora en 3 lugares distintos,
  eso saldría de Resumen/Respuestas hacia Revisión por ítem cada vez — una regresión de UX. Se
  agregó `_volver_a_modificacion(request, mod_id)` (análoga a `_volver_a()`, que ya hace esto
  mismo para la Revisión normal desde hace tiempo): lee el header `Referer` y, si coincide con
  `/resumen`, `/respuestas`, `/variables` o `/presupuesto`, vuelve ahí; si no reconoce nada (o
  viene de la página principal, que no tiene sufijo), vuelve a la página principal por defecto.

### Validación

Test nuevo en el scratchpad (`test_estado_resumen_respuestas.py`): confirma que el selector
aparece en Resumen y en Respuestas; que cambiar el estado desde Resumen (con `Referer` simulado)
vuelve a Resumen, desde Respuestas vuelve a Respuestas, desde la página principal sigue volviendo
ahí (sin regresión), y que sin `Referer` el default sigue siendo la página principal; y que el
estado efectivamente queda guardado. `pyflakes` limpio (mismo warning preexistente, solo corrido
de línea por las inserciones de código). Se repitió toda la suite de Modificaciones y el test de
regresión de sincronización Diseñador v135 — todo pasa.

---

## Modificaciones de Proyecto — v1.14: observaciones sugeridas editables (oct-2026)

El usuario pidió que las observaciones sugeridas por la IA se puedan editar en Revisión por
ítem, igual que en la Revisión normal. El backend YA soportaba esto: la ruta
`POST /modificacion/{mod_id}/observacion/{obs_id}/estado` (`actualizar_observacion_modificacion()`)
ya recibía `texto_editado: str = Form(None)` y lo aplicaba (`if texto_editado: obs["texto"] =
texto_editado`) desde que se creó, solo que `modificacion.html` mostraba el texto en un `<p>` de
solo lectura — nunca había un `<textarea>` para aprovechar ese parámetro.

Se reemplazó el `<p>` por un `<textarea name="texto_editado" class="auto-expand">` (mismo patrón
que `proyecto.html` línea 122-129), y se reestructuraron los 4 botones de acción (Aprobar/
Descartar/Pendiente/Eliminar), que antes eran 4 `<form>` independientes uno junto al otro: ahora
Aprobar/Descartar/Pendiente viven DENTRO del mismo `<form>` que el textarea (así el texto editado
viaja junto con el cambio de estado en un solo submit, igual que en la Revisión normal), y
Eliminar quedó como un `<form id="elim-{{ obs.id }}">` oculto aparte, enlazado por el atributo
`form="elim-{{ obs.id }}"` del botón — mismo truco que usa `proyecto.html` para que un botón
dispare un `<form>` que no lo contiene directamente. Se agregó el mismo script `autoExpand()` de
`proyecto.html` al final de `modificacion.html`, para que el alto del textarea se ajuste solo al
contenido en vez de quedar con scroll interno.

Efecto colateral esperado (no un bug): el test `test_modificaciones.py` verificaba que el texto
de 2 párrafos se viera completo buscando la clase CSS `white-space:pre-wrap` del `<p>` anterior.
Un `<textarea>` preserva saltos de línea de forma NATIVA sin necesitar ese CSS, así que se ajustó
esa aserción para buscar el `<textarea>` en vez de la clase — el comportamiento visible (texto
completo, con sus saltos de línea) es el mismo o mejor (ahora además editable).

### Validación

Test nuevo en el scratchpad (`test_editar_obs_modificacion.py`): confirma que el texto aparece en
un `<textarea class="auto-expand">` en vez de un `<p>`; edita el texto Y aprueba en el mismo
submit (mismo patrón que la Revisión normal), confirma que el texto quedó editado, el estado
cambió y la `referencia_normativa` no se tocó; y confirma que Eliminar sigue funcionando a través
del formulario oculto enlazado por `form=`. `pyflakes` limpio (mismo warning preexistente, no
relacionado). Se repitió toda la suite de Modificaciones (con el ajuste de
`test_modificaciones.py` descrito arriba) y el test de regresión de sincronización Diseñador
v135 — todo pasa.

---


## Rediseño visual "Liquid Glass" — toda la app (oct-2026)

El usuario pidió una pasada estética general: "gráfica más al estilo Apple, con menús Liquid
Glass y minimalismo funcional", con la condición explícita de no afectar el funcionamiento (solo
estética y ordenamiento). La base ya era bastante "Apple-like" (SF system font, azul `#0071e3`,
botones pastilla, blur en el nav, modo claro/oscuro) — el trabajo fue llevarla más lejos hacia
el lenguaje "Liquid Glass" (vidrio esmerilado translúcido con blur+saturate, brillo superior
simulando el filo del vidrio, sombras suaves en capas) y de paso ordenar: varias plantillas
duplicaban exactamente el mismo bloque CSS, que ahora vive en un solo lugar.

**Alcance: solo `templates/base.html`** (el sistema de diseño compartido) + eliminar bloques
`<style>` duplicados en 9 templates que repetían la misma regla. Cero cambios de HTML
estructural, cero JS, cero rutas de `main.py` — nada que pudiera afectar comportamiento.

### Cambios en `base.html`

- **Variables nuevas**: `--glass`, `--glass-strong`, `--glass-border`, `--glass-highlight`
  (translúcidas, con su par en `html.dark-mode`), `--shadow-sm`. `--shadow` se hizo más suave y
  extendida (sombra "flotante" en dos capas, típica de iOS/visionOS en vez de una sombra dura
  y corta). Radios (`--r-lg`/`--r`/`--r-sm`) subieron levemente (14→18, 10→12, 7→8) para esquinas
  más "continuas".
- **Fondo del body**: un wash radial MUY sutil (dos manchas de color, azul y verde, al 4-6% de
  opacidad) detrás de todo — sin esto, el blur de `.card`/`nav`/etc. no tiene nada que desenfocar
  y el "vidrio" se ve idéntico a un panel opaco común. Con variante para `dark-mode`.
  no afecta el contraste de texto (el texto vive en `--text`, no en el fondo).
- **`nav`** (barra superior): pasó de un blanco semi-opaco fijo a `--glass-strong` + blur más
  consistente con el resto, con un filo superior más claro (`box-shadow inset`) simulando luz
  sobre el borde del vidrio.
- **`.card`**: de superficie opaca (`var(--surface)`) a vidrio esmerilado real
  (`background: var(--glass)` + `backdrop-filter: blur(20px) saturate(180%)` + borde translúcido
  + el mismo brillo superior inset). Es el cambio más visible — TODA la app usa `.card` para casi
  todo (resúmenes, formularios, tablas de resultados, etc.), así que este único cambio se propaga
  a prácticamente cada pantalla sin tocar ningún template.
- **Botones** (`.btn-primary/-danger/-success/-outline/-ghost`): mismo color de fondo que
  siempre (no se tocó la semántica de color), pero con un `box-shadow: inset 0 1px 0
  rgba(255,255,255,.25)` que da una leve textura de relieve/vidrio en vez de color plano, más una
  micro-animación de presión (`transform: scale(0.97)` en `:active`) para feedback táctil.
  `.btn-outline` pasó de fondo transparente a vidrio translúcido (`var(--glass)` + blur).
- **Inputs/selects/textareas**: fondo translúcido (`rgba(255,255,255,0.6)` en vez de blanco
  sólido) + sombra interior sutil, coherente con el resto del vidrio. El override de
  `html.dark-mode input` pasó de `#0d1117` sólido a `rgba(13,17,23,0.7)` translúcido, mismo
  criterio.
- **`.costo-api-panel`/`.apps-menu-panel`** (los dos dropdowns flotantes que ya existían, con
  patrón `<details>` sin JS): mismo tratamiento de vidrio que `.card`, para que el menú flotante
  no se vea como un recorte opaco sobre el fondo con blur.
- **`.proj-nav`/`.proj-tab`/`.proj-tab.proxima`/`.nav-badge`/`.spinner-chico` + `@keyframes
  girar-spinner` — MOVIDOS a `base.html` (antes vivían duplicados, carácter por carácter
  idéntico, en el `<style>` de cada template que los usaba: `proyecto.html`, `calculos.html`,
  `respuestas.html`, `presupuesto.html`, `modificacion.html`, `modificacion_resumen.html`,
  `modificacion_respuestas.html`, `modificacion_variables.html`, `modificacion_presupuesto.html`
  — 9 archivos para `.proj-nav`, 3 de ellos también tenían `.spinner-chico` duplicado). De paso,
  `.proj-tab` cambió de estilo: antes era un subrayado plano bajo el texto (estilo pestaña de
  navegador); ahora es un "segmented control" estilo iOS — una pista translúcida
  (`background: rgba(130,130,140,0.08)`) con una pastilla de vidrio flotando sobre la pestaña
  activa (`.proj-tab.activa`, con su propia sombra suave), que es el patrón real que usa Apple en
  Ajustes/Configuración. `.nav-badge` (el contador rojo de "N pendientes") pasó del hexadecimal
  fijo `#c0392b` a `var(--red)`, para que en modo oscuro tome el rojo correcto del tema en vez de
  quedar desfasado.

**IMPORTANTE para cambios futuros**: cualquier ajuste a `.proj-nav`/`.proj-tab`/`.nav-badge`/
`.spinner-chico` se hace SOLO en `base.html` de ahora en adelante — si una sesión futura necesita
tocar el estilo de las pestañas de un proyecto o modificación, el lugar es `base.html`, no cada
template individual (eso fue justamente lo que se corrigió acá).

No se tocaron los colores semánticos de `.badge-*` (mayor/menor/informativa/etc.) ni los
`#2b6cb0`/`#276749`/etc. hardcodeados dentro de templates individuales (botones específicos como
"Generar Ficha", links de referencia normativa, etc.) — cambiarlos habría significado editar
decenas de inline-styles dispersos por todo el código con alto riesgo de inconsistencia o de
romper alguna aserción de test que compara ese string exacto, para un beneficio visual marginal
frente a los cambios de `base.html`. Si en una sesión futura el usuario pide extender el "Liquid
Glass" a esos elementos puntuales, conviene hacerlo acotado, color por color, no en bloque.

### Validación

Cambio puramente de CSS (ninguna ruta de `main.py` tocada, ningún atributo `class`/`id` de HTML
tocado — solo contenido de `<style>`). Se verificó: balance de llaves del `<style>` de
`base.html` (102 aperturas / 102 cierres), que no queda ninguna definición duplicada de
`.proj-nav`/`.proj-tab`/`.nav-badge`/`.spinner-chico` fuera de `base.html` (`grep` sobre las 9
plantillas), y que el dashboard renderiza 200 con el CSS centralizado presente. Se corrió TODA la
suite de tests existente (Modificaciones completa + `test_coherencia_escaneado.py`,
`test_presupuesto_modificacion.py`, `test_respuestas_coherencia.py`, `test_rondas.py` — este
último ejercita `proyecto.html`/`respuestas.html` de la Revisión normal — y `test_sync_v135.py`/
`test_sync_v135_render.py`) — todo sigue pasando, confirmando que ninguna aserción sobre HTML
renderizado se vio afectada por el cambio de estilos.

## Rediseño "Liquid Glass" — corrección: el efecto no se notaba (nov-2026)

El usuario probó el rediseño anterior (sección previa de este historial) y reportó: "no veo
cambio alguno" — descartó caché (probó en pestaña normal de Chrome Y Firefox, sin la app
instalada) y confirmó que el deploy sí se completó. Al pedirle que mirara específicamente las
pestañas, confirmó: "se ve como una pastilla, pero es solo de color claro, sin ningún efecto".
Esa descripción exacta apuntó al bug real, sin necesidad de ver captura de pantalla:

**Causa 1 (bug real):** `.proj-tab.activa` tenía `background: var(--glass-strong)` pero NUNCA se
le agregó `backdrop-filter` — se armó la pastilla (el cambio de forma SÍ se notaba, "subrayado" →
"pastilla") pero sin ningún `blur()`/`saturate()` propio, quedaba como un simple rectángulo claro
semi-opaco. Mismo problema en el contenedor `.proj-nav`.

**Causa 2 (de diseño, no bug):** `.card` SÍ tenía `backdrop-filter` desde la primera versión,
pero el blur de un elemento solo tiene efecto visible sobre lo que queda DEBAJO de él en pantalla
— y los `.card` de esta app no se superponen a nada (van uno debajo del otro en flujo normal del
documento), así que debajo de cada `.card` solo había el fondo liso de la página. Blurear un
fondo prácticamente plano no produce ningún artefacto visible: por eso "no se nota". El wash de
color que se agregó al `body` en la primera versión existía, pero con opacidades de 4-6% era
demasiado sutil — ni siquiera entrecerrando los ojos se notaba la diferencia de tinte entre un
`.card` translúcido y uno opaco.

### Corrección aplicada (`templates/base.html`)

1. **`.proj-tab.activa`** y **`.proj-nav`**: se les agregó `backdrop-filter: blur(14-16px)
   saturate(160%)` (+ prefijo `-webkit-`) — el bug puntual que describió el usuario.
2. **Wash de fondo del `body`**: subido de 4-6% de opacidad a 10-18%, con una tercera mancha de
   color (naranja/ámbar) además de azul y verde, y `background-attachment: fixed` (para que no
   se mueva con el scroll — un ancla de color estable detrás de todo). Con este wash más fuerte,
   aunque `.card` siga sin blurear nada con detalle real debajo, el AUMENTO del color que se
   filtra a través de la superficie translúcida (el "vibrancy" real del Liquid Glass de Apple —
   tanto como el blur, es la transparencia tiñéndose con el color del fondo) ya es visible a
   simple vista.
3. **`--glass`/`--glass-strong`** (las variables de fondo translúcido que usan `.card`,
   `.proj-tab.activa`, `nav`, los dropdowns, etc.): opacidad bajada de 0.72/0.86 a 0.55/0.72 en
   modo claro (0.72/0.88 → 0.58/0.76 en oscuro) — menos "blanco opaco", más transparencia real,
   para que el wash de fondo se note a través sin perder legibilidad del texto (el contraste del
   texto no depende de esto: usa `--text`, que sigue siendo casi negro/casi blanco sobre un fondo
   que sigue siendo predominantemente claro/oscuro, solo que ahora tintado).

**Aprendizaje para la próxima vez que se toque esto**: el `backdrop-filter` (blur) solo es
visible en elementos que se SUPERPONEN a otro contenido con detalle (la `nav` sticky al hacer
scroll, los paneles flotantes `.costo-api-panel`/`.apps-menu-panel`/`.proj-tab.activa` sobre el
resto de la pestaña) — en elementos que van en flujo normal del documento sin superponerse a
nada (como `.card`), el efecto "vidrio" depende enteramente de la transparencia + el color de
fondo detrás, NO del blur. Si en el futuro "no se nota" el vidrio en un elemento nuevo, revisar
primero si tiene su propio `backdrop-filter` (no solo heredado de una variable de color) y
segundo si hay algo con suficiente color/contraste detrás para que la transparencia se note.

### Validación

Mismo criterio que el cambio anterior: balance de llaves del `<style>` de `base.html` (102/102),
y toda la suite de tests (Modificaciones completa + `test_coherencia_escaneado.py`,
`test_presupuesto_modificacion.py`, `test_respuestas_coherencia.py`, `test_rondas.py`,
`test_sync_v135.py`/`test_sync_v135_render.py`) — todo sigue pasando. No se puede verificar el
resultado visual desde este entorno (sin navegador real); queda a la espera de que el usuario
confirme en la app.

## Rediseño "Liquid Glass" — receta del skill stormaref/LiquidGlassSkill (nov-2026)

El usuario probó la corrección anterior y reportó que SEGUÍA sin verse ningún cambio (confirmado
en Chrome y Firefox, sin caché de por medio) y pidió explícitamente usar un skill externo:
primero `zakisheriff/Claude-Liquid-Glass-Skill`, luego (al mostrarle que ese era para apps
nativas iOS/React Native, inaplicable a una página web) `stormaref/LiquidGlassSkill`.

Se clonaron ambos (`git clone` anónimo de solo lectura, sin agregarlos como repos del proyecto)
para leerlos completos antes de decidir:

- **`zakisheriff/Claude-Liquid-Glass-Skill`**: descartado — es para SwiftUI/UIKit nativo y React
  Native/Expo. Sus "dos leyes" son literalmente lo contrario de lo que un navegador puede hacer:
  prohíbe "nunca fingir vidrio con BlurView/.ultraThinMaterial/blur+opacidad" y exige usar APIs
  nativas (`.glassEffect()`, `GlassEffectContainer`, `NativeTabs`) que no existen en HTML/CSS. No
  aporta nada a una app FastAPI+Jinja renderizada en navegador.
- **`stormaref/LiquidGlassSkill`**: SÍ aplicable — es CSS puro (+ una directiva Angular opcional
  de refracción vía SVG, que no se portó: requiere un runtime JS que bakea un `displacement map`
  por elemento, es Chromium-only, y el propio skill la describe como "progressive enhancement" —
  sin ella "sigues teniendo un panel esmerilado decente", que es lo que se necesitaba). Confirmó
  el diagnóstico de la ronda anterior casi palabra por palabra: *"Reaching for more blur when the
  glass looks gray. The cause is almost always rule 1: the backdrop is flat."* — y entregó una
  receta de tokens ya probada (`assets/liquid-glass.css`) en vez de improvisar valores.

### Qué cambió en `templates/base.html` (receta del skill, adaptada)

1. **El fondo ambiental pasó de `background` directo en `<body>` a un pseudo-elemento
   `body::before` fijo al viewport** (`position: fixed; inset:0; z-index:-1`) + `body { position:
   relative; isolation: isolate; }` — el patrón exacto que usa el skill (`.liquid-glass-backdrop`)
   en vez de mi primer intento (un `background` con `background-attachment:fixed` puesto directo
   en `body`). El skill es explícito en que esto es la forma recomendada, no decorativa — y es
   más robusto entre navegadores que depender de cómo cada motor compone un `background` fijo del
   propio elemento raíz con el `backdrop-filter` de sus descendientes.
2. **El wash de color subió de intensidad otra vez**, ahora con 4 manchas (azul, morado/violeta,
   verde, ámbar) en unidades `rem` como el skill (40rem≈640px de diámetro), con alfa 0.16-0.22 en
   claro y 0.2-0.28 en oscuro — más fuerte que la versión anterior (que ya había subido de
   4-6% a 10-18% y tampoco alcanzó).
3. **El "rim" (filo de vidrio) pasó de 1 capa a 3**, calcado del skill:
   `--glass-rim-top` (más clara, simula luz pegando arriba), `--glass-rim-hairline` (línea fina
   intermedia), `--glass-rim-bottom` (remate tenue abajo) — aplicado a `.card`, `nav`,
   `.proj-tab.activa`, `.costo-api-panel`, `.apps-menu-panel`. Antes solo había
   `inset 0 1px 0 var(--glass-highlight)`, una sola capa — el skill es explícito en que un solo
   inset no alcanza a leerse como "borde pulido".
4. **Las variables `--glass`/`--glass-strong` bajaron de opacidad** (0.55/0.72 → 0.42/0.6 en
   claro; 0.58/0.76 → 0.46/0.64 en oscuro) para que el wash de fondo se note más A TRAVÉS de la
   superficie — pero NO se llevaron al 6% literal que usa el skill, porque esa receta está pensada
   para paneles con poco texto (dashboards); esta app tiene tablas y formularios densos adentro
   de cada `.card`, y a 6% de opacidad el texto pierde legibilidad sobre la parte más "ocupada"
   del mesh (pitfall que el propio skill señala: "Text over the calm part of the mesh... switch
   to a heavier tier when a surface must stay readable"). Se documenta la desviación a propósito
   por si una sesión futura quiere ajustarlo.
5. **Los dropdowns** (`.costo-api-panel`, `.apps-menu-panel`) subieron a blur(24px)/saturate(140%)
   — el "tier menú" del skill, más blur/opacidad que `.card` porque flotan sobre contenido
   arbitrario de la página y la legibilidad no puede depender de qué haya quedado debajo.
6. Se eliminó `html.dark-mode .proj-tab.activa { background: var(--glass-strong); }` — quedó
   redundante: `--glass-strong` ya cambia de valor automáticamente en modo oscuro vía la cascada
   de variables, no hacía falta repetir la regla.

**No se portó la directiva de refracción SVG** (el "segundo half" del skill) — requiere Angular o
un port manual a JS vanilla que bakee un `<filter>` SVG con un `feDisplacementMap` por elemento,
calculado en tiempo real contra el tamaño/radio de cada panel; es sustancialmente más trabajo,
solo funciona en Chromium (Safari "parsea y no pinta nada", según el propio skill), y el mismo
autor aclara que sin ella "sigues teniendo un panel esmerilado decente" — la mejora es el
resplandor curvado en el borde, no la diferencia entre "se ve" y "no se ve". Si el usuario quiere
ese nivel exacto de fidelidad más adelante, es un trabajo aparte y más grande (portar
`liquid-glass.directive.ts` + `references/refraction.md` a JS plano).

### Validación

Mismo criterio que las rondas anteriores: balance de llaves (102/102), toda la suite de tests
(Modificaciones completa + `test_coherencia_escaneado.py`, `test_presupuesto_modificacion.py`,
`test_respuestas_coherencia.py`, `test_rondas.py`, `test_sync_v135.py`/`test_sync_v135_render.py`)
— todo sigue pasando. **Sigue sin poder verificarse el resultado visual desde este entorno** (sin
navegador real) — si esta ronda tampoco se nota, el paso siguiente recomendado es que el usuario
abra DevTools (clic derecho → Inspeccionar → pestaña "Computed" sobre un `.card` o `nav`) y
confirme si `backdrop-filter` aparece con un valor real (`blur(...) saturate(...)`) o `none`: si
aparece `none` a pesar de estar declarado en el CSS, el problema deja de ser de diseño/CSS y pasa
a ser de soporte/aceleración de hardware del navegador o del sistema, que requiere un diagnóstico
distinto (y una estrategia sin `backdrop-filter`, apoyada solo en color/opacidad de las
superficies, ya que esa síntesis es menos dependiente del compositor del navegador).

## Rediseño "Liquid Glass" — 4ª ronda: priorizar que se note por sobre la sutileza (nov-2026)

El usuario probó la ronda anterior (receta del skill `stormaref/LiquidGlassSkill`) y reportó:
"el fondo se ve sutilmente de varios colores, pero es el fondo — no hay efecto de glass ni nada
parecido en los paneles". Esto confirma que `body::before` (el mesh de color) SÍ renderiza — lo
ve — pero `.card`/`nav`/`.proj-tab.activa` no se distinguen de ese fondo en absoluto: ni color,
ni borde, ni sombra. También preguntó si no había instalado el skill como plugin formal de
Claude Code (`/plugin install`) — se le aclaró que un skill de Claude Code son instrucciones
para el asistente, no algo que se despliegue al navegador del usuario: lo que importa es el CSS
escrito en `base.html`, que ya se tomó literalmente del skill en la ronda anterior.

Con 3 rondas de ajustes "sutiles" sin ningún resultado perceptible, se cambió de estrategia: en
vez de seguir afinando valores de opacidad baja (vidrio "elegante" pero posiblemente invisible
si `backdrop-filter` no está renderizando en el entorno del usuario, por el motivo que sea), se
subió la opacidad de los paneles MUCHO más arriba — de 0.42/0.6 a 0.82/0.92 en claro (0.46/0.64 a
0.82/0.92 en oscuro) — y se marcó más el borde (`--glass-border` de 0.12 a 0.22 alfa) y la
sombra (`--shadow` más extendida y oscura). La lógica: un panel casi opaco con sombra marcada se
distingue del fondo SIEMPRE, tenga o no blur activo — si el navegador sí soporta
`backdrop-filter`, igual conserva algo de transparencia/vidrio; si no lo soporta (la hipótesis
más probable dado que 3 rondas con blur correctamente declarado no se notaron en absoluto, ni en
Chrome ni en Firefox), al menos el panel se ve como una tarjeta clara flotando sobre el fondo de
color, en vez de invisible.

No se tocó la estructura del mesh de fondo (`body::before`, ya confirmado visible) ni el rim de
3 capas (ya aplicado) — solo los niveles de opacidad base de `--glass`/`--glass-strong` y el
contraste del borde/sombra.

### Validación

Mismo criterio: balance de llaves (102/102), toda la suite de tests — todo pasa. Sigue sin poder
verificarse el resultado visual desde este entorno. **Pendiente real para la próxima sesión**: si
esta ronda tampoco se nota, el diagnóstico de DevTools (Computed → `backdrop-filter` sobre un
`.card`) ya no es opcional — sin ese dato no hay forma de saber si el problema es de diseño (CSS
mal aplicado) o de soporte/hardware del navegador del usuario, y seguir ajustando valores a
ciegas no es productivo.

## Rediseño "Liquid Glass" — 5ª ronda: el contraste era de TONO, no de color (nov-2026)

El usuario probó la 4ª ronda (opacidad alta) y dio el dato que finalmente explica todo: **la
franja de pestañas (`.proj-nav`/`.proj-tab`) SÍ se ve con relieve de vidrio** — el resto de la
app (nav superior, botones, listado de proyectos del dashboard) sigue sin notarse nada, y además
el fondo degradado de colores "se ve raro". Pidió generalizar el estilo de esa franja (que
funcionó) a toda la app, en vez de seguir con el mesh de colores (que no funcionó y no gustó).

**Por qué la franja de pestañas SÍ se notaba y el resto no**: `.proj-tab.activa` no flota sobre
el fondo de la página — flota sobre `.proj-nav`, su propio contenedor, que tiene un fondo gris
translúcido (`rgba(130,130,140,0.1)`). La pastilla activa (`var(--glass-strong)`, casi blanca) se
ve CLARAMENTE distinta de ese riel gris inmediato — es una diferencia de **luminosidad** (gris vs.
casi blanco) codificada directo en el CSS, que no depende de que `backdrop-filter` esté
renderizando ni de qué color tenga el fondo de la página. `.card`, en cambio, flotaba
directamente sobre `--bg` (`#f5f5f7`, casi blanco) — un panel casi blanco (`--glass` a 0.82) sobre
un fondo casi blanco es básicamente invisible, con o sin blur, con o sin mesh de colores detrás:
mismo problema que main.py/CLAUDE.md venían explicando mal en las 4 rondas anteriores (se asumía
que faltaba textura/color de fondo para que el blur tuviera algo que extraer, pero el verdadero
problema era que no había diferencia de TONO entre panel y fondo).

### Corrección (`templates/base.html`)

1. **Se eliminó el mesh de colores** (`body::before` con los 4 radiales azul/violeta/verde/ámbar)
   — no aportaba el contraste que faltaba y el usuario lo encontraba visualmente raro. `body`
   volvió a un `background: var(--bg)` plano.
2. **`--bg` pasó de casi-blanco/casi-negro a gris real**: `#f5f5f7` → `#e7e8ec` en modo claro,
   `#0d1117` → `#07080b` en modo oscuro (más oscuro aún, para la misma lógica: que el panel de
   vidrio, ya opaco en 82-92%, se note claramente más claro/distinto que la página). Es
   exactamente la misma relación de tono que ya tenía `.proj-nav` (riel gris) vs `.proj-tab.activa`
   (pastilla clara) — ahora aplicada como el fondo de TODA la app, no solo de esa franja.
3. **Botones** (`.btn-outline`/`.btn-ghost`): antes `.btn-outline` era `background: var(--glass)`
   sin más (muy transparente, perdido contra cualquier fondo) y `.btn-ghost` usaba un gris plano
   sin blur ni rim. Ambos pasaron a `background: var(--glass-strong)` + `backdrop-filter:
   blur(14px) saturate(160%)` + el mismo rim de 2 capas (`--glass-rim-top`/`--glass-rim-bottom`)
   que ya tenían `.card`/`.proj-tab.activa` — mismo tratamiento, mismo resultado esperado.
4. **Botones de color** (`.btn-primary`/`.btn-danger`/`.btn-success`): mantienen su color (el
   azul/rojo/verde no cambia — es información, no decoración), pero el inset único se cambió por
   un rim de 2 capas (brillo arriba, sombra tenue abajo) — receta "colored glass" del skill: el
   tinte cambia, el filo de vidrio no.

El `.proj-nav`/`.proj-tab` y los dropdowns (`.costo-api-panel`/`.apps-menu-panel`) no se tocaron
en esta ronda — ya funcionaban.

### Validación

Balance de llaves (100/100 — bajó de 102 al eliminar el bloque `body::before` y su variante
oscura). Toda la suite de tests (Modificaciones completa + `test_coherencia_escaneado.py`,
`test_presupuesto_modificacion.py`, `test_respuestas_coherencia.py`, `test_rondas.py`,
`test_sync_v135.py`/`test_sync_v135_render.py`) — todo sigue pasando. Pendiente que el usuario
confirme si ahora SÍ se nota en `.card`/`nav`/botones el mismo relieve que ya veía en las
pestañas.

## Rediseño "Liquid Glass" — 6ª ronda: bug real + contraste mucho más agresivo (nov-2026)

El usuario probó la 5ª ronda y reportó: el botón "Inicio" (`.btn-ghost`) mostraba ALGO sutilmente,
el resto de los botones nada, el menú desplegable de Estado "se ve tal como antes, no hay efecto
alguno ahí", y en general "es a TODA la app y no tan sutil" lo que pedía.

**Se encontró un bug real** al investigar por qué el menú desplegable no cambiaba en absoluto:
`#menu-estado` (el dropdown de Estado, en `modificacion.html`, `modificacion_resumen.html`,
`modificacion_respuestas.html`, `proyecto.html`, `respuestas.html`) tenía
`background: var(--surface)` escrito INLINE en el HTML, no en `base.html` — ninguna de las 5
rondas anteriores lo tocó porque todas editaron solo la hoja de estilos compartida. Literalmente
no había cambiado nada ahí desde antes del rediseño. Se reemplazó en los 5 templates por el mismo
tratamiento de vidrio que ya tenían `.costo-api-panel`/`.apps-menu-panel` en `base.html`
(`var(--glass-strong)` + `backdrop-filter: blur(24px) saturate(140%)` + rim de 3 capas).

**Para el resto** (`.card`, botones, nav): se hizo la cuenta de por qué no se notaba pese a que
el CSS SÍ se aplicaba correctamente (confirmado: "Inicio" mostraba "algo"). Con `--bg: #e7e8ec`
(~91% de luminosidad) y un panel casi blanco al 92% de opacidad, la diferencia de luminosidad
resultante es de apenas ~8% — la franja de pestañas se notaba más porque ahí hay DOS saltos
encadenados (página → riel gris de `.proj-nav` → pastilla blanca), que entre los dos acumulan más
contraste que un panel único flotando directo sobre la página.

Se subió el contraste de forma deliberadamente agresiva, ya no "elegante y sutil":
- `--bg`: `#e7e8ec` → `#d6d8de` en claro (gris notorio); `#07080b` → `#000000` en oscuro (negro
  puro).
- `--glass`/`--glass-strong`: `0.82/0.92` → `0.88/0.97` en claro (casi opaco). En oscuro, además
  de subir opacidad (`0.82/0.92` → `0.88/0.95`), se aclaró el color base del panel de
  `rgb(22,27,34)` (casi idéntico al nuevo `--bg` negro) a `rgb(35,41,51)`/`rgb(42,49,61)` — un gris
  azulado claramente más claro que el negro puro de fondo.
- `--glass-border`: `0.22/0.16` → `0.35/0.22` — de invisible a un filo claramente visible.
- `--border` general: `0.08` (ambos modos) → `0.12/0.14`.
- Ancho de borde de `.card`/`.btn-outline`/`.btn-ghost`/dropdowns: `1px` → `1.5px` (más nítido).
- `--glass-rim-top`/`--glass-rim-hairline`: subidos (`0.65/0.35` → `0.95/0.5` en claro) para que
  el "brillo" superior del panel sea evidente, no una insinuación.

### Validación

Test nuevo en el scratchpad (`test_menu_estado_glass.py`): confirma que las 3 páginas de
Modificaciones con el dropdown de Estado (Revisión por ítem, Resumen, Respuestas) ya usan
`var(--glass-strong)` + `backdrop-filter` y ya NO usan `background:var(--surface)`. Balance de
llaves de `base.html` (100/100). Toda la suite de tests (Modificaciones completa +
`test_coherencia_escaneado.py`, `test_presupuesto_modificacion.py`,
`test_respuestas_coherencia.py`, `test_rondas.py`, `test_sync_v135.py`/`test_sync_v135_render.py`)
— todo pasa. Pendiente que el usuario confirme si esta vez el salto de contraste es suficiente
(ya no debería depender para nada de que `backdrop-filter` esté o no renderizando, dado que los
paneles ahora son casi opacos).

## Rediseño "Liquid Glass" — 7ª ronda: abandonar el blur, usar degradé estático (nov-2026)

El usuario adjuntó una captura de pantalla de la app (pestaña "Resumen" del proyecto). Se ve: la
pastilla de la pestaña activa SÍ tiene forma distinta (blanca redondeada sobre riel gris), pero
ni ahí ni en los botones ("Autocompletar con IA", "Imprimir informe") ni en el banner superior
hay ninguna textura de vidrio — todo plano, sin brillo. Confirmó: "exactamente igual que antes,
no hay contraste, no hay efecto de glass".

Con 6 rondas de `backdrop-filter` (blur) correctamente declarado y CERO textura visible en dos
navegadores distintos (Chrome y Firefox, confirmado en rondas previas), la conclusión práctica es
que `backdrop-filter` no está renderizando nada en el entorno del usuario (motivo exacto
desconocido — GPU/aceleración de hardware, versión del navegador, o configuración del sistema;
no se pudo diagnosticar más porque el usuario no llegó a hacer el chequeo de DevTools pedido en
rondas anteriores). En vez de seguir insistiendo con blur, se cambió de mecanismo por completo.

### El cambio: degradé diagonal estático en vez de blur

Se agregaron dos variables nuevas, `--glass-sheen` y `--glass-sheen-strong`, que reemplazan a
`var(--glass)`/`var(--glass-strong)` como `background` en TODOS los paneles de vidrio
(`.card`, `nav`, `.btn-outline`, `.btn-ghost`, `.proj-tab.activa`, `.costo-api-panel`,
`.apps-menu-panel`, los 5 `#menu-estado`): un `linear-gradient(135deg, ...)` más claro arriba-
izquierda y más gris abajo-derecha (claro: blanco casi puro → `rgba(214,217,224,0.94)`; oscuro:
`rgba(52,60,74,0.94)` → `rgba(20,24,31,0.92)`). Es la técnica clásica de "botón brillante/vidrio
pulido" de antes de que existiera `backdrop-filter` (años de Web 2.0/iOS temprano) — un degradé
estático no depende de que el navegador soporte ni renderice ningún filtro: se ve igual en
cualquier navegador, con o sin aceleración de hardware. `backdrop-filter: blur(...)` se DEJÓ en
el CSS (no hace daño, y si en algún navegador sí funciona, suma textura extra), pero ya no es la
fuente principal del efecto — el degradé lo es.

### Bug adicional encontrado: banner de documentos obligatorios

Al revisar la captura con cuidado, el banner "1 documento obligatorio marcado como 'no aplica'
en este proyecto" (`proyecto.html`, el `<details>` sobre el panel de ítems) tenía
`background:#f5f5f7` escrito a mano, un color fijo completamente ajeno al sistema de diseño de
`base.html` — ni siquiera usaba una variable CSS. Nunca cambió en las 6 rondas anteriores porque
ninguna tocó ese archivo en ese punto. Se corrigió a `background:var(--glass-sheen)` con el mismo
borde/rim que el resto de los paneles.

**Aprendizaje para sesiones futuras**: cada vez que "no se nota el cambio" en un elemento
puntual, antes de seguir ajustando `base.html` conviene `grep` ese elemento específico por
colores hardcodeados (`#f5f5f7`, `var(--surface)`, `white` sueltos) — van dos bugs reales de este
tipo encontrados así en las últimas dos rondas (`#menu-estado` en la 6ª, este banner en la 7ª),
ambos invisibles si solo se revisa `base.html`.

### Validación

Test ampliado en el scratchpad (`test_menu_estado_glass.py`): confirma que los 3 `#menu-estado`
de Modificaciones usan `var(--glass-sheen-strong)` (no `var(--surface)` ni `var(--glass-strong)`
plano) y conservan `backdrop-filter` como extra; y que `templates/proyecto.html` ya no contiene
`background:#f5f5f7` y sí `background:var(--glass-sheen)` en el banner corregido. Balance de
llaves de `base.html` (100/100). Toda la suite de tests — todo pasa. Pendiente que el usuario
confirme: esta vez el efecto NO depende de ninguna propiedad de filtro, así que si tampoco se ve
el degradé diagonal, el problema ya no sería de CSS sino de que el deploy no está llegando o de
caché — ahí sí convendría pedir una captura de "ver código fuente" (Ctrl/Cmd+U) del `<style>` de
`base.html` para confirmar qué versión del CSS está realmente sirviendo el navegador.

## Rediseño "Liquid Glass" — 8ª ronda: el degradé se veía sucio, se revierte (nov-2026)

El usuario adjuntó otra captura: el degradé diagonal de la 7ª ronda se ve como una mancha gris
cruzando cada pieza, sin ningún efecto de volumen ni de vidrio — su valoración textual:
"horrible... estaba mejor antes que ahora porque incluso ensucia lo que ya estaba aceptable". Es
decir: el tratamiento PLANO de la 6ª ronda (sin degradé) sí era aceptable; el degradé de la 7ª
ronda fue un paso atrás.

Se revirtió el degradé sin deshacer el resto: `--glass-sheen`/`--glass-sheen-strong` (las
variables que usan las 9 reglas de `base.html` y los 5 `#menu-estado` inline) pasaron de ser un
`linear-gradient(...)` a ser simples alias de los colores planos —
`--glass-sheen: var(--glass);` / `--glass-sheen-strong: var(--glass-strong);` — así no hizo falta
volver a tocar ninguna de las 14 reglas/templates que ya las referenciaban, solo redefinir qué
significan esas dos variables en la raíz. El resultado visual es exactamente el de la 6ª ronda
(colores planos, opacidad alta, borde/rim marcados) pero conservando los dos bugs reales que SÍ
se corrigieron en el camino (el `#menu-estado` ya no usa `var(--surface)` fijo, y el banner de
"documentos obligatorios no aplica" ya no usa `background:#f5f5f7` hardcodeado).

**Aprendizaje**: un degradé diagonal visible lee como "sucio"/"manchado" en superficies chicas o
muy texturizadas (botones, pastillas de pestaña), no como vidrio — la textura de vidrio real se
construye con blur+transparencia (que no renderiza en el entorno del usuario) o con bordes/rim
muy sutiles sobre color CASI plano, no con un gradiente de color evidente. Si se vuelve a
intentar un efecto de "brillo" sin depender de blur, probablemente conviene algo mucho más sutil
(un gradiente de 2-3% de diferencia, casi imperceptible como gradiente en sí, solo como
suavizado) en vez de los saltos de ~10-15% usados en la 7ª ronda.

### Validación

Balance de llaves de `base.html` (100/100). Toda la suite de tests (incluyendo
`test_menu_estado_glass.py`, que sigue pasando porque solo verifica el NOMBRE de la variable CSS
usada en el HTML, no a qué resuelve) — todo pasa. Pendiente que el usuario confirme que el
resultado visual volvió al punto "aceptable" de la 6ª ronda.

## Rediseño "Liquid Glass" — 9ª ronda: por qué la pestaña funcionaba y el botón no (nov-2026)

El usuario preguntó directamente: "¿no puedes repetir exactamente lo mismo que resultó en el
contenedor del menú en los botones?" — refiriéndose a `.proj-nav`/`.proj-tab.activa` (la franja
de pestañas, que confirmó que SÍ se veía bien desde la 5ª ronda) vs. los botones secundarios
(`.btn-outline`, `.btn-ghost`), que seguían sin notarse nada en la captura de la 7ª ronda.

**Por qué no bastaba con copiar el color**: `.btn-outline`/`.btn-ghost` YA estaban usando
`var(--glass-sheen-strong)` (alias de `--glass-strong`, el mismo tono casi blanco de
`.proj-tab.activa`) desde la 6ª ronda — el color en sí ya era idéntico al de la pastilla que
funcionaba. El problema no era el color del botón, era su ENTORNO: `.proj-tab.activa` vive sobre
`.proj-nav`, cuyo fondo es gris translúcido — el botón, en cambio, vive casi siempre DENTRO de un
`.card`, que es también casi blanco. Un elemento casi blanco sobre una tarjeta casi blanca no
contrasta, sin importar cuán "correcto" sea el valor copiado — el contraste de la pestaña viene
de la RELACIÓN entre dos tonos distintos, no del valor absoluto de uno de ellos.

**La corrección**: en vez de copiar el tono de la PASTILLA (el elemento claro), `.btn-outline`/
`.btn-ghost` pasaron a usar el tono del RIEL (`rgba(130,130,140,...)`, el mismo que
`background: rgba(130,130,140,0.1)` de `.proj-nav`) — la misma pareja cromática gris-translúcido/
superficie-clara que ya probó funcionar, aplicada en la dirección correcta para el contexto real
donde vive cada botón (sobre blanco, no sobre gris). Se agregó además `var(--shadow-sm)` al
`box-shadow` de ambos (antes solo tenían los dos insets de "rim", sin ninguna sombra hacia afuera
que los separe visualmente de la tarjeta que los contiene) y se subió un poco la opacidad de
`.btn-outline` en reposo (`rgba(0,113,227,0.1)`, antes solo aparecía ese tono en `:hover`).

### Validación

Balance de llaves de `base.html` (100/100). Toda la suite de tests — todo pasa (ningún test
verifica colores específicos de `.btn-outline`/`.btn-ghost`, así que el cambio no rompió
aserciones existentes). Pendiente confirmación visual del usuario.

## Rediseño "Liquid Glass" — 10ª ronda: franja de brillo vertical, sin cambiar colores (nov-2026)

El usuario rechazó la 9ª ronda (botones recoloreados a gris): "ahora se ve peor... no se trata de
cambiar los colores, se trata de replicar el efecto con los colores que tiene. Si es un tema de
contraste, de una franja o un efecto de brillo, eso es". Pidió investigar si había un skill o
herramienta que ayudara — se buscó con `SuggestSkills` (sin resultados nuevos; el skill externo
ya usado en rondas anteriores, `stormaref/LiquidGlassSkill`, ya se había incorporado todo lo
aplicable a CSS puro).

**El cambio de enfoque**: en vez de un degradé diagonal que cubre TODA la pieza (rechazado en la
7ª ronda, "se veía sucio") o un recoloreo completo (rechazado en la 9ª), se implementó el patrón
real detrás de los botones brillantes clásicos (iOS/Aqua de mediados-de-2000s, Web 2.0 — mucho
antes de que existiera `backdrop-filter`): una franja de brillo VERTICAL, confinada a la mitad
SUPERIOR del elemento, que se apaga a transparente hacia la mitad — no un color nuevo, una capa
de luz encima del color que ya tenía cada pieza.

Técnicamente: `--btn-sheen` (botones) y `--glass-sheen`/`--glass-sheen-strong` (card/nav/
pestañas/dropdowns) dejaron de ser alias de colores planos y pasaron a ser un valor de
`background` de DOS capas: `linear-gradient(to bottom, blanco-translúcido → transparente a la
mitad), <color original>` — en CSS, `background: capa1, capa2;` pinta `capa1` ENCIMA de `capa2`,
así que el color de cada botón/card/pestaña queda exactamente igual, con la franja de brillo
superpuesta. Se revirtieron además los colores de `.btn-outline`/`.btn-ghost` al azul/gris neutro
original de antes de la 9ª ronda (se habían recoloreado a un gris más saturado, que el usuario
tampoco pidió mantener).

Se aplicó la misma franja también a los botones de color (`.btn-primary`/`.btn-danger`/
`.btn-success`), que antes solo tenían un inset sutil — ahora llevan la misma banda de brillo
sobre su azul/rojo/verde de siempre, el patrón de "botón de vidrio" coloreado clásico.

### Validación

Balance de llaves de `base.html` (100/100). Toda la suite de tests (`test_menu_estado_glass.py`
incluido — sigue pasando porque verifica el nombre de la variable CSS usada, no su valor interno)
— todo pasa. Pendiente confirmación visual del usuario: esta vez ningún color base cambió en
ningún elemento, solo se agregó la franja de brillo encima.

## Rediseño visual — 11ª ronda: limpieza general, pedido aparte del "vidrio" (nov-2026)

El usuario aclaró que, junto con el tema del efecto Liquid Glass (10 rondas documentadas arriba,
aún sin confirmación visual porque está revisando desde el celular), había pedido algo más
amplio desde el principio que no se había atendido directamente: "aspecto más limpio, más
minimalista como las apps originales de Apple" — no solo la textura de vidrio, sino prolijidad
general (espaciado, tipografía, orden).

Como el usuario no puede revisar visualmente en este momento (está en el celular, sin acceso al
Mac/iMac), se optó por avanzar con una pasada de limpieza razonada en vez de esperar — cambios
conservadores y bien fundamentados en los principios reales del minimalismo de Apple (espacio en
blanco generoso, jerarquía tipográfica clara, consistencia), sin tocar nada de lo que está
pendiente de confirmación de las rondas de vidrio (`--glass-border`, `--shadow`, los `--*-sheen`)
para no mezclar ambos hilos ni arriesgar otro ciclo de "se ve peor".

### Cambios en `templates/base.html`

- **Más aire**: `.container` (margen vertical 2rem → 2.5rem), `.card` (padding 1.2rem 1.4rem →
  1.5rem 1.7rem, margen entre cards 0.9rem → 1.1rem), filas de tabla (`td`/`th` padding subido),
  `.alert` (padding y margen subidos), `.badge` (padding subido levemente para una pastilla más
  cómoda).
- **Jerarquía tipográfica global** (`h1`/`h2`/`h3`/`p` en `base.html`): varios templates traían
  encabezados SIN ningún estilo propio (ni clase ni inline), heredando el tamaño/peso por defecto
  del navegador — grueso, con márgenes inconsistentes, nada parecido al resto de la app. Se
  agregó una jerarquía base (`h1`: 1.5rem/700/-0.02em; `h2`: 1.05rem/600/-0.01em; `h3`:
  0.92rem/600) que cualquier encabezado sin estilo propio hereda automáticamente — un `<h1>`/
  `<h2>` que YA tenía un `style` inline en algún template sigue ganando (mayor especificidad),
  así que esto no pisa nada de lo que ya estaba bien, solo nivela lo que no tenía nada.

### Qué NO se tocó (a propósito)

`--glass-border`, `--shadow`/`--shadow-sm`, `--glass-sheen`/`--glass-sheen-strong`/`--btn-sheen`
— todo lo relacionado al efecto de vidrio de las 10 rondas anteriores queda intacto, pendiente de
que el usuario lo revise desde el computador. Mezclar ese ajuste con esta limpieza habría hecho
más difícil aislar qué cambio produjo qué efecto si algo sigue sin convencer.

### Validación

Balance de llaves de `base.html` (104/104 — subió de 100 por las 3 reglas nuevas de tipografía +
la de `p`). Toda la suite de tests — todo pasa (ningún test depende de padding/margen/tamaño de
fuente exactos). **Pendiente**: el usuario no ha podido confirmar visualmente ni esta ronda ni la
10ª (vidrio) — próxima sesión, cuando esté en el computador, revisar AMBAS rondas juntas.

## Rediseño "Liquid Glass" — 12ª ronda: regresión puntual en "Inicio" (nov-2026)

Ya desde el computador, el usuario revisó las rondas 10 (franja de brillo) y 11 (limpieza
general) juntas: "no veo cambios, ni en el efecto de vidrio ni en el ordenamiento y estilo iOS...
Sólo veo el fondo más oscuro, el botón de 'Inicio' ahora tiene menos efecto de cristal que
antes." Pidió que se le dijera específicamente qué cambió y dónde fijarse.

**Se encontró la causa exacta de la regresión en "Inicio"** (`.btn-ghost`, usado también en
"Imprimir" y otros botones secundarios): tras las rondas 6-10, su `background` había quedado en
`var(--btn-sheen), var(--glass-strong)` — `--glass-strong` es casi blanco (97% de opacidad) en
modo claro. Sobre una `.card` (que también es casi blanca), un fondo casi blanco es
prácticamente invisible — literalmente MENOS contraste que el `background: rgba(0,0,0,0.05)`
simple y plano que el botón tenía ANTES de que empezara todo este rediseño (hace 12 rondas). El
usuario tenía razón al decir que se veía peor: no era percepción, era un regresión real
verificable en el código.

### Corrección

`.btn-outline`/`.btn-ghost` dejaron de usar `var(--glass-strong)` (casi blanco) como base y pasan
a un tinte translúcido de verdad — `rgba(0,113,227,0.14)` (azul pálido) para outline,
`rgba(130,130,140,0.2)` (gris) para ghost — que se nota como color por sí solo, sin depender de
que `--btn-sheen`/blur/nada esté haciendo algo. Mismo criterio que ya se usó para corregir otros
elementos de este rediseño: cuando hay dudas sobre si un efecto translúcido se está renderizando,
la base debe ser visible IGUAL aunque el efecto extra no funcione.

### Lo que sigue sin confirmarse

El resto de la app (cards, nav, pestañas) sigue sin mostrar ningún cambio perceptible para el
usuario más allá del fondo de página más oscuro (`--bg`). Se decidió: si tras esta corrección
puntual el usuario reporta que SIGUE sin ver nada distinto en el resto, el paso siguiente es
pedir una captura de pantalla actualizada ANTES de seguir ajustando valores de CSS — 12 rondas
de iteración sin un diagnóstico visual preciso (más allá de las 2 capturas ya enviadas, que sí
permitieron encontrar 2 bugs reales) no es un proceso sostenible; hace falta ver el estado actual
real para seguir con criterio en vez de conjeturas.

### Validación

Balance de llaves de `base.html` (104/104). Toda la suite de tests — todo pasa. Pendiente
confirmación visual del usuario sobre "Inicio" específicamente, y sobre si el resto de la app
ahora muestra algo distinto.

## Rediseño "Liquid Glass" — 13ª ronda: brillo especular dinámico que sigue al puntero (nov-2026)

**Reporte del usuario** (sesión nueva, tras la 12ª ronda): "La verdad todo mal, el botón Inicio no
regresó a su mejor estado y efecto, lo demás sigue igual o peor, con un degradado gris que no da
ningún efecto más que el propio degradado... aún no haces el arreglo del estilo iOS en toda la
aplicación, dijiste que aplicaste algo, pero no se ve nada nuevo." Adjuntó el enlace de la
documentación oficial de Apple sobre Liquid Glass.

**Diagnóstico de fondo** (el que faltaba en las 12 rondas anteriores): el material Liquid Glass
real de Apple no es una textura — es **dinámico**: reflejos especulares que se mueven con el
movimiento del dispositivo/dedo, refracción que distorsiona lo que hay detrás del vidrio al
moverse. Ningún degradado o sombra CSS ESTÁTICO puede replicar esto — por diseño, siempre se va
a leer como "solo un degradado", sin importar cuántas rondas de ajuste de opacidad/color se
hagan, porque la propiedad que falta no es de color sino de comportamiento (reacciona al input).
Intento de leer la documentación de Apple directamente (`developer.apple.com/.../liquid-glass`)
vía fetch falló — la página es renderizada por JS, el fetch solo trajo el `<title>`.

**Cambio implementado**: brillo especular que sigue al cursor/puntero, en vez de un degradado
fijo.
- CSS: cada elemento "vidrio" (`.card`, `.btn-primary/danger/success/outline/ghost`,
  `.proj-tab.activa`) define `--mx`/`--my` (posición del brillo, 50%/30% por defecto) y en
  `:hover` agrega una CAPA EXTRA de `background` — `radial-gradient(<radio>px circle at
  var(--mx) var(--my), rgba(255,255,255,<alfa>), transparent 60%)` — sentada ENCIMA de
  `--glass-sheen`/`--btn-sheen` sin tocar ninguna capa de color existente (mismo patrón "no
  cambiar colores" de rondas anteriores, solo que ahora la capa de brillo se MUEVE).
- JS (al final de `base.html`, junto a los demás scripts globales): un listener de `pointermove`
  en `document` (delegado, sin recorrer todos los elementos), usando
  `requestAnimationFrame` para no disparar más de una vez por frame. En cada frame, usa
  `document.elementFromPoint(x,y)` + `.closest('.card, .btn, .proj-tab.activa')` para encontrar
  el elemento "vidrio" bajo el cursor (si hay uno) y le actualiza `--mx`/`--my` como porcentaje
  relativo a su propio `getBoundingClientRect()`. El CSS `:hover` decide si el brillo se pinta o
  no — el JS solo mueve la posición, nunca la visibilidad.
- Por qué este enfoque y no un pseudo-elemento `::after` con `overflow:hidden`: los fondos CSS
  (`background-image`) ya se recortan automáticamente al `border-radius` del elemento sin
  necesidad de `overflow:hidden` — evita el riesgo de clip de contenido hijo (dropdowns
  absolutos, etc.) que un wrapper nuevo hubiera introducido.

### Validación

Suite completa (`test_menu_estado_glass.py`) — todo pasa. Balance de llaves de `base.html`
(140/140). Render de `/` vía TestClient confirma que `--mx` y `pointermove` están presentes en
el HTML servido. Pendiente de confirmación visual real del usuario — si el brillo que sigue al
puntero tampoco se nota, el diagnóstico siguiente ya no es de receta CSS sino de si
`backdrop-filter` está realmente rindiendo en su navegador (pedir DevTools → Elements → Computed
en un `.card`, confirmar si `backdrop-filter` aparece tachado/no soportado).

También sigue pendiente, por separado: el usuario reporta que la pasada de "limpieza estilo iOS"
general (tipografía `h1`-`h3`, espaciado de `.container`/`.card` de la 11ª-12ª ronda) tampoco se
nota — no se tocó en esta ronda; si la especular tampoco se confirma, conviene abordar ambos
juntos con una captura fresca en mano en vez de seguir ajustando a ciegas.

## Rediseño "Liquid Glass" — hallazgo clave: código fuente real de Apple (nov-2026)

El usuario compartió una carpeta de Google Drive
(`drive.google.com/drive/u/2/folders/1RAwlKtNmbFyKlBfewrCqLNO58lRFzcEG`) con lo que describió
como "instrucciones que da Apple para asumir su liquid glass". Al revisarla: **no son
instrucciones de texto, es el proyecto de ejemplo oficial de Apple "Landmarks: Building an app
with Liquid Glass"** (el que acompaña su doc
`developer.apple.com/documentation/swiftui/landmarks-building-an-app-with-liquid-glass`) —
código fuente SwiftUI completo (Xcode project, corre en iOS/iPadOS/macOS), no HTML/CSS.

**Esto confirma, con evidencia directa en vez de solo inferencia, el diagnóstico de la 13ª
ronda**: Liquid Glass real NO es una receta de capas (blur + gradiente + sombras) que la app
dibuja — es un **material del sistema** que el propio SwiftUI/OS renderiza:
- `.glassEffect(.regular, in: .rect(cornerRadius: ...))` — un modifier de una línea; nada de
  blur/tinte/brillo manual, todo lo calcula el compositor del sistema (incluye el reflejo
  dinámico y la refracción que motivó la ronda 13).
- `.buttonStyle(.glass)` — mismo patrón en botones: un nombre de estilo, no CSS.
- `GlassEffectContainer(spacing:)` + `.glassEffectID(_, in: namespace)` — agrupa piezas de
  vidrio relacionadas (ej. `BadgesView.swift`: las medallas + el botón de mostrar/ocultar) para
  que se fusionen/animen juntas en vez de competir como paneles separados.
- `.backgroundExtensionEffect()` (`LandmarkFeaturedItemView.swift`) — extiende/refleja la imagen
  de fondo real hacia los bordes/safe-area detrás del texto superpuesto; es la versión real de
  "el color viene de atrás", pero operando sobre contenido real, no un gradiente aproximado.

**Conclusión práctica**: no existe una receta CSS que replique el material real — ninguna rama
del código de Apple tampoco lo intenta a mano, porque en su plataforma ESO LO HACE EL SISTEMA.
Lo que ya se implementó en la 13ª ronda (blur+saturate vía `backdrop-filter`, rim de 3 capas,
brillo especular que sigue al puntero) es el techo razonable para un navegador — no hay "la
receta que faltaba" escondida en algún lado. Lo que sí es transferible y NO requiere material
dinámico: valores concretos de `Constants.swift` — radio de esquina base 15pt (`cornerRadius`),
8pt en grids, 24pt en medallas, padding estándar 14pt — como referencia de que Apple usa un
sistema de esquinas/espaciado consistente y generoso (coherente con `--r-lg`/`--r`/`--r-sm` de
`base.html`, sin necesidad de cambiarlos para igualar esto exactamente).

**Pendiente**: comunicar esto al usuario y decidir con él el siguiente paso — aceptar la 13ª
ronda como el resultado final realista (y pasar a confirmar visualmente + resolver la queja de
"estilo iOS" general pendiente), en vez de seguir buscando una "receta CSS" que no existe.

## Rediseño "Liquid Glass" — CERRADO (confirmado por el usuario) + pasada de uniformidad (nov-2026)

**Confirmación del usuario** sobre la 13ª ronda (brillo especular que sigue al puntero): "El
resplandor del arreglo anterior se ve muy bien, no es efecto Liquid Glass, pero aporta." — cierra
esa rama del rediseño. Pide continuar con "estilo iOS, tipografía, espacios, minimalismo,
uniformidad, pureza".

**Diagnóstico de por qué las rondas 11-12 (tipografía `h1`/`h2`/`h3` + espaciado agregados a
`base.html`) no se habían notado**: un `grep` de `<h1`/`<h2` con `style=` en `templates/` mostró
que casi TODA la app traía `font-size`/`color` hardcodeado inline en sus encabezados — ej.
`<h1 style="font-size:1.4rem; color:#1a365d;">` en `dashboard.html`, `nuevo_proyecto.html`,
`modificaciones_dashboard.html`, etc. Un estilo inline tiene más especificidad que la regla
`h1 { ... }` de `base.html` — las reglas nuevas de las rondas 11-12 estaban siendo completamente
anuladas en casi cada página. Mismo patrón de bug que los dos hallazgos anteriores de esta saga
(`#menu-estado` con `var(--surface)` hardcoded, banner con `#f5f5f7`) — no era percepción del
usuario, era que el cambio real nunca llegaba a renderizarse.

**Corrección — tipografía**: script que recorre `templates/*.html` y, para cada `<h1>`/`<h2>`
con estilo inline, elimina `font-size`/`color` (deja que `base.html` mande el tamaño/color/peso)
y conserva solo lo estructural (`margin`, `border:none`, `padding:0`, `text-align:center`,
`word-break`). 35 reemplazos en 19 templates. Caso especial: `respuestas.html` tenía
`<h2 class="grupo-h2" style="font-size:1rem; color:#2b6cb0; ...">` — el `color` ahí es semántico
(encabezado de acordeón clickeable), se reemplazó por `var(--blue)` en vez de eliminarlo; el
`margin:0` ya lo traía la clase `.grupo-h2` del propio archivo, no hacía falta repetirlo inline.

**Corrección — uniformidad de color (hallazgo adicional, mismo barrido)**: al revisar los
templates aparecieron ~85 colores hex sueltos fuera del sistema de tokens — `#2b6cb0` (azul),
`#276749`/`#2f855a` (verde), `#c0392b`/`#c41230`/`#9b2c2c`/`#742a2a` (rojo),
`#c05621`/`#92400e`/`#744210`/`#a35b00` (naranja), `#4a5568`/`#718096`/`#2d3748`/`#666`/`#555`
(gris de texto secundario), repetidos decenas de veces como colores de texto en botones, links,
badges de severidad y alertas — ninguno se adapta a modo oscuro (quedan literalmente el mismo
hex sin importar el tema). Reemplazados por `var(--blue)`/`var(--green-dk)`/`var(--red)`/
`var(--orange)`/`var(--text-2)`/`var(--text-3)` ya existentes en `base.html`, vía el mismo tipo
de script de reemplazo literal. También se corrigió un textarea en `proyecto.html`
(observaciones tipo "nota") que tenía `background:#ffffff; color:#1a365d;` hardcodeado — un
input blanco fijo con texto azul oscuro fijo, invisible/raro en modo oscuro — ahora hereda el
estilo global de `textarea` de `base.html`.

**Revertido a tiempo (verificación antes de commitear)**: el script de reemplazo de colores
tocó inicialmente también `ficha.html`, `modificacion_ficha.html` e
`informe_calculo_completo.html` — but esos tres NO usan `{% extends "base.html" %}` (son
documentos imprimibles standalone, con su propio `<style>` fijo pensado para papel, no para la
app ni para modo oscuro). `var(--blue)` etc. ahí no resuelve a nada — se habría roto el color de
los textos de severidad/estado en la Ficha impresa. Se revirtieron esos 3 archivos a sus hex
literales originales antes de pushear.

**Fuera de alcance, pendiente**: los fondos pastel de los badges de estado (`#fffaf0` espera,
`#f0fff4` resuelta, `#fff0f0` no resuelta, `#f3eeff` reobservada, `#ebf8ff`/`#fffbeb`/`#f7fafc`
en alertas y chips varios) siguen hardcodeados — en modo oscuro quedan como manchas pastel claras
sobre fondo oscuro. Arreglarlo bien requiere tokens de fondo por estado con variante oscura
propia (`--bg-green`, `--bg-red`, etc.), no un simple alias — se dejó fuera de este barrido para
no mezclar con el resto del cambio.

### Validación

`test_menu_estado_glass.py` — todo pasa. Balance de llaves de `base.html` (140/140). Render de
los 19 templates tocados vía Jinja2 (`Environment.get_template`, sin errores de sintaxis) +
render real vía `TestClient` de todas las páginas principales (dashboard, proyecto, items,
cálculos, respuestas, presupuesto, resumen, consultar, ficha, modificación completa, admin) con
datos reales — todas devuelven 200 sin excepciones. Revisión manual del diff completo
(`git diff`) de los 21 archivos tocados antes de commitear. Pendiente de confirmación visual del
usuario.

## Liquid Glass cerrado + 2ª ronda "estilo iOS" + bug del menú de Estado (nov-2026)

**Confirmación del usuario sobre el brillo especular (13ª ronda)**: "El resplandor del arreglo
anterior se ve muy bien, no es efecto Liquid Glass, pero aporta." — cierra esa rama del
rediseño (ver entradas anteriores).

**Sobre la 1ª ronda de "estilo iOS"** (limpieza de `<h1>`/`<h2>` inline + unificación de colores
hex): "La verdad vi algún cambio, pero es casi imperceptible." Diagnóstico: aunque la causa (los
estilos inline anulando `base.html`) era real y se corrigió, el VALOR al que se corrigió era
casi idéntico al que tenían antes — la mayoría de los `<h1>` inline eran 1.3rem/1.4rem contra el
1.5rem nuevo de `base.html` (~10% de diferencia, bajo el umbral de lo perceptible a simple
vista), y los `<h2>` eran casi todos `font-size:1rem` contra el 1.05rem nuevo (~5%). El bug de
especificidad estaba bien diagnosticado, pero el tamaño de destino elegido no alcanzaba para que
se notara.

**Corrección — 2ª ronda, salto deliberadamente grande**: en `base.html`,
- `h1`: 1.5rem → **1.7rem**, letter-spacing -0.02em → -0.025em, + `margin: 0 0 0.3rem` explícito
  (antes dependía del margen por defecto del navegador, ~0.67em, inconsistente entre páginas).
- `h2`: 1.05rem → **1.15rem**, peso 600 → **700** (más presencia como encabezado de sección),
  margin-bottom 0.85rem → 1rem.
- `.container`: margin 2.5rem → **3rem**.
- `.card`: padding 1.5rem 1.7rem → **1.75rem 2rem**, margin-bottom 1.1rem → **1.5rem**.

Se evaluó también suavizar `--glass-border` (el borde de 1.5px de cada `.card`, bastante marcado
a 35% de opacidad) para un look "más puro" — se descartó: ese valor se subió a propósito en una
ronda anterior porque antes era invisible (0.22 → 0.35, confirmado por el usuario como fix
correcto). Bajarlo de nuevo ahora habría revertido una decisión ya cerrada sin que el usuario lo
pidiera — se dejó intacto.

**Bug reportado y corregido — menú de Estado escondido en Respuestas**: "cuando despliego el
botón del estado para cambiarlo, esta desplegable se esconde detrás de las tarjetas de los
ítems." Causa: `backdrop-filter` en `.card` (agregado en el rediseño Liquid Glass) crea un
contexto de apilamiento CSS propio — cualquier descendiente con `z-index` alto (el menú
desplegable, `z-index:200`) queda atrapado DENTRO de ese contexto y no puede superponerse a las
`.card` siguientes del documento, sin importar cuán alto sea su z-index: las tarjetas de
observaciones que vienen después en el DOM pintan por encima de toda la tarjeta anterior
(incluido su contenido con z-index alto) porque son hermanas en un nivel de apilamiento superior.
Solo pasaba en `respuestas.html` porque ahí el selector de Estado está DENTRO de una `.card` (el
resumen de conteos); en `proyecto.html`/`modificacion*.html` el mismo selector vive en la fila de
encabezado, fuera de cualquier `.card`, por eso no se veía ahí.

Fix: nueva clase `.menu-estado-abierto` en `base.html` (`position:relative; z-index:250;`,
aplicada solo a `.card`) que la función `toggleMenuEstado()` de cada template activa/desactiva
sobre la `.card` ancestro (`closest('.card')`) al abrir/cerrar el menú — así esa tarjeta puntual
sube por encima de sus hermanas solo mientras el menú está desplegado, sin tocar su apilamiento
el resto del tiempo. Aplicado de forma uniforme en los 5 templates con este patrón
(`respuestas.html`, `proyecto.html`, `modificacion.html`, `modificacion_resumen.html`,
`modificacion_respuestas.html`) aunque solo `respuestas.html` tenía el bug — los otros 4 quedan
protegidos igual ante un futuro cambio de estructura (`closest('.card')` devuelve `null` si no
hay ninguna `.card` de por medio, sin romper nada).

### Validación

`test_menu_estado_glass.py` — todo pasa. Balance de llaves de `base.html` (141/141). Render vía
`TestClient` de dashboard/items/cálculos/respuestas/presupuesto/resumen de un proyecto real —
todo 200. Confirmado que el JS de los 5 templates incluye `closest('.card')`. Pendiente de
confirmación visual del usuario sobre el tamaño de títulos/espaciado y sobre si el menú de
Estado en Respuestas ya aparece por encima de las tarjetas.

## "Estilo iOS" — ronda 3: corregir el sobre-ajuste de tamaños (nov-2026)

**Confirmación**: el menú de Estado en Respuestas "ya se corrigió, aparece delante de las
tarjetas" — bug cerrado.

**Sobre la 2ª ronda de tipografía**: "los tamaños de los títulos son muy grandes, la verdad
ocupan mucho espacio, por ejemplo en la pestaña Respuestas, eso mismo hace que las tarjetas de
cada ítem revisado sea más grande verticalmente ocupando más espacio vertical, que es
justamente lo que NO queremos en esta app... disminuye los tamaños de letra, y junta un poco las
tarjetas, mi idea del estilo iOS es que sea más minimalista y más limpio, sin tanto ruido visual
y fácil de navegar, no que tenga letras enormes." Se había sobrecorregido en la dirección
contraria al problema original (ronda 1 "imperceptible" → ronda 2 "letras enormes") sin pasar
por un punto intermedio razonable.

**Diagnóstico de por qué afectaba justo a las tarjetas de cada ítem en Respuestas**: cada ítem
ahí es un `.grupo-card` (hereda de `.card`), y su encabezado es un `<h2 class="grupo-h2">`. La
clase `.grupo-h2` ya tenía `margin:0` propio (gana por especificidad sobre el `margin-bottom` de
`h2` en `base.html`, así que ESE no era el problema) — el bulto venía de: (1) el `font-size`/
`font-weight` del propio `h2` subiendo a 1.15rem/700 en la ronda 2 (eso sí se nota en cada fila),
y (2) el `padding`/`margin-bottom` de `.card` subiendo a 1.75rem 2rem / 1.5rem — eso se repite
una vez por cada tarjeta, así que con una lista larga de ítems el espacio desperdiciado se
multiplica rápido.

**Corrección — ronda 3, valores compactos** (en `base.html`):
- `h1`: 1.7rem → **1.25rem** (por debajo incluso del original pre-rediseño de cada template).
- `h2`: 1.15rem/peso 700 → **0.95rem/peso 600**.
- `h3`: 0.95rem → **0.85rem**.
- `.container`: margin 3rem → **1.75rem**.
- `.card`: padding 1.75rem 2rem → **1.15rem 1.4rem**; margin-bottom 1.5rem → **0.85rem**.

Criterio: la jerarquía visual entre h1/h2/h3 se sostiene con peso (700/600/600) y
letter-spacing, no con una diferencia grande de tamaño — eso es lo que de verdad lee como
"limpio" sin generar ruido ni espacio vertical desperdiciado en listas largas.

### Validación

Balance de llaves de `base.html` (141/141). `test_menu_estado_glass.py` — todo pasa. Render vía
`TestClient` de items/respuestas/resumen/cálculos de un proyecto real — todo 200. Pendiente de
confirmación visual del usuario sobre el nuevo tamaño (más compacto) de títulos y tarjetas.

## Rediseño "Liquid Glass" / estilo iOS — CERRADO por decisión del usuario (nov-2026)

Después de 14 rondas (ver entradas anteriores: centralización de CSS, recetas de vidrio
(diagonal/vertical/especular), hallazgo del código fuente oficial de Apple, 3 rondas de
tipografía/espaciado), el usuario decidió cerrar el tema: "Sabes qué... dejémoslo así nada
más... no se logró el efecto Liquid Glass de Apple, tampoco el estilo iOS en general en la
app... pero el brillo que sigue al cursor fue un aporte, espero algún día exista una
herramienta que permita hacer lo que deseo."

**Estado final que queda en producción** (no tocar sin que lo pida de nuevo):
- Brillo especular que sigue al puntero en `.card`/`.btn-*`/`.proj-tab.activa` (único elemento
  que el usuario confirmó como aporte real).
- Tipografía/espaciado en los valores "ronda 3" (compactos: h1 1.25rem, h2 0.95rem/600,
  `.card` padding 1.15rem 1.4rem).
- Limpieza de estilos inline de tamaño/color en `<h1>`/`<h2>` + unificación de ~85 colores hex
  sueltos a tokens `var(--*)` — esto queda como mejora real independiente del resultado visual
  "Liquid Glass"/"iOS" en sí (corrige inconsistencias y bugs de modo oscuro reales).
- Fix del menú de Estado escondido detrás de tarjetas en Respuestas — confirmado, cerrado.

**Para una futura sesión que quiera retomar esto**: el hallazgo central es que Liquid Glass real
es un material dinámico del sistema operativo de Apple (reflejos que reaccionan al movimiento
del dispositivo, refracción real del contenido de atrás) — no existe receta CSS estática que lo
replique de verdad en un navegador. Si en el futuro aparece una herramienta o técnica
(WebGPU/shaders, alguna librería específica, etc.) que permita un acercamiento más fiel, vale la
pena reevaluar desde cero en vez de seguir ajustando gradientes/blur a mano.

## "Agregar observación manual" antes de revisar — caso "Cambio de revisor" (nov-2026)

**Pedido del usuario**: "Necesito que en la pestaña de Revisión ítem SEP, aparezca antes de
realizar revisión de cualquier ítem, la opción de agregar observaciones asociándolas a un ítem
específico, como se hace hoy en Coherencia Global." Caso real: le asignaron terminar de revisar
proyectos de un colega revisor que ya los dejó observados y a la espera de respuestas del
consultor. El flujo que necesita: sube solo los documentos de los ítems que el colega observó,
NO los revisa con la IA (eso re-analizaría desde cero, perdiendo el criterio ya aplicado por el
colega), transcribe a mano las observaciones que el colega ya hizo, y desde la etapa de
Respuestas en adelante la app sigue el flujo normal. Esto se llama internamente "Cambio de
revisor".

**Lo que ya existía**: la ruta `/proyecto/{id}/item/{item_key}/observacion/agregar-manual` (ver
`main.py`, función `agregar_observacion_manual()`) ya aceptaba CUALQUIER `item_key` válido de
`ITEMS_SEP`, sin requerir que el ítem ya estuviera revisado por IA — quedaba marcada
`manual=True` y se trataba igual que cualquier otra observación en el resto del flujo (Ficha,
Respuestas, aprendizaje, invalidación cruzada). El macro Jinja `_form_obs_manual(proyecto_id,
item_key)` en `proyecto.html` ya generaba el formulario compacto (textarea + categoría +
severidad + referencia normativa opcional). El único problema era DÓNDE se llamaba ese macro:
solo al final de cada grupo de observaciones ya existentes (`bloque_observaciones`/
`bloque_notas`) o en el banner "Cumple con la normativa" (`bloque_cumplimiento`, que solo lista
ítems que la IA YA revisó con 0 observaciones) — un ítem que nunca se revisó y no tiene ninguna
observación todavía no aparecía en ningún lado, así que no había forma de agregarle una
observación a mano sin revisarlo primero con la IA.

**Corrección**: se agrega la llamada a `_form_obs_manual(proyecto.id, item.key)` directo dentro
de cada tarjeta del grid de ítems (`pagina == 'items'`, dentro del `for item in items_info`),
justo después del botón "Revisar ítem" — queda disponible en las 19 tarjetas (18 ítems reales +
Coherencia Global) sin importar si el ítem ya fue revisado, está en progreso, o nunca se tocó.
Agregar una observación así NO marca el ítem como "revisado" (ese estado sigue viniendo
únicamente de `items_revisados`, que solo lo escribe el análisis de IA) — el botón "Revisar
ítem" sigue disponible normalmente por si más adelante se quiere correr la IA igual sobre ese
ítem. Sin ruta nueva, sin cambios en `main.py` — fue puramente exponer en el lugar correcto algo
que el backend ya soportaba.

### Validación

Render vía `TestClient`: página de ítems de un proyecto nuevo (sin revisar nada) muestra 19
formularios "Agregar observación manual", uno por tarjeta. Se envió una observación manual a un
ítem nunca revisado (`plano_ubicacion`) — se guardó, aparece en la página, y la tarjeta de ese
ítem sigue mostrando "Revisar ítem" (no se marcó como revisado). Suite de regresión
(`test_menu_estado_glass.py`) sigue pasando. Pendiente de confirmación visual/funcional del
usuario con un caso real de cambio de revisor.

## "Agregar observación manual" — corrección: sección única, no una por tarjeta (nov-2026)

**Rechazo del primer intento**: "No, lo que te pedí es que agregues una sección abajo, antes de
'Evaluación del Consultor', para el ingreso de observaciones manualmente, parecido a como se
hace en Modificaciones, no quiero agrandar más las tarjetas de cada ítem y escribir ahí, debe
ser solo un lugar, donde se elija el ítem, y se escriba la observación, que suelen ser de más de
una línea." El enfoque anterior (un formulario `_form_obs_manual` dentro de cada una de las 19
tarjetas del grid) iba en la dirección correcta del backend pero no era lo pedido — el usuario
quería explícitamente UN solo lugar con selector de ítem (como en Modificaciones), no 19 copias
del formulario infladando cada tarjeta.

**Corrección**: se revierte la llamada a `_form_obs_manual(proyecto.id, item.key)` dentro del
grid (las tarjetas vuelven exactamente a su tamaño/markup original). En su lugar, se agrega una
sección `.card` nueva, "Agregar observación manual", ubicada entre `bloque_cumplimiento(...)` y
la tarjeta "Evaluación del Consultor" (`id="evaluacion-consultor"`) — un solo `<form>` con:
`<select name="item_key">` (lista completa de `items_info`, incluye Coherencia Global), un
`<textarea rows="4">` para texto de varias líneas, y los mismos `<select>` de categoría/
severidad + referencia normativa opcional que ya usaba `_form_obs_manual`.

**Decisión técnica — reusar la ruta existente en vez de duplicarla**: la ruta por ítem
(`/proyecto/{id}/item/{item_key}/observacion/agregar-manual`) toma `item_key` como parámetro de
RUTA, no como campo de formulario — a diferencia de la de Modificaciones
(`/modificacion/{id}/observacion/agregar-manual`), que sí lo toma como `Form(...)` porque ahí el
`<select>` vive en un único formulario desde el principio. Se evaluó agregar una ruta nueva
equivalente en la Revisión normal (duplicando ~35 líneas de `agregar_observacion_manual()`) pero
se optó por algo más simple: el `<form>` fija su propio `action` con JS en el momento del
`onsubmit`, leyendo el `<select>` elegido (`this.action = '.../item/' + this.item_key.value +
'/observacion/agregar-manual'`) — cero backend nuevo, cero duplicación, misma validación/
guardado que ya usa toda la app para esta operación.

### Validación

Render vía `TestClient`: la página de ítems muestra el grid de tarjetas sin cambios (markup
idéntico al original, confirmado línea por línea) + exactamente una sección "Agregar observación
manual" con el `<select>` de 19 ítems. POST directo a la ruta por ítem con un texto de varias
líneas — se guarda y aparece correctamente en la página. Suite de regresión
(`test_menu_estado_glass.py`) sigue pasando. Pendiente de confirmación visual del usuario.

## Confirmación + mejora: secciones colapsadas por defecto en Revisión Ítem SEP (nov-2026)

**Confirmación**: "quedo bien y funciona bien" sobre la sección "Agregar observación manual" —
cerrado.

**Pedido de mejora**: "Solo una mejora de aspecto, tanto esa sección recién creada, como la de
evaluar consultor y Debatir con la IA, deben estar inicialmente cerradas, es decir no
desplegadas, y que lo hagan si se está trabajando en un ítem específico, como ya se hace con las
otras de los ítems." Las tres secciones ("Agregar observación manual", "Evaluación del
Consultor", "Debatir con la IA") eran `<div class="card">` siempre expandidas — a diferencia de
los grupos de Observaciones/Notas/Chat por ítem, que ya son `<details>` cerrados y solo se abren
cuando `item_ok` (el ítem recién trabajado, seteado por el redirect tras cualquier acción sobre
un ítem) coincide con ese grupo.

**Corrección — mismo patrón `<details>`/`abrir-por-item_ok` aplicado a las tres**:
- `bloque_chat()` (Debatir con la IA): el `<div class="card">` exterior pasa a
  `<details class="card">`, con `<summary>` en vez de `<h2>`. Se abre si `ok_actual` (el
  `item_ok` recibido por parámetro) coincide con alguno de los ítems que tienen chat disponible
  (`revisados|selectattr('key','equalto', ok_actual)`) — los `<details>` internos por ítem (que
  ya se abrían individualmente) no cambian.
- "Agregar observación manual": mismo cambio de `<div>` a `<details>`; se abre si `item_ok` está
  presente (cualquier acción reciente sobre un ítem deja esta sección a la mano para seguir
  agregando observaciones relacionadas).
- "Evaluación del Consultor": mismo cambio; se abre con `item_ok` O con sus propias banderas
  existentes `eval_ok`/`eval_auto_ok` (las que ya usaba para mostrar el aviso de "Evaluación
  guardada" tras guardar) — así el aviso de guardado sigue siendo visible como antes, sin quedar
  oculto detrás de un `<details>` cerrado.
- El `<summary>` de las tres usa el mismo tamaño/peso que el resto de los `<h2>` de la app
  (0.95rem/600, ver ronda 3 de tipografía) — no se reintroduce el problema de "letras grandes".

### Validación

Render vía `TestClient`: sin `item_ok` las tres secciones aparecen sin el atributo `open`
(cerradas). Con `?item_ok=<item con chat>` las tres abren (incluido el `<details>` interno del
ítem en Debatir con la IA). `POST /evaluacion` + `?eval_ok=1` abre Evaluación del Consultor sin
necesidad de `item_ok`. Balance de `<details>`/`</details>` verificado línea por línea (10/10,
la única discrepancia aparente era un comentario Jinja que menciona la palabra "details" sin
ser una etiqueta real). Suite de regresión (`test_menu_estado_glass.py`) sigue pasando.

## Auditoría de seguridad y rendimiento (nov-2026)

Pedido: "revisa en detalle la app, elimina código muerto o sin uso, y optimiza todos los procesos
factibles de optimizar, para darle mayor fluidez, rapidez y seguridad". Las auditorías de jul/ago/
sep-2026 ya habían cubierto rendimiento y código muerto a fondo; **seguridad nunca se había
auditado** — fue el foco. Hallazgo de contexto clave: **el repositorio es PÚBLICO en GitHub**.

**Seguridad (corregido):**
1. **Clave de firma de sesiones expuesta (crítico).** `auth.py` tenía `SECRET_KEY` con valor por
   defecto fijo en el código; Railway no tiene esa variable en la lista del proyecto → con el repo
   público cualquiera podía firmar un JWT `{"rol": "admin"}` y entrar sin contraseña. Ahora: si no
   hay `SECRET_KEY`, `auth._clave()` usa una clave aleatoria (`secrets.token_urlsafe(48)`)
   generada una vez y guardada en la BD (`Database.obtener_o_crear_clave_sesion`, clave
   `meta_clave_sesion`) — sobrevive redeploys. Efecto: todas las sesiones abiertas se invalidan
   una vez (hay que volver a iniciar sesión).
2. **Contraseña inicial pública `admin/admin123`.** Si el login se hace con esa contraseña, se
   redirige a `/mi-cuenta?aviso=clave_inicial` con aviso; cambiar de vuelta a `admin123` se rechaza.
3. **XSS almacenado en `ver_documento`.** La vista de respaldo (archivo perdido) armaba HTML con
   `doc["nombre_original"]` y el texto extraído del PDF sin escapar — ambos vienen de documentos
   del consultor (externos). Ahora `html.escape`.
4. **`confirm()` con nombres dentro de JavaScript.** `onsubmit="return confirm('¿Eliminar
   {{ doc.nombre_original }}?')"`: el escape de Jinja (`&#39;`) se decodifica antes de ejecutar el
   JS, así que un apóstrofe (ej. "Plano_O'Higgins.pdf", común en la VI Región) rompía el script y
   **el documento se borraba sin pedir confirmación**; un nombre malicioso podía ejecutar código.
   Cambiado a `data-confirm="..." onsubmit="return confirm(this.dataset.confirm)"` en Documentos
   (proyecto y modificación), dashboards (código SEP) y usuarios (nombre).
5. **Header `Content-Disposition`.** Nombres con caracteres fuera de latin-1 ("–", comillas
   tipográficas) daban error 500 al descargar; una comilla doble rompía el header. Nuevo helper
   `_content_disposition()` (fallback ASCII + `filename*=UTF-8''`), en las 6 descargas.
6. **Fuerza bruta en login.** Máximo 8 intentos fallidos por (IP, usuario) cada 15 min (429),
   en memoria del proceso. IP desde `x-forwarded-for` (detrás de Railway `request.client` es el
   proxy).
7. **Cookie de sesión** con `samesite="lax"` explícito y `secure` cuando la petición llega por
   HTTPS (`x-forwarded-proto`), vía `_set_cookie_sesion()` (login y cambio de nombre).
8. **Cabeceras**: `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`,
   `Referrer-Policy: same-origin`.
9. **Tamaño de envíos y ZIP bomb.** Rechazo inmediato (413) de envíos > 1 GB por
   `content-length`; en `extract_zip`, miembros > 300 MB o total > 2 GB se omiten y se copian con
   `shutil.copyfileobj` (antes `src.read()` cargaba cada archivo entero en memoria). El nombre ya
   se tomaba con `Path(...).name`, así que no había "zip slip" (verificado en test).
- Verificado sin problemas: todas las rutas exigen sesión (barrido AST), todas las `/admin/*`
  exigen rol admin, autoescape de Jinja activo, ningún `|safe`, archivos guardados con nombre
  `uuid+ext` (sin path traversal), JS del navegador usa `textContent` o escapa antes de `innerHTML`.

**Rendimiento (corregido):**
- **GZip** para páginas (`_Compresion`, nivel 6, mínimo 1 KB): Ítems 82→17 KB, Chequeo de
  cálculos 190→44 KB, Resumen 71→15 KB. Se excluyen las rutas `/documento/` (PDF/Excel ya vienen
  comprimidos; recomprimir MB en el event loop solo gasta CPU).
- **Escrituras/lecturas de archivos en BD a un hilo**: `guardar_archivo` (5 rutas de subida, BYTEA
  de varios MB) y `obtener_archivo` en `ver_documento` bloqueaban el servidor entero mientras
  duraban. Todas esas rutas ya tenían `await` entre leer y guardar el proyecto, así que no cambia
  su atomicidad.
- **Decisión: NO se pasaron en masa las ~220 llamadas síncronas a BD dentro de `async def`.** Hoy
  la consistencia de la app depende de que una ruta sin `await` lea→modifique→guarde el proyecto
  sin que otra corrutina (ej. un análisis de IA en segundo plano) se intercale. Mandarlas a hilos
  sin un lock por proyecto abre la puerta a pérdidas de datos (aprobar una observación mientras
  termina un análisis → una de las dos escrituras se pierde). Cada una cuesta pocos ms; el riesgo
  no compensa. Si algún día se quiere, hacerlo junto con un lock por `proyecto_id`.

**Código muerto / duplicado:**
- `Database.get_concurso_campos()` sin uso (reemplazada antes por `resumen_concurso`): eliminada.
- `SUELO_DEFAULT_POR_TEXTURA` estaba copiada a mano en el JS de `calculos.html` ("si se corrige
  allá, replicar acá"). Ahora el JS la recibe de `calculos_riego.py` (global Jinja
  `SUELO_DEFAULT_POR_TEXTURA_JSON`, con `json.dumps` y no `|tojson` porque tojson ordena las claves
  y el orden es el del selector de textura).
- 7 f-strings sin variables (pyflakes): prefijo `f` quitado solo de las partes sin llaves — texto
  idéntico byte a byte (no afecta la caché de prompts). pyflakes queda limpio en todos los módulos.

**Pendiente del usuario:** hacer privado el repositorio en GitHub (Settings → General → Danger
Zone → Change visibility). Mientras sea público, todo `docs/` (que describe la app y casos reales)
es visible para cualquiera.

### Validación
`test_seguridad.py` (scratchpad, 26 comprobaciones con TestClient): token forjado con la clave
antigua rechazado, clave persistida estable, aviso admin123, samesite/secure, bloqueo tras 8
fallos sin afectar otra IP, nombre con apóstrofe/comillas/`<script>`/"–" (data-confirm, escape,
descarga 200 con `filename*`), texto del documento escapado, gzip en HTML y no en PDF, cabeceras,
413, ZIP con `../` sin escribir afuera, tabla de suelos en el orden original. Más barrido de 40
rutas GET (todas 200/302/307 esperados) y la suite previa `test_menu_estado_glass.py`.

## Velocidad — 2ª parte: medición real y dos cuellos de botella (nov-2026)

Pedido: "Sobre la velocidad de la app, no hay nada que mejorar?… la he notado más lenta". En vez
de suponer, se midió: PostgreSQL 16 local (mismo código y mismo modo que producción) con un
proyecto grande realista (40 documentos, 180 observaciones con 2 rondas de respuesta, chats; 1,1
MB de JSON) + 25-59 proyectos, y Chromium real vía Playwright.

**Lo que NO era el problema:** el servidor responde cada página en 10-40 ms con solo 1-3
consultas SQL; el ajuste de altura de textareas era ~20 ms (se optimizó igual, ver abajo).

**Cuello 1 — efecto vidrio (la causa de "más lenta que antes").** `backdrop-filter: blur()` en
cada `.card`, `.proj-nav` y `.proj-tab.activa` (rediseño Liquid Glass). Medido en scroll: Ítems
50,7 ms/cuadro (~20 fps, 113/115 cuadros lentos) vs 17,2 sin blur; Documentos 31 vs 16,7;
mover el mouse 1,6-3× más caro. Como las cards son casi opacas (88-97%) y detrás solo hay el
fondo plano de la página, el blur no aportaba nada visible: diff de capturas actual vs sin blur =
≤0,01% de píxeles distintos. Se quitó de `.card`, `.proj-nav` y `.proj-tab.activa`; queda en la
nav superior fija y en los menús desplegables (ahí sí hay contenido detrás). El brillo que sigue
al cursor (lo que el usuario valoró) no se tocó. Resultado: Ítems 18,3 ms/cuadro.

**Cuello 2 — listados que convertían el JSON completo de cada proyecto.** `storage.value` es
TEXT: para sacar ~10 campos, Postgres convertía a jsonb el proyecto ENTERO, de todos los
proyectos, en cada carga del Inicio (322 ms con 59 proyectos, 30 grandes — crece con cada
proyecto). Fix en `database.py`: registro liviano `plista:{id}` con `CAMPOS_LISTADO` (unión de lo
que piden `get_proyectos_ligero`/`get_proyecto_campos` en main.py), escrito en la MISMA sentencia
que `proyecto:{id}` (`_pg_save_proyecto`, INSERT de 2 filas). Al leer (`_SQL_V_LISTADO`), si
`plista` falta o tiene `updated_at` menor que el proyecto (ej. la versión anterior escribió
durante un deploy), se usa el proyecto completo → nunca datos viejos. `sincronizar_listado_proyectos()`
al arrancar crea/repara solo los desactualizados. `delete_proyecto` borra también `plista`. Si se
pide un campo fuera de `CAMPOS_LISTADO`, cae al método anterior (correcto, más lento): **al agregar
un campo a un listado nuevo, sumarlo a `CAMPOS_LISTADO`**. Resultado: Inicio 322→3,7 ms; polling
de estado 1,4→0,3 ms; guardar un proyecto grande sigue en ~12 ms.

**Menor:** el ajuste de altura de textareas al cargar (`proyecto.html`, `modificacion.html`) pasa
a "todas las escrituras → una medición → todas las escrituras" (23→10 ms con 184 textareas).

### Validación
`test_listado.py` (12 comprobaciones contra PG real: resultados idénticos al método anterior en
listado, dashboard y polling; escritura de la versión anterior visible al instante; sincronización
repara solo lo viejo; borrado limpia `plista`), `test_seguridad.py` (26) y
`test_menu_estado_glass.py` siguen OK; en Chromium: 0 textareas cortados, 0 errores JS.

**Cierre (nov-2026):** el usuario quedó conforme ("Excelentes noticias"); confirmado que las
mejoras aplican igual en Safari, Chrome y Firefox (las del servidor no dependen del navegador; la
del blur se midió en Chromium y beneficia a todos, más aún a Safari). Pendiente: que la pruebe en
la app y que haga privado el repo. Agregada la regla 13 en CLAUDE.md (`CAMPOS_LISTADO` y no
reponer `backdrop-filter` en elementos repetidos).

## Revisión Ítem SEP: la sección de ítems también cerrada por defecto (nov-2026)

Pedido del usuario: "En la pestaña de Revisión ítem SEP, puedes poner la sección de los ítems
también desplegable y por defecto que esté cerrada?" — la grilla de 19 tarjetas ("Revisión por
ítems del SEP") era la única sección de esa pestaña que seguía como `<div class="card">` fija;
"Agregar observación manual"/"Evaluación del Consultor"/"Debatir con la IA" ya se habían
convertido a `<details>` cerrados la sesión anterior.

**Cambio en `proyecto.html`:** el `<div class="card">` que envuelve la grilla pasa a
`<details class="card">`, con el `<h2>` + aclaración convertidos en `<summary>` (mismo tamaño de
fuente que el resto de los títulos, 0.95rem/600 — no se reintroduce el problema de letras
grandes de una ronda anterior). Se abre sola si `hay_item_activo`: `item_ok` (recién se actuó
sobre un ítem), **o** `lote` (hay una revisión en tanda corriendo), **o** algún ítem con
`en_progreso` (analizándose) — sin estos, el revisor decide. Los dos últimos criterios son
nuevos acá: sin ellos, abrir el ítem al terminar un análisis individual (`item_ok`) bastaba, pero
una revisión en tanda o un análisis recién lanzado hubieran quedado invisibles detrás de la
sección cerrada, con el spinner/contador actualizándose sin que nadie lo viera.

### Validación
Render vía `TestClient`: sin nada en curso, `<details class="card" >` sin `open`; con `item_ok`,
con un ítem `en_progreso`, y con `revision_lote.activo`, los tres casos salen con `open`. Suite
`test_menu_estado_glass.py` y `test_details_cerrados.py` (de la pasada anterior, Modificaciones)
siguen pasando. Barrido de las 7 páginas principales del proyecto, todas 200.

## Nombre del postulante visible en Respuestas (nov-2026)

Pedido: "puedes poner el nombre del postulante, en algún lugar que no empuje el resto de esa
página para abajo? algo discreto... como no lo recuerdo siempre, a ratos debo ir a resumen para
verlo y eso me saca de donde estoy." Agregado un `<span class="text-muted">` con
`proyecto.postulante` justo después del `<h1>` en `respuestas.html` — mismo renglón del
encabezado (flex con wrap, como "Costo API:"), no agrega una fila nueva.

### Validación
Render vía `TestClient`: el nombre aparece junto al título, la página sigue en 200. Suite de
regresión (`test_menu_estado_glass.py`) sigue pasando.

## Ajuste a lo anterior: "Benef.:" + Costo API alineado a la derecha (nov-2026)

Dos ajustes al cambio anterior, mismo encabezado de `respuestas.html`:
1. Riesgo de confundir el nombre con el del consultor (el `<h1>` dice "...Respuestas del
   consultor" justo antes) — se le agrega el prefijo "Benef.:" (beneficiario, término correcto
   para el postulante de un proyecto Ley 18.450).
2. "Costo API" quedaba a mitad del encabezado en vez de alineado a la derecha junto al botón
   "Generar Ficha de Revisión". Se agrega un `<span style="flex:1;">` separador ANTES del
   include de `_costo_api.html` (mismo patrón ya usado en `proyecto.html`/
   `modificacion_respuestas.html` para empujar un grupo a la derecha) y se le quita el
   `margin-left:auto` al botón de Ficha, que ya no lo necesita — el spacer empuja a los dos.

### Validación
Render vía `TestClient`: "Benef.: Juan Pérez Soto" aparece, el spacer queda antes de Costo
API/Generar Ficha. Suite de regresión (`test_menu_estado_glass.py`) sigue pasando.

## Fix: "Generar Ficha de Revisión" se corrió a la izquierda (nov-2026)

Al quitarle `margin-left:auto` en el cambio anterior (confiando solo en el `<span style="flex:1;">`
agregado antes de Costo API), el botón quedaba mal alineado cuando el encabezado no alcanza en
una sola línea (fila con `flex-wrap:wrap` — pasa seguido, ya que ahora el encabezado también
lleva "Benef.: {nombre}"): si "Generar Ficha de Revisión" caía solo en su propia línea, el spacer
de la línea anterior no lo alcanza — cada línea de un contenedor flex con wrap es independiente,
el spacer solo empuja dentro de SU línea. El botón quedaba pegado a la izquierda en su línea.
Fix: se le devuelve `margin-left:auto` al botón, ADEMÁS del spacer (no en vez de). No son
redundantes: en una sola línea el spacer ya empuja todo el grupo (Costo API + botón) a la
derecha, sin dejarle nada al margen automático del botón; si el botón cae solo en su propia
línea, su propio margen automático lo empuja al borde derecho igual, sin depender de la línea
anterior.

### Validación
Playwright sobre el HTML renderizado: en 1280px el botón queda pegado al borde derecho de su
fila (mismo caso que un escritorio normal); forzando un viewport angosto (480px, el botón cae
solo en su propia línea) también queda pegado al borde derecho. Suite de regresión
(`test_menu_estado_glass.py`) sigue pasando.

## Fix: desplegable de Costo API se cortaba contra el borde derecho (nov-2026)

Consecuencia del cambio anterior (Costo API ahora alineado a la derecha en Respuestas, junto a
"Generar Ficha de Revisión"): el panel del desglose (`.costo-api-panel`, `min-width:300px`) se
abre siempre pegado al borde IZQUIERDO de su botón (`left:0`, CSS fijo en `base.html`) — con el
botón cerca del borde derecho de la ventana, el panel se extendía más allá y quedaba cortado
(invisible lo que no entraba en la ventana).

**Fix, sin tocar el posicionamiento por defecto de las otras páginas:** `_costo_api.html`/
`base.html` es un componente compartido por 7 templates, con el botón en distintas posiciones de
cada encabezado (cerca del borde izquierdo en la mayoría, cerca del derecho en Respuestas y
Modificaciones/Presupuesto) — fijar `right:0` a mano habría arreglado Respuestas rompiendo las
demás. En vez de eso, un único listener del evento `toggle` en `base.html` (document, fase de
*captura* — `toggle` no burbujea, pero la captura sí alcanza al elemento aunque no burbujee):
al abrirse cualquier `.costo-api`, mide si el panel (ya abierto a la izquierda, por defecto) se
sale de la ventana (`getBoundingClientRect().right > window.innerWidth`) y, si es así, le agrega
la clase `.costo-api-panel-izq` (`left:auto; right:0`) para que en vez de eso se abra hacia la
izquierda desde el borde derecho del botón. Un solo mecanismo que se ajusta solo en cualquier
página, sin tener que decidir de antemano cuál necesita cuál alineación. De paso,
`max-width: calc(100vw - 2rem)` por si la ventana es más angosta que el panel.

### Validación
Playwright: abriendo el desplegable en Respuestas (botón cerca del borde derecho) el panel
obtiene la clase `costo-api-panel-izq` y queda completo dentro de la ventana; en Resumen (botón
cerca del borde izquierdo, posición sin cambios) NO se agrega la clase y el panel se abre igual
que siempre. Suite de regresión (`test_menu_estado_glass.py`) sigue pasando.

## Diseño de Invernadero: actualización v30 → v31 (cambio de norma de viento) + criterios de revisión (nov-2026)

**Pedido del usuario**: "Actualiza la app de Diseño de Invernaderos, por un cambio en la norma
de cargas de viento, se actualizó la app. Te adjunto nuevo enlace. Junto a eso revisa y actualiza
los criterios que pueden actualizarse en la revisión de este tipo de estructuras en la revisión
de un proyecto." Adjuntó `Diseno_Invernadero_v31.html`.

**Qué cambió realmente, confirmado leyendo ambos archivos** (no solo el nombre de versión):
- v30: viento con `NCh432.Of2010`, "Método 1 simplificado" (cap. 7) — velocidad básica V por
  zonificación de latitud (Tabla 6), un factor de ajuste λ (Tabla 2) por altura/exposición, y
  presión directa de Tabla 1/3 según ángulo de techo y área tributaria.
- v31: viento con `NCh432:2025` — metodología completa del Anexo A (Figura A.1, dos casos:
  viento perpendicular y paralelo a la cumbrera), con factor topográfico Kzt (5.6), factor de
  direccionalidad Kd (Tabla 3), factor de importancia I según categoría de ocupación (Tabla 2,
  con su período de retorno asociado), categoría de exposición del terreno (5.5.3), y
  coeficientes GCp interpolados en log(área tributaria) tanto para el Sistema Principal
  Resistente a Fuerzas de Viento como para revestimientos/elementos secundarios.
- Nieve sigue con `NCh431 Of.2010` en ambas versiones, sin cambios.

**Reemplazo del archivo**: `static/invernadero_diseno_v30.html` → `static/invernadero_diseno_v31.html`
(`git mv` + contenido nuevo, mismo patrón que las actualizaciones v7→v14→v20 anteriores).
Actualizado el enlace en `templates/_apps_menu.html` y la referencia en `CLAUDE.md`. Verificado
con Playwright: la app nueva carga y calcula sin errores de consola.

**Criterios de revisión actualizados** (`normativa/Invernaderos_Criterios.txt`, se carga
automáticamente al system prompt vía `analyzer.cargar_normativa()` — ningún cambio de código
necesario):
- **Bug preexistente corregido de paso**: el texto anterior decía "sobrecarga de viento...
  según NCh431 (viento)" y "tabla de sobrecargas de nieve... (NCh432 o equivalente)" — los
  números de norma estaban INVERTIDOS (NCh431 es nieve, NCh432 es viento, confirmado en ambas
  versiones de la app). Posible fuente de observaciones mal fundamentadas si la IA citaba el
  número de norma equivocado al revisar un proyecto real.
- Sección "Qué debe incluir el diseño": ahora especifica `NCh432:2025` para viento (con la lista
  de parámetros que exige: zona/V por Tabla 1, categoría de exposición, Kzt, Kd, factor de
  importancia, GCp del Anexo A) y `NCh431 Of.2010` para nieve, correctamente asignados.
- Dos verificaciones de coherencia NUEVAS (propias de la norma 2025, no existían en la versión
  anterior del criterio): declarar Kzt > 1,0 sin que el predio esté en una cima/escarpe/colina
  prominente es observable; la categoría de exposición declarada debe ser coherente con el
  entorno real del predio descrito en el expediente.
- Tamaño final: 3.811 caracteres, bajo el tope `MAX_CHARS_POR_NORMATIVA` (5.000) — no se corta.

### Validación
`analyzer.NORMATIVA_CNR` (tras recargar el módulo) incluye el texto actualizado completo, con
"NCh432:2025" presente. Suite de regresión (`test_menu_estado_glass.py`) sigue pasando. Render
vía `TestClient`: el menú "Apps" enlaza a `/static/invernadero_diseno_v31.html` (200, 181.258
bytes), `v30.html` ya no existe (404, esperado). Playwright: la app standalone carga sin errores
de JS y calcula (zona de viento y velocidad básica se completan solas al cargar).

## Consulta de capacidad: cuántos proyectos "aguanta" la app (nov-2026)

Pregunta del usuario (sin pedir cambios): "hasta cuántos proyectos revisados podría aguantar
sin entrar en problemas de rendimiento, velocidad o capacidad de almacenamiento", con ~58
documentos por proyecto (28 en revisión + 30 en respuestas, todas las rondas).

**Método**: PostgreSQL 16 local, cargado con proyectos sintéticos del mismo tamaño/forma real
(observaciones con rondas de subsanación, 58 documentos, textos extraídos variables) hasta
15.000 proyectos, midiendo en checkpoints.

**Hallazgo real (no solo espacio en disco): el listado del Dashboard ("/") degrada linealmente
con el número TOTAL de proyectos**, incluso con el fix `plista:{id}` de la auditoría de
velocidad de esta misma sesión. Causa: `get_proyectos_ligero()`/`get_proyecto_campos()` hacen
`WHERE key LIKE 'proyecto:%'` sobre la tabla `storage` (compartida con `textos:`, `plista:`,
`concurso:`, etc.) — el índice de la PRIMARY KEY (`key`) no sirve para ese patrón con la
collation default de Postgres, así que cae a un *sequential scan* de TODA la tabla cada vez.
Medido: 50 proy. → 22 ms; 500 → 135 ms; 1.000 → 284 ms; 2.000 → 538 ms; 4.000 → 1.106 ms; 8.000
→ 2.283 ms. Las operaciones por UN proyecto (abrir, guardar, *polling* de un análisis) NO se ven
afectadas — se midieron planas en 0,2-0,5 ms sin importar cuántos proyectos haya en total (son
lookups directos por clave primaria, sí usan el índice).

**No se tocó código** (consulta informativa, no pedido de cambio) — si en algún momento el
Dashboard se siente lento, el fix es un índice adicional con `text_pattern_ops` sobre `key`, o
separar `storage` en tablas por tipo de entidad.

**Almacenamiento de archivos**: la tabla `archivos` (BYTEA) no se infla por el número de
*proyectos en el listado* (no pasa por el mismo query), así que no comparte el cuello de botella
anterior — ahí el techo real es el tamaño del volumen de Postgres que tenga contratado en
Railway (no verificable desde el código). Estimado con una muestra sintética: BYTEA de
contenido aleatorio ocupa en Postgres prácticamente 1:1 respecto del tamaño bruto (sin
compresión TOAST real, porque el contenido aleatorio no comprime) — un PDF real de texto
comprime algo mejor, así que esto es una estimación conservadora (por el lado alto).

**Respuesta dada al usuario**: aproximada, sin perseguir el número exacto (pidió no hacerlo) —
el límite probable es el almacenamiento de archivos antes que la velocidad, y depende del plan
de Postgres en Railway, que el usuario puede ver directo en su panel.

**Datos reales de producción (mismo día, el usuario corrió las consultas en la consola SQL de
Railway)**: plan Hobby, volumen de **5 GB**. 46 proyectos reales en total — 44 del concurso
202-2026 (el que usa de verdad) + 2 Modificaciones de prueba (ver v1.18 en "Estado actual"),
del concurso 202-2024 (nunca creado en `/admin/concursos`, sin bases — no es un error, solo no
se ha configurado todavía). `archivos` (tabla completa): 934 MB. `storage` (todos los
proyectos): 6 MB. Base total: 948 MB (~19% de los 5 GB). La tarjeta de "Dar por terminado" del
concurso 202-2026 mostró 1.441 archivos / 44 proyectos / 901,4 MB — coincide con los datos de
Railway una vez se entiende que mide SOLO ese concurso (no los otros 2) y con `SUM(tamano)`
(tamaño declarado al subir) en vez de `pg_total_relation_size` (tamaño físico, que incluye el
índice de la tabla + overhead normal de Postgres, ~30 MB de diferencia sobre 903 MB reales —
~3,4%, sano). **Promedio real confirmado por dos caminos distintos: ~20-20,5 MB/proyecto**
(934/46 y 901,4/44 dan prácticamente lo mismo). Con eso: ~200 proyectos más de margen antes de
tocar el límite de 5 GB (ya usado ~19%).

**Confirmado con código, no supuesto**: "Dar por terminado" un concurso
(`liberar_archivos_concurso`) borra SOLO la tabla `archivos` (PDF/Word/Excel originales) de
todos los proyectos de ese concurso — NO toca observaciones, texto extraído ni respuestas (cae
al mismo estado que si Railway hubiera perdido el archivo en un redeploy; se puede resubir si
hace falta volver a analizar con visión). Igual para `eliminar_modificacion`/`eliminar_proyecto`
— ambos limpian carpeta local + tabla `archivos` + el registro completo (`delete_proyecto`),
nada queda huérfano. Recomendado al usuario: borrar las 2 Modificaciones de prueba (cuando
termine con ellas) desde el botón de la app, nunca con `DELETE` manual por SQL (dejaría
archivos huérfanos en la tabla `archivos` sin un proyecto que los reclame).

---

## Nuevo estado de proyecto "Retirado" (nov-2026)

**Pedido del usuario:** "Necesito que exista la posibilidad de poner la categoría o estado de
'Retirado', que es cuando un postulante decide no responder observaciones e ingresa una carta de
retiro del proyecto... hoy no existe y los he declarado como rechazados simplemente, pero no
ayuda a saber la causa exácta."

**Implementación** (todo en `main.py`, bloque de definiciones de estado ~línea 626-669, el único
punto de mantención del sistema de estados):
- `"Retirado"` agregado al final de la lista `ESTADOS_PROYECTO`.
- `ESTADOS_PROYECTO_BADGE["Retirado"] = "badge-retirado"`.
- `ESTADOS_PROYECTO_COLOR_SOLIDO["Retirado"] = "#6b4423"` (café).
- CSS nuevo en `templates/base.html` (sección "Badges"): `.badge-retirado { background:
  #f3ece6; color: #6b4423; border: 1px solid rgba(107,68,35,.25); }`.

**Por qué un color nuevo y no reusar una clase existente:** los 6 colores de badge ya estaban
tomados por otros estados, y los dos "libres" por nombre de clase (`badge-informativa` = azul,
muy parecido al azul de "En revisión"; `badge-presupuesto` = naranjo, parecido al de "Observado")
se habrían confundido a simple vista con estados reales que SÍ siguen en trámite. Mismo criterio
que cuando "Pendiente" necesitó su propio color en su momento: un estado terminal nuevo que debe
distinguirse de "Aprobado"/"Rechazado" a simple vista en el dashboard merece un color propio.

**Sin lógica especial:** a diferencia de "Aprobado" (que habilita el botón "Enviar Ficha a CNR"
en `modificacion.html`/`modificacion_resumen.html`), "Retirado" no dispara ningún comportamiento
adicional — igual que "Rechazado", es solo una opción más del mismo selector de estado que ya
existía. El selector (`estados_proyecto_opciones`) se construye igual en las 5 rutas que lo usan
como `[(e, ESTADOS_PROYECTO_COLOR_SOLIDO[e]) for e in ESTADOS_PROYECTO]` — totalmente dirigido
por datos, no requirió tocar ningún template para que apareciera la opción nueva.

**Validado con TestClient** (proyectos y modificaciones, en modo JSON local): el estado se puede
elegir y guardar vía `POST /proyecto/{id}/estado` y `POST /modificacion/{id}/estado`, se ve con
su badge café en la página de resumen del proyecto, en la de resumen de modificación, en el
dashboard de proyectos (`/`) y en el de modificaciones (`/modificaciones`), y en el Excel de
resumen (`/resumen-proyectos.xlsx`, que usa `ESTADOS_PROYECTO_COLOR_SOLIDO` para colorear filas —
tiene fallback seguro a gris si un estado no está en el dict, no aplica aquí). Suite de
regresión `test_menu_estado_glass.py` sigue pasando sin cambios.

---

## Fix: link roto en Respuestas tras borrar un documento (nov-2026)

**Reporte del usuario:** "subí por error un archivo en las respuestas, lo borré en la sección de
documentos, pero me sigue apareciendo en la sección de Respuestas, pero al pincharlo no se puede
abrir, porque al parecer efectivamente no existe, pero sigue apareciendo como el enlace de un
documento existente en la pestaña Respuestas".

**Causa:** `/proyecto/{id}/observacion/{obs_id}/adjuntar-respaldo` (botón del consultor para
subir un respaldo adicional en Respuestas) hace dos cosas con el documento nuevo: lo agrega a
`proyecto["documentos"]` (igual que cualquier otro documento del expediente) Y guarda una
referencia liviana `{id, nombre, tipo_label}` en `obs["subsanacion"]["adjuntos_pendientes"]` (o,
una vez registrada la respuesta, en `obs["subsanacion"]["rondas"][-1]["adjuntos"]` — ver
`registrar_respuesta_subsanacion`, línea ~4310). `respuestas.html` pinta esos adjuntos como link
a `/proyecto/{id}/documento/{a.id}/ver`.

`eliminar_documento()` (línea ~3315, borrado individual desde la pestaña Documentos) y
`eliminar_todos_documentos()` (línea ~3349, borrado masivo) sí sacaban el doc de
`proyecto["documentos"]` y de `observaciones` (por `doc_id`, el mecanismo legacy de observación
por documento) — pero NUNCA tocaban `adjuntos_pendientes` ni `rondas[].adjuntos`, que es una
referencia aparte con su propio `id`. Resultado: el archivo físico y el registro en
`documentos` desaparecían, pero el link en Respuestas seguía ahí apuntando a un `doc_id`
inexistente — exactamente lo que reportó el usuario.

**Fix:** ambas rutas ahora recorren `proyecto["observaciones"]` después de borrar y filtran por
`doc_id` tanto `sub["adjuntos_pendientes"]` como `adjuntos` de cada ronda en `sub["rondas"]`.

**Fuera de alcance:** Modificaciones de Proyecto no tiene flujo de `adjuntar-respaldo` (solo
subida de documentos normal), así que `eliminar_documento_modificacion()` no tenía este bug —
confirmado por grep, no se tocó.

**Validado con TestClient** (modo JSON local), los dos casos: (1) adjunto recién subido, aún en
`adjuntos_pendientes` (nunca se registró la respuesta) — se borra el documento y desaparece del
HTML de Respuestas; (2) adjunto que ya pasó a formar parte de una ronda registrada
(`POST .../responder`) — se borra el documento y el `adjuntos` de esa ronda queda vacío, sin
link roto. Suite de regresión `test_menu_estado_glass.py` sigue pasando sin cambios.

---

## Fix (continuación): auto-saneo de referencias ya huérfanas, no solo las nuevas (nov-2026)

El fix anterior de esta misma sesión evitaba que un NUEVO borrado de documento dejara huérfana
una referencia en `adjuntos_pendientes`/`rondas[].adjuntos` — pero el usuario reportó, tras el
deploy, que el link roto de SU caso (el documento que ya había borrado antes de ese deploy)
seguía apareciendo en Respuestas. Correcto: el fix solo actuaba hacia adelante, no limpiaba el
dato que ya había quedado huérfano guardado en la BD con el código viejo.

**Solución:** se extrajo la lógica de limpieza a `_purgar_adjuntos_huerfanos(proyecto)` (función
pura, filtra por los `id` de `proyecto["documentos"]` vigentes) y se reusa en tres puntos:
`eliminar_documento()`, `eliminar_todos_documentos()` (los dos de antes, ahora sin duplicar
código) y, nuevo, al cargar `GET /proyecto/{id}/respuestas` — si encuentra alguna referencia
huérfana la limpia y guarda antes de armar la vista. Así cualquier dato que haya quedado roto
por el bug original (de este caso o de cualquier otro proyecto) se autocorrige la primera vez
que se abre esa pestaña, sin necesitar una migración aparte ni que el usuario haga nada.

**Validado con TestClient:** (1) se simuló el estado ya roto directamente en el proyecto
(`adjuntos_pendientes`/ronda con un `id` que no existe en `documentos`, como quedaría el caso
real del usuario) y se confirmó que `GET /respuestas` lo sanea y lo persiste en el primer load;
(2) se repitió el flujo completo (subir respaldo → aparece → borrar documento → ya no aparece)
para confirmar que el camino original sigue funcionando igual. Suite de regresión
`test_menu_estado_glass.py` sigue pasando sin cambios.

**Confirmado por el usuario en producción (nov-2026):** "ok, y funcionó, desapareció la
referencia al documento borrado" — el auto-saneo al abrir Respuestas limpió el caso real
reportado sin necesitar ninguna acción manual del usuario ni migración aparte. Fix cerrado.

---

## Modificaciones → Respuestas: respaldo adjunto + evaluación IA, igual que la Revisión normal (nov-2026)

**Pedido del usuario:** al revisar las respuestas a observaciones de una modificación, esa pestaña
no permitía subir archivos al expediente ni pedir la revisión de la respuesta por la IA; quería que
se tratara igual que Respuestas de la Revisión de proyectos.

**Implementación** (`/modificacion/{id}/respuestas`, `main.py` + `analyzer.py` +
`templates/modificacion_respuestas.html`):
- `POST /modificacion/{id}/observacion/{obs}/adjuntar-respaldo` (nuevo): espejo de la ruta de la
  Revisión normal. Guarda el documento en el expediente de la modificación (tipo de
  `TIPO_DOC_LABELS_MODIFICACION`, preseleccionando el `tipo_docs[0]` del ítem observado;
  `origen_subsanacion`) y deja `{id, nombre, tipo_label}` en `adjuntos_pendientes`.
- `POST /modificacion/{id}/observacion/{obs}/evaluar-respuesta` (nuevo): reutiliza
  `evaluar_respuesta_subsanacion()`. Cambio en `analyzer.py`: parámetro opcional `item_override`
  (mismo mecanismo que `analizar_item()`) en `_preparar_contexto_evaluacion` y
  `evaluar_respuesta_subsanacion`; sin él sigue buscando en `ITEMS_SEP` (Revisión normal intacta).
  Sin bases de concurso (Modificaciones no las usan). Incluye la "Contra Observación" de la ronda
  reiterada anterior y los adjuntos pendientes; registra el costo (`"subsanacion"`).
- `registrar_respuesta_modificacion`: ahora recibe `ia_recomendacion`/`ia_fundamento` y mueve
  `adjuntos_pendientes` a `ronda["adjuntos"]`, igual que la Revisión normal.
- `eliminar_documento_modificacion` y la carga de la página llaman a `_purgar_adjuntos_huerfanos`
  (el mismo fix de link roto de más arriba) para que el bug no se repita en este flujo.
- Plantilla: bloque "Documento de respaldo/respuesta", botón "Evaluar respuesta con IA", campos
  ocultos de IA, "Contra Observación", y las rondas muestran "Documentos adjuntados" e "IA
  sugirió". JS equivalente al de `respuestas.html` (evaluación persistida en sessionStorage, costo
  API repuesto tras el AJAX); ids por `data-obs`, nunca interpolados en JS. Los enlaces a documentos
  usan `/proyecto/{id}/documento/{doc}/ver` (esa ruta ya sirve también a modificaciones).

**Fuera de alcance (no pedido):** "Deshacer última ronda" y "Evaluar ítem con IA" (evaluación
conjunta) no existen en Modificaciones; comparación de versiones de presupuesto tampoco.

**Validado con TestClient** (IA simulada para capturar los argumentos): página con botón y bloque
de respaldo; tipo de documento inválido → 400; adjunto aparece como pendiente; la evaluación recibe
`item_override` del ítem (también `mod_coherencia`), el adjunto en `doc_ids_extra` y la Contra
Observación en la ronda 2; respuesta vacía → 400; al registrar, la ronda guarda IA + adjuntos y la
página los muestra; al borrar el documento no queda link roto. Sin simulación se verificó que
`_preparar_contexto_evaluacion` filtra por los tipos de Modificaciones, suma el adjunto de otro
tipo y que Coherencia Global usa todos los documentos. Regresión `test_menu_estado_glass.py` OK.
No se probó la llamada real a la API (clave de prueba): falta que el usuario la use con un caso real.

**Ampliación (mismo día, pedido del usuario):** "Deshacer última ronda" también en Modificaciones, para
corregir un error al escribir o al presionar Reiterar/Resuelta. `POST /modificacion/{id}/observacion/
{obs}/subsanacion/deshacer` (espejo de la Revisión normal: quita la última ronda y devuelve sus
adjuntos a `adjuntos_pendientes`) + botón en cada observación con rondas, con confirmación.
Validado con TestClient (sin rondas no hay botón; tras deshacer la observación vuelve a ronda 1 y el
respaldo queda pendiente). Siguen fuera de Modificaciones: "Evaluar ítem con IA" conjunta y la
comparación de versiones de presupuesto.

**Ajustes en Modificaciones → Respuestas (nov-2026, pedido del usuario):** (1) "Benef.: [nombre]"
junto al botón de Estado (mismo span que `respuestas.html`; en la Revisión solo está en esa pestaña,
así que no se agregó a las otras pestañas de Modificaciones). (2) El ítem ya no queda desplegado al
terminar: tras guardar una respuesta, `item_ok` lo mantiene abierto solo mientras quede alguna
observación sin tocar (estado "esperando", ronda 1); cuando todas quedaron resueltas o reiteradas
se cierra (mismo criterio de "pendiente" que `data-cnt-esp` en la Revisión normal). Validado con
TestClient (abierto con 1 de 2 respondidas; cerrado al responder la última, también reiterada).

**Etiquetas de estado por ítem en Modificaciones → Respuestas (nov-2026, pedido del usuario):** con los
ítems cerrados no se veía el estado de sus observaciones. El encabezado de cada ítem muestra ahora
los mismos contadores que la Revisión normal ("N resuelta(s)", "N no resuelta(s)", "N re-observada(s)",
"N esperando"), con las mismas clases/colores (`.sub-badge`) y el mismo criterio de conteo. Validado
con TestClient en los cuatro estados (incluida una observación que agotó sus rondas).

**Fix: el ítem terminado seguía abierto en Modificaciones → Respuestas (nov-2026):** el servidor ya
entregaba el `<details>` cerrado (el cierre automático por plantilla funcionaba), pero el redirect de
`registrar_respuesta_modificacion` terminaba en `#obs-{id}` y los navegadores abren solos el
`<details>` que contiene el ancla. Reproducido en Chromium real (Playwright) y corregido: si al ítem no
le queda ninguna observación por responder (ronda 1 sin tocar), el redirect va SIN ancla; con
pendientes se conserva el ancla para seguir con la siguiente. Lección: un TestClient no ve este tipo
de comportamiento del navegador — para estados de `<details>`/anclas probar en navegador real.

## Modificaciones: extracción automática del presupuesto + aviso de diferencias (nov-2026)

**Pedido:** que el cuadro resumen del presupuesto se extraiga solo (antes solo con el botón "Extraer
datos") y que las diferencias se avisen en Respuestas y en Variables (el costo total pesa en el cuadro
de variables).

**Implementación (`main.py`):** `_extraer_presupuesto_modificacion(mod_id, lados)` (extracción de
"original"/"modificado", guarda en copia fresca, costo en el nuevo paso `"presupuesto"`),
`_lados_presupuesto_desactualizados()` (solo extrae un lado si falta o si hay un documento de ese tipo
más nuevo que la extracción guardada — así no se paga dos veces lo mismo) y
`_autoextraer_presupuesto_modificacion()` (tolerante a fallas; el botón manual sigue de respaldo y
re-extrae ambos lados siempre). Gatillos: (1) al analizar el ítem `mod_presupuesto`, en SEGUNDO PLANO
(`_tareas_fondo`) para no alargar la petición síncrona del análisis; (2) al registrar una respuesta
cuyo respaldo es `mod_presupuesto`/`mod_presupuesto_original`, ESPERANDO el resultado para que el aviso
ya aparezca al volver (un respaldo de otro tipo no gatilla). **No** se extrae al subir un documento
en la pestaña Revisión por ítem (no pedido): para eso sigue el botón o el análisis del ítem.

**Aviso:** parcial `templates/_aviso_presupuesto_modificacion.html` incluido en `modificacion_respuestas.html`
y `modificacion_variables.html` (ambas rutas pasan `presupuesto_resumen`). Solo aparece con ambos
presupuestos extraídos y totales distintos: "Cambios en el presupuesto: $X original (fecha), $Y
modificado (fecha) · diferencia ±$Z" + enlace a Presupuesto; el recordatorio de verificar el costo total
va en `title`. Los montos son en pesos (el cuadro resumen no trae UF), por eso Variables no los compara
con el costo UF automáticamente.

**Validado con TestClient** (extracción simulada): extrae ambos lados tras el análisis, no repite sin
cambios, re-extrae solo "modificado" ante un respaldo nuevo, un respaldo "otros" no gatilla, el botón
manual sigue (incl. `sindocs`), el aviso aparece en ambas pestañas con diferencia positiva y negativa, y
el análisis de otro ítem no lanza extracción. No se probó la extracción real con la API.

**Botón "Generar Ficha" en Modificaciones → Variables (nov-2026, pedido del usuario):** mismo botón
que en Revisión por ítem (`/modificacion/{id}/ficha`, nueva pestaña), colocado a la derecha de la fila
del título para no empujar contenido hacia abajo. Verificado en Chromium (misma fila que el `h1`, la
barra de pestañas no se desplazó).

**Ficha de Modificaciones: respuestas y Contra Observación igual que la ficha de Revisión (nov-2026,
pedido del usuario):** `modificacion_ficha.html` solo mostraba el texto de cada observación. Se copió
el mecanismo de `ficha.html` (mismas reglas, CSS en pt por el formato Carta/Calibri): cada ronda como
"R: [respuesta]" (con "(ronda N)" si hay más de una), la "Contra Observación" de la ronda anterior
antes de cada respuesta siguiente, la Contra Observación final si la última ronda quedó reiterada, y la
observación completa tachada (`.obs-resuelta`, opacidad .65) si la última ronda es "resuelta". Sin
cambios en `main.py`. Validado con 4 casos (sin respuesta; resuelta en 1 ronda; reiterada con contra
observación; reiterada→resuelta en 2 rondas). Diferencia conservada a propósito y no pedida: la ficha de
Revisión excluye observaciones de severidad "informativa", la de Modificaciones las incluye.

## Pendientes en Revisión Ítem SEP (nov-2026)

**Pedido del usuario:** una tarjeta nueva en la pestaña Revisión Ítem SEP para ingresar notas que son
"pendientes", de 3 tipos — Al inicio de obra, A la recepción de obras, Al momento de pago — pudiendo
existir los tres en un mismo proyecto; clasificadas por tipo de pendiente (como las observaciones lo
están por ítem).

**Implementación:** datos en `proyecto["pendientes"]` = lista de `{id, tipo, texto, fecha, por}`;
`TIPOS_PENDIENTE` (main.py, también global de Jinja). Rutas `POST /proyecto/{id}/pendientes/agregar`
(tipo + texto) y `.../pendientes/{pid}/eliminar`; ambas redirigen a `/items?pend_ok=1#pendientes`, que
deja la tarjeta abierta (cerrada por defecto, como las otras secciones). Tarjeta en `proyecto.html`
entre "Agregar observación manual" y "Evaluación del Consultor": resumen con un contador por tipo
visible aun cerrada, formulario (selector de tipo + nota) y lista agrupada por tipo, numerada por
grupo, con "Eliminar" (confirm sin interpolar texto del usuario). **No** son observaciones: no pasan
por Respuestas, ni por la ficha de revisión, ni por el aprendizaje/coherencia. Sin edición in situ (se
elimina y se vuelve a agregar).

**Validado en Chromium real:** cerrada por defecto; agregar 2 de inicio de obra + 1 de recepción + 1 de
pago → contadores y grupos correctos, tarjeta abierta tras agregar; un texto con `<script>` se muestra
como texto; eliminar funciona. Pregunta abierta al usuario: si los pendientes deben salir también en la
ficha impresa.

**Pendientes en la ficha (nov-2026, respuesta del usuario: sí):** `ficha.html` muestra una sección
"Pendientes" al final (después de Evaluación del Consultor), agrupada por tipo en el orden inicio de
obra / recepción / pago, numerada por grupo; no aparece si el proyecto no tiene pendientes. Texto
escapado. Solo en la ficha de Revisión (Modificaciones no tiene Pendientes). Validado con TestClient.

**Corrección de ubicación (nov-2026, el usuario aclaró):** los Pendientes van en la ficha DESPUÉS de las
observaciones y ANTES de la Evaluación del Consultor (es un dato que se sube al SEP), no al final. Se
movió el bloque en `ficha.html`; validado el orden observaciones < pendientes < evaluación.

## Cierre de sesión (nov-2026) — qué se hizo y qué sigue

Hecho y confirmado por el usuario: estado "Retirado"; fix del link roto en Respuestas (con
autosaneo); Modificaciones → Respuestas igual que la Revisión normal (respaldo adjunto, IA, deshacer,
etiquetas por ítem, cierre automático del ítem — causa real era el ancla `#obs-…` del redirect —,
"Benef.:"); extracción automática del presupuesto + aviso de diferencias en Respuestas y Variables;
botón Ficha en Variables; Ficha de Modificaciones con R:/Contra Observación/tachado; tarjeta
"Pendientes" en Revisión Ítem SEP y su sección en la ficha (entre observaciones y Evaluación del
Consultor). Sigue sin probarse con la API real la extracción automática de presupuesto en
Modificaciones. CLAUDE.md se reordenó para volver al límite de tamaño.

## Búsqueda de optimizaciones — 3ª medición (nov-2026)

Pedido: "Busca cualquier tipo de optimización del trabajo, rendimiento o velocidad." Se volvió a
medir con el mismo banco de la auditoría anterior (PostgreSQL 16 local, proyecto de 1,4 MB con 40
documentos y 180 observaciones, + una Modificación con 60 observaciones; Chromium real).

**Servidor: sin nada que corregir.** Las 16 páginas (incluidas las 6 de Modificaciones) responden
en 4-37 ms con 1-3 consultas SQL. Transferencia: Ítems 932 KB de HTML → 79 KB con gzip.

**Único cuello encontrado y corregido — textareas medidos dentro de `<details>` cerrados.** El
ajuste automático de altura al cargar leía `scrollHeight` (proyecto.html, modificacion.html) u
`offsetParent` (modificacion_respuestas.html, código de esta misma tanda de sesiones) de textareas
que están dentro de secciones cerradas. Chromium no calcula el diseño de ese contenido oculto…
salvo que se le pregunte: cada lectura lo obligaba a calcularlo entero. Medido (diseño+estilos+
scripts al cargar): Ítems 118 ms, Respuestas de Modificaciones 61 ms, Modificación 38 ms — contra
3-6 ms con JavaScript desactivado. El problema creció cuando las secciones de Ítems pasaron a
`<details>` cerrados. Fix: `ajustarTextareasVisibles(raiz)` filtra con
`!t.closest('details:not([open])')` (no consulta diseño), y los ocultos se ajustan al abrirse su
`<details>` con un `MutationObserver` sobre el atributo `open` (corre antes del siguiente pintado,
a diferencia del evento `toggle`, así no se ve el salto de altura); el listener de `input` pasó a
ser uno delegado en `document`. Resultado: 7 / 4 / 6 ms; carga total de Ítems 219→129 ms,
Modificación 72→40, Respuestas de Modificaciones 106→36. `respuestas.html` (Revisión) no tenía el
problema (usa `hidden`, 5 ms) y no se tocó.

**Validación:** alturas de los 473 textareas de 5 páginas, con todo abierto, idénticas a las de
antes del cambio (0 diferencias); clic real en un ítem → alturas correctas en el mismo cuadro;
escribir hace crecer el textarea; cerrar/reabrir conserva; 0 errores JS; `test_menu_estado_glass.py`
y `test_details_cerrados.py` OK. Medido solo en Chromium (el arreglo usa solo DOM estándar).

**Medido y descartado (ganancia chica o riesgo que no compensa):**
- `disenador_riego_v135.html` pesa 4,5 MB (3,0 MB con gzip, ~200 ms de CPU por descarga completa);
  el ETag de StaticFiles depende de la fecha del archivo, así que tras cada deploy se vuelve a bajar
  entero una vez. Solo afecta al abrir el Diseñador después de un deploy.
- `_restaurar_archivos_necesarios()` recibe TODOS los documentos del proyecto aunque la operación
  sea de un solo ítem: la primera acción de IA tras un deploy restaura desde Postgres todos los
  planos/escaneados del proyecto. Es una vez por proyecto y deploy; filtrar por ítem toca 9 llamadas
  con criterios distintos.
- Subida múltiple/ZIP procesa archivo por archivo (guardar en BD + extraer texto); el tiempo lo
  domina la subida desde el computador del usuario.
- uvicorn sin uvloop/httptools: irrelevante a esta escala.
- El lote de ítems es secuencial A PROPÓSITO (invalidación cruzada): no se paraleliza.

**Propuesto al usuario, sin implementar:** pasar el análisis de ítems de Modificaciones a segundo
plano (hoy es síncrono: la página queda esperando todo el análisis y depende del timeout del proxy).

**Decisión del usuario (nov-2026):** NO pasar a segundo plano el análisis de ítems de Modificaciones —
el modo síncrono no le ha dado problemas y no trabaja en la app mientras se analiza. No volver a
proponerlo salvo que reporte un problema (ej. timeout del proxy).

## Inicio agrupado por concurso (nov-2026)

**Pedido:** al empezar a revisar un segundo concurso, que "Proyectos asignados" agrupe por concurso,
con numeración por concurso, un resumen total con numeración correlativa (cuántos proyectos se han
revisado en total), y todo desplegable para ahorrar espacio vertical.

**Implementación:** `_agrupar_dashboard_por_concurso()` + `_conteo_estados()` en `main.py` (sin
consultas nuevas ni campos fuera de `CAMPOS_LISTADO`); `dashboard.html`: línea "Total: N proyectos en
K concursos" con el conteo por estado, y un `<details class="card concurso-grupo">` por concurso
(resumen: "Concurso X · N proyectos" + conteo por estado, visible aun cerrado). Cada tabla lleva "N°"
(antigüedad dentro del concurso) y "Total" (correlativo general, el `numero` de antes), ambos con
`title`. Concursos ordenados del que tiene el proyecto más recién creado al más antiguo; abierto por
defecto solo el primero; lo que el revisor abre o cierra se recuerda en `localStorage`
(`cnr_concursos_abiertos`). El buscador por código abre el concurso de la fila si estaba cerrado.
Celdas más angostas (`.concurso-grupo th/td`) para que la columna extra no saque el botón de eliminar
fuera de la tarjeta. El modal "Resumen de proyectos"/Excel ya era por concurso y no se tocó.

**Validado en Chromium:** numeración por concurso y total correcta (3-2-1 / 8-7-6 y 5..1), modificación
excluida, primero abierto y segundo cerrado, recuerda el estado tras recargar, búsqueda parcial abre el
concurso cerrado y la exacta entra al proyecto, sin desborde horizontal a 1280 px con nombres largos,
0 errores JS. Interpretación a confirmar con el usuario: el "resumen total con numeración correlativa"
se resolvió como línea de total + columna "Total", no como una lista aparte de todos los proyectos.

## Ajuste a lo anterior: quitar la columna "Total" del Inicio agrupado (nov-2026)

El usuario pidió sacar la columna "Total" (numeración correlativa general) de las tablas por
concurso: no era necesaria y, al sumarse a "N°", dejaba muy angostas las demás columnas —
"Nombre del proyecto" quedaba partido en 8-10 líneas. Se quitó la columna y el campo
`numero`/`numero_por_id` que la alimentaba en `dashboard()` (main.py) — ya no se usa en ningún
lado del template, se eliminó en vez de dejarlo muerto. Se restauró `min-width:930px` de la tabla
(antes 880px, un ajuste de la tanda anterior que ya no corresponde con una columna menos — vuelve
a ser exactamente el ancho que tenía la tabla única antes de agrupar por concurso) y se quitó la
regla CSS que angostaba el padding de celdas (ya no hacía falta sin la columna extra). La línea de
total general ("Total: N proyectos en K concursos...") arriba de los desplegables se mantiene — ahí
sí es el resumen correlativo que pidió el usuario originalmente.

Validado en Chromium: tabla sin desborde horizontal a 1280px, columna "Nombre del proyecto" con el
mismo max-width:220px que tenía la versión original (antes de toda esta tanda), 0 errores JS.
`test_menu_estado_glass.py` sigue OK.

## Modificaciones: mismo agrupamiento por concurso + informe de totales (nov-2026)

**Pedido:** "En Modificaciones aplica mismo criterio de agrupamiento y agrega el informe de totales
como en revisión de proyectos."

**Implementación:** `modificaciones_dashboard()` ahora pasa `concursos` (reusa
`_agrupar_dashboard_por_concurso`, genérica — ya servía para proyectos), `conteo_total`
(`_conteo_estados`) y `resumen_por_concurso` (`_agrupar_proyectos_por_concurso`, también genérica).
`modificaciones_dashboard.html` reescrito con el mismo patrón que `dashboard.html` de esta misma
tanda de sesiones: línea de total arriba, un `<details class="concurso-grupo">` por concurso (sin
columna "Total" — se aplicó directo la corrección que el usuario pidió para Inicio, no hubo que
repetir el ida y vuelta), y el modal "Resumen de modificaciones" con Imprimir/Descargar Excel.
`localStorage` separado (`cnr_concursos_abiertos_mod`) para no mezclar el estado abierto/cerrado
con el de Inicio, aunque un mismo concurso tenga proyectos y modificaciones a la vez.

**Nuevo:** `_generar_excel_resumen_proyectos()` recibe un `titulo` opcional (antes fijo "Resumen de
proyectos..."); ruta `GET /resumen-modificaciones.xlsx` (mismo generador, título "Resumen de
modificaciones — Revisor CNR", agrupado solo sobre `tipo == "modificacion"`).

**Validado:** TestClient (agrupamiento, conteo total, botón Excel, descarga 200) + Chromium real
(concurso más reciente abierto, modal se abre con el resumen por concurso, 0 errores JS) + Excel
descargado con openpyxl (título correcto, filas por concurso/estado). `test_menu_estado_glass.py`
sigue OK.

## Diseño de Invernadero: v31 → v44, nueva tipología Túnel + criterios de revisión (nov-2026)

**Pedido del usuario:** "Actualiza la app de Diseño de invernadero a la versión 44... Revisa los
cambios al incluir el tipo de invernadero Túnel, pueden haber aspectos interesantes que incluir
en la revisión de este tipo de estructuras en la app de revisión." Adjuntó `Diseno_Invernadero_v44.html`.

**Cambio principal de la app (v31→v44):** agrega una segunda tipología completa, TÚNEL (arcos de
tubo metálico), seleccionable en el Paso 1 junto a la ya existente CAPILLA — cada panel muestra
solo lo que corresponde al tipo elegido (`body.tipo-tunel`/`tipo-capilla`). Túnel trae su propio
motor: geometría del arco (flecha, relación altura-luz r, desarrollo), cargas de viento por el
procedimiento direccional de techos arqueados (no el Anexo A simplificado de capilla), sismo
NCh433 (nuevo — capilla no lo pide), verificación del arco por NCh427/1:2016 (esbeltez, espesor
de diseño 0,93×nominal) y de la soldadura tubo-placa por NCh427/2:2019, y cimentación con poyo de
hormigón + anclajes según NCh430.Of2008/ACI 318-05. Reemplazo de archivo: `static/
invernadero_diseno_v31.html` → `static/invernadero_diseno_v44.html` (`git mv` + contenido nuevo,
mismo patrón que v30→v31); `templates/_apps_menu.html` y `CLAUDE.md` actualizados.

**Aspectos "interesantes" encontrados para la revisión (lo que pidió el usuario), volcados a
`normativa/Invernaderos_Criterios.txt`:**
- El Instructivo CNR 3.377/2025 describe la tipología CAPILLA con sus controles geométricos
  propios; TÚNEL no tiene controles geométricos del Instructivo, solo normas estructurales
  generales — hay que identificar el tipo ANTES de aplicar los controles (no observar "pendiente
  de techo" ausente en un túnel, ni "sismo" ausente en una capilla).
- Corrección de un dato impreciso del criterio anterior: la pendiente de techo de capilla no es
  "30-45 %" (así estaba, sin fuente clara) sino **30° a 60° de ÁNGULO** — confirmado leyendo el
  control exacto en el código de la app (`ctrl` en `recalc()`).
- Tres controles del Instructivo que el criterio anterior NO mencionaba, también confirmados en
  el código de la app: separación entre cerchas ≤1,20 m; ventilación ≥1 ventana por lado (ambas
  dimensiones ≥1,0×0,7 m); abertura total (puertas+ventanas) ≥30 % del área de muros y techo.
- Túnel: si la relación altura-luz del arco supera 0,6, NCh432:2025 no entrega coeficientes de
  presión — exige justificación propia, igual criterio que ya existía para Kzt>1,0.
- Verificación sísmica (NCh433) es obligatoria SOLO en túnel (capilla no la pide) — su ausencia en
  un túnel es observable.
- LÍMITES declarados por la propia app para túnel (sección "Alcances y límites" de su manual): el
  arco se analiza aislado (sin frontones ni cubierta), NO verifica el revestimiento ni el espesor
  de la placa base, y el catálogo de tubos es provisional — si el expediente se apoya solo en esta
  app, esos tres puntos quedan abiertos y ameritan observación si no vienen respaldados aparte.

**Restricción de tamaño:** `cargar_normativa()` trunca cada archivo de `normativa/*.txt` a 5.000
caracteres — la primera versión reescrita (con ambas tipologías completas) quedó en 7.340; se
compactó a 4.957 sin perder ningún criterio, solo acortando redacción.

**Validado:** sintaxis JS del archivo nuevo OK (`new Function()` sobre el script embebido);
Chromium real — recorrido completo de las 7 pestañas en modo Túnel y en modo Capilla sin errores
de consola, cambio de tipo con el selector, informe de Túnel se arma con datos de prueba; `main.py`
sirve `/static/invernadero_diseno_v44.html` (200) y ya no existe `v31` (404); el menú "Apps" de
`proyecto.html` apunta a la v44; `cargar_normativa()` carga el criterio completo, sin truncar, y
menciona "TÚNEL". `test_menu_estado_glass.py` sigue OK. No se probó un análisis real con la API
(clave de prueba) — falta que el usuario pruebe la revisión de un invernadero tipo Túnel real.

**Confirmado por el usuario en producción (nov-2026):** "ok, probado y funcionando" — Diseño de
Invernadero v44 con la tipología Túnel y el criterio de revisión actualizado, validados en la app real.

## Fix: "Revisar todos" dejaba fuera ítems con un solo documento escaneado/plano (nov-2026)

**Reporte del usuario:** usó el botón "Revisar todos" en un proyecto; quedaron 2 ítems sin revisar
("Identificación del área de riego" y "Declaración No Contribuyente IVA", ambos con 1 documento).
Al volver a apretar el mismo botón esperando que tomara esos 2, el desplegable de ítems se cerró y
no revisó nada.

**Causa:** `_doc_disponible_analisis()` decide si un documento está disponible así: si tiene texto
extraído (`texto_len>0`) es `True` de inmediato; si no (escaneado, o un tipo de
`TIPOS_SIEMPRE_VISION` como planos — que van a visión SIEMPRE aunque tengan texto), depende del
campo `archivo_presente` que el propio documento debe traer ya calculado. Ese campo NO se guarda en
la base — se calculaba solo dentro de `pagina_items()` (la pestaña Revisión Ítem SEP), mutando en
memoria la lista de documentos antes de usarla. `revisar_todos_items()` (la ruta del botón) leía un
`proyecto` recién salido de `db.get_proyecto()`, SIN pasar por ese cálculo — `archivo_presente`
quedaba ausente, `bool(None)` es `False`, y `_items_con_documentos()` contaba 0 documentos
disponibles para cualquier ítem cuyo único respaldo fuera un escaneado o un plano. El ítem quedaba
totalmente fuera del lote desde el primer clic (nunca se intentó, no quedó en `items_error`), igual
que mostró el reporte. En el segundo clic, el mismo cálculo seguía dando 0 pendientes →
`revisar_todos_items()` redirige a `?lote_vacio=1` sin lanzar nada, y la página recarga con la
grilla de ítems cerrada (sin `item_ok`/`lote` activo) — de ahí "se cerró el desplegable y no
revisó".

**Fix:** se extrajo el cálculo a `_marcar_archivo_presente(proyecto_id, documentos)` (función
compartida, async, muta `necesita_archivo`/`archivo_presente` en cada doc) y se llama en los DOS
lugares que antes podían quedar desincronizados: `pagina_items()` (ya lo hacía inline, ahora
reusa la función) y, el fix real, al principio de `revisar_todos_items()`, antes de calcular
`_items_con_documentos()`.

**Validado con TestClient** (modo JSON local, sin API real): reproducido el bug exacto con un
ítem cuyo único documento es un PDF escaneado (`texto_len=0`, `__PDF_ESCANEADO__`) — confirmado
que sin el fix `archivo_presente` queda ausente y el ítem no entra al lote; con el fix, "Revisar
todos" SÍ lo incluye y queda marcado como revisado en una sola pasada (análisis simulado). También
confirmado que, una vez que de verdad no queda nada pendiente, el redirect a `lote_vacio=1` sigue
siendo el comportamiento correcto (no es el bug). `test_menu_estado_glass.py` y
`test_details_cerrados.py` siguen OK.

## Ficha de Revisión: solo el párrafo de propuesta, no el análisis (nov-2026)

**Pedido:** "Al aprobar una observación sugerida por la IA, y que esta pase a la Ficha de
revisión, necesito que solo pase el segundo párrafo, la observación redactada, no la
fundamentación, esa queda en la revisión por ítem como respaldo posterior. Algo así ya se hace en
la etapa de Respuestas."

**Contexto:** el prompt principal (`REDACCIÓN DEL CAMPO "texto"`, analyzer.py ~L363) ya pide a la
IA dos párrafos separados por línea en blanco: 1° ANÁLISIS (sustento técnico, para que el revisor
lo entienda y contraste — "el revisor lo recorta a mano antes de subir la observación al SEP") y
2° PROPUESTA DE OBSERVACIÓN (breve, "el párrafo que efectivamente se sube al SEP"). Ya existía
`_propuesta_de_texto()` (analyzer.py) y el filtro Jinja `|propuesta` que la usa — pero solo estaba
aplicado en Modificaciones (`modificacion_ficha.html`, `modificacion_respuestas.html`), no en la
Ficha de la Revisión normal (`ficha.html`), que mostraba el texto completo (ambos párrafos).

**Fix:** una línea en `ficha.html` — `{{ obs.texto }}` → `{{ obs.texto | propuesta }}` en el
render de cada observación aprobada. `_propuesta_de_texto()` devuelve el texto completo tal cual
si no tiene el formato de dos párrafos (observaciones agregadas a mano, notas legado), así que no
hay riesgo de cortar algo que no corresponde.

**Fuera de alcance (no pedido):** `respuestas.html` (Revisión normal) sigue mostrando el texto
completo de la observación — el revisor SÍ necesita ver el análisis ahí, mientras evalúa si la
respuesta del consultor resuelve el punto.

**Validado con TestClient:** observación con dos párrafos → la ficha muestra solo el 2°, el 1°
(análisis) no aparece; observación de un solo párrafo (agregada a mano) → se muestra completa, sin
cambios. `test_ficha_no_partir.py` (regresión existente) sigue OK.

## Círculo verde "Realizado" en las tarjetas de ítem (nov-2026)

**Pedido:** "Podrías poner un discreto círculo en verde con un tiket de 'realizado' en los ítems,
una vez que todas las observaciones de ese ítem estén resueltas (aprobadas o descartadas)... si no
tiene eso, se entiende está con observaciones pendientes de revisarse."

**Implementación:** en `pagina_items()` (main.py), nuevo cálculo `pendientes_por_item` (cuenta por
`item` las observaciones con `estado=="pendiente"`, recorriendo `proyecto["observaciones"]` una sola
vez) y campo `item.ok = bool(items_revisados.get(item_key)) and not pendientes_por_item.get(item_key)`
agregado a cada entrada de `items_info`. `"ok"` es `True` tanto si el ítem no tuvo ninguna
observación (revisión limpia) como si las tuvo y todas quedaron aprobadas/descartadas (incluye el
auto-descarte por invalidación cruzada, que también usa `estado="descartada"`) — un ítem nunca
revisado nunca es `"ok"`. En `proyecto.html`, un SVG pequeño (círculo + check, `stroke="var(--green)"`,
15×15) junto al nombre del ítem, solo si `item.ok`; tooltip en `title` ("Realizado — sin
observaciones pendientes de este ítem"), sin texto visible (minimalismo UI). Es ADICIONAL al badge
"N obs" de siempre (ese sigue contando lo que encontró el último análisis, sin importar su estado
actual). Solo en Revisión normal — Modificaciones usa una estructura de ítems distinta (no
`item-card`/`items_revisados`), no se tocó.

**Validado con TestClient** (4 casos en un mismo proyecto): ítem nunca revisado → sin círculo; ítem
revisado con 1 observación pendiente → sin círculo; ítem revisado sin ninguna observación → círculo;
ítem revisado con observaciones aprobada+descartada (ninguna pendiente) → círculo. Confirmado en
Chromium (captura de pantalla) que se ve discreto junto al nombre, sin empujar el badge "N obs".
`test_menu_estado_glass.py` y `test_details_cerrados.py` siguen OK.

## Corrección a lo anterior: el círculo verde va en "Observaciones", no en la grilla de ítems (nov-2026)

El usuario aclaró: "no, pero yo hablaba de los ítems donde se despliegan las observaciones, no
donde lo pusiste" — el círculo verde "Realizado" no iba en las tarjetas de la grilla superior
("Revisión por ítems del SEP"), sino en el encabezado de cada ítem dentro de la sección
"Observaciones" (el `<details id="item-{{ grupo.key }}">` de `bloque_observaciones()`, donde se
despliegan las observaciones agrupadas por ítem).

**Revertido:** el campo `item.ok`/`pendientes_por_item` que se había agregado a `items_info` en
`pagina_items()` (main.py) y el SVG en la tarjeta de la grilla (`proyecto.html`) — quedaban sin uso.

**Implementado en el lugar correcto:** dentro de `bloque_observaciones()` (macro de
`proyecto.html`), por cada `grupo` se calcula inline `sin_pendientes = grupo.obs |
selectattr('estado','equalto','pendiente') | list | length == 0` — no necesitó cambios en
main.py, `grupo.obs` ya trae TODAS las observaciones del ítem (aprobada/descartada/pendiente,
`prin_item` las incluye todas salvo severidad informativa). Mismo SVG (círculo+check verde,
`title` como tooltip) junto al nombre del ítem en el `<summary>`.

**Validado con TestClient + Chromium:** grupo con una observación pendiente → sin círculo; grupo
con aprobada+descartada (ninguna pendiente) → círculo, visible junto al nombre antes del contador
"N observaciones". `test_menu_estado_glass.py` y `test_details_cerrados.py` siguen OK.

## Fix: parpadeo/salto al aprobar, descartar o dejar pendiente una observación (nov-2026)

**Reporte del usuario:** "Cada vez que se aprueba, rechaza o se deja pendiente una observación,
dándole clic a los respectivos botones, la app parpadea, se va al principio de la página y
regresa a donde estaba y se abre el ítem desplegable 'Revisión por ítems del SEP'."

**Causa (dos efectos combinados):**
1. El redirect de `actualizar_observacion()`/`eliminar_observacion()` terminaba en
   `?item_ok={item_key}#item-{item_key}`. El restaurador de scroll global de `base.html`
   (`sessionStorage.setItem('cnr_scroll', ...)` en cada submit, `window.scrollTo(...)` en
   `load`) YA corría en estos formularios — pero el navegador también salta solo al elemento del
   `#ancla` de la URL, en un momento no sincronizado con ese JS. Las dos correcciones de scroll
   compitiendo (uno al origen/ancla, el otro a la posición guardada) producían el parpadeo: salta
   a la posición del ítem, el JS lo regresa a donde estaba, visualmente "va al principio y
   regresa".
2. `item_ok` alimenta `hay_item_activo` (`proyecto.html`), que controla si la grilla "Revisión por
   ítems del SEP" se abre sola — pensado para cuando se ACABA DE ANALIZAR un ítem, no para
   aprobar/descartar una observación que ya estaba a la vista. Por eso se abría de más.

**Fix:** nuevo parámetro de redirect `obs_ok` (en vez de `item_ok`), SIN `#ancla`, para estas dos
rutas. En `proyecto.html`, `obs_ok` solo controla qué `<details>` de Observaciones/Notas queda
abierto (`bloque_observaciones(..., item_ok or obs_ok, ...)`) — NO participa de
`hay_item_activo`, así que la grilla superior ya no se abre por esta acción. Sin ancla, el
restaurador de scroll de `base.html` queda como única fuente de verdad para la posición. Mismo
criterio que ya se usó esta sesión para el caso análogo de Modificaciones (el ancla `#obs-…`
reabriendo el `<details>` equivocado).

**Fuera de alcance (no pedido):** `agregar_observacion_manual()` y `derivar-item` conservan
`item_ok` + ancla — ahí sí corresponde reabrir la grilla (se acaba de trabajar ese ítem a mano).

**Validado:** TestClient confirma el redirect sin ancla, con `obs_ok`, la grilla superior sin
`open` y el grupo de Observaciones correcto con `open`, para aprobar/descartar/eliminar. En
Chromium real: `scrollY` medido en cada cuadro durante el clic — se mantuvo exactamente en 426px
en todo momento (nunca bajó a 0), confirmando que no hay salto visible; la grilla quedó cerrada.
`test_menu_estado_glass.py` y `test_details_cerrados.py` siguen OK.

## Presupuesto en UF (Revisión normal) — conversión automática con la UF de apertura del concurso (nov-2026)

**Pedido:** "necesito que el presupuesto muestre el total en UF, en el presupuesto inicial debe ir
transformado de manera automática con la UF según el día que señalan las bases, el primer día del
mes de apertura del concurso. Así en pestaña [Presupuesto], agregar al lado del total, el total en
UF y que ese mismo valor se pueda usar en el resumen o vice versa."

**Decisiones acordadas con el usuario (3 preguntas antes de implementar):**
1. **Alcance:** solo Revisión normal (NO Modificaciones — ahí el concepto de costo en UF ya existe
   por separado, en Variables de Concurso/Resumen, con su propia mecánica, y no se tocó).
2. **Fecha de apertura:** campo nuevo en Admin Concursos (una vez por concurso, no por proyecto).
3. **Valor de la UF:** NO se consulta ninguna API externa — en este entorno de desarrollo el proxy
   de salida rechaza hosts no autorizados (probado con mindicador.cl, `connect_rejected`), y para
   un dato financiero que alimenta la bonificación es mejor que el revisor lo escriba a mano
   (lo consulta en sii.cl u otra fuente oficial) que depender de un tercero no verificado.

**Implementación:**
- `Concurso`: dos campos nuevos, editables en `/admin/concursos/{id}` junto al nombre/bases —
  `fecha_apertura` (`<input type="date">`) y `valor_uf_apertura` (texto, notación chilena, igual
  que el resto de los montos de la app). Se guardan una sola vez por concurso.
- `_uf_apertura_concurso(proyecto, total_inicial_clp)` (main.py): ubica el concurso del proyecto
  (`_extraer_concurso_id`), lee esos dos campos y calcula `total_inicial_clp / valor_uf` — `None`
  si falta cualquiera de los dos datos o el presupuesto inicial. Nuevo filtro Jinja `|uf` (`_fmt_uf`,
  notación chilena con 2 decimales, mismo formato en que ya se escribe `costo_total_uf` en Resumen).
- `templates/presupuesto.html`: junto al monto del "Presupuesto inicial" ($), una línea
  "≈ N UF" (con `title` mostrando la UF y fecha usadas) + botón "Usar en Resumen"; sin UF
  configurada, un aviso con link a Admin Concursos (solo visible para admin, mismo patrón que el
  aviso de "sin bases cargadas" en `proyecto.html`).
- `POST /proyecto/{id}/presupuesto/usar-uf-resumen` (nuevo): escribe el valor calculado en
  `proyecto["resumen"]["costo_total_uf"]` (el campo "Costo total (UF)" que YA EXISTÍA en Resumen,
  usado más abajo en la misma página de Presupuesto para armar la nota de modificación del SEP) —
  es una escritura puntual, no un vínculo permanente: si el revisor edita el campo después a mano
  en Resumen, ese valor manda ahí. Esto cierra el "se pueda usar en el resumen o vice versa": la
  sección inferior de la página (preexistente) ya leía `resumen.costo_total_uf`/`costo_total_final_uf`
  para la nota del SEP — ahora ese campo puede poblarse con un clic en vez de a mano o por estimación
  de la IA.

**Validado con TestClient + Chromium:** `_fmt_uf`/`numero_desde_texto` dan ida y vuelta correcta;
sin UF configurada en el concurso aparece el aviso (con link solo para admin, confirmado que un
usuario con rol "revisor" no lo ve); con UF configurada ($38.456.780 ÷ UF 38.456,78 = exactamente
1.000,00 UF) se muestra el valor y el botón; al presionarlo, `resumen.costo_total_uf` queda
guardado y la sección inferior de la misma página ya lo refleja; banner de confirmación tras el
redirect. Capturas de pantalla del resultado y del formulario de Admin Concursos.
`test_menu_estado_glass.py` y `test_details_cerrados.py` siguen OK.

## Ajuste a lo anterior: UF en la misma fila, sin símbolo de aproximación (nov-2026)

El usuario corrigió dos cosas del total en UF de Presupuesto: (1) el valor y el botón quedaban
apilados DEBAJO del monto en pesos, agregando altura a la tarjeta — contra la regla de
minimalismo vertical de la app; (2) el símbolo "≈" no correspondía, porque no es una
aproximación: es la conversión exacta con la UF declarada.

**Fix:** "Presupuesto inicial (UF)" pasó a ser un `.ppto-resumen-item` MÁS, hermano del de pesos
dentro del mismo `.ppto-resumen-card` (que ya es `display:flex`) — mismo patrón que "Última
versión"/"Diferencia", en vez de anidado dentro del primer ítem. El botón "Usar en Resumen" queda
en la misma línea que el valor UF (flex, `align-items:center`), sin salto de línea. Se quitó el
"≈"; ahora dice solo "1.000,00 UF". El aviso de "sin UF configurada" sigue el mismo patrón (ítem
hermano, sin texto extra que agregue alto).

**Validado:** en Chromium, a 1000px y 700px de ancho, los dos ítems ("Presupuesto inicial" y
"Presupuesto inicial (UF)") quedan al mismo `top` (misma fila) y la tarjeta mide 79px de alto,
igual que antes de agregar el total en UF. Capturas con y sin UF configurada.
`test_menu_estado_glass.py` y `test_details_cerrados.py` siguen OK.

## Confirmado funcionando por el usuario, cerrado hasta nov-2026

Movido acá desde CLAUDE.md por el límite de tamaño — queda cerrado, no tocar sin que el usuario
lo pida de nuevo: Modificaciones con la misma mecánica que la Revisión (Respuestas, Ficha, aviso
de presupuesto, botón Ficha en Variables); tarjeta "Pendientes" en Revisión Ítem SEP; Inicio Y
Modificaciones agrupados por concurso en `<details>` + modal "Resumen"/Excel; Diseño de
Invernadero v31→v44 con tipología Túnel + criterio de revisión actualizado; círculo verde
"Realizado" en el `<details>` de cada ítem dentro de Observaciones (cuando ninguna de sus
observaciones queda "pendiente").

## Campo "Características obras": datos técnicos en prosa, no descripción genérica (nov-2026)

El usuario reportó que este campo (sección "Características de obras" del Resumen, se transcribe
al SEP) debía contener las características técnicas del proyecto en una frase — tipo de riego y
superficie, bomba (marca/modelo/potencia), FV (kW/N° paneles), invernadero (tipo/m²), acumulador
(marca/m³), etc. — y la instrucción de `resumen_ia` en `analyzer.py` (RESUMEN_SECCIONES, campo
`caracteristicas_obras_resumen`) pedía justo lo contrario: una prosa general del proyecto SIN esos
datos (asumía que iban en los campos separados de al lado — Volumen embalsado, FV KWp, etc.). Se
reescribió la instrucción para pedir esos datos en prosa, con el ejemplo exacto del usuario como
modelo ("Sistema de riego por goteo para 0.25 ha, con electrobomba Pedrollo PKm 75 1HP,
generación fotovoltaica de 1.5 KW con 4 paneles, Invernadero tipo túnel de 60 m² y acumulador
Scall de 100 m³").

**Ajuste de tope (misma sesión):** el usuario reportó que el texto se cortaba a mitad de palabra
("texto y mas tex..."). El tope de 300 caracteres (`RESUMEN_MAXLEN`, fijado jul-2026 para que la
sección no se corriera a una 3ª hoja del informe) no alcanzaba con el nuevo contenido más denso.
El usuario confirmó que 300 era un límite propio de la app (el SEP acepta más) puesto por espacio
en la hoja 2 del informe — y propuso compensar restando líneas a "Notas" (misma hoja). Se subió
el tope a 400 y se bajaron las líneas de Notas en `informe_resumen.html` de 26 a 24 (el campo ya
fuerza salto de página propio con `.salto-pagina`, así que comparte hoja solo con Notas, no con
el resto del informe). El corte real (`_limitar_texto`, cuando igual se excede el tope) ya cortaba
en límite de palabra/oración, nunca a mitad de palabra — con más margen debería darse mucho menos.

## Anti-doble-cobro: llamadas a la IA repetidas por una reconexión con Railway (nov-2026)

El usuario reportó un gasto de >US$1 en Claude Console por "un solo mensaje" en Debate con la IA.
Investigando con los números reales de Console (desglose de tokens de dos solicitudes 3 minutos
aparte, ambas `claude-sonnet-4-6`), se confirmó que eran la MISMA pregunta — la segunda llamada
leía de caché casi todo lo que la primera acababa de escribir. Causa: la app había tenido una
falla de carga al abrirse ese día (ver sección Railway más abajo) — el navegador o el proxy de
Railway reintentó la petición del chat tras una desconexión breve que el usuario no llegó a ver;
la primera copia terminó y se cobró en la API aunque el usuario nunca vio esa respuesta, y al
reenviar el mismo mensaje se pagó una segunda vez por lo mismo.

**Fix en el chat** (`_manejar_chat`, main.py): si el último turno de `historial` para ese ítem es
exactamente el mismo texto de `mensaje`, con respuesta de la IA ya guardada hace menos de 3
minutos, se reusa esa respuesta — no se vuelve a llamar a `chatear_item`.

**Replicado a las otras 3 llamadas síncronas a la IA** (a pedido explícito del usuario, mismo
riesgo con la conexión de Railway fallando intermitente): "Evaluar respuesta" de subsanación
(individual), "Evaluar respuestas" por ítem completo (evaluación conjunta), y "Consulta al
expediente". Las dos de Subsanación no guardan nada hasta que el revisor decide algo después, así
que se agregó una caché efímera NUEVA en memoria del proceso, `_CACHE_ANTIDUP` (TTL 180s, clave =
tupla con los identificadores + el texto de entrada) — vive solo en memoria, un reinicio la vacía,
aceptable porque el peor caso es volver a pagar una llamada vieja, no el problema que previene
(duplicados segundos/minutos después). "Consulta al expediente" sí persiste cada consulta en
`proyecto["consultas"]`, así que reusa ese historial igual que el chat, sin caché nueva.

**"Revisar ítem" ya estaba protegido**, sin tocarlo hoy: corre en segundo plano
(`_analizar_item_fondo`) y antes de lanzar la tarea revisa si el ítem ya figura en
`items_en_progreso` — un doble clic o un reintento de red no relanza nada, la tarea original sigue
sola. Este diseño es de una sesión anterior (para evitar pantallas en blanco con Presupuesto/
Planos), y de paso ya prevenía el doble cobro ahí.

**Replicado también a Modificaciones** (a pedido del usuario, misma sesión): "Evaluar respuesta"
de subsanación (`evaluar_respuesta_ia_modificacion`) y "Generar Justificación" del Resumen
(`generar_justificacion_modificacion_ruta`), ambas con el mismo `_CACHE_ANTIDUP`. Modificaciones
no tiene "Debate con la IA" ni "Consulta al expediente", así que no hay más rutas equivalentes
que cubrir ahí.

**Falla de rigurosidad detectada en el mismo chat, mismo día:** el usuario debatió una
observación de "Diseño y cálculos hidráulicos" porque un dato le pareció raro — tenía razón, era
inventado; la IA dio otro dato en el chat, y ese TAMBIÉN estaba mal: correspondía al OTRO sistema
de riego del proyecto (el proyecto tiene Goteo y Carrete, descritos uno tras otro en el MISMO PDF
de 19 páginas). Dos causas, ambas corregidas:
1. **`_chatear_grupo` truncaba a un tope fijo de 25.000 caracteres para TODOS los ítems**, muy por
   debajo del tope de 120.000 que usa el análisis completo para ítems densos en datos
   (`MAX_CHARS_POR_ITEM`: Diseño hidráulico, Presupuesto, Planos, etc.) — el chat podía truncar
   justo la sección del segundo sistema que el análisis original sí alcanzaba a ver completa.
   Fix: `chatear_item` ahora pasa `MAX_CHARS_POR_ITEM.get(item_key, 25000)` a `_chatear_grupo`
   (nuevo parámetro `max_chars_total`, antes hardcodeado).
2. **El checklist de "Diseño y cálculos hidráulicos" no advertía sobre proyectos con más de un
   sistema de riego** en un mismo documento — se agregó un párrafo explícito exigiendo identificar
   a qué sistema corresponde cada dato antes de citarlo, y nunca usar el valor de un sistema para
   otro aunque el dato buscado no aparezca para el sistema correcto.

**Notas manuales en Revisión Ítem SEP (nov-2026):** el usuario pidió poder agregar notas a mano
en la revisión por ítem — hoy solo las generaba la IA. El formulario "+ Agregar observación
manual" (`_form_obs_manual`, proyecto.html) ya soportaba severidad "Informativa", pero solo se
renderizaba en las secciones "Observaciones" (`bloque_observaciones`) y "Cumple con la normativa"
(`bloque_cumplimiento`) — nunca en "Notas para el revisor" (`bloque_notas`), que agrupa por
severidad (no por ítem) las observaciones informativas aparte. Un ítem con solo notas y ninguna
observación mayor/menor no aparecía en las otras dos secciones, así que no tenía dónde agregar
una nota más. Fix: se agregó el mismo formulario dentro de `bloque_notas`, con un nuevo parámetro
`default_severidad` (default `'mayor'`, se le pasa `'informativa'` desde ahí) que preselecciona
la severidad y cambia la etiqueta del `<summary>` a "+ Agregar nota manual" para que quede claro.
Nada nuevo en el backend — `agregar_observacion_manual` ya soportaba este caso, el campo
severidad=informativa ya la hace aparecer agrupada como nota en el siguiente render. Modificaciones
no tenía este problema: ahí observaciones y notas van juntas en una sola sección con un único
formulario, no separadas como en la Revisión normal.

**Ajuste inmediato, mismo tema:** el usuario probó y seguía pudiendo elegir Mayor/Menor en el
selector de severidad del formulario agregado dentro de la tarjeta de Notas — si elegía otra cosa
que Informativa ahí, la entrada subía a Observaciones en vez de quedarse en Notas, justo lo que
pidió evitar ("si agrego una NOTA en la tarjeta de Notas, no debe subir a observaciones"). Fix:
nuevo parámetro `severidad_fija` en `_form_obs_manual` — cuando es `true` (pasado solo desde
`bloque_notas`), el selector de severidad se reemplaza por un `<input type="hidden">` fijo en
"informativa", sin posibilidad de elegir otra cosa. Se le preguntó si prefería consolidar los 3
formularios "+" por ítem en uno solo con selector de ítem (como el global que ya existe al pie de
la página) y el usuario prefirió mantenerlos — el pedido era solo que el de Notas no "suba" a
Observaciones.

**Segundo ajuste, mismo tema:** el usuario pidió además poder elegir A QUÉ ÍTEM corresponde la
nota (no solo al del grupo donde está el "+") y sacar el selector de categoría (sin uso real para
una nota). Se reemplazó por un macro nuevo y dedicado, `_form_nota_manual(proyecto_id, items_info,
item_key_defecto='')` — sin categoría (fija en "administrativa" vía `<input type="hidden">`), CON
`<select name="item_key">` preseleccionado al ítem del grupo pero editable, mismo patrón de
`action` dinámico por JS que el formulario global de observaciones. Reemplaza por completo al uso
de `_form_obs_manual(..., severidad_fija=true)` dentro de `bloque_notas` (ese parámetro sigue
existiendo en `_form_obs_manual` pero ya no lo usa nadie — se dejó por si hiciera falta de nuevo).
También se usa cuando el proyecto no tiene ninguna nota todavía (sin preselección), caso que antes
no tenía forma de agregar la primera nota del proyecto.

**Segundo bug del mismo botón, mismo día:** tras el fix de `fetchConTope` (ver abajo), el usuario
reportó el botón pegado de nuevo — pero esta vez la respuesta SÍ había llegado rápido. Causa
distinta: cuando la IA acepta corregir la observación (`data.modificado`), el código deshabilita
el formulario A PROPÓSITO y espera una recarga automática de página (`window.location.href`) para
reflejar el cambio — ese camino no pasaba por `fetchConTope` (no es un `fetch`, es una navegación)
y no tenía ningún resguardo si la recarga se colgaba (misma falla de Railway). Fix: a los 8s, si
seguimos en la misma página (la recarga real la habría reemplazado, cancelando el timer), se
reactiva el formulario y aparece un enlace para recargar a mano.

**Bug relacionado, mismo día:** el usuario reportó el botón de "Debate con la IA" pegado en
"Enviando…" 41 minutos después de la última interacción. Causa: `fetch()` no tiene timeout
propio — si la conexión se cuelga (la misma falla intermitente de Railway), el `fetch` nunca
resuelve NI rechaza, así que ni `.then` ni `.catch` se disparan y el botón queda deshabilitado
para siempre. Se agregó `window.fetchConTope(url, opciones, ms)` en `base.html` (disponible en
toda la app vía `AbortController`, cancela a los 90s — bien por sobre los 5-17s que tarda una
respuesta normal — y dispara el `.catch()` existente) y se aplicó en las 4 llamadas AJAX que
sostienen la conexión abierta esperando a la IA: chat de Debate (`proyecto.html`), Evaluar
respuesta individual y por ítem en Revisión (`respuestas.html`), Evaluar respuesta en
Modificaciones (`modificacion_respuestas.html`). "Consulta al expediente" no corre este riesgo —
es un `<form>` normal con recarga de página, no AJAX.

**Pendiente de diagnóstico, no resuelto:** la causa RAÍZ de por qué Railway falla al cargar la app
de forma intermitente (reportado por el usuario esta misma sesión) sigue sin confirmarse — se
descartó código, memoria (lejos del límite de 8GB del plan), caídas del contenedor (logs limpios)
y la red del usuario (funciona todo lo demás). Apunta a algo transitorio en la capa de borde
compartida de Railway (`*.up.railway.app`), que no se puede confirmar ni arreglar desde el código.
El usuario no tiene dominio propio (se evaluó como alternativa y se descartó). Revisar
`https://status.railway.app` la próxima vez que pase, con la hora exacta, y escribir a soporte de
Railway si se repite seguido.


## db.* sin bloquear el event loop + pendiente FV (nov-2026)

El usuario reportó que la app sigue cayéndose/lenta mientras otras apps suyas en Railway no. Causa
hallada: 174 llamadas `db.get_proyecto`/`save_proyecto` (más ~70 de otros `db.*`: concursos,
listados, criterios, etc.) corrían directo dentro de rutas `async def`; psycopg2 es bloqueante y
uvicorn corre un solo proceso/hilo (`railway.toml`, sin `--workers`), así que cada consulta lenta
congelaba toda la app. Fix: transformación por AST (no regex, para no tocar comentarios) a
`(await asyncio.to_thread(db.metodo, args))` en todas las rutas async; helpers síncronos que tocan
la base se llaman por to_thread (`_finalizar_analisis_fondo`, `_registrar_feedback_obs`,
`_aplicar_accion_chat`, `_criterios_enfasis_combinados`, `_uf_apertura_concurso`). El lambda de
`_con_texto`... (ids_con_archivo) ya corría en hilo y se dejó igual. `_pg_lock` (database.py)
serializa el acceso a la conexión. Verificado con smoke test contra PostgreSQL 16 local: login,
crear/eliminar proyectos y modificaciones, subir PDF, todas las pestañas, observaciones/notas,
estados, concursos, UF, 24 peticiones concurrentes, errores de IA (clave falsa) manejados.
Riesgo conocido: entre un get y un save ahora hay un `await`, así que dos peticiones simultáneas
sobre el MISMO proyecto pueden pisarse (ya ocurría con el análisis en segundo plano; con un solo
usuario es improbable). No se agregaron `--workers` (estado en memoria por proceso).
**Pendiente pedido por el usuario:** revisar la metodología de cálculo fotovoltaico del Chequeo.


## Revisión de la metodología fotovoltaica contra la normativa del Drive (nov-2026)

Fuente oficial (Drive CNR, "Instructivos de Tecnificación 2017", ITT-02 §4.5.1, pp. 14-15; Manual
de Tecnificación 2017 §6.2): el proyecto ERNC incluye diseño y memoria, plano de estructura, plano
eléctrico, protecciones e inversor (salvo bomba DC) y un "análisis de generación ... en relación a
la energía total requerida"; se debe usar el Explorador Solar; el diseño genera el 100% de la
energía requerida anualmente o la complementaria; no se aceptan reemplazos de fuente existente.
**%P = ERNC generada anualmente (kWh/año) / energía requerida en la temporada de riego
(kWh/temporada); en ningún caso %P > 1** (numerador anual y denominador de temporada: ambiguo).
NO existen en la norma: HSP, PR, pérdidas por temperatura, cable, día de diseño/mes crítico,
distinción aislado/on-grid ni Ley de Generación Distribuida; tampoco está en el Drive el manual
CNR–Ministerio de Energía. Hallazgos sobre la app: `dimensionamiento_fv` (hbom+hsp) no tiene
respaldo normativo (replica el Diseñador); el tope 100% se evalúa solo en on-grid pero la norma
lo aplica a todos; el checklist de Diseño Fotovoltaico (analyzer.py) cita "ITT-03 4.5.1.1" y la Ley
de GD, cuando es ITT-02 4.5.1/4.5.1.2. `demanda_fv_mensual` sí calza con la norma. Propuesta
(pendiente de decisión del usuario): chequeo principal %P con la generación anual declarada del
Explorador Solar; hbom/hsp/paneles/cable opcionales; corregir la cita del checklist.


## Chequeo Fotovoltaico reescrito con la metodología del Revisor FV (nov-2026)

A pedido del usuario ("usa la metodología de la app fotovoltaica, y siempre ten a la vista que se
descargan los datos .json"). Antes el Chequeo replicaba la cadena del Diseñador de Riego (día de
diseño `hbom`+HSP, N° paneles, serie/paralelo, cable DC, balance con "días de riego al año"): sin
respaldo en el ITT-02 §4.5.1 y con datos que los consultores no declaran. Ahora
(`calculos_riego.verificacion_fv_anual`, mismas fórmulas de `calc()`/`verificar()` de
`static/fotovoltaico_riego_v19.html`): Dem_anual = Σ mes horas/día × kW × (1+adic%) × días del mes
(feb=29); kWp requeridos = Dem_anual / generación específica anual (kWh/kWp·año del Explorador
Solar); cobertura = kWp declarado × GU / Dem; holgura >60% = justificar; paneles×Wp vs kWp (±5%);
recurso 2–9 kWh/kWp·día; más el %P del ITT-02 4.5.1.2 con la generación anual declarada (tope 100%
aplicable; el sobredimensionamiento por equipos comerciales es aceptable, no una falla). No
verifica el modo aislado hora a hora (necesita el perfil horario del Revisor FV).
**Llegó a todos los lugares (regla 10):** (1) `calculos.html` (form + recálculo JS nuevos), (2) los
dos informes de Memoria de Cálculo (`informe_calculo.html`, `informe_calculo_completo.html`),
(3) el análisis IA (`_bloque_verificacion_fv`, prompt de extracción `_extraer_datos_fv`, conceptos
`CONCEPTOS_METODOLOGIA_FV`, checklist del ítem Diseño Fotovoltaico, ahora citando ITT-02), (4) los
.json: `exportar-revisor-fv` (formato de la app FV; los datos nuevos sin campo allí —generación
específica y generación declarada— van bajo la clave propia `revisorCNR`, que el importador de la app
FV ignora) y `exportar_disenador` (conserva `fv-hbom`, `fv-hsp`, etc.). Campos nuevos del Chequeo:
`gu_anual`, `declarado.gen_anual_kwh`; quitados de la pantalla: hbom, hsp, fp, temp, vmp, imp, ct,
einv, vsis, días de riego, sección de cable. **Sin pérdida de datos:** `_fv_preservar_legado`
conserva esos valores en proyectos ya guardados al guardar o re-extraer (siguen yendo al .json del
Diseñador). Verificado con smoke test (PostgreSQL local y JSON local): pantalla, 2 informes,
guardado con preservación, exportaciones, extracción con IA caída. El Excel oficial CNR en que se
basó la app FV no está en el Drive. Pendiente: el modo aislado hora a hora sigue en la app FV.

**Ajuste (mismo día): generación específica derivada.** A pedido del usuario (el consultor siempre
declara capacidad instalada, N° de paneles y Wp): (1) la extracción con IA (`_extraer_datos_fv`) lee
del reporte del Explorador Solar (tabla "Resultados de la generación fotovoltaica") la "Capacidad
instalada" y el "Total anual" en `reporte_explorador`, y `_completar_datos_fv_desde_reporte` hace la
división EN CÓDIGO (no la IA): `gu_anual = total_anual_kwh / capacidad_kw` (con guarda MWh→kWh), y
completa kWp y generación anual declarados si faltan; (2) si `gu_anual` queda vacío pero hay
generación anual y kWp declarados, `verificacion_fv_anual` la deriva (`gu_derivada`) — el Chequeo (JS),
los 2 informes, el análisis IA y el .json (`revisorCNR`) la marcan como "derivada: no es independiente
del consultor" y se omite la comparación trivial generación declarada vs kWp×GU. `guardar`
conserva `reporte_explorador`. Ejemplo real (reporte del usuario, anexo 08): 7,44 kW y 10,74 MWh →
1.443,5 kWh/kWp·año.

**Ajuste (mismo día): la tabla comparativa ya compara demanda y cobertura.** Las filas "Demanda anual
de la bomba" y "Cobertura anual" del Chequeo FV solo se calculaban (columna "declarado" en "—"). Se
agregaron al formulario `declarado.dem_anual_kwh` (energía requerida anual declarada, ITT-02
4.5.1.1) y `declarado.cobertura_pct`; la IA los extrae (`_extraer_datos_fv`), y
`verificacion_fv_anual` los compara contra lo calculado (tolerancia 15 % en demanda y 10 puntos en
cobertura: `dem_declarada_coincide`, `cob_declarada_coincide`). Llegan al Chequeo (columna
declarada + notas JS), a las 2 Memorias de Cálculo, al análisis IA (`_bloque_verificacion_fv`) y al
.json (`revisorCNR.demandaAnualDeclaradaKWh`, `coberturaDeclaradaPct`).

**Ajuste (mismo día): fila %P unificada con Cobertura.** El %P del ITT-02 4.5.1.2 (generación anual /
energía requerida) es la misma medida que la "cobertura anual" de la app Revisor FV; la fila %P del
Chequeo era redundante (su columna declarada quedaba vacía porque ese dato ya se ingresa en
"Cobertura declarada"). Ahora hay una sola fila "Cobertura anual (%P)": declarada = cobertura
declarada del consultor, calculada = kWp × GU ÷ demanda, con "%P aplicable: 100 %" cuando pasa de
100 % y la nota de generación declarada menor a la requerida. En los informes se aclara que el %P
equivale a la cobertura con la generación declarada. Verificado en Chromium (Playwright) sin errores JS.

**Confirmado por el usuario (nov-2026):** el Chequeo Fotovoltaico reescrito ("los cálculos cuadran y
son más claros"). Queda sin probar con la API real solo la extracción con IA de los datos nuevos
(reporte del Explorador, energía requerida y cobertura declaradas). Pendiente conocido: el modo aislado
hora a hora sigue en la app Revisor FV (necesita el perfil solar horario).


## Presupuesto observaba IVA incluido aunque el postulante lo tiene acreditado (nov-2026)

El usuario reportó que, en Revisión ítem SEP, el ítem "Presupuesto detallado de obras" observaba el
IVA incluido en muchos proyectos de pequeños agricultores que SÍ acreditaron poder incluirlo: cada
ítem se revisa solo con SUS documentos y el de Presupuesto no veía los del ítem "Declaración No
Contribuyente IVA" (reporte SII, carta de renuncia al crédito fiscal, antecedentes contables). Su
regla i. decía "IVA excluido, salvo excepción INDAP justificada" sin acceso a esa justificación.
Fix (`analyzer.py`): `_bloque_antecedentes_iva(documentos, resumen)` arma un bloque con el texto de
los documentos `declaracion_iva` (6.000 car. c/u; si son escaneados lo declara no verificable en
vez de concluir que falta), lo marcado en Resumen (INDAP) y la regla "observa el IVA incluido SOLO
si no está acreditado"; `analizar_item` lo antepone a `contexto_extra` para `presupuesto` y
`presupuesto_electrico` (no toca Modificaciones). Regla i. del checklist actualizada. Verificado con
un test que captura `contexto_extra`; sin probar con la API real. Idea abierta (no hecha): el
camino inverso — el ítem Declaración IVA tampoco ve el presupuesto, aunque su checklist pide
coherencia con el tratamiento del IVA ahí.

## App Cálculo de Superficies actualizada a v13 (nov-2026)

`static/superficies_tecnificacion_v12.html` reemplazada por `superficies_tecnificacion_v13.html`
(archivo entregado por el usuario); enlace del menú "Apps" y CLAUDE.md actualizados.

## Pendientes automáticos por generación fotovoltaica (nov-2026)

El tipo de pendiente `pago` pasó a llamarse "A la acreditación" (era el mismo momento; no hay tipo aparte). `_sincronizar_pendientes_fv`
(main.py) agrega a `proyecto["pendientes"]` (marcados con `auto`): on-grid -> TE4 (recepción) y
Protocolo de Conexión a la Red (acreditación); aislado/aislado con baterías -> TE1 (recepción).
Se sincroniza al guardar el Chequeo FV (formulario y extracción IA) y al abrir la ficha (completa
proyectos anteriores). Si cambia la conexión se reemplazan; si el revisor elimina uno queda en
`pendientes_auto_descartados` y no se re-agrega. Hay FV si el Chequeo tiene pkw, horas, GU o
datos declarados. Suben al SEP por la ficha (las notas no).

Pendientes automáticos por FV: confirmado por el usuario (nov-2026) en un proyecto on-grid ya revisado; aparecen en la ficha y en la tarjeta Pendientes tras recargar.

## Pendientes automáticos ampliados (nov-2026)

`_sincronizar_pendientes_auto` (main.py, antes `_..._fv`) con `_PEND_AUTO`: MEE (recepción: pozo/puntera
detectados por palabra en Resumen obras/DAA/características, o canal desde cauce natural marcado a
mano en la tarjeta Pendientes); FV on-grid (incluye sin inyección, misma conexión "ongrid"): F4 al
inicio de obra solo si no hay F4 en el expediente (`_f4_presente`: nombre del archivo o título del
texto) + TE4 y Protocolo en recepción (un solo pendiente; se eliminó el Protocolo en acreditación);
off-grid: TE1 inscrito en la SEC (recepción); reclasificación de suelos (marcada a mano, tipo
"A la acreditación"). Antecedentes manuales en `proyecto["pend_auto_cfg"]` (ruta
`/pendientes/config`); al cambiarlos vuelve a regir su pendiente aunque se hubiera eliminado.
Los automáticos se re-sincronizan (texto/tipo vigentes) al guardar el Chequeo FV, al cambiar los
antecedentes y al abrir la ficha.

Pendientes automáticos ampliados (MEE, F4, TE4+Protocolo, TE1 SEC, reclasificación de suelos): confirmado por el usuario (nov-2026), "funciona perfecto".

## Modificaciones: nuevo destinatario y Gmail directo (nov-2026)

`EMAIL_FOMENTO_CNR` pasa a sebastian.silva@cnr.gob.cl con el texto nuevo ("Estimado Sebastián, ...
Modificación solicitada al proyecto [código]"). El botón "Enviar Ficha a CNR" ahora abre la redacción
de Gmail (`_gmail_ficha_modificacion`, `abrirGmailFicha` en base.html) con `authuser` = cuenta que el
revisor ingresa una vez (localStorage del navegador, Shift+clic la cambia; no va en el repo público).
Sin cuenta o si cancela, cae al `mailto:`. Sin probar en el navegador real.
Fix (nov-2026): con `&authuser=<correo>` Gmail envió desde la cuenta personal (la de cnr no era la
activa del navegador) y el primer clic no abría nada (pestaña bloqueada tras el `prompt`). Ahora la
pestaña se abre antes del aviso y la cuenta va en la ruta `/mail/u/<correo>/`. Requiere tener la
sesión de la cuenta institucional iniciada en el mismo perfil de Chrome. Por confirmar con el usuario.
Fix 2 (nov-2026): el usuario usa la app instalada (PWA de Chrome); sus enlaces externos se abren en
el perfil predeterminado (cuenta personal) sin importar `/mail/u/`. En modo standalone el botón
"Enviar Ficha" ya no abre Gmail: muestra un cuadro con Para/Asunto/Mensaje y botones "Copiar"
(`_modalCorreo`, base.html). En pestaña de Chrome sigue abriendo Gmail con la cuenta guardada.
Fix 3 (nov-2026, aprobado por el usuario): se quitó el respaldo `mailto:` (abría Firefox con la cuenta
personal) y el cuadro "Copiar". El botón solo abre Gmail con `/mail/u/<correo>/`; si el navegador
bloquea la pestaña, avisa. Junto al botón se muestra "Desde <cuenta>" (clic para cambiarla).
Fix 4 (nov-2026, opción B aprobada): Gmail no inserta la firma si el cuerpo viene en la URL. El enlace
ahora lleva solo destinatario + asunto y el texto del mensaje se copia al portapapeles al hacer clic
(el revisor lo pega bajo su firma). Se avisa con "Texto copiado: pégalo bajo tu firma".

## Modificaciones: contexto, originales de referencia y sobreprecios (nov-2026)

Pedido del usuario tras devolución de la CNR (se aprobó una modificación sin observar sobreprecios).
Diagnóstico previo: cada ítem veía solo sus documentos con checklist genérico; Presupuesto modificado
no veía el original; Planos no veía el original ni la Solicitud; `mod_planos` no estaba en
`TIPOS_PLANO_VISION` (un plano con texto nunca se veía como imagen). Cambios:
(A) `_contexto_modificacion` (main.py) antepone a cada ítem: marco (modificación + antecedentes
previos + factibilidad), tipo de modificación, extracto de la Solicitud, comparación del resumen de
presupuesto con alerta determinística (partidas solo en el original y costo que no baja), y el cálculo
de Variables (solo Solicitud/Coherencia). (B) Nuevo tipo de documento `mod_plano_original` (sin ítem);
`ITEMS_MODIFICACION[...]["tipos_docs_referencia"]` entrega al ítem docs de referencia (Planos <- plano
original, Presupuesto <- presupuesto original) rotulados por su tipo; sin docs propios no se revisa.
`mod_planos` y `mod_plano_original` van por visión (con ambos, cada uno recibe 1 página con
cuadrantes por el tope MAX_IMG_EJE=14). (C) Regla "SOBREPRECIOS Y COSTOS QUE NO BAJAN" en Presupuesto
modificado y en Coherencia (cantidad baja y monto no; precios unitarios que suben; costo trasladado a
otra partida; total que no baja pese a reducir/acortar; partidas globales; cotizaciones sospechosas).
(D) Se eliminó el ítem `mod_cuadro_variables`: el tipo de documento sigue existiendo y se revisa en
Solicitud (tipo_docs) y Coherencia (reglas trasladadas). Sin probar con la API real.

Modificaciones: la tarjeta del ítem muestra "N documento(s) disponible(s) + M de referencia" (`n_ref`, main.py/modificacion.html); confirmado por el usuario (nov-2026) en su última modificación, con el plano original ya subido. La revisión con IA real de Planos/Presupuesto con referencia sigue sin probarse.

## Presupuesto de Modificaciones: comparación por categorías comunes (nov-2026)

Falso positivo reportado por el usuario: original Excel (resumen de 16 filas) vs modificado PDF
extendido (otra estructura) -> la comparación por nombre marcaba casi todo "Eliminado"/"Nuevo" y,
como el diff se entrega a la IA desde `_contexto_modificacion`, generó ~8 observaciones falsas.
Cambios: (1) `extraer_presupuesto_categorias` (analyzer.py, Haiku) lleva cada presupuesto a categorías
comunes (`CATEGORIAS_PRESUPUESTO_MOD`: riego, FV, civiles, GG, utilidades, imprevistos, estudios,
neto, IVA, total); se guarda en `presupuesto_modificacion[lado]["categorias"]` y la pestaña
Presupuesto compara solo las categorías con dato en AMBOS lados (si hay >=2). (2) Sin categorías, la
comparación literal solo se considera confiable si >=60 % de las filas del original tienen pareja;
si no, la IA recibe solo los totales (y sin alerta de costos) y la tabla dice "Sin equivalente" en vez
de Eliminado/Nuevo (sin aviso adicional, a pedido del usuario). (3) La extracción corre sola si a un lado
le faltan `categorias` (se re-extrae al revisar "Presupuesto modificado" o con "Extraer datos").
Checklist de Presupuesto modificado: estructuras distintas no implican eliminación. Sin probar con API real.

Presupuesto de Modificaciones por categorías comunes: confirmado por el usuario (nov-2026), "funcionó mucho mejor"; tema superado.

## Modificaciones: auto-descarte entre ítems (nov-2026, aprobado por el usuario)

`revisar_item_modificacion` ahora pasa a `analizar_item` las observaciones ya registradas en otros
ítems (`observaciones_previas`, para no repetirlas) y las pendientes de otros ítems
(`observaciones_pendientes_otros`); si el ítem recién revisado resuelve alguna, se auto-descarta
(solo estado "pendiente", con la justificación de la IA añadida al texto), igual que la Revisión
normal. Probado con mocks; sin probar con la API real.

## Caídas intermitentes: más hilos y página de diagnóstico (nov-2026, aprobado por el usuario)

Síntoma: de cada 2 cambios de pestaña/análisis con IA, ~1 falla; sin avisos en Railway; otras apps del
usuario no fallan. Hipótesis (sin confirmar): los hilos de `asyncio.to_thread` (por defecto
min(32, CPUs+4)) se agotan con análisis de IA/render de PDF y las lecturas de Postgres esperan hilo
libre. Medidas: (1) `startup_event` fija un ThreadPoolExecutor de 64 hilos como default; (2) página
`/admin/diagnostico` (solo admin): hora de encendido (un reinicio la pone en 0), memoria del proceso y
del contenedor, hilos y cola, peticiones lentas (>3 s) o con error con su ruta, atrasos del event loop
(>0,3 s, monitor `_monitor_event_loop`). Lo lento fuera de análisis largos también se imprime en los
logs de Railway como "DIAG". Pendiente: ver los datos tras una caída y decidir.
Diagnóstico ampliado (nov-2026): si la app cae no se puede abrir /admin, así que el diagnóstico se persiste
(`db.get_diag/save_diag`, clave "diag"): latido cada 60 s (hora, memoria del proceso/contenedor), historial
de reinicios (normal = apagado limpio por SIGTERM; NO LIMPIO = murió sin apagado: OOM/kill, con la memoria
del último latido) y las peticiones lentas/atrasos previos. Se ve en /admin/diagnostico en cuanto la app
vuelve. Probado local con SIGTERM y SIGKILL.

## Criterios permanentes para Modificaciones (nov-2026, SIN DESPLEGAR a la espera de la observación de caídas)

La revisión de Modificaciones no usaba los aprendizajes (criterios de énfasis, feedback, perfil del
consultor, bases, tabla de precios). Ahora `/admin/aprendizaje` tiene una caja "Modificaciones — todos
los ítems" y una por ítem (claves `item_mod_general` / `item_<mod_...>` en `db.get_criterios_item`), y
`revisar_item_modificacion` los pasa como `criterios_enfasis` (generales + del ítem). El usuario escribe
las reglas (copia de las de la Revisión normal). No se usan aún: feedback de aprobar/descartar, perfil del
consultor, bases del concurso ni la tabla de precios referenciales en Modificaciones.

## Tabla de precios en Modificaciones (nov-2026)

"Presupuesto modificado" usa la tabla de precios referenciales (admin/precios) igual que la Revisión normal,
pero solo para lo NUEVO o MODIFICADO: `_partidas_modificadas` descarta las partidas con nombre equivalente
(similitud >= 0,6) y mismo precio unitario (±1 %) que el presupuesto original (ya aprobado, no se vuelve a
observar). Si no se pueden extraer las partidas del original, se verifican todas con la instrucción de
observar solo lo modificado. Probado con mocks; sin probar con IA real.
Criterios de Modificaciones: ahora en una tarjeta aparte de /admin/aprendizaje (formulario propio, mismas claves item_mod_*); guardar una tarjeta no toca las cajas de la otra. Las reglas de la Revisión normal y las de Modificaciones no se cruzan (cada ítem lee solo su caja).
Modificaciones: círculo verde "Realizado" en cada ítem de Observaciones cuando no quedan observaciones pendientes (aprobadas/descartadas), igual que la Revisión normal (modificacion.html). Probado con la plantilla; sin desplegar al escribir esto.

## Precipitación del sistema derivada en Goteo/Microaspersión (nov-2026, aprobado por el usuario)

Consulta del usuario: un goteo sin "Precipitación del sistema" declarada dejaba sin calcular tiempo de riego,
N° de sectores y caudal de operación. Normativa (Drive): el ITT-03 (Instructivos de Tecnificación 2017) pide en
riego localizado la "Precipitación del equipo (PP) (mm/h)" como información mínima del Cuadro 1 Resumen Diseño
Agronómico; el Instructivo Técnico PEPA 2024 remite a ese manual y agrega que diseños con >8 hr de riego diario
y/o >=5 sectores deben automatizarse. Pero en goteo la PP resulta del emisor y el marco (el Diseñador la calcula:
I = q·N/(DEH·DSH)), así que se deriva: `calculos_riego.precipitacion_localizado` = q × N líneas / (DEH × Esp.
emisores) (sin N líneas se asume 1). Si hay datos, esa PP alimenta la cadena (como VA/PP en Aspersión/Carrete) y la
declarada solo se compara. Llega a: Chequeo (nueva fila "Precipitación del sistema" en la tabla declarado vs.
calculado, JS + Python), bloque de verificación para la IA (ausencia de PP = a lo sumo observación menor; diferencia
>10 % con la declarada se señala; línea de AUTOMATIZACIÓN con >8 hr o >=5 sectores) y las dos Memorias de Cálculo;
al .json no (el Diseñador la calcula). Probado en Chromium con servidor local; sin probar con IA real. Posible
inconsistencia a revisar en el Diseñador (no tocada): su `precip` no incluye el N° de líneas de emisor pero su
Q requerido sí.

Precipitación derivada en Goteo/Microaspersión: confirmada por el usuario (nov-2026), "quedó muy bien".

Modificaciones: botón "← Modificaciones" (vuelve al listado) al inicio de las pantallas Respuestas y Resumen; en Resumen reemplaza al "← Volver" y se muestra el Costo API a su derecha (la ruta ahora pasa `costo_api`). Presupuesto y Variables conservan su "← Volver".

Modificaciones: el botón "Enviar Ficha a CNR" aparece ahora también en estado "Rechazado" (antes solo "Aprobado"): ambos son cierre de la revisión. "Retirado" no lo muestra.

Enviar Ficha desde la app instalada (nov-2026): el botón abre Gmail como ventana emergente (popup) cuando la app corre en modo standalone, y con cuentas de dominio propio (Workspace) usa /a/<dominio>/mail/ + authuser en vez de /mail/u/<correo>/, para forzar la cuenta institucional en vez de caer a la personal. El dominio sale de la cuenta guardada en localStorage (no del repo). Sin probar con Gmail real.

Enviar Ficha a CNR: confirmado por el usuario (nov-2026) desde la app instalada (ventana emergente, cuenta institucional, firma). Se agrega CC a secretarias.fomento@cnr.gob.cl (`EMAIL_CC_FOMENTO_CNR`, parámetro `cc` de la URL de Gmail).

## App FV: "Revisor Fotovoltaico" pasa a "Dimensionamiento Fotovoltaico" v25 (nov-2026)

`static/fotovoltaico_riego_v19.html` reemplazada por `static/dimensionamiento_fotovoltaico_v25.html` (archivo del
usuario). El formato de intercambio no cambió (`formato: riego-cnr-proyecto` v1, `app: revision-fv-riego`):
verificado que el .json exportado por el Chequeo (con la clave extra `revisorCNR`, que la app ignora) se importa
sin errores en v25. Renombrados los textos visibles (menú Apps, tooltips del Chequeo, 2 Memorias de Cálculo) y los
comentarios/docstrings; la ruta `/calculos/exportar-revisor-fv` y la clave `app` del .json conservan su nombre
para no romper compatibilidad. Las menciones anteriores en este historial conservan el nombre antiguo.

## Caídas: causa = DNS de la red de la oficina; recuperación automática y latido (nov-2026)

Captura del usuario (24-nov): `DNS_PROBE_FINISHED_NXDOMAIN` para revisor-cnr-production.up.railway.app; los logs de
Railway no muestran la petición fallida, el Diagnóstico muestra 18 h sin reinicios, memoria normal y ningún
atraso: la falla ocurre antes de salir del computador (el DNS de la red institucional responde "no existe" a
ratos, a veces por minutos). TI no aceptará cambios ni dominio propio; Chrome 158 administrado (DNS seguro
bloqueado por política). La app no puede arreglar la causa; se agregan dos paliativos (aprobados por el usuario):
(1) `static/sw.js` ahora intercepta SOLO navegaciones GET: si fallan por red/DNS muestra un aviso propio ("Sin
conexión con el servidor") que reintenta cada 4 s y recarga sola al volver la red (probado en Chromium: ~4 s).
El service worker se sirve desde la raíz (`/sw.js`, header Service-Worker-Allowed) porque desde `/static/sw.js` su
alcance era `/static/` y nunca controló las páginas; base.html y login.html lo registran con alcance "/" y
desregistran el antiguo. (2) Latido: base.html llama a `/ping` (sin auth ni BD) cada 25 s con la app visible y al
volver a verla, para mantener la conexión abierta y evitar nuevas resoluciones DNS (probado: 1 cada 25 s). No
resuelve la causa de fondo. Pendiente: ver si las caídas bajan.

Caídas por DNS: el usuario confirma (nov-2026) una notable mayor rapidez de respuesta (abrir páginas, menús, Aprobar/Descartar) con el latido `/ping` + service worker en la raíz. Sigue en observación si las caídas desaparecen del todo.

## Aprobar/Descartar/Pendiente sin recargar la página + cierre automático del ítem (nov-2026)

El envío normal recargaba la página y el restaurador de scroll de base.html la devolvía a su posición: de ahí el
"sube y baja". Ahora los formularios `data-obs-estado` (Revisión normal: observaciones principales, no las notas;
Modificaciones: todas) se envían con fetch (`X-Requested-With: fetch`, las rutas devuelven JSON con contadores y
pendientes del ítem), actualizan la tarjeta (color, badge, botón "Pendiente"), los contadores y el círculo
"Realizado", y cierran el `<details>` del ítem cuando la última pendiente queda sancionada. Si el fetch falla, cae
al envío normal. Probado en Chromium con servidor local (0 navegaciones, marca de página persistente).

## Humedad aprovechable sin desglose por capas (nov-2026, aprobado por el usuario)

Caso real: el consultor presenta horizontes con CC/PMP/Da y espesor en mm y da como resultado final "Hd total =
36,0 mm" (= Dn, ya con el umbral de riego 27,45 %), sin mostrar la Ha total (131,2 mm). La app ya reproduce el 36,02
si se ingresan las capas (0-15, 15-30, 30-50 cm); el Hr del consultor (48,03 = Hd/0,75) difiere del Db de la app
(46,67) porque la app redondea Fr (7,2 -> 7 días, criterio de la planilla oficial CNR). Cambios:
`calculos_riego.ad_sin_capas` — con capas válidas mandan las capas; si no, Ha total declarada (campo nuevo
`humedad_aprovechable_mm`, tarjeta de capas de Aspersión/Carrete, también extraíble por la IA); si no hay Ha ni suelo
completo, el AD se DEDUCE del Dn declarado (Dn / criterio de riego). Con capas, la Ha declarada solo se compara
(nota si difiere >5 %). La Ha en sí no es verificable sin suelo: el Dn deducido coincide con el declarado por
construcción, lo comparable es Fr, Db, tiempo y sectores. Llega a Chequeo (JS + Python), bloque de la IA y las dos
Memorias; al .json no (el Diseñador no tiene campo de Ha total; anotado en exportar_disenador.py). También se corrigió
el texto de la tarjeta (los campos CC/PMP/Da "de arriba" no existen en Aspersión/Carrete).

Fix capas de suelo (nov-2026): al volver a escribir una capa ya ingresada, el valor nuevo se AGREGABA al anterior (PMP "31" quedaba "3131", Da "0,83" quedaba "0830,8"; capa inválida, AD subestimada) porque el Tab interceptado enfocaba el siguiente campo por código sin seleccionar su contenido. Ahora se llama a select() tras focus() (calculos.html). Reproducido y verificado en Chromium escribiendo la fila dos veces.

Humedad aprovechable sin capas (campo Ha total, AD deducida del Dn) y corrección del Tab en las capas de suelo: confirmados por el usuario (nov-2026), "ahora sí da los valores correctos". Aprobar/Descartar sin recargar: aprobado en el diseño por el usuario, sin comentarios de uso aún.

Fix validación de números del Chequeo (nov-2026): los campos numéricos con `step="0.01"` (etc.) usan el valor inicial (`value`) como base de la validación del navegador; un valor guardado/extraído con más decimales (ej. caudal 2,9934) volvía inválido cualquier otro valor ("los valores válidos más cercanos son 2,9934 y 3,0034") y bloqueaba el guardado. Todos los `<input type="number">` de calculos.html (62) y modificacion_variables.html pasan a `step="any"`. Revisar si otros formularios muestran lo mismo.

App FV actualizada a `dimensionamiento_fotovoltaico_v26.html` (nov-2026, archivo del usuario; la v25 queda reemplazada): solo cambió el rótulo "Potencia de la bomba" por "Potencia bomba P1" (formulario, avisos, informe e importación). El formato del .json no cambió (`riego-cnr-proyecto` v1, `bombeo.potenciaKW`); menú Apps y referencias apuntan a la v26.

App de Pequeños Embalses actualizada a `embalses_diseno_v10.html` (nov-2026, archivo del usuario; reemplaza la v9): solo agrega el ingreso manual de valores en los campos Volumen, Altura y Largo. Menú Apps y CLAUDE.md apuntan a la v10.

Menú Apps: agregada "Análisis Planos" (análisis de planos .DWG), app externa en otro servicio Railway (`https://revisorplanos-production.up.railway.app/`); a diferencia de las demás no vive en `static/`, solo es un enlace en `_apps_menu.html` (nueva pestaña).

"Análisis Planos" (app externa): en la app instalada se abre como ventana emergente (`abrirAppExterna` en `_apps_menu.html`, `popup=yes`, 1400x900); en navegador normal, como pestaña. Si el navegador bloquea la ventana, el enlace cae a pestaña nueva.


## Estado detallado al 1-dic-2026 (movido desde CLAUDE.md al compactarlo)

Estado previo (nov-2026), texto íntegro:

**El usuario prueba en la app y comenta la próxima sesión.** Todo pusheado; nada de acá se toca
sin que él reporte primero. Detalle de todo lo cerrado o en prueba en `docs/historial_sesiones.md`.

**Cerrado, no tocar sin que el usuario lo pida** (detalle de cada uno en `docs/historial_sesiones.md`):
rediseño "Liquid Glass"/iOS · auditoría de seguridad + velocidad (**pendiente del usuario: hacer
privado el repo en GitHub**) · estado "Retirado" · fix link roto en Respuestas · capacidad Railway
Postgres Hobby 5 GB (~200 proyectos de margen) · 3ª medición de rendimiento (textareas en `<details>`
cerrados) · análisis de Modificaciones queda SÍNCRONO (decisión del usuario).

**Confirmado por el usuario (nov-2026):** Chequeo Asp/Carrete sin capas: campo `humedad_aprovechable_mm` y AD deducida del Dn declarado
(`calculos_riego.ad_sin_capas`), capas de suelo con Tab corregido (valores correctos); Aprobar/Descartar/
Pendiente sin recargar + cierre automático del ítem (observaciones: ok del usuario, falta uso cotidiano);
caídas = DNS de la red de la oficina (`DNS_PROBE_FINISHED_NXDOMAIN`, el servidor sano; TI no cambiará nada):
paliativos `/ping` cada 25 s (latido) + aviso "Sin conexión" con reintento automático en `static/sw.js`
(servido desde `/sw.js`, alcance "/") — mejora notable de rapidez confirmada, falta ver si las caídas cesan;
`/admin/diagnostico` (uptime, memoria, reinicios: los despliegues salen como "NO LIMPIO", no son caídas);
Modificaciones: botón "Enviar Ficha a CNR" (Aprobado y Rechazado; destinatario Sebastián Silva con CC a
secretarias.fomento; abre Gmail en ventana emergente con `/a/<dominio>/` para forzar la cuenta institucional
y copia el texto al portapapeles para conservar la firma; la cuenta vive en localStorage, NO en el repo;
sin respaldo `mailto`; funciona desde la app instalada);
Goteo/Micro: Precipitación derivada del emisor y marco (`calculos_riego.precipitacion_localizado`)
como fila de la tabla declarado vs. calculado + chequeo de automatización >8 hr / >=5 sectores;
pendientes automáticos (`_sincronizar_pendientes_auto`: MEE, F4, TE4+Protocolo on-grid, TE1 SEC off-grid,
reclasificación de suelos); botón "Debate con la IA" sin pegarse; anti-doble-cobro;
notas manuales en Revisión Ítem SEP (`_form_nota_manual`); **Chequeo Fotovoltaico** con la
metodología de la app Dimensionamiento Fotovoltaico (`calculos_riego.verificacion_fv_anual`: demanda mensual vs
generación anual por kWp del Explorador Solar, cobertura = %P del ITT-02 4.5.1.2; GU derivada del
reporte; compara demanda y cobertura declaradas) — "los cálculos cuadran y son más claros". Llega a
Chequeo, 2 informes, análisis IA y .json (regla 10); no verifica el modo aislado hora a hora.

**En prueba, sin confirmar (nov-2026):** Modificaciones: contexto común por ítem (`_contexto_modificacion`), Presupuesto/Planos
reciben el original como referencia (`tipos_docs_referencia`, doc nuevo "Plano original"), reglas de
sobreprecios, `mod_planos` por visión, ítem Cuadro de Variables eliminado (pasó a Solicitud/Coherencia)
(conteo "+ N de referencia" y comparación de presupuesto por categorías comunes ya confirmados; falta
probar la revisión de Planos con el original en IA real); auto-descarte entre ítems de Modificaciones (sin probar con IA real);
fix "Revisar todos"; Ficha solo con párrafo de propuesta;
fix scroll al aprobar/descartar; total en UF del Presupuesto; "Características obras" con datos
técnicos (tope 400); regla "no mezclar sistemas de riego" + texto del chat igual al del análisis;
todas las llamadas `db.*` en rutas async van en `asyncio.to_thread` (la app bloqueaba su único
hilo; si sigue lenta, revisar logs de Railway); lectura con IA real del reporte del Explorador
(capacidad instalada y total anual) y de energía requerida/cobertura declaradas, sin probar con API
real; ítem Presupuesto recibe los antecedentes del ítem Declaración IVA (`_bloque_antecedentes_iva`).
Detalle de todo en `docs/historial_sesiones.md`.

**Pendiente / sin probar:** extracción automática de presupuesto en Modificaciones, sin probar con la
API real; tope de bonificación en el diff de Presupuesto de Modificaciones. Secciones de Revisión
Ítem SEP en `<details>` cerrados: pendiente de confirmar. Lección: estados de `<details>`/anclas se
prueban en Chromium real, no con TestClient.

**Pendiente bloqueado:** chequeos del Dimensionamiento Fotovoltaico en la Memoria Completa — necesita el
perfil solar horario del predio (8.760 valores h/h), solo disponible en
`dimensionamiento_fotovoltaico_v26.html`; sin exportarlo desde ahí no hay forma de desbloquearlo.

**Fuera de alcance:** cultivos vía Kc mensual son del **Dimensionamiento Fotovoltaico** (su chequeo FV usa
un valor diario promedio, no motor agronómico multi-cultivo).

---


Cambios de la sesión de dic-2026: apps FV v26 y Embalses v10; "Análisis Planos" en el menú Apps (externa, `abrirAppExterna`); Prof. radicular oculta en Goteo/Microaspersión en `calculos.html` (clase `campo-prof-radicular`; el dato se sigue guardando y extrayendo con IA; los informes ya lo omitían en alta frecuencia; export `.json` sin cambios; Aspersión/Carrete lo siguen usando para truncar capas).

## Prueba Haiku 4.5 vs Haiku 5.5 en extracciones (dic-2026)
- `/admin/prueba-modelos` (enlace en Diagnóstico): corre hidráulica, agronómica, FV, presupuesto
  general, partidas y resumen con ambos modelos en paralelo, sin guardar en el proyecto; muestra
  costo, tokens, tiempo, campos distintos y JSON. Una "llamada de prueba" mínima muestra si la API
  rechaza al modelo (las extracciones se tragan sus errores y devuelven {}).
- `analyzer._modelo_extraccion` (ContextVar) + `_kw_haiku()`: solo esas 6 extracciones; fuera de la
  prueba siguen en `MODELO_HAIKU`. Haiku 5.5 va con `output_config.effort="low"` y +4000 de
  max_tokens (su pensamiento cuenta en max_tokens). Precio 5.5 en `PRECIOS_USD_POR_MTOK`.
- Decisión de adoptar 5.5 pendiente de que el usuario revise resultados en 2-3 proyectos reales.
- Resultado 1ª prueba (202-2026-14-058): 5.5 costó 84 % menos (0,025 vs 0,161 USD). Errores de cada
  uno (4.5: caudal de lateral = caudal de sector; 5.5: dn 10× y omite desnivel/horas). Sin decisión.
- Hallazgo: partidas de presupuesto salían VACÍAS en presupuestos largos (cortadas a 4000 tokens, en
  ambos modelos). Fix: max_tokens 16000 + `_extraer_json_tolerante` retrocede al último objeto
  completo. `_log_uso` cuenta `cortadas` en el acumulador. Botón "Copiar para Claude" en la prueba.

## Prueba Sonnet 4.6 / 5 / 5.5 en revisión de ítem (dic-2026)
- `/admin/prueba-sonnet` (enlace en Diagnóstico): corre `analizar_item` de un ítem ya revisado con
  los modelos marcados (por defecto los DOS que hoy no usa el ítem — pedido del usuario: calidad y
  costo; la revisión guardada es la referencia del
  modelo actual, con su costo en `costo_api.items`), en segundo plano, sin tocar el proyecto. Resultado en la
  base (`prueba_modelos`), con observaciones guardadas del revisor (y su estado) como referencia y
  botón "Copiar para Claude".
- `analyzer._modelo_analisis` (ContextVar) solo afecta `_analizar_grupo`. Precio Sonnet 5.5 agregado.
- 29-dic: se agregan Sonnet 5.5 "high", Sonnet 5.6 "high" y Opus 5.6 "medium" (marcadas por defecto;
  4.6 y 5 quedan sin marcar; "(hoy)" = modelo + effort en uso). En la prueba, +16.000 max_tokens.
  Estimado por proyecto (base: 28-dic, USD 2,13 sin Haiku): 5.5/5.6 high en ítems base 2,2-2,4; en todos
  2,3-2,8; Opus 5.6 en ítems base 3,5-4,0; en todos 4,1-4,9.
- 29-dic, resultado (205-2026-07-021, Diseño hidráulico, aspersión cobertura total): 5.5 medium 4 obs,
  1.621 tok de salida, 15 s; 5.5 high 8 obs, 13.738 tok, 106 s; 5.6 high 8 obs, 17.430 tok; Opus 5.6 medium
  9 obs, 6.871 tok, pero sin Db ni VIB (aprobadas por el revisor). Medium no vio 4 errores que los otros tres
  sí: superficie por sector vs aspersores, Ø interior del lateral, motor 25 HP, 5 % de seguridad mal
  calculado. **Decisión (VB): 5.5 "high" en `ITEMS_EFFORT_ALTO`** (Diseño hidráulico, Presupuesto, Planos
  tecnificación y Obras civiles), +16.000 max_tokens; resto "medium". Estimado ~USD 2,6/proyecto.
- 29-dic: `_con_tipo_aspersion()`: Chequeo sin tipo de aspersión + documentos con "cobertura total" →
  cálculo por sectores (antes seguía por posturas). Solo en la revisión IA; Chequeo, Memoria y export usan
  lo que el revisor marca.
- 29-dic, Aprendizaje (VB del usuario, límite de 10 aprobadas + 10 descartadas se mantiene): (a) si el revisor corrige
  el texto, `_editar_texto_obs()` guarda el original en `texto_ia` y, al aprobar, el feedback lleva `texto_sugerido`
  (la IA ve "sugerido" y "corregido"; las manuales no); (b) por observación vale solo la última decisión, y reabrir
  (`pendiente`) la borra del concurso y del consultor (`remove_feedback`). Lo ya destilado en criterios no se deshace.
  Estimado: hasta +USD 0,08/proyecto, <1 s por ítem. Modificaciones no alimenta Aprendizaje.
- 29-dic, textos para el SEP (pedido del usuario): `_redactar_con_tope()` (tope + punto final, un reintento
  si se pasa). Evaluación del Consultor: errores generales, sin cifras ni cómo corregir, ≤250. Características
  obras: llamada propia `redactar_caracteristicas_obras()` solo con documentos técnicos (antes cada documento
  entraba muy recortado y se perdían datos), ≤400. Justificación de Modificaciones: solo cambios "de A a B", sin
  motivos; la descripción del consultor define qué cambia, los documentos solo completan datos. Ícono de copiar
  a la derecha del campo (`_copiar.html` + `copiarCampo`). "Sugerir con IA" también llena la observación si se dejó vacía.
- 29-dic, pestaña Presupuesto (proyectos y Modificaciones), fallas corregidas: (a) decimales de Excel con punto
  se leían como miles (`_numeros_excel_a_chileno`); (b) en documentos largos el cuadro resumen podía quedar en
  la parte recortada (`_extracto_cuadro_resumen`, relee el archivo); (c) los números se leen por
  tipo de celda (`extract_excel_chileno`): el texto "350.125" sigue siendo 350 mil 125; (d) montos en UF se mostraban como pesos: se guarda `moneda` y no se restan monedas
  distintas; (e) versión corregida subida el mismo día se mezclaba con la inicial: se separa por adjunto de
  respuesta; (f) presupuesto adjunto a una observación de otro ítem ahora genera versión; (g) "G.G."/"ITO"
  calzan con su nombre completo; (h) el costo de estas extracciones se registra. Lo ya guardado no cambia
  hasta apretar "Extraer datos". (i) Presupuesto SOLO detallado (anexo 9.10.1 sin cuadro resumen, caso real): se
  descartaba y quedaba vacío; ahora se extrae por capítulos, la app suma y se marca `detallado` (no se pasa a UF). (j) El cuadro por ítem SIEMPRE está en el SEP
  (sin él el proyecto no es admitido); al consultor se le pide igual en el Excel/PDF. Criterios "l" (cuadro resumen) y
  "m" (columna de cotización por elemento) del ítem Presupuesto: una observación cada uno; el total en UF es opcional.
  (k) Lo que más importa es ver si cambia el monto TOTAL: si una versión trae solo el detalle, el revisor escribe el
  "Total según SEP" (`presupuesto_total_sep`) y con él se calcula la diferencia. Avisos al final (`.card-aviso`).
  (l) Observaciones en revisión: `.obs-card` + `data-estado` (base.html) definen tono y bloqueo: aprobada verde suave con
  visto, descartada atenuada, pendiente gris (el usuario descartó el ámbar); aprobada y descartada quedan de solo lectura con
  un único botón "Reabrir". El cambio visual al aprobar es lo que evita revisar dos veces la misma: no quitarlo. Probado con IA simulada, falta caso real.
- Refactor sin cambio de lógica: `main._kwargs_analisis_item()` arma los argumentos de
  `analizar_item` para la revisión real y para la prueba.
- Contexto de costos (docs API, dic-2026): Sonnet 5.5 = 5 en precio (2/10) con caché leída a 0,10;
  vs 4.6 (3/15): ~30 % más tokens por el tokenizador y razona siempre (4.6 hoy corre sin razonar).
- 1ª prueba Sonnet (202-2026-14-058): Planos con 5.5 = 0 obs, pero el log mostró 4.276 caracteres de
  JSON con observaciones → falla de PARSEO, no del modelo. Fix: `_parsear_observaciones()` en
  `_analizar_grupo` (estricto → strict=False → raw_decode → rescate de JSON cortado) y el aviso de
  "0 observaciones" en el log ahora incluye el error y el final de la respuesta. Afecta a todos
  los modelos (antes una respuesta así se perdía en silencio también en producción).

## Cambio de modelos en producción (9-dic-2026)
- Pedido del usuario: "todo lo que sea ahorro, aplícalo"; evalúa calidad en 3-4 proyectos.
- `MODELO_SONNET` y `MODELO_SONNET_TEXTO` = claude-sonnet-5-5 con `EFFORT_SONNET="medium"` vía
  `_kw_sonnet()` en todas las llamadas (revisión, invalidación cruzada, chat, consulta, metodología,
  subsanación). `MODELO_HAIKU` = claude-haiku-5-5 con effort "low" y +4000 max_tokens vía
  `_kw_haiku()` en TODAS las llamadas Haiku.
- 2ª prueba Planos (caché caliente en ambos): 4.6 USD 0,122 / 60 s; 5.5 USD 0,083 / 17 s; Sonnet 5
  (antes) 0,197. Diseño hidráulico: Sonnet 5 USD 0,31 / 7,5 min; 5.5 ~0,09 sin escritura de caché.
  Calidad pareja: cada modelo con aciertos y algún falso positivo.
- Dato de uso del usuario: ~1 proyecto por día (1,5 si es chico) → la caché de bases sirve dentro
  de un proyecto; con un solo modelo se escribe una vez por proyecto en vez de dos.
- Riesgo Haiku 5.5 visto en la prueba: dn 10× y omitió desnivel/horas en agronómica/hidráulica
  (4.5 también tuvo error de caudal de lateral). Los datos quedan visibles en el Chequeo.

## Cerrado al 9-dic-2026 (movido desde CLAUDE.md por límite de tamaño)
No tocar sin que el usuario lo pida: rediseño Liquid Glass · auditoría seguridad/velocidad
(**pendiente del usuario: repo privado en GitHub**) · Chequeo sin capas (Ha, `ad_sin_capas`) · Tab de capas ·
Aprobar/Descartar sin recargar · botón "Enviar Ficha a CNR" (Gmail popup, cuenta en localStorage) ·
Precipitación Goteo/Micro · pendientes automáticos · Chequeo Fotovoltaico (`verificacion_fv_anual`) ·
`step="any"` en inputs numéricos · apps hermanas actualizadas (FV v26, Embalses v10, Diseñador de Riego v136) · menú Apps con
"Análisis Planos" (externa, ventana emergente en app instalada) · Chequeo de cálculos: enlaces "N archivos" por
sección + prioridad principal/apoyo en la extracción + casillas de exclusión por sección (confirmado 9-dic-2026).

## Chequeo de cálculos: archivos por sección (dic-2026)
- Junto a "Extraer de los documentos" de Agronómico, Hidráulico y Energético: `<details>`
  "N archivos" con lista FLOTANTE (no empuja el contenido; se cierra al hacer clic fuera o Esc) de
  enlaces a `/documento/{id}/ver`. Misma selección que la extracción (`docs_seccion` en
  `pagina_calculos`: `_documentos_para_verificacion` + `_solo_version_vigente`).

## Biblioteca normativa completa (16-dic-2026)

Commit 15f4252. Extiende el piloto (b0d04b3/bee0816) a todos los ítems. Inventario y justificación: `docs/inventario_normativa.md`.

- **Común** (`normativa_comun(programa)`): Manual Técnico Tecnificación 2017, Manual Legal 967 (tenencia predios/aguas),
  FL-05/FL-15; si PA además los Instructivos Técnico y Legal PA 2024 (~75K chars PA / ~39K estándar). Va antepuesto
  al bloque de bases → se cachea por proyecto, no rompe el caché de SYSTEM_PROMPT.
- **Por ítem** (`normativa_de_item(item_key, documentos, resumen)`), sin breakpoint propio. Condiciones regex sobre
  nombre+texto de todos los documentos del expediente: `obras_arte` (compuerta, desarenador...), `acumulacion`
  (tranque, acumulador, SCALL...), `invernadero`, `laderas` (clase VI/VII, asimilación). `BH_ETO` = tabla ETo del
  Balance Hídrico MDS filtrada a la región del proyecto (por comuna del resumen o por menciones); sin región se omite.
- Diseño (y mod_diseno) suma DT-03, Balance Hídrico + ETo regional y DT-06 general (~146K chars).
- Tamaños típicos (chars): hidrológico ~105K, presupuesto 160-190K, ET 80-120K, eléctrico ~160K, suelos 67-135K.
  Contexto Sonnet 5.5 = 1M tokens, sobra.
- DT-09 y DT-20 (resumen subido por el usuario) por OCR Tesseract; DT-06 sin canales/bocatomas/drenaje.
- Sin documento: declaracion_iva (Manual Legal no trata IVA), pruebas de bombeo solo Res. DGA 1238.
- Pendiente: medir costo real (logs "Uso [" en Railway) y calibrar ~3,1 chars/token; posible ahorro quitando
  resúmenes NORMATIVA_CNR redundantes (~USD 0,05) tras medir.

## Chequeo agronómico Carrete (17-dic-2026)

- Fix: "Superficie máxima cubrible" mostraba "Falta Fr" (bloque JS leía `frAdj` antes de calcularlo). Confirmado por usuario.
- Selector de redondeo de Fr (`fr_redondeo`: app / abajo / arriba) en Chequeo; el resto de la cadena (Dn, Db, etc.) sigue al valor elegido. Llega a ambas Memorias (`fr_criterio`). Confirmado.
- Velocidad de avance carrete: fórmula oficial Manual CNR/CORFO/INIA "Carretes de Riego" (2001) V = Q(l/h)/(Db mm × E m), rango 5–50 m/h, alerta si |dif| > 10 %. V declarada en columna central. `calculos_riego.velocidad_avance_carrete`.
- Campo "Ancho del potrero a regar" (`ancho_potrero_m`): N° franjas = ceil(ancho / E recomendado), E ajustado = ancho / N (como Paso 4 del manual). Validado con ejemplo del manual (495 m → 6 franjas, E 82,5, V 20,4).
- No se exportan al Diseñador (`fr_redondeo`, `ancho_potrero_m`): sin campo equivalente (nota en docstring de exportar_disenador.py).
- Caso real (213 m, R 39, viento 2 m/s): app 4 franjas E 53,25 → V 14,4 m/h. Consultor redondeó 3,12 → 3 franjas (E real 71 m), usó un "E con traslape 25 %" inexistente en el manual y declaró V 24 m/h (error aritmético: su fórmula da 13,1). Conclusión: la app está bien, no requiere cambio.

## Diseñador de Riego v140 (17-dic-2026)

- `static/disenador_riego_v140.html` reemplaza a v139 (menú Apps, CLAUDE.md, docstrings). Aplicó el handoff de Carrete:
  selector de redondeo de Fr (`a-fr-red`/`c-fr-red`), ancho del potrero (`c-ancho`, ⌈ancho/E_rec⌉ franjas) y V de avance
  verificada (Q catálogo/(Db×E), alerta >10 % y fuera de 5–50 m/h; si `c-va` vacío usa V calc.).
- Export: `fr_redondeo` → `{a,c}-fr-red` (solo "abajo"/"arriba"), `ancho_potrero_m` → `c-ancho`, turnos → `{p}-turno-hrs/-dias`.
- Ruta crítica CDT: el Diseñador separó "secundaria/submatriz" de "terciaria". Revisor igual ahora (`_ALIAS_NIVEL_TRAMO`
  en calculos_riego.py + `ALIAS_NIVEL_TRAMO` en calculos.html; "secundaria" va antes porque "submatriz" contiene
  "matriz"): antes una Secundaria + Terciaria en serie se trataban como ramales alternativos y la CDT quedaba corta.
  Matriz y sin clasificar siempre suman (ya era así en Revisor). Christiansen también en secundaria (esp. de terciaria).
  Export Goteo/Micro: secundaria sigue yendo a los campos de terciaria (`lt/dt/ct`). Validado Python + página (Playwright).

## Prueba biblioteca normativa: costo proyecto A vs B (17-dic-2026)

Logs Railway "Uso [". A = 16-dic 15:33 (sin biblioteca), B = 17-dic 15:27 (con biblioteca, desde cero, mismo consultor).
Total (ítems + invalidación cruzada + Haiku): A USD 1,19 · B USD 2,11 (+0,93; B incluye IVA +0,03 que A no tenía).
Por ítem (A → B): Presupuesto 0,053→0,265 (input 13K→116K tok) · Diseño hidráulico 0,094→0,252 (31K→106K) ·
Hidrológico 0,041→0,175 (11K→75K) · Plano ubicación (1° ítem, escribe caché común 58K→89K tok) 0,278→0,401 ·
Especificaciones 0,059→0,149 (18K→63K) · Coherencia Global 0,119→0,187 · Memoria superficies 0,052→0,091 · resto ≈ igual.
La norma por ítem no se cachea (se paga entera cada vez); la común sí (cache_leido 88.557 tok por ítem).
Pendiente: juicio del usuario sobre calidad de observaciones en Presupuesto/Diseño/Hidrológico/Especificaciones;
si un ítem no mejora, quitar su bloque de `BIBLIOTECA_POR_ITEM` (Presupuesto ahorraría ~USD 0,20/proyecto).

---

## Estados con color y tarjeta por ronda en Respuestas (29-dic-2026, con VB del usuario)

**Estados.** Al dejar grises los badges se perdió la diferenciación del estado y el usuario lo rechazó.
Quedó punto + nombre en color, sin relleno (`.est .est-*` en `base.html`), igual en Inicio, Modificaciones,
selector y Respuestas. Ámbar = le toca al consultor (Observado, Obs. Ronda 2-4); morado = le toca al revisor
(Resp. Obs. 1-4). Mapa en `ESTADOS_PROYECTO_BADGE`; `ESTADOS_PROYECTO_COLOR_SOLIDO` son los mismos colores para
el Excel. Selector único: `_estado_selector.html`.

**Respuestas** (`_obs_respuesta.html` + `_respuestas_js.html`, compartidos con Modificaciones). Observación
original: solo el párrafo de propuesta, como la Ficha; la referencia normativa va en el tooltip. Cada ronda
cerrada es una tarjeta de 3 líneas; "Ver más" abre respuesta completa, sustento de la IA, hora y autor.
- "Evaluar con IA" deja el sustento a la vista y escribe la observación sugerida en el campo `comentario`,
  editable. No pisa un texto propio del revisor. Si el revisor decide lo contrario que la IA sin tocar la
  sugerencia, ese texto no se guarda (contradiría la decisión). No cambia el prompt ni el costo.
- La edición de la sugerencia se conserva en sessionStorage al cerrar otra observación.
- Adjuntos siempre visibles; nuevo "×" (`/quitar-respaldo/`): solo respaldos de la ronda en curso subidos desde
  esa observación; los elimina también del expediente.
- Se corrigió de paso el texto "IA sugirió" con saltos de línea raros.
- Ajustes del usuario (29-dic): "Deshacer ronda N" vuelve a ser botón (en gris no se veía), también en observaciones
  ya resueltas o no resueltas; enlaces de archivos en azul; resultado de cada ronda en color (Resuelta verde,
  Reiterada ámbar, No resuelta rojo), igual en los botones y en la sugerencia de la IA.
- Tipo del respaldo (29-dic, VB): sin selector si el ítem tiene un solo tipo de documento; con los 2 del ítem en
  Diseño hidráulico, Fotovoltaico, Presupuesto, Cotizaciones y Solicitud de modificación; catálogo completo solo en
  Coherencia, que parte sin tipo marcado y exige elegirlo (`_tipos_respaldo` en main.py). Un archivo de otro ítem se sube en ese ítem o en Documentos.

## Para continuar (29-dic-2026)

Todo publicado en `main` (último de código: ea8c02c, despliegue SUCCESS). Probado con IA simulada y Chromium.

**En prueba por el usuario (esperar su reporte antes de tocar):**
1. Observaciones: aprobada verde muy sutil con visto, pendiente gris (rechazó el ámbar), descartada atenuada completa salvo
   "Reabrir". Aprobada y descartada bloqueadas; Enter en "Motivo" ya no aprueba. Proyectos y Modificaciones. Falta Safari.
2. Aprendizaje: sugerencia original vs corregida (`texto_ia`/`texto_sugerido`) y última decisión por observación. Límite
   10 + 10 (son decisiones acumuladas del concurso, no de un proyecto). Falta ver con IA real si mejora la redacción.
3. Presupuesto: extracción confirmada por el usuario. Faltan con IA real las observaciones "l" (cuadro resumen) y "m"
   (columna de cotización), y el campo "Total según SEP".
4. Textos para el SEP (Evaluación del Consultor ≤250, Características ≤400, Justificación de Modificaciones).
5. Aprendizaje al final del prompt, aspersión de cobertura total, 5.5 "high" en ítems base y "medium" en el resto,
   Haiku 5.5 "low", y los ajustes de interfaz (celular, filtro por estado, estados `.est`, tarjeta por ronda).

**Por decidir (usuario):** biblioteca normativa completa (+USD 0,93/proyecto): mantener o recortar por ítem.

**Ofrecido, sin aprobar (no hacer sin VB):** botones neutros en inicio de sesión y detalle de concurso; filtro por estado
en Modificaciones; effort "high" en los ítems equivalentes de Modificaciones; que Modificaciones alimente Aprendizaje
(habría que definir si se mezcla con proyectos o va aparte).

**Forma de trabajo:** explicar, dar costo y demora, mostrar captura, esperar VB; juntar cambios y publicar solo cuando el
usuario diga "publicar" (subir a `main` despliega).

## Reposo en Railway (Serverless) — 2-ene-2027

Objetivo: bajar el gasto de noches, fines de semana y feriados. Railway duerme un servicio tras 5-10 min sin tráfico de
SALIDA; lo impedían el latido del diagnóstico (cada 60 s a Postgres) y la conexión a Postgres que nunca se cerraba.
- `main.py`: `_debe_seguir_despierta()`: lunes a viernes de 9 a 20 h (hora de Chile, `_HORARIO_LABORAL`), visita en los
  últimos 3 min (sin contar `/login`, el chequeo de Railway) o trabajo en curso. Si no, guarda un último registro con
  `reposo` y deja de escribir. En `/admin/diagnostico` sale "normal (reposo por inactividad)", no es una caída.
- `database.py`: `cerrar_pg_inactiva()` (2 min sin uso) y `_conectar_pg()` (insiste ~25 s si la base está despertando).
- El `/ping` de la oficina no se tocó. Una tarea periódica nueva que escriba a la base o llame afuera impide el reposo:
  debe respetar `_debe_seguir_despierta()`.
- **Probado en producción (2-ene-2027):** Serverless activo SOLO en la app; se durmió sola y despertó en 3,0 s, sin error.
- **Postgres sigue siempre encendida:** Railway avisa que cambiar su configuración a mano (incluido el reposo) hace perder el
  soporte y la recuperación de esa base. No activarlo sin VB explícito. Ahorro en juego: ~USD 1/mes.
- Para volver atrás: apagar Serverless de la app en Railway; el código funciona igual sin él.

**Resultados de prueba del usuario (2-ene-2027):** "Reabrir" funciona bien. 5.5 mejoró la calidad, pero el costo es
significativo. Tras descartar, en otro proyecto siguen saliendo observaciones similares (solo 2 proyectos; falta saber si
eran del mismo concurso o consultor, que es como se guarda el aprendizaje). Sigue probando.

## Respaldo diario y refuerzo de los descartes — 2-ene-2027 (VB del usuario)

**Respaldo (`respaldo.py`):** Railway Hobby no tiene respaldos programados (exigen Pro). Una vez al día, con la app despierta,
`_lanzar_respaldo_si_toca()` (main.py) corre `respaldo.py` en un proceso aparte y copia al bucket `respaldos` de Railway:
la tabla `storage` completa (`datos/AAAA-MM-DD.jsonl.gz`, 30 días) y cada documento una sola vez (`archivos/`; lo borrado en la
app se elimina 30 días después). No copia la clave de sesiones. Estado en `/admin/diagnostico` ("Último respaldo") y botón
"Descargar respaldo" (solo datos). Variables `RESPALDO_*` de la app, por referencia al bucket. Estimado: <USD 0,20/mes.
Restaurar: `python respaldo.py restaurar "postgresql://..." [AAAA-MM-DD | archivo.jsonl.gz]`; probado en local con resultado
idéntico. Acepta el archivo de "Descargar respaldo": los documentos salen del bucket; sin acceso a él, repone solo los datos.

**Descartes:** en dos proyectos del MISMO concurso se repetían observaciones ya descartadas. Los descartes llegaban, pero en
el system, antes de normativa y documentos, con una instrucción blanda y solo el último párrafo. Ahora los del mismo ítem
van al final del mensaje (`_bloque_descartes`), justo antes de los criterios del revisor, y cada descarte nuevo guarda también
el `problema` detectado. Se mantiene el tope de 10 + 10. Falta ver con IA real si bajan las repeticiones, y vigilar que no se
omitan observaciones válidas parecidas. Estimado: hasta +USD 0,08/proyecto.

## Para continuar (2-ene-2027)

Todo publicado en `main`. El usuario prueba con proyectos reales y comenta; esperar su reporte antes de tocar.

**En prueba:**
1. Descartes al final del mensaje: ¿dejan de repetirse en otro proyecto del mismo concurso? ¿Se omite alguna válida parecida?
2. Reposo de la app (lunes a viernes 9-20 h despierta): primera visita del día ~3 s. Si reporta un error al abrir, pedir la hora.
3. Respaldo diario: ver "Último respaldo" en `/admin/diagnostico`. Primera copia completa: 2.475 documentos en 274 s.
4. Lo que queda de "Para continuar (29-dic-2026)", puntos 1 a 5 ("Reabrir" ya confirmado por el usuario).

**Próximo:** hacia mediados de enero, primer uso de "Dar por terminado" (concurso 202-2026). Antes: último respaldo completo y
sin proyectos en subsanación; después: comprobar que se liberó. "Eliminar" concurso NO borra proyectos; se queda donde está.

**Por decidir (usuario):** biblioteca normativa (+USD 0,93/proyecto): mantener o recortar por ítem; le preocupa el costo de la IA.

**Ofrecido, sin aprobar:** reposo en InformesCNR_GORE y StoryFlow (~USD 5,8 por ciclo entre ambos), y lo listado el 29-dic.
