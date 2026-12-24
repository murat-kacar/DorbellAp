# AGENTS.md — Engineering Principles & Architecture Decision Record

This document defines the binding engineering principles, architectural rules, and approved design decisions for all
developers and AI agents working on the **DorbellAp** project (Multi-Apartment Doorbell and Access Control System over
Wi-Fi AP + UDP).

Normative companion specifications:

- Wire protocol, AEAD nonce/AAD framing, state machines, keypad EBNF grammar, and LED priority table:
  [docs/protocol.md](docs/protocol.md)
- End-user manual (Turkish): [kullanim-kilavuzu.md](kullanim-kilavuzu.md)
- Configuration reference (Turkish): [yapilandirma-ayarlari.md](yapilandirma-ayarlari.md)

---

## 1. Core Engineering Principles (Mandatory)

1. **Data-Driven Engineering (No Guessing or Assumptions):**
   - Never guess, speculate, or make unverified assumptions.
   - Whenever a requirement or hardware/software behavior is ambiguous or unknown, rely strictly on verifiable data
     (existing documentation, hardware datasheets, ESP-IDF v6.1 upstream source code, IANA/IETF RFC standards, or bench
     measurements) or ask the user for clarification.
2. **Solution Hierarchy (Default → Standard → Canonical):**
   - **Step 1 (Default):** Always prefer the out-of-the-box **default** settings of the platform (`ESP-IDF v6.1`,
     `FreeRTOS`, `lwIP`).
   - **Step 2 (Standard Configuration):** If factory defaults do not satisfy a requirement, use standard configuration
     options.
   - **Step 3 (Canonical Patterns & Libraries):** If standard options are insufficient, use proven **canonical
     patterns** from the IP intercom industry and official Espressif components (`espressif/button`,
     `espressif/led_indicator`, PSA Crypto / TF-PSA-Crypto, etc.) with their default or standard configurations. Avoid
     custom, ad-hoc inventions.
3. **Language and Terminology Convention:**
   - **End-User & Installer Material (Turkish):** User-facing and installer-facing materials — specifically
     [kullanim-kilavuzu.md](kullanim-kilavuzu.md), [yapilandirma-ayarlari.md](yapilandirma-ayarlari.md), device labels,
     and the Setup Web Portal HTML strings — are written in Turkish.
   - **Engineering Artifacts (Conventional English):** All source code, identifiers (variables, functions, types,
     macros, enums), comments, docstrings, Kconfig symbol names, serial log messages (`ESP_LOG*`), CLI commands, build
     files, and technical/engineering documentation (`AGENTS.md`, `docs/protocol.md`, ADRs, test plans) MUST be
     written in **conventional English** using standard ESP-IDF and IP intercom terminology.
4. **Secret Redaction in Logs & UI:**
   - Never log, print, or echo admin codes, user codes, Wi-Fi passphrases, cryptographic keys, or nonces at any
     `ESP_LOG*` level or in HTTP responses. When adapting ESP-IDF Wi-Fi examples, strip all passphrase format strings.
   - Wipe local buffers holding such secrets (keys, codes, passphrases, provisioning blobs) on every exit path with
     `mbedtls_platform_zeroize()` (`mbedtls/platform_util.h`); a plain `memset()` on a dying local may be removed by
     the optimizer. Do not use C23 `memset_explicit()`: the ESP-IDF v6.1 toolchain's picolibc never declares it
     (its `__ISO_C_VISIBLE` stops at 2020), and the host compiler of the `linux` test target may lack it too.
5. **Single-Branch Git Policy (Mandatory):**
   - Maintain strictly a single Git branch (`master`) across the entire project lifecycle. Never create additional
     branches (`git branch`, `git checkout -b`, `git switch -c`, git worktrees, or branched subagent workspaces); all
     work and commits MUST be performed linearly on `master`.

---

## 2. System Topology, LAN Requirements & Project Structure

