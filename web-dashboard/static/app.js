const message = document.getElementById("message");

// Everything that comes from data (file names, captions, topic names) goes through esc() before innerHTML.
function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, ch => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch]));
}

function fmtSecs(total) {
  total = Math.round(total || 0);
  if (total < 60) return `${total} s`;
  const m = Math.floor(total / 60), s = total % 60;
  if (m < 60) return `${m} min ${String(s).padStart(2, "0")} s`;
  return `${Math.floor(m / 60)} h ${String(m % 60).padStart(2, "0")} min`;
}

const PALETTE = ["#4d77ea", "#6f8df0", "#7aa0ff", "#8fc0ff", "#98b3ff", "#9edaf4", "#b8c8f5", "#c4d8ff"];
const CHART_FONT = { family: "Inter, sans-serif", color: "#5b6780", size: 11 };
const PLOT_CONFIG = { displayModeBar: false, responsive: true };
let attentionDays = "";

async function loadDashboard() {
  try {
    const response = await fetch("/api/summary?user_id=1", { cache: "no-store" });
    if (!response.ok) throw new Error("Nepodařilo se načíst přehled.");
    const data = await response.json();
    if (message.textContent === "Nepodařilo se načíst přehled.") message.textContent = "";

    document.getElementById("totalPosts").textContent = data.total_posts;
    document.getElementById("totalTopics").textContent = data.topics.length;

    const recentWindowFocus = document.getElementById("recentWindowFocus");
    const recentWindowMeta = document.getElementById("recentWindowMeta");
    const recentWindow = data.recent_window || {};
    if (recentWindowFocus) {
      if (recentWindow.dominant_topic) {
        recentWindowFocus.textContent = recentWindow.dominant_topic;
        if (recentWindowMeta) {
          recentWindowMeta.textContent = `${recentWindow.recent_total || 0} položek · ${recentWindow.window_days || 30} dní`;
        }
      } else {
        recentWindowFocus.textContent = "—";
        if (recentWindowMeta) {
          recentWindowMeta.textContent = "Bez dat";
        }
      }
    }

    if (data.last_import) {
      lastImportSummary.innerHTML = `<strong>Poslední import:</strong> ${esc(data.last_import.filename || data.last_import.source)} · ${esc(data.last_import.record_count || 0)} záznamů · ${esc(new Date(data.last_import.imported_at).toLocaleDateString("cs-CZ"))}`;
      lastImportSummary.classList.remove("muted");
    } else {
      lastImportSummary.textContent = "Poslední import: zatím žádný.";
      lastImportSummary.classList.add("muted");
    }

    const topicsChart = document.getElementById("topicsChart");
    const trendChart = document.getElementById("trendChart");
    const topics = data.topics || [];
    const recentTopics = data.recent_topics || [];
    const insights = data.insights || [];

    const insightCards = document.getElementById("insightCards");
    if (insightCards) {
      if (!insights.length) {
        insightCards.innerHTML = '<div class="insight-card"><p class="eyebrow">INSIGHT</p><strong>Žádné data</strong><p>Import dat ještě neobsahuje dostatek záznamů pro shrnutí.</p></div>';
      } else {
        insightCards.innerHTML = insights.map(item => `
          <article class="insight-card">
            <p class="eyebrow">${esc(item.title)}</p>
            <strong>${esc(item.label || "Téma")}</strong>
            <p>${esc(item.text || "")}</p>
            ${item.note ? `<p class="insight-note">${esc(item.note)}</p>` : ""}
          </article>
        `).join("");
      }
    }

    if (topics.length) {
      Plotly.purge(topicsChart);
      topicsChart.innerHTML = "";
      Plotly.newPlot(topicsChart, [{
        type: "bar",
        x: topics.map(item => item.name),
        y: topics.map(item => item.count),
        marker: {
          color: topics.map((_, index) => ["#6f8df0", "#7aa0ff", "#83b0ff", "#8fc0ff", "#95c6ff", "#98b3ff"][index % 6]),
          line: { width: 1, color: "rgba(52, 82, 168, 0.18)" },
          cornerradius: 8
        },
        hovertemplate: "%{x}: %{y} položek<extra></extra>",
        text: topics.map(item => item.count),
        textposition: "outside",
        cliponaxis: false
      }], {
        height: 280,
        margin: { l: 30, r: 18, t: 10, b: 80 },
        paper_bgcolor: "transparent",
        plot_bgcolor: "transparent",
        font: { family: "Inter, sans-serif", color: "#5b6780", size: 11 },
        xaxis: {
          showgrid: false,
          zeroline: false,
          tickfont: { size: 11 },
          tickangle: -35
        },
        yaxis: {
          showgrid: true,
          gridcolor: "#edf0f5",
          zeroline: false,
          tickfont: { size: 11 }
        },
        bargap: 0.32,
        uniformtext: { mode: "hide" }
      }, { displayModeBar: false, responsive: true, staticPlot: false });
    } else {
      Plotly.purge(topicsChart);
      topicsChart.innerHTML = '<p class="muted">Načti ukázková data a zobrazí se zde graf.</p>';
    }

    if (trendChart) {
      if (recentTopics.length) {
        Plotly.purge(trendChart);
        trendChart.innerHTML = "";
        Plotly.newPlot(trendChart, [{
          type: "bar",
          x: recentTopics.map(item => item.count),
          y: recentTopics.map(item => item.name),
          orientation: "h",
          marker: {
            color: recentTopics.map((_, index) => ["#8ba7ff", "#75b8ff", "#9edaf4", "#a7d8ff", "#c4d8ff"][index % 5]),
            line: { width: 1, color: "rgba(77, 119, 234, 0.18)" },
            cornerradius: 8
          },
          hovertemplate: "%{y}: %{x} položek<extra></extra>",
          text: recentTopics.map(item => item.count),
          textposition: "outside",
          cliponaxis: false
        }], {
          height: 280,
          margin: { l: 110, r: 18, t: 10, b: 40 },
          paper_bgcolor: "transparent",
          plot_bgcolor: "transparent",
          font: { family: "Inter, sans-serif", color: "#5b6780", size: 11 },
          xaxis: {
            showgrid: true,
            gridcolor: "#edf0f5",
            zeroline: false,
            tickfont: { size: 11 }
          },
          yaxis: {
            automargin: true,
            tickfont: { size: 11 }
          },
          bargap: 0.28,
          uniformtext: { mode: "hide" }
        }, { displayModeBar: false, responsive: true, staticPlot: false });
      } else {
        Plotly.purge(trendChart);
        trendChart.innerHTML = '<p class="muted">Žádná data za posledních 30 dní.</p>';
      }
    }

    renderHero(data);
    await loadTopicFilter();
    await loadAttention();
    await loadPosts();
  } catch (error) {
    message.textContent = error.message;
  }
}

