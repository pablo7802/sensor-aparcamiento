# Constitución — Sensor de aparcamiento con SHARP 2Y0A21

**Estado:** Aprobada v1.1 · 2026-12-15
**Plataforma:** Raspberry Pi Pico (RP2040) + Zephyr RTOS + C
**Sensor:** SHARP 2Y0A21 F 4X B (versión analógica GP2Y0A21YK0F)

> Este documento fija las decisiones de arquitectura, hardware y
> comportamiento del prototipo. Lo que aquí no se dice queda fuera de
> alcance hasta que una nueva versión de la constitución lo incorpore.

---

## 0. Decisiones cerradas

| Decisión | Valor |
|---|---|
| Placa | Raspberry Pi Pico — **RP2040** (sin WiFi) |
| Target Zephyr | `rpi_pico` (variante RP2040 según versión de Zephyr) |
| Lenguaje / SO | **C** sobre **Zephyr RTOS** |
| Nº de sensores | **1** |
| Ámbito de uso | **Banco / laboratorio** (prototipo de validación) |
| Alimentación | **USB 5 V** |
| Salida al usuario | **LED** (por zonas) + **telemetría por puerto serie** (USB CDC) |

---

## 1. Objetivo y alcance

Medir la distancia a un obstáculo con el sensor infrarrojo SHARP 2Y0A21,
mostrarla por LED y por serie, y validar el comportamiento real del sensor
en banco antes de plantear cualquier instalación en un vehículo.

**Fuera de alcance en v1:**

- Varios sensores (2-4 en parachoques) o cobertura delantera.
- Avisos sonoros (buzzer), display o datos al vehículo.
- Alimentación desde la red de 12 V del coche.
- WiFi, telemetría remota, OTA.
- Carcasa para exterior, estanqueidad, uso como ayuda real a la conducción.

---

## 2. Hardware: la eléctrica manda

### 2.1 Sensor SHARP 2Y0A21 (analógico)