- **Network Topology & Building AP Installation Requirements:**
  - The building is equipped with an external **Dedicated Access Point (AP)** operating on a single IPv4 Layer-2
    broadcast domain (subnet).
  - **Multi-AP / High-Rise Coverage:** Wired-backhaul Access Points sharing the same SSID, WPA2/WPA3 passphrase,
    and Layer-2 VLAN/subnet on non-overlapping 2.4 GHz channels (`1`, `6`, `11`) are the canonical choice. Where wired
    backhaul is unavailable, a single-vendor mesh with dedicated backhaul or at most **1 wireless repeater hop** in
    transparent Layer-2 bridge mode (same SSID/passphrase, no NAT, no proxy-ARP, no `_EXT` SSID suffix) may be used and
    must be verified with a commissioning broadcast test.
  - **Mandatory AP Checklist:**
    1. **Visible SSID** on a fixed 2.4 GHz channel (`1`, `6`, or `11`; channels `12–13` require explicit country-code
       configuration `TR` because default country `"01"` scans channels `12–13` passively).
    2. **Client isolation (AP isolation) DISABLED**, multicast/broadcast filtering DISABLED, proxy-ARP DISABLED.
    3. **WPA2-PSK (AES-CCMP) or WPA2/WPA3 transition mode** (WEP/TKIP are rejected by ESP-IDF default authmode threshold).
       Stations use the ESP-IDF default PHY mode (802.11b/g/n).
    4. **DHCP server enabled** with a lease pool and AP association table sized for `N_apartments + 1 (panel) +
       infrastructure` (use a `/23` subnet if $>240$ hosts). Assign a static DHCP reservation for the panel MAC.
