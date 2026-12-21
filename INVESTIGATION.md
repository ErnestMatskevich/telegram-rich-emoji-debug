# Server-side loss of custom emoji in inline Rich Messages after editing

**Investigation date:** 20–21 December 2026  
**Status:** Reproduced; evidence strongly indicates server-side loss of custom emoji. Exact root cause unknown.

Related upstream reports: [tdlib/telegram-bot-api#880](https://github.com/tdlib/telegram-bot-api/issues/880) (inline editing) and [#904](https://github.com/tdlib/telegram-bot-api/issues/904) (supergroups and reply context). This investigation provides additional evidence for existing reports rather than claiming discovery of a new bug.

## Summary

Editing an inline Rich Message via `editMessageText` can replace a custom emoji with its Unicode fallback when the original inline message is a standalone message in a supergroup or channel. In the same chat, an inline message sent as a reply retains the custom emoji after editing.

The issue reproduces using both the cloud Bot API and a self-hosted build of the official Bot API and TDLib. A diagnostic build confirms that the public test emoji ID is present in the serialized outgoing MTProto RPC in both cases. An independent user-authorized MTProto read of the edited messages confirms that the standalone message no longer contains a `textCustomEmoji` node, whereas the reply retains it.

This is not merely a rendering difference in the original Telegram client.

## Environment and reproducibility

- Minimal test bot: [@RichEmojiDebugBot](https://t.me/RichEmojiDebugBot).
- Test harness: [bot/emoji_debug.py](bot/emoji_debug.py), Python standard-library HTTP requests, without aiogram, posters, a database or the Watch Tracker backend.
- Bot API cloud endpoint: `https://api.telegram.org`.
- Self-hosted baseline: official upstream sources, compiled in Release mode on Railway, accessed over loopback HTTP. See [Dockerfile](Dockerfile) and [scripts/build.sh](scripts/build.sh).
- Upstream Bot API commit: [`5df614c91dab8662cfbb24a501ec89949fdcfebb`](https://github.com/tdlib/telegram-bot-api/commit/5df614c91dab8662cfbb24a501ec89949fdcfebb).
- Upstream TDLib commit: [`f10611ee1f03f91ddae8185483a1ccfd3d664668`](https://github.com/tdlib/td/commit/f10611ee1f03f91ddae8185483a1ccfd3d664668).
- Unmodified baseline experiment repository revision: [`e1955a9789fd4891e5b4ae6aedbeb89ed92f498a`](https://github.com/ErnestMatskevich/telegram-rich-emoji-debug/tree/e1955a9789fd4891e5b4ae6aedbeb89ed92f498a).
- Instrumented experiment revision: [`45913504319edd437d26c9861c68b061f869292c`](https://github.com/ErnestMatskevich/telegram-rich-emoji-debug/tree/45913504319edd437d26c9861c68b061f869292c).
- Independent verification: Python Telethon, using a temporary user session. Exact installed Telethon version and original Telegram client version were not recorded.
- Public test custom emoji document ID: `5276324072815375359` ([emoji pack](https://t.me/addemoji/WatchTrackerProgressBar)); fallback: ❤️.

The original issue was encountered while developing Watch Tracker with inline interactive movie polls. The minimal harness excludes its application-specific code and media handling.

## Steps to reproduce (inline mode)

1. In a supergroup where the issue occurs, type `@RichEmojiDebugBot test` and select **Debug: html**.
2. Send the inline result as a standalone message. Observe the custom emoji before editing.
3. Press **Edit message**. Observe that the revision increases, but the custom emoji is replaced by the Unicode fallback.
4. In the same supergroup, reply to an existing message, invoke the same inline query and select the same HTML result.
5. Press **Edit message** on the reply. Observe that the revision increases and the custom emoji remains.

The callback obtains the `inline_message_id` and calls `editMessageText` with that ID and a new `rich_message`. There is no automatic edit on send or fallback retry. The callback changes the revision, not the emoji ID.

Example of the actual test payload for the first edit (inline message ID is a placeholder):

```json
{
  "inline_message_id": "<INLINE_MESSAGE_ID>",
  "rich_message": {
    "html": "<h2>Rich Emoji Debug</h2><p><tg-emoji emoji-id=\"5276324072815375359\">❤️</tg-emoji> Revision: 1</p><p><tg-button type=\"callback_data\" style=\"primary\" data=\"emoji-debug:html:1\">Edit message</tg-button></p>"
  }
}
```

**Expected:** In equivalent messages in the same chat, the custom emoji should remain present after editing, irrespective of whether the original message was a reply.

**Actual:** The API accepts both edits; the standalone message loses the custom emoji, while the reply retains it.

## Experiment 1: Cloud Bot API

The following matrix records visual observations from the minimal reproduction. The corresponding formats are available as four inline results in the harness.

| Input format | Basic group | Supergroup, standalone | Supergroup, reply |
|---|---|---|---|
| HTML | Preserved | Fallback | Preserved |
| HTML + skip_entity_detection | Preserved | Fallback | Preserved |
| Structured blocks | Preserved | Fallback | Preserved |
| Blocks + skip_entity_detection | Preserved | Fallback | Preserved |

29 edit calls in this initial test series succeeded. The visual outcomes were recorded in the client, not inferred from the successful API responses. Channel observations also showed loss in standalone messages and preservation in replies; the full four-format matrix above was not recorded separately for channels.

## Experiment 2: Self-hosted, unmodified Bot API

The test bot was migrated from the cloud Bot API to a self-hosted build of the pinned official sources. The same issue reproduced without diagnostic patches.

| Inline message context | Cloud Bot API | Self-hosted Bot API |
|---|---|---|
| Basic group, standalone | Preserved | Preserved |
| Supergroup, standalone | Fallback | Fallback |
| Same supergroup, reply | Preserved | Preserved |
| Channel, standalone | Fallback | Fallback |
| Channel, reply | Preserved | Preserved |

This rules out a difference specific to the public HTTP endpoint as a necessary condition for reproducing the issue. Both builds still communicate with Telegram's backend; they are not independent Telegram servers.

## Experiment 3: C++ instrumentation

The diagnostic build applies two logging-only patches:

- [Bot API patch](patches/bot-api-trace.patch)
- [TDLib patch](patches/tdlib-trace.patch)
- [Description of the diagnostic stages](patches/README.md)

Instrumentation points in the pinned original sources:

1. [Bot API — `Client::process_edit_message_text_query`](https://github.com/tdlib/telegram-bot-api/blob/5df614c91dab8662cfbb24a501ec89949fdcfebb/telegram-bot-api/Client.cpp#L15353): incoming rich JSON.
2. [TDLib — `InlineMessageManager::edit_inline_message_text`](https://github.com/tdlib/td/blob/f10611ee1f03f91ddae8185483a1ccfd3d664668/td/telegram/InlineMessageManager.cpp#L250): conversion and dispatch of the inline edit.
3. [TDLib — `RichMessage::get_input_rich_message` HTML branch](https://github.com/tdlib/td/blob/f10611ee1f03f91ddae8185483a1ccfd3d664668/td/telegram/RichMessage.cpp#L292): the HTML string is carried in `inputRichMessageHTML`.
4. [TDLib — `NetQueryCreator::create`](https://github.com/tdlib/td/blob/f10611ee1f03f91ddae8185483a1ccfd3d664668/td/telegram/net/NetQueryCreator.cpp): actual RPC serialization, inspected before compression.
5. [TDLib — `EditInlineMessageQuery::on_result`](https://github.com/tdlib/td/blob/f10611ee1f03f91ddae8185483a1ccfd3d664668/td/telegram/InlineMessageManager.cpp#L114): decoded Boolean RPC response.

Two new HTML inline messages were sent to the same supergroup and edited sequentially. The startup banner confirmed `Diagnostics: rich-emoji-trace-v1`.

**Standalone message — observed fallback after edit:**

```text
[rich-emoji-trace] stage=http_edit probe_marker=1
[rich-emoji-trace] stage=tdlib_convert format=html probe_marker=1
[rich-emoji-trace] stage=rpc_dispatch inline_id_kind=64
[rich-emoji-trace] stage=mtproto_serialized ascii_probe=1 tl_probe=0
[rich-emoji-trace] stage=rpc_result server_bool=1
Edited html: revision 1 (inline). Check appearance in Telegram.
```

**Reply — observed custom emoji preserved after edit:**

```text
[rich-emoji-trace] stage=http_edit probe_marker=1
[rich-emoji-trace] stage=tdlib_convert format=html probe_marker=1
[rich-emoji-trace] stage=rpc_dispatch inline_id_kind=64
[rich-emoji-trace] stage=mtproto_serialized ascii_probe=1 tl_probe=0
[rich-emoji-trace] stage=rpc_result server_bool=1
Edited html: revision 1 (inline). Check appearance in Telegram.
```

Both traces are identical at the measured stages:

- `probe_marker=1` indicates that the known decimal document ID is present.
- `inline_id_kind=64` identifies the TL constructor family, not the chat or message ID.
- `ascii_probe=1` confirms the ID substring in the actual serialized RPC `messages.editInlineBotMessage` before compression.
- `tl_probe=0` is expected for HTML input: the ID is carried in the HTML text, not an already-structured `textCustomEmoji` TL constructor.
- `server_bool=1` is the server's decoded successful Boolean result; it is not the returned message content.

The marker scans are not a full TL decoder or a proof that every field of the two RPCs is equal. The inline identifiers necessarily differ, and their target messages have different reply context. No raw RPC bytes, private identifiers, or credentials are included in these trace lines.

## Experiment 4: Independent MTProto read of edited messages

To distinguish server-side message data from visual rendering, the same two edited messages were fetched directly using Telethon with a user account that has access to the supergroup. This read bypasses the Bot API and uses the MTProto message retrieval path ([`channels.getMessages`](https://core.telegram.org/method/channels.getMessages) for supergroups and channels).

The inspection checked the presence of the rich-message object, the edit date, the reply header and recursively inspected the Rich Message's decoded TL tree for `TextCustomEmoji` nodes with the public test document ID.

Relevant inspection logic (excerpt from the locally run script):

```python
def find_emoji_ids(obj):
    result = []
    if isinstance(obj, dict):
        if obj.get("_") == "TextCustomEmoji":
            result.append(obj.get("document_id"))
        for value in obj.values():
            result.extend(find_emoji_ids(value))
    elif isinstance(obj, list):
        for value in obj:
            result.extend(find_emoji_ids(value))
    return result

message = await client.get_messages(entity, ids=message_id)
rich = getattr(message, "rich_message", None)
if rich is None:
    print("INCONCLUSIVE: no Rich Message data")
else:
    emoji_ids = find_emoji_ids(rich.to_dict())
    print("Custom emoji count:", len(emoji_ids))
    print("Watch Tracker emoji:", 5276324072815375359 in emoji_ids)
```

Actual output (login information and private message links omitted):

```text
--- Standalone ---
Edited: True
Reply header: False
Rich message: True
Custom emoji count: 0
Watch Tracker emoji: False

--- Reply ---
Edited: True
Reply header: True
Rich message: True
Custom emoji count: 1
Watch Tracker emoji: True
```

| Observed property | Standalone | Reply |
|---|---|---|
| Edited | Yes | Yes |
| Reply header | Absent | Present |
| Rich Message object | Present | Present |
| Decoded `TextCustomEmoji` nodes | 0 | 1 |
| Test document ID in custom emoji nodes | Absent | Present |

Both messages remain Rich Messages. The difference is in the decoded rich text itself, not just its appearance in the Telegram UI.

## Findings and limitations

**The evidence strongly indicates a server-side issue in handling or returning the edited inline Rich Message.** The known emoji marker survives the inspected Bot API and TDLib path through RPC serialization in both HTML edits, yet the independent MTProto read exposes different rich-text structures depending on reply context.

The evidence does not establish which internal server component removes or downgrades the custom emoji, whether the change occurs at write time or read time, or why reply context affects the result. It also does not prove that every open-source component or RPC field is correct. The outgoing probes check the known ID marker, not the complete semantic payload.

The initial presence of the emoji was observed visually; the independent MTProto reads were performed after editing only. No raw pre-edit TL snapshot was collected. The C++ traces cover the HTML path in the two supergroup cases; no equivalent wire trace for the structured-block or channel cases is claimed. The exact permission checks, account entitlement conditions and server-side mechanism have not been independently established.

If the behavior is intentional, clarification of the relevant restriction and the difference between standalone and reply messages would be useful. Otherwise, please investigate the server handling of `messages.editInlineBotMessage` with a rich-message payload, including any custom-emoji validation that depends on the message or reply context.

## Temporary workaround

In the affected chats, send the inline result as a reply to an existing message rather than as a standalone message. This preserved the custom emoji in the tested scenarios. This is a user-facing workaround, not a general server fix.

## Artifacts and privacy

- [Minimal reproduction and setup](README.md)
- [Diagnostic bot](bot/emoji_debug.py)
- [Upstream diagnostic patches](patches/)
- [Local automated tests](tests/)

The diagnostic patches applied to the pinned sources; six local tests passed, including the wire marker consistency test. The complete instrumented build ran on Railway, as demonstrated by its startup banner and live traces. The tests do not themselves prove Telegram's server behavior.

Only the public test emoji ID and sanitized trace output are published. Private chat links, chat/message IDs, account details, tokens, API hashes, and session material are intentionally omitted.

## Requested upstream action

Please confirm whether the differing custom-emoji treatment is expected. If not, please investigate the server-side inline rich-message edit path. A regression test should cover both standalone and reply inline messages in the same supergroup, asserting that a permitted custom emoji remains a custom emoji after an otherwise equivalent edit.
