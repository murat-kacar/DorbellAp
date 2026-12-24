#pragma once

#include <stdint.h>
#include "iot_button.h"

#define PANEL_MATRIX_ROWS 4
#define PANEL_MATRIX_COLS 3
#define PANEL_MATRIX_KEYS (PANEL_MATRIX_ROWS * PANEL_MATRIX_COLS)

/**
 * @brief Create the keypad buttons (index = row * PANEL_MATRIX_COLS + column) as espressif/button drivers.
 *
 * Same scan as the component's button_matrix (rows driven high one at a time, columns pulled down), plus the power save
 * hooks that button_matrix lacks: with no key pressed the 5 ms scan stops, all rows are high and a pressed key wakes the
 * chip through its column.
 */
esp_err_t panel_matrix_new(const int32_t rows[PANEL_MATRIX_ROWS], const int32_t cols[PANEL_MATRIX_COLS],
                           button_handle_t out[PANEL_MATRIX_KEYS]);
