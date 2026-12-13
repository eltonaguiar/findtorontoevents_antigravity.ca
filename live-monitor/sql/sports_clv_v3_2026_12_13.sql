-- sports_clv_v3_2026_12_13.sql
--
-- Closing-line capture, part 1 of 3: the bet-CLV ledger.
--
-- Why a new table: `lm_sports_clv` cannot express a bet-CLV test. It has
-- opening/closing prices per (event, book, market, outcome) but no column for
-- the price *we took*, no no-vig fair probability, and its unique key
-- (event_id, bookmaker_key, market, outcome_name) omits outcome_point, so a
-- spread at -3.5 and the same spread at -4.5 collapse onto one row. It is a
-- per-book line-movement table, not a per-bet ledger.
--
-- This table is the frozen row shape from §8 of
--   deliverables/sports_clv/PREREGISTRATION_sports_clv_2026-12-13.md
-- flattened to columns (the JSON nests `venue`, `sharp_snapshot_at_entry` and
-- `sharp_snapshot_at_close`).
--
-- Idempotent: safe to re-run. Additive only — it does NOT touch lm_sports_clv
-- or any existing table.
--
-- Apply:
--   mysql -h mysql.50webs.com -u ejaguiar1_sportsbet -p ejaguiar1_sportsbet \
--     < live-monitor/sql/sports_clv_v3_2026_12_13.sql

CREATE TABLE IF NOT EXISTS `lm_sports_clv_bets` (
  `bet_id` varchar(64) NOT NULL,
  `registered_at` date NOT NULL,
  `event_id` varchar(100) NOT NULL,
  `sport` varchar(50) NOT NULL DEFAULT '',
  `league` varchar(80) NOT NULL DEFAULT '',
  `home_team` varchar(100) NOT NULL DEFAULT '',
  `away_team` varchar(100) NOT NULL DEFAULT '',
  `commence_time` datetime NOT NULL,
  `market` varchar(20) NOT NULL DEFAULT 'h2h',
  `selection` varchar(100) NOT NULL DEFAULT '',
  `point` decimal(8,2) DEFAULT NULL,
  `taken_price` decimal(10,4) NOT NULL DEFAULT '0.0000',
  `taken_at` datetime NOT NULL,
  `soft_book` varchar(50) NOT NULL DEFAULT '',
  `soft_book_available_at` datetime DEFAULT NULL,
  `sharp_book` varchar(50) NOT NULL DEFAULT 'pinnacle',
  `sharp_entry_selection` decimal(10,4) DEFAULT NULL,
  `sharp_entry_other` decimal(10,4) DEFAULT NULL,
  `sharp_close_selection` decimal(10,4) DEFAULT NULL,
  `sharp_close_other` decimal(10,4) DEFAULT NULL,
  `closing_snapshot_at` datetime DEFAULT NULL,
  `snapshot_count_24h` int DEFAULT NULL,
  `devig_method` varchar(20) NOT NULL DEFAULT 'proportional',
  `p_fair_entry` decimal(8,6) DEFAULT NULL,
  `p_fair_close` decimal(8,6) DEFAULT NULL,
  `entry_ev` decimal(8,6) DEFAULT NULL,
  `clv_fair` decimal(8,6) DEFAULT NULL,
  `clv_raw_vs_sharp` decimal(8,6) DEFAULT NULL,
  `overround_entry` decimal(8,6) DEFAULT NULL,
  `overround_close` decimal(8,6) DEFAULT NULL,
  `venue_eligible` tinyint NOT NULL DEFAULT '0',
  `venue_reasons` text,
  `venue_quarantined` tinyint NOT NULL DEFAULT '0',
  `stake_pct` decimal(8,6) DEFAULT NULL,
  `result` varchar(20) DEFAULT NULL,
  `pnl_pct` decimal(10,6) DEFAULT NULL,
  `bankroll_after` decimal(14,4) DEFAULT NULL,
  `created_at` datetime NOT NULL,
  `updated_at` datetime NOT NULL,
  PRIMARY KEY (`bet_id`),
  KEY `idx_bets_registered` (`registered_at`),
  KEY `idx_bets_sport_commence` (`sport`,`commence_time`),
  KEY `idx_bets_closing_snapshot` (`closing_snapshot_at`),
  KEY `idx_bets_result` (`result`)
) ENGINE=MyISAM DEFAULT CHARSET=utf8mb3;