function renderHero(data) {
  const list = document.getElementById("heroList");
  if (!list) return;
  const rows = [
    ["Záznamů", data.total_posts],
    ["Bez tématu", data.total_posts ? `${data.unassigned_posts} (${Math.round(100 * data.unassigned_posts / data.total_posts)} %)` : "—"],
    ["Poslední import", data.last_import ? new Date(data.last_import.imported_at).toLocaleDateString("cs-CZ") : "zatím žádný"],
  ];
  list.innerHTML = rows.map(([label, value]) => `<li><span>${esc(label)}</span><strong>${esc(value)}</strong></li>`).join("");
}

async function loadTopicFilter() {
  if (!topicFilter) return;
  try {
    const response = await fetch("/api/topics?user_id=1", { cache: "no-store" });
    if (!response.ok) return;
    const topics = await response.json();
    const current = topicFilter.value;
    topicFilter.innerHTML = '<option value="">Všechna témata</option>' +
      topics.filter(t => t.count > 0).map(t => `<option value="${esc(t.name)}">${esc(t.name)} (${t.count})</option>`).join("") +
      '<option value="Neurčeno">Neurčeno</option>';
    topicFilter.value = [...topicFilter.options].some(o => o.value === current) ? current : "";
  } catch (error) { /* the filter simply stays as it was */ }
}

function statCard(label, value, sub) {
  return `<div class="a-stat"><span>${esc(label)}</span><strong>${esc(value)}</strong>${sub ? `<em>${esc(sub)}</em>` : ""}</div>`;
}

