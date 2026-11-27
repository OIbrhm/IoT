// Go throught this line by line and explain what is going on and the arguments in each thing

#include "driver/i2c_master.h"
#include "esp_log.h"

static const char *TAG = "i2c_scan";

// Configure the pins
void app_main(void){
    i2c_master_bus_config_t bus_cfg = {
        .i2c_port = I2C_NUM_0,
        .sda_io_num = GPIO_NUM_21,
        .scl_io_num = GPIO_NUM_22,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };

    // Create the bus and make it stop on ERROR
    i2c_master_bus_handle_t bus;
    ESP_ERROR_CHECK(i2c_new_master_bus(&bus_cfg, &bus));

    // Call every valid 7-bit address from a device whose answer is "found"
    for (uint16_t addr = 0x08; addr < 0x78; addr++) {
        // 50ms Timeout on the signal
        // Print the device's ADDRESS
        if (i2c_master_probe(bus, addr, 50) == ESP_OK) {
            ESP_LOGI(TAG, "Found device at 0x%02X", addr);
        }
    } 
    ESP_LOGI(TAG, "Scan Done");
}