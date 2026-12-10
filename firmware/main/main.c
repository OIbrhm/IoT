#include "driver/i2c_master.h"
#include "esp_log.h"
#include "esp_timer.h"
#include "freertos/FreeRTOS.h"
#include "freertos/queue.h"
#include "freertos/task.h"
#include "max30102.h"
#include "mpu6050.h"
#include <stdio.h>
#include <string.h>
# include "ble_link.h"
#include "emg.h"
#include "espnow_link.h"

static const char *TAG = "main";


static uint8_t arm_id;     // 0 = right arm (main), 1 = left arm; found from the MAC address at start
#define HAS_PPG (arm_id == 0)  // only the right arm has a pulse sensor (the other was damaged)
#define HAS_EMG (arm_id == 0)  // and the only EMG sensor
#define IMU_PER_FRAME 4    // 4 readings => one frame every 40 ms
#define MAX_FRAME 256      // bytes

#define FAILS_BEFORE_RESET 3   // this many bad reads in a row: assume the sensor was reset
#define RETRY_US 500000        // then try to set it up again at most twice a second

#define USB_MIN_GAP_US 1000000  /// at most one USB frame every 1 s; set to 0 to send all (needed for record_usb)

enum { FRAME_IMU = 1, FRAME_PPG = 2, FRAME_STATUS = 3, FRAME_EMG_RAW = 4, FRAME_EMG_ENV = 5, FRAME_SYNC = 6};
enum { UPPER_OK = 1 << 0, WRIST_OK = 1 << 1 };   // bits of imu_record_t.flags

// One motion reading: both IMUs, with the time it was taken.
// A sensor that failed is sent as zeros with its flag bit cleared, so the other is still kept.
typedef struct {
    int64_t t_us;
    uint8_t flags;
    mpu6050_sample_t upper, wrist;
} imu_record_t;

// One batch of pulse samples, with the time it was collected
typedef struct {
    int64_t t_us;
    int count;
    max30102_sample_t s[MAX30102_FIFO_LEN];
} ppg_record_t;

// What we know about each sensor's health
typedef struct {
    i2c_master_dev_handle_t dev;
    int fails;          // bad reads in a row
    int64_t next_try;   // earliest time to try setting it up again
} sensor_t;

static sensor_t upper, wrist, ppg;
static QueueHandle_t imu_q, ppg_q, emg_q;
static volatile uint32_t bad_reads, dropped, resets;

// Read one IMU. If it keeps failing, it was probably reset by a power glitch:
// wait, then write its settings again.
static bool read_imu(sensor_t *s, mpu6050_sample_t *out, int64_t now) {
    memset(out, 0, sizeof *out);
    if (s->fails >= FAILS_BEFORE_RESET) {
        if (now < s->next_try) return false;           // not time to retry yet
        s->next_try = now + RETRY_US;
        if (mpu6050_setup(s->dev) != ESP_OK) { bad_reads++; return false; }   // still not answering: count it
        s->fails = 0;
        resets++;
    }
    bool ok = mpu6050_read(s->dev, out) == ESP_OK;
    // A real sensor always feels gravity, so all-zero acceleration means it's asleep
    if (ok && out->ax == 0 && out->ay == 0 && out->az == 0) ok = false;
    if (ok) {
        s->fails = 0;
    } else {
        s->fails++;
        bad_reads++;
        memset(out, 0, sizeof *out);
    }
    return ok;
}

// Read the pulse sensor. No new samples for several reads in a row also means it was reset.
static bool read_ppg(sensor_t *s, ppg_record_t *p, int64_t now) {
    p->count = 0;
    if (s->fails >= FAILS_BEFORE_RESET) {
        if (now < s->next_try) return false;
        s->next_try = now + RETRY_US;
        if (max30102_setup(s->dev) != ESP_OK) { bad_reads++; return false; }   // still not answering: count it
        s->fails = 0;
        resets++;
        return false;                                  // its FIFO is empty right after setup
    }
    esp_err_t err = max30102_read(s->dev, p->s, &p->count);
    if (err != ESP_OK) bad_reads++;
    if (err != ESP_OK || p->count == 0) {
        s->fails++;
        return false;
    }
    s->fails = 0;
    return true;
}

