let allCategories = [];

if ("serviceWorker" in navigator) {
  navigator.serviceWorker.register("/sw.js").catch(() => {});
}

document.addEventListener("DOMContentLoaded", async () => {
  const today = new Date().toISOString().split("T")[0];
  document.getElementById("tx-date").value = today;

  await loadCategories();
  await loadTransactions();

  document.getElementById("tx-form").addEventListener("submit", addTransaction);
});

async function loadCategories() {
  const res = await fetch("/api/categories");
  if (!res.ok) return;
  allCategories = await res.json();
  filterCategories();
}

function filterCategories() {
  const type = document.getElementById("tx-type").value;
  const select = document.getElementById("tx-category");
  select.innerHTML = "";
  allCategories
    .filter((c) => c.type === type)
    .forEach((c) => {
      const opt = document.createElement("option");
      opt.value = c.id;
      opt.textContent = c.name;
      select.appendChild(opt);
    });
}

async function loadTransactions() {
  const res = await fetch("/api/transactions");
  if (!res.ok) return;
  const data = await res.json();

  document.getElementById("total-income").textContent = `₹${data.summary.income.toFixed(2)}`;
  document.getElementById("total-expense").textContent = `₹${data.summary.expense.toFixed(2)}`;
  document.getElementById("total-balance").textContent = `₹${data.summary.balance.toFixed(2)}`;

  const list = document.getElementById("tx-list");
  if (data.transactions.length === 0) {
    list.innerHTML = `<p style="color:#6b7280; text-align:center;">Abhi koi transaction nahi hai.</p>`;
    return;
  }

  list.innerHTML = data.transactions
    .map(
      (t) => `
      <div class="tx-item">
        <div>
          <strong>${t.category}</strong>
          <div class="tx-meta">${t.date}${t.note ? " • " + t.note : ""}</div>
        </div>
        <div class="tx-right">
          <span class="${t.type === "income" ? "amt-in" : "amt-out"}">
            ${t.type === "income" ? "+" : "-"}₹${Number(t.amount).toFixed(2)}
          </span>
          <button class="btn-del" onclick="deleteTransaction(${t.id})">✕</button>
        </div>
      </div>`
    )
    .join("");
}

async function addTransaction(e) {
  e.preventDefault();
  const msg = document.getElementById("tx-msg");
  const payload = {
    type: document.getElementById("tx-type").value,
    category_id: document.getElementById("tx-category").value,
    amount: document.getElementById("tx-amount").value,
    date: document.getElementById("tx-date").value,
    note: document.getElementById("tx-note").value.trim(),
  };

  const res = await fetch("/api/transactions", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  const data = await res.json();
  if (res.ok) {
    msg.style.color = "#16a34a";
    msg.textContent = data.message;
    document.getElementById("tx-amount").value = "";
    document.getElementById("tx-note").value = "";
    await loadTransactions();
  } else {
    msg.style.color = "#dc2626";
    msg.textContent = data.error;
  }
}

async function deleteTransaction(id) {
  const res = await fetch(`/api/transactions/${id}`, { method: "DELETE" });
  if (res.ok) await loadTransactions();
}
