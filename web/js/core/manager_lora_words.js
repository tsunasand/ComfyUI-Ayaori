// Ayaori Control CenterのLoRA trigger word。純関数だけを置く。
//
// display_lora_words は "a, !b, c" の形で、"!" の付いた語がOFF。値の意味と接続元の読み方は
// 以前の集約ファイル（updateLoraTags、getConnectedNodeText）と同じにしている。
// 上流の語は LoRA_trigger_words の線からだけ取る。workflow 全体の走査はしない
// （下流に置いた TriggerWord Toggle の語まで逆流して表示に出ていたため）。
// 語は重みを外した形で見分ける。TriggerWord Toggle は重みを付けると "(語:0.8)"、
// グループは "(a, b:0.80)" を出すが、画面でON/OFFするのは重みの無い語なので、
// 文字のまま比べるとOFFが効かない。区切りと重みの読み方は backend と同じ。
// ComfyUIのappをimportしない（Nodeのtestから読み込むため）。

const TOGGLE_CLASS = "TriggerWord Toggle (LoraManager)";
const SEPARATORS = new Set([",", "，", "\n", "\r"]);
const WEIGHTED = /^\(([\s\S]+):(-?(?:\d+\.?\d*|\.\d+))\)$/;

function isLoraSyntax(text) {
    return typeof text === "string" && (text.includes("<lora:") || text.includes("<LORA:"));
}

function nodeType(node) {
    return (node && (node.comfyClass || node.type)) || "";
}

// 括弧の外のカンマ（半角・全角）と改行で区切る。"(a, b:0.80)" は1つのまま
function splitWords(text) {
    const parts = [];
    let current = "";
    let depth = 0;
    for (const char of String(text ?? "")) {
        if (char === "(") depth += 1;
        else if (char === ")" && depth > 0) depth -= 1;
        if (depth === 0 && SEPARATORS.has(char)) {
            parts.push(current);
            current = "";
        } else {
            current += char;
        }
    }
    parts.push(current);
    return parts.map(w => w.trim()).filter(w => w.length > 0);
}

// 1つの区切りの中の語（重みを外した形）。"(a, b:0.80)" は a と b、他はそのまま1語
function baseWords(part) {
    const match = WEIGHTED.exec(part);
    return match ? splitWords(match[1]) : [part];
}

// 区切りごとに "!" を見て、重みを外した語の状態にする。同じ語は先の位置に1回だけ。
// 同じ語が状態違いで2回ある時（以前の版で "(w:0.80), !w" のように別々に保存された値）は
// OFFを優先する。backend も同じ規則で、利用者が一度OFFにした語を黙って入れないため
function wordStates(text) {
    const states = [];
    const byWord = new Map();
    for (const part of splitWords(text)) {
        const off = part.startsWith("!");
        for (const word of baseWords(off ? part.substring(1).trim() : part)) {
            const known = byWord.get(word);
            if (known) {
                if (off) known.on = false;
                continue;
            }
            const state = { word, on: !off };
            byWord.set(word, state);
            states.push(state);
        }
    }
    return states;
}

export function parseWordStates(text) {
    return wordStates(text);
}

export function serializeWordStates(states) {
    return states.map(s => (s.on ? s.word : `!${s.word}`)).join(", ");
}

// 上流の語の順に並べ、残った語は状態を保ち、新しい語はON、消えた語は除く
export function mergeUpstream(states, upstreamText) {
    const known = new Map(states.map(s => [s.word, s.on]));
    return wordStates(upstreamText).map(({ word }) => ({ word, on: known.has(word) ? known.get(word) : true }));
}

// 上流が変わった時の新しい表示。上流の語（mergeUpstream）に続けて、今の表示のうち前回の
// 上流に無かった語（backend が足した profile の語）を状態ごと残す。上流に入った語は上流の
// 側に1回だけ。前回の上流にあって今回消えた語だけが外れる
export function mergeUpstreamKeepingOthers(states, previousUpstreamText, upstreamText) {
    const previous = new Set(parseWordStates(previousUpstreamText).map(s => s.word));
    const merged = mergeUpstream(states, upstreamText);
    const shown = new Set(merged.map(s => s.word));
    for (const s of states) {
        if (previous.has(s.word) || shown.has(s.word)) continue;
        merged.push({ word: s.word, on: s.on });
        shown.add(s.word);
    }
    return merged;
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

// format は言語ごとの文（none、count）。count の {on}、{total} を数で置き換える。省略時は英語
const SUMMARY_EN = Object.freeze({ none: "LoRA words: none", count: "LoRA words: {on}/{total} on" });

export function summarize(text, format = SUMMARY_EN) {
    const states = parseWordStates(text);
    if (states.length === 0) return format.none;
    const counts = { on: states.filter(s => s.on).length, total: states.length };
    return format.count.replace(/\{(on|total)\}/g, (_, key) => String(counts[key]));
}
