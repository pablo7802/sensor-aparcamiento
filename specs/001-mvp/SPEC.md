# Especificación 001 — Etapa 1: lectura del sensor en consola

**Estado:** Aprobada · 2026-12-15
**Constitución:** [`../CONSTITUTION.md`](../CONSTITUTION.md) v1
**Plataforma:** Raspberry Pi Pico (RP2040) + Zephyr RTOS + C
**Sensor:** SHARP 2Y0A21 F 4X B (versión analógica GP2Y0A21YK0F)

> Definición de esta etapa con las decisiones tomadas: salida
> **raw + mV + cm aprox.**, lectura **filtrada a 10 Hz**, estados
> **`OUT`/`TOO_CLOSE`**, y **sin LED**. Esto recorta la constitución §5
> para esta etapa: la telemetría final con campo `zona` y el LED por
> zonas quedan para etapas posteriores.

---

## 1. Alcance

### 1.1 Incluye

- Arranque de la aplicación Zephyr en la Pico (RP2040), alimentada por USB.
- Lectura del SHARP por **GP26/ADC0**, a través del divisor ~1/2, con GND
  común y VCC a VBUS/5 V.
- Muestreo del ADC cada 50 ms (20 Hz), filtrado y emisión por consola
  **USB CDC a 10 Hz**.
- Cada línea muestra: tiempo, cuentas crudas del ADC, tensión filtrada
  referida al sensor (mV), y distancia aproximada en cm **o** el estado
  inválido que corresponda.
- Tratamiento de muestras inválidas y de errores del ADC sin detener el
  sistema.

### 1.2 Excluye

- LED por zonas o heartbeat (decisión expresa: sin LED en esta etapa).
- Calibración definitiva y exactitud en cm: el `d=` es orientativo,
  calculado con la fórmula provisional de la literatura
  (`d_cm ≈ 27.86 · V^-1.15`, V en voltios referidos al sensor) y así se
  anuncia en el banner de arranque. Es una excepción consciente al
  principio «ningún centímetro sin calibrar» de la constitución: en esta
  etapa el cm vale para orientarse, no para creérselo.
- Campo `zona`, histéresis en los umbrales, buzzer, display, WiFi,
  multi-sensor, alimentación de vehículo, registro persistente o GUI.

---

## 2. Requisitos

| # | Requisito |
|---|---|
| R1 | Al arrancar, esperar ≥100 ms, descartar la primera muestra e inicializar el filtro con la primera muestra válida (sin rampa desde cero). Emitir un banner que identifique la etapa, el pin/divisor y que el cm es *aprox. sin calibrar*. |
| R2 | Muestrear el ADC cada **50 ms** mediante la API de Zephyr, con el canal configurado en Devicetree (ADC0/canal 0 en GP26). Sin pines mágicos en el C. |
| R3 | Filtrar la tensión con **mediana de 3 + media exponencial (α=0,3 provisional)**, actualizando el filtro en cada muestra de 20 Hz. Constantes en un único sitio de configuración. |
| R4 | Imprimir **1 línea cada 100 ms** (10 Hz), con el formato del §2.1, usando el tiempo monótono del sistema (`t=` en ms). La ausencia del terminal USB no debe bloquear la lectura: como mucho se pierden líneas. |
| R5 | Convertir cuentas → mV **referidos al sensor** en un único lugar: mV en el pin × factor del divisor (×2 nominal con 10 kΩ/10 kΩ; se anota el factor real usado). Usar la conversión de la API de Zephyr (`adc_raw_to_millivolts_mv`) con la referencia/ganancia configuradas (12 bits); la tensión de referencia nominal de 3,3 V no es exacta, error aceptado en esta etapa porque se conserva `raw` para calibrar después. |
| R6 | Calcular el cm aprox. **solo desde la tensión filtrada y solo si es válida** (ver umbrales en §2.1). Nunca dividir ni elevar si `v ≤ 0`. |
| R7 | Ante un error de lectura del ADC: imprimir la línea de error (§2.1), marcar la muestra como inválida y reintentar en el siguiente ciclo. El sistema no se detiene ni entra en bucle de error sin temporización. |
| R8 | No accionar el LED integrado (GP25) en esta etapa. |
| R9 | Registrar en el código, junto a las constantes, el origen de cada valor (hoja de datos, literatura o ajuste posterior) y el factor de divisor efectivamente usado. |

