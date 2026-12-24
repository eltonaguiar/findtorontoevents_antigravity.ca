<?php
/**
 * fold_probe_verdict.php -- the decision half of db_diag_fold_probe.php.
 * PHP 5.2-safe: no closures, no short array syntax, no ?:, no ??.
 *
 * Split out so the rule that turns three saves into one word ("folded" /
 * "appending") is testable without a database, a host, or HTTP. The probe's
 * measurements are only readable if that rule is itself under test.
 */

if (!function_exists('fold_probe_verdict')) {

    /**
     * @param array $saves Three entries, one per save, each:
     *   revision, rows_before, rows_after, ids_after,
     *   changelog_sync_version_after, changed_at_after, queued_body_rev_after
     * @param array $final Row state after the third save:
     *   rows, ids, changelog_sv, changed_at, body_bytes
     * @return array verdict flags plus the numbers they were decided from
     */
    function fold_probe_verdict($saves, $final) {
        $v = array(
            'saves' => count($saves),
            'rows_after_three_saves' => (int) $final['rows'],
            'distinct_ids' => count(array_unique($final['ids'])),
            'fold_ok' => false,
            'changed_at_advanced' => false,
            'body_matches_latest_revision' => false,
            'reason' => '',
        );

        if (count($saves) !== 3) {
            $v['reason'] = 'probe did not complete three saves';
            return $v;
        }

        // Folding rewrites one pending row: three bodies in, one row out, and
        // that row carries the newest sync_version. Appending leaves three rows
        // and three ids -- the defect this probe exists to catch.
        if (count($final['ids']) !== 1 || (int) $final['rows'] !== 1) {
            $v['reason'] = 'three saves left ' . (int) $final['rows']
                . ' sync_changelog rows (ids ' . implode(',', $final['ids'])
                . '); appending would give 3, folding gives 1';
            return $v;
        }
        if ((int) $final['changelog_sv'][0] !== 3) {
            $v['reason'] = 'the one row carries sync_version '
                . (int) $final['changelog_sv'][0] . '; expected 3';
            return $v;
        }
        $v['fold_ok'] = true;

        // Every save must have republished ITS body into the queued row. Bumping
        // the version while leaving rev1 queued would export a stale list.
        $stale = array();
        foreach ($saves as $s) {
            if ((int) $s['queued_body_rev_after'] !== (int) $s['revision']) {
                $stale[] = 'save ' . (int) $s['revision'] . ' left rev'
                    . ($s['queued_body_rev_after'] === null ? '?' : (int) $s['queued_body_rev_after'])
                    . ' queued';
            }
        }
        $v['body_matches_latest_revision'] = count($stale) === 0;

        // A fold that kept the original changed_at would hide how long the write
        // has been waiting, so the timestamp has to move (saves are a second apart).
        $first_at = $saves[0]['changed_at_after'];
        $last_at = $saves[2]['changed_at_after'];
        $v['changed_at_advanced'] = (count($first_at) === 1 && count($last_at) === 1
            && $last_at[0] > $first_at[0]);

        if (!$v['body_matches_latest_revision']) {
            $v['reason'] = implode('; ', $stale);
        } elseif (!$v['changed_at_advanced']) {
            $v['reason'] = 'the folded row kept its original changed_at';
        } else {
            $v['reason'] = 'three saves wrote one row, republished with each newest body';
        }
        return $v;
    }
}
