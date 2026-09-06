# ESP32 acquisition firmware

No embedded implementation has been supplied or flashed yet. Add the existing
acquisition project under `esp32/`, with reproducible build instructions and
the exact board/module selection, once the hardware details are confirmed.

First implement and measure acquisition, calibration and continuous recording.
Use [the hardware handoff](../docs/HARDWARE_HANDOFF.md) and
[the capture interface](../docs/CAPTURE_INTERFACE.md).

Keep experimental on-device event detection separate from final firmware.
The Python lab is an offline reference experiment, not deployable ESP32 code.
