# SignBridge — factory meeting captions for Deaf workers

**Sign-Speak IRIS 5 Hackathon entry.**

A Deaf colleague signs to the meeting-room camera. SignBridge turns that signing
into large English captions on the shared screen — and speaks them aloud — so a
mixed Deaf/hearing production team can hold a morning stand-up, a safety
briefing, or a quality review without waiting for an interpreter to be booked
for every five-minute conversation.

## The story (why this, why a factory)

Our team builds AI workflows for a ~50-person precision-parts factory in Suzhou.
Factories run on short, frequent, spoken meetings: shift handovers, safety
briefings, "this batch failed inspection, here's why". A Deaf worker in that
room is locked out of all of it unless someone writes everything down.
SignBridge is the smallest useful bridge: one camera, one screen, captions
both ways — signing becomes text + voice for hearing colleagues, and preset
safety phrases become big on-screen cards (with speech) for the Deaf colleague.
Captions export to `.srt`, so the meeting record is accessible afterwards too.

Honest scope: IRIS 5 recognises **ASL** today, so this prototype is for
ASL-using workplaces; the architecture is sign-language-agnostic
(`sign_language` is one parameter) and ready for more languages as Sign-Speak
adds them. AI captions are a draft aid — for safety-critical communication,
confirm with the signer. The UI says so.

## Run it (30 seconds)

Requirements: Python 3.9+ (standard library only — nothing to install) and a
Sign-Speak API key.

```bash
cd sign-speak-hackathon
SIGN_SPEAK_API_KEY=<your key> python3 server.py --port 8765
# open http://127.0.0.1:8765
```

Inside the author's Muse workspace the key is not needed on the command line:
the server falls back to the `custom.sign-speak` connector helper
(surrogate auth, key stays in the Secure Vault).

Then click **“▶ Load & translate”** on Sample 1. You should see the caption
**“Hello!”** with timestamps, hear it spoken, and be able to export the `.srt`.

## What it does

- **Upload / drag-and-drop / record** an ASL clip (webcam via `getUserMedia` +
  `MediaRecorder`; landscape, signer centred, upper body in frame works best).
- **Translate** with any IRIS 5 size — Glimpse / Glance / View / Gaze —
  selectable in the UI so you can feel the speed/accuracy trade-off.
- **Timestamped captions**; click a caption to jump the video to that moment;
  the active caption highlights during playback.
- **Speak captions** with the browser's `speechSynthesis` (auto-speak toggle),
  so hearing colleagues hear what was signed.
- **Export `.srt`** and **copy transcript** for meeting notes.
- **3 preset cards**: two real CC-licensed ASL clips that translate live, plus
  a spoken safety-briefing phrase card for the hearing→Deaf direction.
- Confidence and analysed-seconds chips show exactly what the API returned —
  no invented numbers.

## Architecture

```
Browser (index.html, no build step, no CDN)
  │  POST /api/translate {data: base64, mime_type, model}
  ▼
server.py  (Python stdlib http.server, ~200 lines)
  │  POST https://api.sign-speak.com/v1/sign/translations
  │  {model:"iris.5.glance", input:{data,mime_type},
  │   sign_language:"ase", language:"en"}        → 202 queued
  │  GET  /v1/sign/translations/<id>  (poll)    → completed
  ▼
{text, segments:[{start,end,text}], confidence, usage.input_seconds}
```

The API key lives only on the server (env var or Secure-Vault connector);
the browser never sees it. Uploads are capped at 60 MB; sample files are
served by basename only (no path traversal).

## Verified live results (2026-12-31, iris.5.glance)

Tested end-to-end through this repo's own server with the bundled sample:

```json
{"text": "Hello!", "segments": [{"start": 0.36, "end": 1.6, "text": "Hello!"}],
 "confidence": 0.9829, "usage": {"input_seconds": 2.32}}
```

Same clip submitted by URL in its original OGV form returned `"Hello"`
(confidence 0.99999, segment 0.40–1.64 s). The second sample returned
`"Bye bye"` (confidence 0.9830). A longer sentence-level check against
Sign-Speak's own public demo clip returned, verbatim:

> "Can you tell me what kind of food I've been adding to my shopping list for
> the past three months? Please tell me what my most common foods are!"
> (2 segments, confidence 0.9864, 18.6 input seconds)

Typical latency observed: ~10 s for a 2–3 s clip, ~28 s for an 18.6 s clip,
including queueing.

## Samples & licences

- `samples/hello-asl.mp4` — “Hello1.ogv”, *"Hello" in ASL*, by E5SUON,
  [CC BY-SA 3.0](https://creativecommons.org/licenses/by-sa/3.0), via
  Wikimedia Commons. Converted OGV→MP4 for browser playback; signing unedited.
- `samples/byebye-asl.mp4` — “Hello2.ogv”, *Another variation of "hello" in
  ASL*, by E5SUON, CC BY-SA 3.0, via Wikimedia Commons (IRIS 5 reads it as
  “Bye bye” — a nice honest demo of model interpretation).
- Original `.ogv` files are kept alongside for provenance.
- The Sign-Speak demo clip used for the sentence-level test is **not**
  redistributed here (no CC licence); it was only submitted by URL.

## Files

| File | Purpose |
|---|---|
| `index.html` | The whole app UI (inline CSS/JS, zero dependencies) |
| `server.py` | Stdlib server + Sign-Speak API proxy with polling |
| `samples/` | CC BY-SA ASL sample clips (MP4 + original OGV) |
| `README.md` | This file |

## Roadmap if this wins a pilot

1. Real-time mode (Sign-Speak WebRTC) for live stand-ups instead of clip upload.
2. Two-way avatar replies (text → signing) for supervisor announcements.
3. Meeting-minutes export with speaker turns; glossary of factory terms
   (machine names, part numbers) via fingerspelling-friendly prompts.
4. More sign languages as IRIS expands beyond ASL.

## Demo script (≤3 min)

1. (0:00) Problem: factory stand-up, Deaf worker locked out. Show SignBridge.
2. (0:30) Click Sample 1 → “Hello!” caption + voice + timestamps.
3. (1:00) Record yourself signing (or upload a clip) → captions appear.
4. (1:40) Switch Glance→Gaze, re-translate; show confidence/latency trade-off.
5. (2:10) Export `.srt`, open it; click a caption to seek the video.
6. (2:40) Safety phrase card; honest limits (ASL today, confirm safety info);
   roadmap.