async function loadAttention() {
  const section = document.getElementById("attentionSection");
  if (!section) return;
  try {
    const query = new URLSearchParams({ user_id: "1" });
    if (attentionDays) query.append("days", attentionDays);
    const response = await fetch(`/api/analytics?${query}`, { cache: "no-store" });
    if (!response.ok) throw new Error();
    const a = await response.json();
    if (!a.available) {
      // Demo data and plain Instagram exports have no watch time: show the section only for app exports.
      const hasAnyApp = attentionDays !== "";
      section.classList.toggle("hidden", !hasAnyApp);
      if (hasAnyApp) {
        document.getElementById("attentionStats").innerHTML = '<p class="muted">V tomto období nejsou žádné Reels.</p>';
      }
      return;
    }
    section.classList.remove("hidden");

    document.getElementById("attentionStats").innerHTML = [
      statCard("Celkový čas", a.total_label, `${a.total_reels} Reels`),
      statCard("Průměr na Reel", `${a.avg_seconds} s`, `medián ${a.median_seconds} s`),
      statCard("Rychle přeskočeno", `${a.skim_pct} %`, `${a.skim_count} Reels do 4 s`),
      statCard("Opravdu sledováno", `${a.engaged_pct} %`, `${a.engaged_count} Reels od 10 s`),
    ].join("");

    const topics = a.topics.slice(0, 10);
    const topicChart = document.getElementById("topicTimeChart");
    Plotly.purge(topicChart);
    Plotly.newPlot(topicChart, [{
      type: "bar", orientation: "h",
      x: topics.map(t => t.seconds).reverse(), y: topics.map(t => t.name).reverse(),
      customdata: topics.map(t => [fmtSecs(t.seconds), t.count, t.share_pct]).reverse(),
      marker: { color: topics.map(t => t.name === "Neurčeno" ? "#cfd6e6" : "#6f8df0").reverse() },
      hovertemplate: "%{y}<br>%{customdata[0]} · %{customdata[1]} Reels · %{customdata[2]} %<extra></extra>",
    }], {
      height: 300, margin: { l: 100, r: 18, t: 6, b: 34 }, paper_bgcolor: "transparent", plot_bgcolor: "transparent",
      font: CHART_FONT, xaxis: { title: { text: "sekund", font: { size: 11 } }, gridcolor: "#edf0f5", zeroline: false },
      yaxis: { automargin: true }, bargap: 0.3,
    }, PLOT_CONFIG);

    const hourChart = document.getElementById("hourChart");
    Plotly.purge(hourChart);
    Plotly.newPlot(hourChart, [{
      type: "bar", x: a.hours.map(h => h.hour), y: a.hours.map(h => h.seconds),
      marker: { color: "#6f8df0" },
      hovertemplate: "%{x}:00 · %{y} s<extra></extra>",
    }], {
      height: 300, margin: { l: 40, r: 12, t: 6, b: 34 }, paper_bgcolor: "transparent", plot_bgcolor: "transparent",
      font: CHART_FONT, xaxis: { dtick: 3, title: { text: "hodina dne", font: { size: 11 } } },
      yaxis: { gridcolor: "#edf0f5", zeroline: false, title: { text: "sekund", font: { size: 11 } } }, bargap: 0.2,
    }, PLOT_CONFIG);

    document.getElementById("creatorList").innerHTML = a.creators.length
      ? a.creators.map(c => `<li><span>${esc(c.author)}</span><strong>${esc(fmtSecs(c.seconds))}</strong><em>${c.reels}×</em></li>`).join("")
      : '<li class="muted">Žádní tvůrci.</li>';

    document.getElementById("hashtagList").innerHTML = a.hashtags.length
      ? a.hashtags.map(t => `<span class="tag" title="${esc(fmtSecs(t.seconds))}">#${esc(t.tag)} <b>${t.count}</b></span>`).join("")
      : '<p class="muted">Žádné hashtagy.</p>';

    const weeklyChart = document.getElementById("weeklyChart");
    Plotly.purge(weeklyChart);
    if (a.weekly.length > 1) {
      weeklyChart.classList.remove("hidden");
      Plotly.newPlot(weeklyChart, a.weekly_topics.map((name, i) => ({
        type: "bar", name, x: a.weekly.map(w => w.week), y: a.weekly.map(w => w.topics[name] || 0),
        marker: { color: name === "Neurčeno" ? "#cfd6e6" : PALETTE[i % PALETTE.length] },
        hovertemplate: `${esc(name)}: %{y} s<extra></extra>`,
      })), {
        barmode: "stack", height: 260, margin: { l: 40, r: 12, t: 6, b: 40 }, paper_bgcolor: "transparent",
        plot_bgcolor: "transparent", font: CHART_FONT, legend: { orientation: "h", y: -0.25 },
        yaxis: { gridcolor: "#edf0f5", zeroline: false, title: { text: "sekund", font: { size: 11 } } },
        xaxis: { type: "category", title: { text: "týden (začátek)", font: { size: 11 } } },
      }, PLOT_CONFIG);
    } else {
      weeklyChart.innerHTML = '<p class="muted">Týdenní vývoj se zobrazí, až budou data z více než jednoho týdne.</p>';
    }

    const cards = items => items.map(item => `
      <article class="insight-card">
        <p class="eyebrow">${esc(item.title)}</p>
        <strong>${esc(item.value || item.label || "")}</strong>
        <p>${esc(item.text || "")}</p>
        ${item.note ? `<p class="insight-note">${esc(item.note)}</p>` : ""}
      </article>`).join("");
    document.getElementById("factCards").innerHTML = cards(a.facts);
    document.getElementById("interpretationCards").innerHTML = a.interpretations.length
      ? cards(a.interpretations) : '<p class="muted">Zatím není z čeho vykládat.</p>';
  } catch (error) {
    section.classList.add("hidden");
  }
}

