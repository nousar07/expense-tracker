let expenseChart = null;
let allTransactions = [];

// Set today's date as default
document.getElementById('date').valueAsDate = new Date();

function getSelectedMonth() {
  return document.getElementById('filter-month').value;
}

async function loadSummary() {
  const month = getSelectedMonth();
  const url = month ? `/api/summary?month=${month}` : '/api/summary';
  const res = await fetch(url);
  const data = await res.json();

  document.getElementById('total-balance').textContent = `₹${data.balance.toFixed(2)}`;
  document.getElementById('total-income').textContent = `₹${data.income.toFixed(2)}`;
  document.getElementById('total-expense').textContent = `₹${data.expense.toFixed(2)}`;

  updateBudgetUI(data.budget);
  renderChart(data.categories);
}

function updateBudgetUI(budget) {
  const bar = document.getElementById('budget-progress-bar');
  const statusText = document.getElementById('budget-status-text');
  const spentLabel = document.getElementById('budget-spent-label');
  const limitLabel = document.getElementById('budget-limit-label');
  const banner = document.getElementById('budget-alert-banner');

  const periodLabel = budget.period.charAt(0).toUpperCase() + budget.period.slice(1);
  spentLabel.textContent = `Spent: ₹${budget.spent.toFixed(2)} (${budget.start_date} to ${budget.end_date})`;

  if (!budget.limit || budget.limit <= 0) {
    limitLabel.textContent = 'Limit: Not set';
    statusText.textContent = 'Set a daily, weekly, monthly, or custom date limit.';
    bar.style.width = '0%';
    bar.className = 'progress-fill';
    banner.style.display = 'none';
    return;
  }

  limitLabel.textContent = `Limit: ₹${budget.limit.toFixed(2)} (${periodLabel})`;
  const clampedPercent = Math.min(budget.percent, 100);
  bar.style.width = `${clampedPercent}%`;

  if (budget.percent >= 100) {
    bar.className = 'progress-fill danger';
    statusText.textContent = `Alert: You exceeded your ${periodLabel.toLowerCase()} limit!`;
    banner.className = 'alert-banner danger';
    banner.textContent = `Budget Alert: You've spent ₹${budget.spent.toFixed(2)} of your ₹${budget.limit.toFixed(2)} ${periodLabel.toLowerCase()} limit (${budget.percent}%).`;
    banner.style.display = 'block';
  } else if (budget.percent >= 75) {
    bar.className = 'progress-fill warning';
    statusText.textContent = `Warning: ${budget.percent}% of your ${periodLabel.toLowerCase()} limit used.`;
    banner.className = 'alert-banner warning';
    banner.textContent = `Heads up: You've used ${budget.percent}% of your ₹${budget.limit.toFixed(2)} ${periodLabel.toLowerCase()} limit.`;
    banner.style.display = 'block';
  } else {
    bar.className = 'progress-fill';
    statusText.textContent = `On track: ${budget.percent}% of your ${periodLabel.toLowerCase()} limit used.`;
    banner.style.display = 'none';
  }
}

