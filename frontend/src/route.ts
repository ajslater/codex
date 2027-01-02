import type { Schemas } from "@/api-schema";

type Collection = Schemas.BrowseCollectionEnum;
type CollectionOrRoot = Schemas.BrowserRouteCollectionEnum;
type Pk = number | string;
type Pks = null | Pk | readonly Pk[];

/*
 * Normalize a pks value (array, or "5,7" string) to a clean array of
 * positive integer strings; empties drop out (root = []).
 */
export const normalizeParentIds = (pks?: Pks) => {
  if (pks === undefined || pks === null) return [];
  const raw: readonly Pk[] = Array.isArray(pks) ? pks : String(pks).split(",");
  const ids: string[] = [];
  for (const entry of raw) {
    const str = String(entry).trim();
    if (!str || str === "0") continue;
    ids.push(str);
  }
  return ids;
};

/*
 * Engine {collection, pks} -> v4 route {collection, parentIds}. The
 * synthetic ``root`` collection resolves to the publishers hierarchy.
 */
export const routeForCollection = ({
  collection,
  pks,
}: {
  collection: CollectionOrRoot;
  pks?: Pks;
}): { collection: Collection; parentIds: string[] } => ({
  collection: collection === "root" ? "publishers" : collection,
  parentIds: normalizeParentIds(pks),
});

/*
 * v4 route {collection, parentIds} -> engine {collection, pks}. Publishers
 * with no parentIds is the synthetic ``root`` nav collection, mirroring the
 * backend AuthMixin.
 */
export const collectionForRoute = ({
  collection,
  parentIds,
}: {
  collection: Collection;
  parentIds?: Pks;
}): { collection: CollectionOrRoot; pks: string[] } => {
  const ids = normalizeParentIds(parentIds);
  return {
    collection:
      collection === "publishers" && ids.length === 0 ? "root" : collection,
    pks: ids,
  };
};

/*
 * Build vue-router params for the ``browser`` route from any
 * {collection, parentIds|pks} source. The route's ``parentIds`` segment is a
 * single optional token, so it must be a ``"1,2"`` string or omitted entirely
 * — handing vue-router an array throws "Provided param parentIds is an array
 * but it is not repeatable". Mirrors the breadcrumb / LAST_ROUTE shaping.
 */
export const browserRouteParams = <C extends CollectionOrRoot>({
  collection,
  parentIds,
  pks,
}: {
  collection: C;
  parentIds?: Pks;
  pks?: Pks;
}): { collection: C; parentIds?: string } => {
  const ids = normalizeParentIds(parentIds ?? pks);
  return ids.length > 0
    ? { collection, parentIds: ids.join(",") }
    : { collection };
};

/*
 * The reading list a browser route shows, or 0. The route names its pks
 * ``parentIds``; a list is an ``arcs`` route's first one.
 */
export const routeReadingListPk = ({
  collection,
  parentIds,
}: { collection?: Collection; parentIds?: Pks } = {}) => {
  return collection === "arcs"
    ? Number(normalizeParentIds(parentIds)[0]) || 0
    : 0;
};

export const getReaderRoute = (
  {
    ids,
    page,
    pageCount,
  }: Partial<Pick<Schemas.BrowserBookCard, "page" | "pageCount">> &
    Pick<Schemas.BrowserBookCard, "ids">,
  importMetadata?: Schemas.BrowserAdminFlags["importMetadata"],
) => {
  // Get the route to a comic, opening at its read page or page 0.
  if (ids.length === 0 || (importMetadata && !pageCount)) {
    return "";
  }
  const pk = ids[0];
  page = page ? Number(page) : 0;
  return {
    name: "reader" as const,
    params: { pk },
    query: { page },
  };
};

export default {
  browserRouteParams,
  collectionForRoute,
  getReaderRoute,
  normalizeParentIds,
  routeForCollection,
};
