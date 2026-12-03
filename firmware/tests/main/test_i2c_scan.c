// Board test: which sensors answer on each pair of pins?

#include "driver/i2c_master.h"
#include "esp_log.h"

static const char *TAG = "test_i2c_scan";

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

// Call every valid 7-bit address and print the ones that answer
static void scan(const char *name, i2c_master_bus_handle_t bus) {
    for (uint16_t addr = 0x08; addr < 0x78; addr++) {
        if (i2c_master_probe(bus, addr, 50) == ESP_OK) {
            ESP_LOGI(TAG, "%s pins: found 0x%02X", name, addr);
        }
    }
    ESP_LOGI(TAG, "%s pins: scan done", name);
}

void app_main(void) {
    scan("wrist", open_bus(I2C_NUM_0, GPIO_NUM_19, GPIO_NUM_21));
    scan("upper-arm", open_bus(I2C_NUM_1, GPIO_NUM_22, GPIO_NUM_23));
}
