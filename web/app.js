"use strict";

const $ = (selector, root = document) => root.querySelector(selector);
const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));
const state = { network: null, summary: null, result: null, busy: false };
const numberFormat = new Intl.NumberFormat("en-IN");
const moneyFormat = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 2 });

function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined && text !== null) node.textContent = String(text);
  return node;
}
function formatKg(value) { return numberFormat.format(value || 0) + " kg"; }
function formatMoney(value) { return moneyFormat.format(value || 0); }
function formatCommodity(value) { return String(value || "").replace(/(^|-|_)\w/g, match => match.toUpperCase().replace(/[-_]/g, " ")); }
function newId(prefix, value) {
  const slug = String(value || "record").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 24) || "record";
  return prefix + "-" + slug + "-" + Math.random().toString(36).slice(2, 7);
}
function toast(message, isError = false) {
  const region = $("#toast-region");
  const node = element("div", "toast" + (isError ? " error" : ""), message);
  region.append(node);
  window.setTimeout(() => node.remove(), 4200);
}
async function api(path, options = {}) {
  const request = { method: options.method || "GET", headers: {} };
  if (options.body !== undefined) {
    request.headers["Content-Type"] = "application/json";
    request.body = JSON.stringify(options.body);
  }
  const response = await fetch(path, request);
  const text = await response.text();
  let payload = {};
  try { payload = text ? JSON.parse(text) : {}; } catch (_) { throw new Error("The server returned an invalid response."); }
  if (!response.ok) throw new Error(payload.error || "The request could not be completed.");
  return payload;
}
function setBusy(value) {
  state.busy = value;
  $$('[data-action="run-optimizer"]').forEach(button => {
    button.disabled = value;
    button.textContent = value ? "Optimizing…" : "✳  Run optimization";
  });
}
function setView(name) {
  const valid = ["overview", "network", "optimizer", "data"].includes(name) ? name : "overview";
  $$(".view").forEach(view => view.classList.toggle("is-visible", view.id === "view-" + valid));
  $$(".nav-item").forEach(button => {
    const active = button.dataset.view === valid;
    button.classList.toggle("is-active", active);
    if (active) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  });
  const labels = { overview: "Overview", network: "Network", optimizer: "Optimizer", data: "Data workspace" };
  $("#current-section").textContent = labels[valid];
  $("#sidebar").classList.remove("is-open");
  if (valid === "optimizer") renderOptimizer();
}
function sumByCommodity(records, key) {
  const totals = Object.create(null);
  records.forEach(record => { totals[record.commodity] = (totals[record.commodity] || 0) + record[key]; });
  return totals;
}
function renderOverview() {
  if (!state.summary || !state.network) return;
  const summary = state.summary;
  const values = {
    supply: formatKg(summary.total_supply_kg),
    demand: formatKg(summary.total_demand_kg),
    coverage: summary.supply_coverage_pct.toFixed(1) + "%",
    lanes: numberFormat.format(summary.enabled_lanes)
  };
  Object.keys(values).forEach(key => { const target = $('[data-kpi="' + key + '"]'); if (target) target.textContent = values[key]; });
  $("#farm-count").textContent = numberFormat.format(summary.farms);
  $("#market-count").textContent = numberFormat.format(summary.markets);
  $("#lane-count").textContent = numberFormat.format(summary.enabled_lanes);
  $("#readiness-value").textContent = summary.supply_coverage_pct.toFixed(0) + "%";
  $("#readiness-ring").style.background = "conic-gradient(#4d926b 0deg, #4d926b " + Math.min(summary.supply_coverage_pct, 100) * 3.6 + "deg, #edf2ec " + Math.min(summary.supply_coverage_pct, 100) * 3.6 + "deg)";
  $("#readiness-title").textContent = summary.supply_coverage_pct >= 100 ? "Supply covers demand" : "Supply capacity gap";
  $("#readiness-description").textContent = summary.supply_coverage_pct >= 100 ? "Aggregate supply is at least as high as current demand." : formatKg(summary.total_demand_kg - summary.total_supply_kg) + " demand exceeds aggregate supply.";
  const supply = sumByCommodity(state.network.farms, "available_kg");
  const demand = sumByCommodity(state.network.markets, "demand_kg");
  const commodities = Array.from(new Set(Object.keys(supply).concat(Object.keys(demand)))).sort();
  const chart = $("#commodity-chart");
  chart.replaceChildren();
  if (!commodities.length) chart.append(element("div", "empty-state", "No commodity records available."));
  commodities.forEach(commodity => {
    const row = element("div", "commodity-row");
    row.append(element("span", "commodity-name", formatCommodity(commodity)));
    const bars = element("div", "bar-stack");
    const max = Math.max(supply[commodity] || 0, demand[commodity] || 0, 1);
    [["bar-fill", supply[commodity] || 0], ["bar-fill demand", demand[commodity] || 0]].forEach(item => {
      const track = element("div", "bar-track");
      const fill = element("div", item[0]);
      fill.style.width = Math.max(item[1] / max * 100, item[1] ? 1 : 0) + "%";
      track.append(fill); bars.append(track);
    });
    row.append(bars, element("span", "bar-values", numberFormat.format(supply[commodity] || 0) + " / " + numberFormat.format(demand[commodity] || 0)));
    chart.append(row);
  });
  const allocationTarget = $("#overview-allocations");
  allocationTarget.replaceChildren();
  if (!state.result || !state.result.allocations.length) {
    allocationTarget.append(element("div", "empty-state", "Run optimization to generate shipment recommendations."));
  } else renderAllocationTable(allocationTarget, state.result.allocations, 5);
  if (state.result) {
    $("#insight-title").textContent = state.result.status === "complete" ? "Demand is fully allocated." : "A measurable demand gap remains.";
    $("#insight-copy").textContent = formatKg(state.result.shipped_kg) + " allocated at an estimated " + formatMoney(state.result.total_cost_inr) + ". " + formatKg(state.result.unfilled_demand_kg) + " of demand remains unfilled under the current network constraints.";
  }
}
function renderAllocationTable(container, allocations, limit) {
  const table = element("table", "allocation-table");
  const head = element("thead");
  const heading = element("tr");
  ["Farm", "Market", "Commodity", "Allocated", "Transit"].forEach(label => heading.append(element("th", "", label)));
  head.append(heading); table.append(head);
  const body = element("tbody");
  allocations.slice(0, limit || allocations.length).forEach(item => {
    const row = element("tr");
    row.append(element("td", "", item.farm_name), element("td", "", item.market_name), element("td", "", formatCommodity(item.commodity)));
    const quantity = element("td"); quantity.append(element("span", "quantity-pill", formatKg(item.quantity_kg))); row.append(quantity);
    row.append(element("td", "", item.transit_hours + " h"));
    body.append(row);
  });
  table.append(body); container.append(table);
}
function renderNetwork() {
  if (!state.network) return;
  const network = state.network;
  $("#farm-total").textContent = network.farms.length + " farms";
  $("#market-total").textContent = network.markets.length + " markets";
  $("#lane-total").textContent = network.lanes.length + " lanes";
  const summary = $("#network-summary"); summary.replaceChildren();
  [
    ["Supply origins", network.farms.length],
    ["Demand destinations", network.markets.length],
    ["Active corridors", network.lanes.filter(lane => lane.enabled).length]
  ].forEach(item => {
    const card = element("div", "summary-card"); card.append(element("span", "", item[0]), element("strong", "", numberFormat.format(item[1]))); summary.append(card);
  });
  const farmList = $("#farm-list"); farmList.replaceChildren();
  network.farms.forEach(farm => {
    const card = element("div", "entity-card");
    const main = element("div", "entity-main");
    main.append(element("span", "entity-avatar", farm.commodity.slice(0, 2)));
    const info = element("div"); info.append(element("strong", "", farm.name), element("small", "", farm.region + " · " + formatCommodity(farm.commodity))); main.append(info);
    const value = element("div", "entity-value"); value.append(element("strong", "", formatKg(farm.available_kg)), element("small", "", "Quality " + farm.quality_score + "/100"));
    card.append(main, value); farmList.append(card);
  });
  const marketList = $("#market-list"); marketList.replaceChildren();
  network.markets.forEach(market => {
    const card = element("div", "entity-card");
    const main = element("div", "entity-main");
    main.append(element("span", "entity-avatar", market.commodity.slice(0, 2)));
    const info = element("div"); info.append(element("strong", "", market.name), element("small", "", market.region + " · " + formatCommodity(market.commodity))); main.append(info);
    const value = element("div", "entity-value"); value.append(element("strong", "", formatKg(market.demand_kg)), element("small", "", "Min quality " + market.min_quality_score));
    card.append(main, value); marketList.append(card);
  });
  const laneList = $("#lane-list"); laneList.replaceChildren();
  const farms = new Map(network.farms.map(item => [item.id, item]));
  const markets = new Map(network.markets.map(item => [item.id, item]));
  if (!network.lanes.length) laneList.append(element("div", "empty-state", "No transport lanes registered."));
  network.lanes.forEach(lane => {
    const farm = farms.get(lane.farm_id);
    const market = markets.get(lane.market_id);
    const card = element("div", "lane-card");
    const title = element("div", "lane-route");
    title.append(document.createTextNode(farm ? farm.region.split(",")[0] : lane.farm_id), element("span", "lane-arrow", "→"), document.createTextNode(market ? market.region.split(",")[0] : lane.market_id));
    title.append(element("span", "lane-status" + (lane.enabled ? "" : " paused"), lane.enabled ? "ACTIVE" : "PAUSED"));
    card.append(title, element("small", "", (farm ? farm.commodity : "Unknown") + " · " + lane.id));
    const metrics = element("div", "lane-metrics");
    metrics.append(element("span", "", formatKg(lane.capacity_kg) + " capacity"), element("span", "", lane.transit_hours + " h"), element("span", "", formatMoney(lane.cost_inr_per_kg) + "/kg"));
    card.append(metrics); laneList.append(card);
  });
  fillLaneSelects();
}
function fillLaneSelects() {
  if (!state.network) return;
  const refill = (select, items, labelFn) => {
    const previous = select.value;
    select.replaceChildren(new Option(items.length ? "Select a record" : "Add a record first", ""));
    items.forEach(item => select.add(new Option(labelFn(item), item.id)));
    if (items.some(item => item.id === previous)) select.value = previous;
  };
  refill($("#lane-farm-select"), state.network.farms, item => item.name + " · " + item.commodity);
  refill($("#lane-market-select"), state.network.markets, item => item.name + " · " + item.commodity);
}
function renderOptimizer() {
  const target = $("#optimizer-results"); target.replaceChildren();
  if (!state.result) {
    const empty = element("div", "panel empty-results");
    empty.append(element("div", "loader-mark", "F"), element("h2", "", "Waiting for optimization"), element("p", "", "Run the engine to create a shipment plan from the current network."));
    const button = element("button", "button button-primary", "Run optimization"); button.dataset.action = "run-optimizer"; empty.append(button); target.append(empty); return;
  }
  const result = state.result;
  const kpis = element("div", "result-kpis");
  [["Allocated volume", formatKg(result.shipped_kg)], ["Demand fulfilled", result.fulfillment_pct.toFixed(1) + "%"], ["Estimated total cost", formatMoney(result.total_cost_inr)], ["Weighted average transit", result.average_transit_hours + " h"]].forEach(item => {
    const card = element("div", "result-kpi"); card.append(element("span", "", item[0]), element("strong", "", item[1])); kpis.append(card);
  });
  target.append(kpis);
  const allocationPanel = element("article", "panel result-panel");
  const heading = element("div", "panel-heading");
  const headingCopy = element("div");
  headingCopy.append(element("div", "panel-kicker", "OPTIMIZED ALLOCATIONS"), element("h2", "", "Shipment recommendations"), element("p", "", result.allocations.length + " lanes selected · " + (result.status === "complete" ? "All demand served" : "Partial demand coverage")));
  const status = element("span", "result-status" + (result.status === "partial" ? " partial" : ""), result.status);
  heading.append(headingCopy, status); allocationPanel.append(heading);
  const tableWrap = element("div", "table-container"); renderAllocationTable(tableWrap, result.allocations); allocationPanel.append(tableWrap); target.append(allocationPanel);
  const detailGrid = element("div", "network-columns");
  const costPanel = element("article", "panel result-panel");
  costPanel.append(element("div", "panel-kicker", "COST BREAKDOWN"), element("h2", "", "Estimated logistics cost"));
  const costRows = element("div", "readiness-stats");
  [["Transport", formatMoney(result.transport_cost_inr)], ["Freshness penalty", formatMoney(result.freshness_cost_inr)], ["Total", formatMoney(result.total_cost_inr)]].forEach(item => {
    const row = element("div"); row.append(element("span", "", item[0]), element("strong", "", item[1])); costRows.append(row);
  });
  costPanel.append(costRows);
  const gapPanel = element("article", "panel result-panel");
  gapPanel.append(element("div", "panel-kicker", "DEMAND GAPS"), element("h2", "", "Market shortfalls"));
  if (!result.market_shortfalls.length) gapPanel.append(element("div", "empty-state", "All registered market demand is allocated."));
  else {
    const list = element("div", "shortfall-list");
    result.market_shortfalls.forEach(item => {
      const row = element("div", "shortfall-row"); row.append(element("span", "", item.market_name));
      const track = element("div", "shortfall-track"); const fill = element("div", "shortfall-fill"); fill.style.width = (item.demand_kg ? item.shipped_kg / item.demand_kg * 100 : 100) + "%"; track.append(fill);
      row.append(track, element("strong", "", formatKg(item.unfilled_kg))); list.append(row);
    });
    gapPanel.append(list);
  }
  detailGrid.append(costPanel, gapPanel); target.append(detailGrid);
  const assumptions = element("article", "panel result-panel"); assumptions.append(element("div", "panel-kicker", "MODEL NOTES"), element("h2", "", "How to read this plan"));
  const list = element("ul", "assumption-list"); result.assumptions.forEach(item => list.append(element("li", "", item))); assumptions.append(list); target.append(assumptions);
}
function renderAll() { renderOverview(); renderNetwork(); renderOptimizer(); }
async function refreshNetwork() {
  const responses = await Promise.all([api("/api/network"), api("/api/dashboard")]);
  state.network = responses[0]; state.summary = responses[1]; renderAll();
}
async function runOptimization(showMessage = true) {
  if (state.busy) return;
  setBusy(true);
  try {
    const penalty = Number($("#freshness-penalty").value || 0);
    state.result = await api("/api/optimize", { method: "POST", body: { freshness_penalty_inr_per_kg_hour: penalty } });
    renderAll();
    if (showMessage) toast(state.result.status === "complete" ? "Plan generated. All market demand is covered." : "Plan generated with remaining market shortfalls.");
  } catch (error) { toast(error.message || "Optimization failed.", true); }
  finally { setBusy(false); }
}
async function submitRecord(form, endpoint, prefix, build) {
  const button = $("button[type='submit']", form); button.disabled = true;
  try {
    const data = new FormData(form);
    const record = build(data);
    record.id = newId(prefix, record.name || (record.farm_id + "-" + record.market_id));
    const response = await api(endpoint, { method: "POST", body: record });
    state.network = response.network; state.summary = await api("/api/dashboard"); state.result = null;
    form.reset(); renderAll(); toast("Record saved to the local network.");
  } catch (error) { toast(error.message || "Record could not be saved.", true); }
  finally { button.disabled = false; }
}
async function loadWorkspace() {
  try {
    const responses = await Promise.all([api("/api/health"), api("/api/network"), api("/api/dashboard")]);
    state.network = responses[1]; state.summary = responses[2];
    $("#sidebar-status-text").textContent = "Engine online · v" + responses[0].version;
    $("#current-date").textContent = new Intl.DateTimeFormat("en-IN", { weekday: "short", day: "numeric", month: "short", year: "numeric" }).format(new Date());
    renderAll(); await runOptimization(false);
  } catch (error) {
    $("#sidebar-status-text").textContent = "Engine unavailable"; toast(error.message || "Could not connect to the FARM engine.", true);
  }
}
function wireEvents() {
  $$(".nav-item").forEach(button => button.addEventListener("click", () => setView(button.dataset.view)));
  $$("[data-view-link]").forEach(button => button.addEventListener("click", () => setView(button.dataset.viewLink)));
  $$('[data-action="run-optimizer"]').forEach(button => button.addEventListener("click", () => { setView("optimizer"); runOptimization(); }));
  $("#mobile-menu").addEventListener("click", () => $("#sidebar").classList.toggle("is-open"));
  $("#freshness-penalty").addEventListener("input", event => { $("#penalty-output").textContent = Number(event.target.value).toFixed(2); });
  $("#add-farm-form").addEventListener("submit", event => {
    event.preventDefault();
    submitRecord(event.currentTarget, "/api/farms", "farm", data => ({ name: data.get("name"), region: data.get("region"), commodity: String(data.get("commodity")).trim().toLowerCase(), available_kg: Number(data.get("available_kg")), quality_score: Number(data.get("quality_score")) }));
  });
  $("#add-market-form").addEventListener("submit", event => {
    event.preventDefault();
    submitRecord(event.currentTarget, "/api/markets", "market", data => ({ name: data.get("name"), region: data.get("region"), commodity: String(data.get("commodity")).trim().toLowerCase(), demand_kg: Number(data.get("demand_kg")), min_quality_score: Number(data.get("min_quality_score")), max_transit_hours: Number(data.get("max_transit_hours")) }));
  });
  $("#add-lane-form").addEventListener("submit", event => {
    event.preventDefault();
    submitRecord(event.currentTarget, "/api/lanes", "lane", data => ({ farm_id: data.get("farm_id"), market_id: data.get("market_id"), cost_inr_per_kg: Number(data.get("cost_inr_per_kg")), capacity_kg: Number(data.get("capacity_kg")), transit_hours: Number(data.get("transit_hours")), enabled: true }));
  });
  $("#reset-network").addEventListener("click", async () => {
    if (!window.confirm("Restore the original demonstration dataset? Current local records will be replaced.")) return;
    try {
      const response = await api("/api/reset", { method: "POST", body: {} });
      state.network = response.network; state.summary = await api("/api/dashboard"); state.result = null; renderAll(); toast("Demonstration network restored.");
    } catch (error) { toast(error.message || "Could not restore the demonstration network.", true); }
  });
}
wireEvents();
loadWorkspace();
