# CS Overlay

Independent Windows x64 process. It can run alone or alongside Game Copilot. Uses Python 3.11+ with tkinter and Git for Windows. No FRCS, microphone, cloud connection or game injection is required for the HUD. The launcher contacts GitHub for updates.

## Install once

Paste into PowerShell. This creates a dedicated checkout and a CS Overlay desktop shortcut that updates from practice/game-overlay. It leaves the original Game Copilot installation alone.

```powershell
$d = Join-Path $env:LOCALAPPDATA CSOverlay
git clone --single-branch -b practice/game-overlay https://github.com/dhakhovsky/cs.git $d
if ($LASTEXITCODE -eq 0) { py -3 "$d\overlay_launch.py" --install }
```

Launch CS separately. Use windowed or borderless fullscreen. Exclusive fullscreen may hide external windows. If the HUD is missing, first check windowed mode. The panel starts visible when CS has focus. F6 hides it and suspends sampling. F10 moves it between corners. F9 exits while CS is focused and also exits Game Copilot if both are running. These keys still reach the game. Close the overlay console to stop just this tool.

## Read the panel

- Input only shows pressed keys and recent relative mouse and wheel direction. A/D match is the fraction of single-strafe horizontal mouse samples paired left with A or right with D over two seconds. It includes ground movement. At least 12 samples are needed. Green starts at 90 percent. Amber invites review. These display choices are not official KZ sync grades.
- For speed data begin a fresh POV demo in CS after launching the overlay, for example `record gc_hud01`. Use a unique name to avoid replacing old demos. Stop the recording independently with `stop`. See GAME_COPILOT.md for assumptions. If Windows locks the file or the game buffers writes, live results can be missing or delayed.
- Speed is sampled horizontal units per second. Air change compares landing with takeoff. Green means a gain and coral means loss. Ground before is the sampled gap before takeoff. Chains group detected jumps with gaps up to 120 ms. The last eight hop bars run oldest to newest, scaled to the largest absolute change. Peak and best chain last for this process. Hiding the HUD or leaving CS clears current inputs and recent hops.
- Input / ideal compares mean requested movement angle relative to travel against the model's one-command speed optimum. It is not mouse rotation. A consistent error over two degrees is amber. Advice also requires predicted headroom above 0.1 UPS per command. The model excludes mismatched motion. Values expire after two seconds without fresh demo data.
- Optional environment settings before launch are CS_HUD_CORNER (top-right, bottom-right, bottom-left, top-left), CS_HUD_SCALE (0.6 to 2) and CS_HUD_ALPHA (0.25 to 1). Defaults are top-right, 1 and 0.88.

Run `py -3 -m unittest test_overlay` for display logic checks. On Windows verify F6, F10, Alt-Tab, mouse click-through and placement on the game monitor.
