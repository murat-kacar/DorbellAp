"""Flasher settings model: project paths and the GUI form generated from Kconfig.projbuild."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from flasher_env import FLASHER_DIR, PROJECT_ROOT
from flasher_targets import TARGETS

BUILDS_DIR = FLASHER_DIR / "builds"
PANEL_FW_DIR = PROJECT_ROOT / "firmware" / "panel"
UNIT_FW_DIR = PROJECT_ROOT / "firmware" / "unit"
# Shared settings, plus each firmware's own role settings (the ESP-IDF project is the role)
KCONFIG_COMMON_PATH = PROJECT_ROOT / "components" / "doorbell_common" / "Kconfig.projbuild"
FIRMWARE_DIR = PROJECT_ROOT / "firmware"
SDKCONFIG_DEFAULTS_PATH = FIRMWARE_DIR / "sdkconfig.defaults"

# ANSI CSI escape sequences (colors, cursor moves, line erase) emitted by ESP_LOG and linenoise
_ANSI_CSI_RE = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]")


def strip_ansi(text: str) -> str:
    return _ANSI_CSI_RE.sub("", text)


def escape_quoted(val: Any) -> str:
    """Escape backslashes and double quotes for a double-quoted Kconfig / esp_console argument."""
    return str(val).replace("\\", "\\\\").replace('"', '\\"')


def unescape_quoted(raw: str) -> str:
    """Inverse of escape_quoted for a value that may be wrapped in double quotes."""
    if len(raw) >= 2 and raw.startswith('"') and raw.endswith('"'):
        return re.sub(r"\\(.)", r"\1", raw[1:-1])
    return raw


@dataclass
class ParamSpec:
    """One Kconfig option shown in the GUI form. Built from Kconfig.projbuild by load_param_specs(); only
    max_len and the GPIO direction come from the GUI-only tables below."""

    kconfig: str
    label: str
    section: str
    kind: str  # "int", "bool", "str"
    default: Any
    help_text: str
    min_val: int | None = None
    max_val: int | None = None
    max_len: int | None = None
    is_gpio_output: bool = False
    is_gpio_input: bool = False


# ---- GUI form from Kconfig.projbuild (single source of truth: label, menu, type, default, range, help) ----

# GUI-only metadata Kconfig cannot express
GPIO_DIRECTION = {
    "DOORBELL_PANEL_GPIO_ROW0": "out",
    "DOORBELL_PANEL_GPIO_ROW1": "out",
    "DOORBELL_PANEL_GPIO_ROW2": "out",
    "DOORBELL_PANEL_GPIO_ROW3": "out",
    "DOORBELL_PANEL_GPIO_DOOR_RELAY": "out",
    "DOORBELL_PANEL_GPIO_STATUS_LED": "out",
    "DOORBELL_PANEL_GPIO_COL0": "in",
    "DOORBELL_PANEL_GPIO_COL1": "in",
    "DOORBELL_PANEL_GPIO_COL2": "in",
    "DOORBELL_PANEL_GPIO_RESET_BTN": "in",
    "DOORBELL_UNIT_GPIO_BELL_RELAY": "out",
    "DOORBELL_UNIT_GPIO_STATUS_LED": "out",
    "DOORBELL_UNIT_GPIO_DOOR_BTN": "in",
    "DOORBELL_UNIT_GPIO_PAIR_BTN": "in",
    "DOORBELL_UNIT_GPIO_RESET_BTN": "in",
}
STRING_MAX_LEN = {"DOORBELL_PANEL_KEY_MAP": 12, "DOORBELL_WIFI_COUNTRY_CODE": 2}


def load_param_specs(kconfig_paths: list[Path], target: str) -> list[ParamSpec]:
    """Form parameters of one firmware (its Kconfig files in order) on chip @p target, read with ESP-IDF's Kconfig
    library in menu order.

    Two evaluations: `kconf` gives the real defaults; `opts_on` switches on every ordinary bool option, so an option
    that depends on another option (e.g. the country code on "set country") is still listed with its own default and
    range.
    """
    import tempfile

    from esp_kconfiglib import core as kconf_lib

    with tempfile.TemporaryDirectory(prefix="dorbellap_kconfig_") as tmp:
        top = Path(tmp) / "Kconfig"
        # ESP-IDF defines this symbol for the selected target; the per-chip defaults and ranges depend on it
        target_def = f"config IDF_TARGET_{target.upper()}\n    bool\n    default y\n"
        top.write_text(target_def + "".join(f'source "{p.as_posix()}"\n' for p in kconfig_paths), encoding="utf-8")

        def load(all_bools_on: bool) -> Any:
            k = kconf_lib.Kconfig(str(top), warn=False)
            if all_bools_on:
                for sym in k.unique_defined_syms:
                    if sym.type == kconf_lib.BOOL and sym.choice is None and any(n.prompt for n in sym.nodes):
                        sym.set_value("y")
            return k

        kconf, opts_on = load(False), load(True)
    kinds = {kconf_lib.BOOL: "bool", kconf_lib.INT: "int", kconf_lib.HEX: "int", kconf_lib.STRING: "str"}
    specs: list[ParamSpec] = []

    def first_active(pairs: list) -> Any:
        return next((pair for pair in pairs if kconf_lib.expr_value(pair[-1])), None)

    def walk(node: Any, section: str) -> None:
        while node is not None:
            item = node.item
            if item == kconf_lib.MENU:
                if node.list is not None and kconf_lib.expr_value(node.dep):
                    walk(node.list, node.prompt[0])
            elif isinstance(item, kconf_lib.Symbol) and node.prompt and opts_on.syms[item.name].visibility:
                kind = kinds[item.type]
                on = opts_on.syms[item.name]
                raw = item.str_value if item.visibility else on.str_value
                value: Any = raw == "y" if kind == "bool" else int(raw, 0) if kind == "int" else raw
                rng = first_active(on.ranges)
                direction = GPIO_DIRECTION.get(item.name)
                specs.append(
                    ParamSpec(
                        kconfig=item.name,
                        label=node.prompt[0],
                        section=section,
                        kind=kind,
                        default=value,
                        help_text=" ".join((node.help or "").split()),
                        min_val=int(rng[0].str_value, 0) if rng else None,
                        max_val=int(rng[1].str_value, 0) if rng else None,
                        max_len=STRING_MAX_LEN.get(item.name),
                        is_gpio_output=direction == "out",
                        is_gpio_input=direction == "in",
                    )
                )
                if node.list is not None:  # options that depend on this one are nested below it
                    walk(node.list, section)
            node = node.next

    walk(kconf.top_node.list, "")
    return specs


# Kconfig settings that must match between the panel and apartment builds for the two to interoperate
INTEROP_KCONFIG_KEYS = (
    "DOORBELL_UDP_PORT",
    "DOORBELL_ACK_TIMEOUT_MS",
    "DOORBELL_PAIRING_COMPLETE_TIMEOUT_S",
    "DOORBELL_HEARTBEAT_ENABLED",
)

FW_DIRS = {"panel": PANEL_FW_DIR, "apartment": UNIT_FW_DIR}

# (target, role) -> form parameters with that chip's defaults and ranges
PARAMS: dict[tuple[str, str], list[ParamSpec]] = {
    (target, role): load_param_specs([KCONFIG_COMMON_PATH, fw_dir / "main" / "Kconfig.projbuild"], target)
    for target in TARGETS
    for role, fw_dir in FW_DIRS.items()
}


def is_board_setting(spec: ParamSpec) -> bool:
    """Hardware of one board type (pins, polarity, pull resistors, transmit power): kept per chip. All other settings
    are common."""
    return spec.section.startswith("GPIO") or spec.kconfig in (
        "DOORBELL_LED_ACTIVE_HIGH",
        "DOORBELL_WIFI_TX_POWER_DBM",
    )
