-- 讀者回報的錯誤。不存 IP、User-Agent 或任何聯絡方式。
CREATE TABLE reports (
  id         INTEGER PRIMARY KEY AUTOINCREMENT,
  created    TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
  paper      TEXT NOT NULL,           -- 篇號，例如 1998-0014
  section    TEXT,                    -- 選字所在的區塊（title／authors／abstract…）；從連結開啟則為空
  original   TEXT,                    -- 有錯的字句（選字回報時自動帶入）
  correction TEXT,                    -- 應為
  note       TEXT,                    -- 補充說明
  context    TEXT,                    -- 選字前後的文字，方便定位
  status     TEXT NOT NULL DEFAULT 'new'   -- new／done／wontfix
);
CREATE INDEX reports_status ON reports (status, created);
