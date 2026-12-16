// Frontend controller for Pebble (Tauri v2 + Python/PM4Py local bridge)

(function () {
  "use strict";

  const TAB_ORDER = ["overview", "map", "query", "cases", "discovery"];
  const OV_HEADERS = {
    overview: ["Global Statistics", "Summary metrics, extremes & log mapping"],
    activities: ["Activity Frequencies", "Event share & case coverage per activity"],
    resources: ["Resources", "Event share & case coverage per mapped resource"],
    durations: ["Case Durations", "Searchable & sortable trace durations"],
    variants: ["Case Variants", "Unique activity sequences ranked by frequency"],
    attributes: ["Available Attributes", "Detected XES columns, types & completeness"],
    attribute_values: ["Attribute Values", "Distinct value frequency table for any column"],
  };

  const RULE_VISIBILITY = {
    all_cases: [],
    contains: ["activity_a", "lifecycle"],
    not_contains: ["activity_a", "lifecycle"],
    endpoint: ["position", "activity_a", "activity_b_if_both"],
    repeated: ["activity_a", "min_occurrences", "lifecycle"],
    same_resource: ["activity_a", "min_occurrences", "lifecycle"],
    eventually_follows: ["activity_a", "activity_b", "lifecycle"],
    date_range: ["dates"],
    activity_duration: ["activity_a", "activity_b", "lifecycle", "dur_op", "threshold_if_op", "pair_mode"],
    case_duration: ["dur_op", "threshold"],
    event_activity_filter: ["pattern", "case_sens"],
    lifecycle_filter: ["lifecycle"],
    attribute_filter: ["attribute", "attr_max_if_range", "case_sens"],
    top_variants: ["top_k"],
  };

  const TAB_HINTS = {
    overview: [
      ["Statistics Views", "Use the left sidebar for Global KPIs, Activities, Resources, Case Durations, Variants & Attribute Values."],
      ["Column Map...", "Remap Case, Activity, Timestamp, Lifecycle, or Resource columns (e.g. org:group) anytime."],
    ],
    map: [
      ["Frequency & Performance", "Switch between Absolute/Case counts or Mean/Median/Min/Max/Total elapsed times."],
      ["Activities & Paths Sliders", "Simplify dense logs on the fly while preserving the active log."],
      ["60fps Vector SVG", "Scroll or pinch to zoom crisply at any scale, and click-drag to pan."],
    ],
    query: [
      ["Context-Aware Rules", "Pick any of the 14 rule types; only inputs relevant to that rule appear."],
      ["Filter Stack", "Use 'Add to Stack' or 'Use as Active Log' to chain filters and save JSON recipes."],
    ],
    cases: [
      ["Variant Drilldown", "Click Complete Log or any Variant on the left to filter the Case list immediately."],
      ["Evidence Highlighting", "Matching steps from your latest query rule are highlighted inside the ordered trace."],
    ],
    discovery: [
      ["Discover & Compare", "Run Alpha, Heuristics, or Inductive Miner individually, or compare all 3 side-by-side."],
      ["Fast Eval (cooler)", "Evaluates quality using shared single-pass TBR and 1,000-case sampling on huge logs."],
    ],
  };

  const state = {
    baseUrl: "",
    token: "",
    appState: { loaded: false },
    activeTab: "overview",
    activeOv: "overview",
    ovDirty: { resources: false, attribute_values: false },
    mapDirty: true,
    ovCasePage: 0,
    ovCaseTotalPages: 1,
    ovVarPage: 0,
    ovVarTotalPages: 1,
    caseSource: "all",
    caseVariant: "",
    casePage: 0,
    caseTotalPages: 1,
    selectedStackIdx: null,
    stackSteps: [],
    timerHandle: null,
    taskStart: 0,
    activeAbortController: null,
    updateInfo: null,
  };

  function $(id) {
    return document.getElementById(id);
  }

  function escapeHtml(text) {
    return String(text ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  function fmtNum(val) {
    if (val === null || val === undefined || val === "") return "-";
    return Number(val).toLocaleString();
  }

  function fmtDec(val, digits = 4) {
    if (val === null || val === undefined || Number.isNaN(Number(val))) return "-";
    return Number(val).toFixed(digits);
  }

  class SvgViewportController {
    constructor(viewportEl, stageEl, zoomLabelEl) {
      this.viewport = viewportEl;
      this.stage = stageEl;
      this.zoomLabel = zoomLabelEl;
      this.scale = 1;
      this.tx = 16;
      this.ty = 16;
      this.svgW = 800;
      this.svgH = 500;
      this.dragging = false;
      this.dragStartX = 0;
      this.dragStartY = 0;
      this.origTx = 0;
      this.origTy = 0;
      this._bindEvents();
    }

    _bindEvents() {
      this.viewport.addEventListener("wheel", (e) => {
        if (!this.stage.firstElementChild) return;
        e.preventDefault();
        const rect = this.viewport.getBoundingClientRect();
        const vx = e.clientX - rect.left;
        const vy = e.clientY - rect.top;
        const factor = Math.exp(-e.deltaY * 0.0022);
        this.zoomAt(Math.max(0.75, Math.min(1.35, factor)), vx, vy);
      }, { passive: false });

      this.viewport.addEventListener("pointerdown", (e) => {
        if (!this.stage.firstElementChild || e.button !== 0) return;
        this.dragging = true;
        this.dragStartX = e.clientX;
        this.dragStartY = e.clientY;
        this.origTx = this.tx;
        this.origTy = this.ty;
        this.viewport.setPointerCapture(e.pointerId);
      });

      this.viewport.addEventListener("pointermove", (e) => {
        if (!this.dragging) return;
        this.tx = this.origTx + (e.clientX - this.dragStartX);
        this.ty = this.origTy + (e.clientY - this.dragStartY);
        this._applyTransform();
      });

      const stopDrag = () => { this.dragging = false; };
      this.viewport.addEventListener("pointerup", stopDrag);
      this.viewport.addEventListener("pointercancel", stopDrag);
    }

    setSvg(svgMarkup) {
      this.stage.innerHTML = svgMarkup || "";
      const svgEl = this.stage.querySelector("svg");
      if (!svgEl) {
        this.scale = 1;
        this._applyTransform();
        return;
      }
      const vb = svgEl.viewBox && svgEl.viewBox.baseVal;
      if (vb && vb.width > 0 && vb.height > 0) {
        this.svgW = vb.width;
        this.svgH = vb.height;
      } else {
        const w = parseFloat(svgEl.getAttribute("width")) || svgEl.getBoundingClientRect().width || 900;
        const h = parseFloat(svgEl.getAttribute("height")) || svgEl.getBoundingClientRect().height || 550;
        this.svgW = w;
        this.svgH = h;
      }
      svgEl.setAttribute("width", String(this.svgW));
      svgEl.setAttribute("height", String(this.svgH));
      this.fit();
    }

    zoomAt(factor, vx, vy) {
      const nextScale = Math.max(0.1, Math.min(8.0, this.scale * factor));
      const actualFactor = nextScale / this.scale;
      this.tx = vx - (vx - this.tx) * actualFactor;
      this.ty = vy - (vy - this.ty) * actualFactor;
      this.scale = nextScale;
      this._applyTransform();
    }

    zoomCenter(factor) {
      const rect = this.viewport.getBoundingClientRect();
      this.zoomAt(factor, rect.width / 2, rect.height / 2);
    }

    fit() {
      const rect = this.viewport.getBoundingClientRect();
      const vw = Math.max(300, rect.width - 28);
      const vh = Math.max(220, rect.height - 28);
      const fitScale = Math.max(0.12, Math.min(vw / this.svgW, vh / this.svgH, 1.5));
      this.scale = fitScale;
      this.tx = Math.max(14, (rect.width - this.svgW * this.scale) / 2);
      this.ty = Math.max(14, (rect.height - this.svgH * this.scale) / 2);
      this._applyTransform();
    }

    reset100() {
      const rect = this.viewport.getBoundingClientRect();
      this.scale = 1.0;
      this.tx = Math.max(14, (rect.width - this.svgW) / 2);
      this.ty = 14;
      this._applyTransform();
    }

    _applyTransform() {
      this.stage.style.transform = `translate3d(${this.tx.toFixed(1)}px, ${this.ty.toFixed(1)}px, 0) scale(${this.scale.toFixed(4)})`;
      this.zoomLabel.textContent = `${Math.round(this.scale * 100)}%`;
    }
  }

  let mapViewer = null;
  let discViewer = null;

  function setStatus(msg) {
    $("status-text").textContent = msg;
  }

  function startBusy(message) {
    setStatus(message);
    $("busy-bar").classList.remove("hidden");
    $("btn-cancel").disabled = false;
    state.taskStart = performance.now();
    $("elapsed-text").textContent = "Elapsed: 0s";
    clearInterval(state.timerHandle);
    state.timerHandle = setInterval(() => {
      const sec = Math.floor((performance.now() - state.taskStart) / 1000);
      if (sec >= 60) {
        const m = Math.floor(sec / 60);
        const s = String(sec % 60).padStart(2, "0");
        $("elapsed-text").textContent = `Elapsed: ${m}m ${s}s`;
      } else {
        $("elapsed-text").textContent = `Elapsed: ${sec}s`;
      }
    }, 250);
  }

  function stopBusy() {
    clearInterval(state.timerHandle);
    state.timerHandle = null;
    $("elapsed-text").textContent = "";
    $("busy-bar").classList.add("hidden");
    $("btn-cancel").disabled = true;
  }

  function isCancelledError(err) {
    return Boolean(
      err &&
        (err.name === "AbortError" ||
          String(err.message || "").toLowerCase().includes("cancelled"))
    );
  }

  function handleUiError(err) {
    if (isCancelledError(err)) {
      setStatus("Operation cancelled by user.");
      return;
    }
    setStatus(`Error: ${err.message}`);
    alert(err.message);
  }

  async function apiRequest(method, path, body = null, busyLabel = null) {
    let controller = null;
    if (busyLabel) {
      controller = new AbortController();
      state.activeAbortController = controller;
      startBusy(busyLabel);
    }
    try {
      const opts = {
        method,
        headers: {
          "Content-Type": "application/json",
          "X-Pebble-Token": state.token,
        },
      };
      if (controller) opts.signal = controller.signal;
      if (body !== null) opts.body = JSON.stringify(body);
      const res = await fetch(`${state.baseUrl}${path}`, opts);
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.error || `Request failed (${res.status})`);
      }
      return data;
    } finally {
      if (busyLabel) {
        if (state.activeAbortController === controller) {
          state.activeAbortController = null;
        }
        stopBusy();
      }
    }
  }

  function setupDialogFallbacks() {
    document.querySelectorAll("[data-close-dialog]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const dlg = $(btn.getAttribute("data-close-dialog"));
        if (dlg) dlg.close();
      });
    });

    // Mandatory Safari/WKWebView fallback when <dialog closedby="any"> is unsupported
    if (!("closedBy" in HTMLDialogElement.prototype)) {
      document.querySelectorAll("dialog").forEach((dialog) => {
        dialog.addEventListener("click", (event) => {
          if (event.target !== dialog) return;
          const rect = dialog.getBoundingClientRect();
          const inside =
            rect.top <= event.clientY &&
            event.clientY <= rect.top + rect.height &&
            rect.left <= event.clientX &&
            event.clientX <= rect.left + rect.width;
          if (!inside) dialog.close();
        });
      });
    }
  }

  function selectTab(tabName) {
    const idx = TAB_ORDER.indexOf(tabName);
    if (idx === -1) return;
    state.activeTab = tabName;

    $("nav-indicator").style.transform = `translateX(${idx * 100}%)`;
    document.querySelectorAll(".nav-pill").forEach((btn) => {
      const active = btn.dataset.tab === tabName;
      btn.classList.toggle("active", active);
      btn.setAttribute("aria-selected", active ? "true" : "false");
    });
    document.querySelectorAll(".tab-panel").forEach((sec) => {
      sec.classList.toggle("active", sec.id === `tab-${tabName}`);
    });

    if (!$("hints-strip").classList.contains("hidden")) {
      renderHintsStrip();
    }

    if (tabName === "map" && state.appState.loaded && state.mapDirty) {
      loadProcessMap();
    } else if (tabName === "map" && mapViewer) {
      mapViewer.fit();
    } else if (tabName === "discovery" && discViewer) {
      discViewer.fit();
    }
  }

  function selectOvView(viewKey) {
    state.activeOv = viewKey;
    const [title, sub] = OV_HEADERS[viewKey] || ["Overview", ""];
    $("ov-title").textContent = title;
    $("ov-subtitle").textContent = sub;

    document.querySelectorAll(".side-btn").forEach((btn) => {
      btn.classList.toggle("active", btn.dataset.ov === viewKey);
    });
    document.querySelectorAll(".ov-view").forEach((view) => {
      view.classList.toggle("active", view.id === `ov-view-${viewKey}`);
    });

    if (viewKey === "resources" && state.ovDirty.resources && state.appState.loaded) {
      state.ovDirty.resources = false;
      loadResourcesView();
    } else if (viewKey === "attribute_values" && state.ovDirty.attribute_values && state.appState.loaded) {
      state.ovDirty.attribute_values = false;
      loadAttributeValuesView();
    }
  }

  function syncAppState(nextState) {
    state.appState = nextState;
    const loaded = Boolean(nextState && nextState.loaded);
    $("btn-restore").disabled = !(loaded && nextState.is_sublog);
    $("btn-filter-stack").disabled = !loaded;
    $("btn-column-map").disabled = !loaded;
    $("btn-filter-stack").textContent = `Filter Stack (${nextState.filter_stack_count || 0})...`;

    if (!loaded) {
      $("dataset-badge").textContent = "No log loaded";
      return;
    }

    if (nextState.is_sublog && nextState.original_cases > 0) {
      const pct = ((nextState.total_cases / nextState.original_cases) * 100).toFixed(2);
      $("dataset-badge").textContent =
        `Sublog: ${nextState.file_name} (${fmtNum(nextState.total_cases)} of ${fmtNum(nextState.original_cases)} cases, ${pct}% · ${fmtNum(nextState.total_events)} events)`;
    } else {
      $("dataset-badge").textContent =
        `Log: ${nextState.file_name} (${fmtNum(nextState.total_cases)} cases, ${fmtNum(nextState.total_events)} events)`;
    }

    $("dl-activities").innerHTML = (nextState.activities || [])
      .map((act) => `<option value="${escapeHtml(act)}"></option>`)
      .join("");
    $("dl-lifecycles").innerHTML = (nextState.lifecycles || ["any"])
      .map((lc) => `<option value="${escapeHtml(lc)}"></option>`)
      .join("");

    const cols = nextState.columns || [];
    const colOptions = cols.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
    $("q-attr-col").innerHTML = colOptions;
    $("ov-av-col").innerHTML = colOptions;
    if (nextState.mapping && nextState.mapping.activity_column && cols.includes(nextState.mapping.activity_column)) {
      $("ov-av-col").value = nextState.mapping.activity_column;
    }
  }

  async function applyOverviewPayload(payload) {
    syncAppState(payload.state);
    const s = payload.summary || {};
    $("kpi-cases").textContent = fmtNum(s.total_cases);
    $("kpi-events").textContent = fmtNum(s.total_events);
    $("kpi-activities").textContent = fmtNum(s.unique_activities);
    $("kpi-variants").textContent = fmtNum(s.unique_variants);
    $("kpi-mean").textContent = fmtDec(s.mean_cycle_time_days, 4);
    $("kpi-median").textContent = fmtDec(s.median_cycle_time_days, 4);

    const longest = s.longest_case;
    const shortest = s.shortest_case;
    const extremes = longest && shortest
      ? `\nLongest Case: '${longest.case_id}' (${fmtDec(longest.duration_days)} days, ${longest.variant_name})  |  Shortest Case: '${shortest.case_id}' (${fmtDec(shortest.duration_days)} days, ${shortest.variant_name})`
      : "";
    $("ov-meta").textContent =
      `File: ${s.file_name}  |  Range: ${s.start_timestamp} -> ${s.end_timestamp}\n` +
      `Mapping: case='${s.case_column}', activity='${s.activity_column}', timestamp='${s.timestamp_column}', lifecycle='${s.lifecycle_column}', resource='${s.resource_column}'` +
      extremes;

    $("ov-activities-body").innerHTML = (payload.activities || [])
      .map((r) => `<tr><td>${escapeHtml(r.activity)}</td><td>${fmtNum(r.event_count)}</td><td>${fmtNum(r.case_count)}</td><td>${fmtDec(r.event_share_pct, 2)}%</td><td>${fmtDec(r.case_coverage_pct, 2)}%</td></tr>`)
      .join("");

    $("ov-attributes-body").innerHTML = (payload.attributes || [])
      .map((r) => `<tr><td>${escapeHtml(r.attribute)}</td><td>${escapeHtml(r.dtype)}</td><td>${fmtNum(r.non_null_count)}</td><td>${fmtDec(r.missing_pct, 2)}%</td><td>${fmtNum(r.unique_values)}</td></tr>`)
      .join("");

    state.ovDirty.resources = true;
    state.ovDirty.attribute_values = true;
    state.mapDirty = true;
    state.ovCasePage = 0;
    state.ovVarPage = 0;
    state.caseVariant = "";
    state.casePage = 0;

    await Promise.all([loadOvCases(), loadOvVariants(), loadCasesTab()]);
    if (state.activeOv === "resources") {
      state.ovDirty.resources = false;
      await loadResourcesView();
    } else if (state.activeOv === "attribute_values") {
      state.ovDirty.attribute_values = false;
      await loadAttributeValuesView();
    }
    if (state.activeTab === "map") {
      await loadProcessMap();
    }
  }

  async function loadOvCases() {
    if (!state.appState.loaded) return;
    const search = encodeURIComponent($("ov-case-search").value.trim());
    const sort = encodeURIComponent($("ov-case-sort").value);
    const data = await apiRequest("GET", `/api/overview/cases?search=${search}&sort=${sort}&page=${state.ovCasePage}&page_size=100`);
    state.ovCasePage = data.page;
    state.ovCaseTotalPages = data.total_pages;
    $("ov-case-hint").textContent = data.total_rows ? `${data.start_row}-${data.end_row} of ${fmtNum(data.total_rows)}` : "0 cases";
    $("ov-cases-body").innerHTML = (data.rows || [])
      .map((r) => `<tr>
        <td>${escapeHtml(r.case_id)}</td>
        <td>${escapeHtml(r.variant_name)}</td>
        <td>${fmtNum(r.event_count)}</td>
        <td>${fmtDec(r.duration_days)}</td>
        <td>${escapeHtml(r.start_time)}</td>
        <td>${escapeHtml(r.end_time)}</td>
        <td><button class="btn btn-secondary btn-sm pill" data-inspect-case="${escapeHtml(r.case_id)}">Inspect</button></td>
      </tr>`)
      .join("");
  }

  async function loadOvVariants() {
    if (!state.appState.loaded) return;
    const data = await apiRequest("GET", `/api/overview/variants?page=${state.ovVarPage}&page_size=100`);
    state.ovVarPage = data.page;
    state.ovVarTotalPages = data.total_pages;
    $("ov-var-hint").textContent = data.total_rows ? `${data.start_row}-${data.end_row} of ${fmtNum(data.total_rows)}` : "0 variants";
    $("ov-variants-body").innerHTML = (data.rows || [])
      .map((r) => `<tr>
        <td>${escapeHtml(r.variant_name)}</td>
        <td>${fmtNum(r.case_count)}</td>
        <td>${fmtDec(r.case_share_pct, 2)}%</td>
        <td>${fmtDec(r.mean_duration_days)}</td>
        <td>${escapeHtml(r.variant_trace)}</td>
      </tr>`)
      .join("");
  }

  async function loadResourcesView() {
    const data = await apiRequest("GET", "/api/overview/resources");
    if (!data.has_resource) {
      $("ov-resources-hint").textContent = "No resource column mapped. Click 'Column Map...' in the sub-header to map e.g. 'org:group'.";
      $("ov-resources-body").innerHTML = "";
      return;
    }
    $("ov-resources-hint").textContent = `Mapped resource column: '${data.resource_column}' (${fmtNum(data.rows.length)} unique values)`;
    $("ov-resources-body").innerHTML = (data.rows || [])
      .map((r) => `<tr><td>${escapeHtml(r.resource)}</td><td>${fmtNum(r.event_count)}</td><td>${fmtNum(r.case_count)}</td><td>${fmtDec(r.event_share_pct, 2)}%</td><td>${fmtDec(r.case_coverage_pct, 2)}%</td></tr>`)
      .join("");
  }

  async function loadAttributeValuesView() {
    const col = encodeURIComponent($("ov-av-col").value);
    const search = encodeURIComponent($("ov-av-search").value.trim());
    const data = await apiRequest("GET", `/api/overview/attribute-values?column=${col}&search=${search}&max_values=500`);
    $("ov-av-hint").textContent = `${fmtNum(data.matched_count)} / ${fmtNum(data.total_unique)} unique value(s)`;
    $("ov-av-body").innerHTML = (data.rows || [])
      .map((r) => `<tr><td>${escapeHtml(r.value)}</td><td>${fmtNum(r.event_count)}</td><td>${fmtNum(r.case_count)}</td><td>${fmtDec(r.event_share_pct, 2)}%</td><td>${fmtDec(r.case_coverage_pct, 2)}%</td></tr>`)
      .join("");
  }

  async function loadProcessMap() {
    if (!state.appState.loaded) return;
    state.mapDirty = false;
    try {
      const data = await apiRequest(
        "POST",
        "/api/map",
        {
          metric_mode: $("map-metric").value,
          activity_pct: Number($("map-act-slider").value),
          path_pct: Number($("map-path-slider").value),
          rankdir: $("map-layout").value,
          renderer: $("map-renderer").value,
        },
        "Rendering Directly-Follows Process Map..."
      );
      $("map-summary").textContent = data.summary_text;
      mapViewer.setSvg(data.svg);
      setStatus(`Process Map ready (${data.renderer_name}): ${data.activity_count} activities, ${data.edge_count} paths.`);
    } catch (err) {
      handleUiError(err);
    }
  }

  function updateQueryRuleVisibility() {
    const rule = $("q-rule").value;
    const active = new Set(RULE_VISIBILITY[rule] || []);
    if (active.has("activity_b_if_both") && $("q-position").value === "both") {
      active.add("activity_b");
    }
    if (active.has("threshold_if_op") && $("q-dur-op").value !== "none") {
      active.add("threshold");
    }
    if (active.has("attr_max_if_range") && $("q-attr-mode").value === "numeric_range") {
      active.add("attr_max");
    }

    document.querySelectorAll("#q-params [data-param]").forEach((el) => {
      el.classList.toggle("hidden", !active.has(el.dataset.param));
    });
  }

  function collectQueryPayload(extra = {}) {
    const rule = $("q-rule").value;
    const durOp = $("q-dur-op").value;
    const thVal = $("q-threshold").value;
    return {
      rule_type: rule,
      params: {
        activity_a: $("q-act-a").value.trim(),
        activity_b: $("q-act-b").value.trim(),
        position: $("q-position").value,
        min_occurrences: Number($("q-min-occ").value || 2),
        lifecycle: $("q-lifecycle").value.trim() || "any",
        start_date: $("q-start-date").value.trim() || null,
        end_date: $("q-end-date").value.trim() || null,
        date_mode: $("q-date-mode").value,
        timezone_mode: $("q-tz-mode").value,
        occurrence_mode: $("q-pair-mode").value,
        threshold_operator: durOp,
        threshold_days: thVal !== "" ? Number(thVal) : null,
        match_mode: $("q-pattern-mode").value,
        pattern: $("q-pattern").value.trim(),
        case_sensitive: $("q-case-sens").checked,
        exclude_matches: $("q-exclude").checked,
        lifecycle_values: $("q-lifecycle").value.trim(),
        attribute_name: $("q-attr-col").value,
        attr_match_mode: $("q-attr-mode").value,
        min_value: $("q-attr-min").value.trim() || null,
        max_value: $("q-attr-max").value.trim() || null,
        expected_value: $("q-attr-min").value.trim(),
        attr_scope: $("q-attr-scope").value,
        top_k: Number($("q-top-k").value || 5),
      },
      ...extra,
    };
  }

  function renderAnalysisResult(res) {
    const sum = res.summary || {};
    $("q-kpi-matched").textContent = fmtNum(sum["Matched Cases"]);
    $("q-kpi-total").textContent = fmtNum(sum["Total Cases (Denominator)"]);
    $("q-kpi-pct").textContent = sum["Percentage (%)"] !== undefined ? `${fmtDec(sum["Percentage (%)"], 2)}%` : "-";
    $("q-kpi-events").textContent = fmtNum(sum["Filtered Events"]);
    $("q-kpi-acts").textContent = fmtNum(sum["Unique Activities"]);
    $("q-kpi-vars").textContent = fmtNum(sum["Unique Variants"]);
    $("q-kpi-mean").textContent = sum["Mean Duration (days)"] ?? "-";
    $("q-kpi-median").textContent = sum["Median Duration (days)"] ?? "-";
    $("q-rule-summary").textContent = `${res.rule_description || ""}\n${(res.notes || []).join(" ")}`.trim();

    $("q-cases-body").innerHTML = (res.matched_cases || [])
      .map((r) => `<tr>
        <td>${escapeHtml(r.case_id)}</td>
        <td>${escapeHtml(r.variant_name)}</td>
        <td>${fmtNum(r.event_count)}</td>
        <td>${fmtDec(r.duration_days)}</td>
        <td>${escapeHtml(r.start_time)}</td>
        <td>${escapeHtml(r.end_time)}</td>
        <td><button class="btn btn-secondary btn-sm pill" data-inspect-case="${escapeHtml(r.case_id)}">Inspect</button></td>
      </tr>`)
      .join("");

    renderDynamicTable($("q-ev-head"), $("q-ev-body"), res.evidence_rows || []);
    renderDynamicTable($("q-events-head"), $("q-events-body"), res.events_preview || []);
  }

  function renderDynamicTable(headEl, bodyEl, rows) {
    if (!rows.length) {
      headEl.innerHTML = "";
      bodyEl.innerHTML = '<tr><td class="muted">No rows to display.</td></tr>';
      return;
    }
    const cols = Object.keys(rows[0]).filter((c) => !c.startsWith("_"));
    headEl.innerHTML = `<tr>${cols.map((c) => `<th>${escapeHtml(c)}</th>`).join("")}</tr>`;
    bodyEl.innerHTML = rows
      .map((r) => `<tr>${cols.map((c) => `<td>${escapeHtml(r[c])}</td>`).join("")}</tr>`)
      .join("");
  }

  async function loadCasesTab() {
    if (!state.appState.loaded) return;
    const src = encodeURIComponent(state.caseSource);
    const variant = encodeURIComponent(state.caseVariant);
    const search = encodeURIComponent($("c-search").value.trim());
    const data = await apiRequest("GET", `/api/cases?source=${src}&variant=${variant}&search=${search}&page=${state.casePage}&page_size=100`);

    state.casePage = data.page;
    state.caseTotalPages = data.total_pages;
    $("c-hint").textContent = `${data.page + 1}/${data.total_pages}`;

    $("c-variants-body").innerHTML = (data.variants || [])
      .map((v) => {
        const isSel = (state.caseVariant === "" && v.variant_name === "Complete Log") || state.caseVariant === v.variant_name;
        return `<tr class="${isSel ? "selected" : ""}" data-variant="${escapeHtml(v.variant_name)}">
          <td>${escapeHtml(v.variant_name)}</td><td>${fmtNum(v.case_count)}</td>
        </tr>`;
      })
      .join("");

    $("c-list-body").innerHTML = (data.rows || [])
      .map((r) => `<tr data-case-id="${escapeHtml(r.case_id)}">
        <td>${escapeHtml(r.case_id)}</td><td>${fmtNum(r.event_count)}</td><td>${fmtDec(r.duration_days, 3)}</td>
      </tr>`)
      .join("");
  }

  async function inspectCaseDetail(caseId) {
    const data = await apiRequest("GET", `/api/cases/${encodeURIComponent(caseId)}`);
    const s = data.summary;
    $("c-summary").textContent =
      `Case ID: ${s.case_id}  |  Variant: ${s.variant_name}  |  Events: ${fmtNum(s.event_count)}  |  ` +
      `Cycle Time: ${fmtDec(s.duration_days)} days (${fmtDec(s.duration_hours, 2)}h)\n` +
      `Start: ${s.start_time}  ->  End: ${s.end_time}`;

    $("c-trace-body").innerHTML = (data.events || [])
      .map((ev) => `<tr class="${ev.is_evidence ? "evidence-row" : ""}">
        <td>${ev.step}</td><td>${escapeHtml(ev.timestamp)}</td><td>${escapeHtml(ev.activity)}</td><td>${escapeHtml(ev.lifecycle)}</td><td>${escapeHtml(ev.resource)}</td>
      </tr>`)
      .join("");

    if (!data.analysis_title) {
      $("c-ev-title").textContent = "Analysis Evidence";
      $("c-ev-text").textContent = "Run a query in Filter & Query to highlight matching evidence rows.";
    } else {
      $("c-ev-title").textContent = `Analysis Evidence: ${data.analysis_title}`;
      $("c-ev-text").textContent = data.evidence_rows && data.evidence_rows.length
        ? JSON.stringify(data.evidence_rows, null, 2)
        : "No specific event evidence rows recorded for this case.";
    }
  }

  function applyModelMetricsUI(model) {
    $("d-meta").textContent =
      `${model.algorithm} (${JSON.stringify(model.parameters)})  |  Places: ${model.places}  |  ` +
      `Transitions: ${model.visible_transitions} visible, ${model.silent_transitions} silent  |  Arcs: ${model.arcs}  |  Time: ${model.discovery_seconds}s`;
    $("d-soundness").textContent = model.soundness.status;
    $("d-fitness").textContent = model.metrics.fitness;
    $("d-precision").textContent = model.metrics.precision;
    $("d-gen").textContent = model.metrics.generalization;
    $("d-simp").textContent = model.metrics.simplicity;

    const notes = [`Soundness: ${model.soundness.status}`, model.soundness.diagnostics || ""];
    if (model.metrics.fitness_details && model.metrics.fitness_details.eval_sample_note) {
      notes.push(`Note: ${model.metrics.fitness_details.eval_sample_note}`);
    }
    $("d-diag").textContent = notes.filter(Boolean).join("\n");
  }

  function renderHintsStrip() {
    const items = TAB_HINTS[state.activeTab] || [];
    $("hints-cards").innerHTML = items
      .map(([title, desc]) => `<div class="hint-chip"><strong>${escapeHtml(title)}:</strong> ${escapeHtml(desc)}</div>`)
      .join("");
  }

  function refreshFilterStackList(steps) {
    state.stackSteps = steps || [];
    if (!state.stackSteps.length) {
      state.selectedStackIdx = null;
      $("stack-list").innerHTML = '<div class="stack-item muted">Empty stack — Original log active.</div>';
      return;
    }
    $("stack-list").innerHTML = state.stackSteps
      .map((s, idx) => `<div class="stack-item ${idx === state.selectedStackIdx ? "active" : ""}" data-stack-idx="${idx}">${idx + 1}. [${escapeHtml(s.rule_type)}] ${escapeHtml(s.label)}</div>`)
      .join("");
  }

  function bindAllUi() {
    setupDialogFallbacks();

    // Theme selector
    const themeSel = $("theme-select");
    Object.keys(window.PEBBLE_THEMES).forEach((name) => {
      const opt = document.createElement("option");
      opt.value = name;
      opt.textContent = name;
      themeSel.appendChild(opt);
    });
    let savedTheme = "Disco Soft";
    try { savedTheme = localStorage.getItem("pebble_theme") || "Disco Soft"; } catch (_) {}
    themeSel.value = window.applyPebbleTheme(savedTheme);
    themeSel.addEventListener("change", () => {
      window.applyPebbleTheme(themeSel.value);
      themeSel.blur();
    });

    // Primary nav pills
    document.querySelectorAll(".nav-pill").forEach((btn) => {
      btn.addEventListener("click", () => selectTab(btn.dataset.tab));
    });

    // Overview sidebar
    document.querySelectorAll(".side-btn").forEach((btn) => {
      btn.addEventListener("click", () => selectOvView(btn.dataset.ov));
    });

    $("btn-cancel").addEventListener("click", () => {
      if (state.activeAbortController) {
        state.activeAbortController.abort();
        state.activeAbortController = null;
      }
      if (state.baseUrl) {
        fetch(`${state.baseUrl}/api/cancel`, {
          method: "POST",
          headers: {
            "Content-Type": "application/json",
            "X-Pebble-Token": state.token,
          },
          body: "{}",
        }).catch(() => {});
      }
      stopBusy();
      setStatus("Operation cancelled by user.");
    });

    // Top bar Import / Restore / Hints / Help / About
    $("btn-import").addEventListener("click", async () => {
      try {
        const picked = await window.__TAURI__.dialog.open({
          title: "Select an Event Log (.xes or .xes.gz)",
          filters: [{ name: "Event Logs", extensions: ["xes", "gz"] }],
        });
        if (!picked) return;
        const payload = await apiRequest("POST", "/api/load", { file_path: picked }, "Loading XES event log...");
        await applyOverviewPayload(payload);
        setStatus(`Loaded '${payload.state.file_name}' (${fmtNum(payload.state.total_cases)} cases, ${fmtNum(payload.state.total_events)} events).`);
      } catch (err) {
        handleUiError(err);
      }
    });

    $("btn-restore").addEventListener("click", async () => {
      try {
        const payload = await apiRequest("POST", "/api/restore", {}, "Restoring original log...");
        await applyOverviewPayload(payload);
        setStatus("Restored original imported event log.");
      } catch (err) {
        handleUiError(err);
      }
    });

    $("btn-hints").addEventListener("click", () => {
      const strip = $("hints-strip");
      strip.classList.toggle("hidden");
      if (!strip.classList.contains("hidden")) renderHintsStrip();
    });
    $("btn-close-hints").addEventListener("click", () => $("hints-strip").classList.add("hidden"));
    $("btn-help").addEventListener("click", () => $("dlg-help").showModal());
    $("btn-about").addEventListener("click", async () => {
      try {
        const data = await apiRequest("GET", "/api/about");
        const e = data.environment;
        const ver = data.app_version || "0.1.1";
        $("about-content").textContent =
          `Pebble v${ver} — Tauri v2 + Python/PM4Py Workbench\n` +
          `Developer: TahuatauTempeh (github.com/TahuatauTempeh/pebble)\n` +
          `Python: ${e.python_version} | PM4Py: ${e.pm4py_version} | Pandas: ${e.pandas_version}\n` +
          `Platform: ${e.platform}`;
      } catch (_) {}
      $("dlg-about").showModal();
    });

    $("btn-update").addEventListener("click", () => {
      const info = state.updateInfo;
      if (!info) return;
      $("update-summary").textContent =
        `Version ${info.latest_version} is available (you have ${info.current_version}).`;
      $("update-notes").textContent =
        info.release_notes || "Open the download or release page for details.";
      $("dlg-update").showModal();
    });

    $("btn-update-download").addEventListener("click", async () => {
      const info = state.updateInfo;
      if (!info) return;
      const url = info.download_url || info.release_url;
      if (!url) return;
      try {
        await window.__TAURI__.core.invoke("open_external_url", { url });
      } catch (err) {
        setStatus(`Could not open browser: ${err.message || err}`);
      }
    });

    $("btn-update-release").addEventListener("click", async () => {
      const info = state.updateInfo;
      if (!info || !info.release_url) return;
      try {
        await window.__TAURI__.core.invoke("open_external_url", { url: info.release_url });
      } catch (err) {
        setStatus(`Could not open browser: ${err.message || err}`);
      }
    });

    // Overview pagination & filters
    $("ov-case-search").addEventListener("input", () => { state.ovCasePage = 0; loadOvCases(); });
    $("ov-case-sort").addEventListener("change", () => { state.ovCasePage = 0; loadOvCases(); });
    $("ov-case-prev").addEventListener("click", () => { if (state.ovCasePage > 0) { state.ovCasePage--; loadOvCases(); } });
    $("ov-case-next").addEventListener("click", () => { if (state.ovCasePage < state.ovCaseTotalPages - 1) { state.ovCasePage++; loadOvCases(); } });
    $("ov-var-prev").addEventListener("click", () => { if (state.ovVarPage > 0) { state.ovVarPage--; loadOvVariants(); } });
    $("ov-var-next").addEventListener("click", () => { if (state.ovVarPage < state.ovVarTotalPages - 1) { state.ovVarPage++; loadOvVariants(); } });
    $("ov-av-col").addEventListener("change", loadAttributeValuesView);
    $("ov-av-search").addEventListener("input", loadAttributeValuesView);

    // Inspect button delegation across Overview & Query tables
    document.body.addEventListener("click", async (e) => {
      const inspectBtn = e.target.closest("[data-inspect-case]");
      if (!inspectBtn) return;
      const cid = inspectBtn.dataset.inspectCase;
      selectTab("cases");
      await inspectCaseDetail(cid);
    });

    // Map controls
    mapViewer = new SvgViewportController($("map-viewport"), $("map-stage"), $("map-zoom-label"));
    $("map-act-slider").addEventListener("input", () => { $("map-act-val").textContent = `${$("map-act-slider").value}%`; });
    $("map-path-slider").addEventListener("input", () => { $("map-path-val").textContent = `${$("map-path-slider").value}%`; });
    $("map-act-slider").addEventListener("change", loadProcessMap);
    $("map-path-slider").addEventListener("change", loadProcessMap);
    $("map-metric").addEventListener("change", loadProcessMap);
    $("map-layout").addEventListener("change", loadProcessMap);
    $("map-renderer").addEventListener("change", loadProcessMap);
    $("btn-map-refresh").addEventListener("click", loadProcessMap);
    $("map-zoom-in").addEventListener("click", () => mapViewer.zoomCenter(1.25));
    $("map-zoom-out").addEventListener("click", () => mapViewer.zoomCenter(0.8));
    $("map-zoom-fit").addEventListener("click", () => mapViewer.fit());
    $("map-zoom-100").addEventListener("click", () => mapViewer.reset100());

    ["png", "svg"].forEach((ext) => {
      $(`btn-map-${ext}`).addEventListener("click", async () => {
        try {
          const outPath = await window.__TAURI__.dialog.save({ defaultPath: `process_map.${ext}`, filters: [{ name: ext.toUpperCase(), extensions: [ext] }] });
          if (!outPath) return;
          await apiRequest("POST", "/api/map/export", {
            output_path: outPath,
            metric_mode: $("map-metric").value,
            activity_pct: Number($("map-act-slider").value),
            path_pct: Number($("map-path-slider").value),
            rankdir: $("map-layout").value,
            renderer: $("map-renderer").value,
          }, `Exporting ${ext.toUpperCase()}...`);
          setStatus(`Saved Process Map to ${outPath}`);
        } catch (err) {
          alert(err.message);
        }
      });
    });

    // Filter & Query
    $("q-rule").addEventListener("change", updateQueryRuleVisibility);
    $("q-position").addEventListener("change", updateQueryRuleVisibility);
    $("q-dur-op").addEventListener("change", updateQueryRuleVisibility);
    $("q-attr-mode").addEventListener("change", updateQueryRuleVisibility);
    updateQueryRuleVisibility();

    document.querySelectorAll("[data-qtab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-qtab]").forEach((b) => b.classList.toggle("active", b === btn));
        document.querySelectorAll(".qtab-view").forEach((v) => v.classList.toggle("active", v.id === `qtab-${btn.dataset.qtab}`));
      });
    });

    $("btn-run-query").addEventListener("click", async () => {
      try {
        const res = await apiRequest("POST", "/api/query", collectQueryPayload(), "Running Filter & Query rule...");
        renderAnalysisResult(res);
        setStatus(`Finished '${res.summary.Analysis}': ${fmtNum(res.summary["Matched Cases"])} matched cases.`);
      } catch (err) {
        alert(err.message);
      }
    });

    $("btn-q-activate").addEventListener("click", async () => {
      try {
        const res = await apiRequest("POST", "/api/query", collectQueryPayload({ use_as_active_log: true }), "Activating filtered sublog...");
        renderAnalysisResult(res);
        const ov = await apiRequest("GET", "/api/overview/summary");
        await applyOverviewPayload(ov);
        setStatus("Promoted filtered result to active log.");
      } catch (err) {
        alert(err.message);
      }
    });

    $("btn-q-add-stack").addEventListener("click", async () => {
      try {
        const res = await apiRequest("POST", "/api/query", collectQueryPayload({ add_to_stack: true }), "Applying updated Filter Stack...");
        if (res.query_result) renderAnalysisResult(res.query_result);
        const ov = await apiRequest("GET", "/api/overview/summary");
        await applyOverviewPayload(ov);
        setStatus(`Added rule to stack (${res.steps.length} step(s) active).`);
      } catch (err) {
        alert(err.message);
      }
    });

    $("btn-run-preset").addEventListener("click", async () => {
      const presets = state.appState.presets || [];
      const chosen = presets.find((p) => p.label === $("q-preset").value);
      if (!chosen) return;
      $("q-rule").value = chosen.rule_type;
      $("q-act-a").value = chosen.activity_a || "";
      $("q-act-b").value = chosen.activity_b || "";
      $("q-position").value = chosen.position || "last";
      $("q-min-occ").value = chosen.min_occurrences || 2;
      $("q-lifecycle").value = chosen.lifecycle || "any";
      updateQueryRuleVisibility();
      $("btn-run-query").click();
    });

    $("btn-run-suite").addEventListener("click", async () => {
      try {
        const data = await apiRequest("POST", "/api/query/suite", {}, "Running FBPM Chapter 11 batch suite...");
        $("q-suite-body").innerHTML = (data.suite_rows || [])
          .map((r) => `<tr>
            <td>${escapeHtml(r.Analysis)}</td><td>${fmtNum(r["Matched Cases"])}</td>
            <td>${fmtNum(r["Total Cases (Denominator)"])}</td><td>${fmtDec(r["Percentage (%)"], 2)}%</td>
            <td>${fmtNum(r["Unique Variants"])}</td><td>${r["Mean Duration (days)"]}</td><td>${escapeHtml(r.Rule)}</td>
          </tr>`)
          .join("");
        if (data.first_result) renderAnalysisResult(data.first_result);
        document.querySelector('[data-qtab="suite"]').click();
        setStatus("Batch suite finished (7 exercises).");
      } catch (err) {
        alert(err.message);
      }
    });

    const queryExports = [
      ["btn-q-export-xes", "xes", "filtered_sublog.xes.gz", "gz"],
      ["btn-q-export-sum", "summary_csv", "analysis_summary.csv", "csv"],
      ["btn-q-export-cases", "cases_csv", "matched_cases.csv", "csv"],
    ];
    queryExports.forEach(([id, kind, defName, ext]) => {
      $(id).addEventListener("click", async () => {
        try {
          const outPath = await window.__TAURI__.dialog.save({ defaultPath: defName, filters: [{ name: ext.toUpperCase(), extensions: [ext] }] });
          if (!outPath) return;
          await apiRequest("POST", "/api/query/export", { kind, output_path: outPath }, "Exporting query output...");
          setStatus(`Exported to ${outPath}`);
        } catch (err) {
          alert(err.message);
        }
      });
    });

    // Cases tab
    document.querySelectorAll('input[name="c-src"]').forEach((r) => {
      r.addEventListener("change", () => { state.caseSource = r.value; state.casePage = 0; loadCasesTab(); });
    });
    $("c-search").addEventListener("input", () => { state.casePage = 0; loadCasesTab(); });
    $("c-prev").addEventListener("click", () => { if (state.casePage > 0) { state.casePage--; loadCasesTab(); } });
    $("c-next").addEventListener("click", () => { if (state.casePage < state.caseTotalPages - 1) { state.casePage++; loadCasesTab(); } });

    $("c-variants-body").addEventListener("click", (e) => {
      const row = e.target.closest("tr[data-variant]");
      if (!row) return;
      state.caseVariant = row.dataset.variant === "Complete Log" ? "" : row.dataset.variant;
      state.casePage = 0;
      loadCasesTab();
    });
    $("c-list-body").addEventListener("click", async (e) => {
      const row = e.target.closest("tr[data-case-id]");
      if (!row) return;
      document.querySelectorAll("#c-list-body tr").forEach((tr) => tr.classList.toggle("selected", tr === row));
      await inspectCaseDetail(row.dataset.caseId);
    });

    // Discovery tab
    discViewer = new SvgViewportController($("d-viewport"), $("d-stage"), $("d-zoom-label"));
    const syncDiscoveryParam = () => {
      const algo = $("d-algo").value;
      const paramEl = $("d-param-val");
      if (algo === "Alpha Miner") {
        $("d-param-label").textContent = "Param (N/A):";
        paramEl.disabled = true;
      } else if (algo === "Heuristics Miner") {
        $("d-param-label").textContent = "Dependency (0-1):";
        paramEl.disabled = false;
        paramEl.value = "0.5";
      } else {
        $("d-param-label").textContent = "Noise Threshold (0-1):";
        paramEl.disabled = false;
        paramEl.value = "0.2";
      }
      $("d-subset-n").disabled = $("d-scope").value !== "subset";
    };
    $("d-algo").addEventListener("change", syncDiscoveryParam);
    $("d-scope").addEventListener("change", syncDiscoveryParam);
    syncDiscoveryParam();

    document.querySelectorAll("[data-dtab]").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll("[data-dtab]").forEach((b) => b.classList.toggle("active", b === btn));
        document.querySelectorAll(".dtab-view").forEach((v) => v.classList.toggle("active", v.id === `dtab-${btn.dataset.dtab}`));
        if (btn.dataset.dtab === "net" && discViewer) discViewer.fit();
      });
    });

    $("d-zoom-in").addEventListener("click", () => discViewer.zoomCenter(1.25));
    $("d-zoom-out").addEventListener("click", () => discViewer.zoomCenter(0.8));
    $("d-zoom-fit").addEventListener("click", () => discViewer.fit());
    $("d-zoom-100").addEventListener("click", () => discViewer.reset100());

    $("btn-d-run").addEventListener("click", async () => {
      try {
        const res = await apiRequest(
          "POST",
          "/api/discovery/run",
          {
            algorithm: $("d-algo").value,
            param_value: Number($("d-param-val").value || 0),
            scope: $("d-scope").value,
            subset_size: Number($("d-subset-n").value || 200),
            rankdir: $("d-layout").value,
            renderer: $("d-renderer").value,
          },
          `Discovering Petri net (${$("d-algo").value})...`
        );
        applyModelMetricsUI(res.model);
        discViewer.setSvg(res.svg);
        setStatus(`Discovered ${res.model.algorithm} (${res.renderer_name}).`);
      } catch (err) {
        handleUiError(err);
      }
    });

    $("btn-d-eval").addEventListener("click", async () => {
      try {
        const res = await apiRequest(
          "POST",
          "/api/discovery/evaluate",
          {
            algorithm: $("d-algo").value,
            scope: $("d-scope").value,
            subset_size: Number($("d-subset-n").value || 200),
            timeout_seconds: Number($("d-timeout").value || 20),
            fast_eval: $("d-fast-eval").checked,
          },
          "Evaluating soundness & quality dimensions..."
        );
        applyModelMetricsUI(res.model);
        setStatus(`Evaluation complete for ${res.model.algorithm}: Soundness = ${res.model.soundness.status}.`);
      } catch (err) {
        handleUiError(err);
      }
    });

    $("btn-d-compare").addEventListener("click", async () => {
      try {
        const res = await apiRequest(
          "POST",
          "/api/discovery/compare",
          {
            scope: $("d-scope").value,
            subset_size: Number($("d-subset-n").value || 200),
            timeout_seconds: Number($("d-timeout").value || 20),
            fast_eval: $("d-fast-eval").checked,
            rankdir: $("d-layout").value,
            renderer: $("d-renderer").value,
          },
          "Comparing Alpha, Heuristics & Inductive Miners..."
        );
        $("d-compare-body").innerHTML = (res.comparison_rows || [])
          .map((m) => `<tr data-compare-algo="${escapeHtml(m.algorithm)}">
            <td>${escapeHtml(m.algorithm)}</td><td>${m.discovery_seconds}</td>
            <td>${m.places}</td><td>${m.visible_transitions}</td><td>${m.silent_transitions}</td><td>${m.arcs}</td>
            <td>${escapeHtml(m.soundness.status)}</td><td>${escapeHtml(m.metrics.fitness)}</td>
            <td>${escapeHtml(m.metrics.precision)}</td><td>${escapeHtml(m.metrics.generalization)}</td>
            <td>${escapeHtml(m.metrics.simplicity)}</td>
          </tr>`)
          .join("");
        if (res.active_model) applyModelMetricsUI(res.active_model);
        discViewer.setSvg(res.svg);
        document.querySelector('[data-dtab="compare"]').click();
        setStatus("All 3 miners discovered & evaluated.");
      } catch (err) {
        handleUiError(err);
      }
    });

    $("d-compare-body").addEventListener("click", async (e) => {
      const row = e.target.closest("tr[data-compare-algo]");
      if (!row) return;
      try {
        const res = await apiRequest("POST", "/api/discovery/render", {
          algorithm: row.dataset.compareAlgo,
          rankdir: $("d-layout").value,
          renderer: $("d-renderer").value,
        }, `Rendering ${row.dataset.compareAlgo}...`);
        applyModelMetricsUI(res.model);
        discViewer.setSvg(res.svg);
      } catch (err) {
        handleUiError(err);
      }
    });

    $("d-export-select").addEventListener("change", async (e) => {
      const kind = e.target.value;
      e.target.value = "";
      e.target.blur();
      if (!kind) return;
      try {
        const outPath = await window.__TAURI__.dialog.save({
          defaultPath: `pebble_model.${kind}`,
          filters: [{ name: kind.toUpperCase(), extensions: [kind] }],
        });
        if (!outPath) return;
        await apiRequest("POST", "/api/discovery/export", {
          kind,
          output_path: outPath,
          algorithm: $("d-algo").value,
          rankdir: $("d-layout").value,
          renderer: $("d-renderer").value,
        }, `Exporting ${kind.toUpperCase()}...`);
        setStatus(`Exported model to ${outPath}`);
      } catch (err) {
        alert(err.message);
      }
    });

    // Filter Stack Modal
    $("btn-filter-stack").addEventListener("click", async () => {
      try {
        const data = await apiRequest("GET", "/api/filter-stack");
        refreshFilterStackList(data.steps);
        $("dlg-stack").showModal();
      } catch (err) {
        alert(err.message);
      }
    });

    $("stack-list").addEventListener("click", (e) => {
      const item = e.target.closest("[data-stack-idx]");
      if (!item) return;
      state.selectedStackIdx = Number(item.dataset.stackIdx);
      refreshFilterStackList(state.stackSteps);
    });

    ["up", "down", "del", "clear"].forEach((act) => {
      const mapAction = { up: "move_up", down: "move_down", del: "remove", clear: "clear" };
      $(`btn-stack-${act}`).addEventListener("click", async () => {
        if (act !== "clear" && state.selectedStackIdx === null) return;
        try {
          const data = await apiRequest("POST", "/api/filter-stack/mutate", {
            action: mapAction[act],
            index: state.selectedStackIdx,
          }, "Re-applying Filter Stack...");
          refreshFilterStackList(data.steps);
          const ov = await apiRequest("GET", "/api/overview/summary");
          await applyOverviewPayload(ov);
        } catch (err) {
          alert(err.message);
        }
      });
    });

    $("btn-stack-save").addEventListener("click", async () => {
      try {
        const outPath = await window.__TAURI__.dialog.save({ defaultPath: "pebble_filter_stack.json", filters: [{ name: "JSON", extensions: ["json"] }] });
        if (!outPath) return;
        await apiRequest("POST", "/api/filter-stack/save", { output_path: outPath });
        setStatus(`Saved filter stack to ${outPath}`);
      } catch (err) {
        alert(err.message);
      }
    });

    $("btn-stack-load").addEventListener("click", async () => {
      try {
        const inPath = await window.__TAURI__.dialog.open({ filters: [{ name: "JSON", extensions: ["json"] }] });
        if (!inPath) return;
        const data = await apiRequest("POST", "/api/filter-stack/load", { input_path: inPath }, "Loading & applying Filter Stack...");
        refreshFilterStackList(data.steps);
        const ov = await apiRequest("GET", "/api/overview/summary");
        await applyOverviewPayload(ov);
      } catch (err) {
        alert(err.message);
      }
    });

    // Column Mapping Modal
    $("btn-column-map").addEventListener("click", () => {
      const cols = state.appState.columns || [];
      const mapping = state.appState.mapping || {};
      const reqHtml = cols.map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`).join("");
      const optHtml = `<option value="(none)">(none)</option>${reqHtml}`;
      $("map-col-case").innerHTML = reqHtml;
      $("map-col-act").innerHTML = reqHtml;
      $("map-col-ts").innerHTML = reqHtml;
      $("map-col-lc").innerHTML = optHtml;
      $("map-col-res").innerHTML = optHtml;
      $("map-col-case").value = mapping.case_column || cols[0] || "";
      $("map-col-act").value = mapping.activity_column || cols[0] || "";
      $("map-col-ts").value = mapping.timestamp_column || cols[0] || "";
      $("map-col-lc").value = mapping.lifecycle_column || "(none)";
      $("map-col-res").value = mapping.resource_column || "(none)";
      $("dlg-mapping").showModal();
    });

    $("btn-apply-mapping").addEventListener("click", async () => {
      try {
        const lc = $("map-col-lc").value;
        const res = $("map-col-res").value;
        const payload = await apiRequest("POST", "/api/remap", {
          case_column: $("map-col-case").value,
          activity_column: $("map-col-act").value,
          timestamp_column: $("map-col-ts").value,
          lifecycle_column: lc === "(none)" ? null : lc,
          resource_column: res === "(none)" ? null : res,
        }, "Remapping log columns...");
        $("dlg-mapping").close();
        await applyOverviewPayload(payload);
        setStatus("Applied custom column mapping.");
      } catch (err) {
        alert(err.message);
      }
    });
  }

  async function checkForUpdates() {
    try {
      const data = await apiRequest("GET", "/api/update-check");
      if (data && data.update_available && data.latest_version) {
        state.updateInfo = data;
        $("btn-update").textContent = `Update v${data.latest_version}`;
        $("btn-update").classList.remove("hidden");
      }
    } catch (_) {
      // Fail silently when offline or rate-limited.
    }
  }

  async function initApp() {
    bindAllUi();
    $("btn-import").disabled = true;
    startBusy("Starting Pebble engine...");
    $("btn-cancel").disabled = true;
    try {
      const cfg = await window.__TAURI__.core.invoke("get_backend_config");
      state.baseUrl = `http://127.0.0.1:${cfg.port}`;
      state.token = cfg.token;
      const appState = await apiRequest("GET", "/api/state");
      syncAppState(appState);

      const presetSel = $("q-preset");
      presetSel.innerHTML = (appState.presets || [])
        .map((p) => `<option value="${escapeHtml(p.label)}">${escapeHtml(p.label)}</option>`)
        .join("");

      setStatus("Ready. Import an XES or XES.GZ event log to start.");
      checkForUpdates();
    } catch (err) {
      setStatus(`Backend connection error: ${err.message || err}`);
    } finally {
      stopBusy();
      $("btn-import").disabled = false;
    }
  }

  document.addEventListener("DOMContentLoaded", initApp);
})();
