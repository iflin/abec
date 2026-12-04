-- 每日通知信（workers/report-digest）寄出後記下時間，避免重複通知
ALTER TABLE reports ADD COLUMN notified TEXT;