- **Device Roles & Pinned Platform Versions:**
  - Pinned SDK: **ESP-IDF v6.1** with **PSA Crypto API** (`psa/crypto.h`; legacy `mbedtls_ccm_*` / `mbedtls_ecdh_*`
    headers are private in Mbed TLS 4.1 and MUST NOT be included).
  - Pinned Official Components: `espressif/button` (`^4.2.3`), `espressif/led_indicator` (`^2.1.2`), locked via
    `dependencies.lock`.
  - Target SoCs: classic **ESP32** (`esp32`) and **ESP32-C3 Super Mini** (`esp32c3`, Production profile only; Burn is
    classic ESP32 only). Both run the same source and protocol. What differs per chip: Kconfig GPIO / LED polarity
    defaults and ranges (`if IDF_TARGET_ESP32C3`), `firmware/sdkconfig.defaults.esp32c3` (console on USB Serial/JTAG),
    `DOORBELL_GPIO_USABLE()` (compile-time pin check), `dependencies.lock.esp32c3`, the build directory
    `build_esp32c3/`, and the flasher's `flasher_targets.py`. Another chip needs an entry in each of these.
  - Repository layout:
    - `firmware/panel` — Building entrance panel (door station)
    - `firmware/unit` — Apartment module (indoor unit)
    - Each ESP-IDF project IS its role: role settings live in `firmware/<role>/main/Kconfig.projbuild` and their
      compile-time checks in `firmware/<role>/main/<role>_config.h`; shared components contain no role code (no role
      Kconfig choice, no role `#if`). Role data is passed in (the LED state → pattern table). Both projects use
      `firmware/sdkconfig.defaults` and keep their resolved `sdkconfig` in the build directory
      (`firmware/<role>/CMakeLists.txt`), so a plain `idf.py build` and the flasher share one configuration.
    - `components/` — Shared components: `doorbell_protocol` (framing, AEAD, pairing KDF), `doorbell_storage` (NVS
      records), `doorbell_net` (Wi-Fi STA/SoftAP, UDP sockets, network scan; no protocol knowledge),
      `doorbell_transport` (dual-path frame send and the confirmable request / ACK transaction loop),
      `doorbell_keypad` (keypad grammar, pure C), `doorbell_captive_dns` (portal DNS answer builder), `doorbell_led`
      (status LED pattern engine over `espressif/led_indicator`), `doorbell_common` (shared Kconfig, relay, reset
      reasons, watchdog, shared compile-time checks, firmware version from `firmware/version.txt`). Logic both roles
      need for an accepted frame (replay floor / peer address) and the ACK cache is in
      `doorbell_protocol` (`doorbell_rx_accept`, `doorbell_dedup_*`). Libraries never feed the task watchdog: blocking
      helpers take a poll / wait callback in which the calling task feeds it.
    - `test/host_unit` — Unity tests of `doorbell_protocol`, `doorbell_keypad`, `doorbell_storage` and
      `doorbell_captive_dns` (on the emulated NVS partition) built for the ESP-IDF `linux` target;
      `.github/workflows/ci.yml` builds both firmwares (Production and Burn, the latter signed and verified by
      `tools/check_burn_build.py` through the flasher's own signing code), builds and runs these tests, checks C
      formatting (astyle) and runs the Python checks (`tools/verify_protocol_vectors.py`, ruff)
    - `flasher/` — Tk flasher: `flasher_gui.py` (entry point, form, validation), `flasher_targets.py` (supported chips:
      GPIO rules, bootloader offset, image chip id, build directory), `flasher_config.py` (paths, form generated from
      the shared and the role `Kconfig.projbuild`), `flasher_build.py`, `flasher_device.py` (detect, Flash,
      Burn, Scan), `flasher_images.py` (image / partition / NVS helpers, Burn signing shared with CI), `flasher_widgets.py`, `flasher_env.py` (ESP-IDF Python re-launch)
- **Offline Operation & Partition Table:** No internet connectivity and no OTA updates ([ADR 0013](docs/adr/0013-offline-operation-no-ota.md)). Uses the single
  `factory` application partition table on a 2 MB flash.
- **Normal Operating Mode & STA Reconnect Policy:**
  - Both panel and apartment modules operate in `WIFI_MODE_STA` during normal operation and obtain IPv4 addresses via
    DHCP (`CONFIG_LWIP_DHCP_RESTORE_LAST_IP=y`, `CONFIG_LWIP_DHCP_DOES_ARP_CHECK=y`).
  - Set distinct network hostnames via `esp_netif_set_hostname()`: `"doorbell-panel"` on the panel and
    `"doorbell-apt-%03u"` on paired apartment modules.
  - **Multi-AP Strongest-Signal Scan:** Configure `wifi_sta_config_t` with `.scan_method =
    WIFI_ALL_CHANNEL_SCAN` and `.sort_method = WIFI_CONNECT_AP_BY_SIGNAL` so devices associate with the strongest AP/repeater
    rather than the first channel match.
  - **Infinite Reconnect with Backoff:** Never use the ESP-IDF station example's "stop after 5 retries" pattern.
    On `WIFI_EVENT_STA_DISCONNECTED`, reconnect indefinitely using exponential backoff with random jitter (`1 s` initial
    up to `60 s` maximum) whenever not paused by the Single-Radio Rule.

---

## 3. Wi-Fi Credentials Management, NVS Safety & Setup Web Portal

1. **Panel Wi-Fi Credentials:**
   - The building AP's SSID and WPA2 passphrase are provisioned via the flasher or updated on-device and stored in the
     panel's **NVS**.
   - **Field-Update Methods:** In the field, panel Wi-Fi credentials are updated **only** via:
     1. On-demand **Wi-Fi Setup Web Portal (`* <admin_code> * 5 #`)**
     2. Authenticated `esp_console` command over UART
     - *Note:* The ESP-IDF `nvs_partition_gen.py` tool replaces the entire NVS partition image and would wipe
       existing apartment registrations if flashed in the field; therefore, `nvs_partition_gen.py` is restricted
       exclusively to initial factory provisioning of blank devices.
2. **NVS Integrity, Persistence & Secret Erasure Rules:**
   - **Never Auto-Erase NVS on Boot:** The canonical ESP-IDF example snippet that calls `nvs_flash_erase()` on
     `ESP_ERR_NVS_NO_FREE_PAGES` or `ESP_ERR_NVS_NEW_VERSION_FOUND` is **strictly forbidden** on the panel, as it would
     wipe the building's pairing database. On NVS init failure, log a critical storage fault and indicate error without
     erasing flash. Enable `CONFIG_NVS_FLASH_VERIFY_ERASE=y`.
   - **Wi-Fi Driver RAM Storage:** Call `esp_wifi_set_storage(WIFI_STORAGE_RAM)` (or set
     `CONFIG_ESP_WIFI_NVS_ENABLED=n`) on both targets so the Wi-Fi driver does not keep uneraseable plaintext copies of
     the building PSK or admin code in `nvs.net80211`. All credentials are managed exclusively by the application NVS
     module.
   - **Atomic Single-Blob Records & Write-Ahead Counter:** Store each apartment registration (panel) and
     pairing state (module) as a single versioned binary blob (`nvs_set_blob` + `nvs_commit`) with a CRC32 so power loss
     cannot leave partial multi-key records. The monotonic `tx_counter` block (`+100`) MUST be committed to NVS
     **before** any counter in that block is transmitted (RFC 8613 Appendix B.1.1 write-ahead rule); if the NVS commit
     fails, refuse to transmit.
3. **Wi-Fi Setup Web Portal (`* <admin_code> * 5 #`):**
   - Upon valid command entry in `MODE_IDLE`, the panel status LED turns **solid ON for 2 seconds**, then blinks slowly
     (`1 Hz`) while the portal is active (`120 s`).
   - The panel opens a temporary **WPA3-Personal (`WIFI_AUTH_WPA3_PSK` / SAE, `pmf_cfg.required = true`)** SoftAP
     named `Doorbell-Setup` (`.max_connection = 4`) for **2 minutes (120 s)**. Using WPA3-SAE prevents offline dictionary
     / GPU cracking of the numeric admin code.
   - **Subnet Collision Check:** Before starting the SoftAP (`192.168.4.1/24` default), check the `STA`
     interface's last subnet; if the building LAN uses `192.168.4.0/24`, switch the SoftAP IP to `10.195.4.1/24`.
   - **Interface Binding:** Bind `esp_http_server` strictly to the SoftAP interface (`httpd_config_t.if_name` /
     SoftAP IP check) so the portal is unreachable from the building LAN. Never echo the stored passphrase in the form.
   - **Captive portal:** while the portal is open, a DNS responder bound to the SoftAP (UDP 53, `SO_BINDTODEVICE`)
     answers every `A` query with the SoftAP IP (TTL 10 s; other types get an empty `NOERROR`), and unknown HTTP paths
     get `302` to the form, so phones open the page by themselves instead of routing it to mobile data. The DHCP
     server already offers the SoftAP IP as DNS. Stopped before `httpd_stop()` when the portal closes.
   - **Test-Before-Commit & Rollback:** When new credentials are submitted, test-associate on `STA` (15 s
     timeout) before closing the portal. Commit to NVS and close the portal only after `IP_EVENT_STA_GOT_IP`; on
     failure, roll back to the previous credentials, display the error in the browser, and flash the 1 s error LED.
   - **Admin Code Length:** Default **8 digits** (configurable range: **8–10 digits**, [ADR 0014](docs/adr/0014-code-lengths.md)).
   - **Single-Radio Rule:** While the setup portal is active (until form submission) or while pairing discovery
     is active, background `STA` channel scanning and auto-reconnect timers are paused so the single ESP32 radio does
     not hop channels. Exception: the portal's network list (`docs/protocol.md` §5.3 item 4) runs one non-blocking scan
     when the portal opens and one per `POST /scan` (page load or refresh button, one at a time), returning to the
     SoftAP channel between scanned channels.
4. **Apartment Module Wi-Fi Credentials:**
   - Apartment modules ship with a single generic firmware containing no building Wi-Fi credentials; they receive the
     building AP SSID, passphrase, channel hint, panel LAN IPv4, and `Heartbeat interval` from the panel **during
     pairing** and store them in NVS.
5. **Flasher Install & Hidden Factory Reset:**
   - The flasher's **Flash** is a full install: `esptool write-flash --erase-all` with bootloader, partition table,
     app and (panel) an NVS image holding the card's admin / user codes and optional building Wi-Fi. An unprovisioned
     panel fails closed until provisioned by the flasher. Every Flash therefore also deletes registrations and pairing
     state. There is no separate NVS-only flash, reset or erase action in the GUI.
   - On its first boot after provisioning, the panel snapshots the flashed codes and Wi-Fi into a `factory_wifi`
     record. Holding the hidden reset button (panel GPIO 19, ESP32-C3: GPIO 20; 10–60 s) restores codes, portal
     password and building Wi-Fi from that snapshot, clears the lockout and erases every apartment registration — on Production and Burn
     alike. If the snapshot is missing, the reset is refused and the error LED shows.

---

## 4. Pairing Architecture

- **Preconditions & User Flow:** The panel must be in `MODE_IDLE` and connected to the building AP with a valid
  IPv4 lease (`IP_EVENT_STA_GOT_IP`); otherwise `* <admin_code> * 1 * <apt_no> #` immediately returns the 1 s error LED.
  When valid, the panel opens a 30 s discovery window (repeating double flash). On the apartment module (next to the
  panel), the hidden pairing button is held for **7–12 s** and released (holding $\ge 15\text{ s}$ cancels with a triple
  flash).
- **Temporary Pairing Network:**
  - During the 30 s discovery window, the panel switches to `WIFI_MODE_APSTA` and opens an **open (unencrypted)**
    pairing SoftAP named `Doorbell-Pair-<MAC4>` on the same channel as its `STA` interface, with `.max_connection = 4`
    and background `STA` scans paused.
  - The pairing UDP listener is bound strictly to the SoftAP interface and accepts `PAIR_HELLO` only from
    stations associated with the SoftAP. If multiple modules send `PAIR_HELLO` or associate within the 1.5 s
    collision-listen window, the panel aborts pairing.
- **Cryptographic Key Exchange (`X25519` + `HKDF-SHA256`):**
  - Ephemeral key exchange is performed using **PSA Crypto `X25519` (`PSA_ECC_FAMILY_MONTGOMERY`, 255-bit)** and
    **`PSA_ALG_HKDF(PSA_ALG_SHA_256)`** as specified in [docs/protocol.md](docs/protocol.md) §1–§3.2.
  - To ensure hardware RNG entropy, the apartment module starts `esp_wifi_start()` at boot and pre-generates
    its X25519 keypair during the 7-second button hold period.
  - ESP-IDF v6.1 calls `psa_crypto_init()` itself at startup (`mbedtls/port/esp_psa_crypto_init.c`), and with
    `MBEDTLS_PSA_CRYPTO_EXTERNAL_RNG` every `psa_generate_random()` reads the hardware RNG directly. Therefore, the
    radio must be awake whenever keys or nonces are generated, not a particular init order: modem sleep switches the RF
    off between beacons, so hold it with `doorbell_net_radio_hold()` / `_release()`. The firmware does not
    call `psa_crypto_init()` (only the `linux` host test does).
- **Two-Phase Commit & Timing:**
  - The 30-second timer governs the **module discovery window**. Once a single module completes `PAIR_CONFIRM` on the
    SoftAP, the panel closes the SoftAP immediately, holds the registration as **pending in RAM only**, and starts a
    `+10 s` completion timer (Kconfig configurable) for the module to join the building AP, obtain DHCP, and send
    authenticated `PAIR_COMPLETE` over the building LAN.
  - The panel commits the new apartment record to NVS, removes any previous apartment registration sharing the same
    `unit_mac`, and replies with idempotent `PAIR_COMPLETE_ACK` **only after** verifying
    `PAIR_COMPLETE`. The module commits to NVS and shows success (`2 s` full brightness + 1 bell ring) **only after**
    receiving `PAIR_COMPLETE_ACK`.

---

## 5. UDP Communication Protocol & Security

- **Normative Wire Specification:** See [docs/protocol.md](docs/protocol.md) for the exact 12-byte AAD header, 13-byte
  CCM nonce layout, 16-byte tag, message catalogue, and pre-crypto filtering rules.
- **Socket & Port:** Standard POSIX/BSD UDP sockets (`lwIP`) with `SO_RCVTIMEO` set to $\le \text{TWDT}/2$.
  Default UDP port is **`19500`**.
- **Unicast + Dual-Path Broadcast Retry:**
  - Attempt 1 is sent via **unicast** to the peer's last known IPv4 address (or limited broadcast `255.255.255.255` if
    unknown).
  - If no `ACK` arrives within `Application ACK timeout` (`400 ms` $\pm 25\text{ ms}$ jitter),
    retries (`RING retries = 2`, `OPEN_DOOR retries = 1`, `HEARTBEAT retries = 1`) send the **byte-identical frame** to
    **both** the last known unicast IP **and** the limited broadcast address (`255.255.255.255`, RFC 1122 §3.2.1.3).
  - Receivers cache the last `ACK` per peer and re-send it on duplicate `(src_id, tx_counter, seq_id)` without
    re-executing the relay pulse or incrementing `rejected_messages`.
