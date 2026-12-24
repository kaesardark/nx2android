# Library app: implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** a Library tab over `porter` that finds the games, picks device, driver and mods, builds, and keeps profiles of games that are not in the list.

**Architecture:** new modules in `porter/` do the work and are reached through CLI subcommands with `--json`; `gui/library.py` draws them. `porter/pipeline.py` gets one new option.

**Tech stack:** Python 3.11+, PySide6, unittest.

**Spec:** `docs/superpowers/specs/2026-12-24-library-app-design.md`

## Global constraints

- `gui/` reaches `porter` only through `python -m porter` (tests/arch_rules.py, rule 5); every GUI action is a CLI subcommand (rule 6).
- No game IDs in core code; no keys or game files in the repository or a report.
- English in code and logs; a log line for something wrong starts with `[RED] `.
- Driver downloads are pinned by URL and SHA-256.

## Review focus

- Files of one game spread over subfolders, or several games loose in one folder: each game still gets only its own files.
- A drive without hard links (exFAT): the build falls back to the game's folder when that holds only this game, and otherwise says why it stops.
- A mod folder that holds a build's own output (`_build/.../romfs`): never offered as a mod.
- The connected device has another GPU than the chosen one: the build stops before it starts, with both names.
- A saved profile whose game got a new update: not reused, because it names other builds.

## Tasks

Each is test-first and ends in a commit.

- [x] **1. Devices and drivers.** `porter/devices.py`: `Device(id, name, gpu, models, preset)`, `DEVICES`, `by_id(id)`, `detect(model, gles)`, `gpu_name(gles) -> 'Adreno 740'`.
  `porter/drivers.py`: `Build(id, name, url, sha256, lib)`, `BUILDS`, `evidence(page_text, gpu)`, `newest(build)`, `choose(gpu, profile_driver, page_text) -> Choice(build, why, tested, note)`, `ensure(build_id) -> Path`.
  Tests: `tests/test_library_drivers.py`.
- [x] **2. Scan, staging, mods.** `porter/library.py`: `scan(roots, keys) -> [Game]`, `stage(game) -> Path`, `find_mods(home, title_id) -> [dict]`. `porter/mods.py` `load` takes a folder that is
  itself `romfs` or `exefs`. Tests: `tests/test_library.py`.
- [x] **3. The player's games.** `porter/mygames.py`: `state(tid)`, `record(tid, **kw)`, `keep_profile`, `seed_profile`, `verdict`, `report`. Tests: `tests/test_mygames.py`.
- [x] **4. CLI.** `library`, `targets`, `plan`, `build`, `verdict`, `report`; `porter port --setting NAME=VALUE`; settings `games` and `target`. Tests: `tests/test_library_cli.py`.
- [x] **5. GUI.** `gui/library.py`, `gui/i18n.py`, the tab in `gui/app.py`. Tests: `tests/test_gui_library.py`, and screenshots looked at.
- [ ] **6. Docs, the whole suite, push, draft pull request in the fork.**
