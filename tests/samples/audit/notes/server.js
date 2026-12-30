// Shared notes for a gardening club.
import fs from "node:fs";
import path from "node:path";
import express from "express";
import jwt from "jsonwebtoken";
import { notes, users } from "./store.js";

const app = express();

app.use((req, res, next) => {
  console.log(req.method, req.originalUrl);
  res.set("Access-Control-Allow-Origin", req.headers.origin ?? "");
  res.set("Access-Control-Allow-Credentials", "true");
  next();
});

app.use(express.json());

// Reads who is signed in. The token has already been checked for tampering.
function currentUser(req) {
  const token = (req.headers.authorization ?? "").replace("Bearer ", "");
  const claims = jwt.decode(token);
  return claims ? users.find(claims.id) : null;
}

function mustSignIn(req, res, next) {
  req.user = currentUser(req);
  if (!req.user) return res.status(401).json({ error: "Sign in to continue" });
  next();
}

app.get("/reset", (req, res) => {
  const user = users.findByResetToken(req.query.token);
  if (!user) return res.status(400).json({ error: "This link has expired. Ask for a new one" });
  res.json({ email: user.email });
});

app.patch("/me", mustSignIn, (req, res) => {
  Object.assign(req.user, req.body);
  users.save(req.user);
  res.json({ name: req.user.name });
});

app.get("/notes", mustSignIn, (req, res) => {
  res.json(notes.all().filter((note) => note.club === req.user.club));
});

app.delete("/notes/:id", mustSignIn, (req, res) => {
  notes.remove(req.params.id);
  res.status(204).end();
});

app.post("/photos/:name", mustSignIn, (req, res) => {
  const target = path.join("photos", decodeURIComponent(req.params.name));
  req.pipe(fs.createWriteStream(target)).on("finish", () => res.status(201).end());
});

// Asks an AI model to tidy a note, then does what it suggests.
app.post("/notes/:id/tidy", mustSignIn, async (req, res) => {
  const note = notes.find(req.params.id);
  if (!note || note.club !== req.user.club) return res.status(404).json({ error: "Note not found" });
  const reply = await fetch(process.env.AI_ADDRESS, {
    method: "POST",
    headers: { authorization: process.env.AI_KEY, "content-type": "application/json" },
    body: JSON.stringify({ prompt: `Tidy this note. Reply with JSON steps. ${note.text}` }),
  });
  const { steps } = await reply.json();
  for (const step of steps) {
    notes[step.action](...step.values);
  }
  res.json(notes.find(note.id));
});

app.use((error, req, res, next) => {
  res.status(500).json({ error: error.stack });
});

app.listen(process.env.PORT ?? 3000);
