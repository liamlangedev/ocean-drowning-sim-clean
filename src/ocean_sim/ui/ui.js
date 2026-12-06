'use strict';
/* Shared DOM and formatting helpers for every Seewacht surface.
 * Classic script on purpose: the surfaces are served by small stdlib HTTP servers without a bundler.
 * Exposes a single global `SW`. All text goes through textContent - no HTML injection.
 */
(function () {
  const SW = {};

  /** Create an element. props: {class, text, dataset, style, hidden, aria-*, on<event>}; children may be nested arrays. */
  SW.el = function (tag, props, ...children) {
    const node = document.createElement(tag);
    for (const [key, value] of Object.entries(props || {})) {
      if (value === undefined || value === null || value === false) continue;
      if (key === 'class') node.className = value;
      else if (key === 'text') node.textContent = value;
      else if (key === 'dataset') Object.assign(node.dataset, value);
      else if (key === 'style') Object.assign(node.style, value);
      else if (key.startsWith('on') && typeof value === 'function') node.addEventListener(key.slice(2), value);
      else node.setAttribute(key, value === true ? '' : value);
    }
    node.append(...children.flat(Infinity).filter((child) => child !== null && child !== undefined && child !== false));
    return node;
  };

  /** German number formatting with a fixed maximum of fraction digits. */
  SW.fmt = function (value, digits = 2) {
    return Number(value).toLocaleString('de-DE', { maximumFractionDigits: digits });
  };

  /** Seconds as a German clock value, e.g. "3,50 s". */
  SW.clock = function (seconds, digits = 2) {
    return Number(seconds).toLocaleString('de-DE', { minimumFractionDigits: digits, maximumFractionDigits: digits }) + ' s';
  };

  /** Percentage from a 0..1 ratio, e.g. "87,5 %". */
  SW.percent = function (ratio, digits = 1) {
    return SW.fmt(Number(ratio) * 100, digits) + ' %';
  };

  /** Data table. columns: [{label, numeric}], rows: array of arrays of strings or nodes. */
  SW.table = function (columns, rows, caption) {
    const table = SW.el('table', { class: 'table' });
    if (caption) table.append(SW.el('caption', { text: caption }));
    const head = SW.el('tr');
    for (const column of columns) head.append(SW.el('th', { scope: 'col', class: column.numeric ? 'num' : null, text: column.label }));
    table.append(SW.el('thead', {}, head));
    const body = SW.el('tbody');
    for (const row of rows) {
      const tr = SW.el('tr');
      columns.forEach((column, index) => {
        const value = row[index];
        const cell = SW.el('td', { class: column.numeric ? 'num' : null });
        if (value instanceof Node) cell.append(value);
        else cell.textContent = value === undefined || value === null ? '–' : value;
        tr.append(cell);
      });
      body.append(tr);
    }
    table.append(body);
    return SW.el('div', { class: 'table-wrap' }, table);
  };

  /** Mark one button of a group as pressed. */
  SW.setPressed = function (buttons, isActive) {
    for (const button of buttons) button.setAttribute('aria-pressed', String(Boolean(isActive(button))));
  };

  /** Read a design token, so canvas drawings follow the same palette as the CSS. */
  SW.token = function (name, fallback = '') {
    const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
    return value || fallback;
  };

  /** Image with lazy loading; alt defaults to empty (decorative) unless given. */
  SW.picture = function (src, alt = '', className = '') {
    const image = new Image();
    image.loading = 'lazy';
    image.decoding = 'async';
    image.className = className;
    image.src = src;
    image.alt = alt;
    return image;
  };

  /** Percentage string for absolutely positioned overlays inside a box of size w x h. */
  SW.boxStyle = function (box, width, height) {
    const [x0, y0, x1, y1] = box;
    return {
      left: `${(100 * x0) / width}%`,
      top: `${(100 * y0) / height}%`,
      width: `${(100 * (x1 - x0)) / width}%`,
      height: `${(100 * (y1 - y0)) / height}%`,
    };
  };

  window.SW = SW;
})();
