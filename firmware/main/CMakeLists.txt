idf_component_register(SRCS "main.c" "ble_link.c" "espnow_link.c"
                        INCLUDE_DIRS "."
                        PRIV_REQUIRES esp_driver_i2c esp_timer mpu6050 max30102 emg bt nvs_flash esp_wifi esp_netif esp_event)