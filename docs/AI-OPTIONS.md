# AI options

Type the look you want, for example "warm stone walls with a deep green band and a bigger canopy". An AI model proposes up to three options. SheetZero checks every change in them with its own rules, shows each option in 3D with its list of changes and any rule finding, and you pick one. The option you pick is one entry in the edit log, and one Undo takes it back.

AI options are off until you save an access key. Everything else in SheetZero works without one, and without the internet.

## The model proposes, SheetZero decides

The model may answer only with edit operations from SheetZero's own list (`docs/EDITS.md`): by default the eight look operations, `set_colour`, `set_wall_colour`, `apply_palette`, `set_sunshades`, `set_parapet`, `set_bands`, `set_canopy` and `set_steps`. It never writes geometry, numbers into the spec, or code.

Every operation it returns goes through the same door as a mouse edit:

1. `edits.check_op` checks the name, the fields, the types and the ranges.
2. `edits.apply` applies it to a copy of the design and refuses it if it breaks a rule (no main door for a canopy, a gable roof for a parapet, an opening that does not fit, and the rest of `shared/rules.py`).
3. The rule findings that are new compared with the design before the option are listed with the option.

If any operation was refused, SheetZero sends the refusals back to the model once and asks for corrected options. One round only. If the corrected answer is worse (more refusals, or nothing usable where the first answer had something), the first answer stands. What is still refused is shown under "Left out", with SheetZero's reason. An option with nothing accepted is dropped.

The model's sentence on why is never the record: the list of changes is. When any operation of an option was left out, the card says so right under the reason: "Part of this was left out. The list of changes below is what happens."

A request that is only partly possible ("teal doors and green floor bands at the first floor" on a one-storey house) gets options for the part that is possible. The model says in one sentence what it left out and why (`left_out` in its answer), and each card shows that sentence after "Not done:". Only when nothing that was asked can be done does the answer come back as "cannot".

The model is told never to send an operation that changes nothing. Setting a part to the colour it already shows is still accepted, because it pins the part to that colour, and its description says that and nothing more: "Pinned the colour of the floor bands to #2F5545, the colour they already show, so nothing changes now. They keep it when the trim colour changes."

Nothing is saved until you press "Use this option". Then the server applies the option's accepted operations again, all or nothing, to the design as it is now (`edits.apply_many`), and records them as one entry of kind `assist` in the edit log, with the option's title and the model's id. If the design changed since you asked and an operation no longer fits, nothing changes and the screen says so.

Every result carries the line: "Proposed by an AI model (model id). Every change was checked by SheetZero's rules. Concept only."

## Where it is

3D model tab, Live model, with nothing picked: the "Look" section starts with "AI options".

