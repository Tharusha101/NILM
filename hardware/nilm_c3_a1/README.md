# NILM C3 carrier · A1

19 December 2026 · **Low-voltage bench prototype. Hold fabrication until fit and analog review.** The circuit and layout were drawn from scratch. No board has been built, powered, calibrated or installed.

Open [NILM_C3_A1.kicad_pro](NILM_C3_A1.kicad_pro) in KiCad 10 with the standard footprint and 3D libraries installed. Keep the project-local symbol library and both library tables alongside the schematic and board. The [review PDF](output/pdf/NILM_C3_A1_review.pdf) includes the 1:1 socket check, enlarged placement, assembly list and schematic. [BOM](output/BOM.csv) · [3D view](output/carrier.png) · [STEP](output/NILM_C3_A1.step). The plug-in SuperMini and cable are separate. The STEP model contains the populated carrier and sockets only.

## Assembly assumptions to check first

- 34.0 × 23.5 mm outline, 1.25 mm corner radii, 1.6 mm nominal thickness, two copper layers. Top-side parts, bottom ground plane with two short signal paths. Board rules use 0.20 mm track clearance. Routed widths are 0.24–0.40 mm. Vias use 0.65 mm lands and 0.30 mm drills. No mounting holes or retention hardware. Verify these choices with the board house.
- Orient the USB connector at the arrowed edge. J1 and J2 are vertical female 1×8 sockets at 2.54 mm pitch, 15.24 mm between row centers. Socket drills are 1.00 mm. Check actual part drawings, plating allowance, pin fit, insertion depth, module overhang and clearance above U2. Fit the ADC and passives before the sockets. Confirm the antenna position relative to the two-layer copper keepout. RF performance is untested.
- Print page 1 of the review PDF at actual size. Confirm its 50 mm bar with a ruler, then compare all 16 holes and the pin order to the unpowered module. These are [documented third-party SuperMini dimensions and pin positions](https://deepbluembedded.com/esp32-c3-pinout-super-mini-datasheet-schematic/), pending confirmation on the user's board.
- J3 uses the footprint for a vertical [JST PH 2-position header](https://www.jst-mfg.com/product/pdf/eng/ePH.pdf). Verify plug polarity against the square pin 1. It accepts a verified isolated, low-impedance AC **voltage** stimulus. J3 pin 2 is shared circuit ground. The PCB provides no galvanic isolation, surge protection, CT burden or hazardous-voltage interface. No mains, current-output CT or unidentified sensor connection.

|Top view, USB up|Pins in order from the top|
|---|---|
|J1 left|IO5 MISO, IO6 MOSI, IO7 chip select, IO8, IO9, IO10, IO20, IO21|
|J2 right|5V unused, GND, 3V3, IO4 SCK, IO3, IO2, IO1, IO0|
|J3|1 AC signal, 2 return|

## Electrical intent

The [MCP6002](https://www.microchip.com/en-us/product/mcp6002) buffers a half-supply reference on U1A. U1B has gain 2.43 about that point. C4 blocks DC, R4 and C5 shape the input, R5 provides bias and R8/C6 isolate the ADC sampling input. The [MCP3202](https://www.microchip.com/content/dam/mchp/documents/APID/ProductDocuments/DataSheets/21034F.pdf) uses VANA as reference, CH0 for acquisition and CH1 tied to ground. Keep the [firmware](../../firmware/nilm_monitor/NILM_Monitor/config.h) at 4 kS/s. Its nominal 13.18 A/V coefficient is historical. No firmware edits were made for this board.

The [linear ngspice deck](analog.cir) assumes a single 10 Hz pole and 100,000 DC gain per op-amp, an ideal source and rails, and no ADC input current. Its 1 V AC stimulus normalizes transfer gain. It is not a proposed physical test level. Results with ngspice 46 include 1.64994 V idle CH0, 2.27310 V/V at 50 Hz and 2.11576 V/V at 650 Hz. [80-point sweep](output/ac_response.csv). An assumed 30 A / 1 V CT gives about 13.20 A/V at 50 Hz. The exact CT, loading, offset, component tolerances, capacitor DC bias, sampling kickback, clipping and alias response remain unverified.

**Limitations** The calculated 13th harmonic is about 6.9% lower relative to 50 Hz. At 2 kHz the attenuation is only 3.94 dB. Use band-limited stimuli. Check harmonic errors and aliasing with an independent reference before interpreting classifier scores. A lower-power design or a different gain/filter will require repeat measurements and matched ML validation. This is a current-only bench carrier. No active-energy, full service-current or self-powered operation claim.

## First bench session

1. Review the [safety restrictions](../../docs/hardware/SAFETY_RISKS.md). Inspect the unpowered assembly for orientation, solder bridges, continuity and rail shorts. Leave J3 disconnected. Use only the SuperMini USB port for power. The board has no second supply, battery or harvester.
2. With R1 fitted, check TP1 (3V3), TP2 (analog rail), TP3 (ground), TP4 (buffered midpoint) and TP5 (CH0 near midpoint). Measure total input with a suitable USB instrument. A low-burden series meter in place of R1 reads only the analog supply branch. Power down before changing the link. Never drive SPI into an unpowered ADC. Keep the analog rail powered and account for any meter voltage drop. Restore R1 for normal operation.
3. In an approved isolated low-voltage fixture, start with 100 mV RMS at 50 Hz on J3. Limit the input to ±0.55 V peak, including transients. Check approximately 227 mV RMS on TP5 around half-supply. Verify sampling, noise, overload and transfer from 50 to 650 Hz before any sensor substitution. The input limit leaves no basis for a 30 A installation rating.
4. Follow [T19 power demand](../../docs/hardware/POWER_FEASIBILITY.md). Record analog-only and whole-board measurements separately. Revisit the harvesting core, storage and enclosure after T19 and T20.

## Recheck

Run `python hardware/nilm_c3_a1/check_design.py` from the repository root. It uses KiCad CLI on PATH or the local Windows KiCad 10 installation. Supply `--cli PATH` to override. It runs ERC, DRC with schematic parity and zone refill, checks named nets, pin assignments, disconnected pins and component values, then evaluates the ideal transfer function.

KiCad 10.0.6 reports [ERC](output/erc.txt) and [DRC](output/drc.txt) with zero violations, unconnected pads or schematic mismatches on the saved design. A separate geometry readback checked 71 pads, socket spacing and drills, the keepout and ground fill. These are CAD checks. Physical dimensions, sourcing, safety, measurement fidelity and manufacturability need independent review. No Gerber release or purchase has been authorized.
