---
title: Scene Editor
emoji: 🎬
colorFrom: red
colorTo: yellow
sdk: docker
app_port: 7860
hardware: t4-small
---

# Scene Editor

Open-source scene-by-scene video editor. Describe each scene, generate it
one at a time (every scene starts from the previous scene's last frame),
then Finish film to stitch them into one video.

The first generation on a cold Space downloads the LTX-Video weights
(~14 GB) and can take a while; later scenes in the same session reuse them.