document.querySelectorAll(".seg-btn").forEach(button => {
  button.addEventListener("click", async () => {
    document.querySelectorAll(".seg-btn").forEach(b => b.classList.toggle("active", b === button));
    attentionDays = button.dataset.days || "";
    await loadAttention();
  });
});

async function loadPosts() {
  if (!topicFilter || !mediaFilter) return;

  const topic = topicFilter.value || "";
  const mediaType = mediaFilter.value || "";
  const query = new URLSearchParams({ user_id: "1" });

  if (topic) query.append("topic", topic);
  if (mediaType) query.append("media_type", mediaType);

  try {
    const postsResponse = await fetch(`/api/posts?${query.toString()}`, { cache: "no-store" });
    if (!postsResponse.ok) throw new Error("Nepodařilo se načíst filtrovaná data.");

    const posts = await postsResponse.json();
    const activityList = document.getElementById("activityList");
    activityList.innerHTML = "";

    if (!posts.length) {
      activityList.innerHTML = '<p class="muted">Zatím tu nejsou žádná data pro zvolený filtr.</p>';
      return;
    }

    posts.forEach(post => {
      const item = document.createElement("div");
      item.className = "activity-item";
      item.tabIndex = 0;
      item.dataset.postId = post.id;

      const title = document.createElement("strong");
      title.textContent = post.text || (post.author ? "Bez popisu" : "Bez textového popisu");

      const meta = document.createElement("div");
      meta.className = "item-meta";

      const media = document.createElement("span");
      media.textContent = post.author ? `@${post.author}` : `${post.media_type || "unknown"}`;

      const date = document.createElement("span");
      date.textContent = post.created_at ? new Date(post.created_at).toLocaleDateString("cs-CZ") : "Datum neznámé";

      meta.append(media, date);
      if (post.watch_seconds) {
        const dur = document.createElement("span");
        dur.textContent = `${post.watch_seconds} s`;
        meta.append(dur);
      }

      if (Array.isArray(post.categories) && post.categories.length) {
        post.categories.slice(0, 3).forEach(category => {
          const badge = document.createElement("span");
          badge.className = "item-category";
          badge.textContent = category;
          meta.append(badge);
        });
      }

      item.append(title, meta);
      item.addEventListener("click", () => openPostDetail(post));
      item.addEventListener("keydown", (event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          openPostDetail(post);
        }
      });
      activityList.append(item);
    });
  } catch (error) {
    const activityList = document.getElementById("activityList");
    if (activityList) {
      activityList.innerHTML = '<p class="muted">Filtr nelze načíst. Zkuste stránku obnovit.</p>';
    }
  }
}

