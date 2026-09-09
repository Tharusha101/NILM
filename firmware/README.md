# ESP32 acquisition firmware

For **on-board appliance predictions**, use [the C3 model test](c3_model_test/README.md)
and [its upload package](../NILM_C3_Model_Test_v0_1.zip). It includes the existing
public model; local accuracy remains unverified and external kettle accuracy was
0/89. The acquisition-only experiment below remains separate.

The supplied acquisition sketch is preserved at `../currentespcode/code`. The
user confirmed ESP32-C3 SuperMini on 2026-09-08. It has been reviewed offline;
no hardware flashing or timing verification has been performed. See
[the H3 investigation](../docs/THIRD_HARMONIC_REVIEW.md). A reproducible embedded
build still needs the exact ADC library and board/build settings.

First implement and measure acquisition, calibration and continuous recording.
Use [the hardware handoff](../docs/HARDWARE_HANDOFF.md) and
[the capture interface](../docs/CAPTURE_INTERFACE.md).

Keep experimental on-device event detection separate from final firmware.
The Python lab is an offline reference experiment, not deployable ESP32 code.
