/* Onkyo Local Control card. No external JavaScript dependencies. */
const escapeHtml = value => String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const usable = entity => entity && !["unknown", "unavailable"].includes(entity.state);
const levelText = (value, unit) => `${value > 0 && unit ? "+" : ""}${value}${unit ? " " + unit : ""}`;
const processingKeys = new Set(["accueq","equalizer","cinema_filter","late_night","av_sync","center_spread","dialog_control"]);

// The generated fragment contains only this card's native HTML and SVG controls.
function updateChildren(parent, nextParent) {
  let index = 0;
  for (const next of nextParent.childNodes) {
    const current = parent.childNodes[index++];
    if (!current) {
      parent.appendChild(next.cloneNode(true));
    } else if (current.nodeName !== next.nodeName || current.namespaceURI !== next.namespaceURI) {
      current.replaceWith(next.cloneNode(true));
    } else if (current.nodeType === Node.ELEMENT_NODE) {
      for (const name of current.getAttributeNames()) {
        if (!next.hasAttribute(name)) current.removeAttribute(name);
      }
      for (const attr of next.attributes) {
        if (current.getAttribute(attr.name) !== attr.value) current.setAttribute(attr.name, attr.value);
      }
      updateChildren(current, next);
      // A user-edited form control can have a live value different from its HTML attribute.
      if (current.localName === "input" && current.value !== next.value) current.value = next.value;
      if (current.localName === "select" && current.selectedIndex !== next.selectedIndex) {
        current.selectedIndex = next.selectedIndex;
      }
    } else if (current.nodeValue !== next.nodeValue) {
      current.nodeValue = next.nodeValue;
    }
  }
  while (parent.childNodes.length > index) parent.lastChild.remove();
}

class OnkyoLocalCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode:"open"});
    this._editing = false;
    this._editingProcessing = false;
    this._advancedOpen = false;
    this._pending = new Map();
    this._error = "";
    this._template = document.createElement("template");
    this._body = document.createElement("ha-card");
    this.shadowRoot.appendChild(this._body);
  }

  _updateBody(markup) {
    this._template.innerHTML = markup;
    updateChildren(this._body, this._template.content);
  }

  setConfig(config) {
    if (!config.entity?.startsWith("media_player.")) throw new Error("Укажите entity: media_player вашего Onkyo");
    this._clearPending();
    this._editing = this._editingProcessing = false;
    this._config = config;
    this._scope = undefined;
    this._processingScope = undefined;
    this._signature = null;
    this._render(true);
  }

  set hass(value) {
    this._hass = value;
    this._reconcilePending();
    this._render();
  }

  connectedCallback() { this._render(true); }
  disconnectedCallback() { this._clearPending(); this._editing = false; this._editingProcessing = false; }
  getCardSize() { return Math.ceil((this.offsetHeight || 500) / 50); }
  getGridOptions() { return {columns:12, rows:"auto", min_columns:6}; }

  static getStubConfig(hass) {
    const entity = Object.keys(hass.states).find(key => key.startsWith("media_player.") && hass.states[key].attributes.onkyo_control === "receiver");
    return {type:"custom:onkyo-local-card", entity:entity || "media_player.onkyo"};
  }

  _removePending(id, request = this._pending.get(id)) {
    if (!request || this._pending.get(id) !== request) return;
    window.clearTimeout(request.timer);
    this._pending.delete(id);
  }

  _clearPending() { for (const id of this._pending.keys()) this._removePending(id); }

  _reconcilePending() {
    if (!this._hass || !this._config) return;
    const player = this._hass.states[this._config.entity];
    const scope = JSON.stringify([player?.attributes.onkyo_receiver, player?.state, player?.attributes.source]);
    if (this._scope !== undefined && scope !== this._scope) {
      this._clearPending();
      this._editing = false;
    }
    this._scope = scope;
    const processingScope = JSON.stringify([scope, player?.attributes.onkyo_processing_context]);
    if (this._processingScope !== undefined && processingScope !== this._processingScope) {
      for (const [id, request] of this._pending) if (request.processing) this._removePending(id, request);
      if (this._editingProcessing) this._editing = this._editingProcessing = false;
    }
    this._processingScope = processingScope;
    for (const [id, request] of this._pending) {
      const entity = this._hass.states[id];
      const confirmed = typeof request.value === "number" ? Number(entity?.state) === request.value : entity?.state === request.value;
      const reported = entity !== request.initialState || entity?.last_updated !== request.initialUpdated || entity?.state !== request.initialValue;
      if (!usable(entity) || player?.state !== "on" || (confirmed && reported)) this._removePending(id, request);
    }
  }

  async _service(domain, action, data, request = null) {
    try {
      this._error = "";
      await this._hass.callService(domain, action, data);
    } catch (error) {
      // An older request may fail after a newer gesture has already succeeded.
      if (!request || this._pending.get(data.entity_id) === request) {
        if (request) this._removePending(data.entity_id, request);
        this._error = error?.message || String(error);
      }
    }
    this._reconcilePending();
    this._render();
  }

  _commitSlider(slider) {
    this._editing = false;
    this._editingProcessing = false;
    const id = slider.dataset.number;
    const stale = slider._gestureScope !== undefined && slider._gestureScope !== this._sliderScope(slider);
    delete slider._gestureScope;
    if (stale || !slider.isConnected || !usable(this._hass.states[id]) || this._hass.states[this._config.entity]?.state !== "on") {
      this._render(true);
      return;
    }
    const request = this._startPending(id, Number(slider.value));
    this._service("number", "set_value", {entity_id:id, value:request.value}, request);
    this._render(true);
  }

  _sliderScope(slider) { return slider.dataset.processing === "true" ? this._processingScope : this._scope; }

  _startPending(id, value) {
    this._removePending(id);
    const entity = this._hass.states[id];
    const request = {value, processing:processingKeys.has(entity?.attributes.onkyo_control),
      initialState:entity, initialUpdated:entity?.last_updated, initialValue:entity?.state, timer:null};
    this._pending.set(id, request);
    request.timer = window.setTimeout(() => {
      if (this._pending.get(id) !== request) return;
      this._removePending(id, request);
      this._error = "Ресивер не подтвердил значение. Показано текущее состояние.";
      this._render(true);
    }, 10000);
    return request;
  }

  _commitProcessingSelect(select) {
    const id = select.dataset.processingSelect, entity = this._hass.states[id];
    if (!select.isConnected || select.disabled || !usable(entity) || this._hass.states[this._config.entity]?.state !== "on"
        || !entity.attributes.options?.includes(select.value)) { this._render(true); return; }
    if (select.value === entity.state && !this._pending.has(id)) { this._render(); return; }
    const request = this._startPending(id, select.value);
    this._service("select", "select_option", {entity_id:id, option:request.value}, request);
    this._render(true);
  }

  _toggleProcessing(button) {
    const id = button.dataset.processingSwitch, entity = this._hass.states[id];
    if (button.disabled || !usable(entity) || this._hass.states[this._config.entity]?.state !== "on") return;
    const current = this._pending.get(id)?.value ?? entity.state;
    const request = this._startPending(id, current === "on" ? "off" : "on");
    this._service("switch", request.value === "on" ? "turn_on" : "turn_off", {entity_id:id}, request);
    this._render(true);
  }

  _processingHint(entity, fallback) {
    return escapeHtml(!usable(entity) ? entity?.attributes.onkyo_unavailable_reason || "Недоступно" :
      this._pending.has(entity.entity_id) ? "Ожидание подтверждения…" : fallback);
  }

  _processingSelect(entity, label, hint) {
    if (!entity) return "";
    const pending = this._pending.get(entity.entity_id), value = pending?.value ?? entity.state;
    const enabled = usable(entity) && this._hass.states[this._config.entity]?.state === "on";
    const options = (entity.attributes.options || []).map(option => `<option value="${escapeHtml(option)}" ${value === option ? "selected" : ""}>${escapeHtml(option)}</option>`).join("");
    return `<div class="processing-control" aria-busy="${!!pending}"><label class="advanced-label">${escapeHtml(label)}<select data-processing-select="${escapeHtml(entity.entity_id)}" aria-label="${escapeHtml(label)}" ${enabled ? "" : "disabled"}>${usable(entity) ? "" : '<option value="">—</option>'}${options}</select></label><p class="hint">${this._processingHint(entity,hint)}</p></div>`;
  }

  _processingSwitch(entity, label, hint) {
    if (!entity) return "";
    const pending = this._pending.get(entity.entity_id), value = pending?.value ?? entity.state;
    const enabled = usable(entity) && this._hass.states[this._config.entity]?.state === "on";
    return `<div class="processing-control" aria-busy="${!!pending}"><div class="optimizer"><span class="advanced-label">${escapeHtml(label)}</span><button data-processing-switch="${escapeHtml(entity.entity_id)}" aria-label="${escapeHtml(label)}" aria-pressed="${value === "on"}" ${enabled ? "" : "disabled"}><span>${usable(entity) ? value === "on" ? "Включён" : "Выключен" : "Недоступен"}</span></button></div><p class="hint">${this._processingHint(entity,hint)}</p></div>`;
  }

  _avSync(controls) {
    const entity = controls.av_sync;
    if (!entity) return "";
    const value = Number.parseFloat(entity.state), enabled = usable(entity) && Number.isFinite(value) && this._hass.states[this._config.entity]?.state === "on";
    const step = (role, label) => `<button class="step" data-avsync="${escapeHtml(controls[role]?.entity_id || "")}" aria-label="${label === "−" ? "Уменьшить" : "Увеличить"} задержку звука" ${enabled && controls[role] && controls[role].state !== "unavailable" ? "" : "disabled"}>${label}</button>`;
    return `<div class="processing-control"><span class="advanced-label">A/V Sync</span><div class="av-sync">${step("av_sync_down","−")}<output>${enabled ? escapeHtml(value) + " мс" : "—"}</output>${step("av_sync_up","+")}</div><p class="hint">${this._processingHint(entity,"Задержка звука")}</p></div>`;
  }

  _slider(entity, label, unit = "дБ", volume = false) {
    if (!entity) return "";
    const min = Number(entity.attributes.min ?? 0), max = Number(entity.attributes.max ?? 100);
    const step = Number(entity.attributes.step ?? 1), pending = this._pending.get(entity.entity_id);
    const value = pending?.value ?? Number.parseFloat(entity.state);
    const enabled = usable(entity) && Number.isFinite(value) && this._hass.states[this._config.entity]?.state === "on";
    const bound = value => value > 0 && unit ? "+" + value : String(value);
    const disabled = enabled ? "" : "disabled";
    const buttons = action => `<button class="step" data-volume="${action}" ${disabled} aria-label="${action === "volume_down" ? "Тише" : "Громче"}">${action === "volume_down" ? "−" : "+"}</button>`;
    return `<div class="slider-row ${pending ? "pending" : ""}" aria-busy="${!!pending}">
      <div class="slider-title"><span>${escapeHtml(label)}</span><output>${enabled ? escapeHtml(levelText(value,unit)) : "—"}</output></div>
      <div class="range ${volume ? "volume-range" : ""}">${volume ? buttons("volume_down") : `<span>${escapeHtml(bound(min))}</span>`}
      <input type="range" aria-label="${escapeHtml(label)}" data-number="${escapeHtml(entity.entity_id)}" data-unit="${escapeHtml(unit)}"
      data-processing="${processingKeys.has(entity.attributes.onkyo_control)}"
      min="${min}" max="${max}" step="${step}" value="${enabled ? value : (min+max)/2}" ${disabled}>
      ${volume ? buttons("volume_up") : `<span>${escapeHtml(bound(max))}</span>`}</div></div>`;
  }

  _render(force = false) {
    if (!this._hass || !this._config || this._editing) return;
    this._advancedOpen = this.shadowRoot.querySelector("details.advanced")?.open ?? this._advancedOpen;
    const player = this._hass.states[this._config.entity];
    if (!player) {
      this._signature = null;
      this._updateBody(`<div style="padding:16px">Не найдена сущность ${escapeHtml(this._config.entity)}</div>`);
      return;
    }
    const receiver = player.attributes.onkyo_receiver, controls = Object.create(null);
    for (const entity of Object.values(this._hass.states)) {
      if (receiver && entity.attributes.onkyo_receiver === receiver) controls[entity.attributes.onkyo_control] = entity;
    }
    const signature = JSON.stringify([player, Object.values(controls), [...this._pending].map(([id,p])=>[id,p.value]), this._error, this._advancedOpen]);
    if (!force && signature === this._signature) return;
    this._signature = signature;
    const connected = usable(player), on = connected && player.state === "on", muted = !!player.attributes.is_volume_muted;
    const modes = [["movie","MOVIE"],["music","MUSIC"],["game","GAME"],["stereo","STEREO"]].map(([key,label]) => {
      const entity = controls[key];
      return `<button data-mode="${escapeHtml(entity?.entity_id || "")}" ${on && entity && entity.state !== "unavailable" ? "" : "disabled"}><span>${label}</span></button>`;
    }).join("");
    const tone = this._slider(controls.treble,"Treble") + this._slider(controls.bass,"Bass");
    const levels = this._slider(controls.center,"Center") + this._slider(controls.subwoofer,"Subwoofer");
    const input = controls.input, optimizer = controls.optimizer;
    const options = (input?.attributes.options || []).map(option => `<option ${input.state === option ? "selected" : ""} value="${escapeHtml(option)}">${escapeHtml(option)}</option>`).join("");
    const mode = usable(controls.listening_mode) ? controls.listening_mode.state : "—";
    const advanced = this._processingSelect(controls.accueq,"AccuEQ","Коррекция помещения")
      + this._processingSelect(controls.equalizer,"Equalizer","Сохранённые пресеты эквалайзера")
      + this._processingSwitch(controls.cinema_filter,"Cinema Filter","Смягчение высоких частот")
      + this._processingSelect(controls.late_night,"Late Night","Тихое прослушивание Dolby / DTS")
      + this._avSync(controls)
      + this._processingSwitch(controls.center_spread,"Center Spread","Расширение фронтальной сцены")
      + (controls.dialog_control ? `<div class="processing-control">${this._slider(controls.dialog_control,"Dialog Control")}<p class="hint">${this._processingHint(controls.dialog_control,"Усиление диалогов DTS:X")}</p></div>` : "");
    const muteIcon = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M4 9h4l5-4v14l-5-4H4z"/>${muted ? '<path d="m17 9 5 6m0-6-5 6"/>' : '<path d="M17 8c3 2 3 6 0 8m2-11c5 4 5 10 0 14"/>'}</svg>`;
    if (!this._style) {
      this._style = document.createElement("style");
      this._style.textContent = `
      :host{display:block;container-type:inline-size}*{box-sizing:border-box}ha-card{display:block;background:#121212;color:#ddd;padding:12px;border:1px solid #393939;border-radius:14px;box-shadow:none;font-family:var(--primary-font-family,Arial,sans-serif)}
      .header{display:grid;grid-template-columns:minmax(0,1fr) 34px 34px;gap:6px;align-items:center;margin-bottom:8px}.identity{min-width:0}h1{font-size:16px;line-height:20px;font-weight:500;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;margin:0}
      .status{font-size:10px;line-height:14px;color:#999;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.status::before{content:"";display:inline-block;width:5px;height:5px;border-radius:50%;background:#666;margin-right:5px}.status.on::before{background:#9abd9e}
      button,select{background:#363636;color:#ddd;border:1px solid transparent;border-radius:5px;font:inherit;min-width:0;cursor:pointer}button{height:30px;padding:0 6px;font-size:11px;line-height:1;overflow:hidden}button>span{display:block;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}button:disabled,select:disabled{color:#777;cursor:default}button:hover:enabled{background:#444}button:focus-visible,select:focus-visible,input:focus-visible{outline:2px solid #aaa;outline-offset:2px}
      .icon-button{width:34px;height:34px;padding:6px;font-size:22px;display:grid;place-items:center}.icon-button[aria-pressed=true]{border-color:#777;background:#454545}.icon-button svg{width:20px;height:20px;fill:none;stroke:currentColor;stroke-width:1.6;stroke-linecap:round;stroke-linejoin:round}
      .panel{background:#262626;padding:10px;border-radius:6px;margin-top:8px;min-width:0}h2{font-size:10px;font-weight:500;line-height:14px;letter-spacing:.6px;color:#bbb;margin:0}.slider-row{min-width:0}.slider-row+.slider-row{margin-top:8px}.slider-title{display:flex;justify-content:space-between;align-items:center;gap:4px;font-size:12px;line-height:16px;min-width:0}.slider-title>span{overflow:hidden;text-overflow:ellipsis;white-space:nowrap}output{flex:0 0 48px;text-align:right;font-size:11px;line-height:16px;font-variant-numeric:tabular-nums;color:#ddd}.pending output{color:#aaa}
      .range{display:grid;grid-template-columns:22px minmax(0,1fr) 22px;gap:4px;align-items:center;height:26px;color:#999;font-size:9px;line-height:12px}.range>span:last-child{text-align:right}.volume-range{grid-template-columns:28px minmax(0,1fr) 28px;gap:8px;height:30px;margin-top:2px}.step{width:28px;height:28px;font-size:20px;padding:0}
      input[type=range]{appearance:none;-webkit-appearance:none;min-width:0;width:100%;height:26px;background:transparent;cursor:pointer;margin:0;touch-action:pan-y}input[type=range]:disabled{cursor:default}input[type=range]::-webkit-slider-runnable-track{height:3px;background:#656565;border-radius:3px}input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:14px;height:14px;margin-top:-5.5px;border:0;border-radius:50%;background:#eee}input[type=range]::-moz-range-track{height:3px;background:#656565}input[type=range]::-moz-range-thumb{width:14px;height:14px;border:0;border-radius:50%;background:#eee}input[type=range]:disabled::-webkit-slider-thumb{background:#777}input[type=range]:disabled::-moz-range-thumb{background:#777}
      .source-row{display:grid;grid-template-columns:34px minmax(0,1fr);align-items:center;gap:8px;margin-top:8px;font-size:11px;color:#aaa}select{width:100%;height:28px;font-size:12px;padding:0 7px;text-overflow:ellipsis}
      .mode-header{display:grid;grid-template-columns:auto minmax(0,1fr);gap:10px;align-items:center;min-height:20px}.mode-name{font-size:13px;font-weight:400;line-height:20px;height:20px;text-align:right;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.modes{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:4px;margin-top:8px}.modes button{width:100%;height:28px;padding:0 2px;font-size:10px}
      .audio-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:8px}.audio-grid h2{margin-bottom:8px}.audio-grid .panel{margin-top:8px}.audio-grid .range{grid-template-columns:19px minmax(0,1fr) 19px;gap:3px}
      .optimizer{display:grid;grid-template-columns:minmax(0,1fr) 88px;gap:8px;align-items:center;min-height:28px}.optimizer button{width:88px;height:28px;padding:0 4px;font-size:11px}.optimizer button[aria-pressed=true]{border-color:#777;background:#454545}.hint{font-size:9px;line-height:13px;color:#929292;margin:6px 0 0}.error{font-size:11px;line-height:15px;color:#ffb4a9;margin-top:8px}
      details.advanced{padding:0;overflow:clip}details.advanced>summary{list-style:none;padding:10px;font-size:12px;line-height:20px;cursor:pointer;display:flex;align-items:center;justify-content:space-between;gap:8px}details.advanced>summary::-webkit-details-marker{display:none}details.advanced>summary::after{content:"⌄";font-size:18px;line-height:20px;transform:rotate(0deg)}details.advanced[open]>summary::after{transform:rotate(180deg)}details.advanced>summary:focus-visible{outline:2px solid #aaa;outline-offset:-3px;border-radius:6px}.advanced-grid{display:grid;grid-template-columns:minmax(0,1fr);gap:8px;padding:0 10px 10px}.processing-control{min-width:0;background:#2d2d2d;border-radius:5px;padding:8px}.advanced-label{display:block;font-size:12px;line-height:16px;min-width:0}.advanced-label select{display:block;margin-top:6px}.processing-control .hint{margin-top:4px}.av-sync{display:grid;grid-template-columns:28px minmax(0,1fr) 28px;gap:8px;align-items:center;margin-top:4px;height:28px}.av-sync output{width:auto;text-align:center}.processing-control .optimizer{gap:4px}.processing-control .optimizer .advanced-label{font-size:11px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}@container(min-width:420px){.advanced-grid{grid-template-columns:repeat(2,minmax(0,1fr))}}
      @container(max-width:300px){ha-card{padding:10px}h1{font-size:14px}.audio-grid{grid-template-columns:minmax(0,1fr)}.mode-header{gap:6px}.mode-name{font-size:11px}.modes button{font-size:9px}}`;
      this.shadowRoot.prepend(this._style);
    }
    this._updateBody(`
      <div class="header"><div class="identity"><h1 title="${escapeHtml(this._config.title || player.attributes.friendly_name || "ONKYO")}">${escapeHtml(this._config.title || player.attributes.friendly_name || "ONKYO")}</h1><div class="status ${on ? "on" : ""}">${connected ? (on ? "Включён" : "Режим ожидания") : "Нет подключения"}</div></div>
        <button class="icon-button" data-power aria-pressed="${on}" aria-label="${on ? "Выключить ресивер" : "Включить ресивер"}" title="${on ? "Выключить ресивер" : "Включить ресивер"}" ${connected ? "" : "disabled"}><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3v9M6 6a9 9 0 1 0 12 0"/></svg></button>
        <button class="icon-button" data-mute aria-pressed="${muted}" aria-label="${muted ? "Вернуть звук" : "Без звука"}" title="${muted ? "Вернуть звук" : "Без звука"}" ${on ? "" : "disabled"}>${muteIcon}</button></div>
      ${controls.volume || input ? `<div class="panel primary">${this._slider(controls.volume,"Громкость","",true)}${input ? `<div class="source-row"><span>Вход</span><select data-input="${escapeHtml(input.entity_id)}" ${usable(input) ? "" : "disabled"} aria-label="Вход">${usable(input) ? "" : '<option value="">—</option>'}${options}</select></div>` : ""}</div>` : ""}
      <div class="panel listening"><div class="mode-header"><h2>LISTENING MODE</h2><div class="mode-name" title="${escapeHtml(mode)}">${escapeHtml(mode)}</div></div><div class="modes">${modes}</div></div>
      <div class="audio-grid">${tone ? `<div class="panel"><h2>TONE</h2>${tone}</div>` : ""}${levels ? `<div class="panel"><h2>SPEAKER LEVEL</h2>${levels}</div>` : ""}</div>
      ${optimizer ? `<div class="panel"><div class="optimizer"><h2>MUSIC OPTIMIZER</h2><button data-optimizer="${escapeHtml(optimizer.entity_id)}" aria-pressed="${optimizer.state === "on"}" ${usable(optimizer) ? "" : "disabled"}><span>${usable(optimizer) ? (optimizer.state === "on" ? "Включён" : "Выключен") : "Недоступен"}</span></button></div><p class="hint">TONE и MUSIC OPTIMIZER недоступны в Direct и Pure Audio.</p></div>` : ""}
      ${advanced ? `<details class="panel advanced" ${this._advancedOpen ? "open" : ""}><summary>Расширенные настройки</summary><div class="advanced-grid">${advanced}</div></details>` : ""}
      ${this._error ? `<div class="error">${escapeHtml(this._error)}</div>` : ""}
    `);

    this.shadowRoot.querySelector("[data-power]").onclick = () => this._service("media_player",on ? "turn_off" : "turn_on",{entity_id:this._config.entity});
    this.shadowRoot.querySelector("[data-mute]").onclick = () => this._service("media_player","volume_mute",{entity_id:this._config.entity,is_volume_muted:!muted});
    this.shadowRoot.querySelectorAll("[data-volume]").forEach(button => button.onclick = () => this._service("media_player",button.dataset.volume,{entity_id:this._config.entity}));
    this.shadowRoot.querySelectorAll("[data-mode]").forEach(button => button.onclick = () => this._service("button","press",{entity_id:button.dataset.mode}));
    const inputSelect = this.shadowRoot.querySelector("[data-input]");
    if (inputSelect) inputSelect.onchange = () => this._service("select","select_option",{entity_id:inputSelect.dataset.input,option:inputSelect.value});
    const optimizerButton = this.shadowRoot.querySelector("[data-optimizer]");
    if (optimizerButton) optimizerButton.onclick = () => this._service("switch",optimizer.state === "on" ? "turn_off" : "turn_on",{entity_id:optimizer.entity_id});
    this.shadowRoot.querySelectorAll("[data-processing-select]").forEach(select => select.onchange = () => this._commitProcessingSelect(select));
    this.shadowRoot.querySelectorAll("[data-processing-switch]").forEach(button => button.onclick = () => this._toggleProcessing(button));
    this.shadowRoot.querySelectorAll("[data-avsync]").forEach(button => button.onclick = () => {if(!button.disabled) this._service("button","press",{entity_id:button.dataset.avsync});});
    this.shadowRoot.querySelectorAll("[data-number]").forEach(slider => {
      const originalValue = slider.value;
      slider.onpointerdown = () => {this._editing = true; this._editingProcessing=slider.dataset.processing === "true"; slider._gestureScope=this._sliderScope(slider);};
      slider.oninput = () => {
        this._editing = true;
        this._editingProcessing=slider.dataset.processing === "true";
        if (slider._gestureScope === undefined) slider._gestureScope=this._sliderScope(slider);
        slider.closest(".slider-row").querySelector("output").textContent = levelText(Number(slider.value),slider.dataset.unit);
      };
      slider.onchange = () => this._commitSlider(slider);
      slider.onpointerup = () => {if(this._editing && slider.value === originalValue) {this._editing=this._editingProcessing=false; delete slider._gestureScope; this._render(true);}};
      slider.onpointercancel = () => {this._editing=this._editingProcessing=false; delete slider._gestureScope; this._render(true);};
      slider.onblur = () => {if(this._editing) {this._editing=this._editingProcessing=false; delete slider._gestureScope; this._render(true);}};
    });
  }
}

if (!customElements.get("onkyo-local-card")) customElements.define("onkyo-local-card",OnkyoLocalCard);
window.customCards = window.customCards || [];
if (!window.customCards.some(card => card.type === "onkyo-local-card")) {
  window.customCards.push({type:"onkyo-local-card",name:"Onkyo Local Control",description:"Компактный пульт Onkyo: питание, громкость, режимы, TONE и SPEAKER LEVEL"});
}
