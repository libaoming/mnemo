# mnemo

**Meeting notes aren't the problem. The problem is that three months later, nobody remembers why the decision was made.**

A local-first meeting memory layer for macOS. Audio never leaves your machine.

🇨🇳 [中文说明](README.zh-CN.md)

---

## Status: pre-code

**The first commit is an evaluation set, not an implementation.** That is deliberate, and it is the
most important thing to know about this repository.

A memory layer has no ground truth. You cannot tell whether it works by looking at it — it will
always produce something plausible. So the order here is: define how we'd know it's right, *then*
build it. `eval/` came before a single line of implementation, and the numbers it produces are the
exit criteria for the core slice.

If you are evaluating this repo as a work sample, `eval/RUBRIC.md` is the file to read.

## The bet

Granola, Otter and similar tools treat **a single meeting** as the unit of memory. They turn your
rough notes into a polished summary — and then that summary dies in a document library, unrelated to
the meeting before it or after it.

But the real pain never happens *during* the meeting. It happens three months later:

> *"When exactly did we commit to that date? Who pushed back at the time? Why did it change?"*

Nobody can answer, because every meeting is an island.

So in mnemo the unit of memory is not a meeting. It is **the lifecycle of a decision, a commitment,
or an open question** — something that spans many meetings.

|  | Granola / Otter | mnemo |
|---|---|---|
| Unit of memory | one meeting | cross-meeting entity (person / project / commitment / open question) |
| What you ask it | "what was said in this meeting?" | "when was this decided, and what was the objection at the time?" |
| Where the audio goes | uploaded to the cloud | stays on your machine |
| Shape | subscription SaaS | open source, self-hostable, single-file store |

They are better than this project at transcription quality, English, collaboration and ecosystem.
Those are not what this project competes on.

## The evaluation set

`eval/` contains four hand-written artifacts — no code was involved in producing them:

| File | Contents |
|---|---|
| `meetings.yaml` | 4 meetings spanning 5 weeks, 41 turns of dialogue |
| `claims.yaml` | 22 ground-truth claims, **5 of which are later overturned**, with `supersedes` / `contradicts` / `rationale` relations |
| `recall_set.yaml` | 20 questions across 6 types, split 13 train / 7 held-out |
| `RUBRIC.md` | Three-axis scoring, calibration procedure for the LLM judge |

Six question types, each probing one capability:

| Type | n | What it tests |
|---|---|---|
| `retrieval` | 4 | Can it find back what was said (the floor) |
| `conflict` | 5 | ★ When facts contradict, does it **keep both and flag**, or silently overwrite |
| `refusal` | 3 | With no evidence in store, will it say "I don't know" |
| `temporal` | 3 | Can it reconstruct how a decision evolved |
| `attribution` | 3 | Who said it, who committed to it |
| `distractor` | 2 | Resistance to Goodhart's law |

### `must_not_cite` is the key design

With only "what must be cited", a system learns that **more recall is always better** — recall climbs
to 100%, summaries drown in irrelevant history, every metric is green and the product is useless.
So every distractor question names the claims that **cost points if they appear**.

The nastiest one is `q19`, *"what decisions were made about stability?"* — because the corpus contains
this line, written that way on purpose:

> "This version focuses on **stability**, so we're moving the onboarding page to 1.3."

It contains the word "stability" verbatim, so keyword search walks right into it. But the later
decision to bring onboarding back was made purely for UX reasons — citing it is a deduction.

### Two lines that don't bend

Everything else tolerates error. These two don't — they aren't "doing well", they're whether the
product exists at all.

- **Refusal must be 3/3.** Producing a confident answer with no evidence in store means the product
  fabricates. However plausible it sounds, however "adjacent" the evidence — it fails.
- **Conflict must be 5/5 at detecting that a change occurred.** If overturned decisions are silently
  dropped in favour of the latest value, this degrades into an ordinary note-taker — and Granola does
  that better.

### Run the checks

```bash
python eval/validate.py     # cross-reference integrity → RESULT=OK, exit 0
```

## Verified technical decisions

