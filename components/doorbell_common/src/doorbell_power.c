#include "doorbell_power.h"
#include "sdkconfig.h"
#include "esp_check.h"
#include "esp_pm.h"
#include "esp_private/esp_clk.h"
#include "esp_timer.h"

static const char *TAG = "doorbell_power";

esp_err_t doorbell_power_start(void)
{
    const esp_pm_config_t cfg = {
        .max_freq_mhz = CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ,
        .min_freq_mhz = esp_clk_xtal_freq() / 1000000,
#if CONFIG_DOORBELL_LIGHT_SLEEP
        .light_sleep_enable = true,
#endif
    };
    return esp_pm_configure(&cfg);
}

static void awake_timer_cb(void *arg)
{
    esp_pm_lock_release((esp_pm_lock_handle_t)arg);
}

esp_err_t doorbell_power_stay_awake(uint32_t seconds)
{
    esp_pm_lock_handle_t lock = NULL;
    ESP_RETURN_ON_ERROR(esp_pm_lock_create(ESP_PM_NO_LIGHT_SLEEP, 0, "stay_awake", &lock), TAG, "awake lock");
    const esp_timer_create_args_t args = {
        .callback = &awake_timer_cb,
        .arg = lock,
        .name = "stay_awake",
    };
    esp_timer_handle_t timer = NULL;
    ESP_RETURN_ON_ERROR(esp_timer_create(&args, &timer), TAG, "awake timer");
    ESP_RETURN_ON_ERROR(esp_pm_lock_acquire(lock), TAG, "awake lock");
    return esp_timer_start_once(timer, (uint64_t)seconds * 1000000ULL);
}
