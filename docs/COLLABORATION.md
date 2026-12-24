# Working together

Keep acquisition/hardware work and software experiments independently runnable.
Use the agreed capture interface as the connection between them.

## First checkout

```sh
git clone https://github.com/Tharusha101/NILM.git
cd NILM
```

The repository is readable publicly. Pushing a branch requires repository write
access; otherwise use a fork and pull request. This handoff does not grant
collaborator permissions or invite anyone automatically.

## Hardware branch

```sh
git switch main
git pull --ff-only
git switch -c hardware/esp32-acquisition
```

Put firmware under `firmware/esp32/` and schematic, pinout and calibration notes
under `hardware/`. These paths are suggestions for the next implementation;
no board configuration is supplied yet. Record compiler/tool and library
versions so the other student can reproduce the build.

## Software branch

```sh
git switch main
git pull --ff-only
git switch -c software/recorded-event-evaluation
```

Model work lives in `ml/`, PC tools in `tools/`, recordings in `data/local/` (see `docs/README.md`).
`kettle_validation_lab/` is historical. The next software task is
ground-truth matching and reports on real captures. Agree the final application
layout separately instead of making it depend on the experimental lab.

## Share a change

Stage the specific files you changed, review `git diff --cached`, commit, then
push the current branch:

```sh
git status
git diff --cached
git commit -m "Describe the completed change"
git push -u origin HEAD
```

Open a pull request on GitHub and explain what changed, the inputs/outputs and
how it was tested. Include a build result for firmware or the lab test result
for Python changes. Resolve interface changes together before merging.

Run software checks from `kettle_validation_lab/`:

```sh
python run_lab.py validate
python run_lab.py demo
python -m unittest discover -s tests -v
```

## Keep results reproducible

- Preserve raw recordings and the original 100-event fixture. Add reviewed or
  converted copies under separate paths; never clean source measurements in place.
- Give new capture files unique session names and include metadata/labels. Agree
  storage for large waveform recordings before committing them to Git history.
- Keep `.venv`, caches, firmware build output and credentials out of commits;
  the root `.gitignore` covers common local artifacts.
- Record firmware, calibration and feature-definition versions with every capture.
- The lab reports are tracked as a snapshot. Regenerate and commit changes when
  the underlying behavior/findings change; avoid unrelated timing-only churn.
- Do not report synthetic detector success as hardware performance or train a
  multiclass appliance model using the kettle-only fixture.