- **Pre-Crypto Destination Filtering & Authenticated IP Updates:**
  - Frames whose cleartext `dst_id` does not match the local device are dropped before decryption and do not increment
    `rejected_messages`.
  - Peer IP routing table entries are updated **only** after AES-128-CCM authentication and monotonic replay checks pass
    **and** the authenticated payload's `sender_ipv4` matches the packet's `recvfrom` source IPv4 address.

---

## 6. Confirmable Heartbeat & System Health Monitoring

- **Interval, Boot Probe & Recovery:** Default **`300 s`** (5 minutes, with $\pm 10\%$ random jitter;
  provisioned to modules during pairing). After boot or link-up, the first heartbeat probe is sent after a uniform
  random delay in $[1\text{ s}, 5\text{ s}]$ to prevent a post-power-outage packet storm while confirming panel reachability
  promptly; while unreachable, probes repeat every `15 s` ($\pm 10\%$ jitter).
- **Confirmable Transport:** Every `HEARTBEAT_REQ` is acknowledged by the panel with an
  authenticated `HEARTBEAT_ACK` (refreshing the module's cached panel IP). While paired, if `STA` has no IPv4 or the
  panel has not answered (before first `HEARTBEAT_ACK`/`OPEN_DOOR_ACK`/`RING_REQ`, on missed `HEARTBEAT_ACK`, or on
  `OPEN_DOOR_REQ` timeout), the steady-state LED shows `Slow blink (1 Hz)` (`LED_UNIT_OUT_OF_COV`) instead of `Dim
  solid (10%)`.
- **Payload Telemetry:** Uptime (`uptime_s`), last reset reason (`esp_reset_reason()` — note that on
  classic ESP32, `EN` pin resets report as `ESP_RST_POWERON`), received ring count, unacknowledged door-open
  requests, rejected messages, Wi-Fi disconnect count, AP signal strength (`rssi`), AP `bssid` and `channel`, current
  free heap, minimum free heap, firmware version, and configured `heartbeat_interval_s`.
- **Silence Restart & Persistent Backoff:**
  - If an apartment module misses 3 consecutive heartbeat intervals, the panel logs a `no report` warning.
  - When at least one apartment is registered and **no** module reports for 3 heartbeat intervals (**15 minutes** by
    default), the panel restarts itself. The backoff level is stored in `RTC_NOINIT_ATTR` protected by a magic word and
    CRC32 so it survives software/watchdog restarts and doubles on each consecutive silence restart (30 min,
    1 h, 2 h … capped at 48 hours), resetting to 15 min upon the first authenticated module packet.

---

## 7. Hardware Peripherals, Safety Rules & ESP-IDF Configuration

- **No Buzzer Hardware:** Neither the panel nor the apartment module has a buzzer.
- **Door & Bell Relay Boot-Safe Initialization:**
  - Before calling `gpio_config()` on the door relay (GPIO 23) or bell relay (GPIO 4; both GPIO 10 on
    ESP32-C3), explicitly write the inactive output level via `gpio_set_level()` so the relay never glitches active during boot or brownout reset.
  - Relay de-energize (`500 ms` default) is driven by a dedicated one-shot `esp_timer` plus an independent safety clamp
    checked in the TWDT-monitored main loop so a single callback hang cannot leave the door unlocked.
- **Timebase & Compile-Time Validation:**
  - All long-duration timers (keypad lockout, silence restart backoff, heartbeat tracking) MUST use 64-bit microseconds
    from `esp_timer_get_time()` (`int64_t`) rather than 32-bit FreeRTOS tick counters that wrap at ~497 days.
  - Cross-parameter Kconfig constraints (e.g., `min_hold < max_hold < cancel_after`, `admin_code_len >= 8`, LED step
    $\ge \text{tick}$) MUST be enforced at compile time using C23 `static_assert` in a shared header.
- **Task Communication:** Flags set in one task or callback and consumed in another are C11 `_Atomic` (consume with
  `atomic_exchange`); multi-field state stays under its mutex or `portMUX` (relay state). Panel functions named
  `*_locked` require `g_panel_mutex` and check it with `PANEL_ASSERT_LOCKED()`; work handed to another
  task goes through a FreeRTOS queue (panel ring requests: queue of 4, a full queue drops the request with a log and
  the error LED). Do not add `volatile` for synchronization.
- **Task Watchdog (TWDT) Architecture:**
  - `CONFIG_ESP_TASK_WDT_PANIC=y`, timeout `5 s` (default).
  - Every task subscribed to TWDT MUST use bounded blocking calls (e.g., `SO_RCVTIMEO` $\le 2\text{ s}$) and feed the
    watchdog on each iteration. Register `esp_task_wdt_add_user()` health handles for periodic `esp_timer` and FreeRTOS
    timer pipelines so timer-task deadlocks also trigger a watchdog reset.
- **Summary of Intentional `sdkconfig` & Runtime Settings:**
  1. `CONFIG_ESP_TASK_WDT_PANIC=y` (default `n`; required for restart-on-hang).
  2. `CONFIG_LWIP_DHCP_RESTORE_LAST_IP=y` (default `n`; speeds up post-reboot IP recovery).
  3. `CONFIG_NVS_FLASH_VERIFY_ERASE=y` (default `n`; storage reliability).
  4. Runtime Wi-Fi API settings: `esp_wifi_set_ps(WIFI_PS_MIN_MODEM)` (less heat; not `WIFI_PS_MAX_MODEM`, which
     loses broadcasts, ARP requests included; DTIM 3 on the AP saves as much), `esp_wifi_set_max_tx_power()` from `DOORBELL_WIFI_TX_POWER_DBM` (default 20 dBm, ESP32-C3:
     8 = 8.5 dBm; kept per chip in the flasher), `esp_wifi_set_storage(WIFI_STORAGE_RAM)`,
     `WIFI_ALL_CHANNEL_SCAN` + `WIFI_CONNECT_AP_BY_SIGNAL`, and `.max_connection = 4` on SoftAP.
  5. `CONFIG_COMPILER_OPTIMIZATION_SIZE=y` (`-Os`, ESP-IDF default `-Og`) in both `sdkconfig.defaults` so the panel
     app fits comfortably in the 1 MB factory partition. The flasher builds two release (`-Os`) profiles: **Production**
     (unlocked) and **Burn** (locked). Assertions stay enabled in both. The Production profile does not burn eFuses.
  6. Flasher **Burn** profile = Production `-Os` + the overlay `firmware/sdkconfig.burn` (Secure Boot v2 RSA-3072,
     release flash encryption, UART ROM download mode permanently disabled, NVS encryption with the flash-encryption
     key scheme, `CONFIG_ESP32_REV_MIN_3`) and the partition table `firmware/partitions_burn.csv` (table at
     `0x10000`, `nvs`, encrypted `nvs_keys`, factory app at `0x20000`). It builds in `firmware/<role>/build_burn/`
     and never touches the Production build state. ADR 0015.
  7. The flasher never edits an `sdkconfig`: each profile / chip builds in its own directory (`build/`, `build_burn/`,
     `build_esp32c3/`) with the standard ESP-IDF layering `SDKCONFIG_DEFAULTS="firmware/sdkconfig.defaults;<build>/sdkconfig.flasher
     [;firmware/sdkconfig.burn]"` (`sdkconfig.flasher` = the GUI settings), exactly as CI builds. The `sdkconfig` is
     regenerated whenever a layer changed (content hash) and kept otherwise, so unchanged builds stay incremental.
     Image offsets and flash settings come from the build's `flasher_args.json` (recorded in the image's build-info
     sidecar, which Flash requires) and the image's partition table.
  8. Heat reduction on every target: `CONFIG_ESP_DEFAULT_CPU_FREQ_MHZ_80=y`, `CONFIG_PM_ENABLE=y`,
     `CONFIG_FREERTOS_USE_TICKLESS_IDLE=y`; `doorbell_power_start()` starts frequency scaling and automatic light sleep
     (`DOORBELL_LIGHT_SLEEP`). Rules for light sleep:
     - Every GPIO that must keep its level while asleep calls `gpio_sleep_sel_dis()` (relays, keypad). A relay holds a
       `NO_LIGHT_SLEEP` lock while energized.
     - Buttons use `enable_power_save`; the keypad uses `panel_matrix.c`, because `button_matrix` of `espressif/button`
       has no power save. A button driver without it keeps the 5 ms scan running and prevents light sleep.
     - The status LED PWM runs from RC_FAST (`CONFIG_LEDC_TIMER_FREQ_HZ=500`) with `LEDC_SLEEP_MODE_KEEP_ALIVE`.
     - ESP32-C3: `CONFIG_USJ_NO_AUTO_LS_ON_CONNECTION=y`. ESP32: the panel stays awake for 10 min after boot for the
       UART console; later UART input wakes it but the first bytes are lost.
     - `doorbell_txn_run()` keeps the radio awake while waiting for an ACK.
  9. `CONFIG_LWIP_IPV6=n` (default `y`): the system is IPv4 only; saves about 15 KB of the 1 MB factory partition.

