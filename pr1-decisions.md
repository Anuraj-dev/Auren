# PR 1 round 3: decisions for each finding in pr1-review3.md

1. **Generation race.** Capture the memory state and generation once, when the turn starts, under the same lock. Use it for the brain check, the prompt's core and the tool session. Memory tools reject a turn whose generation doesn't match the live one. core.picked() must recheck enabled() under its flock and return nothing when off.
2. **Wipe.** A wipe always resets the brain, whatever the recorded state.
3. **Reload.**
   - Serialize reloads.
   - Read config and publish self.settings only after taking `busy`.
   - Reload applies what's on disk at apply time and never writes memory.enabled back.
   - Propagate a set_memory() failure into the reply.
   - Any change to enabled, including an off→on edit by hand, must count as a switch: bump the generation and reset the brain.
4. **Deadlock.** Reload must not wait on `busy` held by the request that triggered it. If busy, apply it at the next request boundary, before any queued request runs. Reply honestly ("applies after the current answer"). The CLI must not print "used when Auren starts" when the daemon accepted it.
5. **Off creates no files, ever.**
   - state()/enabled() when off don't create memory.lock. Open existing sidecars only.
   - switch(False) with no existing memory folder or sidecars only writes config.
   - A confirmed wipe while off may write tombstones; document that in docs/privacy.md.
   - The off test asserts no sidecars next to the folder after a cold daemon start, ask and chat with enabled=false. Don't pre-create them.
6. **Fail closed.**
   - A malformed config.toml, a non-bool `enabled`, or a stat/read failure all mean memory is OFF. Warn once.
   - Include st_ctime_ns and mtime_ns in the cache key.
   - In switch(), replace memory.gen before saving config, or roll back on failure.
   - `auren memory` and the socket treat `error:` as failure, with a non-zero exit.
   - Unreadable or corrupt memory.gen counts as "changed": force a reset and rewrite it.
7. **Old tombstone format: skip it.** It was never released. Just make sure nothing reads the old `.tombstones`.
8. **Guard.**
   - Punctuation-only and short secrets match as exact substrings.
   - Every secret gets a tombstone: hash the normalized raw value too, alongside the word tuple.
   - Check slug forms of filenames (`caf-door`).
   - A tombstoned value inside a longer token (`xxpurple-otter-42xx`) is an accepted limitation; document it in privacy.md.
9. **IDs.**
   - Use at least 48 bits for implicit IDs.
   - An ambiguous forget or pin refuses and lists the matches.
   - Duplicate IDs in secrets.md: both values stay guarded.
10. **Stop.**
    - Register the turn and set `thinking` before awaiting the memory-state worker.
    - Move the memory.gen read in new_turn() and the wipe discovery walk to to_thread. Off and macOS skip them.
11. **Nits.** Key the re-entry tracking on (thread, root, mode), and run index corrupt-recovery under the exclusive lock.
12. **Tests.**
    - Add the interleavings: a wipe between the state check and new_turn; a competing reload; reload from inside a busy answer.
    - Make the two-process save test prove overlap, with a barrier.
    - Assert that persisted index rows hold no secret.
    - Hash the filenames in the meta.files signature.
    - Raw transcripts in logs stay as they are (pre-existing).
13. **Chat** hides the arguments of every memory_save, memory_forget and memory_pin call.
