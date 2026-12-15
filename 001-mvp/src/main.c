/*
 * Etapa 001-mvp: lectura del sensor SHARP 2Y0A21 en consola.
 * Placa: Raspberry Pi Pico original (RP2040), Zephyr, C.
 *
 * Flujo (SPEC §2): arranque con espera y descarte de la primera
 * muestra, muestreo del ADC cada 50 ms, filtrado mediana3+EMA,
 * impresión a 10 Hz con t/raw/v/d (cm aprox. provisional o estado
 * OUT/TOO_CLOSE/ERR_ADC). Sin LED en esta etapa.
 */

#include <inttypes.h>
#include <math.h>
#include <stdbool.h>
#include <stdint.h>

#include <zephyr/device.h>
#include <zephyr/devicetree.h>
#include <zephyr/drivers/adc.h>
#include <zephyr/kernel.h>
#include <zephyr/sys/printk.h>
#include <zephyr/sys/util.h>

#if !DT_NODE_EXISTS(DT_PATH(zephyr_user)) || \
	!DT_NODE_HAS_PROP(DT_PATH(zephyr_user), io_channels)
#error "No suitable devicetree overlay specified"
#endif

/*
 * Constantes de configuración (R9: origen de cada valor).
 * - SAMPLE_PERIOD_MS / PRINT_EVERY_N_SAMPLES: SPEC R2/R4 (muestreo
 *   20 Hz alineado con la respuesta del sensor ~39 ms; impresión 10 Hz).
 * - STARTUP_DELAY_MS: SPEC R1 (el sensor estabiliza en ~44 ms típ.).
 * - DIVISOR_FACTOR: divisor resistivo 10 kΩ/10 kΩ (×2 nominal, T06);
 *   se anota aquí el factor efectivamente aplicado a la tensión del pin.
 * - EMA_NUM/EMA_DEN: α = 3/10 provisional (SPEC R3).
 * - OUT_MAX_MV / TOO_CLOSE_MIN_MV: umbrales provisionales desde la
 *   hoja de datos (Vo ≈ 0,4 V a 80 cm y ≈ 2,3 V a 10 cm, SPEC §2.1).
 * - CM_COEF / CM_EXP: ajuste provisional de literatura
 *   d_cm ≈ 27.86 · V^-1.15, V en voltios referidos al sensor (SPEC R6);
 *   se sustituirá por la calibración de banco en una etapa posterior.
 */
#define SAMPLE_PERIOD_MS        50
#define PRINT_EVERY_N_SAMPLES   2
#define STARTUP_DELAY_MS        100
#define DIVISOR_FACTOR_NUM      2
#define DIVISOR_FACTOR_DEN      1
#define EMA_NUM                 3
#define EMA_DEN                 10
#define OUT_MAX_MV              400
#define TOO_CLOSE_MIN_MV        2300
#define CM_COEF                 27.86
#define CM_EXP                  (-1.15)

/* Especificación del único canal ADC descrito en el Devicetree. */
static const struct adc_dt_spec adc_channel =
	ADC_DT_SPEC_GET_BY_IDX(DT_PATH(zephyr_user), 0);

/* Buffer único reutilizado en cada lectura. */
static uint32_t adc_buffer;

static struct adc_sequence adc_sequence = {
	.buffer = &adc_buffer,
	.buffer_size = sizeof(adc_buffer),
};

/* ---- T06: conversión cuentas -> milivoltios referidos al sensor ---- */
static int read_sensor_mv(uint32_t *raw_out, int32_t *sensor_mv_out)
{
	int err;
	int32_t pin_mv;

	/*
	 * Limpiar el buffer antes de leer: garantiza los bits altos a
	 * cero si el driver usa un buffer mayor que la resolución
	 * (patrón del ejemplo oficial adc_dt).
	 */
	adc_buffer = 0;

	err = adc_read_dt(&adc_channel, &adc_sequence);
	if (err < 0) {
		return err;
	}
	*raw_out = adc_buffer;

	pin_mv = (int32_t)adc_buffer;
	err = adc_raw_to_millivolts_dt(&adc_channel, &pin_mv);
	if (err < 0) {
		return err;
	}

	/* Referir la tensión del pin al sensor (factor del divisor). */
	*sensor_mv_out = pin_mv * DIVISOR_FACTOR_NUM / DIVISOR_FACTOR_DEN;
	return 0;
}

/* ---- T07: filtro mediana de 3 + EMA (aritmética entera) ---- */
static int32_t filter_history[3];
static int32_t filter_ema_mv;
static bool filter_ready;

static int32_t median3(int32_t a, int32_t b, int32_t c)
{
	int32_t v[3] = { a, b, c };
	int i, j;

	for (i = 0; i < 2; i++) {
		for (j = i + 1; j < 3; j++) {
			if (v[j] < v[i]) {
				int32_t tmp = v[i];
				v[i] = v[j];
				v[j] = tmp;
			}
		}
	}
	return v[1];
}

