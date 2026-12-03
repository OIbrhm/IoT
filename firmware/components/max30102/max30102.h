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

esp_err_t max30102_init(i2c_master_bus_handle_t bus, i2c_master_dev_handle_t *out);

// Read every waiting sample. `out` must have room for MAX30102_FIFO_LEN samples.
esp_err_t max30102_read(i2c_master_dev_handle_t dev, max30102_sample_t *out, int *count);