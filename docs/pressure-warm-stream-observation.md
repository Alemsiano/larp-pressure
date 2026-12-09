# Pressure: comparación exploratoria de streaming con caché caliente

Ensayos A/B del 9 de diciembre de 2026. B muestra una señal funcional favorable
según el operador, con tirones persistentes. **No es un baseline aceptado, una
política óptima ni un perfil por defecto**. El
[ensayo anterior rechazado](pressure-phase0-observation.md) sigue como registro.

## Configuración verificada y condiciones que variaron

Ambas copias usan la base fijada `9135afc812c1e42a41f1f9ef49b0fd6ad336aa4a`.
No incorporan cambios posteriores de `upstream/main`, observado en
`1243a7b09f00129114726d15fea8db49b944b666`.
SHA-256 del ejecutable:
`20FEED98FD4F1CA5927D06D1D71F95ABB2E7027399E20E29896D27FB27B98999`.
La única diferencia configurada verificada es el presupuesto de streaming:

| Condición | A | B |
|---|---|---|
| Streaming explícito | 2000 MiB | 2396 MiB, nivel observado en el paquete original, no óptimo demostrado |
| Perfil / workers | Series S; preload 6, DirectStorage 6 | Igual |
| Card budget / techo de mips retenidos | 6866 MiB / 512 MiB | Igual |
| Salida / render del log / upscaler | 1920×1080 / 960×544 / DLSS Performance; FG apagado | Igual |
| Equipo | RTX 4060 Laptop 8188 MiB, driver 621.47; i7-13700H; RAM visible 23.80 GiB | Igual |
| Preparación | Pagefile activo 16384 MiB en NVMe, máximo 32768 MiB; NVIDIA shader heap 1024 MiB; corriente y ventilación fija confirmadas | Igual |

Se verificaron idénticos los 16 archivos del seed de datos/guardados, los 243
replacement shaders y el inventario inicial de caché: **93807 archivos**,
4187862616 bytes. Digest canónico SHA-256 del inventario:
`2bdd0f6534e0af0c9fa645dc40a5f10a71e0aeec102e0b01bfc18a58b8a71d96`.
Cada copia conserva sus archivos propios; la fuente no se modifica. Esto no
iguala la caché del driver/sistema ni acredita compilación fría: ambos tiempos
de compilación fría quedan `null`.

Los intervalos reales entre mundo listo y `route-start` **no coincidieron**:

| Ensayo | Mundo listo UTC | `route-start` UTC | Intervalo registrado |
|---|---|---|---:|
| A | 09:50:05.335806 | 09:51:28.783764 | 83.448 s |
| B | 10:05:12.969456 | 10:07:17.288991 | 124.320 s |

Son marcas del log/colector, no una duración exacta de conducción. El marcador
`scene` de A se escribió tarde y no fija el comienzo conductual. B tuvo más
tiempo desde mundo listo. Se repitió la misma vuelta A/B; faltan velocidad,
tráfico y cámara controlados, slot identificado y repetición en orden inverso.
Las cachés globales no se igualaron. No se atribuye causalidad exclusiva al presupuesto.

## Resultado funcional comunicado por el operador

| Aspecto | A: 2000 MiB | B: 2396 MiB |
|---|---|---|
| Texturas y sombras | Muchos parpadeos/pop-in; gran parte de las texturas recupera detalle al avanzar | Sin defectos notorios en este recorrido corto |
| Motor y animaciones | Motor inicialmente ausente, vuelve tras unos metros; animación de entrada ausente | Motor y animaciones de entrada/salida normales **desde el primer intento**, confirmado después |
| Fluidez | Tirones y pop-in al regresar | Bastantes tirones persistentes |

El operador afirma que permaneció en el juego durante toda la vuelta de B.
Es un reporte del operador; no hay traza independiente de foreground/input.
No acredita fidelidad perfecta, ausencia de fallos tardíos ni estabilidad.

## Pacing descriptivo de B; A no admite comparación

En A, PresentMon no terminó en los 10 s posteriores a la salida del juego y
el colector lo detuvo forzadamente. Su CSV existe, pero FPS, 1% low y p99 no
son utilizables. No se calcula una diferencia de pacing entre A y B.

En B, el helper detuvo PresentMon con ambos códigos en 0 antes de cerrar el juego;
proceso y launcher también salen con 0. El CSV tiene un PID y swapchain, intervalos
positivos, tiempos/QPC coherentes y ningún aviso de pérdida ETW u overflow.

