# iDotMatrix for Decky

A [Decky Loader](https://github.com/SteamDeckHomebrew/decky-loader) plugin that controls an iDotMatrix LED display from your Steam Deck over Bluetooth LE. The display shows a default look while you're not playing, and switches to the game's name, logo or icon when a game starts.

## Features

- **Connection:** scan for displays (those advertising a name starting with `IDM-`), connect, disconnect, and reconnect automatically when the plugin starts.
- **Display:** brightness (5–100 %), screen on and off.
- **Default look**, one of:
  - Clock, with a choice of styles, date on/off, 12/24 hour and color
  - Solid color
  - Text, with animation and color
  - Display off
  - Leave as is
- **When a game starts**, show one of:
  - The game's name, with animation and color
  - The Steam store logo (Steam games only)
  - The game's icon from the Deck's local Steam files (Steam and non-Steam games)
  - Nothing

  If no logo or icon is found, the name is shown instead. The display can go back to the default look after a timer, when the game exits, or both.

## Requirements

- A Steam Deck with Decky Loader installed
- An iDotMatrix display. Images and text are rendered for a 32×32 panel.

The plugin runs with root privileges (the `_root` flag in [plugin.json](plugin.json)).

## Usage

1. Turn on the display and open **iDotMatrix** in the Decky menu.
2. Select **Scan for displays**, then **Connect to …**.
3. Set up the **Default look** and **When a game starts** sections.
4. Use **Test with "Portal 2"** to preview the game look.

Text is limited to 60 characters. Settings are saved to `settings.json` in the plugin's Decky settings directory.

## Building

You need Node.js 16.14 or newer, `pnpm` 9, and Python 3 with `pip`.

1. Install the frontend dependencies and build:

   ```bash
   pnpm i
   pnpm run build
   ```

2. Download the Python dependencies ([bleak](https://github.com/hbldh/bleak) and [Pillow](https://python-pillow.org/)) into `py_modules/`:

   ```bash
   sh scripts/vendor_deps.sh
   ```

   This fetches Linux x86_64 wheels for Python 3.14 and copies `xml.etree` from your Python installation, because Decky's bundled Python doesn't include it. `py_modules/` is not committed, so run this before packaging.

3. To package the plugin as a zip, use the [Decky CLI](https://github.com/SteamDeckHomebrew/cli), which requires Docker:

   ```bash
   sudo ./cli/decky plugin build .
   ```

   The zip is written to `out/`. The VS Code `setup` task can download the CLI into `cli/` for you.

### Deploying to a Deck

The VS Code `deploy` and `builddeploy` tasks copy the zip to your Deck over SSH and extract it. Before using them, set your Deck's address, user, password, SSH key and `pluginname` in `.vscode/settings.json`, which is created from [.vscode/defsettings.json](.vscode/defsettings.json). Restart Decky afterwards with the `restartdecky` task.

## Project layout

| Path | Contents |
| --- | --- |
| [main.py](main.py) | Backend: BLE connection, display protocol, image handling, settings |
| [src/index.tsx](src/index.tsx) | Frontend: settings panel and game start/stop hooks |
| [scripts/vendor_deps.sh](scripts/vendor_deps.sh) | Vendors the Python dependencies |
| [plugin.json](plugin.json) | Decky plugin metadata |

## Credits

- BLE protocol based on the reverse-engineering work in [8none1/idotmatrix](https://github.com/8none1/idotmatrix) and [derkalle4/python3-idotmatrix-library](https://github.com/derkalle4/python3-idotmatrix-library).
- Built from the [Decky plugin template](https://github.com/SteamDeckHomebrew/decky-plugin-template).

## License

BSD 3-Clause, see [LICENSE](LICENSE).
