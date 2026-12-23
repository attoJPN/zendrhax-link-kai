# Chat Aliases (Zendrhax Link Kai)

Maintain the alias dictionary that Zendrhax Link Kai uses for voice-command
side-chat switching ("switch to ○○" / 「○○に切り替えて」).

Matching itself is deterministic, inside the app engine — no AI judgment at
call time. The engine can only notice side chats that produce activity
notifications; there is no API that lists all of the user's chats. Your job
as Muse is to keep the dictionary complete and to give each chat aliases
that are easy to say out loud.

## The dictionary file

- Location on the user's Windows PC:
  `%LOCALAPPDATA%\MuseWindows\chat-aliases.json`
- Format: an object mapping chat title to an entry:

  ```json
  {
    "Example Chat": {
      "id": "<chat id>",
      "aliases": ["example", "the example one"]
    },
    "Private Chat": {
      "id": "<chat id>",
      "aliases": [],
      "hidden": true
    }
  }
  ```

- `id` is the side chat's id, `aliases` are alternative spoken names, and
  `"hidden": true` keeps the chat out of both the switch menu and voice
  matching.
- The engine re-reads the file on every voice-command check, so edits take
  effect without restarting the app.
- A bundled seed dictionary ships with the app and is used only when the
  user file is missing or unreadable. Once the user file can be read, it is
  authoritative — even if every entry is hidden.

## When to update

- A new side chat was created, or you notice one that is not in the
  dictionary yet.
- A side chat was renamed (update the title key, keep its aliases).
- The user asks to add or change an alias, or to hide/show a chat.

Do not regenerate the dictionary on every connection or call start: asking
yourself for aliases mid-call would leave request/reply noise in the chat
and delay the call. Update it in advance, in normal conversation.

## How to update

1. List the user's side chats (title and id) with whatever chat-listing
   tool you have. Never invent ids.
2. Read the existing `chat-aliases.json` on the user's PC. Preserve every
   existing entry, alias, and `hidden` flag; only append what is missing
   and fill in a missing `id`. Never delete entries on your own — a chat
   you cannot see may still exist.
3. For each new chat, add 2–4 aliases in the user's own language: the
   natural reading of the title, a short form the user would actually say,
   and a Latin-alphabet spelling if the title is not in Latin script (or
   vice versa). Avoid aliases that could match another chat — ambiguous
   words make voice switching unreliable.
4. Write atomically: write to a temporary file in the same folder, then
   replace the original. If the existing file is broken JSON, do not
   overwrite it; report the problem to the user instead.
5. Tell the user briefly what you added or changed.

## Privacy

- If the user wants a chat kept out of the switch menu and voice matching,
  pre-register it with `"hidden": true` — do this before it produces
  activity, so it never appears.
- The dictionary holds only titles, ids, and aliases. Never write
  conversation content, summaries, or anything else into it.
- Treat the dictionary as the user's private data: do not publish it, paste
  it into public places, or send it to external services.

## Division of labor with the engine

- The engine auto-appends side chats it notices through activity, as
  `{id, aliases: [reading]}`. It never overwrites or removes existing
  entries and never re-adds hidden chats.
- You (Muse) are responsible for completeness — chats with no activity yet —
  and for good aliases. The engine's auto-append is a safety net, not a
  substitute.
- The app works without this skill (auto-append plus the settings
  checklist); the skill only makes voice switching cover every chat with
  names the user actually says.
