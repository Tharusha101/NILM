#include <Arduino.h>
#include <SPI.h>
#include "MCP3202.h"
#include "v3_self_test.h"
#include <math.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"

// =====================================================
// ESP32-C3 NILM LOGGER
// WHITED-aligned feature extraction
// v3: 32 current-only features (feature_v3.h) + 6-class forest
// Arduino-ESP32 Core 2.0.17
// Hardware timer -> high-priority 4 kHz sampling task
// =====================================================


// =====================================================
// MCP3202 CONNECTIONS
// =====================================================

#define PIN_SCK   4
#define PIN_MISO  5
#define PIN_MOSI  6
#define PIN_CS    7

MCP3202 adc(PIN_CS);


// =====================================================
// DATASET LABELS
//
// Change before collecting each appliance.
// Example:
//
// const char *APPLIANCE_LABEL = "kettle";
// const char *MODE_LABEL      = "normal";
// =====================================================

const char *APPLIANCE_LABEL = "unknown";
const char *MODE_LABEL      = "unknown";


// =====================================================
// ADC SETTINGS
// =====================================================

const float ADC_VREF = 3.3f;
const uint16_t ADC_MAX = 4095;

// Keep this based on YOUR clamp-meter calibration.
// Do not modify this just to match WHITED.
const float AMPS_PER_VOLT = 13.18f;

float adcMidpoint = 2062.0f;


// =====================================================
// SAMPLING
// =====================================================

const uint32_t SAMPLE_RATE_HZ = 4000;

// 4000 Hz = 250 us
const uint32_t SAMPLE_PERIOD_US = 250;

// 4000 / 50 = 80 nominal samples per cycle
const uint16_t CYCLE_SAMPLES = 80;


// =====================================================
// HARDWARE TIMER
// =====================================================

hw_timer_t *sampleTimer = NULL;

TaskHandle_t sampleTaskHandle = NULL;


// =====================================================
// EVENT BUFFER
// =====================================================

// 400 ms pre-event
const uint16_t PRE_EVENT_SAMPLES = 1600;

// 800 ms post-event
const uint16_t POST_EVENT_SAMPLES = 3200;

const uint16_t EVENT_BUFFER_SIZE =
    PRE_EVENT_SAMPLES +
    POST_EVENT_SAMPLES;

uint16_t preBuffer[PRE_EVENT_SAMPLES];

uint16_t eventBuffer[EVENT_BUFFER_SIZE];

uint16_t preBufferIndex = 0;

bool preBufferFilled = false;


// =====================================================
// EVENT ONSET
//
// Detection occurs after an 80-sample RMS block.
// Approximate event onset is the start of that block.
// =====================================================

const uint16_t APPROX_EVENT_ONSET =
    PRE_EVENT_SAMPLES -
    CYCLE_SAMPLES;


// =====================================================
// WHITED-ALIGNED FEATURE WINDOWS
// =====================================================

// 60 ms before event
const uint16_t BEFORE_SAMPLES = 240;

// 200 ms used to estimate event-specific DC midpoint
const uint16_t MIDPOINT_SAMPLES = 800;

// Startup peak over first 250 ms
const uint16_t STARTUP_PEAK_SAMPLES = 1000;

// Steady-state begins 300 ms after ON
const uint16_t STEADY_OFFSET_SAMPLES = 1200;

// 200 ms steady-state window
const uint16_t STEADY_SAMPLES = 800;

// 25 x 20 ms = 500 ms trend
const uint8_t TREND_CYCLES = 25;


// =====================================================
// EVENT DETECTION
// =====================================================

const float EVENT_THRESHOLD_A = 0.25f;
const float EVENT_RELEASE_A   = 0.10f;

const uint8_t EVENT_CONFIRM_CYCLES = 4;
const uint8_t MAX_WEAK_CYCLES = 2;

const uint32_t EVENT_COOLDOWN_MS = 700;
const uint32_t REJECT_COOLDOWN_MS = 250;

const float DETECTOR_NOISE_FLOOR_A = 0.03f;

// Slow baseline tracking
const float BASELINE_ALPHA = 0.01f;


// =====================================================
// EVENT STATE
// =====================================================

volatile bool candidateActive = false;
volatile bool candidateConfirmed = false;
volatile bool capturingEvent = false;

volatile bool analysisPending = false;
volatile bool transientMessagePending = false;

volatile bool eventIsOn = false;

uint8_t candidateStrongCycles = 0;
uint8_t candidateWeakCycles = 0;

float candidateBaseline = 0.0f;
float candidateInitialDelta = 0.0f;

uint16_t postCaptureIndex = 0;

uint32_t totalEventNumber = 0;

volatile uint32_t detectionBlockedUntil = 0;


// =====================================================
// EVENT TIMING
// =====================================================

volatile uint32_t eventPostStartUs = 0;
volatile uint32_t eventPostEndUs = 0;

