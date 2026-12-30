/*
 * The iOS launch image is drawn, not shipped: iOS takes only a raster of
 * exactly the screen's pixel size. happy-dom has no canvas, so the drawing is
 * mocked and each picture's address names the size it was made at.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { addLaunchImages } from "@/launch-image";

const COLOR = "#2A2A2A";
const SELECTOR = 'link[rel="apple-touch-startup-image"]';

const links = () =>
  [...document.head.querySelectorAll(SELECTOR)].map(({ href, media }) => ({
    href,
    media,
  }));

describe("addLaunchImages", () => {
  let context;
  let logos;

  beforeEach(() => {
    context = { drawImage: vi.fn(), fillRect: vi.fn() };
    logos = [];
    const meta = document.createElement("meta");
    meta.name = "theme-color";
    meta.content = COLOR;
    document.head.replaceChildren(meta);
    const canvas = HTMLCanvasElement.prototype;
    vi.spyOn(canvas, "getContext").mockReturnValue(context);
    vi.spyOn(canvas, "toDataURL").mockImplementation(function (type) {
      return `data:${type},${this.width}x${this.height}`;
    });
    vi.stubGlobal("CODEX", { STATIC: "/prefix/static/" });
    vi.stubGlobal("devicePixelRatio", 3);
    vi.stubGlobal(
      "Image",
      class extends EventTarget {
        constructor() {
          super();
          logos.push(this);
        }
      },
    );
  });

  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
    document.head.replaceChildren();
  });

  const draw = (width, height) => {
    vi.stubGlobal("screen", { height, width });
    addLaunchImages();
    logos[0].dispatchEvent(new Event("load"));
  };

  it.each([
    ["upright", 393, 852],
    ["on its side", 852, 393],
  ])("links both orientations at the pixel size, held %s", (_, w, h) => {
    draw(w, h);

    expect(links()).toEqual([
      {
        href: "data:image/png,1179x2556",
        media: "screen and (orientation: portrait)",
      },
      {
        href: "data:image/png,2556x1179",
        media: "screen and (orientation: landscape)",
      },
    ]);
  });

  it("rounds a scaled screen to whole pixels", () => {
    vi.stubGlobal("devicePixelRatio", 2.88);

    draw(375, 667);

    expect(links()[0].href).toBe("data:image/png,1080x1921");
  });

  it("centres the logo on the theme color", () => {
    draw(400, 800);

    expect(logos[0].src).toBe("/prefix/static/img/logo.svg");
    expect(context.fillStyle).toBe(COLOR);
    expect(context.fillRect).toHaveBeenNthCalledWith(1, 0, 0, 1200, 2400);
    expect(context.drawImage.mock.calls).toEqual([
      [logos[0], 360, 960, 480, 480],
      [logos[0], 960, 360, 480, 480],
    ]);
  });

  it("adds nothing when the logo does not load", () => {
    vi.stubGlobal("screen", { height: 852, width: 393 });
    addLaunchImages();

    logos[0].dispatchEvent(new Event("error"));

    expect(links()).toEqual([]);
  });

  it("adds neither when the second can't be drawn, and says nothing", () => {
    const onError = vi.fn((event) => event.preventDefault());
    addEventListener("error", onError);
    context.drawImage
      .mockImplementationOnce(() => {})
      .mockImplementationOnce(() => {
        throw new Error("canvas memory");
      });

    draw(393, 852);
    removeEventListener("error", onError);

    expect(context.drawImage).toHaveBeenCalledTimes(2);
    expect(onError).not.toHaveBeenCalled();
    expect(links()).toEqual([]);
  });
});
