# Fix what the user chose

`gw` is the same command as before.

1. **Record the choice.** Run `gw select "<audit folder>" "<the user's reply>"`. If it is not clear, ask. Never guess. It prints the only files you may change.
2. **Plan the order.** Fix High faults first. Tell the user if two fixes affect each other, or if one could change how the app behaves for its users.
3. **Fix one finding at a time:**
   - For a fault in how the code behaves, first write a small test that fails because of it. Save it with the project's tests, or in a new `tests` folder, so that it stays with the project. You can always add new test files. Ask before running anything, and show the command. One yes can cover the same test command for the whole job.
   - Make the smallest change that fixes the cause. Keep the project's structure, names and language.
   - Run the test again, then the project's other tests. Never weaken a test to make it pass.
   - If you cannot run a test, say so and explain how you checked the fix.
4. **Stay inside the list.** If a fix needs another file, stop and ask. To add it, put the file in that finding's `files`, then run `gw report` and `gw select` again.
5. **Check.** Run `gw guard "<audit folder>"`. Undo your own unplanned changes. If the user made a change, leave it and mention it.
6. **Scan again.** Run `gw scan` and confirm that the leads you fixed have gone. Check every other High lead against the report. If one is not there, read the code and tell the user about it. Never assume that another finding covers it.

## Report back

Keep it short: what you fixed, what you skipped, what the tests showed, and anything you could not check. Do not commit unless the user asks.
