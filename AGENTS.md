# roo.lang session instructions

These defaults apply unless the user gives different instructions.

## Start a translation session

Read [docs/GAME_TRANSLATION_PLAYBOOK.md](docs/GAME_TRANSLATION_PLAYBOOK.md) for the cross-game method and status board, then [docs/TRANSLATION_WORKFLOW.md](docs/TRANSLATION_WORKFLOW.md), the game README, and `git status` before editing. [docs/BUILDING_PACKS.md](docs/BUILDING_PACKS.md) covers building, checking, naming and installing a pack. Inspect the latest live/saved editor project and preserve unrelated user changes. Check that cached media, local models, and generated artifacts still exist; old `/tmp` scripts and localhost URLs are not durable.

## Use lower-cost models

- Delegate routine translation work to the lowest-cost capable model advertised for this session. Prefer `gpt-6-luna` when available, or another advertised fast/affordable model. Do not invent model availability or prices.
- Delegate clip preparation, ASR orchestration, first translation drafts, timestamp cleanup, format checks, artifact assembly, and routine documentation. Give each agent one bounded clip and explicit file ownership.
- Use deterministic tools for extraction, conversions, timing transforms, validation, and serialization. A lower-cost agent can run the cached medium speech model; do not downgrade ASR quality just because the agent is cheaper.
- Reserve stronger-model work for unresolved Japanese, translation review, runtime/code changes, and material risk. Avoid duplicating the worker's full transcription/translation; review its evidence and the uncertain parts. Batch findings and reuse model caches.

## Preserve work and evidence

- Do translation here in the session, manually pack the `.lang`, and synchronize the editor when requested. Do not add automatic translation or per-game presets to the generic editor as part of this workflow.
- Keep game audio local by default. Preserve original ROM/media; extract source-rate PCM and a separate ASR copy from the original asset, not a lossy preview when the original is available.
- Back up source CSVs and the freshest editor project before changes. Keep completed translation sources under `games/`, not only in ignored `build/` output. Generate JSON, CSV, SRT, preview, and pack inputs from one reviewed row set.
- ASR/VAD can miss speech and hallucinate words. Cap routine retries, mark uncertain words, and escalate a targeted phrase/timestamp when disagreement persists. A recognition gap is not confirmed silence.
- Distinguish ASR-assisted Japanese, audio-reviewed wording, tentative inference, user-confirmed English, draft timing, preview checks, pack checks, and hardware tests. Do not claim listening, official-source verification, or hardware testing unless it happened.
- Cross-check official anime/manga dialogue only when the game scene matches. Use supplied audio as the translation source; do not copy complete copyrighted web lyrics.

## Runtime and completion

- Visible media or an editor cue ID does not create movie hooks. Verify the exact game revision, movie, runtime, and profile. Single-movie test packs are not cumulative support.
- Packs are named `.lang` for every language. Packs built before 2026-11-30 are named `.eng`: same format, but current Kangaroo finds only `.lang`, so rename a `.eng` to `.lang` before it goes on a card. `ssrun --pack` takes a pack file of any name. Leave existing `.eng` artifacts and the records that name them as they are; do not assume a card or a console's firmware has been updated. See [FORMAT.md](docs/FORMAT.md#file-name-and-location).
- Preserve unknown pack sections, code, fonts, and identity checks. Never guess offsets from another build. Follow the documented renderer limits and validate against the matching disc.
- Use relevant checks; add tests when behavior changes warrant them. Caption edits need format/timing validation rather than unrelated test suites.
- When editor updates are requested, merge without losing other clips and verify timeline/table times and the preview. Numeric input values alone do not prove a change committed; a pack download alone is not editor completion.
- If a tab or unsaved project is lost, say so and recover the freshest known backup. Never claim unseen edits were preserved.
- End with artifact locations, checks performed, remaining uncertainty, and actual editor/hardware status. Leave enough handoff detail for the next session to resume without repeating completed work.
