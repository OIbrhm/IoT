#pragma once
#include <stdint.h>
#include "driver/i2c_master.h"
#include "esp_err.h"

#define MPU6050_ACCEL_LSB_PER_G   8192.0f   // at +/-4 g
#define MPU6050_GYRO_LSB_PER_DPS  32.8f     // at +/-1000 deg/s

typedef struct {
    int16_t ax, ay, az;
    int16_t gx, gy, gz;
} mpu6050_sample_t;

esp_err_t mpu6050_init(i2c_master_bus_handle_t bus, uint8_t addr, i2c_master_dev_handle_t *out);
esp_err_t mpu6050_read(i2c_master_dev_handle_t dev, mpu6050_sample_t *s);
