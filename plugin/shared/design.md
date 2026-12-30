# Design a look

The aim is a look that belongs to this app, not one that any app could have. Style preferences, such as the user's own, come before the suggestions here. Rules come before both.

## 1. Start from the subject

Write down who uses it, where, and in what light. List real objects from the subject, such as a seed packet, a till receipt or a lab notebook. Take the type, layout or one detail from them. Use real content, never "Lorem ipsum".

## 2. Choose colours by mood

Run `gw design moods`, then `gw design moods --mood <name>` for the closest. Change its colours to suit the subject. Then share them out:

- **60% neutral:** backgrounds and surfaces. Tint the grey slightly towards the accent.
- **30% structure:** a quieter second tone for menus, headers and bands.
- **10% accent:** one strong colour, only for the main action, links and the current item. If everything is bright, nothing stands out.

Keep error, success and warning separate from the accent, and always add words or an icon. In dark themes, use near-black such as `#111315`, not pure black, and show height with slightly lighter surfaces. Do not use violet or a gradient unless the subject gives a reason.

Mid-tones such as `#2980B9` and `#1ABC9C` are too light for small text on white. Use them for shapes, or darken them. Check any new pair with `gw design contrast "<text>" "<background>"`.

## 3. Choose type, space and layout

- **Type:** one or two families that are already on most computers, unless the user agrees to a download. Use few sizes, such as 14, 16, 20, 24 and 32. Body text is 16 or more, with lines 1.5 high and up to 75 characters long.
- **Space:** use steps of 4: 4, 8, 12, 16, 24, 32, 48, 64. Put more space between groups than inside them.
- **Layout:** follow the task. A list to scan wants rows. Things to compare want a table. Reading wants one column. Avoid coloured bars down one side, three equal cards, a big centred heading with two buttons, and panels inside panels.
- **Corners and shadows:** pick one corner size for each kind of thing. Use a shadow only for what floats.

## 4. Offer three directions

If the look matters to the user and they have not chosen one, write three directions in one TOML file in a temporary folder. Copy the form of a mood, then change its colours. The starting colours are refused, because an app that keeps them looks like every other.

Directions must differ in layout, type and colour. Each needs one **detail from the subject** that nobody would put in a different app, and the styles that draw it:

```toml
[sample]
name = "Till roll"
action = "Add a sale"
items = ["Garden twine | 3 left", "Wood screws | 120 left"]

[receipt]
about = "A shop receipt: narrow, plain and quick to check"
detail = "The torn zigzag edge of till paper"
styles = """
li { border-bottom: 1px dashed var(--border); }
.page { clip-path: polygon(0 0, 100% 0, 100% 98%, 50% 100%, 0 98%); }
"""
```

The page has `nav`, `.page`, `h3`, `p`, `ul`, `li` (with `b` and `small`), `input` and `button`. Draw with borders, gradients, shapes and `::before`, never pictures or web links. Keep patterns and lines away from text. Promise only what the page shows.

Run `gw design preview <file>` and give the user the page to open. Do not publish it. Say in a line what each direction is good for, and which you suggest. Then stop until they pick.

## 5. Build it

Put every colour, size, space and speed in one list of named values, and use only those. Name them by job, in pairs, such as `--surface` and `--surface-foreground`.

- **With plain HTML:** use real `<button>`, `<dialog>`, `<details>` and `<select>` elements. They already work with keyboards and screen readers.
- **With React:** suggest shadcn/ui (https://ui.shadcn.com) for ready-made parts, or Radix Primitives (https://www.radix-ui.com) for behaviour alone. Both are free. Ask before adding them. Change the default colours, corners and type, as many apps now share them.
- **Use the subject's detail on the main item,** not only in the header. A list of seed packets should look like packets. Show facts the way the subject does: a packet prints its sowing months as a 12-month strip, not as a label.
- **Give items of one kind the same shape.**
- **Put the main action on the first screen,** and in the empty message.
- **Give every pop-up a visible way out.** A tap outside must not lose what was typed. Name buttons by what they do: "Delete", not "Yes".
- **Hide things for real.** A `display` value cancels the `hidden` attribute, so add `[hidden] { display: none !important; }`.

## 6. Look at it, then improve it

If you can take screenshots, look at phone (375 px), tablet and desktop widths, in every state: empty, loading, failed and full. If you cannot, say so and ask the user to look. Ask yourself: what do I see first? What could be removed? Would this suit a different app just as well? Fix the weakest point before you show the user.
