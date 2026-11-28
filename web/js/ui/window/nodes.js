// ウインドウの対象ノード。
//
// graphを引数で受け取る純関数だけを置く。公開APIの graph.nodes と graph.getNodeById
// だけを使い、private field（_nodes 等）を参照しない。ComfyUIのappをimportしない。

function matchesType(node, nodeType) {
    return node && (node.type === nodeType || node.comfyClass === nodeType);
}

export function listTargetNodes(graph, nodeType, displayName) {
    const nodes = (graph && graph.nodes) || [];
    return nodes
        .filter(node => matchesType(node, nodeType))
        .map(node => ({ id: node.id, label: `${node.title || displayName} (#${node.id})` }));
}

export function createTargetState() {
    const state = {
        targetId: null,
        openFrom(id) {
            state.targetId = id ?? null;
        },
        // 対象が graph から消えていたら対象なしにする。別のノードへ黙って切り替えない
        refresh(graph, nodeType) {
            if (state.targetId === null) return;
            const node = graph && typeof graph.getNodeById === "function"
                ? graph.getNodeById(state.targetId) : null;
            if (!matchesType(node, nodeType)) state.targetId = null;
        },
        resolve(graph) {
            if (state.targetId === null || !graph || typeof graph.getNodeById !== "function") return null;
            return graph.getNodeById(state.targetId) || null;
        },
    };
    return state;
}
