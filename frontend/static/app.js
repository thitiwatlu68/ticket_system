/* ตัวช่วยกลางของทุกหน้า: เรียก API, ล็อกอิน, toast, WebSocket, ฟอร์ม modal */
const API = "/api/v1";
const STATUS_TH = { pending: "รอทำ", cooking: "กำลังทำ", ready: "เสร็จแล้ว", served: "เสิร์ฟแล้ว", cancelled: "ยกเลิก" };
const SESSION_TH = { open: "กำลังใช้งาน", bill_requested: "เรียกเช็กบิล", closed: "ปิดบิลแล้ว" };
const ROLE_TH = { front_staff: "พนักงานหน้าร้าน", kitchen: "แม่ครัว", owner: "เจ้าของร้าน" };
const PAY_TH = { cash: "เงินสด", qr: "สแกน QR" };

const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const money = n => Number(n || 0).toLocaleString("th-TH", { minimumFractionDigits: 0, maximumFractionDigits: 2 });
const fmtTime = iso => iso ? new Date(iso).toLocaleTimeString("th-TH", { hour: "2-digit", minute: "2-digit" }) : "-";
const fmtDateTime = iso => iso ? new Date(iso).toLocaleString("th-TH", { dateStyle: "short", timeStyle: "short" }) : "-";
const todayStr = () => { const d = new Date(); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
const addDays = (s, n) => { const d = new Date(s + "T00:00:00"); d.setDate(d.getDate() + n); return new Date(d - d.getTimezoneOffset() * 60000).toISOString().slice(0, 10); };
const stBadge = s => `<span class="st st-${s}">${STATUS_TH[s] || s}</span>`;
const debounce = (fn, ms = 300) => { let t; return (...a) => { clearTimeout(t); t = setTimeout(() => fn(...a), ms); }; };
const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];

const Auth = {
  get token() { try { return localStorage.getItem("so_token") || ""; } catch (e) { return ""; } },
  get role() { try { return localStorage.getItem("so_role") || ""; } catch (e) { return ""; } },
  get name() { try { return localStorage.getItem("so_name") || ""; } catch (e) { return ""; } },
  set(t, role, name) { try { localStorage.setItem("so_token", t); localStorage.setItem("so_role", role); localStorage.setItem("so_name", name); } catch (e) {} },
  clear() { try { ["so_token", "so_role", "so_name"].forEach(k => localStorage.removeItem(k)); } catch (e) {} },
  home(role) { return { front_staff: "/front", kitchen: "/kitchen", owner: "/owner" }[role] || "/login"; },
  guard(roles) {
    if (!this.token || !roles.includes(this.role)) { location.href = "/login"; return false; }
    const w = document.getElementById("whoami");
    if (w) w.textContent = `${this.name} (${ROLE_TH[this.role]})`;
    return true;
  },
  logout() { this.clear(); location.href = "/login"; },
};

/** เรียก API: ใส่ JWT ให้อัตโนมัติ (หรือ X-Session-Token ถ้าระบุ) โยน Error พร้อมข้อความไทยเมื่อพลาด */
async function api(path, { method = "GET", body, session } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (session) headers["X-Session-Token"] = session;
  else if (Auth.token) headers["Authorization"] = "Bearer " + Auth.token;
  let res;
  try {
    res = await fetch(API + path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined });
  } catch (e) { throw new Error("เชื่อมต่อเซิร์ฟเวอร์ไม่ได้"); }
  let data = null;
  try { data = await res.json(); } catch (e) {}
  if (!res.ok) {
    if (res.status === 401 && !session && Auth.token) { Auth.clear(); location.href = "/login"; }
    const err = new Error((data && (data.detail?.detail || data.detail)) || ("เกิดข้อผิดพลาด (" + res.status + ")"));
    err.code = data && (data.code || data.detail?.code); err.status = res.status;
    throw err;
  }
  return data;
}

