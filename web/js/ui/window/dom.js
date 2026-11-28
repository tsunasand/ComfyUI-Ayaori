// 安全なDOM組立て。
//
// 文字列は常に textContent で入れる。HTML文字列を挿入しない。documentを引数で
// 受け取るので、Nodeのtestでは偽のdocumentを渡せる。

export function el(doc, tag, options = {}) {
    const node = doc.createElement(tag);
    if (options.className) node.className = options.className;
    if (options.text !== undefined && options.text !== null) node.textContent = String(options.text);
    if (options.title) node.title = String(options.title);
    for (const child of options.children || []) {
        if (child !== null && child !== undefined) node.appendChild(child);
    }
    return node;
}

export function clear(node) {
    while (node.firstChild) node.removeChild(node.firstChild);
}

export function option(doc, value, label, selected = false) {
    const node = doc.createElement("option");
    node.value = String(value);
    node.textContent = String(label);
    node.selected = Boolean(selected);
    return node;
}
