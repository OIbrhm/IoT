#include "driver/i2c_master.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mpu6050.h"
#include "esp_timer.h"
#include "max30102.h"

static const char *TAG = "main";

// Read one sensor and print its tilt and turning speed
static void print_sample(const char *name, i2c_master_dev_handle_t dev) {
    mpu6050_sample_t s;
    if (mpu6050_read(dev, &s) != ESP_OK) {
        ESP_LOGE(TAG, "%s: read failed", name);
        return;
    }
    ESP_LOGI(TAG, "%s  tilt (g) = %5.2f %5.2f %5.2f   turning (deg/s) = %7.1f %7.1f %7.1f", name,
             s.ax / MPU6050_ACCEL_LSB_PER_G,
             s.ay / MPU6050_ACCEL_LSB_PER_G,
             s.az / MPU6050_ACCEL_LSB_PER_G,
             s.gx / MPU6050_GYRO_LSB_PER_DPS,
             s.gy / MPU6050_GYRO_LSB_PER_DPS,
             s.gz / MPU6050_GYRO_LSB_PER_DPS);
}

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
    i2c_master_bus_handle_t bus1 = open_bus(I2C_NUM_0, GPIO_NUM_19, GPIO_NUM_21);
    i2c_master_bus_handle_t bus2 = open_bus(I2C_NUM_1, GPIO_NUM_22, GPIO_NUM_23);

    i2c_master_dev_handle_t wrist, upper, ppg;
    bool wrist_ok = find_imu("wrist", bus1, &wrist);
    bool upper_ok = find_imu("upper", bus2, &upper);
    bool ppg_ok = max30102_init(bus2, &ppg) == ESP_OK;

    while (1) {
        if (wrist_ok) print_sample("wrist", wrist);
        if (upper_ok) print_sample("upper", upper);
        if (ppg_ok) print_ppg(ppg);                  // takes one second
        else vTaskDelay(pdMS_TO_TICKS(1000));
    }
}