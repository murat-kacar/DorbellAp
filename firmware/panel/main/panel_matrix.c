#include "panel_matrix.h"
#include <stddef.h>
#include "button_interface.h"
#include "driver/gpio.h"
#include "esp_attr.h"
#include "esp_check.h"
#include "esp_sleep.h"

static const char *TAG = "panel_matrix";

typedef struct {
    button_driver_t base;
    gpio_num_t row;
    gpio_num_t col;
} matrix_key_t;

static matrix_key_t s_keys[PANEL_MATRIX_KEYS];

static uint8_t key_get_level(button_driver_t *drv)
{
    const matrix_key_t *key = __containerof(drv, matrix_key_t, base);
    gpio_set_level(key->row, 1);
    uint8_t level = (uint8_t)gpio_get_level(key->col);
    gpio_set_level(key->row, 0);
    return level;
}

/* Called for every key once all buttons are released: in the end all rows are high and all columns armed */
static esp_err_t key_enter_power_save(button_driver_t *drv)
{
    const matrix_key_t *key = __containerof(drv, matrix_key_t, base);
    gpio_set_level(key->row, 1);
    ESP_RETURN_ON_ERROR(gpio_wakeup_enable(key->col, GPIO_INTR_HIGH_LEVEL), TAG, "arm column");
    return gpio_intr_enable(key->col);
}

/* Called for one key of the column that woke the chip, before the next scan: back to scanning for the whole matrix */
static esp_err_t key_exit_power_save(button_driver_t *drv)
{
    (void)drv;
    for (size_t i = 0; i < PANEL_MATRIX_KEYS; i++) {
        gpio_intr_disable(s_keys[i].col);
        gpio_wakeup_disable(s_keys[i].col);
        gpio_set_level(s_keys[i].row, 0);
    }
    return ESP_OK;
}

static int32_t key_get_gpio_num(button_driver_t *drv)
{
    return __containerof(drv, matrix_key_t, base)->col;
}

static esp_err_t key_del(button_driver_t *drv)
{
    (void)drv; /* static storage; the keypad exists for the whole run time */
    return ESP_OK;
}

static void IRAM_ATTR column_isr(void *arg)
{
    iot_button_power_save_wakeup_isr((uint32_t)(uintptr_t)arg);
}

static esp_err_t matrix_pin_init(gpio_num_t pin, gpio_mode_t mode)
{
    const gpio_config_t cfg = {
        .pin_bit_mask = 1ULL << pin,
                             .mode = mode,
                             .pull_down_en = GPIO_PULLDOWN_ENABLE,
                             .intr_type = GPIO_INTR_DISABLE,
    };
    ESP_RETURN_ON_ERROR(gpio_config(&cfg), TAG, "gpio_config(%d)", (int)pin);
    /* Rows must stay driven and columns pulled down while the chip sleeps */
    return gpio_sleep_sel_dis(pin);
}

esp_err_t panel_matrix_new(const int32_t rows[PANEL_MATRIX_ROWS], const int32_t cols[PANEL_MATRIX_COLS],
                           button_handle_t out[PANEL_MATRIX_KEYS])
{
    esp_err_t err = gpio_install_isr_service(ESP_INTR_FLAG_IRAM);
    if (err != ESP_OK && err != ESP_ERR_INVALID_STATE) { /* INVALID_STATE: already installed */
        return err;
    }
    for (size_t r = 0; r < PANEL_MATRIX_ROWS; r++) {
        ESP_RETURN_ON_ERROR(matrix_pin_init(rows[r], GPIO_MODE_OUTPUT), TAG, "row");
    }
    for (size_t c = 0; c < PANEL_MATRIX_COLS; c++) {
        ESP_RETURN_ON_ERROR(matrix_pin_init(cols[c], GPIO_MODE_INPUT), TAG, "column");
        ESP_RETURN_ON_ERROR(gpio_isr_handler_add(cols[c], column_isr, (void *)(uintptr_t)cols[c]), TAG, "column ISR");
        gpio_intr_disable(cols[c]); /* gpio_isr_handler_add() enables it */
    }
    ESP_RETURN_ON_ERROR(esp_sleep_enable_gpio_wakeup(), TAG, "GPIO wake-up");

    const button_config_t btn_cfg = {0};
    for (size_t i = 0; i < PANEL_MATRIX_KEYS; i++) {
        s_keys[i] = (matrix_key_t) {
            .base = {
                .enable_power_save = true,
                .get_key_level = key_get_level,
                .enter_power_save = key_enter_power_save,
                .exit_power_save = key_exit_power_save,
                .get_gpio_num = key_get_gpio_num,
                .del = key_del,
            },
            .row = rows[i / PANEL_MATRIX_COLS],
            .col = cols[i % PANEL_MATRIX_COLS],
        };
        ESP_RETURN_ON_ERROR(iot_button_create(&btn_cfg, &s_keys[i].base, &out[i]), TAG, "key %u", (unsigned)i);
    }
    return ESP_OK;
}
