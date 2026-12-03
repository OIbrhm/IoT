// Board test: are the sensors read on a steady 10 ms beat?

#include "driver/i2c_master.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "max30102.h"
#include "mpu6050.h"

static const char *TAG = "test_sample_rate";

// One motion reading: both IMUs, with the time it was taken
typedef struct {
    int64_t t_us;
    mpu6050_sample_t upper, wrist;
} imu_record_t;

// One batch of pulse samples, with the time it was collected
typedef struct {
    int64_t t_us;
    int count;
    max30102_sample_t s[MAX30102_FIFO_LEN];
} ppg_record_t;

static i2c_master_dev_handle_t upper, wrist, ppg;
static QueueHandle_t imu_q, ppg_q;
static volatile uint32_t bad_reads, dropped;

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

// Look for an IMU at 0x68, then 0x69
static bool find_imu(const char *name, i2c_master_bus_handle_t bus, i2c_master_dev_handle_t *dev) {
    for (uint8_t addr = 0x68; addr <= 0x69; addr++) {
        if (i2c_master_probe(bus, addr, 50) == ESP_OK) {
            ESP_LOGI(TAG, "%s found at 0x%02X", name, addr);
            return mpu6050_init(bus, addr, dev) == ESP_OK;
        }
    }
    ESP_LOGE(TAG, "%s NOT found: check its wires", name);
    return false;
}

// Runs every 10 ms: read the sensors and put the results in the queues
static void sample_task(void *arg) {
    TickType_t wake = xTaskGetTickCount();
    uint32_t tick = 0;

    while (1) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(10));

        imu_record_t r = {.t_us = esp_timer_get_time()};
        bool ok = mpu6050_read(upper, &r.upper) == ESP_OK;
        ok = (mpu6050_read(wrist, &r.wrist) == ESP_OK) && ok;
        if (!ok) bad_reads++;
        else if (xQueueSend(imu_q, &r, 0) != pdTRUE) dropped++;

        if (++tick % 5 == 0) {                       // pulse sensor every 50 ms
            ppg_record_t p = {.t_us = esp_timer_get_time()};
            if (max30102_read(ppg, p.s, &p.count) != ESP_OK) bad_reads++;
            else if (p.count > 0 && xQueueSend(ppg_q, &p, 0) != pdTRUE) dropped++;
        }
    }
}

void app_main(void) {
    i2c_master_bus_handle_t bus1 = open_bus(I2C_NUM_0, GPIO_NUM_19, GPIO_NUM_21);   // wrist IMU
    i2c_master_bus_handle_t bus2 = open_bus(I2C_NUM_1, GPIO_NUM_22, GPIO_NUM_23);   // upper-arm IMU + pulse sensor

    bool ok = find_imu("wrist", bus1, &wrist);
    ok = find_imu("upper", bus2, &upper) && ok;
    ok = (max30102_init(bus2, &ppg) == ESP_OK) && ok;
    if (!ok) {
        ESP_LOGE(TAG, "A sensor is missing: stopping");
        return;
    }

    imu_q = xQueueCreate(64, sizeof(imu_record_t));
    ppg_q = xQueueCreate(16, sizeof(ppg_record_t));
    configASSERT(imu_q && ppg_q);
    xTaskCreatePinnedToCore(sample_task, "sample", 4096, NULL, 10, NULL, 1);

    // Take results out of the queues and check the timing
    imu_record_t r;
    ppg_record_t p;
    int64_t imu_first = 0, imu_prev = 0, ppg_first = 0, ppg_last = 0, last_print = 0;
    int64_t min_gap = INT64_MAX, max_gap = 0;
    uint32_t imu_n = 0, ppg_n = 0;

    while (1) {
        if (xQueueReceive(imu_q, &r, pdMS_TO_TICKS(1000)) == pdTRUE) {
            if (imu_n == 0) {
                imu_first = last_print = r.t_us;
            } else {
                int64_t gap = r.t_us - imu_prev;
                if (gap < min_gap) min_gap = gap;
                if (gap > max_gap) max_gap = gap;
            }
            imu_prev = r.t_us;
            imu_n++;
        }
        while (xQueueReceive(ppg_q, &p, 0) == pdTRUE) {
            if (ppg_first == 0) ppg_first = p.t_us;   // start counting after the first batch
            else ppg_n += p.count;
            ppg_last = p.t_us;
        }
        if (imu_prev - last_print >= 5000000) {       // every 5 seconds
            ESP_LOGI(TAG, "IMU %.2f /s   gap %lld to %lld us   PPG %.2f /s   bad %lu   dropped %lu",
                     (imu_n - 1) * 1e6 / (imu_prev - imu_first), min_gap, max_gap,
                     ppg_n * 1e6 / (ppg_last - ppg_first),
                     (unsigned long)bad_reads, (unsigned long)dropped);
            min_gap = INT64_MAX;
            max_gap = 0;
            last_print = imu_prev;
        }
    }
}
