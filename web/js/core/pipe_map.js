// Ayaori Control Centerの接続図。
//
// Managerから ayaori_pipe と ayaori_profile_config でつながっているAyaoriのノードをたどり、図のもと（箱、線、案内）を
// 組み立てて、Managerのノードの中の SVG に描く。表示だけで、実行は止めない（実行時の検査は各ノードのまま）。
//
// - 下流: Managerの ayaori_pipe 出力から。Reroute は箱にしない。Ayaoriのpipeノードは AYAORI_PIPE の出力だけ、
//   Lazy Switch と Wire Breaker は線の入った入力に対応する出力を先へたどる。Ayaori以外と subgraph は灰色の箱で止める。
//   ComfyUIの画面側の mute とバイパスは見ない
// - Wire Breaker の Stop（switch が false）: Stop Downstream なら先へ pipe は届かない。Stop Output Value なら、出力の直接の先
//   （Reroute は飛ばす）の入力が必須なら届き、任意か widget の入力なら届かない（キューの時の差し替え
//   utilities/register.js の applyWireBreakers と同じ規則）。どの線でも届かない箱は枠だけにして
//   案内の判定から外し、届かない線は破線にする
// - 案内: Managerから Ayaori Size Selector を1つも通らずに、size を実際に読むノードへ着く経路があれば、読み手ごとの
//   案内を黄で示す。Settings Receiver は Size Selector が図にある時だけ（無ければ profile の denoise が正しい）。
//   経路が実行時に使われるかは分からない（Lazy Switch は全部の入力をたどる）ので、結果は断定しない。
//   誤り（赤）の表示は無い（どの条件でも出なくなったので仕組みごと消した）
// - 上流: Selector、Server。上流には案内の判定をしない
//
// ComfyUIのappをimportしない。graphは公開の参照（node.graph、graph.getLink、graph.getNodeById）だけを使う。

import { linkOf, nodeById } from "../shared/graph_links.js";

// ayaori_pipe を受けるAyaoriのノード。先へたどるのは AYAORI_PIPE の出力だけ（今それを持つのは Size Selector だけで、
// Scale Calc・Image Saver・Settings Receiver・LoRA Loader は終点）
const PIPE_NODES = new Set([
    "AyaoriSizeSelector", "AyaoriScaleCalc", "AyaoriImageSaver", "AyaoriSettingsReceiver", "AyaoriLoraLoader",
]);
// 型を問わず素通しするAyaoriのノード: 入力の名前 → 対応する出力の名前
const SWITCH_OUTPUT = {
    AyaoriLazySwitch4: name => (/^input_\d+$/.test(name) ? "output" : null),
    AyaoriLazySwitch3x3: name => { const m = /^g\d+_in(\d+)$/.exec(name); return m ? `out${m[1]}` : null; },
    AyaoriLazySwitch2x3: name => { const m = /^(?:True|False)_in(\d+)$/.exec(name); return m ? `out${m[1]}` : null; },
    AyaoriWireBreaker: name => { const m = /^input_(\d+)$/.exec(name); return m ? `output_${m[1]}` : null; },
};
// pipe に書くのは Size Selector（size）だけ。size を読むかはノードの設定で決まる（実際に読む時だけ案内の対象）
const SIZE_WRITER = "AyaoriSizeSelector";
const inputLinked = (node, name) => {
    const input = (node?.inputs || []).find(i => i?.name === name);
    return Boolean(input) && input.link !== null && input.link !== undefined;
};
// 保存名の語は Image Saver と同じ規則（前後が英数字でない時だけ語。saver_filename.py の _BARE_WORD）
const UPSCALE_RATIO_WORD = /(?<![A-Za-z0-9])upscale_ratio(?![A-Za-z0-9])/;
// size を読む時（reads）、案内の種類（kind）、Size Selector が図にある時だけ案内するか（needsWriter）
const READS_SIZE = {
    // 幅・高さの入力のどちらかが未接続なら、その軸は size を読む（size が無ければ実行時に止まる）
    AyaoriScaleCalc: { kind: "scale_size", needsWriter: false,
                       reads: node => !inputLinked(node, "width") || !inputLinked(node, "height") },
    // denoise を選んだ時だけ size.denoise_override を読む（Size Selector が無ければ profile の denoise が正しい）
    AyaoriSettingsReceiver: { kind: "receiver_denoise", needsWriter: true,
                              reads: node => (node?.widgets || []).some(w => /^select_\d+$/.test(w?.name || "") && w.value === "denoise") },
    // 保存名に upscale_ratio がある時だけ size.width を読む（無ければその語は空になる）
    AyaoriImageSaver: { kind: "saver_ratio", needsWriter: false,
                        reads: node => UPSCALE_RATIO_WORD.test(String(widgetValue(node, "filename_format") ?? "")) },
};
// status欄の案内の行の順（読み手の種類ごとに1行）
const GUIDE_ORDER = ["scale_size", "receiver_denoise", "saver_ratio"];
const UPSTREAM_CLASSES = new Set(["AyaoriProfileSelector", "AyaoriPromptServer"]);
const UPSTREAM_RANK = { AyaoriProfileSelector: 0, AyaoriPromptServer: 3 };

