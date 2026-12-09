# Pressure: ensayo exploratorio rechazado de Fase 0

Registro del 9 de diciembre de 2026. **No es un baseline ni una mejora**.
El ensayo `exploratory02` terminó antes de la ruta urbana y fue rechazado por
regresiones funcionales comunicadas por el operador. No habilita Fase 1.

## Identidad y condiciones

Se midió una copia externa con el ejecutable upstream sin cambios runtime de
Pressure, base `9135afc812c1e42a41f1f9ef49b0fd6ad336aa4a`. SHA-256 de `larp.exe`:
`20FEED98FD4F1CA5927D06D1D71F95ABB2E7027399E20E29896D27FB27B98999`.
Los replacement shaders proceden del mismo build; sus hashes quedan locales.
No se publican ejecutables, assets, guardados, imágenes ni logs completos.

| Condición | Estado de esta exploración |
|---|---|
| Equipo | RTX 4060 Laptop 8188 MiB, driver 621.47; i7-13700H; RAM visible 23.80 GiB |
| Perfil y workers | Series S; preload 6 y DirectStorage 6 |
| Presupuestos explícitos | Streaming 2000 MiB; card budget 6866 MiB; techo de mips retenidos 512 MiB |
| Imagen | Salida 1920×1080; DLSS Performance; render efectivo 960×544; FG apagado |
| Host | Pagefile activo 16384 MiB en NVMe, máximo configurado 32768 MiB; corriente conectada |
| Preparación | NVIDIA shader heap 1024 MiB; preferencia GPU de alto rendimiento para la copia |
| Ventilación y Defender | Operador confirma ventiladores máximos/fijos y equipo elevado; probe observa Defender ausente, sin añadir exclusión |
| Instrumentación | `RUST_LOG=info` en el proceso padre; PowerShell 7.7; memoria y GPU muestreadas |

La caché LARP empezó vacía, pero el intento anterior pudo calentar la del
driver. Durante la compilación hubo pruebas pequeñas del arnés y revisión de
fuente/documentación; no builds Rust ni cargas GPU de perfilado. Por ello los
tiempos siguientes no sirven para elegir el óptimo de la matriz de workers.

## Cronología y medidas observadas

Las marcas son UTC, extraídas del log final; no se inventó ni retrodató un
marcador `compilation-done`. La compilación inicial tiene dos lotes: liberar el
menú no significa que las fases de render del mundo estén listas.

| Hito del log | UTC | Intervalo e interpretación |
|---|---|---|
| Inicio de workers | 08:15:43.810344 | Seis workers; punto inicial observado |
| Cola inicial completada, entrada al menú | 08:37:55.756231 | 22 min 11.946 s desde workers; 60619 pipelines completados en ese lote |
| Fases de render del mundo listas | 08:59:17.786701 | El log declara 1263315 ms de espera de la segunda cola: 21 min 3.315 s |
| Fin del colector | 09:06:47.194807 | Cierre normal solicitado por el operador; proceso y launcher salen con 0 |

Workers → mundo listo suma 43 min 33.976 s, con cargas y demora de menú;
no es tiempo puro de traducción. Los campos de tiempo acumulado por hilo no
se suman como duración de pared. Solo hubo **7 min 29.408 s desde mundo listo
hasta el fin del colector**, sin comenzar la ruta formal.

| Medida | Resultado observado |
|---|---:|
| Commit privado máximo registrado por el SO | 18955055104 bytes = 18.955 GB = 17.653 GiB |
| VRAM total del adaptador, pico muestreado | 6244 MiB = 6.547 GB = 6.098 GiB |
| Pagefile asignado, inicio y máximo observado | 16384 MiB; crecimiento 0 MiB |
| Pagefile usado, inicio → pico | 114 → 419 MiB; aumento 305 MiB |
| Picos GPU muestreados | 63.69 W; 67.5 °C; reloj gráfico 2490 MHz |
| FPS, 1% low y p99 de PresentMon | **No disponibles** |

No hubo `route-start`, `route-end` ni captura PresentMon. Los resúmenes de
frames del log **no sustituyen una captura PresentMon**. Salida 0 y
`collector_error=null` no acreditan estabilidad de 60 minutos ni corrección.

La memoria tiene 3047 muestras durante 3065.784 s, con tres intervalos mayores
de 5 s (máximo 5.776 s). GPU tiene 3053 filas completas, intervalo máximo
1.032 s; se excluye una fila final incompleta y faltan **15.554 s de sensores
al final**. Los picos muestreados son cotas inferiores. La VRAM incluye otros
procesos y el driver; el uso del pagefile es del sistema, no solo del proceso.
Estos sensores por sí solos no establecen ni excluyen throttling.

## Síntomas e indicios que quedan separados

El operador informa texturas con aspecto de plastilina inmediatamente al salir
de la vivienda inicial, audio del motor ausente y animaciones de entrar/salir del
vehículo ausentes. Son observaciones del operador, no causas demostradas.
La reproducción no conserva un guardado y recorrido equivalentes para A/B.

En el log de las 09:00:23.310926 UTC, el pool está en 2000/2000 MB y hay
**56613793 rechazos por presupuesto en los últimos 60 s**, con cero rechazos
por espacio del arena. Son solicitudes/reintentos, no texturas únicas ni bytes
residentes únicos. El mensaje escribe MB; el argumento de presupuesto usa MiB.
La disponibilidad de VRAM del adaptador y el cupo del pool son medidas distintas.
Este indicio no prueba fuga, VRAM agotada, ausencia de RT ni la causa del audio
o de las animaciones. La configuración exploratoria queda retirada del uso
cotidiano por su fallo funcional. El requisito de partida de 2000 MiB queda
documentado; este ensayo no lo valida como configuración apta ni habilita Fase 1.

Se lanzó otra copia externa del paquete original `v1.2.6-rc.1`, con caché
caliente y guardados propios del control; la instalación fuente permanece
intacta. Tras cargar, el operador confirmó que dejó de observar las tres
regresiones inmediatas —texturas, audio del motor y animaciones de entrar/salir—
y que volvió al comportamiento habitual. Es una comprobación funcional breve,
no una prueba de estabilidad de 60 minutos ni de fidelidad visual perfecta.
Este control cambia versión, ajustes y caché a la vez: no aísla una causa ni
el efecto de `stream_budget=2000`. No se cambió código GPU para este ensayo.

## Fuentes locales y estado pendiente

El informe local de análisis conserva cronología, cobertura y procedencia.
Los siguientes SHA-256 identifican evidencia fuera del repositorio, sin
publicar rutas privadas ni contenido crudo:

| Fuente | SHA-256 |
|---|---|
| `play.log` final | `f9470973ac1d853b0f317c15d8266c6ecd68170a3287161817e29cdea05c7095` |
| `memory.csv` | `5c8cef99fb8bc77ffa9d9b97409c7b8c0a3bf0742ffa1bc39796e477f3f3bd92` |
| `gpu.csv` | `4c5af6d6213262dd47ce4733933cb384673c50082d3cf844dcd4d77fbe596448` |

Siguen pendientes el guardado, las cinco escenas, los 60 minutos, la matriz
de workers y todos los criterios de fidelidad/pacing. Se mantiene el
[protocolo de Fase 0](pressure-phase0.md) y el
[orden de investigación futuro](pressure-memory-map.md). Este registro no
elige presupuesto óptimo, propone un arreglo ni acredita una mejora runtime.