function toast(msg, type = "dark") {
  const el = document.createElement("div");
  el.className = `toast align-items-center text-bg-${type} border-0`;
  el.innerHTML = `<div class="d-flex"><div class="toast-body">${esc(msg)}</div><button class="btn-close btn-close-white me-2 m-auto" data-bs-dismiss="toast"></button></div>`;
  document.getElementById("toasts").appendChild(el);
  const t = new bootstrap.Toast(el, { delay: type === "danger" ? 6000 : 3000 }); t.show();
  el.addEventListener("hidden.bs.toast", () => el.remove());
}
const fail = e => toast(e.message || String(e), "danger");

/** WebSocket พร้อมเชื่อมต่อใหม่อัตโนมัติ */
function connectWS(channel, token, onEvent, statusEl) {
  let ws, closed = false;
  const setStatus = (ok) => {
    const el = statusEl || document.getElementById("conn");
    if (!el) return;
    el.className = "badge text-bg-" + (ok ? "success" : "danger");
    el.innerHTML = ok ? '<i class="bi bi-broadcast"></i> เรียลไทม์' : '<i class="bi bi-wifi-off"></i> หลุด กำลังเชื่อมใหม่...';
  };
  const open = () => {
    ws = new WebSocket((location.protocol === "https:" ? "wss://" : "ws://") + location.host +
      "/ws?channel=" + encodeURIComponent(channel) + "&token=" + encodeURIComponent(token));
    ws.onopen = () => { setStatus(true); if (open.reconnected) onEvent({ event: "reconnected", data: {} }); open.reconnected = true; };
    ws.onmessage = m => { try { onEvent(JSON.parse(m.data)); } catch (e) {} };
    ws.onclose = () => { setStatus(false); if (!closed) setTimeout(open, 2000); };
  };
  open();
  setInterval(() => { try { if (ws.readyState === 1) ws.send("ping"); } catch (e) {} }, 25000);
  return { close() { closed = true; ws.close(); } };
}

/** เสียงแจ้งเตือนสั้นๆ (ไม่ต้องใช้ไฟล์เสียง) */
let _audio;
function unlockNotificationSound() {
  try {
    _audio = _audio || new (window.AudioContext || window.webkitAudioContext)();
    if (_audio.state === 'suspended') _audio.resume().catch(() => {});
  } catch (e) {}
}
function beep(freq = 880, ms = 160) {
  try {
    _audio = _audio || new (window.AudioContext || window.webkitAudioContext)();
    const o = _audio.createOscillator(), g = _audio.createGain();
    o.frequency.value = freq; o.connect(g); g.connect(_audio.destination); g.gain.value = 0.08;
    o.start(); o.stop(_audio.currentTime + ms / 1000);
  } catch (e) {}
}

/** ฟอร์ม modal ทั่วไป: fields = [{name,label,type,value,options,required,hint}] คืน Promise<object|null> */
function formModal({ title, fields, submitLabel = "บันทึก", danger = false, message = "" }) {
  return new Promise(resolve => {
    const id = "fm" + Math.random().toString(36).slice(2, 8);
    const inputs = fields.map(f => {
      const v = f.value ?? "";
      let input;
      if (f.type === "select") {
        input = `<select class="form-select" name="${f.name}">${f.options.map(o => `<option value="${esc(o.value)}" ${String(o.value) === String(v) ? "selected" : ""}>${esc(o.label)}</option>`).join("")}</select>`;
      } else if (f.type === "checkbox") {
        input = `<div class="form-check"><input class="form-check-input" type="checkbox" name="${f.name}" ${v ? "checked" : ""}></div>`;
      } else if (f.type === "textarea") {
        input = `<textarea class="form-control" name="${f.name}" rows="2">${esc(v)}</textarea>`;
      } else {
        input = `<input class="form-control" type="${f.type || "text"}" name="${f.name}" value="${esc(v)}" ${f.required ? "required" : ""} ${f.step ? `step="${f.step}"` : ""} ${f.min !== undefined ? `min="${f.min}"` : ""}>`;
      }
      return `<div class="mb-3"><label class="form-label">${esc(f.label)}</label>${input}${f.hint ? `<div class="form-text">${esc(f.hint)}</div>` : ""}</div>`;
    }).join("");
    const el = document.createElement("div");
    el.className = "modal fade"; el.id = id; el.tabIndex = -1;
    el.innerHTML = `<div class="modal-dialog"><form class="modal-content"><div class="modal-header"><h5 class="modal-title">${esc(title)}</h5>
      <button type="button" class="btn-close" data-bs-dismiss="modal"></button></div>
      <div class="modal-body">${message ? `<p class="confirm-message">${esc(message)}</p>` : ""}${inputs || ""}</div>
      <div class="modal-footer"><button type="button" class="btn btn-light" data-bs-dismiss="modal">ยกเลิก</button>
      <button class="btn ${danger ? "btn-danger" : "btn-brand"}">${esc(submitLabel)}</button></div></form></div>`;
    document.body.appendChild(el);
    const modal = new bootstrap.Modal(el);
    let result = null;
    el.querySelector("form").onsubmit = ev => {
      ev.preventDefault();
      const out = {};
      fields.forEach(f => {
        const inp = el.querySelector(`[name="${f.name}"]`);
        out[f.name] = f.type === "checkbox" ? inp.checked : (f.type === "number" ? (inp.value === "" ? null : Number(inp.value)) : inp.value);
      });
      result = out; modal.hide();
    };
    el.addEventListener("hidden.bs.modal", () => { el.remove(); resolve(result); });
    modal.show();
    setTimeout(() => { const i = el.querySelector("input,select,textarea"); if (i) i.focus(); }, 300);
  });
}