// status欄の案内の文（4言語）。経路が実行時に使われるかは分からないので、結果は「その経路が使われると」と書く
const TEXT = {
    en: {
        scale_size: "There is a path to {reader} that does not pass through Size Selector. If that path is used, the width or height cannot be determined and the run stops (connect width and height, or connect it from after Size Selector){more}.",
        receiver_denoise: "There is a path to {reader} that does not pass through Size Selector. If that path is used, denoise is the profile value (to use the i2i denoise, connect it from after Size Selector){more}.",
        saver_ratio: "There is a path to {reader} that does not pass through Size Selector. If that path is used, upscale_ratio in the file name is empty (to use it, connect it from after Size Selector){more}.",
        more: " (and {n} more)",
    },
    ja: {
        scale_size: "{reader}へSize Selectorを通らない経路があります。その経路が使われると、幅または高さが決まらず実行時に止まります（width・heightをつなぐか、Size Selectorの後ろからつないでください）{more}",
        receiver_denoise: "{reader}へSize Selectorを通らない経路があります。その経路が使われると、denoiseはprofileの値になります（i2iのdenoiseを使うには、Size Selectorの後ろからつないでください）{more}",
        saver_ratio: "{reader}へSize Selectorを通らない経路があります。その経路が使われると、保存名のupscale_ratioは空になります（使うには、Size Selectorの後ろからつないでください）{more}",
        more: "（ほか{n}件）",
    },
    "zh-CN": {
        scale_size: "有一条通往{reader}且不经过Size Selector的路径。如果使用该路径，宽度或高度无法确定，运行时会停止（请连接width和height，或从Size Selector之后连接）{more}",
        receiver_denoise: "有一条通往{reader}且不经过Size Selector的路径。如果使用该路径，denoise为profile的值（要使用i2i的denoise，请从Size Selector之后连接）{more}",
        saver_ratio: "有一条通往{reader}且不经过Size Selector的路径。如果使用该路径，文件名中的upscale_ratio为空（要使用它，请从Size Selector之后连接）{more}",
        more: "（另有{n}处）",
    },
    "zh-TW": {
        scale_size: "有一條通往{reader}且不經過Size Selector的路徑。如果使用該路徑，寬度或高度無法確定，執行時會停止（請連接width和height，或從Size Selector之後連接）{more}",
        receiver_denoise: "有一條通往{reader}且不經過Size Selector的路徑。如果使用該路徑，denoise為profile的值（要使用i2i的denoise，請從Size Selector之後連接）{more}",
        saver_ratio: "有一條通往{reader}且不經過Size Selector的路徑。如果使用該路徑，檔名中的upscale_ratio為空（要使用它，請從Size Selector之後連接）{more}",
        more: "（另有{n}處）",
    },
};
const classOf = node => node?.comfyClass || node?.type;
const isReroute = node => classOf(node) === "Reroute";
const widgetValue = (node, name) => (node?.widgets || []).find(w => w?.name === name)?.value;
const sameId = (a, b) => String(a) === String(b);
const byId = (a, b) => (Number(a) - Number(b)) || String(a).localeCompare(String(b));
const isBreak = node => classOf(node) === "AyaoriWireBreaker" && widgetValue(node, "switch") === false;

// Stop Output Value で差し替えられない（pipe がそのまま届く）入力か。applyWireBreakers と同じ:
// widget の入力は widget の値へ、nodeData の optional にある入力は未接続へ差し替わり、それ以外はそのまま通る
function requiredPin(node, inputName) {
    const input = (node?.inputs || []).find(i => i?.name === inputName);
    if (input?.widget) return false;
    if ((node?.widgets || []).some(w => w?.name === inputName)) return false;
    const optional = node?.constructor?.nodeData?.input?.optional;
    return !(optional && Object.prototype.hasOwnProperty.call(optional, inputName));
}

// 上流: node の inputName の線を、Reroute を飛ばしてたどった元のノード
function originOf(node, inputName) {
    const graph = node?.graph;
    let input = (node?.inputs || []).find(i => i?.name === inputName);
    const seen = new Set();
    while (input) {
        const link = linkOf(graph, input.link);
        const origin = link ? nodeById(graph, link.origin_id) : null;
        if (!origin) return null;
        if (!isReroute(origin)) return origin;
        if (seen.has(String(origin.id))) return null;
        seen.add(String(origin.id));
        input = origin.inputs?.[0];
    }
    return null;
}

