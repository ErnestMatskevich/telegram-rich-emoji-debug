# Upstream diagnostics (rich-emoji-trace-v1)

The baseline is commit e1955a9789fd4891e5b4ae6aedbeb89ed92f498a.
The same visual bug reproduced on the baseline local API:
basic group preserved; supergroup and channel standalone fallback;
supergroup and channel replies preserved.

These diagnostic-only patches target the pinned Bot API
5df614c91dab8662cfbb24a501ec89949fdcfebb and pinned TDLib
f10611ee1f03f91ddae8185483a1ccfd3d664668. They do not change
the request, permissions, reply markup, or the handling of the RPC result.
The build fails if the patches cannot be applied.

In Railway Deploy Logs filter for `[rich-emoji-trace]`.
The lines are emitted to stderr even at --verbosity=0.
Test one new inline message at a time (HTML and blocks), standalone then reply.

- http_edit: marker in the incoming rich JSON (substring test).
- tdlib_convert: probe in HTML of the converted object, or structured
  custom emoji IDs in the converted RichMessage.
- rpc_dispatch: constructor family of the inline message identifier (32/64,
  not the identifier itself; not proof of chat type).
- mtproto_serialized: scan bytes of the actual serialized
  messages.editInlineBotMessage before compression. ascii_probe is the
  decimal ID substring; tl_probe is the little-endian textCustomEmoji
  constructor followed by the probe document ID. These are marker
  checks, not a general TL decoder. Expect ascii_probe=1 for HTML,
  tl_probe=1 for blocks.
- rpc_result / rpc_error: Boolean result or numeric error code only.
  True is not proof the resulting message retains its custom emoji.

The probe ID is 5276324072815375359 (public test logo).
No new log lines include raw payloads, private identifiers, keys or tokens.
Run only the test bot; avoid sharing other, unfiltered upstream logs.

The inline RPC result is only Bool. This trace cannot read the resulting
message from Telegram; compare visual observations separately. Identical
outbound marker results do not distinguish backend filtering from a client
rendering defect.
