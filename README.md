# Quay

A turntable on your Mac desktop that spins with whatever you are playing. Requires macOS 14 or later.

![Clear theme](docs/clear.jpg)
![Walnut theme](docs/walnut.jpg)

## Install

Paste this into Terminal. It needs a Mac with Apple silicon.

```
curl -fL https://github.com/nnghiavo911-cyber/quay-app/releases/latest/download/Quay-app.zip -o /tmp/Quay-app.zip && mkdir -p ~/Applications && (pkill -x Quay; sleep 1; ditto -x -k /tmp/Quay-app.zip ~/Applications && open ~/Applications/Quay.app)
```

Allow Quay to control your browser, Spotify or Music when macOS asks.

Quay is installed in `~/Applications`. It has no Dock icon, only a record icon in the menu bar.

Quay checks GitHub once a day for a new version. Menu bar > Check for Updates installs it.
To build it yourself instead, download the source and run `bash build.command`.

## Themes

Menu bar > Theme: Walnut, Encaustic Tile or Clear.
Menu bar > Background: the theme's own scene, a preset gradient, your own two colors, or your real wallpaper.

## Wallpaper and Lock Screen

Menu bar > Match Wallpaper & Lock Screen sets a still picture of the current theme as your Mac wallpaper and updates it when the song changes.
This hides the brief flash of your old wallpaper when you switch apps, and the Lock Screen shows the same picture. The record does not spin there.
Your previous picture returns when you turn this off or quit Quay. Moving or dynamic wallpapers may need to be chosen again in System Settings.

## YouTube

Open a YouTube or YouTube Music video in Chrome, Safari, Edge, Brave or Arc.
To stop the record when you pause, and to use Play and Next, also turn on:

- Chrome, Edge, Brave: View > Developer > Allow JavaScript from Apple Events
- Safari: Settings > Developer > Allow JavaScript from Apple Events

This applies to every app you have allowed to control the browser, not only Quay. Leave it off if you prefer.

## Lyrics

Put your own `.lrc` files in `~/Music/Quay Lyrics`, named `Artist - Title.lrc` to match the text shown.
Replace `/` and `:` in names with `_`.

## Network

Quay downloads cover images from YouTube and Spotify. Apple Music tracks without a cover are looked up with iTunes Search.

## Uninstall

Quit Quay and delete `~/Applications/Quay.app`.

## Development

- `Sources/Quay.swift`: menu bar, desktop windows, music sources
- `Resources/scene.html`: layers, spinning record, gradients. Open it in a browser to preview.
- `studio/`: Blender scripts that render `Resources/art`. Needs `pip install bpy pillow numpy playwright`.
