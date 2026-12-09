#!/usr/bin/env python3
"""
Clear Channel Command Handler

Deletes all messages in a Discord channel (up to 100 at a time due to API limits).
Requires a Discord bot token with MANAGE_MESSAGES permission.

Usage:
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    python clear_channel_command.py <channel_name> [limit]
    python clear_channel_command.py --probe-permissions <channel_name>

Arguments:
    channel_name: Discord channel name/key (master_picks, freshpicks, ...)
    limit: Maximum messages to delete (default: 100, max: 100)

--probe-permissions is a read-only preflight: it resolves the channel and asks
Discord for the bot's *computed* permissions on it (GET /channels/{id} ->
``permissions``), then prints machine-readable PERM_* lines. It never deletes
anything and never fails the build: the workflow decides what to do with the
answer (skip + annotate when MANAGE_MESSAGES is absent, delete when present).

<<<<<<< HEAD
=======
    python clear_channel_command.py <channel_id> [limit]
    
Arguments:
    channel_id: Discord channel ID to clear
    limit: Maximum messages to delete (default: 100, max: 100)

>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
Environment Variables:
    DISCORD_BOT_TOKEN: Discord bot token with MANAGE_MESSAGES permission
"""

import os
import sys
import logging
import requests
from typing import List, Optional

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

DISCORD_API_BASE = "https://discord.com/api/v10"

<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
# Discord permission bits (https://discord.com/developers/docs/topics/permissions)
PERM_MANAGE_MESSAGES = 0x2000          # delete other users' messages / bulk-delete
PERM_VIEW_CHANNEL = 0x400
PERM_READ_MESSAGE_HISTORY = 0x10000

PERM_ADMINISTRATOR = 0x8
def get_bot_user(bot_token: str) -> Optional[dict]:
    """GET /users/@me as the bot (needed for guild-member role lookups)."""
    headers = {'Authorization': f'Bot {bot_token}'}
    try:
        response = requests.get(f"{DISCORD_API_BASE}/users/@me", headers=headers, timeout=10)
        if response.status_code == 200:
            return response.json()
        logger.error(f"GET /users/@me failed: {response.status_code} - {response.text}")
        return None
    except Exception as e:
        logger.error(f"Error fetching bot user: {e}")
        return None


def _get_json(bot_token: str, path: str) -> Optional[object]:
    headers = {'Authorization': f'Bot {bot_token}'}
    try:
        response = requests.get(f"{DISCORD_API_BASE}{path}", headers=headers, timeout=10)
        if response.status_code == 200:
            return response.json()
        logger.error(f"GET {path} failed: {response.status_code} - {response.text}")
        return None
    except Exception as e:
        logger.error(f"Error fetching {path}: {e}")
        return None


def compute_channel_permissions(guild_roles: List[dict], member_role_ids: List[str],
                                channel: dict, guild_id: str,
                                bot_user_id: str) -> Optional[int]:
    """Discord permission math: role perms, then @everyone/role/member overwrites.

    Returns the bot's effective permission bitmask on the channel, or ``None``
    when the data needed is missing. Mirrors Discord's documented algorithm
    (https://discord.com/developers/docs/topics/permissions#permission-hierarchy).
    """
    if not guild_roles:
        return None
    everyone = next((r for r in guild_roles if str(r.get('id')) == str(guild_id)), None)
    if everyone is None:
        return None

    perms = int(everyone.get('permissions') or 0)
    role_by_id = {str(r.get('id')): r for r in guild_roles}
    for rid in member_role_ids:
        role = role_by_id.get(str(rid))
        if role is not None:
            perms |= int(role.get('permissions') or 0)

    if perms & PERM_ADMINISTRATOR:
        # Administrator grants every permission and bypasses overwrites.
        return (1 << 62) - 1

    overwrites = channel.get('permission_overwrites') or []
    everyone_id = str(guild_id)
    member_ids = {str(bot_user_id)}

    def apply(ow: dict, current: int) -> int:
        allow = int(ow.get('allow') or 0)
        deny = int(ow.get('deny') or 0)
        return (current & ~deny) | allow

    for ow in overwrites:
        if str(ow.get('id')) == everyone_id and ow.get('type') == 0:
            perms = apply(ow, perms)

    role_allow = 0
    role_deny = 0
    for ow in overwrites:
        if ow.get('type') == 0 and str(ow.get('id')) in {str(r) for r in member_role_ids}:
            role_allow |= int(ow.get('allow') or 0)
            role_deny |= int(ow.get('deny') or 0)
    perms = (perms & ~role_deny) | role_allow

    for ow in overwrites:
        if ow.get('type') == 1 and str(ow.get('id')) in member_ids:
            perms = apply(ow, perms)

    return perms


