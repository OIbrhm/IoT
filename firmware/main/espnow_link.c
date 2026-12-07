#include "espnow_link.h"
#include <string.h>
#include "esp_check.h"
#include "esp_event.h"
#include "esp_log.h"
#include "esp_mac.h"
#include "esp_netif.h"
#include "esp_now.h"
#include "esp_wifi.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "nvs_flash.h"
#include "secrets.h"   // ESPNOW_PMK, ESPNOW_LMK (git-ignored: copy secrets.example.h)
#include "esp_timer.h"

static const char *TAG = "espnow";

#define CHANNEL 1      // both bands must use the same Wi-Fi channel
#define QUEUE_LEN 16   // frames from arm 1 waiting to be passed on (more than 0.1 s of them)

// The two bands, told apart by their factory MAC address (Wi-Fi station address)
static const uint8_t BAND_MAC[2][6] = {
    {0x6c, 0xc8, 0x40, 0x35, 0x27, 0x30},   // arm 0: right, board 1
    {0x6c, 0xc8, 0x40, 0x35, 0x01, 0x94},   // arm 1: left, board 2
};

typedef struct {
    int64_t t_rx; // when it arrived, on this board's clock
    uint8_t len;
    uint8_t data[ESP_NOW_MAX_DATA_LEN];
} rx_frame_t;


static QueueHandle_t rx_q;
static int peer;                     // the other band's arm number
static volatile uint32_t failed;

int espnow_link_arm(void) {
    uint8_t mac[6];
    ESP_ERROR_CHECK(esp_read_mac(mac, ESP_MAC_WIFI_STA));
    for (int arm = 0; arm < 2; arm++) {
        if (memcmp(mac, BAND_MAC[arm], 6) == 0) return arm;
    }
    ESP_LOGE(TAG, "unknown board " MACSTR ": add it to BAND_MAC", MAC2STR(mac));
    return -1;
}

// Runs in the Wi-Fi task when a frame arrives. The data is only valid during this call,
// so copy it into the queue; the sender loop passes it on.
static void on_receive(const esp_now_recv_info_t *info, const uint8_t *data, int len) {
    int64_t now = esp_timer_get_time();   // first, so the time is as close to arrival as possible
    if (memcmp(info->src_addr, BAND_MAC[peer], 6) != 0) return;   // not from the other band
    if (len <= 0 || len > ESP_NOW_MAX_DATA_LEN) return;
    rx_frame_t f = {.t_rx = now, .len = (uint8_t)len};
    memcpy(f.data, data, len);
    if (xQueueSend(rx_q, &f, 0) != pdTRUE) failed++;
}

// Runs in the Wi-Fi task after each send: did arm 0 acknowledge it? (ESP-NOW retries first)
static void on_sent(const esp_now_send_info_t *info, esp_now_send_status_t status) {
    if (status != ESP_NOW_SEND_SUCCESS) failed++;
}

esp_err_t espnow_link_start(int arm) {
    peer = 1 - arm;

    // Wi-Fi keeps calibration data in flash storage (NVS). Bluetooth may have set it up already.
    esp_err_t err = nvs_flash_init();
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_RETURN_ON_ERROR(err, TAG, "nvs");
    ESP_RETURN_ON_ERROR(esp_netif_init(), TAG, "netif");
    err = esp_event_loop_create_default();
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) return err;   // already made is fine

    // Wi-Fi on, but never joining a network: ESP-NOW only needs the radio
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    ESP_RETURN_ON_ERROR(esp_wifi_init(&cfg), TAG, "wifi init");
    ESP_RETURN_ON_ERROR(esp_wifi_set_storage(WIFI_STORAGE_RAM), TAG, "wifi storage");
    ESP_RETURN_ON_ERROR(esp_wifi_set_mode(WIFI_MODE_STA), TAG, "wifi mode");
    ESP_RETURN_ON_ERROR(esp_wifi_start(), TAG, "wifi start");
    ESP_RETURN_ON_ERROR(esp_wifi_set_channel(CHANNEL, WIFI_SECOND_CHAN_NONE), TAG, "channel");

    rx_q = xQueueCreate(QUEUE_LEN, sizeof(rx_frame_t));
    ESP_RETURN_ON_FALSE(rx_q, ESP_ERR_NO_MEM, TAG, "queue");
    ESP_RETURN_ON_ERROR(esp_now_init(), TAG, "esp-now init");
    ESP_RETURN_ON_ERROR(esp_now_register_recv_cb(on_receive), TAG, "receive callback");
    ESP_RETURN_ON_ERROR(esp_now_register_send_cb(on_sent), TAG, "send callback");

    // Encryption: the PMK protects the LMK; the LMK encrypts every frame (AES-CCMP)
    static const uint8_t pmk[ESP_NOW_KEY_LEN] = ESPNOW_PMK;
    static const uint8_t lmk[ESP_NOW_KEY_LEN] = ESPNOW_LMK;
    ESP_RETURN_ON_ERROR(esp_now_set_pmk(pmk), TAG, "pmk");
    esp_now_peer_info_t p = {.channel = CHANNEL, .ifidx = WIFI_IF_STA, .encrypt = true};
    memcpy(p.peer_addr, BAND_MAC[peer], 6);
    memcpy(p.lmk, lmk, ESP_NOW_KEY_LEN);
    ESP_RETURN_ON_ERROR(esp_now_add_peer(&p), TAG, "add peer");

    ESP_LOGI(TAG, "arm %d linked to arm %d (" MACSTR ") on channel %d, encrypted", arm, peer,
             MAC2STR(p.peer_addr), CHANNEL);
    return ESP_OK;
}

bool espnow_link_send(const uint8_t *data, size_t len) {
    if (esp_now_send(BAND_MAC[peer], data, len) == ESP_OK) return true;
    failed++;
    return false;
}

size_t espnow_link_receive(uint8_t *buf, size_t size, int64_t *t_rx) {
    rx_frame_t f;
    if (rx_q == NULL || xQueueReceive(rx_q, &f, 0) != pdTRUE) return 0;
    if (f.len > size) return 0;
    memcpy(buf, f.data, f.len);
    *t_rx = f.t_rx;
    return f.len;
}

uint32_t espnow_link_failed(void) { return failed; }
