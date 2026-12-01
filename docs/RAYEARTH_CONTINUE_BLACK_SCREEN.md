# Rayearth Continue black-screen report

## User-reported observation

On 2026-11-01, the user reported: “I waited several minutes after pressing
continue in mkr but I only saw a black screen.” No recovery was reported.
This records the symptom as reported; it does not establish a crash, silence,
the point of failure, or a cause.

## Candidate artifact and evidence limits

The latest linked combined pack is
[`Rayearth-approved-names.eng`](../build/combined-export/Rayearth-approved-names.eng),
SHA-256
`3fdc1187c3bdaf56fc1a15ca6e3c6928c0f2e07f58ee07cc909f5757c09ab1d6`. It was
built for the Japanese 4M `GS-9018 V1.007` source, includes 216 translated
rows from `INITMES.BIN` and `WINMSG.BIN`, and combines 34 changed sectors in
two FMAP runs with 11 opening captions on movie cue 1. The text rebuild and
disc-identity/pack structural checks passed.

That artifact is only the latest candidate in the workspace. The installed
pack and its hash, firmware/build, save slot, disc used for this attempt, and
runtime logs are not user-confirmed. Passing structural and identity checks
does not prove that this pack was installed or that it runs correctly. No agent
reproduction, emulator test, hardware test, or fix has been performed or
verified for this report.

## Bounded triage proposal

These are proposed checks, not completed actions:

1. Record the exact console/device, firmware or loader build, disc identity,
   save slot, installed `.lang` filename and SHA-256, and any available logs.
2. Repeat the same Continue transition with the pack disabled to establish a
   movie-only/original-game baseline; record whether the same screen appears
   and whether the game later recovers.
3. If the baseline works, compare the text-enabled pack against a movie-only
   pack, then isolate `INITMES.BIN` and `WINMSG.BIN` changes in separate test
   packs. Keep the same disc, save slot, firmware, and transition for each A/B
   run.
4. Preserve the observed result and logs for each run. Do not infer a failing
   message file from the current report alone.

No artifact or translation change is authorized by this report. Resume from
the actual installed-pack and device evidence before attributing the symptom
to text, subtitles, firmware, or a save state.
