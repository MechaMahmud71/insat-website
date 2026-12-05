# Insat website

The website for Insat, the free app that names the surah and ayah being recited.

- `src/`: the home page, privacy policy and styles
- `build.py`: builds the site into `dist/` from the Insat app's Quran database (`../ayat_listener_app`)
- `dist/`: the built site, published to GitHub Pages by `.github/workflows/pages.yml`

To update the site, run `python3 build.py` (add `--og` to redraw the social preview images), then commit and push.
