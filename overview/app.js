"use strict";

const $ = (id) => document.getElementById(id);
let work = {},
  target,
  current,
  conversationRef,
  panel = "Details",
  limit = 10,
  epoch = 0,
  sending = false;

// Source text, agent output and labels are always plain text.
function el(tag, cls, ...children) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  node.append(...children);
  return node;
}
function button(cls, callback, ...children) {
  const node = el("button", cls, ...children);
  node.onclick = callback;
  return node;
}
function link(url, title) {
  try {
    const dest = new URL(url);
    if (dest.protocol === "https:" && !dest.username && !dest.password) {
      const a = el("a", "source-link", title + " ↗");
      a.href = dest.href;
      a.target = "_blank";
      a.rel = "noopener noreferrer";
      return a;
    }
  } catch {}
  return "";
}
function date(iso) {
  return iso
    ? new Date(iso).toLocaleString(undefined, {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
      })
    : "—";
}
function row(title, text) {
  return el("div", "row", el("span", "", title), el("b", "", text ?? "—"));
}
function pill(status) {
  const color =
    { ok: "ok", succeeded: "ok", failed: "bad", interrupted: "bad", running: "busy", baseline: "busy" }[
      status
    ] || "warn";
  return el("span", "pill " + color, el("span", "circle"), status);
}
function who(q) {
  const a = work[q];
  const color = ["issues", "prs", "jira"][Object.keys(work).indexOf(q) % 3];
  return el(
    "span",
    "who",
    el("span", "mark " + color, q.slice(0, 2).toUpperCase()),
    el("span", "", el("b", "", a.agent || q), el("small", "", q + (a.demo ? " · Demo" : ""))),
  );
}
function notice(text) {
  $("notice").textContent = text;
  $("notice").hidden = !text;
}
function problem(a) {
  if (typeof a.error === "string")
    return { reason: a.error, next: "Check the worker, its socket mount and its last workflow run." };
  return a.error;
}
function dashboard() {
  const rows = Object.entries(work);
  const previous = $("owner").value;
  $("owner").replaceChildren(new Option("All agents", ""));
  $("assignments").replaceChildren();
  $("alerts").replaceChildren();
  let pending = 0,
    sessions = 0;
  for (const [q, a] of rows) {
    pending += (a.drafts || []).filter((d) => d.current && (!d.decision || d.decision === "Verified")).length;
    sessions += a.sessions?.length || 0;
    $("owner").add(new Option((a.agent || q) + " · " + q, q));
    const open = () => choose(q);
    const error = problem(a);
    if (error)
      $("alerts").append(
        el(
          "div",
          "incident failed",
          el("b", "", "!"),
          el("div", "", el("b", "", q + " · "), error.reason, " ", error.next),
          button("ghost", open, "View failure"),
        ),
      );
    $("assignments").append(
      button(
        "grid agent" + (q === target.queue ? " selected" : ""),
        open,
        who(q),
        pill(a.status || "offline"),
        el("span", "count", a.items?.length ?? "—"),
        el("span", "next", date(a.checked_at)),
        el("span", "chev", "›"),
      ),
    );
  }
  $("owner").value = previous;
  $("mode").textContent = rows.every(([, a]) => a.demo) ? "Demo · synthetic data" : "Private drafts";
  const count = (n, label) => n + " " + label + (n === 1 ? "" : "s");
  $("summary").textContent = [
    count(rows.length, "assignment"),
    count(sessions, "agent session"),
    count(pending, "draft") + " awaiting review",
  ].join(" · ");
  items();
  activity();
}
function items() {
  const q = target.queue,
    a = work[q];
  const search = $("search").value.toLowerCase().trim();
  const matches = (a.items || []).filter((i) =>
    [i.id, i.title, i.status, i.owner].join(" ").toLowerCase().includes(search),
  );
  $("listTitle").textContent = q + " · Items";
  $("listed").textContent =
    (a.error ? "Last known data · " : "") + matches.length + " shown · Source read " + date(a.fetched_at);
  $("items").replaceChildren();
  if (!matches.length)
    $("items").append(
      el(
        "div",
        "empty",
        search ? "No matches" : a.fetched_at ? "No items in this snapshot" : "No snapshot available",
      ),
    );
  for (const i of matches) {
    const selected = target.group === "items" && i.id === target.id;
    $("items").append(
      button(
        "ticket" + (selected ? " selected" : ""),
        () => choose(q, "items", i.id),
        el("span", "key", i.id),
        el("span", "subject", el("b", "", i.title), el("small", "", i.owner || "Unassigned")),
        el("span", "ticket-status", i.status || ""),
        el("span", "chev", "›"),
      ),
    );
  }
}
function activity() {
  const events = [];
  for (const [q, a] of Object.entries(work)) {
    if ($("owner").value && $("owner").value !== q) continue;
    for (const group of ["runs", "sessions"]) {
      for (const r of a[group] || []) {
        const filter = $("kind").value;
        if (filter === "bad" && !["failed", "interrupted"].includes(r.status)) continue;
        if ((filter === "run" && group !== "runs") || (filter === "agent" && group !== "sessions")) continue;
        events.push({ q, group, r });
      }
    }
  }
  events.sort((a, b) => Date.parse(b.r.started_at) - Date.parse(a.r.started_at));
  $("events").replaceChildren();
  if (!events.length) $("events").append(el("div", "empty", "No matching activity"));
  for (const { q, group, r } of events.slice(0, limit)) {
    const selected = q === target.queue && group === target.group && r.id === target.id;
    $("events").append(
      button(
        "act" + (selected ? " selected" : ""),
        () => choose(q, group, r.id),
        el(
          "span",
          "what",
          el("b", "", group === "runs" ? "Workflow check" : r.role + " · " + r.item_id),
          el("span", "secondary", q + " · " + (r.summary || work[q].agent)),
        ),
        pill(r.status),
        el("time", "", date(r.started_at)),
        el("span", "chev", "›"),
      ),
    );
  }
  $("more").hidden = events.length <= limit;
}
function jump(group, id, label) {
  return button("draft", () => choose(target.queue, group, id), label + " ›");
}
function evidence(node, i) {
  node.append(
    el("small", "source-state", i.id + " · " + (i.status || "Item")),
    el("h3", "item-title", i.title),
    link(i.url, "Open source"),
    row("Owner", i.owner || "Unassigned"),
    row("Author", i.author),
    row("Updated", date(i.updated_at)),
    row("Revision", i.revision),
  );
  if (i.head) node.append(row("Head", i.head));
  if (typeof i.draft === "boolean") node.append(row("Draft PR", i.draft ? "Yes" : "No"));
  if (i.issue_type) node.append(row("Issue type", i.issue_type));
  if (i.priority) node.append(row("Priority", i.priority));
  for (const [key, label] of [
    ["labels", "Labels"],
    ["components", "Components"],
    ["fix_versions", "Fix versions"],
  ]) {
    if (Array.isArray(i[key]) && i[key].length) node.append(row(label, i[key].join(", ")));
  }
  if (i.incomplete)
    node.append(el("div", "diagnostic", "Partial evidence. Check the source for omitted details."));
  node.append(el("div", "description", i.body || "No description in this snapshot."));
  for (const key of ["comments", "reviews", "checks", "files"]) {
    if (!Array.isArray(i[key]) || !i[key].length) continue;
    const section = el(
      "details",
      "block",
      el("summary", "", key[0].toUpperCase() + key.slice(1) + " · " + i[key].length),
    );
    for (const entry of i[key]) {
      if (!entry || typeof entry !== "object") continue;
      const item = el("div", "reply");
      for (const [field, value] of Object.entries(entry)) {
        if (field === "url") item.append(link(value, "Open source"));
        else if (field === "head_status") item.append(row("Review against current head", value));
        else if (field === "commit_id") item.append(row("Reviewed commit", value));
        else if (field === "body") item.append(el("p", "", value));
        else if (field === "patch") item.append(el("pre", "code patch", value || "Patch unavailable"));
        else item.append(row(field, field === "created_at" ? date(value) : String(value ?? "—")));
      }
      section.append(item);
    }
    node.append(section);
  }
}
function draftDetail(node, a, d) {
  const decision = d.decision;
  const canReview = a.reviewable && d.current;
  node.append(
    el("h3", "", "Draft · " + d.item_id),
    el("div", "copy", d.text),
    row("Saved", date(d.created_at)),
    row("Revision", d.revision),
    row("Delivery", d.current ? "Private draft" : "Superseded"),
    row("Verified", d.verified ? "Yes" : "Pending"),
    row("Owner decision", decision && decision !== "Verified" ? decision : "Pending"),
  );
  if (!canReview)
    node.append(el("p", "", a.chat_error || "Review requires a current draft and a recent successful check."));
  else if (!decision || decision === "Verified") {
    const controls = el("div", "actions");
    for (const [label, text] of [
      [decision ? "Accept" : "Mark verified", decision ? "Accepted" : "Verified"],
      ["Request changes", "Changes requested"],
      ["Reject", "Rejected"],
    ]) {
      controls.append(button("ghost", () => act("decision", text), label));
    }
    node.append(controls, el("p", "", "Decisions stay local. Nothing is posted or approved externally."));
  }
}
function related(node, a, r) {
  const { group } = target;
  const item = group === "items" ? r.id : r.item_id;
  const links = el("div", "block", el("h3", "", "Related records"));
  if (group === "runs") {
    for (const session of a.sessions.filter((s) => s.run_id === r.id)) {
      links.append(jump("sessions", session.id, [session.role, session.item_id, session.status].join(" · ")));
    }
    if (links.childElementCount > 1) node.append(links);
    return;
  }
  if (group === "sessions") {
    const run = a.runs.find((check) => check.id === r.run_id);
    if (run)
      links.append(jump("runs", run.id, "Workflow check · " + run.status + " · " + date(run.started_at)));
  }
  if (!item) return;
  if (group !== "items" && a.items.some((i) => i.id === item))
    links.append(jump("items", item, "Current item · " + item));
  if (group !== "drafts") {
    for (const d of a.drafts) {
      if (d.item_id === item && (group !== "sessions" || d.session_ids.includes(r.id))) {
        links.append(jump("drafts", d.id, (d.current ? "Draft" : "Past draft") + " · " + date(d.created_at)));
      }
    }
  }
  if (group !== "sessions") {
    for (const s of a.sessions) {
      if (s.item_id === item && (group !== "drafts" || r.session_ids.includes(s.id))) {
        links.append(jump("sessions", s.id, s.role + " · " + s.status + " · " + date(s.started_at)));
      }
    }
  }
  if (links.childElementCount > 1) node.append(links);
}
function openPanel(name) {
  panel = name;
  if (name === "Conversation") {
    conversationRef = current.ref;
    notice("");
  }
  render();
}
// Connection checks belong to the queue, even if the user switches assignments
// before a reply arrives. Keep results in this tab and out of model context.
const probes = new Map();
function connectionCheck(q) {
  const state = probes.get(q);
  const action = button(
    "ghost",
    async () => {
      if (probes.get(q)?.busy) return;
      probes.set(q, { busy: true });
      render();
      try {
        const result = await api({ queue: q, op: "probe" });
        probes.set(q, { text: result.message, at: new Date() });
      } catch (err) {
        probes.set(q, { text: err.message, failed: true, at: new Date() });
      }
      if (target.queue === q && target.group === "assignment" && panel === "Details") render();
    },
    state?.busy ? "Checking connection…" : "Check connection now",
  );
  action.disabled = Boolean(state?.busy);
  const box = el("div", "block", action);
  box.setAttribute("role", "status");
  if (state?.text) box.append(el("p", state.failed ? "diagnostic" : "", date(state.at) + " · " + state.text));
  return box;
}
function render() {
  const { queue: q, group, id } = target,
    a = work[q],
    node = $("detail");
  $("identity").replaceChildren(el("div", "topline", who(q), pill(a.status || "offline")));
  $("tabs").replaceChildren();
  node.replaceChildren();
  node.hidden = false;
  $("chat").hidden = true;
  if (!current) {
    if (group === "assignment" && a.can_probe) node.append(connectionCheck(q));
    return;
  }
  const { record: r, history } = current;
  for (const name of ["Details", "Drafts", "Conversation"]) {
    const label = name === "Drafts" ? name + " " + a.drafts.length : name;
    $("tabs").append(button(panel === name ? "on" : "", () => openPanel(name), label));
  }
  if (panel === "Drafts") {
    if (!a.drafts.length) node.append(el("p", "", "No private drafts yet."));
    for (const d of [...a.drafts].reverse())
      node.append(
        jump(
          "drafts",
          d.id,
          d.item_id +
            " · " +
            (d.current ? d.decision || "Awaiting verification" : "Superseded") +
            " · " +
            date(d.created_at),
        ),
      );
    return;
  }
  if (panel === "Conversation") {
    $("chat").hidden = false;
    node.hidden = true;
    const chat = $("messages");
    const title = {
      assignment: q,
      items: id + " · " + r.title,
      runs: "Workflow check · " + r.status,
      sessions: r.role + " · " + r.item_id + " · " + r.status,
      drafts: "Draft · " + r.item_id,
    }[group];
    $("context").replaceChildren(el("h3", "", title));
    if (r.revision) $("context").append(row("Revision", r.revision));
    chat.replaceChildren();
    for (const [kind, text, at] of history)
      chat.append(
        el("div", "by", kind, date(at)),
        el("div", "bubble " + (kind === "owner" ? "owner" : ""), text),
      );
    $("label").textContent = {
      live: "Sends this record and recent messages to your model provider.",
      demo: "Demo · Responses are scripted.",
      disabled: a.chat_error || "Conversations are disabled.",
    }[a.chat];
    $("composer").hidden = false;
    $("cost").textContent = a.chat === "live" ? a.calls + "/" + a.limit + " calls used" : "No model call";
    $("send").disabled = sending || a.chat === "disabled";
    $("question").disabled = $("send").disabled;
    chat.scrollTop = chat.scrollHeight;
    return;
  }
  const error = problem(r);
  if (error)
    node.append(
      el(
        "div",
        "diagnostic",
        el("b", "", "Why it failed"),
        el("p", "", error.reason),
        el("p", "", error.next),
      ),
    );
  if (group === "assignment") {
    if (!error) node.append(el("div", "outcome", el("b", "", "Next action"), el("p", "", r.next)));
    node.append(
      row("Source", r.source),
      row("Last source read", date(r.fetched_at)),
      row("Last check", date(r.checked_at)),
      row("Agent sessions", a.sessions.length),
      row("Model calls", r.calls == null ? "Unavailable" : r.calls + " / " + r.limit),
    );
    if (!r.reviewable && !error)
      node.append(el("p", "", r.chat_error || "Waiting for a recent successful check before review."));
    if (a.runs.length) node.append(jump("runs", a.runs.at(-1).id, "Latest workflow check"));
    if (a.can_probe) node.append(connectionCheck(q));
  } else if (group === "items") evidence(node, r);
  else if (group === "drafts") draftDetail(node, a, r);
  else {
    node.append(
      el("h3", "", r.role || "Workflow check"),
      row("Status", r.status),
      row("Start", date(r.started_at)),
      row("End", date(r.finished_at)),
      el("p", "", r.summary || ""),
      el("div", "code", r.id),
    );
    if (r.revision) node.append(row("Revision", r.revision));
    if (group === "runs" && r.dagu_id) node.append(row("Dagu run", r.dagu_id));
  }
  related(node, a, r);
  node.append(button("primary ask", () => openPanel("Conversation"), "Open conversation"));
}
async function api(message) {
  const response = await fetch("/api/action", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-Praxis": "local" },
    body: JSON.stringify(message),
  });
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Request refused.");
  return data;
}
async function load() {
  const run = ++epoch;
  current = null;
  notice("");
  render();
  try {
    const detail = await api({ ...target, op: "detail" });
    if (run !== epoch) return;
    current = detail;
    if (conversationRef && conversationRef !== current.ref) {
      panel = "Details";
      notice("This record changed. Review the latest evidence before reopening the conversation.");
    }
    render();
  } catch (err) {
    if (run === epoch) notice(err.message);
  }
}
function choose(queue, group = "assignment", id = queue) {
  if (target.queue !== queue) $("search").value = "";
  target = { queue, group, id };
  panel = "Details";
  conversationRef = null;
  $("question").value = "";
  $("panel").scrollTop = 0;
  dashboard();
  load();
  if (matchMedia("(max-width: 860px)").matches)
    $(group === "assignment" ? "browse" : "panel").scrollIntoView();
}
function idleAssignment() {
  return (
    document.visibilityState === "visible" &&
    target?.group === "assignment" &&
    panel === "Details" &&
    !sending &&
    !probes.get(target.queue)?.busy &&
    !$("question").value &&
    !$("detail").querySelector("details[open]") &&
    !document.activeElement.matches("input, textarea, select")
  );
}
async function refresh(background = false) {
  const selection = target;
  $("refresh").disabled = true;
  try {
    const response = await fetch("/api/work");
    if (!response.ok) throw new Error();
    const updated = await response.json();
    if (selection !== target || (background && !idleAssignment())) return;
    work = updated;
    const first = Object.keys(work)[0];
    if (!target || !Object.hasOwn(work, target.queue))
      target = { queue: first, group: "assignment", id: first };
    dashboard();
    $("sync").textContent =
      "Updated " + new Date().toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
    $("today").textContent = new Date().toLocaleDateString(undefined, {
      weekday: "long",
      month: "long",
      day: "numeric",
    });
    await load();
  } catch {
    $("sync").textContent = "Offline";
    if (!background || idleAssignment())
      notice("Cannot reach the local overview. Check the web container and refresh.");
  } finally {
    $("refresh").disabled = false;
  }
}
async function act(op, text) {
  if (sending || !current) return;
  if (op === "ask" && (panel !== "Conversation" || conversationRef !== current.ref)) return;
  const selection = target;
  sending = true;
  notice(op === "ask" ? "Waiting for a reply…" : "Saving decision…");
  $("send").disabled = true;
  $("question").disabled = true;
  try {
    await api({ ...selection, op, text, ref: current.ref });
    if (selection !== target) return;
    if (op === "ask") $("question").value = "";
    sending = false;
    await refresh();
  } catch (err) {
    if (selection === target) notice(err.message);
  } finally {
    sending = false;
    $("send").disabled = $("question").disabled = work[target.queue].chat === "disabled";
  }
}
$("refresh").onclick = () => refresh();
setInterval(() => {
  if (!$("refresh").disabled && idleAssignment()) refresh(true);
}, 60000);
$("owner").onchange = $("kind").onchange = () => {
  limit = 10;
  activity();
};
$("more").onclick = () => {
  limit += 20;
  activity();
};
$("search").oninput = () => {
  if (target) items();
};
$("composer").onsubmit = (event) => {
  event.preventDefault();
  act("ask", $("question").value);
};
refresh();
