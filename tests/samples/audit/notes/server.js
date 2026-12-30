// Shared notes for a gardening club. It runs on the club's own computer.
import express from "express";
import { notes } from "./store.js";

const app = express();

app.use(express.json());
app.use(express.static("public"));

// Returns the ten newest notes.
app.get("/notes", (req, res) => {
  res.json(notes.all());
});

app.put("/drafts", (req, res) => {
  req.body.forEach(notes.save);
  res.status(204).end();
});

app.delete("/drafts/:id", (req, res) => {
  notes.remove(req.params.id);
  res.status(204).end();
});

// Asks an AI model to tidy a note, and returns its suggestion.
app.post("/notes/:id/tidy", async (req, res) => {
  const note = notes.find(req.params.id);
  if (!note) return res.status(404).json({ error: "We could not find that note" });
  const reply = await fetch(process.env.AI_ADDRESS, {
    method: "POST",
    headers: { authorization: process.env.AI_KEY, "content-type": "application/json" },
    body: JSON.stringify({ prompt: `Tidy this note. ${note.text}` }),
  });
  const { text } = await reply.json();
  res.json({ suggestion: text });
});

app.listen(process.env.PORT ?? 3000, "127.0.0.1");
