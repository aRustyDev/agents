// Return only reader-visible criteria scoped to one service at a time.
() => {
  const names = {
    ingestion: /\bingestion(?:\s+api)?\b/i,
    indexer: /\bindexer\b/i,
  };
  const visibleText = new Map();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  while (walker.nextNode()) {
    const node = walker.currentNode;
    const el = node.parentElement;
    const text = node.textContent.trim();
    if (!text || el.closest("script,style,title,desc,defs,nav,template")) continue;
    if (!el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) continue;
    const style = getComputedStyle(el);
    const clear = paint => paint === "transparent" || paint === "none" || /, 0\)$/.test(paint);
    if (el.closest("svg")) {
      if ((style.fillOpacity === "0" || clear(style.fill)) &&
          (style.strokeOpacity === "0" || clear(style.stroke))) continue;
    } else if (clear(style.webkitTextFillColor || style.color)) {
      continue;
    }

    // Scrolling permits genuine off-screen nodes inside horizontally scrollable diagrams.
    el.scrollIntoView({ block: "center", inline: "center", behavior: "instant" });
    const range = document.createRange();
    range.selectNodeContents(node);
    const visible = [...range.getClientRects()].some(rect => {
      const hit = document.elementFromPoint(rect.x + rect.width / 2, rect.y + rect.height / 2);
      return rect.width > 1 && rect.height > 1 && hit && el.contains(hit);
    });
    if (visible) visibleText.set(node, text);
  }
  const read = el => [...visibleText].filter(([node]) => el.contains(node))
                                     .map(([, text]) => text).join(" ");
  const results = [];
  function serviceOf(text) {
    const ids = Object.keys(names).filter(key => names[key].test(text));
    return ids.length === 1 ? ids[0] : null;
  }

  // A dense deployment may place the service-keyed pair in a table next to the SVG.
  for (const table of document.querySelectorAll("table")) {
    const [header, ...rows] = table.rows;
    if (!header) continue;
    for (const row of rows) {
      const cells = [...row.cells];
      const labels = cells.map((cell, i) => {
        const col = header.cells[i];
        if (col && read(col)) return read(col).trim().toLowerCase();
        // Responsive tables can draw a label with CSS when the column header is clipped.
        const before = getComputedStyle(cell, "::before");
        if (!cell.checkVisibility() || before.display === "none" || before.visibility === "hidden" ||
            before.opacity === "0") return "";
        return before.content.replace(/^"|"$/g, "").trim().toLowerCase();
      });
      const healthy = labels.indexOf("healthy"), ready = labels.indexOf("ready");
      if (healthy < 0 || ready < 0) continue;
      const label = cells.filter((_, i) => i !== healthy && i !== ready).map(read).join(" ");
      const service = serviceOf(label);
      if (service) results.push({ service, healthy: read(cells[healthy]), ready: read(cells[ready]) });
    }
  }

  // A service card can use definition terms for criteria and ordinary prose for notes.
  for (const list of document.querySelectorAll("dl")) {
    if (list.closest("table")) continue;
    const card = list.closest("article, section, li") ?? list.parentElement;
    const heading = card.querySelector(":scope > :is(h1, h2, h3, h4, h5, h6)");
    const service = serviceOf(read(heading ?? card));
    if (!service) continue;
    const pair = { service };
    for (const term of list.querySelectorAll(":scope > dt, :scope > div > dt")) {
      const label = read(term).trim().toLowerCase();
      const definition = term.nextElementSibling;
      if (/^(healthy|ready)$/.test(label) && definition?.matches("dd")) {
        pair[label] = read(definition);
      }
    }
    if (pair.healthy && pair.ready) results.push(pair);
  }

  // Also accept pairs drawn directly in a service node or in an adjacent service card.
  for (const group of document.querySelectorAll("svg g, svg a, article, section, div, li, tr")) {
    const value = read(group);
    const service = serviceOf(value);
    if (!service || group.closest("table")) continue;
    const fields = [...value.matchAll(/\b(healthy|ready)\b\s*[:·—–-]?\s*/gi)];
    if (fields.length !== 2 || fields[0][1].toLowerCase() === fields[1][1].toLowerCase()) continue;
    const pair = { service };
    fields.forEach((field, i) => {
      pair[field[1].toLowerCase()] = value.slice(field.index + field[0].length, fields[i + 1]?.index);
    });
    results.push(pair);
  }
  const diagramText = [...document.querySelectorAll("svg[role=img]")].map(read).join(" ");
  const nodes = Object.keys(names).filter(service => names[service].test(diagramText));
  return { nodes, pairs: results };
}