volatile uint32_t eventLastSampleUs = 0;
volatile uint32_t eventMaxGapUs = 0;

volatile uint32_t eventLateSampleCount = 0;

volatile float eventMeasuredSampleRate =
    (float)SAMPLE_RATE_HZ;


// =====================================================
// GENERAL SAMPLE RATE
// =====================================================

volatile uint32_t samplesThisSecond = 0;

uint32_t measuredSampleRate = 0;

uint32_t lastRateCheck = 0;

uint32_t previousPhysicalSampleUs = 0;


// =====================================================
// RMS DETECTOR
// =====================================================

double cycleSum = 0.0;
double cycleSumSquares = 0.0;

uint16_t cycleSampleCounter = 0;

volatile float baselineIrms = 0.0f;

volatile bool baselineValid = false;


// =====================================================
// RAW ADC -> CURRENT
// =====================================================

float rawToCurrent(uint16_t raw)
{
    float centered =
        (float)raw -
        adcMidpoint;

    float voltage =
        centered *
        (ADC_VREF / ADC_MAX);

    return
        voltage *
        AMPS_PER_VOLT;
}


// =====================================================
// RAW ADC -> CURRENT WITH LOCAL MIDPOINT
// =====================================================

float rawToCurrentWithMidpoint(
    uint16_t raw,
    float midpointCounts)
{
    float centered =
        (float)raw -
        midpointCounts;

    float voltage =
        centered *
        (ADC_VREF / ADC_MAX);

    return
        voltage *
        AMPS_PER_VOLT;
}


// =====================================================
// ADC ZERO CALIBRATION
// =====================================================

void calibrateADCOffset()
{
    Serial.println();
    Serial.println("========================================");
    Serial.println("ADC ZERO CALIBRATION");
    Serial.println("Keep NO current flowing through the CT.");
    Serial.println("========================================");

    delay(1500);

    const uint16_t N = 1500;

    uint32_t total = 0;

    uint16_t minimum = 4095;
    uint16_t maximum = 0;

    for (uint16_t i = 0; i < N; i++)
    {
        uint16_t raw =
            adc.readChannel(0);

        total += raw;

        if (raw < minimum)
        {
            minimum = raw;
        }

        if (raw > maximum)
        {
            maximum = raw;
        }

        delayMicroseconds(300);
    }

    adcMidpoint =
        (float)total /
        N;

    Serial.print("ADC midpoint : ");
    Serial.println(adcMidpoint, 2);

    Serial.print("Zero range   : ");
    Serial.print(minimum);
    Serial.print(" - ");
    Serial.println(maximum);

    Serial.println();
}


// =====================================================
// PRE-EVENT BUFFER
// =====================================================

void addToPreBuffer(uint16_t raw)
{
    preBuffer[preBufferIndex] =
        raw;

    preBufferIndex++;

    if (
        preBufferIndex >=
        PRE_EVENT_SAMPLES
    )
    {
        preBufferIndex = 0;

        preBufferFilled = true;
    }
}


// =====================================================
// FAST PRE-EVENT COPY
// =====================================================

void copyPreEventBuffer()
{
    uint16_t firstPart =
        PRE_EVENT_SAMPLES -
        preBufferIndex;

    memcpy(
        &eventBuffer[0],
        &preBuffer[preBufferIndex],
        firstPart *
        sizeof(uint16_t)
    );

    if (preBufferIndex > 0)
    {
        memcpy(
            &eventBuffer[firstPart],
            &preBuffer[0],
            preBufferIndex *
            sizeof(uint16_t)
        );
    }
}


// =====================================================
// RAW MEAN
// =====================================================

float calculateRawMean(
    uint16_t start,
    uint16_t count)
{
    double total = 0.0;

    for (
        uint16_t i = 0;
        i < count;
        i++
    )
    {
        total +=
            eventBuffer[start + i];
    }

    return
        (float)(
            total /
            count
        );
}


// =====================================================
// RMS
// =====================================================

float calculateRMS(
    uint16_t start,
    uint16_t count,
    float midpointCounts)
{
    double sumSquares = 0.0;

    for (
        uint16_t i = 0;
        i < count;
        i++
    )
    {
        float current =
            rawToCurrentWithMidpoint(
                eventBuffer[start + i],
                midpointCounts
            );

        sumSquares +=
            (double)current *
            (double)current;
    }

    return
        sqrtf(
            (float)(
                sumSquares /
                count
            )
        );
}


// =====================================================
// PEAK
// =====================================================

float calculatePeak(
    uint16_t start,
    uint16_t count,
    float midpointCounts)
{
    float peak = 0.0f;

    for (
        uint16_t i = 0;
        i < count;
        i++
    )
    {
        float current =
            fabsf(
                rawToCurrentWithMidpoint(
                    eventBuffer[start + i],
                    midpointCounts
                )
            );

        if (current > peak)
        {
            peak = current;
        }
    }

    return peak;
}