// Start one bus on the given pins
static i2c_master_bus_handle_t open_bus(i2c_port_num_t port, gpio_num_t sda, gpio_num_t scl) {
    i2c_master_bus_config_t cfg = {
        .i2c_port = port,
        .sda_io_num = sda,
        .scl_io_num = scl,
        .clk_source = I2C_CLK_SRC_DEFAULT,
        .glitch_ignore_cnt = 7,
        .flags.enable_internal_pullup = true,
    };
    i2c_master_bus_handle_t bus;
    ESP_ERROR_CHECK(i2c_new_master_bus(&cfg, &bus));
    return bus;
}

// Look for an IMU at 0x68, then 0x69
static bool find_imu(const char *name, i2c_master_bus_handle_t bus, i2c_master_dev_handle_t *dev) {
    for (uint8_t addr = 0x68; addr <= 0x69; addr++) {
        if (i2c_master_probe(bus, addr, 50) == ESP_OK) {
            ESP_LOGI(TAG, "%s found at 0x%02X", name, addr);
            return mpu6050_init(bus, addr, dev) == ESP_OK;
        }
    }
    ESP_LOGE(TAG, "%s NOT found: check its wires", name);
    return false;
}

// Runs every 10 ms: read the sensors and put the results in the queues
static void sample_task(void *arg) {
    TickType_t wake = xTaskGetTickCount();
    uint32_t tick = 0;

    while (1) {
        vTaskDelayUntil(&wake, pdMS_TO_TICKS(10));

        imu_record_t r = {.t_us = esp_timer_get_time()};
        if (read_imu(&upper, &r.upper, r.t_us)) r.flags |= UPPER_OK;
        if (read_imu(&wrist, &r.wrist, r.t_us)) r.flags |= WRIST_OK;
        if (xQueueSend(imu_q, &r, 0) != pdTRUE) dropped++;    // sent even if a sensor failed

        if (HAS_PPG && ++tick % 5 == 0) {            // pulse sensor every 50 ms
            ppg_record_t p = {.t_us = esp_timer_get_time()};
            if (read_ppg(&ppg, &p, p.t_us) && xQueueSend(ppg_q, &p, 0) != pdTRUE) dropped++;
        }
    }
}

// Write numbers into a byte buffer, lowest byte first. Each returns the next free position.
static size_t put_u8(uint8_t *b, size_t i, uint8_t v) {
    b[i] = v;
    return i + 1;
}

static size_t put_u16(uint8_t *b, size_t i, uint16_t v) {
    i = put_u8(b, i, v & 0xFF);
    return put_u8(b, i, v >> 8);
}

static size_t put_u24(uint8_t *b, size_t i, uint32_t v) {
    i = put_u16(b, i, v & 0xFFFF);
    return put_u8(b, i, (v >> 16) & 0xFF);
}

static size_t put_u32(uint8_t *b, size_t i, uint32_t v) {
    i = put_u16(b, i, v & 0xFFFF);
    return put_u16(b, i, v >> 16);
}

// Every frame starts with: type, arm, sequence number, sample count (5 bytes)
static size_t put_header(uint8_t *b, uint8_t type, uint16_t seq, uint8_t count) {
    size_t i = put_u8(b, 0, type);
    i = put_u8(b, i, arm_id);
    i = put_u16(b, i, seq);
    return put_u8(b, i, count);
}

static size_t put_imu(uint8_t *b, size_t i, const mpu6050_sample_t *s) {
    i = put_u16(b, i, (uint16_t)s->ax);
    i = put_u16(b, i, (uint16_t)s->ay);
    i = put_u16(b, i, (uint16_t)s->az);
    i = put_u16(b, i, (uint16_t)s->gx);
    i = put_u16(b, i, (uint16_t)s->gy);
    return put_u16(b, i, (uint16_t)s->gz);
}

// Send one frame over USB as a text line: "F " + base64 + newline.
// Base64 turns every 3 bytes into 4 printable characters, so frames can't be mistaken for log text.
static void send_usb(const uint8_t *b, size_t len) {
    static const char B64[] = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    char line[2 + 4 * ((MAX_FRAME + 2) / 3) + 1];
    size_t j = 0;
    line[j++] = 'F';
    line[j++] = ' ';
    for (size_t i = 0; i < len; i += 3) {
        uint32_t v = (uint32_t)b[i] << 16;
        if (i + 1 < len) v |= (uint32_t)b[i + 1] << 8;
        if (i + 2 < len) v |= b[i + 2];
        line[j++] = B64[(v >> 18) & 63];
        line[j++] = B64[(v >> 12) & 63];
        line[j++] = (i + 1 < len) ? B64[(v >> 6) & 63] : '=';
        line[j++] = (i + 2 < len) ? B64[v & 63] : '=';
    }
    line[j++] = '\n';
    fwrite(line, 1, j, stdout);
}

