"""Draw every emoji of roster.csv and waypoints.csv as a colour PNG into the icons folder, using headless Edge."""

import base64
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from model import ROSTER
from route import ICONS, TRAVEL_EMOJI, WAYPOINTS, icon_path

EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
SIZE = 64
PAGE = """<!doctype html><meta charset="utf-8"><pre id="out"></pre><script>
const result = {};
for (const emoji of EMOJIS) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = SIZE;
  const ctx = canvas.getContext("2d");
  ctx.font = `${SIZE * 0.74}px "Segoe UI Emoji"`;
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillText(emoji, SIZE / 2, SIZE * 0.54);
  result[emoji] = canvas.toDataURL("image/png").split(",")[1];
}
document.getElementById("out").textContent = JSON.stringify(result);
</script>"""


def main():
    """Render all emojis in one page and save them."""
    emojis = sorted({r["emoji"] for r in [*ROSTER.values(), *WAYPOINTS.values()]} | {TRAVEL_EMOJI})
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        page = Path(folder) / "page.html"
        page.write_text(
            PAGE.replace("EMOJIS", json.dumps(emojis)).replace("SIZE", str(SIZE)), encoding="utf-8", newline="\n"
        )
        options = ["--headless", "--disable-gpu", f"--user-data-dir={folder}/profile", "--dump-dom"]
        command = [EDGE, *options, page.as_uri()]
        dom = subprocess.run(command, capture_output=True, check=True, timeout=60).stdout.decode("utf-8")
    out = re.search(r'<pre id="out">(.*?)</pre>', dom, re.DOTALL)
    if not out:
        sys.exit("Edge returned the page without the icon data.")
    images = json.loads(out[1])
    ICONS.mkdir(exist_ok=True)
    for emoji, data in images.items():
        icon_path(emoji).write_bytes(base64.b64decode(data))
    print(f"{len(images)} icons")


if __name__ == "__main__":
    main()