| Captura completa de B | Valor descriptivo |
|---|---:|
| Duración entre timestamps / intervalos | 200.864 s / 3787 |
| FPS medio / 1% low | 18.850 / 1.596 fps |
| p99 / máximo | 97.283 / 11139.482 ms |
| Intervalos de presentación mayores de 250 ms | 21 |

Se conserva el CSV completo, incluidos límites de captura y comunicación de
estado; no se recortan outliers. 1% low es `1000 / media` de los peores
`ceil(N×0.01)` intervalos en ms; p99 usa el índice `round(0.99×(N−1))`.
El máximo ocurre entre **10:07:34.995 y 10:07:46.135 UTC**, unos 172 s antes
del registro de fin/feedback. Los 21 terminan antes de los últimos 30 s del
CSV, usando el final de cada intervalo como regla de inspección; ninguno se
descarta. Distribución: 14 de 250–500 ms, 4 de 500–1000 ms, 2 de 1–2 s y 1 de más de 5 s.

En ese máximo coinciden RAM disponible de aproximadamente 256–712 MiB y
relojes GPU medianos de 210 MHz, potencia mediana de 10.69 W. Son muestras de
1 Hz: no demuestran paging causal ni un evento de foco. Los 244.772 ms de
`msGPUActive` del frame no describen todo el intervalo de 11.139 s. El
GPU-busy del HUD tampoco es ocupación de cores ni prueba de cuello CPU/GPU.

## Memoria y límites del ensayo

| Pico observado | A, proceso | B, proceso completo | B, ventana PresentMon |
|---|---:|---:|---:|
| Commit privado | 18.507 GB | 20.022 GB | 19.674 GB instantáneo muestreado |
| VRAM total del adaptador | 6263 MiB | 7126 MiB | 6977 MiB |
| Aumento de pagefile usado / asignado | 433 / 0 MiB | 829 / 0 MiB | No calculado por ventana |

Los procesos tienen duraciones diferentes; B quedó abierto otros 173.767 s
tras detener PresentMon. Los picos de commit de proceso son high-watermarks del SO;
la ventana B usa PrivateUsage instantáneo. No son deltas causales pareados.
GB significa bytes decimales: 7126 MiB son 7.472 GB y 6977 MiB son 7.316 GB;
estos valores y 20.022 GB no acreditan los umbrales SI de 7.2/20 GB.
En B hubo un hueco de memoria de 6.407 s fuera de la ventana PresentMon y
faltan 35.954 s de GPU antes de salir. Dentro de esa ventana ambos sensores
mantienen cobertura a 5 s. Los picos muestreados siguen siendo cotas inferiores.
Los pools alcanzan 2000/2000 y 2396/2396 MiB; los máximos son 73569517 y
73737490 rechazos/60 s, respectivamente, con cero por espacio del arena en
esos informes. Esto no equivale a VRAM agotada.

## Procedencia y siguiente evidencia necesaria

SHA-256 de fuentes conservadas localmente; no se publican raws, assets,
guardados, imágenes, rutas privadas ni identificadores de dispositivo:

| Fuente | SHA-256 |
|---|---|
| A `play.log` | `aac4ebe431421add9a76ebf46dfbf55a543c113c2412886e708362f54ffa4eda` |
| A `memory.csv` | `e6f1046128bb775c60bacfef8c429219d3fdd3b8e8709000a07381922323a30f` |
| A `gpu.csv` | `0be892c13f31d2431e5a6bf9bb38221b528a86a1dd31aec9a7fbcd3169f24c5e` |
| B `play.log` | `7e75e786002a673129e949bc812d16f072c732fe128b5d2847058b0e75ad14b3` |
| B `memory.csv` | `fe279ed044dd0c24e3f79f004a6bc2a8ae0c5efdf9f5a7dc66bbbedf187f012b` |
| B `gpu.csv` | `ed2c49318cf49ea0c3b37fed8c034b5a02a4a07febbc072b50e4604daf7466c1` |
| B `frames.csv` | `cd027eed793175476846df61f05872a4e9cdbe6c2a26c89495c2d3d395011e6b` |

Evidencia ETW adicional, con perfiles/herramientas adecuados, deberá distinguir
CPU/scheduling por hilo, hard faults e I/O por archivo, colas/fences/residencia
GPU y foco/input reales. No se atribuye esa cobertura al smoke actual de WPR.
Esta pareja no completa los 60 minutos, la curva fría ni cinco escenas de
fidelidad. Se mantiene el [protocolo de Fase 0](pressure-phase0.md); no se
promueve 2396 MiB a default ni se habilita una política runtime por este registro.
