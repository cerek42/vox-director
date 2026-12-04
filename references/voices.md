# Voice: ElevenLabs

Narration is one ElevenLabs text-to-speech call per film (`scripts/audio.py`), with
character timestamps turned into word timestamps.

## Default: "Liam"

| field | value |
|---|---|
| `voice_id` | `TX3LPaxmHKxFdv7VOQHJ` (ElevenLabs stock voice "Liam", energetic) |
| `model` | `eleven_v4` |
| `stability` | 0.45 |
| `similarity` | 0.8 |
| `style` | 0.2 |
| `tempo` | 1.1 (ffmpeg atempo after synthesis) |

These settings come from the owner's approved voice profile.

## Override per film

```json
"voice": {"voice_id": "<elevenlabs voice id>", "model": "eleven_v4",
          "stability": 0.6, "similarity": 0.8, "style": 0.0, "tempo": 1.0}
```

Any field left out keeps the default. A calmer, more neutral explainer read: lower `style`,
raise `stability`, `tempo` 1.0. Keep ONE voice for the whole film.

## Rules

- Write numbers the way they should be spoken ("twenty million dollars"); put the digits in a
  code `stamp` on screen.
- The key (`ELEVENLABS_API_KEY`) is read at runtime from the environment, `VOX_ENV_FILE` or the
  repo `.env`, and is never printed or written anywhere.
- Characters are counted before the call and refused above `voice_char_cap`. There is no
  automatic retry. Same text and same voice again = the saved audio is reused, free.
