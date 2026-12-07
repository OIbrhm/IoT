#include "emg.h"
#include "esp_adc/adc_continuous.h"
#include "esp_check.h"
#include "esp_log.h"
#include "esp_timer.h"

static const char *TAG = "emg";

#define ADC_HZ 20000                       // total readings per second (the chip's minimum)
#define PER_PIN_HZ (ADC_HZ / 2)            // two pins take turns: 10 kHz each
#define RAW_AVG (PER_PIN_HZ / EMG_RAW_HZ)  // average 10 readings -> one RAW sample
#define ENV_AVG (PER_PIN_HZ / EMG_ENV_HZ)  // average 50 readings -> one ENV sample
#define READ_BYTES 400                     // 10 ms of readings (4 bytes each on the ESP32)

static adc_continuous_handle_t adc;
static volatile uint32_t overflows;

// Called from an interrupt when the driver's buffer is full: we are not reading fast enough
static bool IRAM_ATTR on_overflow(adc_continuous_handle_t h, const adc_continuous_evt_data_t *d,
                                  void *arg) {
    overflows++;
    return false;
}

esp_err_t emg_start(void) {
    adc_continuous_handle_cfg_t buf_cfg = {
        .max_store_buf_size = 4 * READ_BYTES,   // room for 40 ms if we are briefly late
        .conv_frame_size = READ_BYTES,
    };
    ESP_RETURN_ON_ERROR(adc_continuous_new_handle(&buf_cfg, &adc), TAG, "new handle");

    adc_digi_pattern_config_t pins[2] = {
        {.atten = ADC_ATTEN_DB_12, .channel = ADC_CHANNEL_6, .unit = ADC_UNIT_1,
         .bit_width = SOC_ADC_DIGI_MAX_BITWIDTH},   // GPIO34 = RAW
        {.atten = ADC_ATTEN_DB_12, .channel = ADC_CHANNEL_7, .unit = ADC_UNIT_1,
         .bit_width = SOC_ADC_DIGI_MAX_BITWIDTH},   // GPIO35 = ENV
    };
    adc_continuous_config_t cfg = {
        .pattern_num = 2,
        .adc_pattern = pins,
        .sample_freq_hz = ADC_HZ,
        .conv_mode = ADC_CONV_SINGLE_UNIT_1,
    };
    ESP_RETURN_ON_ERROR(adc_continuous_config(adc, &cfg), TAG, "config");

    adc_continuous_evt_cbs_t cbs = {.on_pool_ovf = on_overflow};
    ESP_RETURN_ON_ERROR(adc_continuous_register_event_callbacks(adc, &cbs, NULL), TAG, "callbacks");
    ESP_RETURN_ON_ERROR(adc_continuous_start(adc), TAG, "start");
    ESP_LOGI(TAG, "sampling RAW (GPIO34) and ENV (GPIO35) at %d Hz each", PER_PIN_HZ);
    return ESP_OK;
}

uint32_t emg_overflows(void) { return overflows; }

bool emg_read_block(emg_block_t *b) {
    // Readings from the last batch not used yet. Kept between calls, so a batch that
    // straddles two blocks loses nothing.
    static adc_continuous_data_t data[READ_BYTES / SOC_ADC_DIGI_DATA_BYTES_PER_CONV];
    static uint32_t got, pos;
    static int64_t t_read;                              // when the last batch arrived
    static uint32_t raw_sum, raw_n, env_sum, env_n;     // averages in progress
    int n_raw = 0;
    b->n_env = 0;

    while (n_raw < EMG_RAW_PER_BLOCK) {
        if (pos == got) {
            // Wait for the ADC to fill the next 10 ms; we wake as soon as it's ready
            if (adc_continuous_read_parse(adc, data, sizeof data / sizeof data[0], &got, 100) != ESP_OK)
                return false;
            t_read = esp_timer_get_time();   // the newest reading finished just now
            pos = 0;
        }
        adc_continuous_data_t *d = &data[pos++];
        // Readings are 1/ADC_HZ apart and the last one finished at t_read
        int64_t t = t_read - (int64_t)(got - pos) * 1000000 / ADC_HZ;
        if (!d->valid) continue;
        if (d->channel == ADC_CHANNEL_6) {
            raw_sum += d->raw_data;
            if (++raw_n == RAW_AVG) {
                b->raw[n_raw++] = raw_sum / RAW_AVG;
                b->t_raw_us = t;
                raw_sum = raw_n = 0;
            }
        } else if (d->channel == ADC_CHANNEL_7) {
            env_sum += d->raw_data;
            if (++env_n == ENV_AVG) {
                if (b->n_env < EMG_ENV_PER_BLOCK + 1) b->env[b->n_env++] = env_sum / ENV_AVG;
                b->t_env_us = t;
                env_sum = env_n = 0;
            }
        }
    }
    return true;
}