// prompt の線を上へたどる: node の inputName の元が wanted の class でなければ、間のノードとして
// 控え、線がつながった入力が1本だけならさらに上へ。間のノードが BETWEEN_LIMIT を超えるか、入力が2本以上で止める。
// 間のノードが文字をそのまま通すかは見ない（灰色の箱は「Ayaoriの知らないノードが挟まっている」の意味のまま）
const BETWEEN_LIMIT = 3;
function walkPrompt(node, inputName, wanted) {
    const between = [];               // 先（node 側）に近い順
    let origin = originOf(node, inputName);
    const seen = new Set([String(node.id)]);
    while (origin && classOf(origin) !== wanted) {
        if (seen.has(String(origin.id)) || between.length >= BETWEEN_LIMIT) return { found: null, between };
        seen.add(String(origin.id));
        between.push(origin);
        const connected = (origin.inputs || []).filter(i => i && i.link !== null && i.link !== undefined);
        if (connected.length !== 1) return { found: null, between };
        origin = originOf(origin, connected[0].name);
    }
    return { found: origin, between };
}

function upstream(manager, boxes, edges, managerKey) {
    const keys = new Map();
    const ups = [];
    const box = (node, rank) => {
        const id = String(node.id);
        if (keys.has(id)) return keys.get(id);
        const key = `u${id}`;
        keys.set(id, key);
        const cls = classOf(node);
        const state = UPSTREAM_CLASSES.has(cls) ? "normal" : "other";
        ups.push({ key, nodeId: node.id, title: String(node.title ?? cls ?? ""), side: "up", state,
                   rank: rank ?? UPSTREAM_RANK[cls] ?? 1, order: ups.length });
        return key;
    };
    const line = (from, to, kind) => edges.push({ from, to, line: kind, dashed: false });
    const config = (node, key) => {
        const origin = originOf(node, "ayaori_profile_config");
        if (origin) line(box(origin), key, "config");
    };
    // prompt の線: 元（見つかれば）→ 間のノード（元に近い順）→ 先。間の箱は元と先の間に並べる（rank）
    const prompt = (node, key, inputName, wanted, betweenRank) => {
        const { found, between } = walkPrompt(node, inputName, wanted);
        let below = key;
        between.forEach((n, i) => {
            const k = box(n, betweenRank - i * 0.01);
            line(k, below, "prompt");
            below = k;
        });
        if (!found) return null;
        const foundKey = box(found);
        line(foundKey, below, "prompt");
        return { node: found, key: foundKey };
    };
    config(manager, managerKey);
    const server = prompt(manager, managerKey, "server_prompt", "AyaoriPromptServer", 3.9);
    if (server) config(server.node, server.key);
    // 上流の並びは Selector → Server（promptが流れる順。実機で決めた）。同じ種類は見つけた順
    ups.sort((a, b) => a.rank - b.rank || a.order - b.order);
    for (const { rank, order, ...b } of ups) boxes.push(b);
}

// 下流のノードと線（Reroute を除いた有向グラフ）。links は {from, out, to, input}（out は出元の出力の名前、input は
// 受ける側の入力の名前）。受ける側の入力の型が AYAORI_PIPE か * の線だけをたどる（Wire Breaker 等の
// * の出力から IMAGE 等の入力へつないだ線を、pipe の線として描いていた）
const PIPE_INPUT_TYPES = new Set(["AYAORI_PIPE", "*", ""]);
function downstreamGraph(manager) {
    const graph = manager.graph;
    const nodes = new Map();          // id -> { node, kind, entered: Set(入力名) }
    const links = [];
    const linkKeys = new Set();
    const queue = [];
    const kindOf = node => (PIPE_NODES.has(classOf(node)) ? "pipe" : (SWITCH_OUTPUT[classOf(node)] ? "switch" : "other"));
    const arrive = (fromId, outName, link, seen) => {
        const target = link ? nodeById(graph, link.target_id) : null;
        if (!target || sameId(target.id, manager.id)) return;
        if (isReroute(target)) {
            const id = String(target.id);
            if (seen.has(id)) return;
            seen.add(id);
            for (const output of target.outputs || []) {
                for (const linkId of output?.links || []) arrive(fromId, outName, linkOf(graph, linkId), seen);
            }
            return;
        }
        const input = target.inputs?.[link.target_slot];
        if (!PIPE_INPUT_TYPES.has(String(input?.type ?? ""))) return;
        const id = String(target.id);
        if (!nodes.has(id)) nodes.set(id, { node: target, kind: kindOf(target), entered: new Set() });
        const inputName = String(input?.name ?? "");
        const key = `${fromId}>${outName}>${id}>${inputName}`;
        if (!linkKeys.has(key)) {
            linkKeys.add(key);
            links.push({ from: String(fromId), out: outName, to: id, input: inputName });
        }
        const info = nodes.get(id);
        if (!info.entered.has(inputName)) {
            info.entered.add(inputName);
            queue.push(id);
        }
    };
    const follow = (node, wanted) => {
        for (const output of node.outputs || []) {
            if (!wanted(output)) continue;
            for (const linkId of output?.links || []) arrive(String(node.id), String(output.name ?? ""), linkOf(graph, linkId), new Set());
        }
    };
    follow(manager, output => output?.name === "ayaori_pipe");
    const followed = new Map();       // id -> Set(たどった出力名)
    while (queue.length) {
        const id = queue.shift();
        const info = nodes.get(id);
        const done = followed.get(id) || new Set();
        followed.set(id, done);
        let names;
        if (info.kind === "pipe") {
            names = (info.node.outputs || []).filter(o => o?.type === "AYAORI_PIPE").map(o => o.name);
        } else if (info.kind === "switch") {
            const map = SWITCH_OUTPUT[classOf(info.node)];
            names = [...info.entered].map(map).filter(Boolean);
        } else {
            continue;
        }
        const fresh = names.filter(name => !done.has(name));
        fresh.forEach(name => done.add(name));
        if (fresh.length) follow(info.node, output => fresh.includes(output?.name));
    }
    return { nodes, links };
}

