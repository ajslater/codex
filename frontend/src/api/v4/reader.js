import { HTTP, V4_BASE } from "@/api/v4/base";
import { serializeParams } from "@/api/v4/common";

export const getSettings = (pk, scopes, readingListPk) => {
  const queryParams = { scopes: scopes.join(",") };
  if (readingListPk) {
    queryParams.reading_list_pk = readingListPk;
  }
  const params = serializeParams(queryParams);
  return HTTP.get(pk ? `/comics/${pk}/reader-settings` : "/reader/settings", {
    params,
  });
};

export const updateSettings = (data) =>
  HTTP.patch(
    data?.pk ? `/comics/${data.pk}/reader-settings` : "/reader/settings",
    data,
  );

export const resetSettings = (data) =>
  HTTP.delete(
    data?.pk ? `/comics/${data.pk}/reader-settings` : "/reader/settings",
    { data },
  );

export const getReaderInfo = (pk, data, ts, options = {}) => {
  const params = serializeParams(data, ts);
  return HTTP.get(`/reader/comics/${pk}`, { params, ...options });
};

export const getComicPageSource = ({ pk, page, mtime, serve }) => {
  let url = `${V4_BASE}comics/${pk}/pages/${page}?ts=${mtime}`;
  if (serve && serve !== "auto") {
    url += `&serve=${serve}`;
  }
  return url;
};

export const getComicDownloadURL = ({ pk }, fn, ts) => {
  const encoded = fn ? encodeURIComponent(fn) : `comic-${pk}.cbz`;
  return `comics/${pk}/download/${encoded}?ts=${ts}`;
};

export const getDownloadPageURL = ({ pk, page, mtime }) =>
  `comics/${pk}/pages/${page}?ts=${mtime}`;

export const getPDFInBrowserURL = ({ pk, mtime }) =>
  `${V4_BASE}comics/${pk}/download/comic-${pk}.pdf?ts=${mtime}`;

// Page bookmarks: each call answers with the comic's whole list, in page order.
export const getBookmarks = (pk) => HTTP.get(`/comics/${pk}/bookmarks`);

export const putBookmark = (pk, page, name = "") =>
  HTTP.put(`/comics/${pk}/bookmarks/${page}`, { name });

export const deleteBookmark = (pk, page) =>
  HTTP.delete(`/comics/${pk}/bookmarks/${page}`);
