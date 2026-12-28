# Crosslife

A Magic: The Gathering life counter for 2 to 4 players.

**Supports the BOOX Picco only.** The layout and controls are made for its screen, and no
other reader has been tried.

It is a [dessen](https://github.com/Free-Ink/dessen) app: it runs from the SD card on
unmodified [CrossPoint](https://github.com/crosspoint-reader/crosspoint-reader) firmware.

## Before you install

- The firmware must include dessen. CrossPoint 2.1.0 does not, so use a
  [nightly build](https://crosspointreader.com/insider). It is the right one if
  **Settings → Display → Home Launcher** exists.
- Turn on **Settings → Connectivity → Plugins**.

## Add it to your Plugin Hub

This repository has its own catalog, which you add once:

    https://raw.githubusercontent.com/thisguycodes/crosslife/catalog/catalog.json

1. If you do not have Plugin Hub yet, install it from **Home → Plugins** on the reader.
2. On the reader, open **Home → File Transfer** and join your Wi-Fi network.
3. On a phone or computer on the same network, open the address the reader shows.
4. Go to the **Plugins** page and find **Plugin Hub**.
5. Open **Custom catalogs**, paste the address above and add it.
6. Choose **Browse** beside it, then **Install** on Crosslife.
7. On the reader, open **Home → Plugins → Crosslife**.

New versions show up in the same place with an **Update** button. An update keeps your saved
game; **Remove** deletes it.

### Update on the reader

Custom catalogs appear only on that web page, not in Plugin Hub on the reader. To install and
update without a computer, also install **Crosslife Updates** from the same catalog. Then open
**Home → Plugins → Crosslife Updates** on the reader, and choose Crosslife under **Releases**. A
new release can take five minutes to show up there.

### Test builds

Each open pull request is listed as an app of its own, such as **Crosslife PR #5**, under **Test
builds** in Crosslife Updates. That list is always up to date, but GitHub allows only 60 visits an
hour from one network. If it stops opening, try again later. A test build may be broken. It installs next to Crosslife and keeps its own saved game. It leaves
the catalog when the pull request is merged, or with the next merge if it is closed without one.
A copy on your reader stays until you remove it.

## Install by hand

Download `app.bin` and `manifest.json` from the newest
[pre-release](https://github.com/thisguycodes/crosslife/releases) and put them in
`/plugins/crosslife/` on the SD card. Every commit on `main` that passes the tests makes one.

## Use

- Tap − or + to change life by 1. Press and hold it to change life by 10.
- The box beside your total shows how much it has changed. Tap the box to start again from zero.
  It also starts again when you leave the game or the reader sleeps.
- Press and hold a life total to add commander damage from that player to the others. It is
  counted for each commander and also taken off life. Tap the crown in the middle, or
  the panel with the cross, to go back.
- A skull marks a player who is dead: 0 life or less, or 21 damage from one commander.
- Tap the d20 in the middle to roll one for every player. The highest roll gets a thick
  frame, or several do if they tie. Tap the cross, or anywhere
  else, to put the rolls away.
- Swipe right from the left edge to go back, or up from the bottom edge to go home.
- Every change to life or commander damage is saved to `life.json` beside the app. **Resume** picks the game up again.

The device can still auto-sleep during a game. Raise the sleep timeout in Settings to avoid it.

## Build

Needs `gcc-riscv64-unknown-elf`, a C++ compiler, Python 3, `libssl-dev` and `zlib1g-dev`.

    make deps   # dessen and the FreeInk SDK, at the commits CrossPoint uses
    make        # build/crosslife/
    make test

dessen is pre-release. If a CrossPoint update stops the app from opening, set the two
commits in the `Makefile` to the ones CrossPoint now uses and rebuild.
