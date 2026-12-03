// Board test: are both IMUs connected and giving readings?

#include "driver/i2c_master.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "mpu6050.h"

static const char *TAG = "test_imu";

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

void app_main(void) {
    i2c_master_bus_handle_t bus1 = open_bus(I2C_NUM_0, GPIO_NUM_19, GPIO_NUM_21);   // wrist
    i2c_master_bus_handle_t bus2 = open_bus(I2C_NUM_1, GPIO_NUM_22, GPIO_NUM_23);   // upper arm

    i2c_master_dev_handle_t wrist, upper;
    bool wrist_ok = find_imu("wrist", bus1, &wrist);
    bool upper_ok = find_imu("upper", bus2, &upper);

    while (1) {
        if (wrist_ok) print_sample("wrist", wrist);
        if (upper_ok) print_sample("upper", upper);
        vTaskDelay(pdMS_TO_TICKS(1000));
    }
}
