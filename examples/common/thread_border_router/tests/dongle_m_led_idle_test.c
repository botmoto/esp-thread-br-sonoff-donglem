/* SPDX-License-Identifier: CC0-1.0 */
/* Single-task virtual clock. No UART, radio, LEDC or FreeRTOS driver is linked. */
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include "esp_err.h"

#define CONFIG_ESP_BR_BOARD_LED_RED_GPIO 4
#define CONFIG_ESP_BR_BOARD_LED_GREEN_GPIO 14
#define CONFIG_ESP_BR_BOARD_LED_BLUE_GPIO 27
#define CONFIG_ESP_BR_DONGLE_M_LED_ETHERNET_FAULT_FLASH_MS 100
#define CONFIG_ESP_BR_DONGLE_M_LED_DETACHED_SUPPRESS_MS 15000
#ifdef OVERLAP
#define CONFIG_ESP_BR_DONGLE_M_LED_PULSE_INTERVAL_MS 250
#define CONFIG_ESP_BR_DONGLE_M_LED_PULSE_DURATION_MS 500
#else
#define CONFIG_ESP_BR_DONGLE_M_LED_PULSE_INTERVAL_MS 2000
#define CONFIG_ESP_BR_DONGLE_M_LED_PULSE_DURATION_MS 200
#endif

typedef uint32_t TickType_t;
typedef void (*TaskHandle_t)(void *);
static TaskHandle_t task;
static unsigned ms, waits, writes, queries, notifications;
static int rgb[3];
#define pdTRUE 1
#define pdPASS 1
#define pdMS_TO_TICKS(ms) ((ms) / 10u)
#define portMAX_DELAY UINT32_MAX
#define xTaskGetTickCount() (UINT32_MAX - 97u + pdMS_TO_TICKS(ms))
#define ESP_ERROR_CHECK(call) assert((call) == ESP_OK)
#define ESP_LOGI(...) ((void)0)
#define ESP_LOGE(...) ((void)0)
#define ESP_LOGW(...) ((void)0)
#define ESP_ERR_NO_MEM 0x101
#define xTaskCreate(fn, name, stack, arg, priority, output) create(fn, output)

static int create(TaskHandle_t fn, TaskHandle_t *handle)
{
    assert(task == NULL);
    task = fn;
    if (handle) *handle = fn;
    return pdPASS;
}

static void xTaskNotifyGive(TaskHandle_t handle)
{
    assert(handle && handle == task);
    ++notifications;
}

static void ulTaskNotifyTake(int clear, TickType_t ticks);
static void vTaskDelay(TickType_t ticks);

enum { LEDC_LOW_SPEED_MODE, LEDC_TIMER_0, LEDC_TIMER_8_BIT, LEDC_AUTO_CLK, LEDC_INTR_DISABLE };
enum { LEDC_CHANNEL_0, LEDC_CHANNEL_1, LEDC_CHANNEL_2 };
typedef struct { int speed_mode, duty_resolution, timer_num, freq_hz, clk_cfg; } ledc_timer_config_t;
typedef struct { int gpio_num, speed_mode, channel, intr_type, timer_sel, duty, hpoint; } ledc_channel_config_t;
#define ledc_timer_config(p) ((void)(p), ESP_OK)
#define ledc_channel_config(p) ((void)(p), ESP_OK)
#define ledc_set_duty(mode, channel, value) (rgb[channel] = (value), ++writes, ESP_OK)
#define ledc_update_duty(mode, channel) (++writes, ESP_OK)
typedef int otInstance;
typedef enum { DETACHED, OT_DEVICE_ROLE_CHILD, OT_DEVICE_ROLE_ROUTER, OT_DEVICE_ROLE_LEADER } otDeviceRole;
static otInstance fake_instance;
#define esp_openthread_get_instance() (&fake_instance)
#define esp_openthread_lock_acquire(timeout) assert((timeout) == portMAX_DELAY)
#define esp_openthread_lock_release() ((void)0)

