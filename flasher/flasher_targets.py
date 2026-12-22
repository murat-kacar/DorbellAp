"""Supported chips: what differs between them for the form (GPIO rules), the build and the flash image. Standard library
only, so the CI Python checks can import it."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ChipTarget:
    key: str  # ESP-IDF target name (IDF_TARGET, esptool --chip)
    label: str
    chip_name: str  # esptool CHIP_NAME reported by the probe
    image_chip_id: int  # esp_image_header_t.chip_id
    bootloader_offset: int  # fixed by the chip's ROM (CONFIG_BOOTLOADER_OFFSET_IN_FLASH)
    valid_gpios: frozenset[int]
    input_only_gpios: frozenset[int]  # no output driver and no internal pull resistors
    gpio_note: str
    burn_supported: bool  # firmware/sdkconfig.burn and the eFuse checks cover the classic ESP32 only (ADR 0015)
    build_dir: str  # Production build directory inside firmware/<role>

    @property
    def output_gpios(self) -> frozenset[int]:
        return self.valid_gpios - self.input_only_gpios


_ESP32_INPUT_ONLY = frozenset(range(34, 40))

TARGETS: dict[str, ChipTarget] = {
    t.key: t
    for t in (
        ChipTarget(
            key="esp32",
            label="ESP32",
            chip_name="ESP32",
            image_chip_id=0,
            bootloader_offset=0x1000,
            valid_gpios=frozenset(range(0, 40)) - {20, 24, 28, 29, 30, 31} - set(range(6, 12)),
            input_only_gpios=_ESP32_INPUT_ONLY,
            gpio_note="ESP32: GPIO 6-11 are used by flash; GPIO 34-39 are input-only without pull-ups.",
            burn_supported=True,
            build_dir="build",
        ),
        ChipTarget(
            key="esp32c3",
            label="ESP32-C3 Super Mini",
            chip_name="ESP32-C3",
            image_chip_id=5,
            bootloader_offset=0x0,
            valid_gpios=frozenset(range(0, 11)) | {20, 21},
            input_only_gpios=frozenset(),
            gpio_note="ESP32-C3: GPIO 11-19 are flash, VDD_SPI and USB. GPIO 2, 8, 9 are strapping pins and 21 prints "
            "the boot log: do not put a relay on them. GPIO 8 is the on-board LED (on when LOW), 9 the BOOT button.",
            burn_supported=False,
            build_dir="build_esp32c3",
        ),
    )
}
DEFAULT_TARGET = "esp32"


def target_for_chip_name(chip_name: str) -> str | None:
    """Target key of an esptool CHIP_NAME, or None if this firmware has no build for that chip."""
    return next((t.key for t in TARGETS.values() if t.chip_name == chip_name.strip()), None)


def choose_target(detected: list[str], current: str) -> str:
    """Target the settings form should show after Detect: the detected one; with several types connected the current
    one if it is among them, else the first."""
    if not detected or current in detected:
        return current
    return detected[0]
