# firmware

ESP-IDF project for the ESP32 bands. One codebase, two roles (master / follower), selected at build time.

The project skeleton is created in **M1** (from ~20 Nov), once the parts arrive.

## Toolchain setup (do this before the parts arrive)

1. Install the **ESP-IDF VS Code extension** (`espressif.esp-idf-extension`).
2. Run *ESP-IDF: Configure ESP-IDF Extension* → *Express* → pick the latest **stable v5.x** release.
3. Install the **CH340C USB driver** if Windows doesn't recognise the board (Device Manager → Ports).
4. Sanity check: create the `hello_world` example from the extension, build, flash, open the monitor.

## Planned structure (M1)

```
firmware/
  main/            app entry, FreeRTOS tasks
  components/
    mpu6050/       your register-level driver
    max30102/      your register-level driver
    algorithms/    pure C, no hardware deps → also built for the host (parity tests)
  test_host/       linux-target build for parity tests in CI
```
