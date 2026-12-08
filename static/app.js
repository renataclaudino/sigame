// SIGAME Frontend — Vanilla ES Modules + Leaflet + Web Notifications + Geolocation (multiusuário)

const TOKEN_KEY = "sigame_token";

function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

const state = {
  profile: null,
  campus: null,
  subjects: [],
  overallAverage: null,
  curriculum: [],
  notifications: null,
  attendanceLogs: [],
  map: null,
  campusCircle: null,
  userMarker: null,
};

function escapeHtml(value) {
  if (value === null || value === undefined) return "";
  return String(value)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function showToast(message, type = "info") {
  const container = document.getElementById("toast-container");
  const colors = {
    success: "bg-emerald-700 text-white border-emerald-800",
    error: "bg-red-700 text-white border-red-800",
    warning: "bg-amber-500 text-slate-950 border-amber-600",
    info: "bg-slate-900 text-white border-slate-800",
  };
  const toast = document.createElement("div");
  toast.className = `px-4 py-3 rounded-xl border shadow-lg text-sm font-medium transition ${colors[type] || colors.info}`;
  toast.textContent = message;
  container.appendChild(toast);
  setTimeout(() => toast.remove(), 4500);
}

async function api(url, options = {}) {
  const token = getToken();
  const res = await fetch(url, {
    ...options,
    headers: {
      "Content-Type": "application/json",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...(options.headers || {}),
    },
  });
  const contentType = res.headers.get("content-type") || "";
  const data = contentType.includes("application/json") ? await res.json() : await res.text();
  if (res.status === 401 && !url.startsWith("/api/auth/")) {
    showAuthScreen();
  }
  if (!res.ok) {
    let msg = typeof data === "object" && data.detail ? data.detail : "Erro na requisição";
    if (Array.isArray(msg)) msg = msg.map((d) => d.msg).join("; ");
    throw new Error(typeof msg === "string" ? msg : JSON.stringify(msg));
  }
  return data;
}

function showAuthScreen() {
  setToken(null);
  document.body.classList.add("logged-out");
}

function showAppShell() {
  document.body.classList.remove("logged-out");
}

function formatNumber(val) {
  if (val === null || val === undefined || Number.isNaN(val)) return "--";
  return Number(val).toFixed(2).replace(".", ",");
}

function formatDaysBadge(daysUntil, completed) {
  if (completed) {
    return `<span class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-emerald-100 text-emerald-800">Concluída</span>`;
  }
  if (daysUntil < 0) {
    return `<span class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-red-100 text-red-800">Atrasada (${Math.abs(daysUntil)}d)</span>`;
  }
  if (daysUntil === 0) {
    return `<span class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-red-600 text-white">HOJE</span>`;
  }
  if (daysUntil === 1) {
    return `<span class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-500 text-slate-950">AMANHÃ</span>`;
  }
  if (daysUntil <= 3) {
    return `<span class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-amber-100 text-amber-900">Em ${daysUntil} dias (Alerta 3d)</span>`;
  }
  if (daysUntil <= 7) {
    return `<span class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-sky-100 text-sky-900">Em ${daysUntil} dias (Semanal)</span>`;
  }
  return `<span class="px-2 py-0.5 rounded-full text-[11px] font-semibold bg-slate-100 text-slate-700">Em ${daysUntil} dias</span>`;
}

function statusColors(status) {
  switch (status) {
    case "aprovado":
    case "garantido":
      return "bg-emerald-50 border-emerald-200 text-emerald-900";
    case "em_andamento":
      return "bg-sky-50 border-sky-200 text-sky-900";
    case "risco":
    case "exame":
      return "bg-red-50 border-red-200 text-red-900";
    default:
      return "bg-slate-50 border-slate-200 text-slate-700";
  }
}

async function loadAllData() {
  const [campus, profile, subjectsRes, curriculumRes, notifications, attendanceRes] =
    await Promise.all([
      api("/api/campus"),
      api("/api/profile"),
      api("/api/subjects"),
      api("/api/curriculum"),
      api("/api/notifications"),
      api("/api/attendance"),
    ]);

  state.campus = campus;
  state.profile = profile;
  state.subjects = subjectsRes.subjects;
  state.overallAverage = subjectsRes.overall_average;
  state.curriculum = curriculumRes.subjects;
  state.notifications = notifications;
  state.attendanceLogs = attendanceRes.logs;

  renderHeaderAndKpis();
  renderProfileForm();
  renderSubjects();
  renderGpsControls();
  renderAttendanceHistory();
  renderAlertsTab();
  renderCurriculumCatalog();
  maybeTriggerBrowserNotifications();
}

function renderHeaderAndKpis() {
  const p = state.profile;
  const emailParts = [];
  if (p.personal_email) emailParts.push(`Pessoal: ${p.personal_email}`);
  if (p.institutional_email) emailParts.push(`Institucional: ${p.institutional_email}`);

  const badge = document.getElementById("header-emails-badge");
  badge.textContent = emailParts.length > 0 ? emailParts.join(" | ") : "E-mails não vinculados";
  document.getElementById("header-user-badge").textContent = `Olá, ${p.student_name.split(" ")[0]}`;
  document.getElementById("link-ics").href = `/api/calendar.ics?token=${encodeURIComponent(getToken() || "")}`;

  document.getElementById("kpi-overall-avg").textContent = formatNumber(state.overallAverage);
  document.getElementById("kpi-subjects-count").textContent = String(state.subjects.length);
  document.getElementById("kpi-semester-label").textContent = `Semestre atual: ${p.current_semester}º (${p.shift})`;
  document.getElementById("kpi-radius-label").textContent = `Raio de validação: ${p.campus_radius_meters}m`;

  const modeLabels = {
    "3_days": "3 dias antes",
    weekly: "Resumo semanal",
    both: "Semanal + 3 dias antes",
  };
  const alertsCount = state.notifications?.counts?.active_alerts || 0;
  document.getElementById("kpi-alerts-count").textContent = String(alertsCount);
  document.getElementById("kpi-alerts-mode").textContent = `Modo: ${modeLabels[p.notification_mode] || p.notification_mode}`;

  const navBadge = document.getElementById("alerts-badge");
  if (alertsCount > 0) {
    navBadge.textContent = String(alertsCount);
    navBadge.classList.remove("hidden");
  } else {
    navBadge.classList.add("hidden");
  }

  document.getElementById("sync-semester-select").value = String(p.current_semester || 1);
}

function renderProfileForm() {
  const form = document.getElementById("profile-form");
  const p = state.profile;
  form.elements.student_name.value = p.student_name || "";
  form.elements.ra.value = p.ra || "";
  form.elements.personal_email.value = p.personal_email || "";
  form.elements.institutional_email.value = p.institutional_email || "";
  form.elements.shift.value = p.shift || "Noturno";
  form.elements.current_semester.value = String(p.current_semester || 1);
  form.elements.notification_mode.value = p.notification_mode || "both";
  form.elements.weekly_day.value = p.weekly_day || "domingo";
  form.elements.campus_radius_meters.value = String(p.campus_radius_meters || 300);
  form.elements.notify_personal_email.checked = Boolean(p.notify_personal_email);
  form.elements.notify_institutional_email.checked = Boolean(p.notify_institutional_email);

  const hint = document.getElementById("institutional-domain-hint");
  if (p.institutional_email) {
    hint.textContent = p.institutional_domain_ok
      ? "Domínio institucional FATEC/CPS reconhecido e vinculado."
      : "E-mail institucional salvo (domínio personalizado).";
  } else {
    hint.textContent = "Sugestão: utilize seu endereço @fatec.sp.gov.br ou @cps.sp.gov.br.";
  }
}

function renderSubjects() {
  const container = document.getElementById("subjects-list");
  const filterSem = document.getElementById("filter-semester-select").value;
  const list =
    filterSem === "all"
      ? state.subjects
      : state.subjects.filter((s) => String(s.semester) === filterSem);

  if (list.length === 0) {
    container.innerHTML = `
      <div class="bg-white rounded-xl border border-dashed border-slate-300 p-8 text-center space-y-3">
        <p class="text-base font-semibold text-slate-800">Nenhuma matéria carregada ainda.</p>
        <p class="text-sm text-slate-600">
          Clique em <strong>"Puxar Matérias do Semestre"</strong> acima para carregar automaticamente as disciplinas de ADS da FATEC Franca.
        </p>
      </div>
    `;
    return;
  }

  container.innerHTML = list
    .map((subj) => {
      const gs = subj.grade_summary;
      const att = subj.attendance;
      const freqBadgeClass =
        att.frequency_status === "reprovado_falta"
          ? "bg-red-100 text-red-800"
          : att.frequency_status === "alerta"
            ? "bg-amber-100 text-amber-900"
            : "bg-emerald-100 text-emerald-800";

      const assessmentsHtml =
        subj.assessments.length === 0
          ? `<p class="text-xs text-slate-500 italic">Nenhuma prova ou atividade marcada para esta matéria.</p>`
          : subj.assessments
              .map(
                (a) => `
          <div class="flex flex-wrap items-center justify-between gap-2 bg-slate-50 border border-slate-200 rounded-lg px-3 py-2">
            <div class="flex items-center gap-2.5">
              <input type="checkbox" class="assessment-toggle rounded border-slate-300" data-id="${a.id}" ${a.completed ? "checked" : ""} />
              <div class="${a.completed ? "line-through text-slate-400" : "text-slate-800"}">
                <span class="text-[11px] font-bold uppercase px-1.5 py-0.5 rounded bg-slate-200 text-slate-700 mr-1">${escapeHtml(a.kind)}</span>
                <span class="text-sm font-medium">${escapeHtml(a.title)}</span>
                <span class="text-xs text-slate-500 ml-2">${escapeHtml(a.due_date)}${a.due_time ? " às " + escapeHtml(a.due_time) : ""}</span>
                <div class="text-[11px] text-slate-400 mt-0.5">Adicionado por ${a.is_owner ? "você" : escapeHtml(a.created_by_name)}${a.notes ? " • " + escapeHtml(a.notes) : ""}</div>
              </div>
            </div>
            <div class="flex items-center gap-2">
              ${formatDaysBadge(a.days_until, a.completed)}
              ${a.is_owner ? `<button type="button" class="assessment-delete text-xs text-red-600 hover:text-red-800 font-medium" data-id="${a.id}">Excluir</button>` : ""}
            </div>
          </div>
        `
              )
              .join("");

      return `
      <article class="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden" data-subject-id="${subj.id}">
        <!-- Cabeçalho da Matéria -->
        <div class="bg-slate-900 text-white px-5 py-3.5 flex flex-wrap items-center justify-between gap-3">
          <div>
            <div class="flex items-center gap-2 flex-wrap">
              <span class="text-xs font-bold px-2 py-0.5 rounded bg-red-700 text-white">${escapeHtml(subj.code)}</span>
              <h3 class="text-base font-bold">${escapeHtml(subj.name)}</h3>
              <span class="text-xs text-slate-300">• ${subj.semester}º Semestre (${subj.hours}h)</span>
            </div>
            ${subj.professor ? `<p class="text-xs text-slate-300 mt-0.5">Prof.: ${escapeHtml(subj.professor)}</p>` : ""}
            <p class="text-xs text-slate-400 mt-0.5" title="${escapeHtml(subj.classmates.join(", "))}">
              Turma: ${subj.classmates_count} aluno(s) nessa matéria — ${escapeHtml(subj.classmates.slice(0, 4).join(", "))}${subj.classmates_count > 4 ? "..." : ""}
            </p>
          </div>
          <div class="flex items-center gap-2 flex-wrap">
            <span class="text-xs font-semibold px-2.5 py-1 rounded-full ${freqBadgeClass}">
              Freq. Proj.: ${att.projected_frequency_percent}% • Faltas: ${att.absences_count}/${subj.max_absences} (Presenças GPS: ${att.gps_verified_count})
            </span>
            <button type="button" class="btn-quick-gps text-xs font-semibold px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white" data-id="${subj.id}">
              Confirmar Presença GPS
            </button>
            <button type="button" class="btn-quick-absence text-xs font-semibold px-3 py-1.5 rounded-lg bg-slate-700 hover:bg-slate-600 text-white" data-id="${subj.id}">
              +1 Falta
            </button>
            <button type="button" class="btn-delete-subject text-xs px-2.5 py-1.5 rounded-lg bg-red-950/60 hover:bg-red-800 text-red-200" data-id="${subj.id}">
              Sair da matéria
            </button>
          </div>
        </div>

        <div class="p-5 grid grid-cols-1 lg:grid-cols-12 gap-6">
          <!-- Coluna Notas e Cálculo -->
          <div class="lg:col-span-7 space-y-4">
            <div class="rounded-xl border p-3.5 ${statusColors(gs.status)}">
              <div class="flex flex-wrap items-center justify-between gap-2">
                <span class="text-xs font-bold uppercase tracking-wide">Previsão & Média (Meta ${Number(subj.target_average).toFixed(1)})</span>
                <span class="text-sm font-bold">
                  Média Atual: ${formatNumber(gs.current_average)}
                  ${gs.needed_grade !== null && gs.target_bimestre ? ` • Precisa no ${gs.target_bimestre}º Bim.: ${formatNumber(gs.needed_grade)}` : ""}
                </span>
              </div>
              <p class="text-sm font-semibold mt-1">${escapeHtml(gs.message)}</p>
            </div>

            <form class="grades-form space-y-3" data-id="${subj.id}">
              <div class="grid grid-cols-2 sm:grid-cols-4 gap-3">
                <div>
                  <label class="block text-xs font-semibold text-slate-600 mb-1">Nota 1º Bimestre (B1)</label>
                  <input name="grade_b1" type="number" step="0.01" min="0" max="10" value="${subj.grade_b1 ?? ""}" placeholder="0 a 10" class="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" />
                </div>
                <div>
                  <label class="block text-xs font-semibold text-slate-600 mb-1">Nota 2º Bimestre (B2)</label>
                  <input name="grade_b2" type="number" step="0.01" min="0" max="10" value="${subj.grade_b2 ?? ""}" placeholder="0 a 10" class="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" />
                </div>
                <div>
                  <label class="block text-xs font-semibold text-slate-600 mb-1">Peso B1 / Peso B2</label>
                  <div class="flex gap-1">
                    <input name="weight_b1" type="number" step="0.1" min="0.1" max="100" value="${subj.weight_b1}" title="Peso 1º Bimestre" class="w-1/2 rounded-lg border border-slate-300 px-2 py-1.5 text-sm" />
                    <input name="weight_b2" type="number" step="0.1" min="0.1" max="100" value="${subj.weight_b2}" title="Peso 2º Bimestre" class="w-1/2 rounded-lg border border-slate-300 px-2 py-1.5 text-sm" />
                  </div>
                </div>
                <div>
                  <label class="block text-xs font-semibold text-slate-600 mb-1">Meta Média</label>
                  <input name="target_average" type="number" step="0.1" min="1" max="10" value="${subj.target_average}" class="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" />
                </div>
              </div>

              <div class="grid grid-cols-1 sm:grid-cols-3 gap-3">
                <div>
                  <label class="block text-xs font-semibold text-slate-600 mb-1">Ponto por Presença (+)</label>
                  <input name="attendance_bonus" type="number" step="0.1" min="0" max="5" value="${subj.attendance_bonus}" class="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" />
                </div>
                <div>
                  <label class="block text-xs font-semibold text-slate-600 mb-1">Outros Pontos Extras</label>
                  <input name="other_bonus" type="number" step="0.1" min="-5" max="5" value="${subj.other_bonus}" class="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" />
                </div>
                <div>
                  <label class="block text-xs font-semibold text-slate-600 mb-1">Professor(a)</label>
                  <input name="professor" value="${escapeHtml(subj.professor)}" placeholder="Opcional" class="w-full rounded-lg border border-slate-300 px-2.5 py-1.5 text-sm" />
                </div>
              </div>

              <div>
                <label class="block text-xs font-semibold text-slate-600 mb-1">
                  Campo Aberto — Observações para Cálculo da Nota (ex: ponto por presença, trabalho extra, regra do professor)
                </label>
                <textarea name="grade_notes" rows="2" placeholder="Ex: +0,5 ponto por presença acima de 90%; trabalho em grupo vale 20% da nota do B2..." class="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm">${escapeHtml(subj.grade_notes)}</textarea>
              </div>

              <div class="flex justify-end">
                <button type="submit" class="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-semibold">
                  Salvar Notas e Recalcular
                </button>
              </div>
            </form>
          </div>

          <!-- Coluna Datas de Entrega de Atividades e Provas -->
          <div class="lg:col-span-5 border-t lg:border-t-0 lg:border-l border-slate-200 pt-4 lg:pt-0 lg:pl-5 space-y-3">
            <h4 class="text-xs font-bold uppercase text-slate-700">Datas de Provas e Entregas (compartilhadas com a turma)</h4>
            <div class="space-y-2 max-h-56 overflow-y-auto pr-1">
              ${assessmentsHtml}
            </div>

            <form class="add-assessment-form bg-slate-50 border border-slate-200 rounded-xl p-3 space-y-2" data-subject-id="${subj.id}">
              <p class="text-xs font-semibold text-slate-700">+ Marcar nova prova ou entrega</p>
              <div class="grid grid-cols-2 gap-2">
                <select name="kind" class="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs">
                  <option value="prova">Prova</option>
                  <option value="atividade">Atividade</option>
                  <option value="trabalho">Trabalho</option>
                  <option value="seminario">Seminário</option>
                </select>
                <input name="due_date" type="date" required class="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs" />
              </div>
              <div class="grid grid-cols-3 gap-2">
                <input name="title" required placeholder="Título (ex: P1 / Lista 2)" class="col-span-2 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs" />
                <input name="due_time" type="time" class="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs" />
              </div>
              <input name="notes" placeholder="Observação (ex: entregar no Teams / sala 4)" class="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs" />
              <button type="submit" class="w-full py-1.5 rounded-lg bg-red-700 hover:bg-red-800 text-white text-xs font-semibold">
                Adicionar Data na Matéria
              </button>
            </form>
          </div>
        </div>
      </article>
      `;
    })
    .join("");
}

function renderGpsControls() {
  const select = document.getElementById("gps-subject-select");
  if (state.subjects.length === 0) {
    select.innerHTML = `<option value="">Puxe ou cadastre uma matéria primeiro</option>`;
  } else {
    select.innerHTML = state.subjects
      .map((s) => `<option value="${s.id}">${escapeHtml(s.code)} — ${escapeHtml(s.name)} (${s.semester}º sem.)</option>`)
      .join("");
  }

  const dateInput = document.getElementById("gps-class-date");
  if (!dateInput.value) {
    dateInput.value = new Date().toISOString().slice(0, 10);
  }
}

function initOrUpdateMap(userLat = null, userLng = null) {
  if (typeof window.L === "undefined" || !state.campus) return;
  const mapEl = document.getElementById("campus-map");
  if (!mapEl) return;

  const { latitude, longitude, name } = state.campus;
  const radius = state.profile?.campus_radius_meters || 300;

  if (!state.map) {
    state.map = window.L.map("campus-map").setView([latitude, longitude], 16);
    window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png", {
      attribution: "&copy; OpenStreetMap contributors",
      maxZoom: 19,
    }).addTo(state.map);

    window.L.marker([latitude, longitude]).addTo(state.map).bindPopup(`<strong>${escapeHtml(name)}</strong>`).openPopup();
  }

  if (state.campusCircle) {
    state.campusCircle.remove();
  }
  state.campusCircle = window.L.circle([latitude, longitude], {
    color: "#b91c1c",
    fillColor: "#ef4444",
    fillOpacity: 0.15,
    radius,
  }).addTo(state.map);

  if (userLat !== null && userLng !== null) {
    if (state.userMarker) state.userMarker.remove();
    state.userMarker = window.L.marker([userLat, userLng]).addTo(state.map).bindPopup("Sua posição atual").openPopup();
    state.map.setView([userLat, userLng], 16);
  }
}