document.getElementById("loadDemo").addEventListener("click", async () => {
  message.textContent = "Načítám ukázková data…";
  try {
    const response = await fetch("/api/demo-data?user_id=1", { method: "POST" });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Import se nezdařil.");
    message.textContent = result.message;
    await loadDashboard();
  } catch (error) {
    message.textContent = error.message;
  }
});

const importForm = document.getElementById("instagramImportForm");
const importFile = document.getElementById("instagramFile");
const filePickerLabel = document.getElementById("filePickerLabel");
const selectedFileInfo = document.getElementById("selectedFileInfo");
const importPreview = document.getElementById("importPreview");
const consentCheckbox = document.getElementById("consentCheckbox");
const importMessage = document.getElementById("importMessage");
const importHistory = document.getElementById("importHistory");
const lastImportSummary = document.getElementById("lastImportSummary");
const topicFilter = document.getElementById("topicFilter");
const mediaFilter = document.getElementById("mediaFilter");
const previewImportButton = document.getElementById("previewImport");
const submitInstagramImportButton = document.getElementById("submitInstagramImport");

function resetSelectedFileState() {
  filePickerLabel.textContent = "Vyber soubor JSON";
  selectedFileInfo.textContent = "Žádný soubor zatím nevybrán.";
  selectedFileInfo.classList.remove("has-file");
  if (importPreview) {
    importPreview.innerHTML = '<p class="muted">Zatím není zkontrolován žádný export.</p>';
    importPreview.classList.remove("hidden");
  }
  importFile.value = "";
  consentCheckbox.checked = false;
}

importFile.addEventListener("change", () => {
  const file = importFile.files[0];

  if (!file) {
    filePickerLabel.textContent = "Vyber soubor JSON";
    selectedFileInfo.textContent = "Žádný soubor zatím nevybrán.";
    selectedFileInfo.classList.remove("has-file");
    if (importPreview) {
      importPreview.innerHTML = '<p class="muted">Zatím není zkontrolován žádný export.</p>';
      importPreview.classList.remove("hidden");
    }
    return;
  }

  const sizeMb = (file.size / 1024 / 1024).toFixed(2);
  const fileType = file.type || "application/json";
  const shortType = fileType === "application/json" ? "JSON" : fileType;

  filePickerLabel.textContent = file.name;
  selectedFileInfo.textContent = `Vybraný soubor: ${file.name} · ${sizeMb} MB · ${shortType}`;
  selectedFileInfo.classList.add("has-file");
  renderImportPreview([]);
  setImportMessage(`Vybraný soubor: ${file.name} (${sizeMb} MB). Nyní můžete potvrdit souhlas a zkontrolovat export nebo jej načíst.`, "success");
});

function setImportMessage(text, type = "") {
  importMessage.textContent = text;
  importMessage.className = "import-message";
  if (type) importMessage.classList.add(type);
}

function renderImportPreview(previewItems, previewRemaining = 0) {
  if (!importPreview) return;

  if (!Array.isArray(previewItems) || !previewItems.length) {
    importPreview.innerHTML = '<p class="muted">Zde se zobrazí náhled textů z exportu po validaci.</p>';
    importPreview.classList.remove("hidden");
    return;
  }

  const visibleItems = previewItems.slice(0, 10);
  const extraItems = Math.max(0, previewRemaining || Math.max(0, previewItems.length - visibleItems.length));
  importPreview.replaceChildren();

  const heading = document.createElement("strong");
  heading.textContent = "Náhled dat:";
  const list = document.createElement("ul");

  visibleItems.forEach(item => {
    const row = document.createElement("li");
    const caption = document.createElement("span");
    const topics = document.createElement("strong");
    const captionText = typeof item === "string" ? item : item.caption;
    const topicNames = Array.isArray(item.topics) ? item.topics : [];

    caption.textContent = captionText || "Bez popisku";
    topics.textContent = topicNames.length ? `Téma: ${topicNames.join(", ")}` : "Téma: Neurčeno";
    row.append(caption, document.createElement("br"), topics);
    list.append(row);
  });

  if (extraItems > 0) {
    const extraRow = document.createElement("li");
    extraRow.textContent = `+${extraItems} dalších`;
    list.append(extraRow);
  }

  importPreview.append(heading, list);
  importPreview.classList.remove("hidden");
}

