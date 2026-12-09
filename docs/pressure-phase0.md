# Pressure: protocolo de Fase 0

Base congelada: `9135afc812c1e42a41f1f9ef49b0fd6ad336aa4a` de
`larpcity/larp`. Este documento es un plan de medición, no evidencia de mejoras.
No se cambia la política de memoria antes de completar y revisar el baseline.

## Estado inicial

Inspección del 8 de diciembre de 2026, hora de Mazatlán:

| Dato | Estado observado |
|---|---|
| GPU | RTX 4060 Laptop, 8188 MiB físicos reportados por NVIDIA |
| Driver | 621.47 |
| CPU | i7-13700H, 14 cores / 20 hilos lógicos |
| RAM física visible | 25,552,216,064 bytes (23.80 GiB) |
| Shader heap de NVIDIA | `nv-profile` reporta 1024 MiB sobre `larp.exe` |
| Adaptador preferido | Preferencia de Windows de alto rendimiento configurada para el ejecutable instalado; verificar adaptador efectivo en el log de cada binario medido |
| DLSS y juego | Ejecutable del usuario y `bin/dlss/nvngx_dlss.dll` presentes; no se copian al repositorio |
| Pagefile | Gestionado por sistema en NVMe; 4608 MiB asignados, insuficiente para el protocolo de 16–32 GiB |
| Energía | Corriente conectada, plan de máximo rendimiento |
| Térmica | Usuario confirma base elevada; curva fija de ventilador pendiente |
| Defender | Cmdlet y proveedor de Defender no disponibles en esta sesión; exclusión no verificada |
| Ruta/guardado | Solo inicio del juego; falta guardado que permita las cinco escenas |
| Rendimiento inicial | Usuario refiere aproximadamente 20 fps conduciendo; sin captura, no es baseline |

La instalación encontrada identifica un build anterior de upstream. No mezclar
sus resultados con el binario compilado de la base congelada. Mantener el
original intacto y medir en una copia externa preparada por el arnés.

## Estado actual de preparación

