// Link between the two bands over ESP-NOW (encrypted).
// The left band (arm 1) sends every frame to the right band (arm 0),
// which passes them on to the laptop over Bluetooth unchanged.
#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>
#include "esp_err.h"

// Which arm this board is, from its factory MAC address: 0, 1, or -1 if it's not in the table
int espnow_link_arm(void);

// Start Wi-Fi and ESP-NOW, with the other band as the only (encrypted) peer
esp_err_t espnow_link_start(int arm);

// Arm 1: send one frame to arm 0. False if it couldn't even be queued.
bool espnow_link_send(const uint8_t *data, size_t len);

// t_rx: when it arrived, on this board's clock (microseconds), for clock sync.
size_t espnow_link_receive(uint8_t *buf, size_t size, int64_t *t_rx);

// Frames not delivered: not acknowledged by arm 0 (seen on arm 1), or no room to keep them (arm 0)
uint32_t espnow_link_failed(void);