function renderAttendanceHistory() {
  const container = document.getElementById("attendance-history");
  if (state.attendanceLogs.length === 0) {
    container.innerHTML = `<p class="text-slate-500 text-sm">Nenhum registro de presença ou falta ainda.</p>`;
    return;
  }

  container.innerHTML = `
    <table class="w-full text-left border-collapse">
      <thead>
        <tr class="border-b border-slate-200 text-xs text-slate-500 uppercase">
          <th class="py-2 pr-3">Data</th>
          <th class="py-2 pr-3">Matéria</th>
          <th class="py-2 pr-3">Status</th>
          <th class="py-2 pr-3">GPS / Distância</th>
          <th class="py-2 pr-3">Obs</th>
          <th class="py-2 text-right">Ação</th>
        </tr>
      </thead>
      <tbody class="divide-y divide-slate-100">
        ${state.attendanceLogs
          .map(
            (log) => `
          <tr>
            <td class="py-2 pr-3 whitespace-nowrap">${escapeHtml(log.class_date)}</td>
            <td class="py-2 pr-3 font-medium">${escapeHtml(log.subject_code)} — ${escapeHtml(log.subject_name)}</td>
            <td class="py-2 pr-3">
              ${
                log.status === "present"
                  ? `<span class="px-2 py-0.5 rounded-full text-xs font-semibold bg-emerald-100 text-emerald-800">Presente</span>`
                  : `<span class="px-2 py-0.5 rounded-full text-xs font-semibold bg-red-100 text-red-800">Falta</span>`
              }
            </td>
            <td class="py-2 pr-3 text-xs text-slate-600">
              ${
                log.distance_meters !== null && log.distance_meters !== undefined
                  ? `${Math.round(log.distance_meters)}m (${log.verified_gps ? "GPS validado" : "Simulado/Manual"})`
                  : "--"
              }
            </td>
            <td class="py-2 pr-3 text-xs text-slate-500">${escapeHtml(log.notes)}</td>
            <td class="py-2 text-right">
              <button type="button" class="btn-delete-log text-xs text-red-600 hover:text-red-800" data-id="${log.id}">Remover</button>
            </td>
          </tr>
        `
          )
          .join("")}
      </tbody>
    </table>
  `;
}

