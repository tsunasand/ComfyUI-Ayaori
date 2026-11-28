// Ayaori Size Selectorの解像度の候補。
//
// 1本の ayaori_pipe につなぐAyaori Profile Selectorは1つ。Ayaori Size Selectorの候補は、自分の ayaori_pipe の上流に
// ある1つのAyaori Profile Selectorの target_resolutions から作る。上流は線をたどって探す（backendの
// extensions/image_nodes.py の AyaoriSizeSelector._upstream_profile_selectors と同じ規則）:
//   - たどる線は、受ける側の入力の型（node.inputs[i].type）が AYAORI_PIPE、AYAORI_PROFILE_CONFIG、* のものだけ
//   - Ayaori Profile Managerでは ayaori_profile_config だけをたどる
//   - mute（mode 2）、bypass（mode 4）のAyaori Profile Selectorは数えない。muteのノードの先はたどらない
//   - bypassした途中のノードは、frontend が実行の時にするのと同じく、出力 slot と受ける側の型から1本の入力へ解決する
// 行き着かない時と2つ以上の時は候補を変えず、status にその理由だけを出す。
//
// 取りに行くのはAyaori Size Selector自身（extensions/register.js）、送るのはAyaori Profile Selector
// （selector_node.js の syncSizeSelectorCandidates）。どちらもここの関数を使い、同じ文字の候補を作る。
// ComfyUIのappをimportしない。graphはノードの公開の参照（node.graph、graph.getLink、graph.getNodeById）だけを使う。

import { translate } from "../ui/window/i18n.js";
// 線をたどる部品は graph_links.js に移した（Ayaori Profile Managerの入力元と共用）
import { linkOf, nodeById, bypassInputIndex, MODE_MUTED, MODE_BYPASSED } from "./graph_links.js";

export const SIZE_SELECTOR_CLASS = "AyaoriSizeSelector";
const PROFILE_SELECTOR_CLASS = "AyaoriProfileSelector";
const PROFILE_MANAGER_CLASS = "AyaoriProfileManager";
const FOLLOWED_TYPES = new Set(["AYAORI_PIPE", "AYAORI_PROFILE_CONFIG", "*"]);
// 比は約分した2つの数がどちらも21以下の時だけ出す（2100x1100 は 21:11、2200x1300 の 22:13 は出さない）
const RATIO_LIMIT = 21;
const DEFAULT_OPTIONS = Object.freeze(["1: 1024x1024 (1:1)"]);

// ノード上のstatusの文（言語は Ayaori.Language。呼ぶ側が決めて渡す）
const MESSAGES = {
    en: {
        notFound: "Cannot get the profile resolutions: no Ayaori Profile Selector found upstream of ayaori_pipe.",
        multiple: "More than one Ayaori Profile Selector is connected to this ayaori_pipe (#{ids}). Do not switch between them; "
            + "use a separate Ayaori Profile Selector, Ayaori Profile Manager and Ayaori Size Selector for each model.",
    },
    ja: {
        notFound: "profileの候補を取れません: ayaori_pipeの上流にAyaori Profile Selectorが見つかりません",
        multiple: "1本のayaori_pipeに複数のAyaori Profile Selectorがつながっています（#{ids}）。switch等で切り替えずに、"
            + "modelごとにAyaori Profile Selector、Ayaori Profile Manager、Ayaori Size Selectorを分けてください",
    },
    "zh-CN": {
        notFound: "无法获取profile的候选：在ayaori_pipe的上游找不到Ayaori Profile Selector",
        multiple: "一条ayaori_pipe上连接了多个Ayaori Profile Selector（#{ids}）。请不要用switch等切换，"
            + "而是为每个model分别设置Ayaori Profile Selector、Ayaori Profile Manager和Ayaori Size Selector",
    },
    "zh-TW": {
        notFound: "無法取得profile的候選：在ayaori_pipe的上游找不到Ayaori Profile Selector",
        multiple: "一條ayaori_pipe上連接了多個Ayaori Profile Selector（#{ids}）。請不要用switch等切換，"
            + "而是為每個model分別設置Ayaori Profile Selector、Ayaori Profile Manager和Ayaori Size Selector",
    },
};

const isClass = (node, name) => Boolean(node) && (node.comfyClass === name || node.type === name);
export const isSizeSelector = node => isClass(node, SIZE_SELECTOR_CLASS);

function gcd(a, b) { return b === 0 ? a : gcd(b, a % b); }

