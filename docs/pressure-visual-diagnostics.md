# Pressure: diagnóstico de texturas y giros de cámara

Este registro separa los síntomas del usuario, los indicios del log y las causas
todavía sin demostrar. No es un baseline ni una mejora de Pressure. La versión
observada es la instalación anterior `1.2.6-rc.1`; la comparación preparada usa
la base congelada `9135afc` de upstream. No se mezclan sus resultados.

## Síntomas comunicados

El usuario describe detalle de texturas que baja y sube, especialmente visible
en primeros planos. Después de unos minutos conduciendo aparecen superficies
con poco detalle, descritas como plastilina. Precisa que ocurre después de
30–40 minutos y solo lo ha observado conduciendo: suele recuperarse en unos
segundos; en una ocasión persistió hasta reiniciar el juego. También observa
sombras, reflejos e iluminación imperfectos al mirar hacia zonas que estaban
fuera de cámara. Sombras y reflejos se recuperan, pero mantienen baja calidad.
Son tiempos y observaciones del operador, sin capturas equivalentes ni marcas
sincronizadas. La sospecha de RT ausente o de carga limitada a la cámara no
constituye una causa confirmada.

## Indicios conservados de la instalación anterior

Inspección de solo lectura de `logs/play.log`, con marcas entre
`2026-12-09T06:19:17Z` y `2026-12-09T07:44:11Z`. El SHA-256 del log es
`0C1BC3B5DF75418ECC2EA471332886B69E1761D6911A681A166031A560DAFA57`.
Un informe local conserva hashes y fragmentos sanitizados; el log completo,
los ajustes y cualquier archivo del juego permanecen fuera del repositorio.

| Dato del log y línea | Observación | Alcance |
|---|---|---|
| Identidad, 49 | El banner declara `v1.2.6-rc.1` | No es el binario `9135afc` preparado para Fase 0 |
| Streaming, 72, 230, 1308 | Pool automático reducido de 3977 a 2396 MB; uso 2396/2396 MB y hasta 46,521,874 rechazos por presupuesto en una ventana de 60 s; cero por espacio del arena en esa ventana | Demuestra saturación del presupuesto del pool; no cuenta texturas únicas, bytes residentes únicos ni VRAM agotada |
| Commit, 251 | `used_mib=28403`, `limit_mib=28976`, `headroom_mib=573` | Commit del sistema, no commit privado del proceso; el pagefile nuevo sigue pendiente de reinicio |
| RT, 167 y 170 | Tier reportado `1.2` y ruta del host `on` | Soporte y ruta habilitados, sin acreditar fidelidad visual de sombras o reflejos |
| DLSS/FG, 231 y 238 | Render 960×544, salida 1920×1080, FG habilitado con un frame generado | Separar de la nueva campaña con FG apagado; no trasladar sus FPS a esa campaña |
| Caché, 203 | 6362 hits, cero misses de shader; `created_without_blob=0` | Sesión con caché caliente, sin evidencia válida de compilación fría |

Se conservan las unidades tal como las escribe cada mensaje (`MB` o `_mib`).
No se dispone de PresentMon, telemetría térmica ni código numérico de salida
de esta sesión. Su duración no acredita la ruta requerida de 60 minutos y no
hay imágenes sincronizadas que vinculen un rechazo concreto a un defecto.
Ya se registran rechazos durante el primer minuto: su presencia por sí sola
no explica por qué el síntoma se hace visible a los 30–40 minutos ni demuestra
crecimiento progresivo de memoria.

El presupuesto fijo de streaming de la Fase 0 es una condición experimental,
no una corrección de texturas. Reducir demanda o elevar un límite puede cambiar
rechazos, consumo y fidelidad en sentidos distintos; hace falta el A/B aislado
y no corresponde ajustar ahora la instalación original.

