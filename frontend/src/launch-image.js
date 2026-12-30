/*
 * The picture iOS shows while codex opens from the Home Screen.
 *
 * iOS ignores an SVG here and wants a raster of exactly the screen's pixel
 * size. Drawing it fits every device without a list of them. It is PNG because
 * Safari can't encode WebP from a canvas. Safari reads the links when codex is
 * added to the Home Screen, so this runs in the page they are added from.
 */
const LOGO_SHARE = 0.4; // of the screen's short side

const drawLaunchImage = (logo, color, width, height) => {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const context = canvas.getContext("2d");
  context.fillStyle = color;
  context.fillRect(0, 0, width, height);
  const size = Math.min(width, height) * LOGO_SHARE;
  context.drawImage(logo, (width - size) / 2, (height - size) / 2, size, size);
  return canvas.toDataURL("image/png");
};

export const addLaunchImages = () => {
  const { content: color } = document.querySelector('meta[name="theme-color"]');
  const { height, width } = screen;
  const pixels = (side) => Math.round(side * devicePixelRatio);
  const short = pixels(Math.min(width, height));
  const long = pixels(Math.max(width, height));

  const logo = new Image();
  logo.addEventListener("load", () => {
    try {
      const links = [
        ["portrait", short, long],
        ["landscape", long, short],
      ].map(([orientation, ...size]) => {
        const link = document.createElement("link");
        link.rel = "apple-touch-startup-image";
        link.media = `screen and (orientation: ${orientation})`;
        link.href = drawLaunchImage(logo, color, ...size);
        return link;
      });
      document.head.append(...links);
    } catch {
      // No launch image: iOS shows a blank one, as it would without this.
    }
  });
  logo.src = `${globalThis.CODEX.STATIC}img/logo.svg`;
};
