
#include <Arduino.h>
#include "driver/pcnt.h"

// EC10E 接続ピン
constexpr gpio_num_t ENC_A = GPIO_NUM_4;
constexpr gpio_num_t ENC_B = GPIO_NUM_5;

// PCNT設定
constexpr pcnt_unit_t PCNT_UNIT = PCNT_UNIT_0;

// 1回転あたりの想定カウント数
// 12 P/R × 4逓倍 = 48 count/rev
constexpr int COUNTS_PER_REV = 48;

// 10msごとに出力
constexpr uint32_t PRINT_INTERVAL_MS = 10;

uint32_t lastPrintTime = 0;

void setupEncoder() {
    pcnt_config_t configA = {};
    configA.pulse_gpio_num = ENC_A;
    configA.ctrl_gpio_num = ENC_B;
    configA.channel = PCNT_CHANNEL_0;
    configA.unit = PCNT_UNIT;
    configA.pos_mode = PCNT_COUNT_INC;
    configA.neg_mode = PCNT_COUNT_DEC;
    configA.lctrl_mode = PCNT_MODE_REVERSE;
    configA.hctrl_mode = PCNT_MODE_KEEP;
    configA.counter_h_lim = 32767;
    configA.counter_l_lim = -32768;

    pcnt_config_t configB = {};
    configB.pulse_gpio_num = ENC_B;
    configB.ctrl_gpio_num = ENC_A;
    configB.channel = PCNT_CHANNEL_1;
    configB.unit = PCNT_UNIT;
    configB.pos_mode = PCNT_COUNT_INC;
    configB.neg_mode = PCNT_COUNT_DEC;
    configB.lctrl_mode = PCNT_MODE_KEEP;
    configB.hctrl_mode = PCNT_MODE_REVERSE;
    configB.counter_h_lim = 32767;
    configB.counter_l_lim = -32768;

    pcnt_unit_config(&configA);
    pcnt_unit_config(&configB);

    // ノイズフィルタ
    pcnt_set_filter_value(PCNT_UNIT, 100);
    pcnt_filter_enable(PCNT_UNIT);

    // カウンタ初期化
    pcnt_counter_pause(PCNT_UNIT);
    pcnt_counter_clear(PCNT_UNIT);
    pcnt_counter_resume(PCNT_UNIT);
}

void setup() {
    Serial.begin(115200);
    delay(500);

    setupEncoder();

    Serial.println("EC10E pulse counter test");
    Serial.println("time_ms,count,revolutions");
}

void loop() {
    uint32_t now = millis();

    if (now - lastPrintTime >= PRINT_INTERVAL_MS) {
        lastPrintTime = now;

        int16_t count = 0;
        pcnt_get_counter_value(PCNT_UNIT, &count);

        float revolutions =
            static_cast<float>(count) / COUNTS_PER_REV;

        Serial.printf(
            "%lu,%d,%.4f\n",
            static_cast<unsigned long>(now),
            count,
            revolutions
        );
    }
}