// ── 候補の文字 ──

// `{i}: {w}x{h} ({a}:{b})`。行に書いた `(3:2)` 等は使わず、幅と高さから約分して付け直す。
// 番号は行の順（backendは resolution_select の先頭の番号で target_resolutions の行を選ぶ）
// 比を付けるのは、backendのProfileの経路（core/resolution.py の parse_profile_resolution_line）が使える
// 大きさと読む行だけ。行の先頭が半角の数字、半角の x か X、半角の数字（間に空白なし）で、幅・高さとも16〜16384。
// 後ろの書き添え（"(3:2)" 等）は読み飛ばす。そうでない行は番号と本文のままにし、選んで実行すると止まる
const PROFILE_RESOLUTION_MIN = 16;
const PROFILE_RESOLUTION_MAX = 16384;
const inProfileRange = v => v >= PROFILE_RESOLUTION_MIN && v <= PROFILE_RESOLUTION_MAX;
export function resolutionOptions(text) {
    const lines = String(text ?? "").split("\n").map(l => l.trim()).filter(l => l);
    if (lines.length === 0) return [...DEFAULT_OPTIONS];
    return lines.map((line, i) => {
        const m = line.match(/^([0-9]+)[xX]([0-9]+)/);
        if (!m) return `${i + 1}: ${line}`;
        const w = parseInt(m[1], 10), h = parseInt(m[2], 10);
        if (!inProfileRange(w) || !inProfileRange(h)) return `${i + 1}: ${line}`;
        const g = w > 0 && h > 0 ? gcd(w, h) : 0;
        const ratio = g && w / g <= RATIO_LIMIT && h / g <= RATIO_LIMIT ? ` (${w / g}:${h / g})` : "";
        return `${i + 1}: ${w}x${h}${ratio}`;
    });
}

// resolution_select を候補の選択欄にする。保存した1-basedの番号が新しい候補にもあればそれを、無ければ先頭を選ぶ
export function applyCandidates(sizeNode, options) {
    const widget = (sizeNode?.widgets || []).find(w => w.name === "resolution_select");
    if (!widget) return false;
    // Remove HTML input element if present (STRING type creates one)
    if (widget.inputEl) {
        widget.inputEl.remove();
        delete widget.inputEl;
    }
    widget.type = "combo";
    widget.options = widget.options || {};
    widget.options.values = options;
    const currentMatch = String(widget.value).match(/^(\d+)/);
    const currentIdx = currentMatch ? parseInt(currentMatch[1], 10) : 1;
    widget.value = options.find(o => o.startsWith(`${currentIdx}:`)) || options[0];
    sizeNode.setDirtyCanvas?.(true, false);
    return true;
}

// ── 線をたどる ──

// sizeNode の ayaori_pipe の上流にあるAyaori Profile Selector（数えるものだけ）を id の数の小さい順で返す。
// 実行の時の backend（PROMPT）と同じ答えにするため、バイパスした途中のノードは frontend と同じく
// 出力 slot と受ける側の型から1本の入力へ解決して先へ進む（全部の入力はたどらない）
export function upstreamProfileSelectors(sizeNode) {
    const graph = sizeNode?.graph;
    if (!graph) return [];
    const found = new Map();
    const seen = new Set();
    // [ノード, そのノードの出力 slot, 受ける側の入力の型]
    const queue = [];
    const pushLink = (input, requested) => {
        const link = linkOf(graph, input?.link);
        const origin = link ? nodeById(graph, link.origin_id) : null;
        if (origin) queue.push([origin, link.origin_slot ?? 0, String(requested ?? "")]);
    };
    const follow = (node, names) => {
        for (const input of node.inputs || []) {
            if (!input) continue;
            if (names ? !names.includes(input.name) : !FOLLOWED_TYPES.has(String(input.type))) continue;
            pushLink(input, input.type);
        }
    };
    follow(sizeNode, ["ayaori_pipe"]);
    while (queue.length) {
        const [node, slot, requested] = queue.shift();
        const key = `${node.id}:${slot}:${requested}`;
        if (node === sizeNode || seen.has(key)) continue;
        seen.add(key);
        if (isClass(node, PROFILE_SELECTOR_CLASS)) {
            if (node.mode !== MODE_MUTED && node.mode !== MODE_BYPASSED) found.set(String(node.id), node);
            continue;
        }
        if (node.mode === MODE_MUTED) continue;
        if (node.mode === MODE_BYPASSED) {
            const index = bypassInputIndex(node, slot, requested);
            const input = index >= 0 ? node.inputs?.[index] : null;
            // つなぎ替えた先は、バイパスしたノードの入力の型で解決する（frontend の resolveInput と同じ）
            if (input) pushLink(input, input.type);
            continue;
        }
        follow(node, isClass(node, PROFILE_MANAGER_CLASS) ? ["ayaori_profile_config"] : null);
    }
    const key = node => (Number.isFinite(Number(node.id)) ? Number(node.id) : Infinity);
    return [...found.values()].sort((a, b) => key(a) - key(b) || String(a.id).localeCompare(String(b.id)));
}

