#include <Arduino.h>
#include <WiFi.h>
#include <WiFiUdp.h>
#include <driver/i2s.h>
#include "esp_wifi.h"   // CSI API (esp_wifi_set_csi*)
#include "secrets.h"    // WIFI_SSID, WIFI_PASSWORD, UDP_HOST, CSI_HOST (gitignored)

// ===== CONFIGURATION =====
const int   UDP_PORT = 5006;              // audio stream port
const int   CSI_PORT = 5005;              // CSI stream port (RuView ADR-018 format)
#define NODE_ID         1
#define CSI_MAX_BYTES   256               // LLTF = 128 B; headroom for other frame types

// I2S pins (INMP441)
#define I2S_WS   6
#define I2S_SCK  5
#define I2S_SD   4

#define SAMPLE_RATE     16000
#define SAMPLES_PER_READ 128      // samples per single I2S read

// How many I2S reads are coalesced into one UDP packet.
// Fewer, larger packets = far less pbuf pool pressure (avoids ENOMEM/12).
#define READS_PER_PACKET 4        // 4 * 128 * 2 = 1024 bytes per packet

// Digital microphone gain. The INMP441 is a 24-bit mic with a wide dynamic
// range - speech produces very small values, so it needs amplification.
// Useful range is roughly 8..64 (higher = louder, but clips sooner).
#define MIC_GAIN        20

#define AUDIO_ENABLED   1

WiFiUDP udp;
int32_t rawBuf[SAMPLES_PER_READ];                       // raw 32-bit samples from I2S
int16_t packetBuf[SAMPLES_PER_READ * READS_PER_PACKET]; // rescaled to 16-bit

// ===== CSI =====
// Raw CSI record passed from the callback (core 0) to the sender task.
typedef struct {
  int8_t   rssi;
  int8_t   noise_floor;
  uint16_t len;                  // number of I/Q bytes
  int8_t   iq[CSI_MAX_BYTES];    // (imag, real) int8 pairs from the radio
} csi_record_t;

WiFiUDP       udpCsi;            // separate socket - never interleaves with audio
QueueHandle_t csiQueue = NULL;
uint32_t      csiFreqMhz = 2412; // set after association from the AP channel
volatile uint32_t csiRxCount = 0; // callback invocations (diagnostics)
volatile uint32_t csiTxCount = 0; // packets sent (diagnostics)
volatile bool     csiOn      = false; // CSI enabled flag (loop() enables it after association)

// ===== WIFI STATE =====
unsigned long lastReconnectAttempt = 0;
const unsigned long RECONNECT_INTERVAL_MS = 5000;

void enableCSI();  // forward declaration - CSI is enabled only after association

// WiFi event logging - shows WHY the link drops (reason code).
void onWiFiEvent(WiFiEvent_t event, WiFiEventInfo_t info) {
  switch (event) {
    case ARDUINO_EVENT_WIFI_STA_GOT_IP:
      Serial.printf("[WiFi] Connected, IP: %s\n", WiFi.localIP().toString().c_str());
      // Do NOT enable CSI here (event-loop task context). loop() does it from
      // the main task - enabling from the event context yields a stub buffer.
      break;
    case ARDUINO_EVENT_WIFI_STA_DISCONNECTED:
      Serial.printf("[WiFi] Disconnected, reason=%d\n", info.wifi_sta_disconnected.reason);
      csiOn = false;  // CSI must be re-enabled after reconnect
      break;
    default:
      break;
  }
}

void connectWiFi() {
  Serial.printf("[WiFi] Connecting to \"%s\"...\n", WIFI_SSID);
  // Do NOT call WiFi.disconnect(true) - on the ESP32-S3 a full radio power-down
  // (wifioff) breaks the CSI engine: after re-association it returns a stub
  // buffer (0,1,2,3...) instead of real CSI. This was the actual cause of the
  // "frozen CSI" bug. A plain begin() is sufficient.
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
}

// CSI callback - runs in the WiFi driver task context (core 0).
// MUST be short: only copy the record into the queue; a separate task sends it.
void csiCallback(void *ctx, wifi_csi_info_t *info) {
  if (!info || !info->buf || !csiQueue) return;
  csi_record_t rec;
  rec.rssi        = info->rx_ctrl.rssi;
  rec.noise_floor = info->rx_ctrl.noise_floor;
  uint16_t len = info->len;
  if (len > CSI_MAX_BYTES) len = CSI_MAX_BYTES;
  rec.len = len;
  memcpy(rec.iq, info->buf, len);
  csiRxCount++;
  xQueueSend(csiQueue, &rec, 0);  // zero timeout - drop the record if the queue is full
}

