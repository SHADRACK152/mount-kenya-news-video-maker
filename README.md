# Mount Kenya News video maker

Puts the Mount Kenya News frame, a headline, a caption and a date over a background video, and saves a 1080×1080 video.

## Website (`docs/`)

Runs entirely in the browser. Videos stay on the device and nothing is uploaded. Making a video takes as long as the clip, and the page must stay open. Use an up-to-date Chrome, Edge or Safari. It can also fetch links that go straight to a video file, when the other site allows it. Links to pages such as Facebook or YouTube need the Windows version.

## Windows version (`Start video maker.bat`)

Runs on your own computer, and can also fetch a background video from a link. It needs:

- Python 3
- CapCut for desktop, or `ffmpeg`
- the Montserrat font
- `yt-dlp` for links to pages such as Facebook (`python -m pip install yt-dlp`)

Only use footage you own or have permission to use.

## Font

Montserrat Black, copyright 2011 The Montserrat Project Authors, under the [SIL Open Font License 1.1](docs/OFL.txt).
