#include <Arduino.h>
#include "soc/gpio_struct.h"

// パルスカウンタによるEC10Eの計測成功
// s3ならパルスカウンタでロータリエンコーダの情報を取得できる

constexpr int ENC_A = 4;
constexpr int ENC_B = 5;

constexpr uint32_t REPORT_INTERVAL_MS = 100;

// 状態番号を位相順序に変換する
// GPIO状態: 00, 01, 10, 11
// 位相順序: 00 -> 10 -> 11 -> 01 -> 00
const int8_t phaseRank[4] = {
    0,  // 00
    3,  // 01
    1,  // 10
    2   // 11
};

uint8_t previousState = 0;

int64_t totalCount = 0;
uint32_t forwardCount = 0;
uint32_t reverseCount = 0;
uint32_t invalidCount = 0;

uint32_t lastReportTime = 0;

uint8_t readEncoderState() {
    // GPIO4とGPIO5を同時に読み取る
    uint32_t gpioValue = GPIO.in;

    uint8_t a = (gpioValue >> ENC_A) & 1;
    uint8_t b = (gpioValue >> ENC_B) & 1;

    return (a << 1) | b;
}

void setup() {
    Serial.begin(115200);

    // 外部プルアップ抵抗を使用
    pinMode(ENC_A, INPUT);
    pinMode(ENC_B, INPUT);

    delay(100);

    previousState = readEncoderState();
    lastReportTime = millis();

    Serial.println("time_ms,total,delta,forward,reverse,invalid,state");
}

void loop() {
    uint8_t currentState = readEncoderState();

    if (currentState != previousState) {
        int oldRank = phaseRank[previousState];
        int newRank = phaseRank[currentState];

        int difference = (newRank - oldRank + 4) % 4;

        if (difference == 1) {
            // 正方向の遷移
            totalCount++;
            forwardCount++;
        }
        else if (difference == 3) {
            // 逆方向の遷移
            totalCount--;
            reverseCount++;
        }
        else {
            // 2ビット同時変化に相当する遷移
            invalidCount++;
        }

        previousState = currentState;
    }

    uint32_t now = millis();

    if (now - lastReportTime >= REPORT_INTERVAL_MS) {
        static int64_t previousTotal = 0;

        int64_t delta = totalCount - previousTotal;

        Serial.printf(
            "%lu,%lld,%lld,%lu,%lu,%lu,%d%d\n",
            (unsigned long)now,
            (long long)totalCount,
            (long long)delta,
            (unsigned long)forwardCount,
            (unsigned long)reverseCount,
            (unsigned long)invalidCount,
            (previousState >> 1) & 1,
            previousState & 1
        );

        previousTotal = totalCount;
        lastReportTime = now;
    }
}
