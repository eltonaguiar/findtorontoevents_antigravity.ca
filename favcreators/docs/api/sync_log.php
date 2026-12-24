<?php
/**
 * sync_log.php -- Lightweight sync logging include for favcreators API endpoints.
 * PHP 5.2-safe.
 *
 * Include this in any endpoint that writes to user-related tables, then call:
 *   sync_log_write($conn, 'user_notes', 'UPDATE', array('user_id'=>5, 'creator_id'=>'abc'), $row, 'user@email.com');
 *   sync_log_write($conn, 'user_notes', 'DELETE', array('user_id'=>5, 'creator_id'=>'abc'), $tombstone, 'user@email.com');
 *
 * If the sync_changelog table doesn't exist, all calls are silent no-ops.
 */

if (!function_exists('sync_log_write')) {

    function _sync_log_detect_site() {
        $host = isset($_SERVER['HTTP_HOST']) ? $_SERVER['HTTP_HOST'] : '';
        if (strpos($host, 'torontoevent.net') !== false) {
            return 'torontoevent.net';
        }
        return 'findtorontoevents.ca';
    }

    /**
     * @param object $conn       mysqli connection
     * @param string $table      Table name
     * @param string $operation  'INSERT', 'UPDATE', or 'DELETE'
     * @param array  $pk_values  Assoc array of PK columns => values
     * @param mixed  $row_data   Full row as array (for DELETE: snapshot before deletion)
     * @param string $user_email User email for identity resolution
     * @param string $origin     Origin site override (default: auto-detect)
     */
    function sync_log_write($conn, $table, $operation, $pk_values, $row_data, $user_email, $origin) {
        if (!isset($origin) || $origin === null || $origin === '') {
            $origin = _sync_log_detect_site();
        }
        if (!isset($user_email)) {
            $user_email = '';
        }

        // Serialize PK
        $key_parts = array();
        if (is_array($pk_values)) {
            foreach ($pk_values as $col => $val) {
                $key_parts[] = urlencode($col) . '=' . urlencode($val);
            }
        }
        $row_key = implode('&', $key_parts);

        // JSON-encode row data
        $row_data_sql = 'NULL';
        if ($row_data !== null && $row_data !== false) {
            $encoded = json_encode($row_data);
            if ($encoded !== false) {
                $row_data_sql = "'" . $conn->real_escape_string($encoded) . "'";
            }
        }

        // Get sync_version from row data
        $sv = 1;
        if (is_array($row_data) && isset($row_data['sync_version'])) {
            $sv = (int) $row_data['sync_version'];
        }

        $now = gmdate('Y-m-d H:i:s');

        $esc_table  = $conn->real_escape_string($table);
        $esc_op     = $conn->real_escape_string($operation);
        $esc_key    = $conn->real_escape_string($row_key);
        $esc_email  = $conn->real_escape_string($user_email);
        $esc_origin = $conn->real_escape_string($origin);

        // ── Coalesce a never-exported entry for the same row ────────────────
        // A row body is large (user_lists carries the whole creator list, ~175 KB
        // per save) and a destination consumes a row_key once, resolving it by
        // its newest operation: db_sync_apply.php takes an INSERT as an UPDATE
        // when the row exists and returns 'skipped' for a DELETE of a missing
        // row. So an entry that no destination has exported yet can be folded
        // into: the destination ends in the identical state from less data.
        // Only this origin's own pending entries are folded - another site's
        // queued row is that site's write, and its body must reach us intact.
        // Entries already exported somewhere (synced_to set) are never touched:
        // rewriting one would change what a site has applied without
        // re-queueing that site.
        // Field-wise merged tables (scripts/sync/sync_config.php
        // sync_get_aggregate_rules(), e.g. user_visit_days.first_visit_at MIN)
        // need every body: a fold would drop a value the merge still reads.
        $field_merged = array('user_visit_days' => true);

        $pending = null;
        $pending_row = null;
        if (!isset($field_merged[$table])) {
            $pending = @$conn->query(
                "SELECT id, sync_version FROM sync_changelog"
                . " WHERE table_name = '" . $esc_table . "'"
                . " AND row_key = '" . $esc_key . "'"
                . " AND origin_site = '" . $esc_origin . "'"
                . " AND (synced_to IS NULL OR synced_to = '')"
                . " ORDER BY id DESC LIMIT 1");
        }
        if ($pending && $pending->num_rows > 0) {
            $pending_row = $pending->fetch_assoc();
        }
        // Fold only a body whose version is not lower than the queued one. A
        // lower version is an entry db_sync_apply.php would SKIP against a
        // higher local version, so folding it would also erase the queued
        // write it was going to skip past - that body has to reach the
        // destination first.
        if ($pending_row !== null && (int) $sv >= (int) $pending_row['sync_version']) {
            $upd = @$conn->query(
                "UPDATE sync_changelog SET"
                . " operation = '" . $esc_op . "',"
                . " row_data = " . $row_data_sql . ","
                . " user_email = '" . $esc_email . "',"
                . " sync_version = " . (int) $sv . ","
                . " changed_at = '" . $now . "'"
                . " WHERE id = " . (int) $pending_row['id']);
            if ($upd) {
                return;
            }
            // Could not fold it in: fall through to the INSERT so the change
            // is never lost.
        }

        $sql = "INSERT INTO sync_changelog "
             . "(table_name, operation, row_key, row_data, user_email, origin_site, sync_version, changed_at) "
             . "VALUES ("
             . "'" . $esc_table . "', "
             . "'" . $esc_op . "', "
             . "'" . $esc_key . "', "
             . $row_data_sql . ", "
             . "'" . $esc_email . "', "
             . "'" . $esc_origin . "', "
             . $sv . ", "
             . "'" . $now . "'"
             . ")";

        @$conn->query($sql);
    }

    /**
     * Look up a user's email by user_id.
     */
    function sync_get_user_email_local($conn, $user_id) {
        $uid = (int) $user_id;
        if ($uid <= 0) return '';
        $r = @$conn->query("SELECT email FROM users WHERE id = " . $uid . " LIMIT 1");
        if ($r && $r->num_rows > 0) {
            $row = $r->fetch_assoc();
            return isset($row['email']) ? $row['email'] : '';
        }
        return '';
    }

    /**
     * Fetch a row before deletion to store as tombstone.
     */
    function sync_log_fetch_before_delete($conn, $table, $pk_values) {
        $where_parts = array();
        foreach ($pk_values as $col => $val) {
            $where_parts[] = "`" . $conn->real_escape_string($col) . "` = '" . $conn->real_escape_string($val) . "'";
        }
        $where = implode(' AND ', $where_parts);
        $sql = "SELECT * FROM `" . $conn->real_escape_string($table) . "` WHERE " . $where . " LIMIT 1";
        $r = @$conn->query($sql);
        if ($r && $r->num_rows > 0) {
            return $r->fetch_assoc();
        }
        return null;
    }
}