static otDeviceRole otThreadGetDeviceRole(otInstance *ot)
{
    assert(ot == &fake_instance);
    ++queries;
    return ms < 10000 || ms >= 16020 ? OT_DEVICE_ROLE_ROUTER : DETACHED;
}

#include "../src/dongle_m_led.c"

static void check(int red, int green, int blue)
{
    assert(rgb[0] == red && rgb[1] == green && rgb[2] == blue);
}

static void vTaskDelay(TickType_t ticks)
{
    /* The three full-intensity boot flashes precede task creation. */
    assert(!task && ticks == pdMS_TO_TICKS(250));
    check(ms == 0 ? 255 : 0, ms == 250 ? 255 : 0, ms == 500 ? 255 : 0);
    ms += ticks * 10;
}

static void ulTaskNotifyTake(int clear, TickType_t ticks)
{
    unsigned delay = ticks * 10;
    assert(clear && delay > 0 && !notifications);
    ++waits;
#ifdef OVERLAP
    check(0, 255, 0);
    assert(delay <= 20 && (ms % 250) + delay <= 250);
    ms += delay;
    if (ms == 1000) {
        assert(writes == 6 && queries == 52 && waits == 52);
        exit(0);
    }
#else
    const unsigned pct = CONFIG_ESP_BR_DONGLE_M_LED_BRIGHTNESS;
    const int high = pct == 100 ? 255 : pct == 25 ? 64 : 3;
    const int medium = pct == 100 ? 128 : pct == 25 ? 32 : 2;
    const int low = pct == 100 ? 40 : pct == 25 ? 10 : 1;
    if (ms < 16200) {
        bool pulse = ms % 2000 < 200;
        if (pulse && (ms < 10000 || ms >= 16020)) check(0, 255, 0);
        else if (ms == 16000) check(255, 0, 0);
        else check(0, 0, high);
        assert(delay == (pulse ? 20 : 1800));
        ms += delay;
        if (ms == 10000) {
            printf("10s attached, %u%% brightness: %u LED waits, %u role reads, %u LEDC calls\n",
                   pct, waits, queries, writes);
            assert(waits == 55 && queries == 50 && writes == 60);
        }
        return;
    }

    /* Inject changes in the middle of a wait. Check both priority and phase. */
    static int step;
    switch (step++) {
    case 0: check(0, 0, high); assert(delay == 1800); dongle_m_led_set_interface(DONGLE_M_LED_INTERFACE_WIFI); break;
    case 1: check(high, low, 0); assert(delay == 1760); dongle_m_led_set_interface(DONGLE_M_LED_INTERFACE_SOFTAP); break;
    case 2: check(medium, 0, medium); dongle_m_led_set_ethernet_fault(true); break;
    case 3: check(0, 0, 255); assert(delay == 100); dongle_m_led_set_thread_ready(false); break;
    case 4: check(0, 0, 255); assert(delay == 60); ms += delay; return;
    case 5: check(0, 0, 0); assert(delay == 100); dongle_m_led_start_rcp_update(); break;
    case 6: check(255, 0, 0); assert(delay == 250); ms += delay; return;
    case 7: check(0, 0, 255); assert(delay == 250); dongle_m_led_stop_rcp_update(); break;
    case 8: check(0, 0, 255); assert(delay == 100); dongle_m_led_set_ethernet_fault(false); break;
    case 9: check(medium, 0, medium); dongle_m_led_start_rcp_update(); break;
    case 10: check(255, 0, 0); assert(delay == 250); dongle_m_led_start_rcp_fault(); break;
    case 11: check(255, 0, 0); assert(delay == 500); ms += delay; return;
    case 12: check(0, 0, 0); assert(delay == 500); exit(0);
    default: abort();
    }
    assert(delay > 40 && notifications == 1);
    notifications = 0;
    ms += 40;
#endif
}

int main(void)
{
    dongle_m_led_set_thread_ready(true);
    dongle_m_led_init();
    check(0, 0, 0);
    assert(ms == 750 && writes == 24 && task != NULL);
    ms = writes = 0;
    task(NULL);
    return 1;
}