static void filter_init(int32_t mv)
{
	filter_history[0] = mv;
	filter_history[1] = mv;
	filter_history[2] = mv;
	filter_ema_mv = mv;
	filter_ready = true;
}

static int32_t filter_update(int32_t mv)
{
	int32_t median;

	if (!filter_ready) {
		filter_init(mv);
		return filter_ema_mv;
	}

	filter_history[0] = filter_history[1];
	filter_history[1] = filter_history[2];
	filter_history[2] = mv;
	median = median3(filter_history[0], filter_history[1], filter_history[2]);
	filter_ema_mv = (EMA_NUM * median +
			 (EMA_DEN - EMA_NUM) * filter_ema_mv) / EMA_DEN;
	return filter_ema_mv;
}

/* ---- T09: clasificación por umbral y cm provisional ---- */
enum distance_state {
	DIST_VALID,
	DIST_OUT,
	DIST_TOO_CLOSE,
};

static enum distance_state classify(int32_t filtered_mv, int32_t *cm_out)
{
	if (filtered_mv <= OUT_MAX_MV) {
		return DIST_OUT;
	}
	if (filtered_mv >= TOO_CLOSE_MIN_MV) {
		return DIST_TOO_CLOSE;
	}
	/*
	 * Aquí 400 < v < 2300 mV, luego v > 0: es seguro aplicar la
	 * potencia (nunca se calcula con v <= 0, R6).
	 */
	*cm_out = (int32_t)(CM_COEF * pow((double)filtered_mv / 1000.0, CM_EXP) + 0.5);
	return DIST_VALID;
}

/* ---- T08: línea periódica; T10: línea de error inmediata ---- */
static void print_reading(uint32_t raw, int32_t filtered_mv)
{
	int64_t t_ms = k_uptime_get();
	int32_t cm = 0;
	enum distance_state state = classify(filtered_mv, &cm);

	switch (state) {
	case DIST_OUT:
		printk("t=%" PRId64 "ms raw=%u v=%dmV d=OUT\n",
		       t_ms, raw, filtered_mv);
		break;
	case DIST_TOO_CLOSE:
		printk("t=%" PRId64 "ms raw=%u v=%dmV d=TOO_CLOSE\n",
		       t_ms, raw, filtered_mv);
		break;
	case DIST_VALID:
	default:
		printk("t=%" PRId64 "ms raw=%u v=%dmV d=%dcm\n",
		       t_ms, raw, filtered_mv, cm);
		break;
	}
}

static void print_error(void)
{
	printk("t=%" PRId64 "ms raw=ERR v=ERR d=ERR_ADC\n", k_uptime_get());
}

static void fatal_loop(const char *message, int err)
{
	printk("FATAL: %s (%d)\n", message, err);
	while (1) {
		k_sleep(K_SECONDS(1));
	}
}

int main(void)
{
	int err;
	uint32_t raw = 0;
	int32_t mv = 0;
	unsigned int samples_since_print = 0;

	if (!adc_is_ready_dt(&adc_channel)) {
		fatal_loop("ADC controller not ready", -ENODEV);
	}

	err = adc_channel_setup_dt(&adc_channel);
	if (err < 0) {
		fatal_loop("ADC channel setup failed", err);
	}

	adc_sequence_init_dt(&adc_channel, &adc_sequence);

	printk("SHARP 2Y0A21 - etapa lectura en consola - GP26/ADC0 divisor 1/2\n");
	printk("cm: APROX (sin calibrar) | filtrado: mediana3+EMA a 10 Hz\n");

	/* R1: esperar a que el sensor estabilice y descartar la 1ª muestra. */
	k_sleep(K_MSEC(STARTUP_DELAY_MS));
	(void)read_sensor_mv(&raw, &mv);

	/* Inicializar el filtro con la primera muestra válida (sin rampa). */
	err = read_sensor_mv(&raw, &mv);
	while (err < 0) {
		print_error();
		k_sleep(K_MSEC(SAMPLE_PERIOD_MS));
		err = read_sensor_mv(&raw, &mv);
	}
	filter_init(mv);

	while (1) {
		err = read_sensor_mv(&raw, &mv);
		if (err < 0) {
			/* R7/T10: error inmediato, filtro intacto, se reintenta. */
			print_error();
		} else {
			int32_t filtered_mv = filter_update(mv);

			samples_since_print++;
			if (samples_since_print >= PRINT_EVERY_N_SAMPLES) {
				samples_since_print = 0;
				print_reading(raw, filtered_mv);
			}
		}

		k_sleep(K_MSEC(SAMPLE_PERIOD_MS));
	}
	return 0;
}
