// 標題排印（建置時執行）：中文依詞斷行、學名斜體。
import { sciHTML } from "./species";

const CJK = /[㐀-鿿豈-﫿]/;
const seg = new Intl.Segmenter("zh-Hant", { granularity: "word" });
const MARK = "\u0001";

/** 在詞與詞之間插入斷行點（<wbr>），配合 CSS 的 word-break: keep-all，長標題就不會在詞中間換行。
 *  斷詞辨識不出的罕用字（例如「蠵」）會被切成單字：連續的單字最多併成 4 字一組，避免把「綠蠵龜」拆開。 */
export function titleHTML(text: string): string {
  const units: { s: string; singles: boolean }[] = [];
  for (const { segment: p } of seg.segment(text)) {
    const single = p.length === 1 && CJK.test(p);
    const last = units[units.length - 1];
    if (single && last?.singles && last.s.length < 4) last.s += p;
    else units.push({ s: p, singles: single });
  }
  let out = "";
  for (let i = 0; i < units.length; i++) {
    out += units[i].s;
    const a = units[i].s.slice(-1), b = units[i + 1]?.s[0];
    if (b && CJK.test(a) && CJK.test(b)) out += MARK;
  }
  return sciHTML(out).replaceAll(MARK, "<wbr>");
}