El estado inicial anterior se conserva como registro histórico. Se integraron
[PR #2](https://github.com/Alemsiano/larp-pressure/pull/2) (`080c417`, marca Pressure)
y [PR #4](https://github.com/Alemsiano/larp-pressure/pull/4) (`1e5d7ba`, arnés de
Fase 0), ambos con CI correcto. La base de comparación sigue siendo `9135afc`.

| Condición | Estado actualizado |
|---|---|
| Ventilación | El usuario confirma ventiladores al máximo y fijos; confirmación del operador, sin lectura nativa de curva o RPM |
| Defender | Motor no disponible en la inspección; exclusión no aplicable, no se añadió ninguna exclusión |
| Pagefile configurado | Por elección expresa del usuario: tamaño personalizado en NVMe, inicial 16384 MiB y máximo 32768 MiB; gestión automática desactivada |
| Pagefile activo | Tras el reinicio del 9 de diciembre de 2026, se verificaron 16384 MiB asignados en NVMe; máximo configurado 32768 MiB |
| Ruta de 60 minutos | Sigue pendiente el guardado y la definición de las cinco escenas reproducibles |

El tamaño personalizado sustituye la condición inicial de gestión automática
por autorización del usuario. El reinicio y la comprobación del estado activo
ya se realizaron; registrar igualmente tamaño asignado, límite de commit y uso
en cada corrida. No se ha completado el baseline ni se acreditan mejoras.

La [exploración P6-D6 del 9 de diciembre](pressure-phase0-observation.md) fue
**rechazada**: regresiones inmediatas comunicadas por el operador, sin ruta de
60 minutos ni PresentMon. Sus medidas de preparación y memoria no rellenan la
matriz de baseline ni habilitan los cambios futuros del mapa técnico.

La [pareja exploratoria caliente 2000/2396 MiB](pressure-warm-stream-observation.md)
registra una mejoría funcional comunicada por el operador en B y tirones
persistentes. Sus condiciones temporales no quedaron igualadas; solo B permite
pacing descriptivo corto. Tampoco completa el baseline ni cambia los requisitos.

Los nuevos síntomas comunicados, los indicios de streaming de la instalación
anterior y la reproducción de giros de cámara están en el
[plan de diagnóstico visual](pressure-visual-diagnostics.md). Esa sesión usa
caché caliente y FG activo, y no sustituye las mediciones de esta fase.

## Puertas de entrada

1. Consultar `bin/larp.exe nv-profile`. Solo si no reporta 1024 MiB, ejecutar
   `bin/larp.exe nv-profile --mb 1024` en PowerShell administrador y consultar
   de nuevo. Aplicarlo al ejecutable medido, no a otro nombre.
2. Configurar alto rendimiento para la ruta exacta del ejecutable medido y
   confirmar NVIDIA en su log. Una copia staged tiene otra ruta de Windows.
3. Resolver el pagefile en NVMe antes de medir. Registrar tamaño asignado,
   límite de commit y uso al inicio/final. No reiniciar Windows desde el arnés.
4. Verificar la exclusión acotada de Defender para la caché de prueba. Si
   Defender no existe o está sustituido, documentar el producto/estado real.
5. Fijar streaming en 2000 MiB, mips retenidos en 512 MiB y card budget
   explícito. En esta primera campaña interpretar conservadoramente el límite
   de 7.2 GB como **7,200,000,000 bytes**: `floor(7200000000/1048576) = 6866 MiB`.
   Reportar bytes y GiB para que una futura decisión de unidades sea visible.
   Este valor es una condición experimental, no una nueva política automática.
6. Mantener corriente, plan, ventilación, temperatura inicial y overlays
   constantes. Registrar potencia, clocks y temperatura durante toda la sesión.
7. Usar `series-s.cmd`, salida 1920x1080, DLSS Performance y FG apagado.
   Confirmar resolución interna efectiva en cada corrida; no inferirla del
   nombre del preset. Esperar compilación al 100 % antes de iniciar la ruta.
8. Verificar dependencias de la copia: DLSS, runtime D3D12 y replacement
   shaders procedentes del mismo build. Guardar hashes y procedencia.

El `launch.ps1` del paquete inspeccionado borra todas las `LARP_*` heredadas.
Además, su parser de `options.ini` solo admite `frame_rate` y `stream_budget`.
Agregar `card_budget` allí provoca un error. El arnés debe aplicar overrides
después de los defaults y pasar `--card-budget` al CLI en una copia del runtime.
No basta exportar workers en el shell antes de ejecutar `series-s.cmd`.

## Matriz de compilación

| Run | Preload | DirectStorage | Frío LARP | Tiempo compilación | Commit pico | Validez |
|---|---:|---:|---|---|---|---|
| P6-D6 | 6 | 6 | carpeta nueva | pendiente | pendiente | pendiente |
| P6-D8 | 6 | 8 | carpeta nueva | pendiente | pendiente | pendiente |
| P8-D6 | 8 | 6 | carpeta nueva | pendiente | pendiente | pendiente |
| P8-D8 | 8 | 8 | carpeta nueva | pendiente | pendiente | pendiente |
| P10-D6 | 10 | 6 | carpeta nueva | pendiente | pendiente | pendiente |
| P10-D8 | 10 | 8 | carpeta nueva | pendiente | pendiente | pendiente |

Hacer tres repeticiones por combinación en orden balanceado; alternar el orden
entre bloques y volver a la misma temperatura inicial. Carpeta nueva de LARP
no demuestra caché fría del driver: registrar ese estado por separado sin
borrar la caché original. Guardado, settings, binario, driver y resolución
deben coincidir. El coste aproximado de 0.5 GB por worker es una hipótesis que
la medición debe comprobar. Reserva de stack no equivale a commit consumido.

Marcar inicio y fin reales de compilación; si solo se dispone de tiempo de
lanzamiento a 100 %, etiquetarlo como tal. Elegir el punto más rápido que
respete los límites de commit; mostrar curva tiempo/commit y dispersión de las
tres repeticiones. Los overrides 8/10 son experimentos: no elevar defaults de
24 GB sin evidencia.

## Ruta de 60 minutos y fidelidad

Esta plantilla temporal no define todavía una escena reproducible. Faltan
guardado, punto de partida, vehículo, cámara y trayecto concretos del usuario.
Hasta fijarlos, toda captura es **exploratoria** y no habilita Fase 1.

| Minutos desde route-start | Segmento | Evidencia fija |
|---|---|---|
| 0–12 | Ciudad densa, recorrido acordado | captura C1 al checkpoint acordado |
| 12–24 | Conducción rápida, mismo vehículo y trayecto | captura C2, límites de streaming marcados |
| 24–36 | Interior, entrada y salida repetibles | captura C3 |
| 36–48 | Agua y reflejos, misma cámara | captura C4 |
| 48–60 | Regreso y corte de cámara acordado | captura C5 |

Recargar el mismo guardado antes de cada run y registrar su hash local, hora,
clima, cámara y tráfico si son controlables. Si no lo son, documentar variación
y ampliar repeticiones. No publicar guardados ni assets. Capturas antes/después
deben verificar sombras RT **y** reflejos, mips, texturas, HUD, LOD y distancia.
Quitar reflejos RT no puede aprobar este criterio de fidelidad.

Tras elegir workers, una palanca por corrida contra un control idéntico:
`stream_budget`, `card_budget`, `LARP_TEXTURE_DETAIL`, `LARP_KEPT_MIPS_MB`,
`LARP_RT_WHOLE`, `LARP_CVV`, `LARP_RESIDENCY_PRIORITY`,
`LARP_MEMORY_ORPHANS`, `LARP_HOST_RAM_FLOOR_MB`,
`LARP_DSTORAGE_STAGING_MB` y `LARP_PIPELINE_BLOBS_MEMORY_MB`. Registrar el valor
efectivo/default de la base antes de elegir el nivel B. Incluir un control
intercalado, caché y resolución interna iguales; un fallo revierte el experimento
antes del siguiente. Cambios de textura se juzgan también por fidelidad.

## Resultados requeridos

| Métrica de la ruta | Baseline | Criterio de aceptación |
|---|---|---|
| Duración sin crash | pendiente | 3600 s, sin 0x887A0005, 0x887A0006, -1073740791 |
| VRAM dedicada / adaptador total | pendiente | indicar ambos; total ≤7.2 GB en interpretación conservadora |
| Commit privado pico | pendiente | ≤20 GB; registrar bytes y GiB |
| Crecimiento pagefile asignado y usado | pendiente | ≤4 GB, reportar ambos por separado |
| FPS medio / 1% low | pendiente | 1% low ≥30 fps |
| p99 app / p99 display | pendiente | candidatos futuros: p99 ≤baseline ×1.10 a igual resolución interna |
| Intervalos >250 ms | pendiente | ningún hitch nuevo fuera de límites de streaming |
| Potencia / clocks / temperatura | pendiente | correlacionar hitches con throttling |
| Compilación fría | pendiente | no peor que mejor punto válido de la matriz |
| Código de salida real | pendiente | no tomar el exit del wrapper con `pause` como el del juego |
| Referencia 16 GB / Series X / 4K | pendiente | sin regresión; requiere otro equipo |

FPS de app = 1000 × N / suma de intervalos en ms. 1% low = 1000 dividido entre
la media de los peores `ceil(N×0.01)` intervalos. Declarar método de percentil;
el analizador heredado usa `round(p×(N−1))`. Separar swapchain principal, app y
display. No eliminar outliers ni hitches de los datos.

VRAM de `nvidia-smi` es total de adaptador, no memoria exclusiva del proceso
en WDDM. Commit privado no es working set. Los picos muestreados de VRAM son
cotas inferiores: publicar cadencia y huecos. Invalidar PresentMon si informa
eventos/buffers perdidos u overflow. Mantener stdout/stderr además del CSV.

El arnés y sus comandos viven en [tools/pressure](../tools/pressure/README.md).
El mapa y orden de investigación están en
[pressure-memory-map.md](pressure-memory-map.md). Solo después de completar
estas tablas se propone un PR de política, reclaim o pacing. No hay release
estable ni promesa de 30 fps basada en la observación inicial de 20 fps.

## Verificación de la preparación

Sobre el código de la base congelada, con `RUSTUP_TOOLCHAIN=stable`,
`rustc 1.100.1 (20ddd0171 2026-11-25)` y MSVC x64:

- `cargo test --workspace`: 1134 passed, 0 failed, 52 ignored.
- `cargo check --workspace --features diagnostics`: correcto.
- `cargo build --release -p larp`: correcto.
- SHA-256 del ejecutable local de baseline:
  `20FEED98FD4F1CA5927D06D1D71F95ABB2E7027399E20E29896D27FB27B98999`.

El ejecutable y sus replacement shaders se conservan fuera del repositorio.
Estos checks no acreditan juego, AMD wave64, 60 minutos ni criterios de
rendimiento. Las advertencias existentes de dependencias y APIs deprecadas no
se modificaron en esta preparación.
