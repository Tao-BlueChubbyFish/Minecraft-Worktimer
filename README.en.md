# MC WorkTimer · a Minecraft-style always-on-top work timer

> Languages: [中文](README.md) · English

> **Flowers of Time** —— time is drawn as a meadow: every tick grows the grass and blooms a flower.
> Current version **v2.0.2** (patch: copy today's summary, faster drizzle, clearer hints).

A small Minecraft-style wooden sign that sits in the corner of your desktop: frameless, always on top,
draggable. Record your start time once a day and it keeps you posted on how long until you can leave —
and when the clock hits quitting time, a plank pops up to ask whether you're heading home.

![style](https://img.shields.io/badge/style-Minecraft%20pixel%20art-7da04b) ![platform](https://img.shields.io/badge/platform-Windows%2010%2F11-1b1b1b) ![gui](https://img.shields.io/badge/GUI-PySide6-4f7d2f)

![Running](assets/en/preview.png)

---

## Download

| Source | Link |
| --- | --- |
| **GitHub Releases** | [Releases](../../releases) |
| Lanzou Cloud (China) | https://wwbpm.lanzoue.com/i7aFi4k4wrqj　code `h5n0` |

Unzip anywhere (e.g. `D:\Tools\`) and run the exe inside. **No Python required.**

```
MCWorkTimer\
├─ MCWorkTimer_v2.0.2.exe   the app
├─ config.json            settings (created on first run)
└─ data.json              your work records (created on first run)
```

**Keep the three files together.** Move the exe alone and the app will start a fresh, empty
record next to it. Want a desktop shortcut? Right-click the exe → Send to → Desktop (create shortcut).

---

## What it looks like

```
┌──────────────────────────────────────┐
│ 🟩 grass  last stretch   ⤓  ⚙       │  ← grass strip: icon + time-of-day greeting + tray / menu
│             until 18:00              │
│           02 hours 40 min            │  ← 5×7 dot-matrix digits
├──────────────────────────────────────┤
│ ░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░░ │  ← sky: clouds, sun, birds, rain and snow
│ ▓▓▓▓▓▓▓▓(⚑)▓▓▓▓▓▓(●)▒▒▒▒▒▒▒▒▒▒▒▒▒ │  ← flowers (⚑ lunch flag) (●) sod roll / bare dirt
│ ████████████████████████████████████ │  ← grass + dirt cross-section
├──────────────────────────────────────┤
│          Hold steady, one more        │  ← daily quote
└──────────────────────────────────────┘
```

The progress bar isn't a plain fill — it's a **meadow being tilled from left to right**: grass and
flowers on the left, still-packed dark soil on the right, with a roll of sod sitting on the frontier.
The sky follows your workday: bright when you start, sunset around quitting time, stars if you stay late.

**Four sizes** (right-click ▸ Window Size, remembered across restarts):

| Tier | Size | Content |
| --- | --- | --- |
| Mini | 432×72 | **Just the bar** — least intrusive |
| Small | 336×112 | Status text + big digits + bar |
| Standard | 432×206 | Everything (default) |
| Large | 648×309 | Same layout, 1.5× |

**Five states, switched automatically**:

| State | Main panel shows |
| --- | --- |
| Before start | Time until you start |
| Working | Time until you leave |
| Lunch break | **On break** (meadow dims, flowers close into buds) |
| After hours | **Overtime today: NN min** |
| Weekend | **Day off** |

---

## Controls

| Action | Result |
| --- | --- |
| Drag with left button | Move the window; position is remembered, snaps back if dragged off-screen |
| **Right-click** | Click-through mode: semi-transparent and mouse passes to the window below, restores after 3 s |
| Double-click | Empty area: fix today's start time. Grass area: poke the flowers |
| Top-right **⤓** | Minimize to tray, keeps counting |
| Top-right **⚙** | Open the menu |

Menu: Work Hours · Call It a Day · Reset Today · Work Stats (today / this week / accumulated overtime) ·
Window Size · Appearance · System (click-through / edge snap / language / autostart / open data & backup folders) · About · Quit.

**Chinese and English are switchable at runtime** (System ▸ Language). English quotes are a separate
set of lines written for English, not literal translations.

---

## When the day ends

![Quitting time](assets/en/preview_plank.png)

First a firework: a rocket climbs out of the meadow and bursts above the bar, kicking up a few blocks
of dirt on the way. 2.6 seconds later a wooden plank appears with a random line — "That's it", "Heading
out", "Done for today".

* Hover it and the outline lights up, with a blinking arrow on the right.
* Pause 0.7 s (or click) and it becomes "Staying late?", revealing **Go home** / **A bit more**.
* No answer for 25 s and the options pop up on their own, so you can't miss it.

**Go home** triggers a 5-second celebration (two rockets, 44 pieces of confetti), and minutes after
quitting time stop counting as overtime. **A bit more** switches to overtime mode and the sky keeps
darkening. Picked wrong? Fix it from the right-click menu. The choice is saved per day — it won't
ask again after a restart.

---

## Time rules

* **Quitting time is set directly**, not computed as "start + 8 hours". If you show up at 10:00 you
  simply work one hour less; your leaving time doesn't slide to 19:00.
* Effective hours = start → end span, minus whatever falls inside the lunch break. Changing the
  break length won't make the progress bar jump.
* Start time, end time, lunch start, lunch length and working weekdays are all editable in
  **Work Hours**.
* **Flexible arrival**: come in later and the quitting time shifts by the same amount.
* Weekends are off. No holiday calendar.
* Accumulated overtime = sum of past daily results + today's running total. It doesn't reset on its
  own.

---

## Extras

**Daily quote** — one fixed line under the bar, picked by **date**: the same all day, new one after
midnight. 510 built-in lines, fully offline. Replace them with your own via `ui.quotes` in `config.json`.

**Weather** — clouds and falling particles are handled separately; each season has its own sky and
grass palette, winter brings snow and a dusting on the header. Optionally enter a place name to follow
local conditions (English or pinyin works best); otherwise it's seeded by date.

**Small touches** — time-of-day greetings, milestones at 25 / 75 / 90 %, a flock of birds passing by,
the moon, and the end-of-day plank. Every one of them can be turned off; with all of them off the
window is pixel-identical to the previous version.

---

## Run from source

```bat
:: Double-click 启动.bat (installs deps, launches without a console)
:: Or manually:
python -m pip install -r requirements.txt
pythonw main.py
```

See [实现说明.md](docs/实现说明.md) for how the rendering works and how the code is layered.
Before changing code, read [AGENTS.md](AGENTS.md).

> The Python build and the exe build keep separate `data.json` files. Pick one and stick with it,
> or your records will split in two.

---

## License

Code is free to modify for personal use.

Interface style is a tribute to Minecraft. This is an unofficial project, not affiliated with
Mojang Studios or Microsoft, and not for commercial use. Minecraft and related names and assets
belong to their respective owners.