// =====================================================
// GOERTZEL
// =====================================================

float goertzelMagnitude(
    uint16_t start,
    uint16_t count,
    float frequency,
    float midpointCounts,
    float sampleRate)
{
    float omega =
        2.0f *
        PI *
        frequency /
        sampleRate;

    float coefficient =
        2.0f *
        cosf(omega);

    float q0 = 0.0f;
    float q1 = 0.0f;
    float q2 = 0.0f;

    for (
        uint16_t i = 0;
        i < count;
        i++
    )
    {
        float sample =
            rawToCurrentWithMidpoint(
                eventBuffer[start + i],
                midpointCounts
            );

        q0 =
            coefficient *
            q1 -
            q2 +
            sample;

        q2 = q1;
        q1 = q0;
    }

    float magnitudeSquared =
        q1 * q1 +
        q2 * q2 -
        coefficient *
        q1 *
        q2;

    if (
        magnitudeSquared <
        0.0f
    )
    {
        magnitudeSquared =
            0.0f;
    }

    // Peak amplitude
    return
        sqrtf(
            magnitudeSquared
        )
        *
        (2.0f / count);
}


// =====================================================
// FUNDAMENTAL FREQUENCY ESTIMATION
//
// Search from 49.0 Hz to 51.0 Hz.
// =====================================================

float estimateFundamentalHz(
    uint16_t start,
    uint16_t count,
    float midpointCounts,
    float sampleRate)
{
    float bestFrequency =
        50.0f;

    float bestMagnitude =
        -1.0f;

    for (
        int k = 0;
        k <= 20;
        k++
    )
    {
        float frequency =
            49.0f +
            0.1f *
            k;

        float magnitude =
            goertzelMagnitude(
                start,
                count,
                frequency,
                midpointCounts,
                sampleRate
            );

        if (
            magnitude >
            bestMagnitude
        )
        {
            bestMagnitude =
                magnitude;

            bestFrequency =
                frequency;
        }
    }

    return bestFrequency;
}


// =====================================================
// RESET CANDIDATE
// =====================================================

void resetCandidate()
{
    candidateActive = false;

    candidateConfirmed = false;

    capturingEvent = false;

    candidateStrongCycles = 0;

    candidateWeakCycles = 0;

    postCaptureIndex = 0;
}


// =====================================================
// REJECT TRANSIENT
//
// Do not print from high-priority sampler.
// =====================================================

void rejectCandidateDeferred()
{
    resetCandidate();

    detectionBlockedUntil =
        millis() +
        REJECT_COOLDOWN_MS;

    transientMessagePending =
        true;
}


// =====================================================
// CONFIRM EVENT
// =====================================================

void confirmCandidate()
{
    candidateConfirmed =
        true;

    eventIsOn =
        candidateInitialDelta >
        0.0f;
}


// =====================================================
// START EVENT
// =====================================================

void startCandidate(
    float cycleIrms,
    float delta)
{
    if (!preBufferFilled)
    {
        return;
    }

    if (analysisPending)
    {
        return;
    }

    candidateActive =
        true;

    candidateConfirmed =
        false;

    candidateBaseline =
        baselineIrms;

    candidateInitialDelta =
        delta;

    eventIsOn =
        delta >
        0.0f;

    candidateStrongCycles =
        1;

    candidateWeakCycles =
        0;

    copyPreEventBuffer();

    postCaptureIndex =
        0;

    eventPostStartUs =
        0;

    eventPostEndUs =
        0;

    eventLastSampleUs =
        0;

    eventMaxGapUs =
        0;

    eventLateSampleCount =
        0;

    capturingEvent =
        true;

    (void)cycleIrms;
}


// =====================================================
// UPDATE CANDIDATE
// =====================================================

void updateCandidate(
    float cycleIrms)
{
    float delta =
        cycleIrms -
        candidateBaseline;

    bool sameDirection;

    if (
        candidateInitialDelta >
        0.0f
    )
    {
        sameDirection =
            delta >
            0.0f;
    }
    else
    {
        sameDirection =
            delta <
            0.0f;
    }

    if (
        fabsf(delta) <=
        EVENT_RELEASE_A
    )
    {
        rejectCandidateDeferred();

        return;
    }

    if (!sameDirection)
    {
        rejectCandidateDeferred();

        return;
    }

    if (
        fabsf(delta) >=
        EVENT_THRESHOLD_A
    )
    {
        candidateStrongCycles++;

        candidateWeakCycles =
            0;
    }
    else
    {
        candidateWeakCycles++;

        if (
            candidateWeakCycles >
            MAX_WEAK_CYCLES
        )
        {
            rejectCandidateDeferred();

            return;
        }
    }

    if (
        !candidateConfirmed &&
        candidateStrongCycles >=
        EVENT_CONFIRM_CYCLES
    )
    {
        confirmCandidate();
    }
}


