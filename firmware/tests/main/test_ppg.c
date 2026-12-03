// Board test: is the pulse sensor connected and giving readings?

#include "driver/i2c_master.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "max30102.h"

static const char *TAG = "test_ppg";

// Start one bus on the given pins
static i2c_master_bus_handle_t open_bus(i2c_port_num_t port, gpio_num_t sda, gpio_num_t scl) {
    i2c_master_bus_config_t cfg = {
        .i2c_port = port,
        .sda_io_num = sda,
        .scl_io_num = scl,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    i2c_master_bus_handle_t bus;
    ESP_ERROR_CHECK(i2c_new_master_bus(&cfg, &bus));
    return bus;
}

// Read the pulse sensor for one second, then print a summary
static void print_ppg(i2c_master_dev_handle_t dev) {
    max30102_sample_t buf[MAX30102_FIFO_LEN];
    int n, total = 0;
    uint32_t lo = UINT32_MAX, hi = 0;
    uint64_t sum = 0;

    max30102_read(dev, buf, &n);                // throw away old samples
    int64_t start = esp_timer_get_time();
    for (int k = 0; k < 20; k++) {
        vTaskDelay(pdMS_TO_TICKS(50));
        if (max30102_read(dev, buf, &n) != ESP_OK) continue;
        for (int i = 0; i < n; i++) {
            sum += buf[i].ir;
            if (buf[i].ir < lo) lo = buf[i].ir;
            if (buf[i].ir > hi) hi = buf[i].ir;
        }
        total += n;
    }
    float seconds = (esp_timer_get_time() - start) / 1e6f;

    if (total == 0) {
        ESP_LOGE(TAG, "PPG: no samples");
        return;
    }
    ESP_LOGI(TAG, "PPG   %.1f samples/s   level = %lu   swing = %lu", total / seconds,
             (unsigned long)(sum / total), (unsigned long)(hi - lo));
}

void app_main(void) {
    i2c_master_bus_handle_t bus2 = open_bus(I2C_NUM_1, GPIO_NUM_22, GPIO_NUM_23);

    i2c_master_dev_handle_t ppg;
    if (max30102_init(bus2, &ppg) != ESP_OK) {
        ESP_LOGE(TAG, "PPG NOT found: check its wires");
        return;
    }
    while (1) print_ppg(ppg);   // takes one second
}
