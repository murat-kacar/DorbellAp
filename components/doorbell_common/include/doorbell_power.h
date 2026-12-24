#pragma once

#include <stdint.h>
#include "esp_err.h"

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief Start CPU frequency scaling and, with CONFIG_DOORBELL_LIGHT_SLEEP, automatic light sleep while idle.
 *
 * Call after the relay, LED and buttons are initialized: each of them prepares its own GPIOs for sleep.
 */
esp_err_t doorbell_power_start(void);

/**
 * @brief Keep the chip out of light sleep for @p seconds from now (call once, e.g. for the UART console).
 */
esp_err_t doorbell_power_stay_awake(uint32_t seconds);

#ifdef __cplusplus
}
#endif
