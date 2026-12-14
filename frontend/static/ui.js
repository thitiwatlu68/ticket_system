/* Figma presentation; business mutations continue through the existing API. */
function svgIcon(name, extra = '') {
  return `<svg class="app-icon ${extra}" width="20" height="20" aria-hidden="true" focusable="false"><use href="/static/icons.svg#${esc(name)}"></use></svg>`;
}
function foodPhoto(name) {
  if (/กะเพรา/.test(name)) return 'kaprao';
  if (/คะน้า/.test(name)) return 'kale';
  if (/ข้าวผัด/.test(name)) return 'fried-rice';
  if (/กระเทียม/.test(name)) return 'garlic';
  if (/พริกแกง|ผัดพริก/.test(name)) return 'curry';
  return null;
}
function foodImage(name) {
  const photo = foodPhoto(name);
  return photo ? `<img class="food-photo" src="/static/images/${photo}.jpg" alt="${esc(name)}" width="64" height="64" loading="lazy">`
    : `<span class="food-placeholder">${svgIcon(/น้ำ|ชา|โกโก้/.test(name) ? 'cup-straw' : 'fork-knife')}</span>`;
}
function convertIcons(root) {
  const icons = [...(root.matches?.('i.bi') ? [root] : []), ...(root.querySelectorAll?.('i.bi') || [])];
  icons.forEach(node => {
    const name = [...node.classList].find(c => c.startsWith('bi-'))?.slice(3);
    if (!name) return;
    const holder = document.createElement('span'); holder.innerHTML = svgIcon(name);
    const svg = holder.firstElementChild;
    [...node.classList].filter(c => c !== 'bi' && !c.startsWith('bi-')).forEach(c => svg.classList.add(c));
    node.replaceWith(svg);
  });
}
function activateNav(button, selector) {
  document.querySelectorAll(selector).forEach(b => { b.classList.toggle('active', b === button); b.removeAttribute('aria-current'); });
  button.setAttribute('aria-current', 'page');
}
function selectWorkPanel(kind, view) {
  document.querySelectorAll(`[data-${kind}-panel]`).forEach(p => p.hidden = p.dataset[`${kind}Panel`] !== view);
  const title = document.getElementById('workTitle');
  const names = {tables:'โต๊ะในร้าน', orders:'ออเดอร์ในร้าน', ready:'อาหารพร้อมเสิร์ฟ', alerts:'แจ้งเตือน', queue:'คิวครัว', mine:'งานของฉัน', ingredients:'วัตถุดิบพร้อมขาย', late:'รายการรอนาน'};
  if (title) title.textContent = names[view];
  if (kind === 'kitchen') {
    const managing = view === 'ingredients';
    document.getElementById('workDescription').textContent = managing
      ? 'เลือกหมวด แล้วเปิด–ปิดรายการที่พร้อมใช้หรือพร้อมขาย'
      : 'เรียงตามเวลาส่ง · รับรายการที่มาก่อน';
    document.getElementById('kitchenQueueStats').hidden = managing;
  }
  window.scrollTo({top:0, behavior:'instant'});
}
document.addEventListener('DOMContentLoaded', () => {
  convertIcons(document.body);
  new MutationObserver(records => records.forEach(r => r.addedNodes.forEach(n => { if (n.nodeType === 1) convertIcons(n); })))
    .observe(document.body, {childList:true, subtree:true});
  document.querySelectorAll('[data-front-view]').forEach(b => b.addEventListener('click', () => {
    activateNav(b, '[data-front-view]'); selectWorkPanel('staff', b.dataset.frontView);
  }));
  document.querySelectorAll('[data-kitchen-view]').forEach(b => b.addEventListener('click', () => {
    activateNav(b, '[data-kitchen-view]'); selectWorkPanel('kitchen', b.dataset.kitchenView);
  }));
  document.querySelectorAll('[data-owner-nav]').forEach(b => b.addEventListener('click', () => {
    activateNav(b, '[data-owner-nav]');
    const key = b.dataset.ownerNav === 'reports' ? 'dash' : b.dataset.ownerNav;
    document.querySelector(`#tabs button[data-tab="${key}"]`)?.click();
    if (b.dataset.ownerNav === 'reports') document.getElementById('reports-section')?.scrollIntoView({behavior:'smooth'});
    else window.scrollTo({top:0, behavior:'instant'});
  }));
});
