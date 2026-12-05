#pragma once
#include <stdbool.h>
#include <stddef.h>
#include <stdint.h>

// Start Bluetooth and advertise under this name, e.g. "curlband-0". Call once.
void ble_link_start(const char *name);
// True when a laptop is connected and has asked for frames.
bool ble_link_ready(void);
// Send one frame as one notification. False if it could not be sent.
bool ble_link_send(const uint8_t *data, size_t len);