---

## 8. Finalized Security & Product Scope Decisions (ADR Summary)

Finalized product-level and security-scope architecture decisions:

1. **Setup Portal Wi-Fi Security (WPA3-SAE):**
   - `Doorbell-Setup` SoftAP uses **`WIFI_AUTH_WPA3_PSK` (SAE with `pmf_cfg.required = true`)** as in the canonical
     ESP-IDF v6.1 SoftAP example, neutralizing offline brute-force attacks against the 8-digit numeric admin code.
2. **Zero-Code Button Pairing Flow (Accepted Operational Scope):**
   - The manual's zero-code pairing workflow (`* <admin_code> * 1 * <apt_no> #` + physical button hold on the module at
     the panel + `X25519` + `HKDF-SHA256` + 1.5 s multi-module collision abort) is retained to keep manufacturing and
     field installation simple. The 30-second unauthenticated discovery window is recorded as an accepted operational
     risk mitigated by physical installer presence and the collision check.
3. **`OPEN_DOOR` Reboot Replay & Freshness Protection (`panel_boot_id` + Challenge Nonce):**
   - The panel generates a random 32-bit `panel_boot_id` at every boot. If an `OPEN_DOOR_REQ` arrives with a stale
     `panel_boot_id` or requires freshness verification, the panel responds with `OPEN_DOOR_ACK (STATUS_CHALLENGE)`
     carrying `(panel_boot_id, challenge_nonce_64bit)` valid for `2000 ms`, and the apartment module transparently
     re-sends `OPEN_DOOR_REQ` echoing the challenge within the same button press (`docs/protocol.md` §3.1). This
     eliminates both post-reboot replay and withheld-packet replay with zero NVS wear.
