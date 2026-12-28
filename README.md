# Life Counter

A Magic: The Gathering life counter for 2 to 4 players, made for the BOOX Picco.
It is a [dessen](https://github.com/Free-Ink/dessen) app: it runs from the SD card on
unmodified [CrossPoint](https://github.com/crosspoint-reader/crosspoint-reader) firmware.

## Install

The firmware must include dessen. CrossPoint 2.1.0 does not; the `develop` branch does
(checked at commit `82bb8a3`).

Turn on **Settings → Connectivity → Plugins** first. Afterwards the app is in **Home → Plugins**.

### With Plugin Hub

1. Start **File Transfer** on the reader, open its web page and go to Plugin Hub on the **Plugins** page.
2. Under **Custom catalogs**, add `https://raw.githubusercontent.com/thisguycodes/crosslife/catalog/catalog.json`.
3. Browse that catalog and install Life Counter. New builds show up there as updates.

Removing the app in Plugin Hub also deletes the saved game.

### By hand

Download `app.bin` and `manifest.json` from the newest
[pre-release](https://github.com/thisguycodes/crosslife/releases) and put them in
`/plugins/life-counter/` on the SD card. Every commit on `main` that passes the tests makes one.

## Use

- Tap − or + to change life by 1. Press and hold it to change life by 10.
- The box beside your total shows how much it has changed. Tap the box to start again from zero.
  It also starts again when you leave the game or the reader sleeps.
- Press and hold a life total to add commander damage from that player to the others. It is
  counted for each commander and also taken off life. Tap the panel with the crown to go back.
- Tap the d20 in the middle to roll one for every player. Tap anywhere to put the rolls away.
- Swipe right from the left edge to go back, or up from the bottom edge to go home.
- Every change to life or commander damage is saved to `life.json` beside the app. **Resume** picks the game up again.

The device can still auto-sleep during a game. Raise the sleep timeout in Settings to avoid it.

## Build

Needs `gcc-riscv64-unknown-elf`, a C++ compiler, Python 3, `libssl-dev` and `zlib1g-dev`.

    make deps   # dessen and the FreeInk SDK, at the commits CrossPoint uses
    make        # build/life-counter/
    make test

dessen is pre-release. If a CrossPoint update stops the app from opening, set the two
commits in the `Makefile` to the ones CrossPoint now uses and rebuild.
