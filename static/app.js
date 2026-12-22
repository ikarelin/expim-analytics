const $ = (s) => document.querySelector(s);
const money = (n) => new Intl.NumberFormat('ru-RU', {maximumFractionDigits:0}).format(n || 0) + ' ₽';
const number = (n) => new Intl.NumberFormat('ru-RU').format(n || 0);
const esc = (v) => String(v ?? '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
let meta = {products: [], marketplaces: []};
let currentView = 'overview';
let operationType = 'sale';

async function api(url, options) {
  const response = await fetch(url, options);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || 'Не удалось выполнить запрос');
  return data;
}
function expenses(s) { return s.commission + s.logistics + s.advertising; }
function renderRows(items, columns) {
  if (!items.length) return `<tr><td class="empty" colspan="${columns}">Нет операций за выбранный период</td></tr>`;
  return items;
}
function setView(view) {
  currentView = view;
  document.querySelectorAll('.view').forEach(el => el.classList.toggle('active', el.id === `${view}-view`));
  document.querySelectorAll('.nav-item').forEach(el => el.classList.toggle('active', el.dataset.view === view));
  const labels = {overview:'Обзор',sales:'Продажи',stock:'Товарные остатки',purchases:'Поступления'};
  $('#crumb').textContent = labels[view];
  $('#page-title').textContent = view === 'overview' ? 'Доброе утро' : labels[view];
  $('#add-sale').classList.toggle('hidden', view !== 'overview');
  $('#add-sale').textContent = '＋ Добавить продажу';
  loadDashboard();
}
function renderChart(daily) {
  const root = $('#revenue-chart');
  if (!daily.length) { root.innerHTML = '<div class="empty">Нет продаж за выбранный период</div>'; return; }
  const max = Math.max(...daily.map(x => x.revenue), 1);
  root.innerHTML = daily.map(x => {
    const height = Math.max(4, x.revenue / max * 100);
    const label = new Date(`${x.date}T12:00:00`).toLocaleDateString('ru-RU', {day:'2-digit',month:'short'}).replace('.', '');
    return `<div class="bar-col" title="${label}: ${money(x.revenue)}"><div class="bar ${x.revenue === max ? 'peak' : ''}" style="height:${height}%"></div><span>${label}</span></div>`;
  }).join('');
}
function renderProducts(products) {
  $('#product-table').innerHTML = renderRows(products.map(p => `<tr><td>${esc(p.product)}</td><td class="money">${money(p.revenue)}</td><td>${money(p.cogs + p.expenses)}</td><td class="profit">${money(p.profit)}</td><td class="margin">${p.margin}%</td></tr>`), 5);
}
function renderMarketplaces(items) {
  const root = $('#marketplace-list');
  const max = Math.max(...items.map(x => x.revenue), 1);
  root.innerHTML = items.length ? items.map(m => `<div class="market-row"><div><div class="market-name">${esc(m.marketplace)}</div><div class="market-meta">${number(m.units)} шт. · прибыль ${money(m.profit)}</div></div><div class="market-value">${money(m.revenue)}</div><div class="market-track"><i style="width:${m.revenue/max*100}%"></i></div></div>`).join('') : '<div class="empty">Нет продаж за выбранный период</div>';
}
function saleRow(s, compact=false) {
  const exp = expenses(s);
  const platform = s.marketplace === 'Wildberries' ? '<span class="pill wb">WB</span>' : '<span class="pill">Ozon</span>';
  if (compact) return `<tr><td>${s.date.slice(5)}</td><td>${platform}</td><td>${esc(s.product)}</td><td>${s.quantity}</td><td class="money">${money(s.revenue)}</td><td>${money(s.cogs)}</td><td>${money(exp)}</td><td class="profit">${money(s.profit)}</td></tr>`;
  const fifo = s.fifo_allocations.map(a => `${a.quantity} шт. × ${money(a.unit_cost)} · поступление ${esc(a.receipt_date)}`).join('<br>');
  return `<tr><td>${s.date}</td><td>${platform}</td><td>${esc(s.product)}</td><td>${s.quantity}</td><td>${money(s.unit_price)}</td><td class="money">${money(s.revenue)}</td><td><details class="fifo-detail"><summary>${money(s.cogs)}</summary><div>${fifo}</div></details></td><td>${money(s.commission)}</td><td>${money(s.logistics)}</td><td>${money(s.advertising)}</td><td class="profit">${money(s.profit)}</td></tr>`;
}
function renderStock(stock) {
  $('#stock-table').innerHTML = renderRows(stock.map(s => `<tr><td>${esc(s.product)}</td><td>${number(s.quantity)} шт.</td><td class="money">${money(s.value)}</td><td>${s.lots.map(l => `<span class="lot-line">${l.quantity} шт. × ${money(l.unit_cost)}</span>`).join('') || 'Нет партий'}</td></tr>`), 4);
  $('#stock-mini').innerHTML = stock.map(s => `<i style="flex:${Math.max(s.value,1)}"></i>`).join('');
}
function renderReceipts(receipts) {
  $('#receipts-table').innerHTML = renderRows(receipts.map(r => `<tr><td>${r.date}</td><td>${esc(r.product)}</td><td>${esc(r.supplier || 'Не указан')}</td><td>${number(r.quantity)} шт.</td><td>${money(r.unit_cost)}</td><td class="money">${money(r.quantity*r.unit_cost)}</td></tr>`), 6);
}
async function loadDashboard() {
  const from = $('#date-from').value;
  const to = $('#date-to').value;
  try {
    const data = await api(`/api/dashboard?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
    const k = data.kpis;
    $('#kpi-profit').textContent = money(k.profit);
    $('#kpi-margin').textContent = `${k.margin}%`;
    $('#kpi-revenue').textContent = money(k.revenue);
    $('#kpi-units').textContent = number(k.units);
    $('#kpi-cogs').textContent = money(k.cogs);
    $('#kpi-expenses').textContent = money(k.expenses);
    $('#stock-value').textContent = money(k.stock_value);
    $('#stock-units').textContent = `${number(k.stock_units)} единиц на складе`;
    $('#stock-kpi-value').textContent = money(k.stock_value);
    $('#stock-kpi-units').textContent = number(k.stock_units);
    renderChart(data.daily);
    renderProducts(data.products);
    renderMarketplaces(data.marketplaces);
    $('#recent-sales').innerHTML = renderRows([...data.sales].reverse().slice(0,5).map(s => saleRow(s,true)), 8);
    $('#sales-table').innerHTML = renderRows([...data.sales].reverse().map(s => saleRow(s,false)), 11);
    renderStock(data.stock);
    renderReceipts(data.receipts);
    $('#updated-at').textContent = `Обновлено ${new Date().toLocaleTimeString('ru-RU',{hour:'2-digit',minute:'2-digit'})}`;
  } catch (error) {
    $('#updated-at').textContent = error.message;
  }
}
async function loadMeta() {
  meta = await api('/api/meta');
  $('#sale-product').innerHTML = meta.products.map(p => `<option value="${p.id}">${p.name}</option>`).join('');
  $('#receipt-product').innerHTML = meta.products.map(p => `<option value="${p.id}">${p.name}</option>`).join('');
  $('#sale-marketplace').innerHTML = meta.marketplaces.map(m => `<option value="${m.id}">${m.name}</option>`).join('');
}
function openModal(type) {
  operationType = type;
  const receipt = type === 'receipt';
  $('#modal-title').textContent = receipt ? 'Новое поступление' : 'Добавить продажу';
  $('#sale-fields').classList.toggle('hidden', receipt);
  $('#receipt-fields').classList.toggle('hidden', !receipt);
  $('#submit-operation').textContent = receipt ? 'Сохранить поступление' : 'Сохранить продажу';
  $('#form-error').textContent = '';
  $('#modal').classList.add('open');
}
function closeModal() { $('#modal').classList.remove('open'); }

document.querySelectorAll('.nav-item').forEach(button => button.addEventListener('click', () => setView(button.dataset.view)));
document.querySelectorAll('[data-go]').forEach(link => link.addEventListener('click', e => { e.preventDefault(); setView(link.dataset.go); }));
$('#date-from').addEventListener('change', loadDashboard);
$('#date-to').addEventListener('change', loadDashboard);
$('#refresh').addEventListener('click', loadDashboard);
$('#dismiss-notice').addEventListener('click', () => $('.notice').remove());
$('#add-sale').addEventListener('click', () => openModal('sale'));
$('#add-sale-2').addEventListener('click', () => openModal('sale'));
$('#add-receipt').addEventListener('click', () => openModal('receipt'));
$('#add-receipt-2').addEventListener('click', () => openModal('receipt'));
$('#modal-close').addEventListener('click', closeModal);
$('#cancel-modal').addEventListener('click', closeModal);
$('#modal').addEventListener('click', e => { if (e.target === $('#modal')) closeModal(); });
$('#operation-form').addEventListener('submit', async e => {
  e.preventDefault();
  const form = e.currentTarget;
  const values = Object.fromEntries(new FormData(form).entries());
  const payload = operationType === 'receipt'
    ? {date:values.receipt_date, product_id:values.receipt_product_id, quantity:values.receipt_quantity, unit_cost:values.unit_cost, supplier:values.supplier}
    : {date:values.date, product_id:values.product_id, marketplace_id:values.marketplace_id, quantity:values.quantity, unit_price:values.unit_price, commission:values.commission, logistics:values.logistics, advertising:values.advertising};
  const button = $('#submit-operation');
  button.disabled = true;
  button.textContent = 'Сохраняем…';
  $('#form-error').textContent = '';
  try {
    await api(operationType === 'receipt' ? '/api/receipts' : '/api/sales', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(payload)});
    closeModal();
    await loadDashboard();
    if (operationType === 'receipt') setView('purchases'); else setView('sales');
  } catch (error) {
    $('#form-error').textContent = error.message;
  } finally {
    button.disabled = false;
    button.textContent = operationType === 'receipt' ? 'Сохранить поступление' : 'Сохранить продажу';
  }
});

(async function init(){
  try { await loadMeta(); await loadDashboard(); }
  catch (error) { $('#updated-at').textContent = error.message; }
})();
