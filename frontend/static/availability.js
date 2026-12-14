/* Separate, searchable category lists for ingredients and menus. */
class KitchenAvailability {
  constructor(root) {
    this.root = root;
    this.ingredients = []; this.menu = []; this.categories = { ingredients:'all', menus:'all' };
    this.status = { ingredients:'all', menus:'all' }; this.sequence = { ingredients:0, menus:0 };
    root.innerHTML = `<div class="availability-tabs" role="tablist" aria-label="จัดการของพร้อมขาย">
      <button type="button" role="tab" id="availability-ingredients-tab" aria-controls="availability-ingredients-panel" aria-selected="true" data-availability-tab="ingredients">วัตถุดิบ <span id="availability-ingredients-count">0</span></button>
      <button type="button" role="tab" id="availability-menus-tab" aria-controls="availability-menus-panel" aria-selected="false" tabindex="-1" data-availability-tab="menus">เมนูอาหาร <span id="availability-menus-count">0</span></button></div>
      ${['ingredients','menus'].map(kind => `<section id="availability-${kind}-panel" role="tabpanel" aria-labelledby="availability-${kind}-tab" ${kind==='menus'?'hidden':''}>
        <div class="availability-heading"><div><h2>${kind==='ingredients'?'วัตถุดิบหน้าครัว':'เมนูอาหารพร้อมขาย'}</h2><p>${kind==='ingredients'?'ปิดรายการที่หมด และเปิดอีกครั้งเมื่อเติมแล้ว':'เปิด–ปิดเมนูแยกตามหมวดอาหาร'}</p></div><span id="availability-${kind}-summary" class="availability-summary"></span></div>
        <div class="availability-toolbar"><div class="availability-search"><label class="visually-hidden" for="${kind==='ingredients'?'ifilter':'mfilter'}">${kind==='ingredients'?'ค้นหาวัตถุดิบ':'ค้นหาเมนู'}</label>${svgIcon('search')}<input type="search" class="form-control" id="${kind==='ingredients'?'ifilter':'mfilter'}" placeholder="${kind==='ingredients'?'ค้นหา เช่น หมูกรอบ ไข่':'ค้นหา เช่น กะเพรา ข้าวผัด'}"></div>
        <div class="availability-status-filters" role="group" aria-label="${kind==='ingredients'?'สถานะวัตถุดิบ':'สถานะเมนู'}">${[['all','ทั้งหมด'],['available',kind==='ingredients'?'พร้อมใช้':'พร้อมขาย'],['out',kind==='ingredients'?'หมด':'ปิดขาย / หมด']].map(([key,label])=>`<button type="button" data-availability-kind="${kind}" data-availability-status="${key}" aria-pressed="${key==='all'}">${label}</button>`).join('')}</div></div>
        <div class="availability-categories" id="availability-${kind}-categories" role="group" aria-label="${kind==='ingredients'?'หมวดวัตถุดิบ':'หมวดเมนูอาหาร'}"></div>
        <div id="${kind==='ingredients'?'ings':'menus'}" class="availability-groups"></div></section>`).join('')}`;
    root.addEventListener('click', event => {
      const tab = event.target.closest('[data-availability-tab]');
      if (tab) return this.selectTab(tab.dataset.availabilityTab);
      const category = event.target.closest('[data-availability-category]');
      if (category) { this.categories[category.dataset.availabilityKind] = category.dataset.availabilityCategory; return this.render(category.dataset.availabilityKind); }
      const status = event.target.closest('[data-availability-status]');
      if (status) { this.status[status.dataset.availabilityKind] = status.dataset.availabilityStatus; this.render(status.dataset.availabilityKind); }
    });
    root.querySelector('[role="tablist"]').addEventListener('keydown', event => {
      if (!['ArrowLeft','ArrowRight','Home','End'].includes(event.key)) return;
      event.preventDefault();
      const kind = event.key==='Home' ? 'ingredients' : event.key==='End' ? 'menus' : event.target.dataset.availabilityTab==='ingredients'?'menus':'ingredients';
      this.selectTab(kind); root.querySelector(`[data-availability-tab="${kind}"]`).focus();
    });
    root.querySelector('#ifilter').oninput = () => this.render('ingredients');
    root.querySelector('#mfilter').oninput = () => this.render('menus');
    root.addEventListener('change', event => this.toggle(event.target));
  }

  selectTab(kind) {
    this.root.querySelectorAll('[data-availability-tab]').forEach(button => {
      const selected = button.dataset.availabilityTab === kind;
      button.setAttribute('aria-selected', selected); button.tabIndex = selected?0:-1;
    });
    for (const key of ['ingredients','menus']) this.root.querySelector(`#availability-${key}-panel`).hidden = key!==kind;
  }

  async loadIngredients() {
    const sequence = ++this.sequence.ingredients;
    try {
      const result = await api('/ingredients');
      if (sequence !== this.sequence.ingredients) return;
      this.ingredients = result; this.render('ingredients');
    } catch (error) { fail(error); }
  }

  async loadMenus() {
    const sequence = ++this.sequence.menus;
    try {
      const result = await api('/menu');
      if (sequence !== this.sequence.menus) return;
      this.menu = result.categories; this.render('menus');
    } catch (error) { fail(error); }
  }

