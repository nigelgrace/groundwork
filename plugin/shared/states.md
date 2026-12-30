# Find hidden states and test which bad ones can happen

A hidden state machine is a set of values that together describe one state, such as `loading`, `error` and `data`. Separate values allow nonsense, such as "loading and failed".

Below, `gw` means the `python "...gw.py"` command that printed this guide. Run it from the user's project folder. Keep your own files, such as models and tests, in a temporary folder outside the project.

## 1. Find

`gw states find` lists likely groups, with the lines that change them. Show the user the list. Work on the most urgent first, or the ones they pick. Tell them about any files marked NOT CHECKED.

## 2. Model

Read the listed lines and the code around them. Then write one JSON file for each group:

```json
{
  "variables": {
    "loading": {"code": "src/app.js#loading@file", "values": [false, true]},
    "error": {"code": "src/app.js#error@file", "values": [null, "set"]},
    "waiting": {"code": null, "values": ["none", "one"]}
  },
  "start": {"loading": [false], "error": [null], "waiting": ["none"]},
  "start_at": ["src/app.js:3", "src/app.js:4"],
  "changes": [
    {"name": "start search", "when": {"loading": [false]}, "when_at": ["src/app.js:9"],
     "set": {"loading": [true], "waiting": ["one"]}, "at": ["src/app.js:10"]},
    {"name": "search fails", "when": {"waiting": ["one"]},
     "set": {"error": ["set"], "waiting": ["none"]}, "at": ["src/app.js:15"]}
  ],
  "never": [{"name": "loading and failed", "when": {"loading": [true], "error": ["set"]}}],
  "ignored": [{"at": "src/other.js:7", "why": "A different object called state"}]
}
```

- `code` is copied from `find`. Use `null` for things outside the code, such as a reply that has not arrived.
- Use `"set"` for "has some data". Lists mean "any one of these".
- `at` lists every line that makes the change. `when_at` lists the line that checks the condition.
- If a step can only follow another, such as a reply after a request, use a value outside the code, like `waiting` above. Do not drop the order, or the answer will show routes that cannot happen.
- For values in the code, give a `when` only if a line truly checks it. Do not assume a button is disabled or a user is patient.
- Split a function at each wait. Other code can run there, so model the reply as its own change.
- Let the user act twice, and let replies arrive late, out of order or not at all.
- Ask the user which states must never happen, if the code does not make it clear.

## 3. Check

`gw states check <model.json>`

Fix every point where the model and code differ, then run it again. Use `ignored` only with a true reason, and show those reasons to the user. Never change the model just to get a better answer.

| Label | Meaning |
|---|---|
| POSSIBLE | The model reaches it. The route is shown. |
| NOT REACHABLE IN THE MODEL | No route exists, if the model is right. Read each condition it relies on in the code, and tell the user what you saw. |
| UNKNOWN | The model does not cover the code, or is too large. Give the reason that the command printed. |

## 4. Prove

A test turns POSSIBLE into CONFIRMED. It runs the project's own code on the user's computer, in a copy of the project. It is not a sandbox. **Ask first, and show the exact command.**

Write a small test that follows the route using the project's real code. Load that code from the current folder, never from the project's full path, or the copy is not used. Replace outside services with stand-ins. If it reaches the state, it must print `REACHED: ` and the bad state's name, then finish without an error.

`gw states prove <model.json> --bad "loading and failed" --test <test file> -- python <test file name>`

For JavaScript, use `node` in place of `python`, if it is installed. If the test cannot run, leave the label as POSSIBLE and say why.

## 5. Report

Say "confirmed" only after `prove` prints CONFIRMED. For each bad state, give its label, the route in plain words, and the lines involved. Suggest one value that holds the whole state, such as `state = "loading"`. Change nothing until the user agrees.

## For a new design

Before any code exists, write the model with every `code` as `null` and no `at` or `when_at`. In a plan, save it in the project's `.groundwork/states/` folder. Run `gw states check <model.json> --design`. Change the design until no bad state is POSSIBLE.
