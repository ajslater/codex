/*
 * PDF pages where the browser can run pdf.js and where it can't, as Safari
 * before 17.4 can't. Without it the server draws every page as an image, so
 * nothing may ask for the PDF itself, offer to, or prefetch another URL than
 * the page uses.
 */
import { createTestingPinia } from "@pinia/testing";
import { flushPromises, mount } from "@vue/test-utils";
import { afterEach, describe, expect, test, vi } from "vitest";

import ReaderSettingsControls from "@/components/reader/drawer/reader-settings-controls.vue";
import BookPage from "@/components/reader/pager/page/page.vue";
import vuetify from "@/plugins/vuetify";
import { useReaderStore } from "@/stores/reader";

const platform = vi.hoisted(() => ({ canRenderPDF: true }));

vi.mock("@/platform", () => ({
  get CAN_RENDER_PDF() {
    return platform.canRenderPDF;
  },
  IS_MOBILE: false,
}));

vi.mock("@/components/reader/pager/pdf-doc.vue", () => ({
  __esModule: true, // Or the async import takes the mock for the component.
  default: { name: "PDFDoc", props: ["src"], template: "<div />" },
}));

const PDF = Object.freeze({ pk: 7, fileType: "PDF", maxPage: 1, mtime: 5 });
const CBZ = Object.freeze({ ...PDF, fileType: "CBZ" });
const PAGE = "/comics/7/pages/1?ts=5";
const MODES = ["auto", "image", "pdf"];

const wrappers = [];

function createStore({ book = PDF, cacheBook = false, mode } = {}) {
  const pinia = createTestingPinia({
    stubActions: false,
    initialState: {
      reader: {
        books: { current: book, prev: false, next: false },
        bookSettings: { [book.pk]: { cacheBook, twoPages: false } },
        clientSettings: { pdfRenderMode: mode, scale: 1 },
        page: 1,
      },
    },
  });
  return { pinia, store: useReaderStore(pinia) };
}

function mountWith(component, props, options) {
  const wrapper = mount(component, {
    props,
    global: { plugins: [createStore(options).pinia, vuetify] },
  });
  wrappers.push(wrapper);
  return wrapper;
}

const mountPage = ({ book = PDF, ...options } = {}) =>
  mountWith(BookPage, { book, page: 1 }, { book, ...options });

const mountControls = () =>
  mountWith(ReaderSettingsControls, { settings: { fitTo: "W" } });

/** Which component draws the page, and the URL it was given. */
function drawn(wrapper) {
  for (const name of ["PDFDoc", "ImgPage", "ErrorPage"]) {
    const found = wrapper.findComponent({ name });
    if (found.exists()) {
      return [name, found.props("src")?.replace(/^.*(?=\/comics)/v, "")];
    }
  }
  return [];
}

const hrefs = ({ link }) =>
  link.map(({ href }) => href.replace(/^.*(?=\/comics)/v, ""));

afterEach(() => {
  for (const wrapper of wrappers) wrapper.unmount();
  wrappers.length = 0;
  platform.canRenderPDF = true;
});

describe("where the browser can run pdf.js", () => {
  test.each(MODES)("the %s mode is the reader's", (mode) => {
    expect(createStore({ mode }).store.pdfRenderMode).toBe(mode);
  });

  test("the mode is automatic until one is chosen", () => {
    expect(createStore().store.pdfRenderMode).toBe("auto");
  });

  test("a page the server won't send as an image is drawn by pdf.js", async () => {
    const wrapper = mountPage();
    expect(drawn(wrapper)).toStrictEqual(["ImgPage", PAGE]);

    await wrapper.find("img").trigger("error");
    await flushPromises();

    expect(drawn(wrapper)).toStrictEqual(["PDFDoc", `${PAGE}&serve=pdf`]);
  });

  test("Force vector starts with pdf.js", async () => {
    const wrapper = mountPage({ mode: "pdf" });
    await flushPromises();
    expect(drawn(wrapper)).toStrictEqual(["PDFDoc", `${PAGE}&serve=pdf`]);
  });

  test("the sidebar offers the PDF modes", () => {
    expect(mountControls().text()).toContain("PDF Rendering");
  });
});

describe("where it can't", () => {
  test.each([...MODES, undefined])("the %s mode is image", (mode) => {
    platform.canRenderPDF = false;
    expect(createStore({ mode }).store.pdfRenderMode).toBe("image");
  });

  test.each(MODES)("a page is an image in %s mode", (mode) => {
    platform.canRenderPDF = false;
    expect(drawn(mountPage({ mode }))).toStrictEqual([
      "ImgPage",
      `${PAGE}&serve=image`,
    ]);
  });

  test("a page that fails shows the error, not pdf.js", async () => {
    platform.canRenderPDF = false;
    const wrapper = mountPage();

    await wrapper.find("img").trigger("error");
    await flushPromises();

    expect(drawn(wrapper)[0]).toBe("ErrorPage");
  });

  test("the sidebar doesn't offer the PDF modes", () => {
    platform.canRenderPDF = false;
    expect(mountControls().text()).not.toContain("PDF Rendering");
  });
});

describe("prefetching asks for the URL the page will", () => {
  test.each([
    ["a PDF in automatic mode", true, { mode: "auto" }, ""],
    ["a PDF in vector mode", true, { mode: "pdf" }, "&serve=pdf"],
    ["a PDF without pdf.js", false, { mode: "auto" }, "&serve=image"],
    ["another book in vector mode", true, { book: CBZ, mode: "pdf" }, ""],
    ["another book without pdf.js", false, { book: CBZ }, ""],
  ])("%s", async (_name, canRenderPDF, options, serve) => {
    platform.canRenderPDF = canRenderPDF;
    const { book = PDF } = options;
    const url = `${PAGE}${serve}`;

    const { store } = createStore(options);
    expect(hrefs(store.prefetchLinks({ pk: 7, page: 1 }, "next"))).toEqual([
      url,
    ]);
    const { store: caching } = createStore({ ...options, cacheBook: true });
    expect(hrefs(caching.prefetchBook(book))).toContain(url);
    const wrapper = mountPage(options);
    await flushPromises();
    expect(drawn(wrapper)[1]).toBe(url);
  });
});
