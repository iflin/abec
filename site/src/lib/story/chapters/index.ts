// 首頁故事的章節順序。新增章節：寫一個 Chapter 模組，加到這裡，並在 Story.astro 加對應的文字段落
// （段落的 data-chapter 必須與 id 相同、順序一致）。
import { cloud } from "./cloud";
import { growth } from "./growth";
import { terrain } from "./terrain";
import { people } from "./people";
import { taxaClusters, taxaTime } from "./taxa";
import { topics } from "./topics";
import { finale } from "./finale";

// 地形章放在後段：地形貼圖較大（約 550 KB），讀者開始捲動後才在背景下載，到這一章時早已載好
export const CHAPTERS = [cloud, growth, people, taxaClusters, taxaTime, topics, terrain, finale];