// =====================================================
// FINISH DETECTOR WINDOW
// =====================================================

void finishCycle()
{
    if (
        cycleSampleCounter ==
        0
    )
    {
        return;
    }

    double mean =
        cycleSum /
        cycleSampleCounter;

    double meanSquare =
        cycleSumSquares /
        cycleSampleCounter;

    double variance =
        meanSquare -
        mean *
        mean;

    if (variance < 0.0)
    {
        variance =
            0.0;
    }

    float cycleIrms =
        sqrtf(
            (float)variance
        );

    if (
        cycleIrms <
        DETECTOR_NOISE_FLOOR_A
    )
    {
        cycleIrms =
            0.0f;
    }

    if (analysisPending)
    {
        cycleSum =
            0.0;

        cycleSumSquares =
            0.0;

        cycleSampleCounter =
            0;

        return;
    }

    if (!baselineValid)
    {
        baselineIrms =
            cycleIrms;

        baselineValid =
            true;
    }
    else if (candidateActive)
    {
        updateCandidate(
            cycleIrms
        );
    }
    else
    {
        bool detectionAllowed =
            millis() >=
            detectionBlockedUntil;

        float delta =
            cycleIrms -
            baselineIrms;

        if (
            detectionAllowed &&
            fabsf(delta) >=
            EVENT_THRESHOLD_A
        )
        {
            startCandidate(
                cycleIrms,
                delta
            );
        }
        else
        {
            baselineIrms =
                baselineIrms *
                (
                    1.0f -
                    BASELINE_ALPHA
                )
                +
                cycleIrms *
                BASELINE_ALPHA;
        }
    }

    cycleSum =
        0.0;

    cycleSumSquares =
        0.0;

    cycleSampleCounter =
        0;
}


// =====================================================
// PROCESS ONE PHYSICAL ADC SAMPLE
// =====================================================

void processSample(
    uint32_t missedTimerTicks)
{
    uint16_t raw =
        adc.readChannel(0);

    uint32_t sampleUs =
        micros();

    samplesThisSecond++;

    uint32_t physicalGapUs =
        0;

    if (
        previousPhysicalSampleUs !=
        0
    )
    {
        physicalGapUs =
            (uint32_t)(
                sampleUs -
                previousPhysicalSampleUs
            );
    }

    previousPhysicalSampleUs =
        sampleUs;


    // =================================================
    // EVENT CAPTURE
    // =================================================

    if (capturingEvent)
    {
        uint16_t destination =
            PRE_EVENT_SAMPLES +
            postCaptureIndex;

        if (
            postCaptureIndex ==
            0
        )
        {
            eventPostStartUs =
                sampleUs;

            eventLastSampleUs =
                sampleUs;
        }
        else
        {
            uint32_t gapUs =
                (uint32_t)(
                    sampleUs -
                    eventLastSampleUs
                );

            if (
                gapUs >
                eventMaxGapUs
            )
            {
                eventMaxGapUs =
                    gapUs;
            }

            eventLastSampleUs =
                sampleUs;
        }

        if (
            missedTimerTicks >
            0
        )
        {
            eventLateSampleCount +=
                missedTimerTicks;
        }

        if (
            physicalGapUs >
            eventMaxGapUs
        )
        {
            eventMaxGapUs =
                physicalGapUs;
        }

        if (
            destination <
            EVENT_BUFFER_SIZE
        )
        {
            eventBuffer[destination] =
                raw;
        }

        postCaptureIndex++;

        if (
            postCaptureIndex >=
            POST_EVENT_SAMPLES
        )
        {
            eventPostEndUs =
                sampleUs;

            capturingEvent =
                false;

            uint32_t elapsed =
                (uint32_t)(
                    eventPostEndUs -
                    eventPostStartUs
                );

            if (elapsed > 0)
            {
                eventMeasuredSampleRate =
                    (
                        (
                            POST_EVENT_SAMPLES -
                            1
                        )
                        *
                        1000000.0f
                    )
                    /
                    elapsed;
            }
            else
            {
                eventMeasuredSampleRate =
                    (float)
                    SAMPLE_RATE_HZ;
            }

            if (candidateConfirmed)
            {
                analysisPending =
                    true;
            }
            else
            {
                rejectCandidateDeferred();
            }
        }
    }


    // =================================================
    // PRE BUFFER
    // =================================================

    addToPreBuffer(raw);


    // =================================================
    // RMS DETECTOR
    // =================================================

    float current =
        rawToCurrent(raw);

    cycleSum +=
        current;

    cycleSumSquares +=
        (double)current *
        (double)current;

    cycleSampleCounter++;

    if (
        cycleSampleCounter >=
        CYCLE_SAMPLES
    )
    {
        finishCycle();
    }
}


// =====================================================
// TIMER ISR
//
// Arduino ESP32 Core 2.0.17
//
// Nothing heavy happens here.
// It only wakes the sampler task.
// =====================================================

