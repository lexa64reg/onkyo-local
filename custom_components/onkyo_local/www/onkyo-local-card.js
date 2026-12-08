/* Onkyo Local Control card. No external JavaScript dependencies. */
const escapeHtml = (value) => String(value ?? "").replace(/[&<>"']/g, ch => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[ch]));
const usable = entity => entity && !["unknown", "unavailable"].includes(entity.state);

class OnkyoLocalCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({mode: "open"});
    this._editing = false;
    this._error = "";
  }

  setConfig(config) {
    if (!config.entity?.startsWith("media_player.")) throw new Error("Укажите entity: media_player вашего Onkyo");
    this._config = config;
    this._signature = null;
    this._render(true);
  }

  set hass(value) {
    this._hass = value;
    this._render();
  }

  getCardSize() { return 12; }
  getGridOptions() { return {columns: 12, rows: "auto", min_columns: 6}; }

  static getStubConfig(hass) {
    const entity = Object.keys(hass.states).find(key => key.startsWith("media_player.") && hass.states[key].attributes.onkyo_control === "receiver");
    return {type: "custom:onkyo-local-card", entity: entity || "media_player.onkyo"};
  }

  async _service(domain, action, data) {
    try {
      this._error = "";
      await this._hass.callService(domain, action, data);
    } catch (error) {
      this._error = error?.message || String(error);
    }
    this._render(true);
  }

  _slider(entity, label, unit = "дБ") {
    if (!entity) return "";
    const min = Number(entity.attributes.min ?? 0), max = Number(entity.attributes.max ?? 100);
    const step = Number(entity.attributes.step ?? 1);
    const value = Number.parseFloat(entity.state);
    const enabled = usable(entity) && Number.isFinite(value);
    const text = enabled ? `${value > 0 && unit ? "+" : ""}${value}${unit ? " " + unit : ""}` : "—";
    const bound = value => value > 0 && unit ? "+" + value : String(value);
    return `<div class="slider-row"><div class="slider-title">${escapeHtml(label)} <output>${escapeHtml(text)}</output></div>
      <div class="range"><span>${escapeHtml(bound(min))}</span><input type="range" aria-label="${escapeHtml(label)}" data-number="${escapeHtml(entity.entity_id)}" data-unit="${escapeHtml(unit)}"
      min="${min}" max="${max}" step="${step}" value="${enabled ? value : (min+max)/2}" ${enabled ? "" : "disabled"}><span>${escapeHtml(bound(max))}</span></div></div>`;
  }

  _render(force = false) {
    if (!this._hass || !this._config || this._editing) return;
    const player = this._hass.states[this._config.entity];
    if (!player) {
      this.shadowRoot.innerHTML = `<ha-card><div style="padding:16px">Не найдена сущность ${escapeHtml(this._config.entity)}</div></ha-card>`;
      return;
    }
    const receiver = player.attributes.onkyo_receiver;
    const controls = Object.create(null);
    for (const entity of Object.values(this._hass.states)) {
      if (receiver && entity.attributes.onkyo_receiver === receiver) controls[entity.attributes.onkyo_control] = entity;
    }
    const signature = JSON.stringify([player, Object.values(controls), this._error]);
    if (!force && signature === this._signature) return;
    this._signature = signature;
    const connected = usable(player), on = connected && player.state === "on";
    const muted = !!player.attributes.is_volume_muted;
    const modes = [["movie","MOVIE"],["music","MUSIC"],["game","GAME"],["stereo","STEREO"]].map(([key,label]) => {
      const entity = controls[key];
      // A HA button is "unknown" until its first press, but is available.
      return `<button data-mode="${escapeHtml(entity?.entity_id || "")}" ${on && entity && entity.state !== "unavailable" ? "" : "disabled"}>${label}</button>`;
    }).join("");
    const tone = this._slider(controls.treble, "Treble") + this._slider(controls.bass, "Bass");
    const levels = this._slider(controls.center, "Center Level") + this._slider(controls.subwoofer, "Subwoofer Level");
    const input = controls.input;
    const optimizer = controls.optimizer;
    const sourceOptions = (input?.attributes.options || []).map(option => `<option ${input.state === option ? "selected" : ""} value="${escapeHtml(option)}">${escapeHtml(option)}</option>`).join("");
    this.shadowRoot.innerHTML = `<style>
      :host{display:block}ha-card{background:#101010;color:#ddd;padding:16px;border:1px solid #3c3c3c;border-radius:16px;box-shadow:none;font-family:var(--primary-font-family,Arial,sans-serif)}
      h1{font-size:23px;font-weight:300;margin:0 0 12px}.status{font-size:12px;color:#a8a8a8;margin-bottom:12px}.toolbar{display:flex;gap:6px;align-items:center}
      button,select{background:#393939;color:#ddd;border:0;border-radius:2px;font:inherit;padding:12px;cursor:pointer}button:disabled,select:disabled{color:#777;cursor:default}button:hover:enabled{background:#4a4a4a}
      .toolbar button{flex:1}.panel{background:#282828;margin-top:12px;padding:18px;border-radius:4px}h2{font-size:17px;font-weight:300;margin:0 0 18px;letter-spacing:.5px}
      .mode-name{text-align:center;min-height:24px;margin:6px 0 18px;font-size:19px;font-weight:300}.modes{display:grid;grid-template-columns:repeat(4,1fr);gap:2px;margin:0 -6px -6px}.modes button{padding:16px 2px;font-weight:300}
      .slider-row{margin:12px 0 20px}.slider-row:last-child{margin-bottom:4px}.slider-title{text-align:center;font-size:17px;font-weight:300;margin-bottom:12px}output{color:#bbb;font-size:13px;margin-left:8px}
      .range{display:grid;grid-template-columns:36px 1fr 36px;gap:10px;align-items:center;color:#bbb;font-size:13px}.range span:last-child{text-align:right}
      input[type=range]{appearance:none;-webkit-appearance:none;width:100%;height:28px;background:transparent;cursor:pointer;margin:0}input[type=range]:disabled{cursor:default}
      input[type=range]::-webkit-slider-runnable-track{height:3px;background:#666}input[type=range]::-webkit-slider-thumb{-webkit-appearance:none;width:16px;height:16px;margin-top:-6.5px;border:0;border-radius:50%;background:#fff}
      input[type=range]::-moz-range-track{height:3px;background:#666}input[type=range]::-moz-range-thumb{width:16px;height:16px;border:0;border-radius:50%;background:#fff}
      input[type=range]:disabled::-webkit-slider-thumb{background:#777}input[type=range]:disabled::-moz-range-thumb{background:#777}
      .optimizer{display:flex;justify-content:space-between;align-items:center}.optimizer h2{margin:0}.hint{font-size:11px;color:#aaa;margin:14px 0 0}.error{color:#ffb4a9;font-size:13px;margin-top:12px}select{width:100%;box-sizing:border-box}
    </style><ha-card>
      <h1>${escapeHtml(this._config.title || player.attributes.friendly_name || "ONKYO")}</h1>
      <div class="status">${connected ? (on ? "Включён" : "Режим ожидания") : "Нет подключения"}</div>
      <div class="toolbar"><button data-power ${connected ? "" : "disabled"}>${on ? "⏻ Выключить" : "⏻ Включить"}</button>
      <button data-volume="volume_down" ${on ? "" : "disabled"}>−</button><button data-volume="volume_up" ${on ? "" : "disabled"}>+</button>
      <button data-mute ${on ? "" : "disabled"}>${muted ? "Вернуть звук" : "Без звука"}</button></div>
      ${controls.volume ? `<div class="panel">${this._slider(controls.volume, "Громкость", "")}</div>` : ""}
      ${input ? `<div class="panel"><select data-input="${escapeHtml(input.entity_id)}" ${usable(input) ? "" : "disabled"} aria-label="Вход">${usable(input) ? "" : '<option value="">—</option>'}${sourceOptions}</select></div>` : ""}
      <div class="panel"><h2>LISTENING MODE</h2><div class="mode-name">${escapeHtml(usable(controls.listening_mode) ? controls.listening_mode.state : "—")}</div><div class="modes">${modes}</div></div>
      ${tone ? `<div class="panel"><h2>TONE</h2>${tone}</div>` : ""}
      ${levels ? `<div class="panel"><h2>SPEAKER LEVEL</h2>${levels}<p class="hint">Временные уровни: сбрасываются при переходе в ожидание.</p></div>` : ""}
      ${optimizer ? `<div class="panel"><div class="optimizer"><h2>MUSIC OPTIMIZER</h2><button data-optimizer="${escapeHtml(optimizer.entity_id)}" ${usable(optimizer) ? "" : "disabled"}>${usable(optimizer) ? (optimizer.state === "on" ? "Включён" : "Выключен") : "Недоступен"}</button></div><p class="hint">TONE и MUSIC OPTIMIZER недоступны в Direct и Pure Audio.</p></div>` : ""}
      ${this._error ? `<div class="error">${escapeHtml(this._error)}</div>` : ""}
    </ha-card>`;

    this.shadowRoot.querySelector("[data-power]").onclick = () => this._service("media_player", on ? "turn_off" : "turn_on", {entity_id:this._config.entity});
    this.shadowRoot.querySelectorAll("[data-volume]").forEach(button => button.onclick = () => this._service("media_player", button.dataset.volume, {entity_id:this._config.entity}));
    this.shadowRoot.querySelector("[data-mute]").onclick = () => this._service("media_player", "volume_mute", {entity_id:this._config.entity, is_volume_muted:!muted});
    this.shadowRoot.querySelectorAll("[data-mode]").forEach(button => button.onclick = () => this._service("button", "press", {entity_id:button.dataset.mode}));
    const inputSelect = this.shadowRoot.querySelector("[data-input]");
    if (inputSelect) inputSelect.onchange = () => this._service("select", "select_option", {entity_id:inputSelect.dataset.input, option:inputSelect.value});
    const optimizerButton = this.shadowRoot.querySelector("[data-optimizer]");
    if (optimizerButton) optimizerButton.onclick = () => this._service("switch", optimizer.state === "on" ? "turn_off" : "turn_on", {entity_id:optimizer.entity_id});
    this.shadowRoot.querySelectorAll("[data-number]").forEach(slider => {
      slider.oninput = () => {
        this._editing = true;
        const value = Number(slider.value), unit = slider.dataset.unit;
        slider.closest(".slider-row").querySelector("output").textContent = `${value > 0 && unit ? "+" : ""}${value}${unit ? " " + unit : ""}`;
      };
      slider.onchange = () => {
        this._editing = false;
        this._service("number", "set_value", {entity_id:slider.dataset.number, value:Number(slider.value)});
      };
      slider.onpointercancel = () => {this._editing=false; this._render(true);};
      slider.onblur = () => {if(this._editing) {this._editing=false; this._render(true);}};
    });
  }
}

if (!customElements.get("onkyo-local-card")) customElements.define("onkyo-local-card", OnkyoLocalCard);
window.customCards = window.customCards || [];
if (!window.customCards.some(card => card.type === "onkyo-local-card")) {
  window.customCards.push({type:"onkyo-local-card", name:"Onkyo Local Control", description:"Пульт Onkyo: питание, громкость, режимы, TONE и SPEAKER LEVEL"});
}