### 2.1 Formato de consola

Banner de arranque (una vez):

```text
SHARP 2Y0A21 - etapa lectura en consola - GP26/ADC0 divisor 1/2
cm: APROX (sin calibrar) | filtrado: mediana3+EMA a 10 Hz
```

Líneas periódicas, `raw` = última muestra ADC sin filtrar, `v` = filtrada
referida al sensor:

```text
t=12350ms raw=923  v=1204mV d=34cm
t=12450ms raw=312  v=388mV  d=OUT
t=12550ms raw=1750 v=2450mV d=TOO_CLOSE
t=12650ms raw=ERR  v=ERR    d=ERR_ADC
```

Umbrales **provisionales** de validez, derivados de los valores típicos de
la hoja de datos (Vo≈0,4 V a 80 cm; Vo≈2,3 V a 10 cm), aplicados sobre `v`
filtrada:

- `v ≤ 400 mV` → `OUT` (a 80 cm o más allá; incluye «sin blanco»).
- `v ≥ 2300 mV` → `TOO_CLOSE` (a 10 cm o menos).
- Entre ambos → `d=<cm aprox.>cm` con la fórmula de R6.

---

## 3. Casos límite y comportamiento esperado

| Caso | Comportamiento definido |
|---|---|
| Arranque con el terminal aún no conectado | La lectura continúa; las primeras líneas y el banner pueden perderse. Nada cuelga el bucle. |
| Distancia fija, blanco mate y perpendicular | `v` se estabiliza; la EMA tarda <1 s en asentarse tras el arranque. |
| Salto brusco de distancia (p. ej. 20→60 cm) | La salida converge a la nueva zona en ≲1 s: respuesta del sensor (~39 ms) + mediana/EMA + impresión a 100 ms. Durante la transición pueden verse estados intermedios. |
| Sin blanco o blanco más allá de 80 cm | `d=OUT`. La tensión tiende a ~0,4 V, indistinguible de forma fiable de un blanco a 80 cm: el umbral es por tanto impreciso por construcción. |
| Blanco a menos de 10 cm | Esperado `TOO_CLOSE` si `v ≥ 2300 mV`. **Limitación:** muy cerca, la salida del sensor deja de ser monótona y puede *bajar* de nuevo, con lo que el sistema puede no detectarlo como «demasiado cerca». Se acepta en esta etapa; se vigila en banco. |
| Fronteras de 80/10 cm | Oscilación entre válido e `OUT`/`TOO_CLOSE` línea a línea. Aceptado en esta etapa (sin histéresis); no es un fallo. |
| Sensor desconectado o Vo flotante | Se imprime lo que dé el ADC (típicamente `v` muy baja ⇒ `OUT`, o ruido). **No hay detección fiable de desconexión** en esta etapa: un `OUT` no distingue «lejos» de «desconectado». El sistema no se cae. |
| Error puntual del ADC | Línea `ERR_ADC` y reintento al siguiente ciclo (R7). |
| Objeto oscuro, brillante, inclinado o con luz ambiente intensa | La tensión (y por tanto el cm aprox.) se desvía. En esta etapa solo se exige la lectura con blanco mate perpendicular; el resto se documenta como limitación, no se corrige. |
| Cerca de 80 cm | El cm aprox. salta mucho con pocos mV (curva casi plana). Se juzga la estabilidad en mV, no en cm (ver aceptación). |

---

## 4. Criterios de aceptación

**Condiciones previas (banco):** Pico alimentada por USB; sensor a VBUS/5 V
con GND común; divisor 10 kΩ/10 kΩ montado y condensador ~100 nF en GP26 si
se instala; blanco plano, mate y perpendicular; cinta métrica; terminal
serie USB abierto y captura de salida guardable.