Los reportes upstream abiertos [#4171](https://github.com/larpcity/larp/issues/4171#issuecomment-7534362358)
y [#4216](https://github.com/larpcity/larp/issues/4216#issuecomment-7537170819)
describen síntomas y saturación de pool parecidos en tarjetas de 8 GB; no
confirman la misma causa de sombras/reflejos. [#3237](https://github.com/larpcity/larp/issues/3237#issuecomment-7526258142)
distingue borrosidad inicial y pérdida al volver a una zona. Son referencias
para comparar reproducciones, no validación de un arreglo en Pressure.

## Reproducción del síntoma antes de la ruta completa

Después de resolver las [precondiciones de Fase 0](pressure-phase0.md), usar el
mismo punto o estado inicial disponible. Si existe un guardado repetible,
identificarlo por hash. Esta prueba puede localizar el síntoma sin
un guardado urbano; no sustituye las cinco escenas ni los 60 minutos exigidos.
La ubicación y el recorrido deben indicarlos el operador, sin inventarlos.

1. Identificar localmente el guardado por SHA-256, si existe, y anotar punto
   de inicio, hora, clima, resolución interna efectiva, caché y configuración.
   Esperar compilación al 100 %. Mantener salida 1080p, DLSS Performance y FG
   apagado en las corridas nuevas; conservar el estado de la versión antigua
   como una observación separada.
2. En un punto seguro y reproducible, escoger una superficie cercana con
   textura, una sombra y un reflejo visibles, si están disponibles allí. Anotar
   orientación y referencias de cámara. Capturar el estado inicial y tras
   permanecer quieto 20–30 s.
3. Girar la cámara 180 grados y volver a la misma orientación sin desplazarse.
   Capturar al volver y a 1 s, 5 s y 20–30 s. Registrar por separado recuperación
   de textura, sombra y reflejo. No confundir movimiento de cámara con cambio
   de distancia o LOD geométrico.
4. Repetir el recorrido de conducción que indique el operador, incluyendo
   el intervalo autorreportado de 30–40 minutos, y volver al mismo punto y
   orientación. Registrar duración real y repetir la secuencia
   de espera y giro. Si aparece el defecto, marcar su instante y correlacionar
   con el log y la telemetría; no continuar variando presupuestos en esa corrida.
5. Repetir desde el mismo estado inicial documentado y caché comparable.
   Mantener clima, cámara, ajustes y temperatura inicial; declarar las
   variaciones que no se controlen.
   Comparar imágenes antes/después de la conducción, además de comparar builds.

Guardar las imágenes y los logs completos fuera del repositorio. Conservar
hashes, versión/commit, driver y configuración efectiva. El arnés actual mide
la ruta formal de 60 minutos: una reproducción parcial o con escena incompleta
debe quedar etiquetada como exploratoria, sin aprobar criterios de aceptación.

## Qué distinguir antes de cambiar código

| Hipótesis | Observación que orienta la investigación | Límite de la conclusión |
|---|---|---|
| Demanda de streaming superior al presupuesto | Pool lleno y rechazos coincidentes con pérdida de detalle; comparar antes/después de conducir y recuperación en reposo | El contador cuenta solicitudes/reintentos, no texturas únicas; no identifica por sí solo una fuga ni el presupuesto óptimo |
| Mips que oscilan o llegan tarde | Misma superficie, distancia y cámara; detalle que cambia o se recupera tras esperar | Una imagen blanda también puede proceder del reescalado temporal; separar textura base, normales, material y geometría |
| Estado o datos dependientes de cámara | Fallo reproducible al volver a la misma orientación, con tiempo de recuperación medido | No demuestra una técnica concreta, culling incorrecto ni ausencia de RT |
| Traducción de sombras/reflejos o datos de RT | Defecto persistente con memoria holgada y reproducción estable; inspeccionar la ruta de ray queries/AS y recursos en una captura apropiada | Soporte DXR o un indicador RT ON no acredita la corrección visual; la ausencia de DispatchRays tampoco descarta ray queries inline |
| Presión de commit y pacing | Headroom bajo, esperas o hitches coincidentes; registrar commit privado, sistema, pagefile, potencia y clocks | No atribuirlo a throttling, fuga o recompilación sin correlación temporal y evidencia del subsistema |

Priorizar primero la reproducción y la atribución del streaming que señala el
log. Registrar por separado los defectos temporales y la baja calidad que
permanece. La memoria holgada no descarta errores de shader ni comportamiento
o datos originales del título; tampoco es requisito para registrar esos
defectos en paralelo. No subir presupuestos, cambiar shaders ni retirar RT a
partir de estas hipótesis. Las rutas de código y los riesgos están en el
[mapa de memoria](pressure-memory-map.md).
