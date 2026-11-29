/* =============================================================================
   trackskins — SPA без сборки.
   API: FastAPI из этого же репозитория (см. src/main.py).
   ========================================================================== */

(() => {
  'use strict';

  /* ---------------------------------------------------------------------------
     Константы
     ------------------------------------------------------------------------ */

  const STORAGE_KEYS = {
    token: 'trackskins.token',
    theme: 'trackskins.theme',
    catalog: 'trackskins.catalog.v2',
  };

  const MARKETS = {
    steam: { label: 'Steam', short: 'ST', logo: 'assets/steam.png', color: '#1b2838', host: 'steamcommunity.com' },
    csfloat: { label: 'CSFloat', short: 'CSF', logo: 'assets/csfloat.png', color: '#7d828e', host: 'csfloat.com' },
    lis_skins: { label: 'Lis-Skins', short: 'LS', logo: 'assets/lis-skins.png', color: '#ff6a00', host: 'lis-skins.com' },
  };
  const MARKET_ORDER = ['steam', 'csfloat', 'lis_skins'];

  const PRICE_TTL = 90 * 1000;
  const TELEGRAM_LINK_TTL = 5 * 60 * 1000;
  const CATALOG_TTL = 24 * 60 * 60 * 1000;

  const POPULAR_SKINS = [
    { label: 'AK-47 | Redline (FT)', name: 'AK-47 | Redline (Field-Tested)' },
    { label: 'AWP | Asiimov (FT)', name: 'AWP | Asiimov (Field-Tested)' },
    { label: 'M4A1-S | Printstream (MW)', name: 'M4A1-S | Printstream (Minimal Wear)' },
    { label: 'Desert Eagle | Printstream (FT)', name: 'Desert Eagle | Printstream (Field-Tested)' },
    { label: 'USP-S | Kill Confirmed (MW)', name: 'USP-S | Kill Confirmed (Minimal Wear)' },
    { label: 'Glock-18 | Fade (FN)', name: 'Glock-18 | Fade (Factory New)' },
    { label: 'AWP | Dragon Lore (FT)', name: 'AWP | Dragon Lore (Field-Tested)' },
    { label: 'Karambit | Doppler (FN)', name: 'Karambit | Doppler (Factory New)' },
    { label: 'Butterfly Knife | Slaughter (MW)', name: 'Butterfly Knife | Slaughter (Minimal Wear)' },
    { label: 'M4A4 | Howl (FN)', name: 'M4A4 | Howl (Factory New)' },
    { label: 'AK-47 | Fire Serpent (MW)', name: 'AK-47 | Fire Serpent (Minimal Wear)' },
    { label: "Sport Gloves | Pandora's Box (FT)", name: "Sport Gloves | Pandora's Box (Field-Tested)" },
  ];

  const CONDITION_SHORT = {
    'Factory New': 'FN',
    'Minimal Wear': 'MW',
    'Field-Tested': 'FT',
    'Well-Worn': 'WW',
    'Battle-Scarred': 'BS',
  };

  const RARITY_COLORS = {
    'consumer grade': '#b0c3d9',
    'industrial grade': '#5e98d9',
    'mil-spec grade': '#4b69ff',
    restricted: '#8847ff',
    classified: '#d32ce6',
    covert: '#eb4b4b',
    contraband: '#e4ae39',
    extraordinary: '#e4ae39',
  };

  const RARITY_LABELS = {
    'consumer grade': 'Потребительский класс',
    'industrial grade': 'Промышленное качество',
    'mil-spec grade': 'Армейское качество',
    restricted: 'Запрещённое',
    classified: 'Засекреченное',
    covert: 'Тайное',
    contraband: 'Контрабанда',
    extraordinary: 'Экстраординарное',
  };

  const WEAPON_CATEGORIES = {
    'Винтовка': ['ak-47', 'aug', 'awp', 'famas', 'g3sg1', 'galil ar', 'm4a1-s', 'm4a4', 'scar-20', 'sg 553', 'ssg 08'],
    'Пистолет': ['cz75-auto', 'desert eagle', 'dual berettas', 'five-seven', 'glock-18', 'p2000', 'p250', 'r8 revolver', 'tec-9', 'usp-s'],
    'ПП': ['mac-10', 'mp5-sd', 'mp7', 'mp9', 'p90', 'pp-bizon', 'ump-45'],
    'Дробовик': ['mag-7', 'nova', 'sawed-off', 'xm1014'],
    'Пулемёт': ['m249', 'negev'],
  };

  const STATUS_MESSAGES = {
    0: 'Не удалось подключиться к серверу. Проверьте, что API запущен.',
    400: 'Проверьте введённые данные.',
    401: 'Нужно войти в аккаунт.',
    403: 'Доступ запрещён.',
    404: 'Не найдено.',
    409: 'Такие данные уже используются.',
    422: 'Проверьте введённые данные.',
    429: 'Слишком много запросов. Подождите немного.',
    500: 'Ошибка на сервере. Попробуйте позже.',
    502: 'Сервер временно недоступен.',
    503: 'Сервер временно недоступен.',
  };

  /* ---------------------------------------------------------------------------
     Вспомогательные функции
     ------------------------------------------------------------------------ */

  const $ = (selector, root = document) => root.querySelector(selector);
  const $$ = (selector, root = document) => Array.from(root.querySelectorAll(selector));

  const ESCAPE_MAP = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };

  function escapeHtml(value) {
    return String(value ?? '').replace(/[&<>"']/g, (char) => ESCAPE_MAP[char]);
  }

  function icon(name, className = 'icon') {
    return `<svg class="${className}" aria-hidden="true" focusable="false"><use href="#i-${name}"></use></svg>`;
  }

  function toNumber(value) {
    const number = Number(value);
    return Number.isFinite(number) ? number : 0;
  }

  const usdFormatter = new Intl.NumberFormat('en-US', {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });

  function formatUSD(value) {
    return `$${usdFormatter.format(toNumber(value))}`;
  }

  function plural(count, forms) {
    const abs = Math.abs(count) % 100;
    const last = abs % 10;
    if (abs > 10 && abs < 20) return forms[2];
    if (last > 1 && last < 5) return forms[1];
    if (last === 1) return forms[0];
    return forms[2];
  }

  const relativeFormatter = new Intl.RelativeTimeFormat('ru', { numeric: 'auto' });
  const clockFormatter = new Intl.DateTimeFormat('ru-RU', { hour: '2-digit', minute: '2-digit' });

  function parseServerDate(value) {
    if (!value) return null;
    let raw = String(value);
    if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?$/.test(raw)) raw += 'Z';
    const date = new Date(raw);
    return Number.isNaN(date.getTime()) ? null : date;
  }

  function formatRelative(value) {
    const date = value instanceof Date ? value : parseServerDate(value);
    if (!date) return '';
    const diff = date.getTime() - Date.now();
    const abs = Math.abs(diff);
    if (abs < 45 * 1000) return 'только что';
    if (abs < 60 * 60 * 1000) return relativeFormatter.format(Math.round(diff / (60 * 1000)), 'minute');
    if (abs < 24 * 60 * 60 * 1000) return relativeFormatter.format(Math.round(diff / (60 * 60 * 1000)), 'hour');
    return relativeFormatter.format(Math.round(diff / (24 * 60 * 60 * 1000)), 'day');
  }

  function formatClock(value) {
    const date = value instanceof Date ? value : parseServerDate(value);
    return date ? clockFormatter.format(date) : '';
  }

  function splitSkinName(name) {
    const match = String(name ?? '').match(/^(.*?)\s*\(([^()]+)\)\s*$/);
    if (match) return { base: match[1].trim(), condition: match[2].trim() };
    return { base: String(name ?? '').trim(), condition: '' };
  }

  function shortCondition(condition) {
    return CONDITION_SHORT[condition] || condition;
  }

  function weaponCategory(weapon) {
    const name = String(weapon ?? '').trim().toLowerCase();
    if (name.includes('glove')) return 'Перчатки';
    if (/knife|bayonet|karambit|daggers|kukri|talon|ursus|stiletto|skeleton|falchion|navaja|bowie|nomad|survival|paracord/.test(name)) {
      return 'Нож';
    }

    for (const [category, weapons] of Object.entries(WEAPON_CATEGORIES)) {
      if (weapons.includes(name)) return category;
    }

    return String(weapon ?? '').trim() || 'Предмет';
  }

  function skinInitials(name) {
    const first = String(name ?? '')
      .split('|')[0]
      .replace(/^[★\s]+/, '')
      .replace(/^StatTrak™?\s+/i, '')
      .replace(/^Souvenir\s+/i, '')
      .trim();
    const words = first.split(/\s+/).filter(Boolean);
    if (words.length >= 2) {
      return `${words[0][0] || ''}${words[1][0] || ''}`.toUpperCase();
    }
    const primary = (words[0] || '?').split('-')[0].replace(/[^A-Za-zА-Яа-я0-9]/g, '');
    return (primary.slice(0, 3) || '?').toUpperCase();
  }

  function normalizeCatalogSearch(value) {
    return String(value ?? '')
      .toLowerCase()
      .replace(/[™★]/g, '')
      .replace(/\bft\b/g, 'field-tested')
      .replace(/\s+/g, ' ')
      .trim();
  }

  function normalizeCatalogItems(items) {
    return items
      .filter((item) => item && typeof item === 'object' && typeof item.market_hash_name === 'string')
      .map((item) => ({
        ...item,
        search_name: normalizeCatalogSearch(item.search_name || item.market_hash_name),
      }));
  }

  function fallbackCatalog() {
    return POPULAR_SKINS.map((skin, index) => {
      const { base, condition } = splitSkinName(skin.name);
      const [weapon, skinName] = base.split('|').map((part) => part.trim());
      return {
        id: index + 1,
        market_hash_name: skin.name,
        search_name: normalizeCatalogSearch(skin.name),
        weapon: weapon || null,
        skin_name: skinName || null,
        exterior: condition || null,
        stattrak: /^StatTrak™?\s/i.test(skin.name),
        souvenir: /^Souvenir\s/i.test(skin.name),
        image_url: null,
        steam_url: null,
        popularity_rank: index + 1,
      };
    });
  }

  function readCatalogCache() {
    const stored = storageGet(STORAGE_KEYS.catalog)
      || storageGet('trackskins.catalog');
    if (!stored) return null;

    try {
      const cache = JSON.parse(stored);
      if (!cache || !Array.isArray(cache.items)) return null;
      const savedAt = Number(cache.savedAt);
      const age = Date.now() - savedAt;
      return {
        items: normalizeCatalogItems(cache.items),
        fresh: Number.isFinite(savedAt) && age >= 0 && age < CATALOG_TTL,
      };
    } catch {
      return null;
    }
  }

  function writeCatalogCache(items) {
    storageSet(STORAGE_KEYS.catalog, JSON.stringify({
      savedAt: Date.now(),
      items,
    }));
  }

  function parsePriceInput(raw) {
    const normalized = String(raw ?? '').trim().replace(/\s+/g, '').replace(',', '.');
    if (!/^\d+(\.\d{1,2})?$/.test(normalized)) return null;
    const value = Number(normalized);
    if (!Number.isFinite(value) || value <= 0 || value > 99999999.99) return null;
    return value.toFixed(2);
  }

  function sanitizePriceValue(raw) {
    let result = '';
    let decimalSeen = false;
    for (const character of String(raw ?? '').replace(/,/g, '.')) {
      if (character >= '0' && character <= '9') {
        result += character;
      } else if (character === '.' && !decimalSeen) {
        result += character;
        decimalSeen = true;
      }
    }
    return result;
  }

  function sanitizePriceField(input) {
    const original = input.value;
    const caret = input.selectionStart ?? original.length;
    const sanitized = sanitizePriceValue(original);
    if (sanitized === original) return;

    const sanitizedPrefix = sanitizePriceValue(original.slice(0, caret));
    input.value = sanitized;
    input.setSelectionRange(sanitizedPrefix.length, sanitizedPrefix.length);
  }

  function safeUrl(raw) {
    try {
      const url = new URL(String(raw));
      if (url.protocol === 'http:' || url.protocol === 'https:') return escapeHtml(url.href);
    } catch {
      /* ignore */
    }
    return '#';
  }

  function storageGet(key) {
    try {
      return window.localStorage.getItem(key);
    } catch {
      return null;
    }
  }

  function storageSet(key, value) {
    try {
      window.localStorage.setItem(key, value);
    } catch {
      /* ignore */
    }
  }

  function storageRemove(key) {
    try {
      window.localStorage.removeItem(key);
    } catch {
      /* ignore */
    }
  }

  function getToken() {
    return storageGet(STORAGE_KEYS.token);
  }

  function setToken(token) {
    storageSet(STORAGE_KEYS.token, token);
  }

  function clearToken() {
    storageRemove(STORAGE_KEYS.token);
  }

  function scrollTop() {
    window.scrollTo({ top: 0, behavior: 'smooth' });
  }

  /* ---------------------------------------------------------------------------
     API
     ------------------------------------------------------------------------ */

  class ApiError extends Error {
    constructor(message, status = 0, payload = null) {
      super(message);
      this.name = 'ApiError';
      this.status = status;
      this.payload = payload;
    }
  }

  function buildApiBases() {
    const bases = [];
    if (typeof window.__TRACKSKINS_API__ === 'string' && window.__TRACKSKINS_API__.trim()) {
      bases.push(window.__TRACKSKINS_API__.trim().replace(/\/+$/, ''));
    }
    if (/^https?:$/.test(window.location.protocol)) {
      bases.push(window.location.origin);
    }
    bases.push('http://127.0.0.1:8000', 'http://localhost:8000');
    return Array.from(new Set(bases));
  }

  const API_BASES = buildApiBases();
  let activeApiBase = API_BASES[0];

  function humanizeValidationDetail(detail) {
    const first = Array.isArray(detail) ? detail[0] : null;
    if (!first || typeof first !== 'object') return '';
    const message = String(first.msg || '');
    const location = Array.isArray(first.loc)
      ? first.loc.filter((part) => part !== 'body' && part !== 'query').join(' → ')
      : '';

    let readable = '';
    if (/at least (\d+) character/i.test(message)) {
      readable = `Минимум ${message.match(/at least (\d+) character/i)[1]} символа.`;
    } else if (/at most (\d+) character/i.test(message)) {
      readable = `Максимум ${message.match(/at most (\d+) character/i)[1]} символов.`;
    } else if (/greater than 0/i.test(message)) {
      readable = 'Значение должно быть больше нуля.';
    } else if (/decimal_places/i.test(message)) {
      readable = 'Не больше двух знаков после запятой.';
    } else if (/valid string/i.test(message)) {
      readable = 'Введите текст.';
    } else if (/Field required/i.test(message)) {
      readable = 'Заполните поле.';
    } else if (/valid decimal/i.test(message)) {
      readable = 'Введите число.';
    }

    if (readable) return location ? `${location}: ${readable}` : readable;
    return location ? `Проверьте поле «${location}».` : STATUS_MESSAGES[422];
  }

  function humanizeError(payload, status) {
    const detail = payload && typeof payload === 'object' ? payload.detail : null;

    if (typeof detail === 'string' && detail.trim()) {
      const known = {
        'Not Found': 'Не найдено.',
        Conflict: 'Такие данные уже используются.',
        Unauthorized: 'Нужно войти в аккаунт.',
        Forbidden: 'Доступ запрещён.',
      };
      return known[detail] || detail.trim();
    }

    if (Array.isArray(detail) && detail.length) {
      const readable = humanizeValidationDetail(detail);
      if (readable) return readable;
    }

    if (typeof payload === 'string' && payload.trim() && payload.length < 200) {
      return payload.trim();
    }

    return STATUS_MESSAGES[status] || 'Что-то пошло не так. Попробуйте ещё раз.';
  }

  async function request(path, { method = 'GET', body, auth = true } = {}) {
    const headers = { Accept: 'application/json' };
    if (body !== undefined) headers['Content-Type'] = 'application/json';

    const token = getToken();
    if (auth && token) headers.Authorization = `Bearer ${token}`;

    const candidates = [activeApiBase, ...API_BASES.filter((base) => base !== activeApiBase)];
    let lastNetworkError = null;

    for (const base of candidates) {
      let response;
      try {
        response = await fetch(`${base}${path}`, {
          method,
          headers,
          body: body === undefined ? undefined : JSON.stringify(body),
        });
      } catch (error) {
        lastNetworkError = error;
        continue;
      }

      activeApiBase = base;

      const text = await response.text();
      let payload = null;
      if (text) {
        try {
          payload = JSON.parse(text);
        } catch {
          payload = text;
        }
      }

      if (!response.ok) {
        const message = humanizeError(payload, response.status);
        if (response.status === 401 && auth) handleSessionExpired();
        throw new ApiError(message, response.status, payload);
      }

      return payload;
    }

    throw new ApiError(STATUS_MESSAGES[0], 0, lastNetworkError);
  }

  const api = {
    register: (username, password) =>
      request('/auth/register', { method: 'POST', body: { username, password }, auth: false }),
    login: (username, password) =>
      request('/auth/login', { method: 'POST', body: { username, password }, auth: false }),
    me: () => request('/auth/me'),
    telegramLink: () => request('/auth/telegram/link', { method: 'POST' }),
    popularCatalog: () => request('/catalog/popular?schema=2', { auth: false }),
    items: () => request('/items'),
    track: (payload) => request('/items/track', { method: 'POST', body: payload }),
    deleteItem: (id) => request(`/items/${id}`, { method: 'DELETE' }),
    updateTarget: (id, targetPrice) =>
      request(`/items/${id}`, { method: 'PATCH', body: { target_price: targetPrice } }),
    prices: (id) => request(`/items/${id}/prices`),
    updateMarkets: (id, markets) =>
      request(`/items/${id}/markets`, { method: 'PATCH', body: { markets } }),
  };

  /* ---------------------------------------------------------------------------
     Состояние
     ------------------------------------------------------------------------ */

  const state = {
    view: 'boot',
    authMode: 'login',
    user: null,
    items: [],
    catalog: fallbackCatalog(),
    itemsStatus: 'idle',
    itemsError: '',
    prices: new Map(),
    search: '',
    filter: 'all',
    sort: 'recent',
    theme: 'dark',
    gridRendered: false,
  };

  const busyKeys = new Set();
  let sessionToastAt = 0;
  let modalReturnFocus = null;
  let telegramLink = { value: '', at: 0 };
  let catalogSuggestions = [];
  let activeCatalogOption = -1;

  function findItem(id) {
    return state.items.find((item) => Number(item.item_id) === Number(id)) || null;
  }

  /* ---------------------------------------------------------------------------
     Цены: состояние и разметка
     ------------------------------------------------------------------------ */

  function getPriceState(item) {
    const cache = state.prices.get(Number(item.item_id));
    const target = toNumber(item.target_price);

    if (!cache || cache.status === 'idle') return { status: 'idle' };
    if (cache.status === 'loading') return { status: 'loading' };
    if (cache.status === 'error') return { status: 'error', error: cache.error };

    const prices = (cache.prices || []).filter((entry) => Number.isFinite(Number(entry.price)));
    if (!prices.length) return { status: 'error', error: 'Площадки не вернули цены.' };

    const best = prices.reduce((champion, entry) =>
      toNumber(entry.price) < toNumber(champion.price) ? entry : champion
    );
    const bestPrice = toNumber(best.price);
    const delta = target > 0 ? ((bestPrice - target) / target) * 100 : 0;

    return {
      status: 'ok',
      prices,
      best,
      bestPrice,
      delta,
      hit: bestPrice <= target,
      at: cache.at,
    };
  }

  function marketPillsHtml(markets) {
    const sources = Array.isArray(markets)
      ? markets
        .filter((source) => MARKETS[source])
        .sort((a, b) => MARKET_ORDER.indexOf(a) - MARKET_ORDER.indexOf(b))
      : [];
    if (!sources.length) return '<span class="tag">Площадки не выбраны</span>';
    return sources
      .map((source) => {
        const market = MARKETS[source];
        return `<span class="market-pill" title="${escapeHtml(market.label)}">
          <i style="--market-color:${market.color}"></i>${escapeHtml(market.label)}
        </span>`;
      })
      .join('');
  }

  function marketLogoHtml(source) {
    const market = MARKETS[source] || { short: String(source || '?').slice(0, 2).toUpperCase(), color: 'var(--chart-2)' };
    if (market.logo) {
      return `<img class="market-option__logo" src="${escapeHtml(market.logo)}" alt="" aria-hidden="true">`;
    }
    return `<span class="market-option__logo" style="--market-color:${market.color}" aria-hidden="true">${escapeHtml(market.short)}</span>`;
  }

  function priceBodyHtml(item) {
    const info = getPriceState(item);
    const target = toNumber(item.target_price);
    const isLoading = info.status === 'idle' || info.status === 'loading';

    if (isLoading) {
      return `
        <div class="price-list" aria-hidden="true">
          ${MARKET_ORDER.map(() => '<div class="price-skeleton"></div>').join('')}
        </div>
        <div class="price-note">
          ${icon('refresh')}
          <span>Опрашиваем Steam, CSFloat и Lis-Skins — обычно это занимает до 15 секунд.</span>
        </div>`;
    }

    const rows = MARKET_ORDER.map((source) => {
      const market = MARKETS[source];
      const entry = info.status === 'ok'
        ? info.prices.find((price) => price.source === source)
        : null;

      if (!entry) {
        return `<div class="price-row is-empty">
          ${marketLogoHtml(source)}
          <div class="price-row__meta">
            <span class="price-row__name">${escapeHtml(market.label)}</span>
            <span class="price-row__sub">${info.status === 'error' ? 'площадка не ответила' : 'нет цены'}</span>
          </div>
          <div class="price-row__value"><span class="price-row__none">—</span></div>
        </div>`;
      }

      const price = toNumber(entry.price);
      const delta = target > 0 ? ((price - target) / target) * 100 : 0;
      const isBest = info.best && entry.source === info.best.source;
      const deltaClass = delta > 0 ? 'delta--bad' : 'delta--good';

      return `<a class="price-row${isBest ? ' is-best' : ''}"
          href="${safeUrl(entry.url)}" target="_blank" rel="noopener noreferrer">
          ${marketLogoHtml(source)}
          <div class="price-row__meta">
            <span class="price-row__name">
              ${escapeHtml(market.label)}
              ${isBest ? '<span class="price-row__best-tag">лучшая</span>' : ''}
            </span>
            <span class="price-row__sub">${escapeHtml(market.host)}</span>
          </div>
          <div class="price-row__value">
            <span class="price-row__price">${formatUSD(price)}</span>
            <span class="delta ${deltaClass}">${delta > 0 ? '+' : '−'}${Math.abs(delta).toFixed(1)}%</span>
            ${icon('external', 'price-row__ext')}
          </div>
        </a>`;
    }).join('');

    let note = '';
    if (info.status === 'error') {
      note = `<div class="price-note is-error">
        ${icon('alert')}
        <span>${escapeHtml(info.error)} <button type="button" class="link-btn" data-action="refresh-prices" data-id="${item.item_id}">Повторить</button></span>
      </div>`;
    } else {
      const notified = item.last_notified_price != null
        ? ` Последнее уведомление: ${formatUSD(item.last_notified_price)}.`
        : '';
      note = `<div class="price-note">
        ${icon('info')}
        <span>Обновлено ${formatRelative(new Date(info.at || Date.now()))}.${notified} Цена с комиссией площадки может отличаться.</span>
      </div>`;
    }

    return `
      <div class="price-list">${rows}</div>
      ${note}
      <div class="modal__section">
        <div class="modal__section-head">
          <span class="modal__section-title">Следим за площадками</span>
          <button type="button" class="link-btn" data-action="open-markets" data-id="${item.item_id}" data-return="prices">Изменить</button>
        </div>
        <div class="markets">${marketPillsHtml(item.markets)}</div>
      </div>`;
  }

  function updatePriceModal(id) {
    const item = findItem(id);
    if (!item) return;

    const body = document.getElementById('price-modal-body');
    if (body) {
      body.innerHTML = priceBodyHtml(item);
      const info = getPriceState(item);
      body.setAttribute('aria-busy', String(info.status === 'idle' || info.status === 'loading'));
    }

    const refreshButton = document.querySelector(
      `.modal [data-action="refresh-prices"][data-id="${Number(id)}"]`
    );
    if (refreshButton) {
      const isLoading = ['idle', 'loading'].includes(getPriceState(item).status);
      refreshButton.disabled = isLoading;
      refreshButton.innerHTML = isLoading ? '<span class="spinner"></span>' : icon('refresh');
    }
  }

  async function refreshPrices(id, { force = false } = {}) {
    const item = findItem(id);
    if (!item) return;

    const key = `prices:${Number(id)}`;
    if (busyKeys.has(key)) return;

    const cache = state.prices.get(Number(id));
    if (!force && cache && cache.status === 'ok' && Date.now() - cache.at < PRICE_TTL) {
      updatePriceModal(id);
      return;
    }

    busyKeys.add(key);
    state.prices.set(Number(id), {
      status: 'loading',
      prices: cache && cache.status === 'ok' ? cache.prices : [],
      error: '',
      at: cache?.at || 0,
    });
    refreshDashboard();
    updatePriceModal(id);

    try {
      const prices = await api.prices(Number(id));
      state.prices.set(Number(id), {
        status: 'ok',
        prices: Array.isArray(prices) ? prices : [],
        error: '',
        at: Date.now(),
      });
    } catch (error) {
      if (error.status === 401) return;
      const message = error.status === 404
        ? 'Площадки не вернули цен. Проверьте название скина — оно должно совпадать со Steam.'
        : error.message;
      state.prices.set(Number(id), {
        status: 'error',
        prices: [],
        error: message,
        at: Date.now(),
      });
    } finally {
      busyKeys.delete(key);
      refreshDashboard();
      updatePriceModal(id);
    }
  }

  /* ---------------------------------------------------------------------------
     Тосты
     ------------------------------------------------------------------------ */

  function toast(title, text = '', type = 'info') {
    const root = $('#toast-root');
    if (!root) return;

    const iconName = type === 'error' ? 'alert' : type === 'success' ? 'check' : 'info';
    const element = document.createElement('div');
    element.className = `toast toast--${type}`;
    element.innerHTML = `
      <span class="toast__icon">${icon(iconName)}</span>
      <div class="toast__body">
        <p class="toast__title">${escapeHtml(title)}</p>
        ${text ? `<p class="toast__text">${escapeHtml(text)}</p>` : ''}
      </div>
      <button class="toast__close" type="button" aria-label="Закрыть уведомление">${icon('x')}</button>`;

    const remove = () => {
      if (!element.isConnected || element.classList.contains('is-leaving')) return;
      element.classList.add('is-leaving');
      window.setTimeout(() => element.remove(), 190);
    };

    element.querySelector('.toast__close')?.addEventListener('click', remove);
    root.appendChild(element);
    window.setTimeout(remove, type === 'error' ? 6000 : 4500);
  }

  /* ---------------------------------------------------------------------------
     Модальные окна
     ------------------------------------------------------------------------ */

  function closeModal({ restoreFocus = true } = {}) {
    const root = $('#modal-root');
    if (!root || !root.firstElementChild) return;

    root.innerHTML = '';
    document.body.classList.remove('modal-open');

    const target = modalReturnFocus;
    modalReturnFocus = null;
    if (restoreFocus && target && document.contains(target)) {
      target.focus({ preventScroll: true });
    }
  }

  function openModal({
    title,
    subtitle = '',
    iconName = '',
    iconTone = '',
    headActions = '',
    body,
    footer = '',
    footerSplit = false,
    size = '',
    onMount,
  }) {
    const root = $('#modal-root');
    if (!root) return;

    const isReplacing = Boolean(root.firstElementChild);
    if (isReplacing) {
      closeModal({ restoreFocus: false });
    } else {
      modalReturnFocus = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    }

    const iconHtml = iconName
      ? `<span class="modal-icon${iconTone === 'danger' ? ' modal-icon--danger' : ''}">${icon(iconName)}</span>`
      : '';

    root.innerHTML = `
      <div class="modal-overlay" data-modal-overlay>
        <div class="modal${size ? ` modal--${size}` : ''}" role="dialog" aria-modal="true"
             aria-labelledby="modal-title" tabindex="-1">
          <div class="modal__head">
            ${iconHtml}
            <div class="modal__head-text">
              <h2 class="modal__title" id="modal-title">${escapeHtml(title)}</h2>
              ${subtitle ? `<p class="modal__sub">${subtitle}</p>` : ''}
            </div>
            ${headActions ? `<div class="modal__head-actions">${headActions}</div>` : ''}
            <button class="icon-btn modal__close" type="button" data-action="close-modal" aria-label="Закрыть">
              ${icon('x')}
            </button>
          </div>
          <div class="modal__body">${body}</div>
          ${footer ? `<div class="modal__footer${footerSplit ? ' modal__footer--split' : ''}">${footer}</div>` : ''}
        </div>
      </div>`;

    document.body.classList.add('modal-open');

    const overlay = $('[data-modal-overlay]', root);
    const dialog = $('.modal', root);

    overlay?.addEventListener('mousedown', (event) => {
      if (event.target === overlay) closeModal();
    });

    dialog?.addEventListener('keydown', (event) => {
      if (event.key !== 'Tab' || !dialog) return;
      const focusable = $$(
        'a[href], button:not([disabled]), input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])',
        dialog
      ).filter((node) => node.offsetParent !== null);
      if (!focusable.length) return;
      const first = focusable[0];
      const last = focusable[focusable.length - 1];
      if (event.shiftKey && document.activeElement === first) {
        event.preventDefault();
        last.focus();
      } else if (!event.shiftKey && document.activeElement === last) {
        event.preventDefault();
        first.focus();
      }
    });

    onMount?.(dialog);

    window.requestAnimationFrame(() => {
      const autofocus = dialog?.querySelector('[data-autofocus]');
      if (autofocus instanceof HTMLElement) {
        autofocus.focus({ preventScroll: true });
        if (autofocus instanceof HTMLInputElement && autofocus.type === 'text') {
          autofocus.select();
        }
      } else {
        dialog?.focus({ preventScroll: true });
      }
    });
  }

  /* ---------------------------------------------------------------------------
     Формы: ошибки и состояния
     ------------------------------------------------------------------------ */

  function clearFieldError(field) {
    if (!field) return;
    field.classList.remove('is-invalid');
    const error = field.querySelector('.field__error');
    if (error) {
      error.textContent = '';
      error.classList.remove('is-visible');
    }
  }

  function clearFieldErrors(form) {
    $$('.field', form).forEach((field) => clearFieldError(field));
    hideFormError(form);
  }

  function setFieldError(form, name, message) {
    const field = form.querySelector(`[data-field="${name}"]`);
    if (!field) return;
    field.classList.add('is-invalid');
    const error = field.querySelector('.field__error');
    if (error) {
      error.textContent = message;
      error.classList.add('is-visible');
    }
  }

  function showFormError(form, message) {
    const box = form.querySelector('[data-form-error]');
    if (!box) return;
    box.innerHTML = `${icon('alert')}<span>${escapeHtml(message)}</span>`;
    box.classList.add('is-visible');
  }

  function hideFormError(form) {
    const box = form?.querySelector('[data-form-error]');
    if (!box) return;
    box.classList.remove('is-visible');
    box.textContent = '';
  }

  function focusFirstInvalid(form) {
    form.querySelector('.field.is-invalid .input')?.focus();
  }

  function setButtonLoading(button, isLoading, label = 'Подождите…') {
    if (!(button instanceof HTMLElement)) return;
    if (isLoading) {
      if (!button.dataset.originalHtml) button.dataset.originalHtml = button.innerHTML;
      button.disabled = true;
      button.classList.add('is-loading');
      button.innerHTML = `<span class="spinner"></span><span class="btn__label">${escapeHtml(label)}</span>`;
    } else {
      button.disabled = false;
      button.classList.remove('is-loading');
      if (button.dataset.originalHtml) {
        button.innerHTML = button.dataset.originalHtml;
        delete button.dataset.originalHtml;
      }
    }
  }

  function collectMarkets(form) {
    return $$('input[name="markets"]:checked', form).map((input) => input.value);
  }

  /* ---------------------------------------------------------------------------
     Модалка: добавить скин
     ------------------------------------------------------------------------ */

  function marketChoiceHtml(selected = MARKET_ORDER) {
    return MARKET_ORDER.map((source) => {
      const market = MARKETS[source];
      const checked = selected.includes(source);
      return `<label class="market-option${checked ? ' is-checked' : ''}">
        <input type="checkbox" name="markets" value="${source}" ${checked ? 'checked' : ''}>
        ${marketLogoHtml(source)}
        <span class="market-option__label">
          <strong>${escapeHtml(market.label)}</strong>
          <span>${escapeHtml(market.host)}</span>
        </span>
        <span class="market-option__check">${icon('check')}</span>
      </label>`;
    }).join('');
  }

  function renderCatalogSuggestions(input, activeIndex = -1) {
    const list = $('#catalog-suggestions');
    if (!input || !list) return;

    const query = normalizeCatalogSearch(input.value);
    const queryTerms = query.split(/[\s|()]+/).filter(Boolean);
    catalogSuggestions = state.catalog
      .filter((item) => {
        if (!query) return true;
        const searchName = normalizeCatalogSearch(item.search_name);
        if (searchName.includes(query)) return true;
        const searchTerms = searchName.split(/[\s|()]+/).filter(Boolean);
        return queryTerms.every((term) =>
          searchTerms.some((searchTerm) => searchTerm.startsWith(term))
        );
      })
      .slice(0, 12);
    activeCatalogOption = Math.min(activeIndex, catalogSuggestions.length - 1);

    if (!catalogSuggestions.length) {
      list.innerHTML = '<div class="catalog-combobox__empty">Совпадений не найдено</div>';
    } else {
      list.innerHTML = catalogSuggestions.map((item, index) => {
        const name = item.market_hash_name;
        const { base, condition: nameCondition } = splitSkinName(name);
        const condition = item.exterior || nameCondition;
        const image = item.image_url
          ? `<img src="${escapeHtml(item.image_url)}" alt="" loading="lazy">`
          : icon('tag');
        const conditionTag = condition
          ? `<span class="tag tag--condition" title="${escapeHtml(condition)}">${escapeHtml(shortCondition(condition))}</span>`
          : '';
        const isActive = index === activeCatalogOption;
        return `<button class="catalog-combobox__option${isActive ? ' is-active' : ''}"
            type="button" role="option" id="catalog-option-${index}"
            aria-selected="${isActive}" data-market-hash-name="${escapeHtml(name)}">
          <span class="catalog-combobox__icon">${image}</span>
          <span class="catalog-combobox__name" title="${escapeHtml(name)}">${escapeHtml(base)}</span>
          ${conditionTag}
        </button>`;
      }).join('');
    }

    list.hidden = false;
    input.setAttribute('aria-expanded', 'true');
    if (activeCatalogOption >= 0) {
      input.setAttribute('aria-activedescendant', `catalog-option-${activeCatalogOption}`);
      list.querySelector('.is-active')?.scrollIntoView({ block: 'nearest' });
    } else {
      input.removeAttribute('aria-activedescendant');
    }
  }

  function hideCatalogSuggestions(input) {
    const list = $('#catalog-suggestions');
    if (list) list.hidden = true;
    input?.setAttribute('aria-expanded', 'false');
    input?.removeAttribute('aria-activedescendant');
    activeCatalogOption = -1;
  }

  function refreshCatalogSuggestions() {
    const input = $('#add-item-name');
    const list = $('#catalog-suggestions');
    if (input instanceof HTMLInputElement && list && !list.hidden) {
      renderCatalogSuggestions(input);
    }
  }

  function selectCatalogSuggestion(name, input) {
    input.value = name;
    input.dispatchEvent(new Event('input', { bubbles: true }));
    hideCatalogSuggestions(input);
    input.focus();
  }

  function openAddItemModal(prefillName = '') {
    const quickChips = POPULAR_SKINS.slice(0, 3)
      .map((skin) => `<button type="button" class="suggest-chip" data-action="quick-fill"
        data-name="${escapeHtml(skin.name)}">${escapeHtml(skin.label)}</button>`)
      .join('');

    openModal({
      title: 'Добавление нового скина',
      subtitle: 'Укажите точное название из Steam и цену, при которой прислать уведомление.',
      iconName: 'plus',
      body: `
        <form class="form" id="add-item-form" novalidate>
          <div class="field" data-field="item_name">
            <label for="add-item-name">Название скина</label>
            <div class="catalog-combobox">
              <input class="input" id="add-item-name" name="item_name" type="text"
              placeholder="AK-47 | Redline (Field-Tested)" autocomplete="off" maxlength="255"
              role="combobox" aria-autocomplete="list" aria-haspopup="listbox"
              aria-expanded="false" aria-controls="catalog-suggestions" data-autofocus>
              <div class="catalog-combobox__options" id="catalog-suggestions"
                role="listbox" aria-label="Популярные скины" hidden></div>
            </div>
            <p class="hint">Название должно совпадать со Steam, включая состояние: FN, MW, FT, WW или BS.</p>
            <p class="field__error"></p>
          </div>

          <div class="field" data-field="target_price">
            <label for="add-target-price">Целевая цена</label>
            <div class="affix">
              <span class="affix__prefix">$</span>
              <input class="input" id="add-target-price" name="target_price" type="text"
                inputmode="decimal" placeholder="40.00" autocomplete="off" maxlength="12">
              <span class="affix__suffix">USD</span>
            </div>
            <p class="hint">Сообщим, когда лучшая цена опустится до этой отметки.</p>
            <p class="field__error"></p>
          </div>

          <fieldset class="field" data-field="markets">
            <legend>Площадки для мониторинга</legend>
            <div class="market-grid">${marketChoiceHtml()}</div>
            <p class="field__error"></p>
          </fieldset>

          <div class="quick-fill">
            <span class="quick-fill__label">Популярное — подставить название</span>
            ${quickChips}
          </div>

          <p class="form-error" data-form-error></p>
        </form>`,
      footer: `
        <button class="btn btn-secondary" type="button" data-action="close-modal">Отмена</button>
        <button class="btn btn-primary" type="submit" form="add-item-form">Добавить в трекинг</button>`,
      onMount(dialog) {
        const form = dialog.querySelector('#add-item-form');
        if (!form) return;

        const nameInput = form.querySelector('[name="item_name"]');
        const suggestionList = form.querySelector('#catalog-suggestions');
        catalogSuggestions = [];
        activeCatalogOption = -1;
        if (prefillName) nameInput.value = prefillName;

        form.addEventListener('input', (event) => {
          const field = event.target.closest('.field');
          if (field) clearFieldError(field);
          hideFormError(form);
          if (event.target === nameInput) renderCatalogSuggestions(nameInput);
          if (event.target.name === 'target_price') sanitizePriceField(event.target);
        });

        nameInput.addEventListener('focus', () => renderCatalogSuggestions(nameInput));
        nameInput.addEventListener('blur', () => {
          window.setTimeout(() => hideCatalogSuggestions(nameInput), 0);
        });
        nameInput.addEventListener('keydown', (event) => {
          if (event.key === 'ArrowDown') {
            event.preventDefault();
            const next = activeCatalogOption < 0
              ? 0
              : Math.min(activeCatalogOption + 1, catalogSuggestions.length - 1);
            renderCatalogSuggestions(nameInput, next);
          } else if (event.key === 'ArrowUp') {
            event.preventDefault();
            const previous = activeCatalogOption < 0
              ? catalogSuggestions.length - 1
              : Math.max(activeCatalogOption - 1, 0);
            renderCatalogSuggestions(nameInput, previous);
          } else if (
            event.key === 'Enter'
            && !suggestionList.hidden
            && activeCatalogOption >= 0
            && catalogSuggestions[activeCatalogOption]
          ) {
            event.preventDefault();
            selectCatalogSuggestion(
              catalogSuggestions[activeCatalogOption].market_hash_name,
              nameInput
            );
          } else if (event.key === 'Escape' && !suggestionList.hidden) {
            event.preventDefault();
            event.stopPropagation();
            hideCatalogSuggestions(nameInput);
          }
        });
        suggestionList.addEventListener('mousedown', (event) => {
          const target = event.target instanceof Element ? event.target : null;
          if (target?.closest('[data-market-hash-name]')) event.preventDefault();
        });
        suggestionList.addEventListener('click', (event) => {
          const target = event.target instanceof Element ? event.target : null;
          const option = target?.closest('[data-market-hash-name]');
          if (option) selectCatalogSuggestion(option.dataset.marketHashName, nameInput);
        });
        if (prefillName) renderCatalogSuggestions(nameInput);

        form.addEventListener('blur', (event) => {
          if (event.target.name !== 'target_price') return;
          const formatted = parsePriceInput(event.target.value);
          if (formatted) event.target.value = formatted;
        }, true);

        form.addEventListener('submit', async (event) => {
          event.preventDefault();
          clearFieldErrors(form);

          const name = nameInput.value.trim();
          const price = parsePriceInput(form.querySelector('[name="target_price"]').value);
          const markets = collectMarkets(form);

          let valid = true;
          if (!name) {
            setFieldError(form, 'item_name', 'Введите название скина.');
            valid = false;
          } else if (name.length > 255) {
            setFieldError(form, 'item_name', 'Максимум 255 символов.');
            valid = false;
          }
          if (!price) {
            setFieldError(form, 'target_price', 'Введите цену больше нуля (до двух знаков после запятой).');
            valid = false;
          }
          if (!markets.length) {
            setFieldError(form, 'markets', 'Выберите хотя бы одну площадку.');
            valid = false;
          }
          if (!valid) {
            focusFirstInvalid(form);
            return;
          }

          const submitButton = dialog.querySelector('button[form="add-item-form"]');
          setButtonLoading(submitButton, true, 'Добавляем…');

          try {
            const created = await api.track({ item_name: name, target_price: price, markets });
            if (created && created.item_id != null) {
              state.items = [created, ...state.items.filter((item) => item.item_id !== created.item_id)];
              state.prices.delete(Number(created.item_id));
            }
            closeModal();
            toast('Скин добавлен', 'Нажмите «Цены на площадках» или дождитесь уведомления.', 'success');
            refreshDashboard();
            loadItems({ silent: true });
          } catch (error) {
            setButtonLoading(submitButton, false);
            if (error.status === 401) return;
            showFormError(form, error.status === 400 ? 'Этот скин уже отслеживается.' : error.message);
          }
        });
      },
    });
  }

  /* ---------------------------------------------------------------------------
     Модалка: цены
     ------------------------------------------------------------------------ */

  function openPricesModal(id) {
    const item = findItem(id);
    if (!item) return;

    const { base, condition } = splitSkinName(item.item_name);
    const subtitleParts = [];
    if (condition) subtitleParts.push(escapeHtml(condition));
    subtitleParts.push(`Цель ${formatUSD(item.target_price)}`);

    const footer = `
      <div class="footer-group">
        <button class="btn btn-ghost btn-sm" type="button" data-action="open-markets" data-id="${item.item_id}" data-return="prices">
          ${icon('tag')} Площадки
        </button>
      </div>
      <div class="footer-group">
        <button class="btn btn-outline btn-sm" type="button" data-action="edit-target" data-id="${item.item_id}" data-return="prices">
          Изменить цель
        </button>
        <button class="btn btn-secondary btn-sm" type="button" data-action="close-modal">Закрыть</button>
      </div>`;

    openModal({
      title: base,
      subtitle: subtitleParts.join(' · '),
      iconName: 'target',
      headActions: `<button class="icon-btn" type="button" data-action="refresh-prices" data-id="${item.item_id}"
        title="Обновить цены" aria-label="Обновить цены">${icon('refresh')}</button>`,
      body: `<div id="price-modal-body">${priceBodyHtml(item)}</div>`,
      footer,
      footerSplit: true,
    });

    const cache = state.prices.get(Number(id));
    if (!cache || cache.status !== 'ok' || Date.now() - cache.at >= PRICE_TTL) {
      refreshPrices(Number(id), { force: !cache || cache.status === 'error' });
    } else {
      updatePriceModal(Number(id));
    }
  }

  /* ---------------------------------------------------------------------------
     Модалка: изменить цель
     ------------------------------------------------------------------------ */

  function openEditTargetModal(id, { returnToPrices = false } = {}) {
    const item = findItem(id);
    if (!item) return;

    const { base, condition } = splitSkinName(item.item_name);
    const formattedTarget = toNumber(item.target_price).toFixed(2);

    openModal({
      title: 'Целевая цена',
      subtitle: `${escapeHtml(base)}${condition ? ` · ${escapeHtml(condition)}` : ''}`,
      iconName: 'pencil',
      body: `
        <form class="form" id="edit-target-form" novalidate>
          <div class="field" data-field="target_price">
            <label for="edit-target-price">Новая цель</label>
            <div class="affix">
              <span class="affix__prefix">$</span>
              <input class="input" id="edit-target-price" name="target_price" type="text"
                inputmode="decimal" value="${formattedTarget}" maxlength="12" data-autofocus>
              <span class="affix__suffix">USD</span>
            </div>
            <p class="hint">Сообщение придёт, когда лучшая цена станет ниже этой отметки.</p>
            <p class="field__error"></p>
          </div>
          <p class="form-error" data-form-error></p>
        </form>`,
      footer: `
        <button class="btn btn-secondary" type="button" data-action="close-modal">Отмена</button>
        <button class="btn btn-primary" type="submit" form="edit-target-form">Сохранить</button>`,
      onMount(dialog) {
        const form = dialog.querySelector('#edit-target-form');
        const submitButton = dialog.querySelector('button[form="edit-target-form"]');
        if (!form) return;

        form.addEventListener('input', (event) => {
          if (event.target.name === 'target_price') sanitizePriceField(event.target);
          clearFieldError(form.querySelector('[data-field="target_price"]'));
          hideFormError(form);
        });

        form.addEventListener('submit', async (event) => {
          event.preventDefault();
          clearFieldErrors(form);

          const price = parsePriceInput(form.querySelector('[name="target_price"]').value);
          if (!price) {
            setFieldError(form, 'target_price', 'Введите цену больше нуля (до двух знаков после запятой).');
            focusFirstInvalid(form);
            return;
          }

          setButtonLoading(submitButton, true, 'Сохраняем…');
          try {
            const updated = await api.updateTarget(Number(id), price);
            const index = state.items.findIndex((entry) => Number(entry.item_id) === Number(id));
            if (index >= 0) {
              state.items[index] = {
                ...state.items[index],
                ...(updated && typeof updated === 'object' ? updated : {}),
                target_price: price,
              };
            }
            closeModal();
            toast('Цель обновлена', `Сообщим, когда цена опустится до ${formatUSD(price)}.`, 'success');
            refreshDashboard();
            if (returnToPrices) openPricesModal(Number(id));
          } catch (error) {
            setButtonLoading(submitButton, false);
            if (error.status !== 401) showFormError(form, error.message);
          }
        });
      },
    });
  }

  /* ---------------------------------------------------------------------------
     Модалка: площадки
     ------------------------------------------------------------------------ */

  function openMarketsModal(id, { returnToPrices = false } = {}) {
    const item = findItem(id);
    if (!item) return;

    const selected = Array.isArray(item.markets) ? item.markets : [];
    const { base } = splitSkinName(item.item_name);

    openModal({
      title: 'Площадки мониторинга',
      subtitle: escapeHtml(base),
      iconName: 'tag',
      body: `
        <form class="form" id="markets-form" novalidate>
          <fieldset class="field" data-field="markets">
            <legend>Где проверять цены</legend>
            <div class="market-grid">${marketChoiceHtml(selected)}</div>
            <p class="hint">Можно выбрать одну площадку или несколько.</p>
            <p class="field__error"></p>
          </fieldset>
          <p class="form-error" data-form-error></p>
        </form>`,
      footer: `
        <button class="btn btn-secondary" type="button" data-action="close-modal">Отмена</button>
        <button class="btn btn-primary" type="submit" form="markets-form">Сохранить</button>`,
      onMount(dialog) {
        const form = dialog.querySelector('#markets-form');
        const submitButton = dialog.querySelector('button[form="markets-form"]');
        if (!form) return;

        form.addEventListener('submit', async (event) => {
          event.preventDefault();
          clearFieldErrors(form);

          const markets = collectMarkets(form);
          if (!markets.length) {
            setFieldError(form, 'markets', 'Оставьте хотя бы одну площадку.');
            return;
          }

          setButtonLoading(submitButton, true, 'Сохраняем…');
          try {
            const response = await api.updateMarkets(Number(id), markets);
            const index = state.items.findIndex((entry) => Number(entry.item_id) === Number(id));
            if (index >= 0) {
              state.items[index] = {
                ...state.items[index],
                markets: Array.isArray(response?.markets) ? response.markets : markets,
              };
            }
            closeModal();
            toast('Площадки обновлены', 'Новый список сохранён.', 'success');
            refreshDashboard();
            if (returnToPrices) openPricesModal(Number(id));
          } catch (error) {
            setButtonLoading(submitButton, false);
            if (error.status !== 401) showFormError(form, error.message);
          }
        });
      },
    });
  }

  /* ---------------------------------------------------------------------------
     Модалка: удаление
     ------------------------------------------------------------------------ */

  function openDeleteModal(id) {
    const item = findItem(id);
    if (!item) return;

    const { base, condition } = splitSkinName(item.item_name);

    openModal({
      title: 'Удалить скин?',
      subtitle: 'Это действие нельзя отменить.',
      iconName: 'trash',
      iconTone: 'danger',
      size: 'sm',
      body: `
        <p class="confirm-text">
          <strong>${escapeHtml(base)}</strong>${condition ? ` (${escapeHtml(condition)})` : ''}
          больше не будет отслеживаться, а уведомления по нему прекратятся.
        </p>`,
      footer: `
        <button class="btn btn-secondary" type="button" data-action="close-modal">Отмена</button>
        <button class="btn btn-danger" type="button" data-action="confirm-delete" data-id="${item.item_id}">
          ${icon('trash')} Удалить
        </button>`,
    });
  }

  async function deleteItem(id, button) {
    setButtonLoading(button, true, 'Удаляем…');
    try {
      await api.deleteItem(Number(id));
      state.items = state.items.filter((item) => Number(item.item_id) !== Number(id));
      state.prices.delete(Number(id));
      closeModal();
      toast('Скин удалён', 'Больше не следим за этой позицией.', 'success');
      refreshDashboard();
    } catch (error) {
      setButtonLoading(button, false);
      if (error.status !== 401) toast('Не удалось удалить', error.message, 'error');
    }
  }

  /* ---------------------------------------------------------------------------
     Telegram
     ------------------------------------------------------------------------ */

  function telegramBodyHtml(mode, link = '', message = '') {
    if (mode === 'loading') {
      return `
        <div class="price-list" aria-hidden="true">
          <div class="price-skeleton"></div>
          <div class="price-skeleton"></div>
        </div>
        <div class="price-note">${icon('refresh')}<span>Готовим персональную ссылку…</span></div>`;
    }

    if (mode === 'error') {
      return `
        <div class="price-note is-error">
          ${icon('alert')}
          <span>${escapeHtml(message || 'Не удалось получить ссылку.')}
            <button type="button" class="link-btn" data-action="retry-telegram">Повторить</button>
          </span>
        </div>`;
    }

    if (mode === 'linked') {
      return `
        <div class="telegram-state">
          <span class="telegram-state__icon">${icon('check')}</span>
          <div>
            <p class="telegram-state__title">Telegram подключён</p>
            <p class="telegram-state__sub">Алерты о достижении цели будут приходить в чат с ботом.</p>
          </div>
        </div>
        <div class="price-note">
          ${icon('info')}
          <span>Если уведомления не приходят, проверьте, что бот не заблокирован в Telegram.</span>
        </div>`;
    }

    return `
      <ol class="steps">
        <li class="step">
          <span class="step__num">1</span>
          <span class="step__text">Откройте бота по персональной ссылке ниже.</span>
        </li>
        <li class="step">
          <span class="step__num">2</span>
          <span class="step__text">Нажмите <strong>Start</strong> или отправьте <strong>/start</strong>.</span>
        </li>
        <li class="step">
          <span class="step__num">3</span>
          <span class="step__text">Готово — аккаунт связан, уведомления включены.</span>
        </li>
      </ol>
      <div class="link-box">
        <span class="link-box__value" title="${escapeHtml(link)}">${escapeHtml(link)}</span>
        <button class="icon-btn" type="button" data-action="copy-telegram" title="Скопировать ссылку" aria-label="Скопировать ссылку">
          ${icon('copy')}
        </button>
      </div>
      <div class="tg-actions">
        <a class="btn btn-primary btn-block" href="${safeUrl(link)}" target="_blank" rel="noopener noreferrer">
          ${icon('send')} Открыть Telegram
        </a>
      </div>
      <p class="hint">Ссылка персональная. Не пересылайте её другим.</p>`;
  }

  async function loadTelegramLink({ force = false } = {}) {
    const body = document.getElementById('tg-modal-body');
    if (!body) return;

    if (!force && telegramLink.value && Date.now() - telegramLink.at < TELEGRAM_LINK_TTL) {
      body.innerHTML = telegramBodyHtml('ready', telegramLink.value);
      return;
    }

    body.innerHTML = telegramBodyHtml('loading');

    try {
      const response = await api.telegramLink();
      const link = typeof response === 'string' ? response : String(response?.url || '');
      if (!link) throw new ApiError('Сервер не вернул ссылку.');
      telegramLink = { value: link, at: Date.now() };
      const currentBody = document.getElementById('tg-modal-body');
      if (currentBody) currentBody.innerHTML = telegramBodyHtml('ready', link);
    } catch (error) {
      if (error.status === 401) return;
      const currentBody = document.getElementById('tg-modal-body');
      if (currentBody) currentBody.innerHTML = telegramBodyHtml('error', '', error.message);
    }
  }

  async function openTelegramModal() {
    const linked = Boolean(state.user?.tg_id);

    openModal({
      title: linked ? 'Telegram подключён' : 'Уведомления в Telegram',
      subtitle: linked
        ? 'Настройки связи с ботом.'
        : 'Подключите бота, чтобы узнавать о падении цен первым.',
      iconName: 'send',
      body: `<div id="tg-modal-body">${telegramBodyHtml(linked ? 'linked' : 'loading')}</div>`,
      footer: `
        <button class="btn btn-ghost" type="button" data-action="check-telegram">${icon('refresh')} Проверить подключение</button>
        <button class="btn btn-secondary" type="button" data-action="close-modal">Закрыть</button>`,
    });

    if (!linked) await loadTelegramLink();
  }

  function telegramCardHtml() {
    if (state.user?.tg_id) {
      return `
        <div class="tg-card">
          <div class="tg-card__head">
            <span class="tg-card__icon">${icon('send')}</span>
            Telegram подключён
          </div>
          <div class="tg-card__state">${icon('check')} Уведомления активны</div>
          <button class="btn btn-secondary btn-sm" type="button" data-action="open-telegram">Настроить</button>
        </div>`;
    }

    return `
      <div class="tg-card">
        <div class="tg-card__head">
          <span class="tg-card__icon">${icon('send')}</span>
          Алерты в Telegram
        </div>
        <p class="tg-card__text">Сообщим, когда цена скина опустится до вашей цели.</p>
        <button class="btn btn-primary btn-sm" type="button" data-action="open-telegram">Подключить бота</button>
      </div>`;
  }

  async function checkTelegramConnection(button) {
    setButtonLoading(button, true, 'Проверяем…');
    try {
      const user = await api.me();
      state.user = user;
      syncUserUI();
      if (user.tg_id) {
        toast('Telegram подключён', 'Теперь алерты будут приходить в бот.', 'success');
        closeModal();
        openTelegramModal();
      } else {
        toast('Пока не подключено', 'Откройте ссылку и нажмите Start в боте.', 'info');
        setButtonLoading(button, false);
      }
    } catch (error) {
      setButtonLoading(button, false);
      if (error.status !== 401) toast('Не удалось проверить', error.message, 'error');
    }
  }

  async function copyText(text) {
    if (navigator.clipboard?.writeText) {
      try {
        await navigator.clipboard.writeText(text);
        return true;
      } catch {
        /* fallback ниже */
      }
    }

    const textarea = document.createElement('textarea');
    textarea.value = text;
    textarea.style.position = 'fixed';
    textarea.style.opacity = '0';
    document.body.appendChild(textarea);
    textarea.select();
    try {
      return document.execCommand('copy');
    } catch {
      return false;
    } finally {
      textarea.remove();
    }
  }

  async function copyTelegramLink() {
    if (!telegramLink.value) {
      toast('Ссылка ещё не готова', 'Подождите пару секунд и попробуйте снова.', 'info');
      return;
    }
    const copied = await copyText(telegramLink.value);
    if (copied) toast('Ссылка скопирована', 'Откройте её в Telegram и нажмите Start.', 'success');
    else toast('Не удалось скопировать', 'Выделите ссылку вручную.', 'error');
  }

  /* ---------------------------------------------------------------------------
     Главная страница
     ------------------------------------------------------------------------ */

  const LANDING_QUOTES = [
    { label: 'Steam', price: '$38.20', delta: '−2.1%', tone: 'var(--chart-3)' },
    { label: 'CSFloat', price: '$34.90', delta: '−7.8%', tone: 'var(--chart-2)', best: true },
    { label: 'Lis-Skins', price: '$36.40', delta: '−4.6%', tone: 'var(--chart-4)' },
  ];

  const LANDING_FEATURES = [
    {
      iconName: 'link',
      title: 'Три площадки в одном окне',
      text: 'Steam, CSFloat и Lis-Skins рядом — сравнивайте цены, не открывая три вкладки.',
    },
    {
      iconName: 'target',
      title: 'Ваша целевая цена',
      text: 'Укажите сумму, за которую готовы купить. Позиция подсветится, когда цена опустится до цели.',
    },
    {
      iconName: 'bell',
      title: 'Алерты в Telegram',
      text: 'Подключите бота в кабинете и получайте сообщение, как только скин подешевеет.',
    },
    {
      iconName: 'shield',
      title: 'Данные только ваши',
      text: 'Пароль хранится в виде bcrypt-хэша, а список скинов и целей видит только владелец аккаунта.',
    },
  ];

  const LANDING_STEPS = [
    {
      title: 'Создайте аккаунт',
      text: 'Логин и пароль — больше ничего не нужно. Займёт полминуты.',
    },
    {
      title: 'Добавьте скин и цель',
      text: 'Найдите скин в подсказках, укажите цену и площадки, по которым сравнивать.',
    },
    {
      title: 'Дождитесь сигнала',
      text: 'Мониторинг идёт в фоне. Когда цель достигнута, бот пришлёт уведомление в Telegram.',
    },
  ];

  const LANDING_MARKETS = [
    {
      name: 'Steam',
      host: 'steamcommunity.com',
      tone: 'var(--chart-3)',
      text: 'Официальный маркет Valve. Базовая точка отсчёта, с которой сравниваются остальные цены.',
    },
    {
      name: 'CSFloat',
      host: 'csfloat.com',
      tone: 'var(--chart-2)',
      text: 'Большой каталог лотов с фильтрами по износу. Цена площадки учитывается в сравнении.',
    },
    {
      name: 'Lis-Skins',
      host: 'lis-skins.com',
      tone: 'var(--chart-1)',
      text: 'Маркет для быстрых покупок. Показывает, насколько его лот ниже вашей цели.',
    },
  ];

  function landingRadarHtml() {
    const rows = LANDING_QUOTES.map((quote) => `
      <li class="radar-row${quote.best ? ' is-best' : ''}">
        <span class="radar-row__dot" style="--market-color:${quote.tone}" aria-hidden="true"></span>
        <span class="radar-row__name">${quote.label}</span>
        ${quote.best ? '<span class="radar-row__flag">лучшая</span>' : ''}
        <span class="radar-row__price">${quote.price}</span>
        <span class="radar-row__delta">${quote.delta}</span>
      </li>`).join('');

    return `
      <div class="radar-card">
        <div class="radar-card__head">
          <div class="radar-skin">
            <span class="radar-skin__thumb" aria-hidden="true">AWP</span>
            <div class="radar-skin__meta">
              <p class="radar-skin__name">AWP | Asiimov</p>
              <p class="radar-skin__sub">Field-Tested · 3 площадки</p>
            </div>
          </div>
          <span class="live-chip"><i aria-hidden="true"></i> LIVE</span>
        </div>

        <div class="radar-chart" aria-hidden="true">
          <svg viewBox="0 0 320 84" preserveAspectRatio="none" focusable="false">
            <path class="radar-chart__area"
              d="M0 24 40 30 80 21 120 36 160 31 200 45 240 41 280 57 320 63 320 84 0 84Z"/>
            <path class="radar-chart__line"
              d="M0 24 40 30 80 21 120 36 160 31 200 45 240 41 280 57 320 63"/>
            <line class="radar-chart__target" x1="0" y1="53" x2="320" y2="53"/>
            <circle class="radar-chart__dot" cx="320" cy="63" r="3.2"/>
          </svg>
          <div class="radar-chart__axis">
            <span>7 дней назад</span>
            <span>цель $35.00</span>
            <span>сегодня</span>
          </div>
        </div>

        <ul class="radar-rows" aria-label="Цены площадок">
          ${rows}
        </ul>

        <p class="radar-card__foot">${icon('check')} Цель достигнута — уведомление ушло в Telegram</p>
      </div>`;
  }

  function landingTemplate() {
    const nextTheme = state.theme === 'dark' ? 'light' : 'dark';

    return `
      <div class="landing">
        <header class="landing__header">
          <div class="landing__header-inner">
            <a class="logo" href="#" data-action="nav-landing" aria-label="trackskins — на главную">
              <span class="logo-mark" aria-hidden="true"></span>
              <span class="logo-word">track<em>skins</em></span>
              <span class="brand-badge">CS2</span>
            </a>

            <nav class="landing__nav" aria-label="Разделы главной">
              <a href="#features">Возможности</a>
              <a href="#how">Как это работает</a>
              <a href="#markets">Площадки</a>
            </nav>

            <div class="landing__actions">
              <button class="icon-btn" type="button" data-action="set-theme" data-theme="${nextTheme}"
                data-theme-toggle aria-label="Переключить тему">
                ${icon(nextTheme === 'dark' ? 'moon' : 'sun')}
              </button>
              <button class="btn btn-primary landing__login" type="button" data-action="go-login">
                ${icon('user')}<span class="btn__label">Войти</span>
              </button>
            </div>
          </div>
        </header>

        <main class="landing__main">
          <section class="landing-hero">
            <div class="hero__copy">
              <p class="eyebrow"><span class="eyebrow__dot"></span> CS2 PRICE RADAR</p>
              <h1 class="hero__title">Скины дешевеют.<br><em>Вы узнаете первыми.</em></h1>
              <p class="hero__lead">
                trackskins собирает цены Steam, CSFloat и Lis-Skins в одном радаре. Добавьте скин,
                задайте целевую цену — и получите уведомление в Telegram, когда его можно
                будет забрать дешевле.
              </p>
              <div class="hero__actions">
                <button class="btn btn-primary btn-lg" type="button" data-action="go-register">
                  ${icon('sparkles')}<span class="btn__label">Создать аккаунт</span>
                </button>
                <a class="btn btn-secondary btn-lg" href="#how">
                  ${icon('arrow-right')}<span class="btn__label">Как это работает</span>
                </a>
              </div>
              <ul class="hero__notes">
                <li>${icon('check')} Бесплатно, без карты</li>
                <li>${icon('clock')} Проверка цен каждые 5 минут</li>
                <li>${icon('send')} Алерты в Telegram</li>
              </ul>
            </div>

            <div class="hero__visual">${landingRadarHtml()}</div>
          </section>

          <section class="landing-strip" aria-label="Коротко о сервисе">
            <div class="landing-strip__inner">
              <div class="strip-item">
                <p class="strip-item__value">3</p>
                <p class="strip-item__label">площадки в одном радаре</p>
              </div>
              <div class="strip-item">
                <p class="strip-item__value">5 мин</p>
                <p class="strip-item__label">цикл обновления цен</p>
              </div>
              <div class="strip-item">
                <p class="strip-item__value">24/7</p>
                <p class="strip-item__label">фоновый мониторинг целей</p>
              </div>
              <div class="strip-item">
                <p class="strip-item__value">TG</p>
                <p class="strip-item__label">уведомления без спама</p>
              </div>
            </div>
          </section>

          <section class="landing-section" id="features">
            <div class="landing-section__head">
              <p class="eyebrow"><span class="eyebrow__dot"></span> Возможности</p>
              <h2 class="section-title">Всё, чтобы не переплачивать за скин</h2>
              <p class="section-lead">
                trackskins не продаёт скины и не берёт комиссию. Он показывает, где цена ниже
                вашей цели и когда её пора забирать.
              </p>
            </div>
            <div class="feature-grid">
              ${LANDING_FEATURES.map((feature) => `
                <article class="feature-card">
                  <span class="feature-card__icon">${icon(feature.iconName)}</span>
                  <h3>${feature.title}</h3>
                  <p>${feature.text}</p>
                </article>`).join('')}
            </div>
          </section>

          <section class="landing-section" id="how">
            <div class="landing-section__head">
              <p class="eyebrow"><span class="eyebrow__dot"></span> Как это работает</p>
              <h2 class="section-title">Три шага до первой цели</h2>
              <p class="section-lead">Настройка занимает меньше времени, чем один заход на маркет.</p>
            </div>
            <ol class="steps-grid">
              ${LANDING_STEPS.map((step, index) => `
                <li class="step-card">
                  <span class="step-card__num">${String(index + 1).padStart(2, '0')}</span>
                  <h3>${step.title}</h3>
                  <p>${step.text}</p>
                </li>`).join('')}
            </ol>
          </section>

          <section class="landing-section" id="markets">
            <div class="landing-section__head">
              <p class="eyebrow"><span class="eyebrow__dot"></span> Площадки</p>
              <h2 class="section-title">Смотрим там, где торгуют скинами</h2>
              <p class="section-lead">
                Один скин — несколько цен. В кабинете видно, какая площадка предлагает лучший
                вариант прямо сейчас.
              </p>
            </div>
            <div class="markets-grid">
              ${LANDING_MARKETS.map((market) => `
                <article class="market-card">
                  <div class="market-card__head">
                    <span class="market-card__dot" style="--market-color:${market.tone}" aria-hidden="true"></span>
                    <div class="market-card__meta">
                      <p class="market-card__name">${market.name}</p>
                      <p class="market-card__host">${market.host}</p>
                    </div>
                  </div>
                  <p class="market-card__text">${market.text}</p>
                </article>`).join('')}
            </div>
          </section>

          <section class="landing-cta">
            <div class="landing-cta__inner">
              <div class="landing-cta__copy">
                <h2 class="section-title">Добавьте первый скин — радар включится сразу</h2>
                <p class="section-lead">
                  Аккаунт бесплатный. Мониторинг работает в фоне, Telegram-бот подключается
                  из кабинета.
                </p>
              </div>
              <div class="landing-cta__actions">
                <button class="btn btn-primary btn-lg" type="button" data-action="go-register">
                  ${icon('sparkles')}<span class="btn__label">Создать аккаунт</span>
                </button>
                <button class="btn btn-outline btn-lg" type="button" data-action="go-login">
                  ${icon('user')}<span class="btn__label">Войти</span>
                </button>
              </div>
            </div>
          </section>
        </main>

        <footer class="landing-footer">
          <div class="landing-footer__inner">
            <div class="landing-footer__brand">
              <span class="logo">
                <span class="logo-mark" aria-hidden="true"></span>
                <span class="logo-word">track<em>skins</em></span>
              </span>
              <p class="landing-footer__note">
                Радар цен на скины CS2: Steam, CSFloat и Lis-Skins в одном окне.
              </p>
            </div>
            <nav class="landing-footer__links" aria-label="Разделы главной">
              <a href="#features">Возможности</a>
              <a href="#how">Как это работает</a>
              <a href="#markets">Площадки</a>
            </nav>
          </div>
          <div class="landing-footer__legal">
            <span>© ${new Date().getFullYear()} trackskins</span>
            <span>CS2 и товарные знаки скинов принадлежат Valve Corporation. trackskins не связан с Valve.</span>
          </div>
        </footer>
      </div>`;
  }

  function renderLanding() {
    state.view = 'landing';
    state.gridRendered = false;
    document.body.classList.remove('drawer-open', 'modal-open');
    closeModal({ restoreFocus: false });

    const app = $('#app');
    if (!app) return;
    app.innerHTML = landingTemplate();
    document.title = 'trackskins — цены на скины CS2 под контролем';
    syncThemeControls();
  }

  /* ---------------------------------------------------------------------------
     Авторизация
     ------------------------------------------------------------------------ */

  function handleSessionExpired() {
    clearToken();
    state.user = null;
    state.items = [];
    state.prices.clear();
    state.itemsStatus = 'idle';

    const wasDashboard = state.view === 'dashboard';
    state.view = 'auth';
    state.authMode = 'login';

    closeModal();
    closeDrawer();
    renderAuth();

    if (wasDashboard && Date.now() - sessionToastAt > 3000) {
      sessionToastAt = Date.now();
      toast('Сессия истекла', 'Войдите заново, чтобы продолжить.', 'error');
    }
  }

  function authAlertCardHtml() {
    return `
      <div class="alert-card" aria-hidden="true">
        <div class="alert-card__top">
          <span class="alert-thumb"><span>AWP</span></span>
          <div>
            <p class="alert-card__name">AWP | Asiimov</p>
            <p class="alert-card__sub">Field-Tested · цель отслеживается</p>
          </div>
          <span class="alert-card__bell">${icon('bell')}</span>
        </div>
        <div class="alert-card__prices">
          <div>
            <p class="alert-label">Ваша цель</p>
            <p class="alert-target">$40.00</p>
          </div>
          <div class="alert-best">
            <p class="alert-label">Лучшая цена</p>
            <p class="alert-best__value">$36.90</p>
            <span class="alert-delta">↓ 7.8%</span>
          </div>
        </div>
        <div class="alert-meter"><span></span></div>
        <div class="alert-markets">
          <div class="alert-market"><i class="alert-market__dot"></i>Steam<span class="alert-market__price">$38.20</span></div>
          <div class="alert-market is-best"><i class="alert-market__dot"></i>CSFloat<span class="alert-market__price">$36.90</span></div>
          <div class="alert-market"><i class="alert-market__dot"></i>Lis-Skins<span class="alert-market__price">$37.40</span></div>
        </div>
        <div class="alert-card__foot">${icon('check')} Цель достигнута · уведомление отправлено</div>
      </div>
      <span class="float-chip float-chip--a">${icon('trend-down')} ниже цели на 7.8%</span>
      <span class="float-chip float-chip--b">${icon('send')} алерт в Telegram</span>`;
  }

  function authTemplate() {
    const isLogin = state.authMode === 'login';
    const nextTheme = state.theme === 'dark' ? 'light' : 'dark';

    return `
      <div class="auth">
        <aside class="auth__brand">
          <div class="auth__grid"></div>
          <div class="auth__glow"></div>
          <div class="auth__glow auth__glow--bottom"></div>
          <div class="auth__noise"></div>

          <div class="auth__brand-top">
            <span class="logo">
              <span class="logo-mark" aria-hidden="true"></span>
              <span class="logo-word">track<em>skins</em></span>
            </span>
            <span class="radar-tag">CS2 PRICE RADAR</span>
          </div>

          <div class="auth__hero">
            <span class="auth__eyebrow">мониторинг цен</span>
            <h1 class="auth__title">Скины дешевеют.<br><em>Вы узнаете первыми.</em></h1>
            <p class="auth__lead">
              Steam, CSFloat и Lis-Skins в одном трекере. Задайте целевую цену — пришлём
              уведомление в Telegram, когда скин подешевеет.
            </p>

            <div class="auth__visual">
              ${authAlertCardHtml()}
            </div>
          </div>

          <div class="auth__brand-bottom">
            <div class="auth__metrics">
              <div class="auth-metric">
                <p class="auth-metric__value">3</p>
                <p class="auth-metric__label">площадки в одном месте</p>
              </div>
              <div class="auth-metric">
                <p class="auth-metric__value">24/7</p>
                <p class="auth-metric__label">автоматический мониторинг</p>
              </div>
              <div class="auth-metric">
                <p class="auth-metric__value">TG</p>
                <p class="auth-metric__label">мгновенные уведомления</p>
              </div>
            </div>
            <p class="brand-note">${icon('shield')} Без спама и скрытых платежей</p>
          </div>
        </aside>

        <main class="auth__panel">
          <div class="auth__box">
            <button class="auth__back" type="button" data-action="nav-landing">
              ${icon('arrow-left')}<span>На главную</span>
            </button>

            <div class="auth__mobile-brand">
              <span class="logo">
                <span class="logo-mark" aria-hidden="true"></span>
                <span class="logo-word">track<em>skins</em></span>
              </span>
              <span class="radar-tag">CS2 PRICE RADAR</span>
            </div>

            <div class="auth__box-head">
              <div class="seg" role="tablist" aria-label="Вход или регистрация">
                <button class="seg__btn${isLogin ? ' is-active' : ''}" type="button" role="tab"
                  aria-selected="${isLogin}" data-action="auth-mode" data-mode="login">Вход</button>
                <button class="seg__btn${!isLogin ? ' is-active' : ''}" type="button" role="tab"
                  aria-selected="${!isLogin}" data-action="auth-mode" data-mode="register">Регистрация</button>
              </div>
              <button class="icon-btn" type="button" data-action="set-theme" data-theme="${nextTheme}"
                data-theme-toggle aria-label="Переключить тему">
                ${icon(nextTheme === 'dark' ? 'moon' : 'sun')}
              </button>
            </div>

            <h1 class="auth__heading">${isLogin ? 'С возвращением' : 'Создайте аккаунт'}</h1>
            <p class="auth__sub">
              ${isLogin
        ? 'Войдите, чтобы увидеть свои скины, цели и лучшие цены на площадках.'
        : 'Одна учётная запись для всех отслеживаемых скинов и уведомлений.'}
            </p>

            <form class="auth__form" id="auth-form" novalidate>
              <div class="field" data-field="username">
                <label for="auth-username">Логин</label>
                <div class="input-wrap">
                  ${icon('user')}
                  <input class="input" id="auth-username" name="username" type="text"
                    autocomplete="username" placeholder="Ваш никнейм" minlength="3" maxlength="64"
                    ${isLogin ? '' : 'data-autofocus'}>
                </div>
                <p class="field__error"></p>
              </div>

              <div class="field" data-field="password">
                <label for="auth-password">Пароль</label>
                <div class="input-wrap input-wrap--password">
                  ${icon('lock')}
                  <input class="input" id="auth-password" name="password" type="password"
                    autocomplete="${isLogin ? 'current-password' : 'new-password'}"
                    placeholder="Минимум 6 символов" minlength="6" maxlength="128"
                    ${isLogin ? 'data-autofocus' : ''}>
                  <button class="input-action" type="button" data-action="toggle-password"
                    aria-label="Показать пароль" aria-pressed="false">${icon('eye')}</button>
                </div>
                <p class="field__error"></p>
              </div>

              ${isLogin ? '' : `
              <div class="field" data-field="confirm">
                <label for="auth-confirm">Повторите пароль</label>
                <div class="input-wrap input-wrap--password">
                  ${icon('lock')}
                  <input class="input" id="auth-confirm" name="confirm" type="password"
                    autocomplete="new-password" placeholder="Ещё раз" minlength="6" maxlength="128">
                  <button class="input-action" type="button" data-action="toggle-password"
                    aria-label="Показать пароль" aria-pressed="false">${icon('eye')}</button>
                </div>
                <p class="field__error"></p>
              </div>`}

              <p class="form-error" data-form-error></p>

              <button class="btn btn-primary btn-lg btn-block auth__submit" type="submit">
                ${isLogin ? 'Войти в аккаунт' : 'Создать аккаунт'}
              </button>
            </form>

            <p class="auth__switch-line">
              ${isLogin ? 'Нет аккаунта?' : 'Уже есть аккаунт?'}
              <button class="link-btn" type="button" data-action="auth-mode"
                data-mode="${isLogin ? 'register' : 'login'}">
                ${isLogin ? 'Создать' : 'Войти'}
              </button>
            </p>

            <p class="auth__note">
              ${icon('shield')}
              <span>Пароль хранится в виде bcrypt-хэша. Цены проверяются автоматически каждые 5 минут.</span>
            </p>
          </div>
        </main>
      </div>`;
  }

  async function onAuthSubmit(event) {
    event.preventDefault();
    const form = event.currentTarget;
    if (!(form instanceof HTMLFormElement)) return;

    clearFieldErrors(form);

    const mode = state.authMode;
    const username = form.querySelector('[name="username"]').value.trim();
    const password = form.querySelector('[name="password"]').value;
    const confirmInput = form.querySelector('[name="confirm"]');
    const confirm = confirmInput ? confirmInput.value : '';

    let valid = true;

    if (username.length < 3 || username.length > 64) {
      setFieldError(form, 'username', 'Логин должен быть от 3 до 64 символов.');
      valid = false;
    }
    if (password.length < 6 || password.length > 128) {
      setFieldError(form, 'password', 'Пароль должен быть от 6 до 128 символов.');
      valid = false;
    }
    if (mode === 'register' && password !== confirm) {
      setFieldError(form, 'confirm', 'Пароли не совпадают.');
      valid = false;
    }
    if (!valid) {
      focusFirstInvalid(form);
      return;
    }

    const submitButton = form.querySelector('button[type="submit"]');
    setButtonLoading(submitButton, true, mode === 'register' ? 'Создаём аккаунт…' : 'Входим…');

    try {
      if (mode === 'register') {
        try {
          await api.register(username, password);
        } catch (error) {
          if (error.status === 409) {
            setButtonLoading(submitButton, false);
            setFieldError(form, 'username', 'Этот логин уже занят.');
            focusFirstInvalid(form);
            return;
          }
          throw error;
        }
      }

      const token = await api.login(username, password);
      if (!token?.access_token) throw new ApiError('Сервер не вернул токен.', 500);
      setToken(token.access_token);
      state.user = await api.me();
    } catch (error) {
      setButtonLoading(submitButton, false);
      if (error.status === 401) {
        showFormError(form, 'Неверный логин или пароль.');
      } else if (error.status !== 0 || document.contains(form)) {
        showFormError(form, error.message);
      }
      return;
    }

    toast(
      mode === 'register' ? 'Аккаунт создан' : 'С возвращением!',
      mode === 'register' ? 'Добавьте первый скин и задайте цель.' : 'Ваши скины уже загружены.',
      'success'
    );
    await enterDashboard();
  }

  function renderAuth() {
    state.view = 'auth';
    state.gridRendered = false;
    document.body.classList.remove('drawer-open', 'modal-open');
    closeModal({ restoreFocus: false });

    const app = $('#app');
    if (!app) return;
    app.innerHTML = authTemplate();
    document.title = 'Вход — trackskins';
    syncThemeControls();

    const form = $('#auth-form');
    if (form) {
      form.addEventListener('submit', onAuthSubmit);
      form.addEventListener('input', (event) => {
        const field = event.target.closest('.field');
        if (field) clearFieldError(field);
        hideFormError(form);
      });
    }
  }

  /* ---------------------------------------------------------------------------
     Каркас дашборда
     ------------------------------------------------------------------------ */

  function statsTemplate() {
    return `
      <section class="stats" aria-label="Сводка по скинам">
        <div class="stat">
          <div class="stat__head">В трекинге <span class="stat__icon">${icon('dashboard')}</span></div>
          <p class="stat__value" id="stat-total">0</p>
          <p class="stat__hint" id="stat-total-hint">скинов</p>
        </div>
        <div class="stat is-accent">
          <div class="stat__head">Цель достигнута <span class="stat__icon">${icon('target')}</span></div>
          <p class="stat__value" id="stat-hits">—</p>
          <p class="stat__hint" id="stat-hits-hint">цены ещё не проверялись</p>
        </div>
        <div class="stat">
          <div class="stat__head">Площадки <span class="stat__icon">${icon('link')}</span></div>
          <p class="stat__value">3</p>
          <p class="stat__hint">Steam · CSFloat · Lis-Skins</p>
        </div>
      </section>`;
  }

  function shellTemplate() {
    const initial = state.user?.username ? state.user.username.trim().charAt(0) : '?';

    return `
      <div class="shell">
        <div class="scrim" data-action="close-sidebar"></div>

        <aside class="sidebar" id="sidebar" aria-label="Боковая навигация">
          <div class="sidebar__top">
            <a class="logo" href="#" data-action="nav-top" aria-label="trackskins — на главную">
              <span class="logo-mark" aria-hidden="true"></span>
              <span class="logo-word">track<em>skins</em></span>
              <span class="brand-badge">CS2</span>
            </a>
            <button class="icon-btn sidebar__close" type="button" data-action="close-sidebar" aria-label="Закрыть меню">
              ${icon('x')}
            </button>
          </div>

          <nav class="nav" aria-label="Основная навигация">
            <p class="nav__label">Рабочее пространство</p>
            <button class="nav__item is-active" type="button" data-action="nav-top">
              ${icon('dashboard')} Мои скины
              <span class="nav__badge" id="nav-count">0</span>
            </button>
            <button class="nav__item" type="button" data-action="open-telegram">
              ${icon('send')} Telegram-бот
              <span class="nav__dot" aria-hidden="true"></span>
            </button>
          </nav>

          <div class="sidebar__spacer"></div>

          <div id="tg-card">${telegramCardHtml()}</div>

          <div class="sidebar__footer">
            <div class="theme-switch" role="group" aria-label="Тема оформления">
              <button class="theme-switch__btn" type="button" data-action="set-theme" data-theme="dark">
                ${icon('moon')} Тёмная
              </button>
              <button class="theme-switch__btn" type="button" data-action="set-theme" data-theme="light">
                ${icon('sun')} Светлая
              </button>
            </div>
            <div class="user-row">
              <span class="avatar" aria-hidden="true" id="user-avatar">${escapeHtml(initial.toUpperCase())}</span>
              <div class="user-row__meta">
                <p class="user-row__name" id="user-name">${escapeHtml(state.user?.username || '')}</p>
                <p class="user-row__sub" id="user-sub">${state.user?.tg_id ? 'Telegram подключён' : 'Telegram не подключён'}</p>
              </div>
              <button class="icon-btn" type="button" data-action="logout" aria-label="Выйти из аккаунта" title="Выйти">
                ${icon('logout')}
              </button>
            </div>
          </div>
        </aside>

        <div class="main">
          <header class="topbar">
            <button class="icon-btn menu-btn" type="button" data-action="toggle-sidebar" aria-label="Открыть меню">
              ${icon('menu')}
            </button>
            <div class="topbar__crumb">
              <span class="muted">Кабинет</span>
              <span class="crumb-sep">/</span>
              <span>Мои скины</span>
            </div>
            <div class="topbar__actions">
              <span class="monitor-chip">мониторинг активен</span>
            </div>
          </header>

          <main class="content">
            <div class="page-head">
              <div>
                <p class="eyebrow"><span class="eyebrow__dot"></span> Обзор</p>
                <h1 class="page-title">Мои скины</h1>
                <p class="page-sub" id="page-sub">Загрузка…</p>
              </div>
              <div class="page-head__aside">
                <button class="btn btn-secondary" type="button" data-action="open-telegram">
                  ${icon('bell')} Уведомления
                </button>
                <button class="btn btn-primary" type="button" data-action="add-item">
                  ${icon('plus')} Добавить скин
                </button>
              </div>
            </div>

            ${statsTemplate()}

            <div class="toolbar">
              <div class="search">
                ${icon('search')}
                <input class="input" id="search-input" type="search" placeholder="Поиск по скинам"
                  autocomplete="off" aria-label="Поиск по скинам" value="${escapeHtml(state.search)}">
                <button class="search__clear" type="button" data-action="clear-search"
                  aria-label="Очистить поиск" ${state.search ? '' : 'hidden'}>${icon('x')}</button>
              </div>

              <div class="filters" role="group" aria-label="Фильтр по ценам">
                <button class="filter is-active" type="button" data-action="filter" data-filter="all">
                  Все <span class="filter__count" data-count="all">0</span>
                </button>
                <button class="filter" type="button" data-action="filter" data-filter="hit">
                  <span class="filter__label--long">Достигли цели</span>
                  <span class="filter__label--short">В цели</span>
                  <span class="filter__count" data-count="hit">0</span>
                </button>
                <button class="filter" type="button" data-action="filter" data-filter="unknown">
                  Без цен <span class="filter__count" data-count="unknown">0</span>
                </button>
              </div>

              <div class="toolbar__spacer"></div>
              <span class="result-count" id="result-count"></span>

              <div class="sort">
                <select id="sort-select" aria-label="Сортировка">
                  <option value="recent">Сначала новые</option>
                  <option value="target-asc">Цена цели ↑</option>
                  <option value="target-desc">Цена цели ↓</option>
                  <option value="name">По названию</option>
                </select>
                ${icon('chevron-down')}
              </div>
            </div>

            <div id="items-grid" class="items-grid" aria-live="polite"></div>
          </main>
        </div>
      </div>`;
  }

  function renderShell() {
    state.view = 'dashboard';
    state.gridRendered = false;

    const app = $('#app');
    if (!app) return;
    app.innerHTML = shellTemplate();
    document.title = 'Мои скины — trackskins';

    syncThemeControls();
    syncUserUI();

    const searchInput = $('#search-input');
    if (searchInput) {
      searchInput.value = state.search;
      searchInput.addEventListener('input', (event) => {
        state.search = event.target.value;
        const clearButton = $('.search__clear');
        if (clearButton) clearButton.hidden = !state.search;
        refreshDashboard();
      });
    }

    const sortSelect = $('#sort-select');
    if (sortSelect) {
      sortSelect.value = state.sort;
      sortSelect.addEventListener('change', (event) => {
        state.sort = event.target.value;
        refreshDashboard();
      });
    }

    refreshDashboard();
  }

  function syncUserUI() {
    const user = state.user;
    const initial = user?.username ? user.username.trim().charAt(0).toUpperCase() : '?';

    const nameNode = $('#user-name');
    if (nameNode) nameNode.textContent = user?.username || '';

    const avatarNode = $('#user-avatar');
    if (avatarNode) avatarNode.textContent = initial;

    const subNode = $('#user-sub');
    if (subNode) subNode.textContent = user?.tg_id ? 'Telegram подключён' : 'Telegram не подключён';

    const telegramCard = $('#tg-card');
    if (telegramCard) telegramCard.innerHTML = telegramCardHtml();
  }

  /* ---------------------------------------------------------------------------
     Загрузка скинов
     ------------------------------------------------------------------------ */

  async function loadCatalog() {
    const cache = readCatalogCache();
    if (cache?.fresh) state.catalog = cache.items;

    try {
      const catalog = await api.popularCatalog();
      if (!Array.isArray(catalog)) {
        throw new Error('Сервер вернул некорректный каталог.');
      }
      state.catalog = normalizeCatalogItems(catalog);
      writeCatalogCache(state.catalog);
    } catch (error) {
      if (cache?.items.length) state.catalog = cache.items;
      console.warn('[trackskins] Каталог недоступен, использован локальный список.', error);
    }

    refreshCatalogSuggestions();
    refreshDashboard();
  }

  async function loadItems({ silent = false } = {}) {
    if (!silent) {
      state.itemsStatus = 'loading';
      state.itemsError = '';
      refreshDashboard();
    }

    try {
      const items = await api.items();
      state.items = Array.isArray(items) ? items : [];
      state.itemsStatus = 'ok';
      state.itemsError = '';

      const existingIds = new Set(state.items.map((item) => Number(item.item_id)));
      for (const key of Array.from(state.prices.keys())) {
        if (!existingIds.has(Number(key))) state.prices.delete(key);
      }

      refreshDashboard();
    } catch (error) {
      if (error.status === 401) return;
      if (silent && state.items.length) {
        toast('Не удалось обновить список', error.message, 'error');
        return;
      }
      state.itemsStatus = 'error';
      state.itemsError = error.message;
      refreshDashboard();
    }
  }

  async function enterDashboard() {
    closeDrawer();
    closeModal({ restoreFocus: false });
    state.items = [];
    state.prices.clear();
    state.itemsStatus = 'loading';
    state.itemsError = '';
    state.search = '';
    state.filter = 'all';
    state.sort = 'recent';
    renderShell();
    await loadItems();
  }

  /* ---------------------------------------------------------------------------
     Рендер сетки и статистики
     ------------------------------------------------------------------------ */

  function skeletonCardHtml() {
    return `<div class="skeleton-card" aria-hidden="true">
      <div class="skeleton-card__inner">
        <div class="sk-row">
          <div class="sk-square"></div>
          <div class="sk-col">
            <div class="sk-line sk-line--head"></div>
            <div class="sk-line sk-line--sub"></div>
          </div>
        </div>
        <div class="sk-box"></div>
        <div class="sk-line"></div>
      </div>
    </div>`;
  }

  function emptyStateHtml() {
    const chips = POPULAR_SKINS.slice(0, 3)
      .map((skin) => `<button class="suggest-chip" type="button" data-action="quick-add"
        data-name="${escapeHtml(skin.name)}">${escapeHtml(skin.label)}</button>`)
      .join('');

    return `<div class="empty">
      <span class="empty__icon">${icon('target')}</span>
      <h2 class="empty__title">Здесь появятся ваши скины</h2>
      <p class="empty__text">
        Добавьте первый скин и целевую цену — мы будем следить за Steam, CSFloat и Lis-Skins
        и пришлём уведомление в Telegram, когда цена опустится до цели.
      </p>
      <button class="btn btn-primary" type="button" data-action="add-item">
        ${icon('plus')} Добавить первый скин
      </button>
      <div class="empty__suggest">
        <span class="sr-only">Популярные скины</span>
        ${chips}
      </div>
    </div>`;
  }

  function filteredEmptyStateHtml() {
    const query = state.search.trim();
    return `<div class="empty">
      <span class="empty__icon">${icon('search')}</span>
      <h2 class="empty__title">Ничего не найдено</h2>
      <p class="empty__text">
        ${query
        ? `По запросу «${escapeHtml(query)}» нет скинов. Попробуйте изменить запрос или сбросить фильтр.`
        : 'В этом фильтре пока нет скинов. Сбросьте фильтр, чтобы увидеть все позиции.'}
      </p>
      <button class="btn btn-secondary" type="button" data-action="reset-filters">
        Сбросить фильтры
      </button>
    </div>`;
  }

  function cardHtml(item) {
    const id = Number(item.item_id);
    const { base, condition } = splitSkinName(item.item_name);
    const target = toNumber(item.target_price);
    const info = getPriceState(item);
    const initials = skinInitials(item.item_name);
    const catalogItem = state.catalog.find(
      (entry) => entry.market_hash_name === item.item_name
    );
    const imageUrl = catalogItem?.image_url;
    const rarityKey = String(catalogItem?.rarity ?? '').toLowerCase();
    const rarityLabel = RARITY_LABELS[rarityKey] || catalogItem?.rarity || '';
    const categoryLabel = [
      weaponCategory(catalogItem?.weapon),
      rarityLabel,
    ].filter(Boolean).join(', ');
    const rarityColor = RARITY_COLORS[rarityKey] || '#77808c';
    const isLoading = info.status === 'loading';

    const conditionTag = condition
      ? `<span class="tag tag--condition" title="${escapeHtml(condition)}">${escapeHtml(shortCondition(condition))}</span>`
      : '';
    const hitTag = info.status === 'ok' && info.hit
      ? `<span class="tag tag--hit">${icon('check')} цель</span>`
      : '';

    let bestValue = '<span class="price-cell__amount is-muted">—</span>';
    let bestSub = 'не проверено';
    let deltaHtml = '';

    if (isLoading) {
      bestValue = '<span class="spinner" aria-hidden="true"></span>';
      bestSub = 'проверяем…';
    } else if (info.status === 'ok') {
      bestValue = `<span class="price-cell__amount is-good">${formatUSD(info.bestPrice)}</span>`;
      bestSub = `${escapeHtml(MARKETS[info.best.source]?.label || info.best.source)} · ${formatClock(new Date(info.at || Date.now()))}`;
      const deltaClass = info.delta > 0 ? 'delta--bad' : 'delta--good';
      deltaHtml = `<span class="delta ${deltaClass}">${info.delta > 0 ? '+' : '−'}${Math.abs(info.delta).toFixed(1)}%</span>`;
    } else if (info.status === 'error') {
      bestSub = 'нет данных';
    }

    let noteClass = '';
    let noteIcon = 'clock';
    let noteText = 'Проверьте цены, чтобы увидеть лучшую сделку';

    if (info.status === 'loading') {
      noteIcon = 'refresh';
      noteText = 'Опрашиваем Steam, CSFloat и Lis-Skins…';
    } else if (info.status === 'error') {
      noteClass = 'is-error';
      noteIcon = 'alert';
      noteText = info.error;
    } else if (info.status === 'ok') {
      if (info.hit) {
        noteClass = 'is-good';
        noteIcon = 'check';
        noteText = `Цель достигнута — ниже на ${formatUSD(target - info.bestPrice)}`;
      } else {
        noteIcon = 'trend-up';
        noteText = `До цели ещё ${formatUSD(info.bestPrice - target)}`;
      }
    }

    const meterWidth = info.status === 'ok'
      ? Math.max(3, Math.min(100, info.hit ? 100 : (target / info.bestPrice) * 100))
      : 0;

    const checkLabel = isLoading
      ? 'Проверяем…'
      : info.status === 'ok'
        ? 'Цены на площадках'
        : 'Проверить цены';

    return `<article class="skin-card${info.status === 'ok' && info.hit ? ' is-hit' : ''}"
        data-item-id="${id}" style="--rarity-color:${rarityColor}">
      <div class="skin-card__visual">
        <div class="skin-card__identity">
          ${categoryLabel ? `<p class="skin-card__category">${escapeHtml(categoryLabel)}</p>` : ''}
          <h3 class="skin-card__name" title="${escapeHtml(item.item_name)}">${escapeHtml(base)}</h3>
          <div class="skin-card__tags">${conditionTag}${hitTag}</div>
        </div>
        <div class="skin-card__art${imageUrl ? ' has-image' : ''}">
          <span class="skin-card__art-fallback">${escapeHtml(initials)}</span>
          ${imageUrl
        ? `<img class="skin-card__image" src="${escapeHtml(imageUrl)}" alt="" loading="lazy" decoding="async">`
        : ''}
        </div>
      </div>

      <div class="skin-card__content">
        <div class="price-board">
          <div class="price-cell">
            <span class="price-cell__label">Цель</span>
            <div class="price-cell__value">
              <span class="price-cell__amount">${formatUSD(target)}</span>
            </div>
            <span class="price-cell__sub">цель алерта</span>
          </div>
          <div class="price-cell">
            <span class="price-cell__label">Лучшая цена</span>
            <div class="price-cell__value">${bestValue}${deltaHtml}</div>
            <span class="price-cell__sub">${bestSub}</span>
          </div>
        </div>

        <div class="markets">${marketPillsHtml(item.markets)}</div>

        <div class="meter${info.status === 'ok' && info.hit ? ' is-hit' : ''}">
          <span style="width:${meterWidth}%"></span>
        </div>

        <p class="skin-card__note ${noteClass}" title="${escapeHtml(noteText)}">
          ${icon(noteIcon)}<span>${escapeHtml(noteText)}</span>
        </p>

        <div class="skin-card__actions">
          <button class="btn-check" type="button" data-action="open-prices" data-id="${id}" ${isLoading ? 'disabled' : ''}>
            ${isLoading ? '<span class="spinner"></span>' : icon('tag')}
            ${checkLabel}
          </button>
          <span class="skin-card__spacer"></span>
          <button class="icon-btn" type="button" data-action="open-markets" data-id="${id}"
            title="Площадки мониторинга" aria-label="Площадки мониторинга">${icon('tag')}</button>
          <button class="icon-btn" type="button" data-action="edit-target" data-id="${id}"
            title="Изменить целевую цену" aria-label="Изменить целевую цену">${icon('pencil')}</button>
          <button class="icon-btn is-danger" type="button" data-action="delete-item" data-id="${id}"
            title="Удалить скин" aria-label="Удалить скин">${icon('trash')}</button>
        </div>
      </div>
    </article>`;
  }

  function sortItems(items) {
    const sorted = items.slice();
    switch (state.sort) {
      case 'target-asc':
        return sorted.sort((a, b) => toNumber(a.target_price) - toNumber(b.target_price));
      case 'target-desc':
        return sorted.sort((a, b) => toNumber(b.target_price) - toNumber(a.target_price));
      case 'name':
        return sorted.sort((a, b) => String(a.item_name).localeCompare(String(b.item_name), 'ru'));
      case 'recent':
      default:
        return sorted.sort((a, b) => {
          const first = parseServerDate(a.created_at)?.getTime() || 0;
          const second = parseServerDate(b.created_at)?.getTime() || 0;
          return second - first;
        });
    }
  }

  function visibleItems() {
    const query = state.search.trim().toLowerCase();

    return sortItems(
      state.items.filter((item) => {
        if (query && !String(item.item_name).toLowerCase().includes(query)) return false;
        const info = getPriceState(item);
        if (state.filter === 'hit') return info.status === 'ok' && info.hit;
        if (state.filter === 'unknown') return info.status !== 'ok';
        return true;
      })
    );
  }

  function renderGrid() {
    const grid = $('#items-grid');
    if (!grid) return;

    if (state.itemsStatus === 'loading' && !state.items.length) {
      grid.innerHTML = skeletonCardHtml() + skeletonCardHtml() + skeletonCardHtml();
      grid.setAttribute('aria-busy', 'true');
      grid.classList.remove('no-anim');
      return;
    }

    if (state.itemsStatus === 'error' && !state.items.length) {
      grid.innerHTML = `<div class="inline-error">
        <span class="empty__icon">${icon('alert')}</span>
        <p class="inline-error__title">Не удалось загрузить скины</p>
        <p class="inline-error__text">${escapeHtml(state.itemsError)}</p>
        <button class="btn btn-secondary btn-sm" type="button" data-action="retry-items">
          ${icon('refresh')} Повторить
        </button>
      </div>`;
      grid.setAttribute('aria-busy', 'false');
      return;
    }

    if (!state.items.length) {
      grid.innerHTML = emptyStateHtml();
      grid.setAttribute('aria-busy', 'false');
      return;
    }

    const items = visibleItems();
    if (!items.length) {
      grid.innerHTML = filteredEmptyStateHtml();
      grid.setAttribute('aria-busy', 'false');
      return;
    }

    grid.innerHTML = items.map(cardHtml).join('');
    grid.querySelectorAll('.skin-card__image').forEach((image) => {
      image.addEventListener('error', () => {
        image.closest('.skin-card__art')?.classList.remove('has-image');
        image.remove();
      }, { once: true });
    });
    grid.setAttribute('aria-busy', 'false');

    if (state.gridRendered) grid.classList.add('no-anim');
    else state.gridRendered = true;
  }

  function renderStats() {
    const total = state.items.length;
    let checked = 0;
    let hits = 0;
    state.items.forEach((item) => {
      const info = getPriceState(item);
      if (info.status === 'ok') {
        checked += 1;
        if (info.hit) hits += 1;
      }
    });

    const totalNode = $('#stat-total');
    if (totalNode) totalNode.textContent = String(total);

    const totalHint = $('#stat-total-hint');
    if (totalHint) totalHint.textContent = plural(total, ['скин', 'скина', 'скинов']);

    const hitsNode = $('#stat-hits');
    if (hitsNode) hitsNode.textContent = checked ? String(hits) : '—';

    const hitsHint = $('#stat-hits-hint');
    if (hitsHint) {
      hitsHint.textContent = checked
        ? `из ${checked} ${plural(checked, ['проверенного', 'проверенных', 'проверенных'])}`
        : 'цены ещё не проверялись';
    }

    const navCount = $('#nav-count');
    if (navCount) navCount.textContent = String(total);

    const pageSub = $('#page-sub');
    if (pageSub) {
      pageSub.textContent = total
        ? `${total} ${plural(total, ['скин', 'скина', 'скинов'])} · мониторинг каждые 5 минут`
        : 'Добавьте первый скин, чтобы начать мониторинг';
    }
  }

  function renderCounts() {
    const total = state.items.length;
    let hits = 0;
    let unknown = 0;

    state.items.forEach((item) => {
      const info = getPriceState(item);
      if (info.status === 'ok') {
        if (info.hit) hits += 1;
      } else {
        unknown += 1;
      }
    });

    const counts = { all: total, hit: hits, unknown };
    $$('[data-count]').forEach((node) => {
      node.textContent = String(counts[node.dataset.count] ?? 0);
    });

    const resultNode = $('#result-count');
    if (resultNode) {
      const visible = visibleItems().length;
      resultNode.textContent = visible === total
        ? `${total} ${plural(total, ['скин', 'скина', 'скинов'])}`
        : `${visible} из ${total}`;
    }

    $$('.filter').forEach((button) => {
      const active = button.dataset.filter === state.filter;
      button.classList.toggle('is-active', active);
      button.setAttribute('aria-pressed', String(active));
    });
  }

  function refreshDashboard() {
    if (state.view !== 'dashboard') return;
    renderStats();
    renderCounts();
    renderGrid();
  }

  /* ---------------------------------------------------------------------------
     Тема
     ------------------------------------------------------------------------ */

  function syncThemeControls() {
    $$('[data-action="set-theme"]').forEach((button) => {
      if (button.hasAttribute('data-theme-toggle')) {
        const nextTheme = state.theme === 'dark' ? 'light' : 'dark';
        button.dataset.theme = nextTheme;
        button.innerHTML = icon(nextTheme === 'dark' ? 'moon' : 'sun');
        const label = nextTheme === 'dark' ? 'Включить тёмную тему' : 'Включить светлую тему';
        button.setAttribute('aria-label', label);
        button.title = label;
      } else {
        const active = button.dataset.theme === state.theme;
        button.classList.toggle('is-active', active);
        button.setAttribute('aria-pressed', String(active));
      }
    });
  }

  function applyTheme(theme) {
    state.theme = theme === 'light' ? 'light' : 'dark';
    document.documentElement.classList.toggle('dark', state.theme === 'dark');
    storageSet(STORAGE_KEYS.theme, state.theme);

    const meta = document.querySelector('meta[name="theme-color"]');
    if (meta) meta.setAttribute('content', state.theme === 'dark' ? '#1a1a1a' : '#f0f0f0');

    syncThemeControls();
  }

  function initTheme() {
    const stored = storageGet(STORAGE_KEYS.theme);
    const theme = stored === 'light' || stored === 'dark' ? stored : 'dark';
    applyTheme(theme);
  }

  /* ---------------------------------------------------------------------------
     Логин / логаут / загрузка
     ------------------------------------------------------------------------ */

  function closeDrawer() {
    document.body.classList.remove('drawer-open');
  }

  function logout() {
    clearToken();
    state.user = null;
    state.items = [];
    state.prices.clear();
    state.itemsStatus = 'idle';
    state.authMode = 'login';
    telegramLink = { value: '', at: 0 };
    closeModal({ restoreFocus: false });
    closeDrawer();
    renderLanding();
    toast('Вы вышли из аккаунта', 'Данные сохранены на сервере.', 'info');
    scrollTop();
  }

  function bootScreenHtml() {
    return `<div class="boot-screen">
      <div class="boot-screen__mark" aria-hidden="true"></div>
      <p class="boot-screen__text">Загружаем радар цен…</p>
    </div>`;
  }

  function bootErrorHtml(message) {
    return `<div class="boot-error">
      <span class="empty__icon">${icon('alert')}</span>
      <h1 class="empty__title">Сервер недоступен</h1>
      <p class="empty__text">${escapeHtml(message)}</p>
      <div class="boot-error__actions">
        <button class="btn btn-primary" type="button" data-action="retry-boot">
          ${icon('refresh')} Повторить
        </button>
        <button class="btn btn-ghost" type="button" data-action="logout">Выйти</button>
      </div>
    </div>`;
  }

  async function boot() {
    initTheme();
    closeDrawer();
    void loadCatalog();

    const token = getToken();
    if (!token) {
      state.authMode = 'login';
      renderLanding();
      return;
    }

    const app = $('#app');
    if (app) app.innerHTML = bootScreenHtml();

    try {
      state.user = await api.me();
      await enterDashboard();
    } catch (error) {
      if (error.status === 401) {
        if (state.view !== 'auth') renderAuth();
        return;
      }
      if (app) app.innerHTML = bootErrorHtml(error.message);
    }
  }

  /* ---------------------------------------------------------------------------
     Обработчики действий
     ------------------------------------------------------------------------ */

  async function handleAction(action, element) {
    const id = Number(element.dataset.id || 0);

    switch (action) {
      case 'toggle-sidebar':
        document.body.classList.toggle('drawer-open');
        break;

      case 'close-sidebar':
        closeDrawer();
        break;

      case 'nav-top':
        closeDrawer();
        scrollTop();
        break;

      case 'add-item':
        closeDrawer();
        openAddItemModal();
        break;

      case 'quick-add':
        closeDrawer();
        openAddItemModal(element.dataset.name || '');
        break;

      case 'quick-fill': {
        const input = $('#add-item-name');
        if (input instanceof HTMLInputElement) {
          input.value = element.dataset.name || '';
          input.dispatchEvent(new Event('input', { bubbles: true }));
          input.focus();
          input.setSelectionRange(input.value.length, input.value.length);
        }
        break;
      }

      case 'filter':
        if (state.filter !== element.dataset.filter) {
          state.filter = element.dataset.filter || 'all';
          refreshDashboard();
        }
        break;

      case 'reset-filters': {
        state.filter = 'all';
        state.search = '';
        const searchInput = $('#search-input');
        if (searchInput) searchInput.value = '';
        const clearButton = $('.search__clear');
        if (clearButton) clearButton.hidden = true;
        refreshDashboard();
        break;
      }

      case 'clear-search': {
        state.search = '';
        const searchInput = $('#search-input');
        if (searchInput) {
          searchInput.value = '';
          searchInput.focus();
        }
        const clearButton = $('.search__clear');
        if (clearButton) clearButton.hidden = true;
        refreshDashboard();
        break;
      }

      case 'open-prices':
        openPricesModal(id);
        break;

      case 'refresh-prices':
        await refreshPrices(id, { force: true });
        break;

      case 'edit-target':
        openEditTargetModal(id, { returnToPrices: element.dataset.return === 'prices' });
        break;

      case 'open-markets':
        openMarketsModal(id, { returnToPrices: element.dataset.return === 'prices' });
        break;

      case 'delete-item':
        openDeleteModal(id);
        break;

      case 'confirm-delete':
        await deleteItem(id, element);
        break;

      case 'open-telegram':
        closeDrawer();
        await openTelegramModal();
        break;

      case 'check-telegram':
        await checkTelegramConnection(element);
        break;

      case 'copy-telegram':
        await copyTelegramLink();
        break;

      case 'retry-telegram':
        await loadTelegramLink({ force: true });
        break;

      case 'set-theme':
        applyTheme(element.dataset.theme);
        break;

      case 'logout':
        logout();
        break;

      case 'retry-items':
        await loadItems();
        break;

      case 'retry-boot':
        await boot();
        break;

      case 'nav-landing':
        if (state.view !== 'landing') renderLanding();
        scrollTop();
        break;

      case 'go-login':
        state.authMode = 'login';
        renderAuth();
        scrollTop();
        break;

      case 'go-register':
        state.authMode = 'register';
        renderAuth();
        scrollTop();
        break;

      case 'auth-mode': {
        const mode = element.dataset.mode === 'register' ? 'register' : 'login';
        if (state.authMode !== mode) {
          state.authMode = mode;
          renderAuth();
        }
        break;
      }

      case 'toggle-password': {
        const wrapper = element.closest('.input-wrap');
        const input = wrapper?.querySelector('input');
        if (!(input instanceof HTMLInputElement)) break;
        const show = input.type === 'password';
        input.type = show ? 'text' : 'password';
        element.innerHTML = icon(show ? 'eye-off' : 'eye');
        element.setAttribute('aria-label', show ? 'Скрыть пароль' : 'Показать пароль');
        element.setAttribute('aria-pressed', String(show));
        input.focus();
        break;
      }

      case 'close-modal':
        closeModal();
        break;

      default:
        break;
    }
  }

  /* ---------------------------------------------------------------------------
     Глобальные события
     ------------------------------------------------------------------------ */

  document.addEventListener('click', (event) => {
    const target = event.target instanceof Element ? event.target : null;
    if (!target) return;

    const element = target.closest('[data-action]');
    if (!element) return;

    const action = element.dataset.action;
    if (!action) return;

    if (element instanceof HTMLAnchorElement && action !== 'copy-telegram') {
      event.preventDefault();
    }

    Promise.resolve(handleAction(action, element)).catch((error) => {
      console.error('[trackskins]', error);
      toast('Что-то пошло не так', error?.message || 'Попробуйте ещё раз.', 'error');
    });
  });

  document.addEventListener('change', (event) => {
    const input = event.target;
    if (!(input instanceof HTMLInputElement)) return;
    if (input.type === 'checkbox' && input.closest('.market-option')) {
      input.closest('.market-option').classList.toggle('is-checked', input.checked);
      const field = input.closest('.field');
      clearFieldError(field);
    }
  });

  document.addEventListener('keydown', (event) => {
    if (event.key === 'Escape') {
      if ($('#modal-root')?.firstElementChild) {
        event.preventDefault();
        closeModal();
      } else if (document.body.classList.contains('drawer-open')) {
        closeDrawer();
      }
    }
  });

  window.addEventListener('resize', () => {
    if (window.innerWidth >= 1024 && document.body.classList.contains('drawer-open')) {
      closeDrawer();
    }
  });

  /* ---------------------------------------------------------------------------
     Старт
     ------------------------------------------------------------------------ */

  boot();
})();