// The left band sends every frame to the right band over ESP-NOW. The right band sends
// to the laptop over Bluetooth when it is listening. Otherwise (and always on the left
// band, for checking) a thinned-out copy goes to USB.
static void send_frame(const uint8_t *b, size_t len) {
    static int64_t last_usb;   // when we last sent a frame over USB (static: kept between calls)
    if (arm_id == 1) {
        espnow_link_send(b, len);
    } else if (ble_link_ready()) {
        if (!ble_link_send(b, len)) dropped++;   // Bluetooth had no free buffer: the frame is lost
        return;
    }
    int64_t now = esp_timer_get_time();
    if (now - last_usb >= USB_MIN_GAP_US) {
        send_usb(b, len);
        last_usb = now;
    }
}

// Read 50 ms blocks of EMG and pass them to the sender
static void emg_task(void *arg) {
    emg_block_t b;
    while (1) {
        if (emg_read_block(&b) && xQueueSend(emg_q, &b, 0) != pdTRUE) dropped++;
    }
}

void app_main(void) {
    int arm = espnow_link_arm();
    if (arm < 0) return;   // a board we don't know: the reason is in the log
    arm_id = arm;

    i2c_master_bus_handle_t bus1 = open_bus(I2C_NUM_0, GPIO_NUM_19, GPIO_NUM_21);   // wrist IMU
    i2c_master_bus_handle_t bus2 = open_bus(I2C_NUM_1, GPIO_NUM_22, GPIO_NUM_23);   // upper-arm IMU + pulse sensor

    bool ok = find_imu("wrist", bus1, &wrist.dev);
    ok = find_imu("upper", bus2, &upper.dev) && ok;
    if (HAS_PPG) ok = (max30102_init(bus2, &ppg.dev) == ESP_OK) && ok;
    if (!ok) {
        ESP_LOGE(TAG, "A sensor is missing: stopping");
        return;
    }

    imu_q = xQueueCreate(64, sizeof(imu_record_t));
    ppg_q = xQueueCreate(16, sizeof(ppg_record_t));
    configASSERT(imu_q && ppg_q);
    if (arm_id == 0) ble_link_start("arm-0");   // only the right band talks to the laptop
    if (espnow_link_start(arm_id) != ESP_OK) ESP_LOGE(TAG, "ESP-NOW did not start: the bands can't talk");
    xTaskCreatePinnedToCore(sample_task, "sample", 4096, NULL, 10, NULL, 1);

    emg_q = xQueueCreate(8, sizeof(emg_block_t));
    configASSERT(emg_q);
    if (!HAS_EMG) ESP_LOGI(TAG, "no EMG on this arm");
    else if (emg_start() == ESP_OK) xTaskCreatePinnedToCore(emg_task, "emg", 4096, NULL, 9, NULL, 1);
    else ESP_LOGE(TAG, "EMG did not start: carrying on without it");

    // // Take results out of the queues and check the timing
    // imu_record_t r;
    // ppg_record_t p;
    // int64_t imu_first = 0, imu_prev = 0, ppg_first = 0, ppg_last = 0, last_print = 0;
    // int64_t min_gap = INT64_MAX, max_gap = 0;
    // uint32_t imu_n = 0, ppg_n = 0;

    // while (1) {
    //     if (xQueueReceive(imu_q, &r, pdMS_TO_TICKS(1000)) == pdTRUE) {
    //         if (imu_n == 0) {
    //             imu_first = last_print = r.t_us;
    //         } else {
    //             int64_t gap = r.t_us - imu_prev;
    //             if (gap < min_gap) min_gap = gap;
    //             if (gap > max_gap) max_gap = gap;
    //         }
    //         imu_prev = r.t_us;
    //         imu_n++;
    //     }
    //     while (xQueueReceive(ppg_q, &p, 0) == pdTRUE) {
    //         if (ppg_first == 0) ppg_first = p.t_us;   // start counting after the first batch
    //         else ppg_n += p.count;
    //         ppg_last = p.t_us;
    //     }
    //     if (imu_prev - last_print >= 5000000) {       // every 5 seconds
    //         ESP_LOGI(TAG, "IMU %.2f /s   gap %lld to %lld us   PPG %.2f /s   bad %lu   dropped %lu",
    //                  (imu_n - 1) * 1e6 / (imu_prev - imu_first), min_gap, max_gap,
    //                  ppg_n * 1e6 / (ppg_last - ppg_first),
    //                  (unsigned long)bad_reads, (unsigned long)dropped);
    //         min_gap = INT64_MAX;
    //         max_gap = 0;
    //         last_print = imu_prev;
    //     }

    // Take readings out of the queues, pack them into frames, and send them
    uint8_t imu_buf[MAX_FRAME], buf[MAX_FRAME];
    uint16_t imu_seq = 0, ppg_seq = 0, status_seq = 0, raw_seq = 0, env_seq = 0, sync_seq = 0;
    size_t imu_len = 0;
    int imu_n = 0;
    int64_t last_status = 0;

    while (1) {
        imu_record_t r;
        if (xQueueReceive(imu_q, &r, pdMS_TO_TICKS(100)) == pdTRUE) {
            if (imu_n == 0) imu_len = 5;                     // leave room for the header
            imu_len = put_u32(imu_buf, imu_len, (uint32_t)r.t_us);
            imu_len = put_u8(imu_buf, imu_len, r.flags);
            imu_len = put_imu(imu_buf, imu_len, &r.upper);
            imu_len = put_imu(imu_buf, imu_len, &r.wrist);
            if (++imu_n == IMU_PER_FRAME) {
                put_header(imu_buf, FRAME_IMU, imu_seq++, imu_n);
                send_frame(imu_buf, imu_len);
                imu_n = 0;
            }
        }

        ppg_record_t p;
        while (xQueueReceive(ppg_q, &p, 0) == pdTRUE) {
            size_t len = put_header(buf, FRAME_PPG, ppg_seq++, p.count);
            len = put_u32(buf, len, (uint32_t)p.t_us);
            for (int i = 0; i < p.count; i++) {
                len = put_u24(buf, len, p.s[i].red);
                len = put_u24(buf, len, p.s[i].ir);
            }
            send_frame(buf, len);
        }

        emg_block_t e;
        while (xQueueReceive(emg_q, &e, 0) == pdTRUE) {
            size_t len = put_header(buf, FRAME_EMG_RAW, raw_seq++, EMG_RAW_PER_BLOCK);
            len = put_u32(buf, len, (uint32_t)e.t_raw_us);
            for (int i = 0; i < EMG_RAW_PER_BLOCK; i++) len = put_u16(buf, len, e.raw[i]);
            send_frame(buf, len);
            if (e.n_env > 0) {
                len = put_header(buf, FRAME_EMG_ENV, env_seq++, e.n_env);
                len = put_u32(buf, len, (uint32_t)e.t_env_us);
                for (int i = 0; i < e.n_env; i++) len = put_u16(buf, len, e.env[i]);
                send_frame(buf, len);
            }
        }

        // Frames from the left band: pass them on unchanged (they already say arm 1).
        // Its status frames carry the time they were sent, on its clock. Add when each one
        // arrived, on our clock: these pairs let the laptop line up the two clocks.
        size_t n;
        int64_t t_rx;
        while ((n = espnow_link_receive(buf, sizeof buf, &t_rx)) > 0) {
            send_frame(buf, n);
            if (buf[0] == FRAME_STATUS && n >= 9) {
                uint32_t t_tx = buf[5] | buf[6] << 8 | buf[7] << 16 | (uint32_t)buf[8] << 24;
                size_t len = put_header(buf, FRAME_SYNC, sync_seq++, 1);
                len = put_u32(buf, len, (uint32_t)t_rx);   // arrived (our clock)
                len = put_u32(buf, len, t_tx);             // sent (left band's clock)
                send_frame(buf, len);
            }
        }

        int64_t now = esp_timer_get_time();
        if (now - last_status >= 1000000) {                  // once a second
            size_t len = put_header(buf, FRAME_STATUS, status_seq++, 0);
            len = put_u32(buf, len, (uint32_t)now);
            len = put_u32(buf, len, bad_reads);
            len = put_u32(buf, len, dropped + emg_overflows() + espnow_link_failed());   // queues full, ADC buffer full, ESP-NOW not delivered
            len = put_u32(buf, len, resets);
            send_frame(buf, len);
            last_status = now;
        }
    }
}

        