def resolve_bot_permissions(bot_token: str, channel: dict) -> tuple:
    """Best-effort authoritative bitmask for the bot on ``channel``.

    Preferred: the ``permissions`` field Discord puts on GET /channels/{id} for
    the invoking bot. Fallback: fetch roles + member and compute the bitmask,
    because Discord omits that field in some responses.
    Returns ``(bitmask_or_None, source)`` where source is 'channel' | 'computed'.
    """
    raw = channel.get('permissions')
    if raw is not None:
        try:
            return int(raw), 'channel'
        except (TypeError, ValueError):
            pass

    guild_id = channel.get('guild_id')
    if not guild_id:
        return None, 'no-guild'
    bot_user = get_bot_user(bot_token)
    if not bot_user or not bot_user.get('id'):
        return None, 'no-bot-user'
    member = _get_json(bot_token, f"/guilds/{guild_id}/members/{bot_user['id']}")
    if not member:
        return None, 'no-member'
    roles = _get_json(bot_token, f"/guilds/{guild_id}/roles")
    if not roles:
        return None, 'no-roles'
    perms = compute_channel_permissions(
        roles, [str(r) for r in (member.get('roles') or [])], channel,
        str(guild_id), str(bot_user['id'])
    )
    if perms is None:
        return None, 'incomplete'
    return perms, 'computed'



<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main

def emit_gha_error(message: str) -> None:
    """Emit a digest-visible GitHub Actions error annotation.

    ``gha_raw_logs`` / failure digests prefer ``::error::`` over a bare exit code.
    Safe locally (prints a line that is ignored outside Actions).
    """
    safe = message.replace("%", "%25").replace("\r", "").replace("\n", "%0A")
    print(f"::error::{safe}", flush=True)


def get_bot_token() -> Optional[str]:
    """Get Discord bot token from environment."""
    token = os.getenv('DISCORD_BOT_TOKEN')
    if not token:
        logger.error("DISCORD_BOT_TOKEN environment variable not set")
        return None
    return token


def get_channel_webhook_url(channel_name: str) -> Optional[str]:
    """Get webhook URL for a channel name."""
    env_vars = {
        'master_picks': 'DISCORD_MASTER_PICKS',
        'freshpicks': 'DISCORD_FRESHPICKS',
        'general': 'DISCORD_GENERAL',
        'notifications': 'DISCORD_NOTIFICATIONS',
        'sandbox': 'DISCORD_SANDBOX',
        'automation': 'DISCORD_WEBHOOK_URL'
    }
    
    env_var = env_vars.get(channel_name.lower())
    if env_var:
        return os.getenv(env_var)
    return None


def extract_channel_id_from_webhook(webhook_url: str) -> Optional[str]:
    """Extract channel ID from webhook URL."""
    # Webhook URL format: https://discord.com/api/webhooks/{webhook_id}/{token}
    # We can't get channel ID from webhook URL directly without API call
    # Need to fetch webhook info
    try:
        response = requests.get(webhook_url, timeout=10)
        if response.status_code == 200:
            data = response.json()
            return data.get('channel_id')
    except Exception as e:
        logger.error(f"Error fetching webhook info: {e}")
    return None


def get_channel_id(channel_name: str) -> Optional[str]:
    """Get channel ID from channel name using webhook."""
    webhook_url = get_channel_webhook_url(channel_name)
    if not webhook_url:
        logger.error(f"No webhook configured for channel: {channel_name}")
        return None
    
    return extract_channel_id_from_webhook(webhook_url)


def get_messages(bot_token: str, channel_id: str, limit: int = 100) -> Optional[List[dict]]:
    """Fetch messages from a channel.

    Returns the message list, ``[]`` for a genuinely empty channel, or ``None``
    when the fetch failed (403/transport). The two must not be conflated: a
    permission failure is not "nothing to delete" — see clear_channel().
    """
    headers = {
        'Authorization': f'Bot {bot_token}',
        'Content-Type': 'application/json'
    }
    
    url = f"{DISCORD_API_BASE}/channels/{channel_id}/messages"
    params = {'limit': min(limit, 100)}
    
    try:
        response = requests.get(url, headers=headers, params=params, timeout=10)
        if response.status_code == 200:
            messages = response.json()
            logger.info(f"Fetched {len(messages)} messages from channel {channel_id}")
            return messages
        elif response.status_code == 403:
            logger.error(
                f"Bot lacks permission to read messages in channel {channel_id}: "
                f"grant VIEW_CHANNEL + READ_MESSAGE_HISTORY"
            )
            return None
        else:
            logger.error(f"Error fetching messages: {response.status_code} - {response.text}")
            return None
    except Exception as e:
        logger.error(f"Error fetching messages: {e}")
        return None