function confirmModal(message, { title = "ยืนยัน", danger = false, label = "ยืนยัน" } = {}) {
  return formModal({ title, fields: [], submitLabel: label, danger, message }).then(r => r !== null);
}
/** modal แสดงเนื้อหา HTML ใดๆ (ใบเสร็จ, QR) */
function infoModal(title, html, { size = "" } = {}) {
  const el = document.createElement("div");
  el.className = "modal fade"; el.tabIndex = -1;
  el.innerHTML = `<div class="modal-dialog ${size}"><div class="modal-content"><div class="modal-header no-print"><h5 class="modal-title">${esc(title)}</h5>
    <button class="btn-close" data-bs-dismiss="modal"></button></div><div class="modal-body">${html}</div></div></div>`;
  document.body.appendChild(el);
  const m = new bootstrap.Modal(el);
  el.addEventListener("hidden.bs.modal", () => el.remove());
  m.show();
  return { el, modal: m };
}

/** ตัวสร้างออเดอร์ (ใช้ร่วมกันทั้งหน้าลูกค้าและพนักงานสั่งแทน): เมนู > เลือกตัวเลือก > ตะกร้า > ส่ง */
class OrderBuilder {
  constructor(root, { onSubmit, submitLabel = "ส่งออเดอร์เข้าครัว" }) {
    this.root = root; this.onSubmit = onSubmit; this.submitLabel = submitLabel;
    this.cart = []; this.menu = null; this.cat = null;
    this.customer = root.id === "builder" && document.body.classList.contains("page-order");
    this.cartMode = false;
    this.root.innerHTML = `<div class="ob-cats cat-chips"></div><div class="ob-section-title menu-section-title"></div><div class="ob-menu"></div>
      <div class="ob-cart card mt-3 d-none"><div class="card-body"><div class="customer-tools"><h2>ตรวจรายการก่อนส่ง</h2><button class="btn btn-outline-brand ob-continue">เพิ่มรายการ</button></div>
      <p class="small text-muted">รายการนี้ยังไม่ส่งเข้าครัว</p><div class="ob-lines"></div>
      <label class="form-label mt-3" for="order-note-${this.customer ? 'customer' : 'staff'}">รายละเอียดเพิ่มเติม (ไม่บังคับ)</label><textarea id="order-note-${this.customer ? 'customer' : 'staff'}" class="form-control ob-note" rows="2" placeholder="แจ้งสิ่งที่ต้องการให้ครัวทราบ"></textarea>
      <div class="cart-total"><span>ยอดรวม</span><span class="ob-total money">0</span></div>
      <button class="btn btn-brand ob-send cart-send">${esc(submitLabel)}</button></div></div>`;
    this.root.querySelector(".ob-continue").onclick = () => this.setView("menu");
    this.root.querySelector(".ob-send").onclick = () => this.submit();
    this.refresh();
  }
  async refresh() {
    try { this.menu = await api("/menu"); } catch (e) { return fail(e); }
    if (!this.cat || !this.menu.categories.some(c => c.id === this.cat)) this.cat = this.menu.categories[0]?.id;
    this.render();
  }
  setView(mode) {
    this.cartMode = this.customer && mode === "cart";
    this.root.querySelector(".ob-cats").hidden = this.cartMode;
    this.root.querySelector(".ob-menu").hidden = this.cartMode;
    this.root.querySelector(".ob-section-title").hidden = this.cartMode;
    this.root.querySelector(".ob-cart").classList.toggle("d-none", !this.cart.length || (this.customer && !this.cartMode));
    if (this.customer) {
      $("#menuHeading").textContent = this.cartMode ? "ตะกร้าของฉัน" : "มื้อนี้กินอะไรดี";
      $("#menuSubtitle").textContent = this.cartMode ? "ตรวจรายการและรายละเอียดก่อนส่ง" : "เลือกเมนู แล้วเลือกวัตถุดิบที่ชอบได้หลายอย่าง";
      this.updateCartBar();
    }
  }
  updateCartBar() {
    if (!this.customer) return;
    const dock = $("#cartDock");
    if (!dock) return;
    const quantity = this.cart.reduce((sum, line) => sum + line.quantity, 0);
    const total = this.cart.reduce((sum, line) => sum + line.unit * line.quantity, 0);
    $("#cartCount").textContent = quantity;
    $("#cartTotal").textContent = '฿' + money(total);
    $("#cartToggle").disabled = !quantity;
    dock.hidden = !quantity || this.cartMode || this.root.classList.contains('d-none') || $("#tab-menu").classList.contains('d-none');
  }
  render() {
    const cats = this.root.querySelector(".ob-cats");
    cats.innerHTML = this.menu.categories.map(c => `<button class="btn ${c.id === this.cat ? "btn-brand" : "btn-outline-brand"}" data-c="${c.id}">${esc(c.name)}</button>`).join("");
    $$("button", cats).forEach(b => b.onclick = () => { this.cat = Number(b.dataset.c); this.render(); });
    const c = this.menu.categories.find(x => x.id === this.cat);
    this.root.querySelector(".ob-section-title").textContent = c ? `${c.name} · ${c.items.length} เมนู` : "เมนูอาหาร";
    const box = this.root.querySelector(".ob-menu");
    box.innerHTML = (c ? c.items : []).map(m => {
      const protein = m.option_groups.find(g => g.name === 'เลือกวัตถุดิบ');
      const out = m.availability !== "available" || m.option_groups.some(g => g.is_required && !g.options.some(o => o.available !== false));
      const from = protein ? Number(m.price) + Math.min(...protein.options.filter(o => o.available !== false).map(o => Number(o.extra_price))) : m.price;
      return `<button type="button" class="menu-item menu-card ${out ? "soldout" : ""}" data-m="${m.id}" ${out ? "disabled" : ""} aria-label="เลือก ${esc(m.name)}">${foodImage(m.name)}<span class="menu-copy"><strong>${esc(m.name)}</strong><small>${out ? 'หมดชั่วคราว' : protein ? 'เลือกวัตถุดิบผสมได้หลายอย่าง' : m.option_groups.length ? 'เลือกรสชาติและเพิ่มเติมได้' : 'พร้อมสั่ง'}</small></span>
      <span class="menu-price">${out ? 'หมด' : (protein ? 'เริ่ม ฿' : '฿') + money(from)}</span></button>`;
    }).join("") || '<div class="empty-state">ยังไม่มีเมนูในหมวดนี้</div>';
    $$("button[data-m]", box).forEach(b => b.onclick = () => this.pick(c.items.find(x => x.id === Number(b.dataset.m))));
    this.renderCart();
  }
  async pick(item) {
    const res = await this.optionsModal(item);
    if (res) { this.cart.push(res); this.renderCart(); toast("เพิ่ม " + item.name + " แล้ว", "success"); }
  }
  optionsModal(item, existing = null) {
    return new Promise(resolve => {
      const groups = item.option_groups;
      const el = document.createElement("div");
      el.className = "modal fade dish-modal"; el.tabIndex = -1;
      const body = groups.map(g => {
        const single = g.max_select === 1;
        return `<div class="mb-3" data-g="${g.id}"><div class="fw-semibold mb-1">${esc(g.name)} ${g.is_required ? '<span class="text-danger">*</span>' : ""}
          ${g.name === 'เลือกวัตถุดิบ' ? '<small class="text-muted">เลือกอย่างน้อย 1 อย่าง · ผสมได้ตามชอบ</small>' : single ? "" : `<small class="text-muted">(เลือกได้ไม่เกิน ${g.max_select})</small>`}</div>
          <div class="option-grid">${g.options.map((o, i) => `<div class="form-check ${o.available === false ? 'option-out' : ''}"><input class="form-check-input" type="${single ? "radio" : "checkbox"}" name="g${g.id}" id="o${o.id}" value="${o.id}" data-extra="${o.extra_price}" data-name="${esc(o.name)}" ${o.available === false ? 'disabled' : ''}>
          <label class="form-check-label" for="o${o.id}">${esc(o.name)} ${o.available === false ? '<span class="text-danger">หมดชั่วคราว</span>' : o.extra_price > 0 ? `<span class="text-muted">+฿${money(o.extra_price)}</span>` : ""}</label></div>`).join("")}</div></div>`;
      }).join("");
      el.innerHTML = `<div class="modal-dialog modal-dialog-scrollable"><div class="modal-content"><div class="modal-header"><h5 class="modal-title">${esc(item.name)} <small class="text-muted money">${money(item.price)} บาท</small></h5>
        <button class="btn-close" data-bs-dismiss="modal"></button></div><div class="modal-body"><div class="dish-preview">${foodImage(item.name)}<div><b>ราคาเริ่มต้น ฿${money(item.price)}</b><div class="small text-muted">บวกราคาตัวเลือกที่คุณเลือก</div></div></div>${body}
        <div class="row g-2 align-items-center"><div class="col-auto"><label class="form-label mb-0" for="qty">จำนวน</label></div>
        <div class="col-auto"><input type="number" class="form-control" id="qty" value="${existing?.quantity || 1}" min="1" max="50" style="width:90px"></div></div>
        <label class="form-label mt-3" for="inote">รายละเอียดเพิ่มเติม (ไม่บังคับ)</label><textarea class="form-control" id="inote" rows="2" maxlength="200" placeholder="เช่น ไม่ใส่ผัก หรือแยกน้ำ">${esc(existing?.note || "")}</textarea></div>
        <div class="modal-footer"><div id="sum" class="me-auto fw-bold money"></div><button class="btn btn-brand" id="ok">ใส่ตะกร้า</button></div></div></div>`;
      document.body.appendChild(el);
      const modal = new bootstrap.Modal(el); let result = null;
      const calc = () => {
        const extra = $$("input:checked[data-extra]", el).reduce((s, i) => s + Number(i.dataset.extra), 0);
        const q = Math.max(1, Number($("#qty", el).value) || 1);
        $("#sum", el).textContent = money((Number(item.price) + extra) * q) + " บาท";
        $("#sum", el).setAttribute('aria-live', 'polite');
        $("#ok", el).disabled = groups.some(g => g.is_required && !$$(`input[name="g${g.id}"]:checked:not(:disabled)`, el).length) || !Number.isInteger(Number($("#qty", el).value)) || Number($("#qty", el).value) < 1 || Number($("#qty", el).value) > 50;
        return { extra, q };
      };
      el.addEventListener("change", calc); el.addEventListener("input", calc);
      groups.forEach(g => { // เลือกค่าแรกของกลุ่มที่บังคับเลือกให้อัตโนมัติ (ลดการกด)
        if (!existing && g.is_required && g.max_select === 1) { const f = $(`input[name="g${g.id}"]:not(:disabled)`, el); if (f) f.checked = true; }
      });
      if (existing) existing.option_ids.forEach(id => { const input = $("#o" + id, el); if (input && !input.disabled) input.checked = true; });
      calc();
      $("#ok", el).onclick = () => {
        const ids = [], names = [];
        for (const g of groups) {
          const chosen = $$(`input[name="g${g.id}"]:checked`, el);
          if (g.is_required && chosen.length === 0) return toast(`กรุณาเลือก ${g.name}`, "warning");
          if (chosen.length > g.max_select) return toast(`${g.name} เลือกได้ไม่เกิน ${g.max_select}`, "warning");
          chosen.forEach(c => { ids.push(Number(c.value)); names.push(c.dataset.name); });
        }
        const { extra, q } = calc();
        result = { menu_item_id: item.id, name: item.name, quantity: q, option_ids: ids, labels: names,
          note: $("#inote", el).value.trim() || null, unit: Number(item.price) + extra };
        modal.hide();
      };
      el.addEventListener("hidden.bs.modal", () => { el.remove(); resolve(result); });
      modal.show();
    });
  }
  renderCart() {
    const box = this.root.querySelector(".ob-cart");
    this.root.querySelector(".ob-lines").innerHTML = this.cart.map((l, i) => `<div class="cart-line">${foodImage(l.name)}<div class="cart-copy"><strong>${esc(l.name)}</strong><div class="small text-muted">${esc(l.labels.join(' · '))}${l.note ? ' · ' + esc(l.note) : ''}</div><div class="cart-line-actions"><span>${l.quantity} รายการ · ฿${money(l.unit*l.quantity)}</span><button data-edit="${i}">แก้ไข</button><button data-i="${i}" aria-label="ลบ ${esc(l.name)}">ลบ</button></div></div></div>`).join("");
    $$("button[data-i]", box).forEach(b => b.onclick = () => { this.cart.splice(Number(b.dataset.i), 1); if (!this.cart.length) this.cartMode = false; this.renderCart(); });
    $$("button[data-edit]", box).forEach(b => b.onclick = async () => {
      const index = Number(b.dataset.edit), old = this.cart[index];
      const item = this.menu.categories.flatMap(c => c.items).find(m => m.id === old.menu_item_id);
      const updated = await this.optionsModal(item, old);
      if (updated) { this.cart[index] = updated; this.renderCart(); }
    });
    this.root.querySelector(".ob-total").textContent = '฿' + money(this.cart.reduce((s,l) => s+l.unit*l.quantity,0));
    this.setView(this.cartMode ? "cart" : "menu");
    if (this.onCartChange) this.onCartChange(this.cart);
  }
  async submit() {
    if (!this.cart.length) return;
    const btn = this.root.querySelector(".ob-send"); btn.disabled = true;
    try {
      await this.onSubmit(this.cart.map(l => ({ menu_item_id: l.menu_item_id, quantity: l.quantity, option_ids: l.option_ids, note: l.note })),
        this.root.querySelector(".ob-note").value.trim() || null);
      this.cart = []; this.root.querySelector(".ob-note").value = ""; this.renderCart();
    } catch (e) { fail(e); if (e.code === "SOLD_OUT") this.refresh(); }
    btn.disabled = false;
  }
}

function printReceiptHtml(r) {
  return `<div class="receipt print-area"><div class="text-center"><b class="fs-5">${esc(r.shop_name)}</b><br>ใบเสร็จรับเงิน<br>เลขที่ ${esc(r.receipt_no)}</div><hr>
    <div>${r.table_no ? "โต๊ะ " + esc(r.table_no) : "สั่งกลับบ้าน"} · ${fmtDateTime(r.paid_at)}</div><hr>
    ${r.items.map(i => `<div class="d-flex justify-content-between"><span>${esc(i.item_name)} x${i.quantity}</span><span class="money">${money(i.line_total)}</span></div>${i.options ? `<div class="small text-muted ps-2">${esc(i.options)}</div>` : ""}`).join("")}<hr>
    <div class="d-flex justify-content-between fs-5 fw-bold"><span>รวมทั้งสิ้น</span><span class="money">${money(r.total_amount)} บาท</span></div>
    <div>ชำระโดย: ${PAY_TH[r.method] || r.method}</div><div>ผู้รับเงิน: ${esc(r.cashier || "-")}</div><hr><div class="text-center">ขอบคุณที่ใช้บริการ</div></div>`;
}
