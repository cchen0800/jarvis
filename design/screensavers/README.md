# Screensaver themes

Forty designs for the TV screensaver, for Chris to pick from. Each theme is one
HTML file that runs on its own. Open `index.html` to see them all, then open
one to watch it move. Nothing here is on the TVs yet: a picked theme moves into
`tvos/standby.js` as a new scene.

## How a theme file is made

Every theme loads the same frame, so the clock and the cards are real parts
with sample data, not pictures:

```html
<!doctype html><html><head><meta charset="utf-8"><title>Liquid chrome</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<link rel="stylesheet" href="frame.css">
<style>/* :root variables, the scene, any .fr- restyling */</style>
</head><body>
<script src="frame.js" data-id="07-liquid-chrome" data-name="Liquid chrome"></script>
<script>/* draw into Frame.scene, move it with Frame.loop */</script>
</body></html>
```

- **`frame.js`** builds the stage, the clock, the cards and the loop. Read its top comment for the API.
- **`frame.css`** holds the default look and lists the variables a theme may set.
- **`shot.sh NN-name.html [seconds]`** writes `shots/NN-name.png` and prints any page error.

## Rules that keep the TV fast

The TVs are a Mac Mini (Safari's engine) and a small Windows PC (Edge), both at 1920x1080.

- **Move only the scene.** The clock and the cards never animate every frame: a moving blur behind glass cards made the TV lag before.
- **Draw a shader at half size** (960x540) and let the page scale it up, unless the theme needs sharp detail.
- **Use `Frame.loop`**, never your own `requestAnimationFrame`, so a hidden page stops drawing.
- **Load nothing from the internet** except Google Fonts and the libraries on cdnjs. No pictures from other sites.
- **Keep bright pixels moving.** A still white shape for hours marks the panel.
