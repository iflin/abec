// 首頁故事的發表排列順序：story-data.json 與 story-titles.json 的平行陣列都依這個順序，兩個檔案才對得起來。只在建置時執行。
import { presentations, type Presentation } from "../data";

export const TYPE_CODE = { oral: 0, poster: 1, keynote: 2, unknown: 3 } as const;
export const storyOrder = (): Presentation[] => [...presentations()].sort(
  (a, b) => a.year - b.year || TYPE_CODE[a.type] - TYPE_CODE[b.type] || a.id.localeCompare(b.id),
);
