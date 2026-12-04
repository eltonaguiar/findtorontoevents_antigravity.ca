(function attachStrategyHubAudit(root, createApi) {
  const api = createApi();
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  if (root) {
    root.StrategyHubAudit = api;
    if (root.document) api.boot(root.document);
  }
})(typeof window !== "undefined" ? window : null, function createStrategyHubAudit() {
  "use strict";

  const PAGE_SIZE = 100;
  const STALE_AFTER_MS = 24 * 60 * 60 * 1000;
  const IMPLEMENTATION_STATES = new Set(["IMPLEMENTED", "DOCUMENTED_ONLY", "NOT_IMPLEMENTED", "UNKNOWN"]);
  const MISSING = "Not supplied";
  const REPOSITORY_URL = "https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/blob/main/";

  function cleanString(value) {
    return value === null || value === undefined ? "" : String(value).trim();
  }

  function isFiniteNumber(value) {
    if (value === null || value === undefined || value === "") return false;
    if (typeof value !== "number" && typeof value !== "string") return false;
    if (typeof value === "string" && value.trim() === "") return false;
    return Number.isFinite(Number(value));
  }

  function numberDisplay(value, suffix) {
    if (!isFiniteNumber(value)) return "Unavailable";
    return `${String(value)}${suffix || ""}`;
  }

  function valueDisplay(value) {
    const text = cleanString(value);
    return text || MISSING;
  }

  function strategyKey(agent, rowId) {
    return `${cleanString(agent).toLocaleLowerCase()}\u001f${cleanString(rowId).toLocaleLowerCase()}`;
  }

  function buildStrategyIndex(strategies) {
    const buckets = new Map();
    (Array.isArray(strategies) ? strategies : []).forEach((strategy, index) => {
      const key = strategyKey(strategy.agent, strategy.id);
      if (!key || key === "\u001f") return;
      if (!buckets.has(key)) buckets.set(key, []);
      buckets.get(key).push({ strategy, index });
    });
    return {
      resolve(agent, rowId) {
        const matches = buckets.get(strategyKey(agent, rowId)) || [];
        return matches.length === 1 ? matches[0] : null;
      },
      duplicateKeys: [...buckets.entries()].filter(([, values]) => values.length > 1).map(([key]) => key)
    };
  }

  function safeRepositoryPath(path) {
    const value = cleanString(path);
    if (!value || value.startsWith("/") || value.includes("\\") || value.includes("?") || value.includes("#")) return false;
    const parts = value.split("/");
    if (parts.some((part) => !part || part === "." || part === "..")) return false;
    return parts.every((part) => /^[A-Za-z0-9_.-]+$/.test(part));
  }

  function safeRepositoryUrl(path) {
    if (!safeRepositoryPath(path)) return null;
    return REPOSITORY_URL + cleanString(path).split("/").map(encodeURIComponent).join("/");
  }

  function parseCSV(text) {
    const source = String(text ?? "").replace(/^\uFEFF/, "");
    const records = [];
    let record = [];
    let field = "";
    let inQuotes = false;
    let afterQuote = false;

    for (let index = 0; index < source.length; index += 1) {
      const char = source[index];
      if (inQuotes) {
        if (char === '"') {
          if (source[index + 1] === '"') {
            field += '"';
            index += 1;
          } else {
            inQuotes = false;
            afterQuote = true;
          }
        } else {
          field += char;
        }
        continue;
      }

      if (afterQuote && char !== "," && char !== "\r" && char !== "\n" && char !== " " && char !== "\t") {
        throw new Error(`Unexpected character after quoted CSV field at offset ${index}.`);
      }
      if (char === '"') {
        if (field !== "" || afterQuote) throw new Error(`Unexpected quote in unquoted CSV field at offset ${index}.`);
        inQuotes = true;
      } else if (char === ",") {
        record.push(field);
        field = "";
        afterQuote = false;
      } else if (char === "\r" || char === "\n") {
        record.push(field);
        if (record.some((value) => value !== "")) records.push(record);
        record = [];
        field = "";
        afterQuote = false;
        if (char === "\r" && source[index + 1] === "\n") index += 1;
      } else if (!afterQuote) {
        field += char;
      }
    }

    if (inQuotes) throw new Error("Unterminated quoted CSV field.");
    if (field !== "" || record.length) {
      record.push(field);
      if (record.some((value) => value !== "")) records.push(record);
    }
    if (!records.length) return { headers: [], rows: [] };

    const headers = records[0].map((header) => header.trim());
    if (!headers.length || headers.some((header) => !header)) throw new Error("CSV header contains an empty column name.");
    const rows = records.slice(1).map((cells, rowIndex) => {
      if (cells.length > headers.length) throw new Error(`CSV row ${rowIndex + 2} has more fields than the header.`);
      const row = {};
      headers.forEach((header, index) => { row[header] = cells[index] ?? ""; });
      return row;
    });
    return { headers, rows };
  }

  function extractDate(value) {
    const match = cleanString(value).match(/^(\d{4}-\d{2}-\d{2})(?:$|[T ].*)/);
    return match ? match[1] : "";
  }

  function parseUtcInstant(value, assumeUtc) {
    const text = cleanString(value);
    if (!text) return null;
    const hasZone = /(?:[zZ]|[+-]\d{2}:?\d{2})$/.test(text);
    if (!hasZone && !assumeUtc) return null;
    let normalized = text.includes("T") ? text : text.replace(" ", "T");
    if (assumeUtc && !hasZone && /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}(?::\d{2}(?:\.\d+)?)?$/.test(normalized)) normalized += "Z";
    const parsed = Date.parse(normalized);
    return Number.isFinite(parsed) ? new Date(parsed) : null;
  }

  function formatEastern(value) {
    const date = value instanceof Date ? value : parseUtcInstant(value);
    if (!date) return "Unavailable";
    try {
      return new Intl.DateTimeFormat("en-US", {
        timeZone: "America/New_York",
        year: "numeric",
        month: "2-digit",
        day: "2-digit",
        hour: "2-digit",
        minute: "2-digit",
        timeZoneName: "short"
      }).format(date);
    } catch {
      return "Unavailable";
    }
  }

  function formatStamp(value, stampKind, eastern, assumeUtc) {
    const text = cleanString(value);
    if (!text) return MISSING;
    const kind = cleanString(stampKind).toLocaleLowerCase();
    const date = extractDate(text);
    if (kind === "date_only" || (!kind && /^\d{4}-\d{2}-\d{2}$/.test(text))) return date || text;
    if (kind !== "intraday") {
      return date && /^\d{4}-\d{2}-\d{2}$/.test(text)
        ? `Unknown precision · ${date}`
        : `Unknown precision · ${date || text}`;
    }
    if (!/\d{2}:\d{2}/.test(text)) return `Invalid intraday stamp · ${text}`;
    const hasZone = /(?:[zZ]|[+-]\d{2}:?\d{2})$/.test(text);
    if (!hasZone && !assumeUtc) return `Unknown timezone · ${text}`;
    const instant = parseUtcInstant(text, assumeUtc);
    if (!instant) return `Unparseable timestamp · ${text}`;
    if (eastern) return formatEastern(instant);
    return `${text.replace("T", " ")}${hasZone ? "" : " UTC"}`;
  }

  function filterTrades(rows, filters) {
    const active = filters || {};
    const needle = cleanString(active.symbol).toLocaleLowerCase();
    return (Array.isArray(rows) ? rows : []).filter((row) => {
      if (active.assetClass && row.asset_class !== active.assetClass) return false;
      if (active.strategy && row._strategy_key !== active.strategy) return false;
      if (needle && !cleanString(row.symbol).toLocaleLowerCase().includes(needle)) return false;
      if (active.side && cleanString(row.side) !== active.side) return false;
      if (active.tier && cleanString(row.tier) !== active.tier) return false;
      if (active.precision && cleanString(row.stamp_kind) !== active.precision) return false;
      if (active.exitReason && cleanString(row.exit_reason) !== active.exitReason) return false;
      const date = extractDate(row.entry_utc);
      if (active.from && (!date || date < active.from)) return false;
      if (active.to && (!date || date > active.to)) return false;
      return true;
    });
  }

  function spreadsheetSafe(value) {
    const text = value === null || value === undefined ? "" : String(value);
    const trimmed = text.trimStart();
    const numeric = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(trimmed);
    if (!numeric && /^[=+@-]/.test(trimmed)) return `'${text}`;
    return text;
  }

  function exportHeaders(sourceHeaders) {
    const headers = Array.isArray(sourceHeaders) ? sourceHeaders : [];
    const unique = [];
    headers.forEach((header) => {
      if (header === "asset_class") {
        if (!unique.includes("asset_class")) unique.push(header);
      } else {
        unique.push(header);
      }
    });
    if (!unique.includes("asset_class")) unique.push("asset_class");
    return unique;
  }

  function serializeCSV(rows, headers) {
    const columns = Array.isArray(headers) ? headers : [];
    const quote = (value) => {
      const text = spreadsheetSafe(value);
      return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
    };
    return [columns.map(quote).join(","), ...(rows || []).map((row) => columns.map((key) => quote(row[key])).join(","))].join("\r\n");
  }

  function numericEvidence(strategy) {
    const evidence = strategy && strategy.evidence && typeof strategy.evidence === "object" ? strategy.evidence : {};
    return [
      ["n", numberDisplay(evidence.n)],
      ["WR", numberDisplay(evidence.wr)],
      ["Mean net %", numberDisplay(evidence.mean_net_pct, "%")],
      ["t", numberDisplay(evidence.t)],
      ["PF", numberDisplay(evidence.pf)]
    ];
  }

  function validImplementationState(value) {
    const normalized = cleanString(value).toLocaleUpperCase();
    return IMPLEMENTATION_STATES.has(normalized) ? normalized : "UNKNOWN";
  }

  function setText(element, value) {
    element.textContent = value === null || value === undefined ? "" : String(value);
    return element;
  }

  function makeElement(document, tag, className, text) {
    const element = document.createElement(tag);
    if (className) element.className = className;
    if (text !== undefined) setText(element, text);
    return element;
  }

  function optionList(select, values, placeholder) {
    const selected = select.value;
    select.replaceChildren(new Option(placeholder, ""));
    values.forEach((value) => select.add(new Option(value, value)));
    if (values.includes(selected)) select.value = selected;
  }

  function distinct(values) {
    return [...new Set(values.map(cleanString).filter(Boolean))].sort((a, b) => a.localeCompare(b));
  }

  function addKpi(document, container, label, value, note) {
    const card = makeElement(document, "div", "kpi");
    card.append(makeElement(document, "span", "kpi-label", label));
    card.append(makeElement(document, "span", "kpi-value", value));
    card.append(makeElement(document, "span", "kpi-note", note));
    container.append(card);
  }

  function boot(document) {
    if (!document || !document.getElementById("panel-overview") || document.documentElement.dataset.auditBooted) return;
    document.documentElement.dataset.auditBooted = "true";
    const state = {
      snapshot: null,
      strategies: [],
      strategyIndex: null,
      ledgerRows: null,
      ledgerHeaders: [],
      ledgerLoadedAt: "",
      currentPage: 0,
      selectedStrategyIndex: null,
      ledgerPreset: null
    };

    const byId = (id) => document.getElementById(id);
    const tabs = [...document.querySelectorAll('[role="tab"]')];
    const panels = [...document.querySelectorAll('[role="tabpanel"]')];
    const setTab = (name, focus) => {
      const tab = byId(`tab-${name}`);
      if (!tab) return;
      tabs.forEach((item) => {
        const active = item === tab;
        item.classList.toggle("is-active", active);
        item.setAttribute("aria-selected", String(active));
        item.tabIndex = active ? 0 : -1;
      });
      panels.forEach((panel) => {
        const active = panel.id === tab.getAttribute("aria-controls");
        panel.hidden = !active;
      });
      if (focus) tab.focus();
    };
    tabs.forEach((tab, index) => {
      tab.addEventListener("click", () => setTab(tab.id.slice(4), false));
      tab.addEventListener("keydown", (event) => {
        let next = index;
        if (event.key === "ArrowRight") next = (index + 1) % tabs.length;
        else if (event.key === "ArrowLeft") next = (index + tabs.length - 1) % tabs.length;
        else if (event.key === "Home") next = 0;
        else if (event.key === "End") next = tabs.length - 1;
        else return;
        event.preventDefault();
        setTab(tabs[next].id.slice(4), true);
      });
    });
    document.querySelectorAll("[data-open-tab]").forEach((button) => {
      button.addEventListener("click", () => setTab(button.dataset.openTab, false));
    });

    const setStatus = (stateName, label) => {
      const status = byId("snapshot-status");
      status.dataset.state = stateName;
      setText(byId("snapshot-label"), label);
    };

    async function loadSnapshot() {
      setStatus("loading", "Loading the Strategy Hub snapshot…");
      byId("json-error").hidden = true;
      byId("retry-json").disabled = true;
      try {
        const response = await fetch("strategies_hub.json", { cache: "no-store" });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const snapshot = await response.json();
        if (!snapshot || !Array.isArray(snapshot.strategies)) throw new Error("The snapshot does not contain a strategies array.");
        state.snapshot = snapshot;
        state.strategies = snapshot.strategies;
        state.strategyIndex = buildStrategyIndex(state.strategies);
        renderSnapshot();
        const generated = Date.parse(snapshot.generated_at || "");
        if (!Number.isFinite(generated)) {
          setStatus("unknown", "Snapshot generation time not supplied or invalid.");
        } else {
          const ageMs = Date.now() - generated;
          const ageHours = Math.max(0, Math.round(ageMs / 3600000));
          const stamp = new Date(generated).toISOString().replace("T", " ").slice(0, 16) + " UTC";
          if (ageMs > STALE_AFTER_MS) setStatus("stale", `STALE snapshot · generated ${stamp} · about ${ageHours}h old (24h freshness threshold).`);
          else if (ageMs < -5 * 60 * 1000) setStatus("unknown", `Snapshot timestamp is in the future · ${stamp}.`);
          else setStatus("fresh", `Snapshot generated ${stamp} · about ${ageHours}h old. This is a point-in-time feed.`);
        }
      } catch (error) {
        setStatus("error", "Snapshot unavailable.");
        setText(byId("json-error-message"), `Could not load strategies_hub.json: ${error.message || "unknown error"}`);
        byId("json-error").hidden = false;
      } finally {
        byId("retry-json").disabled = false;
      }
    }

    function renderSnapshot() {
      renderOverview();
      setupLibraryFilters();
      renderStrategies();
      renderOpenPicks();
      renderAuditGroups();
    }

    function tradeRowsByStrategy() {
      const counts = new Map();
      (state.snapshot.recent_closed || []).forEach((row) => {
        const resolved = state.strategyIndex.resolve(row.agent, row.row_id);
        if (resolved) counts.set(resolved.index, (counts.get(resolved.index) || 0) + 1);
      });
      return counts;
    }

    function renderOverview() {
      const container = byId("overview-kpis");
      container.replaceChildren();
      const classes = distinct(state.strategies.map((strategy) => strategy.asset_class));
      const statuses = distinct(state.strategies.map((strategy) => strategy.status));
      const openCount = Array.isArray(state.snapshot.open_picks) ? state.snapshot.open_picks.length : 0;
      addKpi(document, container, "Strategies", String(state.strategies.length), "Records in this snapshot");
      addKpi(document, container, "Asset classes", String(classes.length), "Classes represented in the catalog");
      addKpi(document, container, "Reported statuses", String(statuses.length), "Distinct status labels, unchanged");
      addKpi(document, container, "Open-pick rows", String(openCount), "Snapshot preview; not closed-trade evidence");

      const tradeCounts = tradeRowsByStrategy();
      const byClass = new Map();
      state.strategies.forEach((strategy, index) => {
        const assetClass = cleanString(strategy.asset_class) || "Unknown";
        const item = byClass.get(assetClass) || { strategies: 0, withTrades: 0 };
        item.strategies += 1;
        if (tradeCounts.has(index)) item.withTrades += 1;
        byClass.set(assetClass, item);
      });
      const body = byId("overview-classes");
      body.replaceChildren();
      [...byClass.entries()].sort(([a], [b]) => a.localeCompare(b)).forEach(([assetClass, item]) => {
        const row = document.createElement("tr");
        [assetClass, String(item.strategies), String(item.withTrades)].forEach((value, index) => {
          const cell = document.createElement("td");
          if (index) cell.className = "numeric";
          setText(cell, value);
          row.append(cell);
        });
        body.append(row);
      });
    }

    function setupLibraryFilters() {
      optionList(byId("strategy-class"), distinct(state.strategies.map((strategy) => strategy.asset_class)), "All classes");
      optionList(byId("strategy-status"), distinct(state.strategies.map((strategy) => strategy.status)), "All statuses");
      ["strategy-search", "strategy-class", "strategy-status"].forEach((id) => {
        byId(id).addEventListener("input", renderStrategies);
        byId(id).addEventListener("change", renderStrategies);
      });
    }

    function strategySearchText(strategy) {
      return [strategy.agent, strategy.id, strategy.name, strategy.asset_class, strategy.status, strategy.rule, strategy.falsifier]
        .map(cleanString).join(" ").toLocaleLowerCase();
    }

    function filteredStrategyIndexes() {
      const search = cleanString(byId("strategy-search").value).toLocaleLowerCase();
      const assetClass = byId("strategy-class").value;
      const status = byId("strategy-status").value;
      return state.strategies.map((strategy, index) => ({ strategy, index })).filter(({ strategy }) => {
        return (!search || strategySearchText(strategy).includes(search))
          && (!assetClass || strategy.asset_class === assetClass)
          && (!status || strategy.status === status);
      });
    }

    function renderStrategies() {
      const body = byId("strategy-rows");
      body.replaceChildren();
      const matches = filteredStrategyIndexes();
      setText(byId("strategy-count"), `${matches.length} of ${state.strategies.length} strategies`);
      matches.forEach(({ strategy, index }) => {
        const row = document.createElement("tr");
        const name = document.createElement("td");
        const button = makeElement(document, "button", "strategy-open", strategy.name || strategy.id || "Unnamed strategy");
        button.type = "button";
        button.dataset.strategyIndex = String(index);
        button.setAttribute("aria-label", `Open ${strategy.agent || "unknown agent"} ${strategy.id || "strategy"} detail`);
        button.addEventListener("click", () => selectStrategy(index, false));
        name.append(button, makeElement(document, "span", "subline", `${valueDisplay(strategy.agent)} · ${valueDisplay(strategy.id)}`));
        const classCell = document.createElement("td");
        classCell.append(makeElement(document, "span", "class-chip", valueDisplay(strategy.asset_class)));
        const statusCell = document.createElement("td");
        statusCell.append(makeElement(document, "span", "status-chip", valueDisplay(strategy.status)));
        const evidenceCell = document.createElement("td");
        const evidence = strategy.evidence && typeof strategy.evidence === "object" ? strategy.evidence : {};
        setText(evidenceCell, `n ${numberDisplay(evidence.n)} · PF ${numberDisplay(evidence.pf)} · mean ${numberDisplay(evidence.mean_net_pct, "%")}`);
        const detailCell = document.createElement("td");
        const detailButton = makeElement(document, "button", "text-button", "Inspect");
        detailButton.type = "button";
        detailButton.dataset.strategyIndex = String(index);
        detailButton.setAttribute("aria-label", `Inspect ${strategy.id || "strategy"}`);
        detailButton.addEventListener("click", () => selectStrategy(index, false));
        detailCell.append(detailButton);
        row.append(name, classCell, statusCell, evidenceCell, detailCell);
        body.append(row);
      });
      if (state.selectedStrategyIndex !== null && state.strategies[state.selectedStrategyIndex]) renderStrategyDetail(state.selectedStrategyIndex);
    }

    function renderSourceReference(container, label, rawPath, category) {
      const section = makeElement(document, "section", "detail-section");
      section.append(makeElement(document, "h4", "", label));
      const path = cleanString(rawPath);
      if (!path) {
        section.append(makeElement(document, "p", "source-state state-label", `${category}: not supplied; no link available.`));
      } else {
        const paragraph = makeElement(document, "p", "source-state");
        const url = safeRepositoryUrl(path);
        if (url) {
          paragraph.append(makeElement(document, "span", "state-label", `${category}: file reference supplied; target and strategy relationship are unverified.`));
          const link = makeElement(document, "a", "", `Open repository file reference · ${path}`);
          link.href = url;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          paragraph.append(document.createElement("br"), link);
        } else {
          paragraph.append(makeElement(document, "span", "state-label", `${category}: unresolved path; not linked.`));
          paragraph.append(makeElement(document, "br", "", ""));
          paragraph.append(makeElement(document, "code", "", path));
        }
        section.append(paragraph);
      }
      container.append(section);
    }

    function renderEvidenceText(container, label, rawValue, description, commitLink) {
      const section = makeElement(document, "section", "detail-section");
      section.append(makeElement(document, "h4", "", label));
      const value = cleanString(rawValue);
      if (!value) {
        section.append(makeElement(document, "p", "source-state state-label", `${description}: not supplied.`));
      } else {
        const paragraph = makeElement(document, "p", "source-state");
        paragraph.append(makeElement(document, "span", "state-label", `${description}: supplied; not independently verified.`));
        paragraph.append(makeElement(document, "br", "", ""));
        if (commitLink && /^[a-f0-9]{7,40}$/i.test(value)) {
          const link = makeElement(document, "a", "", value);
          link.href = `https://github.com/eltonaguiar/findtorontoevents_antigravity.ca/commit/${encodeURIComponent(value)}`;
          link.target = "_blank";
          link.rel = "noopener noreferrer";
          paragraph.append(link);
        } else {
          paragraph.append(makeElement(document, "code", "", value));
        }
        section.append(paragraph);
      }
      container.append(section);
    }

    function renderStrategyDetail(index) {
      const strategy = state.strategies[index];
      if (!strategy) return;
      const panel = byId("strategy-detail");
      panel.replaceChildren();
      panel.append(makeElement(document, "p", "eyebrow", "STRATEGY DETAIL"));
      panel.append(makeElement(document, "h3", "", strategy.name || strategy.id || "Unnamed strategy"));
      panel.append(makeElement(document, "p", "muted", `${valueDisplay(strategy.agent)} · ${valueDisplay(strategy.id)} · ${valueDisplay(strategy.asset_class)}`));

      const meta = document.createElement("dl");
      meta.className = "detail-meta";
      [
        ["Status", valueDisplay(strategy.status)],
        ["Side", valueDisplay(strategy.side)],
        ["Horizon", valueDisplay(strategy.hold || (strategy.horizon && strategy.horizon.label))],
        ["Data source", valueDisplay(strategy.data_source)],
        ["Universe", valueDisplay(strategy.universe)],
        ["Costs (bps RT)", numberDisplay(strategy.cost_bps_rt)],
        ["Required n", numberDisplay(strategy.required_n)],
        ["Benchmark", valueDisplay(strategy.benchmark)],
        ["Status source", valueDisplay(strategy.status_source)],
        ["Evidence window", valueDisplay(strategy.sample_window || strategy.window)]
      ].forEach(([label, value]) => {
        meta.append(makeElement(document, "dt", "", label), makeElement(document, "dd", "", value));
      });
      panel.append(meta);

      const rule = makeElement(document, "section", "detail-section");
      rule.append(makeElement(document, "h4", "", "Declared rule"));
      rule.append(makeElement(document, "p", "", valueDisplay(strategy.rule)));
      rule.append(makeElement(document, "h4", "", "Declared falsifier"));
      rule.append(makeElement(document, "p", "", valueDisplay(strategy.falsifier)));
      panel.append(rule);

      const metrics = makeElement(document, "section", "detail-section");
      metrics.append(makeElement(document, "h4", "", "Reported evidence · values as supplied"));
      const metricsList = document.createElement("dl");
      metricsList.className = "detail-meta";
      numericEvidence(strategy).forEach(([label, value]) => {
        metricsList.append(makeElement(document, "dt", "", label), makeElement(document, "dd", "", value));
      });
      metrics.append(metricsList, makeElement(document, "p", "muted", `Evidence note: ${valueDisplay(strategy.evidence && strategy.evidence.window)}`));
      panel.append(metrics);

      const rawState = cleanString(strategy.implementation_state).toLocaleUpperCase();
      const implementationState = validImplementationState(rawState);
      const stateSection = makeElement(document, "section", "detail-section");
      stateSection.append(makeElement(document, "h4", "", "Implementation state"));
      const stateText = rawState && IMPLEMENTATION_STATES.has(rawState)
        ? `${implementationState} · declared by the snapshot; not independently verified here.`
        : `UNKNOWN · no verified implementation state supplied. ${cleanString(strategy.code_path) ? "A file reference exists, but it does not prove that the file implements this rule." : "No implementation reference was supplied."}`;
      stateSection.append(makeElement(document, "p", "source-state", stateText));
      panel.append(stateSection);

      renderSourceReference(panel, "Implementation reference", strategy.code_path, "Implementation reference");
      renderSourceReference(panel, "Strategy documentation / preregistration", strategy.source_doc, "Documentation reference");
      renderSourceReference(panel, "Measurement / reproducer", strategy.engine_path, "Measurement reference");
      renderEvidenceText(panel, "Implementation symbol", strategy.code_symbol, "Symbol reference", false);
      renderEvidenceText(panel, "Evidence revision", strategy.source_commit, "Commit reference", true);
      renderEvidenceText(panel, "Validation command", strategy.test_command, "Command reference", false);

      const drilldown = makeElement(document, "button", "button button-primary drilldown-button", "View this strategy’s trades");
      drilldown.type = "button";
      drilldown.addEventListener("click", () => {
        state.ledgerPreset = {
          assetClass: cleanString(strategy.asset_class),
          strategy: strategyKey(strategy.agent, strategy.id)
        };
        setTab("ledger", false);
        applyLedgerPreset();
      });
      panel.append(drilldown);
    }

    function selectStrategy(index, openTab) {
      state.selectedStrategyIndex = index;
      renderStrategyDetail(index);
      if (openTab) setTab("library", false);
    }

    function renderOpenPicks() {
      const picks = Array.isArray(state.snapshot.open_picks) ? state.snapshot.open_picks : [];
      [byId("overview-open-picks"), byId("ledger-open-picks")].forEach((container) => {
        container.replaceChildren();
        if (!picks.length) {
          container.append(makeElement(document, "p", "muted", "No open-pick rows are present in this snapshot."));
          return;
        }
        const table = document.createElement("table");
        const thead = document.createElement("thead");
        const header = document.createElement("tr");
        ["Strategy", "Class", "Symbol", "Side", "Entry", "Entry px", "TP", "SL", "Expires"].forEach((label) => header.append(makeElement(document, "th", "", label)));
        thead.append(header);
        const tbody = document.createElement("tbody");
        picks.forEach((pick) => {
          const match = state.strategyIndex.resolve(pick.agent, pick.row_id);
          const assetClass = match ? valueDisplay(match.strategy.asset_class) : "Unknown";
          const row = document.createElement("tr");
          [
            `${valueDisplay(pick.row_id)} · ${valueDisplay(pick.row)}`,
            assetClass,
            valueDisplay(pick.symbol),
            valueDisplay(pick.side),
            formatStamp(pick.entry_ts, "intraday", true),
            numberDisplay(pick.entry_px),
            numberDisplay(pick.tp),
            numberDisplay(pick.sl),
            valueDisplay(pick.expires_ts)
          ].forEach((value) => row.append(makeElement(document, "td", "", value)));
          tbody.append(row);
        });
        table.append(thead, tbody);
        container.append(table);
      });
    }

    function addStrategyLinks(container, indexes, unmatchedRows) {
      const unique = [...new Set(indexes)].filter((index) => state.strategies[index]);
      if (!unique.length) {
        container.append(makeElement(document, "p", "muted", "No uniquely matched strategy records."));
      } else {
        const details = document.createElement("details");
        const summary = makeElement(document, "summary", "", `Show affected strategies (${unique.length})`);
        details.append(summary);
        const list = makeElement(document, "div", "affected-list");
        unique.forEach((index) => {
          const strategy = state.strategies[index];
          const button = makeElement(document, "button", "", `${strategy.id || "?"} · ${strategy.name || "Unnamed"}`);
          button.type = "button";
          button.addEventListener("click", () => {
            setTab("library", false);
            byId("strategy-search").value = "";
            byId("strategy-class").value = "";
            byId("strategy-status").value = "";
            renderStrategies();
            selectStrategy(index, false);
            byId("strategy-detail").scrollIntoView({ behavior: "smooth", block: "start" });
          });
          list.append(button);
        });
        details.append(list);
        container.append(details);
      }
      if (unmatchedRows) {
        container.append(makeElement(document, "p", "muted", `${unmatchedRows} affected ${unmatchedRows === 1 ? "row has" : "rows have"} no unique strategy match and cannot be linked.`));
      }
    }

    function snapshotAuditGroups() {
      const all = state.strategies.map((_, index) => index);
      const missingImplementation = [];
      const missingDocs = [];
      const missingMeasurement = [];
      const unsafeSources = new Set();
      const implementationIssues = [];
      state.strategies.forEach((strategy, index) => {
        const path = cleanString(strategy.code_path);
        if (!path) missingImplementation.push(index);
        if (validImplementationState(strategy.implementation_state) !== "IMPLEMENTED") implementationIssues.push(index);
        if (path && !safeRepositoryPath(path)) unsafeSources.add(index);
        if (!cleanString(strategy.source_doc)) missingDocs.push(index);
        else if (!safeRepositoryPath(strategy.source_doc)) unsafeSources.add(index);
        if (!cleanString(strategy.engine_path)) missingMeasurement.push(index);
        else if (!safeRepositoryPath(strategy.engine_path)) unsafeSources.add(index);
      });
      return [
        { title: "Implementation proof state", count: implementationIssues.length, description: "A declared file path does not prove that it implements the rule. Inspect the record-level state and reference.", indexes: implementationIssues },
        { title: "Implementation reference not supplied", count: missingImplementation.length, description: "Strategies with no code_path in the current snapshot.", indexes: missingImplementation },
        { title: "Documentation / specification reference missing", count: missingDocs.length, description: "Strategies without a source_doc reference.", indexes: missingDocs },
        { title: "Measurement / reproducer reference missing", count: missingMeasurement.length, description: "Strategies without an engine_path measurement reference.", indexes: missingMeasurement },
        { title: "Source reference path unresolved", count: unsafeSources.size, description: "One or more declared paths fail the repository-relative path safety check and are not linked.", indexes: [...unsafeSources] },
        { title: "Trade-ledger evidence pending", count: state.snapshot.closed_trade_count ?? "Unavailable", description: "Load the full CSV in the Trade Ledger tab to calculate row-level missing fields, timestamp precision, bracket reconstruction, and trade-to-strategy joins.", indexes: all, pending: true }
      ];
    }

    function fullLedgerAuditGroups() {
      const rows = state.ledgerRows || [];
      const rowsMissing = (predicate) => rows.filter(predicate);
      const resolvedIndexes = (items) => items.map((row) => row._strategy_index).filter((index) => Number.isInteger(index));
      const unmatchedRows = (items) => items.filter((row) => !Number.isInteger(row._strategy_index)).length;
      const missingFieldRows = (field) => rowsMissing((row) => !state.ledgerHeaders.includes(field) || !cleanString(row[field]));
      const missingFieldGroup = (field, title, suppliedDescription) => {
        const affected = missingFieldRows(field);
        const hasColumn = state.ledgerHeaders.includes(field);
        const rowLabel = affected.length === 1 ? "row is" : "rows are";
        const description = hasColumn
          ? `${affected.length} loaded ${rowLabel} missing ${field} values.`
          : `The CSV header does not include ${field}; ${affected.length} loaded ${affected.length === 1 ? "row has" : "rows have"} no supplied value${suppliedDescription ? ` ${suppliedDescription}` : ""}.`;
        return {
          title,
          count: affected.length,
          description,
          indexes: resolvedIndexes(affected),
          unmatchedRows: unmatchedRows(affected)
        };
      };
      const unknownJoin = rowsMissing((row) => row.asset_class === "Unknown");
      const dateOnly = rowsMissing((row) => cleanString(row.stamp_kind).toLocaleLowerCase() === "date_only");
      const unknownStamp = rowsMissing((row) => !["date_only", "intraday"].includes(cleanString(row.stamp_kind).toLocaleLowerCase()));
      const bracketReasons = new Set(["STOP", "SL", "STOP_LOSS", "STOP_HIT", "STOP_LOSS_HIT", "TARGET", "TP", "TAKE_PROFIT", "TARGET_HIT", "TAKE_PROFIT_HIT"]);
      const bracketReasonLabels = "STOP, SL, STOP_LOSS/STOP-LOSS/STOP LOSS, STOP_HIT/STOP_LOSS_HIT, TARGET, TP, TAKE_PROFIT/TAKE-PROFIT/TAKE PROFIT, TARGET_HIT, and TAKE_PROFIT_HIT";
      const bracketExits = rowsMissing((row) => bracketReasons.has(cleanString(row.exit_reason).toLocaleUpperCase().replace(/[\s-]+/g, "_")));
      const incompleteBrackets = bracketExits.filter((row) => !cleanString(row.tp) || !cleanString(row.sl) || !cleanString(row.tie_break));
      const missingTp = incompleteBrackets.filter((row) => !cleanString(row.tp)).length;
      const missingSl = incompleteBrackets.filter((row) => !cleanString(row.sl)).length;
      const missingTieBreak = incompleteBrackets.filter((row) => !cleanString(row.tie_break)).length;
      const provenanceFields = ["source_ts_utc", "bar_resolution", "data_source", "run_id"];
      const sourceColumns = provenanceFields.filter((field) => state.ledgerHeaders.includes(field));
      const missingProvenanceRows = sourceColumns.length
        ? rowsMissing((row) => sourceColumns.some((field) => !cleanString(row[field])))
        : rows;
      const provenanceDescription = sourceColumns.length
        ? `${missingProvenanceRows.length} loaded ${missingProvenanceRows.length === 1 ? "row has" : "rows have"} one or more blank provenance values (${sourceColumns.join(", ")}).`
        : `The CSV header has none of the recognized provenance fields (${provenanceFields.join(", ")}); no provenance is inferred.`;
      return [
        { title: "Asset-class join unresolved", count: unknownJoin.length, description: "Rows without one unique (agent, row_id) strategy match remain Unknown.", indexes: resolvedIndexes(unknownJoin), unmatchedRows: unmatchedRows(unknownJoin) },
        missingFieldGroup("entry_px", "Entry price not supplied", "no price is inferred."),
        missingFieldGroup("exit_px", "Exit price not supplied", "no price is inferred."),
        { title: "Date-only bar timestamps", count: dateOnly.length, description: "These rows retain date precision only and are not execution-clock times.", indexes: resolvedIndexes(dateOnly), unmatchedRows: unmatchedRows(dateOnly) },
        { title: "Timestamp precision unknown", count: unknownStamp.length, description: "Rows with an absent or unrecognized stamp_kind are not assigned a precision.", indexes: resolvedIndexes(unknownStamp), unmatchedRows: unmatchedRows(unknownStamp) },
        { title: "Bracket evidence incomplete", count: incompleteBrackets.length, description: `Recognized bracket exits: ${bracketReasonLabels}. ${bracketExits.length} bracket-exit rows found; ${missingTp} lack TP, ${missingSl} lack SL, and ${missingTieBreak} lack a tie-break policy. Time-based exits do not require bracket fields.`, indexes: resolvedIndexes(incompleteBrackets), unmatchedRows: unmatchedRows(incompleteBrackets) },
        { title: "Trade provenance not supplied", count: missingProvenanceRows.length, description: provenanceDescription, indexes: resolvedIndexes(missingProvenanceRows), unmatchedRows: unmatchedRows(missingProvenanceRows) }
      ];
    }

    function renderAuditGroups() {
      const container = byId("audit-groups");
      container.replaceChildren();
      const snapshotGroups = snapshotAuditGroups();
      const groups = state.ledgerRows
        ? [...snapshotGroups.filter((group) => !group.pending), ...fullLedgerAuditGroups()]
        : snapshotGroups;
      groups.forEach((group) => {
        const details = makeElement(document, "details", "audit-group");
        const summary = document.createElement("summary");
        summary.append(makeElement(document, "span", "issue-count", String(group.count)), makeElement(document, "h3", "", group.title));
        details.append(summary);
        details.append(makeElement(document, "p", "issue-description", group.description));
        if (group.pending) {
          const button = makeElement(document, "button", "text-button", "Load ledger evidence →");
          button.type = "button";
          button.addEventListener("click", () => {
            setTab("ledger", false);
            loadLedger();
          });
          details.append(button);
        } else {
          const affected = makeElement(document, "div", "affected-list");
          addStrategyLinks(affected, group.indexes, group.unmatchedRows || 0);
          details.append(affected);
        }
        container.append(details);
      });
    }

    function ledgerFilters() {
      return {
        assetClass: byId("ledger-class").value,
        strategy: byId("ledger-strategy").value,
        symbol: byId("ledger-symbol").value,
        side: byId("ledger-side").value,
        from: byId("ledger-from").value,
        to: byId("ledger-to").value,
        tier: byId("ledger-tier").value,
        precision: byId("ledger-precision").value,
        exitReason: byId("ledger-exit").value
      };
    }

    function matchingLedgerRows() {
      return filterTrades(state.ledgerRows || [], ledgerFilters());
    }

    function setLedgerOptions() {
      optionList(byId("ledger-class"), distinct(state.ledgerRows.map((row) => row.asset_class)), "All classes");
      optionList(byId("ledger-strategy"), distinct(state.ledgerRows.map((row) => row._strategy_label)), "All strategies");
      optionList(byId("ledger-side"), distinct(state.ledgerRows.map((row) => row.side)), "All sides");
      optionList(byId("ledger-tier"), distinct(state.ledgerRows.map((row) => row.tier)), "All tiers");
      optionList(byId("ledger-precision"), distinct(state.ledgerRows.map((row) => row.stamp_kind)), "All precision");
      optionList(byId("ledger-exit"), distinct(state.ledgerRows.map((row) => row.exit_reason)), "All reasons");
      const select = byId("ledger-strategy");
      [...select.options].forEach((option) => {
        const match = state.ledgerRows.find((row) => row._strategy_label === option.value);
        if (match) option.value = match._strategy_key || option.value;
      });
      const strategies = new Map();
      state.ledgerRows.forEach((row) => {
        if (row._strategy_key) strategies.set(row._strategy_key, row._strategy_label);
      });
      const currentStrategy = select.value;
      select.replaceChildren(new Option("All strategies", ""));
      [...strategies.entries()].sort((a, b) => a[1].localeCompare(b[1])).forEach(([key, label]) => select.add(new Option(label, key)));
      if ([...strategies.keys()].includes(currentStrategy)) select.value = currentStrategy;
    }

    function applyLedgerPreset() {
      if (!state.ledgerPreset) return;
      if (state.ledgerPreset.assetClass) byId("ledger-class").value = state.ledgerPreset.assetClass;
      if (state.ledgerPreset.strategy) byId("ledger-strategy").value = state.ledgerPreset.strategy;
      state.currentPage = 0;
      if (state.ledgerRows) renderLedgerRows();
    }

    function safeCellValue(row, field) {
      return Object.prototype.hasOwnProperty.call(row, field) ? valueDisplay(row[field]) : MISSING;
    }

    function ledgerRowElement(row) {
      const tr = document.createElement("tr");
      const strategy = row._strategy_index !== null && row._strategy_index !== undefined ? state.strategies[row._strategy_index] : null;
      const values = [
        safeCellValue(row, "trade_id"),
        valueDisplay(row.asset_class),
        strategy ? `${valueDisplay(strategy.id)} · ${valueDisplay(strategy.name)}` : `${valueDisplay(row.row_id)} · ${valueDisplay(row.row)}`,
        safeCellValue(row, "symbol"),
        safeCellValue(row, "side"),
        `${formatStamp(row.entry_utc, row.stamp_kind, false, true)} / ${formatStamp(row.entry_utc, row.stamp_kind, true, true)}`,
        `${formatStamp(row.exit_utc, row.stamp_kind, false, true)} / ${formatStamp(row.exit_utc, row.stamp_kind, true, true)}`,
        safeCellValue(row, "entry_px"),
        safeCellValue(row, "exit_px"),
        safeCellValue(row, "gross_pct"),
        safeCellValue(row, "net_pct"),
        safeCellValue(row, "cost_bps_rt"),
        safeCellValue(row, "hold_days"),
        safeCellValue(row, "tier"),
        safeCellValue(row, "exit_reason"),
        safeCellValue(row, "tp"),
        safeCellValue(row, "sl"),
        safeCellValue(row, "tie_break"),
        safeCellValue(row, "stamp_kind"),
        ["source_ts_utc", "bar_resolution", "data_source", "run_id"].map((field) => `${field}: ${safeCellValue(row, field)}`).join("; ")
      ];
      values.forEach((value, index) => {
        const cell = makeElement(document, "td", index === 2 ? "strategy-cell" : index === 19 ? "provenance-cell" : "", value);
        tr.append(cell);
      });
      return tr;
    }

    function renderLedgerRows() {
      if (!state.ledgerRows) return;
      const matches = matchingLedgerRows();
      const pageCount = Math.max(1, Math.ceil(matches.length / PAGE_SIZE));
      state.currentPage = Math.min(state.currentPage, pageCount - 1);
      const start = state.currentPage * PAGE_SIZE;
      const shown = matches.slice(start, start + PAGE_SIZE);
      const body = byId("ledger-rows");
      body.replaceChildren();
      shown.forEach((row) => body.append(ledgerRowElement(row)));
      setText(byId("ledger-count"), `${matches.length} matching rows · ${shown.length ? `${start + 1}–${start + shown.length}` : "0"} shown`);
      setText(byId("page-label"), `Page ${state.currentPage + 1} of ${pageCount}`);
      byId("previous-page").disabled = state.currentPage === 0;
      byId("next-page").disabled = state.currentPage >= pageCount - 1;
    }

    function setupLedgerFilters() {
      byId("ledger-controls").hidden = false;
      byId("ledger-results").hidden = false;
      ["ledger-class", "ledger-strategy", "ledger-side", "ledger-from", "ledger-to", "ledger-tier", "ledger-precision", "ledger-exit"]
        .forEach((id) => byId(id).addEventListener("change", () => { state.currentPage = 0; renderLedgerRows(); }));
      byId("ledger-symbol").addEventListener("input", () => { state.currentPage = 0; renderLedgerRows(); });
      byId("previous-page").addEventListener("click", () => { state.currentPage -= 1; renderLedgerRows(); });
      byId("next-page").addEventListener("click", () => { state.currentPage += 1; renderLedgerRows(); });
      byId("export-ledger").addEventListener("click", exportMatchingRows);
    }

    function exportMatchingRows() {
      const headers = exportHeaders(state.ledgerHeaders);
      const csv = serializeCSV(matchingLedgerRows(), headers);
      const blob = new Blob([csv], { type: "text/csv;charset=utf-8" });
      const url = URL.createObjectURL(blob);
      const link = document.createElement("a");
      link.href = url;
      link.download = "strategy-hub-matching-trades.csv";
      link.click();
      URL.revokeObjectURL(url);
    }

    async function loadLedger() {
      if (state.ledgerRows || byId("load-ledger").disabled) return;
      const button = byId("load-ledger");
      button.disabled = true;
      button.textContent = "Loading full ledger…";
      byId("csv-error").hidden = true;
      setText(byId("ledger-state"), "Fetching and parsing the complete trade_log.csv…");
      try {
        const response = await fetch("trade_log.csv", { cache: "no-store" });
        if (!response.ok) throw new Error(`HTTP ${response.status}`);
        const parsed = parseCSV(await response.text());
        if (!parsed.headers.includes("agent") || !parsed.headers.includes("row_id")) throw new Error("The CSV is missing agent or row_id join fields.");
        state.ledgerHeaders = parsed.headers;
        state.ledgerRows = parsed.rows.map((row) => {
          const resolved = state.strategyIndex.resolve(row.agent, row.row_id);
          const strategy = resolved ? resolved.strategy : null;
          return {
            ...row,
            asset_class: strategy ? (cleanString(strategy.asset_class) || "Unknown") : "Unknown",
            _strategy_index: resolved ? resolved.index : null,
            _strategy_key: resolved ? strategyKey(row.agent, row.row_id) : "",
            _strategy_label: resolved ? `${strategy.agent} · ${strategy.id} · ${strategy.name || ""}` : ""
          };
        });
        state.ledgerLoadedAt = response.headers.get("Last-Modified") || "";
        setLedgerOptions();
        setupLedgerFilters();
        byId("ledger-controls").hidden = false;
        byId("ledger-results").hidden = false;
        const lastModified = state.ledgerLoadedAt ? ` · CSV last modified ${state.ledgerLoadedAt}` : " · CSV modification time not supplied by server";
        setText(byId("ledger-state"), `Loaded ${state.ledgerRows.length} CSV rows${lastModified}. Asset class is joined from the matching strategy record.`);
        button.textContent = "Ledger loaded";
        button.disabled = false;
        applyLedgerPreset();
        renderLedgerRows();
        renderAuditGroups();
      } catch (error) {
        button.disabled = false;
        button.textContent = "Load full ledger";
        setText(byId("ledger-state"), "Full ledger unavailable; use the direct CSV download or retry.");
        setText(byId("csv-error-message"), `Could not load or parse trade_log.csv: ${error.message || "unknown error"}`);
        byId("csv-error").hidden = false;
      }
    }

    function attachLedgerLoad() {
      byId("load-ledger").addEventListener("click", loadLedger);
      byId("retry-csv").addEventListener("click", loadLedger);
    }

    byId("retry-json").addEventListener("click", loadSnapshot);
    attachLedgerLoad();
    setTab("overview", false);
    loadSnapshot();

    return state;
  }

  return {
    PAGE_SIZE,
    boot,
    buildStrategyIndex,
    extractDate,
    exportHeaders,
    filterTrades,
    formatEastern,
    formatStamp,
    numberDisplay,
    parseCSV,
    parseUtcInstant,
    safeRepositoryPath,
    safeRepositoryUrl,
    serializeCSV,
    strategyKey,
    validImplementationState
  };
});
