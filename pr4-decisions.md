# PR 4: decisions for each finding in pr4-review.md

1. **Quiet.**
   - Recheck all quiet probes after composing, immediately before speaking.
   - During playback, poll the lock and the mic about once a second. Stop if either turns quiet; that counts as not delivered.
2. **Probes fail closed:** a timeout or error means quiet.
   - Lock: also detect Omarchy's own shell lock. Find how it signals from the omarchy scripts, the quickshell lock plugin and `hyprctl layers`, and cite it.
   - Mic: exempt only Auren's own capture stream (the daemon's own pid or a stream property it sets), not descendants.
3. **One subprocess slot per briefing call**, each clearing only its own slot.
   - Stop sets a cancel token, checked after the worker returns and before speaking.
   - Never speak while a push-to-talk recording is active.
   - Add a test that calls the real Stop path.
4. **Disabling.**
   - Turning both flags off stops playback, then fully awaits the engine and collector, threads included, before any new engine starts.
   - Turning off one flag filters its items at delivery time.
   - Test with real workers.
5. **Event loop.** said(), the record I/O and the engine-startup memory.LOCK go through asyncio.to_thread. Never hold the record lock across herdr subprocesses.
6. **Text-only alerts:** the bubble wait is cancellable by Stop and push-to-talk, and releases `busy` at once.
7. **At-most-once delivery.**
   - An item is fired only if the utterance actually named it; "And one more" items stay queued.
   - A requested briefing consumes only the items that were in its prompt.
   - Write the fired mark when playback starts.
   - Stop during a reminder counts as heard and dismissed.
   - Push-to-talk preemption, a quiet abort, or a failure before any audio played re-queues the item.
   - Document this in docs/daemon.md.
8. **Reminder times.**
   - Keep the offset and store timezone-aware instants.
   - A time without an offset is local; ambiguous fall-back times take fold=0, documented.
   - memory_remind refuses nonexistent spring-forward times, giving the valid next time.
   - An explicitly offset time doesn't move with the machine timezone.
   - Add tests for New York 2026-11-01T01:30-05:00 and for spring-forward.
9. **Deferred items.**
   - An expired wipe prompt (5 min) no longer blocks proactive speech.
   - An automatic briefing held by quiet stays pending until quiet clears, for up to 3 h, and isn't lost when last_present advances.
10. **Events.**
    - A job that started after the previous poll or daemon start, and finished before first sight, is announced.
    - A parse error or partial read of herdr-jobs.json keeps the previous observation.
    - Write update_said only on delivery; a failed release check doesn't drop a pending alert.
11. **Secrets.** All reminder and alert text goes through the memory guard before any one-off model, speech, history or `_earlier`. Proactive lines may join the conversation context; say so honestly in docs/privacy.md.
12. **Wipe.**
    - Check the generation, and that memory is still on, after composing and immediately before speaking and before appending to history.
    - The wipe phrase counts .proactive.json as something to wipe.
13. **One-off process.**
    - start_new_session=True and killpg on Stop or timeout.
    - Give communicate() a hard deadline after the kill.
    - A requested briefing never holds `busy` past that.
14. **Fallback.** Any failure of the Claude call goes to Codex; the plain briefing is used only if both fail. Add "hit your limit" to the classifier.
15. **Codex** runs with no MCP servers. Find the exact `-c` override in the Codex CLI docs, and test the argv.
16. **Nits.**
    - The greeting uses night (00–04), morning, afternoon and evening.
    - Inject the clock into the reminder test.