function preserveScrollPosition(callback) {
  const currentScrollY = window.scrollY;
  const currentScrollX = window.scrollX;

  return Promise.resolve(callback()).then(() => {
    window.scrollTo({
      top: currentScrollY,
      left: currentScrollX,
      behavior: "auto"
    });
  });
}

async function previewInstagramExport() {
  const file = importFile.files[0];

  if (!file) {
    setImportMessage("Vyber nejdřív soubor JSON s exportem z Instagramu.", "error");
    return;
  }

  if (!consentCheckbox.checked) {
    setImportMessage("Pro zkontrolování exportu je potřeba potvrdit souhlas s importem pouze vašich vlastních dat.", "error");
    return;
  }

  if (!file.name.toLowerCase().endsWith(".json") && file.type !== "application/json") {
    setImportMessage("Soubor musí být ve formátu JSON.", "error");
    return;
  }

  try {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("consent", String(consentCheckbox.checked));
    formData.append("user_id", "1");

    const response = await fetch("/api/import/instagram/preview", {
      method: "POST",
      body: formData,
    });

    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Validace exportu se nezdařila.");

    const scrollY = window.scrollY;
    const scrollX = window.scrollX;
    renderImportPreview(result.preview || [], result.preview_remaining || 0);
    window.scrollTo({ top: scrollY, left: scrollX, behavior: "auto" });
    setImportMessage(
      `Soubor ${result.filename} je validní. Nalezeno ${result.record_count} záznamů pro analýzu.`,
      "success"
    );
  } catch (error) {
    renderImportPreview([]);
    setImportMessage(error.message || "Soubor nebylo možné zkontrolovat.", "error");
  }
}

async function loadImportHistory() {
  try {
    const response = await fetch("/api/imports?user_id=1", { cache: "no-store" });
    if (!response.ok) throw new Error("Nepodařilo se načíst historii importů.");
    const imports = await response.json();

    if (!imports.length) {
      importHistory.innerHTML = '<p class="muted">Zatím nebyl proveden žádný import.</p>';
      return;
    }

    const deduplicated = new Map();
    imports.forEach(item => {
      const key = item.filename || item.source || "unknown";
      deduplicated.set(key, item);
    });

    importHistory.innerHTML = "";
    Array.from(deduplicated.values()).slice(0, 5).forEach(item => {
      const row = document.createElement("div");
      row.className = "history-item";
      const label = document.createElement("strong");
      label.textContent = item.filename || item.source;
      const meta = document.createElement("span");
      meta.textContent = `${item.status} · ${item.record_count || 0} záznamů · ${new Date(item.imported_at).toLocaleDateString("cs-CZ")}`;
      row.append(label, meta);
      importHistory.append(row);
    });
  } catch (error) {
    importHistory.innerHTML = '<p class="muted">Historie importů není dostupná.</p>';
  }
}

if (previewImportButton) {
  previewImportButton.addEventListener("click", previewInstagramExport);
}

async function uploadInstagramExport() {
  const file = importFile.files[0];

  if (!file) {
    setImportMessage("Vyber nejdřív soubor JSON s exportem z Instagramu.", "error");
    return;
  }

  if (!consentCheckbox.checked) {
    setImportMessage("Pro pokračování je potřeba potvrdit souhlas s importem pouze vašich vlastních dat.", "error");
    return;
  }

  if (!file.name.toLowerCase().endsWith(".json") && file.type !== "application/json") {
    setImportMessage("Soubor musí být ve formátu JSON.", "error");
    return;
  }

  try {
    const formData = new FormData();
    formData.append("file", file);
    formData.append("consent", String(consentCheckbox.checked));
    formData.append("user_id", "1");

    const response = await fetch("/api/import/instagram", {
      method: "POST",
      body: formData,
    });

    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Import se nezdařil.");

    const sizeLabel = (file.size / 1024 / 1024).toFixed(2);
    const scrollY = window.scrollY;
    const scrollX = window.scrollX;
    setImportMessage(
      `Soubor ${result.filename} načten: ${result.created} nových, ${result.updated} aktualizovaných záznamů (${sizeLabel} MB).` +
        (result.truncated ? " Soubor byl větší než limit, importovány byly nejnovější záznamy." : ""),
      "success"
    );
    await loadDashboard();
    await loadImportHistory();
    if (topicFilter) topicFilter.value = "";
    if (mediaFilter) mediaFilter.value = "";
    resetSelectedFileState();
    window.scrollTo({ top: scrollY, left: scrollX, behavior: "auto" });
  } catch (error) {
    setImportMessage(error.message || "Soubor nebylo možné zpracovat. Zkontrolujte export a souhlas.", "error");
  }
}