export function buildPipeMap(manager) {
    const boxes = [];
    const edges = [];
    if (!manager) return { boxes, edges, guides: [], signature: "" };
    const managerId = String(manager.id);
    const managerKey = `m${managerId}`;
    upstream(manager, boxes, edges, managerKey);
    boxes.push({ key: managerKey, nodeId: manager.id, title: String(manager.title ?? "Ayaori Control Center"),
                 side: "manager", state: "normal" });

    const { nodes, links } = downstreamGraph(manager);
    const kind = id => nodes.get(id)?.kind;

    // 経路は「ノードとそこへ入った入力」の組（状態）でたどる。Lazy Switch と Wire Breaker では、ある入力に届いた pipe は
    // その入力に対応する出力にだけ届く（ノード番号だけで持つと、片方だけ遮断された2系統の Breaker で
    // 遮断された側の出力まで届く扱いになった）。Ayaoriのpipeノードは入力が1つなので状態も1つ
    const MANAGER_STATE = "m";
    const stateOf = link => (kind(link.to) === "switch" ? `${link.to}|${link.input}` : `${link.to}|`);
    const nodeOfState = st => (st === MANAGER_STATE ? managerId : st.slice(0, st.indexOf("|")));
    const linksFrom = new Map();
    for (const link of links) {
        if (!linksFrom.has(link.from)) linksFrom.set(link.from, []);
        linksFrom.get(link.from).push(link);
    }
    // 状態から出る線。Stop（switch が false）の Breaker は Stop Downstream なら出ない、Stop Output Value なら必須の入力へだけ（live）
    const stateEdges = new Map();     // 状態 -> [{ to: 状態, link }]（live な線だけ）
    const outEdges = st => {
        if (stateEdges.has(st)) return stateEdges.get(st);
        const id = nodeOfState(st);
        let list = [];
        if (st === MANAGER_STATE) {
            list = linksFrom.get(managerId) || [];
        } else {
            const info = nodes.get(id);
            if (info?.kind === "pipe") list = linksFrom.get(id) || [];
            else if (info?.kind === "switch") {
                const out = SWITCH_OUTPUT[classOf(info.node)](st.slice(st.indexOf("|") + 1));
                list = (linksFrom.get(id) || []).filter(l => l.out === out);
                if (isBreak(info.node)) {
                    list = widgetValue(info.node, "off_mode") === "Stop Output Value"
                        ? list.filter(l => requiredPin(nodes.get(l.to)?.node, l.input)) : [];
                }
            }
        }
        const edgesOut = list.map(link => ({ to: stateOf(link), link }));
        stateEdges.set(st, edgesOut);
        return edgesOut;
    };
    // pipe が届く状態（Managerから live な線でたどる）
    const reachedStates = new Set();
    for (const stack = [MANAGER_STATE]; stack.length;) {
        const st = stack.pop();
        if (reachedStates.has(st)) continue;
        reachedStates.add(st);
        for (const e of outEdges(st)) stack.push(e.to);
    }
    const reached = new Set([...reachedStates].map(nodeOfState));
    // 届いた線。下流の木の破線に使う。線は出元のノード・出力と受けるノード・入力の組で区別する（同じ2つのノードの間に
    // 通る線と遮断された線が並ぶことがある）
    const linkKey = l => `${l.from}|${l.out}>${l.to}|${l.input}`;
    const liveEdge = new Set();
    const reverse = new Map();        // 状態 -> 入ってくる状態（届いた live な線だけ）
    for (const st of reachedStates) {
        for (const e of outEdges(st)) {
            liveEdge.add(linkKey(e.link));
            if (!reverse.has(e.to)) reverse.set(e.to, []);
            reverse.get(e.to).push(st);
        }
    }
    const off = id => id !== managerId && (!reached.has(id) || isBreak(nodes.get(id)?.node));
    const children = new Map();       // id -> 子の id（重なりなし）
    for (const link of links) {
        if (!children.has(link.from)) children.set(link.from, []);
        const list = children.get(link.from);
        if (!list.includes(link.to)) list.push(link.to);
    }
    const statesOf = id => [...reachedStates].filter(st => nodeOfState(st) === id);
    // 状態から live な線で前へたどる（blocked のノードの状態には入らない）
    const reach = (starts, blocked = new Set()) => {
        const out = new Set();
        const stack = [...starts];
        while (stack.length) {
            const st = stack.pop();
            if (out.has(st) || !reachedStates.has(st) || blocked.has(nodeOfState(st))) continue;
            out.add(st);
            for (const e of outEdges(st)) stack.push(e.to);
        }
        return out;
    };
    // targets へ届く状態（逆向き）
    const reachesTo = (targets, blocked = new Set()) => {
        const out = new Set();
        const stack = [...targets];
        while (stack.length) {
            const st = stack.pop();
            if (out.has(st) || blocked.has(nodeOfState(st))) continue;
            out.add(st);
            for (const from of reverse.get(st) || []) stack.push(from);
        }
        return out;
    };
    const hasNode = (states, id) => [...states].some(st => nodeOfState(st) === id);
    // 状態の集合の中の線を、ノードの組として案内の色にする
    const markGuide = (guideEdges, keep) => {
        for (const st of reachedStates) {
            for (const e of outEdges(st)) if (keep(st, e.to)) guideEdges.add(linkKey(e.link));
        }
    };

    // 案内（判定に入れるのは、この Manager から pipe が届いた、図で off でない Ayaori のpipeノードだけ）。
    // 今は Size Selector だけが ayaori_pipe を出すので、読み手の後ろに Size Selector を置く形は組めない。
    // 案内は「Size Selector を通らない経路がある」の1種類で、Lazy Switch は選択値によらず全部の入力をたどるため、
    // その経路が実行時に使われるかは分からない（文は「その経路が使われると」と書き、結果を断定しない）
    const judged = id => reached.has(id) && !off(id) && kind(id) === "pipe";
    const guides = [];
    const guideBoxes = new Set();
    const guideEdges = new Set();
    const writers = new Set([...nodes.keys()].filter(id => judged(id) && classOf(nodes.get(id).node) === SIZE_WRITER));
    const avoiding = reach([MANAGER_STATE], writers);
    for (const [readerId, info] of nodes) {
        if (!judged(readerId)) continue;
        const reader = READS_SIZE[classOf(info.node)];
        if (!reader || !reader.reads(info.node)) continue;
        // Settings Receiver は Size Selector が図に無ければ profile の denoise が正しいので、案内しない
        // （Empty Latent 等を使う人に、正しい配線で案内を出さない）
        if (reader.needsWriter && !writers.size) continue;
        if (!hasNode(avoiding, readerId)) continue;
        guides.push({ kind: reader.kind, reader: readerId });
        guideBoxes.add(readerId);
        const to = reachesTo(statesOf(readerId), writers);
        markGuide(guideEdges, (a, b) => avoiding.has(a) && avoiding.has(b) && to.has(b));
    }
    const titleOf = id => String(nodes.get(id)?.node?.title ?? classOf(nodes.get(id)?.node) ?? "");
    guides.sort((a, b) => byId(a.reader, b.reader));
    for (const g of guides) {
        g.readerTitle = titleOf(g.reader);
        // 表に出すノード番号は元の型（数）に戻す
        g.reader = nodes.get(g.reader)?.node?.id ?? g.reader;
    }

    // 下流の木: Managerから深さ優先、子はノード番号の小さい順。2度目に着いたノードは参照の箱
    const drawn = new Set();
    let refs = 0;
    // 親から子への線は、出力と入力の組ごとに1本ずつ描く（箱は1つ）。並ぶ線は lane で区別する
    const linksBetween = (from, to) => links.filter(l => l.from === from && l.to === to)
        .sort((a, b) => a.out.localeCompare(b.out) || a.input.localeCompare(b.input));
    const pushEdges = (parentKey, parentId, id, key) => {
        const between = linksBetween(parentId, id);
        between.forEach((link, lane) => {
            edges.push({ from: parentKey, to: key, line: "pipe", guide: guideEdges.has(linkKey(link)),
                         dashed: !liveEdge.has(linkKey(link)), out: link.out, input: link.input, lane, lanes: between.length });
        });
    };
    const visit = (parentKey, parentId) => {
        for (const id of (children.get(parentId) || []).slice().sort(byId)) {
            const info = nodes.get(id);
            const title = titleOf(id);
            if (drawn.has(id)) {
                const key = `r${id}_${refs++}`;
                boxes.push({ key, nodeId: info.node.id, title, side: "down", state: "ref" });
                pushEdges(parentKey, parentId, id, key);
                continue;
            }
            drawn.add(id);
            const key = `d${id}`;
            const state = off(id) ? "off" : (info.kind === "other" ? "other" : "normal");
            boxes.push({ key, nodeId: info.node.id, title, side: "down", state, guide: guideBoxes.has(id) });
            pushEdges(parentKey, parentId, id, key);
            if (info.kind !== "other") visit(key, id);
        }
    };
    visit(managerKey, managerId);

    const signature = JSON.stringify([
        boxes.map(b => [b.key, b.title, b.state, Boolean(b.guide)]),
        edges.map(e => [e.from, e.to, e.line, Boolean(e.guide), e.dashed, e.out ?? "", e.input ?? ""]),
        guides.map(g => [g.kind, String(g.reader)]),
    ]);
    return { boxes, edges, guides, signature };
}

