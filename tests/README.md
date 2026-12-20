# Testing Guide — Character Setup Wizard (`setup_wizard`)

Tests are organized into a 3-tier `pytest` suite plus performance benchmarks.
All runs are strictly read-only against `chars/`.

## 1. Pure-Python Unit & Contract Tests (No Blender, <1s, runs in CI)
```powershell
pytest tests/unit tests/test_addon_updater_versions.py -v
```
Covers:
- `setup_wizard.api` registries, built-in immutability, atomic extension unload
- Local extension pack loader (`manifest.json` + declarative JSONs + error isolation)
- `SetupPipeline` ordering & fail-fast errors
- `UnifiedModelImporter` format resolution & AppleDouble filtering
- Isolated worker extension/`RigConfig`/`UserConfigStore` propagation
- Unified `parse_material_json`, `MaterialClassifier`, `TextureResolverEngine`, 5-layer protected defaults (`locked=True`)
- `HumanoidRigPipeline`, analytical finger curl, face-rig sharing matrix
- Global Settings dialog mapping, legacy `.blend` key compat, compositor mode resolver
- AST architecture guards (no top-level `bpy` in pure packages; no global `bpy.data.*` sweeps)

## 2. Synthetic Headless Blender Tests (No `chars/` needed)
```powershell
pytest tests/blender_synthetic -v --blender-version 4.5
pytest tests/blender_synthetic -v --blender-version 5.2
pytest tests/blender_synthetic -v --blender-version 5.3
pytest tests/blender_synthetic -v --blender-version goo-4.4
```
Covers addon lifecycle (`register -> unregister -> re-register`), worker extension/config loading, per-character node-group isolation & locked defaults, unified `RigConfig` + perf helpers, and Global Settings button placement + dynamic game selector.

## 3. End-to-End Integration Matrix (Requires local `chars/`)
```powershell
pytest tests/blender_integration -v -m blender_integration --blender-version 5.2
pytest tests/blender_integration -v -k genshin --blender-version 5.2
```
Automatically skips any game missing local fixtures under `chars/`.

## 4. Performance Benchmarks
```powershell
pytest tests/benchmarks/bench_rigging.py -v -s --blender-version 5.2
```

## Legacy CLI Runner (Transition Period)
```powershell
python tests/run_tests.py --suite all --game genshin -c <character>
```
