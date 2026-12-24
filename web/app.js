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
function actionButton(action, collection, record, label) {
  const button = element("button", "record-action", label);
  button.type = "button";
  button.dataset.recordAction = action;
  button.dataset.collection = collection;
  button.dataset.recordId = record.id;
  return button;
}
function openRecordEditor(collection, record) {
  const definitions = {
    farms: [
      ["name", "Farm name", "text"], ["region", "Region", "text"], ["commodity", "Commodity", "text"],
      ["available_kg", "Available quantity (kg)", "number", 0, 1000000000, 1],
      ["quality_score", "Quality score", "number", 0, 100, 1]
    ],
    markets: [
      ["name", "Market name", "text"], ["region", "Region", "text"], ["commodity", "Commodity", "text"],
      ["demand_kg", "Demand (kg)", "number", 0, 1000000000, 1],
      ["min_quality_score", "Minimum quality", "number", 0, 100, 1],
      ["max_transit_hours", "Maximum transit (hours)", "number", 0, 720, 1]
    ],
    lanes: [
      ["farm_id", "Farm origin", "select-farm"], ["market_id", "Market destination", "select-market"],
      ["cost_inr_per_kg", "Cost (INR / kg)", "number", 0, 1000000, 0.01],
      ["capacity_kg", "Capacity (kg)", "number", 0, 1000000000, 1],
      ["transit_hours", "Transit hours", "number", 0, 720, 1],
      ["enabled", "Lane enabled", "checkbox"]
    ]
  };
  const dialog = $("#edit-dialog");
  const form = $("#edit-form");
  form.dataset.collection = collection;
  form.dataset.recordId = record.id;
  $("#edit-dialog-title").textContent = "Edit " + (collection === "farms" ? "farm" : collection === "markets" ? "market" : "transport lane");
  const fields = $("#edit-fields"); fields.replaceChildren();
  definitions[collection].forEach(([key, title, type, minimum, maximum, step]) => {
    const label = element("label", "edit-field");
    label.append(element("span", "", title));
    const input = (type === "select-farm" || type === "select-market")
      ? document.createElement("select") : document.createElement("input");
    input.className = "edit-field-control";
    input.name = key;
    if (type === "select-farm" || type === "select-market") {
      const records = type === "select-farm" ? state.network.farms : state.network.markets;
      records.forEach(item => input.add(new Option(item.name + " · " + item.commodity, item.id)));
      input.value = record[key];
      input.required = true;
    } else {
      input.type = type;
      if (type === "checkbox") input.checked = Boolean(record[key]);
      else {
        input.value = String(record[key] ?? "");
        input.required = true;
        if (minimum !== undefined) input.min = String(minimum);
        if (maximum !== undefined) input.max = String(maximum);
        if (step !== undefined) input.step = String(step);
        if (type === "text") input.maxLength = key === "commodity" ? 40 : 80;
      }
    }
    label.append(input); fields.append(label);
  });
  if (typeof dialog.showModal === "function") dialog.showModal();
  else dialog.setAttribute("open", "");
}
async function saveRecordEdit(event) {
  event.preventDefault();
  const form = event.currentTarget;
  const collection = form.dataset.collection;
  const recordId = form.dataset.recordId;
  const patch = {};
  $(".edit-field-control", form).forEach(input => {
    patch[input.name] = input.type === "checkbox" ? input.checked : input.type === "number" ? Number(input.value) : input.value.trim();
  });
  const button = $("button[type='submit']", form); button.disabled = true;
  try {
    const response = await api("/api/" + collection + "/" + encodeURIComponent(recordId), { method: "PATCH", body: patch });
    closeEditor(); state.result = null; await refreshNetwork(); await runOptimization(false);
    toast(response.audit_recorded ? "Record updated and audit event saved." : "Record updated. Audit log could not be written.");
  } catch (error) { toast(error.message || "Record could not be updated.", true); }
  finally { button.disabled = false; }
}
function closeEditor() {
  const dialog = $("#edit-dialog");
  if (typeof dialog.close === "function" && dialog.open) dialog.close();
  else dialog.removeAttribute("open");
}
async function deleteRecord(collection, recordId, name) {
  if (!window.confirm("Delete " + name + "? This cannot be undone from the local workspace.")) return;
  try {
    const response = await api("/api/" + collection + "/" + encodeURIComponent(recordId), { method: "DELETE" });
    state.result = null; await refreshNetwork(); await runOptimization(false);
    toast(response.audit_recorded ? "Record deleted and audit event saved." : "Record deleted. Audit log could not be written.");
  } catch (error) { toast(error.message || "Record could not be deleted.", true); }
}
function renderActivity(events) {
  const target = $("#activity-list");
  if (!target) return;
  target.replaceChildren();
  if (!events || !events.length) {
    target.append(element("div", "empty-state", "No changes have been recorded in this workspace yet."));
    return;
  }
  events.slice(0, 8).forEach(event => {
    const row = element("div", "activity-row");
    const mark = element("span", "activity-mark", event.action === "delete" ? "−" : event.action === "reset" ? "↺" : event.action === "update" ? "✎" : "+");
    const details = element("div", "activity-details");
    const action = event.action === "reset" ? "Restored demonstration data" : event.action.charAt(0).toUpperCase() + event.action.slice(1) + " " + (event.resource_type || "record");
    details.append(element("strong", "", action), element("small", "", event.resource_id || "Entire network"));
    const timestamp = new Date(event.occurred_at);
    row.append(mark, details, element("time", "activity-time", Number.isNaN(timestamp.getTime()) ? "Unknown time" : new Intl.DateTimeFormat("en-IN", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit" }).format(timestamp)));
    target.append(row);
  });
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
    const actions = element("div", "record-actions"); actions.append(actionButton("edit", "farms", farm, "Edit"), actionButton("delete", "farms", farm, "Delete")); card.append(main, value, actions); farmList.append(card);
  });
  const marketList = $("#market-list"); marketList.replaceChildren();
  network.markets.forEach(market => {
    const card = element("div", "entity-card");
    const main = element("div", "entity-main");
    main.append(element("span", "entity-avatar", market.commodity.slice(0, 2)));
    const info = element("div"); info.append(element("strong", "", market.name), element("small", "", market.region + " · " + formatCommodity(market.commodity))); main.append(info);
    const value = element("div", "entity-value"); value.append(element("strong", "", formatKg(market.demand_kg)), element("small", "", "Min quality " + market.min_quality_score));
    const actions = element("div", "record-actions"); actions.append(actionButton("edit", "markets", market, "Edit"), actionButton("delete", "markets", market, "Delete")); card.append(main, value, actions); marketList.append(card);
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
    card.append(metrics); const actions = element("div", "record-actions"); actions.append(actionButton("edit", "lanes", lane, "Edit"), actionButton("delete", "lanes", lane, "Delete")); card.append(actions); laneList.append(card);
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
  const diagnosticsPanel = element("article", "panel result-panel");
  diagnosticsPanel.append(element("div", "panel-kicker", "CONSTRAINT EXPLAINABILITY"), element("h2", "", "Why routes were included or excluded"));
  const rejected = result.lane_diagnostics.filter(item => !item.eligible);
  const diagnosticSummary = element("p", "diagnostic-summary", result.lane_diagnostics.length - rejected.length + " of " + result.lane_diagnostics.length + " lanes are currently eligible. " + rejected.length + " lanes are excluded by one or more rules.");
  diagnosticsPanel.append(diagnosticSummary);
  const details = element("details", "diagnostic-details");
  const summary = element("summary", "", "View all lane diagnostics");
  details.append(summary);
  const diagnosticTableWrap = element("div", "table-container");
  const diagnosticTable = element("table", "allocation-table");
  const diagnosticHead = element("thead"); const diagnosticHeadRow = element("tr");
  ["Lane", "Connection", "Status", "Reason"].forEach(label => diagnosticHeadRow.append(element("th", "", label)));
  diagnosticHead.append(diagnosticHeadRow); diagnosticTable.append(diagnosticHead);
  const diagnosticBody = element("tbody");
  result.lane_diagnostics.forEach(item => {
    const row = element("tr");
    row.append(element("td", "", item.lane_id), element("td", "", item.farm_name + " → " + item.market_name),
      element("td", "", item.eligible ? "Eligible" : "Excluded"),
      element("td", "", item.eligible ? "Meets all hard constraints." : item.reasons.join(" ")));
    diagnosticBody.append(row);
  });
  diagnosticTable.append(diagnosticBody); diagnosticTableWrap.append(diagnosticTable); details.append(diagnosticTableWrap);
  diagnosticsPanel.append(details);
  const marketTable = element("table", "allocation-table");
  const marketHead = element("thead"); const marketRow = element("tr");
  ["Market", "Demand", "Allocated", "Unfilled", "Analysis"].forEach(label => marketRow.append(element("th", "", label)));
  marketHead.append(marketRow); marketTable.append(marketHead);
  const marketBody = element("tbody");
  result.market_analysis.forEach(item => {
    const row = element("tr");
    row.append(element("td", "", item.market_name), element("td", "", formatKg(item.demand_kg)),
      element("td", "", formatKg(item.allocated_kg)), element("td", "", formatKg(item.unfilled_kg)),
      element("td", "", item.explanation));
    marketBody.append(row);
  });
  marketTable.append(marketBody);
  const marketWrap = element("div", "table-container"); marketWrap.append(marketTable); diagnosticsPanel.append(element("h3", "subsection-title", "Market feasibility review"), marketWrap);
  target.append(diagnosticsPanel);
  const assumptions = element("article", "panel result-panel"); assumptions.append(element("div", "panel-kicker", "MODEL NOTES"), element("h2", "", "How to read this plan"));
  const list = element("ul", "assumption-list"); result.assumptions.forEach(item => list.append(element("li", "", item))); assumptions.append(list); target.append(assumptions);
}
function renderAll() { renderOverview(); renderNetwork(); renderOptimizer(); }
async function downloadPlanCsv() {
  const penalty = Number($("#freshness-penalty").value || 0);
  const query = new URLSearchParams({ freshness_penalty_inr_per_kg_hour: String(penalty) });
  try {
    const response = await fetch("/api/exports/plan.csv?" + query.toString());
    if (!response.ok) {
      let message = "CSV export failed.";
      try { message = (await response.json()).error || message; } catch (_) { /* keep fallback */ }
      throw new Error(message);
    }
    const blob = await response.blob();
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = "farm-shipment-plan.csv";
    document.body.append(link);
    link.click();
    link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
    toast("Shipment plan exported using the current freshness penalty.");
  } catch (error) { toast(error.message || "CSV export failed.", true); }
}
function renderScenarios(payload) {
  const target = $("#scenario-results");
  target.replaceChildren();
  if (!payload || !payload.scenarios) return;
  const panel = element("article", "panel scenario-panel");
  const heading = element("div", "panel-heading");
  const headingCopy = element("div");
  headingCopy.append(element("div", "panel-kicker", "WHAT-IF ANALYSIS"), element("h2", "", "Freshness sensitivity comparison"),
    element("p", "", payload.scenarios.length + " scenarios · identical network snapshot"));
  heading.append(headingCopy, element("span", "panel-chip", "Scenario set"));
  panel.append(heading);
  const tableWrap = element("div", "table-container");
  const table = element("table", "allocation-table");
  const head = element("thead"); const headRow = element("tr");
  ["Scenario", "Penalty / kg-hour", "Shipped", "Fulfilment", "Transport cost", "Avg. transit", "Changed lanes"].forEach(label => headRow.append(element("th", "", label)));
  head.append(headRow); table.append(head);
  const body = element("tbody");
  payload.scenarios.forEach(item => {
    const row = element("tr");
    row.append(element("td", "", item.scenario_id + (item.scenario_id === payload.baseline_scenario_id ? " · baseline" : "")),
      element("td", "", moneyFormat(item.freshness_penalty_inr_per_kg_hour)),
      element("td", "", formatKg(item.shipped_kg)),
      element("td", "", item.fulfillment_pct.toFixed(1) + "%"),
      element("td", "", formatMoney(item.transport_cost_inr)),
      element("td", "", item.average_transit_hours + " h"),
      element("td", "", String(item.changed_lane_count_vs_baseline)));
    body.append(row);
  });
  table.append(body); tableWrap.append(table); panel.append(tableWrap);
  panel.append(element("p", "scenario-caveat", "Decision note: transport cost and transit time are directly comparable. Modeled total cost includes a different freshness penalty in each scenario, so it is not a like-for-like market price."));
  const guidance = element("ul", "assumption-list");
  payload.comparison_guidance.slice(0, 3).forEach(item => guidance.append(element("li", "", item)));
  panel.append(guidance); target.append(panel);
}
async function runScenarios() {
  const button = $$('[data-action="run-scenarios"]');
  if (button) { button.disabled = true; button.textContent = "Comparing…"; }
  try {
    const penalties = [0, 0.02, 0.05, 0.1, 0.25, 0.5];
    const payload = await api("/api/scenarios", { method: "POST", body: { freshness_penalties: penalties } });
    renderScenarios(payload);
    toast("Scenario comparison completed.");
  } catch (error) { toast(error.message || "Scenario analysis failed.", true); }
  finally { if (button) { button.disabled = false; button.textContent = "Compare scenarios"; } }
}
async function refreshNetwork() {
  const scenarioTarget = $("#scenario-results");
  if (scenarioTarget) scenarioTarget.replaceChildren();
  const responses = await Promise.all([api("/api/network"), api("/api/dashboard"), api("/api/audit?limit=20")]);
  state.network = responses[0]; state.summary = responses[1]; renderAll(); renderActivity(responses[2].events);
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
    form.reset(); await refreshNetwork(); await runOptimization(false); toast("Record saved to the local network.");
  } catch (error) { toast(error.message || "Record could not be saved.", true); }
  finally { button.disabled = false; }
}
async function loadWorkspace() {
  try {
    const responses = await Promise.all([api("/api/health"), api("/api/network"), api("/api/dashboard"), api("/api/audit?limit=20")]);
    state.network = responses[1]; state.summary = responses[2]; renderActivity(responses[3].events);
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
  $("#view-overview").addEventListener("click", event => {
    if (event.target.closest('[data-action="run-optimizer"]')) { setView("optimizer"); runOptimization(); }
  });
  $("#view-optimizer").addEventListener("click", event => {
    if (event.target.closest('[data-action="run-optimizer"]')) { setView("optimizer"); runOptimization(); return; }
    if (event.target.closest('[data-action="run-scenarios"]')) { setView("optimizer"); runScenarios(); return; }
    if (event.target.closest('[data-action="export-plan"]')) { downloadPlanCsv(); }
  });
  $("#view-network").addEventListener("click", event => {
    const button = event.target.closest("[data-record-action]");
    if (!button) return;
    const collection = button.dataset.collection;
    const recordId = button.dataset.recordId;
    const records = state.network ? state.network[collection] : [];
    const record = records.find(item => item.id === recordId);
    if (!record) { toast("The selected record is no longer available.", true); return; }
    if (button.dataset.recordAction === "edit") openRecordEditor(collection, record);
    else deleteRecord(collection, recordId, record.name || record.id);
  });
  $("#edit-form").addEventListener("submit", saveRecordEdit);
  $("#edit-close").addEventListener("click", closeEditor);
  $("#edit-cancel").addEventListener("click", closeEditor);
  $("#edit-dialog").addEventListener("click", event => { if (event.target === $("#edit-dialog")) closeEditor(); });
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
      state.network = response.network; state.summary = await api("/api/dashboard"); state.result = null; await refreshNetwork(); await runOptimization(false); toast("Demonstration network restored.");
    } catch (error) { toast(error.message || "Could not restore the demonstration network.", true); }
  });
}
wireEvents();
loadWorkspace();
