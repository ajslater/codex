// Shared functions for most metadata components.
import { VUETIFY_NULL_CODE } from "@/choices/browser-choices.json";

export type VuetifyItem = CopiedFields & {
  title: string;
  url?: string;
  value: number | string;
};
// The fields a caller may copy from a row to its item.
type CopiedFields = {
  filter?: string;
  index?: null | number;
  metronName?: string;
};

type NullPk = "" | null | typeof VUETIFY_NULL_CODE | undefined;
// A pk that passes ``has`` is known to be null, and one that fails is not.
interface NullPks extends Set<unknown> {
  has: (pk: unknown) => pk is NullPk;
}
type Pk = null | number | string | undefined;

// What is read of a filter choice or a tag. The API schema has no type for a
// choice: BrowserChoicesFilter's are ``unknown``.
type Row = CopiedFields &
  ({ ids: readonly Pk[] } | { pk?: Pk }) & {
    name: string;
    url?: null | string;
  };

export const NULL_PKS = new Set<unknown>([
  "",
  null,
  undefined,
  VUETIFY_NULL_CODE,
]) as NullPks;

const toVuetifyItem = function (
  item: Pk | Row,
  copyKeys?: readonly (keyof CopiedFields)[],
): undefined | VuetifyItem {
  /*
   * Translate a raw value or item into a vuetify item.
   *
   * Returns ``undefined`` for inputs that should be dropped (null-ish
   * primitives, ``{ids: [...]}`` rows that contain null ids — both are
   * defensive: backend payloads never produce them today). "None" rows
   * (``{pk: null, ...}``) are returned with ``value`` already set to
   * ``VUETIFY_NULL_CODE`` so ``toVuetifyItems`` can discriminate on a
   * single equality check rather than re-running the ``NULL_PKS`` test.
   */
  if (NULL_PKS.has(item)) {
    return;
  }
  if (typeof item !== "object") {
    // Scalar (e.g. a year). Numbers + strings only — null was caught above.
    return { value: item, title: item.toString() };
  }
  let vuetifyItem: VuetifyItem;
  if ("ids" in item) {
    /*
     * ``ids`` comes from ``JsonGroupArray("id")`` over PK columns, so
     * null members can't happen in practice — keep the guard cheap
     * (``some`` short-circuits) rather than constructing a Set just to
     * call ``intersection`` (an ES2024 method Vite doesn't polyfill).
     */
    if (item.ids.some((id) => NULL_PKS.has(id))) {
      return;
    }
    vuetifyItem = { value: item.ids.join(","), title: item.name };
  } else if (NULL_PKS.has(item.pk)) {
    vuetifyItem = { value: VUETIFY_NULL_CODE, title: "None" };
  } else {
    vuetifyItem = { value: item.pk, title: item.name };
  }
  if (item.url) {
    vuetifyItem.url = item.url;
  }
  if (copyKeys) {
    for (const key of copyKeys) {
      (vuetifyItem as Record<string, unknown>)[key] = item[key];
    }
  }
  return vuetifyItem;
};

const vuetifyItemCompareTitle = function (
  itemA: VuetifyItem,
  itemB: VuetifyItem,
) {
  return itemA.title.localeCompare(itemB.title);
};

const vuetifyItemCompareNumeric = function (
  itemA: VuetifyItem,
  itemB: VuetifyItem,
) {
  return Number(itemA.title) - Number(itemB.title);
};
/*
 * A tagged age rating with no Metron mapping has a null index. parseFloat
 * made that NaN where Number(null) is 0, so keep it NaN.
 */
const metronIndexNumber = (index: CopiedFields["index"]) =>
  index === null ? NaN : Number(index);
const vuetifyItemCompareMetronIndex = function (
  itemA: VuetifyItem,
  itemB: VuetifyItem,
) {
  return metronIndexNumber(itemA.index) - metronIndexNumber(itemB.index);
};

const SORT_BY_FUNC_MAP = Object.freeze({
  title: vuetifyItemCompareTitle,
  numeric: vuetifyItemCompareNumeric,
  index: vuetifyItemCompareMetronIndex,
});

export const toVuetifyItems = function ({
  items,
  filter,
  sortBy = "title",
  copyKeys,
}: {
  copyKeys?: readonly (keyof CopiedFields)[];
  filter?: null | string;
  items?: null | readonly (Pk | Row)[];
  sortBy?: "" | keyof typeof SORT_BY_FUNC_MAP;
}) {
  /*
   * Map a list of raw items to vuetify items, filter by ``filter``,
   * sort by ``sortBy``, and prepend the synthetic "None" row (if
   * present) so it always sorts first regardless of the comparator.
   */
  const sourceItems = items || [];
  const lowerCaseFilter = filter ? filter.toLowerCase() : filter;

  const computedItems: VuetifyItem[] = [];
  let noneItem;
  for (const item of sourceItems) {
    const vuetifyItem = toVuetifyItem(item, copyKeys);
    if (vuetifyItem == undefined) {
      continue;
    }
    if (
      lowerCaseFilter &&
      !vuetifyItem.title.toLowerCase().includes(lowerCaseFilter)
    ) {
      continue;
    }
    /*
     * ``toVuetifyItem`` sets ``value`` to ``VUETIFY_NULL_CODE`` for the
     * synthetic "None" row; everything else carries a real pk / id-list.
     */
    if (vuetifyItem.value === VUETIFY_NULL_CODE) {
      noneItem = vuetifyItem;
    } else {
      computedItems.push(vuetifyItem);
    }
  }
  if (sortBy) {
    computedItems.sort(SORT_BY_FUNC_MAP[sortBy]);
  }
  if (noneItem) {
    computedItems.unshift(noneItem);
  }
  return computedItems;
};
