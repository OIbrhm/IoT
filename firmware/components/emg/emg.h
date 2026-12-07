#pragma once
#include <stdbool.h>
#include <stdint.h>
#include "esp_err.h"

// MyoWare 2.0 EMG on ADC1: RAW on GPIO34, ENV on GPIO35, powered from 3.3 V.
// The ADC samples each pin at 10 kHz; we average down to RAW 1 kHz and ENV 200 Hz.
#define EMG_RAW_HZ 1000
#define EMG_ENV_HZ 200
#define EMG_BLOCK_MS 50                                        // one block = 50 ms of data
#define EMG_RAW_PER_BLOCK (EMG_RAW_HZ * EMG_BLOCK_MS / 1000)   // 50
#define EMG_ENV_PER_BLOCK (EMG_ENV_HZ * EMG_BLOCK_MS / 1000)   // 10

// One block = 50 RAW samples. ENV is counted separately: usually 10 per block, but the two
// pins take turns, so a block can hold one more or one fewer.
typedef struct {
    int64_t t_raw_us;                    // board time of the newest RAW sample
    int64_t t_env_us;                    // board time of the newest ENV sample
    uint8_t n_env;                       // ENV samples in this block
    uint16_t raw[EMG_RAW_PER_BLOCK];     // 12-bit ADC counts (0-4095), centred near half supply
    uint16_t env[EMG_ENV_PER_BLOCK + 1]; // 12-bit ADC counts, low = relaxed
} emg_block_t;

// Set up the ADC and start sampling. Call once.
esp_err_t emg_start(void);
// Wait for the next 50 ms block. False if the ADC stopped delivering.
bool emg_read_block(emg_block_t *b);
// Times we fell behind the ADC and lost readings.
uint32_t emg_overflows(void);