# Inventario normativo por ítem — v2 (16-dic-2026), con respuestas del usuario

Alcance: la app revisa **tecnificación** (+ obras anexas: acumuladores/tranques, compuertas, desarenadores,
invernaderos, SCALL). Hasta hoy todos los proyectos son de **Pequeña Agricultura (PA)**. Fuente: carpeta Drive
"Manuales e Instructivos CNR". Sin NCh/ACI/Metalcon. Tamaños en caracteres de texto limpio; tokens ≈ car./3,1
(se calibra con la primera medición real). Sonnet 5.5: entrada sin caché USD 2/M; caché escritura 4/M, lectura 0,10/M.

## Reglas de armado
- **Bloque común** (pegado al SYSTEM_PROMPT, cacheado): lo que aplica a 3+ ítems.
- **Bloque del ítem** (último bloque, sin caché, como el piloto Hidrológico): el resto.
- Texto literal. Se quitan solo portada, índice, vistos/considerandos, firmas y tablas de "carpeta digital".
  Cuando un documento cubre obras que la app no revisa (canales, bocatomas, defensas fluviales, drenaje),
  se excluyen esos **capítulos completos**; nunca se recorta dentro de un capítulo que sí aplica.

## Bloque común (~65.000 car. ≈ 21.000 tokens ≈ USD 0,12 por proyecto)
| Documento | Qué entra | Car. |
|---|---|---|
| Manual Técnico de Tecnificación 2017 (Res 4599, vigente) | cap. 1-8 | ~14.000 |
| Instructivo Técnico Pequeña Agricultura 2024 | completo (incluye SCALL, invernaderos, acumuladores) | 15.000 |
| Instructivo Legal Pequeña Agricultura 2024 | completo | 21.900 |
| Manual Legal 967/2022 | tenencia de predios, tenencia de aguas, condiciones especiales (1 apéndice) | ~11.000 |
| FL-05 / FL-15 | superficie/rol; derechos por el solo ministerio de la ley | ~3.000 |

## Bloque por ítem — Revisión SEP
| Ítem | Texto completo que se agrega | Car. | USD/corrida |
|---|---|---|---|
| Plano de ubicación | nada (en común) | 0 | 0 |
| Identificación área de riego | DT-19 | 1.300 | 0,001 |
| Análisis hidrológico | ITT-01, DT-01, DT-02 (piloto) + **Balance Hídrico MDS** (instrucciones, planilla, Kc, resumen y ETo solo de la región del proyecto) | ~125.000 | 0,081 |
| Pruebas de bombeo | extracto Res DGA 1.238/564 (flujómetro). Sin documento CNR: criterio general (Porchet u otros) | 4.000 | 0,003 |
| Diseño hidráulico/agronómico | ITT-03, ITC-07 obras de arte (compuertas, desarenadores), ITC-08 acumulación (tranques), DT-04, DT-05, Instructivo Invernaderos 3377/2025 | ~114.500 | 0,074 |
| Diseño fotovoltaico | **no hay documento CNR de FV en la carpeta** (DT-09 es red eléctrica, no solar) | 0 | 0 |
| Estudios complementarios | geotecnia/estabilidad de ITC-07/08 | ~10.000 | 0,006 |
| Especificaciones técnicas | ITC-04 + DT-06 sin capítulos de canales, bocatomas/defensas fluviales y drenaje | ~129.000 | 0,083 |
| Cronograma / Cubicaciones / Coherencia* | nada (en común) | 0 | 0 |
| Presupuesto | ITT-04, ITC-06, FT-01, DT-18 completo | ~175.000 | 0,113 |
| Presupuesto eléctrico | DT-09 Parte I (diseño) + Parte II (revisión) + precios unitarios (OCR, el PDF no trae texto) | ~160.000 | 0,103 |
| Cotizaciones/facturas | secciones de cotizaciones ITT-04/ITC-06 | ~5.000 | 0,003 |
| Declaración IVA | sección IVA Manual Legal | ~2.000 | 0,001 |
| Planos tecnificación | sección planos ITT-03 | ~5.000 | 0,003 |
| Planos obras civiles | ITC-05 | 21.600 | 0,014 |
| Memoria de superficies | ITT-02, DT-04, DT-12, FT-04 | ~29.700 | 0,019 |
| Estudio de suelos | DT-03, DT-17, DT-19, DT-20 pp. 12-46 (pendiente: el PDF es solo imagen y pesa 12,9 MB) | ~121.000 | 0,078 |
| *Coherencia | **Reglamento Ley 18.450** | 92.500 | 0,059 |
| **Total si se corren los 19** | | | **≈ 0,64** |

## Bloque por ítem — Modificaciones
| Ítem | Agregar | USD/corrida |
|---|---|---|
| mod_solicitud, mod_coherencia | Instructivo Modificaciones Res 3661/2021 + Reglamento | 0,073 c/u |
| mod_diseno | igual que Diseño SEP | 0,074 |
| mod_presupuesto | igual que Presupuesto SEP | 0,113 |
| mod_especificaciones | igual que Especificaciones SEP | 0,083 |
| mod_planos | ITT-03 planos + ITC-05 | 0,017 |
| mod_cubicaciones, mod_cronograma, mod_otros | nada | 0 |

## Costo
- SEP, 19 ítems: +0,64 + 0,12 común ≈ **+USD 0,76 por proyecto (+64 % sobre ~1,19)**. Supera el 25-40 % estimado
  antes: el aumento viene de Balance Hídrico, Reglamento, DT-09, DT-18 y DT-06 casi completos y los instructivos PA.
- Proyecto típico (13 ítems, sin proyecto eléctrico ni invernadero): ≈ +0,55 (+45 %).
- Completo sin quitar capítulos de obras no revisadas: DT-06 +0,045 y DT-09 +0,09 por corrida adicionales.
- Ahorro sin perder calidad: cargar ITC-07/08, Invernaderos, DT-20 y DT-09 solo si el expediente trae esas obras.

## Excluidos
- ITC-01/02/03 y Manual de Obras Civiles 2017: proyectos de obras civiles (canales), fuera del alcance de la app.
- Anexo 5 Evaluación Social, DT-24: evaluación económica, ningún ítem la revisa.
- IL-09 (certificación NCh), Manual de Supervisión (etapa de construcción), DS 53/2020 (bocatomas en cauce natural).
- Drenaje (ITD-02, DT-13, DT-14): solo si llega un concurso de drenaje.

## Pendiente
1. DT-20: el PDF es solo imagen (Drive no entrega texto) y pesa 12,9 MB (límite 10 MB). Hay que subir un PDF con
   las páginas 12 a 46 para hacerle OCR.
2. Diseño fotovoltaico: confirmar si existe algún documento CNR para FV.
