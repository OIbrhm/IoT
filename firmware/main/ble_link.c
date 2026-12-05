#include "ble_link.h"
#include <string.h>
#include "esp_log.h"
#include "nvs_flash.h"
#include "host/ble_hs.h"
#include "host/util/util.h"
#include "nimble/nimble_port.h"
#include "nimble/nimble_port_freertos.h"
#include "services/gap/ble_svc_gap.h"
#include "services/gatt/ble_svc_gatt.h"
#include <inttypes.h>
#include "esp_random.h"

static const char *TAG = "ble";

void ble_store_config_init(void);           // NimBLE's flash store for bonds (no public header)

// Our own IDs for the service and its one characteristic. 
// The text form is => c0de0001-5f0a-4b6e-9a3d-1c2b3a4d5e6f (and ...0002...)
//NimBLE wants the bytes backwards.
static const ble_uuid128_t SERVICE_ID = BLE_UUID128_INIT(
    0x6f, 0x5e, 0x4d, 0x3a, 0x2b, 0x1c, 0x3d, 0x9a, 0x6e, 0x4b, 0x0a, 0x5f, 0x01, 0x00, 0xde, 0xc0);
static const ble_uuid128_t FRAMES_ID = BLE_UUID128_INIT(
    0x6f, 0x5e, 0x4d, 0x3a, 0x2b, 0x1c, 0x3d, 0x9a, 0x6e, 0x4b, 0x0a, 0x5f, 0x02, 0x00, 0xde, 0xc0);

static uint16_t frames_handle;                                // NimBLE fills this in at start-up
static volatile uint16_t conn = BLE_HS_CONN_HANDLE_NONE;     // the laptop's connection, if any
static volatile bool subscribed;                              // has the laptop asked for frames?
static uint8_t addr_type;

// Frames are only pushed out, never read or written, so any direct access is refused.
static int frames_access(uint16_t c, uint16_t h, struct ble_gatt_access_ctxt *ctxt, void *arg) {
    return BLE_ATT_ERR_UNLIKELY;
}

static const struct ble_gatt_svc_def services[] = {
    {
        .type = BLE_GATT_SVC_TYPE_PRIMARY,
        .uuid = &SERVICE_ID.u,
        .characteristics = (struct ble_gatt_chr_def[]){
            {
                .uuid = &FRAMES_ID.u,
                .access_cb = frames_access,
                // Subscribing needs an encrypted link made with a passkey (not "Just Works").
                .flags = BLE_GATT_CHR_F_NOTIFY | BLE_GATT_CHR_F_NOTIFY_INDICATE_ENC |
                BLE_GATT_CHR_F_NOTIFY_INDICATE_AUTHEN,
                .val_handle = &frames_handle,
            },
            {0},   // end of characteristics
        },
    },
    {0},   // end of services
};

static int on_gap_event(struct ble_gap_event *e, void *arg);

static void advertise(void) {
    const char *name = ble_svc_gap_device_name();
    struct ble_hs_adv_fields fields = {0};
    fields.flags = BLE_HS_ADV_F_DISC_GEN | BLE_HS_ADV_F_BREDR_UNSUP;
    fields.name = (uint8_t *)name;
    fields.name_len = strlen(name);
    fields.name_is_complete = 1;
    int rc = ble_gap_adv_set_fields(&fields);
    if (rc == 0) {
        struct ble_gap_adv_params params = {0};
        params.conn_mode = BLE_GAP_CONN_MODE_UND;   // anyone may connect
        params.disc_mode = BLE_GAP_DISC_MODE_GEN;   // and anyone scanning can see us
        rc = ble_gap_adv_start(addr_type, NULL, BLE_HS_FOREVER, &params, on_gap_event, NULL);
    }
    if (rc != 0) ESP_LOGE(TAG, "advertising failed: %d", rc);
    else ESP_LOGI(TAG, "advertising as %s", name);
}