function renderAlertsTab() {
  const bannerList = document.getElementById("notifications-banner-list");
  const allList = document.getElementById("all-assessments-list");
  const alerts = state.notifications?.alerts || [];

  if (alerts.length === 0) {
    bannerList.innerHTML = `
      <div class="bg-emerald-50 border border-emerald-200 rounded-xl p-4 text-sm text-emerald-900">
        Nenhum alerta urgente para os próximos dias dentro da regra selecionada (3 dias antes / semanal).
      </div>
    `;
  } else {
    bannerList.innerHTML = alerts
      .map((al) => {
        const cls =
          al.severity === "high"
            ? "bg-red-50 border-red-200 text-red-900"
            : al.severity === "medium"
              ? "bg-amber-50 border-amber-200 text-amber-900"
              : "bg-sky-50 border-sky-200 text-sky-900";
        return `
          <div class="rounded-xl border p-4 ${cls}">
            <div class="flex items-center justify-between gap-2">
              <p class="font-bold text-sm">${escapeHtml(al.title)}</p>
              <span class="text-xs font-semibold uppercase">${al.trigger === "3_days" ? "Alerta 3 dias" : "Resumo Semanal"}</span>
            </div>
            <p class="text-sm mt-1">${escapeHtml(al.body)}</p>
          </div>
        `;
      })
      .join("");
  }

  const allItems = state.subjects.flatMap((s) =>
    s.assessments.map((a) => ({ ...a, subject_code: s.code, subject_name: s.name }))
  );
  allItems.sort((a, b) => Number(a.completed) - Number(b.completed) || a.due_date.localeCompare(b.due_date));

  if (allItems.length === 0) {
    allList.innerHTML = `<p class="text-sm text-slate-500">Nenhuma prova ou entrega cadastrada nas matérias.</p>`;
    return;
  }

  allList.innerHTML = allItems
    .map(
      (a) => `
    <div class="flex flex-wrap items-center justify-between gap-3 border border-slate-200 rounded-lg px-4 py-3">
      <div class="flex items-center gap-3">
        <input type="checkbox" class="assessment-toggle rounded border-slate-300" data-id="${a.id}" ${a.completed ? "checked" : ""} />
        <div class="${a.completed ? "line-through text-slate-400" : ""}">
          <p class="text-sm font-semibold text-slate-900">
            [${escapeHtml(a.subject_code)}] ${escapeHtml(a.kind.toUpperCase())}: ${escapeHtml(a.title)}
          </p>
          <p class="text-xs text-slate-500">
            ${escapeHtml(a.subject_name)} • Data: ${escapeHtml(a.due_date)} ${a.due_time ? "às " + escapeHtml(a.due_time) : ""}
            ${a.notes ? " • " + escapeHtml(a.notes) : ""} • por ${a.is_owner ? "você" : escapeHtml(a.created_by_name)}
          </p>
        </div>
      </div>
      <div class="flex items-center gap-2">
        ${formatDaysBadge(a.days_until, a.completed)}
        ${a.is_owner ? `<button type="button" class="assessment-delete text-xs text-red-600 hover:text-red-800" data-id="${a.id}">Excluir</button>` : ""}
      </div>
    </div>
  `
    )
    .join("");
}

