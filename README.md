# DorbellAp

Offline apartment doorbell and door-open system on ESP32: one entrance **panel** (keypad, door relay, status LED) and
one **apartment module** per flat (bell relay, door-open button, status LED). The devices talk over the building's
Wi-Fi with authenticated, encrypted UDP (AES-CCM, X25519 + HKDF pairing); there is no internet, cloud or OTA
([ADR 0013](docs/adr/0013-offline-operation-no-ota.md)).

## Repository

| Path | Content |
| :--- | :--- |
| `firmware/panel`, `firmware/unit` | ESP-IDF projects of the panel and the apartment module |
| `components/` | Shared components: protocol & crypto, request / ACK transport, keypad grammar, NVS storage, Wi-Fi / UDP, LED, relay / watchdog helpers, Kconfig |
| `firmware/version.txt` | Firmware version of both roles (`PROJECT_VER`, also carried in the protocol) |
| `firmware/sdkconfig.defaults` | ESP-IDF settings of both roles (each project is its role; role settings in `firmware/<role>/main/Kconfig.projbuild`) |
| `firmware/sdkconfig.defaults.esp32c3` | Additions for the ESP32-C3 (console on the chip's USB port) |
| `firmware/sdkconfig.burn`, `firmware/partitions_burn.csv` | Burn profile overlay and partition table ([ADR 0015](docs/adr/0015-production-security-hardening.md)) |
| `flasher/` | Tk GUI: configure, build, flash / burn, serial monitor (`run_flasher.bat` on Windows) |
| `tools/` | Host protocol test vectors, Burn build verification |
| `docs/` | Protocol specification, ADRs, production checklist |

## Build and flash

Requirements: ESP-IDF **v6.1** (EIM install) and an ESP32-D0WD-V3 (rev v3.x) or ESP32-C3 Super Mini board with 2 MB
flash or more. The ESP32-C3 supports the Production profile only.

1. Start the flasher: `flasher\run_flasher.bat` (or `python flasher/flasher_gui.py` inside the ESP-IDF Python
   environment).
2. Connect the board and click **Detect**: the board type, its pins and defaults, and the matching firmware list are
   selected from the detected chip. Without a board, choose it under **1. Board and profile**.
3. Pick the profile — **Production** (release build, re-flashable) or **Burn** (Secure Boot v2 + flash/NVS
   encryption, irreversible per chip) — and the role, adjust the settings, click **Build**.
4. On the device card select the image and click **Flash** (or **Burn**). Flashing erases the chip and writes the
   firmware together with the panel's admin / user codes and optional building Wi-Fi from the card.

Plain ESP-IDF builds the same firmware: `idf.py -C firmware/panel build` (ESP32-C3:
`idf.py -C firmware/panel -B firmware/panel/build_esp32c3 -D IDF_TARGET=esp32c3 build`). The resolved `sdkconfig` lives in
`firmware/<role>/build/`, the same one the flasher's Production build uses. A panel flashed without the flasher has
no codes and no building Wi-Fi in NVS: it fails closed (keypad codes disabled, error LED every 10 s) until it is
provisioned with the flasher's **Flash**.

## Documentation

- [AGENTS.md](AGENTS.md) — engineering rules and invariants (authoritative for contributors and coding assistants)
- [docs/protocol.md](docs/protocol.md) — wire protocol, state machines, LED patterns
- [docs/production-checklist.md](docs/production-checklist.md) — manufacturing, burn and acceptance steps
- [docs/adr/](docs/adr/) — architecture decisions
- [kullanim-kilavuzu.md](kullanim-kilavuzu.md) — user guide (Turkish)
- [yapilandirma-ayarlari.md](yapilandirma-ayarlari.md) — configuration reference (Turkish)

## Checks

- `python tools/verify_protocol_vectors.py` — host test vectors for the NVS records, AEAD framing, pairing KDF,
  keypad grammar and challenge flow (needs `cryptography`).
- `test/host_unit` — Unity tests of the protocol, keypad grammar, NVS storage and captive-DNS code on the ESP-IDF
  `linux` target:
  `idf.py --preview -C test/host_unit set-target linux build`, then run `test/host_unit/build/doorbell_host_unit.elf`.
- `python tools/check_burn_build.py firmware/panel` — after a Burn-profile build: signs it with a throw-away key
  through the flasher's code and verifies the security options, layout and signatures.
- CI (`.github/workflows/ci.yml`) builds both firmwares for both chips (Burn: ESP32 only), runs the host tests, the Burn check, the
  C formatting check and the Python checks on every push to `master` and on pull requests.
- `pre-commit run --all-files` — formatting and lint (astyle with the ESP-IDF style, ruff); see `.pre-commit-config.yaml`.
