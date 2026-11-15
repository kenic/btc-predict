-- Query-only optimization: no forecast contract, input, or historical row changes.
CREATE INDEX IF NOT EXISTS observations_article_time ON observations(article_id, observed_at);
CREATE INDEX IF NOT EXISTS runs_feed_started ON runs(feed_id, started_at, id);
CREATE INDEX IF NOT EXISTS attempts_run_time ON attempts(run_id, attempted_at, retry_after);
-- Cover the health projection without loading RSS-body table pages.
CREATE INDEX IF NOT EXISTS runs_health_cover ON runs(feed_id, started_at, id, available_at, status, source_json, interval_seconds, entries, rejected, duplicates, http_status, error);
