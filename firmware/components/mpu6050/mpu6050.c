#include "mpu6050.h"
#include "esp_check.h"
#include "esp_log.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "mpu6050";
#define TIMEOUT_MS 5   // a normal read takes ~0.4 ms; don't let a broken wire stall sampling
// The driver turns ms into scheduler ticks, rounding down. At the default 100 Hz tick,
// 5 ms becomes 0 ticks and every read times out at once. Needs CONFIG_FREERTOS_HZ=1000.
_Static_assert(pdMS_TO_TICKS(TIMEOUT_MS) >= 2, "I2C timeout under 2 ticks: set CONFIG_FREERTOS_HZ=1000");

static esp_err_t write_reg(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t value) {
    uint8_t buf[2] = {reg, value};
    return i2c_master_transmit(dev, buf, 2, TIMEOUT_MS);
}

static esp_err_t read_regs(i2c_master_dev_handle_t dev, uint8_t reg, uint8_t *data, size_t len) {
    return i2c_master_transmit_receive(dev, &reg, 1, data, len, TIMEOUT_MS);
}

esp_err_t mpu6050_init(i2c_master_bus_handle_t bus, uint8_t addr, i2c_master_dev_handle_t *out) {
    i2c_device_config_t cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = addr,
        .scl_speed_hz = 400000,
    };
    ESP_RETURN_ON_ERROR(i2c_master_bus_add_device(bus, &cfg, out), TAG, "add 0x%02X", addr);

    uint8_t who = 0;
    ESP_RETURN_ON_ERROR(read_regs(*out, 0x75, &who, 1), TAG, "no reply from 0x%02X", addr);
    ESP_LOGI(TAG, "0x%02X: WHO_AM_I = 0x%02X (expect 0x68)", addr, who);

    ESP_RETURN_ON_ERROR(mpu6050_setup(*out), TAG, "setup 0x%02X", addr);
    vTaskDelay(pdMS_TO_TICKS(100));                                        // let it settle
    return ESP_OK;
}

esp_err_t mpu6050_setup(i2c_master_dev_handle_t dev) {
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x6B, 0x01), TAG, "wake");         // awake, gyro clock
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x1A, 0x03), TAG, "low-pass");     // ~44 Hz
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x19, 0), TAG, "rate");            // Refresh 1000 times per second
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x1B, 0x10), TAG, "gyro range");   // +/-1000 deg/s
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x1C, 0x08), TAG, "accel range");  // +/-4 g
    return ESP_OK;
}

static int16_t be16(const uint8_t *p) {
    return (int16_t)((p[0] << 8) | p[1]);   // high byte first
}

esp_err_t mpu6050_read(i2c_master_dev_handle_t dev, mpu6050_sample_t *s) {
    uint8_t d[14];
    esp_err_t err = read_regs(dev, 0x3B, d, sizeof d);
    if (err != ESP_OK) return err;                                         // quiet: the caller counts it
    s->ax = be16(&d[0]);
    s->ay = be16(&d[2]);
    s->az = be16(&d[4]);
    // d[6], d[7] are temperature: skipped
    s->gx = be16(&d[8]);
    s->gy = be16(&d[10]);
    s->gz = be16(&d[12]);
    return ESP_OK;
}