// Sender task: builds a RuView ADR-018 packet (magic 0xC5110001) and sends it on UDP 5005.
void csiSenderTask(void *arg) {
  csi_record_t rec;
  static uint8_t pkt[20 + CSI_MAX_BYTES];
  uint32_t seq = 0;
  for (;;) {
    if (xQueueReceive(csiQueue, &rec, portMAX_DELAY) != pdTRUE) continue;
    if (WiFi.status() != WL_CONNECTED) continue;

    uint32_t magic = 0xC5110001;
    uint16_t nsub  = rec.len / 2;
    memcpy(pkt + 0, &magic, 4);
    pkt[4] = (uint8_t)NODE_ID;
    pkt[5] = 1;                       // 1 antenna
    memcpy(pkt + 6, &nsub, 2);        // subcarrier count (LE)
    memcpy(pkt + 8, &csiFreqMhz, 4);  // frequency MHz (LE)
    memcpy(pkt + 12, &seq, 4);        // sequence number (LE)
    pkt[16] = (uint8_t)rec.rssi;
    pkt[17] = (uint8_t)rec.noise_floor;
    pkt[18] = 0; pkt[19] = 0;         // reserved
    memcpy(pkt + 20, rec.iq, rec.len);
    seq++;

    udpCsi.beginPacket(CSI_HOST, CSI_PORT);
    udpCsi.write(pkt, 20 + rec.len);
    if (udpCsi.endPacket() == 1) csiTxCount++;
  }
}

// Creates the queue + sender task (once, in setup). CSI itself is enabled by enableCSI().
void setupCSIInfra() {
  csiQueue = xQueueCreate(16, sizeof(csi_record_t));
  if (!csiQueue) { Serial.println("[CSI] Out of RAM for queue!"); return; }
  // Sender pinned to core 0 (audio stays on core 1 / loop()).
  xTaskCreatePinnedToCore(csiSenderTask, "csiSender", 4096, NULL, 1, NULL, 0);
}

// Enables CSI capture - called AFTER association (GOT_IP event).
// On the ESP32, CSI must be enabled with the link up, or the callback never fires.
void enableCSI() {
  // Frequency of the current channel (2.4 GHz: 2412 + (channel-1)*5).
  uint8_t primary = 1; wifi_second_chan_t second;
  if (esp_wifi_get_channel(&primary, &second) == ESP_OK) {
    csiFreqMhz = 2412 + (primary - 1) * 5;
  }

  // Configuration mirrors the proven reference (ESP32-CSI-Tool/esp-csi) and
  // yields live CSI (~64-128 subcarriers). NOTE: the real cause of the "frozen
  // CSI" bug (0,1,2,3... buffer) was NOT this config but WiFi.disconnect(true)
  // in connectWiFi - see the comment there.
  wifi_csi_config_t csi_config = {};
  csi_config.lltf_en           = true;
  csi_config.htltf_en          = true;
  csi_config.stbc_htltf2_en    = true;
  csi_config.ltf_merge_en      = true;
  csi_config.channel_filter_en = false;  // do NOT smooth across subcarriers
  csi_config.manu_scale        = false;

  esp_wifi_set_csi_config(&csi_config);
  esp_wifi_set_csi_rx_cb(csiCallback, NULL);
  esp_err_t e = esp_wifi_set_csi(true);
  Serial.printf("[CSI] enable channel %d (%lu MHz) -> %s:%d : %s\n",
                primary, (unsigned long)csiFreqMhz, CSI_HOST, CSI_PORT,
                esp_err_to_name(e));
}

