# Mount Kenya News video maker

Puts the Mount Kenya News frame, a headline, a caption and a date over a background video, and saves a 1080×1080 video.

## Website (`docs/`)

Runs entirely in the browser. Videos stay on the device and nothing is uploaded. Sections of one or more videos can be chosen and joined in any order. Most browsers make the video as fast as the device allows. Older ones record it while the clip plays, so the page must stay open. Use an up-to-date Chrome, Edge or Safari. It can also fetch links that go straight to a video file, when the other site allows it. Links to pages such as Facebook need the Windows version or the link helper.

## Link helper (`helper/`)

A small password-protected server that fetches videos from social media links for the website, with no database. `render.yaml` sets it up on Render.com, which asks for `TEAM_PASSWORD`. Put the helper's address in `HELPER` in `docs/index.html`. Sites can still refuse some videos.

## Windows version (`Start video maker.bat`)

Runs on your own computer, and can also fetch a background video from a link. It needs:

- Python 3
- CapCut for desktop, or `ffmpeg`
- the Montserrat font
- `yt-dlp` for links to pages such as Facebook (`python -m pip install yt-dlp`)

Only use footage you own or have permission to use.

## Font

Montserrat Black, copyright 2011 The Montserrat Project Authors, under the [SIL Open Font License 1.1](docs/OFL.txt).

## Video library

`docs/mediabunny.min.mjs` is [Mediabunny](https://github.com/Vanilagy/mediabunny) 1.66.8, unmodified, under the [Mozilla Public License 2.0](docs/mediabunny-LICENSE.txt).
