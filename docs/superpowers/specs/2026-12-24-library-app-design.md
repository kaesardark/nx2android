# Library app: design

Approved by the owner in chat on 2026-12-24 ("всё так, начинай").

## Intent

One Windows app that turns the owner's own Switch games into Android apps with few choices: point it once at the game folders, `prod.keys` and the firmware, choose the
device, click Build. The app picks the driver and the settings. Games that are not in nx2android's list can be tried, and a try that works is kept.

First games: The Wolf Among Us Remastered, Dispatch. Devices: AYN Odin 2 Portal, Retroid Pocket 6, Lenovo Y700 gen 3 and gen 5, OnePlus 15 and 15T,
Samsung Galaxy S26 (Exynos or Snapdragon, by region), Samsung Galaxy Z Fold8.

## Approaches

1. **Extend nx2android's app (chosen).** The engine, the port pipeline and the Windows bundle exist; what is missing is a layer over them.
2. A new app that calls the released nx2android. Two apps to update, and the same pipeline limits (one game in a folder, provisional profiles in the build folder).
3. Only a script. No library, nothing to look at.

## Behaviour

- **Library.** Game folders are scanned with their subfolders. Base game, updates and DLC of one title are one game, wherever the files lie. Each game has a status:
  `ready` (the profile is playable), `partial` (wip or boots), `mine` (the owner marked it as working), `try` (no profile, an iOS one or an experimental one),
  `failed` (the last try failed, with its reason) and `blocked` (the last try met a limit no retry gets past: 32-bit, a Vulkan game).
- **Device.** Chosen from the catalogue or detected over adb. The connected GPU wins over the catalogue: a Galaxy S26 has either of two.
- **Driver.** The owner's rule (2026-12-24): the newest MrPurple Turnip for Snapdragon 8 Gen 2 and Gen 3 (Adreno 740, 750), the newest StevenMXZ Turnip for the 8 Elite chips
  (Adreno 830, 840). Another Adreno follows the game's profile; a GPU that is not an Adreno keeps its own driver. The newest release is looked up at each build, and its file must match
  the SHA-256 GitHub gives; without an answer the last one used serves, else the one pinned in the app. A driver the game's page names for the same GPU is shown beside it, and any other
  can be chosen.
- **Settings.** The profile's own values win. A device preset only fills what the profile leaves open, and is shown as a starting guess.
- **Mods.** Found in the game's folder and offered as unticked boxes. One that replaces the game's executable cannot be ticked and says why. RAR and 7z archives are named, not read.
- **Build.** Runs in `<game root>/_nx2android/<title ID>/` on hard links, so the game folders stay clean and hold no copies.
- **A game outside the list.** After a try the owner marks it: works, has problems, does not start. The first two keep its provisional profile in the player's folder, which
  app updates do not touch, and the next build starts from it. The last two offer a report `.zip`: logs, the survey and the profile; never keys or game files.
- **Languages.** The library speaks Russian or English, by the system's language. The older tabs stay as they are.

## Limits

- An unlisted game may need work on its profile or the core, one game at a time. The app does not promise that it runs.
- A game's name is known only from a profile; otherwise the folder's or file's name is shown.
- Keys, firmware and games stay on the PC. The repository gets none of them.

## Left to the builder

File layout, table contents, wording.
