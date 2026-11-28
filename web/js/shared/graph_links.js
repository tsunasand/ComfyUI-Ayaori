// 線をたどる共通の部品。Ayaori Size Selectorの候補と
// Ayaori Profile Managerのpromptの入力元（prompt_source.js）の両方で使う（写しを2つ持たない）。
//
// ComfyUIのappをimportしない。graphはノードの公開の参照（node.graph、graph.getLink、graph.getNodeById）だけを使う。

export const MODE_MUTED = 2;
export const MODE_BYPASSED = 4;

// 線は frontend 1.57 では graph.getLink（graph.links は Map）。古い形（graph.links[id]）でも読む
export function linkOf(graph, id) {
    if (!graph || id === null || id === undefined) return null;
    if (typeof graph.getLink === "function") {
        const link = graph.getLink(id);
        if (link) return link;
    }
    const links = graph.links;
    if (!links) return null;
    return (typeof links.get === "function" ? links.get(id) : null) ?? links[id] ?? null;
}

export function nodeById(graph, id) {
    return typeof graph?.getNodeById === "function" ? graph.getNodeById(id) : null;
}

// frontend（LiteGraph）の isValidConnection と同じ型の比べ方（同梱 frontend 1.57.4 の実装を写した）。
// "*"・空は何にでも合う。","区切りは分けた型どうしを同じ規則で比べ直す（分けた型の "*" も何にでも合う）
const LG_EVENT = -1, LG_ACTION = -1;   // LiteGraph.EVENT、LiteGraph.ACTION
export function validConnection(a, b) {
    if (a == "" || a === "*") a = 0;
    if (b == "" || b === "*") b = 0;
    if (!a || !b || a == b || (a == LG_EVENT && b == LG_ACTION)) return true;
    const x = String(a).toLowerCase(), y = String(b).toLowerCase();
    if (!x.includes(",") && !y.includes(",")) return x == y;
    for (const p of x.split(",")) for (const q of y.split(",")) if (validConnection(p, q)) return true;
    return false;
}

// バイパスしたノードの出力 slot を、実行の時に frontend がつなぎ替える入力の番号（無ければ -1）。
// 同梱 frontend の ExecutableNodeDTO._getBypassSlotIndex と同じ（requested は受ける側の入力の型）
export function bypassInputIndex(node, slot, requested) {
    const inputs = node.inputs || [];
    if (requested === "*" || requested === "") return inputs.length > slot ? slot : 0;
    const same = inputs[slot];
    const outputType = node.outputs?.[slot]?.type;
    if (same && validConnection(same.type, outputType) && validConnection(same.type, requested)) return slot;
    const exact = inputs.findIndex(i => i?.type === requested);
    if (exact !== -1) return exact;
    return inputs.findIndex(i => validConnection(i?.type, outputType) && validConnection(i?.type, requested));
}

const isReroute = node => node?.type === "Reroute" || node?.comfyClass === "Reroute";

// node の inputName の入力に線があり、その元が実行の時に値を出すか（backend の PROMPT に載るか）。
// frontend は Reroute、mute、バイパスを解いた後のつながりだけを PROMPT に載せるので、同じ規則でたどる:
//   - Reroute は入力0の線の元へ進む（線が無ければ「つながらない」）
//   - mute は「つながらない」。バイパスは bypassInputIndex の入力の線の元へ進む（解決できなければ「つながらない」）
//   - subgraph のノードは中を見ずに「つながる」（mute・バイパスの規則が先。既知の制限）
//   - 線はあるが元のノードが graph に見つからない時（subgraph の入口からの線など）は「つながる」
//   - 同じノードと slot を2度見たら（輪になった Reroute 等）「つながらない」
export function inputConnected(node, inputName) {
    const graph = node?.graph;
    const input = (node?.inputs || []).find(i => i?.name === inputName);
    if (!input) return false;
    let link = linkOf(graph, input.link);
    let requested = String(input.type ?? "");
    const seen = new Set();
    while (link) {
        const origin = nodeById(graph, link.origin_id);
        if (!origin) return true;
        const slot = link.origin_slot ?? 0;
        const key = `${origin.id}:${slot}`;
        if (seen.has(key)) return false;
        seen.add(key);
        if (origin.mode === MODE_MUTED) return false;
        if (origin.mode === MODE_BYPASSED) {
            const index = bypassInputIndex(origin, slot, requested);
            const next = index >= 0 ? origin.inputs?.[index] : null;
            if (!next) return false;
            // つなぎ替えた先は、バイパスしたノードの入力の型で解決する（frontend の resolveInput と同じ）
            requested = String(next.type ?? "");
            link = linkOf(graph, next.link);
            continue;
        }
        if (origin.isSubgraphNode?.() === true) return true;
        if (isReroute(origin)) {
            link = linkOf(graph, origin.inputs?.[0]?.link);
            continue;
        }
        return true;
    }
    return false;
}