def bulk_delete_messages(bot_token: str, channel_id: str, message_ids: List[str]) -> bool:
    """Bulk delete messages (up to 100 at a time)."""
    if not message_ids:
        logger.info("No messages to delete")
        return True
    
    headers = {
        'Authorization': f'Bot {bot_token}',
        'Content-Type': 'application/json'
    }
    
    url = f"{DISCORD_API_BASE}/channels/{channel_id}/messages/bulk-delete"
    payload = {'messages': message_ids[:100]}  # Max 100 at a time
    
    try:
        response = requests.post(url, headers=headers, json=payload, timeout=10)
        if response.status_code == 204:
            logger.info(f"Successfully deleted {len(payload['messages'])} messages")
            return True
        elif response.status_code == 403:
            # 2026-11-27: this is the failure the workflow kept hitting (run 45875893722).
            # A webhook can post to a channel the bot cannot moderate, so "the bot posts
            # here fine" does not imply it may delete here. Name the grant, not just the code.
            logger.error(
                f"Bot lacks permission to delete messages in channel {channel_id}: grant "
                f"MANAGE_MESSAGES to the bot on that channel (channel -> Edit Channel -> "
                f"Permissions -> bot role -> Manage Messages)"
            )
            return False
        elif response.status_code == 429:
            logger.error("Rate limited by Discord API")
            return False
        else:
            logger.error(f"Error deleting messages: {response.status_code} - {response.text}")
            return False
    except Exception as e:
        logger.error(f"Error deleting messages: {e}")
        return False


def delete_single_message(bot_token: str, channel_id: str, message_id: str) -> bool:
    """Delete a single message (fallback for older messages)."""
    headers = {
        'Authorization': f'Bot {bot_token}',
        'Content-Type': 'application/json'
    }
    
    url = f"{DISCORD_API_BASE}/channels/{channel_id}/messages/{message_id}"
    
    try:
        response = requests.delete(url, headers=headers, timeout=10)
        return response.status_code == 204
    except Exception as e:
        logger.error(f"Error deleting message {message_id}: {e}")
        return False


<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
def get_channel_object(bot_token: str, channel_id: str) -> Optional[dict]:
    """GET /channels/{id} as the bot.

    For a bot token Discord fills ``permissions`` with the bot's *computed*
    permissions on that channel (role perms + channel overwrites), which is the
    authoritative answer to "may this bot delete messages here?" without
    attempting a destructive call.
    """
    headers = {'Authorization': f'Bot {bot_token}'}
    try:
        response = requests.get(
            f"{DISCORD_API_BASE}/channels/{channel_id}", headers=headers, timeout=10
        )
        if response.status_code == 200:
            return response.json()
        logger.error(
            f"GET /channels/{channel_id} failed: {response.status_code} - {response.text}"
        )
        return None
    except Exception as e:
        logger.error(f"Error fetching channel {channel_id}: {e}")
        return None


def has_perm(permissions: Optional[int], bit: int) -> Optional[bool]:
    """Test a permission bit; ``None`` when Discord did not report permissions."""
    if permissions is None:
        return None
    return bool(permissions & bit)


def probe_permissions(channel_name: str) -> dict:
    """Read-only permission preflight. Never deletes, never raises."""
    out = {
        'status': 'error',           # ok | error
        'channel': channel_name,
        'channel_id': '',
        'manage_messages': 'unknown',  # true | false | unknown
        'source': '',
        'bitmask': '',
        'detail': '',
    }
    bot_token = get_bot_token()
    if not bot_token:
        out['detail'] = 'DISCORD_BOT_TOKEN not set'
        return out

    channel_id = get_channel_id(channel_name)
    if not channel_id:
        out['detail'] = f'could not resolve channel id for {channel_name} (webhook unset or unreachable)'
        return out
    out['channel_id'] = str(channel_id)

    channel = get_channel_object(bot_token, str(channel_id))
    if channel is None:
        out['detail'] = f'GET /channels/{channel_id} failed (404/403/transport)'
        return out

    out['status'] = 'ok'
    out['channel_name'] = channel.get('name') or ''
    perms, source = resolve_bot_permissions(bot_token, channel)
    out['source'] = source
    if perms is None:
        # Could not establish the bitmask (no guild, missing member/roles). Do not
        # guess "denied": the workflow falls back to a real delete attempt.
        out['detail'] = (
            f'could not determine bot permissions on this channel (source={source}); '
            f'proceeding without a permission verdict'
        )
        return out

    out['bitmask'] = str(perms)
    out['manage_messages'] = 'true' if has_perm(perms, PERM_MANAGE_MESSAGES) else 'false'
    out['view_channel'] = 'true' if has_perm(perms, PERM_VIEW_CHANNEL) else 'false'
    out['read_message_history'] = 'true' if has_perm(perms, PERM_READ_MESSAGE_HISTORY) else 'false'
    if out['manage_messages'] == 'false':
        out['detail'] = (
            'bot lacks MANAGE_MESSAGES on this channel - grant it in Discord '
            '(channel -> Edit Channel -> Permissions -> bot role -> Manage Messages)'
        )
    else:
        out['detail'] = 'bot holds MANAGE_MESSAGES on this channel'
    return out


