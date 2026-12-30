const results = document.querySelector("#results");
const status = document.querySelector("#status");

let loading = false;
let failed = false;

function showStatus() {
  status.textContent = loading ? "Searching…" : failed ? "Search failed" : "";
}

async function search(words) {
  loading = true;
  failed = false;
  showStatus();
  try {
    const reply = await fetch("/search?q=" + encodeURIComponent(words));
    const courts = await reply.json();
    results.replaceChildren(...courts.map(courtItem));
    loading = false;
  } catch {
    failed = true;
  }
  showStatus();
}

document.querySelector("#words").addEventListener("input", (event) => {
  search(event.target.value);
});

function saveFavourite(name) {
  try {
    const saved = JSON.parse(localStorage.getItem("favourites") || "[]");
    localStorage.setItem("favourites", JSON.stringify([...saved, name]));
  } catch {}
}

function clearFavourites() {
  localStorage.removeItem("favourites");
}

function courtItem(court) {
  const item = document.createElement("li");
  item.textContent = court.name;
  return item;
}
