// 首頁故事的題目（滑過光點時的提示框用）。題目占故事資料的九成，和 story-data.json 分開：
// 首屏不下載，滑鼠第一次在故事畫面上移動時才載入（見 components/story/Story.astro）。首頁以 ?v=內容雜湊 請求。
import { storyTitlesJson } from "../lib/story/story-json";

export function GET() {
  return new Response(storyTitlesJson(), { headers: { "Content-Type": "application/json" } });
}
