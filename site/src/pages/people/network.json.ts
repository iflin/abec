// 互動合作關係圖的資料檔；內容見 lib/network-data.ts。
import { networkJson } from "../../lib/network-data";

export function GET() {
  return new Response(networkJson(), { headers: { "Content-Type": "application/json" } });
}