// 1回で置き換える（タイトルに {reader} 等が入っていても置き換え直さない）
const fill = (text, params) => String(text).replace(/\{(\w+)\}/g, (m, k) => (k in params ? String(params[k]) : m));

export function pipeMapStatusLines(map, language) {
    const table = TEXT[language] || TEXT.en;
    const lines = [];
    // 読み手の種類ごとに1行。guides はノード番号の小さい順なので、最初の1つと残りの数
    for (const kind of GUIDE_ORDER) {
        const list = (map?.guides || []).filter(g => g.kind === kind);
        if (!list.length) continue;
        const more = list.length > 1 ? fill(table.more, { n: list.length - 1 }) : "";
        lines.push(fill(table[kind], { reader: list[0].readerTitle, more }));
    }
    return lines;
}

// ── 描画 ──────────────────────────────────────────────────────────────────────
// 寸法と色の値は実機で決めた

const SVG_NS = "http://www.w3.org/2000/svg";
export const MAP_ROW = 38;                  // 箱1つの行の高さ（箱24px＋間14px）
export const MAP_PAD = 30;                  // 上下の余白の合計（上 MAP_TOP、下はその残り）
export const MAP_TOP = 18;                  // 一番上の箱の上の余白（実機で、左上に寄って見えた）
export const MAP_MIN_ROWS = 5;              // 図の欄の最小（箱5行分。実機で、11行分の最小ではノードがほとんど伸び縮みしなかった）
const BOX_HEIGHT = 24;
const BOX_WIDTH = 210;
const INDENT = 22;                          // 分岐の枝を右へずらす量（分岐の線が3本まで。4本以上は BRANCH_LANE ずつ広げる）
const BRANCH_LANE = 5;                      // 分岐の線の縦の通り道の間隔（線2.5pxに隙間1.5px）
const BRANCH_RIGHT = 8;                     // 一番右の通り道と分岐先の箱の左端の間
const BRANCH_LEFT = 2;                      // 一番左の通り道と出元の箱の左端の間
const BOX_LEFT = 20;                        // 1列目の箱の左端
const CONFIG_LANE = 12;                     // config の線の通り道（上流の箱の右端からの距離）
const TITLE_CHARS = 28;                     // 箱に収まる文字数の目安（11px）
// 普通の箱は box〜 の色、Ayaori以外の箱と枠だけの箱は other〜 の色（つながりの本筋と見分けるため）
const COLORS = {
    pipe: "#d6d6d6", config: "#7FA3C0", prompt: "#8a8a8a", warning: "#FFC107",
    boxFill: "#4B89DC", boxStroke: "#4B89DC", boxText: "#ffffff",
    otherFill: "#4a4a4a", otherStroke: "#5a5a5a", otherText: "#dddddd",
};