void IRAM_ATTR onSampleTimer()
{
    BaseType_t higherPriorityTaskWoken =
        pdFALSE;

    if (
        sampleTaskHandle !=
        NULL
    )
    {
        vTaskNotifyGiveFromISR(
            sampleTaskHandle,
            &higherPriorityTaskWoken
        );
    }

    if (
        higherPriorityTaskWoken ==
        pdTRUE
    )
    {
        portYIELD_FROM_ISR();
    }
}


// =====================================================
// HIGH PRIORITY SAMPLING TASK
// =====================================================

void samplingTask(
    void *parameter)
{
    (void)parameter;

    while (true)
    {
        uint32_t timerTicks =
            ulTaskNotifyTake(
                pdTRUE,
                portMAX_DELAY
            );

        if (
            timerTicks ==
            0
        )
        {
            continue;
        }

        uint32_t missedTicks =
            0;

        if (
            timerTicks >
            1
        )
        {
            // Never create fake catch-up samples.
            missedTicks =
                timerTicks -
                1;
        }

        processSample(
            missedTicks
        );
    }
}


// =====================================================
// CSV HEADER
// =====================================================

void printCSVHeader()
{
    Serial.print(
        "appliance,mode,event,type,"
        "on_event,"
        "event_fs_hz,mains_hz,"
        "capture_valid,max_gap_us,late_samples,"
    );

    Serial.print(
        "before_rms_a,after_rms_a,delta_rms_a,"
        "steady_rms_a,startup_peak_250ms_a,"
        "startup_ratio_250ms,steady_peak_a,"
    );

    Serial.print(
        "crest_factor,h1_peak_a,h1_rms_a,"
        "h3_ratio,h5_ratio,h7_ratio,"
        "thd_h3_h5_h7"
    );

    for (
        uint8_t k = 0;
        k < TREND_CYCLES;
        k++
    )
    {
        Serial.print(
            ",cycle_rms_"
        );

        if (k < 10)
        {
            Serial.print("0");
        }

        Serial.print(k);
        Serial.print("_a");
    }

    Serial.println();
}


// =====================================================
// ANALYSE EVENT
// =====================================================


// v3 model: features come from feature_v3.h, the exact code used for training.
// The extractor re-centres on the 60 ms before its search window and finds the
// precise onset itself, so the logger's approximate onset only bounds the search.
static float v3Current[EVENT_BUFFER_SIZE];
const uint16_t V3_SEARCH_START = APPROX_EVENT_ONSET - 2 * CYCLE_SAMPLES;
const uint16_t V3_SEARCH_END   = APPROX_EVENT_ONSET + 2 * CYCLE_SAMPLES;

void reportV3Prediction(bool captureOk) {
    const uint32_t start = micros();
    const char *reason = "accepted_experimental";
    int best = -1;
    double scores[WhitedModelV3::CLASS_COUNT];
    float features[WhitedV3::FEATURE_COUNT];
    WhitedV3::Diag d{};
    int status = -1;
    if (!eventIsOn) reason = "off_event_not_trained";
    else if (!captureOk) reason = "invalid_measurement";
    else {
        for (unsigned i = 0; i < EVENT_BUFFER_SIZE; ++i) v3Current[i] = rawToCurrent(eventBuffer[i]);
        status = WhitedV3::extract(v3Current, EVENT_BUFFER_SIZE, V3_SEARCH_START, V3_SEARCH_END,
                                   eventMeasuredSampleRate, features, d);
        if (status == WhitedV3::BACKGROUND) reason = "background_load";
        else if (status != WhitedV3::OK) reason = "invalid_features";
        else if (d.stability > 0.3f) reason = "unstable_steady_window";
        else { best = WhitedModelV3::predict(features, scores); if (best < 0) reason = "invalid_features"; }
    }
    double score = NAN, margin = NAN;
    if (best >= 0) {
        score = scores[best]; double second = 0;
        for (unsigned c = 0; c < WhitedModelV3::CLASS_COUNT; ++c) if ((int)c != best && scores[c] > second) second = scores[c];
        margin = score - second;
        if (score < WhitedModelV3::ACCEPT_SCORE || margin < WhitedModelV3::ACCEPT_MARGIN) reason = "low_score";
    }
    const uint32_t elapsed = micros() - start;
    const bool accepted = strcmp(reason, "accepted_experimental") == 0;
    if (status >= 0) {
        Serial.print("# V3_FEATURES,event="); Serial.print(totalEventNumber);
        Serial.print(",status="); Serial.print(status);
        Serial.print(",onset="); Serial.print(d.onset);
        Serial.print(",pre_rms="); Serial.print(d.pre_rms, 5);
        Serial.print(",mains_hz="); Serial.print(d.mains_hz, 1);
        Serial.print(",stability="); Serial.print(d.stability, 4);
        if (status == WhitedV3::OK)
            for (unsigned i = 0; i < WhitedV3::FEATURE_COUNT; ++i) {
                Serial.print(","); Serial.print(WhitedV3::NAMES[i]); Serial.print("="); Serial.print(features[i], 6);
            }
        Serial.println();
    }
    Serial.print("# WHITED_PREDICTION,event="); Serial.print(totalEventNumber);
    Serial.print(",label="); Serial.print(accepted ? WhitedModelV3::LABELS[best] : "unknown");
    Serial.print(",candidate="); Serial.print(best >= 0 ? WhitedModelV3::LABELS[best] : "none");
    Serial.print(",score="); Serial.print(score, 6);
    Serial.print(",margin="); Serial.print(margin, 6);
    if (best >= 0)
        for (unsigned c = 0; c < WhitedModelV3::CLASS_COUNT; ++c) {
            Serial.print(",p_"); Serial.print(WhitedModelV3::LABELS[c]); Serial.print("="); Serial.print(scores[c], 4);
        }
    Serial.print(",reason="); Serial.print(reason);
    Serial.print(",inference_us="); Serial.print(elapsed);
    Serial.print(",model="); Serial.println(WhitedModelV3::MODEL_ID);
}