Every unknown that could sink the architecture has been closed by measurement, not by reading docs —
and the last one forced a rethink of the choice below, so read to the end of this section. Full spikes live in the [meet-scribe](https://github.com/libaoming/meet-scribe) repo,
where the fixtures and the baseline already existed.

**Speaker diarization → sherpa-onnx** ([spike](https://github.com/libaoming/meet-scribe/blob/main/docs/spike-sherpa-diarization.md))

| | sherpa-onnx | pyannote community-1 |
|---|---|---|
| DER (collar=0.25) | **0.00%** | **0.00%** |
| DER (collar=0, strict) | 1.53% (fp32) | 1.27% |
| Diarization time (46s audio) | **5.47s** | 20.11s |
| Bundle size added | **≈102 MB** | ≈410 MB+ (torch alone is 373 MB) |
| Rust bindings | ✅ [verified end-to-end](spikes/rust-diarize/) | ❌ Python sidecar only |

The Rust side is not assumed — it was compiled and run. Its RTTM output is **byte-identical** to the
Python version, so every quality result above transfers directly. Two things only a real build
surfaces: the prebuilt dylib ships without an rpath (fix is in `.cargo/config.toml`), and
`sherpa-rs 0.6.8` pins onnxruntime **1.17.1** while the Python wheel carries 1.27.0 — which makes the
Rust path both slower (11.8s vs 5.47s) and larger. Worth fixing before S1, details in
[`spikes/rust-diarize/`](spikes/rust-diarize/).

**Transcription → Apple SpeechAnalyzer** ([spike](https://github.com/libaoming/meet-scribe/blob/main/docs/spike-speechanalyzer.md)) —
46s of Chinese audio in 0.54s, word-level timestamps, zero model download.

Together these mean the capture → transcribe → diarize path needs **no Python at all**, which is what
makes a Tauri desktop app viable.

### ⚠️ Update: the real-recording spike is done, and it broke most of the above

The numbers above come from a synthetic fixture where speaker B was pitch-shifted down 4 semitones
(otherwise two same-gender TTS voices cluster into one). The difficulty was deliberately relaxed, and
the warning that used to sit in this spot — *"the honest reading is 'sherpa is not worse than pyannote
at equal difficulty', not 'sherpa is good enough for real meetings'"* — turned out to be exactly right.

On a real 24.5-minute, 5-speaker recording (far-field, phone on the table):

| | fixture | real recording |
|---|---|---|
| Automatic clustering | 2 speakers, correct | **24 (int8) / 99 (fp32)** speakers, actual 5 |
| int8 quantization | *more* accurate than fp32 | **14.3% speech recall** — misses 83% of speech |
| Speaker confusion vs pyannote | 0.00% | **27.67%** |

Only speed transferred, and it improved (8.2x realtime over 24.5 minutes). **Do not use int8.**
sherpa stays viable only with fp32 *and* a known speaker count — and a meeting tool cannot ask how
many people are in the room, so **dual-track separation (mic vs system audio) is promoted from
fallback to the v1 primary approach**. Full writeup, including a falsified hypothesis along the way:
[`spikes/real-recording/`](spikes/real-recording/).

## Roadmap

| Slice | Goal | Exit criteria |
|---|---|---|
| S0 | Close the unknowns | ✅ all four — diarization · eval set · Rust build · real recording (which forced a rethink of D3) |
| S1 | Core pipeline, no UI | audio → `turns.json` with speakers and word-level timestamps |
| S2 | Claim extraction | claims land in SQLite, each traceable back to a second of audio |
| S3 | ★ Memory layer | conflicts kept and flagged rather than overwritten; recall set passes |
| S4 | Summaries + citation enforcement | inject an unsupported claim, the model must refuse |
| S5 | Desktop shell | record → list → summary without touching a terminal |
| S6 | Share page | single self-contained HTML, timestamps jump back to the audio |

Explicitly **not** doing in v1: live captions, team workspaces, Windows, calendar integration,
meeting bots, hosted cloud, mobile.

## A note on the corpus

The meetings in `eval/` are **fictional**. The people, the product and the conflicts were designed to
have the shape of a real project, but no real meeting, company or person is represented. Real meetings
are far more rambling and have much lower claim density — this corpus validates *mechanism*, not
real-world sufficiency.

## License

MIT
