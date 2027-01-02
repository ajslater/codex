/*
 * Read state for a browser card or the metadata dialog.
 *
 * Lives here rather than as a computed on the card because there are two
 * consumers: browser/card/card.vue and metadata/metadata-cover.vue. Keeping
 * the derivation in one place stops the two surfaces disagreeing about the
 * same comic on the same screen.
 *
 * Three states. The end cap carries the only boolean (a finished thing gets a
 * check at the end of its bar), and the fill length is always the real read
 * position — so a finished comic never has to claim it was read to the end.
 */
import type { Schemas } from "@/api-schema";

// A collection's fields hold a comic's too: only its ``finished`` may be null.
type Card = Schemas.BrowserCollectionCard;
type LabeledProgress = Pick<Card, "collection" | "finished" | "progress">;
type Progress = Pick<Card, "finished" | "progress">;

export const READ_STATE = Object.freeze({
  UNREAD: "unread",
  READING: "reading",
  FINISHED: "finished",
});

// A comic one page into a 300-page book must still paint something.
const READING_FILL_MIN = 6;

/*
 * The label is clamped to its state, the same way the fill is floored.
 *
 * A bare ``Math.round`` contradicts the bar beside it. A 251-page comic open
 * at page 249 is 99.6% and reads "100% read" while the bar is still orange,
 * with no cap, and ``finished`` is false; page 1 of the same comic is 0.4% and reads
 * "0% read" while the bar paints its READING minimum. Neither end belongs to
 * this state: 100% is what FINISHED says and 0% is what UNREAD says, so the
 * READING label stops one short of each.
 */
const READING_LABEL_MIN = 1;
const READING_LABEL_MAX = 99;

const readingPercent = (progress: number) =>
  Math.min(
    Math.max(Math.round(progress), READING_LABEL_MIN),
    READING_LABEL_MAX,
  );

/*
 * ``finished`` is consulted before ``progress``, always.
 *
 * "Mark Read" from the card menu and from select-many send ``{finished}``
 * alone, so the read page stays 0 and ``progress`` stays 0. Reading
 * ``progress`` first is the literal mechanism of issue 856 — it makes a comic
 * that was marked read indistinguishable from one never opened.
 *
 * ``finished`` is strictly true|false on a comic, and true|false|null on a
 * collection where null means some children are finished and some are not.
 */
export const getReadState = (item: Progress) => {
  if (item.finished === true) {
    return READ_STATE.FINISHED;
  }
  if (item.finished === null) {
    // A partly-read collection reads as "still going", the same as a
    // part-read comic.
    return READ_STATE.READING;
  }
  return Number(item.progress) > 0 ? READ_STATE.READING : READ_STATE.UNREAD;
};

/*
 * The bar's fill, as a percentage.
 *
 * A comic's ``progress`` is its own read page. A collection's is pages
 * read over total pages, where a finished child contributes its whole page
 * count even if its own read state stopped short.
 *
 * No floor on the finished state: a comic marked read but never opened is
 * genuinely at 0, and a bare track with its cap is how the card says so.
 */
export const getReadFillPercent = (item: Progress) => {
  const progress = Number(item.progress) || 0;
  switch (getReadState(item)) {
    case READ_STATE.FINISHED: {
      return Math.min(progress, 100);
    }
    case READ_STATE.READING: {
      return Math.min(Math.max(progress, READING_FILL_MIN), 100);
    }
    default: {
      return 0;
    }
  }
};

export const getReadStateLabel = (item: LabeledProgress) => {
  const isComic = item.collection === "comics";
  switch (getReadState(item)) {
    case READ_STATE.FINISHED: {
      return isComic ? "read" : "all read";
    }
    case READ_STATE.READING: {
      return isComic
        ? `${readingPercent(Number(item.progress) || 0)}% read`
        : "partly read";
    }
    default: {
      return isComic ? "unread" : "none read";
    }
  }
};
