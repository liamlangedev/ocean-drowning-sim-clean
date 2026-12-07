'use strict';

(() => {
  const status = document.getElementById('evidence-status');
  const cards = document.getElementById('evidence-examples');

  function localReviewURL(value) {
    if (typeof value !== 'string') return null;
    try {
      const url = new URL(value);
      if (url.protocol === 'http:' && ['127.0.0.1', 'localhost'].includes(url.hostname) && !url.username && !url.password) {
        return url.href;
      }
    } catch {
      // The optional link is shown only for a valid loopback URL.
    }
    return null;
  }

  const count = (value) => Number.isSafeInteger(value) && value >= 0 ? SW.fmt(value) : 'Nicht verfügbar';
  const score = (value) => Number.isFinite(value) && value >= 0 && value <= 1 ? SW.percent(value, 2) : null;

  function exampleCard(label, example) {
    const url = localReviewURL(example?.review_url);
    const rows = [
      ['YOLOX · Personenboxen', count(example?.yolox_detections)],
      ['Spurverlust · Prüfhinweise', count(example?.track_loss_events)],
      ['Klassifikator · Notlagen-Score', score(example?.classifier_score) ?? 'Kein Score verfügbar'],
      ['Klassifikator · Schwelle', score(example?.classifier_threshold) ?? 'Keine Schwelle angegeben'],
    ];
    return SW.el('article', { class: 'card' },
      SW.el('div', { class: 'card__head' },
        SW.el('h3', { class: 'card__title', text: label }),
        SW.el('span', { class: 'badge badge--brand', text: 'Szenenlabel' }),
      ),
      SW.el('div', { class: 'card__body' },
        example?.title && typeof example.title === 'string' ? SW.el('p', { text: example.title }) : null,
        SW.el('dl', { class: 'stack stack--sm' }, rows.map(([name, value]) => SW.el('div', { class: 'cluster cluster--between' },
          SW.el('dt', { class: 'small', text: name }), SW.el('dd', { class: 'mono small', text: value }),
        ))),
        SW.el('div', { class: 'cluster' }, url
          ? SW.el('a', { class: 'btn btn--sm', href: url, target: '_blank', rel: 'noopener', text: 'In der lokalen Wache sichten', 'aria-label': `${label}: in der Wache sichten (neuer Tab)` })
          : SW.el('p', { class: 'muted small', text: 'Keine lokale Wache verlinkt.' }),
        ),
      ),
    );
  }

  async function load() {
    const response = await fetch('evidence.json', { cache: 'no-store' });
    if (!response.ok) throw new Error('Erkennungsdaten fehlen');
    const { examples } = await response.json();
    if (!Array.isArray(examples)) throw new Error('Erkennungsdaten ungültig');
    const safe = examples.find((example) => example?.kind === 'safe');
    const positive = examples.find((example) => example?.kind === 'positive');
    if (!safe && !positive) throw new Error('Keine Beispiele');
    cards.replaceChildren(exampleCard('Ohne Notlage', safe), exampleCard('Simulierte Notlage', positive));
    status.textContent = safe && positive ? '' : 'Für eines der beiden Beispiele fehlen Erkennungsdaten.';
  }

  load().catch(() => {
    status.textContent = 'Für diese Demo sind keine Erkennungsdaten oder lokalen Wache-Links verfügbar.';
  });
})();
