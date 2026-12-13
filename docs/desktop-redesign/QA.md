# Reproducible desktop QA

Date: 2026-10-13. Host: Windows 11, Python 3.13.9, repository virtual environment, PySide6. All app data for automated runs used repository-local temporary directories. No public release was created or deployed.

| Gate | Result | Scope |
|---|---|---|
| Full desktop regression | 232 passed, 73 skipped | Platform-specific skips retained; localhost test allowed outside socket sandbox |
| Ruff | Pass | Desktop and all three added QA scripts |
| Source desktop-page smoke | Exit 0 | Every Hub page, repeated chart updates/lifetime checks |
| Actual RotaApp source startup/exit | Exit 0 | First-run onboarding; no speech model/microphone/provider used |
| Real Qt renders | 36 PNGs | Synthetic history, isolated dictionary/snippets, provider keys removed from render environment |
| Windows PyInstaller build | Pass | `rota-ai.spec`, project virtual environment; existing PySide6/ICU safeguards retained |
| Final EXE module/source comparison | Pass, 104 modules match, zero mismatches | Recursive Python bytecode/constants comparison, ignoring build filenames/line metadata |
| Final Windows EXE `--smoke-test` | Exit 0 | Actual packaged executable, hidden/offscreen, isolated APPDATA; all Hub pages |
| Installer/clean machine | Not run | No installer or public release was requested in this delivery |
| Live audio/paste/cloud and other OSs | Not run | Requires physical permissions, input, target apps and provider/platform availability |

The archive comparison uses PyInstaller's own archive readers and compiles source with `dont_inherit=True` so the verification script's future flags cannot change compared bytecode. Entry-point `app.main` lives outside the PYZ and is exercised by executable startup. Unused compatibility dialogs/seeder and unselected platform helpers are not assumed to be present.

## Commands

From the repository root in PowerShell:

```powershell
$env:QT_QPA_PLATFORM='offscreen'
$env:PYTHONPATH='desktop'
$env:APPDATA=(Resolve-Path build/redesign-appdata).Path
$env:TEMP=(Resolve-Path build/test-temp).Path
$env:TMP=$env:TEMP
.venv/Scripts/python.exe -m pytest desktop/tests --basetemp build/pytest-shipping-final --tb=short -q
python -m ruff check desktop scripts/render_desktop.py scripts/measure_desktop.py scripts/verify_desktop_archive.py
.venv/Scripts/python.exe -c "from app.desktop_smoke import run_desktop_smoke; print(run_desktop_smoke())"
.venv/Scripts/python.exe scripts/render_desktop.py build/redesign-after
.venv/Scripts/python.exe -m PyInstaller --noconfirm rota-ai.spec --distpath dist-redesign --workpath build/redesign-package-venv
.venv/Scripts/python.exe scripts/verify_desktop_archive.py dist-redesign/RotaAI/RotaAI.exe
$smokeProcess=Start-Process -FilePath (Join-Path (Get-Location) 'dist-redesign/RotaAI/RotaAI.exe') -ArgumentList '--smoke-test' -PassThru -WindowStyle Hidden
if (-not $smokeProcess.WaitForExit(60000)) { throw 'Packaged smoke timeout' }
if ($smokeProcess.ExitCode -ne 0) { throw 'Packaged smoke failed' }
```

Create the temporary directories first for a fresh checkout. `measure_desktop.py` requires `ROTA_MEASURE_OUTPUT` to name its JSON output and an empty isolated APPDATA; its scope is first-run setup, deliberately not a model-loaded production idle benchmark. GUI scripts must run with the repository virtual environment. The global Python used for lint tooling is not the build/runtime environment.

Existing CI automatically discovers the added desktop regressions; release smoke now navigates all Hub pages. No hosted CI run is claimed: these are local checks. Existing clean-runner installed-app and macOS release smoke gates remain in the workflow for the eventual release.

## Manual release sign-off

Use the matrix in [AUDIT.md](AUDIT.md). Record actual p50/p95 activation, transcription and insertion timings from the existing latency tracker, cold OS startup/model load, model-loaded idle and recording CPU/RSS, long recordings, cancelled/failed network requests, missing input, changed/closed/secure target fields, clipboard consumption, sleep/wake, display changes, screen reader, high contrast and real platform permissions. Do not equate source or offscreen smoke with installed/live dictation verification.