Referencia: hoja de datos del GP2Y0A21YK0F
(<https://global.sharp/products/device/lineup/data/pdf/datasheet/gp2y0a21yk_e.pdf>).

| Parámetro | Valor típico (hoja de datos) |
|---|---|
| Tensión de alimentación | 4,5 – 5,5 V |
| Consumo | ~30 mA típ., 40 mA máx. |
| Rango de medida válido | **10 – 80 cm** |
| Salida | Tensión analógica Vo, decreciente con la distancia |
| Vo a 80 cm | ~0,4 V típ. (0,25 – 0,55 V) |
| ΔVo entre 80 cm y 10 cm | ~1,9 V típ. (1,65 – 2,15 V) → Vo a 10 cm ≈ 2,3 V típ. |
| Tiempo de respuesta | ~39 ms típ. |
| Arranque / estabilización | ~44 ms típ. |

### 2.2 Conexionado Pico ↔ sensor

| Señal del sensor | Va a | Notas |
|---|---|---|
| VCC | Pin **VBUS / 5 V** de la Pico | El USB alimenta placa y sensor |
| GND | GND de la Pico | Masa común, obligatorio |
| Vo (analógica) | **Divisor resistivo ≈ 1/2** → **GP26 / ADC0** | Ver §2.3 |

- **No fiarse del color de los cables.** Antes de aplicar tensión,
  verificar el pinout con la hoja de datos y un multímetro.
- El LED de salida usa el **LED integrado de la Pico (GP25)** en v1;
  no se requiere hardware externo.

### 2.3 Protección del ADC (divisor resistivo)

El sensor trabaja a 5 V y el ADC de la Pico es de **3,3 V**:

- En rango (10–80 cm) Vo llega a ~2,3 V típ. y hasta ~2,7 V en el peor
  caso combinado de la especificación — incómodamente cerca de 3,3 V.
- Fuera de rango o ante un fallo, la salida puede superar ese valor.

**Constitución:** entre Vo y GP26 se coloca un **divisor resistivo ~1/2**
(p. ej. 10 kΩ / 10 kΩ), con un condensador de ~100 nF a GND en la entrada
del ADC. La pérdida de resolución es despreciable frente al ruido propio
del sensor (~decenas de mV), y el divisor referido a la entrada se corrige
en software (§3.2). Los valores exactos se validan en banco y se registran
aquí si cambian.

### 2.4 Rango válido y datos inválidos

- La medida solo es fiable entre **10 y 80 cm**.
- Por debajo de 10 cm o más allá de 80 cm la salida se satura y **no**
  representa la distancia: el sistema lo declara *inválido*
  (`TOO_CLOSE` / `OUT`) en la telemetría, nunca lo disfraza de centímetros.
- Nunca conectar 5 V directos a GP26 (ni a ningún pin del ADC).

---

## 3. Software: arquitectura Zephyr

### 3.1 Capas

1. **Hardware en Devicetree (DT), no en C.** Un *overlay* habilita
   ADC0/canal 0 (GP26), el LED (alias `led0`, GP25) y la consola USB CDC.
   El código C no contiene pines ni direcciones mágicas.
2. **Adaptador del sensor.** Zephyr no trae driver para este SHARP
   analógico: es un módulo propio de la aplicación. Lee el ADC con la
   API `adc_*` de Zephyr (`adc_channel_setup_dt` / `adc_read_dt`) y entrega
   la tensión **referida al sensor** en milivoltios, aplicando en un único
   sitio el factor del divisor y la referencia/ganancia del ADC
   (12 bits, referencia interna).
3. **Procesado de señal.** Filtrado temporal, conversión V→cm y chequeo
   de validez (10–80 cm), §4.
4. **Aplicación.** Decide la zona (§5), gobierna el LED y emite la
   telemetría (§5.2).

### 3.2 Reglas de implementación

- **Un único hilo** de aplicación con `k_sleep(K_MSEC(50))` por ciclo.
  La respuesta del sensor (~39 ms) hace inútil muestrear más rápido;
  no se crean hilos, semáforos ni colas en v1 (KISS).
- **Unidades SI en todo el código:** mV para tensiones, cm para
  distancias. Cada conversión (cuentas→mV, mV→cm) vive en un único lugar.
- Constantes de conversión y filtrado centralizadas y comentadas con su
  origen (hoja de datos o calibración de banco).
- **Arranque:** esperar ≥ 100 ms tras energizar antes de la primera
  muestra válida (el sensor estabiliza en ~44 ms típ.) y descartar la
  primera lectura.
- Un error de lectura del ADC no detiene el sistema: se registra por
  serie, se marca la muestra como inválida y se reintenta en el siguiente
  ciclo.

---

## 4. Procesado de señal y conversión a distancia

### 4.1 Muestreo y filtrado

- Muestreo del ADC a **20 Hz** (cada 50 ms), acorde con el tiempo de
  respuesta del sensor (~39 ms). Muestrear en ráfaga no aporta
  información: el ancho de banda lo limita el sensor, no el ADC.
- Filtrado propuesto: **mediana de 3** + **media exponencial** sobre la
  tensión (o sobre la distancia, a validar en banco). Coeficientes en un
  único sitio de configuración; se ajustan con datos reales, no a ojo.

### 4.2 Tensión → distancia

La salida del SHARP **no es lineal**: es una curva decreciente con forma
de ley de potencia, `d ≈ a · V^b` con `b < 0`. Son posibles dos enfoques,
en este orden de preferencia:

1. **Tabla de calibración** obtenida en banco (§6) con interpolación.
2. **Ajuste de ley de potencia** cuyos coeficientes salen igualmente de
   la calibración. Como punto de partida anterior a calibrar puede
   usarse un ajuste típico de la literatura
   (`d_cm ≈ 27.86 · V^-1.15`, con V en voltios referidos al sensor),
   pero **no se cree ningún centímetro hasta calibrar**.

En cualquier caso, la conversión solo se aplica dentro del rango válido
10–80 cm; fuera de él la muestra es inválida (§2.4).

---

## 5. Comportamiento: LED por zonas y telemetría

### 5.1 Zonas del LED

| Distancia | LED | Telemetría |
|---|---|---|
| > 80 cm / sin blanco válido | Apagado | `d=OUT` |
| 40 – 80 cm | Parpadeo lento (1 Hz) | `d=xx cm` |
| 20 – 40 cm | Parpadeo rápido (4 Hz) | `d=xx cm` |
| 10 – 20 cm | Fijo encendido | `d=xx cm` |
| < 10 cm | Fijo encendido | `d=TOO_CLOSE` |

Las fronteras de zona son la primera aproximación para el prototipo de
banco y se revisan con los datos de calibración. En v1 el LED codifica
*proximidad*, no distancia exacta: la cifra está en la telemetría.

### 5.2 Telemetría serie

- Transporte: **consola USB CDC de Zephyr** sobre el mismo cable USB
  que alimenta y programa la placa.
- Ritmo: **10 Hz** (una línea cada 100 ms), aunque el muestreo sea a 20 Hz.
- Formato: una línea por muestra, campos estables y parseables, p. ej.:

```text
t=12350ms raw=1842 v=3012mV d=34cm zona=MEDIA
```

donde `raw` son las cuentas del ADC, `v` la tensión referida al sensor,
`d` la distancia filtrada (o `OUT`/`TOO_CLOSE`) y `zona` el tramo de §5.1.

---

## 6. Calibración y validación en banco

Sin este paso el sistema mide voltios, no centímetros.

1. **Montaje:** sensor fijo, blanco plano y mate perpendicular a su eje
   óptico, a distancias conocidas medidas con cinta métrica.
2. **Toma de datos:** registrar `raw`/`v` a 15, 20, 30, 40, 60 y 80 cm,
   con al menos 3 repeticiones por distancia.
3. **Ajuste:** derivar la tabla o la ley de potencia de §4.2 a partir de
   esos datos; anotar fecha, montaje y condiciones junto al código.
4. **Verificación eléctrica:** medir con multímetro el VCC del sensor
   (5 V USB) y la tensión que llega a GP26 en el punto más cercano
   (10 cm), confirmando que nunca supera 3,3 V.
5. **Criterios de aceptación del prototipo:**
   - Respuesta monótona: a menor distancia, mayor tensión, sin saltos.
   - Repetibilidad razonable a distancia fija (el error absoluto crece
     mucho hacia 80 cm, donde la curva es casi plana: no exigir ahí la
     misma precisión que a 20 cm).
   - Zonas de LED y campos de telemetría correctos en cada tramo,
     incluidos `OUT` y `TOO_CLOSE`.
   - Tiempo de reacción tras un cambio brusco de blanco compatible con
     la suma de respuesta del sensor (~39 ms) + filtrado + periodo.

---

## 7. Limitaciones reconocidas

- **Exactitud baja y dependiente del blanco:** color, reflectividad,
  ángulo de incidencia y luz ambiente influyen en la medida infrarroja
  por triangulación. Dos objetos a la misma distancia pueden dar
  lecturas distintas.
- **Lento:** tiempo de respuesta ~39 ms más filtrado → válido para
  aproximaciones lentas y banco, no para dinámica rápida.
- **Rango corto:** 10–80 cm, con la zona útil decente muy por debajo
  de 80 cm.
- **No es un producto:** sin carcasa, sin alimentación de vehículo,
  sin redundancia. No usar como ayuda real al aparcamiento ni con
  ninguna función de seguridad.

---

## 8. Principios rectores

1. **La eléctrica manda:** ningún pin recibe tensión fuera de su rango;
   el divisor del §2.3 no es negociable sin nueva constitución.
2. **Hardware en Devicetree:** el C se porta entre placas cambiando el
   overlay, no el código.
3. **Unidades SI y conversiones en un único sitio**, con su origen
   documentado (hoja de datos o calibración).
4. **Dato inválido declarado:** fuera de 10–80 cm no hay distancia, hay
   un estado (`OUT` / `TOO_CLOSE`).
5. **Ningún centímetro sin calibración de banco** previa (§6).
6. **KISS en v1:** un sensor, un hilo, un bucle periódico. La
   complejidad (multi-sensor, buzzer, 12 V) entra solo por una nueva
   versión de esta constitución (§9).

---

## 9. Evolución prevista (fuera de v1)

Una v2 «de vehículo» exigiría revisar, como mínimo: alimentación 12 V
regulada a 5 V, salida sonora por zonas, N sensores en los canales
GP26/GP27/GP28, carcasa y comportamiento ante lluvia/suciedad y blancos
reales (otros coches, paredes, peatones). Nada de ello se anticipa en el
código de v1 más allá de dejar la conversión y las zonas parametrizadas.

> **Actualización de alcance (2026-12-15):** por decisión posterior, esa
> v2 de vehículo **no se implementará**. El proyecto final es un
> prototipo de laboratorio con un único sensor y aviso únicamente por
> LED; las etapas previstas (002 calibración y 003 LED por zonas) y lo
> descartado expresamente están en [`ROADMAP.md`](ROADMAP.md).

## 10. Registro de cambios

| Versión | Fecha | Cambio |
|---|---|---|
| v1 | 2026-12-15 | Constitución inicial: Pico RP2040, 1 SHARP en banco, USB 5 V, LED + telemetría serie |
| v1.1 | 2026-12-15 | Alcance final acotado a laboratorio (1 sensor, aviso por LED): descartada la v2 de vehículo del §9; ver `ROADMAP.md` |
