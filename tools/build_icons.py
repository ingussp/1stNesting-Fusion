"""Wrap the unchanged workbench artwork in Fusion-sized SVG viewports.

Fusion uses icon resource dimensions directly. Keep the original raster out of
the command resource directory and preserve its aspect ratio inside each SVG.
"""
import base64
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / '1stNesting' / 'resources'
artwork = base64.b64encode((ROOT / 'source' / 'nesting_icon.png').read_bytes()).decode('ascii')
for size in (16, 32):
    (ROOT / f'{size}x{size}.svg').write_text(
        f'<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
        f'width="{size}" height="{size}" viewBox="0 0 {size} {size}">\n'
        f'  <image x="0" y="0" width="{size}" height="{size}" preserveAspectRatio="xMidYMid meet" '
        f'xlink:href="data:image/png;base64,{artwork}"/>\n</svg>\n', encoding='utf-8')
    print(f'{size}x{size}.svg: {size} x {size} viewport')