- Describe the look in the text box (at most 500 characters), pick 1, 2 or 3 options, and press "Ask for options". "Asking the model" shows while it works; "Cancel" stops waiting.
- The options open over the model, side by side on a wide screen and one under the other on a phone. Each card has a small 3D picture (the same camera for every option, so they compare), the title, one sentence on why, the changes in SheetZero's words, anything left out and why, any new rule finding, and "Use this option".
- "Also allow changes to walls, openings and storey heights" is off by default. Ticked, the model may also use the seven geometry operations (move a wall, add, move, resize or remove an opening, a storey height, an interior wall's thickness), and the same rules check them.

## What is sent

To the model service: the building's sizes and look, and the text you type. In detail: the storeys and their heights, the outside walls with their id, storey, length and which side they face (front, back, left or right; the front is the y = 0 side), the openings on them with id, kind and size, the roof type and parapet height, the colour of each part, feature walls and the elevation kit. With geometry allowed, interior walls and opening positions too. All in metres.

Not sent: the design's name, any file, plot sizes and setbacks, the acceptance numbers, the access key's owner, anything about your computer. The browser never talks to the model service: the local SheetZero server does.

## Test credits

AI options need test credits from Tenth Day Labs. Write to hello@tenthdaylabs.com with the subject "SheetZero test credits". You get an access key; paste it in the AI options section and press "Save".

The key is kept in a file named `assist.key` next to `config.json`, readable by your user only where the system allows it. It is not in `config.json`, git ignores it, and the server never sends it back to the browser: the screen shows only "Access key set, ends with" and its last four characters. "Remove key" deletes the file. The key paths answer only to requests that name this computer (127.0.0.1 or localhost) in Host and Origin.

## Settings

`config.json`:

```json
"assist": {"endpoint": "https://openrouter.ai/api/v1", "model": "google/gemini-3.5-flash-lite",
           "reasoning": "minimal", "data_collection": "deny"}
```

- `endpoint`: an OpenAI-style chat completions service. OpenRouter is the one tested.
- `model`: the model id. The default is **google/gemini-3.5-flash-lite** (see the numbers below).
- `reasoning`: the reasoning effort sent to the service (`none`, `minimal`, `low`...). Gemini 3.5 Flash-Lite cannot turn reasoning off; `minimal` is its lowest.
- `data_collection`: `deny` asks the service to route only to providers that do not keep or train on the request.

Hard limits in the code (`shared/assist.py`): 500 characters of request text, 3 options, 12 operations an option, a 60 second timeout, 3000 answer tokens.

## Errors

| Cause | What the screen says |
|---|---|
| No key | AI options need test credits from Tenth Day Labs. Write to hello@tenthdaylabs.com. |
| Key not accepted (401) | The access key was not accepted. Check that it was pasted in full, or write to hello@tenthdaylabs.com. |
| Credits used up (402) | The test credits on this access key are used up. Write to hello@tenthdaylabs.com for more. |
| Service busy (429) | The model service is busy right now. Wait a minute and try again. |
| No connection | Could not reach the model service. Check the internet connection and try again. |
| Timeout | The model took too long to answer (more than 60 seconds). Try again, or ask for fewer options. |
| Answer not readable | The model's answer could not be read, so nothing was changed. Try again, or say it another way. |
| No provider (503) | The model service has no provider for this model right now. Try again later. |

## Measured, 11 December 2026

Test cases in `tests/assist_cases.json` (44 in runs 1 and 2, 47 in run 3), each with checks that code can decide, one run per case and model, three options asked for, look operations only. Full report: [reports/2026-12-11-assist-evaluation.md](../reports/2026-12-11-assist-evaluation.md). Run it yourself with `python scripts/evaluate_assist.py` and your own key in `OPENROUTER_API_KEY`.

Final instruction (run 2):

| Model | Answers read | Operations accepted by the rules | Cases passed | "Cannot" handled | Geometry changed | Mean cost a request | Mean s | Worst s |
|---|---|---|---|---|---|---|---|---|
| google/gemini-3.5-flash-lite | 44 of 44 | 194 of 194 | 36 of 37 | 7 of 7 | 0 | USD 0.0025 (Rs 0.24) | 2.5 | 6.6 |
| deepseek/deepseek-v4-flash | 43 of 44 | 268 of 269 | 36 of 37 | 6 of 7 | 0 | USD 0.0003 (Rs 0.03) | 5.0 | 27.6 |

Run 3, the same day, after the fixes for partly possible requests, left-out operations and no-change colours, with three more cases (47 in all), default model only:

| Model | Answers read | Operations accepted by the rules | Cases passed | "Cannot" handled | Geometry changed | Mean cost a request | Mean s | Worst s |
|---|---|---|---|---|---|---|---|---|
| google/gemini-3.5-flash-lite | 47 of 47 | 222 of 222 | 37 of 40 | 6 of 7 | 0 | USD 0.0027 (Rs 0.26) | 2.7 | 7.4 |

Two numbers went down against run 2: 34 of the same 37 cases passed (was 36), and one impossible ask got unrelated options instead of "cannot". One sentence was added to the instruction after run 3 for that, and checked on the 12 impossible, other-orders and partly possible cases only (7 of 7 "cannot" handled). The report has the details.

Run 1, with an earlier instruction, also measured openai/gpt-5.4-nano (30 of 37 cases passed, 6 of 7 "cannot" handled) and mistralai/mistral-small-2603 (36 of 37, 5 of 7). No option of any model, in either run, changed the building's geometry: the look-only limit is enforced by SheetZero, not by the model.

What these numbers do not say: whether an option looks good (no check can judge taste), how the same case goes on another run (one run each), or how other people word their requests.

## Limits

- Concept only. The options are suggestions for the look of a concept model, checked by SheetZero's rules, which are rules of thumb and guidelines (`docs/RULES.md`), not a building approval.
- The model's one sentence on why can claim more than its operations do. The list of changes is what happens, and a card with anything left out says so.
- The "Not done" sentence is the model's own words about what it left out. It is not checked by the rules.
- Buildings only. Bridges have no AI options.
- Cancel stops waiting; a request already sent may still be charged.
