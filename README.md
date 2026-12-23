# Dusk · Spotify for GitHub

[![Listening room](./preview-sound.svg)](https://spotify-now-playing-m4yj.onrender.com/redirect)

Use `/api/orchestrator?theme=sound` for album-derived colours, or `/api/orchestrator?theme=dusk` for the record player, and link to `/redirect`. The unparameterized endpoint retains the classic theme. Set `MUSIC_FALLBACK_URL` to a Spotify profile to customize the idle redirect. Existing compact, colour and background parameters keep the classic widget.

Configure `SPOTIFY_CLIENT_ID`, `SPOTIFY_SECRET_ID` and `SPOTIFY_REFRESH_TOKEN` in your host. Grant both `user-read-currently-playing` and `user-read-recently-played`. [Reauthorize locally](./SetUp.md#reauthorize-spotify) if your host logs AuthenticationError. Never commit credentials.

`/api/recent` returns the live track and the ten latest distinct plays as JSON, for pages that draw their own list.

The record spins only during playback. Paused or idle players show up to three recent plays, newest first. The widget can fall back to a configured Last.fm account, then the last response in the current worker for up to one hour, then a neutral sleeve. GitHub may cache images. Test locally with `python -m unittest`.

## Original Novatorem project

&nbsp;<div align="center">
  [![Last.fm](https://novatorem.vercel.app/api/orchestrator?background_type=blur_dark&border_color=ffffff")](https://novatorem.vercel.app/redirect)
</div>

&nbsp;<div align="center">
  [Fork](https://github.com/novatorem/novatorem/blob/main/SetUp.md) this [unlicensed](https://choosealicense.com/licenses/unlicense/) repository to recreate!<br><br>
  [![Linkedin](https://img.shields.io/badge/linked-in-369?style=flat-square&logo=linkedin&logoColor=white&color=blue)](https://www.linkedin.com/in/andrew-novac)
  [![E-Mail](https://img.shields.io/badge/email-reveal-2a8?style=flat-square&logo=gmail&logoColor=white)](https://mail.novac.dev/)
  [![Visits](https://komarev.com/ghpvc/?username=novatorem&logo=GitHub&label=github%20visits&color=336699&logoColor=white&style=flat-square)](https://github.com/novatorem)
</div>