// node から下流へ（受ける側の入力の型が上と同じ線だけ）たどって、行き着くAyaori Size Selector（node 自身を含む）
export function downstreamSizeSelectors(node) {
    const graph = node?.graph;
    const out = [];
    const seen = new Set();
    const stack = [node];
    while (stack.length) {
        const current = stack.pop();
        if (!current || seen.has(current)) continue;
        seen.add(current);
        if (isSizeSelector(current)) out.push(current);
        if (!graph) continue;
        for (const output of current.outputs || []) {
            for (const id of output?.links || []) {
                const link = linkOf(graph, id);
                const target = link ? nodeById(graph, link.target_id) : null;
                const input = target?.inputs?.[link.target_slot];
                if (target && FOLLOWED_TYPES.has(String(input?.type))) stack.push(target);
            }
        }
    }
    return out;
}

// ── status ──

export function candidateMessage(language, key, params = {}) {
    return translate(MESSAGES, language, key, params);
}

function showMessage(sizeNode, text) {
    const view = sizeNode.ayaoriResultStatus;
    sizeNode.ayaoriCandidateMessage = text;
    view?.setText?.(text);
}

// 候補が届いた時は、前に出した理由の文だけを消す（実行結果の文は残す）
export function clearCandidateMessage(sizeNode) {
    const view = sizeNode?.ayaoriResultStatus;
    const shown = sizeNode?.ayaoriCandidateMessage;
    if (view && shown && view.getText?.() === shown) view.setText("");
    if (sizeNode) sizeNode.ayaoriCandidateMessage = null;
}

function targetResolutionsOf(selectorNode) {
    const widget = (selectorNode?.widgets || []).find(w => w.name === "target_resolutions");
    if (!widget) return "";
    const raw = widget.inputEl ? widget.inputEl.value : widget.value;
    return String(raw ?? "").trim();
}

// Ayaori Size Selector自身が取りに行く。返り値は {status: "ok" | "not_found" | "multiple", selectors}
export function refreshSizeSelectorCandidates(sizeNode, { language = "en" } = {}) {
    const selectors = upstreamProfileSelectors(sizeNode);
    if (selectors.length === 0) {
        showMessage(sizeNode, candidateMessage(language, "notFound"));
        return { status: "not_found", selectors };
    }
    if (selectors.length > 1) {
        showMessage(sizeNode, candidateMessage(language, "multiple", { ids: selectors.map(s => s.id).join(", ") }));
        return { status: "multiple", selectors };
    }
    clearCandidateMessage(sizeNode);
    const text = targetResolutionsOf(selectors[0]);
    // 空の target_resolutions では候補を作り直さない（今までどおり）
    if (text) applyCandidates(sizeNode, resolutionOptions(text));
    return { status: "ok", selectors };
}

// Ayaori Profile Selectorから送る。このSelectorだけに行き着くAyaori Size Selectorだけを更新する。
// まだ候補の選択欄を作っていない（置いた直後の）Ayaori Size Selectorは、作った後に自分で取りに行く
export function sendCandidatesFrom(selectorNode) {
    const text = targetResolutionsOf(selectorNode);
    if (!text) return [];
    const options = resolutionOptions(text);
    const updated = [];
    for (const node of selectorNode?.graph?.nodes || []) {
        if (!isSizeSelector(node)) continue;
        const selectors = upstreamProfileSelectors(node);
        if (selectors.length !== 1 || selectors[0] !== selectorNode) continue;
        if (node.ayaoriComboReady === false) {
            node.ayaoriFetchPending = true;
            continue;
        }
        clearCandidateMessage(node);
        applyCandidates(node, options);
        node.onResize?.(node.size);
        updated.push(node);
    }
    return updated;
}