4. **Two-Device Hardware Scope & Unique Factory Codes (Accepted Physical Scope):**
   - The two-device hardware architecture (door relay and hidden factory-reset button on the panel, no
     third indoor relay controller or tamper switch GPIO) is fixed and recorded as an accepted physical enclosure
     boundary. Factory user and admin codes printed on each panel's label MUST be generated randomly per device during
     initial factory provisioning (never a shared static code across devices).
5. **Offline Operation, No OTA, Unencrypted vs Hardened Profiles (Accepted Architectural Scope):**
   - **Production profile:** in accordance with [ADR 0013](docs/adr/0013-offline-operation-no-ota.md) (offline system, no OTA, UART re-flash), Release-mode Flash
     Encryption, NVS Encryption, and Secure Boot v2 remain disabled (ESP-IDF defaults).
   - **Burn profile:** [ADR 0015](docs/adr/0015-production-security-hardening.md) (Accepted): Secure Boot
     v2 (RSA), release-mode flash encryption and NVS encryption, **no field updates**; no stored signing key (each Burn
     build signs with a one-time key and destroys it). The Production profile stays unhardened for bench testing of
     the release build and for re-flashable installations.
6. **Shared 4-Digit User Code & Lockout Policy (Accepted Product Scope):**
   - The single building-wide 4-digit user code, reset-on-success lockout behavior, and shared `*`-prefix
     keypad lockout counter are intentionally retained to preserve the exact end-user behavior specified in
     [kullanim-kilavuzu.md](kullanim-kilavuzu.md).