def probe_main(channel_name: str) -> None:
    """Print the probe result as KEY=VALUE lines and exit 0 (never red)."""
    result = probe_permissions(channel_name)
    print(f"PROBE_CHANNEL={result['channel']}")
    print(f"PROBE_CHANNEL_ID={result['channel_id']}")
    print(f"PROBE_STATUS={result['status']}")
    print(f"PERM_MANAGE_MESSAGES={result['manage_messages']}")
    print(f"PROBE_BITMASK={result['bitmask']}")
    print(f"PROBE_SOURCE={result.get('source', '')}")
    print(f"PROBE_DETAIL={result['detail'].replace(chr(10), ' ')}")
    logger.info(
        f"permission probe: #{result['channel']} manage_messages={result['manage_messages']} "
        f"({result['detail']})"
    )
    sys.exit(0)


<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
def clear_channel(channel_name: str, limit: int = 100) -> dict:
    """
    Clear messages from a channel.
    
    Returns:
        Dict with status and details
    """
    result = {
        'success': False,
        'channel': channel_name,
        'deleted': 0,
        'errors': [],
        'message': ''
    }
    
    # Get bot token
    bot_token = get_bot_token()
    if not bot_token:
        result['errors'].append("DISCORD_BOT_TOKEN not set")
        result['message'] = "Bot token not configured"
        return result
    
    # Get channel ID
    channel_id = get_channel_id(channel_name)
    if not channel_id:
        result['errors'].append(f"Could not get channel ID for {channel_name}")
        result['message'] = f"Channel {channel_name} not found"
        return result
    
    logger.info(f"Clearing channel {channel_name} (ID: {channel_id})")
    
    # Fetch messages. None means the read failed; [] means the channel is empty.
    # Treating a 403 read as "nothing to delete" reported success on a permission
    # failure and hid it from the workflow, so the two cases are now separate.
    messages = get_messages(bot_token, channel_id, limit)
    if messages is None:
        result['errors'].append(
            f"Bot cannot read channel {channel_id}: grant VIEW_CHANNEL and READ_MESSAGE_HISTORY"
        )
        result['message'] = f"Permission denied reading #{channel_name} ({channel_id})"
        return result
    if not messages:
        result['message'] = f"#{channel_name} is already empty"
        result['success'] = True  # Nothing to delete is still success
        return result
    
    # Filter messages that can be bulk deleted (must be < 14 days old)
    from datetime import datetime, timedelta
    cutoff_date = datetime.utcnow() - timedelta(days=13)  # 13 days to be safe
    
    bulk_deletable = []
    old_messages = []
    
    for msg in messages:
        msg_id = msg.get('id')
        msg_timestamp = msg.get('timestamp')
        
        if msg_timestamp:
            try:
                # Discord snowflake to timestamp approximation
                # Messages older than 14 days can't be bulk deleted
                msg_time = datetime.fromisoformat(msg_timestamp.replace('Z', '+00:00').replace('+00:00', ''))
                if msg_time >= cutoff_date:
                    bulk_deletable.append(msg_id)
                else:
                    old_messages.append(msg_id)
            except:
                bulk_deletable.append(msg_id)  # Assume deletable if can't parse
        else:
            bulk_deletable.append(msg_id)
    
    logger.info(f"Bulk deletable: {len(bulk_deletable)}, Old messages: {len(old_messages)}")
    
    # Bulk delete recent messages
    deleted_count = 0
    if bulk_deletable:
        if bulk_delete_messages(bot_token, channel_id, bulk_deletable):
            deleted_count += len(bulk_deletable)
        else:
            # Try individual deletion as fallback
            logger.warning("Bulk delete failed, trying individual deletion")
            for msg_id in bulk_deletable:
                if delete_single_message(bot_token, channel_id, msg_id):
                    deleted_count += 1
    
    # Note: Old messages (>14 days) need to be deleted individually
    # But this is slow and rate-limited, so we skip them for now
    if old_messages:
        logger.warning(f"{len(old_messages)} messages are too old for bulk delete (14+ days)")
        result['errors'].append(f"{len(old_messages)} old messages skipped (14+ days)")

    if deleted_count == 0 and bulk_deletable:
        result['errors'].append(
            "nothing was deleted - the bot most likely lacks MANAGE_MESSAGES in this channel"
        )
    
    result['success'] = deleted_count > 0 or len(messages) == 0
    result['deleted'] = deleted_count
    result['total_found'] = len(messages)
    result['message'] = f"Deleted {deleted_count}/{len(messages)} messages from #{channel_name}"
    
    return result