if (submitInstagramImportButton) {
  submitInstagramImportButton.addEventListener("click", async () => {
    await uploadInstagramExport();
  });
}

importForm.addEventListener("submit", async (event) => {
  event.preventDefault();
  await uploadInstagramExport();
});

const detailModal = document.getElementById("detailModal");
const detailTitle = document.getElementById("detailTitle");
const detailContent = document.getElementById("detailContent");

function openPostDetail(post) {
  if (!detailModal || !detailTitle || !detailContent) return;

  const categories = Array.isArray(post.categories) && post.categories.length
    ? post.categories.map(category => `<span class="modal-badge">${esc(category)}</span>`).join("")
    : '<span class="modal-badge muted-badge">Bez tématu</span>';
  const tags = Array.isArray(post.hashtags) && post.hashtags.length
    ? post.hashtags.map(tag => `<span class="modal-badge muted-badge">#${esc(tag)}</span>`).join("") : "";
  const block = (label, value) => `<div class="detail-block"><strong>${esc(label)}</strong><p>${esc(value)}</p></div>`;

  detailTitle.textContent = post.author ? `@${post.author}` : (post.text ? post.text.slice(0, 60) : "Detail položky");
  detailContent.innerHTML = `
    ${block("Text", post.text || "Bez textového popisu")}
    <div class="detail-grid">
      ${block("Médium", post.media_type || "unknown")}
      ${block("Datum", post.created_at ? new Date(post.created_at).toLocaleString("cs-CZ") : "Datum neznámé")}
      ${post.watch_seconds ? block("Sledováno", fmtSecs(post.watch_seconds) + (post.visits > 1 ? ` · ${post.visits}× zhlédnuto` : "")) : ""}
      ${post.audio ? block("Zvuk", post.audio) : ""}
    </div>
    <div class="detail-block">
      <strong>Témata</strong>
      <div class="detail-badges">${categories}</div>
    </div>
    ${tags ? `<div class="detail-block"><strong>Hashtagy</strong><div class="detail-badges">${tags}</div></div>` : ""}
  `;

  detailModal.classList.remove("hidden");
  detailModal.setAttribute("aria-hidden", "false");
}

function closePostDetail() {
  if (!detailModal) return;
  detailModal.classList.add("hidden");
  detailModal.setAttribute("aria-hidden", "true");
}

if (detailModal) {
  detailModal.addEventListener("click", (event) => {
    if (event.target && event.target.dataset.close === "true") {
      closePostDetail();
    }
  });

  const closeButton = detailModal.querySelector(".modal-close");
  if (closeButton) {
    closeButton.addEventListener("click", closePostDetail);
  }

  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && !detailModal.classList.contains("hidden")) {
      closePostDetail();
    }
  });
}

const clearImportsButton = document.getElementById("clearImports");

clearImportsButton.addEventListener("click", async () => {
  try {
    const response = await fetch("/api/imports?user_id=1", { method: "DELETE" });
    const result = await response.json();
    if (!response.ok) throw new Error(result.detail || "Vymazání dat se nezdařilo.");

    const scrollY = window.scrollY;
    const scrollX = window.scrollX;
    setImportMessage(result.message, "success");
    await loadDashboard();
    await loadImportHistory();
    window.scrollTo({ top: scrollY, left: scrollX, behavior: "auto" });
  } catch (error) {
    setImportMessage(error.message || "Nepodařilo se vymazat data.", "error");
  }
});

if (topicFilter && mediaFilter) {
  topicFilter.addEventListener("change", () => loadPosts());
  mediaFilter.addEventListener("change", () => loadPosts());
}

function initDashboard() {
  loadDashboard();
  loadImportHistory();
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", initDashboard);
} else {
  initDashboard();
}
