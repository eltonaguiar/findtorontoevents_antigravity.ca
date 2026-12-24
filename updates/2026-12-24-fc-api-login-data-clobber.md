# fc/api login rejected every real account: `ensure_tables.php` overwrote the request body

`POST /fc/api/login.php` answered `{"error":"User not found"}` for every real user row,
while `POST /fc/api/login_email.php` found the **same row** with the **same credentials**.
The database was never wrong; the query was. The same include also left the FriendTracker
read endpoints returning an empty 200.

## Reproduced on the live host

Each probe 9 s apart, no export running. A throwaway account was registered first so a
freshly-written row could be tested by both endpoints.

| request | result |
|---|---|
| `POST ft_register.php` `ompdiag…@example.invalid` | `{"id":18,…}` 200 - row written |
| `POST login.php` with those exact credentials | `{"error":"User not found"}` 200 |
| `POST login_email.php` with those exact credentials | `{"id":18,…}` 200 |
| `POST login.php` `bob`/`bob` (seeded by `ensure_tables.php:117`) | `{"error":"User not found"}` |
| `POST login.php` `johndoe`/`password123` (seeded at `:123`) | `{"error":"User not found"}` |
| `POST login.php` `admin` backdoor (checked **before** the include) | user object 200 |
| `GET db_test.php` | `{"ok":true,"php":"5.2.17"}` - DB reachable |
| `GET get_my_creators.php` | 129-creator guest list - DB readable |
| `GET ft_test_db.php` | **200, 0 bytes**, `PHP/5.2.17` |

Two endpoints, one row, opposite answers, and the one that works is the one that does not
include `ensure_tables.php`. That localises the fault to the include.

## Cause

`ensure_tables.php` is a plain `include`, so it runs in the **caller's** variable scope.
For its guest-list seed check it did:

```php
$row = $r->fetch_assoc();
$data = json_decode($row['creators'], true);   // ← clobbers the caller's request body
```

`$data` is the decoded request body in eight of the fifteen includers. In `login.php` the
order is: decode body into `$data` (line 20) → `require ensure_tables.php` (line 44) → read
`$data['email']` (line 46). By line 46 `$data` is the **guest creators array**, so:

```php
$email = $conn->real_escape_string($data['email']);  // key absent -> ''
$query = "SELECT … FROM users WHERE email = ''";     // matches nothing
```

and `login.php:52`'s `if ($result && $result->num_rows > 0)` cannot tell a failed query
from an empty one, so both fall through to `User not found`.

The admin backdoor sits at line 29, before the include, which is why it kept working.

This is a **regression**: `c56f1af9ee` fixed exactly this, and `updates/index.html:316`
still describes it ("the include overwrote `$data` … producing `WHERE email = ''`").

### Blast radius

Thirteen of the fifteen includers read `$data` after the include and were all silently
reading the guest array: `login.php`, `save_creators.php`, `save_events.php`,
`ft_delete_event.php`, `ft_delete_friend.php`, `ft_delete_hangout.php`,
`ft_log_hangout.php`, `ft_save_event.php`, `ft_save_friend.php`,
`ft_get_events.php`, `ft_get_friends.php`, `get_my_events.php`,
`get_all_followed_creators.php`.

## Second, independent defect

`JSON_PRETTY_PRINT` was added in **PHP 5.4**; the host runs **5.2.17**. With
`error_reporting(0)` the undefined constant is a fatal the client cannot see, so the
endpoint returns HTTP 200 with a **zero-length** body. Present in `ft_test_db.php`,
`ft_get_events.php`, `ft_get_friends.php` - the FriendTracker read paths, dead for any
caller that gets past the session gate.

## Fix

- `ensure_tables.php` decodes into `$guest_list`, not `$data`. The variable that can no
  longer shadow a caller is named for what it is.
- `login.php` checks `isset($data['email']) && isset($data['password'])` immediately after
  the includes, so a body that goes missing again is reported as a missing body instead of
  as a non-existent user.
- `login.php` accepts `md5($password)` as well as the stored plaintext. `ft_register.php:32`
  and `login_email.php:32` store `md5`; `ensure_tables.php:117,123` seeds the plaintext
  itself. Without this, accounts created through the SPA could not log in here even after
  the clobber was gone. (`hash_equals` is 5.6+, so no.)
- `json_encode($response, JSON_PRETTY_PRINT)` → `json_encode($response)` in all three.

## Verification

Real `php` 8.3 with a stubbed `$conn`, replaying `login.php`'s include order at the pre-fix
tree and at the fix:

| case | before | after |
|---|---|---|
| body after include | `''` → `WHERE email = ''` | `'bob'` → `WHERE email = 'bob'` |
| `bob`/`bob` | `User not found` | user object |
| `johndoe`/`password123` | `User not found` | user object |
| md5-stored row | `User not found` | user object |
| wrong password | - | `Invalid credentials` |
| missing password key | `User not found` | `Email and password required` |

`php -l` clean on all five changed files. `tests/test_fc_api_include_scope.py` (4 tests)
fails against the pre-fix source and passes after - it pins the include-scope contract, the
body guard, both password encodings and the absence of PHP 5.4-only constants. Repo lint
gate (`ruff check --select E9,F63,F7,F821`) clean; `tools/f821_gate.py` OK (6527 files).

## Residual risk

The guest-list seed still runs on every includer, and it is the only reason a request to
`login.php` writes to `user_lists` at all. Scoping the include body inside a function would
make shadowing structurally impossible; that was left out here to keep the hotfix
reviewable, and is pinned by the test instead.