function renderCurriculumCatalog() {
  const grid = document.getElementById("curriculum-catalog-grid");
  const sem = document.getElementById("catalog-semester-filter").value;
  const items =
    sem === "all" ? state.curriculum : state.curriculum.filter((c) => String(c.semester) === sem);

  const enrolledKeys = new Set(state.subjects.map((s) => `${s.code}:${s.semester}`));

  grid.innerHTML = items
    .map((item) => {
      const enrolled = enrolledKeys.has(`${item.code}:${item.semester}`);
      return `
      <div class="bg-white rounded-xl border border-slate-200 p-4 shadow-sm flex flex-col justify-between gap-3">
        <div>
          <div class="flex items-center justify-between gap-2">
            <span class="text-xs font-bold px-2 py-0.5 rounded bg-slate-900 text-white">${escapeHtml(item.code)}</span>
            <span class="text-xs font-semibold text-slate-500">${item.semester}º Semestre • ${item.hours}h</span>
          </div>
          <h4 class="text-sm font-bold text-slate-900 mt-2">${escapeHtml(item.name)}</h4>
          <p class="text-xs text-slate-600 mt-1">${escapeHtml(item.description)}</p>
        </div>
        <div class="flex items-center justify-between pt-2 border-t border-slate-100">
          <span class="text-[11px] text-slate-500">Máx. faltas: ${item.max_absences}</span>
          ${
            enrolled
              ? `<span class="text-xs font-semibold text-emerald-700">Já adicionada</span>`
              : `<button type="button" class="btn-add-catalog-item text-xs font-semibold px-3 py-1.5 rounded-lg bg-red-700 hover:bg-red-800 text-white" data-code="${escapeHtml(item.code)}" data-semester="${item.semester}">+ Puxar Matéria</button>`
          }
        </div>
      </div>
    `;
    })
    .join("");
}