export const mapHeight = rows => rows * MAP_ROW + MAP_PAD;

const shorten = text => (text.length > TITLE_CHARS ? `${text.slice(0, TITLE_CHARS - 1)}…` : text);

// 分岐の線の縦の通り道。同じ親から分岐する線（子ごと、同じ2つの箱の間に並ぶ線も1本ずつ）に、それぞれ別の通り道を
// 割り当てる。近い（上の）子ほど右、遠い子ほど左にすると、各線の横の部分が他の線の縦の部分と交わらない。
// 同じ通り道を共有すると縦の部分が重なり、最後に描いた線しか見えなかった（案内の黄と灰、破線と実線。実機）。
// 戻り値: 線 -> { index（0が一番右）, count（その親の分岐の線の数）}
function branchLanes(map, childCount) {
    const rowOf = new Map(map.boxes.map((box, row) => [box.key, row]));
    const byParent = new Map();
    for (const e of map.edges) {
        if (e.line !== "pipe" || (childCount.get(e.from) || 0) < 2) continue;
        if (!byParent.has(e.from)) byParent.set(e.from, []);
        byParent.get(e.from).push(e);
    }
    const lanes = new Map();
    for (const list of byParent.values()) {
        list.sort((x, y) => (rowOf.get(x.to) - rowOf.get(y.to)) || ((x.lane || 0) - (y.lane || 0)));
        list.forEach((e, index) => lanes.set(e, { index, count: list.length }));
    }
    return lanes;
}

