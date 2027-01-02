// Create comic names
import type { Schemas } from "@/api-schema";

type Book = Schemas.ReaderCurrentComic;
type Card = Schemas.BrowserBookCard;
interface Comic extends CountedIssue {
  seriesName?: Card["seriesName"];
  volumeName?: Card["volumeName"];
  volumeNumberTo?: Card["volumeNumberTo"];
}

interface CountedIssue extends Issue {
  issueCount?: Book["issueCount"];
}
interface Issue {
  // A number on a card or in the reader, and text in the metadata dialog.
  issueNumber?: Card["issueNumber"] | string;
  issueSuffix?: Card["issueSuffix"];
}
type Title = Schemas.BrowserTitle;

export const formattedVolumeName = function (
  name?: Card["volumeName"],
  numberTo?: Card["volumeNumberTo"],
) {
  let fmtName;
  if (name == null || Number.isNaN(name)) {
    fmtName = "";
  } else {
    let compoundName = name;
    if (numberTo != null && !Number.isNaN(numberTo)) {
      compoundName += "-" + numberTo;
    }
    fmtName = name.length === 4 ? `(${compoundName})` : `v${compoundName}`;
  }
  return fmtName;
};

export const formattedIssue = function (
  { issueNumber, issueSuffix }: Issue,
  zeroPad?: number,
) {
  let issueStr;
  try {
    if (!issueSuffix && issueNumber == undefined) {
      // Null issue defaults to display #0
      issueNumber = 0;
    }
    /*
     * parseFloat(null) was NaN but Number(null) is 0: keep a null number
     * with a suffix NaN so it still renders as the bare suffix, not "0a".
     */
    const signedIssue = issueNumber == undefined ? NaN : Number(issueNumber);
    // Pad the magnitude so issue -1 reads "-001", not "0-1".
    const sign = signedIssue < 0 ? "-" : "";
    const floatIssue = Math.abs(signedIssue);
    const intIssue = Math.floor(floatIssue);
    if (zeroPad === undefined) {
      zeroPad = 0;
    }
    if (floatIssue === intIssue) {
      issueStr = String(intIssue);
    } else {
      issueStr = String(floatIssue);
      zeroPad += issueStr.split(".", 2)[1].length + 1;
    }
    issueStr = sign + issueStr.padStart(zeroPad, "0");
  } catch {
    issueStr = "";
  }
  if (issueSuffix) {
    issueStr += issueSuffix;
  }

  return issueStr;
};

export const getIssueName = function (
  { issueNumber, issueSuffix, issueCount }: CountedIssue,
  zeroPad?: number,
) {
  let issueName = "#" + formattedIssue({ issueNumber, issueSuffix }, zeroPad);
  if (issueCount) {
    issueName += ` of ${issueCount}`;
  }
  return issueName;
};

export const getFullComicName = function (
  {
    seriesName,
    volumeName,
    volumeNumberTo,
    issueNumber,
    issueSuffix,
    issueCount,
  }: Comic,
  zeroPad?: number,
) {
  // Format a full comic name from the series on down.
  const fvn = formattedVolumeName(volumeName, volumeNumberTo);
  const issueName = getIssueName(
    { issueNumber, issueSuffix, issueCount },
    zeroPad,
  );
  return [seriesName, fvn, issueName].filter(Boolean).join(" ");
};

export const formattedYearRange = function (
  start?: Title["collectionStartYear"],
  end?: Title["collectionEndYear"],
) {
  // A series run: "1963–1996", open-ended "1963–", "–1996", or one year.
  if (!start && !end) {
    return "";
  }
  return start === end ? String(start) : `${start || ""}–${end || ""}`;
};

export default {
  getFullComicName,
  formattedVolumeName,
  formattedYearRange,
  getIssueName,
};
