/* Customer progress is derived from the server's state for each individual dish. */
const CUSTOMER_ORDER_STEPS = [
  { key: 'pending', label: 'รอครัวรับ', title: 'รอครัวรับออเดอร์', hint: 'ส่งรายการเข้าคิวแล้ว ครัวจะรับทำตามลำดับ', tone: 'waiting' },
  { key: 'cooking', label: 'กำลังทำ', title: 'ครัวกำลังทำอาหาร', hint: 'ครัวรับรายการนี้แล้ว และกำลังเตรียมอาหารให้คุณ', tone: 'cooking' },
  { key: 'ready', label: 'พร้อมเสิร์ฟ', title: 'อาหารพร้อมเสิร์ฟ', hint: 'ทำเสร็จแล้ว รอพนักงานนำอาหารมาเสิร์ฟ', tone: 'ready' },
  { key: 'served', label: 'เสิร์ฟแล้ว', title: 'เสิร์ฟอาหารแล้ว', hint: 'พนักงานนำอาหารมาเสิร์ฟแล้ว ขอให้อร่อยค่ะ', tone: 'served' },
];

function customerOrderSummary(items) {
  if (!items.length) return 'ยังไม่มีรายการที่ส่งเข้าครัว';
  const counts = new Map();
  items.forEach(item => counts.set(item.status, (counts.get(item.status) || 0) + 1));
  const parts = CUSTOMER_ORDER_STEPS.filter(step => counts.has(step.key))
    .map(step => `${step.label} ${counts.get(step.key)}`);
  if (counts.has('cancelled')) parts.push(`ยกเลิก ${counts.get('cancelled')}`);
  return `${items.length} รายการ · ${parts.join(' · ') || 'กำลังอัปเดตสถานะ'}`;
}

function renderCustomerOrderItems(items) {
  if (!items.length) return '<div class="order-empty">ยังไม่มีรายการอาหาร<br><span>เลือกเมนูแล้วส่งเข้าครัวได้เลย</span></div>';
  return items.map(item => {
    const index = CUSTOMER_ORDER_STEPS.findIndex(step => step.key === item.status);
    const cancelled = item.status === 'cancelled';
    const state = CUSTOMER_ORDER_STEPS[index] || { title: cancelled ? 'ยกเลิกรายการแล้ว' : 'กำลังอัปเดตสถานะ', tone: cancelled ? 'cancelled' : 'waiting', hint: '' };
    const steps = index < 0 ? '' : `<ol class="order-progress" aria-label="ขั้นตอนอาหาร: ${esc(state.title)}">${CUSTOMER_ORDER_STEPS.map((step, n) =>
      `<li class="${n < index ? 'complete' : n === index ? 'current' : ''}" ${n === index ? 'aria-current="step"' : ''}><span class="order-progress-dot" aria-hidden="true">${n < index ? svgIcon('check2') : n + 1}</span><span>${step.label}</span></li>`
    ).join('')}</ol>`;
    const hint = cancelled ? item.cancel_reason || 'รายการนี้ไม่นำมาคิดเงิน' : state.hint;
    return `<article class="order-tracking-card" data-item-id="${Number(item.id)}" data-status="${esc(item.status)}">
      <div class="order-tracking-meta"><span>รายการ #${Number(item.id)} · ส่ง ${esc(fmtTime(item.created_at))}</span><span class="order-state order-state-${state.tone}">${esc(state.title)}</span></div>
      <div class="order-tracking-title"><h2 class="${cancelled ? 'text-decoration-line-through' : ''}">${esc(item.item_name)} <span>×${Number(item.quantity)}</span></h2><strong>${cancelled ? 'ไม่คิดเงิน' : '฿' + money(item.line_total)}</strong></div>
      <p class="order-tracking-options">${esc((item.options || []).map(option => option.name).join(' · '))}</p>
      ${item.note ? `<p class="order-tracking-note">หมายเหตุ: ${esc(item.note)}</p>` : ''}
      ${steps}
      ${hint ? `<p class="order-tracking-hint">${esc(hint)}</p>` : ''}
      ${item.status === 'pending' ? `<button type="button" class="order-cancel" data-c="${Number(item.id)}">ยกเลิกรายการนี้</button>` : ''}
    </article>`;
  }).join('');
}
