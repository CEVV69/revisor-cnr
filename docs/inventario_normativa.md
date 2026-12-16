# Inventario normativo por ítem (16-dic-2026) — para validar antes de construir

Base: carpeta Drive "Manuales e Instructivos CNR". Excluye NCh/ACI/Metalcon; legal solo agua, tierra y superficie.
Tamaños medidos sobre texto extraído (caracteres); tokens ≈ caracteres / 3,1. Precio Sonnet 5.5: entrada
sin caché USD 2/M, escritura caché 4/M, lectura caché 0,10/M.

## Cómo se arma
- **Bloque común** (va pegado al SYSTEM_PROMPT, se cachea 1 vez por proyecto, lo leen los 19 ítems): solo lo que
  aplica a 3+ ítems. Menos de 3 ítems sale más barato sin caché (escribir caché cuesta el doble).
- **Bloque del ítem** (último bloque, sin caché, igual que el piloto de Hidrológico): el resto.
- Texto literal oficial; se quitan portadas, índices, vistos/considerandos, firmas, tablas de "carpeta digital".

## Bloque común (~44.000 car. ≈ 14.200 tokens ≈ USD 0,08 por proyecto)
| Documento | Qué se incluye | Car. |
|---|---|---|
| Manual Técnico de Tecnificación 2017 (Res 4599) | cap. 1-8 (contenido exigido por capítulo, demanda, superficies, diseño, presupuesto) | ~14.000 |
| Manual Técnico de Obras Civiles 2017 (Res 4600) | cap. 1-9 y 11 (obras con mayores exigencias DGA) | ~16.000 |
| Manual Legal 967/2022 | solo tenencia de predios, tenencia de aguas y condiciones especiales (1 apéndice, no los 3 repetidos) | ~11.000 |
| FL-05 / FL-15 | declaración de superficie/rol; derechos por el solo ministerio de la ley (lluvia, vertiente, pozo doméstico) | ~3.000 |

## Bloque por ítem — Revisión SEP
| Ítem | Hoy tiene (checklist / resumen) | Agregar texto completo | Car. | USD/corrida |
|---|---|---|---|---|
| Plano de ubicación | checklist 449 | nada (Manual §3.1 / OC §4.1 en común) | 0 | 0 |
| Identificación área de riego | checklist 750 | DT-19 asimilación | 1.300 | 0,001 |
| Análisis hidrológico | piloto: ITT-01, DT-01, DT-02 | + ITC-01 (disponibilidad obras civiles) | 101.000 | 0,065 |
| Pruebas de bombeo | checklist 808 | extracto Res DGA 1.238/564 (flujómetro, rango 20-120 %, distancias) | 4.000 | 0,003 |
| Diseño hidráulico/agronómico | checklist 12.423, resumen ITT-03 | ITT-03, ITC-03 conducción, ITC-07 arte, ITC-08 acumulación, DT-04, DT-05 | 113.500 | 0,073 |
| Diseño fotovoltaico | checklist 2.351 | extracto DT-09 (capítulos FV) — **por definir** | ~25.000 | 0,016 |
| Estudios complementarios | checklist 616 | geotecnia/estabilidad de ITC-07/08 | ~10.000 | 0,006 |
| Especificaciones técnicas | checklist 1.379, resumen DT-06 5K | ITC-04 + selección DT-06 (208.000 completo) — **por definir** | ~44.000 | 0,028 |
| Cronograma | checklist 714 | nada (en común) | 0 | 0 |
| Cubicaciones | checklist 924 | nada (en común) | 0 | 0 |
| Presupuesto | checklist 2.770, resúmenes ITT-04, DT-18 | ITT-04, ITC-06, FT-01, selección DT-18 (129.000 completo) | ~79.500 | 0,051 |
| Presupuesto eléctrico | checklist 870 | extracto DT-09 presupuesto + DT-18 | ~15.000 | 0,010 |
| Cotizaciones/facturas | checklist 900 | secciones de cotizaciones ITT-04/ITC-06 | ~5.000 | 0,003 |
| Declaración IVA | checklist 508 | sección IVA Manual Legal | ~2.000 | 0,001 |
| Planos tecnificación | checklist 1.471 | sección planos ITT-03 | ~5.000 | 0,003 |
| Planos obras civiles | checklist 1.818 | ITC-05 planos | 21.600 | 0,014 |
| Memoria de superficies | checklist 973, resúmenes ITT-02, DT-04 | ITT-02, ITC-02, DT-04, DT-12, FT-03, FT-04 | 50.300 | 0,032 |
| Estudio de suelos | checklist 1.304, resumen DT-03 | DT-03, DT-17, DT-19 (DT-20 no se pudo bajar: 12 MB) | 71.300 | 0,046 |
| Coherencia | checklist 3.843 | nada (en común) | 0 | 0 |
| **Total 19 ítems** | | | | **≈ 0,35** |

## Bloque por ítem — Modificaciones
| Ítem | Agregar | USD/corrida |
|---|---|---|
| mod_solicitud, mod_coherencia | Instructivo Modificaciones Res 3661/2021 (20.900) | 0,014 c/u |
| mod_diseno | igual que Diseño SEP | 0,073 |
| mod_presupuesto | igual que Presupuesto SEP | 0,051 |
| mod_especificaciones | igual que Especificaciones SEP | 0,028 |
| mod_planos | ITT-03 planos + ITC-05 | 0,017 |
| mod_cubicaciones, mod_cronograma, mod_otros | nada | 0 |

## Costo estimado
- SEP: +0,35 (ítems) + 0,08 (común) ≈ **+USD 0,43 por proyecto** sobre ~1,19 → **+36 %** (dentro del rango 25-40 % dicho).
- Ahorro posible sin tocar calidad: incluir ITC (obras civiles) solo si el expediente trae planos/doc. de obras civiles,
  e ITT solo si es tecnificación → proyecto de tecnificación pura ≈ +0,33 (+28 %).
- Ahorro a medir después: sacar del SYSTEM_PROMPT los resúmenes que queden reemplazados por texto completo (~USD 0,05).

## Excluidos (y por qué)
- Balance Hídrico MDS, Anexo 5 Evaluación Social, DT-24: evaluación económica, no hay ítem que la revise.
- Reglamento Ley 18.450, IL-09 (certificación NCh + FL-13): legales; NCh excluidas.
- Manual de Supervisión: etapa de construcción (ya hay resumen).
- DS 53/2020 (aguas superficiales): solo aplica a bocatomas de OUA; queda fuera salvo que se pida.
- Por tipo de concurso (entran solo si el concurso es de ese tipo): ITD-02/DT-13/DT-14 drenaje, Instructivo
  Invernaderos 3377/2025, Instructivos Pequeña Agricultura 2024.

## Pendiente de validar por el usuario
1. ¿Manuales Técnicos 2017 (tecnificación y obras civiles) siguen vigentes junto a ITC 2019 / ITT 2017?
2. DT-06 (208.000), DT-18 (129.000) y DT-09 (390.000) no caben completos: ¿qué capítulos/partidas se usan de verdad?
3. Pruebas de bombeo: no hay documento CNR propio en la carpeta. ¿Existe en otra parte (bases)?
4. DT-20 (laderas, 12 MB): se puede leer parcial (primeras 80 páginas) o subir una versión liviana.
