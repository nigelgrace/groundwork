# Build the approved plan

`gw` is the same command as before.

Start with `gw plan status`. It shows the next step, and works in a new conversation too. If it says the plan is not approved, or has changed, stop and sort that out with the user first.

The approval is saved in a file, and a downloaded project could include one. If the user did not approve the plan in this conversation, show them the recorded date and reply, and ask if it was theirs before you build.

For each step, in order:

1. **Say what you will build,** in one sentence.
2. **Write the test first** for behaviour the plan says must never break. Check that it fails for the right reason.
3. **Build only this step,** in the smallest way that works. Follow the plan's language, structure, states and look. If the plan uses one value for a state, do not split it into flags.
4. **Run the tests.** Ask before you first run the project's code, and show the command. One yes covers that test command for the whole build. Never weaken a test to make it pass.
5. **Try it as a user would,** if you can. Check the "Done when" text yourself. Then try to break it: saved data that cannot be read, a failed save, a wrong number, a cancelled action. Fix a fault at the one place that every route passes through, then try each route: add, edit, delete and import. Data that cannot be read, even one item in a list, must never be left out of the next save or written over until the user agrees. For a screen, follow steps 5 and 6 of `gw design guide`.
6. **Finish it.** Run `gw plan done <number> --shown "<what the tests printed>"`. If it lists serious leads, look at each one in the code and fix the real faults. Dismiss the rest only with a true reason, and tell the user that reason.
7. **Tell the user** what now works, how to try it, and anything you could not check. Then ask whether to go on. If they asked for the whole build at once, carry on to the next step.

If you could not run the tests, for example because they need a browser, do not say that they passed. Ask the user to run them, and wait for the result before you finish that step. If they cannot, use `--shown` to say what you checked instead.

## If the plan needs to change

Stop building. Explain what you found and suggest a change. Once the user agrees, edit the plan, run `gw plan check`, show what changed, and ask for approval again. Finished steps stay finished, as long as their names stay the same.

## Rules while building

- Install nothing, and add no outside package, unless the plan names it. Ask first.
- Do not commit, publish or send anything unless the user asks.
- When every step is finished, offer to run `code-audit`. Remind the user that security still needs its own check.