def send_confirmation_webhook(channel_name: str, result: dict) -> bool:
    """Send confirmation message to the channel after clearing."""
    webhook_url = get_channel_webhook_url(channel_name)
    if not webhook_url:
        return False
    
    color = 0x2ecc71 if result['success'] else 0xe74c3c
    
    embed = {
        'title': 'Channel Cleared',
        'description': result['message'],
        'color': color,
        'fields': []
    }
    
    if result.get('errors'):
        embed['fields'].append({
            'name': 'Notes',
            'value': '\n'.join(result['errors']),
            'inline': False
        })
    
    payload = {'embeds': [embed]}
    
    try:
        response = requests.post(webhook_url, json=payload, timeout=10)
        return response.status_code == 204
    except Exception as e:
        logger.error(f"Error sending confirmation: {e}")
        return False


def main():
    """Main entry point for command."""
    if len(sys.argv) < 2:
        print("Usage: python clear_channel_command.py <channel_name> [limit]")
        print("Example: python clear_channel_command.py master_picks 50")
        sys.exit(1)
    
<<<<<<< HEAD
<<<<<<< HEAD
=======
>>>>>>> origin/main
    if sys.argv[1] in ('--probe-permissions', '--probe'):
        if len(sys.argv) < 3:
            print("Usage: python clear_channel_command.py --probe-permissions <channel_name>")
            sys.exit(1)
        probe_main(sys.argv[2])
        return

<<<<<<< HEAD
=======
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
>>>>>>> origin/main
    channel_name = sys.argv[1]
    limit = 100
    
    if len(sys.argv) > 2:
        try:
            limit = int(sys.argv[2])
            limit = max(1, min(limit, 100))  # Clamp between 1-100
        except ValueError:
            print(f"Invalid limit: {sys.argv[2]}")
            sys.exit(1)
    
    # Safety confirmation for destructive operation
    if os.getenv('SKIP_CONFIRM') != 'true':
        print(f"WARNING: This will delete up to {limit} messages from #{channel_name}")
        print("Set SKIP_CONFIRM=true to skip this prompt in CI/CD")
        # In GitHub Actions, we can't prompt, so require the env var
        if os.getenv('GITHUB_ACTIONS') == 'true':
            print("Running in GitHub Actions - set SKIP_CONFIRM=true to proceed")
            sys.exit(1)
    
    result = clear_channel(channel_name, limit)
    
    # Send confirmation
    send_confirmation_webhook(channel_name, result)
    
    # Print result
    print(result['message'])
    if result['errors']:
        for error in result['errors']:
            print(f"  Error: {error}")

    if not result['success']:
        # Actionable annotation for GHA digests. External Discord grant — this
        # repo cannot grant MANAGE_MESSAGES; an operator must do it in Discord.
        detail_parts = list(result.get('errors') or [])
        if not detail_parts:
            detail_parts.append(result.get('message') or 'clear failed')
        detail = '; '.join(detail_parts)
        if 'MANAGE_MESSAGES' not in detail and 'VIEW_CHANNEL' not in detail:
            detail = (
                f"{detail} — Discord 403 is usually missing MANAGE_MESSAGES on "
                f"the bot role for #{channel_name} (channel Permissions). "
                f"Repo cannot grant Discord perms; operator must."
            )
        emit_gha_error(f"clear-channel-command: {detail}")
    
    sys.exit(0 if result['success'] else 1)


if __name__ == '__main__':
<<<<<<< HEAD
<<<<<<< HEAD
    main()
=======
    main()
>>>>>>> 2ee496ca9b7dd054473e203a6ca2376cfbab3f2f
=======
    main()
>>>>>>> origin/main
