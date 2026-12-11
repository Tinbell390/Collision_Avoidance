
#include <Arduino.h>
#include "driver/mcpwm.h"
#include "freertos/FreeRTOS.h"

// 動作確認成功
// s3ならMCPWMを使った方が処理が楽

// ========================================
// User settings
// ========================================

#define CAPTURE_GPIO GPIO_NUM_3

#define CAPTURE_UNIT    MCPWM_UNIT_0
#define CAPTURE_CHANNEL MCPWM_SELECT_CAP0

#define CAPTURE_CLOCK_HZ 80000000UL

#define DISTANCE_PER_PULSE_MM 10.0f

// Ring buffer
#define RING_BUFFER_SIZE 256
#define RING_BUFFER_MASK (RING_BUFFER_SIZE - 1)

// Filter
#define FILTER_SIZE 5

// Loop interval
#define LOOP_INTERVAL_MS 10

// ========================================
// Ring buffer
// ========================================

static uint32_t ringBuffer[RING_BUFFER_SIZE];

static volatile uint32_t ringHead = 0;
static volatile uint32_t ringTail = 0;

static volatile uint32_t ringOverflow = 0;

static portMUX_TYPE ringMux =
    portMUX_INITIALIZER_UNLOCKED;

// ========================================
// Moving average filter
// ========================================

class MovingAverageFilter {

private:
    float buffer[FILTER_SIZE] = {};
    uint32_t index = 0;
    uint32_t count = 0;
    float sum = 0;

public:

    float add(float value)
    {
        sum -= buffer[index];

        buffer[index] = value;

        sum += value;

        index = (index + 1) % FILTER_SIZE;

        if (count < FILTER_SIZE) {
            count++;
        }

        return sum / count;
    }

    void reset()
    {
        memset(buffer, 0, sizeof(buffer));
        index = 0;
        count = 0;
        sum = 0;
    }
};

static MovingAverageFilter periodFilter;

// ========================================
// Ring buffer write (ISR)
// ========================================

static bool IRAM_ATTR ringBufferWrite(uint32_t value)
{
    bool success = false;

    portENTER_CRITICAL_ISR(&ringMux);

    uint32_t head = ringHead;
    uint32_t tail = ringTail;

    if ((head - tail) < RING_BUFFER_SIZE) {

        ringBuffer[head & RING_BUFFER_MASK] = value;

        ringHead = head + 1;

        success = true;

    } else {

        ringOverflow++;
    }

    portEXIT_CRITICAL_ISR(&ringMux);

    return success;
}

// ========================================
// Ring buffer read
// ========================================

static bool ringBufferRead(uint32_t *value)
{
    bool success = false;

    portENTER_CRITICAL(&ringMux);

    uint32_t head = ringHead;
    uint32_t tail = ringTail;

    if (head != tail) {

        *value = ringBuffer[tail & RING_BUFFER_MASK];

        ringTail = tail + 1;

        success = true;
    }

    portEXIT_CRITICAL(&ringMux);

    return success;
}

// ========================================
// MCPWM Capture callback
// ========================================

static bool IRAM_ATTR captureCallback(
    mcpwm_unit_t unit,
    mcpwm_capture_channel_id_t channel,
    const cap_event_data_t *edata,
    void *user_data
)
{
    ringBufferWrite(edata->cap_value);

    return false;
}

// ========================================
// MCPWM initialization
// ========================================

void setupCapture()
{
    pinMode(CAPTURE_GPIO, INPUT_PULLUP);

    ESP_ERROR_CHECK(
        mcpwm_gpio_init(
            CAPTURE_UNIT,
            MCPWM_CAP_0,
            CAPTURE_GPIO
        )
    );

    mcpwm_capture_config_t captureConfig = {};

    // Tact switch: HIGH -> LOW
    captureConfig.cap_edge = MCPWM_NEG_EDGE;

    captureConfig.cap_prescale = 1;

    captureConfig.capture_cb = captureCallback;

    captureConfig.user_data = nullptr;

    ESP_ERROR_CHECK(
        mcpwm_capture_enable_channel(
            CAPTURE_UNIT,
            CAPTURE_CHANNEL,
            &captureConfig
        )
    );
}

// ========================================
// Arduino setup
// ========================================

void setup()
{
    Serial.begin(115200);

    delay(1000);

    Serial.println();
    Serial.println("==============================");
    Serial.println("MCPWM Capture + Ring Buffer");
    Serial.println("==============================");

    setupCapture();

    Serial.println("Capture initialized");

    Serial.println("Loop interval: 10 ms");
    Serial.println("Ring buffer: 256");
    Serial.println("Filter: Moving Average (5)");

    Serial.println();
    Serial.println(
        "Events, RawPeriod_us, Filtered_us, Speed_cm_s, Overflow"
    );
}

// ========================================
// Arduino loop
// ========================================

void loop()
{
    static uint32_t previousTimestamp = 0;
    static bool firstCapture = true;

    static uint32_t totalEvents = 0;

    uint32_t eventCount = 0;

    float rawPeriodUs = 0;
    float filteredPeriodUs = 0;

    uint32_t timestamp;

    // ------------------------------------
    // Read all buffered events
    // ------------------------------------

    while (ringBufferRead(&timestamp)) {

        eventCount++;
        totalEvents++;

        if (firstCapture) {

            previousTimestamp = timestamp;

            firstCapture = false;

            continue;
        }

        // Unsigned subtraction handles timer overflow
        uint32_t deltaTicks =
            timestamp - previousTimestamp;

        previousTimestamp = timestamp;

        rawPeriodUs =
            (float)deltaTicks *
            1000000.0f /
            CAPTURE_CLOCK_HZ;

        // Moving average
        filteredPeriodUs =
            periodFilter.add(rawPeriodUs);
    }

    // ------------------------------------
    // Read overflow counter
    // ------------------------------------

    uint32_t overflowCount;

    portENTER_CRITICAL(&ringMux);

    overflowCount = ringOverflow;

    portEXIT_CRITICAL(&ringMux);

    // ------------------------------------
    // Output
    // ------------------------------------

    if (eventCount > 0) {

        float speedCmS = 0;

        if (filteredPeriodUs > 0) {

            // 10 mm = 1 cm
            speedCmS =
                1000000.0f / filteredPeriodUs;
        }

        Serial.printf(
            "%lu, %.2f, %.2f, %.2f, %lu\n",
            (unsigned long)eventCount,
            rawPeriodUs,
            filteredPeriodUs,
            speedCmS,
            (unsigned long)overflowCount
        );
    }

    // ------------------------------------
    // 10 ms periodic execution
    // ------------------------------------

    vTaskDelay(pdMS_TO_TICKS(LOOP_INTERVAL_MS));
}
