# Warzone Kill Counter

MVP: capture the screen on the gaming PC, ship the image to a backend, and
determine whether a kill was made.

## Goal

An agent on the player's PC screenshots the screen every few seconds and POSTs
the image to a backend. The backend runs Tesseract OCR over the top-right of
the image, reads the kill count, and compares it to the previous reading. When
the count has gone up, the backend logs **"kill detected"**.

One kill = one point. Kills and points are the same number.

## Components

Two components, and only two.

### 1. Capture agent — runs on the gamer's machine

- Screenshots the screen on a fixed interval (default **30 seconds**,
  configurable).
- POSTs the image to the backend over Tailscale.
- Holds **no** OCR logic and **no** kill-detection logic. It captures and
  forwards; it does not interpret.

### 2. Backend — runs Tesseract

- Receives the image.
- Crops the **top-right** region, which shows three numbers.
- Runs Tesseract OCR over the crop and parses it to an integer.
- Compares the reading to the previously stored one and decides whether a kill
  occurred.
- Logs **"kill detected"** when it does. No UI, no Discord, no notifications.

## The three numbers

The top-right region shows three values:

| Position | Value |
|---|---|
| left | team number |
| middle | player count |
| **right** | **kill count** ← the one we read |

**We act on the rightmost number only.** The other two are not used in the MVP.

## Data flow

```
[ gamer PC : capture agent ]
        |  POST image, over Tailscale
        v
[ backend : OCR top-right crop -> delta -> log ]
```

One-way. The agent never decides what a kill is. The backend never captures.

## Kill detection

```
delta = current_kills - previous_kills

delta == 0  ->  nothing
delta >= 1  ->  log "kill detected"
delta <  0  ->  new match, reset baseline, log nothing
```

The first reading establishes the baseline and logs nothing.

### Two decisions worth confirming

These are **proposed defaults**, not settled. They are here because at a 30
second interval neither is a rare case.

1. **`delta >= 1`, not `delta == 1`.** Two or three kills inside 30 seconds is
   normal in Warzone. Emitting only on exactly-one would silently miss them.
   The log line includes the count so a multi-kill is visible.
2. **`delta < 0` means a new match.** The counter resets when a match ends.
   Without this, the first reading of the next match looks like a large
   negative jump. We reset the baseline quietly and log it at debug level.

### Crop scope

MVP crops **tight around the rightmost number**. Fewer fields in one OCR pass
means fewer misreads. The alternative — a wider crop that also reads player
count — would give a reliable new-match signal, since the alive-player count
jumps back up at match start. That is a later optimisation, not MVP.

## Configuration

Both sides read config from somewhere editable — env vars or a config file:

- **Capture interval** — default 30s.
- **Backend URL** — the agent's POST target.
- **OCR crop box** — the top-right region, positioned for the rightmost number.

## Out of scope

- Discord bot and any notification channel — log message only.
- Tailscale setup — handled outside this project.
- Process injection, memory reading, input automation. Not to be added.
- Bracket generation, standings, accounts, mobile, streaming.

Note: the agent only screenshots its own desktop, which does not touch the game
process. Worth confirming against Ricochet on a real machine before relying on
it.