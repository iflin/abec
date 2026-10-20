// 非同步字型：字型 CSS 以 media="print" 下載（不阻擋繪製），下載完成後改為 all。
const link = document.getElementById("font-css") as HTMLLinkElement | null;
if (link) {
  if (link.sheet) link.media = "all";
  else link.addEventListener("load", () => (link.media = "all"), { once: true });
}