async function sendBrowserNotification(title, body) {
  if (!("Notification" in window)) return;
  if (Notification.permission !== "granted") return;
  try {
    const reg = await navigator.serviceWorker?.getRegistration();
    if (reg) {
      await reg.showNotification(title, { body, tag: title });
    } else {
      new Notification(title, { body });
    }
  } catch {
    new Notification(title, { body });
  }
}

function maybeTriggerBrowserNotifications() {
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  const alerts = state.notifications?.alerts || [];
  if (alerts.length === 0) return;

  const todayKey = new Date().toISOString().slice(0, 10);
  const storageKey = `sigame_notified_${todayKey}`;
  const sentToday = new Set(JSON.parse(localStorage.getItem(storageKey) || "[]"));

  let changed = false;
  for (const al of alerts) {
    const key = `${al.trigger}:${al.assessment_id || "weekly"}`;
    if (!sentToday.has(key)) {
      sendBrowserNotification(al.title, al.body);
      sentToday.add(key);
      changed = true;
    }
  }
  if (changed) {
    localStorage.setItem(storageKey, JSON.stringify([...sentToday]));
  }
}

async function performGpsCheckin(subjectId) {
  const statusBox = document.getElementById("gps-status-box");
  const classDate = document.getElementById("gps-class-date").value || new Date().toISOString().slice(0, 10);
  const notes = document.getElementById("gps-notes").value || "";
  const simulate = document.getElementById("gps-simulate-campus").checked;

  if (!subjectId) {
    showToast("Selecione uma matéria para confirmar presença.", "warning");
    return;
  }

  const sendCoords = async (lat, lng, accuracy, simulatedFlag) => {
    const result = await api("/api/attendance/checkin", {
      method: "POST",
      body: JSON.stringify({
        subject_id: Number(subjectId),
        latitude: lat,
        longitude: lng,
        accuracy_meters: accuracy,
        simulated: simulatedFlag,
        notes,
        class_date: classDate,
      }),
    });
    initOrUpdateMap(lat, lng);
    if (result.accepted) {
      statusBox.textContent = result.message;
      showToast(result.message, "success");
      await loadAllData();
    } else {
      statusBox.textContent = result.message;
      showToast(result.message, "error");
    }
  };

  if (simulate && state.campus) {
    await sendCoords(state.campus.latitude, state.campus.longitude, 15, true);
    return;
  }

  if (!("geolocation" in navigator)) {
    showToast("Navegador sem suporte a GPS. Ative o modo simulação se estiver testando.", "error");
    return;
  }

  statusBox.textContent = "Obtendo coordenadas GPS do dispositivo...";
  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      try {
        await sendCoords(pos.coords.latitude, pos.coords.longitude, pos.coords.accuracy, false);
      } catch (err) {
        statusBox.textContent = err.message;
        showToast(err.message, "error");
      }
    },
    (err) => {
      const msg = `Erro ao ler GPS (${err.message}). Permita a localização no navegador ou use o modo teste.`;
      statusBox.textContent = msg;
      showToast(msg, "error");
    },
    { enableHighAccuracy: true, timeout: 10000, maximumAge: 0 }
  );
}

