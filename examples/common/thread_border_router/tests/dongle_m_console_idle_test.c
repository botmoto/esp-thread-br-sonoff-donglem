/* SPDX-License-Identifier: CC0-1.0 */
/* Drive the real UART reader and admission protocol with scripted input. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "esp_err.h"

typedef uint32_t TickType_t;
typedef void *QueueHandle_t; typedef int portMUX_TYPE, uart_sclk_t;
typedef struct { int baud_rate, data_bits, parity, stop_bits, source_clk; } uart_config_t;
typedef struct { int baud_rate, channel, tx_gpio_num, rx_gpio_num; } esp_console_dev_uart_config_t;
typedef struct { int max_cmdline_length; } esp_console_config_t;
enum { UART_NUM_0, UART_SCLK_DEFAULT, UART_DATA_8_BITS, UART_PARITY_DISABLE, UART_STOP_BITS_1 };
#define ESP_CONSOLE_DEV_UART_CONFIG_DEFAULT() {0}
#define ESP_CONSOLE_CONFIG_DEFAULT() {0}
#define ESP_ERR_NO_MEM 0x101
#define ESP_RETURN_ON_ERROR(call, ...) do { assert((call) == ESP_OK); } while (0)
#define portMUX_INITIALIZER_UNLOCKED 0
#define taskENTER_CRITICAL(mux) ((void)(mux))
#define taskEXIT_CRITICAL(mux) ((void)(mux))
#define pdTRUE 1
#define pdPASS 1
#define pdMS_TO_TICKS(ms) ((ms) / 10u)
#define portMAX_DELAY UINT32_MAX
static TickType_t ticks;
#define xTaskGetTickCount() ticks
#define vTaskDelay(duration) (ticks += (duration))
#define uart_param_config(channel, config) ((void)(config), ESP_OK)
#define uart_set_pin(...) ESP_OK
#define uart_driver_install(...) ESP_OK
#define uart_vfs_dev_port_set_rx_line_endings(...) ((void)0)
#define uart_vfs_dev_port_set_tx_line_endings(...) ((void)0)
#define uart_vfs_dev_use_driver(...) ((void)0)
#define esp_console_init(config) ((void)(config), ESP_OK)
#define esp_console_register_help_command() ESP_OK
#define xQueueCreate(...) ((void *)1)
#define xTaskCreate(task, ...) ((void)(task), pdPASS)
#define xQueueReceive(...) pdTRUE
#define xQueueSend(queue, line, wait) (assert(strcmp((line), "help") == 0), pdTRUE)
#define esp_console_run(cmd, result) ((void)(cmd), ESP_OK)
#define esp_console_split_argv(...) 0
#define esp_random() 0u
#define uart_flush_input(channel) abort()

static char output[2048];
static size_t output_size;
static int sessions;
static int uart_write_bytes(int uart, const void *src, size_t count)
{
    assert(uart == UART_NUM_0 && count < sizeof(output) - output_size);
    memcpy(output + output_size, src, count);
    output_size += count;
    return (int)count;
}

static int uart_read_bytes(int uart, uint8_t *dst, size_t count, TickType_t wait);
#include "../src/dongle_m_console.c"

esp_err_t dongle_m_usb_management_command(void)
{
    assert(console_busy());
    ++sessions;
    return ESP_OK;
}

size_t dongle_m_usb_management_take_console_input(uint8_t *dst, size_t capacity)
{
    assert(capacity >= 1);
    dst[0] = 'x';
    return 1;
}

#define NONCE "abcdabcdabcdabcdabcdabcdabcdabcd"
#define RESERVE "\x1d" "DMCON/1 RESERVE " NONCE "\r\n"
#define ACTIVATE "\x1d" "DMCON/1 ACTIVATE " NONCE " 00000000000000000000000000000000\r\n"

static int uart_read_bytes(int uart, uint8_t *dst, size_t count, TickType_t wait)
{
    static const char *input = "";
    static unsigned step;
    static TickType_t reserved_at;
    assert(uart == UART_NUM_0 && count == 1);
    if (!*input) {
        switch (step) {
        case 0:
            assert(wait == portMAX_DELAY && !strcmp(output, "dongle> "));
            ticks += pdMS_TO_TICKS(10000);
            puts("10s console idle: one blocking read, zero timeouts");
            input = "help\r";
            ++step;
            break;
        case 1:
            assert(wait == pdMS_TO_TICKS(20) && s_busy && s_command_count == 1);
            input = RESERVE;
            ++step;
            break;
        case 2:
            assert(wait == pdMS_TO_TICKS(20) && strstr(output, "DMCON/1 BUSY " NONCE));
            /* Simulate dispatch completion without another input byte. */
            ticks += wait;
            s_busy = false;
            s_command_count = 0;
            ++step;
            return 0;
        case 3:
            assert(wait == portMAX_DELAY && !strcmp(output + output_size - 8, "dongle> "));
            ticks = reserved_at = UINT32_MAX - 50u;
            input = RESERVE;
            ++step;
            break;
        case 4:
            assert(strstr(output, "DMCON/1 CHALLENGE " NONCE));
            if (ticks - reserved_at < pdMS_TO_TICKS(1500)) {
                assert(wait == pdMS_TO_TICKS(20) && s_reservation.active);
                ticks += wait;
                return 0;
            }
            assert(wait == portMAX_DELAY && !s_reservation.active);
            input = ACTIVATE;
            ++step;
            break;
        case 5:
            assert(wait == portMAX_DELAY && sessions == 0);
            input = RESERVE ACTIVATE;
            ++step;
            break;
        case 6:
            assert(wait == portMAX_DELAY && sessions == 1 && !s_reservation.active);
            assert(!strcmp(output + output_size - 9, "dongle> x"));
            exit(0);
        default:
            abort();
        }
    }
    *dst = *input++;
    return 1;
}

int main(void)
{
    console_task(NULL);
    return 1;
}