void setup() {
  Serial.begin(115200);
  delay(1000);

  // --- WiFi: disconnect-resilient configuration ---
  WiFi.persistent(false);          // don't write config to flash on every begin()
  WiFi.mode(WIFI_STA);
  esp_wifi_set_country_code("DE", true); // DE region -> channels 1-13 enabled (matches the AP)
  WiFi.setTxPower(WIFI_POWER_19_5dBm); // maximum TX power (uplink to the AP)
  WiFi.setSleep(false);            // disable modem sleep - essential for continuous streaming
  WiFi.setAutoReconnect(true);     // the core retries on its own after a link loss
  WiFi.onEvent(onWiFiEvent);

  connectWiFi();

  // Wait for the first connection (loop() handles reconnects either way).
  int attempts = 0;
  while (WiFi.status() != WL_CONNECTED && attempts < 40) {
    delay(250);
    Serial.print(".");
    attempts++;
  }
  Serial.println();

  // I2S configuration
  i2s_config_t i2s_config = {
    .mode = (i2s_mode_t)(I2S_MODE_MASTER | I2S_MODE_RX),
    .sample_rate = SAMPLE_RATE,
    .bits_per_sample = I2S_BITS_PER_SAMPLE_32BIT,  // INMP441 is 24-bit -> read the full 32-bit frame
    .channel_format = I2S_CHANNEL_FMT_ONLY_LEFT,
    .communication_format = I2S_COMM_FORMAT_STAND_I2S,
    .intr_alloc_flags = ESP_INTR_FLAG_LEVEL1,
    .dma_buf_count = 8,
    .dma_buf_len = SAMPLES_PER_READ,
    .use_apll = false
  };

  i2s_pin_config_t pin_config = {
    .bck_io_num = I2S_SCK,
    .ws_io_num = I2S_WS,
    .data_out_num = I2S_PIN_NO_CHANGE,
    .data_in_num = I2S_SD
  };

#if AUDIO_ENABLED
  i2s_driver_install(I2S_NUM_0, &i2s_config, 0, NULL);
  i2s_set_pin(I2S_NUM_0, &pin_config);
#endif

  Serial.printf("Free heap: %d bytes\n", ESP.getFreeHeap());
  Serial.printf("Microphone ready, streaming to %s:%d\n", UDP_HOST, UDP_PORT);

  setupCSIInfra();  // queue + task; CSI itself turns on after association (GOT_IP)
}

// Non-blocking reconnect - never stalls the loop, retries every RECONNECT_INTERVAL_MS.
void ensureWiFi() {
  if (WiFi.status() == WL_CONNECTED) return;
  unsigned long now = millis();
  if (now - lastReconnectAttempt >= RECONNECT_INTERVAL_MS) {
    lastReconnectAttempt = now;
    connectWiFi();
  }
}

void loop() {
  ensureWiFi();

  // Enable CSI from the MAIN task (not the event handler) - on the S3,
  // configuring from the event-loop context yielded the 0,1,2,3 stub buffer.
  if (WiFi.status() == WL_CONNECTED && !csiOn) {
    enableCSI();
    csiOn = true;
  }

  // CSI diagnostics once per second: callbacks and transmissions per second.
  static unsigned long lastDiag = 0;
  static uint32_t lastRx = 0, lastTx = 0;
  unsigned long nowMs = millis();
  if (nowMs - lastDiag >= 1000) {
    bool conn = (WiFi.status() == WL_CONNECTED);
    uint8_t ch = 0; wifi_second_chan_t sec; esp_wifi_get_channel(&ch, &sec);
    Serial.printf("[CSI] wifi=%s ip=%s ch=%u rssi=%d | rx_cb=%lu/s tx=%lu/s -> %s:%d\n",
                  conn ? "OK" : "DOWN",
                  conn ? WiFi.localIP().toString().c_str() : "-",
                  ch, conn ? WiFi.RSSI() : 0,
                  (unsigned long)(csiRxCount - lastRx),
                  (unsigned long)(csiTxCount - lastTx), CSI_HOST, CSI_PORT);
    lastRx = csiRxCount; lastTx = csiTxCount; lastDiag = nowMs;
  }

#if !AUDIO_ENABLED
  delay(5);
  return;   // CSI/diagnostics only (audio path compiled out)
#endif

  // Collect several I2S reads and convert 32-bit -> 16-bit with gain.
  size_t sampleCount = 0;
  for (int r = 0; r < READS_PER_PACKET; r++) {
    size_t bytesRead = 0;
    i2s_read(I2S_NUM_0, rawBuf, sizeof(rawBuf), &bytesRead, portMAX_DELAY);
    int n = bytesRead / sizeof(int32_t);
    for (int i = 0; i < n; i++) {
      int32_t raw24 = rawBuf[i] >> 8;            // extract the 24-bit sample from the 32-bit frame
      int32_t v = (raw24 * MIC_GAIN) >> 8;       // /256 -> 16-bit range, times gain
      if (v > 32767) v = 32767;                  // saturating clip to int16
      else if (v < -32768) v = -32768;
      packetBuf[sampleCount++] = (int16_t)v;
    }
  }
  size_t totalBytes = sampleCount * sizeof(int16_t);

  // Send ONLY while connected - otherwise every packet fails with EHOSTUNREACH (118).
  if (totalBytes > 0 && WiFi.status() == WL_CONNECTED) {
    udp.beginPacket(UDP_HOST, UDP_PORT);
    udp.write((uint8_t*)packetBuf, totalBytes);
    // endPacket() returns 0 on failure (e.g. ENOMEM/12 - pbuf pool exhausted).
    if (udp.endPacket() == 0) {
      // Give the network stack a moment to drain its buffers instead of flooding.
      delay(2);
    }
  }
}
