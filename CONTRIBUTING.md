# Contributing

Thanks for wanting to help. Two small rules, then the usual stuff.

## 1. Contributor License Agreement (CLA)

`sceneditor` is dual-licensed: it is open source under the **GNU AGPL-3.0-or-later**,
and the copyright holder also sells commercial licenses to organizations that
cannot use AGPL code.

That only works if the copyright holder owns (or is licensed to relicense) every
line in the repository. So, by submitting a pull request, patch, or any other
contribution, **you agree to the following**:

> You retain copyright of your contribution. You grant l3m01 (the "Project
> Owner") a perpetual, worldwide, non-exclusive, royalty-free, irrevocable
> copyright and patent license to use, reproduce, modify, distribute, publicly
> perform, sublicense, and **relicense** your contribution, in source or binary
> form, under any license — including the AGPL-3.0-or-later and proprietary
> commercial terms.
>
> You confirm that you are legally entitled to grant this license, that the
> contribution is your original work (or you have permission to submit it), and
> that it does not knowingly infringe anyone's rights.

If you are contributing on behalf of an employer, make sure you are allowed to.
If you cannot agree to this, please open an issue instead of a pull request —
ideas and bug reports are always welcome and need no CLA.

If you'd rather sign a conventional document, open an issue and one will be sent.

## 2. Keep it simple

The product promise is "one scene at a time, type and render". Features that add
panels, timelines or settings to the default flow are likely to be declined —
or accepted as opt-in and off by default.

## Development

```bash
python -m venv .venv
# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -e ".[gpu]"   # required: real generation needs a CUDA or MPS GPU
python -m pytest
python -m sceneditor
```

Notes:

- Run `python -m pytest` before opening a PR; the suite covers the full render
  loop with a synthetic backend defined in `tests/`, so no GPU is needed.
- Do **not** commit `data/`, rendered media, or model weights.
- If you change `web/`, check the page in a browser: add a scene, move between
  scenes, render, and confirm the final cut plays.

## Good first contributions

- New `VideoBackend` implementations (other diffusers pipelines, AnimateDiff,
  SVD, SDXL image-to-video).
- GPU test runs and timing notes on real hardware.
- Windows/macOS install friction, packaging bugs, ffmpeg edge cases.
- Docs: better prompts, example projects, screenshots.

Open an issue before starting anything large so we can agree on the shape first.
