# Copyright 2021-2026 Paulo Mateus
#
# SPDX-License-Identifier: Apache-2.0

"""
Builds an animated WebP from the frames recorded by record.mjs: python3 build_webp.py FRAMES_DIR OUT.webp

FRAMES_DIR holds NNNN.png and durations.json (how long each frame stays, in ms). Identical frames in a row are merged.
The animation loops endlessly. There is no GIF: every browser has played animated WebP for years, and so does GitHub.
Needs Pillow built with WebP (the wheels are). See docs/making-animations.md.
"""
import json
import os
import sys

from PIL import Image, ImageChops

MIN_FRAME_MS = 40       # browsers show anything shorter than 20 ms as 100 ms
# Animated WebP is lossy here: lossless is many times larger. Tried on the frames of two scenarios: quality 80 gives
# 466 and 725 KB; with minimize_size (the encoder picks, frame by frame, the smaller of a keyframe and a difference)
# 245 and 543 KB, the same quality, a few seconds slower. At 4x zoom it is indistinguishable from the frames (worst
# PSNR 34 dB, only some noise around text)
WEBP_QUALITY = 80


def main(directory: str, out: str) -> None:
    names = sorted(n for n in os.listdir(directory) if n.endswith(".png"))
    durations = json.load(open(os.path.join(directory, "durations.json")))

    frames, times = [], []
    for name, duration in zip(names, durations):
        image = Image.open(os.path.join(directory, name)).convert("RGB")
        if frames and ImageChops.difference(frames[-1], image).getbbox() is None:
            times[-1] += duration
        else:
            frames.append(image)
            times.append(duration)

    durations_ms = [max(MIN_FRAME_MS, t) for t in times]

    webp = os.path.splitext(out)[0] + ".webp"
    frames[0].save(webp, save_all=True, append_images=frames[1:], duration=durations_ms, loop=0,
                   quality=WEBP_QUALITY, method=6, minimize_size=True)
    print(f"{webp}: {len(frames)} frames, {sum(times) / 1000:.1f} s, {os.path.getsize(webp) // 1024} KB")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
