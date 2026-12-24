# Hardware decision record · 18 December 2026

**Build B first on a supervised isolated bench.** Keep A for side-by-side comparison and firmware compatibility. Defer commercial C until paired reference results and volume quotes. This is a specification for qualified review, not a wiring guide. No mains-connected PCB, safety rating, verified BOM or approved installation exists.

```mermaid
flowchart LR
 subgraph External["Qualified, separately reviewed sensing boundary"]
 C[Rated voltage-output split CT]
 V[Approved isolated AC voltage transducer]
 P[Certified isolated supply]
 end
 C --> I[Input protection and matched anti-alias response]
 V --> I
 I --> D[ADS131M02 dual simultaneous ADC]
 P --> L[Low-voltage regulation and brownout monitor]
 L --> D
 L --> M[ESP32-C3 module]
 D -->|DRDY plus SPI| M
 M --> R[Sequence and gap ledger]
 R --> W[Calibrated VI to W and Wh]
 R --> N[Versioned 4 kHz current adapter to v4]
 M --> F[Bounded persistent summaries]
 M --> U[Local authenticated UI]
 R --> T[Isolated lab recorder]
 X[Independent calibrated analyzer] --> T
```

## Range calculation

The reported 30 A / 1 V sensor and 13.18 A/V ADC scale imply an effective chain gain near 30/13.18 = 2.28 if the CT nameplate refers to RMS. Hardware/README.md has no proof of the circuit. With midpoint 1.65 V and ideal swing, peak ≈21.75 A and sine RMS ≈15.38 A. At crest factor 3 the ideal ceiling is only 7.25 A. Bias, CT saturation, op-amp headroom, reference variation and distortion can lower it. Rail counters cannot diagnose prior analogue saturation. The reported clipping point is plausible, unmeasured here. Existing chain is unsuitable for a general whole-house claim.

Choose ranges only after a professional service survey. For a proposed 30 A service variant evaluate a rated 50 or 60 A voltage-output CT and for a larger service assess 100 A or a different SKU. Single phase only. At 60 A and crest 3, peak 180 A. An example 60 A / .333 V sensor would produce .999 V peak at that crest if linear. A ±1.2 V design input leaves ~17% of peak rail unused, insufficient for large extra tolerances. Budget ≤.90 V worst expected peak after conditioning using verified differential limits and common mode. For a 100 A/.333 V CT at 60 A, crest 3 gives .599 V, while .1 A produces just .333 mV RMS. More headroom costs low-end resolution. Qualify the actual variant and transient linearity before freezing it.

Candidate [Accu-CT ACTL-0750 family](https://ctlsys.com/support/accu-ct-actl-0750-split-core-ct/) lists .333 Vac, standard ±.75% and ±.50° over 1–120% rated, order 50 Hz option. Check exact part, safety category, aperture, accuracy grade, lead and price. A 100 A unit has no such guarantee at .1 A. [Local SCT-013 listing](https://alphatronic.lk/product/sct-013-split-core-ac-current-transformer/) distinguishes 30/50 A 1 V versions from 100 A 50 mA. Do not interchange. Only accept documented integral burden, protected output and approved isolation for this design. A current-output CT risks hazardous open-secondary voltage. No plug-compatible substitution.

## Interface and verification contract

|Boundary|Proposed requirement|Evidence needed|
|---|---|---|
|CT and voltage accessory|Separate approved insulated assemblies with data on ratio, phase, distortion, temperature, overvoltage category, maximum working voltages, lead security and allowed disconnection. No accessible mains on controller.|Certificates tied to exact assembly, mechanical and fault review plus phase sweeps. An ordinary AC adapter's voltage may vary with load.|
|Analogue|Matched gain/phase, differential drive and anti-alias network. Target 50–650 Hz response after calibration within ±1%, characterize to first alias bands and RF. Verify reference, ADC settling, bias, input limits and rail margins.|SPICE on as-built values then measured transfer, dark noise, two-tone and overload recovery. GBW alone is insufficient.|
|Converter|Shared clock, DRDY sequence, SPI with CRC and loss counters. Start 4 kS/s/channel. At 5 × 24 bits × 4k, planning payload 480 kb/s with status/padding/CRC. Verify actual frame, clock, pins and DMA against selected board. No pin reuse assumed.|Logic analyzer histogram with USB and Wi-Fi loads, noise-free code spread, SINAD, effective bits = (SINAD dB −1.76)/6.02 for full-scale sine.|
|Time and storage|Monotonic sample counter plus UTC anchors and uncertainty. 24-bit paired raw 24 kB/s or 2.074 GB/day at 4 kHz. 1.2 s × 2 × 4-byte buffers need 38.4 kB. Keep raw only by consent on a lab host.|Overflow tests, lost-page recovery, write endurance, flash and power audit. 8 kHz doubles transport and buffering.|
|Power and PCB|Externally certified supply. Review transient current during RF, brownout, heat rise, creepage/clearance and separation of RF, SPI and low-level analogue returns. Qualified engineer selects PCB materials and insulation geometry from actual environment.|Power cycling and blocked-vent thermal test, worst fault energy and radio immunity.|
|Mechanical|Touch-safe fire-resistant enclosure appropriate to location. Keyed incompatible ports, permanent CT range marking, retention, strain relief, tamper and service labels, protected test pads on safe side.|Review tool access, cable pull, ingress, incorrect accessory, assembly fixture and servicing.|
|Data|Channel units, gain/phase calibration ID, waveform revision, clock quality, polarity, range, per-block flags. Preserve legacy model only on validated adapter.|Run old and new transfer response comparison before sharing features or labels.|

## Release checklist

- [ ] Signed schematic, part numbers, serialised sensors, certified supply and hazardous-energy boundary.
- [ ] Verify overrange margin, filter response, noise, equivalent resolution and phase over temperature and lots.
- [ ] Matched voltage and current timestamp, harmonic phase and independent Wh agreement per [calibration](CALIBRATION_PLAN.md).
- [ ] No unreported dropped samples, flash corruption or unsafe heat under fault and radio stress.
- [ ] Complete [risks](SAFETY_RISKS.md), [certification matrix](../compliance/CERTIFICATION_MATRIX.csv), factory fixture and service review before supervised pilot.