// 子の列のずらし幅。分岐の線が多い時は、通り道が間隔を詰めずに収まるよう広げる（詰めるとまた重なる）。
// ただし一番右の通り道（子の左端−BRANCH_RIGHT）が出元の箱の右端を越えない所まで（越えると始点が箱から外れる）。
// その幅に収まらない本数（43本以上）だけ、間隔を詰める
const MAX_INDENT = BOX_WIDTH + BRANCH_RIGHT;
const branchIndent = count => Math.min(MAX_INDENT, Math.max(INDENT, BRANCH_RIGHT + BRANCH_LEFT + BRANCH_LANE * Math.max(0, count - 1)));
const branchGap = count => (count > 1
    ? Math.min(BRANCH_LANE, (branchIndent(count) - BRANCH_RIGHT - BRANCH_LEFT) / (count - 1)) : BRANCH_LANE);

// 箱の位置: 上から1行ずつ。下流は、子が1つなら親と同じ列、子が2つ以上なら全部の子を1列右へずらす
// （親の左下から子の左へ下りる線が、子の箱に隠れないように）
function layout(map) {
    const position = new Map();
    const parentOf = new Map();
    const childSets = new Map();
    const branchCount = new Map();
    for (const e of map.edges) {
        if (e.line !== "pipe") continue;
        if (!parentOf.has(e.to)) parentOf.set(e.to, e.from);
        if (!childSets.has(e.from)) childSets.set(e.from, new Set());
        childSets.get(e.from).add(e.to);
        branchCount.set(e.from, (branchCount.get(e.from) || 0) + 1);
    }
    const childCount = new Map([...childSets].map(([k, v]) => [k, v.size]));
    map.boxes.forEach((box, row) => {
        let col = 0, x = BOX_LEFT;
        const parent = box.side === "down" ? parentOf.get(box.key) : null;
        if (parent) {
            const p = position.get(parent) || { x: BOX_LEFT, col: 0 };
            const branched = (childCount.get(parent) || 0) > 1;
            col = p.col + (branched ? 1 : 0);
            x = p.x + (branched ? branchIndent(branchCount.get(parent)) : 0);
        }
        position.set(box.key, { x, y: MAP_TOP + row * MAP_ROW, col });
    });
    return { position, lanes: branchLanes(map, childCount) };
}

// 線の形（実機で決めた）: config は箱の右の通り道を通り、Selector の右端から受け取る箱の右端へ入る
// （左は下流の分岐が使うので、役割で左右に分ける）。prompt と、下流で子が1つの時は、上の箱の下端から下の箱の
// 上端へまっすぐ下りる。下流の分岐（1列右の子）は、親の箱の下端から子の左の中ほどへ入る。branch は branchLanes の値
function edgePath(e, a, b, branch) {
    const mid = p => p.y + BOX_HEIGHT / 2;
    if (e.line === "config") {
        const lane = Math.max(a.x, b.x) + BOX_WIDTH + CONFIG_LANE;
        return `M${a.x + BOX_WIDTH} ${mid(a)} L${lane} ${mid(a)} L${lane} ${mid(b)} L${b.x + BOX_WIDTH} ${mid(b)}`;
    }
    if (e.line === "prompt") return `M${a.x + 12} ${a.y + BOX_HEIGHT} L${b.x + 12} ${b.y}`;
    // 同じ2つの箱の間に並ぶ線（出力と入力の組が違う）は、lane ごとに少しずらす。何本あっても線の端が箱の辺に収まるよう、
    // 終点（分岐は箱の左辺、子が1つの時は横の位置）の間隔は最大6pxで、収まらなければ詰める（6本以上で、線の終点が
    // 箱の下端を越えた）。分岐の縦の通り道は詰めない（branchLanes）
    const lane = e.lane || 0, lanes = Math.max(1, e.lanes || 1);
    const spread = (room, max = 6) => (lanes > 1 ? Math.min(max, room / (lanes - 1)) : 0);
    if (b.col > a.col) {
        // 通り道は線ごとに別（branchLanes）。一番右は分岐先の左端−8px、そこから branchGap ずつ左へ。列のずらし幅
        // （branchIndent）が本数に合わせて広がるので、出元の箱の下辺の上（出元の左端＋2px〜右端）に収まる
        const gutter = b.x - BRANCH_RIGHT - (branch?.index || 0) * branchGap(branch?.count || 1);
        const endY = lanes > 1 ? b.y + 3 + (BOX_HEIGHT - 6) * lane / (lanes - 1) : mid(b);   // 箱の左辺の中に収める
        return `M${gutter} ${a.y + BOX_HEIGHT} L${gutter} ${endY} L${b.x} ${endY}`;
    }
    // 子が1つ（同じ列）: 親の箱の下端から子の箱の上端へまっすぐ下りる（分岐の通り道と見分けるため）
    const shift = lane * spread(BOX_WIDTH - 24);
    return `M${a.x + 12 + shift} ${a.y + BOX_HEIGHT} L${b.x + 12 + shift} ${b.y}`;
}

