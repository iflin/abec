// 把舊版網站（repo 根目錄的 legacy/）複製到 dist/legacy/，保留舊站瀏覽。
import { cpSync } from "node:fs";
cpSync(new URL("../../legacy/", import.meta.url), new URL("../dist/legacy/", import.meta.url), { recursive: true });