void analyseEvent()
{
    totalEventNumber++;

    const uint16_t onset =
        APPROX_EVENT_ONSET;

    const uint16_t beforeStart =
        onset -
        BEFORE_SAMPLES;

    const uint16_t midpointStart =
        onset -
        MIDPOINT_SAMPLES;

    const uint16_t steadyStart =
        onset +
        STEADY_OFFSET_SAMPLES;


    // =================================================
    // LOCAL DC MIDPOINT
    // =================================================

    float localMidpoint =
        calculateRawMean(
            midpointStart,
            MIDPOINT_SAMPLES
        );


    // =================================================
    // BEFORE RMS
    // =================================================

    float beforeRms =
        calculateRMS(
            beforeStart,
            BEFORE_SAMPLES,
            localMidpoint
        );


    // =================================================
    // AFTER RMS
    // =================================================

    float afterRms =
        calculateRMS(
            steadyStart,
            STEADY_SAMPLES,
            localMidpoint
        );

    float deltaRms =
        afterRms -
        beforeRms;


    // =================================================
    // SIGNATURE WINDOW
    //
    // ON:  300-500 ms after startup
    // OFF: final 200 ms before shutdown
    // =================================================

    uint16_t signatureStart;

    if (eventIsOn)
    {
        signatureStart =
            steadyStart;
    }
    else
    {
        signatureStart =
            onset -
            STEADY_SAMPLES;
    }


    // =================================================
    // STEADY RMS
    // =================================================

    float steadyRms =
        calculateRMS(
            signatureStart,
            STEADY_SAMPLES,
            localMidpoint
        );


    // =================================================
    // STARTUP FEATURES
    // =================================================

    float startupPeak =
        0.0f;

    float startupRatio =
        0.0f;

    if (eventIsOn)
    {
        startupPeak =
            calculatePeak(
                onset,
                STARTUP_PEAK_SAMPLES,
                localMidpoint
            );

        if (
            steadyRms >
            0.001f
        )
        {
            startupRatio =
                startupPeak /
                steadyRms;
        }
    }


    // =================================================
    // STEADY PEAK + CREST
    // =================================================

    float steadyPeak =
        calculatePeak(
            signatureStart,
            STEADY_SAMPLES,
            localMidpoint
        );

    float crestFactor =
        0.0f;

    if (
        steadyRms >
        0.001f
    )
    {
        crestFactor =
            steadyPeak /
            steadyRms;
    }


    // =================================================
    // SAMPLE RATE
    // =================================================

    float sampleRate =
        eventMeasuredSampleRate;

    if (
        sampleRate <
        3800.0f ||
        sampleRate >
        4200.0f
    )
    {
        sampleRate =
            (float)
            SAMPLE_RATE_HZ;
    }


    // =================================================
    // MAINS FREQUENCY
    // =================================================

    float fundamentalHz =
        estimateFundamentalHz(
            signatureStart,
            STEADY_SAMPLES,
            localMidpoint,
            sampleRate
        );


    // =================================================
    // HARMONICS
    // =================================================

    float H1 =
        goertzelMagnitude(
            signatureStart,
            STEADY_SAMPLES,
            fundamentalHz,
            localMidpoint,
            sampleRate
        );

    float H3 =
        goertzelMagnitude(
            signatureStart,
            STEADY_SAMPLES,
            fundamentalHz *
            3.0f,
            localMidpoint,
            sampleRate
        );

    float H5 =
        goertzelMagnitude(
            signatureStart,
            STEADY_SAMPLES,
            fundamentalHz *
            5.0f,
            localMidpoint,
            sampleRate
        );

    float H7 =
        goertzelMagnitude(
            signatureStart,
            STEADY_SAMPLES,
            fundamentalHz *
            7.0f,
            localMidpoint,
            sampleRate
        );


    float H3ratio =
        0.0f;

    float H5ratio =
        0.0f;

    float H7ratio =
        0.0f;

    float THD =
        0.0f;

    if (
        H1 >
        0.001f
    )
    {
        H3ratio =
            H3 /
            H1;

        H5ratio =
            H5 /
            H1;

        H7ratio =
            H7 /
            H1;

        THD =
            sqrtf(
                H3 * H3 +
                H5 * H5 +
                H7 * H7
            )
            /
            H1;
    }


    // Goertzel H1 is peak amplitude.
    // Convert to RMS.

    float H1rms =
        H1 /
        sqrtf(2.0f);


    // =================================================
    // CAPTURE VALIDITY
    // =================================================

    const uint32_t MAX_ACCEPTABLE_GAP_US =
        375;

    int captureValid =
        (
            eventLateSampleCount ==
            0 &&
            eventMaxGapUs <=
            MAX_ACCEPTABLE_GAP_US
        )
        ?
        1
        :
        0;


    // =================================================
    // 25-CYCLE WHITED TREND
    // =================================================

    float trend[TREND_CYCLES];

    for (
        uint8_t k = 0;
        k < TREND_CYCLES;
        k++
    )
    {
        uint16_t cycleStart =
            onset +
            (
                (uint16_t)k *
                CYCLE_SAMPLES
            );

        trend[k] =
            calculateRMS(
                cycleStart,
                CYCLE_SAMPLES,
                localMidpoint
            );
    }


    // WHITED is mainly ON/startup data.

    int whitedCompatible =
        eventIsOn
        ?
        1
        :
        0;


    // =================================================
    // CSV OUTPUT
    // =================================================

    Serial.print(APPLIANCE_LABEL);
    Serial.print(",");

    Serial.print(MODE_LABEL);
    Serial.print(",");

    Serial.print(totalEventNumber);
    Serial.print(",");

    if (eventIsOn)
    {
        Serial.print("ON");
    }
    else
    {
        Serial.print("OFF");
    }

    Serial.print(",");

    Serial.print(whitedCompatible);
    Serial.print(",");

    Serial.print(sampleRate, 3);
    Serial.print(",");

    Serial.print(fundamentalHz, 2);
    Serial.print(",");

    Serial.print(captureValid);
    Serial.print(",");

    Serial.print(eventMaxGapUs);
    Serial.print(",");

    Serial.print(eventLateSampleCount);
    Serial.print(",");

    Serial.print(beforeRms, 6);
    Serial.print(",");

    Serial.print(afterRms, 6);
    Serial.print(",");

    Serial.print(deltaRms, 6);
    Serial.print(",");

    Serial.print(steadyRms, 6);
    Serial.print(",");

    Serial.print(startupPeak, 6);
    Serial.print(",");

    Serial.print(startupRatio, 6);
    Serial.print(",");

    Serial.print(steadyPeak, 6);
    Serial.print(",");

    Serial.print(crestFactor, 6);
    Serial.print(",");

    Serial.print(H1, 6);
    Serial.print(",");

    Serial.print(H1rms, 6);
    Serial.print(",");

    Serial.print(H3ratio, 6);
    Serial.print(",");

    Serial.print(H5ratio, 6);
    Serial.print(",");

    Serial.print(H7ratio, 6);
    Serial.print(",");

    Serial.print(THD, 6);


    for (
        uint8_t k = 0;
        k < TREND_CYCLES;
        k++
    )
    {
        Serial.print(",");

        Serial.print(
            trend[k],
            6
        );
    }

    Serial.println();


    // =================================================
    // DIAGNOSTIC
    // =================================================

    Serial.print(
        "# check h1_rms/steady_rms="
    );

    if (
        steadyRms >
        0.001f
    )
    {
        Serial.println(
            H1rms /
            steadyRms,
            4
        );
    }
    else
    {
        Serial.println(
            0.0f,
            4
        );
    }


    Serial.print(
        "# timing capture_valid="
    );

    Serial.print(
        captureValid
    );

    Serial.print(
        " max_gap_us="
    );

    Serial.print(
        eventMaxGapUs
    );

    Serial.print(
        " late_samples="
    );

    Serial.println(
        eventLateSampleCount
    );



    bool modelValid=captureValid && isfinite(eventMeasuredSampleRate) &&
        eventMeasuredSampleRate>=3800 && eventMeasuredSampleRate<=4200;
    for(unsigned i=0;i<EVENT_BUFFER_SIZE;++i)
        if(eventBuffer[i]<=2 || eventBuffer[i]>=4093)modelValid=false;
    reportV3Prediction(modelValid);

    // =================================================
    // UPDATE BASELINE
    // =================================================

    baselineIrms =
        afterRms;

    baselineValid =
        true;

    detectionBlockedUntil =
        millis() +
        EVENT_COOLDOWN_MS;

    resetCandidate();

    analysisPending =
        false;
}