export function renderPipeMap(svg, map, doc) {
    if (!svg || !doc) return 0;
    for (const child of [...(svg.children || [])]) svg.removeChild(child);
    const { position, lanes } = layout(map);
    let width = 0;
    for (const e of map.edges) {
        const a = position.get(e.from), b = position.get(e.to);
        if (!a || !b) continue;
        const path = doc.createElementNS(SVG_NS, "path");
        path.setAttribute("data-ayaori", "pipe_edge");
        path.setAttribute("data-from", e.from);
        path.setAttribute("data-to", e.to);
        path.setAttribute("data-line", e.line);
        path.setAttribute("data-guide", e.guide ? "true" : "false");
        path.setAttribute("data-dashed", e.dashed ? "true" : "false");
        if (e.out !== undefined) { path.setAttribute("data-out", e.out); path.setAttribute("data-input", e.input); }
        path.setAttribute("d", edgePath(e, a, b, lanes.get(e)));
        path.setAttribute("fill", "none");
        path.setAttribute("stroke", e.guide ? COLORS.warning : COLORS[e.line] || COLORS.pipe);
        // 線は全部2.5px（実機で決めた）
        path.setAttribute("stroke-width", "2.5");
        if (e.dashed) path.setAttribute("stroke-dasharray", "4 3");
        svg.appendChild(path);
    }
    for (const box of map.boxes) {
        const { x, y } = position.get(box.key);
        const group = doc.createElementNS(SVG_NS, "g");
        const tip = `${box.title} #${box.nodeId}`;
        group.setAttribute("data-ayaori", "pipe_box");
        group.setAttribute("data-key", box.key);
        group.setAttribute("data-node-id", String(box.nodeId));
        group.setAttribute("data-state", box.state);
        group.setAttribute("data-guide", box.guide ? "true" : "false");
        group.setAttribute("title", tip);
        // SVGの要素は title 属性では浮き出しを出さないので、子の <title> も置く
        const hover = doc.createElementNS(SVG_NS, "title");
        hover.textContent = tip;
        group.appendChild(hover);
        const rect = doc.createElementNS(SVG_NS, "rect");
        rect.setAttribute("x", String(x));
        rect.setAttribute("y", String(y));
        rect.setAttribute("width", String(BOX_WIDTH));
        rect.setAttribute("height", String(BOX_HEIGHT));
        rect.setAttribute("rx", "4");
        const normal = box.state === "normal";
        const hollow = box.state === "off" || box.state === "ref";
        rect.setAttribute("fill", hollow ? "none" : (normal ? COLORS.boxFill : COLORS.otherFill));
        rect.setAttribute("stroke", box.guide ? COLORS.warning : (normal ? COLORS.boxStroke : COLORS.otherStroke));
        rect.setAttribute("stroke-width", box.guide ? "1.5" : "1");
        if (box.state === "ref") rect.setAttribute("stroke-dasharray", "3 2");
        group.appendChild(rect);
        const text = doc.createElementNS(SVG_NS, "text");
        // 箱の文字は中央に置く（実機で、左に詰まって見えた）
        text.setAttribute("x", String(x + BOX_WIDTH / 2));
        text.setAttribute("text-anchor", "middle");
        text.setAttribute("y", String(y + 16));
        text.setAttribute("font-size", "11");
        text.setAttribute("font-family", "sans-serif");
        text.setAttribute("fill", normal ? COLORS.boxText : COLORS.otherText);
        text.textContent = shorten(box.state === "ref" ? `↪ ${box.title}` : box.title);
        group.appendChild(text);
        // config の通り道の分も幅に入れる
        const right = x + BOX_WIDTH + (box.side === "up" || box.side === "manager" ? CONFIG_LANE + 2 : 0);
        width = Math.max(width, right + 8);
        svg.appendChild(group);
    }
    const height = mapHeight(map.boxes.length);
    svg.setAttribute("height", String(height));
    svg.setAttribute("width", String(width));
    return height;
}