7. **No Panel Backup / Restore (Accepted Product Scope):**
   - The panel holds the only copy of the pairing database (apartment registrations and per-module keys). No backup,
     export, or restore mechanism will be implemented. If the panel is replaced or its NVS is lost, every apartment
     module must be reset and re-paired.
8. **Out of Project Scope:**
   - **Building Wi-Fi credential rotation:** No credential-push mechanism. If the building AP SSID/passphrase
     changes, either keep the old SSID/passphrase on the new AP or reset and re-pair every module
     ([kullanim-kilavuzu.md](kullanim-kilavuzu.md) §3.3).
   - **Event log / time source:** No persistent audit log and no real-time clock or SNTP; events are reported
     only on the panel serial monitor.
   - **Visitor UX / accessibility:** No audible feedback (no buzzer hardware), no ring rate limiting, and no
     do-not-disturb mode on apartment modules.
   - **Regulatory compliance:** CRA, RED Delegated Act / EN 18031, ETSI EN 303 645 and related radio/EMC/safety
     assessments are outside the scope of this project.

## graphify

This project has a knowledge graph at graphify-out/ with god nodes, community structure, and cross-file relationships.

When the user types `/graphify`, use the installed graphify skill or instructions before doing anything else.

Rules:

- When graphify-out/graph.json exists, run `graphify query "<question>"` before your first grep, search or source-file read for a codebase question, and put this rule in every subagent prompt that explores code. Read raw files only for lines the graph or an earlier read already located. Use `graphify path "<A>" "<B>"` for relationships and `graphify explain "<concept>"` for focused concepts. These return a scoped subgraph, usually much smaller than GRAPH_REPORT.md or raw grep output.
- Dirty graphify-out/ files are expected after hooks or incremental updates; dirty graph files are not a reason to skip graphify. Only skip graphify if the task is about stale or incorrect graph output, or the user explicitly says not to use it.
- If graphify-out/wiki/index.md exists, use it for broad navigation instead of raw source browsing.
- Read graphify-out/GRAPH_REPORT.md only for broad architecture review or when query/path/explain do not surface enough context.
- After modifying code, run `graphify update .` to keep the graph current (AST-only, no API cost).
- A committed graphify-out/graph.json is rewritten whole on every build, so a large diff to it in a pull request is expected. Do not flag it as churn or suggest skipping the graph rebuild or its hooks.
