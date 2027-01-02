/*
 * The picture iOS shows while codex opens from the Home Screen.
 *
 * iOS ignores an SVG here and wants a raster of exactly the screen's pixel
 * size. Drawing it fits every device without a list of them. It is PNG because
 * Safari can't encode WebP from a canvas. Safari reads the links when codex is
 * added to the Home Screen, so this runs in the page they are added from.
 */
const LOGO_SHARE = 0.4; // of the screen's short side

const drawLaunchImage = (
  logo: HTMLImageElement,
  color: string,
  width: number,
  height: number,
) => {
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  // Without a context this throws, and the caller then adds no image.
  const context = canvas.getContext("2d") as CanvasRenderingContext2D;
  context.fillStyle = color;
  context.fillRect(0, 0, width, height);
  const size = Math.min(width, height) * LOGO_SHARE;
  context.drawImage(logo, (width - size) / 2, (height - size) / 2, size, size);
  return canvas.toDataURL("image/png");
};

export const addLaunchImages = () => {
  // codex/templates/pwa/headers.html always has it.
  const { content: color } = document.querySelector(
    'meta[name="theme-color"]',
  ) as HTMLMetaElement;
  const { height, width } = screen;
  const pixels = (side: number) => Math.round(side * devicePixelRatio);
  const short = pixels(Math.min(width, height));
  const long = pixels(Math.max(width, height));

  const logo = new Image();
  logo.addEventListener("load", () => {
    try {
      const links = (
        [
          ["portrait", short, long],
          ["landscape", long, short],
        ] as const
      ).map(([orientation, ...size]) => {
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
