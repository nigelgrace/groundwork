const list = document.querySelector("#notes");
const saveButton = document.querySelector("#save");
let drafts = JSON.parse(localStorage.getItem("drafts") ?? "[]");
let isSaving = false;

function headers() {
  return { authorization: `Bearer ${localStorage.getItem("sign-in-token")}` };
}

function showDrafts() {
  list.replaceChildren(
    ...drafts.map((draft, index) => {
      const item = document.createElement("li");
      const remove = document.createElement("button");
      item.textContent = draft.text;
      remove.textContent = "Remove";
      remove.addEventListener("click", async () => {
        await fetch(`/drafts/${draft.id}`, { method: "DELETE", headers: headers() });
        drafts.splice(index, 1);
        showDrafts();
      });
      item.append(remove);
      return item;
    }),
  );
}

saveButton.addEventListener("click", async () => {
  if (isSaving) return;
  isSaving = true;
  saveButton.textContent = "Saving…";
  await fetch("/drafts", { method: "PUT", headers: headers(), body: JSON.stringify(drafts) });
  isSaving = false;
  saveButton.textContent = "Save";
});

document.querySelector("#import").addEventListener("change", async (event) => {
  drafts = JSON.parse(await event.target.files[0].text());
  localStorage.setItem("drafts", JSON.stringify(drafts));
  showDrafts();
});

showDrafts();