function renderChart(categories) {
  const labels = Object.keys(categories);
  const values = Object.values(categories);
  const total = values.reduce((a, b) => a + b, 0);
  const emptyMsg = document.getElementById('no-chart-data');
  const container = document.querySelector('.chart-container');
  const canvas = document.getElementById('expenseChart');

  if (labels.length === 0 || total === 0) {
    container.style.display = 'none';
    emptyMsg.style.display = 'block';
    return;
  }

  container.style.display = 'block';
  emptyMsg.style.display = 'none';

  if (expenseChart) {
    expenseChart.destroy();
  }

  // Center text plugin (Total Expense inside doughnut)
  const centerTextPlugin = {
    id: 'centerText',
    afterDraw(chart) {
      const { ctx, chartArea } = chart;
      if (!chartArea) return;
      const cx = (chartArea.left + chartArea.right) / 2;
      const cy = (chartArea.top + chartArea.bottom) / 2;

      ctx.save();
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';

      ctx.font = '600 13px system-ui, -apple-system, sans-serif';
      ctx.fillStyle = '#64748b';
      ctx.fillText('Total Spent', cx, cy - 12);

      ctx.font = '700 20px system-ui, -apple-system, sans-serif';
      ctx.fillStyle = '#0f172a';
      ctx.fillText(`₹${total.toFixed(0)}`, cx, cy + 12);
      ctx.restore();
    }
  };

  expenseChart = new Chart(canvas, {
    type: 'doughnut',
    data: {
      labels: labels.map((l, i) => {
        const pct = ((values[i] / total) * 100).toFixed(1);
        return `${l}: ₹${values[i].toFixed(0)} (${pct}%)`;
      }),
      datasets: [{
        data: values,
        backgroundColor: ['#ef4444', '#f59e0b', '#3b82f6', '#8b5cf6', '#10b981', '#06b6d4', '#64748b'],
        borderWidth: labels.length === 1 ? 0 : 2,
        borderColor: '#ffffff',
        hoverOffset: 8
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      cutout: '65%',
      animation: {
        animateRotate: true,
        animateScale: true,
        duration: 500
      },
      plugins: {
        legend: {
          position: 'bottom',
          labels: {
            padding: 14,
            usePointStyle: true,
            font: { size: 12, weight: '600' }
          }
        },
        tooltip: {
          callbacks: {
            label: function (ctx) {
              const val = ctx.parsed || 0;
              const pct = ((val / total) * 100).toFixed(1);
              return ` ₹${val.toFixed(2)} (${pct}%)`;
            }
          }
        }
      }
    },
    plugins: [centerTextPlugin]
  });
}

async function loadTransactions() {
  const month = getSelectedMonth();
  const url = month ? `/api/transactions?month=${month}` : '/api/transactions';
  const res = await fetch(url);
  allTransactions = await res.json();

  const tbody = document.getElementById('tx-list');
  if (allTransactions.length === 0) {
    tbody.innerHTML = '<tr><td colspan="5" class="muted">No transactions found.</td></tr>';
    return;
  }

  tbody.innerHTML = allTransactions.map(t => `
    <tr>
      <td>${t.date}</td>
      <td>${t.category}</td>
      <td>${t.note || '-'}</td>
      <td class="${t.type === 'income' ? 'amount-income' : 'amount-expense'}">
        ${t.type === 'income' ? '+' : '-'}₹${t.amount.toFixed(2)}
      </td>
      <td>
        <div class="action-btns">
          <button class="btn-edit" onclick="openEditModal(${t.id})">Edit</button>
          <button class="btn-delete" onclick="deleteTransaction(${t.id})">Delete</button>
        </div>
      </td>
    </tr>
  `).join('');
}

// Add Transaction
document.getElementById('tx-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const payload = {
    category_id: document.getElementById('category_id').value,
    amount: document.getElementById('amount').value,
    note: document.getElementById('note').value,
    date: document.getElementById('date').value
  };

  await fetch('/api/transactions', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });

  document.getElementById('amount').value = '';
  document.getElementById('note').value = '';
  loadSummary();
  loadTransactions();
});

// Edit Transaction Modal
function openEditModal(id) {
  const tx = allTransactions.find(t => t.id === id);
  if (!tx) return;
  document.getElementById('edit-id').value = tx.id;
  document.getElementById('edit-category-id').value = tx.category_id;
  document.getElementById('edit-amount').value = tx.amount;
  document.getElementById('edit-note').value = tx.note;
  document.getElementById('edit-date').value = tx.date;
  document.getElementById('edit-modal').style.display = 'flex';
}

function closeEditModal() {
  document.getElementById('edit-modal').style.display = 'none';
}

document.getElementById('edit-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const id = document.getElementById('edit-id').value;
  const payload = {
    category_id: document.getElementById('edit-category-id').value,
    amount: document.getElementById('edit-amount').value,
    note: document.getElementById('edit-note').value,
    date: document.getElementById('edit-date').value
  };

  await fetch(`/api/transactions/${id}`, {
    method: 'PUT',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });

  closeEditModal();
  loadSummary();
  loadTransactions();
});

// Budget Modal
function openBudgetModal() {
  document.getElementById('budget-modal').style.display = 'flex';
  toggleCustomDates();
}

function closeBudgetModal() {
  document.getElementById('budget-modal').style.display = 'none';
}

function toggleCustomDates() {
  const period = document.getElementById('budget-period-input').value;
  document.getElementById('custom-date-fields').style.display = period === 'custom' ? 'block' : 'none';
}

document.getElementById('budget-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const payload = {
    limit: document.getElementById('budget-limit-input').value,
    period: document.getElementById('budget-period-input').value,
    start_date: document.getElementById('budget-start-input').value,
    end_date: document.getElementById('budget-end-input').value
  };

  await fetch('/api/budget', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(payload)
  });

  closeBudgetModal();
  loadSummary();
});

// Delete Transaction
async function deleteTransaction(id) {
  await fetch(`/api/transactions/${id}`, { method: 'DELETE' });
  loadSummary();
  loadTransactions();
}

// Month filter updates BOTH table and summary/chart
document.getElementById('filter-month').addEventListener('change', () => {
  loadSummary();
  loadTransactions();
});

// Initial load
loadSummary();
loadTransactions();
