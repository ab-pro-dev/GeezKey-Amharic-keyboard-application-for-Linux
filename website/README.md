# GeezKey website

Run `python3 -m http.server 4187 --bind 127.0.0.1 --directory website` from the repository root and open http://127.0.0.1:4187/. The page also works directly from index.html. Clipboard access may require localhost or HTTPS.

## Vercel

Use the project name `geezkey` and check that `geezkey.vercel.app` is available before assigning it. Set the project root to `website` and select the Other framework preset. Serve the directory as static files. No dependency installation, build command, environment variables or backend are required.

## Appearance

The header switch changes between light and dark themes. The site follows the system until the visitor picks a theme. Clear the `geezkey-theme` local storage entry and reload to follow the system again. If storage is blocked the switch still works for the current page.

## Keeping the content current

- The installer links to the public signed repository setup. Keep the follow-up commands aligned with the main README.
- Update the version caption when replacing the three Linux desktop screenshots.
- The browser demo matches default letter sequences without the engine timeout or system shortcuts. To refresh its layout after editing the desktop defaults, run this from the repository root.

```sh
python3 scripts/sync_website_layout.py
```

Check that `bua` produces ቧ, `lua` produces ሏ, `bu'a` produces ቡኣ and `selam` produces ሰላም, `buna` produces ቡና and `melkam` produces መልካም. Try the optional browser rule `bwa` → ቧ and reset it. Verify the screenshot viewer, the mobile navigation menu and the install command for each package manager.

Manrope, Instrument Serif and Noto Sans Ethiopic are self-hosted from Fontsource with their licenses under assets/fonts. The distribution, Linux and GitHub icons are from Simple Icons. Their trademarks belong to the respective owners.

The shared logo lives in `Icon/geezkey.svg`. From the repository root, run `python3 scripts/generate_icons.py` with PyGObject and the librsvg GdkPixbuf loader installed to refresh the website logo, favicon and desktop PNGs together.
