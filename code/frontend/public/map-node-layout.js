/* Small-screen flag geometry shared by drawing and pointer hit testing. */
(function (root) {
  const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
  const overlaps = (a, b, gap = 4) => a.x < b.x + b.width + gap && b.x < a.x + a.width + gap &&
    a.y < b.y + b.height + gap && b.y < a.y + a.height + gap;
  const contains = (rect, x, y) => rect && x >= rect.x && x <= rect.x + rect.width &&
    y >= rect.y && y <= rect.y + rect.height;

  function layout(items, view) {
    const nodes = items.map(item => {
      const nearest = Math.min(...items.filter(other => other.id !== item.id)
        .map(other => Math.hypot(other.x - item.x, other.y - item.y)));
      const scale = Math.max(view.zoom, Math.min(Math.max(.75, view.zoom), nearest / 64));
      const width = Math.max(44, 29 * scale), height = Math.max(44, 36 * scale);
      return {...item, scale, label: null,
        icon: {x:item.x - 9 * scale, y:item.y - 27 * scale, width:29 * scale, height:36 * scale},
        touch: {x:item.x + 5.5 * scale - width / 2, y:item.y - 9 * scale - height / 2, width, height}};
    });
    const labels = [];
    for (const node of nodes) {
      if (node.scale < .75 || node.x < 0 || node.x > view.width || node.y < 0 || node.y > view.height) continue;
      const width = node.metrics.width * node.scale, height = node.metrics.height * node.scale;
      if (width > view.width - 12) continue;
      const x = clamp(node.x - width / 2, 6, view.width - width - 6);
      for (const top of [node.y + 20 * node.scale, node.y - 27 * node.scale - height - 8]) {
        const box = {x, y:clamp(top, 6, view.height - height - 6), width, height};
        if (nodes.some(other => overlaps(box, other.icon) || (other !== node && overlaps(box, other.touch))) ||
            labels.some(other => overlaps(box, other))) continue;
        node.label = box;
        labels.push(box);
        break;
      }
    }
    return nodes;
  }

  function hit(nodes, x, y) {
    const matches = nodes.filter(node => contains(node.touch, x, y) || contains(node.label, x, y));
    return matches.length === 1 ? matches[0].id : null;
  }
  root.MapNodeLayout = {layout, hit};
})(globalThis);
