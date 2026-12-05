#include "max30102.h"
#include "esp_check.h"
#include "esp_log.h"
#include "esp_rom_sys.h"
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

static const char *TAG = "max30102";
#define TIMEOUT_MS 10  // a full 32-sample read takes ~4.4 ms at 400 kHz, so 5 ms would be too tight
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

esp_err_t max30102_init(i2c_master_bus_handle_t bus, i2c_master_dev_handle_t *out) {
    i2c_device_config_t cfg = {
        .dev_addr_length = I2C_ADDR_BIT_LEN_7,
        .device_address = MAX30102_ADDR,
        .scl_speed_hz = 400000,
    };
    ESP_RETURN_ON_ERROR(i2c_master_bus_add_device(bus, &cfg, out), TAG, "add");

    uint8_t part = 0;
    ESP_RETURN_ON_ERROR(read_regs(*out, 0xFF, &part, 1), TAG, "no reply");
    ESP_LOGI(TAG, "PART_ID = 0x%02X (expect 0x15)", part);

    return max30102_setup(*out);
}

esp_err_t max30102_setup(i2c_master_dev_handle_t dev) {
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x09, 0x40), TAG, "reset");
    // The reset bit clears itself when the reset is done: wait for it (at most ~5 ms),
    // without blocking for long, because this can run inside the 10 ms sampling loop
    uint8_t mode = 0x40;
    for (int i = 0; i < 10 && (mode & 0x40); i++) {
        esp_rom_delay_us(500);
        ESP_RETURN_ON_ERROR(read_regs(dev, 0x09, &mode, 1), TAG, "reset check");
    }
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x08, 0x30), TAG, "fifo");    // average 2, keep newest
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x0A, 0x2F), TAG, "rate");    // 400 per second, 18-bit
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x0C, 0x24), TAG, "red led");
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x0D, 0x24), TAG, "ir led");
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x04, 0), TAG, "write ptr");
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x05, 0), TAG, "overflow");
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x06, 0), TAG, "read ptr");
    ESP_RETURN_ON_ERROR(write_reg(dev, 0x09, 0x03), TAG, "mode");    // red + infrared on
    return ESP_OK;
}

// 3 bytes, high byte first; only the lowest 18 bits are used
static uint32_t be18(const uint8_t *p) {
    return (((uint32_t)p[0] << 16) | ((uint32_t)p[1] << 8) | p[2]) & 0x3FFFF;
}

esp_err_t max30102_read(i2c_master_dev_handle_t dev, max30102_sample_t *out, int *count) {
    *count = 0;
    uint8_t ptr[3];   // write position, overflow counter, read position
    esp_err_t err = read_regs(dev, 0x04, ptr, sizeof ptr);
    if (err != ESP_OK) return err;      // quiet: the caller counts it

    int n = (ptr[0] - ptr[2]) & 0x1F;   // how many are waiting (wraps at 32)
    if (n == 0) return ESP_OK;

    uint8_t d[MAX30102_FIFO_LEN * 6];
    err = read_regs(dev, 0x07, d, n * 6);
    if (err != ESP_OK) return err;
    for (int i = 0; i < n; i++) {
        out[i].red = be18(&d[i * 6]);
        out[i].ir = be18(&d[i * 6 + 3]);
    }
    *count = n;
    return ESP_OK;
}
