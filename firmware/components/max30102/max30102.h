#pragma once
#include <stdint.h>
#include "driver/i2c_master.h"
#include "esp_err.h"

#define MAX30102_ADDR      0x57
#define MAX30102_FIFO_LEN  32      // the chip can hold 32 samples

typedef struct {
    uint32_t red;
    uint32_t ir;
} max30102_sample_t;

// Add the sensor to the bus, check it answers, and set it up. Call once.
esp_err_t max30102_init(i2c_master_bus_handle_t bus, i2c_master_dev_handle_t *out);

// Reset the sensor and write the settings again, e.g. after a power glitch.
esp_err_t max30102_setup(i2c_master_dev_handle_t dev);

// Read every waiting sample. `out` must have room for MAX30102_FIFO_LEN samples.
// Fails quietly (no log) so a broken wire can't flood the output.
esp_err_t max30102_read(i2c_master_dev_handle_t dev, max30102_sample_t *out, int *count);
