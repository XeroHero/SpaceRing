# SpaceRing

See what's filling your disk, DaisyDisk-style, on Windows.

SpaceRing scans a drive or folder and draws it as a sunburst: the center is the folder you're in,
each ring outward is one level deeper, and the size of each slice shows how much space it takes.

## Run it

Needs Python 3.12+.

- **Double-click `SpaceRing.bat`**. It opens in your browser.
  To scan a folder right away, drag it onto the `.bat`.
- Or install it: `pip install .`, then run `spacering` (or `spacering D:\`).

Keep the console window open while you use it. Closing it quits SpaceRing.

To get a standalone `SpaceRing.exe` that doesn't need Python, run `build-exe.bat`. The exe ends up in `dist\`.

## Using it

- **Click a slice** (or a folder in the list) to zoom into it. **Click the center**, press **Esc**,
  or use the breadcrumbs at the top to go back up.
- Hover a slice to see its name and size.
- **↗** shows the item in Explorer.
- **+** adds it to the collector. **Move to Recycle Bin** deletes everything you collected,
  so you can still restore it from the Recycle Bin.

Items smaller than 0.2% of the folder you're viewing are grouped into "smaller items".
Zoom in to see them.

Some system folders can't be read without admin rights. SpaceRing tells you how many items it skipped.
Run it as administrator to include them.

## How it works

`scan.py` walks the folder tree once in a background thread. It skips symlinks and junctions
so nothing is counted twice, and keeps the tree in memory. `server.py` serves the
UI on `127.0.0.1` and sends the browser only the part of the tree it's looking at. Every API call needs
the random token in the URL, so other websites can't reach it.

Sizes are file sizes. OneDrive files that are online only count at their full size.