  isMenuAvailable(item) {
    return item.availability==='available' && item.option_groups.every(group => !group.is_required || group.options.some(option => option.available!==false));
  }

  groups(kind) {
    if (kind==='menus') return this.menu.map(category => ({id:String(category.id),name:category.name,items:category.items}));
    const groups = new Map();
    this.ingredients.forEach(item => {
      const id = String(item.category_id || 'other');
      if (!groups.has(id)) groups.set(id,{id,name:item.category_name || 'อื่นๆ',items:[]});
      groups.get(id).items.push(item);
    });
    return [...groups.values()];
  }

  render(kind) {
    const groups = this.groups(kind), total = groups.reduce((sum,group)=>sum+group.items.length,0);
    if (this.categories[kind]!=='all' && !groups.some(group=>group.id===this.categories[kind])) this.categories[kind]='all';
    this.root.querySelector(`#availability-${kind}-count`).textContent = total;
    const controls = this.root.querySelector(`#availability-${kind}-categories`);
    const categoryButtons = [{id:'all',name:'ทุกหมวด',items:{length:total}},...groups];
    const categorySignature = JSON.stringify(categoryButtons.map(group=>[group.id,group.name,group.items.length]));
    if (controls.dataset.signature !== categorySignature) {
      controls.innerHTML = categoryButtons.map(group => `<button type="button" data-availability-kind="${kind}" data-availability-category="${esc(group.id)}"><span>${esc(group.name)}</span><small>${group.items.length}</small></button>`).join('');
      controls.dataset.signature = categorySignature;
    }
    controls.querySelectorAll('button').forEach(button=>button.setAttribute('aria-pressed',button.dataset.availabilityCategory===this.categories[kind]));
    this.root.querySelectorAll(`[data-availability-kind="${kind}"][data-availability-status]`).forEach(button=>button.setAttribute('aria-pressed',button.dataset.availabilityStatus===this.status[kind]));
    const query = this.root.querySelector(kind==='ingredients'?'#ifilter':'#mfilter').value.trim().toLocaleLowerCase();
    const visible = groups.filter(group=>this.categories[kind]==='all' || this.categories[kind]===group.id).map(group=>({...group,items:group.items.filter(item=>{
      const available = kind==='ingredients'?item.status!=='out':this.isMenuAvailable(item);
      return item.name.toLocaleLowerCase().includes(query) && (this.status[kind]==='all' || (this.status[kind]==='available')===available);
    })})).filter(group=>group.items.length);
    const shown = visible.reduce((sum,group)=>sum+group.items.length,0);
    this.root.querySelector(`#availability-${kind}-summary`).textContent = `แสดง ${shown} จาก ${total} รายการ`;
    const list = this.root.querySelector(kind==='ingredients'?'#ings':'#menus');
    list.innerHTML = visible.map(group=>`<section class="availability-group"><div class="availability-group-heading"><h3>${esc(group.name)}</h3><span>${group.items.length} รายการ</span></div><div>${group.items.map(item=>this.row(kind,item)).join('')}</div></section>`).join('') || '<div class="empty-state"><b>ไม่พบรายการ</b>ลองเปลี่ยนหมวด สถานะ หรือคำค้นหา</div>';
  }

  row(kind,item) {
    const ingredient = kind==='ingredients';
    const enabled = ingredient?item.status!=='out':item.availability==='available';
    const available = ingredient?enabled:this.isMenuAvailable(item);
    const state = available ? ingredient?'พร้อมใช้':'พร้อมขาย' : !ingredient && enabled ? 'วัตถุดิบหมด' : ingredient?'หมดชั่วคราว':'ปิดขาย';
    const id = `${ingredient?'ing':'menu'}-availability-${item.id}`;
    return `<label class="availability-row ${available?'':'is-out'}" for="${id}">${ingredient?'':foodImage(item.name)}<span class="availability-row-copy"><strong>${esc(item.name)}</strong><small class="${available?'is-available':'is-unavailable'}">${state}${!ingredient && enabled && !available?' · ลูกค้าสั่งไม่ได้จนกว่าวัตถุดิบพร้อม':''}</small></span><span class="availability-switch-wrap"><input class="form-check-input availability-switch" type="checkbox" role="switch" id="${id}" data-availability-item="${item.id}" data-availability-kind="${kind}" aria-label="${ingredient?'วัตถุดิบ':'เมนู'} ${esc(item.name)}" ${enabled?'checked':''}><span aria-hidden="true">${enabled?'เปิด':'ปิด'}</span></span></label>`;
  }

  async toggle(control) {
    if (!control.matches('[data-availability-item]')) return;
    const kind=control.dataset.availabilityKind, id=Number(control.dataset.availabilityItem);
    control.disabled=true;
    try {
      await api(kind==='ingredients'?`/ingredients/${id}/status`:`/menu-items/${id}/availability`, {
        method:'PATCH',body:kind==='ingredients'?{status:control.checked?'available':'out'}:{availability:control.checked?'available':'sold_out'},
      });
      toast(control.checked?'เปิดพร้อมขายแล้ว':'ปิดรายการที่หมดแล้ว','success');
    } catch (error) { fail(error); }
    await Promise.all([this.loadIngredients(),this.loadMenus()]);
  }
}