| # | Criterio | Cómo se verifica |
|---|---|---|
| A1 | **Seguridad eléctrica:** VCC del sensor entre 4,5 y 5,5 V, y tensión en GP26 **nunca > 3,3 V** acercando el blanco a ~10 cm. | Multímetro en ambos puntos antes de dar por buena la etapa. Si se supera, se para y se revisa el divisor. |
| A2 | **Arranque limpio:** banner presente si el terminal estaba conectado; primer valor impreso ya filtrado y estable, sin rampa desde 0. | Captura de los primeros segundos tras reset. |
| A3 | **Cadencia de consola:** 1 línea/100 ms sostenida (media de 9–11 líneas/s en una ventana de 10 s, según `t=`). | Contar líneas y contrastar marcas de tiempo. |
| A4 | **Formato parseable:** toda línea periódica cumple `t=… raw=… v=… d=…` con `d` numérico, `OUT`, `TOO_CLOSE` o `ERR_ADC`. | Inspección de la captura; ningún otro texto intercalado salvo el banner. |
| A5 | **Monotonía de la lectura:** con el blanco a 20, 40 y 80 cm (esperando ≥2 s en cada posición), `v` decrece al aumentar la distancia en ese orden. | Capturas a cada distancia. |
| A6 | **Estabilidad:** a 30 cm fijo, tras 2 s de asentamiento, la variación pico a pico de `v` impresa en 10 s es ≤50 mV (criterio provisional: si no se cumple, se registra la dispersión real y se ajusta el filtrado antes de la siguiente etapa). | Captura de 10 s a distancia fija. |
| A7 | **Consistencia interna del cm:** recomputando §2.1/R6 desde el `v` impreso se obtiene el `d` impreso (±1 cm por redondeo). El cm **no** se acepta por exactitud contra la cinta, solo por consistencia. | Recálculo sobre la captura. |
| A8 | **Estados límite:** sin blanco (o blanco retirado) ⇒ `OUT`; blanco a ~10 cm o menos ⇒ `TOO_CLOSE` cuando `v ≥ 2300 mV`. La correspondencia estado↔`v` impresa es la que se verifica. | Capturas en ambas situaciones. |
| A9 | **Respuesta a escalón:** al mover el blanco de ~20 a ~60 cm, la línea alcanza la nueva banda estable en ≲1 s. | Captura continua durante el movimiento. |
| A10 | **Robustez:** retirar el blanco de golpe, desconectar el terminal USB y volver a conectarlo no cuelga ni reinicia el sistema; al reconectar, las líneas continúan. | Prueba manual durante la captura. |
| A11 | **Sin LED:** el LED integrado permanece apagado durante toda la etapa. | Observación en banco. |
| A12 | **Datos reutilizables:** la captura a distancias conocidas (15/20/30/40/60/80 cm) es aprovechable para la etapa de calibración (columnas `raw`/`v` estables por posición). | Obtener las capturas de A5 ampliadas a esas distancias. |

**La etapa se da por superada** si A1–A11 se cumplen y las capturas de A12
quedan guardadas. El error del cm aprox. contra la cinta no bloquea la
etapa; se cuantifica y alimenta la calibración siguiente.

---

## 5. Trazabilidad

| Origen | Decisión reflejada |
|---|---|
| Constitución §2 | Cableado, divisor ~1/2 en GP26/ADC0, rango válido 10–80 cm, datos inválidos declarados |
| Constitución §3 | Devicetree para el hardware, API ADC de Zephyr, hilo único con `k_sleep`, arranque con espera y descarte de la primera muestra |
| Constitución §4 | Muestreo 20 Hz alineado con la respuesta del sensor (~39 ms), filtrado mediana + EMA, conversión no lineal V→cm |
| Respuestas de esta etapa | Salida raw+mV+cm aprox. (sin calibrar), filtrado a 10 Hz, estados `OUT`/`TOO_CLOSE` por umbrales de tensión provisionales, sin LED |