static int on_gap_event(struct ble_gap_event *e, void *arg) {
    switch (e->type) {
        case BLE_GAP_EVENT_PASSKEY_ACTION:
        // Pairing: make up a random 6-digit passkey and show it on USB only.
        // Whoever pairs must type it, so they need the board's cable as well as radio range.
        if (e->passkey.params.action == BLE_SM_IOACT_DISP) {
            struct ble_sm_io io = {.action = BLE_SM_IOACT_DISP,
                                   .passkey = 100000 + esp_random() % 900000};
            ESP_LOGW(TAG, "PAIRING PASSKEY: %06" PRIu32, io.passkey);
            ble_sm_inject_io(e->passkey.conn_handle, &io);
        }
        break;

    case BLE_GAP_EVENT_ENC_CHANGE:
        if (e->enc_change.status == 0) {
            struct ble_gap_conn_desc d;
            if (ble_gap_conn_find(e->enc_change.conn_handle, &d) == 0)
                ESP_LOGI(TAG, "encrypted (passkey-checked %d, bonded %d)",
                         d.sec_state.authenticated, d.sec_state.bonded);
        } else {
            ESP_LOGW(TAG, "encryption failed, status %d", e->enc_change.status);
        }
        break;

    case BLE_GAP_EVENT_REPEAT_PAIRING: {
        // A laptop we know wants to pair again (it lost its keys): forget the old bond, carry on.
        struct ble_gap_conn_desc d;
        if (ble_gap_conn_find(e->repeat_pairing.conn_handle, &d) == 0)
            ble_store_util_delete_peer(&d.peer_id_addr);
        return BLE_GAP_REPEAT_PAIRING_RETRY;
    }

    case BLE_GAP_EVENT_CONNECT:
        if (e->connect.status != 0) {
            advertise();   // the attempt failed: be visible again
            break;
        }
        conn = e->connect.conn_handle;
        ESP_LOGI(TAG, "connected");
        // Ask for a radio exchange every 7.5-15 ms (units of 1.25 ms); give up after 4 s of silence.
        struct ble_gap_upd_params p = {.itvl_min = 6, .itvl_max = 12, .latency = 0,
                                       .supervision_timeout = 400};
        ble_gap_update_params(conn, &p);
        break;

    case BLE_GAP_EVENT_DISCONNECT:
        ESP_LOGI(TAG, "disconnected, reason %d", e->disconnect.reason);
        conn = BLE_HS_CONN_HANDLE_NONE;
        subscribed = false;
        advertise();
        break;

    case BLE_GAP_EVENT_SUBSCRIBE:
        if (e->subscribe.attr_handle == frames_handle) {
            subscribed = e->subscribe.cur_notify;
            ESP_LOGI(TAG, "frames %s", subscribed ? "on" : "off");
        }
        break;

    case BLE_GAP_EVENT_MTU:
        ESP_LOGI(TAG, "MTU %d (largest frame needs %d)", e->mtu.value, 121 + 3);
        break;
    case BLE_GAP_EVENT_ADV_COMPLETE:
        advertise();
        break;
    }
    return 0;
}

// Called when the Bluetooth host and radio are ready.
static void on_sync(void) {
    ble_hs_util_ensure_addr(0);
    ble_hs_id_infer_auto(0, &addr_type);
    advertise();
}

static void host_task(void *arg) {
    nimble_port_run();   // runs until Bluetooth is stopped
    nimble_port_freertos_deinit();
}

void ble_link_start(const char *name) {
    esp_err_t err = nvs_flash_init();   // Bluetooth keeps its settings in flash storage (NVS)
    if (err == ESP_ERR_NVS_NO_FREE_PAGES || err == ESP_ERR_NVS_NEW_VERSION_FOUND) {
        ESP_ERROR_CHECK(nvs_flash_erase());
        err = nvs_flash_init();
    }
    ESP_ERROR_CHECK(err);
    ESP_ERROR_CHECK(nimble_port_init());

    ble_svc_gap_init();
    ble_svc_gatt_init();
    ble_svc_gap_device_name_set(name);
    if (ble_gatts_count_cfg(services) != 0 || ble_gatts_add_svcs(services) != 0) {
        ESP_LOGE(TAG, "could not add the frames service");
        return;
    }
    
    // Security: LE Secure Connections, passkey shown by the board, keys saved (bonding)
    ble_hs_cfg.sm_io_cap = BLE_HS_IO_DISPLAY_ONLY;   // we can "display" (log) a passkey, not type one
    ble_hs_cfg.sm_sc = 1;                            // LE Secure Connections (elliptic-curve keys)
    ble_hs_cfg.sm_mitm = 1;                          // insist on the passkey: no "Just Works"
    ble_hs_cfg.sm_bonding = 1;                       // remember keys so pairing happens once
    ble_hs_cfg.sm_our_key_dist |= BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
    ble_hs_cfg.sm_their_key_dist |= BLE_SM_PAIR_KEY_DIST_ENC | BLE_SM_PAIR_KEY_DIST_ID;
    ble_hs_cfg.store_status_cb = ble_store_util_status_rr;   // if the store is full, drop the oldest
    ble_store_config_init();
    ble_hs_cfg.sync_cb = on_sync;

    nimble_port_freertos_init(host_task);
}

bool ble_link_ready(void) {
    return conn != BLE_HS_CONN_HANDLE_NONE && subscribed;
}

bool ble_link_send(const uint8_t *data, size_t len) {
    uint16_t c = conn;
    if (c == BLE_HS_CONN_HANDLE_NONE || !subscribed) return false;
    if (len + 3 > ble_att_mtu(c)) return false;            // too big for one notification
    struct os_mbuf *om = ble_hs_mbuf_from_flat(data, len);  // copy into a Bluetooth buffer
    if (om == NULL) return false;                           // no free buffers: the radio is behind
    return ble_gatts_notify_custom(c, frames_handle, om) == 0;
}