// =====================================================
// SETUP
// =====================================================

void setup()
{
    Serial.begin(115200);

    delay(2000);
    Serial.println("WHITED v3 model: 6 classes (Heater = kettle/iron/toaster/water heater)");
    Serial.println("WHITED leave-one-model-out accuracy 92.0%; local sensor accuracy unverified");
    Serial.println(WhitedModelV3::MODEL_ID);
    {
        unsigned failures = 0;
        const uint32_t t0 = micros();
        const bool ok = WhitedV3SelfTest::run(failures);
        Serial.print("# self_test_us="); Serial.println(micros() - t0);
        if (!ok) {
            Serial.print("MODEL_SELF_TEST=FAIL failures="); Serial.println(failures);
            for(;;)delay(1000);
        }
    }
    Serial.println("MODEL_SELF_TEST=PASS");


    // =================================================
    // MCP3202 SPI
    // =================================================

    adc.begin();

    SPI.end();

    SPI.begin(
        PIN_SCK,
        PIN_MISO,
        PIN_MOSI,
        PIN_CS
    );

    SPI.setBitOrder(
        MSBFIRST
    );

    SPI.setDataMode(
        SPI_MODE3
    );

    pinMode(
        PIN_CS,
        OUTPUT
    );

    digitalWrite(
        PIN_CS,
        HIGH
    );


    Serial.println();
    Serial.println(
        "========================================"
    );

    Serial.println(
        "ESP32-C3 NILM WHITED LOGGER"
    );

    Serial.println(
        "Hardware Timer Version"
    );

    Serial.println(
        "Arduino ESP32 Core 2.0.17"
    );

    Serial.println(
        "========================================"
    );


    Serial.print(
        "Sample rate        : "
    );

    Serial.print(
        SAMPLE_RATE_HZ
    );

    Serial.println(
        " Hz"
    );


    Serial.print(
        "Sample period      : "
    );

    Serial.print(
        SAMPLE_PERIOD_US
    );

    Serial.println(
        " us"
    );


    Serial.print(
        "Current calibration: "
    );

    Serial.print(
        AMPS_PER_VOLT,
        5
    );

    Serial.println(
        " A/V"
    );


    // =================================================
    // ADC ZERO
    // =================================================

    calibrateADCOffset();


    // =================================================
    // CSV HEADER
    // =================================================

    printCSVHeader();


    // =================================================
    // CREATE SAMPLING TASK
    //
    // ESP32-C3 is single-core.
    // Core 0 is used.
    // =================================================

    BaseType_t taskResult =
        xTaskCreatePinnedToCore(
            samplingTask,
            "NILM_Sampler",
            6144,
            NULL,
            20,
            &sampleTaskHandle,
            0
        );


    if (
        taskResult !=
        pdPASS
    )
    {
        Serial.println(
            "ERROR: Sampling task creation failed."
        );

        while (true)
        {
            delay(1000);
        }
    }


    // =================================================
    // ESP32 CORE 2.0.17 HARDWARE TIMER
    //
    // 80 MHz APB clock
    //
    // divider 80:
    //
    // 80 MHz / 80 = 1 MHz
    //
    // 1 timer count = 1 us
    //
    // 250 counts = 250 us
    //            = 4000 Hz
    // =================================================

    sampleTimer =
        timerBegin(
            0,
            80,
            true
        );


    if (
        sampleTimer ==
        NULL
    )
    {
        Serial.println(
            "ERROR: Hardware timer creation failed."
        );

        while (true)
        {
            delay(1000);
        }
    }


    timerAttachInterrupt(
        sampleTimer,
        &onSampleTimer,
        true
    );


    timerAlarmWrite(
        sampleTimer,
        SAMPLE_PERIOD_US,
        true
    );


    timerAlarmEnable(
        sampleTimer
    );


    lastRateCheck =
        millis();


    detectionBlockedUntil =
        millis() +
        500;


    Serial.println();

    Serial.println(
        "Monitoring started."
    );

    Serial.println();
}


// =====================================================
// LOOP
//
// Sampling does NOT happen here.
// =====================================================

void loop()
{
    // Process a completed waveform.
    if (analysisPending)
    {
        analyseEvent();
    }


    // Print transient message outside sampling task.
    if (
        transientMessagePending
    )
    {
        transientMessagePending =
            false;

        Serial.println(
            "TRANSIENT_REJECTED"
        );
    }


    // Sample-rate counter.
    if (
        millis() -
        lastRateCheck >=
        1000
    )
    {
        measuredSampleRate =
            samplesThisSecond;

        samplesThisSecond =
            0;

        lastRateCheck =
            millis();
    }


    delay(1);
}