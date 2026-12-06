// 首頁粒子故事用的精簡資料（內容見 lib/story/story-json.ts；題目另存 story-titles.json，晚一點才載入）。
// 首頁以 ?v=內容雜湊 請求，可以長期快取。
import { storyDataJson } from "../lib/story/story-json";

export function GET() {
  return new Response(storyDataJson(), { headers: { "Content-Type": "application/json" } });
}
