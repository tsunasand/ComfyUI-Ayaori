// Ayaori Control CenterのLoRA trigger word。純関数だけを置く。
//
// display_lora_words は "a, !b, c" の形で、"!" の付いた語がOFF。値の意味は
// 以前の集約ファイル（updateLoraTags）と同じにしている。
// 語は重みを外した形で見分ける。TriggerWord Toggle は重みを付けると "(語:0.8)"、
// グループは "(a, b:0.80)" を出すが、画面でON/OFFするのは重みの無い語なので、
// 文字のまま比べるとOFFが効かない。区切りと重みの読み方は backend と同じ。
// ComfyUIのappをimportしない（Nodeのtestから読み込むため）。

const SEPARATORS = new Set([",", "，", "\n", "\r"]);
const WEIGHTED = /^\(([\s\S]+):(-?(?:\d+\.?\d*|\.\d+))\)$/;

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

export function toggleWord(states, word) {
    return states.map(s => (s.word === word ? { word: s.word, on: !s.on } : { ...s }));
}

// format は言語ごとの文（none、count）。count の {on}、{total} を数で置き換える。省略時は英語
const SUMMARY_EN = Object.freeze({ none: "LoRA words: none", count: "LoRA words: {on}/{total} on" });

export function summarize(text, format = SUMMARY_EN) {
    const states = parseWordStates(text);
    if (states.length === 0) return format.none;
    const counts = { on: states.filter(s => s.on).length, total: states.length };
    return format.count.replace(/\{(on|total)\}/g, (_, key) => String(counts[key]));
}