function setupEventListeners() {
  // Tabs
  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".tab-btn").forEach((b) => {
        b.classList.remove("active");
        b.classList.add("text-slate-300");
      });
      btn.classList.add("active");
      btn.classList.remove("text-slate-300");

      const target = btn.dataset.tab;
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
      document.getElementById(`tab-${target}`).classList.remove("hidden");
      if (target === "gps") {
        setTimeout(() => {
          initOrUpdateMap();
          state.map?.invalidateSize();
        }, 80);
      }
    });
  });

  // Habilitar notificações do navegador
  document.getElementById("btn-enable-notifications").addEventListener("click", async () => {
    if (!("Notification" in window)) {
      showToast("Seu navegador não suporta notificações Web.", "error");
      return;
    }
    const perm = await Notification.requestPermission();
    if (perm === "granted") {
      showToast("Notificações ativadas com sucesso!", "success");
      maybeTriggerBrowserNotifications();
    } else {
      showToast("Permissão de notificação não concedida.", "warning");
    }
  });

  document.getElementById("btn-test-notification").addEventListener("click", async () => {
    if (!("Notification" in window)) {
      showToast("Navegador sem suporte a Web Notifications.", "error");
      return;
    }
    if (Notification.permission !== "granted") {
      await Notification.requestPermission();
    }
    if (Notification.permission === "granted") {
      const firstAlert = state.notifications?.alerts?.[0];
      await sendBrowserNotification(
        firstAlert ? firstAlert.title : "SIGAME — Lembrete FATEC Franca",
        firstAlert
          ? firstAlert.body
          : "Notificações configuradas: você será avisado 3 dias antes e no resumo semanal!"
      );
      showToast("Notificação de teste disparada!", "success");
    } else {
      showToast("Autorize as notificações no navegador para testar.", "warning");
    }
  });

  document.getElementById("btn-mailto-summary").addEventListener("click", () => {
    const p = state.profile;
    const recipients = state.notifications?.email_recipients || [];
    if (recipients.length === 0) {
      showToast("Vincule ao menos um e-mail na aba Perfil & E-mails primeiro.", "warning");
      return;
    }
    const lines = (state.notifications?.weekly_digest || []).map(
      (a) => `- [${a.subject_code}] ${a.kind.toUpperCase()}: ${a.title} (${a.due_date})`
    );
    const body =
      `Olá ${p.student_name || "Estudante"},\n\nResumo SIGAME — FATEC Franca (ADS):\n` +
      (lines.length > 0 ? lines.join("\n") : "Sem pendências para os próximos 7 dias.") +
      "\n\nBons estudos!";
    const mailto = `mailto:${encodeURIComponent(recipients.join(","))}?subject=${encodeURIComponent(
      "SIGAME FATEC Franca — Resumo de Provas e Entregas"
    )}&body=${encodeURIComponent(body)}`;
    window.location.href = mailto;
  });

  // Sync curriculum
  document.getElementById("btn-sync-curriculum").addEventListener("click", async () => {
    const semester = Number(document.getElementById("sync-semester-select").value);
    try {
      const res = await api("/api/subjects/sync-curriculum", {
        method: "POST",
        body: JSON.stringify({ semester }),
      });
      showToast(res.message, "success");
      await loadAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // Custom subject toggle & submit
  const customForm = document.getElementById("custom-subject-form");
  document.getElementById("btn-toggle-custom-subject").addEventListener("click", () => {
    customForm.classList.toggle("hidden");
  });
  document.getElementById("btn-close-custom-subject").addEventListener("click", () => {
    customForm.classList.add("hidden");
  });
  customForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(customForm);
    try {
      await api("/api/subjects", {
        method: "POST",
        body: JSON.stringify({
          code: fd.get("code"),
          name: fd.get("name"),
          semester: Number(fd.get("semester")),
          hours: Number(fd.get("hours")),
          total_classes: Number(fd.get("total_classes")),
          max_absences: Number(fd.get("max_absences")),
          professor: fd.get("professor") || "",
        }),
      });
      customForm.reset();
      customForm.classList.add("hidden");
      showToast("Matéria adicionada!", "success");
      await loadAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("filter-semester-select").addEventListener("change", renderSubjects);
  document.getElementById("catalog-semester-filter").addEventListener("change", renderCurriculumCatalog);

  // Profile submit
  document.getElementById("profile-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    try {
      await api("/api/profile", {
        method: "PUT",
        body: JSON.stringify({
          student_name: fd.get("student_name") || "",
          ra: fd.get("ra") || "",
          personal_email: fd.get("personal_email") || "",
          institutional_email: fd.get("institutional_email") || "",
          shift: fd.get("shift"),
          current_semester: Number(fd.get("current_semester")),
          notification_mode: fd.get("notification_mode"),
          weekly_day: fd.get("weekly_day"),
          campus_radius_meters: Number(fd.get("campus_radius_meters")),
          notify_personal_email: e.target.elements.notify_personal_email.checked,
          notify_institutional_email: e.target.elements.notify_institutional_email.checked,
        }),
      });
      showToast("Perfil e e-mails vinculados salvos com sucesso!", "success");
      await loadAllData();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  // GPS main button
  document.getElementById("btn-gps-checkin").addEventListener("click", async () => {
    const subjectId = document.getElementById("gps-subject-select").value;
    await performGpsCheckin(subjectId);
  });

  // Delegated events inside subjects & alerts & catalog
  document.body.addEventListener("submit", async (e) => {
    if (e.target.classList.contains("grades-form")) {
      e.preventDefault();
      const form = e.target;
      const subjectId = form.dataset.id;
      const fd = new FormData(form);
      const parseNullable = (val) => (val === "" || val === null ? null : Number(val));
      try {
        await api(`/api/subjects/${subjectId}/grades`, {
          method: "PUT",
          body: JSON.stringify({
            grade_b1: parseNullable(fd.get("grade_b1")),
            grade_b2: parseNullable(fd.get("grade_b2")),
            weight_b1: Number(fd.get("weight_b1") || 0.5),
            weight_b2: Number(fd.get("weight_b2") || 0.5),
            attendance_bonus: Number(fd.get("attendance_bonus") || 0),
            other_bonus: Number(fd.get("other_bonus") || 0),
            target_average: Number(fd.get("target_average") || 6.0),
            grade_notes: fd.get("grade_notes") || "",
            professor: fd.get("professor") || "",
          }),
        });
        showToast("Notas e previsão de média atualizadas!", "success");
        await loadAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    }

    if (e.target.classList.contains("add-assessment-form")) {
      e.preventDefault();
      const form = e.target;
      const subjectId = Number(form.dataset.subjectId);
      const fd = new FormData(form);
      try {
        await api("/api/assessments", {
          method: "POST",
          body: JSON.stringify({
            subject_id: subjectId,
            kind: fd.get("kind"),
            title: fd.get("title"),
            due_date: fd.get("due_date"),
            due_time: fd.get("due_time") || "",
            notes: fd.get("notes") || "",
          }),
        });
        showToast("Data de prova/atividade adicionada!", "success");
        await loadAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    }
  });

  document.body.addEventListener("click", async (e) => {
    const target = e.target;
    if (target.classList.contains("btn-delete-subject")) {
      if (!confirm("Sair desta matéria? Suas notas e presenças nela serão apagadas (as datas da turma continuam).")) return;
      await api(`/api/subjects/${target.dataset.id}`, { method: "DELETE" });
      showToast("Você saiu da matéria.", "info");
      await loadAllData();
    } else if (target.classList.contains("btn-quick-gps")) {
      // Troca para aba GPS com a matéria selecionada e executa check-in
      document.getElementById("gps-subject-select").value = target.dataset.id;
      await performGpsCheckin(target.dataset.id);
    } else if (target.classList.contains("btn-quick-absence")) {
      await api("/api/attendance/absence", {
        method: "POST",
        body: JSON.stringify({ subject_id: Number(target.dataset.id) }),
      });
      showToast("Falta registrada.", "warning");
      await loadAllData();
    } else if (target.classList.contains("assessment-delete")) {
      await api(`/api/assessments/${target.dataset.id}`, { method: "DELETE" });
      showToast("Avaliação removida.", "info");
      await loadAllData();
    } else if (target.classList.contains("btn-delete-log")) {
      await api(`/api/attendance/${target.dataset.id}`, { method: "DELETE" });
      showToast("Registro de presença removido.", "info");
      await loadAllData();
    } else if (target.classList.contains("btn-add-catalog-item")) {
      try {
        const res = await api("/api/subjects/sync-curriculum", {
          method: "POST",
          body: JSON.stringify({
            semester: Number(target.dataset.semester),
            codes: [target.dataset.code],
          }),
        });
        showToast(res.message, "success");
        await loadAllData();
      } catch (err) {
        showToast(err.message, "error");
      }
    }
  });

  document.body.addEventListener("change", async (e) => {
    if (e.target.classList.contains("assessment-toggle")) {
      await api(`/api/assessments/${e.target.dataset.id}`, {
        method: "PATCH",
        body: JSON.stringify({ completed: e.target.checked }),
      });
      await loadAllData();
    }
  });
}

function setupAuthListeners() {
  const loginForm = document.getElementById("login-form");
  const registerForm = document.getElementById("register-form");

  document.querySelectorAll(".auth-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      const isLogin = tab.dataset.authTab === "login";
      loginForm.classList.toggle("hidden", !isLogin);
      registerForm.classList.toggle("hidden", isLogin);
      document.querySelectorAll(".auth-tab").forEach((t) => {
        const active = t === tab;
        t.classList.toggle("text-red-700", active);
        t.classList.toggle("border-red-700", active);
        t.classList.toggle("text-slate-500", !active);
        t.classList.toggle("border-transparent", !active);
      });
    });
  });

  loginForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(loginForm);
    try {
      const res = await api("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({ email: fd.get("email"), password: fd.get("password") }),
      });
      setToken(res.token);
      loginForm.reset();
      await enterApp();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  registerForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(registerForm);
    try {
      const res = await api("/api/auth/register", {
        method: "POST",
        body: JSON.stringify({
          student_name: fd.get("student_name"),
          personal_email: fd.get("personal_email"),
          institutional_email: fd.get("institutional_email") || "",
          password: fd.get("password"),
          current_semester: Number(fd.get("current_semester")),
          invite_code: fd.get("invite_code"),
        }),
      });
      setToken(res.token);
      registerForm.reset();
      showToast("Conta criada! Agora puxe as matérias do seu semestre.", "success");
      await enterApp();
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  document.getElementById("btn-logout").addEventListener("click", async () => {
    try {
      await api("/api/auth/logout", { method: "POST" });
    } catch {
      /* sessão já inválida */
    }
    showAuthScreen();
  });
}

async function enterApp() {
  showAppShell();
  try {
    await loadAllData();
  } catch (err) {
    showToast(`Falha ao carregar dados: ${err.message}`, "error");
  }
}

async function bootstrap() {
  if ("serviceWorker" in navigator) {
    navigator.serviceWorker.register("/sw.js").catch(() => {});
  }
  setupAuthListeners();
  setupEventListeners();
  if (getToken()) {
    await enterApp();
  } else {
    showAuthScreen();
  }
}

bootstrap();
