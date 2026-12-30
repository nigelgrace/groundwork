import { useState } from "react";

export function Upload({ send }) {
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  async function start(file) {
    setDone(false);
    setBusy(true);
    await send(file);
    setBusy(false);
    setDone(true);
  }

  return (
    <button disabled={busy} onClick={() => start("a")}>
      {done ? "It's sent" : "Send"}
    </button>
  );
}
