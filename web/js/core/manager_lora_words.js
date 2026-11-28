// Ayaori Profile ManagerのLoRA trigger word。純関数だけを置く。
//
// display_lora_words は "a, !b, c" の形で、"!" の付いた語がOFF。値の意味と取込みの規則は
// 以前の集約ファイル（updateLoraTags、getConnectedNodeText、
// getWirelessNodeText）と同じにしている。
// ComfyUIのappをimportしない（Nodeのtestから読み込むため）。

const TOGGLE_CLASS = "TriggerWord Toggle (LoraManager)";
const SEPARATOR = /[,，\n]/;

function isLoraSyntax(text) {
    return typeof text === "string" && (text.includes("<lora:") || text.includes("<LORA:"));
}

function nodeType(node) {
    return (node && (node.comfyClass || node.type)) || "";
}

function splitWords(text) {
    return String(text ?? "").split(SEPARATOR).map(w => w.trim()).filter(w => w.length > 0);
}

export function parseWordStates(text) {
    return splitWords(text).map(part => part.startsWith("!")
        ? { word: part.substring(1).trim(), on: false }
        : { word: part, on: true });
}

export function serializeWordStates(states) {
    return states.map(s => (s.on ? s.word : `!${s.word}`)).join(", ");
}

// 上流の語の順に並べ、残った語は状態を保ち、新しい語はON、消えた語は除く
export function mergeUpstream(states, upstreamText) {
    const known = new Map(states.map(s => [s.word, s.on]));
    return splitWords(upstreamText).map(part => {
        const word = part.startsWith("!") ? part.substring(1).trim() : part;
        return { word, on: known.has(word) ? known.get(word) : true };
    });
}

export function toggleWord(states, word) {
    return states.map(s => (s.word === word ? { word: s.word, on: !s.on } : { ...s }));
}

// TriggerWord Toggle（LoraManager）の有効な語。groupは有効なitemだけを結ぶ。
// tagの入れ物が無ければ null
function toggleActiveWords(node) {
    const tagWidget = (node.widgets || []).find(w => w.name === "toggle_trigger_words") || node.tagWidget;
    if (!tagWidget || !Array.isArray(tagWidget.value)) return null;
    const words = [];
    for (const tag of tagWidget.value) {
        if (!tag || !tag.active) continue;
        if (Array.isArray(tag.items)) {
            const items = tag.items.filter(item => item.active).map(item => item.text);
            if (items.length > 0) words.push(items.join(", "));
        } else {
            words.push(tag.text);
        }
    }
    return words;
}

// LoRA_trigger_words の接続元ノードから語の文字列を読む
export function readSourceText(sourceNode, originSlot) {
    if (!sourceNode) return "";
    const type = nodeType(sourceNode);

    if (type === TOGGLE_CLASS) {
        const active = toggleActiveWords(sourceNode);
        if (active !== null) {
            const result = active.join(", ");
            if (!isLoraSyntax(result)) return result;
        }
    }

    const widgets = sourceNode.widgets || [];
    if (type === "PrimitiveNode" && widgets.length > 0) {
        const value = widgets[0].value;
        if (typeof value === "string" && !isLoraSyntax(value)) return value;
    }

    const lower = type.toLowerCase();
    const isLoader = (lower.includes("lora") || lower.includes("loader")) && !lower.includes("toggle");
    if (widgets.length > 0) {
        const priority = isLoader
            ? ["lora_name", "LoRA_trigger_words"]
            : ["text", "value", "string", "lora_name", "LoRA_trigger_words"];
        for (const name of priority) {
            const w = widgets.find(x => x.name === name);
            if (w && typeof w.value === "string" && !isLoraSyntax(w.value)) return w.value;
        }
        const plain = widgets.find(w => typeof w.value === "string"
            && w.name !== "display_status" && w.name !== "display_info" && w.name !== "memo");
        if (plain && !isLoader && !isLoraSyntax(plain.value)) return plain.value;
    }

    const slot = (sourceNode.outputs || [])[originSlot];
    if (slot && typeof slot.value === "string" && !isLoraSyntax(slot.value)) return slot.value;
    return "";
}

// LoRA_trigger_words が未接続のときの workflow 全体の走査（無線）
export function scanWireless(nodes) {
    const all = Array.isArray(nodes) ? nodes : [];
    const toggles = all.filter(n => nodeType(n) === TOGGLE_CLASS);
    const words = [];
    if (toggles.length > 0) {
        for (const node of toggles) words.push(...(toggleActiveWords(node) || []));
        return words.join(", ");
    }
    const priority = ["lora_name", "LoRA_trigger_words", "text", "trigger_words", "tags"];
    for (const node of all) {
        const lower = nodeType(node).toLowerCase();
        if (!(lower.includes("lora") || lower.includes("loader"))) continue;
        if (lower.includes("toggle") || lower.includes("profile")) continue;
        for (const name of priority) {
            const w = (node.widgets || []).find(x => x.name === name);
            if (w && typeof w.value === "string" && !isLoraSyntax(w.value) && w.value.trim()) words.push(w.value);
        }
        for (const slot of node.outputs || []) {
            if (slot && slot.type === "STRING" && typeof slot.value === "string"
                && !isLoraSyntax(slot.value) && slot.value.trim()) words.push(slot.value);
        }
    }
    return words.join(", ");
}

// format は言語ごとの文（none、count）。count の {on}、{total} を数で置き換える。省略時は英語
const SUMMARY_EN = Object.freeze({ none: "LoRA words: none", count: "LoRA words: {on}/{total} on" });

export function summarize(text, format = SUMMARY_EN) {
    const states = parseWordStates(text);
    if (states.length === 0) return format.none;
    const counts = { on: states.filter(s => s.on).length, total: states.length };
    return format.count.replace(/\{(on|total)\}/g, (_, key) => String(counts[key]));
}
